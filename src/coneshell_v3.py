#!/usr/bin/env python3
"""Read-only, bounded Coneshell V3 VFS reader.

Supports Coneshell V3 containers with exact little-endian magic ``0x03007ADA``
(bytes ``DA 7A 00 03``). This module is strictly read-only: it has no CDB
writer, signer, repacker, SQLite-to-CDB rebuild, Apply/Replace, or ``0004.cdb``
/ ``.sig`` parser, and does not depend on UnityPy.

Intentional fail-closed hardening:
- RSA publisher verification enforces an RSA-2048 SubjectPublicKeyInfo key
  derived from the supplied 472-byte VFS certificate (or first 472 bytes of a
  524-byte tally) and rejects any non-2048-bit or invalid key.
- AES-GCM decryption and publisher RSA verification are evaluated as independent
  stages; missing or invalid RSA fails closed by default unless the caller
  explicitly sets ``skip_signature=True`` (which yields outcome ``partial``
  and exit code ``2``).
- Bounded raw-LZ4 block decompression verifies output size, expansion ratio,
  workspace budget, and exact decoded byte length (``len(output) == expected_size``)
  before every append.
- ``cryptography`` is lazy-imported inside the crypto stage functions so missing
  optional ``cryptography`` fails cleanly at its stage without breaking GUI or
  Unity workflows.

Algorithm reference: LukeFZ/LibConeshell, pinned commit
d73320b1183b6e6b7c5535734f0498bbcc7dc0e1 (MIT).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import stat
import struct
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

try:
    from .path_safety import build_sqlite_file_uri
except ImportError:  # pragma: no cover - direct script execution fallback
    from path_safety import build_sqlite_file_uri

TC = 0x5851F42D4C957F2D
MASK64 = (1 << 64) - 1
MASK32 = (1 << 32) - 1
V3_MAGIC = 0x03007ADA  # Little-endian wire bytes: DA 7A 00 03
RAW_HEADER_SIZE = 316
CERT_SIZE = 472
TALLY_SIZE = 524
SQLITE_MAGIC = b"SQLite format 3\x00"


def _load_cryptography_crypto(stage: str) -> dict[str, Any]:
    """Lazy-import cryptography primitives for RSA verification and AES-GCM."""
    try:
        from cryptography.exceptions import InvalidSignature, InvalidTag
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa, utils
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise CdbError(
            stage,
            "The 'cryptography' package (>=42.0.0) is required for Coneshell V3 "
            "cryptographic verification and decryption.",
        ) from exc
    return {
        "InvalidSignature": InvalidSignature,
        "InvalidTag": InvalidTag,
        "hashes": hashes,
        "serialization": serialization,
        "padding": padding,
        "rsa": rsa,
        "utils": utils,
        "AESGCM": AESGCM,
    }


# Defaults intentionally exceed the reported Windows 0003 sample while bounding
# malformed input, expansion, and schema metadata.
@dataclass(frozen=True)
class ReadLimits:
    max_input_bytes: int = 128 * 1024 * 1024
    max_output_bytes: int = 512 * 1024 * 1024
    max_expansion_ratio: int = 64
    max_workspace_bytes: int = 1536 * 1024 * 1024
    max_schema_objects: int = 100_000
    max_schema_sql_bytes: int = 64 * 1024 * 1024
    max_schema_name_bytes: int = 8 * 1024 * 1024
    max_sqlite_progress_ticks: int = 2_000_000

    def __post_init__(self) -> None:
        for name in (
            "max_input_bytes",
            "max_output_bytes",
            "max_expansion_ratio",
            "max_workspace_bytes",
            "max_schema_objects",
            "max_schema_sql_bytes",
            "max_schema_name_bytes",
            "max_sqlite_progress_ticks",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer.")


class CdbError(Exception):
    def __init__(self, stage: str, message: str, *, code: str = "failed") -> None:
        super().__init__(message)
        self.stage = stage
        self.code = code


@dataclass(frozen=True)
class V3Header:
    magic: int
    c1: int
    c2: int
    aad_word_1: int
    c3: int
    c4: int
    aad_word_2: int
    nonce: bytes
    aad: bytes
    tag: bytes
    signature: bytes
    ciphertext: bytes
    ciphertext_length: int
    rsa_prehash: bytes
    aes_key: bytes = field(repr=False)


def _rotr32(value: int, count: int) -> int:
    value &= MASK32
    count &= 31
    if count == 0:
        return value
    return ((value >> count) | (value << (32 - count))) & MASK32


def _pcg_loop(value: int, loop_input: int) -> tuple[int, int]:
    base = 0
    add = 1
    loop_base = value & MASK64
    loop_add = TC
    condition = loop_input & MASK32
    while condition:
        if condition & 1:
            add = (add * loop_add) & MASK64
            base = (loop_base + loop_add * base) & MASK64
        loop_base = (loop_base * (loop_add + 1)) & MASK64
        loop_add = (loop_add * loop_add) & MASK64
        condition >>= 1
    return base, add


def derive_v3_aes_key(raw_header: bytes) -> bytes:
    """Reproduce the source-defined V3 16-byte AES key transform."""
    if len(raw_header) < RAW_HEADER_SIZE:
        raise CdbError("v3_preprocessing", "V3 header is truncated.")
    c1 = struct.unpack_from(">Q", raw_header, 4)[0]
    c2 = struct.unpack_from(">Q", raw_header, 12)[0]
    c3 = struct.unpack_from(">Q", raw_header, 24)[0]
    c4 = struct.unpack_from(">Q", raw_header, 32)[0]

    m1 = ((2 * c4) | 1) & MASK64
    m2 = (m1 + TC * (m1 + c3)) & MASK64
    m3 = ((2 * c2) | 1) & MASK64
    m4 = (m3 + TC * (m3 + c1)) & MASK64

    key = bytearray(16)
    for index in range(16):
        combined_1 = (m1 + TC * m2) & MASK64
        rot_1 = _rotr32((m2 ^ (m2 >> 18)) >> 27, m2 >> 59)
        rot_2 = _rotr32((m4 ^ (m4 >> 18)) >> 27, m4 >> 59)
        key[index] = (rot_1 ^ rot_2) & 0xFF
        if rot_2:
            base, add = _pcg_loop(m1, rot_2)
            m2 = (base + add * combined_1) & MASK64
        else:
            m2 = combined_1

        combined_2 = (m3 + TC * m4) & MASK64
        if rot_1:
            base, add = _pcg_loop(m3, rot_1)
            m4 = (base + add * combined_2) & MASK64
        else:
            m4 = combined_2
    return bytes(key)


def parse_v3_header(raw: bytes) -> V3Header:
    """Parse and validate a Coneshell V3 header (LE magic 0x03007ADA / DA 7A 00 03)."""
    if len(raw) < 4:
        raise CdbError("cdb_header_dispatch", "Input is shorter than the magic field.")
    magic = struct.unpack_from("<I", raw, 0)[0]
    if magic != V3_MAGIC:
        raise CdbError(
            "cdb_header_dispatch",
            f"Unsupported CDB magic 0x{magic:08x}; this reader supports V3 (0x{V3_MAGIC:08x} / DA 7A 00 03) only.",
            code="unsupported",
        )
    if len(raw) < RAW_HEADER_SIZE:
        raise CdbError("cdb_header_dispatch", f"V3 input is shorter than {RAW_HEADER_SIZE} bytes.")
    ciphertext = raw[RAW_HEADER_SIZE:]
    if len(ciphertext) < 4:
        raise CdbError("cdb_header_dispatch", "V3 ciphertext is shorter than the four-byte payload prefix.")

    c1 = struct.unpack_from(">Q", raw, 4)[0]
    c2 = struct.unpack_from(">Q", raw, 12)[0]
    aad_word_1 = struct.unpack_from("<I", raw, 20)[0]
    c3 = struct.unpack_from(">Q", raw, 24)[0]
    c4 = struct.unpack_from(">Q", raw, 32)[0]
    aad_word_2 = struct.unpack_from("<I", raw, 40)[0]
    nonce = raw[24:40]
    aad = struct.pack("<II", aad_word_1, aad_word_2)
    tag = raw[44:60]
    signature = raw[60:316]
    aes_key = derive_v3_aes_key(raw[:RAW_HEADER_SIZE])
    rsa_prehash = tag + struct.pack("<I", len(ciphertext) - 4)
    if len(rsa_prehash) != 20:
        raise CdbError("v3_preprocessing", "Internal RSA prehash length is not 20 bytes.")

    return V3Header(
        magic=magic,
        c1=c1,
        c2=c2,
        aad_word_1=aad_word_1,
        c3=c3,
        c4=c4,
        aad_word_2=aad_word_2,
        nonce=nonce,
        aad=aad,
        tag=tag,
        signature=signature,
        ciphertext=ciphertext,
        ciphertext_length=len(ciphertext),
        rsa_prehash=rsa_prehash,
        aes_key=aes_key,
    )


def _read_certificate_material(*, cert_bytes: bytes | None, tally_bytes: bytes | None) -> bytes:
    if (cert_bytes is None) == (tally_bytes is None):
        raise CdbError("certificate_key_derivation", "Supply exactly one VFS certificate or tally.")
    if cert_bytes is not None:
        if len(cert_bytes) != CERT_SIZE:
            raise CdbError(
                "certificate_key_derivation",
                f"VFS certificate must be exactly {CERT_SIZE} bytes; received {len(cert_bytes)}.",
            )
        return cert_bytes
    assert tally_bytes is not None
    if len(tally_bytes) != TALLY_SIZE:
        raise CdbError(
            "certificate_key_derivation",
            f"Tally must be exactly {TALLY_SIZE} bytes; received {len(tally_bytes)}.",
        )
    return tally_bytes[:CERT_SIZE]


def derive_v3_public_key_pem(certificate: bytes) -> bytes:
    """Reproduce the pinned source's 472-byte certificate transform.

    The source writes 452 bytes and returns result[..^1], i.e. exactly 451 bytes.
    """
    if len(certificate) != CERT_SIZE:
        raise CdbError("certificate_key_derivation", f"Certificate must be {CERT_SIZE} bytes.")
    c1 = struct.unpack_from(">Q", certificate, 4)[0]
    c2 = struct.unpack_from(">Q", certificate, 12)[0]
    add = ((2 * c2) | 1) & MASK64
    round_value = (add + TC * (add + c1)) & MASK64
    output = bytearray(0x1C4)
    for index in range(0x1C4 // 4):
        encrypted_word = struct.unpack_from("<I", certificate, 20 + 4 * index)[0]
        rg = (round_value ^ (round_value >> 18)) >> 27
        value = _rotr32(rg, round_value >> 59) ^ encrypted_word
        struct.pack_into("<I", output, 4 * index, value & MASK32)
        round_value = (TC * round_value + add) & MASK64
    try:
        pem = bytes(output[:-1])  # exact C# result[..^1] terminator handling
        pem.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise CdbError("certificate_key_derivation", "Certificate transform did not produce UTF-8 PEM bytes.") from exc
    return pem


def verify_v3_rsa_signature(public_key_pem: bytes, signature: bytes, prehash_20: bytes) -> dict[str, Any]:
    """Verify the embedded 256-byte RSA-2048 signature (fail-closed key-size check)."""
    if len(signature) != 256:
        raise CdbError("rsa_signature_verify", "Embedded publisher signature must be exactly 256 bytes.")
    if len(prehash_20) != 20:
        raise CdbError("rsa_signature_verify", "RSA prehashed input must be exactly 20 bytes.")
    crypto = _load_cryptography_crypto("rsa_signature_verify")
    serialization = crypto["serialization"]
    rsa = crypto["rsa"]
    padding = crypto["padding"]
    utils = crypto["utils"]
    hashes = crypto["hashes"]
    invalid_signature_exc = crypto["InvalidSignature"]
    try:
        public_key = serialization.load_pem_public_key(public_key_pem)
    except (TypeError, ValueError) as exc:
        raise CdbError("certificate_key_derivation", "Derived PEM public key is invalid.") from exc
    if not isinstance(public_key, rsa.RSAPublicKey) or public_key.key_size != 2048:
        raise CdbError("certificate_key_derivation", "Derived publisher key is not RSA-2048.")
    fingerprint = hashlib.sha256(
        public_key.public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    ).hexdigest()
    try:
        # This is the source-defined 20-byte value in the Prehashed SHA-1 slot.
        # Do not call SHA1(prehash_20) here.
        public_key.verify(
            signature,
            prehash_20,
            padding.PKCS1v15(),
            utils.Prehashed(hashes.SHA1()),
        )
    except invalid_signature_exc:
        return {"status": "invalid", "key_size": 2048, "public_key_der_sha256": fingerprint}
    return {"status": "verified", "key_size": 2048, "public_key_der_sha256": fingerprint}


def decrypt_v3_aes_gcm(header: V3Header) -> bytes:
    """Authenticate and decrypt the V3 payload using AES-128-GCM."""
    crypto = _load_cryptography_crypto("aes_gcm_decrypt")
    aesgcm_cls = crypto["AESGCM"]
    invalid_tag_exc = crypto["InvalidTag"]
    try:
        return aesgcm_cls(header.aes_key).decrypt(
            header.nonce,
            header.ciphertext + header.tag,
            header.aad,
        )
    except invalid_tag_exc as exc:
        raise CdbError("aes_gcm_decrypt", "AES-GCM authentication failed; plaintext was discarded.") from exc
    except Exception as exc:
        raise CdbError("aes_gcm_decrypt", f"AES-GCM decryption failed: {type(exc).__name__}.") from exc


def lz4_block_decode_bounded(source: bytes | memoryview, expected_size: int, *, max_output_bytes: int) -> bytes:
    """Decode a raw LZ4 block, enforcing output bounds and exact output length."""
    if expected_size < 0:
        raise CdbError("lz4_decompress", "LZ4 output size cannot be negative.")
    if expected_size > max_output_bytes:
        raise CdbError("lz4_decompress", f"Declared LZ4 output exceeds {max_output_bytes} bytes.")
    output = bytearray()
    input_pos = 0
    input_len = len(source)

    def read_extended_length(initial: int, kind: str) -> int:
        nonlocal input_pos
        length = initial
        if initial == 15:
            while True:
                if input_pos >= input_len:
                    raise CdbError("lz4_decompress", f"Truncated LZ4 {kind} length extension.")
                value = source[input_pos]
                input_pos += 1
                if length > expected_size - value:
                    raise CdbError("lz4_decompress", f"LZ4 {kind} length exceeds declared output.")
                length += value
                if value != 255:
                    break
        return length

    while input_pos < input_len:
        token = source[input_pos]
        input_pos += 1
        literal_length = read_extended_length(token >> 4, "literal")
        if literal_length > input_len - input_pos:
            raise CdbError("lz4_decompress", "LZ4 literal overruns compressed input.")
        if literal_length > expected_size - len(output):
            raise CdbError("lz4_decompress", "LZ4 literal would exceed declared output size.")
        output.extend(source[input_pos:input_pos + literal_length])
        input_pos += literal_length

        if input_pos == input_len:
            break
        if input_len - input_pos < 2:
            raise CdbError("lz4_decompress", "Truncated LZ4 match offset.")
        offset = source[input_pos] | (source[input_pos + 1] << 8)
        input_pos += 2
        if offset == 0 or offset > len(output):
            raise CdbError("lz4_decompress", "Invalid LZ4 match offset.")

        match_length = read_extended_length(token & 0x0F, "match")
        if match_length > expected_size - 4 - len(output):
            raise CdbError("lz4_decompress", "LZ4 match would exceed declared output size.")
        match_length += 4
        source_index = len(output) - offset
        for _ in range(match_length):
            # The source index advances into bytes appended by earlier iterations
            # for overlapping LZ4 matches, as required by the raw-block format.
            if len(output) >= expected_size or len(output) >= max_output_bytes:
                raise CdbError("lz4_decompress", "LZ4 output limit reached during match expansion.")
            output.append(output[source_index])
            source_index += 1

    if len(output) != expected_size:
        raise CdbError(
            "lz4_decompress",
            f"LZ4 output length mismatch: expected {expected_size}, got {len(output)}.",
        )
    return bytes(output)


def decode_v3_payload(
    plaintext: bytes,
    limits: ReadLimits,
    *,
    resident_input_bytes: int = 0,
) -> tuple[bytes, dict[str, Any]]:
    if len(plaintext) < 4:
        raise CdbError("lz4_decompress", "Authenticated plaintext is shorter than the four-byte signed length prefix.")
    declared_size = struct.unpack_from("<i", plaintext, 0)[0]
    body = memoryview(plaintext)[4:]
    body_length = len(body)
    if declared_size < 0:
        raise CdbError("lz4_decompress", "Signed decompressed-size prefix is negative.")
    if declared_size == 0:
        if body_length > limits.max_output_bytes:
            raise CdbError("lz4_decompress", f"Uncompressed payload exceeds {limits.max_output_bytes} bytes.")
        workspace_estimate = resident_input_bytes + len(plaintext) + body_length
        if workspace_estimate > limits.max_workspace_bytes:
            raise CdbError("lz4_decompress", "Estimated input/plaintext/output workspace exceeds configured limit.")
        output = bytes(body)
        compressed = False
    else:
        if declared_size > limits.max_output_bytes:
            raise CdbError("lz4_decompress", f"Declared output exceeds {limits.max_output_bytes} bytes.")
        if body_length == 0:
            raise CdbError("lz4_decompress", "Compressed payload is empty but declares a non-zero output.")
        ratio = declared_size / body_length
        if ratio > limits.max_expansion_ratio:
            raise CdbError(
                "lz4_decompress",
                f"LZ4 expansion ratio {ratio:.2f} exceeds limit {limits.max_expansion_ratio}.",
            )
        # Account for the live raw input/ciphertext buffers, AES plaintext,
        # the bytearray being built, and its immutable bytes() return copy.
        workspace_estimate = resident_input_bytes + len(plaintext) + (2 * declared_size)
        if workspace_estimate > limits.max_workspace_bytes:
            raise CdbError("lz4_decompress", "Estimated input/plaintext/LZ4 workspace exceeds configured limit.")
        output = lz4_block_decode_bounded(
            body,
            declared_size,
            max_output_bytes=limits.max_output_bytes,
        )
        compressed = True
    if len(output) > limits.max_output_bytes:
        raise CdbError("lz4_decompress", "Decoded output exceeds configured maximum.")
    return output, {
        "plaintext_bytes": len(plaintext),
        "signed_length_prefix": declared_size,
        "compressed": compressed,
        "compressed_body_bytes": body_length,
        "output_bytes": len(output),
        "expansion_ratio": (len(output) / body_length) if compressed and body_length else None,
        "workspace_estimate_bytes": workspace_estimate,
        "resident_input_bytes_accounted": resident_input_bytes,
        "workspace_limit_note": "Conservative buffer estimate; not an operating-system RSS watchdog.",
    }


def _is_reparse_or_symlink(path: Path) -> bool:
    try:
        st = path.lstat()
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    # Windows junctions and other reparse points.
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _reject_link_components(path: Path) -> None:
    absolute = Path(os.path.abspath(os.fspath(path)))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if _is_reparse_or_symlink(current):
            raise CdbError("path_safety", f"Symlink/reparse path component is not allowed: {current}.")


def _canonical(path: Path) -> str:
    resolved = path.resolve(strict=False)
    return os.path.normcase(os.path.normpath(os.fspath(resolved)))


def _paths_alias(first: Path, second: Path) -> bool:
    if _canonical(first) == _canonical(second):
        return True
    try:
        return first.exists() and second.exists() and os.path.samefile(first, second)
    except OSError:
        return False


def _validate_input_file(path: Path, limits: ReadLimits, *, stage: str) -> bytes:
    _reject_link_components(path)
    try:
        # Inspect the final component before opening it: opening a FIFO in read
        # mode can otherwise block before fstat gets a chance to reject it.
        path_stat = path.lstat()
        if _is_reparse_or_symlink(path) or not stat.S_ISREG(path_stat.st_mode):
            raise CdbError(stage, "Input must be a regular non-symlink file.")
        open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(os.fspath(path), open_flags)
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or not os.path.samestat(path_stat, before):
                raise CdbError(stage, "Input file identity changed between path inspection and open.")
            if before.st_size <= 0 or before.st_size > limits.max_input_bytes:
                raise CdbError(
                    stage,
                    f"Input size must be between 1 and {limits.max_input_bytes} bytes; got {before.st_size}.",
                )
            # The V3 path holds the raw file, a ciphertext slice, an AES-GCM
            # input buffer (ciphertext || tag), and the returned plaintext at
            # peak. Reject a caller-supplied workspace ceiling before reading.
            if 4 * before.st_size > limits.max_workspace_bytes:
                raise CdbError(
                    stage,
                    "Estimated raw/header/AES-GCM input and plaintext buffers exceed configured workspace limit.",
                )
            data = stream.read(limits.max_input_bytes + 1)
            after = os.fstat(stream.fileno())
    except CdbError:
        raise
    except OSError as exc:
        raise CdbError(stage, f"Cannot read input: {exc}.") from exc
    if len(data) > limits.max_input_bytes:
        raise CdbError(stage, f"Input exceeded the {limits.max_input_bytes}-byte read limit.")
    if len(data) != before.st_size or after.st_size != before.st_size:
        raise CdbError(stage, "Input changed size while it was being read.")
    if not os.path.samestat(before, after):
        raise CdbError(stage, "Input file identity changed while it was being read.")
    if (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
        raise CdbError(stage, "Input file content or metadata changed while it was being read.")
    return data


def _validate_output_target(
    path: Path,
    *,
    overwrite: bool,
    stage: str,
    allow_existing: bool = False,
) -> None:
    _reject_link_components(path.parent)
    if not path.parent.is_dir():
        raise CdbError(stage, f"Destination parent directory does not exist: {path.parent}.")
    if _is_reparse_or_symlink(path):
        raise CdbError(stage, f"Destination is a symlink/reparse point: {path}.")
    if path.exists():
        st = path.stat()
        if not stat.S_ISREG(st.st_mode):
            raise CdbError(stage, f"Existing destination is not a regular file: {path}.")
        if st.st_nlink > 1:
            raise CdbError(stage, f"Existing destination has multiple hard links: {path}.")
        if not overwrite and not allow_existing:
            raise CdbError(stage, f"Destination already exists; pass --overwrite explicitly: {path}.")


def _ensure_distinct_paths(paths: Mapping[str, Path | None]) -> None:
    items = [(name, path) for name, path in paths.items() if path is not None]
    for index, (name_a, path_a) in enumerate(items):
        for name_b, path_b in items[index + 1:]:
            if _paths_alias(path_a, path_b):
                raise CdbError("path_safety", f"Path collision: {name_a} and {name_b} refer to the same file/path.")


def _sqlite_uri(path: Path) -> str:
    return build_sqlite_file_uri(path, mode="ro", immutable=True)


def _same_file_snapshot(before: os.stat_result, after: os.stat_result) -> bool:
    return (
        stat.S_ISREG(after.st_mode)
        and os.path.samestat(before, after)
        and before.st_size == after.st_size
        and before.st_mtime_ns == after.st_mtime_ns
        and before.st_ctime_ns == after.st_ctime_ns
    )


def validate_obfuscated_sqlite(path: Path, limits: ReadLimits) -> dict[str, Any]:
    """Validate decoded SQLite bytes read-only with bounded query work and schema sizes."""
    try:
        _reject_link_components(path)
        before = path.lstat()
        if _is_reparse_or_symlink(path) or not stat.S_ISREG(before.st_mode):
            raise CdbError("output_integrity", "Expected a regular staged SQLite file.")
        size = before.st_size
        if size < len(SQLITE_MAGIC) or size > limits.max_output_bytes:
            raise CdbError("sqlite_validation", "Staged SQLite size is outside configured limits.")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            opened = os.fstat(stream.fileno())
            # Windows can report different ctime values for a path and its open
            # descriptor. Compare ctime within each stat view.
            if (
                not stat.S_ISREG(opened.st_mode)
                or not os.path.samestat(before, opened)
                or before.st_size != opened.st_size
                or before.st_mtime_ns != opened.st_mtime_ns
                or (os.name != "nt" and before.st_ctime_ns != opened.st_ctime_ns)
                or not _same_file_snapshot(before, path.lstat())
            ):
                raise CdbError("output_integrity", "SQLite file changed before validation.")
            magic = stream.read(len(SQLITE_MAGIC))
            if not _same_file_snapshot(opened, os.fstat(stream.fileno())):
                raise CdbError("output_integrity", "SQLite file changed while reading its header.")
            if magic != SQLITE_MAGIC:
                raise CdbError("sqlite_validation", "Decrypted payload is not a SQLite 3 database.")
        connection = sqlite3.connect(_sqlite_uri(path), uri=True)
        progress_ticks = 0

        def _bounded_progress() -> int:
            nonlocal progress_ticks
            progress_ticks += 1
            return 1 if progress_ticks > limits.max_sqlite_progress_ticks else 0

        try:
            connection.set_progress_handler(_bounded_progress, 1_000)
            cursor = connection.cursor()
            cursor.execute("PRAGMA query_only = ON")
            quick_cursor = cursor.execute("PRAGMA quick_check")
            # A corrupt database may yield many diagnostic rows. Two rows are
            # sufficient to establish that the result is not exactly ['ok'].
            quick_rows = quick_cursor.fetchmany(2)
            if len(quick_rows) != 1 or str(quick_rows[0][0]) != "ok":
                raise CdbError(
                    "sqlite_validation",
                    "SQLite PRAGMA quick_check did not return exactly ['ok'].",
                )
            page_size = int(cursor.execute("PRAGMA page_size").fetchone()[0])
            page_count = int(cursor.execute("PRAGMA page_count").fetchone()[0])
            freelist_count = int(cursor.execute("PRAGMA freelist_count").fetchone()[0])
            user_version = int(cursor.execute("PRAGMA user_version").fetchone()[0])
            application_id = int(cursor.execute("PRAGMA application_id").fetchone()[0])
            schema_cursor = cursor.execute(
                "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
            )
            schema_rows: list[tuple[Any, ...]] = []
            schema_sql_bytes = 0
            schema_name_bytes = 0
            while True:
                batch = schema_cursor.fetchmany(256)
                if not batch:
                    break
                if len(schema_rows) + len(batch) > limits.max_schema_objects:
                    raise CdbError("sqlite_validation", "SQLite schema object count exceeds configured limit.")
                for row in batch:
                    name_bytes = len(str(row[1] or "").encode("utf-8")) + len(str(row[2] or "").encode("utf-8"))
                    schema_name_bytes += name_bytes
                    if schema_name_bytes > limits.max_schema_name_bytes:
                        raise CdbError("sqlite_validation", "SQLite schema object names exceed configured byte limit.")
                    sql_bytes = len(str(row[3] or "").encode("utf-8"))
                    schema_sql_bytes += sql_bytes
                    if schema_sql_bytes > limits.max_schema_sql_bytes:
                        raise CdbError("sqlite_validation", "SQLite schema SQL text exceeds configured byte limit.")
                    schema_rows.append(row)
            table_names = sorted(
                str(row[1]) for row in schema_rows if str(row[0]) == "table"
            )
            internal_tables = [name for name in table_names if name.startswith("sqlite_")]
            return {
                "is_sqlite": True,
                "quick_check": "ok",
                "page_size": page_size,
                "page_count": page_count,
                "freelist_count": freelist_count,
                "user_version": user_version,
                "application_id": application_id,
                "schema_object_count": len(schema_rows),
                "schema_name_bytes": schema_name_bytes,
                "schema_sql_bytes": schema_sql_bytes,
                "table_count": len(table_names),
                "v1_table_count": sum(name.startswith("v1_") for name in table_names),
                "non_v1_tables": [name for name in table_names if not name.startswith("v1_")],
                "internal_tables": internal_tables,
                "named_game_tables": [name for name in table_names if not name.startswith(("v1_", "sqlite_"))],
                "table_names": table_names,
                "schema_objects": [
                    {"type": str(row[0]), "name": str(row[1]), "table": str(row[2]), "sql": row[3]}
                    for row in schema_rows
                ],
            }
        finally:
            connection.set_progress_handler(None, 0)
            connection.close()
            if _is_reparse_or_symlink(path) or not _same_file_snapshot(before, path.lstat()):
                raise CdbError("output_integrity", "SQLite file changed during validation.")
    except CdbError:
        raise
    except (OSError, sqlite3.Error, TypeError, ValueError) as exc:
        raise CdbError("sqlite_validation", f"SQLite validation failed: {type(exc).__name__}: {exc}.") from exc


def _hash_expected(value: str | None, length: int, label: str) -> str | None:
    if value is None:
        return None
    candidate = value.strip().lower()
    if not re.fullmatch(rf"[0-9a-f]{{{length}}}", candidate):
        raise CdbError("manifest_integrity", f"{label} must be exactly {length} hexadecimal characters.")
    return candidate


def _hash_staged_file(path: Path, limits: ReadLimits) -> tuple[int, str]:
    """Hash the actual staged bytes that will be promoted, without following links."""
    _reject_link_components(path)
    digest = hashlib.sha256()
    total = 0
    try:
        path_stat = path.lstat()
        if _is_reparse_or_symlink(path) or not stat.S_ISREG(path_stat.st_mode):
            raise CdbError("output_integrity", "Staged output must be a regular non-symlink file.")
        open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(os.fspath(path), open_flags)
        with os.fdopen(fd, "rb") as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or not os.path.samestat(path_stat, before):
                raise CdbError("output_integrity", "Staged output identity changed between path inspection and open.")
            if before.st_size <= 0 or before.st_size > limits.max_output_bytes:
                raise CdbError("output_integrity", "Staged output size is outside configured limits.")
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > limits.max_output_bytes:
                    raise CdbError("output_integrity", "Staged output exceeded configured size while hashing.")
                digest.update(chunk)
            after = os.fstat(stream.fileno())
    except CdbError:
        raise
    except OSError as exc:
        raise CdbError("output_integrity", f"Cannot read staged output for integrity verification: {exc}.") from exc
    if total != before.st_size or after.st_size != before.st_size or not os.path.samestat(before, after):
        raise CdbError("output_integrity", "Staged output changed while its hash was being read.")
    if (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
        raise CdbError("output_integrity", "Staged output metadata changed while its hash was being read.")
    return total, digest.hexdigest()


def _atomic_temp_file(target: Path, data: bytes) -> Path:
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".stage", dir=target.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        return temp_path
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        finally:
            raise


def _atomic_promote(
    staged_path: Path,
    destination: Path,
    *,
    overwrite: bool,
    expected_staged_stat: os.stat_result | None = None,
) -> list[str]:
    """Atomically promote within one directory without clobbering a new file race."""
    cleanup_warnings: list[str] = []
    if expected_staged_stat is not None:
        current_stat = staged_path.lstat()
        if (
            _is_reparse_or_symlink(staged_path)
            or not _same_file_snapshot(expected_staged_stat, current_stat)
        ):
            raise CdbError(
                "atomic_output_write",
                "Staged output identity changed between hash verification and promotion.",
            )
    if overwrite:
        os.replace(staged_path, destination)
    else:
        # Hard-link creation is atomic and fails if another process created the
        # destination after our earlier preflight. Both files are in one directory.
        os.link(staged_path, destination, follow_symlinks=False)
        try:
            staged_path.unlink()
        except OSError as exc:
            cleanup_warnings.append(
                f"Destination promoted, but staged temp file cleanup failed for {staged_path.name}: {exc}"
            )
    if os.name != "nt":
        try:
            directory_fd = os.open(destination.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            # Directory fsync is not supported by every filesystem.
            pass
    return cleanup_warnings


def _write_json_atomic(target: Path, report: dict[str, Any], *, overwrite: bool) -> None:
    _validate_output_target(target, overwrite=overwrite, stage="report_write")
    serialized = (json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    temp_path = _atomic_temp_file(target, serialized)
    try:
        _atomic_promote(temp_path, target, overwrite=overwrite)
    finally:
        temp_path.unlink(missing_ok=True)


def _fail(report: dict[str, Any], stage: str, message: str, *, code: str = "failed") -> dict[str, Any]:
    report["outcome"] = "unsupported" if code == "unsupported" else "failed"
    report["first_failed_stage"] = report.get("first_failed_stage") or stage
    report["message"] = message
    report.setdefault("stages", {})[stage] = {"status": "unsupported" if code == "unsupported" else "failed", "message": message}
    report["exit_code"] = 3 if code == "unsupported" else 1
    return report


def inspect_cdb_v3(
    input_path: str | Path,
    output_path: str | Path,
    *,
    certificate_path: str | Path | None = None,
    tally_path: str | Path | None = None,
    skip_signature: bool = False,
    report_path: str | Path | None = None,
    overwrite: bool = False,
    expected_size: int | None = None,
    expected_md5: str | None = None,
    expected_sha256: str | None = None,
    expected_output_sha256: str | None = None,
    provenance: Mapping[str, Any] | None = None,
    limits: ReadLimits = ReadLimits(),
) -> dict[str, Any]:
    """Inspect one local V3 CDB. Final output is promoted only after all required gates."""
    source = Path(input_path).expanduser()
    destination = Path(output_path).expanduser()
    report_target = Path(report_path).expanduser() if report_path is not None else None
    cert_target = Path(certificate_path).expanduser() if certificate_path is not None else None
    tally_target = Path(tally_path).expanduser() if tally_path is not None else None
    report: dict[str, Any] = {
        "format": "Coneshell V3 VFS",
        "outcome": "failed",
        "provenance": dict(provenance or {}),
        "stages": {},
        "rsa_signature": {"status": "not_reached"},
        "aes_gcm": {"status": "not_reached"},
        "first_failed_stage": None,
        "first_blocked_stage": None,
        "output": {"promoted": False, "reused_identical": False},
    }
    staged_output: Path | None = None

    try:
        # Reject unsafe path components and aliases before opening any input.
        for path in (source, cert_target, tally_target):
            if path is not None:
                _reject_link_components(path)
        if cert_target is not None and tally_target is not None:
            raise CdbError("path_safety", "Do not supply both a certificate and a tally.")
        if skip_signature and (cert_target is not None or tally_target is not None):
            raise CdbError("path_safety", "--skip-signature cannot be combined with certificate/tally input.")
        if not skip_signature and cert_target is None and tally_target is None:
            report["rsa_signature"] = {"status": "missing_certificate"}
        _validate_output_target(
            destination,
            overwrite=overwrite,
            stage="atomic_output_write",
            allow_existing=not overwrite,
        )
        if report_target is not None:
            _validate_output_target(report_target, overwrite=overwrite, stage="report_write")
        _ensure_distinct_paths({
            "input": source,
            "output": destination,
            "report": report_target,
            "certificate": cert_target,
            "tally": tally_target,
        })
        for input_item in (cert_target, tally_target):
            if input_item is not None:
                _reject_link_components(input_item)

        raw = _validate_input_file(source, limits, stage="input_read")
        input_md5 = hashlib.md5(raw).hexdigest()
        input_sha256 = hashlib.sha256(raw).hexdigest()
        report["input"] = {"size_bytes": len(raw), "md5": input_md5, "sha256": input_sha256}
        report["stages"]["input_read"] = {"status": "passed"}

        expected_md5 = _hash_expected(expected_md5, 32, "Expected manifest MD5")
        expected_sha256 = _hash_expected(expected_sha256, 64, "Expected input SHA-256")
        expected_output_sha256 = _hash_expected(expected_output_sha256, 64, "Expected output SHA-256")
        if expected_size is not None and expected_size < 1:
            raise CdbError("manifest_integrity", "Expected manifest size must be positive.")
        manifest_checks = {
            "expected_size": expected_size,
            "actual_size": len(raw),
            "expected_md5": expected_md5,
            "actual_md5": input_md5,
            "expected_sha256": expected_sha256,
            "actual_sha256": input_sha256,
        }
        mismatches = []
        if expected_size is not None and len(raw) != expected_size:
            mismatches.append("size")
        if expected_md5 is not None and input_md5 != expected_md5:
            mismatches.append("MD5")
        if expected_sha256 is not None and input_sha256 != expected_sha256:
            mismatches.append("SHA-256")
        if mismatches:
            report["stages"]["manifest_integrity"] = {"status": "failed", "checks": manifest_checks}
            raise CdbError("manifest_integrity", "Input identity mismatch: " + ", ".join(mismatches) + ".")
        identity_complete = all(x is not None for x in (expected_size, expected_md5, expected_sha256))
        identity_any = any(x is not None for x in (expected_size, expected_md5, expected_sha256))
        report["stages"]["manifest_integrity"] = {
            "status": "passed" if identity_complete else ("partial" if identity_any else "skipped"),
            "identity_complete": identity_complete,
            "checks": manifest_checks,
            "pool_token_note": "Pool token is provenance only and is never treated as a content hash.",
        }

        if 4 * len(raw) > limits.max_workspace_bytes:
            raise CdbError("input_read", "Estimated peak raw/CDB/AES-GCM buffers exceed configured workspace limit.")
        header = parse_v3_header(raw)
        report["stages"]["cdb_header_dispatch"] = {"status": "passed", "magic": f"0x{header.magic:08x}", "raw_header_bytes": RAW_HEADER_SIZE}
        report["stages"]["v3_preprocessing"] = {
            "status": "passed",
            "ciphertext_length": header.ciphertext_length,
            "nonce_hex": header.nonce.hex(),
            "aad_hex": header.aad.hex(),
            "tag_hex": header.tag.hex(),
            "signature_sha256": hashlib.sha256(header.signature).hexdigest(),
            "rsa_prehash_hex": header.rsa_prehash.hex(),
            "rsa_prehash_bytes": len(header.rsa_prehash),
            "aes_key_sha256": hashlib.sha256(header.aes_key).hexdigest(),
        }

        # RSA is required unless the caller explicitly chooses a partial run.
        if skip_signature:
            report["rsa_signature"] = {"status": "skipped_by_config"}
            report["stages"]["certificate_key_derivation"] = {"status": "skipped"}
            report["stages"]["rsa_signature_verify"] = {"status": "skipped"}
        else:
            try:
                if report["rsa_signature"].get("status") == "missing_certificate":
                    raise CdbError("certificate_key_derivation", "Publisher signature verification requires a certificate/tally.")
                if cert_target is not None:
                    certificate = _read_certificate_material(
                        cert_bytes=_validate_input_file(
                            cert_target,
                            ReadLimits(max_input_bytes=CERT_SIZE),
                            stage="certificate_key_derivation",
                        ),
                        tally_bytes=None,
                    )
                elif tally_target is not None:
                    certificate = _read_certificate_material(
                        cert_bytes=None,
                        tally_bytes=_validate_input_file(
                            tally_target,
                            ReadLimits(max_input_bytes=TALLY_SIZE),
                            stage="certificate_key_derivation",
                        ),
                    )
                report["stages"]["certificate_key_derivation"] = {"status": "passed", "certificate_bytes": CERT_SIZE}
                pem = derive_v3_public_key_pem(certificate)
                rsa_result = verify_v3_rsa_signature(pem, header.signature, header.rsa_prehash)
                report["rsa_signature"] = rsa_result
                report["stages"]["rsa_signature_verify"] = {"status": "passed" if rsa_result["status"] == "verified" else "failed"}
                if rsa_result["status"] != "verified":
                    report["first_failed_stage"] = "rsa_signature_verify"
            except CdbError as exc:
                if "requires a certificate" in str(exc):
                    rsa_err_status = "missing_certificate"
                elif exc.stage == "rsa_signature_verify":
                    rsa_err_status = "missing_dependency" if "cryptography" in str(exc) else "failed"
                else:
                    rsa_err_status = "invalid_certificate"
                report["rsa_signature"] = {"status": rsa_err_status}
                report["stages"][exc.stage] = {"status": "failed", "message": str(exc)}
                report["first_failed_stage"] = report.get("first_failed_stage") or exc.stage
            except Exception as exc:
                report["rsa_signature"] = {"status": "invalid_certificate"}
                report["stages"]["certificate_key_derivation"] = {"status": "failed", "message": f"{type(exc).__name__}: {exc}"}
                report["first_failed_stage"] = report.get("first_failed_stage") or "certificate_key_derivation"

        # GCM is evaluated separately so reports can distinguish RSA from AES authentication.
        try:
            plaintext = decrypt_v3_aes_gcm(header)
            report["aes_gcm"] = {"status": "authenticated"}
            report["stages"]["aes_gcm_decrypt"] = {"status": "passed", "plaintext_bytes": len(plaintext)}
        except CdbError as exc:
            report["aes_gcm"] = {"status": "missing_dependency" if "cryptography" in str(exc) else "failed"}
            report["stages"][exc.stage] = {"status": "failed", "message": str(exc)}
            report["first_failed_stage"] = report.get("first_failed_stage") or exc.stage
            raise

        if not skip_signature and report["rsa_signature"].get("status") != "verified":
            raise CdbError("rsa_signature_verify", "Publisher signature was not verified; output promotion is blocked.")

        decoded, payload_info = decode_v3_payload(
            plaintext,
            limits,
            resident_input_bytes=3 * len(raw),  # raw, parsed ciphertext slice, and AESGCM ciphertext+tag working copy
        )
        report["payload"] = payload_info
        report["stages"]["lz4_decompress"] = {"status": "passed"}
        if len(decoded) < len(SQLITE_MAGIC) or decoded[:len(SQLITE_MAGIC)] != SQLITE_MAGIC:
            raise CdbError("sqlite_validation", "Decoded V3 payload is not an SQLite 3 database.")

        fd, stage_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".stage", dir=destination.parent)
        staged_output = Path(stage_name)
        with os.fdopen(fd, "wb") as stream:
            stream.write(decoded)
            stream.flush()
            os.fsync(stream.fileno())
            written_fd_stat = os.fstat(stream.fileno())
        # Windows may finalize write timestamps only after closing the writer.
        written_stat = staged_output.lstat()
        if not os.path.samestat(written_fd_stat, written_stat):
            raise CdbError("output_integrity", "Staged SQLite file replaced after writing.")
        # Validate the staged database first, then hash the exact staged file
        # bytes (not merely the in-memory plaintext) that will be promoted.
        sqlite_summary = validate_obfuscated_sqlite(staged_output, limits)
        report["sqlite"] = sqlite_summary
        report["stages"]["sqlite_validation"] = {"status": "passed", "quick_check": "ok"}
        report["stages"]["sqlite_schema_inventory"] = {"status": "passed", "table_count": sqlite_summary["table_count"]}

        staged_size, output_sha256 = _hash_staged_file(staged_output, limits)
        staged_stat = staged_output.lstat()
        if not _same_file_snapshot(written_stat, staged_stat):
            raise CdbError("output_integrity", "Staged SQLite file changed before hashing completed.")
        if output_sha256 != hashlib.sha256(decoded).hexdigest():
            raise CdbError("output_integrity", "Staged SQLite bytes differ from decoded payload.")
        if staged_size != len(decoded):
            raise CdbError("output_integrity", "Staged output size differs from authenticated decoded payload size.")
        report["output"] = {
            "size_bytes": staged_size,
            "sha256": output_sha256,
            "promoted": False,
            "reused_identical": False,
        }
        if expected_output_sha256 is not None and output_sha256 != expected_output_sha256:
            report["stages"]["output_integrity"] = {"status": "failed", "expected_sha256": expected_output_sha256, "actual_sha256": output_sha256}
            raise CdbError("output_integrity", "Staged SQLite SHA-256 does not match expected output hash.")
        report["stages"]["output_integrity"] = {
            "status": "passed" if expected_output_sha256 is not None else "skipped",
            "expected_sha256": expected_output_sha256,
            "actual_sha256": output_sha256,
        }

        def _check_existing_sqlite_match() -> bool:
            _validate_output_target(
                destination,
                overwrite=False,
                stage="atomic_output_write",
                allow_existing=True,
            )
            existing_stat = destination.lstat()
            if existing_stat.st_size != staged_size:
                raise CdbError(
                    "atomic_output_write",
                    f"Destination SQLite already exists with different size "
                    f"({existing_stat.st_size:,} vs {staged_size:,} bytes); "
                    f"enable overwrite or choose a different path: {destination}.",
                )
            existing_size, existing_sha256 = _hash_staged_file(destination, limits)
            if existing_size != staged_size or existing_sha256 != output_sha256:
                raise CdbError(
                    "atomic_output_write",
                    f"Destination SQLite already exists with different content "
                    f"(existing sha256={existing_sha256[:12]}..., new sha256={output_sha256[:12]}...); "
                    f"enable overwrite or choose a different path: {destination}.",
                )
            return True

        reused_identical = False
        if not overwrite and destination.exists():
            reused_identical = _check_existing_sqlite_match()

        # All content/authentication/SQLite/byte-integrity gates have passed. Only now promote.
        if reused_identical:
            report["output"]["promoted"] = False
            report["output"]["reused_identical"] = True
            report["output"]["path"] = str(destination)
            report["stages"]["atomic_output_write"] = {
                "status": "reused_identical",
                "path": str(destination),
                "sha256": output_sha256,
            }
            report.setdefault("warnings", []).append(
                f"Reused byte-identical existing SQLite output at {destination}."
            )
        else:
            try:
                cleanup_warnings = _atomic_promote(
                    staged_output,
                    destination,
                    overwrite=overwrite,
                    expected_staged_stat=staged_stat,
                )
                staged_output = None
                report["output"]["promoted"] = True
                report["output"]["reused_identical"] = False
                report["output"]["path"] = str(destination)
                atomic_stage: dict[str, Any] = {"status": "passed"}
                if cleanup_warnings:
                    atomic_stage["warnings"] = cleanup_warnings
                    report.setdefault("warnings", []).extend(cleanup_warnings)
                report["stages"]["atomic_output_write"] = atomic_stage
            except FileExistsError:
                if overwrite or not destination.exists():
                    raise
                reused_identical = _check_existing_sqlite_match()
                report["output"]["promoted"] = False
                report["output"]["reused_identical"] = True
                report["output"]["path"] = str(destination)
                report["stages"]["atomic_output_write"] = {
                    "status": "reused_identical",
                    "path": str(destination),
                    "sha256": output_sha256,
                }
                report.setdefault("warnings", []).append(
                    f"Reused byte-identical existing SQLite output at {destination}."
                )
        partial_reasons: list[str] = []
        if skip_signature:
            partial_reasons.append("publisher RSA verification was explicitly skipped")
        if not identity_complete:
            partial_reasons.append("complete source identity (expected size, manifest MD5, and input SHA-256) was not supplied")
        if partial_reasons:
            report["outcome"] = "partial"
            report["message"] = "Payload was extracted and SQLite-validated, but " + " and ".join(partial_reasons) + "."
            report["exit_code"] = 2
        else:
            report["outcome"] = "complete"
            report["message"] = "V3 publisher signature, AES-GCM, payload, SQLite, and complete supplied source-identity checks passed."
            report["exit_code"] = 0

    except CdbError as exc:
        _fail(report, exc.stage, str(exc), code=exc.code)
    except Exception as exc:
        _fail(report, "internal", f"{type(exc).__name__}: {exc}")
    finally:
        if staged_output is not None:
            staged_output.unlink(missing_ok=True)
        if report_target is not None:
            try:
                _write_json_atomic(report_target, report, overwrite=overwrite)
                report["report_path"] = str(report_target)
            except Exception as exc:
                err_msg = f"{type(exc).__name__}: {exc}"
                report["report_write_error"] = err_msg
                report.setdefault("stages", {})["report_write"] = {"status": "failed", "message": err_msg}
                if report.get("outcome") in {"complete", "partial"}:
                    # The validated output is still valid; the machine report is an ancillary failure.
                    report["message"] += " JSON report could not be saved."
    return report


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(64, f"{self.prog}: error: {message}\n")


def build_argument_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(description="Read-only Coneshell V3 CDB inspector")
    parser.add_argument("--input", required=True, help="Local Windows/JP V3 CDB sample")
    parser.add_argument("--output", required=True, help="Destination for validated SQLite output")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--cert", help="Exact 472-byte VFS certificate")
    group.add_argument("--tally", help="Exact 524-byte tally (first 472 bytes used for VFS RSA key derivation)")
    parser.add_argument("--skip-signature", action="store_true", help="Explicitly skip RSA; result is partial and exits 2")
    parser.add_argument("--expected-size", type=int)
    parser.add_argument("--expected-md5")
    parser.add_argument("--expected-sha256")
    parser.add_argument("--expected-output-sha256")
    parser.add_argument("--report")
    parser.add_argument("--overwrite", action="store_true", help="Allow atomic replacement of existing regular destination/report files")
    parser.add_argument("--platform", choices=("Windows", "Android", "iOS"))
    parser.add_argument("--truth-version")
    parser.add_argument("--manifest-name")
    parser.add_argument("--raw-path")
    parser.add_argument("--pool-token", help="CDN URL token only; never used as a content digest")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_argument_parser()
    args = parser.parse_args(argv)
    provenance = {
        "platform": args.platform,
        "truth_version": args.truth_version,
        "manifest_name": args.manifest_name,
        "raw_path": args.raw_path,
        "pool_token": args.pool_token,
    }
    report = inspect_cdb_v3(
        args.input,
        args.output,
        certificate_path=args.cert,
        tally_path=args.tally,
        skip_signature=args.skip_signature,
        report_path=args.report,
        overwrite=args.overwrite,
        expected_size=args.expected_size,
        expected_md5=args.expected_md5,
        expected_sha256=args.expected_sha256,
        expected_output_sha256=args.expected_output_sha256,
        provenance=provenance,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report.get("report_write_error"):
        print(f"Warning: JSON report could not be saved: {report['report_write_error']}", file=sys.stderr)
    return int(report.get("exit_code", 1))


if __name__ == "__main__":
    raise SystemExit(main())

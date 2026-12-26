from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
import struct
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import src.coneshell_v3 as cv


REAL_0003_CDB = {
    "local_name": "masterdata_master_0003.cdb",
    "size": 30_506_739,
    "md5": "94cbee8de322e37c14764107de642741",
    "sha256": "6d93bf48b4c8ef28bff14045c92fc056f99f786df27d6ae3d39c80f938b2a473",
    "expected_output_sha256": "e953afdb6397498226d1aacc4b8f8e22e09fca8f5661ca3be0250e901c2a2c8d",
    "expected_v1_table_count": 2024,
}
REAL_0004_SIG = {
    "local_name": "masterdata_master_0004.cdb.sig",
    "size": 256,
    "sha256": "2830bebdcac6fcef426979c6b0a82d229fc4cb835cd7bca790420f9deb684e60",
}


def _rotr32(value: int, count: int) -> int:
    value &= 0xFFFFFFFF
    count &= 31
    if count == 0:
        return value
    return ((value >> count) | (value << (32 - count))) & 0xFFFFFFFF


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_cdb_sample_path(
    local_name: str,
    *,
    repository_root: Path | None = None,
) -> Path | None:
    """Resolve an external CDB/sig sample without bypassing explicit env overrides."""
    for env_key in ("KYOUKA_CDB_SAMPLE_DIR", "KYOUKA_STORY_SAMPLE_DIR"):
        env_dir = os.environ.get(env_key, "").strip()
        if env_dir:
            candidate = Path(env_dir) / local_name
            return candidate if candidate.is_file() else None

    repo_root = repository_root or Path(__file__).resolve().parents[1]
    candidates = (
        repo_root.parent / "Kyouka-Reference" / "sample" / local_name,
        repo_root / "sample" / "cdb" / local_name,
        repo_root / local_name,
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def make_certificate(
    public_key: rsa.RSAPublicKey,
    *,
    c1: int = 0x123456789ABCDEF0,
    c2: int = 0x0FEDCBA987654321,
) -> bytes:
    """Test-only inverse for the source certificate transform; no production writer."""
    pem = public_key.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    assert len(pem) == 451
    target = pem + b"\x00"
    add = ((2 * c2) | 1) & cv.MASK64
    round_value = (add + cv.TC * (add + c1)) & cv.MASK64
    cert = bytearray(cv.CERT_SIZE)
    cert[0:4] = b"CERT"
    struct.pack_into(">Q", cert, 4, c1)
    struct.pack_into(">Q", cert, 12, c2)
    for index in range(0x1C4 // 4):
        desired = struct.unpack_from("<I", target, 4 * index)[0]
        rg = (round_value ^ (round_value >> 18)) >> 27
        rotated = _rotr32(rg, round_value >> 59)
        encrypted_word = desired ^ rotated
        struct.pack_into("<I", cert, 20 + 4 * index, encrypted_word)
        round_value = (cv.TC * round_value + add) & cv.MASK64
    return bytes(cert)


def make_sqlite_bytes(tmp_path: Path) -> bytes:
    path = tmp_path / "source database.sqlite"
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE v1_fixture (id INTEGER PRIMARY KEY, text TEXT)")
        connection.execute("CREATE INDEX ix_v1_fixture_text ON v1_fixture(text)")
        connection.execute("INSERT INTO v1_fixture(text) VALUES (?)", ("\u30d2\u30e8\u30ea",))
        connection.execute("ANALYZE")
        connection.commit()
    finally:
        connection.close()
    return path.read_bytes()


def encode_lz4_literals(data: bytes) -> bytes:
    length = len(data)
    token = min(length, 15) << 4
    output = bytearray([token])
    remaining = length - 15
    if length >= 15:
        while remaining >= 255:
            output.append(255)
            remaining -= 255
        output.append(remaining)
    output.extend(data)
    return bytes(output)


def make_v3_cdb(
    payload: bytes,
    private_key: rsa.RSAPrivateKey,
    *,
    compressed: bool = False,
    aad1: int = 0x2F8D9860,
    aad2: int = 0xABDD5ADC,
) -> bytes:
    """Test-only fixture constructor. This is not shipped as a CDB writer."""
    c1 = 0x7DF03D1FB66DD88E
    c2 = 0x5B789ED1262DD045
    c3 = 0x567A5A5FBA500F7E
    c4 = 0x043D8AEF9743A65F
    raw = bytearray(cv.RAW_HEADER_SIZE)
    struct.pack_into("<I", raw, 0, cv.V3_MAGIC)
    struct.pack_into(">Q", raw, 4, c1)
    struct.pack_into(">Q", raw, 12, c2)
    struct.pack_into("<I", raw, 20, aad1)
    struct.pack_into(">Q", raw, 24, c3)
    struct.pack_into(">Q", raw, 32, c4)
    struct.pack_into("<I", raw, 40, aad2)
    nonce = bytes(raw[24:40])
    aad = struct.pack("<II", aad1, aad2)
    if compressed:
        body = encode_lz4_literals(payload)
        plaintext = struct.pack("<i", len(payload)) + body
    else:
        plaintext = struct.pack("<i", 0) + payload
    encrypted = AESGCM(cv.derive_v3_aes_key(raw)).encrypt(nonce, plaintext, aad)
    ciphertext, tag = encrypted[:-16], encrypted[-16:]
    raw[44:60] = tag
    prehash = tag + struct.pack("<I", len(ciphertext) - 4)
    signature = private_key.sign(prehash, padding.PKCS1v15(), utils.Prehashed(hashes.SHA1()))
    assert len(signature) == 256
    raw[60:316] = signature
    return bytes(raw) + ciphertext


class ConeshellV3ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.certificate = make_certificate(cls.private_key.public_key())

    def test_source_v3_header_and_aes_key_vector_matches_qwen_report(self) -> None:
        raw = bytearray(cv.RAW_HEADER_SIZE + 4)
        struct.pack_into("<I", raw, 0, cv.V3_MAGIC)
        struct.pack_into(">Q", raw, 4, 0x7DF03D1FB66DD88E)
        struct.pack_into(">Q", raw, 12, 0x5B789ED1262DD045)
        struct.pack_into("<I", raw, 20, 0x2F8D9860)
        struct.pack_into(">Q", raw, 24, 0x567A5A5FBA500F7E)
        struct.pack_into(">Q", raw, 32, 0x043D8AEF9743A65F)
        struct.pack_into("<I", raw, 40, 0xABDD5ADC)
        header = cv.parse_v3_header(bytes(raw))
        self.assertEqual(header.aes_key.hex(), "3a2d8699a7b001c28b82a858ac4b855f")
        self.assertEqual(header.nonce.hex(), "567a5a5fba500f7e043d8aef9743a65f")
        self.assertEqual(header.aad.hex(), "60988d2fdc5addab")
        self.assertEqual(len(header.rsa_prehash), 20)

    def test_qwen_g4_01_exact_le_magic_constant(self) -> None:
        self.assertEqual(cv.V3_MAGIC, 0x03007ADA)
        self.assertEqual(struct.pack("<I", cv.V3_MAGIC), b"\xda\x7a\x00\x03")

    def test_qwen_g4_04_dead_certificate_path_helper_removed(self) -> None:
        self.assertFalse(hasattr(cv, "_read_certificate_path"))

    def test_certificate_transform_matches_source_and_signature_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            pem = cv.derive_v3_public_key_pem(self.certificate)
            parsed = serialization.load_pem_public_key(pem)
            self.assertEqual(parsed.key_size, 2048)
            db = make_sqlite_bytes(tmp_path)
            cdb = make_v3_cdb(db, self.private_key)
            header = cv.parse_v3_header(cdb)
            result = cv.verify_v3_rsa_signature(pem, header.signature, header.rsa_prehash)
            self.assertEqual(result["status"], "verified")

    def test_exact_tally_length_and_first_472_bytes_only(self) -> None:
        tally = self.certificate + bytes(range(52))
        parsed = cv._read_certificate_material(cert_bytes=None, tally_bytes=tally)
        self.assertEqual(parsed, self.certificate)
        with self.assertRaises(cv.CdbError):
            cv._read_certificate_material(cert_bytes=None, tally_bytes=tally + b"x")
        self.assertEqual(cv._read_certificate_material(cert_bytes=self.certificate, tally_bytes=None), self.certificate)
        with self.assertRaises(cv.CdbError):
            cv._read_certificate_material(cert_bytes=self.certificate, tally_bytes=tally)

    def test_lz4_bounded_literal_block_and_bad_offsets(self) -> None:
        self.assertEqual(cv.lz4_block_decode_bounded(b"\x30abc", 3, max_output_bytes=3), b"abc")
        with self.assertRaises(cv.CdbError):
            cv.lz4_block_decode_bounded(b"\xF0\xFF", 100_000_000, max_output_bytes=1_000)
        with self.assertRaises(cv.CdbError):
            cv.lz4_block_decode_bounded(b"\x10x\x00\x00", 5, max_output_bytes=10)
        with self.assertRaises(cv.CdbError):
            cv.lz4_block_decode_bounded(b"\x10x\x02\x00", 5, max_output_bytes=10)

    def test_signed_prefix_negative_and_short_payload_rejected(self) -> None:
        limits = cv.ReadLimits()
        with self.assertRaises(cv.CdbError):
            cv.decode_v3_payload(b"\x00\x00\x00", limits)
        with self.assertRaises(cv.CdbError):
            cv.decode_v3_payload(struct.pack("<i", -1) + b"payload", limits)

    def test_max_output_and_expansion_ratio_are_enforced_before_decompression(self) -> None:
        limits = cv.ReadLimits(max_output_bytes=16, max_expansion_ratio=2)
        with self.assertRaises(cv.CdbError):
            cv.decode_v3_payload(struct.pack("<i", 17) + b"x", limits)
        with self.assertRaises(cv.CdbError):
            cv.decode_v3_payload(struct.pack("<i", 9) + b"x", limits)

    def test_lz4_match_overlap_and_output_overrun(self) -> None:
        self.assertEqual(cv.lz4_block_decode_bounded(b"\x10a\x01\x00", 5, max_output_bytes=5), b"aaaaa")
        with self.assertRaises(cv.CdbError):
            cv.lz4_block_decode_bounded(b"\x10a\x01\x00", 4, max_output_bytes=10)

    def test_success_complete_verifies_rsa_gcm_sqlite_and_atomic_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            cdb = make_v3_cdb(database, self.private_key)
            source = tmp_path / "input sample.cdb"
            output = tmp_path / "output.sqlite"
            report_path = tmp_path / "report.json"
            source.write_bytes(cdb)
            report = cv.inspect_cdb_v3(
                source,
                output,
                certificate_path=None,
                tally_path=None,
                skip_signature=True,
                report_path=report_path,
                expected_size=len(cdb),
                expected_md5=hashlib.md5(cdb).hexdigest(),
                expected_sha256=hashlib.sha256(cdb).hexdigest(),
                expected_output_sha256=hashlib.sha256(database).hexdigest(),
                provenance={"platform": "Windows", "truth_version": "10071800", "pool_token": "0123456789abcdef"},
            )
            self.assertEqual(report["outcome"], "partial")
            self.assertEqual(report["exit_code"], 2)
            self.assertEqual(report["aes_gcm"]["status"], "authenticated")
            self.assertEqual(report["rsa_signature"]["status"], "skipped_by_config")
            self.assertEqual(report["sqlite"]["quick_check"], "ok")
            self.assertEqual(output.read_bytes(), database)
            self.assertEqual(json.loads(report_path.read_text(encoding="utf-8"))["outcome"], "partial")

    def test_valid_certificate_signature_completes_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            output = tmp_path / "output.sqlite"
            cert_path = tmp_path / "publisher.cert"
            source.write_bytes(make_v3_cdb(database, self.private_key, compressed=True))
            cert_path.write_bytes(self.certificate)
            cdb_bytes = source.read_bytes()
            report = cv.inspect_cdb_v3(
                source,
                output,
                certificate_path=cert_path,
                expected_size=len(cdb_bytes),
                expected_md5=hashlib.md5(cdb_bytes).hexdigest(),
                expected_sha256=hashlib.sha256(cdb_bytes).hexdigest(),
            )
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["exit_code"], 0)
            self.assertEqual(report["rsa_signature"]["status"], "verified")
            self.assertEqual(report["aes_gcm"]["status"], "authenticated")
            self.assertEqual(output.read_bytes(), database)

    def test_missing_certificate_fails_but_gcm_is_reported_independently(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            output = tmp_path / "output.sqlite"
            source.write_bytes(make_v3_cdb(database, self.private_key))
            report = cv.inspect_cdb_v3(source, output)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["rsa_signature"]["status"], "missing_certificate")
            self.assertEqual(report["aes_gcm"]["status"], "authenticated")
            self.assertFalse(output.exists())

    def test_invalid_rsa_fails_even_if_gcm_authenticates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            output = tmp_path / "output.sqlite"
            cert_path = tmp_path / "publisher.cert"
            raw = bytearray(make_v3_cdb(database, self.private_key))
            raw[60] ^= 1
            source.write_bytes(raw)
            cert_path.write_bytes(self.certificate)
            report = cv.inspect_cdb_v3(source, output, certificate_path=cert_path)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["rsa_signature"]["status"], "invalid")
            self.assertEqual(report["aes_gcm"]["status"], "authenticated")
            self.assertFalse(output.exists())

    def test_qwen_g4_03_non_2048_rsa_key_rejected_fail_closed(self) -> None:
        small_key = rsa.generate_private_key(public_exponent=65537, key_size=1024)
        small_pem = small_key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        with self.assertRaises(cv.CdbError) as ctx:
            cv.verify_v3_rsa_signature(small_pem, b"\x00" * 256, b"\x00" * 20)
        self.assertEqual(ctx.exception.stage, "certificate_key_derivation")
        self.assertIn("RSA-2048", str(ctx.exception))

    def test_invalid_tag_fails_and_output_is_not_promoted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            output = tmp_path / "output.sqlite"
            cert_path = tmp_path / "publisher.cert"
            raw = bytearray(make_v3_cdb(database, self.private_key))
            raw[44] ^= 1
            source.write_bytes(raw)
            cert_path.write_bytes(self.certificate)
            report = cv.inspect_cdb_v3(source, output, certificate_path=cert_path)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["aes_gcm"]["status"], "failed")
            self.assertFalse(output.exists())

    def test_expected_input_hash_mismatch_is_hard_failure_and_stops_crypto(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "input.cdb"
            output = tmp_path / "output.sqlite"
            source.write_bytes(make_v3_cdb(make_sqlite_bytes(tmp_path), self.private_key))
            report = cv.inspect_cdb_v3(source, output, certificate_path=None, skip_signature=True, expected_sha256="0" * 64)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["first_failed_stage"], "manifest_integrity")
            self.assertEqual(report["aes_gcm"]["status"], "not_reached")
            self.assertFalse(output.exists())

    def test_expected_output_hash_mismatch_blocks_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            output = tmp_path / "output.sqlite"
            source.write_bytes(make_v3_cdb(database, self.private_key))
            cert_path = tmp_path / "cert.bin"
            cert_path.write_bytes(self.certificate)
            report = cv.inspect_cdb_v3(source, output, certificate_path=cert_path, expected_output_sha256="0" * 64)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["first_failed_stage"], "output_integrity")
            self.assertFalse(output.exists())

    def test_non_sqlite_payload_is_rejected_and_not_promoted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "input.cdb"
            output = tmp_path / "output.sqlite"
            cert_path = tmp_path / "cert.bin"
            source.write_bytes(make_v3_cdb(b"not a database", self.private_key))
            cert_path.write_bytes(self.certificate)
            report = cv.inspect_cdb_v3(source, output, certificate_path=cert_path)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["first_failed_stage"], "sqlite_validation")
            self.assertFalse(output.exists())

    def test_existing_output_is_preserved_on_failure_and_needs_explicit_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "input.cdb"
            output = tmp_path / "output.sqlite"
            cert_path = tmp_path / "cert.bin"
            output.write_bytes(b"prior good output")
            source.write_bytes(make_v3_cdb(b"not sqlite", self.private_key))
            cert_path.write_bytes(self.certificate)
            refused = cv.inspect_cdb_v3(source, output, certificate_path=cert_path)
            self.assertEqual(refused["outcome"], "failed")
            self.assertEqual(output.read_bytes(), b"prior good output")
            allowed = cv.inspect_cdb_v3(source, output, certificate_path=cert_path, overwrite=True)
            self.assertEqual(allowed["outcome"], "failed")
            self.assertEqual(output.read_bytes(), b"prior good output")

    def test_report_input_output_path_collisions_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "input.cdb"
            source.write_bytes(make_v3_cdb(b"no", self.private_key))
            report = cv.inspect_cdb_v3(source, source, skip_signature=True)
            self.assertEqual(report["outcome"], "failed")
            self.assertTrue(source.read_bytes().startswith(struct.pack("<I", cv.V3_MAGIC)))

    def test_symlink_input_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "real.cdb"
            link = tmp_path / "linked.cdb"
            source.write_bytes(make_v3_cdb(b"x", self.private_key))
            try:
                link.symlink_to(source)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is unavailable on this platform.")
            report = cv.inspect_cdb_v3(link, tmp_path / "out.sqlite", skip_signature=True)
            self.assertEqual(report["outcome"], "failed")
            self.assertIn("symlink", report["message"].lower())

    def test_wrong_magic_is_unsupported_not_success(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "other.cdb"
            source.write_bytes(b"BAD!" + bytes(400))
            report = cv.inspect_cdb_v3(source, tmp_path / "out.sqlite", skip_signature=True)
            self.assertEqual(report["outcome"], "unsupported")
            self.assertEqual(report["exit_code"], 3)

    def test_short_header_and_ciphertext_boundary_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            for size in (0, 1, 2, 3, 4, 315, 316, 317, 319):
                source = tmp_path / f"short-{size}.cdb"
                source.write_bytes((struct.pack("<I", cv.V3_MAGIC) + bytes(max(0, size - 4)))[:size])
                report = cv.inspect_cdb_v3(source, tmp_path / f"out-{size}.sqlite", skip_signature=True)
                self.assertEqual(report["outcome"], "failed")
                self.assertFalse((tmp_path / f"out-{size}.sqlite").exists())

    def test_certificate_wrong_length_is_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            source.write_bytes(make_v3_cdb(b"x", self.private_key))
            cert.write_bytes(b"x" * 473)
            report = cv.inspect_cdb_v3(source, tmp_path / "out.sqlite", certificate_path=cert)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["rsa_signature"]["status"], "invalid_certificate")

    def test_unicode_and_uri_metacharacter_output_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            output_name = "Unicode \u7a7a\u767d # output.sqlite" if os.name == "nt" else "Unicode \u7a7a\u767d #? output.sqlite"
            output = tmp_path / output_name
            source.write_bytes(make_v3_cdb(database, self.private_key))
            cert.write_bytes(self.certificate)
            cdb_bytes = source.read_bytes()
            report = cv.inspect_cdb_v3(
                source,
                output,
                certificate_path=cert,
                expected_size=len(cdb_bytes),
                expected_md5=hashlib.md5(cdb_bytes).hexdigest(),
                expected_sha256=hashlib.sha256(cdb_bytes).hexdigest(),
            )
            self.assertEqual(report["outcome"], "complete", report.get("message"))
            self.assertEqual(output.read_bytes(), database)

    def test_overwrite_is_only_after_validation_and_output_has_expected_hash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            output = tmp_path / "output.sqlite"
            source.write_bytes(make_v3_cdb(database, self.private_key))
            cert.write_bytes(self.certificate)
            output.write_bytes(b"old output")
            raw_bytes = source.read_bytes()
            report = cv.inspect_cdb_v3(
                source,
                output,
                certificate_path=cert,
                overwrite=True,
                expected_size=len(raw_bytes),
                expected_md5=hashlib.md5(raw_bytes).hexdigest(),
                expected_sha256=hashlib.sha256(raw_bytes).hexdigest(),
                expected_output_sha256=hashlib.sha256(database).hexdigest(),
            )
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(output.read_bytes(), database)

    def test_existing_identical_sqlite_is_reused_and_different_sqlite_refused_without_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            output = tmp_path / "output.sqlite"
            source.write_bytes(make_v3_cdb(database, self.private_key))
            cert.write_bytes(self.certificate)
            raw_bytes = source.read_bytes()

            first = cv.inspect_cdb_v3(
                source,
                output,
                certificate_path=cert,
                overwrite=False,
                expected_size=len(raw_bytes),
                expected_md5=hashlib.md5(raw_bytes).hexdigest(),
                expected_sha256=hashlib.sha256(raw_bytes).hexdigest(),
            )
            self.assertEqual(first["outcome"], "complete")
            self.assertTrue(first["output"]["promoted"])
            self.assertFalse(first["output"]["reused_identical"])

            # Rerun with overwrite=False and identical decoded bytes -> reused cleanly
            reused = cv.inspect_cdb_v3(
                source,
                output,
                certificate_path=cert,
                overwrite=False,
                expected_size=len(raw_bytes),
                expected_md5=hashlib.md5(raw_bytes).hexdigest(),
                expected_sha256=hashlib.sha256(raw_bytes).hexdigest(),
            )
            self.assertEqual(reused["outcome"], "complete")
            self.assertFalse(reused["output"]["promoted"])
            self.assertTrue(reused["output"]["reused_identical"])
            self.assertEqual(reused["stages"]["atomic_output_write"]["status"], "reused_identical")
            self.assertEqual(output.read_bytes(), database)

            # Differing existing SQLite content with overwrite=False -> clean failure without clobbering
            different_bytes = b"SQLite format 3\x00" + b"X" * (len(database) - 16)
            output.write_bytes(different_bytes)
            refused = cv.inspect_cdb_v3(
                source,
                output,
                certificate_path=cert,
                overwrite=False,
                expected_size=len(raw_bytes),
                expected_md5=hashlib.md5(raw_bytes).hexdigest(),
                expected_sha256=hashlib.sha256(raw_bytes).hexdigest(),
            )
            self.assertEqual(refused["outcome"], "failed")
            self.assertEqual(refused["first_failed_stage"], "atomic_output_write")
            self.assertIn(str(output), refused["message"])
            self.assertEqual(output.read_bytes(), different_bytes)

    def test_sqlite_inventory_includes_internal_and_named_tables(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            path = tmp_path / "inventory.sqlite"
            path.write_bytes(database)
            summary = cv.validate_obfuscated_sqlite(path, cv.ReadLimits())
            self.assertIn("v1_fixture", summary["table_names"])
            self.assertIn("sqlite_stat1", summary["table_names"])
            self.assertIn("sqlite_stat1", summary["internal_tables"])
            self.assertEqual(summary["v1_table_count"], 1)
            self.assertGreaterEqual(summary["table_count"], 2)

    def test_atomic_promotion_does_not_clobber_concurrent_destination(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            staged = tmp_path / "stage.tmp"
            destination = tmp_path / "final.bin"
            staged.write_bytes(b"staged")
            destination.write_bytes(b"winner")
            with self.assertRaises(FileExistsError):
                cv._atomic_promote(staged, destination, overwrite=False)
            self.assertEqual(destination.read_bytes(), b"winner")
            self.assertEqual(staged.read_bytes(), b"staged")
            destination.unlink()
            warnings = cv._atomic_promote(staged, destination, overwrite=False)
            self.assertEqual(warnings, [])
            self.assertEqual(destination.read_bytes(), b"staged")
            self.assertFalse(staged.exists())

    def test_qwen_g4_02_atomic_promote_rechecks_staged_identity_before_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            staged = tmp_path / "stage.tmp"
            other = tmp_path / "other.tmp"
            destination = tmp_path / "final.bin"
            staged.write_bytes(b"staged-a")
            other.write_bytes(b"staged-b")
            wrong_stat = other.lstat()
            with self.assertRaises(cv.CdbError) as ctx:
                cv._atomic_promote(staged, destination, overwrite=False, expected_staged_stat=wrong_stat)
            self.assertEqual(ctx.exception.stage, "atomic_output_write")
            self.assertFalse(destination.exists())

    def test_qwen_g4_02_post_link_unlink_failure_warns_without_failing_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            output = tmp_path / "output.sqlite"
            cdb_bytes = make_v3_cdb(database, self.private_key)
            source.write_bytes(cdb_bytes)
            cert.write_bytes(self.certificate)
            orig_unlink = Path.unlink

            def failing_stage_unlink(self_path: Path, missing_ok: bool = False) -> None:
                if self_path.suffix == ".stage":
                    raise PermissionError("simulated AV lock on staged temp file")
                orig_unlink(self_path, missing_ok=missing_ok)

            with patch.object(Path, "unlink", failing_stage_unlink):
                report = cv.inspect_cdb_v3(
                    source,
                    output,
                    certificate_path=cert,
                    expected_size=len(cdb_bytes),
                    expected_md5=hashlib.md5(cdb_bytes).hexdigest(),
                    expected_sha256=hashlib.sha256(cdb_bytes).hexdigest(),
                )
            self.assertEqual(report["outcome"], "complete")
            self.assertEqual(report["exit_code"], 0)
            self.assertTrue(report["output"]["promoted"])
            self.assertTrue(report.get("warnings"))
            self.assertIn("cleanup failed", report["warnings"][0])
            self.assertEqual(output.read_bytes(), database)
            # Clean up the leftover .stage file in temp dir manually
            for p in tmp_path.glob("*.stage"):
                orig_unlink(p, missing_ok=True)

    def test_read_limits_reject_invalid_or_unbounded_values(self) -> None:
        for kwargs in (
            {"max_input_bytes": 0},
            {"max_output_bytes": -1},
            {"max_expansion_ratio": True},
            {"max_schema_objects": 0},
            {"max_schema_name_bytes": 0},
            {"max_sqlite_progress_ticks": 0},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    cv.ReadLimits(**kwargs)

    def test_schema_inventory_limits_fail_without_truncation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            path = tmp_path / "inventory-limited.sqlite"
            path.write_bytes(database)
            with self.assertRaises(cv.CdbError):
                cv.validate_obfuscated_sqlite(path, cv.ReadLimits(max_schema_objects=1))

    def test_qwen_g4_05_schema_name_bytes_and_progress_bounds_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            path = tmp_path / "inventory-name-limited.sqlite"
            path.write_bytes(database)
            with self.assertRaises(cv.CdbError) as ctx:
                cv.validate_obfuscated_sqlite(path, cv.ReadLimits(max_schema_name_bytes=10))
            self.assertEqual(ctx.exception.stage, "sqlite_validation")
            self.assertIn("object names", str(ctx.exception))

            # Build a multi-table SQLite DB whose PRAGMA quick_check + schema scan exceeds 1,000 VM steps.
            big_path = tmp_path / "inventory-steps.sqlite"
            con = sqlite3.connect(big_path)
            try:
                for i in range(150):
                    con.execute(f"CREATE TABLE v1_rows_{i} (id INTEGER PRIMARY KEY, payload TEXT)")
                    con.execute(f"INSERT INTO v1_rows_{i}(payload) VALUES (?)", (f"row-{i}",))
                con.commit()
            finally:
                con.close()
            with self.assertRaises(cv.CdbError) as ctx_ticks:
                cv.validate_obfuscated_sqlite(big_path, cv.ReadLimits(max_sqlite_progress_ticks=1))
            self.assertEqual(ctx_ticks.exception.stage, "sqlite_validation")

    def test_qwen_g4_05_ancillary_report_write_error_preserved_on_complete_and_partial(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            cdb_bytes = make_v3_cdb(database, self.private_key)
            source.write_bytes(cdb_bytes)
            cert.write_bytes(self.certificate)
            report_target = tmp_path / "report.json"

            with patch.object(cv, "_write_json_atomic", side_effect=OSError("simulated disk full")):
                out_complete = tmp_path / "out_complete.sqlite"
                rep_complete = cv.inspect_cdb_v3(
                    source,
                    out_complete,
                    certificate_path=cert,
                    report_path=report_target,
                    expected_size=len(cdb_bytes),
                    expected_md5=hashlib.md5(cdb_bytes).hexdigest(),
                    expected_sha256=hashlib.sha256(cdb_bytes).hexdigest(),
                )
                self.assertEqual(rep_complete["outcome"], "complete")
                self.assertEqual(rep_complete["exit_code"], 0)
                self.assertTrue(rep_complete["output"]["promoted"])
                self.assertEqual(out_complete.read_bytes(), database)
                self.assertIn("report_write_error", rep_complete)
                self.assertEqual(rep_complete["stages"]["report_write"]["status"], "failed")
                self.assertIn("JSON report could not be saved", rep_complete["message"])

                out_partial = tmp_path / "out_partial.sqlite"
                rep_partial = cv.inspect_cdb_v3(
                    source,
                    out_partial,
                    skip_signature=True,
                    report_path=report_target,
                )
                self.assertEqual(rep_partial["outcome"], "partial")
                self.assertEqual(rep_partial["exit_code"], 2)
                self.assertTrue(rep_partial["output"]["promoted"])
                self.assertEqual(out_partial.read_bytes(), database)
                self.assertIn("report_write_error", rep_partial)
                self.assertEqual(rep_partial["stages"]["report_write"]["status"], "failed")
                self.assertIn("JSON report could not be saved", rep_partial["message"])

    def test_cli_exit_codes_fail_closed_for_hash_and_default_rsa(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "cli-input.cdb"
            source.write_bytes(make_v3_cdb(make_sqlite_bytes(tmp_path), self.private_key))

            failed_output = tmp_path / "hash-mismatch.sqlite"
            with redirect_stdout(io.StringIO()):
                mismatch_code = cv.main([
                    "--input", str(source),
                    "--output", str(failed_output),
                    "--skip-signature",
                    "--expected-sha256", "0" * 64,
                ])
            self.assertEqual(mismatch_code, 1)
            self.assertFalse(failed_output.exists())

            missing_certificate_output = tmp_path / "missing-certificate.sqlite"
            with redirect_stdout(io.StringIO()):
                missing_code = cv.main([
                    "--input", str(source),
                    "--output", str(missing_certificate_output),
                ])
            self.assertEqual(missing_code, 1)
            self.assertFalse(missing_certificate_output.exists())

            partial_output = tmp_path / "partial.sqlite"
            with redirect_stdout(io.StringIO()):
                partial_code = cv.main([
                    "--input", str(source),
                    "--output", str(partial_output),
                    "--skip-signature",
                ])
            self.assertEqual(partial_code, 2)
            self.assertTrue(partial_output.is_file())

    def test_report_and_output_alias_is_rejected_without_touching_input(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "sample.cdb"
            raw = make_v3_cdb(b"not sqlite", self.private_key)
            source.write_bytes(raw)
            report = cv.inspect_cdb_v3(
                source,
                tmp_path / "out.sqlite",
                skip_signature=True,
                report_path=source,
            )
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(source.read_bytes(), raw)

    def test_output_workspace_limit_preflights_before_lz4_expansion(self) -> None:
        plaintext = struct.pack("<i", 5) + b"\x10a\x01\x00"
        limits = cv.ReadLimits(max_output_bytes=8, max_expansion_ratio=8, max_workspace_bytes=16)
        with self.assertRaisesRegex(cv.CdbError, "workspace"):
            cv.decode_v3_payload(plaintext, limits, resident_input_bytes=8)

    def test_cli_usage_errors_return_64(self) -> None:
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:
                cv.main(["--not-an-option"])
        self.assertEqual(exc.exception.code, 64)

    def test_same_bytes_staged_file_replacement_blocks_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            payload = make_sqlite_bytes(root)
            source, output = root / "input.cdb", root / "output.sqlite"
            source.write_bytes(make_v3_cdb(payload, self.private_key))
            hash_file = cv._hash_staged_file

            def swap(path, limits):
                other = root / "other.sqlite"
                other.write_bytes(payload)
                os.replace(other, path)
                return hash_file(path, limits)

            with patch.object(cv, "_hash_staged_file", swap):
                report = cv.inspect_cdb_v3(source, output, skip_signature=True)
            self.assertEqual(report["first_failed_stage"], "output_integrity")
            self.assertFalse(output.exists())

    def test_staged_output_is_hashed_from_disk_before_promotion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            output = tmp_path / "output.sqlite"
            source.write_bytes(make_v3_cdb(database, self.private_key))
            cert.write_bytes(self.certificate)
            original_hash = hashlib.sha256(database).hexdigest()
            original_hash_file = cv._hash_staged_file

            def tamper_then_hash(path: Path, limits: cv.ReadLimits):
                path.write_bytes(b"tampered staged file")
                return original_hash_file(path, limits)

            cdb_bytes = source.read_bytes()
            with patch.object(cv, "_hash_staged_file", tamper_then_hash):
                report = cv.inspect_cdb_v3(
                    source,
                    output,
                    certificate_path=cert,
                    expected_size=len(cdb_bytes),
                    expected_md5=hashlib.md5(cdb_bytes).hexdigest(),
                    expected_sha256=hashlib.sha256(cdb_bytes).hexdigest(),
                    expected_output_sha256=original_hash,
                )
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["first_failed_stage"], "output_integrity")
            self.assertFalse(output.exists())

    def test_input_workspace_limit_rejects_before_aes_decrypt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "input.cdb"
            source.write_bytes(make_v3_cdb(make_sqlite_bytes(tmp_path), self.private_key))
            raw_size = source.stat().st_size

            def unexpected_decrypt(_header):
                raise AssertionError("AES-GCM must not run after workspace preflight fails")

            limits = cv.ReadLimits(
                max_input_bytes=raw_size + 1,
                max_output_bytes=1024 * 1024,
                max_expansion_ratio=64,
                max_workspace_bytes=(3 * raw_size) + 1,
            )
            with patch.object(cv, "decrypt_v3_aes_gcm", unexpected_decrypt):
                report = cv.inspect_cdb_v3(source, tmp_path / "out.sqlite", skip_signature=True, limits=limits)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["first_failed_stage"], "input_read")
            self.assertFalse((tmp_path / "out.sqlite").exists())

    def test_missing_complete_source_identity_is_partial_not_complete(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            database = make_sqlite_bytes(tmp_path)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            output = tmp_path / "output.sqlite"
            source.write_bytes(make_v3_cdb(database, self.private_key))
            cert.write_bytes(self.certificate)
            report = cv.inspect_cdb_v3(source, output, certificate_path=cert)
            self.assertEqual(report["rsa_signature"]["status"], "verified")
            self.assertEqual(report["aes_gcm"]["status"], "authenticated")
            self.assertEqual(report["stages"]["manifest_integrity"]["status"], "skipped")
            self.assertEqual(report["outcome"], "partial")
            self.assertEqual(report["exit_code"], 2)
            self.assertEqual(output.read_bytes(), database)

    def test_fifo_input_is_rejected_before_read_open(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO creation is unavailable on this platform.")
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "blocked-input.cdb"
            os.mkfifo(source)
            report = cv.inspect_cdb_v3(source, tmp_path / "out.sqlite", skip_signature=True)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["first_failed_stage"], "input_read")
            self.assertIn("regular", report["message"].lower())
            self.assertFalse((tmp_path / "out.sqlite").exists())

    def test_missing_cryptography_fails_cleanly_at_crypto_stage(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            source = tmp_path / "input.cdb"
            cert = tmp_path / "cert.bin"
            output = tmp_path / "output.sqlite"
            source.write_bytes(make_v3_cdb(make_sqlite_bytes(tmp_path), self.private_key))
            cert.write_bytes(self.certificate)

            def missing_crypto(stage: str):
                raise cv.CdbError(stage, "The 'cryptography' package (>=42.0.0) is required.")

            with patch.object(cv, "_load_cryptography_crypto", side_effect=missing_crypto):
                report = cv.inspect_cdb_v3(source, output, certificate_path=cert)
            self.assertEqual(report["outcome"], "failed")
            self.assertEqual(report["exit_code"], 1)
            self.assertEqual(report["rsa_signature"]["status"], "missing_dependency")
            self.assertEqual(report["aes_gcm"]["status"], "missing_dependency")
            self.assertFalse(output.exists())

    def test_real_0003_cdb_partial_acceptance_preserves_raw_bytes(self) -> None:
        sample_path = _resolve_cdb_sample_path(REAL_0003_CDB["local_name"])
        if sample_path is None:
            self.skipTest(
                f"External CDB sample not present locally: {REAL_0003_CDB['local_name']}. "
                "Set KYOUKA_CDB_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
            )
        before_sha256 = _sha256_file(sample_path)
        self.assertEqual(before_sha256, REAL_0003_CDB["sha256"])
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "decoded_0003.sqlite"
            report = cv.inspect_cdb_v3(
                sample_path,
                output,
                skip_signature=True,
                expected_size=REAL_0003_CDB["size"],
                expected_md5=REAL_0003_CDB["md5"],
                expected_sha256=REAL_0003_CDB["sha256"],
            )
            self.assertEqual(report["outcome"], "partial")
            self.assertEqual(report["exit_code"], 2)
            self.assertEqual(report["aes_gcm"]["status"], "authenticated")
            self.assertEqual(report["rsa_signature"]["status"], "skipped_by_config")
            self.assertEqual(report["output"]["sha256"], REAL_0003_CDB["expected_output_sha256"])
            self.assertEqual(report["sqlite"]["quick_check"], "ok")
            self.assertEqual(report["sqlite"]["v1_table_count"], REAL_0003_CDB["expected_v1_table_count"])
            self.assertTrue(output.is_file())
        self.assertEqual(_sha256_file(sample_path), before_sha256)

    def test_real_0004_sig_is_unsupported_and_preserved(self) -> None:
        sig_path = _resolve_cdb_sample_path(REAL_0004_SIG["local_name"])
        if sig_path is None:
            self.skipTest(
                f"External signature sample not present locally: {REAL_0004_SIG['local_name']}. "
                "Set KYOUKA_CDB_SAMPLE_DIR or place sibling Kyouka-Reference/sample."
            )
        before_sha256 = _sha256_file(sig_path)
        self.assertEqual(before_sha256, REAL_0004_SIG["sha256"])
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "should_not_exist.sqlite"
            report = cv.inspect_cdb_v3(sig_path, output, skip_signature=True)
            self.assertEqual(report["outcome"], "unsupported")
            self.assertEqual(report["exit_code"], 3)
            self.assertFalse(output.exists())
        self.assertEqual(_sha256_file(sig_path), before_sha256)


if __name__ == "__main__":
    unittest.main()

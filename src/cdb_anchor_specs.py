"""Frozen CDB anchor declarations and registry validation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from .coneshell_v3 import CdbError


@dataclass(frozen=True)
class AnchorDigestPair:
    """One deterministic key -> SHA-256(f"{key}|{text}") anchor fingerprint."""

    key_value: int
    sha256: str


@dataclass(frozen=True)
class CompositeAnchorDigestPair:
    """One deterministic composite-key -> SHA-256(f"{k1}|{k2}|...|{text}") anchor fingerprint."""

    key_values: tuple[int, ...]
    sha256: str


@dataclass(frozen=True)
class StrKeyAnchorDigestPair:
    """One deterministic string-key -> typed length-delimited SHA-256 anchor fingerprint."""

    key_value: str
    sha256: str


@dataclass(frozen=True)
class TableAnchorSpec:
    """Structural constraints and cryptographic anchor fingerprints for one logical table."""

    logical_name: str
    category: str
    min_cols: int
    min_int_cols: int
    min_text_cols: int
    pk_arity: int
    key_column: str
    primary_anchor_key: str
    primary_anchor_text: str
    export_fields: tuple[str, ...]
    column_anchors: Mapping[tuple[str, str], tuple[AnchorDigestPair, ...]]
    unit_id_column: str | None = None
    min_anchor_hits: int = 2
    optional: bool = False
    pk_columns: tuple[str, ...] = ()
    composite_column_anchors: Mapping[
        tuple[tuple[str, ...], str], tuple[CompositeAnchorDigestPair, ...]
    ] = field(default_factory=dict)
    value_column_anchors: Mapping[tuple[str, str], tuple[AnchorDigestPair, ...]] = field(
        default_factory=dict
    )
    optional_value_columns: tuple[str, ...] = ()
    require_twins: bool = False
    expected_unmapped_zero_columns: int | None = None
    exact_shape: bool = False
    isolate_optional: bool = False
    str_column_anchors: Mapping[tuple[str, str], tuple[StrKeyAnchorDigestPair, ...]] = field(
        default_factory=dict
    )
    reject_ambiguous_values: bool = False


def _validate_unique_anchor_specs(
    anchor_specs: Sequence[TableAnchorSpec],
    *,
    stage: str = "anchor_resolution",
) -> tuple[TableAnchorSpec, ...]:
    """Ensure every ``TableAnchorSpec`` has a unique ``logical_name`` (fail closed)."""
    specs = tuple(anchor_specs)
    seen: set[str] = set()
    duplicates: list[str] = []
    for spec in specs:
        if spec.str_column_anchors:
            if spec.pk_arity != 1:
                raise CdbError(
                    stage,
                    f"String-key anchors require pk_arity == 1 for {spec.logical_name}.",
                )
            for pairs in spec.str_column_anchors.values():
                for pair in pairs:
                    if not isinstance(pair.key_value, str):
                        raise CdbError(
                            stage,
                            f"String-key anchor for {spec.logical_name} requires str key_value.",
                        )
        optional = set(spec.optional_value_columns)
        if optional:
            secondary = {target for _, target in spec.value_column_anchors}
            required = {
                spec.key_column, spec.primary_anchor_key, spec.primary_anchor_text, *spec.pk_columns
            }
            required.update(key for key, _ in spec.value_column_anchors)
            required.update(key for key, _ in spec.str_column_anchors)
            if not optional <= secondary or optional & required:
                raise CdbError(stage, f"Invalid optional value columns for {spec.logical_name}.")
        if spec.logical_name in seen and spec.logical_name not in duplicates:
            duplicates.append(spec.logical_name)
        seen.add(spec.logical_name)
    if duplicates:
        raise CdbError(
            stage,
            f"Duplicate TableAnchorSpec logical_name(s): {', '.join(sorted(duplicates))}.",
        )
    return specs

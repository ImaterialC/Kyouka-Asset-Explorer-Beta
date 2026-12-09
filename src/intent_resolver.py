#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
src/intent_resolver.py
======================
Pure headless Who x What intent resolver, costume-variant enumerator, and
Event Registry for Kyouka Asset Explorer.

Architecture & Guardrails:
- Pure stdlib + internal catalog/glossary/MDB modules only. Never imports
  ``tkinter``, ``UnityPy``, ``PIL``, or ``src.gui``.
- Wraps ``AliasCatalog`` as the single source of truth shared by the CDN
  Explorer tab, Metadata lookup, and Glossary Search Aliases sub-tab.
- Never inflates ``AliasResolution.resolved_unit_ids`` with synthetic rarity
  suffixes (``11``, ``12``, ``31``, ``61``) or 4-digit base IDs.
- All Master DB lookups (``story_detail``, ``still``, ``hatsune_schedule``,
  ``shiori_event_list``, ``event_story_detail``, ``seven_story_data``) are
  strictly read-only (``?mode=ro&immutable=1``, ``PRAGMA query_only = ON``,
  bounded VM ticks), cached once lazily per instance, gracefully handle both
  full ``master.db`` and ``master_cdb_derived.db``, and label every DB-derived
  CDN link as **Candidate**.
"""
from __future__ import annotations

import json
import re
import sqlite3
import stat
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence
from urllib.parse import quote

from .alias_catalog import (
    AliasCatalog,
    AliasResolution,
    AliasStoreError,
    MAX_QUERY_LENGTH,
    MAX_RESOLVED_UNIT_IDS,
    MAX_SQLITE_PROGRESS_TICKS,
    SCHEMA_VERSION,
    UnitAliasRecord,
    _contains_japanese,
    _is_pure_kana,
    _normalize_ascii_phrase,
    _quote_ident,
    _strip_variant_suffix,
    _validate_events_mapping,
    normalize_romaji,
)
from .config import APP_ROOT
from .mdb import MDB

FacetKey = Literal[
    "all",
    "ub_video",
    "bond_story",
    "cg_still",
    "unit_icon",
    "spine",
    "voice",
    "event",
]

CollisionKind = Literal["none", "char_vs_event"]

DEFAULT_EVENT_ALIASES_PATH = APP_ROOT / "config" / "event_aliases.json"

MAX_INTENT_VARIANTS = 24
MAX_DB_STORY_IDS = 500
MAX_DB_STILL_IDS = 500
MAX_DB_EVENT_ROWS = 500
MAX_DB_SCAN_ROWS = 50_000

PLAYABLE_UNIT_ID_MIN = 100100
PLAYABLE_UNIT_ID_MAX = 199999
BOND_STORY_ID_MIN = 1_000_000
BOND_STORY_ID_MAX = 1_999_999
BOND_STILL_ID_MIN = 100_000_000
BOND_STILL_ID_MAX = 199_999_999

_RARITY_SIX_TOKENS: frozenset[str] = frozenset({"6*", "star6", "6star", "\u26056"})
_FILE_EXT_RE = re.compile(
    r"\.(?:unity3d|usm|acb|awb|cdb(?:\.sig)?|sig|json|png|jpg|jpeg|gif|skel|cysp|atlas|db|sqlite|txt|csv|tsv)$",
    re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")
_EVENT_NUMERIC_ID_RE = re.compile(r"^\d{4,7}$")

# Strictly ordered facet chips shown in Explorer toolbar (compact 150%-DPI labels).
FACET_ORDER: tuple[FacetKey, ...] = (
    "all",
    "ub_video",
    "bond_story",
    "cg_still",
    "unit_icon",
    "spine",
    "voice",
    "event",
)

CHARACTER_SCOPED_FACETS: frozenset[FacetKey] = frozenset(
    {"ub_video", "bond_story", "cg_still", "unit_icon", "spine", "voice"}
)


@dataclass(frozen=True)
class FacetSpec:
    """Single canonical What-facet definition shared across Explorer and Glossary."""

    key: FacetKey
    label: str
    triggers: tuple[str, ...]
    cdn_groups: tuple[str, ...]
    cdn_prefixes: tuple[str, ...]
    character_scoped: bool
    description: str


FACET_SPECS: dict[FacetKey, FacetSpec] = {
    "all": FacetSpec(
        key="all",
        label="All",
        triggers=(),
        cdn_groups=(),
        cdn_prefixes=(),
        character_scoped=False,
        description="Show all matching asset families without facet restriction.",
    ),
    "ub_video": FacetSpec(
        key="ub_video",
        label="UB / Char",
        triggers=(
            "union burst",
            "char video",
            "character video",
            "cut in",
            "cut-in",
            "unionburst",
            "cutin",
            "ub",
        ),
        cdn_groups=("cutin", "character", "new_character"),
        cdn_prefixes=("m/cutin_", "m/character_", "m/new_character_"),
        character_scoped=True,
        description="Union Burst cut-ins (m/cutin_) and character animation videos (m/character_, m/new_character_).",
    ),
    "bond_story": FacetSpec(
        key="bond_story",
        label="Bond Story",
        triggers=(
            "bond stories",
            "bond story",
            "episodes",
            "episode",
            "stories",
            "story",
            "bond",
        ),
        cdn_groups=("storydata", "voice"),
        cdn_prefixes=("a/storydata_1", "v/vo_adv_1", "v/t/vo_adv_1"),
        character_scoped=True,
        description="Character 7-digit Bond Story scripts (a/storydata_1xxxxxx) and ADV voices (v/t/vo_adv_1xxxxxx).",
    ),
    "cg_still": FacetSpec(
        key="cg_still",
        label="CG / Still",
        triggers=(
            "bond cg",
            "illustrations",
            "illustration",
            "stills",
            "still",
            "cgs",
            "cg",
        ),
        cdn_groups=("still",),
        cdn_prefixes=("a/storydata_still_", "a/storydata_spine_still_", "a/still_"),
        character_scoped=True,
        description="Full-screen Story and Bond CG illustrations (a/storydata_still_*, a/storydata_spine_still_*).",
    ),
    "unit_icon": FacetSpec(
        key="unit_icon",
        label="Unit / Icon",
        triggers=(
            "unit icon",
            "portraits",
            "portrait",
            "plates",
            "plate",
            "avatar",
            "units",
            "unit",
            "icons",
            "icon",
        ),
        cdn_groups=("unit", "icon"),
        cdn_prefixes=("a/unit_icon_unit_", "a/icon_unit_plate_", "a/unit_", "a/icon_unit_"),
        character_scoped=True,
        description="Character unit art, portraits, and unit icon plates (a/unit_*, a/icon_unit_*).",
    ),
    "spine": FacetSpec(
        key="spine",
        label="Spine",
        triggers=(
            "spine2d",
            "spine",
            "skel",
            "cysp",
            "rigs",
            "rig",
            "sd",
        ),
        cdn_groups=("spine",),
        cdn_prefixes=("a/spine_full_", "a/spine_sdnormal_", "a/spine_sdshadow_", "a/spine_"),
        character_scoped=True,
        description="Character Spine2D battle and SD rigs (a/spine_full_*, a/spine_sdnormal_*, a/spine_sdshadow_*).",
    ),
    "voice": FacetSpec(
        key="voice",
        label="Voice",
        triggers=(
            "voices",
            "voice",
            "lines",
            "vo",
        ),
        cdn_groups=("voice",),
        cdn_prefixes=("v/vo_cmn_", "v/vo_btl_", "v/vo_adv_", "v/t/vo_adv_"),
        character_scoped=True,
        description="Character common, battle, and story voices (v/vo_cmn_*, v/vo_btl_*, v/t/vo_adv_*).",
    ),
    "event": FacetSpec(
        key="event",
        label="Event",
        triggers=(
            "event archive",
            "event video",
            "story event",
            "side story",
            "sidestory",
            "teasers",
            "teaser",
            "events",
            "event",
        ),
        cdn_groups=("event", "hatsune", "shiori"),
        cdn_prefixes=(
            "a/event_",
            "a/storydata_5",
            "a/storydata_still_5",
            "m/event_",
            "a/hatsune",
            "a/shiori",
        ),
        character_scoped=False,
        description="Story Event and Side Story assets (a/event_*, a/storydata_5*, a/storydata_still_5*, m/event_*).",
    ),
}

_UB_STRICT_TRIGGERS: frozenset[str] = frozenset(
    {"ub", "union burst", "unionburst", "cutin", "cut-in", "cut in"}
)

# Pre-sorted trigger table: longest token count first, then longest char length.
_FACET_TRIGGER_TABLE: tuple[tuple[tuple[str, ...], FacetKey, str], ...] = tuple(
    sorted(
        (
            (tuple(trig.split()), spec.key, trig)
            for spec in FACET_SPECS.values()
            for trig in spec.triggers
        ),
        key=lambda item: (-len(item[0]), -len(item[2]), item[2]),
    )
)


@dataclass(frozen=True)
class CharacterVariantInfo:
    """Single playable costume variant enumerated from ``unit_data``."""

    unit_id: int
    base4: str
    display_label: str
    variant_tag: str
    unit_name: str = ""
    unit_name_jp: str = ""


@dataclass(frozen=True)
class EventRegistryEntry:
    """Event identity and Candidate CDN mappings from Master DB or alias JSON."""

    key: str
    title: str
    aliases: tuple[str, ...] = ()
    event_ids: tuple[int, ...] = ()
    story_group_ids: tuple[int, ...] = ()
    story_ids: tuple[int, ...] = ()
    still_ids: tuple[int, ...] = ()
    shiori_event_ids: tuple[int, ...] = ()
    cdn_slugs: tuple[str, ...] = ()
    source: str = "master.db"
    evidence: str = "Candidate"
    notes: str = ""


@dataclass(frozen=True)
class DerivedCdnPatterns:
    """Prefix-anchored O(1) lookup sets derived from resolved Who/Event intent."""

    active_unit_ids: frozenset[int] = frozenset()
    active_unit_id_strs: frozenset[str] = frozenset()
    active_base4s: frozenset[str] = frozenset()
    art_variant_ids: frozenset[str] = frozenset()
    cutin_ids: frozenset[str] = frozenset()
    rarity_hint: int | None = None
    include_base4_vo_cmn: bool = False
    include_vo_adv_for_voice: bool = True
    bond_story_ids: frozenset[str] = frozenset()
    bond_cg_still_ids: frozenset[str] = frozenset()
    event_story_group_ids: frozenset[str] = frozenset()
    event_story_ids: frozenset[str] = frozenset()
    event_still_ids: frozenset[str] = frozenset()
    event_shiori_ids: frozenset[str] = frozenset()
    event_movie_ids: frozenset[str] = frozenset()
    event_cdn_slugs: frozenset[str] = frozenset()
    collision_codename_prefixes: tuple[str, ...] = ()
    evidence_notes: tuple[str, ...] = ()

    @property
    def has_who_patterns(self) -> bool:
        return bool(
            self.active_unit_id_strs
            or self.active_base4s
            or self.art_variant_ids
            or self.cutin_ids
            or self.bond_story_ids
            or self.bond_cg_still_ids
        )

    @property
    def has_event_patterns(self) -> bool:
        return bool(
            self.event_story_group_ids
            or self.event_story_ids
            or self.event_still_ids
            or self.event_shiori_ids
            or self.event_movie_ids
            or self.event_cdn_slugs
        )


@dataclass(frozen=True)
class IntentResolution:
    """Complete deterministic output of ``IntentResolver.resolve_intent``."""

    original_query: str
    normalized_query: str
    who_query: str = ""
    canonical_who_key: str = ""
    typed_variant_key: str = ""
    detected_facet: FacetKey = "all"
    effective_facet: FacetKey = "all"
    ub_strict_movie: bool = False
    alias_resolution: AliasResolution | None = None
    all_variants: tuple[CharacterVariantInfo, ...] = ()
    total_variant_count: int = 0
    variants_truncated: bool = False
    total_unit_count: int = 0
    unit_ids_truncated: bool = False
    typed_variant_ids: tuple[int, ...] = ()
    active_variant_ids: tuple[int, ...] = ()
    rarity_hint: int | None = None
    matched_events: tuple[EventRegistryEntry, ...] = ()
    patterns: DerivedCdnPatterns = DerivedCdnPatterns()
    is_composite_and: bool = False
    is_literal_x_what: bool = False
    is_character_plus_event_conflict: bool = False
    collision_kind: CollisionKind = "none"
    disambiguation_note: str = ""
    candidate_evidence_label: str = ""
    db_available: bool = False
    db_notice: str = ""
    bond_stories_truncated: bool = False
    bond_cgs_truncated: bool = False
    blocked_reason: str = ""
    warnings: tuple[str, ...] = ()
    summary_note: str = ""

    @property
    def variant_reset_signature(self) -> tuple[str, str, int | None]:
        """Composite signature used by UI to reset/sync Variant chips reliably."""
        return (self.canonical_who_key, self.typed_variant_key, self.rarity_hint)


def _sqlite_ro_uri(path: Path) -> str:
    resolved = path.expanduser().resolve()
    quoted = quote(resolved.as_posix(), safe="/:")
    return f"file:{quoted}?mode=ro&immutable=1"


def _is_raw_path_or_filename(text: str) -> bool:
    cleaned = text.strip()
    if not cleaned:
        return False
    if "/" in cleaned or "\\" in cleaned:
        return True
    if _FILE_EXT_RE.search(cleaned):
        return True
    return False


def _extract_edge_ascii_facet(
    trimmed: str,
) -> tuple[str, FacetKey, bool, str]:
    """Extract a leading or trailing whitespace-delimited ASCII facet trigger."""
    raw_tokens = [tok for tok in _WHITESPACE_RE.split(trimmed) if tok]
    if len(raw_tokens) < 2:
        return trimmed, "all", False, ""
    lower_tokens = [tok.casefold() for tok in raw_tokens]
    for trig_tokens, fkey, trig_str in _FACET_TRIGGER_TABLE:
        tlen = len(trig_tokens)
        if tlen >= len(lower_tokens):
            continue
        if tuple(lower_tokens[:tlen]) == trig_tokens:
            rem = " ".join(raw_tokens[tlen:]).strip()
            return rem, fkey, (trig_str in _UB_STRICT_TRIGGERS), trig_str
        if tuple(lower_tokens[len(lower_tokens) - tlen :]) == trig_tokens:
            rem = " ".join(raw_tokens[: len(lower_tokens) - tlen]).strip()
            return rem, fkey, (trig_str in _UB_STRICT_TRIGGERS), trig_str
    return trimmed, "all", False, ""


def _extract_facet_and_rarity_tokens(
    trimmed: str,
) -> tuple[str, FacetKey, bool, int | None, str]:
    """Whitespace-only order-insensitive extraction of What facet and 6* rarity."""
    raw_tokens = [tok for tok in _WHITESPACE_RE.split(trimmed) if tok]
    if not raw_tokens:
        return "", "all", False, None, ""

    lower_tokens = [tok.casefold() for tok in raw_tokens]
    detected_facet: FacetKey = "all"
    ub_strict_movie = False
    matched_trigger = ""

    for trig_tokens, fkey, trig_str in _FACET_TRIGGER_TABLE:
        tlen = len(trig_tokens)
        if tlen > len(lower_tokens):
            continue
        found_idx = -1
        for start in range(0, len(lower_tokens) - tlen + 1):
            if tuple(lower_tokens[start : start + tlen]) == trig_tokens:
                found_idx = start
                break
        if found_idx >= 0:
            detected_facet = fkey
            matched_trigger = trig_str
            ub_strict_movie = trig_str in _UB_STRICT_TRIGGERS
            del raw_tokens[found_idx : found_idx + tlen]
            del lower_tokens[found_idx : found_idx + tlen]
            break

    rarity_hint: int | None = None
    kept_tokens: list[str] = []
    for tok, low in zip(raw_tokens, lower_tokens):
        if low in _RARITY_SIX_TOKENS:
            rarity_hint = 6
        else:
            kept_tokens.append(tok)

    return " ".join(kept_tokens).strip(), detected_facet, ub_strict_movie, rarity_hint, matched_trigger


def detect_query_facet(query: str) -> FacetKey:
    """Return the What-facet detected purely from ``query`` text (zero DB I/O)."""
    trimmed = unicodedata.normalize("NFKC", str(query or "")).strip()
    if not trimmed or len(trimmed) > MAX_QUERY_LENGTH or _is_raw_path_or_filename(trimmed):
        return "all"
    if trimmed.isascii() and trimmed.isdigit():
        return "all"
    if _contains_japanese(trimmed):
        _rem, detected, _ub_strict, _trig = _extract_edge_ascii_facet(trimmed)
        return detected
    _who, detected, _ub_strict, _rarity, _trig = _extract_facet_and_rarity_tokens(trimmed)
    return detected


def _is_playable_unit_id(uid: int) -> bool:
    return PLAYABLE_UNIT_ID_MIN <= int(uid) <= PLAYABLE_UNIT_ID_MAX


def _build_variant_reverse_map(catalog: Any) -> dict[str, str]:
    """Map canonical JP variant strings to clean English display labels."""
    out: dict[str, str] = {}
    for payload in (
        getattr(catalog, "packaged_payload", {}),
        getattr(catalog, "user_payload", {}),
    ):
        raw_variants = payload.get("variants", {}) if isinstance(payload, Mapping) else {}
        if not isinstance(raw_variants, Mapping):
            continue
        for jp_key, aliases in raw_variants.items():
            if not isinstance(aliases, Sequence) or isinstance(aliases, str):
                continue
            # Choose the first readable multi-char English alias without trailing dot.
            chosen = ""
            for alias in aliases:
                s = str(alias or "").strip()
                if len(s) >= 3 and not s.endswith(".") and s.isascii():
                    chosen = s.title()
                    break
            if chosen:
                out[unicodedata.normalize("NFKC", str(jp_key)).strip()] = chosen
    return out


def _format_variant_info(
    rec: UnitAliasRecord,
    variant_en_map: Mapping[str, str],
) -> CharacterVariantInfo:
    uid = rec.unit_id
    base4 = str(uid)[:4]
    raw_name = rec.unit_name or rec.unit_name_jp or str(uid)
    base_en, var_en = _strip_variant_suffix(rec.unit_name)
    _base_jp, var_jp = _strip_variant_suffix(rec.unit_name_jp or rec.unit_name)

    if var_en and var_en.isascii():
        tag = var_en.strip()
    elif var_jp and var_jp in variant_en_map:
        tag = variant_en_map[var_jp]
    elif var_jp:
        tag = f"Alt {base4}"
    else:
        tag = "Default"

    display = f"{tag} ({uid})"
    if not base_en and rec.unit_name_jp:
        raw_name = rec.unit_name_jp
    return CharacterVariantInfo(
        unit_id=uid,
        base4=base4,
        display_label=display,
        variant_tag=tag,
        unit_name=raw_name,
        unit_name_jp=rec.unit_name_jp,
    )


def _load_packaged_event_aliases(
    path: Path | None,
) -> tuple[dict[str, dict[str, Any]], str | None]:
    if path is None or not path.is_file():
        return {}, None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise AliasStoreError("event_aliases.json root must be an object.")
        if raw.get("schema_version") != SCHEMA_VERSION:
            raise AliasStoreError(
                f"Unsupported event_aliases.json schema_version {raw.get('schema_version')!r}."
            )
        events = _validate_events_mapping(raw.get("events", {}))
        return events, None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, AliasStoreError) as exc:
        return {}, f"Ignoring invalid {path.name}: {exc}"


class _LazyMasterDbCache:
    """Compact read-only Master DB lookup cache populated at most once per resolver."""

    def __init__(
        self,
        *,
        sqlite_path: Path | None = None,
        mdb: MDB | None = None,
    ) -> None:
        self._sqlite_path = sqlite_path
        self._mdb = mdb
        self._loaded = False
        self.db_available = False
        self.source_label = "master.db"
        self.table_notices: list[str] = []

        self.bond_stories_by_req_id: dict[int, list[int]] = {}
        self.bond_stories_by_group_id: dict[int, list[int]] = {}
        self.stills_by_story_id: dict[int, list[int]] = {}
        self.bond_stills_by_unit_id: dict[int, list[int]] = {}
        self.db_events: list[EventRegistryEntry] = []
        self.events_truncated = False

    def ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if self._mdb is not None:
            self._load_from_mdb(self._mdb)
        elif self._sqlite_path is not None:
            self._load_from_sqlite(self._sqlite_path)

    def _detect_source_label(self, path: Path | None) -> str:
        if path is not None and "cdb_derived" in path.name.casefold():
            return "master_cdb_derived.db"
        return path.name if path is not None else "master.db"

    def _load_from_mdb(self, db: MDB) -> None:
        try:
            tables = {
                str(r[0])
                for r in db.fetchall(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
        except Exception as exc:
            self.table_notices.append(f"Master DB inspection unavailable: {exc}")
            return

        self.db_available = True
        db_path = getattr(db, "path", None)
        self.source_label = self._detect_source_label(Path(db_path) if db_path else None)

        def _query(sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]:
            return list(db.fetchall(sql, tuple(params)))

        def _cols(table: str) -> set[str]:
            return {str(r[1]) for r in db.fetchall(f"PRAGMA table_info({_quote_ident(table)})")}

        self._populate(tables, _cols, _query)

    def _load_from_sqlite(self, path: Path) -> None:
        resolved = path.expanduser()
        if not resolved.exists():
            return
        try:
            st = resolved.lstat()
        except OSError:
            return
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            return

        ticks = 0

        def _progress() -> int:
            nonlocal ticks
            ticks += 1
            return 1 if ticks > MAX_SQLITE_PROGRESS_TICKS else 0

        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(_sqlite_ro_uri(resolved), uri=True)
            conn.set_progress_handler(_progress, 1_000)
            conn.execute("PRAGMA query_only = ON")
            cursor = conn.cursor()
            tables = {
                str(r[0])
                for r in cursor.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            }
            self.db_available = True
            self.source_label = self._detect_source_label(resolved)

            def _query(sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]:
                return list(cursor.execute(sql, tuple(params)).fetchall())

            def _cols(table: str) -> set[str]:
                return {
                    str(r[1])
                    for r in cursor.execute(f"PRAGMA table_info({_quote_ident(table)})").fetchall()
                }

            self._populate(tables, _cols, _query)
        except Exception as exc:
            self.table_notices.append(f"Master DB lookup degraded safely: {exc}")
        finally:
            if conn is not None:
                try:
                    conn.set_progress_handler(None, 0)
                except sqlite3.Error:
                    pass
                conn.close()

    def _populate(
        self,
        tables: set[str],
        get_cols: Any,
        query: Any,
    ) -> None:
        # 1. story_detail -> 7-digit 1xxxxxx character Bond Stories
        if "story_detail" in tables:
            cols = get_cols("story_detail")
            if "story_id" in cols and ("requirement_id" in cols or "story_group_id" in cols):
                req_expr = '"requirement_id"' if "requirement_id" in cols else "0"
                grp_expr = '"story_group_id"' if "story_group_id" in cols else "0"
                rows = query(
                    f'SELECT "story_id", {req_expr}, {grp_expr} '
                    f'FROM "story_detail" '
                    f'WHERE "story_id" >= ? AND "story_id" <= ? '
                    f'ORDER BY "story_id" ASC LIMIT ?',
                    (BOND_STORY_ID_MIN, BOND_STORY_ID_MAX, MAX_DB_SCAN_ROWS),
                )
                for sid_raw, req_raw, grp_raw in rows:
                    if isinstance(sid_raw, bool) or not isinstance(sid_raw, int):
                        continue
                    req_id = req_raw if (isinstance(req_raw, int) and not isinstance(req_raw, bool)) else 0
                    grp_id = grp_raw if (isinstance(grp_raw, int) and not isinstance(grp_raw, bool)) else 0
                    if req_id > 0:
                        bucket = self.bond_stories_by_req_id.setdefault(req_id, [])
                        if sid_raw not in bucket:
                            bucket.append(sid_raw)
                    elif grp_id > 0:
                        bucket = self.bond_stories_by_group_id.setdefault(grp_id, [])
                        if sid_raw not in bucket:
                            bucket.append(sid_raw)
        else:
            self.table_notices.append("Master DB lacks story_detail table; Bond Story links unavailable.")

        # 2. still -> story_id -> still_id & unit_id_* -> Bond CG (1xxxxxxxx only)
        if "still" in tables:
            cols = get_cols("still")
            if "still_id" in cols:
                has_story = "story_id" in cols
                unit_cols = [f"unit_id_{i}" for i in range(1, 11) if f"unit_id_{i}" in cols]
                select_cols = ['"still_id"']
                if has_story:
                    select_cols.append('"story_id"')
                select_cols.extend(_quote_ident(c) for c in unit_cols)
                rows = query(
                    f'SELECT {", ".join(select_cols)} FROM "still" '
                    f'WHERE "still_id" IS NOT NULL AND "still_id" > 0 '
                    f'ORDER BY "still_id" ASC LIMIT ?',
                    (MAX_DB_SCAN_ROWS,),
                )
                for row in rows:
                    still_id = row[0]
                    if isinstance(still_id, bool) or not isinstance(still_id, int) or still_id <= 0:
                        continue
                    offset = 1
                    if has_story:
                        story_id = row[1]
                        offset = 2
                        if isinstance(story_id, int) and not isinstance(story_id, bool) and story_id > 0:
                            sb = self.stills_by_story_id.setdefault(story_id, [])
                            if still_id not in sb:
                                sb.append(still_id)
                    # Tempering Lock 5: never silently mix 5xxxxxxxx event guest CGs into Bond CGs.
                    if BOND_STILL_ID_MIN <= still_id <= BOND_STILL_ID_MAX:
                        for raw_uid in row[offset:]:
                            if isinstance(raw_uid, int) and not isinstance(raw_uid, bool) and _is_playable_unit_id(raw_uid):
                                ub = self.bond_stills_by_unit_id.setdefault(raw_uid, [])
                                if still_id not in ub:
                                    ub.append(still_id)
        else:
            self.table_notices.append("Master DB lacks still table; Bond CG links unavailable.")

        # 3. Event Registry tables (hatsune_schedule, shiori_event_list, event_story_detail, seven_story_data)
        missing_schedule_tables: list[str] = []
        hatsune_events: dict[int, dict[str, Any]] = {}
        shiori_events: dict[int, dict[str, Any]] = {}

        if "hatsune_schedule" in tables:
            cols = get_cols("hatsune_schedule")
            if "event_id" in cols:
                orig_expr = '"original_event_id"' if "original_event_id" in cols else "0"
                series_expr = '"series_event_id"' if "series_event_id" in cols else "0"
                rows = query(
                    f'SELECT "event_id", {orig_expr}, {series_expr} '
                    f'FROM "hatsune_schedule" WHERE "event_id" IS NOT NULL AND "event_id" > 0 '
                    f'ORDER BY "event_id" ASC LIMIT ?',
                    (MAX_DB_EVENT_ROWS + 1,),
                )
                if len(rows) > MAX_DB_EVENT_ROWS:
                    self.events_truncated = True
                    rows = rows[:MAX_DB_EVENT_ROWS]
                for eid, orig_id, series_id in rows:
                    if isinstance(eid, int) and not isinstance(eid, bool) and eid > 0:
                        hatsune_events[eid] = {
                            "original_event_id": orig_id if isinstance(orig_id, int) else 0,
                            "series_event_id": series_id if isinstance(series_id, int) else 0,
                        }
        else:
            missing_schedule_tables.append("hatsune_schedule")

        if "shiori_event_list" in tables:
            cols = get_cols("shiori_event_list")
            if "event_id" in cols:
                orig_expr = '"original_event_id"' if "original_event_id" in cols else "0"
                rows = query(
                    f'SELECT "event_id", {orig_expr} '
                    f'FROM "shiori_event_list" WHERE "event_id" IS NOT NULL AND "event_id" > 0 '
                    f'ORDER BY "event_id" ASC LIMIT ?',
                    (MAX_DB_EVENT_ROWS + 1,),
                )
                if len(rows) > MAX_DB_EVENT_ROWS:
                    self.events_truncated = True
                    rows = rows[:MAX_DB_EVENT_ROWS]
                for eid, orig_id in rows:
                    if isinstance(eid, int) and not isinstance(eid, bool) and eid > 0:
                        shiori_events[eid] = {
                            "original_event_id": orig_id if isinstance(orig_id, int) else 0,
                        }
        else:
            missing_schedule_tables.append("shiori_event_list")

        if missing_schedule_tables:
            self.table_notices.append(
                f"Active {self.source_label} lacks {', '.join(missing_schedule_tables)}; "
                "event schedule / shiori teaser IDs unavailable."
            )

        # Group event_story_detail by story_group_id BEFORE capping at MAX_DB_EVENT_ROWS.
        grouped_event_stories: dict[int, dict[str, Any]] = {}
        if "event_story_detail" in tables:
            cols = get_cols("event_story_detail")
            if "story_id" in cols and "story_group_id" in cols:
                title_expr = '"title"' if "title" in cols else "''"
                sub_expr = '"sub_title"' if "sub_title" in cols else "''"
                rows = query(
                    f'SELECT "story_group_id", "story_id", {title_expr}, {sub_expr} '
                    f'FROM "event_story_detail" '
                    f'WHERE "story_group_id" IS NOT NULL AND "story_group_id" > 0 '
                    f'ORDER BY "story_group_id" ASC, "story_id" ASC LIMIT ?',
                    (MAX_DB_SCAN_ROWS,),
                )
                for gid, sid, title_val, sub_val in rows:
                    if isinstance(gid, bool) or not isinstance(gid, int) or gid <= 0:
                        continue
                    entry = grouped_event_stories.setdefault(
                        gid,
                        {"story_ids": [], "titles": [], "still_ids": []},
                    )
                    if isinstance(sid, int) and not isinstance(sid, bool) and sid > 0:
                        if sid not in entry["story_ids"]:
                            entry["story_ids"].append(sid)
                        for st_id in self.stills_by_story_id.get(sid, ()):
                            if st_id not in entry["still_ids"]:
                                entry["still_ids"].append(st_id)
                    for raw_t in (title_val, sub_val):
                        t_clean = unicodedata.normalize("NFKC", str(raw_t or "")).strip()
                        if t_clean and t_clean not in entry["titles"] and len(entry["titles"]) < 4:
                            entry["titles"].append(t_clean)

        # Group seven_story_data by event_id BEFORE capping at MAX_DB_EVENT_ROWS.
        grouped_seven_stories: dict[int, dict[str, Any]] = {}
        if "seven_story_data" in tables:
            cols = get_cols("seven_story_data")
            if "story_id" in cols and "event_id" in cols:
                title_expr = '"title"' if "title" in cols else "''"
                sub_expr = '"sub_title"' if "sub_title" in cols else "''"
                rows = query(
                    f'SELECT "event_id", "story_id", {title_expr}, {sub_expr} '
                    f'FROM "seven_story_data" '
                    f'WHERE "event_id" IS NOT NULL AND "event_id" > 0 '
                    f'ORDER BY "event_id" ASC, "story_id" ASC LIMIT ?',
                    (MAX_DB_SCAN_ROWS,),
                )
                for eid, sid, title_val, sub_val in rows:
                    if isinstance(eid, bool) or not isinstance(eid, int) or eid <= 0:
                        continue
                    entry = grouped_seven_stories.setdefault(
                        eid,
                        {"story_ids": [], "titles": [], "still_ids": []},
                    )
                    if isinstance(sid, int) and not isinstance(sid, bool) and sid > 0:
                        if sid not in entry["story_ids"]:
                            entry["story_ids"].append(sid)
                        for st_id in self.stills_by_story_id.get(sid, ()):
                            if st_id not in entry["still_ids"]:
                                entry["still_ids"].append(st_id)
                    for raw_t in (title_val, sub_val):
                        t_clean = unicodedata.normalize("NFKC", str(raw_t or "")).strip()
                        if t_clean and t_clean not in entry["titles"] and len(entry["titles"]) < 4:
                            entry["titles"].append(t_clean)

        # Materialize bounded EventRegistryEntry list (capped at MAX_DB_EVENT_ROWS).
        entries: list[EventRegistryEntry] = []

        # Link shiori_event_list entries (shiori_event_ids -> a/event_shiori_teaser_<id>.unity3d)
        for shiori_eid in sorted(shiori_events.keys()):
            orig_id = shiori_events[shiori_eid].get("original_event_id", 0)
            eid_tuple = tuple(dict.fromkeys(x for x in (shiori_eid, orig_id) if x > 0))
            ev_group_id = (5000 + (orig_id % 1000)) if orig_id > 0 else 0
            ev_group = grouped_event_stories.get(ev_group_id) if ev_group_id > 0 else None
            seven = grouped_seven_stories.get(shiori_eid) or grouped_seven_stories.get(orig_id)

            grp_ids: list[int] = []
            s_ids_list: list[int] = []
            st_ids_list: list[int] = []
            titles_list: list[str] = []

            if ev_group is not None:
                grp_ids.append(ev_group_id)
                for sid in ev_group["story_ids"]:
                    if sid not in s_ids_list:
                        s_ids_list.append(sid)
                for st_id in ev_group["still_ids"]:
                    if st_id not in st_ids_list:
                        st_ids_list.append(st_id)
                for t_lbl in ev_group["titles"]:
                    if t_lbl not in titles_list:
                        titles_list.append(t_lbl)

            if seven is not None:
                for sid in seven["story_ids"]:
                    if sid not in s_ids_list:
                        s_ids_list.append(sid)
                for st_id in seven["still_ids"]:
                    if st_id not in st_ids_list:
                        st_ids_list.append(st_id)
                for t_lbl in seven["titles"]:
                    if t_lbl not in titles_list:
                        titles_list.append(t_lbl)

            title_lbl = (
                titles_list[0]
                if titles_list
                else f"Side Story Event #{shiori_eid}"
            )
            entries.append(
                EventRegistryEntry(
                    key=f"shiori:{shiori_eid}",
                    title=title_lbl,
                    aliases=tuple(titles_list),
                    event_ids=eid_tuple,
                    story_group_ids=tuple(grp_ids),
                    story_ids=tuple(s_ids_list),
                    still_ids=tuple(st_ids_list),
                    shiori_event_ids=(shiori_eid,),
                    source=self.source_label,
                    evidence="Candidate",
                    notes="Derived from shiori_event_list (teaser + linked story/still IDs).",
                )
            )

        # Group-keyed event_story_detail entries (5xxx families)
        for gid in sorted(grouped_event_stories.keys()):
            info = grouped_event_stories[gid]
            primary_title = info["titles"][0] if info["titles"] else f"Story Event Group {gid}"
            entries.append(
                EventRegistryEntry(
                    key=f"event_group:{gid}",
                    title=primary_title,
                    aliases=tuple(info["titles"]),
                    story_group_ids=(gid,),
                    story_ids=tuple(info["story_ids"]),
                    still_ids=tuple(info["still_ids"]),
                    source=self.source_label,
                    evidence="Candidate",
                    notes="Derived from event_story_detail grouped by story_group_id.",
                )
            )

        # Event-keyed seven_story_data entries not already emitted via shiori_event_list
        emitted_eids = {eid for e in entries for eid in e.event_ids}
        for eid in sorted(grouped_seven_stories.keys()):
            if eid in emitted_eids:
                continue
            info = grouped_seven_stories[eid]
            primary_title = info["titles"][0] if info["titles"] else f"Event #{eid}"
            entries.append(
                EventRegistryEntry(
                    key=f"seven_event:{eid}",
                    title=primary_title,
                    aliases=tuple(info["titles"]),
                    event_ids=(eid,),
                    story_ids=tuple(info["story_ids"]),
                    still_ids=tuple(info["still_ids"]),
                    source=self.source_label,
                    evidence="Candidate",
                    notes="Derived from seven_story_data grouped by event_id.",
                )
            )

        # Remaining hatsune_schedule entries
        emitted_eids = {eid for e in entries for eid in e.event_ids}
        for eid in sorted(hatsune_events.keys()):
            if eid in emitted_eids:
                continue
            orig_id = hatsune_events[eid].get("original_event_id", 0)
            eid_tuple = tuple(dict.fromkeys(x for x in (eid, orig_id) if x > 0))
            entries.append(
                EventRegistryEntry(
                    key=f"hatsune:{eid}",
                    title=f"Story Event #{eid}",
                    event_ids=eid_tuple,
                    source=self.source_label,
                    evidence="Candidate",
                    notes="Derived from hatsune_schedule.",
                )
            )

        if len(entries) > MAX_DB_EVENT_ROWS:
            self.events_truncated = True
            entries = entries[:MAX_DB_EVENT_ROWS]
        if self.events_truncated:
            self.table_notices.append(
                f"Event Registry truncated to {MAX_DB_EVENT_ROWS} entries; additional Master DB events may be omitted."
            )
        self.db_events = entries


class IntentResolver:
    """Headless Who x What intent resolver wrapping ``AliasCatalog`` and read-only Master DB."""

    def __init__(
        self,
        *,
        alias_catalog: AliasCatalog | None = None,
        sqlite_path: Path | str | None = None,
        mdb: MDB | None = None,
        event_aliases_path: Path | str | None = DEFAULT_EVENT_ALIASES_PATH,
    ) -> None:
        self._catalog = alias_catalog if alias_catalog is not None else AliasCatalog()
        self._sqlite_path = Path(sqlite_path) if sqlite_path is not None else None
        self._mdb = mdb
        self._event_aliases_path = (
            Path(event_aliases_path) if event_aliases_path is not None else None
        )
        self._db_cache = _LazyMasterDbCache(sqlite_path=self._sqlite_path, mdb=self._mdb)
        self._warnings: list[str] = list(getattr(self._catalog, "warnings", ()))
        self._variant_en_map = _build_variant_reverse_map(self._catalog)

        # Packaged + user event aliases (user entries take precedence and force Candidate provenance).
        self._curated_events: list[EventRegistryEntry] = []
        self._curated_event_alias_map: dict[str, list[EventRegistryEntry]] = {}
        self._curated_event_id_map: dict[int, list[EventRegistryEntry]] = {}
        self._curated_event_group_map: dict[int, list[EventRegistryEntry]] = {}
        self._load_curated_events()

        # Lazy DB event index (built once when DB cache loads)
        self._db_events_indexed = False
        self._db_event_id_map: dict[int, list[EventRegistryEntry]] = {}
        self._db_event_group_map: dict[int, list[EventRegistryEntry]] = {}
        self._db_event_romaji_map: dict[str, list[EventRegistryEntry]] = {}

    @property
    def alias_catalog(self) -> AliasCatalog:
        return self._catalog

    @property
    def warnings(self) -> tuple[str, ...]:
        self._ensure_db_ready()
        return tuple(dict.fromkeys((*self._warnings, *self._db_cache.table_notices)))

    @property
    def db_available(self) -> bool:
        self._ensure_db_ready()
        return self._db_cache.db_available

    @property
    def db_source_label(self) -> str:
        self._ensure_db_ready()
        return self._db_cache.source_label if self._db_cache.db_available else ""

    @property
    def db_table_notices(self) -> tuple[str, ...]:
        self._ensure_db_ready()
        return tuple(self._db_cache.table_notices)

    def _load_curated_events(self) -> None:
        packaged_events, pkg_warn = _load_packaged_event_aliases(self._event_aliases_path)
        if pkg_warn:
            self._warnings.append(pkg_warn)

        user_payload = getattr(self._catalog, "user_payload", {})
        raw_user_events = user_payload.get("events", {}) if isinstance(user_payload, Mapping) else {}
        user_events: dict[str, dict[str, Any]] = {}
        if isinstance(raw_user_events, Mapping) and raw_user_events:
            try:
                user_events = _validate_events_mapping(raw_user_events)
            except AliasStoreError as exc:
                self._warnings.append(f"Ignoring invalid user events aliases: {exc}")

        # User entries override packaged entries on key or alias conflict.
        user_claimed_aliases: set[str] = set()
        entries: list[EventRegistryEntry] = []

        for key, spec in user_events.items():
            aliases = tuple(spec.get("aliases", ()))
            for a in aliases:
                norm_a = _normalize_ascii_phrase(a)
                if norm_a:
                    user_claimed_aliases.add(norm_a)
            entries.append(
                EventRegistryEntry(
                    key=key,
                    title=key,
                    aliases=aliases,
                    event_ids=tuple(spec.get("event_ids", ())),
                    story_group_ids=tuple(spec.get("story_group_ids", ())),
                    cdn_slugs=tuple(spec.get("cdn_slugs", ())),
                    source="user_aliases",
                    evidence="Candidate",
                    notes=str(spec.get("notes", "") or ""),
                )
            )

        for key, spec in packaged_events.items():
            if key in user_events:
                continue
            aliases = tuple(
                a for a in spec.get("aliases", ()) if _normalize_ascii_phrase(a) not in user_claimed_aliases
            )
            entries.append(
                EventRegistryEntry(
                    key=key,
                    title=key,
                    aliases=aliases,
                    event_ids=tuple(spec.get("event_ids", ())),
                    story_group_ids=tuple(spec.get("story_group_ids", ())),
                    cdn_slugs=tuple(spec.get("cdn_slugs", ())),
                    source="packaged_event_aliases",
                    evidence="Candidate",
                    notes=str(spec.get("notes", "") or ""),
                )
            )

        self._curated_events = entries
        for entry in entries:
            for alias in (entry.key, *entry.aliases):
                norm = _normalize_ascii_phrase(alias)
                if norm:
                    self._curated_event_alias_map.setdefault(norm, []).append(entry)
                if alias.isascii() or _is_pure_kana(alias):
                    rom = normalize_romaji(alias)
                    if len(rom) >= 3:
                        self._curated_event_alias_map.setdefault(rom, []).append(entry)
            for eid in entry.event_ids:
                self._curated_event_id_map.setdefault(eid, []).append(entry)
            for gid in entry.story_group_ids:
                self._curated_event_group_map.setdefault(gid, []).append(entry)

    def _ensure_db_ready(self) -> None:
        self._db_cache.ensure_loaded()
        if self._db_events_indexed:
            return
        self._db_events_indexed = True
        for entry in self._db_cache.db_events:
            for eid in entry.event_ids:
                self._db_event_id_map.setdefault(eid, []).append(entry)
            for sh_id in entry.shiori_event_ids:
                self._db_event_id_map.setdefault(sh_id, []).append(entry)
            for gid in entry.story_group_ids:
                self._db_event_group_map.setdefault(gid, []).append(entry)
            # Tempering Lock 5: never run normalize_romaji on Kanji strings.
            for raw_text in (entry.title, *entry.aliases):
                cleaned = unicodedata.normalize("NFKC", str(raw_text or "")).strip()
                if not cleaned:
                    continue
                if cleaned.isascii() or _is_pure_kana(cleaned):
                    rom = normalize_romaji(cleaned)
                    if len(rom) >= 3:
                        self._db_event_romaji_map.setdefault(rom, []).append(entry)

    def get_all_event_entries(self) -> tuple[EventRegistryEntry, ...]:
        """Return curated + DB-derived Event Registry entries for Glossary inspection."""
        self._ensure_db_ready()
        return tuple((*self._curated_events, *self._db_cache.db_events))

    def _lookup_events(self, query: str) -> tuple[EventRegistryEntry, ...]:
        self._ensure_db_ready()
        cleaned = unicodedata.normalize("NFKC", str(query or "")).strip()
        if not cleaned:
            return ()
        hits: list[EventRegistryEntry] = []
        seen_keys: set[str] = set()

        def _add(entries: Sequence[EventRegistryEntry]) -> None:
            for ent in entries:
                if ent.key not in seen_keys:
                    seen_keys.add(ent.key)
                    hits.append(ent)

        if _EVENT_NUMERIC_ID_RE.fullmatch(cleaned):
            num = int(cleaned)
            _add(self._curated_event_id_map.get(num, ()))
            _add(self._curated_event_group_map.get(num, ()))
            _add(self._db_event_id_map.get(num, ()))
            _add(self._db_event_group_map.get(num, ()))
            return tuple(hits[:12])

        norm = _normalize_ascii_phrase(cleaned)
        _add(self._curated_event_alias_map.get(norm, ()))
        if cleaned.isascii() or _is_pure_kana(cleaned):
            rom = normalize_romaji(cleaned)
            if len(rom) >= 3:
                _add(self._curated_event_alias_map.get(rom, ()))
                _add(self._db_event_romaji_map.get(rom, ()))

        # Literal NFKC casefolded substring fallback across curated & DB titles (Kanji-safe).
        # Require len >= 3 for ASCII (and whole-word boundary at len == 3) so short character
        # aliases like "an" or "rin" do not false-match English event titles.
        if not hits:
            if cleaned.isascii():
                if len(cleaned) >= 3:
                    needle = cleaned.casefold()
                    word_re = (
                        re.compile(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])")
                        if len(cleaned) == 3
                        else None
                    )
                    for ent in (*self._curated_events, *self._db_cache.db_events):
                        haystacks = (ent.title, *ent.aliases)
                        if word_re is not None:
                            matched = any(word_re.search(h.casefold()) for h in haystacks if h)
                        else:
                            matched = any(needle in h.casefold() for h in haystacks if h)
                        if matched:
                            _add((ent,))
                            if len(hits) >= 12:
                                break
            elif len(cleaned) >= 2:
                needle = cleaned.casefold()
                for ent in (*self._curated_events, *self._db_cache.db_events):
                    haystacks = (ent.title, *ent.aliases)
                    if any(needle in h.casefold() for h in haystacks if h):
                        _add((ent,))
                        if len(hits) >= 12:
                            break
        return tuple(hits[:12])

    def _extract_facet_and_rarity(
        self, trimmed: str
    ) -> tuple[str, FacetKey, bool, int | None, str]:
        """Whitespace-only order-insensitive extraction of What facet and 6* rarity.

        Returns ``(remaining_who_query, detected_facet, ub_strict_movie, rarity_hint, matched_trigger)``.
        """
        return _extract_facet_and_rarity_tokens(trimmed)

    def _is_char_vs_event_collision(self, who_query: str) -> bool:
        norm = _normalize_ascii_phrase(who_query)
        if not norm or " " in norm:
            return False
        if not self._catalog.is_feature_phrase(norm):
            return False
        feat_res = self._catalog.resolve(norm, prefer_character=False)
        is_event_feature = any(
            t in ("event_story_detail", "seven_story_data") for t in feat_res.suggested_tables
        )
        return is_event_feature and self._catalog.has_character_mapping(norm)

    def _build_character_patterns(
        self,
        *,
        active_unit_ids: Sequence[int],
        rarity_hint: int | None,
        collision_codename_prefixes: tuple[str, ...] = (),
    ) -> tuple[DerivedCdnPatterns, bool, bool]:
        self._ensure_db_ready()
        playable_ids = tuple(uid for uid in active_unit_ids if _is_playable_unit_id(uid))
        active_id_set = frozenset(playable_ids)
        active_id_strs = frozenset(str(uid) for uid in playable_ids)
        base4s = frozenset(str(uid)[:4] for uid in playable_ids)

        if rarity_hint == 6:
            art_suffixes = ("61",)
            include_base4_vo_cmn = False
            include_vo_adv_for_voice = False
        else:
            art_suffixes = ("01", "11", "12", "31", "61")
            include_base4_vo_cmn = bool(base4s)
            include_vo_adv_for_voice = True

        art_variant_ids = frozenset(
            f"{b4}{sfx}" for b4 in base4s for sfx in art_suffixes
        )
        # Tempering Lock 4: on rarity_hint == 6, keep m/cutin_<base4>01 included!
        cutin_ids = frozenset(f"{b4}01" for b4 in base4s)

        # DB-backed 7-digit Bond Stories (1xxxxxx family, Candidate)
        bond_stories_list: list[int] = []
        bond_stories_seen: set[int] = set()
        if self._db_cache.db_available and playable_ids:
            for uid in playable_ids:
                for sid in self._db_cache.bond_stories_by_req_id.get(uid, ()):
                    if sid not in bond_stories_seen:
                        bond_stories_seen.add(sid)
                        bond_stories_list.append(sid)
            # Fallback to story_group_id ONLY for rows where requirement_id == 0.
            for b4 in sorted(base4s):
                grp_key = int(b4)
                for sid in self._db_cache.bond_stories_by_group_id.get(grp_key, ()):
                    if sid not in bond_stories_seen:
                        bond_stories_seen.add(sid)
                        bond_stories_list.append(sid)

        bond_stories_list.sort()
        stories_truncated = len(bond_stories_list) > MAX_DB_STORY_IDS
        if stories_truncated:
            bond_stories_list = bond_stories_list[:MAX_DB_STORY_IDS]
        bond_story_id_strs = frozenset(str(sid) for sid in bond_stories_list)

        # DB-backed 9-digit Bond CGs (still.story_id IN bond_story_ids or 1xxxxxxxx unit_id_*, Candidate)
        bond_cgs_list: list[int] = []
        bond_cgs_seen: set[int] = set()
        if self._db_cache.db_available and (bond_stories_list or playable_ids):
            for sid in bond_stories_list:
                for still_id in self._db_cache.stills_by_story_id.get(sid, ()):
                    if still_id not in bond_cgs_seen:
                        bond_cgs_seen.add(still_id)
                        bond_cgs_list.append(still_id)
            for uid in playable_ids:
                for still_id in self._db_cache.bond_stills_by_unit_id.get(uid, ()):
                    if still_id not in bond_cgs_seen:
                        bond_cgs_seen.add(still_id)
                        bond_cgs_list.append(still_id)

        bond_cgs_list.sort()
        cgs_truncated = len(bond_cgs_list) > MAX_DB_STILL_IDS
        if cgs_truncated:
            bond_cgs_list = bond_cgs_list[:MAX_DB_STILL_IDS]
        bond_cg_id_strs = frozenset(str(st_id) for st_id in bond_cgs_list)

        evidence_notes: list[str] = []
        if rarity_hint != 6:
            if bond_story_id_strs:
                evidence_notes.append(f"story_detail ({len(bond_story_id_strs)} Candidate)")
            if bond_cg_id_strs:
                evidence_notes.append(f"still ({len(bond_cg_id_strs)} Candidate)")

        return (
            DerivedCdnPatterns(
                active_unit_ids=active_id_set,
                active_unit_id_strs=active_id_strs,
                active_base4s=base4s,
                art_variant_ids=art_variant_ids,
                cutin_ids=cutin_ids,
                rarity_hint=rarity_hint,
                include_base4_vo_cmn=include_base4_vo_cmn,
                include_vo_adv_for_voice=include_vo_adv_for_voice,
                bond_story_ids=bond_story_id_strs,
                bond_cg_still_ids=bond_cg_id_strs,
                collision_codename_prefixes=collision_codename_prefixes,
                evidence_notes=tuple(evidence_notes),
            ),
            stories_truncated,
            cgs_truncated,
        )

    def _build_event_patterns(
        self,
        events: Sequence[EventRegistryEntry],
        *,
        collision_codename_prefixes: tuple[str, ...] = (),
    ) -> DerivedCdnPatterns:
        story_groups: set[str] = set()
        story_ids: set[str] = set()
        still_ids: set[str] = set()
        shiori_ids: set[str] = set()
        movie_ids: set[str] = set()
        slugs: set[str] = set()
        sources: list[str] = []

        for ent in events:
            if ent.source and ent.source not in sources:
                sources.append(ent.source)
            for gid in ent.story_group_ids:
                story_groups.add(str(gid))
            for sid in ent.story_ids:
                story_ids.add(str(sid))
            for st_id in ent.still_ids:
                still_ids.add(str(st_id))
            for sh_id in ent.shiori_event_ids:
                shiori_ids.add(str(sh_id))
            for eid in ent.event_ids:
                if int(eid) > 0:
                    movie_ids.add(str(eid))
            for slug in ent.cdn_slugs:
                slugs.add(slug.casefold())

        ev_notes = (
            (f"Event Registry ({', '.join(sources)}; Candidate)",)
            if sources
            else ()
        )
        return DerivedCdnPatterns(
            event_story_group_ids=frozenset(story_groups),
            event_story_ids=frozenset(story_ids),
            event_still_ids=frozenset(still_ids),
            event_shiori_ids=frozenset(shiori_ids),
            event_movie_ids=frozenset(movie_ids),
            event_cdn_slugs=frozenset(slugs),
            collision_codename_prefixes=collision_codename_prefixes,
            evidence_notes=ev_notes,
        )

    def resolve_intent(
        self,
        query: str,
        *,
        facet_filter: FacetKey | None = None,
        selected_variant_ids: frozenset[int] | None = None,
        variant_override_all: bool = False,
    ) -> IntentResolution:
        """Resolve a user query + optional UI facet/variant overrides deterministically."""
        raw_query = str(query or "")
        trimmed = unicodedata.normalize("NFKC", raw_query).strip()
        explicit_facet: FacetKey | None = (
            facet_filter if facet_filter in FACET_SPECS else None
        )

        # Empty query: pure chip-only filter or unfiltered.
        if not trimmed:
            eff = explicit_facet or "all"
            return IntentResolution(
                original_query=raw_query,
                normalized_query="",
                detected_facet="all",
                effective_facet=eff,
                db_available=self._db_cache.db_available if self._db_cache._loaded else False,
                warnings=tuple(self._warnings),
                summary_note=(
                    f"Facet filter: {FACET_SPECS[eff].label}" if eff != "all" else ""
                ),
            )

        if len(trimmed) > MAX_QUERY_LENGTH:
            return IntentResolution(
                original_query=raw_query,
                normalized_query=trimmed[:MAX_QUERY_LENGTH],
                effective_facet=explicit_facet or "all",
                blocked_reason="query_too_long",
                warnings=tuple(self._warnings),
            )

        # Raw CDN paths / filenames with extensions never split into Who x What.
        if _is_raw_path_or_filename(trimmed):
            eff = explicit_facet or "all"
            return IntentResolution(
                original_query=raw_query,
                normalized_query=_normalize_ascii_phrase(trimmed),
                who_query=trimmed,
                detected_facet="all",
                effective_facet=eff,
                is_literal_x_what=(eff != "all"),
                warnings=tuple(self._warnings),
            )

        # Pure numeric IDs or Japanese text: extract leading/trailing ASCII facet triggers
        # before short-circuiting to Event Registry / literal-x-What.
        if (trimmed.isascii() and trimmed.isdigit()) or _contains_japanese(trimmed):
            if _contains_japanese(trimmed):
                jp_who, jp_detected_facet, jp_ub_strict, _jp_trig = _extract_edge_ascii_facet(
                    trimmed
                )
            else:
                jp_who, jp_detected_facet, jp_ub_strict = trimmed, "all", False
            eff = explicit_facet if explicit_facet is not None else jp_detected_facet
            if explicit_facet is not None:
                jp_ub_strict = (
                    explicit_facet == "ub_video"
                    and jp_detected_facet == "ub_video"
                    and jp_ub_strict
                )
            if eff in ("event", "cg_still", "voice"):
                matched_events = self._lookup_events(jp_who)
                if matched_events:
                    ev_patterns = self._build_event_patterns(matched_events)
                    return IntentResolution(
                        original_query=raw_query,
                        normalized_query=trimmed,
                        who_query=jp_who,
                        canonical_who_key=f"event:{matched_events[0].key}",
                        detected_facet=jp_detected_facet,
                        effective_facet=eff,
                        ub_strict_movie=jp_ub_strict,
                        matched_events=matched_events,
                        patterns=ev_patterns,
                        is_composite_and=True,
                        candidate_evidence_label=(
                            f"Candidate ({', '.join(ev_patterns.evidence_notes)})"
                            if ev_patterns.evidence_notes
                            else "Candidate (Event Registry)"
                        ),
                        db_available=self._db_cache.db_available,
                        warnings=self.warnings,
                        summary_note=f"Event match: {matched_events[0].title}",
                    )
            return IntentResolution(
                original_query=raw_query,
                normalized_query=trimmed,
                who_query=jp_who,
                detected_facet=jp_detected_facet,
                effective_facet=eff,
                ub_strict_movie=jp_ub_strict,
                is_literal_x_what=(eff != "all"),
                warnings=tuple(self._warnings),
            )

        # Extract What facet and 6* rarity (whitespace-only, order-insensitive).
        who_part, detected_facet, ub_strict_movie, rarity_hint, _trig = (
            self._extract_facet_and_rarity(trimmed)
        )
        effective_facet: FacetKey = (
            explicit_facet if explicit_facet is not None else detected_facet
        )
        # If explicit facet overrode ub_video with a non-ub chip or explicit "ub_video" chip:
        if explicit_facet is not None:
            ub_strict_movie = (explicit_facet == "ub_video" and detected_facet == "ub_video" and ub_strict_movie)

        norm_full = _normalize_ascii_phrase(trimmed)

        # Standalone rarity token without character (e.g. "6*")
        if not who_part and rarity_hint == 6:
            if effective_facet != "all":
                return IntentResolution(
                    original_query=raw_query,
                    normalized_query=norm_full,
                    detected_facet=detected_facet,
                    effective_facet=effective_facet,
                    ub_strict_movie=ub_strict_movie,
                    rarity_hint=6,
                    blocked_reason="standalone_variant_requires_base_unit",
                    warnings=tuple(self._warnings),
                )
            return IntentResolution(
                original_query=raw_query,
                normalized_query=norm_full,
                detected_facet=detected_facet,
                effective_facet="all",
                rarity_hint=6,
                blocked_reason="standalone_variant_requires_base_unit",
                warnings=tuple(self._warnings),
            )

        # Pure What-only query (e.g. "ub", "cg", "bond story", "event", "side story")
        if not who_part:
            # Resolve through AliasCatalog for backward-compatible feature metadata (tables, prefixes)
            alias_res = self._catalog.resolve(trimmed)
            return IntentResolution(
                original_query=raw_query,
                normalized_query=norm_full,
                detected_facet=detected_facet,
                effective_facet=effective_facet,
                ub_strict_movie=ub_strict_movie,
                alias_resolution=alias_res if alias_res.has_expansion else None,
                warnings=tuple(self._warnings),
                summary_note=(
                    f"Facet: {FACET_SPECS[effective_facet].label}"
                    if effective_facet != "all"
                    else ""
                ),
            )

        # Check hatsune / shiori (or any dual character + event feature) collision.
        is_collision = self._is_char_vs_event_collision(who_part)
        if is_collision:
            who_norm = _normalize_ascii_phrase(who_part)
            # Rule 2: Event wins when effective_facet == "event" and no variant chip / rarity override
            if (
                effective_facet == "event"
                and rarity_hint is None
                and selected_variant_ids is None
            ):
                feat_res = self._catalog.resolve(who_norm, prefer_character=False)
                if who_norm == "hatsune":
                    codename_prefixes: tuple[str, ...] = ("a/event_hatsune", "a/hatsune")
                elif who_norm == "shiori":
                    codename_prefixes = ("a/event_shiori_teaser_", "a/shiori")
                else:
                    codename_prefixes = tuple(
                        p for p in feat_res.cdn_prefixes if p.casefold() != "a/event_"
                    )
                matched_events = self._lookup_events(who_part)
                ev_patterns = self._build_event_patterns(
                    matched_events,
                    collision_codename_prefixes=codename_prefixes,
                )
                note = (
                    f"Resolved '{who_part}' as Event / Side Story codename; "
                    "pick a character chip (e.g. Unit / Icon, UB / Char, CG / Still) for the character."
                )
                return IntentResolution(
                    original_query=raw_query,
                    normalized_query=norm_full,
                    who_query=who_part,
                    detected_facet=detected_facet,
                    effective_facet="event",
                    alias_resolution=feat_res,
                    matched_events=matched_events,
                    patterns=ev_patterns,
                    is_composite_and=True,
                    collision_kind="char_vs_event",
                    disambiguation_note=note,
                    candidate_evidence_label=(
                        f"Candidate ({', '.join(ev_patterns.evidence_notes)})"
                        if ev_patterns.evidence_notes
                        else ""
                    ),
                    db_available=self._db_cache.db_available,
                    warnings=self.warnings,
                    summary_note=note,
                )

            # Rule 1 (character wins) vs Rule 3 (bare dual mode when effective_facet == "all" and no variant chip/rarity)
            char_wins = (
                effective_facet in CHARACTER_SCOPED_FACETS
                or rarity_hint is not None
                or selected_variant_ids is not None
            )
            return self._resolve_character_intent(
                raw_query=raw_query,
                norm_full=norm_full,
                who_part=who_part,
                detected_facet=detected_facet,
                effective_facet=effective_facet,
                ub_strict_movie=ub_strict_movie,
                rarity_hint=rarity_hint,
                selected_variant_ids=selected_variant_ids,
                variant_override_all=variant_override_all,
                collision_kind="char_vs_event",
                collision_bare_dual=(not char_wins),
            )

        # Event-scoped query or curated Event Registry alias lookup
        if effective_facet == "event" or detected_facet == "event":
            matched_events = self._lookup_events(who_part)
            if matched_events:
                ev_patterns = self._build_event_patterns(matched_events)
                return IntentResolution(
                    original_query=raw_query,
                    normalized_query=norm_full,
                    who_query=who_part,
                    canonical_who_key=f"event:{matched_events[0].key}",
                    detected_facet=detected_facet,
                    effective_facet="event",
                    matched_events=matched_events,
                    patterns=ev_patterns,
                    is_composite_and=True,
                    candidate_evidence_label=(
                        f"Candidate ({', '.join(ev_patterns.evidence_notes)})"
                        if ev_patterns.evidence_notes
                        else "Candidate (Event Registry)"
                    ),
                    db_available=self._db_cache.db_available,
                    warnings=self.warnings,
                    summary_note=f"Event match: {matched_events[0].title}",
                )

        # Check non-facet Layer 3 feature phrase when effective_facet == "all" (e.g. "guildhouse", "skill", "subtitle")
        if effective_facet == "all" and rarity_hint is None and self._catalog.is_feature_phrase(who_part):
            feat_res = self._catalog.resolve(who_part, prefer_character=False)
            return IntentResolution(
                original_query=raw_query,
                normalized_query=norm_full,
                who_query=who_part,
                detected_facet=detected_facet,
                effective_facet="all",
                alias_resolution=feat_res,
                warnings=tuple(self._warnings),
                summary_note=feat_res.summary_note,
            )

        # Check Character resolution (via AliasCatalog prefer_character=True)
        char_res = self._catalog.resolve_character_only(who_part)
        if char_res.has_expansion and not char_res.blocked_reason:
            # Tempering Lock 4: Character + Event chip conflict -> clear notice instead of silent 0-match
            if effective_facet == "event":
                return self._resolve_character_intent(
                    raw_query=raw_query,
                    norm_full=norm_full,
                    who_part=who_part,
                    detected_facet=detected_facet,
                    effective_facet="event",
                    ub_strict_movie=False,
                    rarity_hint=rarity_hint,
                    selected_variant_ids=selected_variant_ids,
                    variant_override_all=variant_override_all,
                    precomputed_char_res=char_res,
                    character_plus_event_conflict=True,
                )
            return self._resolve_character_intent(
                raw_query=raw_query,
                norm_full=norm_full,
                who_part=who_part,
                detected_facet=detected_facet,
                effective_facet=effective_facet,
                ub_strict_movie=ub_strict_movie,
                rarity_hint=rarity_hint,
                selected_variant_ids=selected_variant_ids,
                variant_override_all=variant_override_all,
                precomputed_char_res=char_res,
            )

        # Check curated/DB Event Registry under all, cg_still, or voice when no character resolves
        if effective_facet in ("all", "cg_still", "voice") and rarity_hint is None:
            matched_events = self._lookup_events(who_part)
            if matched_events:
                ev_patterns = self._build_event_patterns(matched_events)
                return IntentResolution(
                    original_query=raw_query,
                    normalized_query=norm_full,
                    who_query=who_part,
                    canonical_who_key=f"event:{matched_events[0].key}",
                    detected_facet=detected_facet,
                    effective_facet=effective_facet,
                    matched_events=matched_events,
                    patterns=ev_patterns,
                    is_composite_and=(effective_facet != "all"),
                    candidate_evidence_label=(
                        f"Candidate ({', '.join(ev_patterns.evidence_notes)})"
                        if ev_patterns.evidence_notes
                        else "Candidate (Event Registry)"
                    ),
                    db_available=self._db_cache.db_available,
                    warnings=self.warnings,
                    summary_note=f"Event match: {matched_events[0].title}",
                )

        # Non-facet Layer 3 feature paired with a What chip (e.g. "skill" + Unit / Icon, or "guildhouse")
        feat_res: AliasResolution | None = None
        if self._catalog.is_feature_phrase(who_part):
            feat_res = self._catalog.resolve(who_part, prefer_character=False)
        elif char_res.blocked_reason:
            feat_res = char_res

        # Mode 1b (Tempering Lock 4): Literal x What AND when who_query is non-empty,
        # neither Character nor Event resolved, and effective_facet != "all".
        return IntentResolution(
            original_query=raw_query,
            normalized_query=norm_full,
            who_query=who_part,
            detected_facet=detected_facet,
            effective_facet=effective_facet,
            ub_strict_movie=ub_strict_movie,
            alias_resolution=feat_res,
            rarity_hint=rarity_hint,
            is_literal_x_what=(effective_facet != "all"),
            blocked_reason=char_res.blocked_reason if (feat_res is char_res) else "",
            warnings=tuple(self._warnings),
            summary_note=(feat_res.summary_note if feat_res is not None else ""),
        )

    def _resolve_character_intent(
        self,
        *,
        raw_query: str,
        norm_full: str,
        who_part: str,
        detected_facet: FacetKey,
        effective_facet: FacetKey,
        ub_strict_movie: bool,
        rarity_hint: int | None,
        selected_variant_ids: frozenset[int] | None,
        variant_override_all: bool = False,
        precomputed_char_res: AliasResolution | None = None,
        collision_kind: CollisionKind = "none",
        collision_bare_dual: bool = False,
        character_plus_event_conflict: bool = False,
    ) -> IntentResolution:
        char_res = (
            precomputed_char_res
            if precomputed_char_res is not None
            else self._catalog.resolve_character_only(who_part)
        )
        effective_rarity = rarity_hint if rarity_hint is not None else char_res.rarity_hint

        # Determine base character lookup query so typed variants (e.g. "s.kyouka",
        # "hw.kyouka", "6* hw.kyouka spine") always enumerate all costume variants
        # with matching canonical_who_key on both English and real JP Master DBs.
        base_lookup = who_part
        if char_res.variant_terms:
            splits = self._catalog._split_composite_query(who_part)
            chosen_base = ""
            for _vphrase, base_part, _vspec in splits:
                cand_recs, _cand_names, _cand_coll = self._catalog.enumerate_character_variants(
                    base_part, playable_only=True
                )
                if cand_recs:
                    chosen_base = base_part
                    break
            if not chosen_base and splits:
                chosen_base = splits[0][1]
            if chosen_base:
                base_lookup = chosen_base
            elif char_res.candidates:
                first_cand = char_res.candidates[0]
                base_jp, _ = _strip_variant_suffix(first_cand.unit_name_jp or first_cand.unit_name)
                base_en, _ = _strip_variant_suffix(first_cand.unit_name)
                if base_en and base_en.isascii():
                    base_lookup = base_en
                elif base_jp:
                    base_lookup = base_jp
                elif first_cand.kana:
                    base_lookup = first_cand.kana

        all_recs, canonical_names, _collided = self._catalog.enumerate_character_variants(
            base_lookup, playable_only=True
        )
        if not all_recs and char_res.candidates:
            first_cand = char_res.candidates[0]
            base_jp, _ = _strip_variant_suffix(first_cand.unit_name_jp or first_cand.unit_name)
            for fb in (base_jp, first_cand.kana):
                if fb and fb != base_lookup:
                    fb_recs, fb_names, _fb_coll = self._catalog.enumerate_character_variants(
                        fb, playable_only=True
                    )
                    if fb_recs:
                        all_recs = fb_recs
                        if fb_names:
                            canonical_names = fb_names
                        base_lookup = fb
                        break
        total_variant_count = len(all_recs)
        variants_truncated = total_variant_count > MAX_INTENT_VARIANTS
        total_unit_count = total_variant_count
        unit_ids_truncated = total_variant_count > MAX_RESOLVED_UNIT_IDS

        # Typed variant IDs (subset if user typed e.g. "s.kyouka" or "6* hw.kyouka")
        non_rarity_variants = tuple(
            v for v in char_res.variant_terms if v != "\u26056"
        )
        typed_variant_key = "|".join(non_rarity_variants)
        typed_variant_ids: tuple[int, ...] = ()
        if non_rarity_variants:
            typed_ids_list = [
                c.unit_id for c in char_res.candidates if _is_playable_unit_id(c.unit_id)
            ]
            if not typed_ids_list:
                typed_ids_list = [
                    uid for uid in char_res.resolved_unit_ids if _is_playable_unit_id(uid)
                ]
            typed_variant_ids = tuple(dict.fromkeys(typed_ids_list))

        all_playable_ids = tuple(rec.unit_id for rec in all_recs)
        if not all_playable_ids:
            all_playable_ids = tuple(
                uid for uid in char_res.resolved_unit_ids if _is_playable_unit_id(uid)
            )
            total_variant_count = len(all_playable_ids)
            total_unit_count = len(char_res.resolved_unit_ids)

        # Build bounded CharacterVariantInfo list; always include active/typed variants first if > MAX_INTENT_VARIANTS.
        all_variant_infos = [_format_variant_info(rec, self._variant_en_map) for rec in all_recs]
        priority_ids = set(selected_variant_ids or ()) | set(typed_variant_ids)
        if len(all_variant_infos) > MAX_INTENT_VARIANTS:
            pinned = [v for v in all_variant_infos if v.unit_id in priority_ids]
            others = [v for v in all_variant_infos if v.unit_id not in priority_ids]
            bounded_variants = tuple(
                sorted(
                    (pinned + others)[:MAX_INTENT_VARIANTS],
                    key=lambda v: v.unit_id,
                )
            )
        else:
            bounded_variants = tuple(all_variant_infos)

        # Determine active variant IDs for pattern generation (never capped at MAX_RESOLVED_UNIT_IDS).
        if selected_variant_ids is not None:
            filtered_sel = tuple(
                uid for uid in all_playable_ids if uid in selected_variant_ids
            )
            active_variant_ids = filtered_sel if filtered_sel else all_playable_ids
        elif variant_override_all:
            active_variant_ids = all_playable_ids
        elif typed_variant_ids:
            active_variant_ids = typed_variant_ids
        else:
            active_variant_ids = all_playable_ids

        # Canonical Who key for UI variant-reset signature
        canonical_who_key = (
            "|".join(canonical_names)
            if canonical_names
            else (
                "|".join(str(uid) for uid in all_playable_ids[:4])
                or _normalize_ascii_phrase(base_lookup)
            )
        )

        # Collision codename prefixes (Rule 3 bare dual mode ONLY)
        codename_prefixes: tuple[str, ...] = ()
        disambiguation_note = ""
        if collision_kind == "char_vs_event":
            who_low = _normalize_ascii_phrase(who_part)
            if collision_bare_dual:
                if who_low == "hatsune":
                    codename_prefixes = ("a/event_hatsune", "a/hatsune")
                elif who_low == "shiori":
                    codename_prefixes = ("a/event_shiori_teaser_", "a/shiori")
                disambiguation_note = (
                    f"Ambiguous codename '{who_part}': matches both character and event codename. "
                    "Click a What chip (e.g. UB / Char, Unit / Icon, or Event) or a Variant chip to narrow."
                )
            else:
                scope_lbl = (
                    FACET_SPECS[effective_facet].label
                    if effective_facet != "all"
                    else ("6* rarity" if effective_rarity == 6 else "selected variant")
                )
                disambiguation_note = (
                    f"Resolved '{who_part}' as character ({scope_lbl}); "
                    "click Event chip for Story Event / Side Story assets."
                )

        if character_plus_event_conflict:
            disambiguation_note = (
                f"'{who_part}' is a character; the Event chip filters Story Event / Side Story assets "
                "(not character packs). Switch to All or a character chip (UB / Char, Bond Story, CG / Still)."
            )

        patterns, stories_trunc, cgs_trunc = self._build_character_patterns(
            active_unit_ids=active_variant_ids,
            rarity_hint=effective_rarity,
            collision_codename_prefixes=codename_prefixes,
        )

        # Honest DB-unavailable or non-playable unit notice
        db_notice = ""
        if not patterns.has_who_patterns and not character_plus_event_conflict:
            if char_res.resolved_unit_ids:
                db_notice = (
                    f"No playable unit IDs (100100-199999) found for '{who_part}'; "
                    "character asset patterns are unavailable for non-playable units."
                )
            else:
                db_notice = (
                    f"Master DB not loaded: playable unit IDs for '{who_part}' are unavailable; "
                    "load a Master DB to resolve character assets."
                )
        elif not self._db_cache.db_available and effective_facet in ("bond_story", "cg_still"):
            db_notice = (
                f"Master DB not loaded: {FACET_SPECS[effective_facet].label} links require "
                "active Master DB (story_detail / still); showing literal matches only."
            )

        cand_label = ""
        if patterns.evidence_notes:
            cand_label = f"Candidate ({', '.join(patterns.evidence_notes)})"

        is_composite_and = (effective_facet != "all") and not character_plus_event_conflict

        return IntentResolution(
            original_query=raw_query,
            normalized_query=norm_full,
            who_query=who_part,
            canonical_who_key=canonical_who_key,
            typed_variant_key=typed_variant_key,
            detected_facet=detected_facet,
            effective_facet=effective_facet,
            ub_strict_movie=ub_strict_movie,
            alias_resolution=char_res,
            all_variants=bounded_variants,
            total_variant_count=total_variant_count,
            variants_truncated=variants_truncated,
            total_unit_count=total_unit_count,
            unit_ids_truncated=unit_ids_truncated,
            typed_variant_ids=typed_variant_ids,
            active_variant_ids=active_variant_ids,
            rarity_hint=effective_rarity,
            patterns=patterns,
            is_composite_and=is_composite_and,
            is_character_plus_event_conflict=character_plus_event_conflict,
            collision_kind=collision_kind,
            disambiguation_note=disambiguation_note,
            candidate_evidence_label=cand_label,
            db_available=self._db_cache.db_available,
            db_notice=db_notice,
            bond_stories_truncated=stories_trunc,
            bond_cgs_truncated=cgs_trunc,
            warnings=self.warnings,
            summary_note=char_res.summary_note,
        )


__all__ = [
    "BOND_STILL_ID_MAX",
    "BOND_STILL_ID_MIN",
    "BOND_STORY_ID_MAX",
    "BOND_STORY_ID_MIN",
    "CHARACTER_SCOPED_FACETS",
    "CharacterVariantInfo",
    "CollisionKind",
    "DEFAULT_EVENT_ALIASES_PATH",
    "DerivedCdnPatterns",
    "EventRegistryEntry",
    "FACET_ORDER",
    "FACET_SPECS",
    "FacetKey",
    "FacetSpec",
    "IntentResolution",
    "IntentResolver",
    "MAX_DB_EVENT_ROWS",
    "MAX_DB_SCAN_ROWS",
    "MAX_DB_STILL_IDS",
    "MAX_DB_STORY_IDS",
    "MAX_INTENT_VARIANTS",
    "PLAYABLE_UNIT_ID_MAX",
    "PLAYABLE_UNIT_ID_MIN",
    "detect_query_facet",
]

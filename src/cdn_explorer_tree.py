"""Pure headless virtual CDN folder tree model for the Explorer tab (Stage 3, #146).

Builds a deterministic three-root virtual folder hierarchy (AssetBundles, Sound,
Movie) from loaded CDN manifests without downloading asset binaries, importing
Tkinter, or importing UnityPy.

Invariants:
- Strictly separates field-2 ``content_md5`` from field-3 ``pool_token``.
- Preserves exact raw CDN paths (``a/...``, ``v/...``, ``b/...``, ``s/...``,
  ``m/...``) independently from local output-relative paths (``v/awb/...``,
  ``m/usm/...``) and never mutates target identity when toggling display labels.
- Isolates ``.cdb`` and ``.sig`` Master Data entries from Unity exact-target
  and conversion handoffs (Guardrail G-07).
- Uses boundary-safe numeric matching (``(?<!\\d)<unit_id>(?!\\d)``) when
  filtering by Stage 1 ``AliasCatalog`` unit IDs.
"""
from __future__ import annotations

import re
import threading
from collections import Counter, OrderedDict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from .alias_catalog import AliasCatalog, AliasResolution
from .glossary import ASSET_GLOSSARY
from .metadata_asset_links import MetadataAssetMatch
from .path_safety import _normalize_resolved_path

RootKey = Literal["asset_bundles", "sound", "movie"]
TargetKind = Literal["asset_bundle", "sound", "movie", "cdb"]
NodeKind = Literal["virtual_root", "root", "group", "subgroup", "file"]
CheckState = Literal["unchecked", "partial", "checked"]
HandoffAction = Literal["empty", "cdb_only", "single_standard", "multi_standard"]
ItemSortKey = Literal["path", "name", "size", "type", "manifest", "folder"]
IconKey = Literal["folder", "unity_bundle", "audio", "video", "cdb_raw", "generic"]

ROOT_ALL_ID = "root:all"
MAX_ITEM_PAGE_SIZE = 250
ITEM_PAGE_CACHE_MAX_SIZE = 4
_VALID_ITEM_SORT_KEYS: frozenset[str] = frozenset(
    {"path", "name", "size", "type", "manifest", "folder"}
)

CHECK_MARKERS: dict[CheckState, str] = {
    "unchecked": "[ ]",
    "partial": "[-]",
    "checked": "[x]",
}

ROOT_ORDER: tuple[RootKey, ...] = ("asset_bundles", "sound", "movie")

_ROOT_META: dict[RootKey, tuple[str, str, str]] = {
    "asset_bundles": (
        "AssetBundles (a/)",
        "a/",
        "Unity AssetBundles and manifest-indexed assets under a/.",
    ),
    "sound": (
        "Sound (v/, b/, s/)",
        "soundmanifest",
        "Character voices (v/), background music (b/), and sound effects (s/).",
    ),
    "movie": (
        "Movie (m/)",
        "movie2manifest",
        "Criware cutscene and Union Burst videos (.usm) under m/.",
    ),
}

# Ordered from most specific to least specific so storydata_movie_ is never
# swallowed by storydata.
_ASSET_PREFIX_GROUPS: tuple[tuple[str, tuple[str, ...], str, str, str], ...] = (
    (
        "storydata_movie_",
        ("storydata_movie_", "movie_"),
        "Cutscene Subtitles (storydata_movie_)",
        "a/storydata_movie_*",
        "Timed movie subtitle MonoBehaviour bundles under a/.",
    ),
    (
        "storydata",
        ("storydata",),
        "Story Scripts (storydata)",
        "a/storydata_*",
        "Encrypted ADV visual novel dialogue script bundles.",
    ),
    (
        "still",
        ("still",),
        "Story & Bond CG Illustrations (still)",
        "a/still_*",
        "Full-screen story and character bond CG illustrations.",
    ),
    (
        "bg",
        ("bg",),
        "Backgrounds (bg)",
        "a/bg_*",
        "Story, menu, and battle scene backgrounds.",
    ),
    (
        "icon",
        ("icon",),
        "Icons (icon)",
        "a/icon_*",
        "Character, item, equipment, and skill icon bundles.",
    ),
    (
        "atlasngui",
        ("atlasngui",),
        "UI Atlases (atlasngui)",
        "a/atlasngui_*",
        "Packed NGUI sprite atlases and UI texture sheets.",
    ),
    (
        "unit",
        ("unit",),
        "Characters & Units (unit)",
        "a/unit_*",
        "Character portraits, cards, and unit artwork bundles.",
    ),
    (
        "spine",
        ("spine",),
        "Spine2D Rigs (spine)",
        "a/spine_*",
        "Chibi Spine2D skeletal animation rigs (.cysp/.atlas/.png).",
    ),
    (
        "room",
        ("room",),
        "Guildhouse / Room (room)",
        "a/room_*",
        "Guildhouse furniture, decorations, and chibi room bundles.",
    ),
    (
        "hatsune",
        ("hatsune",),
        "Story Events (hatsune)",
        "a/hatsune_*",
        "Monthly limited Story Event assets (codename: hatsune).",
    ),
    (
        "shiori",
        ("shiori",),
        "Side Stories (shiori)",
        "a/shiori_*",
        "Permanent archived Side Story event assets (codename: shiori).",
    ),
    (
        "consttext",
        ("consttext",),
        "Constant Text / Config (consttext)",
        "a/consttext_*",
        "Static constant text and configuration bundles.",
    ),
    (
        "prefab",
        ("prefab",),
        "UI Prefabs (prefab)",
        "a/prefab_*",
        "Unity UI layout prefabs for menus, buttons, and dialogs.",
    ),
    (
        "mypage",
        ("mypage",),
        "Home Screen / MyPage (mypage)",
        "a/mypage_*",
        "Home screen banners, dynamic backgrounds, and props.",
    ),
)

_CATCHALL_SUBGROUP_LABELS: dict[str, tuple[str, str]] = {
    "comic": ("Four-Panel Comics (comic)", "Loading-screen four-panel comics."),
    "wac": ("Daily / Birthday Art (wac)", "Calendar, birthday, and special daily artwork."),
    "tower": ("Luna Tower (tower)", "Luna Tower floor and crossover event assets."),
    "clanbattle": ("Clan Battle (clanbattle)", "Monthly Clan Battle guild raid assets."),
    "clan": ("Clan Battle (clan)", "Clan and guild raid assets."),
    "emblem": ("Player Titles & Emblems (emblem)", "Profile title badges and emblems."),
    "gacha": ("Gacha Banners (gacha)", "Gacha banner visuals and animation bundles."),
    "minigame": ("Event Mini-Games (minigame)", "Event mini-game visuals and prefabs."),
    "shader": ("Shaders (shader)", "Unity graphics shaders."),
    "font": ("Fonts (font)", "Game font assets."),
    "dear": ("Trust Sub-Events (dear)", "Character trust and affection sub-event assets."),
    "caravan": ("Caravan Mode (caravan)", "Caravan board mode visuals and assets."),
    "abyss": ("Abyssal Quests (abyss)", "Abyssal deep-zone quest assets."),
    "tdf": ("Dimension Fault (tdf)", "Dimension Fault exploration assets."),
    "talent": ("Elemental Talent (talent)", "Elemental attribute progression assets."),
    "all": ("General / Shared (all)", "Shared general-purpose Unity AssetBundles."),
}

_SOUND_GROUPS: dict[str, tuple[str, str, str]] = {
    "voice": ("Character Voices (v/)", "v/", "Voiced dialogue and character battle/menu lines."),
    "bgm": ("Background Music (b/)", "b/", "In-game background music tracks."),
    "se": ("Sound Effects (s/)", "s/", "UI clicks, combat impacts, and ambient sound effects."),
    "other_sound": ("Other Sound", "soundmanifest (other)", "Other soundmanifest audio entries."),
}

_MOVIE_GROUPS: dict[str, tuple[str, str, str]] = {
    "movie": ("Cutscenes & Videos (m/)", "m/", "Criware .usm anime cutscenes, openings, and Union Bursts."),
    "other_movie": ("Other Movie", "movie2manifest (other)", "Other movie2manifest video entries."),
}

_CDB_FILENAME_RE = re.compile(r"\.(?:cdb(?:\.sig)?|sig)$", re.IGNORECASE)
_MD5_HEX_RE = re.compile(r"^[0-9a-f]{32}$", re.IGNORECASE)
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")
_EXACT_CDN_ROOT_CODES = frozenset({"a/", "v/", "b/", "s/", "m/"})

_GLOSSARY_BY_CODE: dict[str, str] = {
    term.code.casefold().rstrip("/"): term.meaning for term in ASSET_GLOSSARY
}


def format_bytes(size: int) -> str:
    """Format byte counts concisely for Explorer tree columns and selection bars."""
    value = float(max(0, int(size)))
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024.0 or unit == "GiB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{int(size)} B"


def _normalize_posix_rel(raw: str) -> str:
    cleaned = str(raw or "").replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _is_cdb_or_sig_path(raw_path: str, asset_name: str, item: Any = None) -> bool:
    if item is not None and type(item).__name__ == "CdbFile":
        return True
    return bool(
        _CDB_FILENAME_RE.search(asset_name or "")
        or _CDB_FILENAME_RE.search(raw_path or "")
    )


def _is_target_cdb(target: "ExplorerTarget") -> bool:
    return bool(
        target.is_cdb_or_sig
        or target.kind == "cdb"
        or _is_cdb_or_sig_path(target.raw_path, target.asset_name)
    )


def icon_key_for_target(target: "ExplorerTarget") -> IconKey:
    """Map an ``ExplorerTarget`` to one of the 5 file icon keys (G-07 monotonic)."""
    if _is_target_cdb(target):
        return "cdb_raw"
    name_lower = str(target.asset_name or "").casefold()
    raw_lower = str(target.raw_path or "").casefold()
    if name_lower.endswith((".acb", ".awb")) or raw_lower.endswith((".acb", ".awb")):
        return "audio"
    if name_lower.endswith(".usm") or raw_lower.endswith(".usm"):
        return "video"
    if name_lower.endswith(".unity3d") or raw_lower.endswith(".unity3d"):
        return "unity_bundle"
    if target.kind == "sound":
        return "audio"
    if target.kind == "movie":
        return "video"
    return "generic"


def _compact_count_text(count: int) -> str:
    value = max(0, int(count))
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 10_000:
        return f"{value // 1000}k"
    return f"{value:,}"


def _derive_local_rel_path(
    raw_path: str,
    *,
    root_key: RootKey,
    item: Any = None,
    base_dir: Path | None = None,
    is_cdb_or_sig: bool = False,
) -> str:
    """Compute the exact output-relative POSIX path expected by ``download_cdn_assets``."""
    item_path = getattr(item, "path", None) if item is not None else None
    candidate_bases: list[Path] = []
    for raw_base in (
        base_dir,
        getattr(item, "_base_dir", None) if item is not None else None,
        getattr(item, "base_dir", None) if item is not None else None,
    ):
        if raw_base is None:
            continue
        base_obj = Path(raw_base)
        if base_obj not in candidate_bases:
            candidate_bases.append(base_obj)

    if item_path is not None and candidate_bases:
        item_path_obj = Path(item_path)
        for cand_base in candidate_bases:
            try:
                rel = item_path_obj.relative_to(cand_base).as_posix()
                if rel and not rel.startswith(".."):
                    return _normalize_posix_rel(rel)
            except (OSError, ValueError):
                pass
        try:
            resolved_item = _normalize_resolved_path(item_path_obj.expanduser().resolve())
        except OSError:
            resolved_item = None
        if resolved_item is not None:
            for cand_base in candidate_bases:
                try:
                    resolved_cand = _normalize_resolved_path(cand_base.expanduser().resolve())
                    rel = resolved_item.relative_to(resolved_cand).as_posix()
                    if rel and not rel.startswith(".."):
                        return _normalize_posix_rel(rel)
                except (OSError, ValueError):
                    pass

    if item_path is not None:
        raw_item_path = Path(item_path)
        if not raw_item_path.is_absolute():
            rel = _normalize_posix_rel(raw_item_path.as_posix())
            if rel:
                return rel

    normalized_raw = _normalize_posix_rel(raw_path)
    if not normalized_raw:
        return ""
    posix = PurePosixPath(normalized_raw)
    if root_key == "sound":
        if posix.parent.name.casefold() == "awb":
            return normalized_raw
        return (posix.parent / "awb" / posix.name).as_posix().lstrip("./")
    if root_key == "movie":
        if posix.parent.name.casefold() == "usm":
            return normalized_raw
        return (posix.parent / "usm" / posix.name).as_posix().lstrip("./")
    if root_key == "asset_bundles" and not is_cdb_or_sig:
        if posix.parent.name.casefold() == "assetbundle":
            return normalized_raw
        prefix, separator, suffix = posix.name.partition("_")
        if separator and suffix:
            return (posix.parent / prefix / "assetbundle" / posix.name).as_posix().lstrip("./")
    return normalized_raw


@dataclass(frozen=True)
class ExplorerTarget:
    """Immutable manifest entry identity preserved across Explorer display and handoff."""

    target_id: str
    root_key: RootKey
    kind: TargetKind
    manifest_name: str
    asset_name: str
    raw_path: str
    local_rel_path: str
    size: int
    content_md5: str = ""
    pool_token: str = ""
    is_cdb_or_sig: bool = False

    @classmethod
    def create(
        cls,
        *,
        root_key: RootKey,
        manifest_name: str,
        raw_path: str,
        size: int,
        asset_name: str | None = None,
        local_rel_path: str | None = None,
        content_md5: str = "",
        pool_token: str = "",
        is_cdb_or_sig: bool | None = None,
    ) -> "ExplorerTarget":
        norm_raw = _normalize_posix_rel(raw_path)
        norm_manifest = str(manifest_name or "").strip()
        resolved_name = (
            str(asset_name).strip()
            if asset_name is not None and str(asset_name).strip()
            else PurePosixPath(norm_raw).name
        )
        # Monotonic fail-closed G-07 isolation: explicit False must never
        # override .cdb / .cdb.sig / .sig filename detection.
        cdb_flag = bool(is_cdb_or_sig) or _is_cdb_or_sig_path(norm_raw, resolved_name)
        if cdb_flag:
            kind: TargetKind = "cdb"
        elif root_key == "sound":
            kind = "sound"
        elif root_key == "movie":
            kind = "movie"
        else:
            kind = "asset_bundle"

        norm_local = (
            _normalize_posix_rel(local_rel_path)
            if local_rel_path is not None and str(local_rel_path).strip()
            else _derive_local_rel_path(
                norm_raw, root_key=root_key, is_cdb_or_sig=cdb_flag
            )
        )
        norm_pool = str(pool_token or "").strip()
        # Keep content_md5 strictly separate from pool_token: sound/movie
        # manifests do not provide a verified byte-level field-2 content MD5.
        if root_key in ("sound", "movie"):
            norm_md5 = ""
        else:
            candidate_md5 = str(content_md5 or "").strip().casefold()
            norm_md5 = candidate_md5 if _MD5_HEX_RE.fullmatch(candidate_md5) else ""

        norm_size = max(0, int(size or 0))
        target_id = f"{root_key}|{norm_manifest}|{norm_raw}|{norm_pool}"
        return cls(
            target_id=target_id,
            root_key=root_key,
            kind=kind,
            manifest_name=norm_manifest,
            asset_name=resolved_name,
            raw_path=norm_raw,
            local_rel_path=norm_local,
            size=norm_size,
            content_md5=norm_md5,
            pool_token=norm_pool,
            is_cdb_or_sig=cdb_flag,
        )

    @classmethod
    def from_manifest_item(
        cls,
        item: Any,
        *,
        manifest_name: str,
        root_key: RootKey,
        base_dir: Path | None = None,
    ) -> "ExplorerTarget":
        raw_attr = getattr(item, "raw_path", None)
        if raw_attr is None or not str(raw_attr).strip():
            raw_attr = getattr(item, "_path", "") or getattr(item, "name", "")
        raw_path = _normalize_posix_rel(str(raw_attr))
        asset_name = str(getattr(item, "name", "") or PurePosixPath(raw_path).name).strip()
        cdb_flag = _is_cdb_or_sig_path(raw_path, asset_name, item=item)
        local_rel_path = _derive_local_rel_path(
            raw_path,
            root_key=root_key,
            item=item,
            base_dir=base_dir,
            is_cdb_or_sig=cdb_flag,
        )
        size = max(0, int(getattr(item, "size", 0) or 0))
        pool_token = str(getattr(item, "hash", "") or "").strip()
        content_md5 = (
            str(getattr(item, "content_md5", "") or "").strip()
            if root_key == "asset_bundles"
            else ""
        )
        return cls.create(
            root_key=root_key,
            manifest_name=manifest_name,
            raw_path=raw_path,
            asset_name=asset_name,
            local_rel_path=local_rel_path,
            size=size,
            content_md5=content_md5,
            pool_token=pool_token,
            is_cdb_or_sig=cdb_flag,
        )


@dataclass(frozen=True)
class ExplorerGroupClassification:
    """Deterministic folder assignment for one ``ExplorerTarget``."""

    root_key: RootKey
    group_key: str
    group_friendly: str
    group_raw: str
    group_description: str
    subgroup_key: str | None = None
    subgroup_friendly: str | None = None
    subgroup_raw: str | None = None
    subgroup_description: str = ""


def _prefix_matches(basename_lower: str, prefix: str) -> bool:
    if prefix.endswith("_"):
        return basename_lower.startswith(prefix)
    if not basename_lower.startswith(prefix):
        return False
    if len(basename_lower) == len(prefix):
        return True
    next_char = basename_lower[len(prefix)]
    return next_char in ("_", "-", ".", "/") or next_char.isdigit()


def _extract_catchall_subgroup(basename_lower: str, manifest_name: str) -> tuple[str, str, str, str]:
    stem = PurePosixPath(basename_lower).stem
    tokens = [tok for tok in _TOKEN_SPLIT_RE.split(stem) if tok]
    lead = tokens[0] if tokens else "misc"
    if lead.isdigit():
        m_base = re.sub(r"2?_?assetmanifest$", "", manifest_name.casefold().strip())
        lead = m_base if m_base and not m_base.isdigit() else "numeric"
    if lead in _CATCHALL_SUBGROUP_LABELS:
        friendly, desc = _CATCHALL_SUBGROUP_LABELS[lead]
    elif lead in _GLOSSARY_BY_CODE:
        friendly = f"{_GLOSSARY_BY_CODE[lead]} ({lead})"
        desc = _GLOSSARY_BY_CODE[lead]
    else:
        friendly = f"Prefix: {lead}"
        desc = f"Unity AssetBundles beginning with '{lead}'."
    return lead, friendly, f"a/{lead}*", desc


def classify_explorer_group(target: ExplorerTarget) -> ExplorerGroupClassification:
    """Assign an ``ExplorerTarget`` to a deterministic virtual folder group."""
    raw_lower = target.raw_path.casefold()
    base_lower = target.asset_name.casefold()

    if target.root_key == "sound":
        if raw_lower.startswith("v/") or base_lower.startswith("vo_"):
            gk = "voice"
        elif raw_lower.startswith("b/") or base_lower.startswith("bgm_"):
            gk = "bgm"
        elif raw_lower.startswith("s/") or base_lower.startswith("se_"):
            gk = "se"
        else:
            gk = "other_sound"
        friendly, raw_lbl, desc = _SOUND_GROUPS[gk]
        return ExplorerGroupClassification(
            root_key="sound",
            group_key=gk,
            group_friendly=friendly,
            group_raw=raw_lbl,
            group_description=desc,
        )

    if target.root_key == "movie":
        gk = "movie" if raw_lower.startswith("m/") else "other_movie"
        friendly, raw_lbl, desc = _MOVIE_GROUPS[gk]
        return ExplorerGroupClassification(
            root_key="movie",
            group_key=gk,
            group_friendly=friendly,
            group_raw=raw_lbl,
            group_description=desc,
        )

    if target.is_cdb_or_sig:
        return ExplorerGroupClassification(
            root_key="asset_bundles",
            group_key="masterdata_cdb",
            group_friendly="Master Data (CDB / Raw Only)",
            group_raw="a/masterdata_master_*",
            group_description=(
                "Raw Coneshell CDB and detached signature files (isolated from UnityPy)."
            ),
        )

    for gkey, prefixes, friendly, raw_lbl, desc in _ASSET_PREFIX_GROUPS:
        if any(_prefix_matches(base_lower, prefix) for prefix in prefixes):
            return ExplorerGroupClassification(
                root_key="asset_bundles",
                group_key=gkey,
                group_friendly=friendly,
                group_raw=raw_lbl,
                group_description=desc,
            )

    sub_key, sub_friendly, sub_raw, sub_desc = _extract_catchall_subgroup(
        base_lower, target.manifest_name
    )
    return ExplorerGroupClassification(
        root_key="asset_bundles",
        group_key="other",
        group_friendly="Other AssetBundles (a/)",
        group_raw="a/* (other)",
        group_description="Additional Unity AssetBundle prefixes grouped alphabetically.",
        subgroup_key=sub_key,
        subgroup_friendly=sub_friendly,
        subgroup_raw=sub_raw,
        subgroup_description=sub_desc,
    )


@dataclass(frozen=True)
class ExplorerNode:
    """Single node in the virtual CDN folder tree."""

    node_id: str
    parent_id: str | None
    node_kind: NodeKind
    friendly_label: str
    raw_label: str
    description: str
    manifest_label: str
    target: ExplorerTarget | None = None
    child_ids: tuple[str, ...] = ()
    file_count: int = 0
    total_bytes: int = 0


@dataclass(frozen=True)
class ExplorerSelectionSummary:
    """Deduplicated selection aggregate for handoff and regression tests."""

    targets: tuple[ExplorerTarget, ...]
    standard_targets: tuple[ExplorerTarget, ...]
    cdb_targets: tuple[ExplorerTarget, ...]
    file_count: int
    total_bytes: int
    visible_selected_count: int
    hidden_selected_count: int


@dataclass(frozen=True)
class ExplorerSelectionStats:
    """O(1) incremental selection aggregates for the bottom selection bar."""

    selected_count: int
    selected_bytes: int
    visible_selected_count: int
    hidden_selected_count: int
    cdb_selected_count: int
    cdb_selected_bytes: int

    @property
    def standard_selected_count(self) -> int:
        return max(0, self.selected_count - self.cdb_selected_count)

    @property
    def standard_selected_bytes(self) -> int:
        return max(0, self.selected_bytes - self.cdb_selected_bytes)


@dataclass(frozen=True)
class ExplorerItemRow:
    """Immutable Right-pane row projection (check state is queried live from the model)."""

    leaf_id: str
    folder_id: str
    target: ExplorerTarget


@dataclass(frozen=True)
class ExplorerItemPage:
    """Bounded fixed-window slice of descendant items for one Explorer folder."""

    folder_id: str
    rows: tuple[ExplorerItemRow, ...]
    offset: int
    limit: int
    total: int
    sort_key: ItemSortKey
    sort_desc: bool
    scoped: bool

    @property
    def page_count(self) -> int:
        if self.total <= 0:
            return 1
        return max(1, (self.total + self.limit - 1) // self.limit)

    @property
    def page_index(self) -> int:
        return self.offset // max(1, self.limit)

    @property
    def start_display(self) -> int:
        return (self.offset + 1) if self.rows else 0

    @property
    def end_display(self) -> int:
        return (self.offset + len(self.rows)) if self.rows else 0

    @property
    def has_prev(self) -> bool:
        return self.offset > 0

    @property
    def has_next(self) -> bool:
        return (self.offset + len(self.rows)) < self.total


@dataclass(frozen=True)
class ExplorerFilterResult:
    """Immutable view produced by ``CdnExplorerTree.filter_tree``."""

    query: str
    visible_node_ids: frozenset[str]
    visible_leaf_ids: frozenset[str]
    filtered_counts: dict[str, tuple[int, int]]
    matched_leaf_count: int
    total_leaf_count: int
    alias_resolution: AliasResolution | None
    alias_banner_text: str
    matched_glossary_codes: tuple[str, ...] = ()

    @property
    def is_filtered(self) -> bool:
        return bool(self.query.strip())


@dataclass(frozen=True)
class ExplorerHandoffPlan:
    """Download-tab handoff plan enforcing strict ``G-07`` CDB isolation."""

    action: HandoffAction
    standard_targets: tuple[ExplorerTarget, ...] = ()
    cdb_targets: tuple[ExplorerTarget, ...] = ()
    total_standard_bytes: int = 0
    total_cdb_bytes: int = 0
    warning_message: str = ""


def build_explorer_handoff_plan(targets: Sequence[ExplorerTarget]) -> ExplorerHandoffPlan:
    """Partition selected Explorer targets while isolating ``.cdb`` / ``.sig`` files."""
    deduped: list[ExplorerTarget] = []
    seen_ids: set[str] = set()
    for target in targets:
        if target.target_id in seen_ids:
            continue
        seen_ids.add(target.target_id)
        deduped.append(target)

    if not deduped:
        return ExplorerHandoffPlan(action="empty")

    standard: list[ExplorerTarget] = []
    cdb: list[ExplorerTarget] = []
    for target in deduped:
        if (
            target.is_cdb_or_sig
            or target.kind == "cdb"
            or _is_cdb_or_sig_path(target.raw_path, target.asset_name)
        ):
            cdb.append(target)
        else:
            standard.append(target)

    total_std = sum(t.size for t in standard)
    total_cdb = sum(t.size for t in cdb)

    if not standard:
        warning = (
            f"Selected {len(cdb)} Master Data (.cdb/.sig) file(s). "
            "CDB and signature files are isolated from Unity/audio/video download filters "
            "and must be acquired through the dedicated Master Data (CDB) panel."
        )
        return ExplorerHandoffPlan(
            action="cdb_only",
            cdb_targets=tuple(cdb),
            total_cdb_bytes=total_cdb,
            warning_message=warning,
        )

    warning = ""
    if cdb:
        warning = (
            f"Excluded {len(cdb)} Master Data (.cdb/.sig) file(s) from the Unity/media handoff "
            "because CDB/signature files are isolated to the dedicated Master Data (CDB) preset."
        )

    action: HandoffAction = "single_standard" if len(standard) == 1 else "multi_standard"
    return ExplorerHandoffPlan(
        action=action,
        standard_targets=tuple(standard),
        cdb_targets=tuple(cdb),
        total_standard_bytes=total_std,
        total_cdb_bytes=total_cdb,
        warning_message=warning,
    )


def explorer_target_to_metadata_match(target: ExplorerTarget) -> MetadataAssetMatch:
    """Convert one standard ``ExplorerTarget`` into a ``MetadataAssetMatch`` for queueing.

    Strictly refuses ``.cdb`` and ``.sig`` entries (Guardrail G-07).
    """
    if (
        target.is_cdb_or_sig
        or target.kind == "cdb"
        or _is_cdb_or_sig_path(target.raw_path, target.asset_name)
    ):
        raise ValueError(
            f"Refusing to convert CDB/signature target '{target.asset_name}' into a "
            "Unity/media download queue item (G-07 isolation)."
        )
    if target.kind not in ("asset_bundle", "sound", "movie"):
        raise ValueError(f"Unsupported Explorer target kind: {target.kind!r}")
    return MetadataAssetMatch(
        manifest_name=target.manifest_name,
        asset_name=target.asset_name,
        kind=target.kind,
        size=target.size,
        path=target.local_rel_path,
        hash=target.pool_token,
        matched_queries=("cdn_explorer",),
        match_roles=("explorer_selection",),
        match_evidence=("Selected directly from the CDN Explorer virtual folder tree.",),
        raw_path=target.raw_path,
        content_md5=target.content_md5,
    )


def _manifest_root_key(manifest: Any) -> RootKey:
    cls_name = type(manifest).__name__
    if cls_name == "SoundManifest" or str(getattr(manifest, "name", "")).casefold() == "soundmanifest":
        return "sound"
    if cls_name == "MovieManifest" or str(getattr(manifest, "name", "")).casefold() == "movie2manifest":
        return "movie"
    return "asset_bundles"


def _build_alias_banner(
    query: str,
    resolution: AliasResolution | None,
    *,
    matched_glossary_codes: Sequence[str],
    matched_leaf_count: int,
) -> str:
    """Compose a concise English-only banner string rendered outside the Treeview (G-06)."""
    parts: list[str] = []
    if resolution is not None:
        if resolution.blocked_reason:
            parts.append(f"Alias notice: {resolution.blocked_reason}")
        else:
            details: list[str] = []
            if resolution.resolved_unit_ids:
                uid_list = ", ".join(str(uid) for uid in resolution.resolved_unit_ids[:6])
                if len(resolution.resolved_unit_ids) > 6:
                    uid_list += f" (+{len(resolution.resolved_unit_ids) - 6} more)"
                details.append(f"Unit ID(s): {uid_list}")
            if resolution.cdn_prefixes:
                pfx = ", ".join(resolution.cdn_prefixes[:5])
                details.append(f"CDN prefixes: {pfx}")
            if details:
                prefix = "Ambiguous alias" if resolution.ambiguous else "Alias match"
                parts.append(f"{prefix} for '{query}': {'; '.join(details)}.")
            elif resolution.warnings:
                parts.append(f"Alias note: {resolution.warnings[0]}")
            elif resolution.summary_note and resolution.has_expansion:
                parts.append(resolution.summary_note)

    if matched_glossary_codes and not parts:
        codes = ", ".join(matched_glossary_codes[:5])
        parts.append(f"Glossary match for '{query}': {codes}.")

    if not parts:
        return ""
    return f"{' '.join(parts)} ({matched_leaf_count:,} matching file(s))"


def _match_explorer_glossary_terms(
    query: str,
    *,
    alias_resolution: AliasResolution | None = None,
) -> tuple[list[str], list[str]]:
    """Match Explorer glossary terms conservatively without prose over-expansion."""
    if alias_resolution is not None and alias_resolution.blocked_reason:
        return [], []
    cleaned = str(query or "").strip()
    if not cleaned or cleaned.isdigit():
        return [], []
    kw = cleaned.casefold()
    if len(kw) < 3 and kw not in _EXACT_CDN_ROOT_CODES:
        return [], []

    word_re = re.compile(rf"\b{re.escape(kw)}\b")
    glossary_codes: list[str] = []
    glossary_tokens: list[str] = []
    for term in ASSET_GLOSSARY:
        code = term.code.casefold()
        if code.endswith("/"):
            matched = kw == code
        elif len(code) >= 3:
            matched = (
                kw == code
                or code.startswith(kw)
                or bool(word_re.search(term.meaning.casefold()))
            )
        else:
            matched = False
        if matched:
            glossary_codes.append(term.code)
            glossary_tokens.append(code)
    # Map glossary codename "movie_subtitle" to its CDN bundle prefix.
    if "movie_subtitle" in glossary_tokens and "storydata_movie_" not in glossary_tokens:
        glossary_tokens.append("storydata_movie_")
    return glossary_codes, glossary_tokens


class CdnExplorerTree:
    """Pure headless virtual CDN folder tree with tri-state selection & alias search."""

    def __init__(
        self,
        *,
        nodes: dict[str, ExplorerNode],
        root_ids: tuple[str, ...],
        leaf_ids_by_node: dict[str, tuple[str, ...]],
        truth_version: int | None = None,
        manifest_count: int = 0,
    ) -> None:
        self._nodes: dict[str, ExplorerNode] = dict(nodes)
        self._root_ids: tuple[str, ...] = tuple(root_ids)
        self._leaf_ids_by_node: dict[str, tuple[str, ...]] = dict(leaf_ids_by_node)
        self._truth_version: int | None = truth_version
        self._manifest_count: int = manifest_count

        # Synthesize virtual top-level root "root:all" (CDN) defensively while
        # keeping the three real roots at parent_id=None and self._root_ids intact.
        if ROOT_ALL_ID not in self._leaf_ids_by_node:
            all_leaves: list[str] = []
            for rid in self._root_ids:
                all_leaves.extend(self._leaf_ids_by_node.get(rid, ()))
            self._leaf_ids_by_node[ROOT_ALL_ID] = tuple(all_leaves)
        if ROOT_ALL_ID not in self._nodes:
            total_root_bytes = sum(
                self._nodes[rid].total_bytes
                for rid in self._root_ids
                if rid in self._nodes
            )
            self._nodes[ROOT_ALL_ID] = ExplorerNode(
                node_id=ROOT_ALL_ID,
                parent_id=None,
                node_kind="virtual_root",
                friendly_label="CDN",
                raw_label="CDN",
                description="All loaded CDN manifests (AssetBundles, Sound, Movie).",
                manifest_label=f"{self._manifest_count} manifest(s)",
                child_ids=self._root_ids,
                file_count=len(self._leaf_ids_by_node[ROOT_ALL_ID]),
                total_bytes=total_root_bytes,
            )

        self._checked_leaf_ids: set[str] = set()
        self._container_ids: tuple[str, ...] = tuple(
            nid for nid, node in self._nodes.items() if node.node_kind != "file"
        )
        self._non_leaf_children: dict[str, tuple[str, ...]] = {
            nid: tuple(
                cid
                for cid in node.child_ids
                if cid in self._nodes and self._nodes[cid].node_kind != "file"
            )
            for nid, node in self._nodes.items()
            if node.node_kind != "file"
        }
        self._non_leaf_children[ROOT_ALL_ID] = self._root_ids

        # Navigation parent links (real roots link to ROOT_ALL_ID for navigation
        # only, keeping node.parent_id=None so get_ancestors(leaf) excludes CDN).
        self._folder_parent: dict[str, str | None] = {ROOT_ALL_ID: None}
        root_id_set = set(self._root_ids)
        for nid in self._container_ids:
            if nid == ROOT_ALL_ID:
                continue
            if nid in root_id_set:
                self._folder_parent[nid] = ROOT_ALL_ID
            else:
                self._folder_parent[nid] = self._nodes[nid].parent_id

        # Precompute folder ancestor chains (ending in ROOT_ALL_ID) and forward paths.
        self._folder_chain: dict[str, tuple[str, ...]] = {}
        self._folder_path_cache: dict[str, tuple[str, ...]] = {}
        for fid in self._container_ids:
            chain: list[str] = []
            cur: str | None = fid
            seen_chain: set[str] = set()
            while cur is not None and cur not in seen_chain:
                seen_chain.add(cur)
                chain.append(cur)
                cur = self._folder_parent.get(cur)
            if not chain or chain[-1] != ROOT_ALL_ID:
                chain.append(ROOT_ALL_ID)
            chain_tuple = tuple(chain)
            self._folder_chain[fid] = chain_tuple
            self._folder_path_cache[fid] = tuple(reversed(chain_tuple))

        # Precompute DFS folder order starting at ROOT_ALL_ID.
        dfs_folders: list[str] = []
        dfs_stack: list[str] = [ROOT_ALL_ID]
        seen_dfs: set[str] = set()
        while dfs_stack:
            fid = dfs_stack.pop()
            if fid in seen_dfs:
                continue
            seen_dfs.add(fid)
            dfs_folders.append(fid)
            children = self._non_leaf_children.get(fid, ())
            for cid in reversed(children):
                dfs_stack.append(cid)
        self._iter_folder_ids: tuple[str, ...] = tuple(dfs_folders)

        # Precompute qualified folder labels for cross-root / flattened views.
        self._qualified_labels_friendly: dict[str, str] = {}
        self._qualified_labels_raw: dict[str, str] = {}
        for fid in self._container_ids:
            if fid == ROOT_ALL_ID:
                self._qualified_labels_friendly[fid] = "CDN"
                self._qualified_labels_raw[fid] = "CDN"
                continue
            parts: list[str] = []
            for seg_id in self._folder_path_cache[fid]:
                if seg_id == ROOT_ALL_ID:
                    continue
                seg_node = self._nodes[seg_id]
                if seg_node.node_kind == "root":
                    parts.append(seg_node.friendly_label.split(" (", 1)[0].strip())
                elif seg_id == "grp:asset_bundles:other":
                    parts.append("Other")
                else:
                    parts.append(seg_node.friendly_label)
            self._qualified_labels_friendly[fid] = " / ".join(parts) if parts else self._nodes[fid].friendly_label
            self._qualified_labels_raw[fid] = self._nodes[fid].raw_label

        # O(1) incremental selection counters & protected two-slot scope cache.
        self._checked_count: dict[str, int] = {cid: 0 for cid in self._container_ids}
        self._sel_bytes: int = 0
        self._sel_cdb_count: int = 0
        self._sel_cdb_bytes: int = 0
        self._active_scope_key: frozenset[str] | None = None
        self._active_scope_total: dict[str, int] = {}
        self._active_scope_checked: dict[str, int] = {}
        self._scratch_scope_key: frozenset[str] | None = None
        self._scratch_scope_total: dict[str, int] = {}
        self._scratch_scope_checked: dict[str, int] = {}
        self._scope_rebuild_count: int = 0

        # Sort every container's leaf tuple once by (raw_path, manifest_name, pool_token)
        # while leaving node.child_ids and folder_children() order untouched.
        nodes = self._nodes

        def _path_sort_key(lid: str) -> tuple[str, str, str]:
            node = nodes.get(lid)
            target = node.target if node is not None else None
            if target is None:
                return ("", "", "")
            return (
                target.raw_path.casefold(),
                target.manifest_name.casefold(),
                target.pool_token,
            )

        for cid in self._container_ids:
            leaves = self._leaf_ids_by_node.get(cid, ())
            if len(leaves) > 1:
                self._leaf_ids_by_node[cid] = tuple(sorted(leaves, key=_path_sort_key))

        # Bounded 4-entry LRU cache for sorted/scoped item page IDs.
        self._page_order_cache: OrderedDict[
            tuple[str, int, str, bool, bool],
            tuple[frozenset[str] | None, tuple[str, ...]],
        ] = OrderedDict()

        # Precompute leaf order from ROOT_ALL_ID, CDB leaf set, and normalized search index.
        self._leaf_search_index: list[tuple[str, str, str, str, str]] = []
        self._leaf_order: dict[str, int] = {}
        cdb_leaves: set[str] = set()
        for order_idx, leaf_id in enumerate(self._leaf_ids_by_node.get(ROOT_ALL_ID, ())):
            leaf = self._nodes[leaf_id]
            target = leaf.target
            assert target is not None
            self._leaf_order[leaf_id] = order_idx
            if _is_target_cdb(target):
                cdb_leaves.add(leaf_id)
            anc_labels = " ".join(
                self._nodes[aid].friendly_label.casefold()
                for aid in self.get_ancestors(leaf_id)
            )
            self._leaf_search_index.append(
                (
                    leaf_id,
                    target.raw_path.casefold(),
                    target.asset_name.casefold(),
                    target.manifest_name.casefold(),
                    anc_labels,
                )
            )
        self._cdb_leaf_ids: frozenset[str] = frozenset(cdb_leaves)

    @property
    def top_folder_id(self) -> str:
        return ROOT_ALL_ID

    @property
    def folder_count(self) -> int:
        return len(self._iter_folder_ids)

    @property
    def truth_version(self) -> int | None:
        return self._truth_version

    @property
    def manifest_count(self) -> int:
        return self._manifest_count

    @property
    def root_ids(self) -> tuple[str, ...]:
        return self._root_ids

    @property
    def total_file_count(self) -> int:
        return len(self._leaf_search_index)

    @property
    def total_bytes(self) -> int:
        return sum(self._nodes[rid].total_bytes for rid in self._root_ids)

    @classmethod
    def from_targets(
        cls,
        targets: Iterable[ExplorerTarget],
        *,
        truth_version: int | None = None,
        manifest_count: int | None = None,
    ) -> "CdnExplorerTree":
        """Build a deterministic virtual folder tree from an iterable of ``ExplorerTarget``s."""
        deduped: dict[str, ExplorerTarget] = {}
        manifests_seen: set[str] = set()
        for target in targets:
            if target.target_id not in deduped:
                deduped[target.target_id] = target
                if target.manifest_name:
                    manifests_seen.add(target.manifest_name)

        # Group targets deterministically: root -> group -> optional subgroup -> leaves.
        root_groups: dict[RootKey, dict[str, dict[str, Any]]] = {
            rk: {} for rk in ROOT_ORDER
        }
        for target in sorted(
            deduped.values(),
            key=lambda t: (
                ROOT_ORDER.index(t.root_key),
                t.raw_path.casefold(),
                t.manifest_name.casefold(),
                t.pool_token,
            ),
        ):
            g = classify_explorer_group(target)
            gmap = root_groups[g.root_key]
            gentry = gmap.get(g.group_key)
            if gentry is None:
                gentry = {
                    "friendly": g.group_friendly,
                    "raw": g.group_raw,
                    "description": g.group_description,
                    "subgroups": {},
                    "targets": [],
                }
                gmap[g.group_key] = gentry
            if g.subgroup_key is not None:
                smap = gentry["subgroups"]
                sentry = smap.get(g.subgroup_key)
                if sentry is None:
                    sentry = {
                        "friendly": g.subgroup_friendly or g.subgroup_key,
                        "raw": g.subgroup_raw or g.subgroup_key,
                        "description": g.subgroup_description,
                        "targets": [],
                    }
                    smap[g.subgroup_key] = sentry
                sentry["targets"].append(target)
            else:
                gentry["targets"].append(target)

        nodes: dict[str, ExplorerNode] = {}
        leaf_ids_by_node: dict[str, tuple[str, ...]] = {}
        root_ids: list[str] = []

        asset_group_order = [
            "masterdata_cdb",
            *(item[0] for item in _ASSET_PREFIX_GROUPS),
            "other",
        ]
        sound_group_order = ["voice", "bgm", "se", "other_sound"]
        movie_group_order = ["movie", "other_movie"]
        order_lookup: dict[RootKey, dict[str, int]] = {
            "asset_bundles": {k: idx for idx, k in enumerate(asset_group_order)},
            "sound": {k: idx for idx, k in enumerate(sound_group_order)},
            "movie": {k: idx for idx, k in enumerate(movie_group_order)},
        }

        for root_key in ROOT_ORDER:
            root_id = f"root:{root_key}"
            root_ids.append(root_id)
            root_friendly, root_raw, root_desc = _ROOT_META[root_key]
            group_child_ids: list[str] = []
            root_leaves: list[str] = []
            root_bytes = 0

            gmap = root_groups[root_key]
            sorted_group_keys = sorted(
                gmap.keys(),
                key=lambda k: (order_lookup[root_key].get(k, 999), k),
            )
            for gkey in sorted_group_keys:
                gentry = gmap[gkey]
                group_id = f"grp:{root_key}:{gkey}"
                group_child_ids.append(group_id)
                group_leaves: list[str] = []
                group_bytes = 0
                group_children: list[str] = []

                smap = gentry["subgroups"]
                if smap:
                    for skey in sorted(smap.keys()):
                        sentry = smap[skey]
                        sub_id = f"sub:{root_key}:{gkey}:{skey}"
                        group_children.append(sub_id)
                        sub_leaves: list[str] = []
                        sub_bytes = 0
                        for target in sentry["targets"]:
                            leaf_id = f"leaf:{target.target_id}"
                            nodes[leaf_id] = ExplorerNode(
                                node_id=leaf_id,
                                parent_id=sub_id,
                                node_kind="file",
                                friendly_label=target.asset_name,
                                raw_label=target.raw_path,
                                description=target.raw_path,
                                manifest_label=target.manifest_name,
                                target=target,
                                child_ids=(),
                                file_count=1,
                                total_bytes=target.size,
                            )
                            leaf_ids_by_node[leaf_id] = (leaf_id,)
                            sub_leaves.append(leaf_id)
                            sub_bytes += target.size

                        nodes[sub_id] = ExplorerNode(
                            node_id=sub_id,
                            parent_id=group_id,
                            node_kind="subgroup",
                            friendly_label=sentry["friendly"],
                            raw_label=sentry["raw"],
                            description=sentry["description"],
                            manifest_label=f"{len(sub_leaves):,} file(s)",
                            child_ids=tuple(sub_leaves),
                            file_count=len(sub_leaves),
                            total_bytes=sub_bytes,
                        )
                        leaf_ids_by_node[sub_id] = tuple(sub_leaves)
                        group_leaves.extend(sub_leaves)
                        group_bytes += sub_bytes
                else:
                    for target in gentry["targets"]:
                        leaf_id = f"leaf:{target.target_id}"
                        nodes[leaf_id] = ExplorerNode(
                            node_id=leaf_id,
                            parent_id=group_id,
                            node_kind="file",
                            friendly_label=target.asset_name,
                            raw_label=target.raw_path,
                            description=target.raw_path,
                            manifest_label=target.manifest_name,
                            target=target,
                            child_ids=(),
                            file_count=1,
                            total_bytes=target.size,
                        )
                        leaf_ids_by_node[leaf_id] = (leaf_id,)
                        group_children.append(leaf_id)
                        group_leaves.append(leaf_id)
                        group_bytes += target.size

                group_manifests = sorted(
                    {
                        nodes[lid].target.manifest_name
                        for lid in group_leaves
                        if nodes[lid].target is not None and nodes[lid].target.manifest_name
                    }
                )
                if len(group_manifests) == 1:
                    manifest_lbl = group_manifests[0]
                elif group_manifests:
                    manifest_lbl = f"{len(group_manifests)} manifests"
                else:
                    manifest_lbl = "-"

                nodes[group_id] = ExplorerNode(
                    node_id=group_id,
                    parent_id=root_id,
                    node_kind="group",
                    friendly_label=gentry["friendly"],
                    raw_label=gentry["raw"],
                    description=gentry["description"],
                    manifest_label=manifest_lbl,
                    child_ids=tuple(group_children),
                    file_count=len(group_leaves),
                    total_bytes=group_bytes,
                )
                leaf_ids_by_node[group_id] = tuple(group_leaves)
                root_leaves.extend(group_leaves)
                root_bytes += group_bytes

            nodes[root_id] = ExplorerNode(
                node_id=root_id,
                parent_id=None,
                node_kind="root",
                friendly_label=root_friendly,
                raw_label=root_raw,
                description=root_desc,
                manifest_label=f"{len(group_child_ids)} group(s)",
                child_ids=tuple(group_child_ids),
                file_count=len(root_leaves),
                total_bytes=root_bytes,
            )
            leaf_ids_by_node[root_id] = tuple(root_leaves)

        resolved_manifest_count = (
            int(manifest_count) if manifest_count is not None else len(manifests_seen)
        )
        return cls(
            nodes=nodes,
            root_ids=tuple(root_ids),
            leaf_ids_by_node=leaf_ids_by_node,
            truth_version=truth_version,
            manifest_count=resolved_manifest_count,
        )

    @classmethod
    def from_manifests(
        cls,
        manifests: Sequence[Any],
        *,
        truth_version: int | None = None,
        base_dir: Path | None = None,
        cancel_event: threading.Event | None = None,
        on_manifest_progress: Callable[[int, int, str], None] | None = None,
    ) -> "CdnExplorerTree":
        """Read manifest entries off the UI thread and construct a ``CdnExplorerTree``."""
        targets: list[ExplorerTarget] = []
        total = len(manifests)
        for idx, manifest in enumerate(manifests, start=1):
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("CDN Explorer manifest load cancelled.")
            manifest_name = str(getattr(manifest, "name", "") or "").strip()
            if on_manifest_progress is not None:
                on_manifest_progress(idx, total, manifest_name)
            root_key = _manifest_root_key(manifest)
            manifest_base = base_dir if base_dir is not None else getattr(manifest, "_base_dir", None)
            items = manifest.get_files("") if hasattr(manifest, "get_files") else getattr(manifest, "files", ())
            for item in items:
                targets.append(
                    ExplorerTarget.from_manifest_item(
                        item,
                        manifest_name=manifest_name,
                        root_key=root_key,
                        base_dir=manifest_base,
                    )
                )
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("CDN Explorer manifest load cancelled.")
        return cls.from_targets(
            targets,
            truth_version=truth_version,
            manifest_count=total,
        )

    def get_node(self, node_id: str) -> ExplorerNode | None:
        return self._nodes.get(node_id)

    def is_folder(self, node_id: str) -> bool:
        node = self._nodes.get(node_id)
        return node is not None and node.node_kind != "file"

    def folder_children(
        self,
        folder_id: str,
        *,
        visible_node_ids: frozenset[str] | None = None,
    ) -> tuple[str, ...]:
        """Return only folder child IDs under ``folder_id`` (zero file leaves or sentinels)."""
        children = self._non_leaf_children.get(folder_id, ())
        if visible_node_ids is None:
            return children
        return tuple(cid for cid in children if cid in visible_node_ids)

    def folder_parent(self, folder_id: str) -> str | None:
        return self._folder_parent.get(folder_id)

    def folder_path(self, folder_id: str) -> tuple[str, ...]:
        return self._folder_path_cache.get(folder_id, ())

    def iter_folder_ids(self) -> tuple[str, ...]:
        return self._iter_folder_ids

    def nearest_existing_folder(self, path: Sequence[str]) -> str:
        """Return the deepest folder ID in ``path`` present in this model, else ``root:all``."""
        for fid in reversed(path):
            if self.is_folder(fid):
                return fid
        return ROOT_ALL_ID

    def qualified_folder_label(self, folder_id: str, *, show_raw_path: bool = False) -> str:
        """Return a cross-root unambiguous folder label for the Right-pane Folder column."""
        if show_raw_path:
            return self._qualified_labels_raw.get(folder_id, "")
        return self._qualified_labels_friendly.get(folder_id, "")

    def get_children(
        self,
        node_id: str,
        *,
        visible_node_ids: frozenset[str] | None = None,
    ) -> tuple[str, ...]:
        node = self._nodes.get(node_id)
        if node is None:
            return ()
        if visible_node_ids is None:
            return node.child_ids
        return tuple(cid for cid in node.child_ids if cid in visible_node_ids)

    def get_ancestors(self, node_id: str) -> tuple[str, ...]:
        ancestors: list[str] = []
        current = self._nodes.get(node_id)
        while current is not None and current.parent_id is not None:
            ancestors.append(current.parent_id)
            current = self._nodes.get(current.parent_id)
        return tuple(ancestors)

    def _leaf_in_folder(self, leaf_id: str, folder_id: str) -> bool:
        if folder_id == ROOT_ALL_ID:
            return True
        node = self._nodes.get(leaf_id)
        if node is None or node.node_kind != "file" or node.parent_id is None:
            return False
        return folder_id in self._folder_chain.get(node.parent_id, ())

    def _active_descendant_leaves(
        self,
        node_id: str,
        visible_leaf_ids: frozenset[str] | None = None,
    ) -> tuple[str, ...]:
        leaves = self._leaf_ids_by_node.get(node_id, ())
        if visible_leaf_ids is None:
            return leaves
        if len(visible_leaf_ids) == 0:
            return ()
        if len(visible_leaf_ids) * 8 < len(leaves):
            matched = [
                lid
                for lid in visible_leaf_ids
                if lid in self._leaf_order and self._leaf_in_folder(lid, node_id)
            ]
            matched.sort(key=self._leaf_order.__getitem__)
            return tuple(matched)
        return tuple(lid for lid in leaves if lid in visible_leaf_ids)

    def _build_scope_maps(
        self,
        visible_leaf_ids: frozenset[str],
    ) -> tuple[dict[str, int], dict[str, int]]:
        total_by_parent: Counter[str] = Counter()
        checked_by_parent: Counter[str] = Counter()
        nodes = self._nodes
        checked_set = self._checked_leaf_ids
        for lid in visible_leaf_ids:
            node = nodes.get(lid)
            if node is None or node.node_kind != "file" or node.parent_id is None:
                continue
            pid = node.parent_id
            total_by_parent[pid] += 1
            if lid in checked_set:
                checked_by_parent[pid] += 1

        scope_total: dict[str, int] = {ROOT_ALL_ID: 0}
        scope_checked: dict[str, int] = {}
        folder_chain = self._folder_chain
        for pid, cnt in total_by_parent.items():
            for cid in folder_chain.get(pid, ()):
                scope_total[cid] = scope_total.get(cid, 0) + cnt
        for pid, cnt in checked_by_parent.items():
            for cid in folder_chain.get(pid, ()):
                scope_checked[cid] = scope_checked.get(cid, 0) + cnt
        return scope_total, scope_checked

    def _resolve_scope_maps(
        self,
        visible_leaf_ids: frozenset[str],
    ) -> tuple[dict[str, int], dict[str, int]]:
        if visible_leaf_ids is self._active_scope_key:
            return self._active_scope_total, self._active_scope_checked
        if visible_leaf_ids is self._scratch_scope_key:
            return self._scratch_scope_total, self._scratch_scope_checked
        self._scope_rebuild_count += 1
        scope_total, scope_checked = self._build_scope_maps(visible_leaf_ids)
        self._scratch_scope_key = visible_leaf_ids
        self._scratch_scope_total = scope_total
        self._scratch_scope_checked = scope_checked
        return scope_total, scope_checked

    def _set_leaf_checked(self, leaf_id: str, checked: bool) -> bool:
        """Single atomic mutation point for checking/unchecking one file leaf."""
        node = self._nodes.get(leaf_id)
        if node is None or node.node_kind != "file" or node.parent_id is None:
            return False
        if checked:
            if leaf_id in self._checked_leaf_ids:
                return False
            self._checked_leaf_ids.add(leaf_id)
            delta = 1
        else:
            if leaf_id not in self._checked_leaf_ids:
                return False
            self._checked_leaf_ids.remove(leaf_id)
            delta = -1

        size = node.total_bytes
        self._sel_bytes += delta * size
        if leaf_id in self._cdb_leaf_ids:
            self._sel_cdb_count += delta
            self._sel_cdb_bytes += delta * size

        in_active = (
            self._active_scope_key is not None and leaf_id in self._active_scope_key
        )
        in_scratch = (
            self._scratch_scope_key is not None and leaf_id in self._scratch_scope_key
        )
        for cid in self._folder_chain.get(node.parent_id, ()):
            self._checked_count[cid] = self._checked_count.get(cid, 0) + delta
            if in_active:
                self._active_scope_checked[cid] = (
                    self._active_scope_checked.get(cid, 0) + delta
                )
            if in_scratch:
                self._scratch_scope_checked[cid] = (
                    self._scratch_scope_checked.get(cid, 0) + delta
                )
        return True

    def _set_leaves_checked_batch(self, leaf_ids: Iterable[str], checked: bool) -> int:
        """Single atomic batch mutation point with parent-delta counter aggregation."""
        nodes = self._nodes
        checked_set = self._checked_leaf_ids
        cdb_set = self._cdb_leaf_ids
        active_scope = self._active_scope_key
        scratch_scope = self._scratch_scope_key

        total_deltas: Counter[str] = Counter()
        active_deltas: Counter[str] = Counter()
        scratch_deltas: Counter[str] = Counter()
        changed_count = 0
        bytes_delta = 0
        cdb_count_delta = 0
        cdb_bytes_delta = 0

        for leaf_id in leaf_ids:
            node = nodes.get(leaf_id)
            if node is None or node.node_kind != "file" or node.parent_id is None:
                continue
            if checked:
                if leaf_id in checked_set:
                    continue
                checked_set.add(leaf_id)
                delta = 1
            else:
                if leaf_id not in checked_set:
                    continue
                checked_set.remove(leaf_id)
                delta = -1

            changed_count += 1
            size = node.total_bytes
            bytes_delta += delta * size
            if leaf_id in cdb_set:
                cdb_count_delta += delta
                cdb_bytes_delta += delta * size

            pid = node.parent_id
            total_deltas[pid] += delta
            if active_scope is not None and leaf_id in active_scope:
                active_deltas[pid] += delta
            if scratch_scope is not None and leaf_id in scratch_scope:
                scratch_deltas[pid] += delta

        if changed_count == 0:
            return 0

        self._sel_bytes += bytes_delta
        self._sel_cdb_count += cdb_count_delta
        self._sel_cdb_bytes += cdb_bytes_delta

        folder_chain = self._folder_chain
        for pid, d in total_deltas.items():
            for cid in folder_chain.get(pid, ()):
                self._checked_count[cid] = self._checked_count.get(cid, 0) + d
        for pid, d in active_deltas.items():
            for cid in folder_chain.get(pid, ()):
                self._active_scope_checked[cid] = (
                    self._active_scope_checked.get(cid, 0) + d
                )
        for pid, d in scratch_deltas.items():
            for cid in folder_chain.get(pid, ()):
                self._scratch_scope_checked[cid] = (
                    self._scratch_scope_checked.get(cid, 0) + d
                )
        return changed_count

    def item_count(
        self,
        folder_id: str,
        *,
        visible_leaf_ids: frozenset[str] | None = None,
    ) -> int:
        """Return O(1) descendant file count under ``folder_id`` (optionally filter-scoped)."""
        node = self._nodes.get(folder_id)
        if node is None or node.node_kind == "file":
            return 0
        if visible_leaf_ids is None:
            return node.file_count
        scope_total, _ = self._resolve_scope_maps(visible_leaf_ids)
        return scope_total.get(folder_id, 0)

    def get_check_state(
        self,
        node_id: str,
        *,
        visible_leaf_ids: frozenset[str] | None = None,
    ) -> CheckState:
        """Return O(1) tri-state check status for a file or container node."""
        node = self._nodes.get(node_id)
        if node is None:
            return "unchecked"
        if node.node_kind == "file":
            return "checked" if node_id in self._checked_leaf_ids else "unchecked"

        if visible_leaf_ids is None:
            total = node.file_count
            checked = self._checked_count.get(node_id, 0)
        else:
            scope_total, scope_checked = self._resolve_scope_maps(visible_leaf_ids)
            total = scope_total.get(node_id, 0)
            checked = scope_checked.get(node_id, 0)

        if total == 0:
            return "unchecked"
        if checked <= 0:
            return "unchecked"
        if checked >= total:
            return "checked"
        return "partial"

    def toggle_node(
        self,
        node_id: str,
        *,
        visible_leaf_ids: frozenset[str] | None = None,
    ) -> tuple[str, ...]:
        """Toggle a leaf or folder tri-state and return affected node IDs."""
        node = self._nodes.get(node_id)
        if node is None:
            return ()

        if node.node_kind == "file":
            new_checked = node_id not in self._checked_leaf_ids
            self._set_leaf_checked(node_id, new_checked)
            chain = self._folder_chain.get(node.parent_id, ()) if node.parent_id is not None else ()
            return (node_id, *chain)

        if self.item_count(node_id, visible_leaf_ids=visible_leaf_ids) == 0:
            return ()
        current_state = self.get_check_state(node_id, visible_leaf_ids=visible_leaf_ids)
        active_leaves = self._active_descendant_leaves(node_id, visible_leaf_ids)
        if not active_leaves:
            return ()
        self._set_leaves_checked_batch(active_leaves, current_state != "checked")

        # Return only container nodes (self, non-leaf descendants, and folder ancestors)
        # so toggling a folder with 50k+ leaves never allocates/returns 50k IDs.
        affected: list[str] = [node_id]
        stack = list(self._non_leaf_children.get(node_id, ()))
        while stack:
            cid = stack.pop()
            affected.append(cid)
            stack.extend(self._non_leaf_children.get(cid, ()))
        affected.extend(self._folder_chain.get(node_id, ()))
        return tuple(dict.fromkeys(affected))

    def clear_selection(self) -> tuple[str, ...]:
        """Uncheck every selected file and zero all counters in O(containers)."""
        if not self._checked_leaf_ids:
            return ()
        self._checked_leaf_ids.clear()
        for cid in self._checked_count:
            self._checked_count[cid] = 0
        self._sel_bytes = 0
        self._sel_cdb_count = 0
        self._sel_cdb_bytes = 0
        if self._active_scope_key is not None:
            self._active_scope_checked.clear()
        if self._scratch_scope_key is not None:
            self._scratch_scope_checked.clear()
        return self._container_ids

    def get_checked_leaf_ids(self) -> frozenset[str]:
        """Return an immutable snapshot of currently checked file leaf IDs."""
        return frozenset(self._checked_leaf_ids)

    def restore_checked_leaf_ids(self, leaf_ids: Iterable[str]) -> int:
        """Restore valid file leaf selections that still exist in this tree."""
        return self._set_leaves_checked_batch(leaf_ids, True)

    def get_selection_stats(
        self,
        *,
        visible_leaf_ids: frozenset[str] | None = None,
    ) -> ExplorerSelectionStats:
        """Return O(1) incremental selection counts/bytes without building target tuples."""
        total = len(self._checked_leaf_ids)
        if visible_leaf_ids is None:
            visible_count = total
            hidden_count = 0
        else:
            _, scope_checked = self._resolve_scope_maps(visible_leaf_ids)
            visible_count = scope_checked.get(ROOT_ALL_ID, 0)
            hidden_count = total - visible_count
        return ExplorerSelectionStats(
            selected_count=total,
            selected_bytes=self._sel_bytes,
            visible_selected_count=visible_count,
            hidden_selected_count=hidden_count,
            cdb_selected_count=self._sel_cdb_count,
            cdb_selected_bytes=self._sel_cdb_bytes,
        )

    def get_selected_targets(self) -> tuple[ExplorerTarget, ...]:
        """Build and sort full selected ``ExplorerTarget`` tuples (handoff/tests only)."""
        targets = [
            self._nodes[lid].target
            for lid in self._checked_leaf_ids
            if lid in self._nodes and self._nodes[lid].target is not None
        ]
        targets.sort(
            key=lambda t: (
                ROOT_ORDER.index(t.root_key),
                t.raw_path.casefold(),
                t.manifest_name.casefold(),
                t.pool_token,
            )
        )
        return tuple(targets)

    def get_selection_summary(
        self,
        *,
        visible_leaf_ids: frozenset[str] | None = None,
    ) -> ExplorerSelectionSummary:
        """Build full selection summary with target tuples (handoff/tests only)."""
        targets = self.get_selected_targets()
        standard = tuple(t for t in targets if not _is_target_cdb(t))
        cdb = tuple(t for t in targets if _is_target_cdb(t))
        total = len(targets)
        if visible_leaf_ids is None:
            visible_count = total
            hidden_count = 0
        else:
            visible_count = sum(1 for lid in self._checked_leaf_ids if lid in visible_leaf_ids)
            hidden_count = total - visible_count
        return ExplorerSelectionSummary(
            targets=targets,
            standard_targets=standard,
            cdb_targets=cdb,
            file_count=total,
            total_bytes=sum(t.size for t in targets),
            visible_selected_count=visible_count,
            hidden_selected_count=hidden_count,
        )

    def _ordered_folder_leaf_ids(
        self,
        folder_id: str,
        *,
        visible_leaf_ids: frozenset[str] | None = None,
        sort_key: ItemSortKey = "path",
        sort_desc: bool = False,
        show_raw_path: bool = False,
    ) -> tuple[str, ...]:
        if visible_leaf_ids is None and sort_key == "path" and not sort_desc:
            return self._leaf_ids_by_node.get(folder_id, ())

        raw_flag = bool(show_raw_path) if sort_key == "folder" else False
        scope_id = 0 if visible_leaf_ids is None else id(visible_leaf_ids)
        cache_key = (folder_id, scope_id, sort_key, bool(sort_desc), raw_flag)
        cached = self._page_order_cache.get(cache_key)
        if cached is not None and cached[0] is visible_leaf_ids:
            self._page_order_cache.move_to_end(cache_key)
            return cached[1]

        if visible_leaf_ids is None:
            leaves = self._leaf_ids_by_node.get(folder_id, ())
        else:
            leaves = self._active_descendant_leaves(folder_id, visible_leaf_ids)
        nodes = self._nodes
        if not leaves:
            ordered: tuple[str, ...] = ()
        elif sort_key == "path":
            if sort_desc:
                ordered = tuple(
                    sorted(
                        leaves,
                        key=lambda lid: nodes[lid].target.raw_path.casefold(),  # type: ignore[union-attr]
                        reverse=True,
                    )
                )
            else:
                ordered = leaves
        else:
            if sort_key == "size":
                if sort_desc:
                    ordered = tuple(
                        sorted(
                            leaves,
                            key=lambda lid: (
                                -nodes[lid].target.size,  # type: ignore[union-attr]
                                nodes[lid].target.raw_path.casefold(),  # type: ignore[union-attr]
                                nodes[lid].target.manifest_name.casefold(),  # type: ignore[union-attr]
                                nodes[lid].target.pool_token,  # type: ignore[union-attr]
                            ),
                        )
                    )
                else:
                    ordered = tuple(
                        sorted(
                            leaves,
                            key=lambda lid: (
                                nodes[lid].target.size,  # type: ignore[union-attr]
                                nodes[lid].target.raw_path.casefold(),  # type: ignore[union-attr]
                                nodes[lid].target.manifest_name.casefold(),  # type: ignore[union-attr]
                                nodes[lid].target.pool_token,  # type: ignore[union-attr]
                            ),
                        )
                    )
            else:
                if sort_key == "name":
                    primary_fn = lambda lid: nodes[lid].target.asset_name.casefold()  # type: ignore[union-attr]
                elif sort_key == "type":
                    primary_fn = lambda lid: icon_key_for_target(nodes[lid].target)  # type: ignore[arg-type]
                elif sort_key == "manifest":
                    primary_fn = lambda lid: nodes[lid].target.manifest_name.casefold()  # type: ignore[union-attr]
                else:  # "folder"
                    qmap = self._qualified_labels_raw if raw_flag else self._qualified_labels_friendly
                    primary_fn = lambda lid: qmap.get(nodes[lid].parent_id or ROOT_ALL_ID, "").casefold()

                if not sort_desc:
                    ordered = tuple(
                        sorted(
                            leaves,
                            key=lambda lid: (
                                primary_fn(lid),
                                nodes[lid].target.raw_path.casefold(),  # type: ignore[union-attr]
                                nodes[lid].target.manifest_name.casefold(),  # type: ignore[union-attr]
                                nodes[lid].target.pool_token,  # type: ignore[union-attr]
                            ),
                        )
                    )
                else:
                    # Two-pass stable sort preserves deterministic ascending tiebreakers
                    # while sorting the primary column descending.
                    tie_sorted = sorted(
                        leaves,
                        key=lambda lid: (
                            nodes[lid].target.raw_path.casefold(),  # type: ignore[union-attr]
                            nodes[lid].target.manifest_name.casefold(),  # type: ignore[union-attr]
                            nodes[lid].target.pool_token,  # type: ignore[union-attr]
                        ),
                    )
                    tie_sorted.sort(key=primary_fn, reverse=True)
                    ordered = tuple(tie_sorted)

        self._page_order_cache[cache_key] = (visible_leaf_ids, ordered)
        self._page_order_cache.move_to_end(cache_key)
        while len(self._page_order_cache) > ITEM_PAGE_CACHE_MAX_SIZE:
            self._page_order_cache.popitem(last=False)
        return ordered

    def get_item_page(
        self,
        folder_id: str,
        offset: int = 0,
        limit: int = MAX_ITEM_PAGE_SIZE,
        *,
        visible_leaf_ids: frozenset[str] | None = None,
        sort_key: ItemSortKey = "path",
        sort_desc: bool = False,
        show_raw_path: bool = False,
    ) -> ExplorerItemPage:
        """Return one bounded immutable page (<= 250 rows) of descendant files."""
        clamped_limit = max(1, min(int(limit), MAX_ITEM_PAGE_SIZE))
        resolved_sort: ItemSortKey = sort_key if sort_key in _VALID_ITEM_SORT_KEYS else "path"
        scoped = visible_leaf_ids is not None
        if not self.is_folder(folder_id):
            return ExplorerItemPage(
                folder_id=folder_id,
                rows=(),
                offset=0,
                limit=clamped_limit,
                total=0,
                sort_key=resolved_sort,
                sort_desc=bool(sort_desc),
                scoped=scoped,
            )

        ordered_ids = self._ordered_folder_leaf_ids(
            folder_id,
            visible_leaf_ids=visible_leaf_ids,
            sort_key=resolved_sort,
            sort_desc=bool(sort_desc),
            show_raw_path=bool(show_raw_path),
        )
        total = len(ordered_ids)
        page_count = max(1, (total + clamped_limit - 1) // clamped_limit) if total > 0 else 1
        max_offset = (page_count - 1) * clamped_limit
        req = max(0, int(offset))
        clamped_offset = min((req // clamped_limit) * clamped_limit, max_offset)
        page_ids = ordered_ids[clamped_offset : clamped_offset + clamped_limit]
        nodes = self._nodes
        rows = tuple(
            ExplorerItemRow(
                leaf_id=lid,
                folder_id=nodes[lid].parent_id or ROOT_ALL_ID,
                target=nodes[lid].target,  # type: ignore[arg-type]
            )
            for lid in page_ids
            if lid in nodes and nodes[lid].target is not None
        )
        return ExplorerItemPage(
            folder_id=folder_id,
            rows=rows,
            offset=clamped_offset,
            limit=clamped_limit,
            total=total,
            sort_key=resolved_sort,
            sort_desc=bool(sort_desc),
            scoped=scoped,
        )

    def format_node_label(
        self,
        node_id: str,
        *,
        show_raw_path: bool = False,
        visible_leaf_ids: frozenset[str] | None = None,
    ) -> str:
        node = self._nodes.get(node_id)
        if node is None:
            return ""
        state = self.get_check_state(node_id, visible_leaf_ids=visible_leaf_ids)
        label = node.raw_label if show_raw_path else node.friendly_label
        return f"{CHECK_MARKERS[state]} {label}"

    def format_node_count_size(
        self,
        node_id: str,
        *,
        filter_result: ExplorerFilterResult | None = None,
    ) -> str:
        node = self._nodes.get(node_id)
        if node is None:
            return ""
        if node.node_kind == "file":
            return format_bytes(node.total_bytes)
        if filter_result is not None and filter_result.is_filtered:
            matched_cnt, matched_bytes = filter_result.filtered_counts.get(node_id, (0, 0))
            return f"{matched_cnt:,} / {node.file_count:,} ({format_bytes(matched_bytes)})"
        return f"{node.file_count:,} ({format_bytes(node.total_bytes)})"

    def format_folder_compact_count(
        self,
        node_id: str,
        *,
        filter_result: ExplorerFilterResult | None = None,
    ) -> str:
        """Format compact file count for the Left-pane ``Items`` column."""
        node = self._nodes.get(node_id)
        if node is None or node.node_kind == "file":
            return ""
        if filter_result is not None and filter_result.is_filtered:
            matched_cnt, _ = filter_result.filtered_counts.get(node_id, (0, 0))
            return f"{_compact_count_text(matched_cnt)}/{_compact_count_text(node.file_count)}"
        return f"{node.file_count:,}"

    def filter_tree(
        self,
        query: str,
        *,
        alias_catalog: AliasCatalog | None = None,
    ) -> ExplorerFilterResult:
        """Filter tree nodes globally across all roots and prime the active scope cache."""
        for cache_key in [
            ck for ck, entry in self._page_order_cache.items() if entry[0] is not None
        ]:
            self._page_order_cache.pop(cache_key, None)

        cleaned = str(query or "").strip()
        total_leaves = len(self._leaf_search_index)
        if not cleaned:
            self._active_scope_key = None
            self._active_scope_total.clear()
            self._active_scope_checked.clear()
            self._scratch_scope_key = None
            self._scratch_scope_total.clear()
            self._scratch_scope_checked.clear()
            all_nodes = frozenset(self._nodes.keys())
            all_leaves = frozenset(item[0] for item in self._leaf_search_index)
            counts = {
                nid: (node.file_count, node.total_bytes)
                for nid, node in self._nodes.items()
            }
            return ExplorerFilterResult(
                query="",
                visible_node_ids=all_nodes,
                visible_leaf_ids=all_leaves,
                filtered_counts=counts,
                matched_leaf_count=total_leaves,
                total_leaf_count=total_leaves,
                alias_resolution=None,
                alias_banner_text="",
                matched_glossary_codes=(),
            )

        kw = cleaned.casefold()
        resolution: AliasResolution | None = None
        unit_id_re: re.Pattern[str] | None = None
        cdn_prefixes: tuple[str, ...] = ()

        if alias_catalog is not None:
            try:
                resolution = alias_catalog.resolve(cleaned)
            except Exception:
                resolution = None

        if resolution is not None and not resolution.blocked_reason:
            if resolution.resolved_unit_ids:
                uid_alts = "|".join(
                    re.escape(str(uid)) for uid in resolution.resolved_unit_ids
                )
                # Boundary-safe unit ID regex so 6-digit unit IDs never false-match
                # 7-digit story IDs or longer numeric tokens.
                unit_id_re = re.compile(rf"(?<!\d)(?:{uid_alts})(?!\d)")
            cdn_prefixes = tuple(
                str(p).strip().casefold()
                for p in resolution.cdn_prefixes
                if str(p).strip()
            )

        glossary_codes, glossary_tokens = _match_explorer_glossary_terms(
            cleaned, alias_resolution=resolution
        )

        matched_leaves: set[str] = set()
        for leaf_id, raw_lower, name_lower, manifest_lower, anc_labels in self._leaf_search_index:
            hit = (
                kw in raw_lower
                or kw in name_lower
                or kw in manifest_lower
                or kw in anc_labels
            )
            if not hit and unit_id_re is not None:
                if unit_id_re.search(raw_lower) or unit_id_re.search(name_lower):
                    hit = True
            if not hit and cdn_prefixes:
                for pfx in cdn_prefixes:
                    if "/" in pfx:
                        if raw_lower.startswith(pfx):
                            hit = True
                            break
                    elif pfx in raw_lower or pfx in manifest_lower:
                        hit = True
                        break
            if not hit and glossary_tokens:
                for gtok in glossary_tokens:
                    if gtok.endswith("/"):
                        if raw_lower.startswith(gtok):
                            hit = True
                            break
                    elif gtok in raw_lower or gtok in anc_labels:
                        hit = True
                        break
            if hit:
                matched_leaves.add(leaf_id)

        visible_nodes: set[str] = set(matched_leaves)
        visible_nodes.add(ROOT_ALL_ID)
        filtered_counts: dict[str, list[int]] = {ROOT_ALL_ID: [0, 0]}
        nodes = self._nodes
        folder_chain = self._folder_chain
        for leaf_id in matched_leaves:
            leaf_node = nodes[leaf_id]
            leaf_size = leaf_node.total_bytes
            filtered_counts[leaf_id] = [1, leaf_size]
            if leaf_node.parent_id is not None:
                for cid in folder_chain.get(leaf_node.parent_id, ()):
                    visible_nodes.add(cid)
                    acc = filtered_counts.get(cid)
                    if acc is None:
                        filtered_counts[cid] = [1, leaf_size]
                    else:
                        acc[0] += 1
                        acc[1] += leaf_size

        visible_leaf_fset = frozenset(matched_leaves)

        # Prime the protected active scope cache directly from filtered_counts.
        active_total: dict[str, int] = {ROOT_ALL_ID: filtered_counts[ROOT_ALL_ID][0]}
        for cid, pair in filtered_counts.items():
            if cid in self._checked_count:
                active_total[cid] = pair[0]
        active_checked: dict[str, int] = {}
        if self._checked_leaf_ids and matched_leaves:
            smaller = (
                self._checked_leaf_ids
                if len(self._checked_leaf_ids) <= len(matched_leaves)
                else matched_leaves
            )
            other = matched_leaves if smaller is self._checked_leaf_ids else self._checked_leaf_ids
            checked_by_parent: Counter[str] = Counter()
            for lid in smaller:
                if lid in other:
                    pid = nodes[lid].parent_id
                    if pid is not None:
                        checked_by_parent[pid] += 1
            for pid, cnt in checked_by_parent.items():
                for cid in folder_chain.get(pid, ()):
                    active_checked[cid] = active_checked.get(cid, 0) + cnt
        self._active_scope_key = visible_leaf_fset
        self._active_scope_total = active_total
        self._active_scope_checked = active_checked

        banner_text = _build_alias_banner(
            cleaned,
            resolution,
            matched_glossary_codes=glossary_codes,
            matched_leaf_count=len(matched_leaves),
        )
        return ExplorerFilterResult(
            query=cleaned,
            visible_node_ids=frozenset(visible_nodes),
            visible_leaf_ids=visible_leaf_fset,
            filtered_counts={k: (v[0], v[1]) for k, v in filtered_counts.items()},
            matched_leaf_count=len(matched_leaves),
            total_leaf_count=total_leaves,
            alias_resolution=resolution,
            alias_banner_text=banner_text,
            matched_glossary_codes=tuple(glossary_codes),
        )


__all__ = [
    "CHECK_MARKERS",
    "CdnExplorerTree",
    "CheckState",
    "ExplorerFilterResult",
    "ExplorerGroupClassification",
    "ExplorerHandoffPlan",
    "ExplorerItemPage",
    "ExplorerItemRow",
    "ExplorerNode",
    "ExplorerSelectionStats",
    "ExplorerSelectionSummary",
    "ExplorerTarget",
    "ITEM_PAGE_CACHE_MAX_SIZE",
    "IconKey",
    "ItemSortKey",
    "MAX_ITEM_PAGE_SIZE",
    "ROOT_ALL_ID",
    "ROOT_ORDER",
    "build_explorer_handoff_plan",
    "classify_explorer_group",
    "explorer_target_to_metadata_match",
    "format_bytes",
    "icon_key_for_target",
]

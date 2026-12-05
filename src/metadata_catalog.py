from __future__ import annotations

import hashlib
import re
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, ClassVar, Iterable, Mapping, Sequence

from .alias_catalog import (
    MAX_ALIAS_EXPANSIONS,
    MAX_RESOLVED_UNIT_IDS,
    AliasCatalog,
    AliasResolution,
)
from .mdb import MDB
from .translation_export import (
    JAPANESE_TEXT_GLOB,
    build_translation_context,
    build_translation_entry,
    contains_japanese_text,
)


@dataclass(frozen=True)
class MetadataGroup:
    key: str
    label: str
    tables: tuple[str, ...]
    required: bool = True
    required_columns: tuple[str, ...] = ()
    required_any_columns: tuple[str, ...] = ()


@dataclass(frozen=True)
class MetadataAuditEntry:
    group: str
    label: str
    table_name: str | None
    required: bool
    row_count: int | None
    columns: tuple[str, ...]
    missing_columns: tuple[str, ...]
    status: str


@dataclass(frozen=True)
class MetadataAudit:
    total_tables: int
    entries: tuple[MetadataAuditEntry, ...]

    @property
    def missing_required(self) -> tuple[MetadataAuditEntry, ...]:
        return tuple(
            entry
            for entry in self.entries
            if entry.required and entry.status != "OK"
        )

    @property
    def warnings(self) -> tuple[MetadataAuditEntry, ...]:
        return tuple(
            entry
            for entry in self.entries
            if not entry.required and entry.status != "OK"
        )

    @property
    def is_complete(self) -> bool:
        return not self.missing_required


@dataclass(frozen=True)
class MetadataSearchResult:
    table_name: str
    key: str
    title: str
    preview: str
    values: dict[str, Any]
    derived: dict[str, Any] = field(default_factory=dict)


class MetadataSearchResults(list):
    """List of ``MetadataSearchResult`` carrying structured ``alias_resolution`` metadata."""

    def __init__(
        self,
        iterable: Iterable[MetadataSearchResult] = (),
        *,
        alias_resolution: AliasResolution | None = None,
    ) -> None:
        super().__init__(iterable)
        self.alias_resolution: AliasResolution | None = alias_resolution


MAX_ALIAS_TABLE_PROBES = 64
_ALIAS_PRIORITY_TABLES: tuple[str, ...] = (
    "unit_data",
    "unit_profile",
    "unit_comments",
    "room_unit_comments",
    "room_unit_comment",
    "story_detail",
    "event_story_detail",
    "seven_story_data",
    "unit_enemy_data",
    "enemy_comment_override",
    "skill_data",
    "skill_action",
)


# Core, human-readable metadata tables expected from the deobfuscated JP DB.
# Aliases are listed together where different releases/tools use a singular name.
METADATA_GROUPS: tuple[MetadataGroup, ...] = (
    MetadataGroup(
        "homescreen",
        "Homescreen dialogue",
        ("unit_comments",),
        required_columns=("id", "unit_id"),
        required_any_columns=("description", "comment"),
    ),
    MetadataGroup(
        "unit_skill_links",
        "Character-to-skill slot mappings",
        ("unit_skill_data",),
        required_columns=("unit_id",),
        required_any_columns=("union_burst", "main_skill_1", "ex_skill_1"),
    ),
    MetadataGroup(
        "skills",
        "Skill names and descriptions",
        ("skill_data",),
        required_columns=("skill_id", "name", "description", "action_1"),
    ),
    MetadataGroup(
        "skill_actions",
        "Skill action details",
        ("skill_action",),
        required_columns=("action_id", "action_type"),
        required_any_columns=("description", "level_up_disp"),
    ),
    MetadataGroup(
        "skill_level_overrides",
        "Level-based skill replacement mappings",
        ("unit_skill_data_rf",),
        required=False,
        required_columns=("skill_id", "rf_skill_id", "min_lv", "max_lv"),
    ),
    MetadataGroup(
        "guildhouse",
        "Guildhouse chibi chirps",
        ("room_unit_comments", "room_unit_comment"),
        required_columns=("voice_id", "time", "trigger", "unit_id"),
        required_any_columns=("description", "comment"),
    ),
    MetadataGroup(
        "monsters",
        "Monster descriptions",
        ("unit_enemy_data",),
        required_columns=("unit_id", "unit_name"),
        required_any_columns=("comment", "description"),
    ),
    MetadataGroup(
        "main_story",
        "Character / Main / Guild / Special / Anniversary stories (1, 2, 3, 4, 9)",
        ("story_detail",),
        required_columns=("story_id", "title"),
    ),
    MetadataGroup(
        "event_story_legacy",
        "Older event stories (before 7th anniversary rollout)",
        ("event_story_detail",),
        required_columns=("story_id", "title"),
    ),
    MetadataGroup(
        "event_story_seven",
        "Newer event stories (7th anniversary rollout onward)",
        ("seven_story_data",),
        required_columns=("story_id", "title"),
    ),
    MetadataGroup(
        "dear_stories",
        "Dear / intimacy stories",
        ("dear_story_detail",),
        required_columns=("story_id", "title"),
    ),
    MetadataGroup(
        "tower_stories",
        "Luna Tower stories",
        ("tower_story_detail",),
        required_columns=("story_id", "title"),
    ),
    MetadataGroup(
        "caravan_comments",
        "Caravan navigation comments",
        ("caravan_navi_comment",),
        required_columns=("comment_id",),
        required_any_columns=("description", "comment"),
    ),
    MetadataGroup(
        "event_comments",
        "Event navigation comments",
        ("event_navi_comment",),
        required_columns=("comment_id",),
        required_any_columns=("description", "comment"),
    ),
    MetadataGroup(
        "seven_event_comments",
        "Seven-year event navigation comments",
        ("seven_navi_comment",),
        required_columns=("comment_id",),
        required_any_columns=("description", "comment"),
    ),
)

CATEGORY_TABLES: dict[str, tuple[str, ...]] = {
    "All metadata categories": tuple(
        table
        for group in METADATA_GROUPS
        for table in group.tables
    ),
    "All Japanese text": (),
    "Detected comment/text fields": (),
    "Specific Unit (ID)": (),
    "Comments & dialogues": (
        "unit_comments",
        "room_unit_comments",
        "room_unit_comment",
        "unit_data",
        "unit_enemy_data",
        "enemy_comment_override",
        "caravan_navi_comment",
        "event_navi_comment",
        "seven_navi_comment",
        "navi_comment",
        "bsm_navi_comment",
        "empress_sfc_navi_comment",
        "kmk_navi_comment",
        "mre_navi_comment",
        "nbb_navi_comment",
        "obtent_navi_comment",
        "pkb_navi_comment",
        "sd_navi_comment",
        "sfc_navi_comment",
        "ttk_navi_comment",
        "login_bonus_message_data",
        "hatsune_diary_script",
        "voice_group",
        "voice_group_chara",
    ),
    "Homescreen dialogue": ("unit_comments",),
    "Unit skills": (
        "unit_skill_data",
        "skill_data",
        "skill_action",
        "unit_skill_data_rf",
    ),
    "Guildhouse chibi chirps": ("room_unit_comments", "room_unit_comment"),
    "Unit descriptions": ("unit_data",),
    "Voice group labels": ("voice_group", "voice_group_chara"),
    "Monster descriptions": ("unit_enemy_data", "enemy_comment_override"),
    "Story metadata": (
        "story_detail",
        "event_story_detail",
        "seven_story_data",
        "dear_story_detail",
        "tower_story_detail",
    ),
    "Caravan / event navigation comments": (
        "caravan_navi_comment",
        "event_navi_comment",
        "seven_navi_comment",
        "navi_comment",
        "bsm_navi_comment",
        "empress_sfc_navi_comment",
        "kmk_navi_comment",
        "mre_navi_comment",
        "nbb_navi_comment",
        "obtent_navi_comment",
        "pkb_navi_comment",
        "sd_navi_comment",
        "sfc_navi_comment",
        "ttk_navi_comment",
    ),
}

STORY_TABLES_BY_PREFIX: dict[str, tuple[str, ...]] = {
    "0": (
        "story_detail",
        "event_story_detail",
        "seven_story_data",
        "dear_story_detail",
        "tower_story_detail",
    ),
    "1": ("story_detail",),
    "2": ("story_detail",),
    "3": ("story_detail",),
    "4": ("story_detail",),
    "5": ("event_story_detail", "seven_story_data"),
    "6": ("dear_story_detail",),
    "7": ("tower_story_detail",),
    "9": ("story_detail",),
}

STORY_ID_TYPES: dict[str, str] = {
    "0": "System / other",
    "1": "Character story",
    "2": "Main story",
    "3": "Guild story",
    "4": "Special story (Guild / Arena / Dungeon / April Fool)",
    "5": "Event story",
    "6": "Dear / intimacy story",
    "7": "Luna Tower story",
    "9": "Anniversary / raid story",
}

_ID_COLUMNS = (
    "story_id",
    "unit_id",
    "skill_id",
    "action_id",
    "enemy_id",
    "comment_id",
    "voice_id",
    "target_unit_id",
    "id",
    "character_id",
    "event_id",
    "story_group_id",
    "group_id",
    "group_unit_id",
)
_TITLE_COLUMNS = (
    "title",
    "unit_name",
    "character_name",
    "group_id_comment",
    "group_unit_id_comment",
    "skill_name",
    "name_jp",
    "unit_name_jp",
    "skill_name",
    "name",
    "sub_title",
)
_TEXT_COLUMNS = (
    "description",
    "comment",
    "skill_description",
    "description_jp",
    "skill_name",
    "name",
    "name_jp",
    "unit_name_jp",
    "message",
    "notice_text",
    "dialogue",
    "dialog",
    "diary_text",
    "self_text",
    "unit_comment",
    "comment_text",
    "group_id_comment",
    "group_unit_id_comment",
    "level_up_disp",
    "effect_text",
    "material_text",
    "article_text",
    "choice_text",
    "detail_description",
    "title",
    "sub_title",
    "detail",
    "memo",
    "text",
)

_COMMENT_FIELD_TOKENS = frozenset(
    {
        "comment",
        "comments",
        "description",
        "dialog",
        "dialogue",
        "message",
        "notice",
        "caption",
        "memo",
        "narrative",
        "sentence",
        "line",
        "script",
        "detail",
        "text",
    }
)


def _quote_identifier(value: str) -> str:
    """Quote an SQLite identifier. Callers still validate it against sqlite_master."""
    return '"' + value.replace('"', '""') + '"'


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _present_any(columns: set[str], choices: Iterable[str]) -> bool:
    return any(choice in columns for choice in choices)


def _parse_ascii_int(value: str) -> int | None:
    """Parse strict ASCII digit strings into SQLite-safe integers."""
    if not value or not value.isascii() or not value.isdigit():
        return None
    try:
        parsed = int(value)
    except (ValueError, OverflowError):
        return None
    if parsed > 9_223_372_036_854_775_807:
        return None
    return parsed


def validate_metadata_connection(
    connection: sqlite3.Connection,
    *,
    include_optional: bool = False,
) -> tuple[bool, str]:
    """
    Validate the metadata tables that make this a useful deobfuscated master DB.

    This deliberately checks the user's documented metadata families rather than
    trusting a table-count threshold alone. Optional release-specific tables are
    reported by the browser but do not prevent a valid core database from opening.
    """
    table_names = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    missing: list[str] = []
    invalid: list[str] = []

    for group in METADATA_GROUPS:
        if not group.required and not include_optional:
            continue
        actual = next((name for name in group.tables if name in table_names), None)
        if actual is None:
            if group.required or include_optional:
                expected_names = " or ".join(group.tables)
                missing.append(f"{group.label} ({expected_names})")
            continue
        columns = {
            str(row[1])
            for row in connection.execute(
                f"PRAGMA table_info({_quote_identifier(actual)})"
            )
        }
        absent = [name for name in group.required_columns if name not in columns]
        if group.required_any_columns and not _present_any(columns, group.required_any_columns):
            absent.append("one of: " + ", ".join(group.required_any_columns))
        if absent:
            invalid.append(f"{actual} missing {', '.join(absent)}")

    if missing or invalid:
        details: list[str] = []
        if missing:
            details.append("missing tables: " + "; ".join(missing))
        if invalid:
            details.append("invalid schema: " + "; ".join(invalid))
        return False, "Metadata coverage incomplete (" + " | ".join(details) + ")."

    return True, "Core metadata tables and required lookup columns are present."


class MetadataCatalog:
    """Read-only, schema-aware search and audit API for Priconne master.db."""

    _japanese_fields_cache_by_database: ClassVar[
        dict[MDB, dict[str, list[dict[str, Any]]]]
    ] = {}
    _alias_catalog_cache_by_database: ClassVar[dict[MDB, AliasCatalog]] = {}

    @classmethod
    def clear_japanese_text_cache(cls) -> None:
        """Forget DB-specific Japanese field and alias indexes when the active DB is replaced."""
        cls._japanese_fields_cache_by_database.clear()
        cls._alias_catalog_cache_by_database.clear()

    def __init__(
        self,
        database: MDB,
        *,
        max_results: int = 250,
        alias_catalog: AliasCatalog | None = None,
    ) -> None:
        self.database = database
        self.max_results = max(1, min(int(max_results), 1000))
        self._japanese_text_fields_cache: dict[str, list[dict[str, Any]]] | None = None
        self._alias_catalog: AliasCatalog | None = alias_catalog
        self.last_alias_resolution: AliasResolution | None = None

    def get_alias_catalog(self) -> AliasCatalog:
        """Return the cached, read-only AliasCatalog bound to this database."""
        if self._alias_catalog is not None:
            return self._alias_catalog
        cached = self._alias_catalog_cache_by_database.get(self.database)
        if cached is None:
            cached = AliasCatalog.from_mdb(self.database)
            self._alias_catalog_cache_by_database[self.database] = cached
        self._alias_catalog = cached
        return cached

    def _table_names(self) -> set[str]:
        rows = self.database.fetchall(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        return {str(row[0]) for row in rows}

    def _comment_field_candidates(self) -> list[tuple[str, list[dict[str, Any]]]]:
        """Find likely comment/text columns by schema name, including uncurated tables."""
        tables = self._table_names()
        candidates: list[tuple[str, list[dict[str, Any]]]] = []
        for table_name in sorted(tables):
            fields: list[dict[str, Any]] = []
            for item in self._columns(table_name, tables):
                declared_type = item["type"].upper()
                if not any(
                    affinity in declared_type
                    for affinity in (
                        "CHAR",
                        "CLOB",
                        "TEXT",
                        "VARCHAR",
                        "NCHAR",
                        "NVARCHAR",
                    )
                ):
                    continue
                name_parts = set(
                    part
                    for part in item["name"].casefold().replace("-", "_").split("_")
                    if part
                )
                if name_parts & _COMMENT_FIELD_TOKENS:
                    fields.append(item)
            if fields:
                candidates.append((table_name, fields))
        return candidates

    def _japanese_text_fields_by_table(
        self, table_names: Iterable[str] | None = None
    ) -> dict[str, list[dict[str, Any]]]:
        """Discover Japanese-bearing columns globally or within selected tables.

        Global discovery is cached per open MDB connection. Scoped discovery is
        deliberately independent: category exports need not scan hundreds of
        unrelated tables just to find the text columns in one selected category.
        """
        requested = (
            None
            if table_names is None
            else {str(name) for name in table_names if str(name)}
        )
        if requested is None:
            if self._japanese_text_fields_cache is not None:
                return self._japanese_text_fields_cache
            shared = self._japanese_fields_cache_by_database.get(self.database)
            if shared is not None:
                self._japanese_text_fields_cache = shared
                return shared

        tables = self._table_names()
        selected_tables = (
            sorted(tables)
            if requested is None
            else sorted(tables.intersection(requested))
        )
        discovered: dict[str, list[dict[str, Any]]] = {}
        text_affinities = ("CHAR", "CLOB", "TEXT", "VARCHAR", "NCHAR", "NVARCHAR", "STRING")

        for table_name in selected_tables:
            fields: list[dict[str, Any]] = []
            for item in self._columns(table_name, tables):
                declared_type = item["type"].upper()
                if "BLOB" in declared_type or not any(
                    affinity in declared_type for affinity in text_affinities
                ):
                    continue

                column = _quote_identifier(item["name"])
                count_rows = self.database.fetchall(
                    f"SELECT COUNT(*) FROM {_quote_identifier(table_name)} "
                    f"WHERE CAST({column} AS TEXT) GLOB ?",
                    (JAPANESE_TEXT_GLOB,),
                )
                japanese_rows = int(count_rows[0][0] or 0) if count_rows else 0
                if japanese_rows:
                    fields.append(
                        {
                            **item,
                            "declared_type": item["type"],
                            "japanese_rows": japanese_rows,
                        }
                    )
            if fields:
                discovered[table_name] = fields

        if requested is None:
            self._japanese_text_fields_cache = discovered
            self._japanese_fields_cache_by_database[self.database] = discovered
        return discovered

    def japanese_text_field_inventory(
        self, *, limit: int = 10000
    ) -> list[dict[str, Any]]:
        """Return every discovered Japanese-bearing text column and its row count."""
        active_limit = max(1, min(int(limit), 50000))
        inventory: list[dict[str, Any]] = []
        for table_name, fields in sorted(self._japanese_text_fields_by_table().items()):
            for item in fields:
                inventory.append(
                    {
                        "table_name": table_name,
                        "column_name": item["name"],
                        "declared_type": item["declared_type"],
                        "japanese_rows": item["japanese_rows"],
                    }
                )
                if len(inventory) >= active_limit:
                    return inventory
        return inventory

    def iter_japanese_text_entries(
        self,
        *,
        limit: int | None = None,
        batch_size: int = 500,
        table_names: Iterable[str] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield Japanese text cells with provenance, optionally scoped to tables.

        Table-scoped iteration discovers text columns only in the requested tables,
        while the default global iterator retains its existing per-database cache.
        Rows are streamed in bounded batches rather than materialized all at once.

        Each entry represents one Japanese-bearing table cell. The iterator never
        fetches every matching row from a large table into memory at once.
        """
        active_limit = None if limit is None else max(1, int(limit))
        active_batch_size = max(1, int(batch_size))
        emitted = 0

        for table_name, fields in sorted(
            self._japanese_text_fields_by_table(table_names).items()
        ):
            schema = self._columns(table_name)
            # Translation provenance/context never uses binary payload columns.
            # Excluding declared BLOBs avoids reading large opaque values for every row.
            selected_columns = [
                item["name"] for item in schema
                if "BLOB" not in item["type"].upper()
            ]
            column_names = selected_columns
            japanese_columns = {item["name"] for item in fields}
            where = " OR ".join(
                f"CAST({_quote_identifier(item['name'])} AS TEXT) GLOB ?"
                for item in fields
            )
            parameters = tuple(JAPANESE_TEXT_GLOB for _item in fields)
            selected_sql = ", ".join(
                _quote_identifier(name) for name in selected_columns
            )
            batches = self.database.iter_batches(
                f"SELECT {selected_sql} FROM {_quote_identifier(table_name)} WHERE ({where})",
                parameters,
                batch_size=active_batch_size,
            )
            try:
                for batch in batches:
                    for row in batch:
                        values = {
                            column_names[index]: row[index]
                            for index in range(min(len(column_names), len(row)))
                        }
                        record_key = self._record_key(values, schema)
                        if not record_key:
                            digest = hashlib.sha256(
                                repr(tuple(row)).encode("utf-8")
                            ).hexdigest()[:16]
                            record_key = f"row_sha256={digest}"
                        title = self._record_title(values)
                        context = build_translation_context(
                            values,
                            excluded_fields=japanese_columns,
                        )

                        for item in fields:
                            field_name = item["name"]
                            source_text = _as_text(values.get(field_name))
                            if not contains_japanese_text(source_text):
                                continue
                            yield build_translation_entry(
                                source_table=table_name,
                                record_key=record_key,
                                field_path=field_name,
                                source_text=source_text,
                                title=title,
                                context=context,
                            )
                            emitted += 1
                            if active_limit is not None and emitted >= active_limit:
                                return
            finally:
                batches.close()

    def _columns(self, table_name: str, known_tables: set[str] | None = None) -> list[dict[str, Any]]:
        tables = known_tables if known_tables is not None else self._table_names()
        if table_name not in tables:
            raise ValueError(f"Unknown database table: {table_name}")
        rows = self.database.fetchall(
            f"PRAGMA table_info({_quote_identifier(table_name)})"
        )
        return [
            {
                "cid": int(row[0]),
                "name": str(row[1]),
                "type": str(row[2] or ""),
                "not_null": bool(row[3]),
                "default": row[4],
                "primary_key_order": int(row[5]),
            }
            for row in rows
        ]

    def audit(self) -> MetadataAudit:
        """Return a verified presence/column/row-count report for every documented table."""
        tables = self._table_names()
        entries: list[MetadataAuditEntry] = []

        for group in METADATA_GROUPS:
            actual = next((name for name in group.tables if name in tables), None)
            if actual is None:
                entries.append(
                    MetadataAuditEntry(
                        group=group.key,
                        label=group.label,
                        table_name=None,
                        required=group.required,
                        row_count=None,
                        columns=(),
                        missing_columns=(),
                        status="MISSING",
                    )
                )
                continue

            columns = self._columns(actual, tables)
            column_names = {item["name"] for item in columns}
            missing = [name for name in group.required_columns if name not in column_names]
            if (
                group.required_any_columns
                and not _present_any(column_names, group.required_any_columns)
            ):
                missing.append(
                    "one of: " + ", ".join(group.required_any_columns)
                )
            count_row = self.database.fetchall(
                f"SELECT COUNT(*) FROM {_quote_identifier(actual)}"
            )
            count = int(count_row[0][0]) if count_row else 0
            status = "INCOMPLETE" if missing else "OK"
            entries.append(
                MetadataAuditEntry(
                    group=group.key,
                    label=group.label,
                    table_name=actual,
                    required=group.required,
                    row_count=count,
                    columns=tuple(item["name"] for item in columns),
                    missing_columns=tuple(missing),
                    status=status,
                )
            )

        return MetadataAudit(total_tables=len(tables), entries=tuple(entries))

    def table_inventory(self, query: str = "", *, limit: int = 1000) -> list[dict[str, Any]]:
        """List actual tables without assuming that the curated list is exhaustive."""
        needle = query.casefold().strip()
        tables = sorted(self._table_names())
        output: list[dict[str, Any]] = []
        for table_name in tables:
            if needle and needle not in table_name.casefold():
                continue
            columns = self._columns(table_name, set(tables))
            output.append(
                {
                    "table_name": table_name,
                    "column_count": len(columns),
                    "columns": tuple(item["name"] for item in columns),
                }
            )
            if len(output) >= max(1, limit):
                break
        return output

    def comment_field_inventory(self, *, limit: int = 5000) -> list[dict[str, Any]]:
        """List comment/text-like schema fields and count their non-empty records."""
        active_limit = max(1, min(int(limit), 10000))
        inventory: list[dict[str, Any]] = []

        for table_name, fields in self._comment_field_candidates():
            count_expressions = []
            for item in fields:
                column = _quote_identifier(item["name"])
                count_expressions.append(
                    "COALESCE(SUM(CASE WHEN "
                    f"{column} IS NOT NULL AND TRIM(CAST({column} AS TEXT)) <> '' "
                    "THEN 1 ELSE 0 END), 0)"
                )
            rows = self.database.fetchall(
                f"SELECT {', '.join(count_expressions)} "
                f"FROM {_quote_identifier(table_name)}"
            )
            counts = rows[0] if rows else ()

            for index, item in enumerate(fields):
                inventory.append(
                    {
                        "table_name": table_name,
                        "column_name": item["name"],
                        "declared_type": item["type"],
                        "non_empty_rows": int(counts[index] or 0)
                        if index < len(counts)
                        else 0,
                    }
                )
                if len(inventory) >= active_limit:
                    return inventory

        return inventory

    def _resolve_tables(self, category: str, query: str) -> list[str]:
        tables = self._table_names()
        if category == "Detected comment/text fields":
            ordered = [
                name for name, _fields in self._comment_field_candidates()
            ]
        elif category == "All Japanese text":
            ordered = list(self._japanese_text_fields_by_table())
        else:
            candidates = CATEGORY_TABLES.get(category)
            if candidates is None:
                raise ValueError(f"Unknown metadata category: {category}")
            ordered = list(candidates)
        # For seven-digit story IDs, search only the documented source table(s)
        # first. Prefix 5 intentionally checks both legacy and seven-year tables.
        if category == "Story metadata" and query.isascii() and query.isdigit() and len(query) == 7:
            preferred = STORY_TABLES_BY_PREFIX.get(query[0], ())
            ordered = list(preferred) + [
                name for name in ordered if name not in preferred
            ]
        return [name for name in ordered if name in tables]

    def list_units(self, *, limit: int = 5000) -> list[dict[str, Any]]:
        """Return playable-unit choices directly from the currently opened Master DB.

        No Unit IDs or names are hard-coded. Every call reads the active
        unit_data table and tolerates releases that omit one of the display-name
        columns. The UI cache is invalidated whenever the active DB is replaced.
        """
        tables = self._table_names()
        if "unit_data" not in tables:
            return []
        schema = self._columns("unit_data", tables)
        available = {item["name"] for item in schema}
        if "unit_id" not in available:
            return []

        name_columns = [
            column for column in ("unit_name", "unit_name_jp", "kana")
            if column in available
        ]
        selected = ["unit_id", *name_columns]
        rows = self.database.fetchall(
            "SELECT "
            + ", ".join(_quote_identifier(name) for name in selected)
            + ' FROM "unit_data" WHERE "unit_id" IS NOT NULL AND "unit_id" > 0'
            + ' ORDER BY "unit_id" DESC LIMIT ?',
            (max(1, min(int(limit), 20000)),),
        )
        result: list[dict[str, Any]] = []
        seen: set[int] = set()
        for row in rows:
            item = {name: row[index] for index, name in enumerate(selected)}
            try:
                unit_id = int(item.get("unit_id") or 0)
            except (TypeError, ValueError, OverflowError):
                continue
            if unit_id <= 0 or unit_id in seen:
                continue
            seen.add(unit_id)
            latin_name = _as_text(item.get("unit_name")).strip()
            japanese_name = _as_text(item.get("unit_name_jp")).strip()
            kana = _as_text(item.get("kana")).strip()
            parts = list(dict.fromkeys(
                value for value in (japanese_name, latin_name, kana) if value
            ))
            item["unit_id"] = unit_id
            item["display_name"] = " / ".join(parts) or f"Unit {unit_id}"
            item["label"] = f"{item['display_name']}  [{unit_id}]"
            result.append(item)
        return result

    def _search_unit_records(
        self,
        unit_id: int,
        query: str,
        *,
        skill_level: int,
        limit: int,
    ) -> list[MetadataSearchResult]:
        """Browse high-value Master DB records linked to one playable Unit ID.

        Direct unit_id foreign keys are used for unit/profile/dialogue/background
        and progression tables. Character stories are included only through the
        documented story_detail.requirement_id relation for seven-digit story IDs
        in the character-story namespace. My Page stills are then resolved through
        those story IDs with my_page_flag=1. Skills use the dedicated Unit -> slot
        -> skill -> action resolver.
        """
        active_limit = max(1, min(int(limit), self.max_results))
        try:
            selected_unit_id = int(unit_id)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Select a valid Unit ID from the active Master DB.") from exc
        if selected_unit_id <= 0:
            raise ValueError("Select a valid Unit ID from the active Master DB.")

        tables = self._table_names()
        results: list[MetadataSearchResult] = []
        escaped = query.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        pattern = f"%{escaped}%"
        direct_tables: tuple[tuple[str, tuple[str, ...]], ...] = (
            ("unit_data", ("unit_id",)),
            ("unit_profile", ("unit_id",)),
            ("unit_profile_display_override", ("unit_id",)),
            ("unit_comments", ("unit_id", "target_unit_id")),
            ("room_unit_comments", ("unit_id",)),
            ("room_unit_comment", ("unit_id",)),
            ("unit_background", ("unit_id",)),
            ("actual_unit_background", ("unit_id",)),
            ("unit_material", ("unit_id",)),
            ("unit_promotion", ("unit_id",)),
            ("unit_promotion_status", ("unit_id",)),
            ("unit_rarity", ("unit_id",)),
            ("unit_attack_pattern", ("unit_id",)),
            ("unit_motion_list", ("unit_id",)),
            ("unit_role_data", ("unit_id",)),
            ("unit_talent", ("unit_id",)),
            ("unit_unique_equipment", ("unit_id",)),
            ("unit_ex_equipment_slot", ("unit_id",)),
            ("unlock_unit_condition", ("unit_id",)),
            ("voice_group_chara", tuple(f"unit_id_{index:02d}" for index in range(1, 11))),
        )

        def _append_table_rows(
            table_name: str,
            match_columns: Sequence[str],
            *,
            extra_where: Sequence[str] = (),
            extra_parameters: Sequence[Any] = (),
            table_cap: int = 20,
        ) -> list[dict[str, Any]]:
            if table_name not in tables or len(results) >= active_limit:
                return []
            schema = self._columns(table_name, tables)
            names = [item["name"] for item in schema]
            available = set(names)
            matches = [column for column in match_columns if column in available]
            if not matches:
                return []

            relation_clause = " OR ".join(
                f"CAST({_quote_identifier(column)} AS TEXT) = ?"
                for column in matches
            )
            predicates = [f"({relation_clause})", *extra_where]
            parameters: list[Any] = [str(selected_unit_id)] * len(matches)
            parameters.extend(extra_parameters)

            if query:
                searchable = [
                    item["name"]
                    for item in schema
                    if "BLOB" not in item["type"].upper()
                    and any(
                        affinity in item["type"].upper()
                        for affinity in (
                            "CHAR", "CLOB", "TEXT", "VARCHAR", "NCHAR",
                            "NVARCHAR", "STRING",
                        )
                    )
                ]
                if not searchable:
                    return []
                predicates.append(
                    "(" + " OR ".join(
                        f"CAST({_quote_identifier(column)} AS TEXT) LIKE ? ESCAPE '!'"
                        for column in searchable
                    ) + ")"
                )
                parameters.extend([pattern] * len(searchable))

            remaining = active_limit - len(results)
            row_limit = max(1, min(int(table_cap), remaining))
            sql = (
                f"SELECT * FROM {_quote_identifier(table_name)} WHERE "
                + " AND ".join(predicates)
                + " LIMIT ?"
            )
            rows = self.database.fetchall(sql, tuple(parameters) + (row_limit,))
            table_results: list[dict[str, Any]] = []
            for row in rows:
                values = {
                    names[index]: row[index]
                    for index in range(min(len(names), len(row)))
                }
                matched_columns = [
                    column for column in matches
                    if _as_text(values.get(column)).strip() == str(selected_unit_id)
                ]
                if query:
                    searchable_values = (
                        _as_text(values.get(column))
                        for column in names
                        if column in searchable
                    )
                    if not any(query.casefold() in value.casefold() for value in searchable_values):
                        continue
                result = MetadataSearchResult(
                    table_name=table_name,
                    key=self._record_key(values, schema),
                    title=self._record_title(values) or f"Unit {selected_unit_id}",
                    preview=self._record_preview(values),
                    values=values,
                    derived={
                        **self._story_annotations(table_name, values),
                        **self._unit_asset_annotations(table_name, values),
                        "Selected Unit ID": selected_unit_id,
                        "Matched Unit ID column(s)": matched_columns,
                    },
                )
                table_results.append({
                    "result": result,
                    "values": values,
                })
            return table_results

        for table_name, match_columns in direct_tables:
            for item in _append_table_rows(table_name, match_columns):
                results.append(item["result"])
                if len(results) >= active_limit:
                    break
            if len(results) >= active_limit:
                return results

        # Character-story requirement IDs are a verified Unit ID relation only
        # for story IDs beginning with 1. Do not infer this mapping for other
        # story families or use numeric coincidence as a fallback.
        character_story_ids: list[Any] = []
        if "story_detail" in tables:
            story_schema = self._columns("story_detail", tables)
            story_columns = {item["name"] for item in story_schema}
            if {"story_id", "requirement_id"}.issubset(story_columns):
                for item in _append_table_rows(
                    "story_detail",
                    ("requirement_id",),
                    extra_where=(
                        "length(CAST(\"story_id\" AS TEXT)) = 7 "
                        "AND CAST(\"story_id\" AS TEXT) LIKE '1%'",
                    ),
                    table_cap=100,
                ):
                    result = item["result"]
                    results.append(result)
                    story_id = result.values.get("story_id")
                    if story_id not in (None, "", 0, "0"):
                        character_story_ids.append(story_id)
                    if len(results) >= active_limit:
                        return results

        # My Page still assets belong to character stories through story_id;
        # only rows explicitly flagged for My Page are surfaced here.
        if character_story_ids and "still" in tables and len(results) < active_limit:
            story_values = tuple(dict.fromkeys(character_story_ids))
            still_schema = self._columns("still", tables)
            still_columns = {item["name"] for item in still_schema}
            if {"story_id", "still_id", "my_page_flag"}.issubset(still_columns):
                page_clause = (
                    '"story_id" IN ('
                    + ", ".join("?" for _ in story_values)
                    + ') AND "my_page_flag" = 1'
                )
                names = [item["name"] for item in still_schema]
                remaining = min(100, active_limit - len(results))
                rows = self.database.fetchall(
                    'SELECT * FROM "still" WHERE ' + page_clause + " LIMIT ?",
                    (*story_values, remaining),
                )
                for row in rows:
                    values = {
                        names[index]: row[index]
                        for index in range(min(len(names), len(row)))
                    }
                    if query:
                        still_text = " ".join(
                            _as_text(values.get(name))
                            for name in names
                            if "BLOB" not in next(
                                item["type"].upper()
                                for item in still_schema
                                if item["name"] == name
                            )
                        )
                        if query.casefold() not in still_text.casefold():
                            continue
                    results.append(
                        MetadataSearchResult(
                            table_name="still",
                            key=self._record_key(values, still_schema),
                            title=(
                                f"My Page still {values.get('still_id')} · "
                                f"Story {values.get('story_id')}"
                            ),
                            preview=self._record_preview(values),
                            values=values,
                            derived={
                                "Selected Unit ID": selected_unit_id,
                                "Verified relation": (
                                    "unit_id → story_detail.requirement_id → story_id "
                                    "→ still.story_id (my_page_flag=1)"
                                ),
                            },
                        )
                    )
                    if len(results) >= active_limit:
                        return results

        # Skills are resolved through the actual slot mapping instead of assuming
        # the Unit ID and Skill ID share a numeric value.
        skill_results = self._search_unit_skills(
            str(selected_unit_id),
            skill_level=skill_level,
            limit=max(1, active_limit - len(results)),
        )
        for result in skill_results:
            if query:
                searchable_values = [
                    _as_text(value)
                    for value in result.values.values()
                ] + [_as_text(value) for value in result.derived.values()]
                if not any(query.casefold() in value.casefold() for value in searchable_values):
                    continue
            results.append(
                MetadataSearchResult(
                    table_name=result.table_name,
                    key=result.key,
                    title=result.title,
                    preview=result.preview,
                    values=result.values,
                    derived={
                        **result.derived,
                        "Selected Unit ID": selected_unit_id,
                        "Verified relation": (
                            "unit_data.unit_id → unit_skill_data.unit_id → skill slot "
                            "→ skill_data.skill_id → skill_action.action_id"
                        ),
                    },
                )
            )
            if len(results) >= active_limit:
                break

        return results

    @staticmethod
    def _escape_like_pattern(value: str) -> str:
        escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        return f"%{escaped}%"

    @staticmethod
    def _result_identity(
        table_name: str,
        key: str,
        values: Mapping[str, Any],
    ) -> tuple[str, str]:
        if key:
            return (table_name, key)
        digest = hashlib.sha256(
            repr(tuple(sorted(values.items(), key=lambda item: item[0]))).encode("utf-8")
        ).hexdigest()[:16]
        return (table_name, f"row_sha256={digest}")

    def _query_table_for_term(
        self,
        table_name: str,
        term: str,
        *,
        category: str,
        japanese_fields: Mapping[str, list[dict[str, Any]]],
        table_limit: int,
    ) -> tuple[list[MetadataSearchResult], bool]:
        """Run one bounded parameterized literal/ID probe on ``table_name``."""
        schema = self._columns(table_name)
        searchable = (
            [item["name"] for item in japanese_fields.get(table_name, ())]
            if category == "All Japanese text"
            else [
                item["name"]
                for item in schema
                if "BLOB" not in item["type"].upper()
            ]
        )
        if not searchable:
            return [], False

        clauses: list[str] = []
        parameters: list[Any] = []

        parsed_id = _parse_ascii_int(term)
        if parsed_id is not None:
            available_columns = (
                {item["name"] for item in schema}
                if category == "All Japanese text"
                else set(searchable)
            )
            for column in _ID_COLUMNS:
                if column in available_columns:
                    clauses.append(f"{_quote_identifier(column)} = ?")
                    parameters.append(parsed_id)

        pattern = self._escape_like_pattern(term)
        like_parts = [
            f"CAST({_quote_identifier(column)} AS TEXT) LIKE ? ESCAPE '!'"
            for column in searchable
        ]
        clauses.append("(" + " OR ".join(like_parts) + ")")
        parameters.extend([pattern] * len(searchable))

        query_sql = (
            f"SELECT * FROM {_quote_identifier(table_name)} "
            f"WHERE {' OR '.join(clauses)} LIMIT ?"
        )
        parameters.append(max(1, int(table_limit)))
        rows = self.database.fetchall(query_sql, tuple(parameters))
        names = [item["name"] for item in schema]
        out: list[MetadataSearchResult] = []
        for row in rows:
            values = {
                names[index]: row[index]
                for index in range(min(len(names), len(row)))
            }
            out.append(
                MetadataSearchResult(
                    table_name=table_name,
                    key=self._record_key(values, schema),
                    title=self._record_title(values),
                    preview=self._record_preview(values),
                    values=values,
                    derived={
                        **self._story_annotations(table_name, values),
                        **self._unit_asset_annotations(table_name, values),
                    },
                )
            )
        return out, True

    def _query_table_for_unit_ids(
        self,
        table_name: str,
        unit_ids: Sequence[int],
        *,
        table_limit: int,
    ) -> tuple[list[MetadataSearchResult], bool]:
        """Run one bounded exact ``unit_id`` / ``target_unit_id`` probe on ``table_name``."""
        if not unit_ids:
            return [], False
        schema = self._columns(table_name)
        available = {item["name"] for item in schema}
        id_cols = [col for col in ("unit_id", "target_unit_id") if col in available]
        if not id_cols:
            return [], False

        bounded_ids = tuple(int(uid) for uid in unit_ids[:8])
        placeholders = ", ".join("?" for _ in bounded_ids)
        where = " OR ".join(
            f"{_quote_identifier(col)} IN ({placeholders})" for col in id_cols
        )
        params: list[Any] = list(bounded_ids) * len(id_cols)
        params.append(max(1, int(table_limit)))
        rows = self.database.fetchall(
            f"SELECT * FROM {_quote_identifier(table_name)} WHERE {where} LIMIT ?",
            tuple(params),
        )
        names = [item["name"] for item in schema]
        out: list[MetadataSearchResult] = []
        for row in rows:
            values = {
                names[index]: row[index]
                for index in range(min(len(names), len(row)))
            }
            out.append(
                MetadataSearchResult(
                    table_name=table_name,
                    key=self._record_key(values, schema),
                    title=self._record_title(values),
                    preview=self._record_preview(values),
                    values=values,
                    derived={
                        **self._story_annotations(table_name, values),
                        **self._unit_asset_annotations(table_name, values),
                    },
                )
            )
        return out, True

    def _query_suggested_table_rows(
        self,
        table_name: str,
        *,
        category: str,
        japanese_fields: Mapping[str, list[dict[str, Any]]],
        table_limit: int,
    ) -> tuple[list[MetadataSearchResult], bool]:
        """Sample bounded rows from a Layer 3 feature-suggested table."""
        schema = self._columns(table_name)
        if category == "All Japanese text":
            jp_cols = [item["name"] for item in japanese_fields.get(table_name, ())]
            if not jp_cols:
                return [], False
            where = " OR ".join(
                f"CAST({_quote_identifier(col)} AS TEXT) GLOB ?" for col in jp_cols
            )
            params: tuple[Any, ...] = tuple(JAPANESE_TEXT_GLOB for _ in jp_cols) + (
                max(1, int(table_limit)),
            )
            sql = f"SELECT * FROM {_quote_identifier(table_name)} WHERE ({where}) LIMIT ?"
        else:
            params = (max(1, int(table_limit)),)
            sql = f"SELECT * FROM {_quote_identifier(table_name)} LIMIT ?"

        rows = self.database.fetchall(sql, params)
        names = [item["name"] for item in schema]
        out: list[MetadataSearchResult] = []
        for row in rows:
            values = {
                names[index]: row[index]
                for index in range(min(len(names), len(row)))
            }
            out.append(
                MetadataSearchResult(
                    table_name=table_name,
                    key=self._record_key(values, schema),
                    title=self._record_title(values),
                    preview=self._record_preview(values),
                    values=values,
                    derived={
                        **self._story_annotations(table_name, values),
                        **self._unit_asset_annotations(table_name, values),
                    },
                )
            )
        return out, True

    def search(
        self,
        query: str,
        *,
        category: str = "All metadata categories",
        limit: int | None = None,
        skill_level: int = 1,
        unit_id: int | str | None = None,
        browse: bool = False,
    ) -> MetadataSearchResults:
        """
        Search curated metadata tables by ID or text.

        Text search includes every non-BLOB column, not only columns named
        'description'. Numeric searches also perform exact matches against common
        identifier columns. When alias/Romaji resolution applies, the literal/ID
        query always executes first and bounded alias-expanded hits are appended
        strictly afterward, deduplicated by ``(table_name, record_key)``.
        """
        needle = str(query or "").strip()
        if not needle and category != "Specific Unit (ID)" and not browse:
            raise ValueError(
                "Enter an ID/name/text query or explicitly enable category browse mode."
            )
        if browse and needle:
            raise ValueError("Category browse mode requires an empty search query.")

        active_limit = self.max_results if limit is None else max(
            1, min(int(limit), self.max_results)
        )
        if category == "Specific Unit (ID)":
            if unit_id is None:
                raise ValueError("Choose a Unit from the active Master DB first.")
            try:
                parsed_unit_id = int(unit_id)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError("Select a valid Unit ID from the active Master DB.") from exc
            self.last_alias_resolution = None
            return MetadataSearchResults(
                self._search_unit_records(
                    parsed_unit_id,
                    needle,
                    skill_level=skill_level,
                    limit=active_limit,
                ),
                alias_resolution=None,
            )
        if category == "Unit skills":
            alias_resolution = self.get_alias_catalog().resolve(needle) if needle else None
            self.last_alias_resolution = alias_resolution
            results = self._search_unit_skills(
                needle,
                skill_level=skill_level,
                limit=active_limit,
            )
            if (
                alias_resolution is not None
                and alias_resolution.has_expansion
                and len(results) < active_limit
            ):
                seen_identities = {
                    self._result_identity(item.table_name, item.key, item.values)
                    for item in results
                }
                alias_note = alias_resolution.summary_note or alias_resolution.original_query

                def _append_skill_alias_hits(items: Iterable[MetadataSearchResult]) -> None:
                    for item in items:
                        if len(results) >= active_limit:
                            break
                        ident = self._result_identity(item.table_name, item.key, item.values)
                        if ident in seen_identities:
                            continue
                        seen_identities.add(ident)
                        results.append(
                            MetadataSearchResult(
                                table_name=item.table_name,
                                key=item.key,
                                title=item.title,
                                preview=item.preview,
                                values=item.values,
                                derived={
                                    **item.derived,
                                    "Matched via alias": alias_note,
                                },
                            )
                        )

                if alias_resolution.resolved_unit_ids:
                    remaining = active_limit - len(results)
                    unit_skill_hits = self._search_unit_skills(
                        "",
                        skill_level=skill_level,
                        limit=remaining,
                        unit_ids=alias_resolution.resolved_unit_ids,
                    )
                    _append_skill_alias_hits(unit_skill_hits)

                text_expansions = [
                    term
                    for term in alias_resolution.expanded_terms[:MAX_ALIAS_EXPANSIONS]
                    if term and term.casefold() != needle.casefold()
                ]
                for term in text_expansions[:MAX_ALIAS_EXPANSIONS]:
                    if len(results) >= active_limit:
                        break
                    remaining = active_limit - len(results)
                    exp_hits = self._search_unit_skills(
                        term,
                        skill_level=skill_level,
                        limit=remaining,
                    )
                    _append_skill_alias_hits(exp_hits)

            return MetadataSearchResults(results, alias_resolution=alias_resolution)

        alias_resolution = self.get_alias_catalog().resolve(needle) if needle else None
        self.last_alias_resolution = alias_resolution

        tables = self._resolve_tables(category, needle)
        if not tables:
            return MetadataSearchResults([], alias_resolution=alias_resolution)

        japanese_fields = (
            self._japanese_text_fields_by_table()
            if category == "All Japanese text"
            else {}
        )
        per_table_cap = 20 if category == "All Japanese text" else 40
        results: list[MetadataSearchResult] = []
        seen_identities: set[tuple[str, str]] = set()

        def _append_unique(
            items: Iterable[MetadataSearchResult],
            *,
            alias_note: str = "",
        ) -> None:
            for item in items:
                if len(results) >= active_limit:
                    break
                ident = self._result_identity(item.table_name, item.key, item.values)
                if ident in seen_identities:
                    continue
                seen_identities.add(ident)
                if alias_note:
                    item = MetadataSearchResult(
                        table_name=item.table_name,
                        key=item.key,
                        title=item.title,
                        preview=item.preview,
                        values=item.values,
                        derived={
                            **item.derived,
                            "Matched via alias": alias_note,
                        },
                    )
                results.append(item)

        # 1. Always run the literal/ID search first and preserve its exact ranking.
        for table_name in tables:
            remaining = active_limit - len(results)
            if remaining <= 0:
                break
            table_limit = min(remaining, per_table_cap)
            matched_rows, _executed = self._query_table_for_term(
                table_name,
                needle,
                category=category,
                japanese_fields=japanese_fields,
                table_limit=table_limit,
            )
            _append_unique(matched_rows)

        # 2. Bounded alias expansion strictly after literal/ID hits.
        if (
            alias_resolution is not None
            and alias_resolution.has_expansion
            and len(results) < active_limit
        ):
            probe_count = 0
            alias_note = alias_resolution.summary_note or alias_resolution.original_query

            # Prioritize suggested_tables and unit-bearing tables within the 64-probe ceiling.
            table_set = set(tables)
            priority_order: list[str] = []
            for name in (*alias_resolution.suggested_tables, *_ALIAS_PRIORITY_TABLES, *tables):
                if name in table_set and name not in priority_order:
                    priority_order.append(name)

            # 2a. Resolved Unit IDs via bounded IN (...) probes (one probe per table).
            if alias_resolution.resolved_unit_ids:
                for table_name in priority_order:
                    if len(results) >= active_limit or probe_count >= MAX_ALIAS_TABLE_PROBES:
                        break
                    remaining = active_limit - len(results)
                    table_limit = min(remaining, per_table_cap)
                    unit_rows, executed = self._query_table_for_unit_ids(
                        table_name,
                        alias_resolution.resolved_unit_ids,
                        table_limit=table_limit,
                    )
                    if executed:
                        probe_count += 1
                    _append_unique(unit_rows, alias_note=alias_note)

            # 2b. Canonical text expansions (at most MAX_ALIAS_EXPANSIONS = 4).
            text_expansions = [
                term
                for term in alias_resolution.expanded_terms[:MAX_ALIAS_EXPANSIONS]
                if term and term.casefold() != needle.casefold()
            ]
            for term in text_expansions[:MAX_ALIAS_EXPANSIONS]:
                if len(results) >= active_limit or probe_count >= MAX_ALIAS_TABLE_PROBES:
                    break
                for table_name in priority_order:
                    if len(results) >= active_limit or probe_count >= MAX_ALIAS_TABLE_PROBES:
                        break
                    remaining = active_limit - len(results)
                    table_limit = min(remaining, per_table_cap)
                    exp_rows, executed = self._query_table_for_term(
                        table_name,
                        term,
                        category=category,
                        japanese_fields=japanese_fields,
                        table_limit=table_limit,
                    )
                    if executed:
                        probe_count += 1
                    _append_unique(exp_rows, alias_note=alias_note)

            # 2c. Feature-suggested tables (Layer 3), bounded to the shared probe budget.
            for table_name in alias_resolution.suggested_tables:
                if len(results) >= active_limit or probe_count >= MAX_ALIAS_TABLE_PROBES:
                    break
                if table_name not in table_set:
                    continue
                remaining = active_limit - len(results)
                table_limit = min(remaining, per_table_cap)
                feat_rows, executed = self._query_suggested_table_rows(
                    table_name,
                    category=category,
                    japanese_fields=japanese_fields,
                    table_limit=table_limit,
                )
                if executed:
                    probe_count += 1
                _append_unique(feat_rows, alias_note=alias_note)

        return MetadataSearchResults(results, alias_resolution=alias_resolution)

    @staticmethod
    def _display_number(value: float | int) -> str:
        number = float(value)
        if number.is_integer():
            return str(int(number))
        return f"{number:g}"

    def _skill_action_level_analysis(
        self, action: dict[str, Any], skill_level: int
    ) -> dict[str, Any]:
        """
        Calculate only the skill-action patterns supported by the supplied DB.

        action_type 1: a1 + a2 * skill level + a3 * relevant attack stat.
        action_type 10 and 90: a2 + a3 * skill level for the observed stat
        effect rows. Other action types remain raw to avoid inventing formulas.
        """
        action_type = int(action.get("action_type") or 0)
        value_1 = float(action.get("action_value_1") or 0)
        value_2 = float(action.get("action_value_2") or 0)
        value_3 = float(action.get("action_value_3") or 0)
        description = _as_text(action.get("description"))
        display = _as_text(action.get("level_up_disp"))

        if (
            action_type == 1
            and int(action.get("class_id") or 0) in (1, 2)
            and "{0}" in description
        ):
            attack_stat = (
                "Physical ATK" if int(action.get("class_id") or 0) == 1
                else "Magic ATK"
            )
            level_component = value_1 + value_2 * skill_level
            formula = (
                f"{self._display_number(value_1)} + "
                f"{self._display_number(value_2)} × Skill Lv + "
                f"{self._display_number(value_3)} × {attack_stat}"
            )
            selected_formula = (
                f"{self._display_number(level_component)} + "
                f"{self._display_number(value_3)} × {attack_stat}"
            )
            return {
                "formula_status": "verified_pattern",
                "formula": formula,
                "selected_level": skill_level,
                "level_component": level_component,
                "resolved_description": description.replace(
                    "{0}", f"({selected_formula})"
                ),
                "resolved_level_up_display": display.replace(
                    "{0}", f"({selected_formula})"
                ) if display else "",
                "note": (
                    "This is a damage formula preview. Final damage still depends "
                    "on the character's attack stat and battle modifiers."
                ),
            }

        if (
            action_type in (10, 90)
            and value_1 == 1.0
            and "{0}" in description
        ):
            amount = value_2 + value_3 * skill_level
            formula = (
                f"{self._display_number(value_2)} + "
                f"{self._display_number(value_3)} × Skill Lv"
            )
            effect_family = (
                "regular stat effect" if action_type == 10
                else "start-of-battle stat effect"
            )
            return {
                "formula_status": "verified_pattern",
                "formula": formula,
                "selected_level": skill_level,
                "calculated_amount": amount,
                "resolved_description": description.replace(
                    "{0}", self._display_number(amount)
                ),
                "resolved_level_up_display": display.replace(
                    "{0}", self._display_number(amount)
                ) if display else "",
                "note": (
                    f"Calculated from the observed action_type {action_type} "
                    f"{effect_family} fields. Other action parameters remain "
                    "available in the raw record."
                ),
            }

        return {
            "formula_status": "raw_only",
            "selected_level": skill_level,
            "note": (
                f"No verified level formula is implemented for action_type "
                f"{action_type}. All original action values are preserved below."
            ),
        }

    def _search_unit_skills(
        self,
        query: str,
        *,
        skill_level: int,
        limit: int,
        unit_ids: Sequence[int] = (),
    ) -> list[MetadataSearchResult]:
        """Resolve Unit -> skill slot -> skill_data -> skill_action relationships."""
        try:
            requested_level = int(skill_level)
        except (TypeError, ValueError):
            raise ValueError("Skill Level must be a whole number from 1 to 999.")
        if not 1 <= requested_level <= 999:
            raise ValueError("Skill Level must be a whole number from 1 to 999.")

        tables = self._table_names()
        needed = {"unit_data", "unit_skill_data", "skill_data", "skill_action"}
        if not needed.issubset(tables):
            missing = ", ".join(sorted(needed - tables))
            raise ValueError(f"Skill parser tables are missing: {missing}")

        def fetch_rows(
            table_name: str,
            where: str,
            parameters: Sequence[Any] = (),
            *,
            row_limit: int = 500,
        ) -> list[dict[str, Any]]:
            if table_name not in tables:
                return []
            schema = self._columns(table_name, tables)
            names = [item["name"] for item in schema]
            sql = f"SELECT * FROM {_quote_identifier(table_name)}"
            if where:
                sql += " WHERE " + where
            sql += " LIMIT ?"
            rows = self.database.fetchall(sql, tuple(parameters) + (row_limit,))
            return [
                {
                    names[index]: row[index]
                    for index in range(min(len(names), len(row)))
                }
                for row in rows
            ]

        bounded_unit_ids = tuple(
            uid for uid in (int(x) for x in unit_ids) if uid > 0
        )[:MAX_RESOLVED_UNIT_IDS]

        if bounded_unit_ids:
            placeholders = ", ".join("?" for _ in bounded_unit_ids)
            unit_rows = fetch_rows(
                "unit_data",
                f'"unit_id" IN ({placeholders})',
                bounded_unit_ids,
                row_limit=100,
            )
            direct_unit_ids = set(bounded_unit_ids)
            matching_skill_rows: list[dict[str, Any]] = []
            matched_skill_ids: set[int] = set()
            unit_skill_rows = fetch_rows(
                "unit_skill_data",
                f'"unit_id" IN ({placeholders})',
                bounded_unit_ids,
                row_limit=10000,
            )
        else:
            escaped = query.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            pattern = f"%{escaped}%"

            parsed_query_id = _parse_ascii_int(query)
            unit_id_clause = "unit_id = ?" if parsed_query_id is not None else ""
            unit_parameters: tuple[Any, ...] = (
                (parsed_query_id,) if parsed_query_id is not None else ()
            )
            unit_text_columns = [
                name for name in ("unit_name", "unit_name_jp", "kana", "comment")
                if name in {item["name"] for item in self._columns("unit_data", tables)}
            ]
            unit_text_clause = " OR ".join(
                f"CAST({_quote_identifier(name)} AS TEXT) LIKE ? ESCAPE '!'"
                for name in unit_text_columns
            )
            unit_parts = [part for part in (unit_id_clause, f"({unit_text_clause})" if unit_text_clause else "") if part]
            unit_rows = fetch_rows(
                "unit_data",
                " OR ".join(unit_parts),
                unit_parameters + tuple(pattern for _ in unit_text_columns),
                row_limit=100,
            )
            direct_unit_ids = {
                int(row["unit_id"]) for row in unit_rows if row.get("unit_id") is not None
            }

            skill_schema = self._columns("skill_data", tables)
            skill_columns = {item["name"] for item in skill_schema}
            skill_parts: list[str] = []
            skill_parameters: list[Any] = []
            if parsed_query_id is not None and "skill_id" in skill_columns:
                skill_parts.append('"skill_id" = ?')
                skill_parameters.append(parsed_query_id)
            for name in ("name", "name_jp", "description", "description_jp"):
                if name in skill_columns:
                    skill_parts.append(
                        f"CAST({_quote_identifier(name)} AS TEXT) LIKE ? ESCAPE '!'"
                    )
                    skill_parameters.append(pattern)
            matching_skill_rows = fetch_rows(
                "skill_data",
                " OR ".join(skill_parts),
                tuple(skill_parameters),
                row_limit=200,
            )
            matched_skill_ids = {
                int(row["skill_id"])
                for row in matching_skill_rows
                if row.get("skill_id") is not None
            }

            action_rows: list[dict[str, Any]] = []
            action_schema = self._columns("skill_action", tables)
            action_columns = {item["name"] for item in action_schema}
            action_parts: list[str] = []
            action_parameters: list[Any] = []
            if parsed_query_id is not None and "action_id" in action_columns:
                action_parts.append('"action_id" = ?')
                action_parameters.append(parsed_query_id)
            for name in ("description", "level_up_disp"):
                if name in action_columns:
                    action_parts.append(
                        f"CAST({_quote_identifier(name)} AS TEXT) LIKE ? ESCAPE '!'"
                    )
                    action_parameters.append(pattern)
            if action_parts:
                action_rows = fetch_rows(
                    "skill_action",
                    " OR ".join(action_parts),
                    tuple(action_parameters),
                    row_limit=200,
                )
            matched_action_ids = {
                int(row["action_id"])
                for row in action_rows
                if row.get("action_id") is not None
            }

            # Reverse-resolve action_id references to their owning skill_data rows.
            if matched_action_ids:
                action_reference_columns = [
                    item["name"]
                    for item in skill_schema
                    if re.fullmatch(r"(?:depend_)?action_\d+", item["name"])
                ]
                placeholders = ", ".join("?" for _ in matched_action_ids)
                ref_parts = [
                    f"{_quote_identifier(name)} IN ({placeholders})"
                    for name in action_reference_columns
                ]
                if ref_parts:
                    reference_rows = fetch_rows(
                        "skill_data",
                        " OR ".join(ref_parts),
                        tuple(sorted(matched_action_ids)) * len(action_reference_columns),
                        row_limit=500,
                    )
                    matching_skill_rows.extend(reference_rows)
                    matched_skill_ids.update(
                        int(row["skill_id"])
                        for row in reference_rows
                        if row.get("skill_id") is not None
                    )

            unit_skill_rows = fetch_rows("unit_skill_data", "", row_limit=10000)
        matched_slots: list[tuple[dict[str, Any], str, int]] = []
        for mapping in unit_skill_rows:
            unit_id = mapping.get("unit_id")
            if unit_id is None:
                continue
            for slot, value in mapping.items():
                if slot == "unit_id" or not re.fullmatch(
                    r"(?:union_burst|sp_union_burst|main_skill_\d+|ex_skill_\d+|"
                    r"sp_skill_\d+|main_skill_evolution_\d+|ex_skill_evolution_\d+|"
                    r"union_burst_evolution|main_skill_revolution_\d+|"
                    r"sp_skill_evolution_\d+|sp_skill_revolution_\d+)",
                    slot,
                ):
                    continue
                try:
                    skill_id = int(value or 0)
                except (TypeError, ValueError):
                    continue
                if skill_id <= 0:
                    continue
                if int(unit_id) in direct_unit_ids or skill_id in matched_skill_ids:
                    matched_slots.append((mapping, slot, skill_id))

        # Keep matching direct skill rows even if this release does not expose
        # unit_skill_data mappings for a particular skill.
        known_slot_ids = {skill_id for _mapping, _slot, skill_id in matched_slots}
        for skill_row in matching_skill_rows:
            skill_id_value = skill_row.get("skill_id")
            if skill_id_value is None:
                continue
            skill_id = int(skill_id_value)
            if skill_id not in known_slot_ids and not direct_unit_ids:
                matched_slots.append(({"unit_id": None}, "(unassigned slot)", skill_id))
                known_slot_ids.add(skill_id)

        if not matched_slots:
            return []

        def slot_sort_key(item: tuple[dict[str, Any], str, int]) -> tuple[int, int, int]:
            unit_mapping, slot_name, _skill_id = item
            unit_key = int(unit_mapping.get("unit_id") or 0)
            if slot_name == "union_burst":
                return (unit_key, 0, 0)
            if slot_name == "union_burst_evolution":
                return (unit_key, 1, 0)
            if slot_name == "sp_union_burst":
                return (unit_key, 2, 0)
            patterns = (
                (r"main_skill_(\d+)$", 10),
                (r"main_skill_evolution_(\d+)$", 30),
                (r"main_skill_revolution_(\d+)$", 40),
                (r"ex_skill_(\d+)$", 50),
                (r"ex_skill_evolution_(\d+)$", 60),
                (r"sp_skill_(\d+)$", 70),
                (r"sp_skill_evolution_(\d+)$", 80),
                (r"sp_skill_revolution_(\d+)$", 90),
            )
            for pattern, priority in patterns:
                match = re.fullmatch(pattern, slot_name)
                if match:
                    return (unit_key, priority, int(match.group(1)))
            return (unit_key, 999, 999)

        matched_slots.sort(key=slot_sort_key)
        unit_rows_by_id: dict[int, dict[str, Any]] = {
            int(row["unit_id"]): row
            for row in unit_rows
            if row.get("unit_id") is not None
        }
        results: list[MetadataSearchResult] = []

        slot_labels = {
            "union_burst": "Union Burst",
            "union_burst_evolution": "Union Burst Evolution",
            "sp_union_burst": "Special Union Burst",
        }

        for mapping, slot, base_skill_id in matched_slots:
            unit_id = mapping.get("unit_id")
            unit = unit_rows_by_id.get(int(unit_id)) if unit_id is not None else None
            if unit is None and unit_id is not None:
                related_unit = fetch_rows(
                    "unit_data", '"unit_id" = ?', (int(unit_id),), row_limit=1
                )
                unit = related_unit[0] if related_unit else None

            base_rows = fetch_rows(
                "skill_data", '"skill_id" = ?', (base_skill_id,), row_limit=1
            )
            if not base_rows:
                continue
            base_skill = base_rows[0]
            override_rows = fetch_rows(
                "unit_skill_data_rf",
                '"skill_id" = ?',
                (base_skill_id,),
                row_limit=100,
            )
            applicable_overrides = []
            for override in override_rows:
                try:
                    minimum = int(override.get("min_lv") or 0)
                    maximum = int(override.get("max_lv") or -1)
                except (TypeError, ValueError):
                    continue
                if minimum <= requested_level and (maximum < 0 or requested_level <= maximum):
                    applicable_overrides.append(override)

            active_skill_id = base_skill_id
            if applicable_overrides:
                applicable_overrides.sort(key=lambda item: int(item.get("min_lv") or 0))
                active_skill_id = int(
                    applicable_overrides[-1].get("rf_skill_id") or base_skill_id
                )
            active_rows = (
                fetch_rows("skill_data", '"skill_id" = ?', (active_skill_id,), row_limit=1)
                if active_skill_id != base_skill_id
                else base_rows
            )
            active_skill = active_rows[0] if active_rows else base_skill

            reference_rows: list[dict[str, Any]] = []
            seen_actions: dict[int, dict[str, Any]] = {}
            ref_columns = [
                item["name"]
                for item in self._columns("skill_data", tables)
                if re.fullmatch(r"(?:depend_)?action_\d+", item["name"])
            ]
            def reference_order(name: str) -> tuple[int, int]:
                match = re.search(r"(\d+)$", name)
                return (int(match.group(1)) if match else 999, 1 if name.startswith("depend_") else 0)

            for column in sorted(ref_columns, key=reference_order):
                value = active_skill.get(column)
                try:
                    action_id = int(value or 0)
                except (TypeError, ValueError):
                    continue
                if action_id <= 0:
                    continue
                if action_id not in seen_actions:
                    found = fetch_rows(
                        "skill_action", '"action_id" = ?', (action_id,), row_limit=1
                    )
                    if found:
                        action = found[0]
                        action["references"] = [column]
                        seen_actions[action_id] = action
                        reference_rows.append(action)
                else:
                    seen_actions[action_id]["references"].append(column)

            analyzed_actions: list[dict[str, Any]] = []
            for action in reference_rows:
                value_keys = [
                    f"action_value_{index}" for index in range(1, 8)
                ]
                raw_values = {
                    key: action.get(key) for key in value_keys if key in action
                }
                analysis = self._skill_action_level_analysis(
                    action, requested_level
                )
                analyzed_actions.append(
                    {
                        "action_id": action.get("action_id"),
                        "references": action.get("references", []),
                        "action_type": action.get("action_type"),
                        "action_detail_1": action.get("action_detail_1"),
                        "action_detail_2": action.get("action_detail_2"),
                        "action_detail_3": action.get("action_detail_3"),
                        "class_id": action.get("class_id"),
                        "description": action.get("description"),
                        "level_up_disp": action.get("level_up_disp"),
                        "target_assignment": action.get("target_assignment"),
                        "target_area": action.get("target_area"),
                        "target_type": action.get("target_type"),
                        "target_number": action.get("target_number"),
                        "target_range": action.get("target_range"),
                        "target_count": action.get("target_count"),
                        "raw_action_values": raw_values,
                        "level_analysis": analysis,
                    }
                )

            unit_name = _as_text((unit or {}).get("unit_name")).strip()
            unit_name_jp = _as_text((unit or {}).get("unit_name_jp")).strip()
            display_unit = " / ".join(
                item for item in (unit_name, unit_name_jp) if item
            ) or (f"Unit {unit_id}" if unit_id is not None else "Unassigned skill")
            base_name = _as_text(base_skill.get("name")).strip()
            active_name = _as_text(active_skill.get("name")).strip()
            friendly_slot = slot_labels.get(
                slot,
                slot.replace("_", " ").title(),
            )
            title = f"{display_unit} · {friendly_slot}: {active_name or base_name}"
            summary = (
                _as_text(active_skill.get("description"))
                or _as_text(active_skill.get("description_jp"))
                or "No skill description stored."
            )

            derived: dict[str, Any] = {
                "Unit": display_unit,
                "Unit ID": unit_id,
                "Skill slot": f"{friendly_slot} ({slot})",
                "Base skill ID": base_skill_id,
                "Active skill ID at selected level": active_skill_id,
                "Skill level selected": requested_level,
                "Skill name": active_name or base_name,
                "Skill description": active_skill.get("description") or "",
                "Skill description (JP)": active_skill.get("description_jp") or "",
                "Skill cast time (seconds)": active_skill.get("skill_cast_time"),
                "Skill type": active_skill.get("skill_type"),
                "Icon type": active_skill.get("icon_type"),
                "Skill area width": active_skill.get("skill_area_width"),
                "Boss UB cooldown (seconds)": active_skill.get("boss_ub_cool_time"),
            }
            if override_rows:
                derived["Level-based replacement rules"] = [
                    {
                        "skill_id": item.get("skill_id"),
                        "rf_skill_id": item.get("rf_skill_id"),
                        "min_lv": item.get("min_lv"),
                        "max_lv": item.get("max_lv"),
                        "active_at_selected_level": item in applicable_overrides,
                    }
                    for item in override_rows
                ]
            if analyzed_actions:
                derived["Resolved skill actions"] = analyzed_actions
            else:
                derived["Resolved skill actions"] = (
                    "No skill_action rows were found for this skill's action references."
                )

            values: dict[str, Any] = {
                "unit_data": unit or {},
                "unit_skill_data_slot": slot,
                "base_skill_data": base_skill,
                "active_skill_data": active_skill,
                "unit_skill_data_rf": override_rows,
                "skill_action_records": reference_rows,
            }
            results.append(
                MetadataSearchResult(
                    table_name="unit_skill_data → skill_data → skill_action",
                    key=f"unit_id={unit_id}; slot={slot}; skill_id={base_skill_id}",
                    title=title,
                    preview=summary.replace("\r", " ").replace("\n", " ")[:220],
                    values=values,
                    derived=derived,
                )
            )
            if len(results) >= limit:
                break

        return results

    @staticmethod
    def story_id_type(story_id: str | int) -> str:
        value = str(story_id).strip()
        if not value or not value.isascii() or not value.isdigit():
            return "Unknown / not a numeric Story ID"
        return STORY_ID_TYPES.get(value[0], "Unknown Story ID prefix")

    def _related_row(
        self,
        table_name: str,
        match_column: str,
        match_value: Any,
        wanted_columns: Sequence[str],
    ) -> dict[str, Any]:
        """Read a small, optional related row without assuming every DB release has it."""
        tables = self._table_names()
        if table_name not in tables or match_value is None:
            return {}
        schema = self._columns(table_name, tables)
        available = {item["name"] for item in schema}
        if match_column not in available:
            return {}
        selected = [name for name in wanted_columns if name in available]
        if not selected:
            return {}
        rows = self.database.fetchall(
            "SELECT "
            + ", ".join(_quote_identifier(name) for name in selected)
            + f" FROM {_quote_identifier(table_name)}"
            + f" WHERE {_quote_identifier(match_column)} = ? LIMIT 1",
            (match_value,),
        )
        if not rows:
            return {}
        return {
            name: rows[0][index]
            for index, name in enumerate(selected)
        }

    def _related_rows(
        self,
        table_name: str,
        match_column: str,
        match_values: Sequence[Any],
        wanted_columns: Sequence[str],
        *,
        limit: int = 250,
        equals: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Read bounded related rows using an optional, schema-checked foreign key."""
        tables = self._table_names()
        values = tuple(dict.fromkeys(value for value in match_values if value is not None))
        if table_name not in tables or not values:
            return []
        schema = self._columns(table_name, tables)
        available = {item["name"] for item in schema}
        if match_column not in available:
            return []
        selected = [name for name in wanted_columns if name in available]
        if not selected:
            return []
        predicates = [
            f"{_quote_identifier(match_column)} IN ({', '.join('?' for _ in values)})"
        ]
        parameters: list[Any] = list(values)
        for column, expected in (equals or {}).items():
            if column not in available:
                return []
            predicates.append(f"{_quote_identifier(column)} = ?")
            parameters.append(expected)
        rows = self.database.fetchall(
            "SELECT "
            + ", ".join(_quote_identifier(name) for name in selected)
            + f" FROM {_quote_identifier(table_name)}"
            + " WHERE " + " AND ".join(predicates)
            + " LIMIT ?",
            tuple(parameters) + (max(1, min(int(limit), 1000)),),
        )
        return [
            {name: row[index] for index, name in enumerate(selected)}
            for row in rows
        ]

    def _unit_asset_annotations(
        self, table_name: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        """Resolve character, homepage background, and My Page still IDs from the DB."""
        if table_name not in {
            "unit_comments", "room_unit_comments", "room_unit_comment",
            "unit_profile", "unit_data", "story_detail",
        }:
            return {}
        if table_name == "story_detail":
            story_id = _as_text(values.get("story_id")).strip()
            # The requirement_id -> Unit ID relation is verified for character
            # stories only; do not infer it for other story families.
            if not (len(story_id) == 7 and story_id.startswith("1")):
                return {}
            unit_id = values.get("requirement_id")
        else:
            unit_id = values.get("unit_id")
        if unit_id in (None, 0, "0", ""):
            return {}

        annotations: dict[str, Any] = {}
        unit_row = self._related_row(
            "unit_data",
            "unit_id",
            unit_id,
            ("unit_id", "unit_name", "unit_name_jp", "prefab_id", "prefab_id_battle"),
        )
        if unit_row:
            annotations["Related unit data for CDN search"] = unit_row

        # unit_background directly links the character Unit ID to a CDN background ID.
        background_row = self._related_row(
            "unit_background",
            "unit_id",
            unit_id,
            ("unit_id", "unit_name", "bg_name", "bg_id"),
        )
        if background_row:
            annotations["Related homepage background for CDN search"] = background_row

        # Character-story rows use requirement_id as the Unit ID. The still table
        # then marks which story stills are allowed on My Page and exposes their
        # own still_id and the internal unit ID used by those visual assets.
        story_rows = self._related_rows(
            "story_detail",
            "requirement_id",
            (unit_id,),
            ("story_id",),
            limit=250,
        )
        story_ids = tuple(
            row["story_id"] for row in story_rows
            if row.get("story_id") not in (None, 0, "0", "")
        )
        if story_ids:
            still_rows = self._related_rows(
                "still",
                "story_id",
                story_ids,
                ("story_id", "still_id", "my_page_flag", "unit_id_1"),
                limit=1000,
                equals={"my_page_flag": 1},
            )
            my_page_stills = [
                row for row in still_rows
                if row.get("my_page_flag") in (1, True, "1")
                and row.get("still_id") not in (None, 0, "0", "")
            ]
            if my_page_stills:
                annotations["My Page still assets for CDN search"] = my_page_stills

        return annotations

    def _story_annotations(
        self, table_name: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        """Add DB-backed Story ID interpretation without modifying the source row."""
        story_tables = {
            name
            for names in STORY_TABLES_BY_PREFIX.values()
            for name in names
        }
        if table_name not in story_tables:
            return {}

        story_id = _as_text(values.get("story_id")).strip()
        if not story_id.isascii() or not story_id.isdigit():
            return {}

        annotations: dict[str, Any] = {
            "Story category": self.story_id_type(story_id),
        }
        if story_id[0] != "1":
            return annotations

        story_group_id = values.get("story_group_id")
        love_level = values.get("love_level")
        requirement_id = values.get("requirement_id")
        previous_story_id = values.get("pre_story_id")

        if story_group_id is not None:
            annotations["Story group ID"] = story_group_id
        if love_level is not None:
            annotations["Episode / love level"] = love_level
        if requirement_id not in (None, 0):
            annotations["Requirement / character Unit ID"] = requirement_id
        if previous_story_id not in (None, 0):
            annotations["Previous Story ID"] = previous_story_id

        # For the 7-digit character-story IDs in the supplied sample, the first
        # digit plus the next three digits equals story_group_id, while the last
        # three digits equal love_level. Only call the layout verified when both
        # independent DB fields agree; never infer this layout for other prefixes.
        if len(story_id) == 7 and story_group_id is not None and love_level is not None:
            candidate_group = int(story_id[:4])
            candidate_episode = int(story_id[4:])
            if (
                candidate_group == int(story_group_id)
                and candidate_episode == int(love_level)
            ):
                annotations["Verified ID layout"] = (
                    f"{story_id[0]} | {story_id[1:4]} | {story_id[4:]}"
                )
            else:
                annotations["ID layout candidate (unverified)"] = (
                    f"{story_id[0]} | {story_id[1:4]} | {story_id[4:]}"
                )

        # The supplied master DB resolves requirement_id to unit_data.unit_id.
        unit_row = self._related_row(
            "unit_data",
            "unit_id",
            requirement_id,
            ("unit_name", "unit_name_jp"),
        )
        if unit_row:
            english_name = _as_text(unit_row.get("unit_name")).strip()
            japanese_name = _as_text(unit_row.get("unit_name_jp")).strip()
            character_name = " / ".join(
                name for name in (english_name, japanese_name) if name
            )
            if character_name:
                annotations["Character resolved from unit_data"] = character_name

        # chara_story_status supplies an independent character-group reference
        # and the localized unlock label for a character-story row.
        status_row = self._related_row(
            "chara_story_status",
            "story_id",
            int(story_id),
            ("chara_id_1", "unlock_story_name"),
        )
        if status_row:
            if status_row.get("chara_id_1") not in (None, 0):
                annotations["Character group ID (chara_id_1)"] = status_row[
                    "chara_id_1"
                ]
            unlock_name = _as_text(status_row.get("unlock_story_name")).strip()
            if unlock_name:
                annotations["Unlock story name"] = unlock_name

        return annotations

    @staticmethod
    def _record_key(
        values: dict[str, Any],
        schema: Sequence[dict[str, Any]] | None = None,
    ) -> str:
        # Prefer the real SQLite primary key. This matters for dialogue tables:
        # multiple unit_comments rows share unit_id but have distinct id values,
        # and room_unit_comments uses a composite primary key.
        if schema is not None:
            primary_key = sorted(
                (
                    item
                    for item in schema
                    if int(item.get("primary_key_order", 0)) > 0
                ),
                key=lambda item: int(item["primary_key_order"]),
            )
            primary_values = [
                f"{item['name']}={_as_text(values[item['name']])}"
                for item in primary_key
                if item["name"] in values and values[item["name"]] is not None
            ]
            if primary_values:
                return ", ".join(primary_values)

        for name in _ID_COLUMNS:
            if name in values and values[name] is not None:
                return f"{name}={_as_text(values[name])}"
        return ""

    @staticmethod
    def _record_title(values: dict[str, Any]) -> str:
        for name in _TITLE_COLUMNS:
            value = _as_text(values.get(name)).strip()
            if value:
                return value.replace("\r", " ").replace("\n", " ")[:180]
        return ""

    @staticmethod
    def _record_preview(values: dict[str, Any]) -> str:
        for name in _TEXT_COLUMNS:
            value = _as_text(values.get(name)).strip()
            if value:
                return value.replace("\r", " ").replace("\n", " ")[:220]
        # Also expose Japanese values in fields such as quest_name,
        # equipment_name, and enemy name_jp that are not named "comment" or
        # "description".
        for value in values.values():
            text_value = _as_text(value).strip()
            if contains_japanese_text(text_value):
                return text_value.replace("\r", " ").replace("\n", " ")[:220]
        return ""


__all__ = [
    "CATEGORY_TABLES",
    "MAX_ALIAS_TABLE_PROBES",
    "METADATA_GROUPS",
    "STORY_ID_TYPES",
    "STORY_TABLES_BY_PREFIX",
    "MetadataAudit",
    "MetadataAuditEntry",
    "MetadataCatalog",
    "MetadataGroup",
    "MetadataSearchResult",
    "MetadataSearchResults",
    "validate_metadata_connection",
]

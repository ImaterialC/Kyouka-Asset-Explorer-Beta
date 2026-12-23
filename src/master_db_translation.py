from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from .metadata_catalog import CATEGORY_TABLES, MetadataCatalog

_SLOT = re.compile(
    r"(?:union_burst|sp_union_burst|main_skill_\d+|ex_skill_\d+|sp_skill_\d+|"
    r"main_skill_evolution_\d+|ex_skill_evolution_\d+|union_burst_evolution|"
    r"main_skill_revolution_\d+|sp_skill_evolution_\d+|sp_skill_revolution_\d+)$"
)
_ACTION = re.compile(r"(?:depend_)?action_\d+$")


def _columns(catalog: MetadataCatalog, table: str) -> list[str]:
    return [item["name"] for item in catalog._columns(table)]


def _id_from_key(key: str, field: str) -> int | None:
    match = re.search(
        rf"(?:^|[;,\s]){re.escape(field)}\s*=\s*(\d+)(?:$|[;,\s])",
        str(key or ""),
    )
    return int(match.group(1)) if match else None


def _positive_id(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number > 0 else None


def _skill_links(catalog: MetadataCatalog):
    """Build relationships only from explicit Unit/slot/skill/action DB columns."""
    tables = catalog._table_names()
    required = {"unit_data", "unit_skill_data", "skill_data"}
    if not required.issubset(tables):
        return {}, {}, {}, {}, {}

    db = catalog.database
    units: dict[int, dict[str, Any]] = {}
    name_columns = [
        name for name in ("unit_name", "unit_name_jp", "kana")
        if name in set(_columns(catalog, "unit_data"))
    ]
    unit_select = ["unit_id", *name_columns]
    for row in db.fetchall(
        "SELECT " + ", ".join(f'"{name}"' for name in unit_select)
        + ' FROM "unit_data" WHERE "unit_id" IS NOT NULL'
    ):
        unit_id = _positive_id(row[0])
        if unit_id is not None:
            units[unit_id] = dict(zip(unit_select, row))

    slots = [
        name for name in _columns(catalog, "unit_skill_data")
        if _SLOT.fullmatch(name)
    ]
    skill_to_units: dict[int, list[dict[str, Any]]] = {}
    if slots:
        selected = ["unit_id", *slots]
        rows = db.fetchall(
            "SELECT " + ", ".join(f'"{name}"' for name in selected)
            + ' FROM "unit_skill_data" WHERE "unit_id" IS NOT NULL'
        )
        for row in rows:
            unit_id = _positive_id(row[0])
            if unit_id is None:
                continue
            unit = units.get(unit_id, {})
            for index, slot in enumerate(slots, start=1):
                skill_id = _positive_id(row[index])
                if skill_id is None:
                    continue
                link = {
                    "unit_id": unit_id,
                    "unit_name": unit.get("unit_name"),
                    "unit_name_jp": unit.get("unit_name_jp"),
                    "skill_slot": slot,
                }
                links = skill_to_units.setdefault(skill_id, [])
                if not any(
                    item["unit_id"] == unit_id and item["skill_slot"] == slot
                    for item in links
                ):
                    links.append(link)

    replacements: dict[int, list[dict[str, Any]]] = {}
    if "unit_skill_data_rf" in tables:
        rf_cols = set(_columns(catalog, "unit_skill_data_rf"))
        if {"skill_id", "rf_skill_id"}.issubset(rf_cols):
            rf_select = [
                name for name in ("skill_id", "rf_skill_id", "min_lv", "max_lv")
                if name in rf_cols
            ]
            for row in db.fetchall(
                "SELECT " + ", ".join(f'"{name}"' for name in rf_select)
                + ' FROM "unit_skill_data_rf"'
            ):
                item = dict(zip(rf_select, row))
                base = _positive_id(item.get("skill_id"))
                replacement = _positive_id(item.get("rf_skill_id"))
                if base is None or replacement is None:
                    continue
                rule = {
                    "base_skill_id": base,
                    "replacement_skill_id": replacement,
                    "min_skill_level": item.get("min_lv"),
                    "max_skill_level": item.get("max_lv"),
                }
                replacements.setdefault(base, []).append(rule)
                for link in skill_to_units.get(base, ()):
                    replacement_link = {
                        **link,
                        "replacement_for_skill_id": base,
                        "min_skill_level": item.get("min_lv"),
                        "max_skill_level": item.get("max_lv"),
                    }
                    links = skill_to_units.setdefault(replacement, [])
                    if not any(
                        existing.get("unit_id") == replacement_link["unit_id"]
                        and existing.get("skill_slot") == replacement_link["skill_slot"]
                        and existing.get("replacement_for_skill_id") == base
                        for existing in links
                    ):
                        links.append(replacement_link)

    skill_cols = set(_columns(catalog, "skill_data"))
    action_columns = sorted(
        (name for name in skill_cols if _ACTION.fullmatch(name)),
        key=lambda name: (
            int(name.rsplit("_", 1)[-1]),
            name.startswith("depend_"),
        ),
    )
    info_columns = [
        name for name in ("skill_id", "name", "name_jp")
        if name in skill_cols
    ] + [name for name in action_columns if name not in {"skill_id", "name", "name_jp"}]
    action_to_skills: dict[int, list[int]] = {}
    skill_to_actions: dict[int, list[int]] = {}
    skill_info: dict[int, dict[str, Any]] = {}
    if "skill_id" in info_columns:
        for row in db.fetchall(
            "SELECT " + ", ".join(f'"{name}"' for name in info_columns)
            + ' FROM "skill_data" WHERE "skill_id" IS NOT NULL'
        ):
            values = dict(zip(info_columns, row))
            skill_id = _positive_id(values.get("skill_id"))
            if skill_id is None:
                continue
            skill_info[skill_id] = {
                name: values[name]
                for name in ("name", "name_jp")
                if values.get(name) not in (None, "")
            }
            for column in action_columns:
                action_id = _positive_id(values.get(column))
                if action_id is not None:
                    skill_ids = action_to_skills.setdefault(action_id, [])
                    if skill_id not in skill_ids:
                        skill_ids.append(skill_id)
                    referenced = skill_to_actions.setdefault(skill_id, [])
                    if action_id not in referenced:
                        referenced.append(action_id)

    return skill_to_units, action_to_skills, skill_info, replacements, skill_to_actions


def _enemy_parameter_matches(
    catalog: MetadataCatalog,
) -> tuple[dict[int, list[dict[str, Any]]], bool]:
    """Resolve override IDs only by exact enemy_parameter.enemy_id equality."""
    tables = catalog._table_names()
    if not {"enemy_comment_override", "enemy_parameter"}.issubset(tables):
        return {}, False
    if "enemy_id" not in set(_columns(catalog, "enemy_comment_override")):
        return {}, False
    parameter_columns = set(_columns(catalog, "enemy_parameter"))
    if "enemy_id" not in parameter_columns:
        return {}, False
    ids = sorted({
        value
        for row in catalog.database.fetchall(
            'SELECT DISTINCT "enemy_id" FROM "enemy_comment_override" '
            'WHERE "enemy_id" IS NOT NULL'
        )
        if (value := _positive_id(row[0])) is not None
    })
    selected_exprs: list[tuple[str, str]] = []
    for name in ("enemy_id", "unit_id", "name", "level"):
        if name in parameter_columns:
            selected_exprs.append((name, f'"{name}"'))
        elif name == "name" and "name_jp" in parameter_columns:
            selected_exprs.append(("name", '"name_jp" AS "name"'))
    selected = [name for name, _ in selected_exprs]
    select_sql = ", ".join(expr for _, expr in selected_exprs)
    matches: dict[int, list[dict[str, Any]]] = {}
    for offset in range(0, len(ids), 400):
        chunk = ids[offset : offset + 400]
        placeholders = ", ".join("?" for _ in chunk)
        for row in catalog.database.fetchall(
            f"SELECT {select_sql}"
            f' FROM "enemy_parameter" WHERE "enemy_id" IN ({placeholders})',
            tuple(chunk),
        ):
            values = dict(zip(selected, row))
            enemy_id = _positive_id(values.get("enemy_id"))
            if enemy_id is not None:
                matches.setdefault(enemy_id, []).append(values)
    return matches, True


def _category_tables(
    catalog: MetadataCatalog, category: str
) -> tuple[str, ...] | None:
    if category == "All Japanese text":
        return None
    if category == "Specific Unit (ID)":
        raise ValueError(
            "Specific Unit (ID) is a relationship-based view, not a table category. "
            "Choose a Unit, run the search, then use Export Translation Entries."
        )
    if category == "Detected comment/text fields":
        configured = tuple(dict.fromkeys(
            str(item["table_name"])
            for item in catalog.comment_field_inventory(limit=10000)
            if item.get("table_name")
        ))
    else:
        tables = CATEGORY_TABLES.get(category)
        if tables is None:
            raise ValueError(f"Unknown Master DB translation category: {category}")
        configured = tuple(dict.fromkeys(str(name) for name in tables))

    available = catalog._table_names()
    selected = tuple(name for name in configured if name in available)
    if not selected:
        raise ValueError(
            f"No tables for category '{category}' exist in the active Master DB."
        )
    return selected


def iter_category_translation_entries(
    catalog: MetadataCatalog,
    category: str,
    *,
    limit: int | None = None,
    batch_size: int = 500,
) -> Iterator[dict[str, Any]]:
    """Stream the complete Japanese text corpus for one category.

    This bypasses the GUI's 250-result search window. DB text remains a distinct
    corpus from Japanese strings extracted from local Unity AssetBundles.
    """
    table_names = _category_tables(catalog, category)
    skill_data = _skill_links(catalog) if category == "Unit skills" else ({}, {}, {}, {}, {})
    enemy_matches, enemy_lookup_available = (
        _enemy_parameter_matches(catalog)
        if category == "Monster descriptions"
        else ({}, False)
    )
    iterator = catalog.iter_japanese_text_entries(
        limit=limit, batch_size=batch_size, table_names=table_names
    )
    try:
        for original in iterator:
            entry = dict(original)
            context = dict(entry.get("context") or {})
            source_table = entry.get("source_table")

            if category == "Unit skills":
                skill_to_units, action_to_skills, skill_info, replacements, skill_to_actions = skill_data
                if source_table == "skill_data":
                    skill_id = _id_from_key(entry.get("record_key", ""), "skill_id")
                    if skill_id is not None:
                        context["linked_unit_slots"] = skill_to_units.get(skill_id, [])
                        context["referenced_action_ids"] = skill_to_actions.get(
                            skill_id, []
                        )
                        context["level_replacement_rules"] = replacements.get(
                            skill_id, []
                        )
                elif source_table == "skill_action":
                    action_id = _id_from_key(entry.get("record_key", ""), "action_id")
                    if action_id is not None:
                        skill_ids = action_to_skills.get(action_id, [])
                        context["linked_skill_ids"] = skill_ids
                        context["linked_skills"] = [
                            {"skill_id": skill_id, **skill_info.get(skill_id, {})}
                            for skill_id in skill_ids
                        ]
                        links: list[dict[str, Any]] = []
                        seen: set[tuple[Any, ...]] = set()
                        for skill_id in skill_ids:
                            for link in skill_to_units.get(skill_id, ()):
                                identity = (
                                    link.get("unit_id"),
                                    link.get("skill_slot"),
                                    link.get("replacement_for_skill_id"),
                                )
                                if identity not in seen:
                                    seen.add(identity)
                                    links.append(link)
                        context["linked_unit_slots"] = links

            if category == "Monster descriptions" and source_table == "enemy_comment_override":
                enemy_id = _id_from_key(entry.get("record_key", ""), "enemy_id")
                matches = enemy_matches.get(enemy_id, []) if enemy_id is not None else []
                context["enemy_parameter_relationship"] = {
                    "status": "matched" if matches else (
                        "no_exact_match" if enemy_lookup_available else "source_unavailable"
                    ),
                    "join": "enemy_comment_override.enemy_id = enemy_parameter.enemy_id",
                    "matches": matches,
                }

            entry["context"] = context
            yield entry
    finally:
        iterator.close()


__all__ = ["iter_category_translation_entries"]

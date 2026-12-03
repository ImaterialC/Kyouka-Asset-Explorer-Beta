from __future__ import annotations

from io import BufferedReader, BytesIO, RawIOBase
from pathlib import Path
from typing import cast

from .mdb import MDB


class Cysp2Skel:
    _unit_class_data: dict[str, dict[str, str]] | None = None

    __slots__ = (
        "_cysp_dir",
        "mdb",
        "_current_base",
        "_current_base_animation_count",
        "_current_animation_count_index",
        "_default_base",
        "_default_base_animation_count",
        "_default_animation_count_index",
        "last_error",
    )

    def __init__(self, cysp_dir: str | Path, mdb: MDB) -> None:
        self._cysp_dir = Path(cysp_dir)
        self.mdb = mdb
        self._current_base: BufferedReader | None = None
        self._current_base_animation_count: int = 0
        self._current_animation_count_index: int = 0
        self._default_base: BufferedReader | None = None
        self._default_base_animation_count: int = 0
        self._default_animation_count_index: int = 0
        self.last_error: str = ""

    def _resolve_cysp_input_path(
        self, identifier: str, suffix: str, *, field_name: str
    ) -> Path:
        """Resolve one Master-DB-derived CYSP filename beneath the asset root."""
        if not identifier or not identifier.isascii() or not identifier.isdecimal():
            raise ValueError(
                f"Master DB {field_name} must be an ASCII decimal identifier; "
                f"got {identifier!r}."
            )

        try:
            root = self._cysp_dir.resolve()
            candidate = (self._cysp_dir / f"{identifier}{suffix}").resolve()
            candidate.relative_to(root)
        except ValueError as exc:
            raise ValueError(
                f"Master DB {field_name} resolves outside the CYSP asset directory."
            ) from exc
        except (OSError, RuntimeError) as exc:
            raise ValueError(
                f"Unable to resolve the CYSP path for Master DB {field_name}: {exc}"
            ) from exc
        return candidate

    def _get_base(self, str_id: str) -> RawIOBase:
        base_file = self._cysp_dir / f"{str_id}_CHARA_BASE.cysp"
        if not base_file.exists():
            raise FileNotFoundError(
                f"Required file not found: {base_file}. "
                "Download the Spine assets '000000', 'common', and the target unit first (with Text conversion enabled)."
            )

        files: list[str] = [
            f"{str_id}_{name}.cysp"
            for name in [
                "CHARA_BASE",
                "DEAR",
                "NO_WEAPON",
                "POSING",
                "RACE",
                "RUN_JUMP",
                "SMILE",
            ]
        ]

        paths: list[Path] = [self._cysp_dir / file for file in files]

        self._current_base_animation_count = 0
        self._current_animation_count_index = 0
        base = BytesIO()
        for file in paths:
            try:
                with file.open("rb") as f:
                    f.seek(12)
                    count = _read_cysp_animation_table(f, source=file.name)
                    base.write(f.read())
                    if "CHARA_BASE.cysp" in file.name:
                        self._current_animation_count_index = base.tell()
                        base.write(b"\0")
                    else:
                        self._current_base_animation_count += count
            except FileNotFoundError:
                pass
        base.seek(self._current_animation_count_index)
        base.write(
            _encode_animation_count(
                self._current_base_animation_count,
                context=f"{str_id} base skeleton",
            )
        )
        base.seek(0)
        return cast(RawIOBase, base)

    def get_default_base(self) -> BufferedReader:
        """Return the default base cached for this output directory instance."""
        if self._default_base is not None:
            self._default_base.seek(0)
            self._current_base_animation_count = self._default_base_animation_count
            self._current_animation_count_index = self._default_animation_count_index
            return self._default_base

        self._default_base = BufferedReader(self._get_base("000000"))
        self._default_base_animation_count = self._current_base_animation_count
        self._default_animation_count_index = self._current_animation_count_index
        return self._default_base

    def get_unit_data(self) -> dict[str, dict[str, str]]:
        unit_data = self.mdb.fetchall(
            "select unit_id,prefab_id,prefab_id_battle,motion_type from unit_data"
        )
        unit_enemy_data = self.mdb.fetchall(
            "select unit_id,prefab_id,motion_type from unit_enemy_data"
        )

        unit_data_dict = {
            str(unit_id): {
                "motion_type": str(motion_type),
                "prefab_id": str(prefab_id),
                "prefab_id_battle": str(prefab_id_battle),
            }
            for unit_id, prefab_id, prefab_id_battle, motion_type in unit_data
        }
        enemy_data_dict = {
            str(unit_id): {
                "motion_type": str(motion_type),
                "prefab_id": str(prefab_id),
            }
            for unit_id, prefab_id, motion_type in unit_enemy_data
        }

        return enemy_data_dict | unit_data_dict

    @property
    def unit_data(self) -> dict[str, dict[str, str]]:
        if Cysp2Skel._unit_class_data is None:
            Cysp2Skel._unit_class_data = self.get_unit_data()
        return Cysp2Skel._unit_class_data

    def get_skeleton_buffer(self, unit_id: int) -> BufferedReader | None:
        self.last_error = ""
        base_unit_id = str(unit_id // 100) + "01"

        unit = self.unit_data.get(base_unit_id)
        if unit is None:
            for candidate in self.unit_data.values():
                if (
                    candidate.get("prefab_id") == base_unit_id
                    or candidate.get("prefab_id_battle") == base_unit_id
                ):
                    unit = candidate
                    break

        if unit is None:
            self.last_error = f"Unit ID {unit_id} (base {base_unit_id}) was not found in master.db."
            return None

        motion_type = unit.get("motion_type")
        prefab_id = unit.get("prefab_id")
        if motion_type is None:
            self.last_error = f"motion_type is not available for Unit ID {unit_id}."
            return None

        try:
            # These values originate in the selected Master DB and become
            # filename components. Reject path syntax before touching the
            # CYSP filesystem, then resolve and enforce root containment.
            if not motion_type or not motion_type.isascii() or not motion_type.isdecimal():
                raise ValueError(
                    f"Master DB motion_type must be an ASCII decimal identifier; got {motion_type!r}."
                )
            if not prefab_id or not prefab_id.isascii() or not prefab_id.isdecimal():
                raise ValueError(
                    f"Master DB prefab_id must be an ASCII decimal identifier; got {prefab_id!r}."
                )

            if motion_type == "0":
                chara_class = base_unit_id
                self._current_base = BufferedReader(self._get_base(base_unit_id))
            else:
                chara_class = motion_type.rjust(2, "0")
                self._current_base = self.get_default_base()

            paths = [
                self._resolve_cysp_input_path(
                    chara_class, "_COMMON_BATTLE.cysp", field_name="motion_type"
                ),
                self._resolve_cysp_input_path(
                    prefab_id, "_BATTLE.cysp", field_name="prefab_id"
                ),
            ]
        except ValueError as exc:
            self.last_error = f"Invalid Master DB CYSP identifier for Unit ID {unit_id}: {exc}"
            return None

        missing = [str(p) for p in paths if not p.exists()]
        if missing:
            self.last_error = (
                "Required .cysp files were not found:\n  - " + "\n  - ".join(missing)
            )
            return None

        skel = BytesIO()
        skel.write(self._current_base.read())
        class_animation_count = 0
        for file in paths:
            with file.open("rb") as f:
                f.seek(12)
                count = _read_cysp_animation_table(f, source=file.name)
                skel.write(f.read())
                class_animation_count += count
        skel.seek(self._current_animation_count_index)
        anim_count = self._current_base_animation_count + class_animation_count
        skel.write(
            _encode_animation_count(
                anim_count,
                context=f"Unit {unit_id} skeleton",
            )
        )
        skel.seek(0)
        return BufferedReader(cast(RawIOBase, skel))


def _encode_animation_count(count: int, *, context: str) -> bytes:
    """Encode the game's one-byte CYSP/Skel animation allocation count safely."""
    if not 0 <= count <= 0xFF:
        raise ValueError(
            f"{context} requires {count} animations, but the one-byte "
            "CYSP/Skel animation-count field supports 0 through 255. "
            "Select a smaller CYSP group and retry."
        )
    return bytes((count,))


def _read_cysp_animation_count(input: BufferedReader, *, source: str) -> int:
    """Read an animation count and include its source file in malformed-data errors."""
    try:
        count = _read_varint(input)
        if count < 0:
            raise ValueError(f"decoded a negative animation count ({count})")
        return count
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid animation count in {source}: {exc}") from exc


def _read_cysp_animation_table(input: BufferedReader, *, source: str) -> int:
    """Validate the declared animation table fits in the source CYSP file."""
    count = _read_cysp_animation_count(input, source=source)
    required_offset = (count + 1) * 32
    input.seek(0, 2)
    file_size = input.tell()
    if required_offset > file_size:
        raise ValueError(
            f"Invalid animation table in {source}: count {count} requires "
            f"offset {required_offset}, but the file is only {file_size} bytes."
        )
    input.seek(required_offset)
    return count


def int32(x: int) -> int:
    if x > 0xFFFFFFFF:
        raise OverflowError
    if x > 0x7FFFFFFF:
        x = 0x100000000 - x
        if x < 2147483648:
            return -x
        return -2147483648
    return x


def _read_byte(input: BufferedReader) -> int:
    raw = input.read(1)
    if not raw:
        raise ValueError(
            "Unexpected end of CYSP data while reading an animation-count varint."
        )
    return raw[0]


def _read_varint(input: BufferedReader, optimizePositive: bool = True) -> int:
    b = _read_byte(input)
    value = b & 0x7F
    if b & 0x80:
        b = _read_byte(input)
        value |= (b & 0x7F) << 7
        if b & 0x80:
            b = _read_byte(input)
            value |= (b & 0x7F) << 14
            if b & 0x80:
                b = _read_byte(input)
                value |= (b & 0x7F) << 21
                if b & 0x80:
                    last_byte = _read_byte(input)
                    if last_byte & 0x80:
                        raise ValueError(
                            "CYSP animation-count varint exceeds the five-byte limit."
                        )
                    if last_byte & 0x70:
                        raise ValueError(
                            "CYSP animation-count varint exceeds the 32-bit range."
                        )
                    value |= (last_byte & 0x0F) << 28
    if not optimizePositive:
        value = (value >> 1) ^ -(value & 1)
    return int32(value)

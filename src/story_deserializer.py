from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
from enum import Enum
from struct import unpack
from threading import Lock
from typing import Any

from .asset_inventory import UnityTextField
from .translation_export import contains_japanese_text


_COMMAND_ID_LOCK = Lock()


class CommandId(Enum):
    NONE = -1
    TITLE = 0
    OUTLINE = 1
    VISIBLE = 2
    FACE = 3
    FOCUS = 4
    BACKGROUND = 5
    PRINT = 6
    TAG = 7
    GOTO = 8
    BGM = 9
    TOUCH = 10
    CHOICE = 11
    VO = 12
    WAIT = 13
    IN_L = 14
    IN_R = 15
    OUT_L = 16
    OUT_R = 17
    FADEIN = 18
    FADEOUT = 19
    IN_FLOAT = 20
    OUT_FLOAT = 21
    JUMP = 22
    SHAKE = 23
    POP = 24
    NOD = 25
    SE = 26
    BLACK_OUT = 27
    BLACK_IN = 28
    WHITE_OUT = 29
    WHITE_IN = 30
    TRANSITION = 31
    SITUATION = 32
    COLOR_FADEIN = 33
    FLASH = 34
    SHAKE_TEXT = 35
    TEXT_SIZE = 36
    SHAKE_SCREEN = 37
    DOUBLE = 38
    SCALE = 39
    TITLE_TELOP = 40
    WINDOW_VISIBLE = 41
    LOG = 42
    NOVOICE = 43
    CHANGE = 44
    FADEOUT_ALL = 45
    MOVIE = 46
    MOVIE_STAY = 47
    BATTLE = 48
    STILL = 49
    BUSTUP = 50
    ENV = 51
    TUTORIAL_REWARD = 52
    NAME_EDIT = 53
    EFFECT = 54
    EFFECT_DELETE = 55
    EYE_OPEN = 56
    MOUTH_OPEN = 57
    AUTO_END = 58
    EMOTION = 59
    EMOTION_END = 60
    ENV_STOP = 61
    BGM_PAUSE = 62
    BGM_RESUME = 63
    BGM_VOLUME_CHANGE = 64
    ENV_RESUME = 65
    ENV_VOLUME = 66
    SE_PAUSE = 67
    CHARA_FULL = 68
    SWAY = 69
    BACKGROUND_COLOR = 70
    PAN = 71
    STILL_UNIT = 72
    SLIDE_CHARA = 73
    SHAKE_SCREEN_ONCE = 74
    TRANSITION_RESUME = 75
    SHAKE_LOOP = 76
    SHAKE_DELETE = 77
    UNFACE = 78
    WAIT_TOKEN = 79
    EFFECT_ENV = 80
    BRIGHT_CHANGE = 81
    CHARA_SHADOW = 82
    UI_VISIBLE = 83
    FADEIN_ALL = 84
    CHANGE_WINDOW = 85
    BG_PAN = 86
    STILL_MOVE = 87
    STILL_NORMALIZE = 88
    VOICE_EFFECT = 89
    TRIAL_END = 90
    SE_EFFECT = 91
    CHARACTER_UP_DOWN = 92
    BG_CAMERA_ZOOM = 93
    BACKGROUND_SPLIT = 94
    CAMERA_ZOOM = 95
    SPLIT_SLIDE = 96
    BGM_TRANSITION = 97
    SHAKE_ANIME = 98
    INSERT_STORY = 99
    PLACE = 100
    IGNORE_BGM = 101
    MULTI_LIPSYNC = 102
    JINGLE = 103
    TOUCH_TO_START = 104
    EVENT_ADV_MOVE_HORIZONTAL = 105
    BG_PAN_X = 106
    BACKGROUND_BLUR = 107
    SEASONAL_REWARD = 108
    MINI_GAME = 109
    MAX = 110
    UNKNOWN = -2  # sentinel; real unknown 16-bit IDs are preserved below

    @classmethod
    def _missing_(cls, value):
        # Story command IDs are unsigned 16-bit integers. Preserve newer IDs as
        # stable enum members instead of collapsing every one into UNKNOWN.
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 0xFFFF:
            return None
        with _COMMAND_ID_LOCK:
            existing = cls._value2member_map_.get(value)
            if existing is not None:
                return existing
            member = object.__new__(cls)
            member._name_ = f"UNKNOWN_{value}"
            member._value_ = value
            cls._value2member_map_[value] = member
            return member


def deserialize_command(data) -> tuple[CommandId, list[str]]:
    index = data[0]
    args = data[1:] if len(data) > 1 else []
    array: list[str] = []
    for arg in args:
        array2 = bytearray(255 - byte if byte > 127 else byte for byte in arg)
        try:
            str_ = base64.b64decode(array2)
            array.append(str_.decode("utf-8", errors="replace"))
        except Exception:
            array.append(bytes(array2).decode("utf-8", errors="replace"))

    try:
        cmd_id = CommandId(index)
    except ValueError:
        cmd_id = CommandId.UNKNOWN
    return (cmd_id, array)


def deserialize_story_raw(bytes_: bytes) -> list[tuple[CommandId, list[str]]]:
    commands: list[tuple[CommandId, list[str]]] = []
    fs = 0
    raw_commands: list[list[bytes | int]] = []
    total_len = len(bytes_)
    i = 2
    while i < total_len and fs + 2 <= total_len:
        args: list[bytes | int] = []
        index = int(unpack(">H", bytes_[fs : fs + 2])[0])
        fs += 2
        args.append(index)
        num = i
        terminator_seen = False
        while fs + 4 <= total_len:
            length = int(unpack(">l", bytes_[fs : fs + 4])[0])
            fs += 4
            if length <= 0:
                terminator_seen = True
                break
            if fs + length > total_len:
                raise ValueError(
                    f"Truncated Story command {index} argument at byte offset {fs}: "
                    f"declared {length} byte(s), only {total_len - fs} remain."
                )
            array = bytes_[fs : fs + length]
            fs += length
            args.append(array)
            num += 4 + length
        i = num + 4
        # Preserve legacy argument-bearing records even if their trailing
        # marker is absent, but require a terminator for argument-free records.
        if len(args) > 1 or terminator_seen:
            raw_commands.append(args)
        i += 2
    for raw_command in raw_commands:
        commands.append(deserialize_command(raw_command))
    return commands


def deserialize_story(bytes_: bytes) -> dict:
    commands = deserialize_story_raw(bytes_)
    story: dict[int, dict] = {}
    # Keep PRINT fragments separate while parsing and join them once per block.
    # Repeated immutable-string concatenation made highly fragmented text O(n²).
    print_text_parts: dict[int, list[str]] = {}
    num = 0
    story[num] = {}
    block: dict[str, str | tuple | dict | list] = story[num]
    for command_id, args in commands:
        match command_id:
            case CommandId.PRINT:
                if len(args) >= 2:
                    cmd = block.setdefault(command_id.name.lower(), {})
                    if isinstance(cmd, dict):
                        cmd.setdefault("name", args[0])
                        print_text_parts.setdefault(num, []).append(clean_text(args[1]))
            case CommandId.CHOICE:
                if len(args) >= 2:
                    choices = block.setdefault(command_id.name.lower(), [])
                    if isinstance(choices, list):
                        choices.append(
                            {
                                "text": args[0],
                                "tag": args[1],
                            }
                        )
            case CommandId.BUSTUP:
                num += 1
                block = story.setdefault(num, {})
            case CommandId.TAG:
                if args:
                    story.setdefault(num + 1, {})
                    story[num + 1][command_id.name.lower()] = args[0]
            case (
                CommandId.TITLE
                | CommandId.SITUATION
                | CommandId.OUTLINE
                | CommandId.VO
                | CommandId.GOTO
            ):
                if args:
                    val: str | list[str] = args[0] if len(args) == 1 else args
                    block[command_id.name.lower()] = val
    for block_index, parts in print_text_parts.items():
        print_command = story.get(block_index, {}).get("print")
        if isinstance(print_command, dict):
            print_command["text"] = "".join(parts)
    return story


def clean_text(text: str) -> str:
    replace_pairs = (
        ("\\n", "\n"),
        ("{0}", "{player_name}"),
        ('\\"', '"'),
    )
    for pair in replace_pairs:
        text = text.replace(*pair)
    return text


MAX_STORY_STRUCTURAL_WARNINGS = 50
MAX_STORY_COMMAND_ID_KEYS = 256


@dataclass(frozen=True)
class StoryCommandRecord:
    """Lossless decoded representation of one binary Story command record."""

    command_index: int
    command_id: int
    command_name: str
    is_unknown: bool
    arguments: tuple[str, ...]
    japanese_arg_indices: tuple[int, ...] = ()
    decode_warnings: tuple[str, ...] = ()
    raw_argument_bytes_hex: tuple[tuple[int, str], ...] = ()


@dataclass(frozen=True)
class StoryTextExtractionResult:
    """Bounded, lossless streaming Story extraction result with provenance."""

    commands: tuple[StoryCommandRecord, ...]
    total_commands: int
    japanese_command_count: int
    text_fields: tuple[UnityTextField, ...]
    unknown_command_counts: dict[str, int] = field(default_factory=dict)
    command_id_counts: dict[str, int] = field(default_factory=dict)
    command_id_counts_truncated: bool = False
    decode_warning_count: int = 0
    structural_warnings: tuple[str, ...] = ()
    oversized_text_count: int = 0
    total_commands_exact: bool = True
    truncated: bool = False
    truncation_reasons: tuple[str, ...] = ()


def _decode_story_argument_strict(
    raw_arg: bytes,
) -> tuple[str, tuple[str, ...], bool]:
    """Decode one Story argument with strict Base64 and UTF-8 diagnostics.

    Returns ``(decoded_text, warnings, had_anomaly)``. When ``had_anomaly`` is
    True, callers should preserve ``raw_arg.hex()`` so original bytes remain
    losslessly recoverable.
    """
    unmasked = bytes(255 - byte if byte > 127 else byte for byte in raw_arg)
    warnings: list[str] = []
    had_anomaly = False

    try:
        decoded_bytes = base64.b64decode(unmasked, validate=True)
        if base64.b64encode(decoded_bytes) != unmasked:
            warnings.append("base64_non_canonical")
            had_anomaly = True
    except (binascii.Error, ValueError):
        warnings.append("base64_fallback_raw_utf8")
        had_anomaly = True
        decoded_bytes = unmasked

    try:
        text = decoded_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        warnings.append("utf8_decode_error")
        had_anomaly = True
        text = decoded_bytes.decode("utf-8", errors="replace")

    return text, tuple(warnings), had_anomaly


def deserialize_command_detailed(
    data: list[bytes | int] | tuple[bytes | int, ...],
) -> tuple[CommandId, list[str], tuple[str, ...], tuple[tuple[int, str], ...]]:
    """Decode one raw Story command with explicit Base64/UTF-8 warnings."""
    index = int(data[0])
    raw_args = data[1:] if len(data) > 1 else []
    decoded_args: list[str] = []
    warnings: list[str] = []
    raw_anomalies: list[tuple[int, str]] = []

    for arg_idx, raw_arg in enumerate(raw_args):
        arg_bytes = bytes(raw_arg) if not isinstance(raw_arg, bytes) else raw_arg
        text, arg_warnings, had_anomaly = _decode_story_argument_strict(arg_bytes)
        decoded_args.append(text)
        if arg_warnings:
            for item in arg_warnings:
                warnings.append(f"arg[{arg_idx}]:{item}")
        if had_anomaly:
            raw_anomalies.append((arg_idx, arg_bytes.hex()))

    try:
        cmd_id = CommandId(index)
    except ValueError:
        cmd_id = CommandId.UNKNOWN
    return cmd_id, decoded_args, tuple(warnings), tuple(raw_anomalies)


def extract_story_command_texts(
    bytes_: bytes | bytearray | memoryview,
    *,
    include_non_japanese: bool = False,
    max_commands: int | None = None,
    max_fields: int | None = None,
    max_text_length: int | None = None,
    collect_commands: bool = True,
    max_arguments_per_command: int | None = 1_024,
    max_total_arguments: int | None = 2_000_000,
) -> StoryTextExtractionResult:
    """Stream-parse binary Story payloads losslessly under explicit bounds.

    Enforces ``max_commands``, ``max_fields``, and ``max_text_length`` during
    byte parsing without materializing an unbounded command list first. Never
    calls ``clean_text()``, preserves all 16-bit opcodes (including unknown
    opcodes), records structural/decode anomalies explicitly, and preserves
    ``story[{idx}].arguments[{arg_idx}]`` field paths.
    """
    view = memoryview(bytes_)
    total_len = len(view)

    cmd_limit = None if max_commands is None else max(0, int(max_commands))
    field_limit = None if max_fields is None else max(0, int(max_fields))
    text_limit = None if max_text_length is None else max(1, int(max_text_length))
    max_raw_arg_bytes = (
        None if text_limit is None else ((4 * text_limit + 2) // 3) * 4
    )

    commands: list[StoryCommandRecord] = []
    text_fields: list[UnityTextField] = []
    unknown_counts: dict[str, int] = {}
    command_id_counts: dict[str, int] = {}
    command_id_counts_truncated = False
    structural_warnings: list[str] = []
    truncation_reasons: set[str] = set()

    total_arguments = 0
    total_commands = 0
    total_commands_exact = True
    japanese_command_count = 0
    decode_warning_count = 0
    oversized_text_count = 0

    def _add_structural_warning(message: str) -> None:
        nonlocal decode_warning_count
        decode_warning_count += 1
        if len(structural_warnings) < MAX_STORY_STRUCTURAL_WARNINGS:
            structural_warnings.append(message)

    fs = 0
    stop_stream = False
    while fs < total_len and not stop_stream:
        if total_len - fs < 2:
            _add_structural_warning(
                f"trailing_bytes_eof: {total_len - fs} trailing byte(s) at offset {fs}"
            )
            break

        if cmd_limit is not None and total_commands >= cmd_limit:
            truncation_reasons.add("max_commands")
            total_commands_exact = False
            break

        cmd_offset = fs
        raw_index = int(unpack(">H", view[fs : fs + 2])[0])
        fs += 2

        decoded_args: list[str] = []
        record_warnings: list[str] = []
        raw_anomalies: list[tuple[int, str]] = []
        terminator_seen = False
        malformed_record = False
        arg_idx = 0
        jp_arg_indices: list[int] = []
        has_japanese = False
        emitted_in_cmd = 0

        while fs + 4 <= total_len:
            length_offset = fs
            length = int(unpack(">i", view[fs : fs + 4])[0])
            fs += 4
            if length == 0:
                terminator_seen = True
                break
            if length < 0:
                msg = (
                    f"negative_arg_length: command[{total_commands}] "
                    f"(id={raw_index}) at offset {length_offset}: length={length}"
                )
                record_warnings.append(msg)
                _add_structural_warning(msg)
                malformed_record = True
                break
            if (
                max_arguments_per_command is not None and arg_idx >= max_arguments_per_command
            ) or (max_total_arguments is not None and total_arguments >= max_total_arguments):
                truncation_reasons.add("max_arguments")
                total_commands_exact = False
                stop_stream = True
                break
            total_arguments += 1
            if fs + length > total_len:
                msg = (
                    f"eof_mid_record: command[{total_commands}] (id={raw_index}) "
                    f"at offset {fs}: declared {length} byte(s), "
                    f"only {total_len - fs} remain"
                )
                record_warnings.append(msg)
                _add_structural_warning(msg)
                if collect_commands and (max_raw_arg_bytes is None or total_len - fs <= max_raw_arg_bytes):
                    raw_anomalies.append((arg_idx, view[fs:total_len].hex()))
                fs = total_len
                malformed_record = True
                break

            if max_raw_arg_bytes is not None and length > max_raw_arg_bytes:
                fs += length
                if collect_commands:
                    decoded_args.append("")
                oversized_text_count += 1
                truncation_reasons.add("max_text_length")
                arg_idx += 1
                continue

            arg_bytes = bytes(view[fs : fs + length])
            fs += length
            text, arg_warnings, had_anomaly = _decode_story_argument_strict(arg_bytes)
            decode_warning_count += len(arg_warnings)
            if collect_commands:
                decoded_args.append(text)
                record_warnings.extend(f"arg[{arg_idx}]:{code}" for code in arg_warnings)
                if had_anomaly:
                    raw_anomalies.append((arg_idx, arg_bytes.hex()))
            current_arg_idx = arg_idx
            arg_idx += 1
            is_jp = contains_japanese_text(text)
            if is_jp:
                has_japanese = True
                if collect_commands:
                    jp_arg_indices.append(current_arg_idx)
            if stop_stream or not (is_jp or (include_non_japanese and text)):
                continue
            if text_limit is not None and len(text) > text_limit:
                oversized_text_count += 1
                truncation_reasons.add("max_text_length")
                continue
            if field_limit is not None and len(text_fields) >= field_limit:
                truncation_reasons.add("max_fields")
                total_commands_exact = False
                stop_stream = True
                if collect_commands:
                    # Finish this bounded record for lossless command consumers.
                    continue
                break
            text_fields.append(
                UnityTextField(
                    field_path=f"story[{total_commands}].arguments[{current_arg_idx}]",
                    source_text=text,
                )
            )
            emitted_in_cmd += 1

        if stop_stream and not emitted_in_cmd and ("max_fields" in truncation_reasons or not arg_idx):
            break
        if not stop_stream and not terminator_seen and not malformed_record:
            remaining = total_len - fs
            if 0 < remaining < 4:
                msg = (
                    f"trailing_bytes_eof: command[{total_commands}] (id={raw_index}) "
                    f"had {remaining} trailing byte(s) at offset {fs}"
                )
                record_warnings.append(msg)
                _add_structural_warning(msg)
                fs = total_len
            else:
                msg = (
                    f"missing_terminator: command[{total_commands}] (id={raw_index}) "
                    f"at offset {cmd_offset} reached EOF without 0-length terminator"
                )
                record_warnings.append(msg)
                _add_structural_warning(msg)

        if not arg_idx and not terminator_seen and not malformed_record:
            # Bare 2-byte trailing opcode with no arguments and no terminator.
            break

        try:
            cmd_id_enum = CommandId(raw_index)
        except ValueError:
            cmd_id_enum = CommandId.UNKNOWN
        cmd_name = cmd_id_enum.name
        is_unknown = cmd_id_enum == CommandId.UNKNOWN or cmd_name.startswith("UNKNOWN_")

        command_key = f"{cmd_id_enum.value}:{cmd_name}"
        if command_key in command_id_counts:
            command_id_counts[command_key] += 1
        elif len(command_id_counts) < MAX_STORY_COMMAND_ID_KEYS:
            command_id_counts[command_key] = 1
        else:
            command_id_counts_truncated = True

        if is_unknown:
            if cmd_name in unknown_counts:
                unknown_counts[cmd_name] += 1
            elif len(unknown_counts) < MAX_STORY_COMMAND_ID_KEYS:
                unknown_counts[cmd_name] = 1
            else:
                command_id_counts_truncated = True

        if has_japanese:
            japanese_command_count += 1

        if collect_commands:
            commands.append(
                StoryCommandRecord(
                    command_index=total_commands,
                    command_id=raw_index,
                    command_name=cmd_name,
                    is_unknown=is_unknown,
                    arguments=tuple(decoded_args),
                    japanese_arg_indices=tuple(jp_arg_indices),
                    decode_warnings=tuple(record_warnings),
                    raw_argument_bytes_hex=tuple(raw_anomalies),
                )
            )

        total_commands += 1
        if malformed_record:
            # Structural framing is compromised; stop to avoid desynced garbage.
            if fs < total_len:
                total_commands_exact = False
            break

    return StoryTextExtractionResult(
        commands=tuple(commands),
        total_commands=total_commands,
        japanese_command_count=japanese_command_count,
        text_fields=tuple(text_fields),
        unknown_command_counts=dict(sorted(unknown_counts.items())),
        command_id_counts=dict(sorted(command_id_counts.items())),
        command_id_counts_truncated=command_id_counts_truncated,
        decode_warning_count=decode_warning_count,
        structural_warnings=tuple(structural_warnings),
        oversized_text_count=oversized_text_count,
        total_commands_exact=total_commands_exact,
        truncated=bool(truncation_reasons),
        truncation_reasons=tuple(sorted(truncation_reasons)),
    )


def serialize_story_commands_lossless(
    bytes_: bytes | bytearray | memoryview,
    *,
    include_non_japanese: bool = False,
    max_commands: int | None = None,
    max_fields: int | None = None,
    max_text_length: int | None = None,
) -> dict[str, Any]:
    """Serialize a Story binary payload into a lossless schema v1 dictionary."""
    result = extract_story_command_texts(
        bytes_,
        include_non_japanese=include_non_japanese,
        max_commands=max_commands,
        max_fields=max_fields,
        max_text_length=max_text_length,
        collect_commands=True,
    )
    return {
        "schema_version": 1,
        "format": "story_commands_raw_v1",
        "total_commands": result.total_commands,
        "total_commands_exact": result.total_commands_exact,
        "japanese_command_count": result.japanese_command_count,
        "unknown_command_counts": result.unknown_command_counts,
        "decode_warning_count": result.decode_warning_count,
        "structural_warnings": list(result.structural_warnings),
        "oversized_text_count": result.oversized_text_count,
        "truncated": result.truncated,
        "truncation_reasons": list(result.truncation_reasons),
        "commands": [
            {
                "command_index": rec.command_index,
                "command_id": rec.command_id,
                "command_name": rec.command_name,
                "is_unknown": rec.is_unknown,
                "arguments": list(rec.arguments),
                "japanese_arg_indices": list(rec.japanese_arg_indices),
                "decode_warnings": list(rec.decode_warnings),
                **(
                    {
                        "raw_argument_bytes_hex": {
                            str(idx): hex_val
                            for idx, hex_val in rec.raw_argument_bytes_hex
                        }
                    }
                    if rec.raw_argument_bytes_hex
                    else {}
                ),
            }
            for rec in result.commands
        ],
    }

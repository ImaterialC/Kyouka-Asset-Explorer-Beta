import base64
from enum import Enum
from struct import unpack
from threading import Lock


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

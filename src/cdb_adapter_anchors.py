"""Independent Master DB adapter declarations built from the shared base."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from .cdb_anchor_specs import (
    AnchorDigestPair,
    CompositeAnchorDigestPair,
    StrKeyAnchorDigestPair,
    TableAnchorSpec,
    _validate_unique_anchor_specs,
)
from .cdb_base_anchors import _PHASE_C2_C3_ANCHOR_SPECS
from .cdb_export_anchors import OPTION_A_ANCHOR_SPECS
from .cdb_skill_anchors import (
    SKILL_ACTION_ANCHORS,
    SKILL_DATA_ANCHORS,
    UNIT_SKILL_DATA_ANCHORS,
)
from .cdb_wave1_data import WAVE1_ROWS
from .cdb_wave2_data import WAVE2_ROWS, WAVE2_STR_PK_ROWS, WAVE2_VALUE_ROWS


def _pairs(items: Sequence[tuple[int, str]]) -> tuple[AnchorDigestPair, ...]:
    return tuple(AnchorDigestPair(int(k), h) for k, h in items)


def _exact_text_specs(rows: Sequence) -> tuple[TableAnchorSpec, ...]:
    specs = []
    for name, (total, integers, texts), pk, fields in rows:
        primary = next(iter(fields))
        singles = {}
        composites = {}
        for field, anchors in fields.items():
            if len(pk) == 1:
                singles[pk[0], field] = tuple(AnchorDigestPair(*a) for a in anchors)
            else:
                composites[pk, field] = tuple(
                    CompositeAnchorDigestPair(a[:-1], a[-1]) for a in anchors
                )
        specs.append(TableAnchorSpec(
            logical_name=name,
            category="adapter",
            min_cols=total,
            min_int_cols=integers,
            min_text_cols=texts,
            exact_shape=True,
            pk_columns=pk,
            pk_arity=len(pk),
            key_column=pk[0],
            primary_anchor_key=pk[0],
            primary_anchor_text=primary,
            min_anchor_hits=len(fields[primary]),
            column_anchors=singles,
            composite_column_anchors=composites,
            export_fields=(),
            optional=True,
            require_twins=True,
            isolate_optional=True,
        ))
    return tuple(specs)


def _wave1_specs() -> tuple[TableAnchorSpec, ...]:
    return _exact_text_specs(WAVE1_ROWS)


def _wave2_specs() -> tuple[TableAnchorSpec, ...]:
    specs = list(_exact_text_specs(WAVE2_ROWS))
    for name, (total, integers, texts), pk, value_fields, text_fields in WAVE2_VALUE_ROWS:
        primary = next(iter(value_fields))
        specs.append(TableAnchorSpec(
            logical_name=name,
            category="adapter",
            min_cols=total,
            min_int_cols=integers,
            min_text_cols=texts,
            exact_shape=True,
            pk_columns=pk,
            pk_arity=len(pk),
            key_column=pk[0],
            primary_anchor_key=pk[0],
            primary_anchor_text=primary,
            min_anchor_hits=len(value_fields[primary]),
            column_anchors={
                (pk[0], field): tuple(AnchorDigestPair(*a) for a in anchors)
                for field, anchors in text_fields.items()
            },
            value_column_anchors={
                (pk[0], field): tuple(AnchorDigestPair(*a) for a in anchors)
                for field, anchors in value_fields.items()
            },
            export_fields=(),
            optional=True,
            require_twins=True,
            isolate_optional=True,
        ))
    for name, (total, integers, texts), pk, str_fields in WAVE2_STR_PK_ROWS:
        primary = next(iter(str_fields))
        specs.append(TableAnchorSpec(
            logical_name=name,
            category="adapter",
            min_cols=total,
            min_int_cols=integers,
            min_text_cols=texts,
            exact_shape=True,
            pk_columns=pk,
            pk_arity=len(pk),
            key_column=pk[0],
            primary_anchor_key=pk[0],
            primary_anchor_text=primary,
            min_anchor_hits=len(str_fields[primary]),
            column_anchors={},
            str_column_anchors={
                (pk[0], field): tuple(StrKeyAnchorDigestPair(*a) for a in anchors)
                for field, anchors in str_fields.items()
            },
            export_fields=(),
            optional=True,
            require_twins=True,
            isolate_optional=True,
        ))
    return tuple(specs)


# Adapter-only policy. New baseline tables stay strict unless explicitly reviewed.
# Keep the updater, metadata, unit profile and skill dependencies mandatory.
_OPTIONAL_CONTENT_TABLES = frozenset({
    "enemy_comment_override", "item_data", "equipment_data", "unique_equipment_data",
    "room_item", "room_item_detail", "emblem_data", "tips", "quest_data",
    "quest_area_data", "daily_mission_data",
})
_SECONDARY_VALUES = {
    "story_detail": ("story_group_id", "love_level", "requirement_id", "pre_story_id"),
    "event_story_detail": ("story_group_id",),
    "seven_story_data": ("event_id",),
    "dear_story_detail": ("story_group_id",),
    "tower_story_detail": ("story_group_id", "requirement_id"),
    "caravan_navi_comment": ("character_id", "voice_id"),
    "event_navi_comment": ("character_id", "event_id", "voice_id"),
    "seven_navi_comment": ("character_id", "event_id", "voice_id"),
}


def _baseline_policy(spec: TableAnchorSpec) -> TableAnchorSpec:
    if spec.logical_name in _OPTIONAL_CONTENT_TABLES:
        return replace(spec, optional=True, require_twins=True)
    if spec.logical_name in _SECONDARY_VALUES:
        return replace(
            spec,
            optional_value_columns=_SECONDARY_VALUES[spec.logical_name],
            reject_ambiguous_values=True,
            require_twins=True,
        )
    return spec


def _build_master_adapter_anchor_specs() -> tuple[TableAnchorSpec, ...]:
    """Return extended zero-JP anchor specs required by Master DB consumers.

    Builds upon the 21-table ``_PHASE_C2_C3_ANCHOR_SPECS`` registry, adding
    integer/real column anchors (``prefab_id``, ``motion_type``, ``action_1``,
    PK columns of ``room_unit_comments``, etc.) plus the remaining
    required/optional ``METADATA_GROUPS`` tables (34 tables), then reuses the
    17 version-gated optional ``OPTION_A_ANCHOR_SPECS`` tables (talent_knight,
    abyss_deep, caravan) verbatim for 51 tables. ``caravan_navi_comment`` keeps
    the adapter's own required spec with ``character_id``/``voice_id`` anchors.
    Wave 1 appends exact-shape optional projections after this stable prefix.
    """
    extra_value_anchors: dict[str, dict[tuple[str, str], tuple[AnchorDigestPair, ...]]] = {
        "unit_data": {
            ("unit_id", "kana"): _pairs([
                (100101, "dd907d4bd03716cff8c3bd166fe20eb56dd6b955e833fbda53f984d10d25d031"),
                (100201, "eff27386a5dfaf0260164a49e9649b6b2d60a0838853da36ecb1895157c2d1d4"),
                (100301, "751f413e39d904b8887a1512b74c1c723be71cb2fa5513d457e682e5dae9615a"),
            ]),
            ("unit_id", "comment"): _pairs([
                (100101, "f5b95f39877278452e60c252892c4c8f9a11c47d8aa7d6cb8cad154577a271bb"),
                (100201, "113e45bab5350cf2d2b5d386949c7e1653307008c691fc958acf6d7fe27631c8"),
                (100301, "a15f1fe99cf21de307a538e0d43bb1a558595b757cf072d183c6f0388cbfca8d"),
            ]),
            ("unit_id", "prefab_id"): _pairs([
                (905012, "861f4004ed7a29e609e0ba6e1cdbc975a288352da0c31ab477773d5db0181f44"),
                (100101, "481e7119501d64ab238adc300d2e875448427a3c43ddc40ea8fb5f8a29214e2f"),
                (100201, "918ec36981ac5dcaeba61aa396e5c15c7d97550edfdc3fae12ba3318978d82ab"),
            ]),
            ("unit_id", "prefab_id_battle"): _pairs([
                (115801, "72f23c8f933e619fdd60683dae22552fbbdfa16e3951d3a967c3873faccb1332"),
                (100101, "f7d8dd4c16f63e5ad6b06836c49b706d94c8b2129194c345ed4456d507049d57"),
                (100201, "7dd61ae714ddffdb85ef6376bfc43c7016f4dadb3ceedd44f0cad34731580f9c"),
            ]),
            ("unit_id", "motion_type"): _pairs([
                (100801, "d9e51e077e0824f53e981ea8a4035bcbec86155ef55df83db80b26922b80fc6d"),
                (100101, "ab8d3f25e5cd9549747e5bf5db2c71b73805e70746498499af0bd035cc541207"),
                (100201, "957b85d6024c06897d6e1632590c74c3c806e7285d64476af16dea1599a49c69"),
            ]),
            ("unit_id", "rarity"): _pairs([
                (100201, "db95c651c2c5fc2e52af3e8941970d86dce40aa936a8caa2e519bf44147ca9ad"),
                (100101, "ab8d3f25e5cd9549747e5bf5db2c71b73805e70746498499af0bd035cc541207"),
                (100301, "2d7d5b5bba8e6a4c742e71f1d49a610274d34eaf080fbf31f54b141ee4c91706"),
            ]),
            ("unit_id", "guild_id"): _pairs([
                (100101, "cca935b203361db3e27e7f53ea0b7e0210de048eb451227aeb222d5c90c85408"),
                (100201, "957b85d6024c06897d6e1632590c74c3c806e7285d64476af16dea1599a49c69"),
                (100301, "1be877dc4f3cec00d9a935276877664cedf9e19abe06d3aab01dd0212ab47a0c"),
            ]),
            ("unit_id", "atk_type"): _pairs([
                (100201, "ee30c0e6d9a90723d04550181c89006c415f40b9137bb9ba1b87adf8364b077b"),
                (100101, "ab8d3f25e5cd9549747e5bf5db2c71b73805e70746498499af0bd035cc541207"),
                (100301, "2d7d5b5bba8e6a4c742e71f1d49a610274d34eaf080fbf31f54b141ee4c91706"),
            ]),
            ("unit_id", "search_area_width"): _pairs([
                (100101, "9a28c8970866291196f10d60288542145685fc46a98d9e7cf34a58dbb0bf7cb5"),
                (100201, "da33a7d713926e32a723680c9db44ebc552c4960b11e9c767ac03854e02ef182"),
                (100301, "488c33b833823f41bb2bac2930fa5a5b0dce1461c692e460f41df5ea91b662a3"),
            ]),
            ("unit_id", "move_speed"): _pairs([
                (100101, "29d26a5620ef40d6d9c7d7c336d16502517673cac6639510f0c0329206f37a69"),
                (100201, "d9bde912e469e46c698286df7efc69c2c46736b7a3aa4599d03327a155b0a8a1"),
                (100301, "6def3db40b77ab6e603887d8a89bc4d294989011a06f7cc62595e494f9e00069"),
            ]),
        },
        "unit_enemy_data": {
            ("unit_id", "prefab_id"): _pairs([
                (200101, "d81d819db5ec30de5d25307525ba66ac85f1e9a4bfc2632c32f9493b2b1756e8"),
                (200100, "7b0e1166e31cc9bf0d343853b02d90ad67d9ec3343bc5405f9ce3691bf2253b6"),
                (200200, "7e201f4f4d50e715fdecf92433b574d531e4bde14876966423ba08ce7eba0ade"),
            ]),
            ("unit_id", "motion_type"): _pairs([
                (600802, "acfc4fb714968eeea2937ef998485440445515c4274ba3e6c6f74e31048c8268"),
                (600101, "ed4da7bd4e940709eed127ebf4203333d8066f46e4608534e07b121830f3a9f2"),
                (600201, "62ff4295df1973bcf2cc8e85e95a77ea80e6f45d8233b6e4203d6b5e1440de24"),
            ]),
            ("unit_id", "atk_type"): _pairs([
                (200100, "be12be48ab9dcad372ab5491ae60567b778ebeb05258348ee13c2982eee9d502"),
                (200101, "e884f3a1af6d564e3c35178dd2ac4a97476061c7dc2645173a240a023412d1d2"),
                (200200, "2cbb4139a5b8810664184d5b0c9002c876868f06d65c82ce6c9f9c86487af089"),
            ]),
            ("unit_id", "search_area_width"): _pairs([
                (200100, "3519c0c14d58320379bfdbe4b88ea3d296ab492230eff0a0ec0942217142836e"),
                (200101, "8c769d44f16fdf531adeaa9aceb9d664c54bc6410cc130629dccffdbd07f86f4"),
                (200200, "dd64291896707aa74b02a5eee356f07ab1754d7f5b3c1812c1239da5aed51921"),
            ]),
            ("unit_id", "move_speed"): _pairs([
                (200100, "8142bdc32b74d31bd18c5fad254bb2d4231ddcc4465843ae81f5520fb3c610db"),
                (200101, "a9c91cc2bd3ef9ceda2179dcde1fb13bebf5aa6531e7774cf195b78d6eb20aa7"),
                (200200, "f9dc8560694f8601c36e62110af0ee7734c8f1dd86029845c89e1c18a6f203fd"),
            ]),
        },
        "unit_comments": {
            ("id", "target_unit_id"): _pairs([
                (1807001, "8685c5230fa2b12263bca190c93f2e78cb4b8dc44f8716304c2166e548b61a29"),
                (1807002, "b32e3974b3b4914c22971d73e4a435de33d4a617a7b62911ab4eaaad6a02f767"),
                (1807003, "74fd5b8a17e3b4376f2d7c899de29a2c753b2f281573d67e649870ad104b59fa"),
            ]),
            ("id", "voice_id"): _pairs([
                (1001003, "014ba9f3b5de2935deb1a839bcb7804cdc20ed3af3a176aad3ca33bba9968f06"),
                (1001001, "721fea82270cd6bba838adeba794310d534bb450ade63d9a6a8a014f8ef8696b"),
                (1001002, "9b4d49a1bbeb65f9de88164bd440f56b4bce61ec013a50d5a46a14c849712027"),
            ]),
            ("id", "use_type"): _pairs([
                (1001004, "b7811830b79d00f97b566c747c81a0c11c1f558647e7465f80d00a6bd8e4bbf5"),
                (1001001, "721fea82270cd6bba838adeba794310d534bb450ade63d9a6a8a014f8ef8696b"),
                (1001002, "d87a17c42c05a9f847dfcd5a16bd4e9fea2e792ea2f62827e3eb8c5f693409f9"),
            ]),
        },
        "room_unit_comments": {
            ("id", "voice_id"): _pairs([
                (6, "68ad0cf4d43d7cac0996020fc02b59e8315b8a1b2a13f789fac2f8e7e003c1cc"),
                (1, "3f22d6d875f4e1635c6b9f02ac6ef85c76fa33ca7a7593ea6bed1ef2c9997414"),
                (2, "48e0d1fa9385dc6a9d4bdd8f871c84ee3836c335a763932147ef153cf0c171ab"),
            ]),
            ("id", "time"): _pairs([
                (16, "49cc6a4a4643be47c86b5c43059fbea570674d6eda5f37079e16c43aae83fd6c"),
                (1, "c992a9ba7861b96e418a7db8aaafefd1504fc782b50169879f066cb14622a2c5"),
                (14, "cef08ea8c319b0be707fccdba5a579076f7a1d905afad515b00e40f54f5d0e02"),
            ]),
            ("id", "trigger"): _pairs([
                (8, "a9e264cb4c953f958e10a18334af28d3229562f48c1ec33c0a5f94df26dcb5d9"),
                (1, "3f22d6d875f4e1635c6b9f02ac6ef85c76fa33ca7a7593ea6bed1ef2c9997414"),
                (2, "ab8acbe9b03fadaf050f68d7ca94737fff7eed9c76bc50c5d53f9ee0ff779beb"),
            ]),
            ("id", "face_id"): _pairs([
                (12, "d7867d609163776fa7b9d221703e832c46d97d2d0c2e2b9c9dd59a2322300fde"),
                (1, "3f22d6d875f4e1635c6b9f02ac6ef85c76fa33ca7a7593ea6bed1ef2c9997414"),
                (2, "ab8acbe9b03fadaf050f68d7ca94737fff7eed9c76bc50c5d53f9ee0ff779beb"),
            ]),
        },
        "skill_data": {
            ("skill_id", "action_1"): _pairs([
                (1001001, "94ca6f16fb2c4ef6134b11ae23c533673f4f53810ff4e13372eac34dc0185642"),
                (1001002, "e3e891ed6c4c6cb7b7ff5097f9048fb7abb7fb2dcefae743b3ee04b2fa87a524"),
                (1001003, "1afef988fa2ee3fbda83185a0d93c09ba6a4475514804bed63497f1ec5310be2"),
            ]),
            ("skill_id", "action_2"): _pairs([
                (1001003, "2b0fca4bb44b81b3309c9cd43028e2501835cf865a622b16a36c4da48940ce06"),
                (1001001, "c10d67f2dfc49aea98856d3671e389ceece06f2aeed33c7ebc928dc732003744"),
                (1001011, "2c6f4fd03f8d0000735b3cb1e31c0683a3f3ebe7a8387df1426249992dc59a97"),
            ]),
            ("skill_id", "action_3"): _pairs([
                (1001001, "5eada89d318a7690e0a193bb4100e07ce1cb134d385b0ccab5144ebf710a1dda"),
                (1001003, "5ddc871cd190a01eed2f18bf94a6e914035a9a3897a02f93c8098e81cf6986d5"),
                (1001022, "b82112899034d1581a1644e4eecd7373cd759db543be3c191127fdbf588b7fc6"),
            ]),
            ("skill_id", "action_4"): _pairs([
                (1001003, "28fee811096df620197cc2af5dc44d4f9a1f8bc721fa3bcf5d7bac82d6cbced5"),
                (1001022, "12a0a2ed1b533385d7681f8e8ccea0484fbef381871a507c13065a51ac0d73dd"),
                (1002003, "1da6e67e97d94f3c2c42cdc6acaf7c2a57f7b7ddcae54195b328b8fdb4481e73"),
            ]),
            ("skill_id", "action_5"): _pairs([
                (1001022, "f6f1ba3b7dfc9fc19822494443307b26a45380350dde2c590b605d9ad5d15aea"),
                (1002003, "af07bc7c26d927339a1f11390d7a8476a59682499556456ade33092ab4e6c933"),
                (1002011, "96fb3ba428162137d404f862e44fd97f48814a51394d07372372db579079f313"),
            ]),
            ("skill_id", "depend_action_1"): _pairs([
                (1308002, "e6ef735c9554e87c75dccd19999d953fc681c4cfab8fac3485dd38aa3b909834"),
                (1272003, "1428b8a81ec1dbe4656d0e48411275df56a5b8a3306525c1764449025887b062"),
                (1308003, "e65ba665ad7c609587fd4da2cbbd2381252605ba6e873629dfed8938d1095aac"),
            ]),
            ("skill_id", "depend_action_2"): _pairs([
                (1051022, "4810b258ca2a5d70a38a2f9338c86c3ac0178dbf3d5525072aac234b1ea6b93f"),
                (1001001, "c10d67f2dfc49aea98856d3671e389ceece06f2aeed33c7ebc928dc732003744"),
                (1002012, "9c9bce89a9501f88124a1bcb60beb2a9e6a4b3b6b8e78523e1ac78e7e4521ad5"),
            ]),
            ("skill_id", "skill_type"): _pairs([
                (1002001, "6f9a2ad02363134939a4698418ac752f463e78abadc2c2a8a55c3c7abd1b3aa8"),
                (1002002, "ebf1f50a4fe53038f233af2b7db0368aaf3578f25c460c9e150135d1283ad31e"),
                (1002003, "41a3db503bdd821c173c428b4c8f5028baf39561b6b5dc0ecc4e1063303a118e"),
            ]),
            ("skill_id", "skill_cast_time"): _pairs([
                (1001002, "254d65c4247467ad108e6c6b48764a66adcebb031bc089da822e28001dc4c397"),
                (1001003, "9f216d2951a75a388ff4a3d34ffec5cd67a393c2e6f3c3f7353b35062a4c112f"),
                (1001012, "55663130fa7813103e9dd20caa64aae511cb67dedf80468212453cc01ca56260"),
            ]),
            ("skill_id", "icon_type"): _pairs([
                (1001001, "25726fae762a8770ecea360446fd6bc2dae11b28c959bdb01414a8cb10120d52"),
                (1001002, "2f1a5aae35b67390d7f68e86b5fc98accb3dd20f6516132aa600e5a4f9b336e7"),
                (1001003, "74fb279a272b09b9fe68d903dc12274e113d7cfe5849321067b1902e7060a0d1"),
            ]),
            ("skill_id", "skill_area_width"): _pairs([
                (1009003, "46359e942b0154181426bb68d97a3147935a8ec195c71114f1e554909c6a5ca7"),
                (1052002, "432f1d06a5a91bc47ae7eecd4cfbdeca16ce68dbfa72211fd11913bcdc1ed981"),
                (1052012, "383c9792000bfd10c44d16f7d87f91add3f365438dbb1123b701a5d00531d46f"),
            ]),
            ("skill_id", "boss_ub_cool_time"): _pairs([
                (3127001, "c7e22fd9e0801550e10be560ac52c88074ad6808f5a7023a820b324e1c6fb98a"),
                (3217001, "0182adf0154a57b35ab7b68f04025077807f460336583496e2874f2264892e13"),
                (3217031, "65e4875d96d819ca2a8336edf62c1cf61e67f5cc8584f67f602ab4193c598f7a"),
            ]),
        },
        "skill_action": {
            ("action_id", "action_type"): _pairs([
                (100100303, "fd866dc1ed33bd1a24c9ddbccbb613e30592929a714e2bb1d4fbd6887dd603d3"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "05bd3e8825fb8ddfe34f75895bb1cd93067335bef1e5dc7a1db98bd31df46ad2"),
            ]),
            ("action_id", "class_id"): _pairs([
                (100201105, "5870ee3b446ea86d8ad4c3bdc45982b6c836df42c004b80d461706cd952e10b3"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "558aed3d842a3dc9f009dad7e66f01620d88c6390fdb3119348ac3de6a54061a"),
            ]),
            ("action_id", "action_detail_1"): _pairs([
                (100100303, "1b186b320d79fffde32b13e80c174ab28fffb16b1e5cf3ee5385a2a41a98e836"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "05bd3e8825fb8ddfe34f75895bb1cd93067335bef1e5dc7a1db98bd31df46ad2"),
            ]),
            ("action_id", "action_detail_2"): _pairs([
                (100200304, "39af4eaef5aeaf5f909ad9b4cd71dae5ed29d8a13232eda96e0c5fce7012a429"),
                (100100301, "4cb9ba3927c72286ab9f9e8c0c11dc7391de02c2972f6089836514f4397a6fa4"),
                (100200301, "2f7397904bcc463c53b9c21c3ae75b75c208d1dcdc730fa7a62b1703edb7132e"),
            ]),
            ("action_id", "action_detail_3"): _pairs([
                (100100303, "1bcc25a047e0b494e7d71b4b12270e44417b82c310e721e13de9bba14351735c"),
                (100102203, "654c0a0078d985bdd15cc341ad8667f72137bdda5a4b32487bba8c999f3335e8"),
                (100102206, "772aa9c6873ac08dda0e86a1cb55b122d46fa38759989afa52139e7d6e6e6c6b"),
            ]),
            ("action_id", "action_value_1"): _pairs([
                (100100102, "9859461c7d4e71ad3d58dd3b75a5b53199eaabc0b89a2e21a8f6e9d8ff5daf7d"),
                (100100101, "ccb574c4b70d9ef98129f6b89a2e1f95622b4417731a2eee19e127ce9694c6e3"),
                (100100103, "c0b0ee2f26b3014fa867278e6fac599d58f0d36d9d03f239008c114390eaab7e"),
            ]),
            ("action_id", "action_value_2"): _pairs([
                (100100303, "0ce04ffb3e2d95b8f043130a2578dd88c921e42bf447004be734725fb50b8f5e"),
                (100100101, "ccb574c4b70d9ef98129f6b89a2e1f95622b4417731a2eee19e127ce9694c6e3"),
                (100100103, "c0b0ee2f26b3014fa867278e6fac599d58f0d36d9d03f239008c114390eaab7e"),
            ]),
            ("action_id", "action_value_3"): _pairs([
                (100100101, "45acfc454e412db1f487911ccbe0c5ddf307f8a00081adf5bac2f788a7b926e6"),
                (100100102, "0fdb130838f13807c8457b375a2e8a00fa2c377d7255c73fd3894149bbf423df"),
                (100100103, "b40b6105a23b01f5608f235b0ae69d2966ec87b4a6419afefb065003f755faba"),
            ]),
            ("action_id", "target_assignment"): _pairs([
                (100100301, "dcef8392ef5f25afa0a860448b4395910d4877c9359fd18000400a6c0f53051b"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "558aed3d842a3dc9f009dad7e66f01620d88c6390fdb3119348ac3de6a54061a"),
            ]),
            ("action_id", "target_area"): _pairs([
                (100102205, "d1285534da3892c9f80c03bbdf227d75e4948f5ba08bd579d6b2347905610a9e"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100102, "558aed3d842a3dc9f009dad7e66f01620d88c6390fdb3119348ac3de6a54061a"),
            ]),
            ("action_id", "target_range"): _pairs([
                (100100101, "d1b3fd03b9dd8fd8b5c80dcc3c70d8473a12ed0530fe3347f184a4a24fa733fc"),
                (100100102, "ba6f5c7cad3ea231de0e54b08983db2c241873b4fcc7aa34932ed6201d254aae"),
                (100100103, "23b3893ffb6f3a17815082ad7b16ef42217e67461f506017e95857f22fc7dff4"),
            ]),
            ("action_id", "target_type"): _pairs([
                (100100101, "aa57ef949d15b1fabce271aa7e8da6438245456628979204fe78683fb2c20556"),
                (100100102, "05bd3e8825fb8ddfe34f75895bb1cd93067335bef1e5dc7a1db98bd31df46ad2"),
                (100100103, "e49c6cce87c524e69030bd98191e1dc12d5e84f659782a1524c8733393b0837c"),
            ]),
            ("action_id", "target_number"): _pairs([
                (100500102, "3e909937e87c76e339f21c82e32b2543c33fdf13e0d2c2e8d0fcfc5449d251b0"),
                (100400101, "9d1f3f3e6c1aa5ab7c8e3033eed259d6e8e6a907c5770226f4c9ab44002c0a9e"),
                (100400201, "9f42bad603057e087aa5cc8dba61d2eb05896fc823f3ce3a0c51c8efa4ffb115"),
            ]),
            ("action_id", "target_count"): _pairs([
                (100100102, "b7b77b6855ef94553f2ce702c0ed9e03a295804b125b7031d5fb90e92781cb9d"),
                (100100101, "2270db52c3ff073b37a1c1615d45ab6543a144d9de6a6e53b29570d5fd90a07e"),
                (100100103, "05d1df54b0367e07039d08e3c84dfa4c7378f193c8fb37f40330d08b370b0233"),
            ]),
        },
    }

    sparse_skills = {
        "skill_data": SKILL_DATA_ANCHORS,
        "skill_action": SKILL_ACTION_ANCHORS,
    }
    enriched: list[TableAnchorSpec] = []
    for spec in _PHASE_C2_C3_ANCHOR_SPECS:
        extras = extra_value_anchors.get(spec.logical_name)
        if spec.logical_name in sparse_skills:
            sparse = sparse_skills[spec.logical_name]
            enriched.append(
                replace(
                    spec,
                    value_column_anchors={
                        **extra_value_anchors[spec.logical_name],
                        **{(spec.key_column, name): _pairs(rows) for name, rows in sparse.items()},
                    },
                    optional_value_columns=tuple(sparse),
                    require_twins=True,
                )
            )
        elif spec.logical_name == "unit_data":
            enriched.append(
                replace(spec, optional=False, value_column_anchors=extras or {})
            )
        elif extras is not None:
            enriched.append(replace(spec, value_column_anchors=extras))
        else:
            enriched.append(spec)

    additional: tuple[TableAnchorSpec, ...] = (
        TableAnchorSpec(
            logical_name="unit_skill_data",
            category="skill",
            require_twins=True,
            expected_unmapped_zero_columns=13,
            min_cols=37,
            min_int_cols=37,
            min_text_cols=0,
            pk_arity=1,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="union_burst",
            unit_id_column="unit_id",
            export_fields=(),
            column_anchors={},
            value_column_anchors={
                ("unit_id", "union_burst"): _pairs([
                    (100101, "63452f2c06e21124b789c1842fec98787cada9bed2bb8dd7122ee36175db2781"),
                    (100201, "da8717812bb52e29d73b8267d931a74fe0be6c8e8894ca88bf43664c4eada91d"),
                    (100301, "da42fc535406d6ec982c2ffbdb453de749cca5dd757df16180177294c823bef3"),
                ]),
                ("unit_id", "main_skill_1"): _pairs([
                    (100101, "63531494e7a73d7b3b3d0672fc14e702c2610b72b2c04a10dc4c31b8053363da"),
                    (100201, "1a87f02e77b2357e5c581f04a16dd69c2125235e271dd7800c5780228319914d"),
                    (100301, "109d463e3455d44d435a05580eda5b50ca0656969222d5a80d793bfe86cad833"),
                ]),
                ("unit_id", "main_skill_2"): _pairs([
                    (100101, "18d62e801914daeab280d2f59e45b4224a8c1a432982d1c290d7d37ec69b925b"),
                    (100201, "cfe62d382e1df3f30058bd14dbc8c82bbb87de3580734db5d2fc7934f01bd2e5"),
                    (100301, "e9cef1153a415b91ad3e51207cf2469d35b4b1f42b90a0612c8da5549d1b1542"),
                ]),
                ("unit_id", "main_skill_3"): _pairs([
                    (191501, "a09082b7ae57869782a7b6c78b1c568d84289ab5f68384021b92e84e6d59ca0e"),
                    (191601, "6c61ae352953958e1939d2f2de7103dba61d39a83c54b847c0813533d723b3fb"),
                    (191701, "fa722b6c3062a3653de4d6bea849732e53862962cb039b7d30f7f76f03aef30b"),
                ]),
                ("unit_id", "main_skill_4"): _pairs([
                    (202903, "b8b37d1b9dcb28d3cd36ff1ac6f5df51a7a240f578ad50925cba958d6b4d9d8c"),
                    (208000, "3e9287094cda74aec8049216a56c1d89005fb70ac42b6f55a9202609cae647cb"),
                    (208003, "213f347d0b080761054f2eae2fd26df7385b5dc482cbf973b251e09ff0a8ac78"),
                ]),
                ("unit_id", "ex_skill_1"): _pairs([
                    (100101, "28e0c830a0587cb3921f06ebc1640638c3ad8bee190e3e5efb8528da379dab0f"),
                    (100201, "5d6605df56f6a93fffbcf86272d3d0fb76c4c2ea4d8c3674f8d9ce5213de01e3"),
                    (100301, "c9d140f8fb1b47fe01622c51889a87e5392b5ef7c30400cdeccd76b239f45a29"),
                ]),
                ("unit_id", "union_burst_evolution"): _pairs([
                    (100101, "2fd8e0a999594898e5df3669604bc40076599f9d5cb627b55cb8da57d7580c48"),
                    (100201, "fd4b5900952971ccb9d1107eecd24e7279addede36be5dfc13c8413f2542cdaa"),
                    (100301, "e5c8dc3263c72bb0ccd6d3078e2ee9ece857281eae25f0a7178650eb704ec283"),
                ]),
                ("unit_id", "main_skill_evolution_1"): _pairs([
                    (100101, "bc60933359dc33a895cab8e5aa69f5dc3ea4b5fc58a95ac2bd41c4e1740b8533"),
                    (100201, "6d170bd18e2a4dd609c1caea9c30ee53f0045b87d005de6a5e21e47ad33d6b63"),
                    (100301, "550282904f1d88427499fdb4a5503e39e2e4741518a4caefdec6574516c664a3"),
                ]),
                ("unit_id", "ex_skill_evolution_1"): _pairs([
                    (100101, "deb0a050d258cce6589f5d20d67b869c6a2e8a607efa00f4147611bb33478215"),
                    (100201, "66777ae3ecebd5262617641df622851930bdea3845c87f1b42413d26ca6d50af"),
                    (100301, "6c696caeaebc8ec8b1644900236f606560e6dabbaf0b6161e33a1eda851e5491"),
                ]),
                ("unit_id", "sp_union_burst"): _pairs([
                    (111501, "eaa1de8ccb5b098ac07925f44339021fcf54e5a992a8f41e62398b8886b472c1"),
                    (115801, "c9645f45148426edfde912263b643089127c2ed962a74c65228ddccc21a40cdd"),
                    (122301, "3d99965296219088838c67c0921708a032db6051f11e388f8642adb987191a86"),
                ]),
                ("unit_id", "sp_skill_1"): _pairs([
                    (101601, "025dd17cbcd1a4402a1d3aaa9a3a74953dd82ff849a0c43e67e953ae85bbb976"),
                    (101801, "d582e72d183630ebddd173c5d8f8274c021431f4d54e4d7f4149e8443bd789ee"),
                    (106101, "a56380ac19effba9bbdbe9ed332a6d4e7346dac01021bbea8ffd5a74a233abff"),
                ]),
                ("unit_id", "sp_skill_2"): _pairs([
                    (106101, "2e98c0ebc5f8ab26fb015e1ddfda646871ccf43d79795cd1dd29aa4f8cb9b4db"),
                    (106801, "bcfa78899d04a29a1b2aee413d278244b526596c08ccfb9e9a0873d048a3c5b9"),
                    (111501, "d083c93f47f9d21340f0409fd1cdcfbed51366df2ee332f0723c34d11758bd55"),
                ]),
                ("unit_id", "sp_skill_evolution_1"): _pairs([
                    (101601, "31f3aa8ab9c860a03af3f61586b6915f03dbc591d9b859b03e09e371296d9067"),
                    (106101, "da2dadce5b8b79823ed77166164601392d1c60a7df4aefdf2a6e88a21bc8572a"),
                    (106401, "9dd7cb0d49400b54008434d737d52fb588de77e50cd5cbda61b6cba05646e473"),
                ]),
                ("unit_id", "main_skill_revolution_1"): _pairs([
                    (100101, "c800e4422020422815ecf7389097b3516b0db65c3306a6f5466b3219e77f3306"),
                    (100201, "a241a999970ed3b763609cb1e6fc96f73f7ba801f36dcccd5153f43389016dfa"),
                    (100401, "eae2717e5d591aed4673e3d5e4bec9c266b2d69ec21cc24b0d277811c270cf45"),
                ]),
                **{("unit_id", name): _pairs(rows) for name, rows in UNIT_SKILL_DATA_ANCHORS.items()},
            },
        ),
        TableAnchorSpec(
            logical_name="unit_skill_data_rf",
            category="skill",
            min_cols=5,
            min_int_cols=5,
            min_text_cols=0,
            pk_arity=1,
            key_column="id",
            primary_anchor_key="id",
            primary_anchor_text="rf_skill_id",
            unit_id_column=None,
            optional=True,
            export_fields=(),
            column_anchors={},
            value_column_anchors={
                ("id", "rf_skill_id"): _pairs([
                    (1008003, "17b78a1e98186082feec3f24db6c13d03367e974298246bfdbb552cd7ea25e27"),
                    (1026011, "6d6c42a41e87fe91771b817e20947bc2adf01d2f095afddd9223c011471758e3"),
                    (1038002, "987a1e6970db924f1b1efbe60fe61b1722a3bbea24d44f79d78a009138f89d0a"),
                ]),
                ("id", "skill_id"): _pairs([
                    (1008003, "da7d8a7899ecb36a0709ed0fd1edf9822a4dca14979e1f76aee7e521f21f7c32"),
                    (1026011, "410620a16489f12ae0f6d1053813e5e555299a854a79de91e9c399b05b703f3b"),
                    (1038002, "21f671b856d3d14e66d37da3fab16636210d03dab9e88d70c70bed58fd900db3"),
                ]),
                ("id", "min_lv"): _pairs([
                    (1008003, "729d0f73d3905b29d969acb2ef34466376a5e11b40bd6b264a14fa3b547c36af"),
                    (1026011, "42d63b65f97204bf99a1b95e918cebf215744c30b4f260dee6df5d53207e6f6d"),
                    (1038002, "426fe044bb702e134f1e6532e102ae9c68bb8c0a6edb9056c38b28db06aa4b88"),
                ]),
                ("id", "max_lv"): _pairs([
                    (1008003, "12b9663e16ea3fbd19ce2e02b70d6cb42508f3e5c30a1a8c6c1410c134519fcf"),
                    (1026011, "533f17f1498b01cf56e550029bb9f2da7eeed7f5823cb6bbe75b6bcd1415f4eb"),
                    (1038002, "f3c04e70b5cfbda3f86f34fa2641f493a64859780a386026f07eb4ce2cdda176"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="story_detail",
            category="story",
            min_cols=30,
            min_int_cols=24,
            min_text_cols=6,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (1001001, "02b4e5ff8f6be50e32db1e9b24bc7451f728c486459121d182743206cdc058d7"),
                    (1001002, "ff0bbe32c858e59d30e4bfa085c9f696803a4514bd35aa3d598f04b643498b0d"),
                    (1001003, "7b056a68661215debb8b35551017038901b15320e1a8b7c64061c59acee53466"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (1001001, "365d24f11ee5dc71e713595f62a8d90880ebceea96ff67a7822ed84172d15db8"),
                    (1001002, "5cf1752ef39c01215dcd7dc7fb2633c583ae4c3bdfaffed14103420bfc974569"),
                    (1001003, "52e096b9eaedf65aa2f4c4d176388ca6fd76dbf4eabc2de2fc4def9399b3934f"),
                ]),
            },
            value_column_anchors={
                ("story_id", "story_group_id"): _pairs([
                    (1001001, "25726fae762a8770ecea360446fd6bc2dae11b28c959bdb01414a8cb10120d52"),
                    (1001002, "86b9cb89b7f26d16223256b904f54a9557f90ad84b035b354bb18ffdc3cd6a00"),
                    (1001003, "102a6d2656061a05747f00e150f12e3c6e60bc4c528b3352e6c498bd31a58f5a"),
                ]),
                ("story_id", "love_level"): _pairs([
                    (1001002, "9b4d49a1bbeb65f9de88164bd440f56b4bce61ec013a50d5a46a14c849712027"),
                    (1001003, "014ba9f3b5de2935deb1a839bcb7804cdc20ed3af3a176aad3ca33bba9968f06"),
                    (1001004, "b16e0ad83e574e80dbb2a03dde54c921644923c6aff901d1a0010d8a004e557d"),
                ]),
                ("story_id", "requirement_id"): _pairs([
                    (1001001, "7c6417043f967a4df2a3d17a04f58af0cae6aa967430b437d283894bfba368f0"),
                    (1001002, "f727f6fa42e56393d6b4dd7e588279787b122eef0eedcfbd5b9453c541b84369"),
                    (1001003, "d1174eb6ec827c6ea518d6a8bf047a3ffc6f44ab7aca79ef904de371adbcce0f"),
                ]),
                ("story_id", "pre_story_id"): _pairs([
                    (1001002, "6ecfada373f18d4ec15fca8ae884440adaac6e0f0fcc052fa430a017d43bffb7"),
                    (1001003, "d39b9b0b538565e2d9f80f1e2f7236dc60cdfb5109bd5e45b0cd94018a67521c"),
                    (1001004, "99d34fbd0dd74a8b5ae224ae71efc5404d8499f2b85e680976d829c618844130"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="event_story_detail",
            category="story",
            min_cols=25,
            min_int_cols=21,
            min_text_cols=4,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (5001000, "89cf24ce8d58aabc1c6925afa9841d4270c4316100c2b605ffad93a5a600c8a2"),
                    (5001001, "8e6859a75c5badd80d148513751531f912632caabb8c0ac9e499c8fbb1f0be51"),
                    (5001002, "627df42db56e8197a7d251773703b9a4171c7129de90251dfe6d65a4de3dc76e"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (5001000, "94ee81ed37894699736a599029d60e87cd0ce0a86c4cceeb2d4673e27b93a674"),
                    (5001001, "a9c7270f6fe62f06e7b5f55593ed1ce3a37ec4d1e42b610cbd0e464023c8b8df"),
                    (5001002, "9606b4408624e422603137a5ebe19703c152e442db1d3d63301a1845c096a4a3"),
                ]),
            },
            value_column_anchors={
                ("story_id", "story_group_id"): _pairs([
                    (5001000, "be92936d6a45eef7d0ea242a9c76a17da72106dc977a49f86d8128d31f4b6a79"),
                    (5001001, "574eb462290d5eda507c13304a4954abd021eb504f82bca6fbdd73a9febd116e"),
                    (5001002, "78ec6a40cff83c61a3a6d63089c022b6ad9ec07f8e07d0924a7fb90c18bd1cf9"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="seven_story_data",
            category="story",
            min_cols=20,
            min_int_cols=18,
            min_text_cols=2,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (5201000, "200bf1f44e298f9a7e749d6015055877d70cd576bcacff2399841a3705dd6af6"),
                    (5201001, "b631de518abd4dfb0477c1afebf0ac2c7164aa612007c370aab256d57a848c83"),
                    (5201002, "afb50bd0265bccdb692784b83d7900cf1f7002050de9c3ea0b54a71a0de2bd90"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (5201000, "aa0de6b0f3e1f28f9ea4c625d92bf48cb62e0d680d83eaaff659a592453bc5ec"),
                    (5201001, "7e6f15eabe1273d0e7009726aff24b5aa2b74149de36a5b8fa99df2dfcd57480"),
                    (5201002, "67c62ecbf6f441fd2817d58f2010fc5feba74633ad022666c2892241732cf8bc"),
                ]),
            },
            value_column_anchors={
                ("story_id", "event_id"): _pairs([
                    (5201000, "16d00daa406d479b427ee791431be4ada6dd6891cdee4e9ad445a7922d9dde70"),
                    (5201001, "bb6ecb6117c07ee5a89932b589e773eafa3fa3818bcc36f53552ce720f87be51"),
                    (5201002, "f4d4f6e1dc94418e8587db6bd01a635932815e849e4bc15306adf10cb34eeb30"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="dear_story_detail",
            category="story",
            min_cols=26,
            min_int_cols=22,
            min_text_cols=4,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (6017101, "d7edbf56ba2c96a7989b89c988f5b9c209b43509e2650a961ef1f14e51ba026c"),
                    (6017102, "606ce9b1a5e3eb3901c0e077dbc3c8d3cf8d03bfd860cc36f501b56b1442bfc7"),
                    (6017103, "9a938a0288f31e92cadd2488a34d6a99763d9840670057470503941cd4ce3973"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (6017101, "ba65c3fe088c4f1ed9a1ffd0798f48b91d675112c5866355bbc947647dec9c0c"),
                    (6017102, "786943b097a380cf3219d23144b62309d8257aedf22acf54029ec4b1182c059d"),
                    (6017103, "345e3d9b7824fb98dbd57496a2f74c320918f020eac1649064597324d3be10ee"),
                ]),
            },
            value_column_anchors={
                ("story_id", "story_group_id"): _pairs([
                    (6017101, "2bcb7cd0abb43bc41af117bbbc71c1fb9b18e29dff139568da15a8c907cc0f63"),
                    (6017102, "274c9e1c9554fdd3cc1e34d3c68c1edcb3a5dade25cd5898608bd35908b5dbaa"),
                    (6017103, "ce9807759743d784f502767e72414d98b52f799916c9bf4cf4c582457ae3c044"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="tower_story_detail",
            category="story",
            min_cols=24,
            min_int_cols=20,
            min_text_cols=4,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="title",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("story_id", "title"): _pairs([
                    (7001000, "dbb468ea9874ec400c02b5b35c8f54a8af5ec7934fdb3cc36e3faf98e99115df"),
                    (7001001, "5c1897367ac19497ac3b8e76d6007db3f2767746ddb3a191f1d9cff1f404fe72"),
                    (7001002, "7165088ac2d2195373b8792b63db7df965a465ed029ab1f3f321f35022602868"),
                ]),
                ("story_id", "sub_title"): _pairs([
                    (7001000, "b6e687fc5cabf761bb848d140034b04a12801ae09896da5624d2726026d5a5fa"),
                    (7001001, "4f035c0cb5219c03110b34affd413696dedb0f2e10c583fb8af73b68e9fdc1b4"),
                    (7001002, "712d2952678e8801fff7637d71664108fbb23af7433dcd4babd4025cbb07c32e"),
                ]),
            },
            value_column_anchors={
                ("story_id", "story_group_id"): _pairs([
                    (7001000, "cc4a5a810701a234afd45b63f80cd09916a58e5def8a151bc1babd91b321ac7b"),
                    (7001001, "2c41feff7fb87d54b7bd2a458b0fea8c4c26b7d8715cab86cce9160d10b91864"),
                    (7001002, "cb83871c3ada59fbeaa668bb8f2ecadfa667d461f1f7b3070eed05a29cb5a6d4"),
                ]),
                ("story_id", "requirement_id"): _pairs([
                    (7001000, "a0d26a774ac941d0d531df361c5b5e15357cc4233878f6010ebcf6d3b5c291f6"),
                    (7001001, "8081d8a495da3636e51e517d26aeaa991c1bc5f2cb237f4397f992cc662961ad"),
                    (7001002, "e8ec26e12220028f5b3b496fee3aa9661dde6ea43ea1ad12bf4177814e851cf6"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="caravan_navi_comment",
            category="caravan",
            min_cols=14,
            min_int_cols=7,
            min_text_cols=4,
            pk_arity=1,
            key_column="comment_id",
            primary_anchor_key="comment_id",
            primary_anchor_text="description",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("comment_id", "description"): _pairs([
                    (10001, "324dc33cdfe32911b19a5c2d9e16d32e085482b47ed05e7a5d30660020c0e6ef"),
                    (10002, "543f64abe9c855c34695dd1be573ed39795b78e85752949c948c162cfa2d386d"),
                    (10003, "fe6c55cd76922aab0e5a11d3de026c88016ee757504aac89476bbfc2d808fe67"),
                ]),
                ("comment_id", "character_name"): _pairs([
                    (10001, "eb75ca5fa086ad3ed832f35ffcc883a964631064c2ffcbbf6365f6bcf925fb80"),
                    (10002, "be7237b2d5b5e85e157e1559a7b44db18687c6602b5f2207c774cc7a44bb8eb6"),
                    (10003, "6673cb2dccca5ae0661bd002c1b82a5aa7126ac31b04d0109e534dc6a72b4866"),
                ]),
            },
            value_column_anchors={
                ("comment_id", "character_id"): _pairs([
                    (10001, "42d75f610e901e198579cfe9a4547113ef16102215b9c62ab054d176dbed2735"),
                    (10002, "1e1cb496b4d33b6bf3c0c4fcc4b40af570b1705b3a42b5bd2bb377c9a5589c64"),
                    (10003, "379c518512a6628786a4fb617f209b01682d00e1d26606cb2acdee449dd1233d"),
                ]),
                ("comment_id", "voice_id"): _pairs([
                    (10004, "487b7d9550c93d4e616d53a6b0903be0a2a30f5b2a19ad685b452c18af418599"),
                    (10001, "f6cb2f0a5ca74dd5ac9be20dd967749d385aba14a641a86c95605491e8564b18"),
                    (10002, "fc5f17f4cf9097e52825e176db5ed18014ff2bf52caa818205e1567b06665d93"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="event_navi_comment",
            category="story",
            min_cols=14,
            min_int_cols=7,
            min_text_cols=4,
            pk_arity=1,
            key_column="comment_id",
            primary_anchor_key="comment_id",
            primary_anchor_text="description",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("comment_id", "description"): _pairs([
                    (10038001, "1a42292513988e9f1dfbd286f988fbd8ce44d7189883b067f2e30133aadcf0e3"),
                    (10038002, "847e7993f1d6d08cf08a87ad21e1abf7c41f0bb5ff691acf9248dff0bccf6920"),
                    (10038003, "dab543c954a1e53e35ed289a319e4312caee21dc0e6a35edaaf34b63ebadcd3b"),
                ]),
                ("comment_id", "character_name"): _pairs([
                    (10038001, "7a452558c4b30d725461fd614dab6bee543714b1df9e8919ef5acbb44f95e7b8"),
                    (10038002, "e6b9680a7d867f75e9eb80fedaad430ab895cac7a459a68906443bbf6467ffc8"),
                    (10038003, "39cf563f64ed89e942d6aa4dc1c8f9becf051ce9c060a9393d0dffddfbf4e03f"),
                ]),
            },
            value_column_anchors={
                ("comment_id", "character_id"): _pairs([
                    (10038001, "3841e7c3d54858e5e32d129cc5af8ddebdfd4df9f902456f4fbdd027ac87b2aa"),
                    (10038002, "dcf6586ab72899f22fa598e5ccde9511da58e97f09d1cf050f615a25bd2d108b"),
                    (10038003, "b6bac1840a2814996f1096bf3c797c8c89ec6cb51ab11056d112f0e26e035dcd"),
                ]),
                ("comment_id", "event_id"): _pairs([
                    (10038001, "be123f061ed1f076b7db249884a35a0ead081215e7caf02cab0cb026b35f75be"),
                    (10038002, "044caa3ba13640d9547885dffc7b06739d0a0526462550d770c99eee611bd295"),
                    (10038003, "d0d01a072026ea436fcc80b4ae46cae944ade6de30ab5a466cabf9d26f7b0cba"),
                ]),
                ("comment_id", "voice_id"): _pairs([
                    (10038003, "3bde96dd88d51f35e813c378a47daab2e967c1b1dd7086b5dc329d5bf1e034af"),
                    (10038001, "bd094580353d62c55ce0953a0c0fc5f3770708142e412704a26cad66c6f45def"),
                    (10038002, "6c45dc1992624f1ffde9589e54f4bac0c1996b3d403db03f088673f1bb14c789"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="seven_navi_comment",
            category="story",
            min_cols=14,
            min_int_cols=7,
            min_text_cols=4,
            pk_arity=1,
            key_column="comment_id",
            primary_anchor_key="comment_id",
            primary_anchor_text="description",
            unit_id_column=None,
            export_fields=(),
            column_anchors={
                ("comment_id", "description"): _pairs([
                    (1000001, "22d6a31200691d26db2f483e6679972f67521ed0a0d36b976476b10ebb32301c"),
                    (1000002, "c5c25d9e0f16a914ccee3d67ef3a46e30ba283ff621e093b59e6a7ca61036aac"),
                    (1000003, "3f3b1fd9e685b668b77f1f45830cb4481ba9796c3c6e6255ca46420b14d6fd3f"),
                ]),
                ("comment_id", "character_name"): _pairs([
                    (1000001, "d1020a610adae6067e71d65fe11567a7d465cdc7e84c660f5764b57e8a94003a"),
                    (1000002, "9c641e761878c016f770a9108ddf2463110fd6ab0ae776beaefaa85eaf0db83c"),
                    (1000003, "823506b3211df3b0798d11a0be45173a617ee8eeefa62a061b997d90b0507042"),
                ]),
            },
            value_column_anchors={
                ("comment_id", "character_id"): _pairs([
                    # Distinct characters across events. Rows 1000001-7 changed together in 10071910.
                    (1020101, "b0cedd5191d1545278aaa3ccfd653a21b892196cf265565a622cd347091f7d08"),
                    (1020102, "3b7fe024c0a95919c9b6307dab6066918b50b8b3626ae2d8e323aaa17a5353ed"),
                    (1020201, "b1a7ae0c03c8a0bca489c9dce930c3f0c8b9f27909d6f8303b132fc2a690a26a"),
                ]),
                ("comment_id", "event_id"): _pairs([
                    (1000004, "9556981c8606bb5193a9aafa3271dab3f8d45c8bb8cf05702cf09f615a1b95b8"),
                    (1000001, "f7ba2938c8d7dfb8e4d55c55acef7047d6828ec98b4bbee72f9804cc179ae74a"),
                    (1000002, "9ca1927b6a34701869694ae190dc2340e766deec4eb0fe57e83826ee10e285b2"),
                ]),
                ("comment_id", "voice_id"): _pairs([
                    (1000003, "57895ff76ed4c8ce8fe86d25dcf4cf8d204c4078b18344fb2c5c1a21ada6696c"),
                    (1000001, "f7ba2938c8d7dfb8e4d55c55acef7047d6828ec98b4bbee72f9804cc179ae74a"),
                    (1000002, "19422435ffca78d7f36ae34bb60c93ded748ea622b2690bc0589ce943172d336"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="unit_background",
            category="enrichment",
            min_cols=6,
            min_int_cols=3,
            min_text_cols=2,
            pk_arity=1,
            key_column="unit_id",
            primary_anchor_key="unit_id",
            primary_anchor_text="bg_name",
            unit_id_column="unit_id",
            optional=True,
            export_fields=(),
            column_anchors={
                ("unit_id", "bg_name"): _pairs([
                    (100101, "66dad22d94e73ec93989ffc3f05cb849aaeb518e33a70aa04a0d1376934840ca"),
                    (100201, "5b39386d25b2c10d909c83ce20596ccf987515fbc0c068ad1bf57bbcd2d0e602"),
                    (100301, "b98ae0821270528ee22d01fc3d56320045b3af41f1448c365187494599e959e7"),
                ]),
                ("unit_id", "unit_name"): _pairs([
                    (100101, "681b68f3e254c40bce44ad42b1aeede0b8c4bc5923678ad8476df696fc29fdc9"),
                    (100201, "925b7854ad1c68aa51c05cfe6d2d5d35b59d26e6b101349c78e8a05e661de953"),
                    (100301, "b8730615da727a417c4eac42e46abadb8c1d4fb8cde869fb5e7d44632612791d"),
                ]),
            },
            value_column_anchors={
                ("unit_id", "bg_id"): _pairs([
                    (100101, "6da7560a2bb7ff8306396c503c8f7d5d9d89c4f4eba5ca52fd2333c14394e82c"),
                    (100201, "b8d508610ccb185f1a2b57b8e3d3980b5c50d00125b7d6b631ea05726082bd33"),
                    (100301, "c6e111ed73e0e4c6572f6cec8dfd61b0728ca82155a98402ec1b25f2b648703f"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="still",
            category="story",
            min_cols=20,
            min_int_cols=20,
            min_text_cols=0,
            pk_arity=1,
            key_column="still_id",
            primary_anchor_key="still_id",
            primary_anchor_text="story_id",
            unit_id_column=None,
            optional=True,
            export_fields=(),
            column_anchors={},
            value_column_anchors={
                ("still_id", "story_id"): _pairs([
                    (100100201, "325b26278e8af618292f0b8ef92a3d6b1ca7969c44755fe94952385011105674"),
                    (100100801, "9b7e7a0c6de8862e63c5925a30f37565a56e6d5bd1a334545f3458a2756e2d59"),
                    (100101101, "9ef8e1a05c2b4023750662f6917d86eb0a8ff503c036c6df5e801f20b722ccff"),
                ]),
                ("still_id", "my_page_flag"): _pairs([
                    (104700601, "6dc7eab58d59f5632329a52041fbfcbf3f9ce49206e582bbe0cbb938c77e7d0c"),
                    (100100201, "ddf74fdb2f492f6059841b6e4324a512d408dc4a12fbe34c7880e567943360a7"),
                    (100101101, "6078041f8edb8cd3662c2af17f1492e18ca3a4d46a3659085e5d7d22c8af3feb"),
                ]),
                ("still_id", "unit_id_1"): _pairs([
                    (100100201, "b897d10e98d77e536334967dfbe0a20734565eb652f48ac856fdb0546591e2c3"),
                    (100101101, "f830853481241ddeebd034899df8a16dc38fa077725b203f0c2e2fbab2ee8c00"),
                    (100101102, "ed5d56f1f447143a59f4adc6df97655eb8cb5b4835f4b5b5725d4e0cb340b0ab"),
                ]),
            },
        ),
        TableAnchorSpec(
            logical_name="chara_story_status",
            category="story",
            min_cols=32,
            min_int_cols=31,
            min_text_cols=1,
            pk_arity=1,
            key_column="story_id",
            primary_anchor_key="story_id",
            primary_anchor_text="unlock_story_name",
            unit_id_column=None,
            optional=True,
            export_fields=(),
            column_anchors={
                ("story_id", "unlock_story_name"): _pairs([
                    (1001002, "9bbc47333ad7699a1f63b35a9b5a60e3983e7788402b860a4a84ac8796aca08f"),
                    (1001003, "3f2f90aebfd59d4ff29ddf794f6db443d192b5bf8398c07ec053b0ca122efd69"),
                    (1001004, "c0a06bd2b25f9a4ca9573314043567eacba46398081c09cd24754fa895d3d883"),
                ]),
            },
            value_column_anchors={
                ("story_id", "chara_id_1"): _pairs([
                    (1001002, "86b9cb89b7f26d16223256b904f54a9557f90ad84b035b354bb18ffdc3cd6a00"),
                    (1001003, "102a6d2656061a05747f00e150f12e3c6e60bc4c528b3352e6c498bd31a58f5a"),
                    (1001004, "81033770e7eab939037065a95a0eff9d9bbe85c110cef4036261bbec6a13b5fd"),
                ]),
            },
        ),
    )
    adapter_names = {spec.logical_name for spec in (*enriched, *additional)}
    option_a = tuple(
        spec for spec in OPTION_A_ANCHOR_SPECS if spec.logical_name not in adapter_names
    )
    return _validate_unique_anchor_specs(
        tuple(_baseline_policy(s) for s in (*enriched, *additional))
        + option_a + _wave1_specs() + _wave2_specs(),
        stage="anchor_resolution",
    )


MASTER_ADAPTER_ANCHOR_SPECS: tuple[TableAnchorSpec, ...] = _build_master_adapter_anchor_specs()


__all__ = ["MASTER_ADAPTER_ANCHOR_SPECS"]

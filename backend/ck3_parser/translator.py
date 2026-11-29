"""Translate CK3 Clausewitz triggers & effects into structured Chinese UI trees."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .clausewitz import Node, parse_text, resolve_local_vars
from .localization import LocalizationStore


OP_ZH = {
    "=": "为",
    "!=": "不为",
    ">": "大于",
    ">=": "至少",
    "<": "小于",
    "<=": "至多",
    "?=": "存在且为",
}

TIER_ZH = {
    "tier_barony": "男爵领",
    "tier_county": "伯爵领",
    "tier_duchy": "公国",
    "tier_kingdom": "王国",
    "tier_empire": "帝国",
    "tier_hegemony": "霸权",
}

DLC_ZH_FALLBACK = {
    "royal_court": "皇家宫廷 (EP1)",
    "tours_and_tournaments": "锦标赛与巡游 (EP2)",
    "roads_to_power": "权力之路 (EP3)",
    "landless_playable": "权力之路：无地冒险者 (EP3)",
    "admin_gov": "权力之路：行政制 (EP3)",
    "all_under_heaven": "溥天之下 (EP4)",
    "khans_of_the_steppe": "草原可汗 (MPO)",
    "coronations": "加冕礼 (ACH)",
    "northern_lords": "北方领主 (FP1)",
    "the_fate_of_iberia": "伊比利亚的命运 (FP2)",
    "legacy_of_persia": "波斯的遗产 (FP3)",
    "legends_of_the_dead": "亡者传奇 (CE1)",
    "legends": "亡者传奇 (CE1)",
    "wards_and_wardens": "监护与教养 (BP2)",
    "wandering_nobles": "游历贵族 (BP3)",
    "friends_and_foes": "挚友与宿敌 (BP1)",
    "garments_of_the_hre": "神圣罗马帝国服饰",
    "diverge_culture": "皇家宫廷：文化分流",
    "hybridize_culture": "皇家宫廷：文化融合",
    "merchant_republics": "商业共和国",
    "republics": "共和国",
}

SIMPLE_BOOL_TRIGGERS = {
    "is_adult": ("已成年", "未成年"),
    "is_available_adult": ("为可行动的成年角色", "非可行动成年角色"),
    "is_available_at_peace_adult": ("为和平且可行动的成年角色", "处于战争或不可行动"),
    "is_available_healthy_adult": ("为健康且可行动的成年角色", "非健康可行动成年角色"),
    "is_available": ("当前可自由行动（未被囚禁/无能力等）", "当前不可行动"),
    "is_available_at_peace": ("当前处于和平且可自由行动", "非和平或不可行动"),
    "is_at_war": ("正在进行战争", "处于和平状态"),
    "is_landed": ("拥有封地（有地统治者）", "无地角色"),
    "is_landless_adventurer": ("为无地冒险者", "非无地冒险者"),
    "is_playable_character": ("为可游玩角色", "非可游玩角色"),
    "is_independent_ruler": ("为独立统治者", "非独立统治者"),
    "is_ruler": ("为统治者", "非统治者"),
    "is_ai": ("由 AI 控制", "由玩家控制"),
    "is_imprisoned": ("被囚禁", "未被囚禁"),
    "is_alive": ("存活", "已死亡"),
    "is_married": ("已婚", "未婚"),
    "is_female": ("为女性", "为男性"),
    "is_male": ("为男性", "为女性"),
    "is_clergy": ("为神职人员", "非神职人员"),
    "is_head_of_faith": ("为宗教领袖", "非宗教领袖"),
    "is_house_head": ("为家族族长", "非家族族长"),
    "is_dynast": ("为宗族族长", "非宗族族长"),
    "is_physically_able_adult": ("为身体健全的成年角色", "非身体健全成年角色"),
    "is_capable_adult": ("为心智健全的成年角色", "非心智健全成年角色"),
    "is_commanding_army": ("正在统率军队", "未统率军队"),
    "is_travelling": ("正在旅行中", "未在旅行"),
    "is_in_an_activity": ("正在参加活动中", "未在参加活动"),
    "is_lowborn": ("出身卑微", "出身贵族"),
    "is_at_home": ("位于领地内（未外出）", "正外出不在领地"),
    "has_royal_court": ("拥有皇家宫廷", "无皇家宫廷"),
    "has_bp2_dlc_trigger": ("拥有 DLC《监护与教养》", "未拥有《监护与教养》"),
    "has_bp3_dlc_trigger": ("拥有 DLC《游历贵族》", "未拥有《游历贵族》"),
    "has_ep1_dlc_trigger": ("拥有 DLC《皇家宫廷》", "未拥有《皇家宫廷》"),
    "has_ep2_dlc_trigger": ("拥有 DLC《锦标赛与巡游》", "未拥有《锦标赛与巡游》"),
    "has_ep3_dlc_trigger": ("拥有 DLC《权力之路》", "未拥有《权力之路》"),
    "has_ep4_dlc_trigger": ("拥有 DLC《溥天之下》", "未拥有《溥天之下》"),
    "has_fp1_dlc_trigger": ("拥有 DLC《北方领主》", "未拥有《北方领主》"),
    "has_fp2_dlc_trigger": ("拥有 DLC《伊比利亚的命运》", "未拥有《伊比利亚的命运》"),
    "has_fp3_dlc_trigger": ("拥有 DLC《波斯的遗产》", "未拥有《波斯的遗产》"),
    "has_ce1_dlc_trigger": ("拥有 DLC《亡者传奇》", "未拥有《亡者传奇》"),
    "has_mpo_dlc_trigger": ("拥有 DLC《草原可汗》", "未拥有《草原可汗》"),
    "has_ach_dlc_trigger": ("拥有 DLC《加冕礼》", "未拥有《加冕礼》"),
    "has_tgp_dlc_trigger": ("拥有 DLC《溥天之下》", "未拥有《溥天之下》"),
    "is_tributary": ("为朝贡国", "非朝贡国"),
    "is_suzerain": ("为宗主国", "非宗主国"),
}

NUMERIC_TRIGGERS = {
    "gold": "金钱",
    "prestige": "威望",
    "prestige_level": "威望等级",
    "piety": "虔诚",
    "piety_level": "奉献等级",
    "age": "年龄",
    "dread": "恐惧值",
    "stress": "压力值",
    "stress_level": "压力等级",
    "diplomacy": "外交",
    "martial": "军事",
    "stewardship": "管理",
    "intrigue": "谋略",
    "learning": "学识",
    "prowess": "勇武",
    "realm_size": "领地规模（伯爵领数）",
    "sub_realm_size": "直属领地规模",
    "domain_size": "直辖领地数",
    "domain_limit": "直辖上限",
    "legitimacy_level": "正统性等级",
    "influence": "影响力",
    "influence_level": "影响力等级",
    "merit": "功绩",
    "merit_level": "功绩等级",
    "herd": "畜群",
    "provisions": "补给",
    "treasury": "国库",
    "development_level": "发展度",
    "county_control": "控制度",
    "dynasty_prestige": "宗族威望",
    "dynasty_prestige_level": "宗族光辉等级",
    "court_grandeur_current_level": "宫廷显赫等级",
    "num_of_known_languages": "掌握语言数",
    "years_from_game_start": "距开局年数",
    "current_year": "当前年份",
}

NUMERIC_EFFECTS = {
    "add_gold": "金钱",
    "remove_short_term_gold": "消耗短期金钱",
    "add_prestige": "威望",
    "add_prestige_experience": "名望等级经验",
    "add_piety": "虔诚",
    "add_piety_experience": "奉献等级经验",
    "add_dread": "恐惧",
    "add_stress": "压力",
    "add_legitimacy": "正统性",
    "add_influence": "影响力",
    "add_merit": "功绩",
    "add_herd": "畜群",
    "add_provisions": "补给",
    "add_treasury": "国库",
    "add_tyranny": "暴政",
    "add_diplomacy_skill": "外交属性",
    "add_martial_skill": "军事属性",
    "add_stewardship_skill": "管理属性",
    "add_intrigue_skill": "谋略属性",
    "add_learning_skill": "学识属性",
    "add_prowess_skill": "勇武属性",
    "add_diplomacy_lifestyle_xp": "外交生活方式经验",
    "add_martial_lifestyle_xp": "军事生活方式经验",
    "add_stewardship_lifestyle_xp": "管理生活方式经验",
    "add_intrigue_lifestyle_xp": "谋略生活方式经验",
    "add_learning_lifestyle_xp": "学识生活方式经验",
    "add_diplomacy_lifestyle_perk_points": "外交技能点",
    "add_martial_lifestyle_perk_points": "军事技能点",
    "add_stewardship_lifestyle_perk_points": "管理技能点",
    "add_intrigue_lifestyle_perk_points": "谋略技能点",
    "add_learning_lifestyle_perk_points": "学识技能点",
    "add_dynasty_prestige": "宗族威望",
    "change_development_level": "发展度",
    "change_county_control": "伯爵领控制度",
    "add_court_grandeur": "宫廷显赫度",
}

SCOPE_ZH = {
    "root": "主角",
    "this": "当前角色",
    "liege": "领主",
    "top_liege": "最高领主",
    "capital_province": "首都地产",
    "capital_county": "首都伯爵领",
    "primary_title": "主头衔",
    "culture": "当前文化",
    "faith": "当前信仰",
    "religion": "当前宗教",
    "house": "当前家族",
    "root.house": "主角家族",
    "dynasty": "当前宗族",
    "root.dynasty": "主角宗族",
    "root.faith": "主角信仰",
    "root.culture": "主角文化",
    "cp:councillor_court_chaplain": "宫廷祭司/宗教顾问",
    "cp:councillor_chancellor": "掌玺大臣",
    "cp:councillor_steward": "财政总管",
    "cp:councillor_marshal": "军事统帅",
    "cp:councillor_spymaster": "间谍首脑",
    "domicile": "营地/宅邸",
    "primary_spouse": "主配偶",
    "primary_heir": "主继承人",
    "any_held_title": "任意持有头衔",
    "any_sub_realm_county": "领地内任意伯爵领",
    "any_directly_owned_province": "任意直辖地产",
    "any_vassal": "任意封臣",
    "any_vassal_or_below": "任意封臣或下级封臣",
    "any_courtier": "任意廷臣",
    "any_child": "任意子女",
    "any_spouse": "任意配偶",
    "any_realm_province": "领地内任意地产",
    "every_held_title": "所有持有头衔",
    "every_vassal": "所有封臣",
    "every_vassal_or_below": "所有封臣及下级封臣",
    "every_sub_realm_county": "领地内所有伯爵领",
    "every_player": "所有玩家",
    "every_ruler": "所有统治者",
    "every_close_family_member": "所有近亲",
    "every_house_member": "所有家族成员",
    "every_dynasty_member": "所有宗族成员",
    "random_vassal": "随机一名封臣",
    "random_courtier": "随机一名廷臣",
    "random_sub_realm_county": "随机一个领地伯爵领",
}


class ScriptRegistry:
    """Indexes scripted_triggers, scripted_effects, and script_values for expansion."""

    def __init__(self) -> None:
        self.scripted_triggers: Dict[str, Tuple[Node, Dict[str, str]]] = {}
        self.scripted_effects: Dict[str, Tuple[Node, Dict[str, str]]] = {}
        self.script_values: Dict[str, str] = {}

    def load(self, game_dir: Path, mod_dirs: Optional[List[Path]] = None) -> None:
        roots = [game_dir]
        if mod_dirs:
            roots.extend(mod_dirs)

        for root in roots:
            self._load_folder(root / "common" / "scripted_triggers", self.scripted_triggers)
            self._load_folder(root / "common" / "scripted_effects", self.scripted_effects)
            self._load_script_values(root / "common" / "script_values")

    def _load_folder(self, folder: Path, target: Dict[str, Tuple[Node, Dict[str, str]]]) -> None:
        if not folder.exists():
            return
        for p in sorted(folder.rglob("*.txt")):
            try:
                text = p.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            ast = parse_text(text)
            lvars = resolve_local_vars(ast)
            for child in ast.children:
                if child.key and not child.key.startswith("@") and child.is_block:
                    target[child.key] = (child, lvars)

    def _load_script_values(self, folder: Path) -> None:
        if not folder.exists():
            return
        for p in sorted(folder.rglob("*.txt")):
            try:
                text = p.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            ast = parse_text(text)
            for child in ast.children:
                if child.key:
                    if isinstance(child.value, str):
                        self.script_values[child.key] = child.value
                    elif child.is_block and not child.key.startswith("@"):
                        v = child.get_str("value")
                        if v:
                            self.script_values[child.key] = v


@dataclass
class TranslationContext:
    loc: LocalizationStore
    scripts: ScriptRegistry
    local_vars: Dict[str, str] = field(default_factory=dict)
    max_expand_depth: int = 2
    referenced_events: List[str] = field(default_factory=list)
    referenced_dlcs: Set[str] = field(default_factory=set)
    referenced_entities: Dict[str, Set[str]] = field(
        default_factory=lambda: {
            "titles": set(),
            "traits": set(),
            "cultures": set(),
            "faiths": set(),
            "regions": set(),
            "modifiers": set(),
            "governments": set(),
        }
    )

    def add_event(self, event_id: str) -> None:
        if event_id and "." in event_id and event_id not in self.referenced_events:
            self.referenced_events.append(event_id)

    def resolve_val(self, val: str) -> str:
        if not isinstance(val, str):
            return str(val)
        if val.startswith("@") and val in self.local_vars:
            return self.local_vars[val]
        return val


def _format_num(val: str, ctx: TranslationContext) -> str:
    v = ctx.resolve_val(val)
    if v in ctx.scripts.script_values:
        resolved = ctx.scripts.script_values[v]
        if resolved != v:
            return f"{resolved} ({v})"
    loc_v = ctx.loc.raw(v, "zh")
    if loc_v and len(loc_v) < 24:
        return ctx.loc.resolve_text(loc_v, "zh")
    return v


def _collect_events_in_node(
    node: Node,
    ctx: TranslationContext,
    seen_effects: Optional[Set[str]] = None,
    depth: int = 0,
) -> None:
    """Recursively find every `trigger_event` inside a block, including inside scripted_effects."""
    if seen_effects is None:
        seen_effects = set()
    if depth > 4:
        return

    for child in node.children:
        k = child.key
        if not k:
            continue
        if k == "trigger_event":
            if isinstance(child.value, str):
                ctx.add_event(child.value)
            elif child.is_block:
                eid = child.get_str("id")
                if eid:
                    ctx.add_event(eid)
                # Sometimes `trigger_event = { on_action = ... }` — ignore non-event IDs
        elif k in ctx.scripts.scripted_effects and k not in seen_effects:
            seen_effects.add(k)
            eff_node, _ = ctx.scripts.scripted_effects[k]
            _collect_events_in_node(eff_node, ctx, seen_effects, depth + 1)
        elif child.is_block:
            _collect_events_in_node(child, ctx, seen_effects, depth)


def _format_duration(block: Node, ctx: TranslationContext) -> str:
    parts = []
    for unit, label in (("years", "年"), ("months", "个月"), ("days", "天"), ("weeks", "周")):
        v = block.get_str(unit)
        if v:
            parts.append(f"{_format_num(v, ctx)}{label}")
    return " ".join(parts)


def _translate_trigger_node(
    node: Node,
    ctx: TranslationContext,
    depth: int = 0,
    seen_scripts: Optional[Set[str]] = None,
) -> Optional[Dict[str, Any]]:
    if seen_scripts is None:
        seen_scripts = set()

    k = node.key
    op = node.op or "="
    val = node.value

    if not k:
        return None

    # Ignore internal noise
    if k in ("save_temporary_scope_as", "save_temporary_scope_value_as", "debug_only"):
        return None

    # 1. Custom tooltip / custom description (Paradox's official human-readable summary!)
    if k in ("custom_tooltip", "custom_description") and node.is_block:
        txt_key = node.get_str("text")
        if txt_key:
            zh = ctx.loc.get(txt_key, "zh")
            # Still scan inner nodes for DLC/entity metadata
            inner_children: List[Dict[str, Any]] = []
            for c in node.children:
                if c.key not in ("text", "subject", "object", "value"):
                    t = _translate_trigger_node(c, ctx, depth, seen_scripts)
                    if t:
                        inner_children.append(t)
            item: Dict[str, Any] = {"text": zh, "kind": "tooltip"}
            if inner_children:
                item["children"] = inner_children
            return item

    # 2. Logical combinators
    if k in ("AND", "OR", "NOT", "NOR", "NAND", "trigger_if", "trigger_else_if", "trigger_else", "calc_true_if") and node.is_block:
        label_map = {
            "AND": "满足以下全部条件：",
            "OR": "满足以下任一条件：",
            "NOT": "不满足以下条件：",
            "NOR": "均不满足以下条件：",
            "NAND": "不同时满足以下条件：",
            "trigger_if": "若满足条件：",
            "trigger_else_if": "否则若满足条件：",
            "trigger_else": "否则：",
            "calc_true_if": f"至少满足 {_format_num(node.get_str('amount', '1') or '1', ctx)} 项条件：",
        }
        children = []
        for c in node.children:
            if k == "calc_true_if" and c.key == "amount":
                continue
            t = _translate_trigger_node(c, ctx, depth, seen_scripts)
            if t:
                children.append(t)
        if not children:
            return None
        # Flatten single-child NOT for cleaner reading
        if k == "NOT" and len(children) == 1 and not children[0].get("children"):
            return {"text": f"非：{children[0]['text']}", "kind": "cond"}
        return {"text": label_map[k], "kind": "group", "children": children}

    # 3. DLC triggers
    if k == "has_dlc_feature" and isinstance(val, str):
        ctx.referenced_dlcs.add(val)
        name = ctx.loc.entity_name(val, "dlc")
        if name == val and val in DLC_ZH_FALLBACK:
            name = DLC_ZH_FALLBACK[val]
        return {"text": f"需要 DLC 特性：{name}", "kind": "dlc"}

    if k in SIMPLE_BOOL_TRIGGERS and isinstance(val, str):
        if k.startswith("has_") and k.endswith("_dlc_trigger"):
            dlc_code = k[len("has_"):-len("_dlc_trigger")]
            ctx.referenced_dlcs.add(dlc_code)
        yes_txt, no_txt = SIMPLE_BOOL_TRIGGERS[k]
        return {"text": yes_txt if val == "yes" else no_txt, "kind": "cond"}

    # 4. Specific common CK3 triggers
    if k == "exists" and isinstance(val, str):
        label = SCOPE_ZH.get(val, ctx.loc.entity_name(val))
        return {"text": f"存在：{label}", "kind": "cond"}

    if k == "rule_title_creation_imperial_power_projection_title_creation_trigger" and isinstance(val, str):
        return {"text": "满足游戏规则对创建帝国/霸权的信仰与威权要求", "kind": "cond"}

    if k == "top_liege" and isinstance(val, str):
        if val in ("this", "root"):
            return {"text": "为独立统治者（无上级领主）" if op == "=" else "非独立统治者", "kind": "cond"}

    if k == "highest_held_title_tier" and isinstance(val, str):
        tname = TIER_ZH.get(val, val)
        return {"text": f"最高头衔等级 {OP_ZH.get(op, op)} {tname}", "kind": "cond"}

    if k in ("has_title", "completely_controls", "completely_controls_region") and isinstance(val, str):
        if k == "completely_controls_region":
            rname = ctx.loc.entity_name(val, "region")
            ctx.referenced_entities["regions"].add(rname)
            return {"text": f"完全控制地理区域：{rname}", "kind": "cond"}
        tname = ctx.loc.entity_name(val, "title")
        ctx.referenced_entities["titles"].add(tname)
        verb = "持有头衔" if k == "has_title" else "完全控制"
        return {"text": f"{verb}：{tname}", "kind": "cond"}

    if k == "geographical_region" and isinstance(val, str):
        rname = ctx.loc.entity_name(val, "region")
        ctx.referenced_entities["regions"].add(rname)
        return {"text": f"位于地理区域：{rname}", "kind": "cond"}

    if k == "has_trait" and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "trait")
        ctx.referenced_entities["traits"].add(tname)
        return {"text": f"拥有特质：{tname}", "kind": "cond"}

    if k in ("has_culture", "culture") and isinstance(val, str):
        cname = ctx.loc.entity_name(val, "culture")
        ctx.referenced_entities["cultures"].add(cname)
        return {"text": f"文化 {OP_ZH.get(op, op)} {cname}", "kind": "cond"}

    if k == "has_cultural_pillar" and isinstance(val, str):
        hname = ctx.loc.entity_name(val, "heritage")
        ctx.referenced_entities["cultures"].add(hname)
        return {"text": f"拥有文化支柱/传承：{hname}", "kind": "cond"}

    if k == "has_cultural_tradition" and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "tradition")
        ctx.referenced_entities["cultures"].add(tname)
        return {"text": f"拥有文化传统：{tname}", "kind": "cond"}

    if k == "has_innovation" and isinstance(val, str):
        iname = ctx.loc.entity_name(val, "innovation")
        return {"text": f"已解锁文化革新：{iname}", "kind": "cond"}

    if k == "has_cultural_era_or_later" and isinstance(val, str):
        ename = ctx.loc.entity_name(val)
        return {"text": f"文化时代至少达到：{ename}", "kind": "cond"}

    if k in ("has_faith", "faith", "has_religion", "religion") and isinstance(val, str):
        fname = ctx.loc.entity_name(val, "faith")
        ctx.referenced_entities["faiths"].add(fname)
        label = "信仰" if "faith" in k else "宗教"
        return {"text": f"{label} {OP_ZH.get(op, op)} {fname}", "kind": "cond"}

    if k == "has_doctrine" and isinstance(val, str):
        dname = ctx.loc.entity_name(val)
        return {"text": f"信仰包含教义/教规：{dname}", "kind": "cond"}

    if k == "has_government" and isinstance(val, str):
        gname = ctx.loc.entity_name(val, "government")
        ctx.referenced_entities["governments"].add(gname)
        return {"text": f"政体为：{gname}", "kind": "cond"}

    if k == "government_has_flag" and isinstance(val, str):
        return {"text": f"政体具有特性标记：{ctx.loc.entity_name(val)}", "kind": "cond"}

    if k == "has_character_modifier" and isinstance(val, str):
        mname = ctx.loc.entity_name(val, "modifier")
        ctx.referenced_entities["modifiers"].add(mname)
        return {"text": f"拥有角色修正：{mname}", "kind": "cond"}

    if k == "has_perk" and isinstance(val, str):
        return {"text": f"已习得生活方式技能：{ctx.loc.entity_name(val)}", "kind": "cond"}

    if k == "has_lifestyle" and isinstance(val, str):
        return {"text": f"当前生活方式为：{ctx.loc.entity_name(val)}", "kind": "cond"}

    if k == "has_nickname" and isinstance(val, str):
        return {"text": f"拥有绰号：{ctx.loc.entity_name(val, 'nickname')}", "kind": "cond"}

    if k == "is_target_in_global_variable_list" and node.is_block:
        vname = node.get_str("name", "")
        if vname == "unavailable_unique_decisions":
            return {"text": "全局唯一决议（已被执行过）", "kind": "cond"}
        target = node.get_str("target", "")
        return {"text": f"全局变量 {vname} 包含 {target}", "kind": "cond"}

    if k in ("has_character_flag", "has_global_variable", "has_variable") and isinstance(val, str):
        label_map = {
            "has_character_flag": "角色标记",
            "has_global_variable": "全局变量",
            "has_variable": "变量",
        }
        return {"text": f"已设置{label_map[k]}：{val}", "kind": "cond"}

    if k in NUMERIC_TRIGGERS and isinstance(val, str):
        return {"text": f"{NUMERIC_TRIGGERS[k]} {OP_ZH.get(op, op)} {_format_num(val, ctx)}", "kind": "cond"}

    # 5. Scripted trigger expansion (skip oversized helper blocks to keep UI crisp)
    if k in ctx.scripts.scripted_triggers and depth < ctx.max_expand_depth and k not in seen_scripts:
        trig_node, trig_vars = ctx.scripts.scripted_triggers[k]
        if isinstance(val, str) and val in ("yes", "no"):
            if len(trig_node.children) > 25:
                prefix = "满足复合条件" if val == "yes" else "不满足复合条件"
                return {"text": f"{prefix}：{k}（较长脚本，详见下方原始脚本）", "kind": "cond"}
            next_seen = seen_scripts | {k}
            old_vars = ctx.local_vars
            ctx.local_vars = {**old_vars, **trig_vars}
            try:
                children = []
                for c in trig_node.children:
                    t = _translate_trigger_node(c, ctx, depth + 1, next_seen)
                    if t:
                        children.append(t)
                    if len(children) >= 25:
                        children.append({"text": "…（更多细节见下方原始脚本）", "kind": "raw"})
                        break
            finally:
                ctx.local_vars = old_vars
            if children:
                if val == "no":
                    return {"text": f"不满足【{k}】：", "kind": "group", "children": children}
                if len(children) == 1:
                    return children[0]
                return {"text": f"满足条件组（{k}）：", "kind": "group", "children": children}

    # 6. Scope blocks (`culture ?= { ... }`, `any_held_title = { ... }`, `title:k_france = { ... }`)
    if node.is_block:
        scope_label = SCOPE_ZH.get(k)
        if not scope_label:
            if k.startswith("title:"):
                tname = ctx.loc.entity_name(k, "title")
                ctx.referenced_entities["titles"].add(tname)
                scope_label = f"头衔【{tname}】"
            elif k.startswith("faith:"):
                fname = ctx.loc.entity_name(k, "faith")
                ctx.referenced_entities["faiths"].add(fname)
                scope_label = f"信仰【{fname}】"
            elif k.startswith("culture:"):
                cname = ctx.loc.entity_name(k, "culture")
                ctx.referenced_entities["cultures"].add(cname)
                scope_label = f"文化【{cname}】"
            elif k.startswith("scope:"):
                scope_label = f"作用域 {k[6:]}"
            elif k == "limit":
                scope_label = "筛选条件"
            else:
                scope_label = k

        children = []
        for c in node.children:
            t = _translate_trigger_node(c, ctx, depth, seen_scripts)
            if t:
                children.append(t)
        if not children:
            return None
        clean_scope = scope_label.rstrip("：:")
        if len(children) == 1 and not children[0].get("children") and clean_scope in ("当前文化", "当前信仰", "首都地产", "首都伯爵领", "主头衔"):
            return {"text": f"{clean_scope}：{children[0]['text']}", "kind": "cond"}
        return {"text": f"{clean_scope}：", "kind": "group", "children": children}

    # 7. Generic fallback
    if isinstance(val, str):
        v_disp = ctx.resolve_val(val)
        return {"text": f"{k} {op} {v_disp}", "kind": "raw"}
    return None


def _translate_effect_node(
    node: Node,
    ctx: TranslationContext,
    depth: int = 0,
    seen_scripts: Optional[Set[str]] = None,
) -> Optional[Dict[str, Any]]:
    if seen_scripts is None:
        seen_scripts = set()

    k = node.key
    op = node.op or "="
    val = node.value

    if not k:
        return None

    # Ignore purely technical bookkeeping
    if k in (
        "save_scope_as",
        "save_scope_value_as",
        "save_temporary_scope_as",
        "save_temporary_scope_value_as",
        "play_music_cue",
        "add_achievement_global_variable_effect",
        "add_achievement_flag_effect",
    ):
        return None

    # 1. Triggered Event (Highlight & link!)
    if k == "trigger_event":
        eid = None
        delay = ""
        if isinstance(val, str):
            eid = val
        elif node.is_block:
            eid = node.get_str("id")
            delay = _format_duration(node, ctx)
            if not eid:
                oa = node.get_str("on_action")
                if oa:
                    return {"text": f"触发联动动作（on_action）：{oa}", "kind": "effect"}
        if eid:
            ctx.add_event(eid)
            suffix = f"（延迟 {delay}）" if delay else ""
            return {"text": f"触发事件：{eid}{suffix}", "kind": "event", "event_id": eid}
        return None

    # 2. Custom tooltip
    if k == "custom_tooltip":
        if isinstance(val, str):
            return {"text": ctx.loc.get(val, "zh"), "kind": "tooltip"}
        if node.is_block:
            txt_key = node.get_str("text")
            if txt_key:
                return {"text": ctx.loc.get(txt_key, "zh"), "kind": "tooltip"}

    # 3. `show_as_tooltip` (Player-facing preview of what happens)
    if k == "show_as_tooltip" and node.is_block:
        children = []
        for c in node.children:
            t = _translate_effect_node(c, ctx, depth, seen_scripts)
            if t:
                children.append(t)
        if not children:
            return None
        return {"text": "预期效果预览：", "kind": "tooltip", "children": children}

    # 4. `hidden_effect`
    if k == "hidden_effect" and node.is_block:
        # Always scan for events inside hidden_effect!
        _collect_events_in_node(node, ctx)
        children = []
        for c in node.children:
            t = _translate_effect_node(c, ctx, depth, seen_scripts)
            if t:
                children.append(t)
        if not children:
            return None
        return {"text": "隐藏效果：", "kind": "hidden", "children": children}

    # 5. Control flow
    if k in ("if", "else_if", "else") and node.is_block:
        limit_node = node.get("limit")
        conds = []
        effects = []
        if limit_node and limit_node.is_block:
            for c in limit_node.children:
                t = _translate_trigger_node(c, ctx, depth)
                if t:
                    conds.append(t)
        for c in node.children:
            if c.key == "limit":
                continue
            t = _translate_effect_node(c, ctx, depth, seen_scripts)
            if t:
                effects.append(t)
        if not effects:
            return None
        prefix = {"if": "如果", "else_if": "否则如果", "else": "否则"}[k]
        if conds:
            cond_summary = " 且 ".join(c["text"] for c in conds[:3])
            if len(conds) > 3:
                cond_summary += " 等"
            return {"text": f"{prefix}【{cond_summary}】：", "kind": "group", "children": effects}
        return {"text": f"{prefix}：", "kind": "group", "children": effects}

    if k in ("random_list", "random") and node.is_block:
        children = []
        for c in node.children:
            if c.key == "chance" and isinstance(c.value, str):
                continue
            if c.is_block:
                sub = []
                for sc in c.children:
                    if sc.key in ("modifier", "compare_modifier", "opinion_modifier"):
                        continue
                    t = _translate_effect_node(sc, ctx, depth, seen_scripts)
                    if t:
                        sub.append(t)
                if sub:
                    weight = f"权重 {c.key}" if c.key else "随机分支"
                    children.append({"text": f"{weight}：", "kind": "group", "children": sub})
        if not children:
            return None
        chance = node.get_str("chance")
        title = f"有 {chance}% 概率触发：" if k == "random" and chance else "随机触发以下分支之一："
        return {"text": title, "kind": "group", "children": children}

    # 6. Numeric resource effects
    if k in NUMERIC_EFFECTS and isinstance(val, str):
        num = _format_num(val, ctx)
        label = NUMERIC_EFFECTS[k]
        if k == "remove_short_term_gold":
            return {"text": f"扣除 {num} 金钱", "kind": "effect"}
        prefix = "获得" if not num.startswith("-") else "变化"
        return {"text": f"{prefix} {label}：{num}", "kind": "effect"}

    # 7. Common CK3 Gameplay Effects
    if k == "add_trait" and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "trait")
        ctx.referenced_entities["traits"].add(tname)
        return {"text": f"获得特质：{tname}", "kind": "effect"}

    if k == "remove_trait" and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "trait")
        ctx.referenced_entities["traits"].add(tname)
        return {"text": f"移除特质：{tname}", "kind": "effect"}

    if k in ("add_character_modifier", "add_county_modifier", "add_house_modifier", "add_dynasty_modifier"):
        scope_map = {
            "add_character_modifier": "角色修正",
            "add_county_modifier": "伯爵领修正",
            "add_house_modifier": "家族修正",
            "add_dynasty_modifier": "宗族修正",
        }
        if isinstance(val, str):
            mname = ctx.loc.entity_name(val, "modifier")
            ctx.referenced_entities["modifiers"].add(mname)
            return {"text": f"获得{scope_map[k]}：{mname}", "kind": "effect"}
        if node.is_block:
            mod_id = node.get_str("modifier")
            if mod_id:
                mname = ctx.loc.entity_name(mod_id, "modifier")
                ctx.referenced_entities["modifiers"].add(mname)
                dur = _format_duration(node, ctx)
                dur_str = f"（持续 {dur}）" if dur else "（永久）"
                return {"text": f"获得{scope_map[k]}：{mname}{dur_str}", "kind": "effect"}

    if k == "add_realm_law" and isinstance(val, str):
        return {"text": f"颁布领地法律：{ctx.loc.entity_name(val)}", "kind": "effect"}

    if k in ("stress_impact", "stress_and_fulfillment_impact") and node.is_block:
        parts = []
        for c in node.children:
            if c.key and isinstance(c.value, str):
                tname = "基础" if c.key == "base" else ctx.loc.entity_name(c.key, "trait")
                amt = _format_num(c.value, ctx)
                parts.append(f"{tname} ({amt})")
        if parts:
            return {"text": f"压力影响：{', '.join(parts)}", "kind": "effect"}
        return None

    if k == "create_legend_seed" and node.is_block:
        ltype = node.get_str("type", "")
        qual = node.get_str("quality", "")
        chron = node.get_str("chronicle", "")
        return {"text": f"获得传奇种子：{ctx.loc.entity_name(chron) if chron else ltype}（{ctx.loc.entity_name(qual) if qual else '传奇'}）", "kind": "effect"}

    if k == "create_character_memory" and node.is_block:
        mtype = node.get_str("type", "")
        return {"text": f"记录角色回忆：{ctx.loc.entity_name(mtype) if mtype else '特殊回忆'}", "kind": "info"}

    if k == "give_nickname" and isinstance(val, str):
        nname = ctx.loc.entity_name(val, "nickname")
        return {"text": f"获得绰号：「{nname}」", "kind": "effect"}

    if k == "change_government" and isinstance(val, str):
        gname = ctx.loc.entity_name(val, "government")
        ctx.referenced_entities["governments"].add(gname)
        return {"text": f"变更政体为：{gname}", "kind": "effect"}

    if k == "set_culture" and isinstance(val, str):
        cname = ctx.loc.entity_name(val, "culture")
        ctx.referenced_entities["cultures"].add(cname)
        return {"text": f"转变文化为：{cname}", "kind": "effect"}

    if k == "set_character_faith" and isinstance(val, str):
        fname = ctx.loc.entity_name(val, "faith")
        ctx.referenced_entities["faiths"].add(fname)
        return {"text": f"改信信仰：{fname}", "kind": "effect"}

    if k in ("add_pressed_claim", "add_unpressed_claim") and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "title")
        ctx.referenced_entities["titles"].add(tname)
        ctype = "强宣称" if k == "add_pressed_claim" else "弱宣称"
        return {"text": f"获得头衔{ctype}：{tname}", "kind": "effect"}

    if k == "get_title" and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "title")
        ctx.referenced_entities["titles"].add(tname)
        return {"text": f"获得头衔：{tname}", "kind": "effect"}

    if k == "destroy_title" and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "title")
        ctx.referenced_entities["titles"].add(tname)
        return {"text": f"销毁头衔：{tname}", "kind": "effect"}

    if k == "set_de_jure_liege_title" and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "title")
        ctx.referenced_entities["titles"].add(tname)
        return {"text": f"将法理归属变更至：{tname}", "kind": "effect"}

    if k == "add_innovation" and isinstance(val, str):
        iname = ctx.loc.entity_name(val, "innovation")
        return {"text": f"解锁文化革新：{iname}", "kind": "effect"}

    if k == "add_culture_tradition" and isinstance(val, str):
        tname = ctx.loc.entity_name(val, "tradition")
        return {"text": f"获得文化传统：{tname}", "kind": "effect"}

    if k == "add_perk" and isinstance(val, str):
        return {"text": f"获得技能：{ctx.loc.entity_name(val)}", "kind": "effect"}

    if k == "add_opinion" and node.is_block:
        mod = node.get_str("modifier", "")
        target = node.get_str("target", "")
        mname = ctx.loc.entity_name(mod, "modifier") if mod else "好感修正"
        return {"text": f"增加好感修正：{mname}（目标：{target}）", "kind": "effect"}

    if k == "add_to_global_variable_list" and node.is_block:
        if node.get_str("name") == "unavailable_unique_decisions":
            return {"text": "标记为已完成（全局仅可执行一次）", "kind": "info"}

    if k in ("add_character_flag", "set_global_variable", "set_variable"):
        return None  # Usually internal state tracking

    if k == "send_interface_toast" and node.is_block:
        title_k = node.get_str("title")
        children = []
        for c in node.children:
            if c.key not in ("title", "type", "left_icon", "right_icon"):
                t = _translate_effect_node(c, ctx, depth, seen_scripts)
                if t:
                    children.append(t)
        t_text = ctx.loc.get(title_k, "zh") if title_k else "界面通知"
        if children:
            return {"text": f"通知【{t_text}】：", "kind": "group", "children": children}
        return {"text": f"弹出通知：{t_text}", "kind": "info"}

    if k == "send_interface_message" and node.is_block:
        title_k = node.get_str("title")
        t_text = ctx.loc.get(title_k, "zh") if title_k else "消息通知"
        return {"text": f"发送消息：{t_text}", "kind": "info"}

    # 8. Scripted effect expansion (always collect events first, cap huge visual subtrees)
    if k in ctx.scripts.scripted_effects and depth < ctx.max_expand_depth and k not in seen_scripts:
        eff_node, eff_vars = ctx.scripts.scripted_effects[k]
        _collect_events_in_node(eff_node, ctx)
        if len(eff_node.children) > 25:
            return {"text": f"执行复合脚本效果：{k}（较长脚本，详见下方原始脚本）", "kind": "effect"}
        next_seen = seen_scripts | {k}
        old_vars = ctx.local_vars
        ctx.local_vars = {**old_vars, **eff_vars}
        try:
            children = []
            for c in eff_node.children:
                t = _translate_effect_node(c, ctx, depth + 1, next_seen)
                if t:
                    children.append(t)
                if len(children) >= 25:
                    children.append({"text": "…（更多细节见下方原始脚本）", "kind": "raw"})
                    break
        finally:
            ctx.local_vars = old_vars
        if children:
            return {"text": f"执行脚本效果（{k}）：", "kind": "group", "children": children}

    # 9. Scope / Iterator blocks
    if node.is_block:
        scope_label = SCOPE_ZH.get(k)
        if not scope_label:
            if k.startswith("title:"):
                tname = ctx.loc.entity_name(k, "title")
                ctx.referenced_entities["titles"].add(tname)
                scope_label = f"对头衔【{tname}】"
            elif k.startswith("scope:"):
                scope_label = f"对 {k[6:]}"
            elif k == "create_title_and_vassal_change":
                scope_label = "变更头衔与封臣归属"
            else:
                scope_label = k

        children = []
        for c in node.children:
            if c.key == "limit":
                continue
            t = _translate_effect_node(c, ctx, depth, seen_scripts)
            if t:
                children.append(t)
        if not children:
            return None
        return {"text": f"{scope_label}：", "kind": "group", "children": children}

    # Generic fallback for simple one-liners
    if isinstance(val, str):
        return {"text": f"{k} {op} {ctx.resolve_val(val)}", "kind": "raw"}
    return None


def translate_trigger_block(block: Optional[Node], ctx: TranslationContext) -> List[Dict[str, Any]]:
    if block is None or not block.is_block:
        return []
    items: List[Dict[str, Any]] = []
    for c in block.children:
        t = _translate_trigger_node(c, ctx, depth=0)
        if t:
            items.append(t)
    return items


def translate_effect_block(block: Optional[Node], ctx: TranslationContext) -> List[Dict[str, Any]]:
    if block is None or not block.is_block:
        return []
    # Always collect all reachable event IDs first (even beyond visual depth)
    _collect_events_in_node(block, ctx)
    items: List[Dict[str, Any]] = []
    for c in block.children:
        t = _translate_effect_node(c, ctx, depth=0)
        if t:
            items.append(t)
    return items

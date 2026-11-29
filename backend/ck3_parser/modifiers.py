"""Shared CK3 modifier and parameter formatter using official simp_chinese localization."""

from __future__ import annotations

from typing import Dict, List, Optional
import re

from .clausewitz import Node
from .localization import LocalizationStore
from .translator import ScriptRegistry


SKIP_MODIFIER_KEYS = {
    "name",
    "scale",
    "parameter",
    "not_parameter",
    "desc",
    "icon",
    "trigger",
    "terrain",
    "is_coastal",
    "is_riverside",
    "trade_good",
    "province_size",
    "county_holder_dynasty_perk",
    "holding",
}

PERCENT_SUFFIXES = (
    "_mult",
    "_factor",
    "_percent",
    "_chance",
    "_gain",
    "_cost",
    "_reduction",
    "_bonus",
    "_penalty",
)

EXACT_FLAT_KEYS = {
    "diplomacy",
    "martial",
    "stewardship",
    "intrigue",
    "learning",
    "prowess",
    "health",
    "fertility",
    "dread_baseline_add",
    "dread_decay_add",
    "domain_limit",
    "vassal_limit",
    "knight_limit",
    "men_at_arms_limit",
    "men_at_arms_cap",
    "monthly_income",
    "monthly_prestige",
    "monthly_piety",
    "monthly_dynasty_prestige",
    "monthly_lifestyle_xp_gain_add",
    "attraction_opinion",
    "general_opinion",
    "same_faith_opinion",
    "different_faith_opinion",
    "same_culture_opinion",
    "different_culture_opinion",
    "vassal_opinion",
    "direct_vassal_opinion",
    "independent_ruler_opinion",
    "clergy_opinion",
    "dynasty_opinion",
    "close_relative_opinion",
    "spouse_opinion",
    "liege_opinion",
    "fellow_vassal_opinion",
    "child_opinion",
    "travel_safety",
    "travel_speed",
    "travel_danger",
    "advantage",
    "defender_advantage",
    "attacker_advantage",
    "years_of_fertility",
    "life_expectancy",
    "prowess_per_piety_level",
    "prowess_per_prestige_level",
    "prowess_per_stress_level",
    "diplomacy_per_prestige_level",
    "martial_per_prestige_level",
    "stewardship_per_prestige_level",
    "intrigue_per_prestige_level",
    "learning_per_piety_level",
    "stress_gain_mult",
    "stress_loss_mult",
}

FALLBACK_MOD_LABELS = {
    "diplomacy": "外交",
    "martial": "军事",
    "stewardship": "管理",
    "intrigue": "谋略",
    "learning": "学识",
    "prowess": "勇武",
    "health": "健康",
    "fertility": "生育力",
    "domain_limit": "直辖上限",
    "vassal_limit": "封臣上限",
    "knight_limit": "骑士上限",
    "building_slots_for_host_district": "所属区划建筑槽位",
    "additional_fort_level": "额外城防等级",
    "character_capital_county_monthly_control_change_add": "首都伯爵领每月控制力增长",
    "monthly_prestige": "每月威望",
    "monthly_piety": "每月虔诚",
    "monthly_income": "每月金钱",
    "general_opinion": "全体好感",
    "vassal_opinion": "封臣好感",
    "attraction_opinion": "吸引力好感",
    "same_faith_opinion": "同信仰好感",
    "different_faith_opinion": "不同信仰好感",
    "same_culture_opinion": "同文化好感",
    "clergy_opinion": "神职人员好感",
    "dynasty_opinion": "宗族好感",
    "dread_baseline_add": "自然恐惧值",
    "life_expectancy": "预期寿命",
    "advantage": "军事优势",
}


def resolve_modifier_label(key: str, loc: LocalizationStore) -> str:
    up = key.upper()
    candidates = [
        f"MOD_{up}",
        f"MODIFIER_{up}",
        f"game_concept_{key}",
        key,
    ]
    for cand in candidates:
        val = loc.raw(cand, "zh")
        if val:
            return loc.resolve_text(val, "zh").rstrip(":： ")
    if key in FALLBACK_MOD_LABELS:
        return FALLBACK_MOD_LABELS[key]

    # Dynamic CK3 1.21 trade_good / trade_category modifiers
    m_tg = re.match(r"^(trade_(?:good|category)_[a-z0-9_]+)_(production_add|production_flat|production_mult|buy_price_mult|buy_price_add|sell_price_mult|sell_price_add)$", key)
    if m_tg:
        base_k, sfx = m_tg.group(1), m_tg.group(2)
        base_zh = loc.get(base_k, "zh")
        sfx_map = {
            "production_add": "产量",
            "production_flat": "中转产量",
            "production_mult": "产量倍率",
            "buy_price_mult": "买入价",
            "buy_price_add": "买入价",
            "sell_price_mult": "卖出价",
            "sell_price_add": "卖出价",
        }
        return f"{base_zh}{sfx_map[sfx]}"

    # Dynamic stationed MAA maintenance / stats fallback
    m_st = re.match(r"^stationed_([a-z0-9_]+)_(maintenance_low_modifier|maintenance_high_modifier|damage_mult|toughness_mult|pursuit_mult|screen_mult|control_value_add)$", key)
    if m_st:
        uk, sfx = m_st.group(1), m_st.group(2)
        u_zh = loc.get(uk, "zh")
        if u_zh == uk:
            u_zh = {
                "maa": "兵士",
                "heavy_infantry": "重步兵",
                "light_cavalry": "轻骑兵",
                "heavy_cavalry": "重骑兵",
                "archer_cavalry": "弓骑兵",
                "archers": "弓箭手",
                "pikemen": "长枪兵",
                "skirmishers": "散兵",
                "siege_weapon": "攻城武器",
                "gunpowder": "火枪兵",
                "camel_cavalry": "骆驼骑兵",
                "elephant_cavalry": "战象",
            }.get(uk, uk)
        sfx_map = {
            "maintenance_low_modifier": "未征召维护费",
            "maintenance_high_modifier": "征召维护费",
            "damage_mult": "伤害",
            "toughness_mult": "韧性",
            "pursuit_mult": "追击",
            "screen_mult": "掩护",
            "control_value_add": "控制力",
        }
        return f"驻扎{u_zh}{sfx_map[sfx]}"

    return key


def resolve_numeric_value(raw_val: str, scripts: ScriptRegistry, local_vars: Dict[str, str], depth: int = 0) -> Optional[float]:
    if depth > 25:
        return None
    v = raw_val.strip()
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        pass
    if v.startswith("@") and v in local_vars:
        return resolve_numeric_value(local_vars[v], scripts, local_vars, depth + 1)
    if not v.startswith("@") and ("@" + v) in local_vars:
        return resolve_numeric_value(local_vars["@" + v], scripts, local_vars, depth + 1)
    if v in scripts.script_values:
        nxt = scripts.script_values[v]
        if nxt != v:
            return resolve_numeric_value(nxt, scripts, local_vars, depth + 1)
    if not v.startswith("@") and ("@" + v) in scripts.script_values:
        nxt = scripts.script_values["@" + v]
        if nxt != v:
            return resolve_numeric_value(nxt, scripts, local_vars, depth + 1)
    if v.startswith("@[") and v.endswith("]"):
        inner = v[2:-1]

        def repl(m: re.Match) -> str:
            tok = m.group(0)
            rv = resolve_numeric_value(tok, scripts, local_vars, depth + 1)
            if rv is None and not tok.startswith("@"):
                rv = resolve_numeric_value("@" + tok, scripts, local_vars, depth + 1)
            return str(rv) if rv is not None else tok

        sub = re.sub(r"@?[a-zA-Z_][a-zA-Z0-9_]*", repl, inner)
        if re.fullmatch(r"[\d.\s+\-*/()]+", sub):
            try:
                return float(eval(sub, {"__builtins__": None}, {}))
            except Exception:
                return None
    return None


def format_modifier_value(key: str, raw_val: str, scripts: ScriptRegistry, local_vars: Dict[str, str]) -> str:
    v = raw_val.strip()
    if v == "yes":
        return "是"
    if v == "no":
        return "否"

    num = resolve_numeric_value(v, scripts, local_vars)
    if num is None:
        if v.startswith("@") and v in local_vars:
            v = local_vars[v]
        if v in scripts.script_values:
            v = scripts.script_values[v]
        return v

    is_pct = (
        key not in EXACT_FLAT_KEYS
        and (
            key.endswith("_mult")
            or key.endswith("_factor")
            or key.endswith("_percent")
            or key.endswith("_chance")
            or key.endswith("_low_modifier")
            or key.endswith("_high_modifier")
            or key in ("fertility", "levy_size", "garrison_size", "tax_mult", "build_gold_cost", "build_speed")
        )
    ) or key in ("stress_gain_mult", "stress_loss_mult")

    if is_pct:
        pct = num * 100.0
        sign = "+" if pct > 0 else ""
        if abs(pct - round(pct)) < 1e-6:
            return f"{sign}{int(round(pct))}%"
        return f"{sign}{pct:.2f}".rstrip("0").rstrip(".") + "%"

    sign = "+" if num > 0 else ""
    if abs(num - round(num)) < 1e-6:
        return f"{sign}{int(round(num))}"
    return f"{sign}{num:.3f}".rstrip("0").rstrip(".")


def extract_modifiers_from_block(
    block: Optional[Node],
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    local_vars: Dict[str, str],
    prefix: str = "",
) -> List[str]:
    if block is None or not block.is_block:
        return []
    out: List[str] = []
    for c in block.children:
        if not c.key or c.key in SKIP_MODIFIER_KEYS:
            continue
        if isinstance(c.value, str):
            label = resolve_modifier_label(c.key, loc)
            val_str = format_modifier_value(c.key, c.value, scripts, local_vars)
            line = f"{label}：{val_str}"
            if prefix:
                line = f"[{prefix}] {line}"
            out.append(line)
    return out


def resolve_parameter_text(key: str, loc: LocalizationStore, prefix_order: List[str]) -> str:
    for pref in prefix_order:
        cand = f"{pref}{key}"
        val = loc.raw(cand, "zh")
        if val:
            return loc.resolve_text(val, "zh")
    val = loc.raw(key, "zh")
    if val:
        return loc.resolve_text(val, "zh")
    return key


def extract_dynamic_loc_pair(
    node: Optional[Node],
    default_keys: List[str],
    loc: LocalizationStore,
) -> tuple[str, str]:
    """Resolve a field that may be a string loc key or a `first_valid` block with `desc`/`triggered_desc`."""
    if node is not None:
        if isinstance(node.value, str):
            z, e = loc.get_pair(node.value)
            if z != node.value:
                return z, e
        elif node.is_block:
            keys: List[str] = []
            _collect_desc_keys(node, keys)
            # Prefer default/fallback key (usually the last bare `desc` in first_valid)
            for k in reversed(keys):
                if loc.has_key(k, "zh") or loc.has_key(k, "en"):
                    return loc.get_pair(k)

    for dk in default_keys:
        if loc.has_key(dk, "zh") or loc.has_key(dk, "en"):
            return loc.get_pair(dk)

    fallback = default_keys[0] if default_keys else ""
    return fallback, fallback


def _collect_desc_keys(block: Node, out: List[str]) -> None:
    for c in block.children:
        if c.key == "desc" and isinstance(c.value, str):
            out.append(c.value)
        elif c.is_block:
            _collect_desc_keys(c, out)

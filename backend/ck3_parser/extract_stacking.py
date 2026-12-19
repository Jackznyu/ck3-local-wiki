"""Extract CK3 1.21+ interactive Build Stacking Compendium (Districts, Global Economy, Military by Unit Type).

Automatically scans:
  - common/culture/traditions/*.txt & common/culture/innovations/*.txt
  - common/religion/tenet_types/*.txt & common/religion/doctrine_types/*.txt
  - common/dynasty_perks/*.txt
  - common/traits/*.txt (conditional culture_modifier / faith_modifier trait linkups!)
  - common/buildings/**/*.txt (slots, next_level/early triggers, unique sub-buildings, stationed bonuses)
  - common/men_at_arms_types/*.txt (unique cultural unit unlocks)
  - common/script_values/*.txt (resolves named numeric tiers into exact values)
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .clausewitz import Node, parse_text, resolve_local_vars
from .extract_buildings import _load_district_building_map
from .localization import LocalizationStore
from .modifiers import extract_modifiers_from_block
from .translator import ScriptRegistry


TERRAIN_ZH = {
    "farmlands": "农田",
    "floodplains": "冲积平原",
    "plains": "平原",
    "hills": "丘陵",
    "mountains": "山地",
    "desert_mountains": "沙漠山地",
    "forest": "森林",
    "taiga": "泰加林",
    "jungle": "丛林",
    "wetlands": "湿地",
    "desert": "沙漠",
    "drylands": "旱地",
    "oasis": "绿洲",
    "steppe": "草原",
    "terraced_hills": "梯田丘陵",
}

UNIT_ROWS = [
    ("heavy_infantry", "重步兵", "Heavy Infantry"),
    ("pikemen", "长枪兵", "Pikemen"),
    ("archers", "弓箭手", "Archers"),
    ("skirmishers", "散兵", "Skirmishers"),
    ("light_cavalry", "轻骑兵", "Light Cavalry"),
    ("heavy_cavalry", "重骑兵", "Heavy Cavalry"),
    ("archer_cavalry", "弓骑兵", "Archer Cavalry"),
    ("camel_cavalry", "骆驼骑兵", "Camel Cavalry"),
    ("elephant_cavalry", "战象", "Elephant Cavalry"),
    ("gunpowder_siege", "火器与攻城", "Gunpowder & Siege"),
    ("general_maa", "全常备军 & 骑士", "All MAA & Knights"),
]

DISTRICT_ROWS = [
    ("port", "港口区", "port_district", "pb_port_01", "00_port_district_buildings.txt"),
    ("guild", "行会区", "guild_district", "pb_guild_01", "00_guild_district_buildings.txt"),
    ("market", "市场区", "market_district", "pb_market_01", "00_market_district_buildings.txt"),
    ("religious_community", "宗教社区", "religious_community_district", "pb_religious_community_01", "00_religious_community_district_buildings.txt"),
    ("temple", "神殿区", "temple_district", "pb_temple_01", "00_temple_district_buildings.txt"),
    ("urban_housing", "住宅区", "urban_housing_district", "pb_urban_housing_01", "00_urban_housing_district_buildings.txt"),
    ("patrician", "贵族区", "patrician_district", "pb_patrician_01", "00_patrician_district_buildings.txt"),
    ("villages", "村庄区", "villages_district", "pb_villages_01", "00_villages_district_buildings.txt"),
    ("manor_houses", "庄园区", "manor_houses_district", "pb_manor_houses_01", "00_manor_houses_district_buildings.txt"),
    ("walls", "城墙区", "walls_district", "pb_walls_01", "00_walls_district_buildings.txt"),
    ("bureaucratic", "官僚区", "bureaucratic_district", "pb_bureaucratic_01", "00_bureaucratic_district_buildings.txt"),
    ("household", "王城 / 家宅区", "household_district", "pb_royal_palace_01", "00_household_district_buildings.txt"),
    ("resource", "资源区划", "resource_districts", "", ""),
    ("city_holding", "主地产：城市", "city_holding", "", "00_city_buildings.txt"),
    ("church_holding", "主地产：寺庙 / 圣殿城堡", "church_holding", "", "00_temple_buildings.txt"),
    ("castle_holding", "主地产：城堡", "castle_holding", "", "00_castle_buildings.txt"),
]

MOD_KEY_ZH = {
    "building_slots_for_host_district": "本区划建筑槽",
    "province_size_baseline_add": "省份规模基线",
    "monthly_province_size_change_when_below_baseline_add": "低于基线月规模增长",
    "prosperity_growth_factor": "繁荣度增长倍率",
    "prosperity_growth": "每月繁荣度增长",
    "agricultural_tax_mult": "农业税倍率",
    "artisan_tax_mult": "工匠税倍率",
    "civic_tax_mult": "公民税倍率",
    "commerce_tax_mult": "商业税倍率",
    "mining_tax_mult": "采矿税倍率",
    "religious_tax_mult": "宗教税倍率",
    "woodland_tax_mult": "林地税倍率",
    "monthly_agricultural_tax": "每月农业税",
    "monthly_artisan_tax": "每月工匠税",
    "monthly_civic_tax": "每月民政税",
    "monthly_commerce_tax": "每月商业税",
    "monthly_mining_tax": "每月采矿税",
    "monthly_religious_tax": "每月宗教税",
    "monthly_woodland_tax": "每月林地税",
    "monthly_piety": "每月虔诚",
    "monthly_prestige_gain_mult": "威望获取",
    "monthly_dynasty_prestige_mult": "宗族威望获取",
    "monthly_influence_mult": "影响力获取",
    "monthly_control_change_when_below_baseline_add": "低于基线月控地增长",
    "food_supply_add": "粮食供给",
    "stress_loss_mult": "压力消退",
    "retreat_losses": "撤退损失",
    "hard_casualty_modifier": "友方战死士兵",
    "domain_tax_same_faith_mult": "同信仰直辖税",
    "domain_tax_different_faith_mult": "异信仰直辖税",
    "domain_limit": "直辖上限",
    "build_gold_cost": "建造花费",
    "build_speed": "建造时间",
    "holding_build_gold_cost": "地产建造花费",
    "holding_build_speed": "地产建造时间",
    "district_build_gold_cost": "区划建造花费",
    "district_district_build_gold_cost": "特定区划造价",
    "temple_district_district_build_gold_cost": "神殿区造价",
    "church_holding_build_gold_cost": "寺庙建造花费",
    "church_holding_build_speed": "寺庙建造时间",
    "church_holding_holding_build_gold_cost": "寺庙地产造价",
    "church_holding_holding_build_speed": "寺庙地产耗时",
    "jungle_construction_gold_cost": "丛林建造花费",
    "farmlands_tax_mult": "农田税收",
    "floodplains_tax_mult": "冲积平原税收",
    "drylands_tax_mult": "旱地税收",
    "desert_tax_mult": "沙漠税收",
    "desert_mountains_tax_mult": "沙漠山地税收",
    "terraced_hills_tax_mult": "梯田丘陵税收",
    "trade_route_length_add": "商路长度",
    "trade_goods_on_route": "单条商路商品种类",
    "trade_routes": "商路上限",
    "trade_post_limit_add": "贸易站上限",
    "trade_capacity_mult": "贸易运力",
    "trade_competitiveness_mult": "贸易竞争力倍率",
    "trade_competitiveness_add": "贸易竞争力",
    "trade_competitiveness_per_knight_mult": "每骑士贸易竞争力",
    "trade_expertise_growth_mult": "贸易专精增长",
    "popular_opinion_add": "民众好感",
    "control_baseline_add": "控制度基线",
    "defender_holding_advantage": "防御方地产优势",
    "levy_size": "征召兵规模",
    "stewardship": "管理",
    "happy_powerful_vassal_tax_contribution_mult": "满意强力封臣税",
    "intimidated_vassal_tax_contribution_mult": "受威慑封臣税",
    "cowed_vassal_tax_contribution_mult": "屈服封臣税",
    "courtly_tax_contribution_mult": "宫廷派封臣税",
    "theocracy_government_tax_contribution_mult": "神权封臣税",
    "ecclesiastical_government_tax_contribution_mult": "教会封臣税",
    "tributary_tax_mult": "朝贡国进贡税",
    "clan_tax_slot_add": "氏族税区槽位",
    "men_at_arms_limit": "常备军兵团数上限",
    "men_at_arms_cap": "全常备军兵团规模",
    "men_at_arms_title_limit": "头衔常备军团数",
    "men_at_arms_recruitment_cost": "常备军招募花费",
    "men_at_arms_maintenance": "常备军维护费",
    "knight_limit": "骑士上限",
    "knight_effectiveness_mult": "骑士效能",
    "knight_effectiveness_per_dread": "每点恐惧骑士效能",
    "stationed_maa_damage_mult": "驻军全兵种伤害",
    "stationed_maa_toughness_mult": "驻军全兵种韧性",
    "stationed_maa_pursuit_mult": "驻军全兵种追击",
    "stationed_maa_control_value_add": "驻军全兵种控制力",
    "stationed_maa_maintenance_low_modifier": "驻军维护(低)",
    "stationed_maa_maintenance_high_modifier": "驻军维护(高)",
    "trade_category_guild_goods_production_mult": "行会类商品产出",
    "trade_category_agricultural_goods_production_mult": "农产类商品产出",
    "trade_category_farmed_goods_production_mult": "农耕类商品产出",
    "trade_category_comforts_production_mult": "舒适品类产出",
    "trade_category_cereals_production_mult": "谷物类产出",
    "trade_category_alcohol_production_mult": "酒精类产出",
    "trade_category_base_metals_production_mult": "基础金属产出",
    "trade_good_horses_production_mult": "马匹产出",
    "trade_good_rice_production_mult": "稻米产出",
    "trade_good_stone_production_mult": "石料产出",
    "trade_good_books_paper_production_mult": "书纸产出",
    "trade_good_books_paper_production_add": "书纸基础产出",
    "trade_good_ceramics_production_mult": "陶瓷产出",
    "trade_good_cotton_production_mult": "棉花产出",
    "trade_good_flax_production_mult": "亚麻产出",
    "trade_good_sugar_production_mult": "糖产出",
    "trade_good_lacquerware_production_add": "漆器基础产出",
    "trade_good_lacquerware_production_mult": "漆器产出",
    "trade_good_meat_production_add": "腌肉基础产出",
    "trade_good_medicaments_production_add": "药材基础产出",
    "trade_good_cheese_production_mult": "奶酪产出",
    "trade_good_meat_production_mult": "腌肉产出",
    "trade_good_wine_production_mult": "葡萄酒产出",
    "trade_good_oil_production_mult": "橄榄油产出",
}

UNIT_ZH = {
    "heavy_infantry": "重步兵",
    "pikemen": "长枪兵",
    "archers": "弓箭手",
    "skirmishers": "散兵",
    "light_cavalry": "轻骑兵",
    "heavy_cavalry": "重骑兵",
    "archer_cavalry": "弓骑兵",
    "camel_cavalry": "骆驼骑兵",
    "elephant_cavalry": "战象",
    "siege_weapon": "攻城武器",
}

STAT_ZH = {
    "damage_mult": ("伤害", True),
    "toughness_mult": ("韧性", True),
    "pursuit_mult": ("追击", True),
    "screen_mult": ("掩护", True),
    "damage_add": ("基础伤害", False),
    "toughness_add": ("基础韧性", False),
    "pursuit_add": ("基础追击", False),
    "screen_add": ("基础掩护", False),
    "maintenance_mult": ("维护费", True),
    "recruitment_cost_mult": ("招募花费", True),
    "max_size_add": ("兵团规模上限", False),
    "control_value_add": ("控制力", False),
    "maintenance_low_modifier": ("维护", True),
    "maintenance_high_modifier": ("维护", True),
}


def _safe_eval_expr(expr: str, env: Dict[str, float]) -> Optional[float]:
    """Safely evaluate Paradox @[ ... ] arithmetic expression using known numeric symbols."""
    # Replace identifiers with numeric values from env
    def repl(m: re.Match[str]) -> str:
        name = m.group(0)
        if name in env:
            return str(env[name])
        raise KeyError(name)

    try:
        substituted = re.sub(r"[A-Za-z_][A-Za-z0-9_]*", repl, expr)
        # Allow only digits, dots, whitespace, parentheses, and +-*/
        if not re.fullmatch(r"[\d.\s()+\-*/]+", substituted):
            return None
        return float(eval(substituted, {"__builtins__": {}}, {}))
    except Exception:
        return None


def _load_numeric_script_values(game_dir: Path) -> Dict[str, float]:
    """Resolve @vars, direct numbers, aliases, and @[expr] arithmetic across common/script_values/*.txt."""
    vals: Dict[str, float] = {}
    pending: List[Tuple[str, str]] = []
    sv_dir = game_dir / "common" / "script_values"
    if not sv_dir.exists():
        return vals

    for p in sorted(sv_dir.glob("*.txt")):
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for raw_ln in txt.splitlines():
            ln = raw_ln.split("#", 1)[0].strip()
            if "=" not in ln or "{" in ln or "}" in ln:
                continue
            k, v = [x.strip() for x in ln.split("=", 1)]
            clean_k = k.lstrip("@")
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", clean_k):
                continue
            try:
                vals[clean_k] = float(v)
            except ValueError:
                pending.append((clean_k, v))

    # Iteratively resolve aliases and @[expr] up to 10 passes
    for _ in range(10):
        changed = False
        next_pending: List[Tuple[str, str]] = []
        for k, v in pending:
            if k in vals:
                continue
            if v.startswith("@[") and v.endswith("]"):
                res = _safe_eval_expr(v[2:-1], vals)
                if res is not None:
                    vals[k] = res
                    changed = True
                else:
                    next_pending.append((k, v))
            elif v.lstrip("@") in vals:
                vals[k] = vals[v.lstrip("@")]
                changed = True
            else:
                next_pending.append((k, v))
        pending = next_pending
        if not changed:
            break
    return vals


def _format_num(v: float, is_pct: bool) -> str:
    if is_pct:
        pct = v * 100.0
        if abs(pct - round(pct)) < 0.05:
            return f"{int(round(pct)):+d}%"
        return f"{pct:+.1f}%"
    if abs(v - round(v)) < 0.001:
        return f"{int(round(v)):+d}"
    return f"{v:+.2f}".rstrip("0").rstrip(".")


def _format_mod(k: str, raw_v: str, svals: Dict[str, float]) -> Tuple[str, Optional[float], bool]:
    """Return (chinese_line, numeric_val_or_None, is_pct), auto-appending tier_1~tier_4 scaling when applicable."""
    num: Optional[float] = None
    max_num: Optional[float] = None
    if raw_v in svals:
        num = svals[raw_v]
        if raw_v.endswith("_tier_1"):
            t4 = raw_v[:-1] + "4"
            if t4 in svals and abs(svals[t4] - num) > 1e-6:
                max_num = svals[t4]
    else:
        try:
            num = float(raw_v)
        except Exception:
            num = None

    def fmt_range(is_pct: bool) -> str:
        if num is None:
            return f"({raw_v})"
        s1 = _format_num(num, is_pct)
        if max_num is not None:
            s4 = _format_num(max_num, is_pct)
            return f"{s1}~{s4} (1~4级)"
        return s1

    # Unit-specific modifier?
    for ukey, uzh in UNIT_ZH.items():
        if k.startswith(f"stationed_{ukey}_"):
            rest = k[len(f"stationed_{ukey}_"):]
            if rest in STAT_ZH:
                slabel, is_pct = STAT_ZH[rest]
                return f"驻军{uzh}{slabel} {fmt_range(is_pct)}", num, is_pct
        elif k.startswith(f"{ukey}_"):
            rest = k[len(f"{ukey}_"):]
            if rest in STAT_ZH:
                slabel, is_pct = STAT_ZH[rest]
                return f"{uzh}{slabel} {fmt_range(is_pct)}", num, is_pct

    label = MOD_KEY_ZH.get(k, k)
    is_pct = (
        k.endswith("_mult")
        or k.endswith("_factor")
        or k.endswith("_cost")
        or k.endswith("_speed")
        or k.endswith("_modifier")
        or k in ("levy_size", "men_at_arms_maintenance", "men_at_arms_recruitment_cost", "retreat_losses")
    )
    return f"{label} {fmt_range(is_pct)}", num, is_pct


def _is_negative_effect(k: str, num: Optional[float]) -> bool:
    if num is None:
        return False
    # Lower cost / build_speed / maintenance is POSITIVE!
    if any(w in k for w in ("cost", "speed", "maintenance")):
        return num > 0
    return num < 0


def _loc_name(loc: LocalizationStore, key: str, extra_keys: Optional[List[str]] = None) -> Tuple[str, str]:
    cands = [f"{key}_name", key]
    if extra_keys:
        cands = extra_keys + cands
    for c in cands:
        zh, en = loc.get_pair(c)
        if zh != c and not zh.startswith("$"):
            return zh, en
    zh, en = loc.get_pair(key)
    return zh, en


def _unlock_parameters(potential: Node, scripts: ScriptRegistry) -> List[str]:
    """Find positive unlock sources, including shared scripted requirements."""
    params = []
    expanded = set()

    def visit(block: Node) -> None:
        for node in block.children:
            if node.op != "=" or node.key in ("NOT", "NOR", "NAND"):
                continue
            if node.is_block:
                visit(node)
            elif node.key in ("has_cultural_parameter", "has_doctrine_parameter", "has_rite_parameter"):
                if not node.value.endswith(("_forbidden", "_forbidden_strict")):
                    params.append(node.value)
            elif node.value == "yes" and node.key not in expanded:
                trigger = scripts.scripted_triggers.get(node.key)
                if trigger:
                    expanded.add(node.key)
                    visit(trigger[0])

    visit(potential)
    return list(dict.fromkeys(params))


def extract_stacking_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    mod_dirs: Optional[List[Path]] = None,
) -> Dict[str, Any]:
    svals = _load_numeric_script_values(game_dir)

    # ------------------------------------------------------------------
    # 1. Index ALL Traditions, Innovations, Tenets, Doctrines, Legacies
    # ------------------------------------------------------------------
    # param -> list of owner metadata dicts
    param_owners: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    traditions: Dict[str, Dict[str, Any]] = {}
    innovations: Dict[str, Dict[str, Any]] = {}
    tenets: Dict[str, Dict[str, Any]] = {}
    doctrines: Dict[str, Dict[str, Any]] = {}
    legacies: Dict[str, Dict[str, Any]] = {}

    # 1a. Traditions
    for p in sorted((game_dir / "common" / "culture" / "traditions").glob("*.txt")):
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for m in re.finditer(r"^(tradition_[a-z0-9_]+)\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
            tid, body = m.group(1), m.group(2)
            zh, en = _loc_name(loc, tid)
            desc_zh, _ = loc.get_pair(f"{tid}_desc")
            if desc_zh == f"{tid}_desc":
                desc_zh = ""
            params = sorted(set(re.findall(r"\b([a-z0-9_]+)\s*=\s*yes", body)))
            # Parse character_modifier & county_modifier & province_modifier
            mods: List[Tuple[str, str]] = []
            for blk_name in ("character_modifier", "county_modifier", "province_modifier"):
                for bm in re.finditer(rf"\b{blk_name}\s*=\s*\{{([^}}]+)\}}", body):
                    for mk, mv in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\w.]+)", bm.group(1)):
                        if mk != "parameter":
                            mods.append((mk, mv))
            rec = {
                "id": tid,
                "name_zh": zh,
                "name_en": en,
                "source_kind": "tradition",
                "source_label": "传统",
                "jump_tab": "cultures",
                "jump_query": zh,
                "params": params,
                "mods": mods,
                "desc_zh": desc_zh[:180],
            }
            traditions[tid] = rec
            for pr in params:
                param_owners[pr].append(rec)

    # 1b. Innovations
    for p in sorted((game_dir / "common" / "culture" / "innovations").glob("*.txt")):
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for m in re.finditer(r"^(innovation_[a-z0-9_]+)\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
            iid, body = m.group(1), m.group(2)
            zh, en = _loc_name(loc, iid)
            params = sorted(set(re.findall(r"\b([a-z0-9_]+)\s*=\s*yes", body)))
            rec = {
                "id": iid,
                "name_zh": zh,
                "name_en": en,
                "source_kind": "innovation",
                "source_label": "革新",
                "jump_tab": "cultures",
                "jump_query": zh,
                "params": params,
                "mods": [],
                "desc_zh": "",
            }
            innovations[iid] = rec
            for pr in params:
                param_owners[pr].append(rec)

    # 1c. Tenets & Doctrines
    for folder, kind, label, store in (
        ("tenet_types", "tenet", "信条", tenets),
        ("doctrine_types", "doctrine", "教义", doctrines),
    ):
        dpath = game_dir / "common" / "religion" / folder
        if not dpath.exists():
            continue
        for p in sorted(dpath.glob("*.txt")):
            txt = p.read_text(encoding="utf-8-sig", errors="ignore")
            for m in re.finditer(r"^([a-z0-9_]+)\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
                did, body = m.group(1), m.group(2)
                if did in ("parameters", "character_modifier", "clergy_modifier"):
                    continue
                zh, en = _loc_name(loc, did, [f"{did}_default_name", f"{did}_name", did])
                params = sorted(set(re.findall(r"\b([a-z0-9_]+)\s*=\s*yes", body)))
                # Also capture bare parameters inside parameters = { ... } (CK3 1.21 pam tenets write bare names!)
                for pm in re.finditer(r"\bparameters\s*=\s*\{([^}]+)\}", body):
                    for tok in pm.group(1).split():
                        if tok not in ("=", "yes", "no") and re.match(r"^[a-z0-9_]+$", tok):
                            if tok not in params:
                                params.append(tok)
                mods = []
                for blk_name in ("character_modifier", "clergy_modifier", "county_modifier"):
                    for bm in re.finditer(rf"\b{blk_name}\s*=\s*\{{([^}}]+)\}}", body):
                        for mk, mv in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\w.]+)", bm.group(1)):
                            if mk != "parameter":
                                mods.append((mk, mv))
                rec = {
                    "id": did,
                    "name_zh": zh,
                    "name_en": en,
                    "source_kind": kind,
                    "source_label": label,
                    "jump_tab": "religions",
                    "jump_query": zh,
                    "params": params,
                    "mods": mods,
                    "desc_zh": "",
                }
                store[did] = rec
                for pr in params:
                    param_owners[pr].append(rec)

    # 1d. Dynasty Legacies / Perks
    for p in sorted((game_dir / "common" / "dynasty_perks").glob("*.txt")):
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for m in re.finditer(r"^([a-z0-9_]+_legacy_\d)\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
            pid, body = m.group(1), m.group(2)
            zh, en = _loc_name(loc, pid)
            mods = []
            for bm in re.finditer(r"\bcharacter_modifier\s*=\s*\{([^}]+)\}", body):
                for mk, mv in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\w.]+)", bm.group(1)):
                    mods.append((mk, mv))
            legacies[pid] = {
                "id": pid,
                "name_zh": zh,
                "name_en": en,
                "source_kind": "legacy",
                "source_label": "传承",
                "jump_tab": "legacies",
                "jump_query": zh,
                "params": [],
                "mods": mods,
                "desc_zh": "",
            }

    def make_entry(
        owner: Dict[str, Any],
        effects: List[str],
        short_tag: str = "",
        inline_summary: str = "",
        stackable: str = "stack",
        stack_note: str = "可与其他独立来源线性叠加",
        condition: str = "",
        carrier: str = "",
        override_name: Optional[str] = None,
        override_kind: Optional[str] = None,
        override_label: Optional[str] = None,
        override_tab: Optional[str] = None,
        override_query: Optional[str] = None,
    ) -> Dict[str, Any]:
        # Build clean concise inline summary automatically if omitted
        if not inline_summary:
            cleaned = [
                e.replace("载体【", "")
                .replace("特质【", "")
                .replace("】：", "：")
                .replace("本区划额外建筑槽", "建筑槽")
                for e in effects[:3]
            ]
            # Strip repeated carrier prefix in multi-stat lines (e.g. "轻骑兵马厩：... · 轻骑兵马厩：...")
            if len(cleaned) >= 2 and "：" in cleaned[0]:
                pref = cleaned[0].split("：", 1)[0] + "："
                if all(c.startswith(pref) for c in cleaned[1:]):
                    cleaned = [cleaned[0]] + [c[len(pref):] for c in cleaned[1:]]
            inline_summary = " · ".join(cleaned)
            if len(effects) > 3:
                inline_summary += f" 等{len(effects)}项"
        return {
            "id": owner["id"],
            "name_zh": override_name or owner["name_zh"],
            "name_en": owner["name_en"],
            "source_kind": override_kind or owner["source_kind"],
            "source_label": override_label or owner["source_label"],
            "jump_tab": override_tab or owner["jump_tab"],
            "jump_query": override_query or owner["jump_query"],
            "short_tag": short_tag,
            "inline_summary": inline_summary,
            "stackable": stackable,
            "stack_note": stack_note,
            "condition": condition,
            "carrier": carrier,
            "effects": effects,
            "desc_zh": owner.get("desc_zh", ""),
        }

    # ------------------------------------------------------------------
    # 2. SECTION 1: DISTRICTS & HOLDINGS MATRIX
    # ------------------------------------------------------------------
    rpb_txt = (game_dir / "common" / "buildings" / "regular_primary_buildings.txt").read_text(encoding="utf-8-sig", errors="ignore")
    district_map: Dict[str, Dict[str, Any]] = {}
    for did, name_zh, code_key, pb_key, sub_file in DISTRICT_ROWS:
        district_map[did] = {
            "id": did,
            "name_zh": name_zh,
            "code_key": code_key,
            "early_unlock": [],
            "extra_slots": [],
            "max_extra_slots_note": "",
            "unique_buildings": [],
            "direct_bonuses": [],
        }

    # 2a. Scan primary buildings (pb_*_01..04) for extra slots & direct bonuses & early_unlock
    pb_to_did = {pb: did for did, _, _, pb, _ in DISTRICT_ROWS if pb}
    for pb_key, did in pb_to_did.items():
        stem = pb_key[:-3]  # e.g. pb_port
        row = district_map[did]
        # Level 1 -> extra slots & direct bonuses
        m1 = re.search(rf"^{pb_key}\s*=\s*\{{(.*?)^\}}", rpb_txt, re.M | re.S)
        if m1:
            body1 = m1.group(1)
            # Group by parameter so multiple terrains of same parameter combine cleanly (e.g., 圣林: 森林/丛林/泰加)
            param_slot_terrains: Dict[str, Tuple[int, List[str], bool]] = {}
            param_other_mods: Dict[str, Tuple[List[str], List[str]]] = collections.defaultdict(lambda: ([], []))

            for bm in re.finditer(r"(province|county|character)_(culture|faith|rite|terrain)_modifier\s*=\s*\{([^}]+)\}", body1):
                bbody = bm.group(3)
                pm = re.search(r"\bparameter\s*=\s*([a-z0-9_]+)", bbody)
                if not pm:
                    continue
                pr = pm.group(1)
                if pr.startswith("government_"):
                    continue
                ter_m = re.search(r"\bterrain\s*=\s*([a-z_]+)", bbody)
                coastal = "is_coastal = yes" in bbody
                kvs = [(k, v) for k, v in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\w.]+)", bbody) if k not in ("parameter", "terrain", "is_coastal")]
                slot_v = None
                other_lines = []
                for k, v in kvs:
                    if k == "building_slots_for_host_district":
                        try:
                            slot_v = int(float(v))
                        except Exception:
                            slot_v = 1
                    else:
                        ln, _, _ = _format_mod(k, v, svals)
                        other_lines.append(ln)
                if slot_v:
                    prev = param_slot_terrains.get(pr, (slot_v, [], False))
                    ters = list(prev[1])
                    if ter_m and ter_m.group(1) not in ters:
                        ters.append(ter_m.group(1))
                    param_slot_terrains[pr] = (slot_v, ters, prev[2] or coastal)
                if other_lines:
                    ol, tlist = param_other_mods[pr]
                    for x in other_lines:
                        if x not in ol:
                            ol.append(x)
                    if ter_m and ter_m.group(1) not in tlist:
                        tlist.append(ter_m.group(1))

            # Emit extra_slots entries
            unrestricted_sum = 0
            coastal_max = 0
            terrain_max = 0
            for pr, (slots, ters, coastal) in param_slot_terrains.items():
                owners = param_owners.get(pr, [])
                ter_zh = "/".join(TERRAIN_ZH.get(t, t) for t in ters)
                cond = ("仅限沿海" if coastal else "") + (f"仅限地形：{ter_zh}" if ters else "")
                if not cond:
                    unrestricted_sum += slots
                    st_mode = "stack"
                    st_note = "无地形限制，可与其他独立参数线性叠加"
                    stag = f"+{slots}格"
                elif coastal:
                    coastal_max = max(coastal_max, slots)
                    st_mode = "terrain"
                    st_note = "沿海条件生效，可与无限制槽叠加"
                    stag = f"沿海+{slots}"
                else:
                    terrain_max = max(terrain_max, slots)
                    st_mode = "terrain"
                    st_note = f"仅在{ter_zh}生效（不同地形槽无法在同一地块同时触发，可与无限制槽叠加）"
                    stag = f"{TERRAIN_ZH.get(ters[0], ters[0])}+{slots}"

                is_shared = len(owners) > 1
                if is_shared:
                    st_note = f"同参数（{' / '.join(o['name_zh'] for o in owners)}）共享，二选一不叠加；" + st_note
                for o in owners:
                    row["extra_slots"].append(
                        make_entry(
                            o,
                            effects=[f"本区划额外建筑槽 +{slots}"],
                            short_tag=stag,
                            stackable="switch" if (is_shared and not cond) else st_mode,
                            stack_note=st_note,
                            condition=cond,
                        )
                    )
            max_slots = unrestricted_sum + coastal_max + terrain_max
            if max_slots > 0:
                row["max_extra_slots_note"] = f"最高叠 +{max_slots} 格"

            # Emit direct_bonuses entries (also check tier 1-4 scaling for tenet_be_fruitful_and_multiply!)
            for pr, (olines, tlist) in param_other_mods.items():
                owners = param_owners.get(pr, [])
                if not owners:
                    continue
                if pr == "tenet_be_fruitful_and_multiply_temple_growth":
                    # Dynamically read Lv1..4 scaling from pb_temple_01..04 in regular_primary_buildings.txt
                    bs_vals, gr_vals = [], []
                    for lv in (1, 2, 3, 4):
                        mt = re.search(rf"^{stem}_0{lv}\s*=\s*\{{(.*?)^\}}", rpb_txt, re.M | re.S)
                        if not mt:
                            continue
                        for bm in re.finditer(r"province_rite_modifier\s*=\s*\{([^}]+)\}", mt.group(1)):
                            if pr not in bm.group(1):
                                continue
                            m_b = re.search(r"province_size_baseline_add\s*=\s*([^\s#}]+)", bm.group(1))
                            m_g = re.search(r"monthly_province_size_change_when_below_baseline_add\s*=\s*([^\s#}]+)", bm.group(1))
                            if m_b:
                                _, nb, _ = _format_mod("province_size_baseline_add", m_b.group(1), svals)
                                if nb is not None:
                                    bs_vals.append(f"+{int(nb) if nb.is_integer() else nb:g}")
                            if m_g:
                                _, ng, _ = _format_mod("monthly_province_size_change_when_below_baseline_add", m_g.group(1), svals)
                                if ng is not None:
                                    gr_vals.append(f"+{ng:g}")
                    if bs_vals:
                        olines = [f"主建筑 1~{len(bs_vals)} 级省份规模基线 {' / '.join(bs_vals)}"]
                        if gr_vals:
                            olines.append(f"低于基线月规模增长 {' / '.join(gr_vals)}")
                        stag = f"{bs_vals[0]}~{bs_vals[-1].lstrip('+')}规模"
                    else:
                        stag = "+规模基线"
                else:
                    stag = olines[0].split(" ")[-1] if olines else ""
                    if len(stag) > 8:
                        stag = olines[0][:8]
                ter_zh = "/".join(TERRAIN_ZH.get(t, t) for t in tlist)
                cond = f"仅限地形：{ter_zh}" if tlist else ""
                is_neg = any("-" in x and "维护" not in x and "造价" not in x and "耗时" not in x for x in olines) or any("维护 +" in x for x in olines)
                for o in owners:
                    row["direct_bonuses"].append(
                        make_entry(
                            o,
                            effects=olines,
                            short_tag=stag,
                            stackable="negative" if is_neg else ("switch" if len(owners) > 1 else "stack"),
                            stack_note="同参数多个传统不叠加" if len(owners) > 1 else "可与其他来源独立叠加",
                            condition=cond,
                        )
                    )

        # Level 2 -> early_unlock triggers
        m2 = re.search(rf"^{stem}_02\s*=\s*\{{(.*?)^\}}", rpb_txt, re.M | re.S)
        if m2:
            b2 = m2.group(1)
            early_prs = sorted(set(re.findall(r"has_cultural_parameter\s*=\s*([a-z0-9_]*(?:next_level|early)[a-z0-9_]*)", b2)))
            for pr in early_prs:
                owners = param_owners.get(pr, [])
                eff = (
                    ["仅降低主地产等级门槛（不提前文化时代革新），与神殿建造者为 OR 关系不叠加"]
                    if pr == "next_level_monasteries"
                    else ["同时提前 1 个文化时代革新并降低 1 级主地产门槛（同区划不叠加成 +2 级）"]
                )
                stag = "降主城门槛" if pr == "next_level_monasteries" else "提前1时代"
                for o in owners:
                    row["early_unlock"].append(
                        make_entry(
                            o,
                            effects=eff,
                            short_tag=stag,
                            stackable="switch",
                            stack_note="提前升级类参数最多提前 1 级，多个不叠加",
                        )
                    )

    # 2b. Scan holding files (city / temple / castle) for early_unlock & direct bonuses
    for fn, did, label_hint in (
        ("00_city_buildings.txt", "city_holding", "提前 1 个时代升级城市地产"),
        ("00_temple_buildings.txt", "church_holding", "提前 1 个时代升级寺庙与圣殿城堡"),
    ):
        fp = game_dir / "common" / "buildings" / "holding_buildings" / fn
        if fp.exists():
            txt = fp.read_text(encoding="utf-8-sig", errors="ignore")
            for pr in sorted(set(re.findall(r"has_cultural_parameter\s*=\s*([a-z0-9_]*next_level[a-z0-9_]*)", txt))):
                for o in param_owners.get(pr, []):
                    district_map[did]["early_unlock"].append(
                        make_entry(
                            o,
                            effects=[label_hint],
                            short_tag="提前1时代",
                            stackable="switch",
                            stack_note="提前升级类参数不叠加，二选一即可",
                        )
                    )

    # Early forges (guild & villages) + early rice paddies (resource)
    for pr, dids, eff_txt, stag in (
        ("metal_craftsmanship_early_forges", ["guild", "villages"], "提前 1 个时代解锁锻造坊子建筑", "锻造坊提前"),
        ("rice_cultivators_next_level_paddy_fields", ["resource"], "提前 1 个时代升级稻田资源区划", "稻田提前"),
    ):
        for did in dids:
            for o in param_owners.get(pr, []):
                district_map[did]["early_unlock"].append(
                    make_entry(o, effects=[eff_txt], short_tag=stag, stackable="switch", stack_note="不叠加")
                )

    # Monsoon port sub-buildings settlement size + port/guild/resource direct tradition bonuses
    if "tradition_monsoon_traders" in traditions:
        district_map["port"]["direct_bonuses"].insert(
            0,
            make_entry(
                traditions["tradition_monsoon_traders"],
                effects=["港口区全部 7 种建筑每个固定提供 +10 省份规模基线（5 槽全满 +50）", "商路长度 +4，单条商路商品种类 +1"],
                short_tag="每槽+10规模",
                stackable="stack",
                stack_note="随港口子建筑数量线性叠加，与航海家(+1槽)绝配",
            ),
        )
    if "tradition_civic_religion" in traditions:
        district_map["guild"]["direct_bonuses"].append(
            make_entry(
                traditions["tradition_civic_religion"],
                effects=["公民税 +10%", "代价：限制建造神殿区，宗教税 -25%"],
                short_tag="公民税+10%",
                stackable="stack",
            )
        )
    if "special_doctrine_ahimsa" in doctrines:
        district_map["guild"]["direct_bonuses"].append(
            make_entry(
                doctrines["special_doctrine_ahimsa"],
                effects=["工匠税 +25%，商业税 +25%，行会类商品产出 +25%", "代价：农业税 -25%，林地税 -25%"],
                short_tag="工匠/商+25%",
                stackable="stack",
            )
        )
    if "tradition_castle_keepers" in traditions:
        district_map["walls"]["direct_bonuses"].append(
            make_entry(traditions["tradition_castle_keepers"], effects=["城堡与城墙建造花费 -20%"], short_tag="造价-20%")
        )
    if "doctrine_clerical_function_taxation" in doctrines:
        district_map["temple"]["direct_bonuses"].append(
            make_entry(doctrines["doctrine_clerical_function_taxation"], effects=["神殿区造价 -25%"], short_tag="造价-25%")
        )
    if "tradition_horse_breeder" in traditions:
        district_map["resource"]["direct_bonuses"].append(
            make_entry(
                traditions["tradition_horse_breeder"],
                effects=["马场主建筑额外提供每月农业税", "马匹产出 +20%，卖价 +2%"],
                short_tag="马场加税",
            )
        )
    if "tradition_pastoralists" in traditions:
        district_map["resource"]["direct_bonuses"].append(
            make_entry(
                traditions["tradition_pastoralists"],
                effects=["牧牛场 / 马场 / 绵羊牧场主建筑均提供：农业税 +1%/级、驻军轻骑维护 -2%/级、征召兵 +1%/级"],
                short_tag="牧场加税减维",
            )
        )
    if "tradition_contado" in traditions:
        district_map["resource"]["direct_bonuses"].append(
            make_entry(
                traditions["tradition_contado"],
                effects=["农业税 +10%，区划造价 -15%", "奶酪 / 腌肉 / 葡萄酒 / 橄榄油产出均 +15%"],
                short_tag="四产+15%",
            )
        )
    if "tradition_tgp_fortified_strongholds" in traditions:
        district_map["church_holding"]["direct_bonuses"].append(
            make_entry(
                traditions["tradition_tgp_fortified_strongholds"],
                effects=["圣殿城堡额外建筑槽、要塞等级与控制力基线，建造花费 -20%"],
                short_tag="圣殿城堡强化",
            )
        )
    if "tradition_religious_patronage" in traditions:
        district_map["church_holding"]["direct_bonuses"].append(
            make_entry(traditions["tradition_religious_patronage"], effects=["建造寺庙额外获得虔诚与宗族威望"], short_tag="造寺刷宗威")
        )
    if "tradition_republican_legacy" in traditions:
        district_map["city_holding"]["direct_bonuses"].append(
            make_entry(traditions["tradition_republican_legacy"], effects=["工匠税 +10%，建造花费 -5%，强化共和封臣"], short_tag="工匠税+10%")
        )
    if "tradition_horse_breeder" in traditions:
        district_map["castle_holding"]["direct_bonuses"].append(
            make_entry(
                traditions["tradition_horse_breeder"],
                effects=["城堡训练场吃马开关：拥有任意骑兵马传统即解锁驻军轻/重/弓骑伤害加成（共享布尔开关不叠加）"],
                short_tag="训练场骑兵开关",
                stackable="switch",
                stack_note="与骠骑兵/马上领主/骑士精神/不屈的阿扎特等共 12 个传统共享同一布尔开关，带 1 个即吃满",
                override_name="训练场吃马增益（12 骑兵传统共享）",
            )
        )

    # 2c. Scan ALL unique sub-buildings unlocked by culture/faith parameters
    file_to_did = {subf: did for did, _, _, _, subf in DISTRICT_ROWS if subf}
    district_ids = {code: did for did, _, code, _, _ in DISTRICT_ROWS}
    parents = _load_district_building_map([game_dir, *(mod_dirs or [])], loc)
    for folder in ("regular_district_buildings", "resource_district_buildings"):
        dpath = game_dir / "common" / "buildings" / folder
        if not dpath.exists():
            continue
        for p in sorted(dpath.glob("*.txt")):
            did = "resource" if folder == "resource_district_buildings" else file_to_did.get(p.name)
            if not did:
                continue
            txt = p.read_text(encoding="utf-8-sig", errors="ignore")
            for m in re.finditer(r"^([a-z0-9_]+_(?:1|01))\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
                bname, body = m.group(1), m.group(2)
                potential = parse_text(body).get("can_construct_potential")
                if not potential:
                    continue
                cprs = _unlock_parameters(potential, scripts)
                if not cprs:
                    continue
                b_zh, b_en = _loc_name(loc, bname, [f"building_{bname}", bname])
                # Collect building's own modifier summary for tooltip
                b_effs = []
                for blk in ("province_modifier", "county_modifier", "character_modifier"):
                    for bm in re.finditer(rf"\b{blk}\s*=\s*\{{([^}}]+)\}}", body):
                        for mk, mv in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\w.]+)", bm.group(1)):
                            ln, _, _ = _format_mod(mk, mv, svals)
                            if ln not in b_effs:
                                b_effs.append(ln)
                owners = []
                for pr in dict.fromkeys(cprs):
                    owners.extend(param_owners.get(pr, []))
                owner_names = list(dict.fromkeys(f"[{o['source_label']}]{o['name_zh']}" for o in owners))
                first_owner = owners[0] if owners else {
                    "id": bname,
                    "name_zh": b_zh,
                    "name_en": b_en,
                    "source_kind": "tradition",
                    "source_label": "独特建筑",
                    "jump_tab": "buildings",
                    "jump_query": b_zh,
                    "desc_zh": "",
                }
                conditions = ["解锁来源：" + " / ".join(owner_names[:5])] if owner_names else []
                if potential.get_str("barony.trade_market.trade_market_capital") == "barony":
                    conditions.append("限市场首府男爵领")
                if potential.get_str("building_caravanserai_requirement_trigger") == "yes":
                    conditions.append("伊比利亚和解结局后，当地也可解锁")
                entry = make_entry(
                    first_owner,
                    effects=(b_effs[:6] if b_effs else ["解锁专属子建筑线（详见「建筑与奇观」板块）"]),
                    short_tag=owner_names[0].split("]")[-1][:6] if owner_names else "专属",
                    stackable="stack",
                    stack_note="解锁独立子建筑，可与其他槽位/建筑自由搭配",
                    condition="。".join(conditions),
                    override_name=b_zh,
                    override_tab="buildings",
                    override_query=b_zh,
                )
                # A building file can serve multiple districts (e.g. caravanserai).
                targets = {district_ids[k] for k, _, _ in parents.get(bname, []) if k in district_ids}
                for target in targets or {did}:
                    district_map[target]["unique_buildings"].append(entry)

    # ------------------------------------------------------------------
    # 3. SCAN ALL TRAIT CONDITIONAL CULTURE/FAITH MODIFIERS (common/traits)
    # ------------------------------------------------------------------
    # Group by (parameter, target_category) so e.g. 鞍马为家 lists all 3 traits (爱财如命/建筑家/行政家) cleanly!
    trait_econ_links: List[Dict[str, Any]] = []
    trait_unit_links: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)

    # param -> list of (trait_id, trait_zh, [(mk, mv)])
    param_trait_hits: Dict[str, List[Tuple[str, str, List[Tuple[str, str]]]]] = collections.defaultdict(list)
    for p in sorted((game_dir / "common" / "traits").glob("*.txt")):
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for m in re.finditer(r"^([a-z0-9_]+)\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
            tr_id, body = m.group(1), m.group(2)
            tr_zh, _ = _loc_name(loc, tr_id, [f"trait_{tr_id}", tr_id])
            for cm in re.finditer(r"\b(culture_modifier|faith_modifier)\s*=\s*\{([^}]+)\}", body):
                cbody = cm.group(2)
                pm = re.search(r"\bparameter\s*=\s*([a-z0-9_]+)", cbody)
                if not pm:
                    continue
                pr = pm.group(1)
                kvs = [(k, v) for k, v in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\w.]+)", cbody) if k != "parameter"]
                if kvs:
                    param_trait_hits[pr].append((tr_id, tr_zh, kvs))

    for pr, thits in param_trait_hits.items():
        owners = param_owners.get(pr, [])
        if not owners:
            continue
        # Separate unit-specific vs economic trait effects
        unit_bucket: Dict[str, List[Tuple[str, List[str]]]] = collections.defaultdict(list)
        econ_bucket: List[Tuple[str, List[str]]] = []
        for tr_id, tr_zh, kvs in thits:
            e_lines = []
            u_lines: Dict[str, List[str]] = collections.defaultdict(list)
            for mk, mv in kvs:
                matched_u = None
                for uk in UNIT_ZH:
                    if uk in mk:
                        matched_u = uk
                        break
                if matched_u:
                    ln, _, _ = _format_mod(mk, mv, svals)
                    u_lines[matched_u].append(ln)
                elif any(w in mk for w in ("tax", "trade", "build", "prosperity", "province_size", "domain", "stewardship")):
                    ln, _, _ = _format_mod(mk, mv, svals)
                    e_lines.append(ln)
            if e_lines:
                econ_bucket.append((tr_zh, e_lines))
            for uk, lines in u_lines.items():
                unit_bucket[uk].append((tr_zh, lines))

        if econ_bucket:
            trait_names = list(dict.fromkeys(t for t, _ in econ_bucket))
            eff_lines = [f"特质【{t}】：{'，'.join(ls)}" for t, ls in econ_bucket[:6]]
            for o in owners:
                trait_econ_links.append(
                    make_entry(
                        o,
                        effects=eff_lines,
                        short_tag=f"×{trait_names[0][:4]}" + (f"等{len(trait_names)}项" if len(trait_names) > 1 else ""),
                        stackable="stack",
                        stack_note="持有对应角色特质即生效，可与其他全局税率/贸易修正线性叠加",
                        condition=f"需持有特质：{' / '.join(trait_names[:6])}",
                        override_kind="trait_link",
                        override_label="特质联动",
                    )
                )

        for uk, u_items in unit_bucket.items():
            trait_names = list(dict.fromkeys(t for t, _ in u_items))
            eff_lines = [f"特质【{t}】：{'，'.join(ls)}" for t, ls in u_items[:6]]
            # Compact short tag highlighting strongest stat (e.g. "+4上限/-40%维护")
            highlights = []
            for _, ls in u_items:
                for l in ls:
                    if "上限" in l or "维护" in l or "伤害" in l:
                        highlights.append(l.split(" ")[-1])
            stag = "/".join(dict.fromkeys(highlights[:2])) if highlights else f"×{trait_names[0][:4]}"
            for o in owners:
                trait_unit_links[uk].append(
                    make_entry(
                        o,
                        effects=eff_lines,
                        short_tag=stag,
                        stackable="stack",
                        stack_note="角色持有对应特质时立即生效，与全局面板/驻军建筑线性叠加",
                        condition=f"需持有特质：{' / '.join(trait_names[:6])}",
                        override_kind="trait_link",
                        override_label="特质联动",
                    )
                )

    # ------------------------------------------------------------------
    # 4. SECTION 2: GLOBAL ECONOMY MULTIPLIERS
    # ------------------------------------------------------------------
    econ_rows_spec = [
        ("province_size", "省份规模基线", "前期冲聚集地等级、开区划槽核心", {"province_size_baseline_add"}),
        ("urban_tax", "工匠 / 商业 / 公民税", "港口流、行会流、大城商业核心税种", {"artisan_tax_mult", "commerce_tax_mult", "civic_tax_mult"}),
        ("rural_tax", "农业 / 采矿 / 林地 / 宗教税", "农村庄园、矿山、修道院、林地核心税种", {"agricultural_tax_mult", "mining_tax_mult", "woodland_tax_mult", "religious_tax_mult", "terraced_hills_tax_mult"}),
        ("domain_vassal", "直辖税 / 封臣税 & 直辖上限", "全局总税收乘区与直辖槽扩容", {"domain_limit", "domain_tax_same_faith_mult", "domain_tax_different_faith_mult", "happy_powerful_vassal_tax_contribution_mult", "intimidated_vassal_tax_contribution_mult", "cowed_vassal_tax_contribution_mult", "courtly_tax_contribution_mult", "theocracy_government_tax_contribution_mult", "ecclesiastical_government_tax_contribution_mult", "tributary_tax_mult", "clan_tax_slot_add"}),
        ("prosperity", "繁荣度增长", "直接放大领地总税收与市场价格倍率", {"prosperity_growth_factor", "prosperity_growth"}),
        ("build_cost", "建造花费与速度", "滚雪球期建城与升级区划的资金/时间节省", {"build_gold_cost", "build_speed", "holding_build_gold_cost", "district_build_gold_cost", "district_district_build_gold_cost", "temple_district_district_build_gold_cost"}),
        ("trade_power", "商路长度 / 运力 / 商品数 / 贸易站", "跨公国补货、高利润长途贸易与商业共和国", {"trade_route_length_add", "trade_goods_on_route", "trade_routes", "trade_post_limit_add", "trade_capacity_mult", "trade_competitiveness_mult", "trade_competitiveness_add", "trade_competitiveness_per_knight_mult", "trade_expertise_growth_mult"}),
    ]
    econ_rows = []
    for rid, rname, rsub, key_set in econ_rows_spec:
        tr_list, rel_list, leg_list = [], [], []
        for pool, target_list in ((traditions, tr_list), (tenets, rel_list), (doctrines, rel_list), (legacies, leg_list)):
            for rec in pool.values():
                matched = [(k, v) for k, v in rec["mods"] if k in key_set]
                if not matched:
                    continue
                # Deduplicate identical pairs
                dedup = list(dict.fromkeys(matched))
                eff_lines = []
                any_neg = False
                any_pos = False
                for k, v in dedup:
                    ln, num, _ = _format_mod(k, v, svals)
                    eff_lines.append(ln)
                    if _is_negative_effect(k, num):
                        any_neg = True
                    else:
                        any_pos = True
                if any_neg and not any_pos:
                    st = "negative"
                else:
                    st = "stack"
                # Short tag from first positive (or first) line
                first_tok = eff_lines[0].split(" ")[-1] if eff_lines else ""
                target_list.append(make_entry(rec, effects=eff_lines, short_tag=first_tok, stackable=st))

        # Special additions for province_size (Monsoon Traders & Be Fruitful and Multiply)
        if rid == "province_size":
            if "tradition_monsoon_traders" in traditions:
                tr_list.append(
                    make_entry(
                        traditions["tradition_monsoon_traders"],
                        effects=["港口区每个子建筑固定提供 +10 省份规模基线（5 槽全满 +50）"],
                        short_tag="每港槽+10",
                    )
                )
            if "tenet_be_fruitful_and_multiply" in tenets:
                rel_list.append(
                    make_entry(
                        tenets["tenet_be_fruitful_and_multiply"],
                        effects=["神殿区主建筑 1~4 级提供 +10 / +20 / +30 / +40 省份规模基线", "低于基线月增长 +0.02 ~ +0.08"],
                        short_tag="神殿+10~40",
                    )
                )

        econ_rows.append({
            "id": rid,
            "name_zh": rname,
            "subtitle": rsub,
            "traditions": tr_list,
            "religions": rel_list,
            "legacies": leg_list,
        })

    # Add dedicated Trait-linked Economy row
    econ_rows.append({
        "id": "trait_econ",
        "name_zh": "特质联动经济加成",
        "subtitle": "持有对应角色特质时触发的文化传统隐藏经济增益（全量自动提取）",
        "traditions": trait_econ_links,
        "religions": [],
        "legacies": [],
    })

    # ------------------------------------------------------------------
    # 5. SECTION 3: MILITARY MATRIX BY UNIT TYPE (11 rows!)
    # ------------------------------------------------------------------
    mil_map: Dict[str, Dict[str, Any]] = {}
    for uid, uzh, uen in UNIT_ROWS:
        mil_map[uid] = {
            "id": uid,
            "name_zh": uzh,
            "name_en": uen,
            "global_stats": [],
            "size_cap": [],
            "stationed_buildings": [],
            "trait_links": list(trait_unit_links.get(uid, [])),
            "tactics_control": [],
        }

    # 5a. Global stats & size_cap & tactics/control from traditions, legacies, tenets
    for pool in (traditions, legacies, tenets, doctrines):
        for rec in pool.values():
            # Per specific unit
            for uk in ("heavy_infantry", "pikemen", "archers", "skirmishers", "light_cavalry", "heavy_cavalry", "archer_cavalry", "camel_cavalry", "elephant_cavalry"):
                stat_hits = []
                cap_hits = []
                ctrl_hits = []
                for mk, mv in rec["mods"]:
                    if mk == f"{uk}_max_size_add":
                        cap_hits.append((mk, mv))
                    elif mk == f"stationed_{uk}_control_value_add":
                        ctrl_hits.append((mk, mv))
                    elif mk.startswith(f"{uk}_") and not mk.endswith("_maa"):
                        stat_hits.append((mk, mv))
                if stat_hits:
                    dedup = list(dict.fromkeys(stat_hits))
                    effs = [_format_mod(k, v, svals)[0] for k, v in dedup]
                    is_neg = all(_is_negative_effect(k, _format_mod(k, v, svals)[1]) for k, v in dedup)
                    # Compact tag like "伤+20%" or "维-15%"
                    k0, v0 = dedup[0]
                    ln0, num0, pct0 = _format_mod(k0, v0, svals)
                    short_k = "伤" if "damage" in k0 else ("韧" if "toughness" in k0 else ("追" if "pursuit" in k0 else ("掩" if "screen" in k0 else ("维" if "maintenance" in k0 else "招"))))
                    stag = f"{short_k}{_format_num(num0, pct0)}" if num0 is not None else ln0[:6]
                    mil_map[uk]["global_stats"].append(
                        make_entry(rec, effects=effs, short_tag=stag, stackable="negative" if is_neg else "stack")
                    )
                if cap_hits:
                    dedup = list(dict.fromkeys(cap_hits))
                    effs = [_format_mod(k, v, svals)[0] for k, v in dedup]
                    _, num0, _ = _format_mod(dedup[0][0], dedup[0][1], svals)
                    stag = f"上限{int(num0):+d}" if num0 is not None else "上限"
                    mil_map[uk]["size_cap"].append(
                        make_entry(rec, effects=effs, short_tag=stag, stackable="negative" if (num0 and num0 < 0) else "stack")
                    )
                if ctrl_hits:
                    effs = [_format_mod(k, v, svals)[0] for k, v in ctrl_hits]
                    mil_map[uk]["tactics_control"].append(
                        make_entry(rec, effects=effs, short_tag="驻军控地+1")
                    )
                if f"perk_tactician_{uk}" in rec["params"]:
                    # Dynamically read parthian_tactics_perk (战术大师) exact values from game files
                    if "_pt_cache" not in locals():
                        _pt_cache: Dict[str, List[Tuple[str, str]]] = {}
                        pt_p = game_dir / "common" / "lifestyle_perks" / "00_martial_1_strategy_tree_perks.txt"
                        if pt_p.exists():
                            pt_txt = pt_p.read_text(encoding="utf-8-sig", errors="ignore")
                            pm_blk = re.search(r"^parthian_tactics_perk\s*=\s*\{(.*?)^\}", pt_txt, re.M | re.S)
                            if pm_blk:
                                for ccm in re.finditer(r"culture_character_modifier\s*=\s*\{([^}]+)\}", pm_blk.group(1)):
                                    cb = ccm.group(1)
                                    prm = re.search(r"\bparameter\s*=\s*(perk_tactician_[a-z_]+)", cb)
                                    if prm:
                                        kvs = [(k, v) for k, v in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\w.]+)", cb) if k != "parameter"]
                                        _pt_cache[prm.group(1)] = kvs
                    pt_kvs = _pt_cache.get(f"perk_tactician_{uk}", [])
                    eff_lines = ["隐性联动参数（传统面板不直接显示）：解锁军事·策略线技能【战术大师】时生效"]
                    short_parts = []
                    for mk, mv in pt_kvs:
                        fln, fnum, fpct = _format_mod(mk, mv, svals)
                        eff_lines.append(fln)
                        short_parts.append(fln.replace(UNIT_ZH[uk], "").strip())
                    summ_nums = " · ".join(short_parts) if short_parts else "伤害 +10%"
                    tag_pct = f"{int(round(_format_mod(pt_kvs[0][0], pt_kvs[0][1], svals)[1] * 100)):+d}%" if pt_kvs and _format_mod(pt_kvs[0][0], pt_kvs[0][1], svals)[1] is not None else "+10%"
                    mil_map[uk]["tactics_control"].append(
                        make_entry(
                            rec,
                            effects=eff_lines,
                            short_tag=f"战术大师{tag_pct}",
                            inline_summary=f"点【战术大师】：{summ_nums}（隐性联动）",
                            stackable="switch",
                            stack_note="同兵种的 perk_tactician 参数为共享布尔开关，拥有任一对应传统并在策略线点出【战术大师】即触发，多传统不叠加",
                            carrier="生活方式技能·战术大师（军事-策略线）",
                            condition="需点出军事「策略」技能树第 2 格【战术大师】(parthian_tactics_perk)",
                        )
                    )

            # General MAA & Knights
            g_stat_keys = {"men_at_arms_recruitment_cost", "men_at_arms_maintenance", "knight_effectiveness_mult", "knight_effectiveness_per_dread", "stationed_maa_pursuit_mult"}
            g_cap_keys = {"men_at_arms_limit", "men_at_arms_cap", "men_at_arms_title_limit", "knight_limit"}
            g_stats = [(k, v) for k, v in rec["mods"] if k in g_stat_keys]
            g_caps = [(k, v) for k, v in rec["mods"] if k in g_cap_keys]
            if g_stats:
                dedup = list(dict.fromkeys(g_stats))
                effs = [_format_mod(k, v, svals)[0] for k, v in dedup]
                k0, v0 = dedup[0]
                _, num0, pct0 = _format_mod(k0, v0, svals)
                lbl0 = "骑士效" if "knight_eff" in k0 else ("维护" if "maint" in k0 else ("招募" if "recruit" in k0 else "驻军追"))
                stag = f"{lbl0}{_format_num(num0, pct0)}" if num0 is not None else lbl0
                is_neg = all(_is_negative_effect(k, _format_mod(k, v, svals)[1]) for k, v in dedup)
                mil_map["general_maa"]["global_stats"].append(
                    make_entry(rec, effects=effs, short_tag=stag, stackable="negative" if is_neg else "stack")
                )
            if g_caps:
                dedup = list(dict.fromkeys(g_caps))
                effs = [_format_mod(k, v, svals)[0] for k, v in dedup]
                k0, v0 = dedup[0]
                _, num0, _ = _format_mod(k0, v0, svals)
                lbl0 = "骑士" if k0 == "knight_limit" else ("团数" if "limit" in k0 else "规模")
                stag = f"{lbl0}{int(num0):+d}" if num0 is not None else lbl0
                mil_map["general_maa"]["size_cap"].append(
                    make_entry(rec, effects=effs, short_tag=stag, stackable="negative" if (num0 and num0 < 0) else "stack")
                )

    # 5b. Scan ALL building stationed bonuses -> map cleanly into mil_map[unit]["stationed_buildings"]
    stationed_seen = set()
    for p in sorted((game_dir / "common" / "buildings").rglob("*.txt")):
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for m in re.finditer(r"^([a-z0-9_]+_(?:01|1))\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
            bname, body = m.group(1), m.group(2)
            if p.name == "00_nomad_buildings.txt":
                continue
            b_zh, _ = _loc_name(loc, bname, [f"building_{bname}", bname])
            for bm in re.finditer(r"(province|county)_(culture|faith|terrain)_modifier\s*=\s*\{([^}]+)\}", body):
                bbody = bm.group(3)
                if "stationed_" not in bbody:
                    continue
                pm = re.search(r"\bparameter\s*=\s*([a-z0-9_]+)", bbody)
                if not pm:
                    continue
                pr = pm.group(1)
                ter_m = re.search(r"\bterrain\s*=\s*([a-z_]+)", bbody)
                kvs = [(k, v) for k, v in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\w.]+)", bbody) if k.startswith("stationed_")]
                if not kvs:
                    continue
                # Determine target unit(s)
                targets = set()
                for mk, _ in kvs:
                    found_u = None
                    for uk in UNIT_ZH:
                        if f"stationed_{uk}_" in mk:
                            found_u = uk
                            break
                    targets.add(found_u or "general_maa")
                for tgt in targets:
                    rel_kvs = [(k, v) for k, v in kvs if (tgt == "general_maa" and "stationed_maa_" in k) or f"stationed_{tgt}_" in k]
                    if not rel_kvs:
                        continue
                    effs = list(dict.fromkeys(f"载体【{b_zh}】：{_format_mod(k, v, svals)[0]}" for k, v in rel_kvs))
                    cond = f"仅限地形：{TERRAIN_ZH.get(ter_m.group(1), ter_m.group(1))}" if ter_m else ""
                    is_ctrl = all("control_value_add" in k for k, _ in rel_kvs)
                    is_neg = all(_is_negative_effect(k, _format_mod(k, v, svals)[1]) for k, v in rel_kvs)
                    owners = param_owners.get(pr, [])
                    for o in owners:
                        sig = (tgt, bname, pr, o["id"])
                        if sig in stationed_seen:
                            continue
                        stationed_seen.add(sig)
                        dest = "tactics_control" if is_ctrl else "stationed_buildings"
                        stag = f"{b_zh[:4]}控地" if is_ctrl else f"{b_zh[:4]}加成"
                        mil_map[tgt][dest].append(
                            make_entry(
                                o,
                                effects=effs,
                                short_tag=stag,
                                stackable="negative" if is_neg else ("switch" if len(owners) > 1 else "stack"),
                                stack_note="同参数多个传统共享不叠加" if len(owners) > 1 else "与全局面板及其他载体建筑线性叠加",
                                condition=cond,
                                carrier=b_zh,
                            )
                        )

    # Add shared castle_training_grounds horse switch & elephant switch explicitly (since they live in trade_good_need blocks)
    horse_switch_owners = param_owners.get("training_grounds_cavalry_horse_need", [])
    horse_names = "、".join(o["name_zh"] for o in horse_switch_owners)
    tg_dmg = svals.get("training_grounds_cavalry_horse_damage_mult")
    tg_dmg_s = _format_num(tg_dmg, True) if tg_dmg is not None else "额外伤害"
    for cav_u in ("light_cavalry", "heavy_cavalry", "archer_cavalry"):
        mil_map[cav_u]["stationed_buildings"].insert(
            0,
            {
                "id": "training_grounds_cavalry_horse_need",
                "name_zh": f"城堡训练场·吃马开关({len(horse_switch_owners)}传统共享)",
                "name_en": "training_grounds_cavalry_horse_need",
                "source_kind": "tradition",
                "source_label": "共享开关",
                "jump_tab": "cultures",
                "jump_query": "育马者",
                "short_tag": f"训练场伤{tg_dmg_s}",
                "inline_summary": f"城堡训练场吃马：驻军骑兵伤害 {tg_dmg_s}（开关不叠）",
                "stackable": "switch",
                "stack_note": "布尔开关 ❌：拥有任意 1 个即吃满，多带不叠加",
                "condition": f"任意 1 个触发：{horse_names}",
                "carrier": "城堡地产·训练场",
                "effects": [
                    f"城堡训练场满足马匹需求时，除减骑兵维护外额外提供驻军轻/重/弓骑伤害 {tg_dmg_s}",
                    "城堡主建筑同时抬高本地市场马匹卖价",
                ],
                "desc_zh": "",
            },
        )

    # Horse archer paddocks unlock
    for o in param_owners.get("unlock_horse_archer_paddocks_building", []):
        mil_map["archer_cavalry"]["stationed_buildings"].append(
            make_entry(
                o,
                effects=["在军事区划解锁专属建筑「弓骑兵检阅场」（吃马与皮革，且享受育马者额外加成）"],
                short_tag="解锁弓骑场",
                stackable="switch",
                stack_note="解锁开关（马上领主 / 鞍马为家二选一即可）",
                carrier="军事区·弓骑兵检阅场",
            )
        )

    # Elephant training grounds switch
    mil_map["elephant_cavalry"]["stationed_buildings"].insert(
        0,
        {
            "id": "royal_elephant_stables",
            "name_zh": "城堡训练场·象牙开关",
            "name_en": "royal_elephant_stables",
            "source_kind": "tradition",
            "source_label": "共享开关",
            "jump_tab": "cultures",
            "jump_query": "大象之主",
            "short_tag": "训练场象(开关)",
            "stackable": "switch",
            "stack_note": "布尔开关 ❌：1 个即吃满",
            "carrier": "城堡地产·训练场",
            "effects": ["城堡训练场吃象牙时，为驻军战象提供减维护、伤害与韧性加成"],
            "desc_zh": "",
        },
    )

    # Gunpowder & Siege notes
    for iid in ("innovation_gunpowder", "innovation_bombard"):
        if iid in innovations:
            mil_map["gunpowder_siege"]["tactics_control"].append(
                make_entry(
                    innovations[iid],
                    effects=["解锁晚期火器与攻城单位：手铳兵、飞火枪兵、射石炮、火龙机"],
                    short_tag="晚期火器",
                )
            )
    if not mil_map["gunpowder_siege"]["tactics_control"]:
        mil_map["gunpowder_siege"]["tactics_control"].append({
            "id": "gunpowder_era",
            "name_zh": "晚期火药革新",
            "name_en": "Late Medieval Gunpowder",
            "source_kind": "innovation",
            "source_label": "革新",
            "jump_tab": "maa",
            "jump_query": "火",
            "short_tag": "手铳/射石炮",
            "stackable": "stack",
            "stack_note": "主要吃全常备军通用加成与公国君主军械库",
            "condition": "",
            "carrier": "",
            "effects": ["解锁手铳兵、飞火枪兵、射石炮、火龙机；无兵种专属传统，吃全常备军通用加成"],
            "desc_zh": "",
        })

    # Count total pills for stats
    total_pills = 0
    for r in district_map.values():
        total_pills += len(r["early_unlock"]) + len(r["extra_slots"]) + len(r["unique_buildings"]) + len(r["direct_bonuses"])
    for r in econ_rows:
        total_pills += len(r["traditions"]) + len(r["religions"]) + len(r["legacies"])
    for r in mil_map.values():
        total_pills += len(r["global_stats"]) + len(r["size_cap"]) + len(r["stationed_buildings"]) + len(r["trait_links"]) + len(r["tactics_control"])

    return {
        "stats": {
            "districts_rows": len(district_map),
            "economy_rows": len(econ_rows),
            "military_rows": len(mil_map),
            "total_entries": total_pills,
        },
        "rules": [
            {"title": "不同参数开格：线性叠加 ✅", "desc": "文化无限制槽 + 地形槽 + 宗教教义槽（如劳作即祈祷）全部相加；同块地只有 1 种地形，不同地形槽互斥。"},
            {"title": "提前跨时代升级：不叠加 ❌", "desc": "所有 next_level / early 开关最多提前 1 个时代或降 1 级主地产门槛，同区划二选一即可。"},
            {"title": "同参数布尔开关不叠 ❌，独立数值与特质联动全叠 ✅", "desc": "城堡训练场吃马开关（12 个骑兵传统共享）1 个即吃满；但全局面板、兵团上限、育马者军事区加成、公国铁匠/军械库、特质联动（如鞍马为家×行政家/爱财如命）与宗族传承全部叠加。"},
        ],
        "districts": list(district_map.values()),
        "economy": econ_rows,
        "military": list(mil_map.values()),
    }


if __name__ == "__main__":
    # Standalone quick test / rebuild of stacking.json only (~2s)
    base = Path(__file__).resolve().parent.parent
    cfg = json.loads((base / "config.json").read_text(encoding="utf-8"))
    gdir = Path(cfg["ck3_game_dir"])
    out_dir = (base / cfg.get("output_dir", "../frontend/public/data")).resolve()
    loc = LocalizationStore()
    loc.load_directory(gdir, [])
    scripts = ScriptRegistry()
    data = extract_stacking_module(gdir, loc, scripts)
    out_file = out_dir / "stacking.json"
    out_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_file}: {data['stats']}")

"""Extract CK3 Men-at-Arms (MAA) types with combat stats, counters, terrain bonuses, and artwork."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .assets import AssetExporter
from .clausewitz import Node, parse_text, resolve_local_vars
from .localization import LocalizationStore
from .translator import ScriptRegistry, TranslationContext, translate_trigger_block


MAA_TYPE_ZH = {
    "skirmishers": "散兵",
    "archers": "弓箭手",
    "heavy_infantry": "重步兵",
    "pikemen": "长矛兵",
    "light_cavalry": "轻骑兵",
    "heavy_cavalry": "重骑兵",
    "archer_cavalry": "弓骑兵",
    "camel_cavalry": "骆驼骑兵",
    "elephant_cavalry": "战象",
    "siege_weapon": "攻城器械",
    "gunpowder": "火器部队",
}

MAA_TYPE_ORDER = {
    "heavy_infantry": 1,
    "pikemen": 2,
    "skirmishers": 3,
    "archers": 4,
    "light_cavalry": 5,
    "heavy_cavalry": 6,
    "archer_cavalry": 7,
    "camel_cavalry": 8,
    "elephant_cavalry": 9,
    "gunpowder": 10,
    "siege_weapon": 11,
}

TERRAIN_STAT_ZH = {
    "damage": "攻击",
    "toughness": "防御",
    "pursuit": "追击",
    "screen": "掩护",
    "siege_value": "攻城",
}


def _resolve_num(raw: Optional[str], scripts: ScriptRegistry, lvars: Dict[str, str]) -> Optional[float]:
    if not raw:
        return None
    v = lvars.get(raw, raw) if raw.startswith("@") else raw
    v = scripts.script_values.get(v, v)
    try:
        return float(v)
    except ValueError:
        return None


def _extract_cost_str(block: Optional[Node], scripts: ScriptRegistry, lvars: Dict[str, str]) -> str:
    if block is None or not block.is_block:
        return ""
    res_map = {
        "gold": "金钱",
        "prestige": "威望",
        "piety": "虔诚",
        "herd": "畜群",
        "treasury": "国库",
        "provisions": "补给",
        "barter_goods": "易货",
    }
    parts: List[str] = []
    for c in block.children:
        if c.key in res_map and isinstance(c.value, str):
            num = _resolve_num(c.value, scripts, lvars)
            if num is not None:
                val_s = str(int(round(num))) if abs(num - round(num)) < 1e-6 else f"{num:.2f}".rstrip("0").rstrip(".")
                parts.append(f"{res_map[c.key]} {val_s}")
            else:
                parts.append(f"{res_map[c.key]} {c.value}")
    return " / ".join(parts)


def extract_maa_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    mod_dirs: Optional[List[Path]] = None,
    assets: Optional[AssetExporter] = None,
) -> Dict[str, Any]:
    roots = [game_dir] + (mod_dirs or [])
    maa_map: Dict[str, Dict[str, Any]] = {}

    for root in roots:
        folder = root / "common" / "men_at_arms_types"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            rel = str(p.relative_to(root)).replace("\\", "/")
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            ast = parse_text(text)
            lvars = resolve_local_vars(ast)

            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                mid = child.key
                mtype = child.get_str("type", "skirmishers") or "skirmishers"
                mtype_zh = MAA_TYPE_ZH.get(mtype, loc.entity_name(mtype))

                name_zh, name_en = loc.get_pair(mid)
                desc_zh, desc_en = loc.get_pair(f"{mid}_flavor")
                if desc_zh == f"{mid}_flavor":
                    desc_zh, desc_en = "", ""

                damage = _resolve_num(child.get_str("damage"), scripts, lvars) or 0
                toughness = _resolve_num(child.get_str("toughness"), scripts, lvars) or 0
                pursuit = _resolve_num(child.get_str("pursuit"), scripts, lvars) or 0
                screen = _resolve_num(child.get_str("screen"), scripts, lvars) or 0
                siege_value = _resolve_num(child.get_str("siege_value"), scripts, lvars) or 0
                siege_tier = int(_resolve_num(child.get_str("siege_tier"), scripts, lvars) or 0)
                stack = int(_resolve_num(child.get_str("stack"), scripts, lvars) or 100)
                max_regiments = _resolve_num(child.get_str("max_regiments"), scripts, lvars)

                # Counters
                counters: List[str] = []
                c_block = child.get("counters")
                if c_block and c_block.is_block:
                    for cc in c_block.children:
                        if cc.key and isinstance(cc.value, str):
                            t_zh = MAA_TYPE_ZH.get(cc.key, loc.entity_name(cc.key))
                            counters.append(f"{t_zh} ×{cc.value}")

                # Terrain bonuses
                terrain_bonuses: List[str] = []
                tb_block = child.get("terrain_bonus")
                if tb_block and tb_block.is_block:
                    for tb in tb_block.children:
                        if tb.key and tb.is_block:
                            tname = loc.entity_name(tb.key)
                            mods = []
                            for stat in tb.children:
                                if stat.key in TERRAIN_STAT_ZH and isinstance(stat.value, str):
                                    s_val = stat.value
                                    sign = "+" if not s_val.startswith("-") else ""
                                    mods.append(f"{TERRAIN_STAT_ZH[stat.key]}{sign}{s_val}")
                            if mods:
                                terrain_bonuses.append(f"{tname}：{' '.join(mods)}")

                buy_cost = _extract_cost_str(child.get("buy_cost"), scripts, lvars)
                low_maint = _extract_cost_str(child.get("low_maintenance_cost"), scripts, lvars)
                high_maint = _extract_cost_str(child.get("high_maintenance_cost"), scripts, lvars)

                # Category tag from source file
                low_rel = rel.lower()
                if "cultural" in low_rel:
                    source_tag = "文化特色兵种"
                elif "regional" in low_rel:
                    source_tag = "地区特色兵种"
                elif "accolade" in low_rel:
                    source_tag = "骑士荣誉兵种"
                elif "holy_order" in low_rel:
                    source_tag = "骑士团专属"
                elif any(x in low_rel for x in ("fp1", "fp3", "ep3", "mpo", "tgp")):
                    source_tag = "DLC / 地区特色"
                else:
                    source_tag = "基础通用兵种"

                ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=lvars, max_expand_depth=1)
                can_recruit = translate_trigger_block(child.get("can_recruit"), ctx)

                # Artwork candidates
                icon_candidates: List[str] = []
                icon_explicit = child.get_str("icon")
                if icon_explicit:
                    icon_candidates.append(f"gfx/interface/illustrations/men_at_arms_small/{icon_explicit}.dds")
                # Prefer non-triggered illustration reference first, then any illustration reference
                ill_refs: List[str] = []
                for ill in child.get_all("illustration"):
                    if ill.is_block:
                        ref = ill.get_str("reference")
                        if ref:
                            if ill.get("trigger") is None:
                                ill_refs.insert(0, ref)
                            else:
                                ill_refs.append(ref)
                for ref in ill_refs:
                    icon_candidates.append(f"gfx/interface/illustrations/men_at_arms_small/{ref}.dds")
                icon_candidates.extend([
                    f"gfx/interface/illustrations/men_at_arms_small/{mid}.dds",
                    f"gfx/interface/illustrations/men_at_arms_small/{mtype}.dds",
                ])
                image_url = (
                    assets.export_first_match(icon_candidates, "maa", max_size=(148, 92), slug=mid)
                    if assets
                    else None
                )

                maa_map[mid] = {
                    "id": mid,
                    "source_file": rel,
                    "source_tag": source_tag,
                    "type": mtype,
                    "type_zh": mtype_zh,
                    "type_order": MAA_TYPE_ORDER.get(mtype, 99),
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "damage": damage,
                    "toughness": toughness,
                    "pursuit": pursuit,
                    "screen": screen,
                    "siege_value": siege_value,
                    "siege_tier": siege_tier,
                    "stack": stack,
                    "max_regiments": int(max_regiments) if max_regiments is not None else None,
                    "buy_cost": buy_cost,
                    "low_maint": low_maint,
                    "high_maint": high_maint,
                    "counters": counters,
                    "terrain_bonuses": terrain_bonuses,
                    "can_recruit": can_recruit,
                    "image_url": image_url,
                    "raw_script": child.raw_slice(text).strip(),
                }

    maa_list = sorted(maa_map.values(), key=lambda m: (m["type_order"], -m["damage"], m["name_zh"]))

    type_counts: Dict[str, int] = {}
    type_orders: Dict[str, int] = {}
    for m in maa_list:
        type_counts[m["type_zh"]] = type_counts.get(m["type_zh"], 0) + 1
        type_orders[m["type_zh"]] = m["type_order"]

    return {
        "maa": maa_list,
        "types": [
            {"name": k, "count": v}
            for k, v in sorted(type_counts.items(), key=lambda kv: (type_orders.get(kv[0], 99), kv[0]))
        ],
    }

"""Extract CK3 1.21 Buildings & Special Buildings, collapsing upgrade chains into clean lines."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .assets import AssetExporter
from .clausewitz import parse_text, resolve_local_vars
from .localization import LocalizationStore
from .modifiers import extract_modifiers_from_block
from .translator import ScriptRegistry, TranslationContext, translate_trigger_block


BUILDING_CATEGORIES = [
    ("special", "特殊建筑与世界奇观", 1),
    ("duchy", "公国首府与官署建筑", 2),
    ("great_district", "宏伟区划与商埠/贸易站建筑", 3),
    ("holding", "地产主建筑（城堡 / 城市 / 寺庙 / 部落等）", 4),
    ("regular_district", "常规与资源区划建筑", 5),
    ("other", "其他特殊/活动建筑", 6),
]
CAT_MAP = {cid: (label, order) for cid, label, order in BUILDING_CATEGORIES}


def _classify_building(rel_path: str) -> tuple[str, str, int]:
    p = rel_path.lower().replace("\\", "/")
    if "special_buildings" in p or "great_project" in p or "pam_buildings" in p or "ach_buildings" in p:
        return "special", *CAT_MAP["special"]
    if "duchy_" in p:
        return "duchy", *CAT_MAP["duchy"]
    if any(k in p for k in ("great_district", "entrepot_district", "trade_post")):
        return "great_district", *CAT_MAP["great_district"]
    if "holding_buildings" in p or "regular_primary_buildings" in p:
        return "holding", *CAT_MAP["holding"]
    if any(k in p for k in ("regular_district", "resource_district", "holding_district")):
        return "regular_district", *CAT_MAP["regular_district"]
    return "other", *CAT_MAP["other"]


def _extract_building_cost(node, scripts: ScriptRegistry, lvars: Dict[str, str]) -> str:
    parts: List[str] = []
    # Newer CK3 1.21 `cost = { gold = ... piety = ... }`
    c_block = node.get("cost")
    res_map = {"gold": "金钱", "prestige": "威望", "piety": "虔诚", "treasury": "国库", "herd": "畜群"}
    if c_block and c_block.is_block:
        for c in c_block.children:
            if c.key in res_map and isinstance(c.value, str):
                v = lvars.get(c.value, c.value) if c.value.startswith("@") else c.value
                v = scripts.script_values.get(v, v)
                parts.append(f"{res_map[c.key]} {v}")
    # Legacy flat `cost_gold = ...`
    for fk, label in (("cost_gold", "金钱"), ("cost_prestige", "威望"), ("cost_piety", "虔诚")):
        val = node.get_str(fk)
        if val:
            v = lvars.get(val, val) if val.startswith("@") else val
            v = scripts.script_values.get(v, v)
            parts.append(f"{label} {v}")
    return " / ".join(parts)


def extract_buildings_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    mod_dirs: Optional[List[Path]] = None,
    assets: Optional[AssetExporter] = None,
) -> Dict[str, Any]:
    roots = [game_dir] + (mod_dirs or [])
    raw_buildings: Dict[str, Dict[str, Any]] = {}

    for root in roots:
        folder = root / "common" / "buildings"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            rel = str(p.relative_to(root)).replace("\\", "/")
            if "background_graphics" in rel.lower():
                continue
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            ast = parse_text(text)
            lvars = resolve_local_vars(ast)
            cat_id, cat_zh, cat_order = _classify_building(rel)

            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                bid = child.key

                name_zh, name_en = loc.get_pair(f"building_{bid}")
                if name_zh == f"building_{bid}":
                    name_zh, name_en = loc.get_pair(f"building_type_{bid}")
                if name_zh == f"building_type_{bid}":
                    name_zh, name_en = loc.get_pair(bid)

                desc_zh, desc_en = loc.get_pair(f"building_{bid}_desc")
                if desc_zh == f"building_{bid}_desc":
                    desc_zh, desc_en = loc.get_pair(f"building_type_{bid}_desc")
                if desc_zh.endswith("_desc"):
                    desc_zh, desc_en = "", ""

                mods: List[str] = []
                mods.extend(extract_modifiers_from_block(child.get("character_modifier"), loc, scripts, lvars, "持有者"))
                mods.extend(extract_modifiers_from_block(child.get("county_modifier"), loc, scripts, lvars, "伯爵领"))
                mods.extend(extract_modifiers_from_block(child.get("province_modifier"), loc, scripts, lvars, "地产"))
                mods.extend(extract_modifiers_from_block(child.get("duchy_capital_county_modifier"), loc, scripts, lvars, "公国"))
                mods.extend(extract_modifiers_from_block(child.get("county_holder_character_modifier"), loc, scripts, lvars, "伯爵领主"))
                mods.extend(extract_modifiers_from_block(child.get("province_culture_modifier"), loc, scripts, lvars, "文化"))

                cost_str = _extract_building_cost(child, scripts, lvars)
                next_b = child.get_str("next_building")

                ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=lvars, max_expand_depth=1)
                can_construct = translate_trigger_block(
                    child.get("can_construct_potential") or child.get("can_construct"), ctx
                )

                # Icon
                type_icon = child.get_str("type_icon")
                icon_candidates: List[str] = []
                if type_icon:
                    clean_ic = type_icon.strip('"')
                    if clean_ic.startswith("gfx/"):
                        icon_candidates.append(clean_ic)
                    else:
                        icon_candidates.append(f"gfx/interface/icons/building_types/{clean_ic}")
                        icon_candidates.append(f"gfx/interface/icons/building_types/special_buildings/{clean_ic}")
                image_url = (
                    assets.export_first_match(icon_candidates, "buildings", max_size=(64, 64))
                    if (assets and icon_candidates)
                    else None
                )

                raw_buildings[bid] = {
                    "id": bid,
                    "source_file": rel,
                    "category_id": cat_id,
                    "category_zh": cat_zh,
                    "category_order": cat_order,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "cost": cost_str,
                    "modifiers": mods,
                    "can_construct": can_construct,
                    "next_building": next_b,
                    "image_url": image_url,
                    "raw_script": child.raw_slice(text).strip(),
                }

    # Collapse `next_building` upgrade chains into multi-tier Building Lines!
    next_targets: Set[str] = {
        b["next_building"] for b in raw_buildings.values() if b.get("next_building") in raw_buildings
    }
    roots_ids = [bid for bid in raw_buildings if bid not in next_targets]

    lines: List[Dict[str, Any]] = []
    visited: Set[str] = set()

    for root_id in roots_ids:
        if root_id in visited:
            continue
        tiers: List[Dict[str, Any]] = []
        curr: Optional[str] = root_id
        guard = 0
        while curr and curr in raw_buildings and curr not in visited and guard < 16:
            visited.add(curr)
            b = raw_buildings[curr]
            tiers.append({
                "id": b["id"],
                "level": len(tiers) + 1,
                "name_zh": b["name_zh"],
                "cost": b["cost"],
                "modifiers": b["modifiers"],
            })
            curr = b.get("next_building")
            guard += 1

        head = raw_buildings[root_id]
        tail = raw_buildings[tiers[-1]["id"]]
        # Use building_type_<base> name if available, otherwise Lv.1 name
        base_id = root_id[:-3] if root_id.endswith("_01") else root_id
        line_name_zh, line_name_en = loc.get_pair(f"building_type_{base_id}")
        if line_name_zh == f"building_type_{base_id}":
            line_name_zh, line_name_en = head["name_zh"], head["name_en"]

        lines.append({
            "id": root_id,
            "source_file": head["source_file"],
            "category_id": head["category_id"],
            "category_zh": head["category_zh"],
            "category_order": head["category_order"],
            "name_zh": line_name_zh,
            "name_en": line_name_en,
            "desc_zh": head["desc_zh"] or tail["desc_zh"],
            "max_level": len(tiers),
            "tiers": tiers,
            "can_construct": head["can_construct"],
            "image_url": head["image_url"] or tail["image_url"],
            "raw_script": head["raw_script"],
        })

    lines.sort(key=lambda x: (x["category_order"], -x["max_level"], x["name_zh"]))

    cat_counts: Dict[str, int] = {}
    cat_orders: Dict[str, int] = {}
    for ln in lines:
        cat_counts[ln["category_zh"]] = cat_counts.get(ln["category_zh"], 0) + 1
        cat_orders[ln["category_zh"]] = ln["category_order"]

    return {
        "buildings": lines,
        "raw_levels_total": len(raw_buildings),
        "categories": [
            {"name": k, "count": v}
            for k, v in sorted(cat_counts.items(), key=lambda kv: (cat_orders.get(kv[0], 99), kv[0]))
        ],
    }

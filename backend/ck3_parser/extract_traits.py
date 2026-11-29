"""Extract CK3 Character Traits."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .assets import AssetExporter
from .clausewitz import parse_text, resolve_local_vars
from .localization import LocalizationStore
from .modifiers import (
    extract_dynamic_loc_pair,
    extract_modifiers_from_block,
    format_modifier_value,
    resolve_modifier_label,
)
from .translator import ScriptRegistry


TRAIT_CATEGORY_ZH = {
    "personality": "性格特质",
    "education": "教育特质",
    "lifestyle": "生活方式特质",
    "commander": "指挥官特质",
    "winter_commander": "冬季指挥官特质",
    "fame": "声望与事迹特质",
    "health": "健康与疾病特质",
    "physical": "先天与外貌特质",
    "childhood": "童年特质",
    "court_type": "宫廷类型特质",
}

TRAIT_META_KEYS = {
    "category",
    "group",
    "level",
    "minimum_age",
    "maximum_age",
    "ruler_designer_cost",
    "genetic",
    "good",
    "physical",
    "birth",
    "random_creation",
    "random_creation_weight",
    "inherit_chance",
    "both_parent_has_trait_inherit_chance",
    "enables_inbred",
    "incapacitating",
    "immortal",
    "shown_in_ruler_designer",
    "shown_in_encyclopedia",
    "add_commander_trait",
    "fame",
    "flag",
    "opposites",
    "desc",
    "name",
    "icon",
    "index",
    "tracks",
    "track",
    "compatibility",
    "culture_modifier",
    "faith_modifier",
    "triggered_opinion",
    "ai_boldness",
    "ai_compassion",
    "ai_energy",
    "ai_greed",
    "ai_honor",
    "ai_rationality",
    "ai_sociability",
    "ai_vengefulness",
    "ai_zeal",
    "potential",
    "can_have_children",
    "disables_combat_leadership",
    "blocks_from_claim_throne",
    "valid_sex",
    "same_opinion",
    "opposite_opinion",
    "same_opinion_if_same_faith",
}


TRAIT_CATEGORY_ORDER = {
    "personality": 1,
    "education": 2,
    "lifestyle": 3,
    "commander": 4,
    "winter_commander": 5,
    "physical": 6,
    "fame": 7,
    "health": 8,
    "childhood": 9,
    "court_type": 10,
}


def _extract_icon_filename(node) -> Optional[str]:
    if node is None:
        return None
    if isinstance(node.value, str):
        return node.value
    if node.is_block:
        for c in node.children:
            if c.key == "desc" and isinstance(c.value, str) and c.value.endswith(".dds"):
                return c.value
            if c.is_block:
                found = _extract_icon_filename(c)
                if found:
                    return found
    return None


def extract_traits_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    decisions: List[Dict[str, Any]],
    mod_dirs: Optional[List[Path]] = None,
    assets: Optional[AssetExporter] = None,
) -> Dict[str, Any]:
    roots = [game_dir] + (mod_dirs or [])
    traits_map: Dict[str, Dict[str, Any]] = {}

    for root in roots:
        folder = root / "common" / "traits"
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
                tid = child.key
                if child.get_str("shown_in_encyclopedia") == "no":
                    continue

                cat = child.get_str("category", "other") or "other"
                cat_zh = TRAIT_CATEGORY_ZH.get(cat, "其他特质")

                name_zh, name_en = extract_dynamic_loc_pair(
                    child.get("name"), [f"trait_{tid}", tid], loc
                )
                desc_zh, desc_en = extract_dynamic_loc_pair(
                    child.get("desc"),
                    [f"trait_{tid}_desc", f"trait_{tid}_character_desc", f"{tid}_desc"],
                    loc,
                )
                if desc_zh.endswith("_desc"):
                    desc_zh, desc_en = "", ""

                # Extract top-level stat & modifier pairs (skip AI behavior weights)
                modifiers: List[str] = []
                for c in child.children:
                    if not c.key or c.key in TRAIT_META_KEYS or c.key.startswith("ai_"):
                        continue
                    if isinstance(c.value, str):
                        label = resolve_modifier_label(c.key, loc)
                        val_str = format_modifier_value(c.key, c.value, scripts, lvars)
                        modifiers.append(f"{label}：{val_str}")

                same_op = child.get_str("same_opinion")
                if same_op:
                    modifiers.append(f"同特质好感：{format_modifier_value('same_opinion', same_op, scripts, lvars)}")
                opp_op = child.get_str("opposite_opinion")
                if opp_op:
                    modifiers.append(f"相反特质好感：{format_modifier_value('opposite_opinion', opp_op, scripts, lvars)}")

                # Opposites
                opposites: List[str] = []
                opp_block = child.get("opposites")
                if opp_block and opp_block.is_block:
                    for oc in opp_block.children:
                        oid = oc.key or (oc.value if isinstance(oc.value, str) else None)
                        if oid:
                            opposites.append(oid)

                # Tiered XP tracks (e.g. hastiluder, blademaster, pilgrim)
                tracks: List[Dict[str, Any]] = []
                tracks_block = child.get("tracks")
                if tracks_block and tracks_block.is_block:
                    for tr_node in tracks_block.children:
                        if not tr_node.key or not tr_node.is_block:
                            continue
                        tr_name = loc.entity_name(f"trait_track_{tr_node.key}")
                        if tr_name == f"trait_track_{tr_node.key}":
                            tr_name = loc.entity_name(tr_node.key)
                        tiers = []
                        for tier_node in tr_node.children:
                            if tier_node.key and tier_node.is_block:
                                tmods = extract_modifiers_from_block(tier_node, loc, scripts, lvars)
                                if tmods:
                                    tiers.append({"xp": tier_node.key, "modifiers": tmods})
                        if tiers:
                            tracks.append({"id": tr_node.key, "name_zh": tr_name, "tiers": tiers})

                single_track = child.get("track")
                if single_track and single_track.is_block:
                    tiers = []
                    for tier_node in single_track.children:
                        if tier_node.key and tier_node.is_block:
                            tmods = extract_modifiers_from_block(tier_node, loc, scripts, lvars)
                            if tmods:
                                tiers.append({"xp": tier_node.key, "modifiers": tmods})
                    if tiers:
                        tracks.append({"id": tid, "name_zh": "经验进阶", "tiers": tiers})

                rd_cost_str = child.get_str("ruler_designer_cost")
                rd_cost = int(rd_cost_str) if (rd_cost_str and rd_cost_str.lstrip("-").isdigit()) else None

                icon_file = _extract_icon_filename(child.get("icon"))
                icon_candidates: List[str] = []
                if icon_file:
                    if "/" in icon_file:
                        icon_candidates.append(icon_file)
                    else:
                        icon_candidates.append(f"gfx/interface/icons/traits/{icon_file}")
                        if not icon_file.endswith(".dds"):
                            icon_candidates.append(f"gfx/interface/icons/traits/{icon_file}.dds")
                icon_candidates.append(f"gfx/interface/icons/traits/{tid}.dds")
                grp_val = child.get_str("group")
                lvl_val = child.get_str("level")
                if grp_val and lvl_val:
                    icon_candidates.append(f"gfx/interface/icons/traits/{grp_val}_{lvl_val}.dds")
                image_url = (
                    assets.export_first_match(icon_candidates, "traits", max_size=(64, 64), slug=tid)
                    if assets
                    else None
                )

                traits_map[tid] = {
                    "id": tid,
                    "source_file": rel,
                    "category": cat,
                    "category_zh": cat_zh,
                    "category_order": TRAIT_CATEGORY_ORDER.get(cat, 99),
                    "group": grp_val,
                    "level": int(lvl_val) if (lvl_val or "").isdigit() else None,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "ruler_designer_cost": rd_cost,
                    "is_genetic": child.get_str("genetic") == "yes",
                    "is_good": child.get_str("good") == "yes",
                    "modifiers": modifiers,
                    "opposites_ids": opposites,
                    "opposites": [],
                    "tracks": tracks,
                    "related_decisions": [],
                    "image_url": image_url,
                    "raw_script": child.raw_slice(text).strip(),
                }

    # Resolve opposite trait names
    for tr in traits_map.values():
        tr["opposites"] = [
            {"id": oid, "name_zh": traits_map[oid]["name_zh"] if oid in traits_map else loc.entity_name(oid, "trait")}
            for oid in tr.pop("opposites_ids", [])
        ]

    # Backlink decisions referencing each trait
    for d in decisions:
        if d.get("is_debug"):
            continue
        ent_traits = set(d.get("entities", {}).get("traits", []))
        if not ent_traits:
            continue
        for tr in traits_map.values():
            if tr["name_zh"] in ent_traits:
                if d["id"] not in tr["related_decisions"]:
                    tr["related_decisions"].append(d["id"])

    traits_list = sorted(
        traits_map.values(),
        key=lambda t: (t["category_order"], t["group"] or t["name_zh"], t["level"] or 0, t["name_zh"]),
    )

    cat_counts: Dict[str, int] = {}
    cat_order_map: Dict[str, int] = {}
    for t in traits_list:
        cat_counts[t["category_zh"]] = cat_counts.get(t["category_zh"], 0) + 1
        cat_order_map[t["category_zh"]] = t["category_order"]

    return {
        "traits": traits_list,
        "categories": [
            {"name": k, "count": v}
            for k, v in sorted(cat_counts.items(), key=lambda kv: (cat_order_map.get(kv[0], 99), kv[0]))
        ],
    }

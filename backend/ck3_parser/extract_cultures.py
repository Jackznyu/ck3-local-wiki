"""Extract CK3 Cultures, Cultural Traditions, and Cultural Innovations."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .assets import AssetExporter
from .clausewitz import Node, parse_text, resolve_local_vars
from .localization import LocalizationStore
from .modifiers import extract_dynamic_loc_pair, extract_modifiers_from_block, resolve_parameter_text
from .translator import ScriptRegistry, TranslationContext, translate_trigger_block


TRADITION_CATEGORY_ZH = {
    "combat": "战争与军事",
    "realm": "领地与治理",
    "ritual": "仪式与信仰",
    "societal": "社会与风俗",
    "regional": "地区特色",
}

INNOVATION_GROUP_ZH = {
    "culture_group_military": "军事革新",
    "culture_group_civic": "内政革新",
    "culture_group_regional": "地区与文化特色革新",
}

ERA_ORDER = {
    "culture_era_tribal": 1,
    "culture_era_early_medieval": 2,
    "culture_era_high_medieval": 3,
    "culture_era_late_medieval": 4,
}


TRADITION_CATEGORY_ORDER = {
    "combat": 1,
    "realm": 2,
    "ritual": 3,
    "societal": 4,
    "regional": 5,
}


def extract_culture_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    decisions: List[Dict[str, Any]],
    mod_dirs: Optional[List[Path]] = None,
    assets: Optional[AssetExporter] = None,
) -> Dict[str, Any]:
    roots = [game_dir] + (mod_dirs or [])

    # 1. Extract Cultural Traditions
    traditions_map: Dict[str, Dict[str, Any]] = {}
    for root in roots:
        folder = root / "common" / "culture" / "traditions"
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
                cat = child.get_str("category", "societal") or "societal"
                name_zh, name_en = extract_dynamic_loc_pair(
                    child.get("name"), [f"{tid}_name", tid], loc
                )
                desc_zh, desc_en = extract_dynamic_loc_pair(
                    child.get("desc"), [f"{tid}_desc"], loc
                )
                if desc_zh == f"{tid}_desc":
                    desc_zh, desc_en = "", ""

                # Parameters
                params: List[str] = []
                p_block = child.get("parameters")
                if p_block and p_block.is_block:
                    for pc in p_block.children:
                        if pc.key:
                            params.append(
                                resolve_parameter_text(pc.key, loc, ["culture_parameter_"])
                            )

                # Modifiers
                modifiers: List[str] = []
                modifiers.extend(extract_modifiers_from_block(child.get("character_modifier"), loc, scripts, lvars, "角色"))
                modifiers.extend(extract_modifiers_from_block(child.get("county_modifier"), loc, scripts, lvars, "伯爵领"))
                modifiers.extend(extract_modifiers_from_block(child.get("province_modifier"), loc, scripts, lvars, "地产"))
                for dm in child.get_all("doctrine_character_modifier"):
                    modifiers.extend(extract_modifiers_from_block(dm, loc, scripts, lvars, "教义联动"))

                ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=lvars, max_expand_depth=1)
                can_pick = translate_trigger_block(child.get("can_pick"), ctx)

                # Composite tradition medallion from layers (0 = bg, 4 = item)
                layers_node = child.get("layers")
                bg_layer = layers_node.get_str("0") if (layers_node and layers_node.is_block) else None
                item_layer = layers_node.get_str("4") if (layers_node and layers_node.is_block) else None
                image_url = (
                    assets.export_tradition_medallion(tid, bg_layer, item_layer)
                    if assets
                    else None
                )

                traditions_map[tid] = {
                    "id": tid,
                    "source_file": rel,
                    "category": cat,
                    "category_zh": TRADITION_CATEGORY_ZH.get(cat, loc.entity_name(f"tradition_group_{cat}")),
                    "category_order": TRADITION_CATEGORY_ORDER.get(cat, 9),
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "parameters": params,
                    "modifiers": modifiers,
                    "can_pick": can_pick,
                    "used_by_cultures": [],
                    "image_url": image_url,
                    "raw_script": child.raw_slice(text).strip(),
                }

    # 2. Extract Cultures
    cultures_map: Dict[str, Dict[str, Any]] = {}
    for root in roots:
        folder = root / "common" / "culture" / "cultures"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            rel = str(p.relative_to(root)).replace("\\", "/")
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            ast = parse_text(text)
            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                cid = child.key
                name_zh, name_en = loc.get_pair(cid)
                ethos_id = child.get_str("ethos", "") or ""
                heritage_id = child.get_str("heritage", "") or ""
                language_id = child.get_str("language", "") or ""
                martial_id = child.get_str("martial_custom", "") or ""

                ethos_zh = loc.entity_name(ethos_id, "heritage") if ethos_id else ""
                heritage_zh = loc.entity_name(heritage_id, "heritage") if heritage_id else "其他传承"
                language_zh = loc.entity_name(language_id, "heritage") if language_id else ""
                martial_zh = loc.entity_name(martial_id, "heritage") if martial_id else ""

                # Collect base traditions + dlc_tradition entries
                trad_refs: List[Dict[str, Any]] = []
                seen_trads: Set[str] = set()
                t_block = child.get("traditions")
                if t_block and t_block.is_block:
                    for tc in t_block.children:
                        val = tc.value if isinstance(tc.value, str) else tc.key
                        if val and val not in seen_trads:
                            seen_trads.add(val)
                            trad_refs.append({"id": val, "dlc": None, "fallback": None})
                for dt in child.get_all("dlc_tradition"):
                    if not dt.is_block:
                        continue
                    tr = dt.get_str("trait")
                    dlc = dt.get_str("requires_dlc_flag")
                    fb = dt.get_str("fallback")
                    if tr and tr not in seen_trads:
                        seen_trads.add(tr)
                        trad_refs.append({"id": tr, "dlc": dlc, "fallback": fb})

                # Enrich tradition names & populate reverse index
                enriched_trads = []
                for ref in trad_refs:
                    tinfo = traditions_map.get(ref["id"])
                    tname = tinfo["name_zh"] if tinfo else loc.entity_name(ref["id"], "tradition")
                    enriched_trads.append({**ref, "name_zh": tname})
                    if tinfo and cid not in tinfo["used_by_cultures"]:
                        tinfo["used_by_cultures"].append(cid)

                cultures_map[cid] = {
                    "id": cid,
                    "source_file": rel,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "ethos_id": ethos_id,
                    "ethos_zh": ethos_zh,
                    "heritage_id": heritage_id,
                    "heritage_zh": heritage_zh,
                    "language_id": language_id,
                    "language_zh": language_zh,
                    "martial_zh": martial_zh,
                    "traditions": enriched_trads,
                    "related_decisions": [],
                    "raw_script": child.raw_slice(text).strip(),
                }

    # 3. Extract Cultural Innovations
    innovations_map: Dict[str, Dict[str, Any]] = {}
    for root in roots:
        folder = root / "common" / "culture" / "innovations"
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
                iid = child.key
                name_zh, name_en = loc.get_pair(iid)
                desc_zh, desc_en = loc.get_pair(f"{iid}_desc")
                if desc_zh == f"{iid}_desc":
                    desc_zh, desc_en = "", ""

                era_id = child.get_str("culture_era", "culture_era_tribal") or "culture_era_tribal"
                era_zh = loc.entity_name(era_id)
                grp_id = child.get_str("group", "culture_group_civic") or "culture_group_civic"
                grp_zh = INNOVATION_GROUP_ZH.get(grp_id, loc.entity_name(grp_id))
                region_id = child.get_str("region")
                region_zh = loc.entity_name(region_id, "region") if region_id else ""

                unlocks: List[str] = []
                for c in child.children:
                    if not c.key or not isinstance(c.value, str):
                        continue
                    if c.key == "unlock_maa":
                        unlocks.append(f"解锁兵种：{loc.entity_name(c.value)}")
                    elif c.key == "unlock_building":
                        unlocks.append(f"解锁建筑：{loc.entity_name(c.value, 'building')}")
                    elif c.key == "unlock_law":
                        unlocks.append(f"解锁法律：{loc.entity_name(c.value)}")
                    elif c.key == "unlock_casus_belli":
                        unlocks.append(f"解锁宣战理由：{loc.entity_name(c.value)}")
                    elif c.key == "unlock_decision":
                        unlocks.append(f"解锁决议：{loc.entity_name(c.value)}")
                    elif c.key == "custom":
                        unlocks.append(loc.get(c.value, "zh"))

                modifiers = extract_modifiers_from_block(child.get("modifier"), loc, scripts, lvars)

                ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=lvars, max_expand_depth=1)
                potential = translate_trigger_block(child.get("potential"), ctx)

                raw_icon = child.get_str("icon")
                if raw_icon and raw_icon.startswith("@") and raw_icon in lvars:
                    raw_icon = lvars[raw_icon]
                image_url = (
                    assets.export_dds(raw_icon, "innovations", max_size=(120, 84))
                    if (assets and raw_icon)
                    else None
                )

                innovations_map[iid] = {
                    "id": iid,
                    "source_file": rel,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "era_id": era_id,
                    "era_zh": era_zh,
                    "era_order": ERA_ORDER.get(era_id, 9),
                    "group_id": grp_id,
                    "group_zh": grp_zh,
                    "region_zh": region_zh,
                    "unlocks": unlocks,
                    "modifiers": modifiers,
                    "potential": potential,
                    "image_url": image_url,
                    "raw_script": child.raw_slice(text).strip(),
                }

    # 4. Backlink decisions to cultures (matching culture name or heritage name in decision entities)
    for d in decisions:
        if d.get("is_debug"):
            continue
        ent_cultures = set(d.get("entities", {}).get("cultures", []))
        if not ent_cultures:
            continue
        for cult in cultures_map.values():
            if cult["name_zh"] in ent_cultures or cult["heritage_zh"] in ent_cultures:
                if d["id"] not in cult["related_decisions"]:
                    cult["related_decisions"].append(d["id"])

    cultures_list = sorted(cultures_map.values(), key=lambda c: (c["heritage_zh"], c["name_zh"]))
    traditions_list = sorted(traditions_map.values(), key=lambda t: (t["category_order"], -len(t["used_by_cultures"]), t["name_zh"]))
    innovations_list = sorted(innovations_map.values(), key=lambda i: (i["era_order"], i["group_zh"], i["name_zh"]))

    # Collect filter facets
    heritage_counts: Dict[str, int] = {}
    for c in cultures_list:
        heritage_counts[c["heritage_zh"]] = heritage_counts.get(c["heritage_zh"], 0) + 1

    cat_counts: Dict[str, int] = {}
    for t in traditions_list:
        cat_counts[t["category_zh"]] = cat_counts.get(t["category_zh"], 0) + 1

    era_counts: Dict[str, int] = {}
    for inn in innovations_list:
        era_counts[inn["era_zh"]] = era_counts.get(inn["era_zh"], 0) + 1

    return {
        "cultures": cultures_list,
        "traditions": traditions_list,
        "innovations": innovations_list,
        "heritages": [
            {"name": k, "count": v}
            for k, v in sorted(heritage_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "tradition_categories": [
            {"name": k, "count": v}
            for k, v in sorted(cat_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "eras": [
            {"name": k, "count": v}
            for k, v in sorted(era_counts.items(), key=lambda kv: kv[0])
        ],
    }

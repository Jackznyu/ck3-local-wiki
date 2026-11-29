"""Extract CK3 1.21 Religions, Faiths, Tenets, and Holy Sites."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .assets import AssetExporter
from .clausewitz import parse_text, resolve_local_vars
from .localization import LocalizationStore
from .modifiers import extract_dynamic_loc_pair, extract_modifiers_from_block, resolve_parameter_text
from .translator import ScriptRegistry, TranslationContext, translate_trigger_block


def _list_block_values(block) -> List[str]:
    if block is None or not block.is_block:
        return []
    vals: List[str] = []
    for c in block.children:
        v = c.value if isinstance(c.value, str) else c.key
        if v:
            vals.append(v)
    return vals


FAMILY_ORDER = {
    "rf_abrahamic": 1,
    "rf_eastern": 2,
    "rf_pagan": 3,
}


def extract_religion_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    decisions: List[Dict[str, Any]],
    mod_dirs: Optional[List[Path]] = None,
    assets: Optional[AssetExporter] = None,
) -> Dict[str, Any]:
    roots = [game_dir] + (mod_dirs or [])

    # 1. Religion Families
    families_map: Dict[str, str] = {}
    for root in roots:
        folder = root / "common" / "religion" / "religion_family_types"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            ast = parse_text(p.read_text(encoding="utf-8-sig", errors="replace"))
            for child in ast.children:
                if child.key and not child.key.startswith("@") and child.is_block:
                    name_zh, _ = loc.get_pair(child.key)
                    families_map[child.key] = name_zh

    # 2. Religions
    religions_map: Dict[str, Dict[str, Any]] = {}
    for root in roots:
        folder = root / "common" / "religion" / "religion_types"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            ast = parse_text(p.read_text(encoding="utf-8-sig", errors="replace"))
            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                rid = child.key
                details = child.get("religion_details")
                fam_id = details.get_str("family", "rf_pagan") if (details and details.is_block) else "rf_pagan"
                fam_zh = families_map.get(fam_id, loc.entity_name(fam_id))
                name_zh, name_en = loc.get_pair(rid)
                default_doctrines = [
                    d.value for d in child.get_all("doctrine") if isinstance(d.value, str)
                ]
                religions_map[rid] = {
                    "id": rid,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "family_id": fam_id,
                    "family_zh": fam_zh,
                    "default_doctrines": default_doctrines,
                }

    # 3. Tenets
    tenets_map: Dict[str, Dict[str, Any]] = {}
    for root in roots:
        folder = root / "common" / "religion" / "tenet_types"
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
                name_zh, name_en = extract_dynamic_loc_pair(
                    child.get("name"), [f"{tid}_name", f"{tid}_default_name", tid], loc
                )
                desc_zh, desc_en = extract_dynamic_loc_pair(
                    child.get("desc"), [f"{tid}_desc", f"{tid}_default_desc"], loc
                )
                if desc_zh.endswith("_desc"):
                    desc_zh, desc_en = "", ""

                params: List[str] = []
                p_block = child.get("parameters")
                if p_block and p_block.is_block:
                    for pc in p_block.children:
                        if pc.key:
                            params.append(
                                resolve_parameter_text(
                                    pc.key,
                                    loc,
                                    ["doctrine_parameter_", "tenet_parameter_", ""],
                                )
                            )

                modifiers: List[str] = []
                modifiers.extend(extract_modifiers_from_block(child.get("character_modifier"), loc, scripts, lvars, "角色"))
                modifiers.extend(extract_modifiers_from_block(child.get("county_modifier"), loc, scripts, lvars, "伯爵领"))

                ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=lvars, max_expand_depth=1)
                can_pick = translate_trigger_block(child.get("can_pick"), ctx)

                icon_key = child.get_str("icon") or tid
                image_url = (
                    assets.export_first_match(
                        [
                            f"gfx/interface/icons/faith_tenets/{icon_key}.dds",
                            f"gfx/interface/icons/faith_tenets/{tid}.dds",
                        ],
                        "tenets",
                        max_size=(96, 128),
                        slug=tid,
                    )
                    if assets
                    else None
                )

                tenets_map[tid] = {
                    "id": tid,
                    "source_file": rel,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "parameters": params,
                    "modifiers": modifiers,
                    "can_pick": can_pick,
                    "used_by_faiths": [],
                    "image_url": image_url,
                    "raw_script": child.raw_slice(text).strip(),
                }

    # 4. Holy Sites
    holy_sites_map: Dict[str, Dict[str, Any]] = {}
    for root in roots:
        folder = root / "common" / "religion" / "holy_site_types"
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
                hid = child.key
                is_dynamic = child.get_str("is_dynamic") == "yes"
                county_id = child.get_str("county", "") or ""
                barony_id = child.get_str("barony", "") or ""
                name_zh, name_en = loc.get_pair(f"holy_site_{hid}_name")
                if name_zh == f"holy_site_{hid}_name":
                    name_zh, name_en = loc.get_pair(county_id or hid)
                county_zh = loc.entity_name(county_id, "title") if county_id else ""
                barony_zh = loc.entity_name(barony_id, "title") if barony_id else ""

                faith_mods = extract_modifiers_from_block(
                    child.get("faith_character_modifier") or child.get("character_modifier"),
                    loc,
                    scripts,
                    lvars,
                )
                faith_scaled_mods = extract_modifiers_from_block(
                    child.get("faith_character_modifier_scaled"),
                    loc,
                    scripts,
                    lvars,
                )
                holder_mods = extract_modifiers_from_block(
                    child.get("county_holder_character_modifier"),
                    loc,
                    scripts,
                    lvars,
                )
                county_scaled_mods = extract_modifiers_from_block(
                    child.get("county_modifier_scaled"),
                    loc,
                    scripts,
                    lvars,
                )
                params: List[str] = []
                p_block = child.get("parameters")
                if p_block and p_block.is_block:
                    for pc in p_block.children:
                        val = pc.key or (pc.value if isinstance(pc.value, str) else None)
                        if val:
                            params.append(
                                resolve_parameter_text(val, loc, ["holy_site_parameter_", ""])
                            )

                holy_sites_map[hid] = {
                    "id": hid,
                    "source_file": rel,
                    "is_dynamic": is_dynamic,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "county_id": county_id,
                    "county_zh": county_zh,
                    "barony_zh": barony_zh,
                    "faith_modifiers": faith_mods,
                    "faith_scaled_modifiers": faith_scaled_mods,
                    "holder_modifiers": holder_mods,
                    "county_scaled_modifiers": county_scaled_mods,
                    "parameters": params,
                    "used_by_faiths": [],
                    "raw_script": child.raw_slice(text).strip(),
                }

    # 4.5 Rite Types (CK3 1.21 faiths can delegate core tenets/doctrines to `main_rite`)
    rites_map: Dict[str, Dict[str, Any]] = {}
    for root in roots:
        folder = root / "common" / "religion" / "rite_types"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            ast = parse_text(p.read_text(encoding="utf-8-sig", errors="replace"))
            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                rid = child.key
                r_tenets = _list_block_values(child.get("tenets"))
                for pair in child.get_all("tenet_selection_pair"):
                    if pair.is_block:
                        t_main = pair.get_str("tenet")
                        if t_main and t_main not in r_tenets:
                            r_tenets.append(t_main)
                r_docs = _list_block_values(child.get("doctrines"))
                r_icon = child.get_str("icon")
                rites_map[rid] = {"tenets": r_tenets, "doctrines": r_docs, "icon": r_icon}

    # 5. Faiths
    faiths_map: Dict[str, Dict[str, Any]] = {}
    for root in roots:
        folder = root / "common" / "religion" / "faith_types"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            rel = str(p.relative_to(root)).replace("\\", "/")
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            ast = parse_text(text)
            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                fid = child.key
                details = child.get("faith_details")
                rel_id = details.get_str("religion", "") if (details and details.is_block) else ""
                rel_info = religions_map.get(rel_id, {})
                rel_zh = rel_info.get("name_zh", loc.entity_name(rel_id))
                fam_id = rel_info.get("family_id", "rf_pagan")
                fam_zh = rel_info.get("family_zh", loc.entity_name(fam_id))

                name_zh, name_en = loc.get_pair(fid)
                desc_zh, desc_en = loc.get_pair(f"{fid}_desc")
                if desc_zh == f"{fid}_desc":
                    desc_zh, desc_en = "", ""

                tenet_ids = _list_block_values(child.get("tenets"))
                for pair in child.get_all("tenet_selection_pair"):
                    if pair.is_block:
                        t_main = pair.get_str("tenet")
                        if t_main and t_main not in tenet_ids:
                            tenet_ids.append(t_main)

                main_rite = child.get_str("main_rite")
                if main_rite and main_rite in rites_map:
                    for rt in rites_map[main_rite]["tenets"]:
                        if rt not in tenet_ids:
                            tenet_ids.append(rt)

                tenet_refs = []
                for tid in tenet_ids:
                    tinfo = tenets_map.get(tid)
                    tname = tinfo["name_zh"] if tinfo else loc.entity_name(tid)
                    tenet_refs.append({"id": tid, "name_zh": tname})
                    if tinfo and fid not in tinfo["used_by_faiths"]:
                        tinfo["used_by_faiths"].append(fid)

                eminent_ids = _list_block_values(child.get("eminent_holy_sites"))
                normal_hs_ids = _list_block_values(child.get("holy_sites"))
                hs_refs = []
                seen_hs: Set[str] = set()
                for hid, is_eminent in [(x, True) for x in eminent_ids] + [(x, False) for x in normal_hs_ids]:
                    if hid in seen_hs:
                        continue
                    seen_hs.add(hid)
                    hinfo = holy_sites_map.get(hid)
                    hname = hinfo["name_zh"] if hinfo else loc.entity_name(hid)
                    hs_refs.append({"id": hid, "name_zh": hname, "eminent": is_eminent})
                    if hinfo and fid not in hinfo["used_by_faiths"]:
                        hinfo["used_by_faiths"].append(fid)

                doc_ids = _list_block_values(child.get("doctrines"))
                if not doc_ids:
                    doc_ids = [d.value for d in child.get_all("doctrine") if isinstance(d.value, str)]
                if main_rite and main_rite in rites_map:
                    for rd in rites_map[main_rite]["doctrines"]:
                        if rd not in doc_ids:
                            doc_ids.append(rd)
                doctrines_zh = [loc.entity_name(f"{did}_name") if loc.has_key(f"{did}_name") else loc.entity_name(did) for did in doc_ids]

                icon_candidates: List[str] = []
                if details and details.is_block:
                    d_icon = details.get_str("icon")
                    if d_icon:
                        icon_candidates.append(f"gfx/interface/icons/faith/{d_icon}.dds")
                if main_rite and main_rite in rites_map and rites_map[main_rite].get("icon"):
                    ri = rites_map[main_rite]["icon"]
                    icon_candidates.append(f"gfx/interface/icons/faith/{ri}.dds")
                    icon_candidates.append(f"gfx/interface/icons/faith/{ri}_01.dds")
                icon_candidates.extend([
                    f"gfx/interface/icons/faith/{fid}.dds",
                    f"gfx/interface/icons/faith/{fid}_01.dds",
                ])
                image_url = (
                    assets.export_first_match(icon_candidates, "faiths", max_size=(72, 72), slug=fid)
                    if assets
                    else None
                )

                faiths_map[fid] = {
                    "id": fid,
                    "source_file": rel,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "religion_id": rel_id,
                    "religion_zh": rel_zh,
                    "family_id": fam_id,
                    "family_zh": fam_zh,
                    "family_order": FAMILY_ORDER.get(fam_id, 9),
                    "tenets": tenet_refs,
                    "holy_sites": hs_refs,
                    "doctrines_zh": doctrines_zh,
                    "related_decisions": [],
                    "image_url": image_url,
                    "raw_script": child.raw_slice(text).strip(),
                }

    # 6. Backlink decisions to faiths
    for d in decisions:
        if d.get("is_debug"):
            continue
        ent_faiths = set(d.get("entities", {}).get("faiths", []))
        if not ent_faiths:
            continue
        for faith in faiths_map.values():
            if faith["name_zh"] in ent_faiths or faith["religion_zh"] in ent_faiths:
                if d["id"] not in faith["related_decisions"]:
                    faith["related_decisions"].append(d["id"])

    faiths_list = sorted(faiths_map.values(), key=lambda f: (f["family_order"], f["religion_zh"], f["name_zh"]))
    tenets_list = sorted(tenets_map.values(), key=lambda t: (-len(t["used_by_faiths"]), t["name_zh"]))
    holy_sites_list = sorted(holy_sites_map.values(), key=lambda h: (-len(h["used_by_faiths"]), h["name_zh"]))

    fam_counts: Dict[str, int] = {}
    rel_counts: Dict[str, int] = {}
    for f in faiths_list:
        fam_counts[f["family_zh"]] = fam_counts.get(f["family_zh"], 0) + 1
        rel_counts[f["religion_zh"]] = rel_counts.get(f["religion_zh"], 0) + 1

    return {
        "faiths": faiths_list,
        "tenets": tenets_list,
        "holy_sites": holy_sites_list,
        "families": [
            {"name": k, "count": v}
            for k, v in sorted(fam_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "religions": [
            {"name": k, "count": v}
            for k, v in sorted(rel_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
    }

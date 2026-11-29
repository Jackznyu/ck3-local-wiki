"""Extract CK3 Dynasty Legacies (tracks + 1~5 tier perks) with native track illustrations."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .assets import AssetExporter
from .clausewitz import parse_text, resolve_local_vars
from .localization import LocalizationStore
from .modifiers import extract_modifiers_from_block
from .translator import ScriptRegistry, TranslationContext, translate_effect_block, translate_trigger_block


def extract_legacies_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    mod_dirs: Optional[List[Path]] = None,
    assets: Optional[AssetExporter] = None,
) -> Dict[str, Any]:
    roots = [game_dir] + (mod_dirs or [])

    # 1. Load Legacy Tracks
    tracks_map: Dict[str, Dict[str, Any]] = {}
    track_order = 0
    for root in roots:
        folder = root / "common" / "dynasty_legacies"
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
                track_order += 1
                name_zh, name_en = loc.get_pair(f"{tid}_name")
                if name_zh == f"{tid}_name":
                    name_zh, name_en = loc.get_pair(tid)
                desc_zh, desc_en = loc.get_pair(f"{tid}_desc")
                if desc_zh == f"{tid}_desc":
                    desc_zh, desc_en = "", ""

                ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=lvars, max_expand_depth=1)
                is_shown = translate_trigger_block(child.get("is_shown"), ctx)

                image_url = (
                    assets.export_first_match(
                        [f"gfx/interface/illustrations/legacy_tracks/{tid}.dds"],
                        "legacies",
                        max_size=(360, 128),
                        slug=tid,
                    )
                    if assets
                    else None
                )

                tracks_map[tid] = {
                    "id": tid,
                    "source_file": rel,
                    "order": track_order,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "is_shown": is_shown,
                    "image_url": image_url,
                    "perks": [],
                    "raw_script": child.raw_slice(text).strip(),
                }

    # 2. Load Dynasty Perks and attach to tracks
    for root in roots:
        folder = root / "common" / "dynasty_perks"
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
                pid = child.key
                track_id = child.get_str("legacy")
                if not track_id:
                    continue
                if track_id not in tracks_map:
                    tname_zh, tname_en = loc.get_pair(f"{track_id}_name")
                    tracks_map[track_id] = {
                        "id": track_id,
                        "source_file": rel,
                        "order": 999,
                        "name_zh": tname_zh,
                        "name_en": tname_en,
                        "desc_zh": "",
                        "desc_en": "",
                        "is_shown": [],
                        "image_url": None,
                        "perks": [],
                        "raw_script": "",
                    }

                name_zh, name_en = loc.get_pair(f"{pid}_name")
                if name_zh == f"{pid}_name":
                    name_zh, name_en = loc.get_pair(pid)
                desc_zh, desc_en = loc.get_pair(f"{pid}_desc")
                if desc_zh == f"{pid}_desc":
                    desc_zh, desc_en = "", ""

                # Modifiers
                mods: List[str] = []
                mods.extend(extract_modifiers_from_block(child.get("character_modifier"), loc, scripts, lvars))
                mods.extend(extract_modifiers_from_block(child.get("county_modifier"), loc, scripts, lvars, "伯爵领"))
                mods.extend(extract_modifiers_from_block(child.get("province_modifier"), loc, scripts, lvars, "地产"))

                # Custom effect description & effects
                effect_texts: List[str] = []
                eff_block = child.get("effect")
                if eff_block and eff_block.is_block:
                    for ec in eff_block.children:
                        if ec.key in ("custom_description_no_bullet", "custom_tooltip") and ec.is_block:
                            tk = ec.get_str("text")
                            if tk:
                                effect_texts.append(loc.get(tk, "zh"))
                        elif ec.key == "custom_tooltip" and isinstance(ec.value, str):
                            effect_texts.append(loc.get(ec.value, "zh"))

                # Check standard `<pid>_effect` localization key (Paradox uses this widely for dynasty perks!)
                if not effect_texts and loc.has_key(f"{pid}_effect", "zh"):
                    effect_texts.append(loc.get(f"{pid}_effect", "zh"))

                if not effect_texts and eff_block:
                    ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=lvars, max_expand_depth=0)
                    for item in translate_effect_block(eff_block, ctx):
                        effect_texts.append(item["text"])

                # Infer tier number from trailing digit (e.g. blood_legacy_1 -> 1)
                tier = len(tracks_map[track_id]["perks"]) + 1
                parts = pid.rsplit("_", 1)
                if len(parts) == 2 and parts[1].isdigit():
                    tier = int(parts[1])

                tracks_map[track_id]["perks"].append({
                    "id": pid,
                    "tier": tier,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "modifiers": mods,
                    "effects": effect_texts,
                    "raw_script": child.raw_slice(text).strip(),
                })

    tracks_list = [t for t in tracks_map.values() if t["perks"]]
    for t in tracks_list:
        t["perks"].sort(key=lambda pk: pk["tier"])
    tracks_list.sort(key=lambda t: t["order"])

    return {
        "tracks": tracks_list,
        "perks_total": sum(len(t["perks"]) for t in tracks_list),
    }

"""Extract CK3 1.21 Buildings & Special Buildings, collapsing upgrade chains with full district mapping and trade-need effects."""

from __future__ import annotations

import collections
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .assets import AssetExporter
from .clausewitz import Node, parse_text, resolve_local_vars
from .localization import LocalizationStore
from .modifiers import (
    extract_modifiers_from_block,
    resolve_numeric_value,
    resolve_parameter_text,
)
from .translator import ScriptRegistry, TranslationContext, translate_trigger_block


BUILDING_CATEGORIES = [
    ("special", "特殊建筑与世界奇观", 1),
    ("duchy", "公国首府与官署建筑", 2),
    ("great_district", "宏伟区划与货栈/贸易站建筑", 3),
    ("holding", "地产主建筑（城堡 / 城市 / 寺庙 / 部落）", 4),
    ("district_primary", "区划主建筑（住宅 / 港口 / 行会 / 村庄等）", 5),
    ("regular_district", "常规区划子建筑", 6),
    ("resource_district", "资源区划建筑", 7),
    ("other", "其他特殊/活动建筑", 8),
]
CAT_MAP = {cid: (label, order) for cid, label, order in BUILDING_CATEGORIES}

GOV_PARAM_ZH = {
    "government_is_tribal": "部落制",
    "government_is_feudal": "封建制",
    "government_is_clan": "氏族制",
    "government_is_republic": "共和制",
    "government_is_administrative": "行政制",
    "government_is_nomadic": "游牧制",
    "government_is_wanua": "瓦努阿制",
    "government_is_mandala": "曼荼罗制",
    "government_is_japan_feudal": "日本武家",
    "government_is_japan_administrative": "日本律令",
}


def _classify_building(rel_path: str) -> Tuple[str, str, int]:
    p = rel_path.lower().replace("\\", "/")
    if "special_buildings" in p or "great_project" in p or "pam_buildings" in p or "ach_buildings" in p:
        return "special", *CAT_MAP["special"]
    if "duchy_" in p:
        return "duchy", *CAT_MAP["duchy"]
    if any(k in p for k in ("great_district", "entrepot_district", "trade_post")):
        return "great_district", *CAT_MAP["great_district"]
    if "regular_primary_buildings" in p:
        return "district_primary", *CAT_MAP["district_primary"]
    if "holding_buildings" in p:
        return "holding", *CAT_MAP["holding"]
    if "resource_district" in p:
        return "resource_district", *CAT_MAP["resource_district"]
    if "regular_district" in p or "holding_district" in p:
        return "regular_district", *CAT_MAP["regular_district"]
    return "other", *CAT_MAP["other"]


def _load_district_building_map(
    roots: List[Path],
    loc: LocalizationStore,
) -> Dict[str, List[Tuple[str, str, str]]]:
    """Map root building_id -> list of (district_id, district_zh, district_type)."""
    bldg_to_dists: Dict[str, List[Tuple[str, str, str]]] = collections.defaultdict(list)
    seen: Set[Tuple[str, str]] = set()

    for root in roots:
        d_folder = root / "common" / "districts"
        if not d_folder.exists():
            continue
        for p in sorted(d_folder.glob("*.txt")):
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            ast = parse_text(text)
            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                did = child.key
                dtype = child.get_str("type") or p.stem
                dzh = loc.get(did, "zh")
                if dzh == did:
                    dzh = loc.get(f"district_{did}", "zh")
                if dzh == f"district_{did}":
                    dzh = did

                pb = child.get_str("primary_building")
                if pb and (pb, did) not in seen:
                    seen.add((pb, did))
                    bldg_to_dists[pb].append((did, dzh, dtype))

                bldgs_node = child.get("buildings")
                if bldgs_node and bldgs_node.is_block:
                    for bc in bldgs_node.children:
                        bid = bc.key or (bc.value if isinstance(bc.value, str) else None)
                        if bid and (bid, did) not in seen:
                            seen.add((bid, did))
                            bldg_to_dists[bid].append((did, dzh, dtype))

    return bldg_to_dists


def _format_districts_list(
    raw_dists: List[Tuple[str, str, str]],
    source_file: str,
) -> List[str]:
    if not raw_dists:
        # Fallback from filename (e.g. dyes_district_buildings.txt -> 染料区)
        p = source_file.lower().replace("\\", "/")
        if "duchy_office" in p:
            return ["公国官署"]
        if "duchy_capital" in p:
            return ["公国首府"]
        if "entrepot" in p:
            return ["货栈区"]
        if "trade_post" in p:
            return ["贸易站"]
        if "special_mines" in p:
            return ["特殊矿山"]
        if "special_buildings" in p:
            return ["特殊建筑/奇观"]
        return []

    res_dists = [d for d in raw_dists if d[2] == "resource"]
    other_dists = [d for d in raw_dists if d[2] != "resource"]
    out: List[str] = []
    if len(res_dists) >= 8:
        out.append("资源区划通用")
    else:
        for _, dzh, _ in res_dists:
            if dzh not in out:
                out.append(dzh)
    if len(other_dists) >= 8:
        out.append("多区划通用")
    else:
        for _, dzh, _ in other_dists:
            if dzh not in out:
                out.append(dzh)
    return out


def _extract_building_cost(node: Node, scripts: ScriptRegistry, lvars: Dict[str, str]) -> str:
    parts: List[str] = []
    res_map = {"gold": "金钱", "prestige": "威望", "piety": "虔诚", "treasury": "国库", "herd": "畜群"}

    def _fmt_cost(raw_v: str) -> str:
        num = resolve_numeric_value(raw_v, scripts, lvars)
        if num is not None:
            return str(int(round(num))) if abs(num - round(num)) < 1e-6 else f"{num:.1f}"
        v = lvars.get(raw_v, raw_v) if raw_v.startswith("@") else raw_v
        return scripts.script_values.get(v, v)

    c_block = node.get("cost")
    if c_block and c_block.is_block:
        for c in c_block.children:
            if c.key in res_map and isinstance(c.value, str):
                parts.append(f"{res_map[c.key]} {_fmt_cost(c.value)}")
    for fk, label in (("cost_gold", "金钱"), ("cost_prestige", "威望"), ("cost_piety", "虔诚")):
        val = node.get_str(fk)
        if val:
            parts.append(f"{label} {_fmt_cost(val)}")
    return " / ".join(parts)


def _fmt_gov_tag(block: Node, loc: LocalizationStore) -> str:
    p = block.get_str("parameter")
    np = block.get_str("not_parameter")
    if np:
        g_zh = GOV_PARAM_ZH.get(np, loc.get(np, "zh"))
        return f"非{g_zh}"
    if p:
        g_zh = GOV_PARAM_ZH.get(p, loc.get(p, "zh"))
        return g_zh
    return "政体"


def _fmt_terrain_tag(block: Node, loc: LocalizationStore) -> str:
    tags: List[str] = []
    ter = block.get_str("terrain")
    if ter:
        tags.append(loc.get(ter, "zh"))
    if block.get_str("is_coastal") == "yes":
        tags.append("沿海")
    elif block.get_str("is_coastal") == "no":
        tags.append("内陆")
    if block.get_str("is_riverside") == "yes":
        tags.append("临河")
    p = block.get_str("parameter")
    if p:
        tags.append(resolve_parameter_text(p, loc, ["culture_parameter_", ""]))
    return "·".join(tags) if tags else "地形"


def _fmt_param_tag(block: Node, loc: LocalizationStore, kind: str) -> str:
    p = block.get_str("parameter")
    np = block.get_str("not_parameter")
    prefs = (
        ["culture_parameter_", ""]
        if kind == "文化"
        else ["doctrine_parameter_", "rite_parameter_", ""]
    )
    if p:
        txt = resolve_parameter_text(p, loc, prefs)
        if len(txt) > 16:
            txt = txt[:15] + "…"
        return f"{kind}:{txt}"
    if np:
        txt = resolve_parameter_text(np, loc, prefs)
        if len(txt) > 14:
            txt = txt[:13] + "…"
        return f"非{kind}:{txt}"
    return kind


def _extract_all_modifiers_from_container(
    container: Node,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    lvars: Dict[str, str],
    compact: bool = False,
) -> List[str]:
    """Extract all CK3 1.21 modifier blocks inside a building or a trade_good_need's modifiers block."""
    out: List[str] = []
    pot_groups: Dict[str, List[str]] = collections.defaultdict(list)

    for c in container.children:
        if not c.key or not c.is_block:
            continue
        k = c.key
        if k == "character_modifier":
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, "" if compact else "持有者"))
        elif k == "county_modifier":
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, "" if compact else "伯爵领"))
        elif k == "province_modifier":
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, "" if compact else "地产"))
        elif k == "duchy_capital_county_modifier":
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, "" if compact else "全公国"))
        elif k == "county_holder_character_modifier":
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, "" if compact else "伯爵领主"))
        elif k == "market_modifier":
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, "市场"))
        elif k in ("province_government_modifier", "character_government_modifier", "county_government_modifier"):
            gtag = _fmt_gov_tag(c, loc)
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, gtag))
        elif k in ("province_culture_modifier", "county_culture_modifier", "character_culture_modifier", "duchy_capital_county_culture_modifier"):
            ptag = _fmt_param_tag(c, loc, "文化")
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, ptag))
        elif k in ("province_rite_modifier", "county_rite_modifier", "character_rite_modifier", "duchy_capital_county_rite_modifier", "market_faith_modifier"):
            ptag = _fmt_param_tag(c, loc, "教义")
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, ptag))
        elif k in ("province_terrain_modifier", "market_terrain_modifier"):
            ttag = _fmt_terrain_tag(c, loc)
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, ttag))
        elif k in ("province_potential_trade_good_modifier", "county_potential_trade_good_modifier", "character_potential_trade_good_modifier"):
            tg = c.get_str("trade_good")
            tg_zh = loc.get(tg, "zh") if tg else ""
            sub_lines = extract_modifiers_from_block(c, loc, scripts, lvars, "")
            for sl in sub_lines:
                # Group identical village-style outputs across many potential goods!
                norm_sl = sl.replace(tg_zh, "对应特产") if tg_zh else sl
                if tg_zh:
                    pot_groups[norm_sl].append(tg_zh)
                else:
                    out.append(f"[潜力特产] {sl}")
        elif k == "county_holding_modifier":
            h = c.get_str("holding")
            h_zh = loc.get(h, "zh") if h else "地产"
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, h_zh))
        elif k in ("province_dynasty_modifier", "county_dynasty_modifier", "character_dynasty_modifier", "duchy_capital_county_dynasty_modifier"):
            pk = c.get_str("county_holder_dynasty_perk")
            pk_zh = loc.get(f"{pk}_name", "zh") if pk else "传承"
            out.extend(extract_modifiers_from_block(c, loc, scripts, lvars, f"传承:{pk_zh}"))

    for norm_sl, goods_list in pot_groups.items():
        dedup_g = list(dict.fromkeys(goods_list))
        if len(dedup_g) == 1:
            g0 = dedup_g[0]
            out.append(f"[需潜力:{g0}] {norm_sl.replace('对应特产', g0)}")
        else:
            out.append(f"[需潜力:{'/'.join(dedup_g)}] {norm_sl}")

    return out


def _extract_building_modifiers_full(
    child: Node,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    lvars: Dict[str, str],
) -> Tuple[List[str], Optional[int]]:
    """Extract ALL modifiers, top-level levy/garrison, district_level_requirement, and trade_good_needs."""
    mods: List[str] = []

    # Top-level levy & max_garrison
    for tk, tlabel in (("levy", "征召兵"), ("max_garrison", "驻军上限")):
        val = child.get_str(tk)
        if val:
            num = resolve_numeric_value(val, scripts, lvars)
            if num is not None and num != 0:
                mods.append(f"[地产] {tlabel}：+{int(round(num))}")

    dist_req_raw = child.get_str("district_level_requirement")
    dist_req = int(dist_req_raw) if (dist_req_raw and dist_req_raw.isdigit()) else None

    # All direct & conditional modifier blocks
    mods.extend(_extract_all_modifiers_from_container(child, loc, scripts, lvars, compact=False))

    # All trade_good_need blocks (collapse 1..10 province_size food ladders cleanly!)
    size_ladders: Dict[Tuple[str, str, str], List[Tuple[int, float, float]]] = collections.defaultdict(list)
    normal_needs: List[str] = []

    for c in child.children:
        if c.key != "trade_good_need" or not c.is_block:
            continue
        tg = c.get_str("trade_good") or c.get_str("trade_good_category") or ""
        tg_zh = loc.get(tg, "zh") if tg else "商品"
        amt_raw = c.get_str("amount") or "1"
        amt_num = resolve_numeric_value(amt_raw, scripts, lvars)
        amt_f = amt_num if amt_num is not None else 1.0
        mult_raw = c.get_str("can_be_filled_multiple_times") or "1"
        mult_num = resolve_numeric_value(mult_raw, scripts, lvars)
        mult_f = mult_num if mult_num is not None else 1.0

        mod_blk = c.get("modifiers")
        effs = _extract_all_modifiers_from_container(mod_blk, loc, scripts, lvars, compact=True) if (mod_blk and mod_blk.is_block) else []
        eff_str = " · ".join(effs) if effs else "激活建筑效果"

        # Gate annotations
        gates: List[str] = []
        cp = c.get_str("culture_parameter")
        if cp:
            gates.append(f"文化:{resolve_parameter_text(cp, loc, ['culture_parameter_', ''])[:12]}")
        rp = c.get_str("rite_parameter")
        if rp:
            gates.append(f"教义:{resolve_parameter_text(rp, loc, ['doctrine_parameter_', 'rite_parameter_', ''])[:12]}")
        if c.get_str("skip_internal_fulfillment") == "yes" or c.get_str("skip_internal_fullfilment") == "yes":
            gates.append("仅限进口中转")
        gate_str = f"({', '.join(gates)})" if gates else ""

        ps_raw = c.get_str("province_size")
        if ps_raw and ps_raw.isdigit():
            size_ladders[(tg_zh, gate_str, eff_str)].append((int(ps_raw), amt_f, mult_f))
            continue

        amt_s = f"{int(amt_f) if amt_f.is_integer() else amt_f:g}"
        if mult_f > 1:
            tot_f = amt_f * mult_f
            tot_s = f"{int(tot_f) if tot_f.is_integer() else tot_f:g}"
            mult_s = f"{int(mult_f) if mult_f.is_integer() else mult_f:g}"
            need_head = f"每 {amt_s} {tg_zh}（最多 {mult_s} 份={tot_s}）"
        else:
            need_head = f"{tg_zh} ×{amt_s}"
        normal_needs.append(f"[商品需求{gate_str}] {need_head} → {eff_str}")

    for (tg_zh, gate_str, eff_str), rows in size_ladders.items():
        rows.sort(key=lambda x: x[0])
        if len(rows) >= 3:
            s_min, a0, m0 = rows[0]
            s_max, _, m1 = rows[-1]
            t0, t1 = a0 * m0, a0 * m1
            a0_s = f"{int(a0) if a0.is_integer() else a0:g}"
            t0_s = f"{int(t0) if t0.is_integer() else t0:g}"
            t1_s = f"{int(t1) if t1.is_integer() else t1:g}"
            mods.append(f"[规模需求{gate_str}] 规模 {s_min}~{s_max} 级：每 {a0_s} {tg_zh}（总 {t0_s}~{t1_s}）→ {eff_str}")
        else:
            for sz, af, mf in rows:
                af_s = f"{int(af) if af.is_integer() else af:g}"
                mods.append(f"[规模{sz}需求{gate_str}] {tg_zh} ×{af_s} → {eff_str}")

    mods.extend(normal_needs)
    return mods, dist_req


def extract_buildings_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    mod_dirs: Optional[List[Path]] = None,
    assets: Optional[AssetExporter] = None,
) -> Dict[str, Any]:
    roots = [game_dir] + (mod_dirs or [])
    bldg_to_dists = _load_district_building_map(roots, loc)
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

                mods, dist_req = _extract_building_modifiers_full(child, loc, scripts, lvars)
                cost_str = _extract_building_cost(child, scripts, lvars)
                next_b = child.get_str("next_building")

                ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=lvars, max_expand_depth=1)
                can_construct = translate_trigger_block(
                    child.get("can_construct_potential") or child.get("can_construct") or child.get("can_construct_showing_failures_only"),
                    ctx,
                )

                # Icon (auto-tint pure-black CK3 silhouette masks to antique gold!)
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
                    assets.export_first_match(icon_candidates, "buildings", max_size=(64, 64), tint_dark_mask=True)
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
                    "district_level_req": dist_req,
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
                "district_level_req": b.get("district_level_req"),
                "modifiers": b["modifiers"],
            })
            curr = b.get("next_building")
            guard += 1

        head = raw_buildings[root_id]
        tail = raw_buildings[tiers[-1]["id"]]
        base_id = re.sub(r"_0?1$", "", root_id)
        line_name_zh, line_name_en = loc.get_pair(f"building_type_{base_id}")
        if line_name_zh == f"building_type_{base_id}":
            line_name_zh, line_name_en = head["name_zh"], head["name_en"]

        # Resolve parent district(s) from common/districts/*.txt
        raw_dists = bldg_to_dists.get(root_id, [])
        if not raw_dists:
            for t in tiers:
                if t["id"] in bldg_to_dists:
                    raw_dists = bldg_to_dists[t["id"]]
                    break
        districts_zh = _format_districts_list(raw_dists, head["source_file"])

        # Pick best available icon across tiers
        img_url = head["image_url"] or tail["image_url"]
        if not img_url:
            for t in tiers:
                if raw_buildings[t["id"]].get("image_url"):
                    img_url = raw_buildings[t["id"]]["image_url"]
                    break

        lines.append({
            "id": root_id,
            "source_file": head["source_file"],
            "category_id": head["category_id"],
            "category_zh": head["category_zh"],
            "category_order": head["category_order"],
            "districts": districts_zh,
            "name_zh": line_name_zh,
            "name_en": line_name_en,
            "desc_zh": head["desc_zh"] or tail["desc_zh"],
            "max_level": len(tiers),
            "tiers": tiers,
            "can_construct": head["can_construct"],
            "image_url": img_url,
            "raw_script": head["raw_script"],
        })

    lines.sort(key=lambda x: (x["category_order"], -x["max_level"], x["name_zh"]))

    cat_counts: Dict[str, int] = {}
    cat_orders: Dict[str, int] = {}
    dist_counts: Dict[str, int] = {}
    for ln in lines:
        cat_counts[ln["category_zh"]] = cat_counts.get(ln["category_zh"], 0) + 1
        cat_orders[ln["category_zh"]] = ln["category_order"]
        for dz in ln["districts"]:
            dist_counts[dz] = dist_counts.get(dz, 0) + 1

    return {
        "buildings": lines,
        "raw_levels_total": len(raw_buildings),
        "categories": [
            {"name": k, "count": v}
            for k, v in sorted(cat_counts.items(), key=lambda kv: (cat_orders.get(kv[0], 99), kv[0]))
        ],
        "districts": [
            {"name": k, "count": v}
            for k, v in sorted(dist_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
    }

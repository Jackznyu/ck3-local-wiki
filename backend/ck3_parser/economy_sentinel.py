"""Economy, Trade, Food & Stacking Sentinel: snapshots core CK3 mechanics and writes persistent Diff logs."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .clausewitz import parse_text


def _load_script_values(game_dir: Path) -> Tuple[Dict[str, float], Dict[str, str]]:
    """Resolve @vars and numeric/arithmetic script_values across common/script_values."""
    gvars: Dict[str, str] = {}
    raw: Dict[str, str] = {}
    sv_dir = game_dir / "common" / "script_values"
    if sv_dir.exists():
        for p in sorted(sv_dir.rglob("*.txt")):
            txt = p.read_text(encoding="utf-8-sig", errors="ignore")
            for m in re.finditer(r"^(@[a-zA-Z0-9_]+)\s*=\s*([^\n#]+)", txt, re.M):
                gvars[m.group(1).strip()] = m.group(2).strip()
            for m in re.finditer(r"^([a-zA-Z0-9_]+)\s*=\s*([^\n{#]+)", txt, re.M):
                raw[m.group(1).strip()] = m.group(2).strip()

    resolved: Dict[str, float] = {}

    def ev(expr: str, seen: Optional[set] = None) -> Optional[float]:
        expr = expr.strip()
        if not expr:
            return None
        seen = seen or set()
        if expr in seen:
            return None
        seen = seen | {expr}
        try:
            return float(expr)
        except ValueError:
            pass
        if expr in gvars:
            return ev(gvars[expr], seen)
        if expr in resolved:
            return resolved[expr]
        if expr in raw:
            val = ev(raw[expr], seen)
            if val is not None:
                resolved[expr] = val
            return val
        if expr.startswith("@[") and expr.endswith("]"):
            inner = expr[2:-1]

            def repl(m: re.Match) -> str:
                tok = m.group(0)
                v = ev(tok, seen)
                if v is None:
                    v = ev("@" + tok, seen)
                return str(v) if v is not None else tok

            sub = re.sub(r"@?[a-zA-Z_][a-zA-Z0-9_]*", repl, inner)
            if re.fullmatch(r"[\d.\s+\-*/()]+", sub):
                try:
                    return float(eval(sub, {"__builtins__": None}, {}))
                except Exception:
                    return None
        return None

    for _ in range(8):
        for k, v in raw.items():
            if k not in resolved:
                r = ev(v)
                if r is not None:
                    resolved[k] = r
    return resolved, gvars


def _extract_top_blocks(txt: str) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    i = 0
    n = len(txt)
    while i < n:
        m = re.search(r"^([a-zA-Z0-9_]+)\s*=\s*\{", txt[i:], re.M)
        if not m:
            break
        name = m.group(1)
        start = i + m.end() - 1
        d = 0
        for j in range(start, n):
            if txt[j] == "{":
                d += 1
            elif txt[j] == "}":
                d -= 1
                if d == 0:
                    out.append((name, txt[start + 1 : j]))
                    i = j + 1
                    break
        else:
            break
    return out


def extract_economy_snapshot(
    game_dir: Path,
    game_version: str,
    stacking_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build a compact, exact numeric snapshot of CK3 economy/trade/food/stacking rules."""
    common = game_dir / "common"
    svals, _ = _load_script_values(game_dir)

    # 1. Core defines (NTrade, NProvince, NDomain, AI NTrade)
    tracked_defines = [
        "BASE_MAX_TRADE_ROUTE_LENGTH",
        "BASE_MAX_TRADE_ROUTES",
        "BASE_MAX_COMMISSION_ROUTES",
        "MAX_DISTRIBUTION_ROUTES_PER_TIER",
        "BASE_MAX_TRADE_MARKETS_ON_ROUTE",
        "MAX_TRADE_MARKETS_ON_DISTRIBUTION_ROUTE",
        "BASE_MAX_TRADE_GOODS_ON_ROUTE",
        "MAX_TRADE_GOODS_ON_ROUTE_CAP",
        "BASE_TRADE_CAPACITY",
        "BUY_PRICE_SCALAR",
        "SELL_PRICE_SCALAR",
        "BUY_PRICE_PROSPERITY_BASELINE",
        "BUY_PRICE_PROSPERITY_BELOW_BASELINE_MULT",
        "SELL_PRICE_PROSPERITY_ABOVE_BASELINE_MULT",
        "DEFAULT_TOLL_LEVEL",
        "MIN_DISTRIBUTION_ROUTE_TIER",
        "MAX_COMMISSION_IDLE_TIME",
        "TAX_AT_MAX_COUNTY_PROSPERITY",
        "DEFAULT_PROVINCE_SIZE_BASELINE",
        "PROVINCE_SIZE_BASE_MONTHLY_CHANGE",
        "COUNTY_DISTRICT_SLOTS",
        "STEWARDSHIP_SKILL_FOR_DOMAIN_LIMIT_INCREASE",
        "AI_TRADE_GOOD_UNTRADED_IN_MARKET_MULT",
        "AI_MAX_REPUBLIC_TRADE_ROUTE_LENGTH",
        "AI_MAX_MERCHANT_TRADE_ROUTE_LENGTH_PER_COMPANY_SIZE",
    ]
    defines_snap: Dict[str, str] = {}
    for rel in ("defines/00_defines.txt", "defines/ai/00_ai.txt"):
        p = common / rel
        if not p.exists():
            continue
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for dk in tracked_defines:
            m = re.search(rf"^\s*{dk}\s*=\s*(\{{[^}}]*\}}|[^\n#]+)", txt, re.M)
            if m:
                val = " ".join(m.group(1).split())
                defines_snap[dk] = val

    # 2. Toll levels
    tolls_snap: Dict[str, Dict[str, float]] = {}
    toll_p = common / "trade" / "trade_market_toll_levels" / "00_toll_levels.txt"
    if toll_p.exists():
        for name, body in _extract_top_blocks(toll_p.read_text(encoding="utf-8-sig", errors="ignore")):
            r1 = re.search(r"route_owner_toll_rate\s*=\s*(-?[\d.]+)", body)
            r2 = re.search(r"market_owner_toll_rate\s*=\s*(-?[\d.]+)", body)
            if r1 or r2:
                tolls_snap[name] = {
                    "route": float(r1.group(1)) if r1 else 0.0,
                    "market": float(r2.group(1)) if r2 else 0.0,
                }

    # 3. All Trade Goods (base_price & is_basic)
    goods_snap: Dict[str, Dict[str, Any]] = {}
    goods_p = common / "trade" / "trade_good_types" / "basic_trade_goods.txt"
    if goods_p.exists():
        for name, body in _extract_top_blocks(goods_p.read_text(encoding="utf-8-sig", errors="ignore")):
            bp = re.search(r"base_price\s*=\s*(-?[\d.]+)", body)
            ib = re.search(r"is_basic\s*=\s*(yes|no)", body)
            goods_snap[name] = {
                "base_price": float(bp.group(1)) if bp else 0.0,
                "is_basic": (ib.group(1) == "yes") if ib else False,
            }

    # 4. Food & Province Size System
    food_snap: Dict[str, Any] = {}
    bm_p = common / "modifiers" / "00_basic_modifiers.txt"
    if bm_p.exists():
        for name, body in _extract_top_blocks(bm_p.read_text(encoding="utf-8-sig", errors="ignore")):
            if name.startswith("province_size_level_") or name == "below_food_requirement_modifier":
                entry: Dict[str, Any] = {}
                for k in (
                    "food_requirement_add",
                    "district_slot_add",
                    "monthly_urban_tax",
                    "control_baseline_add",
                    "popular_opinion_add",
                    "province_size_baseline_add",
                ):
                    m = re.search(rf"\b{k}\s*=\s*([^\s#}}]+)", body)
                    if m:
                        raw_v = m.group(1)
                        try:
                            entry[k] = float(raw_v)
                        except ValueError:
                            entry[k] = svals.get(raw_v, raw_v)
                food_snap[name] = entry

    # 5. Core Resource / Village / Guild / Entrepot / Merchant Script Values
    tracked_sv_keys = [
        "food_resource_need",
        "holding_food_need_per_size_level_bonus",
        "below_food_requirement_popular_opinion",
        "rural_resource_need",
        "basic_resource_need",
        "guild_resource_need",
        "luxury_resource_need",
        "entrepot_need_amount",
        "entrepot_province_size_baseline_tier_1",
        "entrepot_province_size_baseline_tier_4",
        "tier_1_rural_resource",
        "tier_2_rural_resource",
        "tier_3_rural_resource",
        "tier_4_rural_resource",
        "tier_5_rural_resource",
        "tier_1_main_resource",
        "tier_2_main_resource",
        "tier_3_main_resource",
        "tier_4_main_resource",
        "tier_5_main_resource",
        "tier_10_main_resource",
        "mine_tier_1_main_resource",
        "mine_tier_5_main_resource",
        "mine_tier_10_main_resource",
        "copper_mine_tier_1_main_resource",
        "copper_mine_tier_10_main_resource",
        "precious_mine_tier_1_main_resource",
        "precious_mine_tier_10_main_resource",
        "iron_mine_pit_mine_5",
        "copper_mine_pit_mine_5",
        "precious_mine_pit_mine_5",
        "mine_pit_mine_5",
        "pastures_cheese_output_1",
        "pastures_cheese_output_5",
        "minor_wine_output_1",
        "minor_wine_output_2",
        "minor_wine_output_3",
        "guild_brewery_output_per_need",
        "guild_butchery_meat_output_per_need",
        "guild_tannery_leather_output_per_need",
        "paper_output_from_leather_per_level",
        "weavers_guild_textiles_output_per_need",
        "guild_glass_output_per_level",
        "jewelry_output_from_jewelry_materials_per_level",
        "invite_merchants_max_capital_merchants_value",
        "gdp_commission_route_cost_value",
    ]
    sv_snap = {k: round(svals[k], 6) for k in tracked_sv_keys if k in svals}

    # 6. Terrain Production Multipliers & Food
    terrains_snap: Dict[str, Dict[str, float]] = {}
    ter_p = common / "terrain_types" / "00_terrains.txt"
    if ter_p.exists():
        for name, body in _extract_top_blocks(ter_p.read_text(encoding="utf-8-sig", errors="ignore")):
            tmods: Dict[str, float] = {}
            for mk, mv in re.findall(r"(trade_(?:good|category)_[a-z0-9_]+_production_mult|food_supply_add)\s*=\s*([^\s#}]+)", body):
                try:
                    tmods[mk] = float(mv)
                except ValueError:
                    if mv in svals:
                        tmods[mk] = round(svals[mv], 6)
            if tmods:
                terrains_snap[name] = tmods

    # 6.5 Skill -> Tax Multipliers & County Control Levels (00_basic_modifiers.txt)
    skill_ctrl_snap: Dict[str, Dict[str, float]] = {}
    if bm_p.exists():
        bm_txt = bm_p.read_text(encoding="utf-8-sig", errors="ignore")
        for name, body in _extract_top_blocks(bm_txt):
            if name.endswith("_modifier_with_offset") or re.fullmatch(r"county_control_level_\d+", name):
                clean = re.sub(r"#.*", "", body)
                entry: Dict[str, float] = {}
                for mk, mv in re.findall(
                    r"\b([a-z0-9_]*(?:tax_mult|trade_[a-z0-9_]+|prosperity_[a-z0-9_]+|domicile_monthly_gold_mult|all_tax_mult))\s*=\s*(-?[\d.]+)",
                    clean,
                ):
                    entry[mk] = float(mv)
                if entry:
                    skill_ctrl_snap[name] = entry

    # 6.6 Permanent Bounty / Regional Modifiers (map_data/geographical_regions/*.txt)
    bounty_snap: Dict[str, Dict[str, Any]] = {}
    mod_effects_cache: Dict[str, Dict[str, Any]] = {}
    mod_dir = common / "modifiers"
    if mod_dir.exists():
        for mp in sorted(mod_dir.rglob("*.txt")):
            for mname, mbody in _extract_top_blocks(mp.read_text(encoding="utf-8-sig", errors="ignore")):
                mclean = re.sub(r"#.*", "", mbody)
                effs: Dict[str, Any] = {}
                for ek, ev in re.findall(r"\b([a-z0-9_]+)\s*=\s*(-?[\d.]+)", mclean):
                    effs[ek] = float(ev)
                if effs:
                    mod_effects_cache[mname] = effs
    gr_dir = game_dir / "map_data" / "geographical_regions"
    if gr_dir.exists():
        for grp in sorted(gr_dir.glob("*.txt")):
            for rname, rbody in _extract_top_blocks(grp.read_text(encoding="utf-8-sig", errors="ignore")):
                rclean = re.sub(r"#.*", "", rbody)
                rmods = re.findall(r"\b(?:county_modifier|province_modifier)\s*=\s*([a-zA-Z0-9_]+)", rclean)
                if not rmods:
                    continue
                targets: List[str] = []
                for tk in ("duchies", "counties", "provinces"):
                    tm = re.search(rf"\b{tk}\s*=\s*\{{([^}}]*)\}}", rclean)
                    if tm:
                        targets.extend(f"{tk[0]}:{tok}" for tok in tm.group(1).split())
                bounty_snap[rname] = {
                    "modifiers": rmods,
                    "targets_count": len(targets),
                    "effects": {m: mod_effects_cache.get(m, {}) for m in rmods},
                }

    # 6.7 Core Regular / Primary / Key Resource District Building Top-Tier Stats (catches nerfs & bugfixes)
    def _res_num(tok: str) -> Optional[float]:
        try:
            return float(tok)
        except ValueError:
            return svals.get(tok)

    district_bldg_snap: Dict[str, Dict[str, Any]] = {}
    bldg_files: List[Path] = []
    reg_b_dir = common / "buildings" / "regular_district_buildings"
    if reg_b_dir.exists():
        bldg_files.extend(sorted(reg_b_dir.glob("*.txt")))
    for extra_rel in (
        "buildings/regular_primary_buildings.txt",
        "buildings/resource_district_buildings/silk_district_buildings.txt",
        "buildings/resource_district_buildings/mine_district_buildings.txt",
    ):
        ep = common / extra_rel
        if ep.exists():
            bldg_files.append(ep)

    # Keep new coverage separate so older snapshots don't report every tier as a buff.
    skill_rules: Dict[str, Any] = {}
    contract = common / "subject_contracts/contracts/republic.txt"
    if contract.exists():
        text = re.sub(r"#.*", "", contract.read_text(encoding="utf-8-sig"))
        tax = parse_text(text)
        for key in ("republic_government_obligations", "obligation_levels", "default", "tax"):
            tax = tax.get(key)
            if tax is None:
                break
        if tax is not None:
            skill_rules["republic_tax"] = " ".join(tax.raw_slice(text).split())
    for key in ("gdp_republic_dedicated_contributors_tax_value", "manor_comfort_need"):
        if key in svals:
            skill_rules[key] = svals[key]

    for bp in bldg_files:
        btxt = bp.read_text(encoding="utf-8-sig", errors="ignore")
        for bname, bbody in _extract_top_blocks(btxt):
            top_tier = bname.endswith(("_5", "_04", "_10")) or (bname.endswith("_3") and "walls" in bp.name)
            if not top_tier and not bname.startswith((
                "pb_walls_", "pb_bureaucratic_", "pb_border_forts_", "pb_religious_community_",
                "pb_manor_houses_", "manor_chamber_blocks_", "court_of_law_", "gatehouses_",
                "notary_", "city_archive_", "farming_fields_",
            )):
                continue
            clean = re.sub(r"#.*", "", bbody)
            base_part = re.sub(r"trade_good_need\s*=\s*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}", "", clean)
            base_tax: Dict[str, float] = {}
            for tk, tv in re.findall(r"\b(monthly_[a-z_]+tax)\s*=\s*([^\s}]+)", base_part):
                rv = _res_num(tv)
                if rv is not None:
                    base_tax[tk] = round(base_tax.get(tk, 0.0) + rv, 4)
            base_mult: Dict[str, float] = {}
            for mk, mv in re.findall(r"\b([a-z_]+tax_mult|baron_tax_contribution_mult)\s*=\s*([^\s}]+)", base_part):
                rv = _res_num(mv)
                if rv is not None:
                    base_mult[mk] = round(base_mult.get(mk, 0.0) + rv, 4)
            need_tax: Dict[str, float] = {}
            need_mult: Dict[str, float] = {}
            for nm in re.finditer(r"trade_good_need\s*=\s*\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", clean):
                nb = nm.group(1)
                cnt_m = re.search(r"can_be_filled_multiple_times\s*=\s*(\d+)", nb)
                cnt = int(cnt_m.group(1)) if cnt_m else 1
                for tk, tv in re.findall(r"\b(monthly_[a-z_]+tax)\s*=\s*([^\s}]+)", nb):
                    rv = _res_num(tv)
                    if rv is not None:
                        need_tax[tk] = round(need_tax.get(tk, 0.0) + rv * cnt, 4)
                for mk, mv in re.findall(r"\b([a-z_]+tax_mult|baron_tax_contribution_mult)\s*=\s*([^\s}]+)", nb):
                    rv = _res_num(mv)
                    if rv is not None:
                        need_mult[mk] = round(need_mult.get(mk, 0.0) + rv * cnt, 4)
            ctrl_vals = [rv for tv in re.findall(r"\bcontrol_baseline_add\s*=\s*([^\s}]+)", base_part) if (rv := _res_num(tv)) is not None]
            psize_vals = [rv for tv in re.findall(r"\bprovince_size_baseline_add\s*=\s*([^\s}]+)", base_part) if (rv := _res_num(tv)) is not None]
            sig: Dict[str, Any] = {}
            if base_tax:
                sig["base_tax"] = base_tax
            if need_tax:
                sig["need_tax_max"] = need_tax
            if base_mult:
                sig["base_mult"] = base_mult
            if need_mult:
                sig["need_mult_max"] = need_mult
            if ctrl_vals:
                sig["base_ctrl"] = round(sum(ctrl_vals), 3)
            if psize_vals:
                sig["base_psize"] = round(sum(psize_vals), 3)
            if sig:
                target = district_bldg_snap if top_tier else skill_rules
                target[bname] = sig

    # 7. Stacking Compendium Compact Fingerprint (every entry's key -> effects summary)
    stacking_snap: Dict[str, str] = {}
    if stacking_data:
        for sec_name, col_keys in (
            ("districts", ("early_unlock", "extra_slots", "unique_buildings", "direct_bonuses")),
            ("economy", ("traditions", "tenets", "legacies", "buildings")),
            ("military", ("global_stats", "size_cap", "stationed_buildings", "trait_synergy", "tactics_control")),
        ):
            for row in stacking_data.get(sec_name, []):
                rid = row.get("id", "?")
                rname = row.get("name_zh", rid)
                for ck in col_keys:
                    for e in row.get(ck, []):
                        ekey = f"{sec_name}:{rname}:{ck}:{e.get('id', '?')}:{e.get('name_zh', '?')}"
                        sig = f"{e.get('inline_summary', '')} | {e.get('short_tag', '')} | {'; '.join(e.get('effects', []))}"
                        stacking_snap[ekey] = sig

    return {
        "game_version": game_version,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "defines": defines_snap,
        "toll_levels": tolls_snap,
        "trade_goods": goods_snap,
        "food_system": food_snap,
        "script_values": sv_snap,
        "terrains": terrains_snap,
        "skill_tax_and_control": skill_ctrl_snap,
        "bounty_regions": bounty_snap,
        "district_buildings": district_bldg_snap,
        "skill_rules": skill_rules,
        "stacking": stacking_snap,
    }


def _diff_flat_dict(prev: Dict[str, Any], curr: Dict[str, Any]) -> Dict[str, List[Tuple[str, Any, Any]]]:
    added: List[Tuple[str, Any, Any]] = []
    removed: List[Tuple[str, Any, Any]] = []
    changed: List[Tuple[str, Any, Any]] = []
    for k, v in curr.items():
        if k not in prev:
            added.append((k, None, v))
        elif prev[k] != v:
            changed.append((k, prev[k], v))
    for k, v in prev.items():
        if k not in curr:
            removed.append((k, v, None))
    return {"added": sorted(added), "changed": sorted(changed), "removed": sorted(removed)}


def _version_tag(version: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in version).strip("_") or "unknown"


def _building_tiers(data: Dict[str, Any]) -> Dict[str, Any]:
    """Capture every tier, including secondary outputs and conditional effects."""
    tiers = {}
    for building in data["buildings"]:
        for tier in building["tiers"]:
            effects = list(tier["modifiers"])
            for field, label in (("district_level_req", "区划等级要求"), ("cost", "造价")):
                if tier.get(field) is not None:
                    effects.append(f"{label} {tier[field]}")
            tiers[tier["id"]] = {"name": tier["name_zh"], "effects": sorted(effects)}
    return tiers


def _tier_report(previous, current, path: Path, previous_version: str, version: str) -> int:
    lines = [f"# 建筑逐级对照 · {previous_version} → {version}", "",
             "列出费用、区划等级门槛和 Wiki 效果文本的差异。文字修订也可能计入。", ""]
    count = 0
    for key in sorted(previous.keys() | current.keys()):
        before, after = previous.get(key, {}), current.get(key, {})
        old = Counter(before.get("effects", []))
        new = Counter(after.get("effects", []))
        if before and after and old == new:
            continue
        count += 1
        lines.extend([f"## {(after or before)['name']} (`{key}`)", ""])
        if not before or not after:
            lines.append("- 新增等级" if after else "- 移除等级")
        lines.extend(f"- 原值 {s}" for s in (old - new).elements())
        lines.extend(f"- 新值 {s}" for s in (new - old).elements())
        lines.append("")
    if count:
        path.write_text("\n".join(lines), encoding="utf-8")
    return count


def update_economy_sentinel_and_logs(
    snapshot_dir: Path,
    logs_dir: Path,
    game_dir: Path,
    game_version: str,
    stacking_data: Optional[Dict[str, Any]] = None,
    decision_changelog: Optional[Dict[str, Any]] = None,
    trigger_source: str = "manual_sync",
    buildings_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Snapshot economy/stacking mechanics, diff against previous snapshot, and write persistent logs/."""
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    safe_ver = _version_tag(game_version)
    curr_snap = extract_economy_snapshot(game_dir, game_version, stacking_data=stacking_data)

    existing = sorted(snapshot_dir.glob("economy_snapshot_*.json"), key=lambda p: p.stat().st_mtime)
    prev_snap: Optional[Dict[str, Any]] = None
    for p in reversed(existing):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if d.get("game_version") != game_version:
            prev_snap = d
            break
    if prev_snap is None and existing:
        try:
            prev_snap = json.loads(existing[-1].read_text(encoding="utf-8"))
        except Exception:
            prev_snap = None

    snap_path = snapshot_dir / f"economy_snapshot_{safe_ver}.json"
    snap_path.write_text(json.dumps(curr_snap, ensure_ascii=False, indent=2), encoding="utf-8")

    sections = (
        "defines",
        "toll_levels",
        "trade_goods",
        "food_system",
        "script_values",
        "terrains",
        "skill_tax_and_control",
        "bounty_regions",
        "district_buildings",
        "skill_rules",
        "stacking",
    )
    diffs: Dict[str, Dict[str, List[Tuple[str, Any, Any]]]] = {}
    economy_changed_count = 0
    stacking_changed_count = 0

    if prev_snap is not None:
        for sec in sections:
            # Skip newly introduced sentinel sections when comparing against an older schema snapshot
            if sec not in prev_snap:
                diffs[sec] = {"added": [], "changed": [], "removed": []}
                continue
            df = _diff_flat_dict(prev_snap.get(sec, {}), curr_snap.get(sec, {}))
            diffs[sec] = df
            cnt = len(df["added"]) + len(df["changed"]) + len(df["removed"])
            if sec == "stacking":
                stacking_changed_count += cnt
            else:
                economy_changed_count += cnt

    prev_ver = prev_snap.get("game_version") if prev_snap else None
    is_baseline = prev_snap is None
    now_local = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ts_tag = datetime.now().strftime("%Y%m%d_%H%M%S")

    tier_count = 0
    tier_file = f"building_changes_{ts_tag}_{safe_ver}.md"
    if buildings_data is not None:
        current = _building_tiers(buildings_data)
        previous_path = snapshot_dir / f"building_tiers_{_version_tag(prev_ver or '')}.json"
        if prev_ver and previous_path.exists():
            previous = json.loads(previous_path.read_text(encoding="utf-8"))
            tier_count = _tier_report(previous, current, logs_dir / tier_file, prev_ver, game_version)
        (snapshot_dir / f"building_tiers_{safe_ver}.json").write_text(
            json.dumps(current, ensure_ascii=False), encoding="utf-8"
        )

    # Build human & AI readable Markdown report
    lines: List[str] = [
        f"# CK3 本地 Wiki 更新与平衡性 Diff 日志",
        "",
        f"- **同步时间**：`{now_local}`",
        f"- **触发来源**：`{trigger_source}`",
        f"- **当前游戏版本**：`{game_version}`",
        f"- **对比基线版本**：`{prev_ver or '无（首次建立基线）'}`",
        f"- **经济 / 贸易 / 食物核心参数变更**：**`{economy_changed_count}`** 项",
        f"- **构筑叠加图鉴 (`stacking.json`) 变更**：**`{stacking_changed_count}`** 项",
    ]

    if tier_count:
        lines.append(f"- [建筑逐级对照]({tier_file}) 共 {tier_count} 个等级的门槛、造价或效果文本变化，含与核心参数重叠的条目。")

    if decision_changelog and not decision_changelog.get("is_initial_baseline"):
        dd = decision_changelog.get("decisions", {})
        ed = decision_changelog.get("events", {})
        lines.append(
            f"- **决议 / 关联事件变更**：决议 +{len(dd.get('added', []))} / ~{len(dd.get('modified', []))} / -{len(dd.get('removed', []))}；"
            f"事件 +{len(ed.get('added', []))} / ~{len(ed.get('modified', []))} / -{len(ed.get('removed', []))}"
        )

    lines.append("")
    if is_baseline:
        lines.extend([
            "> **首次建立经济与图鉴基线快照**（已保存至 `backend/snapshots/" + snap_path.name + "`）。",
            "> 下次游戏更新并重新同步（或启动 Wiki 自动检测到新版本）时，此处将自动输出精确的 `旧值 → 新值` 变更清单，供直接更新攻略考据与 Skill。",
            "",
            "## 当前基线摘要",
            f"- 商品总数：`{len(curr_snap['trade_goods'])}`（其中 `is_basic=yes`：`{sum(1 for v in curr_snap['trade_goods'].values() if v.get('is_basic'))}` 种）",
            f"- 追踪核心 defines：`{len(curr_snap['defines'])}` 项 | 核心脚本数值：`{len(curr_snap['script_values'])}` 项",
            f"- 追踪地形经济修正：`{len(curr_snap['terrains'])}` 种 | 构筑叠加图鉴条目：`{len(curr_snap['stacking'])}` 条",
        ])
    elif economy_changed_count == 0 and stacking_changed_count == 0 and not tier_count:
        lines.extend([
            "> 已跟踪的经济参数与图鉴条目无变化。未覆盖的建造条件、供货分支等仍需按需核对。",
        ])
    else:
        lines.extend([
            "> 请对照变化复核经济考据和种田 Skill。图鉴增删也可能来自解析器覆盖范围的变化。",
            "> 建筑数据按脚本分支汇总。need_tax_max 和 need_mult_max 可能包含互斥的文化或礼仪条件，实际收益请按适用分支计算。",
            "",
        ])
        sec_labels = {
            "defines": "一、核心贸易 / 市场 / 省份 Defines 变更",
            "toll_levels": "二、市场通行费档位变更",
            "trade_goods": "三、商品单价与 is_basic 基础品属性变更",
            "food_system": "四、食物需求与聚集地规模等级变更",
            "script_values": "五、资源产出 / 村庄 / 行会 / 货栈 / 商人核心数值变更",
            "terrains": "六、地形特产倍率与食物加成变更",
            "skill_tax_and_control": "七、五大属性税种倍率与控制力档位变更",
            "bounty_regions": "八、物产丰饶区与永久地区修正变更",
            "district_buildings": "九、常规与资源区划重点建筑变更",
            "skill_rules": "十、低等级建筑与共和封臣税规则变更",
            "stacking": "十一、构筑叠加图鉴条目变更（图鉴已自动重算）",
        }
        for sec in sections:
            df = diffs.get(sec, {})
            cnt = len(df.get("added", [])) + len(df.get("changed", [])) + len(df.get("removed", []))
            if cnt == 0:
                continue
            lines.append(f"## {sec_labels[sec]}（共 {cnt} 项）")
            lines.append("")
            limit = 80 if sec == "stacking" else 200
            shown = 0
            for k, old_v, new_v in df["changed"]:
                if shown >= limit:
                    break
                lines.append(f"- **[修改]** `{k}`：`{old_v}` → `{new_v}`")
                shown += 1
            for k, _, new_v in df["added"]:
                if shown >= limit:
                    break
                lines.append(f"- **[新增]** `{k}`：`{new_v}`")
                shown += 1
            for k, old_v, _ in df["removed"]:
                if shown >= limit:
                    break
                lines.append(f"- **[移除]** `{k}`（原值：`{old_v}`）")
                shown += 1
            if cnt > limit:
                lines.append(f"- *（其余 {cnt - limit} 项省略，完整数据见快照对比）*")
            lines.append("")

    report_md = "\n".join(lines) + "\n"
    latest_path = logs_dir / "latest_update_report.md"
    latest_path.write_text(report_md, encoding="utf-8")

    # Archive timestamped log whenever it's a version change, initial baseline, manual sync, or has diffs
    archived_name = None
    if tier_count or is_baseline or prev_ver != game_version or economy_changed_count > 0 or stacking_changed_count > 0 or trigger_source != "startup_auto_check":
        archived_name = f"sync_{ts_tag}_{safe_ver}.md"
        (logs_dir / archived_name).write_text(report_md, encoding="utf-8")

    # Append compact JSONL history record
    hist_rec = {
        "time": now_local,
        "trigger": trigger_source,
        "version": game_version,
        "previous_version": prev_ver,
        "is_baseline": is_baseline,
        "economy_changes": economy_changed_count,
        "stacking_changes": stacking_changed_count,
        "building_tier_changes": tier_count,
        "log_file": archived_name or latest_path.name,
    }
    with open(logs_dir / "sync_history.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(hist_rec, ensure_ascii=False) + "\n")

    return {
        "economy_changes": economy_changed_count,
        "stacking_changes": stacking_changed_count,
        "building_tier_changes": tier_count,
        "is_baseline": is_baseline,
        "previous_version": prev_ver,
        "latest_report": str(latest_path),
        "archived_report": str(logs_dir / archived_name) if archived_name else None,
    }

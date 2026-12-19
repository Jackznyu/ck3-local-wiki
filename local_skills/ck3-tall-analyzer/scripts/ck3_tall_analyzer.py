#!/usr/bin/env python3
"""
CK3 1.21+ (Florin) Tall-Play Territory & Duchy Market Analyzer.
Reads local Crusader Kings III game files directly (zero guesswork):
  - De jure hierarchy (empire -> kingdom -> duchy -> county -> barony)
  - Exact pixel adjacency on provinces.png (coastal, navigable major rivers, neighbor markets)
  - Starting holdings, province_size, prosperity, culture, rite, special slots (history + game_start.txt)
  - Permanent regional county/province modifiers (game_start.txt + map_data/geographical_regions/* + common/modifiers)
  - Entrepot hubs, roads, winter climate, natural disaster flood regions, holy sites
  - Historical facts only (--start), or candidate district allocations and tradeoffs
"""

import argparse
import collections
import difflib
import hashlib
import json
import pickle
import re
import sys
from pathlib import Path
from PIL import Image, ImageChops

DEFAULT_GAME_DIR = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Crusader Kings III\game")
CACHE_DIR = Path(__file__).resolve().parent / ".cache"
CACHE_SCHEMA_VERSION = "v4"  # Static culture summaries are stored in the world cache.
WIKI_DATA = (Path(__file__).resolve().parent / "../../../frontend/public/data").resolve()

PRESET_DATES = {
    "867": (867, 1, 1),
    "1066": (1066, 9, 15),
    "1178": (1178, 10, 1),
}

# 8 Basic categories (16 goods with is_basic = yes): transferable via free Distribution Routes!
BASIC_CATEGORIES = [
    "trade_category_alcohol",
    "trade_category_cereals",
    "trade_category_meat",
    "trade_category_beasts_of_burden",
    "trade_category_carpentry_supplies",
    "trade_category_base_metals",
    "trade_category_precious_metals",
    "trade_category_stone",
]

# 4 Non-basic low-margin blind-spot categories: CANNOT use Distribution Routes & low base_price (hardest to rely on early AI merchants)
NON_BASIC_LOW_MARGIN_CATEGORIES = [
    "trade_category_comforts",
    "trade_category_fabrics",
    "trade_category_clothes",
    "trade_category_books",
]

# 8 Non-basic high-value / specialized categories: CANNOT use Distribution Routes, but high base_price (0.08~0.16) attracts merchants mid/late game
NON_BASIC_HIGH_VALUE_CATEGORIES = [
    "trade_category_salt",
    "trade_category_alum",
    "trade_category_dyes",
    "trade_category_luxury_consumption",
    "trade_category_luxury_items",
    "trade_category_jewelry_materials",
    "trade_category_incense",
    "trade_category_medicaments",
]

SETTLED_HOLDINGS = {"castle_holding", "city_holding", "church_holding", "temple_citadel_holding"}
FOOD_CATEGORIES = {"trade_category_cereals", "trade_category_meat"}

RARE_HIGH_VALUE_GOODS = {
    "trade_good_cotton", "trade_good_silk", "trade_good_spices", "trade_good_gold",
    "trade_good_silver", "trade_good_gems", "trade_good_jade", "trade_good_amber",
    "trade_good_alum", "trade_good_salt", "trade_good_dyes", "trade_good_ivory",
    "trade_good_sugar", "trade_good_incense", "trade_good_tea",
}


def strip_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        in_q = False
        esc = False
        cut = len(line)
        for i, ch in enumerate(line):
            if esc:
                esc = False
                continue
            if ch == "\\":
                esc = True
                continue
            if ch == '"':
                in_q = not in_q
            elif ch == "#" and not in_q:
                cut = i
                break
        out.append(line[:cut])
    return "\n".join(out)


def tokenize(text: str):
    text = strip_comments(text)
    pattern = re.compile(r'"(?:\\.|[^"\\])*"|[{}]|>=|<=|!=|=|>|<|[^\s{}=<>!]+')
    return pattern.findall(text)


def parse_block(tokens, idx=0):
    items = []
    n = len(tokens)
    while idx < n:
        tok = tokens[idx]
        if tok == "}":
            return items, idx + 1
        if idx + 1 < n and tokens[idx + 1] in ("=", ">", "<", ">=", "<=", "!="):
            key = tok.strip('"')
            op = tokens[idx + 1]
            idx += 2
            if idx >= n:
                break
            if tokens[idx] == "{":
                val, idx = parse_block(tokens, idx + 1)
            else:
                val = tokens[idx].strip('"')
                idx += 1
            items.append((key, op, val))
        elif tok == "{":
            val, idx = parse_block(tokens, idx + 1)
            items.append((None, None, val))
        else:
            items.append((None, None, tok.strip('"')))
            idx += 1
    return items, idx


def parse_file(path: Path):
    txt = path.read_text(encoding="utf-8-sig", errors="ignore")
    tokens = tokenize(txt)
    items, _ = parse_block(tokens, 0)
    return items


def parse_date_arg(s: str):
    s = s.strip()
    if s in PRESET_DATES:
        return PRESET_DATES[s]
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)$", s)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if s.isdigit():
        return (int(s), 1, 1)
    raise ValueError(f"Unsupported date format: {s} (use 867 / 1066 / 1178 / YYYY.M.D)")


def parse_date_key(s: str):
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)$", s)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def load_localization(game_dir: Path):
    loc = {}
    loc_dir = game_dir / "localization" / "simp_chinese"
    line_re = re.compile(r'^\s*([A-Za-z0-9_.\-]+):\d*\s*"((?:[^"\\]|\\.)*)"')
    for p in loc_dir.rglob("*.yml"):
        try:
            txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        except Exception:
            continue
        for ln in txt.splitlines():
            m = line_re.match(ln)
            if m:
                k, v = m.group(1), m.group(2)
                if k not in loc:
                    loc[k] = v
    return loc


def clean_loc(s: str, loc: dict, depth=0):
    if not s or depth > 4:
        return s

    def repl(m):
        ref = m.group(1).split("|")[0]
        return clean_loc(loc.get(ref, ref), loc, depth + 1)

    s = re.sub(r"\$([^$]+)\$", repl, s)
    s = re.sub(r"#[A-Za-z_!]+", "", s)
    s = re.sub(r"\[([^|\]]+)\|[^\]]+\]", r"\1", s)
    s = re.sub(r"@[\w]+!", "", s)
    return s.strip()


def T(key: str, loc: dict, fallback=None):
    if key in loc:
        return clean_loc(loc[key], loc)
    return fallback if fallback is not None else key


def load_landed_titles(game_dir: Path):
    empires = {}
    kingdoms = {}
    duchies = {}
    counties = {}
    baronies = {}
    prov_to_barony = {}

    def walk(items, cur_e=None, cur_k=None, cur_d=None, cur_c=None):
        for k, op, v in items:
            if not isinstance(k, str) or not isinstance(v, list):
                continue
            if k.startswith("h_") or k.startswith("e_"):
                if k not in empires:
                    empires[k] = {"id": k, "kingdoms": [], "capital": None}
                for sk, _, sv in v:
                    if sk == "capital" and isinstance(sv, str):
                        empires[k]["capital"] = sv
                walk(v, cur_e=k, cur_k=None, cur_d=None, cur_c=None)
            elif k.startswith("k_"):
                if k not in kingdoms:
                    kingdoms[k] = {"id": k, "empire": cur_e, "duchies": [], "capital": None}
                    if cur_e and k not in empires[cur_e]["kingdoms"]:
                        empires[cur_e]["kingdoms"].append(k)
                for sk, _, sv in v:
                    if sk == "capital" and isinstance(sv, str):
                        kingdoms[k]["capital"] = sv
                walk(v, cur_e=cur_e, cur_k=k, cur_d=None, cur_c=None)
            elif k.startswith("d_"):
                if k not in duchies:
                    duchies[k] = {"id": k, "kingdom": cur_k, "empire": cur_e, "counties": [], "capital": None}
                    if cur_k and k not in kingdoms[cur_k]["duchies"]:
                        kingdoms[cur_k]["duchies"].append(k)
                for sk, _, sv in v:
                    if sk == "capital" and isinstance(sv, str):
                        duchies[k]["capital"] = sv
                walk(v, cur_e=cur_e, cur_k=cur_k, cur_d=k, cur_c=None)
            elif k.startswith("c_"):
                if k not in counties:
                    counties[k] = {
                        "id": k,
                        "duchy": cur_d,
                        "kingdom": cur_k,
                        "empire": cur_e,
                        "baronies": [],
                        "capital_barony": None,
                    }
                    if cur_d and k not in duchies[cur_d]["counties"]:
                        duchies[cur_d]["counties"].append(k)
                walk(v, cur_e=cur_e, cur_k=cur_k, cur_d=cur_d, cur_c=k)
            elif k.startswith("b_"):
                pid = None
                for sk, _, sv in v:
                    if sk == "province" and isinstance(sv, str) and sv.isdigit():
                        pid = int(sv)
                if cur_c:
                    baronies[k] = {"id": k, "county": cur_c, "duchy": cur_d, "kingdom": cur_k, "province": pid}
                    counties[cur_c]["baronies"].append(k)
                    if counties[cur_c]["capital_barony"] is None:
                        counties[cur_c]["capital_barony"] = k
                    if pid is not None:
                        prov_to_barony[pid] = k

    for p in sorted((game_dir / "common" / "landed_titles").glob("*.txt")):
        walk(parse_file(p))
    return empires, kingdoms, duchies, counties, baronies, prov_to_barony


def load_geographical_regions(game_dir: Path, duchies, counties, baronies, prov_to_barony):
    raw_regions = {}
    for p in (game_dir / "map_data" / "geographical_regions").glob("*.txt"):
        for k, _, v in parse_file(p):
            if not isinstance(k, str) or not isinstance(v, list):
                continue
            entry = {"regions": [], "duchies": [], "counties": [], "provinces": []}
            for sk, _, sv in v:
                if sk in entry and isinstance(sv, list):
                    entry[sk].extend(x for _, _, x in sv if isinstance(x, str))
            raw_regions[k] = entry

    return raw_regions, make_region_resolver(raw_regions, duchies, counties, baronies, prov_to_barony)


def make_region_resolver(raw_regions, duchies, counties, baronies, prov_to_barony):
    def resolve_duchies(rname, seen=None):
        if seen is None:
            seen = set()
        if rname in seen or rname not in raw_regions:
            return []
        seen.add(rname)
        out = []
        r = raw_regions[rname]
        for sub in r["regions"]:
            out.extend(resolve_duchies(sub, seen))
        for d in r["duchies"]:
            if d in duchies:
                out.append(d)
        for c in r["counties"]:
            if c in counties and counties[c]["duchy"]:
                out.append(counties[c]["duchy"])
        for pid_s in r["provinces"]:
            if pid_s.isdigit():
                b = prov_to_barony.get(int(pid_s))
                if b and baronies[b]["duchy"]:
                    out.append(baronies[b]["duchy"])
        # deduplicate preserving order
        dedup = []
        s = set()
        for d in out:
            if d not in s:
                s.add(d)
                dedup.append(d)
        return dedup

    return resolve_duchies


def load_province_terrain_and_types(game_dir: Path):
    prov_terrain = {}
    default_land = "plains"
    pt_file = game_dir / "common" / "province_terrain" / "00_province_terrain.txt"
    for ln in pt_file.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
        ln = ln.split("#")[0].strip()
        if "=" not in ln:
            continue
        k, v = [x.strip() for x in ln.split("=", 1)]
        if k == "default_land":
            default_land = v
        elif k.isdigit():
            prov_terrain[int(k)] = v

    svals = {}
    for p in (game_dir / "common" / "script_values").glob("*.txt"):
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for m in re.finditer(r"^([a-zA-Z0-9_]+)\s*=\s*(-?[\d.]+)", txt, re.M):
            svals[m.group(1)] = float(m.group(2))

    terrains = {}
    for k, _, v in parse_file(game_dir / "common" / "terrain_types" / "00_terrains.txt"):
        if not isinstance(k, str) or not isinstance(v, list):
            continue
        info = {
            "county_fertility": 0.0,
            "county_fertility_growth_add": 0.0,
            "prosperity_growth_factor": 0.0,
            "province_size_baseline_add": 0.0,
            "monthly_tax": 0.0,
            "good_prod_mult": {},
            "cat_prod_mult": {},
        }
        for sk, _, sv in v:
            if sk == "county_fertility":
                try:
                    info["county_fertility"] = float(sv)
                except Exception:
                    pass
            elif sk == "province_modifier" and isinstance(sv, list):
                for mk, _, mv in sv:
                    if not isinstance(mk, str) or not isinstance(mv, str):
                        continue
                    num = svals.get(mv)
                    if num is None:
                        try:
                            num = float(mv)
                        except Exception:
                            continue
                    if mk == "county_fertility_growth_add":
                        info["county_fertility_growth_add"] = num
                    elif mk == "prosperity_growth_factor":
                        info["prosperity_growth_factor"] = num
                    elif mk == "province_size_baseline_add":
                        info["province_size_baseline_add"] = num
                    elif mk.startswith("monthly_") and mk.endswith("_tax"):
                        info["monthly_tax"] += num
                    elif mk.startswith("trade_good_") and mk.endswith("_production_mult"):
                        gkey = mk[:-len("_production_mult")]
                        info["good_prod_mult"][gkey] = num
                    elif mk.startswith("trade_category_") and mk.endswith("_production_mult"):
                        ckey = mk[:-len("_production_mult")]
                        info["cat_prod_mult"][ckey] = num
        terrains[k] = info

    winter_bias = {}
    wb_vars = {}
    wb_txt = (game_dir / "common" / "province_terrain" / "01_province_properties.txt").read_text(encoding="utf-8-sig", errors="ignore")
    for m in re.finditer(r"^(@[a-zA-Z0-9_]+)\s*=\s*([\d.]+)", wb_txt, re.M):
        wb_vars[m.group(1)] = float(m.group(2))
    for k, _, v in parse_file(game_dir / "common" / "province_terrain" / "01_province_properties.txt"):
        if isinstance(k, str) and k.isdigit() and isinstance(v, list):
            for sk, _, sv in v:
                if sk == "winter_severity_bias":
                    val = wb_vars.get(sv)
                    if val is None:
                        try:
                            val = float(sv)
                        except Exception:
                            val = 0.0
                    winter_bias[int(k)] = val

    return prov_terrain, default_land, terrains, winter_bias


def load_map_metadata(game_dir: Path):
    rgb_to_pid = {}
    pid_to_rgb = {}
    pid_to_name = {}
    with open(game_dir / "map_data" / "definition.csv", encoding="utf-8-sig", errors="ignore") as f:
        for ln in f:
            parts = ln.strip().split(";")
            if len(parts) >= 5 and parts[0].isdigit():
                pid = int(parts[0])
                r, g, b = int(parts[1]), int(parts[2]), int(parts[3])
                rgb_to_pid[(r, g, b)] = pid
                pid_to_rgb[pid] = (r, g, b)
                pid_to_name[pid] = parts[4]

    sea_zones = set()
    river_provinces = set()
    lakes = set()
    dm_txt = strip_comments((game_dir / "map_data" / "default.map").read_text(encoding="utf-8-sig", errors="ignore"))
    for kind, target in (("sea_zones", sea_zones), ("river_provinces", river_provinces), ("lakes", lakes)):
        for m in re.finditer(rf"{kind}\s*=\s*(RANGE|LIST)\s*\{{([^}}]+)\}}", dm_txt):
            mode, body = m.group(1), m.group(2)
            nums = [int(x) for x in body.split() if x.isdigit()]
            if mode == "RANGE" and len(nums) == 2:
                target.update(range(nums[0], nums[1] + 1))
            elif mode == "LIST":
                target.update(nums)

    climate = {}
    for k, _, v in parse_file(game_dir / "map_data" / "climate.txt"):
        if isinstance(k, str) and isinstance(v, list):
            for _, _, sv in v:
                if isinstance(sv, str) and sv.isdigit():
                    climate[int(sv)] = k

    entrepot_counties = set()
    entrepot_provinces = set()
    for k, _, v in parse_file(game_dir / "map_data" / "geographical_regions" / "entrepot_regions.txt"):
        if k == "entrepot_counties_region" and isinstance(v, list):
            for sk, _, sv in v:
                if sk == "counties" and isinstance(sv, list):
                    entrepot_counties.update(x for _, _, x in sv if isinstance(x, str))
        elif k == "entrepot_provinces_region" and isinstance(v, list):
            for sk, _, sv in v:
                if sk == "provinces" and isinstance(sv, list):
                    entrepot_provinces.update(int(x) for _, _, x in sv if isinstance(x, str) and x.isdigit())

    county_disasters = collections.defaultdict(list)
    for k, _, v in parse_file(game_dir / "map_data" / "geographical_regions" / "10_natural_disaster_regions.txt"):
        if isinstance(k, str) and isinstance(v, list):
            for sk, _, sv in v:
                if sk == "counties" and isinstance(sv, list):
                    for _, _, c in sv:
                        if isinstance(c, str):
                            county_disasters[c].append(k)

    prov_roads = collections.defaultdict(list)
    for p in (game_dir / "common" / "roads" / "road_types").glob("*.txt"):
        for k, _, v in parse_file(p):
            if not isinstance(k, str) or not isinstance(v, list):
                continue
            tier = 0
            is_sea = False
            provs = []
            for sk, _, sv in v:
                if sk == "tier" and isinstance(sv, str) and sv.isdigit():
                    tier = int(sv)
                elif sk == "spline_asset_id" and sv == "1":
                    is_sea = True
                elif sk == "provinces" and isinstance(sv, list):
                    provs = [int(x) for _, _, x in sv if isinstance(x, str) and x.isdigit()]
            for pid in provs:
                prov_roads[pid].append((k, tier, is_sea))

    return (
        rgb_to_pid, pid_to_rgb, pid_to_name, sea_zones, river_provinces, lakes,
        climate, entrepot_counties, entrepot_provinces, county_disasters, prov_roads,
    )


def compute_adjacencies_for_provinces(game_dir: Path, target_pids, rgb_to_pid, pid_to_rgb):
    """Exact 1:1 pixel adjacency scan on provinces.png using lossless C-level border masks."""
    img = Image.open(game_dir / "map_data" / "provinces.png").convert("RGB")
    w, h = img.size
    target_rgbs = {pid_to_rgb[p] for p in target_pids if p in pid_to_rgb}
    if not target_rgbs:
        return collections.defaultdict(set)

    # For full-map / empire-scale queries, scan the full image directly (skipping coarse Pass 1 + box merging)
    if len(target_rgbs) >= 800:
        boxes = [(0, 0, w, h)]
    else:
        # Pass 1: Coarse scan (step 8) to locate each province
        pts_by_pid = collections.defaultdict(list)
        pix = img.load()
        for y in range(0, h, 8):
            for x in range(0, w, 8):
                c = pix[x, y]
                if c in target_rgbs:
                    pts_by_pid[rgb_to_pid[c]].append((x, y))

        # Build per-province padded boxes and merge overlapping/nearby boxes so distant regions stay fast
        boxes = []
        pad = 80
        for pid, pts in pts_by_pid.items():
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            boxes.append([max(0, min(xs) - pad), max(0, min(ys) - pad), min(w, max(xs) + pad), min(h, max(ys) + pad)])

        # Merge boxes that overlap or are within 160px
        merged = True
        while merged:
            merged = False
            new_boxes = []
            used = [False] * len(boxes)
            for i in range(len(boxes)):
                if used[i]:
                    continue
                bx = list(boxes[i])
                used[i] = True
                for j in range(i + 1, len(boxes)):
                    if used[j]:
                        continue
                    b2 = boxes[j]
                    if not (bx[2] + 160 < b2[0] or b2[2] + 160 < bx[0] or bx[3] + 160 < b2[1] or b2[3] + 160 < bx[1]):
                        bx[0] = min(bx[0], b2[0])
                        bx[1] = min(bx[1], b2[1])
                        bx[2] = max(bx[2], b2[2])
                        bx[3] = max(bx[3], b2[3])
                        used[j] = True
                        merged = True
                new_boxes.append(bx)
            boxes = new_boxes

    target_b = {bytes(rgb): rgb_to_pid[rgb] for rgb in target_rgbs}
    all_b = {bytes(rgb): pid for rgb, pid in rgb_to_pid.items()}
    pairs = set()
    nonzero_re = re.compile(rb"[^\x00]+")

    for (x0, y0, x1, y1) in boxes:
        crop = img if (x0 == 0 and y0 == 0 and x1 == w and y1 == h) else img.crop((x0, y0, x1, y1))
        cw, ch = crop.size
        raw = crop.tobytes()

        # Horizontal borders: lossless max(|dr|, |dg|, |db|) in C via PIL.ImageChops
        if cw > 1:
            hd = ImageChops.difference(crop.crop((0, 0, cw - 1, ch)), crop.crop((1, 0, cw, ch)))
            r, g, b = hd.split()
            hm = ImageChops.lighter(ImageChops.lighter(r, g), b).tobytes()
            cwm1 = cw - 1
            for m in nonzero_re.finditer(hm):
                for pos in range(m.start(), m.end()):
                    idx = ((pos // cwm1) * cw + (pos % cwm1)) * 3
                    pairs.add((raw[idx : idx + 3], raw[idx + 3 : idx + 6]))

        # Vertical borders: lossless max(|dr|, |dg|, |db|) in C via PIL.ImageChops
        if ch > 1:
            vd = ImageChops.difference(crop.crop((0, 0, cw, ch - 1)), crop.crop((0, 1, cw, ch)))
            r, g, b = vd.split()
            vm = ImageChops.lighter(ImageChops.lighter(r, g), b).tobytes()
            step_y = cw * 3
            for m in nonzero_re.finditer(vm):
                for pos in range(m.start(), m.end()):
                    idx = pos * 3
                    pairs.add((raw[idx : idx + 3], raw[idx + step_y : idx + step_y + 3]))

    adj = collections.defaultdict(set)
    for ca, cb in pairs:
        ta = target_b.get(ca)
        if ta is not None:
            nb = all_b.get(cb)
            if nb is not None:
                adj[ta].add(nb)
        tb = target_b.get(cb)
        if tb is not None:
            na = all_b.get(ca)
            if na is not None:
                adj[tb].add(na)

    with open(game_dir / "map_data" / "adjacencies.csv", encoding="utf-8-sig", errors="ignore") as f:
        for ln in f:
            parts = ln.strip().split(";")
            if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit():
                a, b = int(parts[0]), int(parts[1])
                if a in target_pids:
                    adj[a].add(b)
                if b in target_pids:
                    adj[b].add(a)

    return adj


def load_province_history(game_dir: Path, target_pids, start_date):
    prov_hist = {}
    for p in (game_dir / "history" / "provinces").glob("*.txt"):
        items = parse_file(p)
        for k, _, v in items:
            if not (isinstance(k, str) and k.isdigit() and isinstance(v, list)):
                continue
            pid = int(k)
            if pid not in target_pids:
                continue
            state = {
                "culture": None,
                "rite": None,
                "religion": None,
                "holding": "none",
                "province_size": 1,
                "special_district_slot": None,
                "special_building_slot": None,
                "districts": [],
                "trade_post": False,
            }
            date_blocks = []

            def apply_block(blk):
                for sk, _, sv in blk:
                    if sk == "culture" and isinstance(sv, str):
                        state["culture"] = sv
                    elif sk == "rite" and isinstance(sv, str):
                        state["rite"] = sv
                    elif sk == "religion" and isinstance(sv, str):
                        state["religion"] = sv
                    elif sk == "holding" and isinstance(sv, str):
                        state["holding"] = sv
                    elif sk == "province_size" and isinstance(sv, str):
                        try:
                            state["province_size"] = int(sv)
                        except Exception:
                            pass
                    elif sk == "special_district_slot" and isinstance(sv, str):
                        state["special_district_slot"] = sv
                    elif sk == "special_building_slot" and isinstance(sv, str):
                        state["special_building_slot"] = sv
                    elif sk == "trade_post":
                        state["trade_post"] = True
                    elif sk == "districts" and isinstance(sv, list):
                        dists = []
                        for dk, _, dv in sv:
                            if dk == "district" and isinstance(dv, list):
                                dt, lvl, bldgs = None, 1, []
                                for ddk, _, ddv in dv:
                                    if ddk == "type" and isinstance(ddv, str):
                                        dt = ddv
                                    elif ddk == "level" and isinstance(ddv, str) and ddv.isdigit():
                                        lvl = int(ddv)
                                    elif ddk == "buildings" and isinstance(ddv, list):
                                        bldgs = [x for _, _, x in ddv if isinstance(x, str)]
                                if dt:
                                    dists.append({"type": dt, "level": lvl, "buildings": bldgs})
                        state["districts"] = dists

            for sk, _, sv in v:
                d = parse_date_key(sk) if isinstance(sk, str) else None
                if d is not None and isinstance(sv, list):
                    if d <= start_date:
                        date_blocks.append((d, sv))
                else:
                    apply_block([(sk, None, sv)])
            date_blocks.sort(key=lambda x: x[0])
            for _, blk in date_blocks:
                apply_block(blk)
            prov_hist[pid] = state
    return prov_hist


def load_title_history(game_dir: Path, target_titles, start_date):
    hist = {}
    for p in (game_dir / "history" / "titles").rglob("*.txt"):
        items = parse_file(p)
        for k, _, v in items:
            if k not in target_titles or not isinstance(v, list):
                continue
            state = {"prosperity": 0, "holder": None, "liege": None, "government": None}
            date_blocks = []
            for sk, _, sv in v:
                d = parse_date_key(sk) if isinstance(sk, str) else None
                if d is not None and isinstance(sv, list) and d <= start_date:
                    date_blocks.append((d, sv))
            date_blocks.sort(key=lambda x: x[0])
            for _, blk in date_blocks:
                for sk, _, sv in blk:
                    if sk == "change_prosperity_level" and isinstance(sv, str):
                        try:
                            state["prosperity"] = int(sv)
                        except Exception:
                            pass
                    elif sk == "holder" and isinstance(sv, str):
                        state["holder"] = sv
                    elif sk == "liege" and isinstance(sv, str):
                        state["liege"] = sv
                    elif sk == "government" and isinstance(sv, str):
                        state["government"] = sv
            hist[k] = state
    return hist


def load_game_start_modifiers(game_dir: Path, duchies=None, counties=None, baronies=None, prov_to_barony=None, raw_regions=None):
    county_mods = collections.defaultdict(list)
    barony_special_slots = collections.defaultdict(list)

    def _add_cmod(cid: str, mod_id: str):
        if cid and mod_id and mod_id not in county_mods[cid]:
            county_mods[cid].append(mod_id)

    gs = (game_dir / "common" / "on_action" / "game_start.txt").read_text(encoding="utf-8-sig", errors="ignore")
    for m in re.finditer(r"title:(c_[a-zA-Z0-9_\-]+)\s*=\s*\{\s*add_county_modifier\s*=\s*([a-zA-Z0-9_]+)", gs):
        _add_cmod(m.group(1), m.group(2))
    for m in re.finditer(r"title:(b_[a-zA-Z0-9_\-]+)\.title_province\s*=\s*\{[^}]*add_special_district_slot\s*=\s*([a-zA-Z0-9_]+)", gs):
        barony_special_slots[m.group(1)].append(m.group(2))
    for m in re.finditer(r"province:(\d+)\s*=\s*\{[^}]*add_special_district_slot\s*=\s*([a-zA-Z0-9_]+)", gs):
        barony_special_slots[int(m.group(1))].append(m.group(2))

    # CK3 1.21.1+: Permanent bounty/regional county_modifier & province_modifier live directly in map_data/geographical_regions/*.txt
    duchies = duchies or {}
    counties = counties or {}
    baronies = baronies or {}
    prov_to_barony = prov_to_barony or {}
    raw_regions = raw_regions or {}

    def _resolve_region_counties(rname: str, seen=None):
        if seen is None:
            seen = set()
        if rname in seen or rname not in raw_regions:
            return []
        seen.add(rname)
        out = []
        r = raw_regions[rname]
        for sub in r.get("regions", []):
            out.extend(_resolve_region_counties(sub, seen))
        for d in r.get("duchies", []):
            if d in duchies:
                out.extend(duchies[d]["counties"])
        for c in r.get("counties", []):
            if c in counties:
                out.append(c)
        for pid_s in r.get("provinces", []):
            if pid_s.isdigit():
                b = prov_to_barony.get(int(pid_s))
                if b and baronies.get(b, {}).get("county"):
                    out.append(baronies[b]["county"])
        return out

    gr_dir = game_dir / "map_data" / "geographical_regions"
    if gr_dir.exists():
        for p in sorted(gr_dir.glob("*.txt")):
            for rname, _, v in parse_file(p):
                if not isinstance(rname, str) or not isinstance(v, list):
                    continue
                rmods = [sv for sk, _, sv in v if sk in ("county_modifier", "province_modifier") and isinstance(sv, str)]
                if not rmods:
                    continue
                for cid in _resolve_region_counties(rname):
                    for mid in rmods:
                        _add_cmod(cid, mid)

    mod_defs = {}
    for p in (game_dir / "common" / "modifiers").rglob("*.txt"):
        for k, _, v in parse_file(p):
            if isinstance(k, str) and isinstance(v, list):
                eff = {}
                for sk, _, sv in v:
                    if isinstance(sk, str) and isinstance(sv, str) and sk != "icon":
                        eff[sk] = sv
                mod_defs[k] = eff
    return county_mods, mod_defs, barony_special_slots


def load_holy_sites(game_dir: Path):
    county_hs = collections.defaultdict(list)
    hs_defs = {}
    for p in (game_dir / "common" / "religion" / "holy_site_types").glob("*.txt"):
        for k, _, v in parse_file(p):
            if not isinstance(k, str) or not isinstance(v, list):
                continue
            c = None
            mods = {}
            for sk, _, sv in v:
                if sk == "county" and isinstance(sv, str):
                    c = sv
                elif sk in ("character_modifier", "faith_character_modifier", "county_holder_character_modifier", "county_modifier") and isinstance(sv, list):
                    for mk, _, mv in sv:
                        if isinstance(mk, str) and isinstance(mv, str) and mk != "name":
                            mods[f"{sk}:{mk}"] = mv
            if c:
                hs_defs[k] = {"id": k, "county": c, "mods": mods, "faiths": []}
                county_hs[c].append(hs_defs[k])

    for sub in ("faith_types", "rite_types", "religion_types"):
        d = game_dir / "common" / "religion" / sub
        if not d.exists():
            continue
        for p in d.glob("*.txt"):
            for k, _, v in parse_file(p):
                if not isinstance(k, str) or not isinstance(v, list):
                    continue
                for sk, _, sv in v:
                    if sk in ("holy_sites", "eminent_holy_sites") and isinstance(sv, list):
                        for _, _, hsid in sv:
                            if hsid in hs_defs and k not in hs_defs[hsid]["faiths"]:
                                hs_defs[hsid]["faiths"].append(k)
    return county_hs


def load_religion_hierarchy(game_dir: Path):
    """Map CK3 1.21 3-layer religion_types -> faith_types -> rite_types hierarchy."""
    religions = set()
    faith_to_religion = {}
    faith_main_rite = {}
    rite_to_faith = {}
    rite_to_religion = {}
    faith_to_rites = collections.defaultdict(set)

    rel_root = game_dir / "common" / "religion"
    rt_dir = rel_root / "religion_types"
    if rt_dir.exists():
        for p in rt_dir.glob("*.txt"):
            for k, _, v in parse_file(p):
                if isinstance(k, str) and isinstance(v, list):
                    religions.add(k)

    ft_dir = rel_root / "faith_types"
    if ft_dir.exists():
        for p in ft_dir.glob("*.txt"):
            for k, _, v in parse_file(p):
                if not isinstance(k, str) or not isinstance(v, list):
                    continue
                faith_to_rites[k].add(k)
                for sk, _, sv in v:
                    if sk == "main_rite" and isinstance(sv, str):
                        faith_main_rite[k] = sv
                        faith_to_rites[k].add(sv)
                    elif sk == "faith_details" and isinstance(sv, list):
                        for dk, _, dv in sv:
                            if dk == "religion" and isinstance(dv, str):
                                faith_to_religion[k] = dv
                                religions.add(dv)

    rit_dir = rel_root / "rite_types"
    if rit_dir.exists():
        for p in rit_dir.glob("*.txt"):
            for k, _, v in parse_file(p):
                if not isinstance(k, str) or not isinstance(v, list):
                    continue
                for sk, _, sv in v:
                    if sk == "faith" and isinstance(sv, str):
                        rite_to_faith[k] = sv
                        faith_to_rites[sv].add(k)
                        if sv in faith_to_religion:
                            rite_to_religion[k] = faith_to_religion[sv]

    # Ensure every faith's main_rite also resolves to its religion (e.g., roman_rite -> christianity_religion)
    for fid, mr in faith_main_rite.items():
        if mr not in rite_to_religion and fid in faith_to_religion:
            rite_to_religion[mr] = faith_to_religion[fid]
        if mr not in rite_to_faith:
            rite_to_faith[mr] = fid

    return {
        "religions": religions,
        "faith_to_religion": faith_to_religion,
        "faith_main_rite": faith_main_rite,
        "rite_to_faith": rite_to_faith,
        "rite_to_religion": rite_to_religion,
        "faith_to_rites": {k: set(v) for k, v in faith_to_rites.items()},
    }


RELIGION_ALIASES = {
    "christian": "christianity_religion",
    "christianity": "christianity_religion",
    "islam": "islam_religion",
    "muslim": "islam_religion",
    "hindu": "hinduism_religion",
    "hinduism": "hinduism_religion",
    "buddhist": "buddhism_religion",
    "buddhism": "buddhism_religion",
    "zoroastrian": "zoroastrianism_religion",
    "zoroastrianism": "zoroastrianism_religion",
    "jewish": "judaism_religion",
    "judaism": "judaism_religion",
    "norse": "germanic_religion",
    "asatru": "germanic_religion",
    "germanic": "germanic_religion",
    "hellenic": "hellenism_religion",
    "hellenism": "hellenism_religion",
    "taoism": "taoism_religion",
    "confucianism": "confucianism_religion",
    "shinto": "shintoism_religion",
    "shintoism": "shintoism_religion",
    "jain": "jainism_religion",
    "jainism": "jainism_religion",
    "bon": "bon_religion",
    "tengri": "tengrism_religion",
    "tengrism": "tengrism_religion",
    "slavic": "slavic_religion",
    "baltic": "baltic_religion",
    "dualism": "dualism_religion",
}


def resolve_religion_filter(religion_arg, faith_arg, rel_hier, loc):
    """Return (label_zh, match_fn) for --religion / --faith, or (None, None) if unfiltered."""
    if not religion_arg and not faith_arg:
        return None, None

    religions = rel_hier["religions"]
    f2r = rel_hier["faith_to_religion"]
    r2r = rel_hier["rite_to_religion"]
    f2rites = rel_hier["faith_to_rites"]

    if religion_arg:
        q = religion_arg.strip()
        ql = q.lower()
        target_rel = None
        if ql in RELIGION_ALIASES and RELIGION_ALIASES[ql] in religions:
            target_rel = RELIGION_ALIASES[ql]
        elif ql in religions:
            target_rel = ql
        elif (ql + "_religion") in religions:
            target_rel = ql + "_religion"
        else:
            # Match by Chinese localized name or substring
            for rid in sorted(religions):
                zh = T(rid, loc).lower()
                if zh == ql or ql in zh or ql in rid:
                    target_rel = rid
                    break
        if not target_rel:
            raise ValueError(f"Unknown --religion '{religion_arg}'. Examples: christianity, islam, buddhism, hinduism, zoroastrianism, germanic, 基督教, 伊斯兰教")
        label = T(target_rel, loc)

        def match_rel(key):
            if not key:
                return False
            if key == target_rel:
                return True
            if f2r.get(key) == target_rel or r2r.get(key) == target_rel:
                return True
            return False

        return label, match_rel

    # --faith filter (matches a specific faith or rite, including its main_rite & linked rites)
    q = faith_arg.strip()
    ql = q.lower()
    all_faiths = set(f2r.keys()) | set(f2rites.keys())
    all_rites = set(r2r.keys())
    target_tokens = set()
    label_key = None

    if ql in all_faiths:
        label_key = ql
        target_tokens = set(f2rites.get(ql, {ql}))
        target_tokens.add(ql)
    elif ql in all_rites:
        label_key = ql
        target_tokens = {ql}
        parent_f = rel_hier["rite_to_faith"].get(ql)
        if parent_f:
            target_tokens.add(parent_f)
    else:
        for fid in sorted(all_faiths):
            zh = T(fid, loc).lower()
            if zh == ql:
                label_key = fid
                target_tokens = set(f2rites.get(fid, {fid})) | {fid}
                break
        if not target_tokens:
            for rid in sorted(all_rites):
                zh = T(rid, loc).lower()
                if zh == ql:
                    label_key = rid
                    target_tokens = {rid}
                    parent_f = rel_hier["rite_to_faith"].get(rid)
                    if parent_f:
                        target_tokens.add(parent_f)
                    break
        if not target_tokens:
            for fid in sorted(all_faiths | all_rites):
                zh = T(fid, loc).lower()
                if ql in zh or ql in fid:
                    label_key = fid
                    target_tokens = set(f2rites.get(fid, {fid})) | {fid}
                    break
    if not target_tokens:
        raise ValueError(f"Unknown --faith '{faith_arg}'. Examples: catholic, orthodox, armenian_apostolic, ashari, 天主教, 东正教")
    label = T(label_key, loc)

    def match_faith(key):
        return bool(key and key in target_tokens)

    return label, match_faith


def read_game_version(game_dir: Path) -> str:
    launcher = game_dir.parent / "launcher" / "launcher-settings.json"
    try:
        data = json.loads(launcher.read_text(encoding="utf-8-sig"))
        return str(data.get("rawVersion") or data.get("version") or "unknown")
    except (OSError, ValueError, AttributeError):
        return "unknown"


def get_cache_key(game_dir: Path):
    raw_ver = read_game_version(game_dir)
    if raw_ver == "unknown":
        prov_png = game_dir / "map_data" / "provinces.png"
        if prov_png.exists():
            st = prov_png.stat()
            raw_ver = f"m{int(st.st_mtime)}_{st.st_size}"
    safe_ver = re.sub(r"[^A-Za-z0-9_.\-]", "_", str(raw_ver))
    dir_hash = hashlib.md5(str(game_dir.resolve()).lower().encode("utf-8")).hexdigest()[:8]
    return f"{CACHE_SCHEMA_VERSION}_{safe_ver}_{dir_hash}"


def load_culture_history(game_dir: Path):
    """Parse history/cultures/*.txt into stem -> sorted [(date_tuple, era_or_None, [innovations])]."""
    chist = {}
    hc_dir = game_dir / "history" / "cultures"
    if not hc_dir.exists():
        return chist
    for p in hc_dir.glob("*.txt"):
        blocks = []
        for k, _, v in parse_file(p):
            d = parse_date_key(k) if isinstance(k, str) else None
            if d is None or not isinstance(v, list):
                continue
            era = None
            innovs = []
            for sk, _, sv in v:
                if sk == "join_era" and isinstance(sv, str):
                    era = sv
                elif sk == "discover_innovation" and isinstance(sv, str):
                    innovs.append(sv)
            blocks.append((d, era, innovs))
        blocks.sort(key=lambda x: x[0])
        chist[p.stem] = blocks
    return chist


ERA_ZH_MAP = {
    "culture_era_tribal": "部落",
    "culture_era_early_medieval": "中早",
    "culture_era_high_medieval": "中盛",
    "culture_era_late_medieval": "中晚",
}


def get_culture_era_at_date(cid, heritage_id, culture_hist, start_date):
    blocks = culture_hist.get(cid)
    if blocks is None and heritage_id:
        blocks = culture_hist.get(heritage_id)
    if not blocks:
        return "部落", 0
    era = "culture_era_tribal"
    innovs = set()
    for d, e, invs in blocks:
        if d <= start_date:
            if e:
                era = e
            innovs.update(invs)
    return ERA_ZH_MAP.get(era, era), len(innovs)


def cleanup_stale_caches(current_cache_key: str):
    if not CACHE_DIR.exists():
        return
    for p in CACHE_DIR.glob("*.pkl"):
        if current_cache_key not in p.name:
            try:
                p.unlink()
            except Exception:
                pass


def build_duchy_graph(duchies, counties, baronies, prov_to_barony, full_adj):
    d_adj = collections.defaultdict(set)
    for d_id, d_info in duchies.items():
        for c_id in d_info["counties"]:
            for b_id in counties[c_id]["baronies"]:
                pid = baronies[b_id]["province"]
                if pid is None:
                    continue
                for npid in full_adj.get(pid, ()):
                    nb = prov_to_barony.get(npid)
                    if nb:
                        nd = baronies[nb]["duchy"]
                        if nd and nd != d_id:
                            d_adj[d_id].add(nd)
    return {k: sorted(v) for k, v in d_adj.items()}


def load_static_world(game_dir: Path, use_cache=True, *, write_cache=True):
    cache_key = get_cache_key(game_dir)
    cache_path = CACHE_DIR / f"static_{cache_key}.pkl"
    if use_cache and cache_path.exists():
        try:
            with open(cache_path, "rb") as f:
                return pickle.load(f)
        except Exception:
            pass

    loc = load_localization(game_dir)
    empires, kingdoms, duchies, counties, baronies, prov_to_barony = load_landed_titles(game_dir)
    raw_regions, _ = load_geographical_regions(game_dir, duchies, counties, baronies, prov_to_barony)
    prov_terrain, default_land, terrains, winter_bias = load_province_terrain_and_types(game_dir)
    (
        rgb_to_pid, pid_to_rgb, pid_to_name, sea_zones, river_provinces, lakes,
        climate, entrepot_counties, entrepot_provinces, county_disasters, prov_roads,
    ) = load_map_metadata(game_dir)
    all_landed_pids = {b["province"] for b in baronies.values() if b["province"] is not None}
    full_adj = dict(compute_adjacencies_for_provinces(game_dir, all_landed_pids, rgb_to_pid, pid_to_rgb))
    duchy_adj = build_duchy_graph(duchies, counties, baronies, prov_to_barony, full_adj)
    county_goods, need_cats, good_to_cat, good_price, res_districts = load_trade_system(game_dir)
    county_mods, mod_defs, barony_gs_special = load_game_start_modifiers(
        game_dir, duchies=duchies, counties=counties, baronies=baronies,
        prov_to_barony=prov_to_barony, raw_regions=raw_regions,
    )
    county_hs = load_holy_sites(game_dir)
    rel_hier = load_religion_hierarchy(game_dir)
    dist_to_pb, bldg_mods = load_special_building_summaries(game_dir)
    cult_info = load_culture_trade_info(game_dir, loc)
    culture_hist = load_culture_history(game_dir)

    world = {
        "cache_key": cache_key,
        "loc": loc,
        "empires": empires,
        "kingdoms": kingdoms,
        "duchies": duchies,
        "counties": counties,
        "baronies": baronies,
        "prov_to_barony": prov_to_barony,
        "raw_regions": raw_regions,
        "prov_terrain": prov_terrain,
        "default_land": default_land,
        "terrains": terrains,
        "winter_bias": winter_bias,
        "rgb_to_pid": rgb_to_pid,
        "pid_to_rgb": pid_to_rgb,
        "pid_to_name": pid_to_name,
        "sea_zones": sea_zones,
        "river_provinces": river_provinces,
        "lakes": lakes,
        "climate": climate,
        "entrepot_counties": entrepot_counties,
        "entrepot_provinces": entrepot_provinces,
        "county_disasters": dict(county_disasters),
        "prov_roads": dict(prov_roads),
        "full_adj": full_adj,
        "duchy_adj": duchy_adj,
        "county_goods": dict(county_goods),
        "need_cats": dict(need_cats),
        "good_to_cat": good_to_cat,
        "good_price": good_price,
        "res_districts": res_districts,
        "county_mods": dict(county_mods),
        "mod_defs": mod_defs,
        "barony_gs_special": dict(barony_gs_special),
        "county_hs": dict(county_hs),
        "rel_hier": rel_hier,
        "dist_to_pb": dist_to_pb,
        "bldg_mods": bldg_mods,
        "cult_info": cult_info,
        "culture_hist": culture_hist,
    }
    if use_cache and write_cache:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cleanup_stale_caches(cache_key)
            tmp_path = cache_path.with_suffix(".tmp")
            with open(tmp_path, "wb") as f:
                pickle.dump(world, f, protocol=pickle.HIGHEST_PROTOCOL)
            tmp_path.replace(cache_path)
        except Exception:
            pass
    return world


def warm_all_caches(game_dir: Path):
    """Idempotently warm static world + 867/1066/1178 snapshots; exits in <0.05s if already fresh."""
    cache_key = get_cache_key(game_dir)
    static_p = CACHE_DIR / f"static_{cache_key}.pkl"
    date_paths = [
        (d, CACHE_DIR / f"date_{cache_key}_{d[0]}_{d[1]}_{d[2]}.pkl")
        for d in PRESET_DATES.values()
    ]
    if static_p.exists() and all(p.exists() for _, p in date_paths):
        print(f"[Cache] Up to date ({cache_key}).")
        return
    print(f"[Cache] Warming CK3 analyzer cache ({cache_key})...")
    world = load_static_world(game_dir, use_cache=True)
    for d, p in date_paths:
        if not p.exists():
            load_date_snapshot(game_dir, world, d, use_cache=True)
    print(f"[Cache] Warm-up complete ({cache_key}).")


def load_date_snapshot(game_dir: Path, world, start_date, use_cache=True, *, write_cache=True):
    date_tag = f"{start_date[0]}_{start_date[1]}_{start_date[2]}"
    cache_path = CACHE_DIR / f"date_{world['cache_key']}_{date_tag}.pkl"
    if use_cache and cache_path.exists():
        try:
            with open(cache_path, "rb") as f:
                return pickle.load(f)
        except Exception:
            pass

    all_pids = {b["province"] for b in world["baronies"].values() if b["province"] is not None}
    all_titles = set(world["kingdoms"].keys()) | set(world["duchies"].keys()) | set(world["counties"].keys())
    prov_hist = load_province_history(game_dir, all_pids, start_date)
    title_hist = load_title_history(game_dir, all_titles, start_date)
    snap = {"prov_hist": prov_hist, "title_hist": title_hist}
    if use_cache and write_cache:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            tmp_path = cache_path.with_suffix(".tmp")
            with open(tmp_path, "wb") as f:
                pickle.dump(snap, f, protocol=pickle.HIGHEST_PROTOCOL)
            tmp_path.replace(cache_path)
        except Exception:
            pass
    return snap


# Notable district-slot / tax-archetype cultural traditions (surfaced cleanly under --cultures without altering market scoring)
TALL_ARCHETYPE_TRADITIONS = {
    "tradition_agrarian": "村庄+1槽,农业税+15%",
    "tradition_intensive_farming": "村庄+1槽,农业税+15%,稻田跨时代超升",
    "tradition_contado": "农业税+10%,村庄造价-15%,农副产+15%",
    "tradition_vegetarianism": "农业税+10%,平原繁荣+10%",
    "tradition_artisans": "行会+1槽,工匠税+15%",
    "tradition_seafaring": "港口+1槽",
    "tradition_maritime_mercantilism": "港口提前升级,海事/商业税+10%,运力+10%,航程+3",
    "tradition_monsoon_traders": "港口提前升级,港口子建筑规模+10,海事税+15%,航程+4",
    "tradition_republican_legacy": "城市跨时代超升,工匠税+10%",
    "tradition_parochialism": "城市跨时代超升",
    "tradition_fervent_temple_builders": "神殿/寺庙城塞和宗教双区提前升级,两区造价+10%",
    "tradition_city_keepers": "住宅+1槽",
    "tradition_ep3_palace_politics": "贵族+1槽",
    "tradition_tgp_court_machinations": "贵族+1槽",
    "tradition_scholar_officials": "官僚+1槽",
    "tradition_astute_diplomats": "王城+1槽",
    "tradition_tgp_fortified_strongholds": "寺庙城堡+1槽",
    "tradition_ancient_miners": "当地采矿税+10%",
    "tradition_metal_craftsmanship": "角色采矿税+10%,军队维护费+10%",
    "tradition_mountaineer_ruralism": "采矿税+10%,丘陵/山地繁荣+10%",
    "tradition_saharan_traders": "绿洲村庄+1槽,市场首府解锁车队驿站(+50规模)",
    "tradition_caravaneers": "市场首府解锁车队驿站(+50规模,商业税+25%)",
    "tradition_silk_road_traders": "绿洲住宅加槽,市场首府解锁车队驿站(+50规模,商业税+25%)",
    "tradition_monastic_communities": "宗教社区+1槽,降低社区地产等级门槛,宗教税+10%",
    "tradition_civic_religion": "行会+2槽,民政税+10%,宗教税-25%,宗教区限神殿/寺庙城塞或神权持有人",
    "tradition_warrior_monks": "神殿+1~4军事,宗教/神殿学校+军事勇武",
    "tradition_tgp_warrior_monks": "神殿+1~4军事(日本僧兵)",
    "tradition_sacred_mountains": "山地/沙漠山地宗教双区+1槽",
    "tradition_sacred_groves": "森林/针叶林/丛林宗教双区+1槽",
    "tradition_tgp_hydraulic_builders": "湿地/梯田丘陵宗教双区+1槽",
}

VOTIVE_PARAM_TO_GOOD = {
    "votive_incense_demand": "trade_good_incense",
    "votive_gold_demand": "trade_good_gold",
    "votive_silver_demand": "trade_good_silver",
    "votive_gems_demand": "trade_good_gems",
    "votive_ceramics_demand": "trade_good_ceramics",
    "votive_lacquerware_demand": "trade_good_lacquerware",
    "votive_amber_demand": "trade_good_amber",
    "votive_copper_demand": "trade_good_copper",
    "votive_ivory_demand": "trade_good_ivory",
    "votive_spices_demand": "trade_good_spices",
    "votive_medicaments_demand": "trade_good_medicaments",
}

HOUSING_PARAM_TO_GOOD = {
    "housing_olive_oil_demand": "trade_good_oil",
    "housing_tea_demand": "trade_good_tea",
    "housing_fruit_demand": "trade_good_fruit",
    "housing_honey_demand": "trade_good_honey",
    "housing_cheese_demand": "trade_good_cheese",
}

COURT_FINERY_PARAM_TO_GOOD = {
    "court_finery_furs_demand": "trade_good_furs",
    "court_finery_silk_demand": "trade_good_silk",
    "court_finery_textiles_demand": "trade_good_textiles",
}

# Economic & military regional heritage demands; market price modifiers depend on the building.
REGIONAL_HERITAGE_CORE_DEMANDS = {
    "saharan_gold_minting": "金→城/堡城镇民政税(最高+8%)",
    "silver_ingot_currency": "银→城/堡城镇民政税(最高+8%)",
    "fleet_timber_imports": "木→沿海城海事税(最高+0.4)",
    "fustian_weaving": "棉→城市工匠税+2%&纺织增产+3%/份",
    "cloth_mordant_alum": "明矾→有羊毛潜力的城市或村庄织工增产+3%/份",
    "northern_salt_curing": "盐→渔区+10%产/海事税+2%&降鱼买价",
    "saharan_salt_reliance": "盐→部落/村庄税",
    "butter_tea_drinking": "茶→牧场/毛/牛增产&神殿虔诚",
    "copper_casting": "铜→部落经济区部落税",
    "chinese_ceramics_barter": "陶瓷→万蒂兰/寺庙城堡税",
    "imported_war_horses": "马→城堡/军事区强化轻重骑(+3%/份)",
    "song_horse_shortage": "马→驻防地/军事区强化轻重骑(+3%/份)",
    "hetaireia_guard": "丝绸→替代王城骑士大厅皮革",
    "steppe_border_trade": "游牧营地丝绸→封臣牧群贡献,麦→牧群获取",
}

# Prestige/piety regional heritage demands involving high-value goods (surfaced in --mode republic for extra demand/sell_price)
REGIONAL_HERITAGE_REPUBLIC_HIGH_DEMANDS = {
    "spiced_cuisine": "香料(0.095)→城/堡威望+卖价",
    "ivory_carving_patronage": "象牙(0.070)→城市威望+卖价",
    "glass_bead_trade": "玻璃(0.110)→部落威望+卖价",
    "saharan_cloth_imports": "纺织品(0.100)→城/部落威望+卖价",
    "amber_amulets": "琥珀(0.075)→部落威望+卖价",
    "gilded_temples": "黄金(0.118)→寺庙城堡虔诚+卖价",
    "temple_silver_offerings": "白银(0.105)→神殿虔诚+卖价",
}


def load_culture_trade_info(game_dir: Path, loc: dict):
    trad_mods = {}
    for p in (game_dir / "common" / "culture" / "traditions").glob("*.txt"):
        txt = re.sub(r"#.*", "", p.read_text(encoding="utf-8-sig", errors="ignore"))
        for m in re.finditer(r"^(tradition_[a-z0-9_]+)\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
            tmods = re.findall(r"(trade_[a-z0-9_]+)\s*=\s*([^\s}]+)", m.group(2))
            if tmods:
                trad_mods[m.group(1)] = [f"{k}={v}" for k, v in tmods]

    # Parse 4-layer heritage demands: votive, housing comfort, court finery, and regional economic/military demands
    heritage_demands = {}
    hp = game_dir / "common" / "culture" / "pillars" / "00_heritage.txt"
    if hp.exists():
        htxt = re.sub(r"#.*", "", hp.read_text(encoding="utf-8-sig", errors="ignore"))
        for m in re.finditer(r"^(heritage_[a-z0-9_]+)\s*=\s*\{(.*?)^\}", htxt, re.M | re.S):
            hname, hbody = m.group(1), m.group(2)
            votive = [VOTIVE_PARAM_TO_GOOD[k] for k in VOTIVE_PARAM_TO_GOOD if re.search(rf"\b{k}\s*=\s*yes", hbody)]
            housing = [HOUSING_PARAM_TO_GOOD[k] for k in HOUSING_PARAM_TO_GOOD if re.search(rf"\b{k}\s*=\s*yes", hbody)]
            finery = [COURT_FINERY_PARAM_TO_GOOD[k] for k in COURT_FINERY_PARAM_TO_GOOD if re.search(rf"\b{k}\s*=\s*yes", hbody)]
            reg_core = [REGIONAL_HERITAGE_CORE_DEMANDS[k] for k in REGIONAL_HERITAGE_CORE_DEMANDS if re.search(rf"\b{k}\s*=\s*yes", hbody)]
            reg_rep = [REGIONAL_HERITAGE_REPUBLIC_HIGH_DEMANDS[k] for k in REGIONAL_HERITAGE_REPUBLIC_HIGH_DEMANDS if re.search(rf"\b{k}\s*=\s*yes", hbody)]
            heritage_demands[hname] = {
                "votive": votive,
                "housing": housing,
                "finery": finery,
                "regional_core": reg_core,
                "regional_republic": reg_rep,
            }

    cult_info = {}
    for p in (game_dir / "common" / "culture" / "cultures").glob("*.txt"):
        txt = re.sub(r"#.*", "", p.read_text(encoding="utf-8-sig", errors="ignore"))
        for m in re.finditer(r"^([a-z0-9_]+)\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
            cname, body = m.group(1), m.group(2)
            body_no_fallback = re.sub(r"\bfallback\s*=\s*tradition_[a-z0-9_]+", "", body)
            trads = re.findall(r"tradition_[a-z0-9_]+", body_no_fallback)
            hm = re.search(r"\bheritage\s*=\s*(heritage_[a-z0-9_]+)", body)
            hkey = hm.group(1) if hm else None
            hd = heritage_demands.get(hkey, {"votive": [], "housing": [], "finery": [], "regional_core": [], "regional_republic": []})
            t_hits = {T(tr + "_name", loc, T(tr, loc)): trad_mods[tr] for tr in trads if tr in trad_mods}
            arch_hits = {T(tr + "_name", loc, T(tr, loc)): TALL_ARCHETYPE_TRADITIONS[tr] for tr in trads if tr in TALL_ARCHETYPE_TRADITIONS}
            if trads or hkey:
                cult_info[cname] = {
                    "zh": T(cname, loc),
                    "heritage": hkey,
                    "heritage_zh": T(hkey + "_name", loc, T(hkey, loc)) if hkey else "",
                    "votive_goods": hd["votive"],
                    "votive_goods_zh": [T(g, loc) for g in hd["votive"]],
                    "housing_goods": hd["housing"],
                    "housing_goods_zh": [T(g, loc) for g in hd["housing"]],
                    "finery_goods": hd["finery"],
                    "finery_goods_zh": [T(g, loc) for g in hd["finery"]],
                    "regional_heritage_demands": hd["regional_core"],
                    "regional_heritage_republic_demands": hd["regional_republic"],
                    "trade_traditions": t_hits,
                    "tall_traditions": arch_hits,
                }
    return cult_info


def load_trade_system(game_dir: Path):
    county_goods = collections.defaultdict(list)
    for k, _, v in parse_file(game_dir / "common" / "trade" / "county_potential_trade_goods" / "county_potential_trade_goods.txt"):
        if isinstance(k, str) and isinstance(v, list):
            for sk, _, sv in v:
                if sk == "counties" and isinstance(sv, list):
                    for _, _, c in sv:
                        if isinstance(c, str):
                            county_goods[c].append(k)

    need_cats = {}
    good_to_cat = {}
    for k, _, v in parse_file(game_dir / "common" / "trade" / "trade_good_categories" / "01_need_type_trade_good_categories.txt"):
        if isinstance(k, str) and isinstance(v, list):
            for sk, _, sv in v:
                if sk == "trade_goods" and isinstance(sv, list):
                    goods = [x for _, _, x in sv if isinstance(x, str)]
                    need_cats[k] = goods
                    for g in goods:
                        good_to_cat[g] = k

    good_price = {}
    basic_goods_live = set()
    for k, _, v in parse_file(game_dir / "common" / "trade" / "trade_good_types" / "basic_trade_goods.txt"):
        if isinstance(k, str) and isinstance(v, list):
            for sk, _, sv in v:
                if sk == "base_price":
                    try:
                        good_price[k] = float(sv)
                    except Exception:
                        pass
                elif sk == "is_basic" and sv == "yes":
                    basic_goods_live.add(k)

    # Dynamically sync BASIC_CATEGORIES from live is_basic = yes flags in basic_trade_goods.txt
    if basic_goods_live:
        live_basic_cats = sorted({good_to_cat[g] for g in basic_goods_live if g in good_to_cat})
        if live_basic_cats:
            BASIC_CATEGORIES[:] = live_basic_cats

    bldg_prod = collections.defaultdict(set)
    for p in list((game_dir / "common" / "buildings" / "resource_district_buildings").glob("*.txt")) + [game_dir / "common" / "buildings" / "regular_primary_buildings.txt"]:
        txt = p.read_text(encoding="utf-8-sig", errors="ignore")
        for m in re.finditer(r"^([a-z0-9_]+)\s*=\s*\{(.*?)^\}", txt, re.M | re.S):
            bname, bbody = m.group(1), m.group(2)
            prods = set(re.findall(r"(trade_good_[a-z0-9_]+)_production_add", bbody))
            if prods:
                bldg_prod[bname] |= prods

    rd_txt = (game_dir / "common" / "districts" / "resource_districts.txt").read_text(encoding="utf-8-sig", errors="ignore")
    res_districts = {}
    for m in re.finditer(r"^([a-z0-9_]+_district)\s*=\s*\{(.*?)^\}", rd_txt, re.M | re.S):
        dname, dbody = m.group(1), m.group(2)
        pots = re.findall(r"has_potential_for_trade_good\s*=\s*trade_good_type:(trade_good_[a-z0-9_]+)", dbody)
        pb_m = re.search(r"primary_building\s*=\s*(\w+)", dbody)
        pb = pb_m.group(1) if pb_m else None
        bldgs_m = re.search(r"buildings\s*=\s*\{(.*?)\}", dbody, re.S)
        main_bldgs = []
        if bldgs_m:
            bsec = bldgs_m.group(1)
            if "#Minor Resource Buildings" in bsec:
                bsec = bsec.split("#Minor Resource Buildings")[0]
            for ln in bsec.splitlines():
                ln = ln.split("#")[0].strip()
                if ln:
                    main_bldgs.append(ln)
        primary_out = set(bldg_prod.get(pb, set())) if pb else set()
        proc_out = set()
        for b in main_bldgs:
            # Exclude region/culture-locked shared buildings by default
            if b.startswith(("naphta_pit", "lacquerware_workshop", "wanua_", "monsoon_")):
                continue
            proc_out |= bldg_prod.get(b, set())
        res_districts[dname] = {
            "potentials": pots,
            "primary_building": pb,
            "primary_out": primary_out,
            "main_buildings_out": proc_out,
        }

    return county_goods, need_cats, good_to_cat, good_price, res_districts


def load_special_building_summaries(game_dir: Path):
    dist_to_pb = {}
    for fn in ("special_districts.txt", "special_mines_districts.txt", "other_special_districts.txt", "great_districts.txt", "entrepot_districts.txt"):
        p = game_dir / "common" / "districts" / fn
        if not p.exists():
            continue
        for k, _, v in parse_file(p):
            if isinstance(k, str) and isinstance(v, list):
                for sk, _, sv in v:
                    if sk == "primary_building" and isinstance(sv, str):
                        dist_to_pb[k] = sv

    bldg_mods = {}
    spec_files = list((game_dir / "common" / "buildings" / "special_buildings").glob("*.txt"))
    for extra_rel in ("pam_buildings.txt", "tgp_great_project_buildings.txt"):
        ep = game_dir / "common" / "buildings" / extra_rel
        if ep.exists():
            spec_files.append(ep)
    for p in spec_files:
        for k, _, v in parse_file(p):
            if not isinstance(k, str) or not isinstance(v, list):
                continue
            mods = {}
            for sk, _, sv in v:
                if sk in ("province_modifier", "county_modifier", "character_modifier", "county_holder_character_modifier") and isinstance(sv, list):
                    for mk, _, mv in sv:
                        if isinstance(mk, str) and isinstance(mv, str):
                            mods[mk] = mv
            bldg_mods[k] = mods
    return dist_to_pb, bldg_mods


HOLDING_SHORT_ZH = {
    "castle_holding": "堡",
    "city_holding": "城",
    "church_holding": "寺",
    "temple_citadel_holding": "寺堡",
    "tribal_holding": "部",
    "nomad_holding": "牧",
    "herder_holding": "牧民",
}


def format_holdings_summary(holdings: dict, total_baronies: int):
    empty = holdings.get("none", 0)
    built = max(0, total_baronies - empty)
    parts = []
    for hk in ("castle_holding", "city_holding", "church_holding", "temple_citadel_holding", "tribal_holding", "nomad_holding", "herder_holding"):
        cnt = holdings.get(hk, 0)
        if cnt:
            parts.append(f"{HOLDING_SHORT_ZH[hk]}{cnt}")
    detail = "".join(parts) if parts else "-"
    return f"建{built}/空{empty}:{detail}"


SPEC_MOD_PRIORITY = (
    "tax", "production", "province_size", "prosperity", "control_baseline",
    "learning", "stewardship", "diplomacy", "martial", "piety", "prestige",
    "fort_level", "build_gold_cost", "development", "knight", "men_at_arms",
)


def format_special_mods(mods: dict, limit=5):
    if not mods:
        return ""
    def rank_key(kv):
        mk = kv[0]
        for idx, kw in enumerate(SPEC_MOD_PRIORITY):
            if kw in mk:
                return (idx, mk)
        return (len(SPEC_MOD_PRIORITY), mk)
    picked = sorted(mods.items(), key=rank_key)[:limit]
    return ",".join(f"{k}={v}" for k, v in picked)


def find_nearest_flax_duchies(start_duchy, duchy_adj, duchies, county_goods, loc, max_hops=5, limit=3):
    flax_duchies = {
        d for d, di in duchies.items()
        if any("trade_good_flax" in county_goods.get(c, ()) for c in di["counties"])
    }
    if not flax_duchies:
        return []
    q = collections.deque([(start_duchy, 0)])
    visited = {start_duchy}
    hits = []
    while q and len(hits) < limit:
        cur, dist = q.popleft()
        if dist > 0 and cur in flax_duchies:
            flax_cs = [T(c, loc) for c in duchies[cur]["counties"] if "trade_good_flax" in county_goods.get(c, ())]
            k_zh = T(duchies[cur]["kingdom"] or "", loc)
            hits.append(f"{T(cur, loc)}[{k_zh},{dist}跳]({','.join(flax_cs[:2])})")
            if len(hits) >= limit:
                break
        if dist < max_hops:
            for nb in duchy_adj.get(cur, ()):
                if nb not in visited:
                    visited.add(nb)
                    q.append((nb, dist + 1))
    return hits


def get_county_district_options(c_goods, res_districts, good_to_cat, cap_ter_info):
    c_set = set(c_goods)
    g_mults = cap_ter_info.get("good_prod_mult", {})
    c_mults = cap_ter_info.get("cat_prod_mult", {})
    options = []
    for dname, info in res_districts.items():
        matched_pots = [g for g in info["potentials"] if g in c_set]
        if not matched_pots:
            continue
        if dname == "mine_district":
            prim = set(matched_pots)
            proc = set()
            if prim & {"trade_good_gold", "trade_good_silver", "trade_good_gems", "trade_good_jade"}:
                proc.add("trade_good_jewelry")
            if "trade_good_alum" in prim:
                proc.add("trade_good_medicaments")
        else:
            prim = set(matched_pots) | set(info["primary_out"])
            proc = set(info["main_buildings_out"]) - prim
        all_g = prim | proc
        all_cats = {good_to_cat[g] for g in all_g if g in good_to_cat}
        basic_cats = all_cats & set(BASIC_CATEGORIES)
        low_margin_cats = all_cats & set(NON_BASIC_LOW_MARGIN_CATEGORIES)
        terrain_bonus = sum(g_mults.get(g, 0.0) + c_mults.get(good_to_cat.get(g, ""), 0.0) for g in prim)
        rare_bonus = sum(0.05 for g in prim if g in RARE_HIGH_VALUE_GOODS)
        options.append({
            "district": dname,
            "primary_goods": sorted(prim),
            "processed_goods": sorted(proc),
            "all_cats": all_cats,
            "basic_cats": basic_cats,
            "low_margin_cats": low_margin_cats,
            "terrain_bonus": terrain_bonus,
            "rare_bonus": rare_bonus,
        })
    return options


LUXURY_2G_DISTRICTS = {
    "silk_district",
    "spices_district",
    "sugar_district",
    "ceramics_district",
    "medicaments_district",
    "ivory_district",
}

EMPIRE_CORE_HARD_NON_BASIC_CATS = {
    "trade_category_luxury_consumption",
    "trade_category_fabrics",
    "trade_category_comforts",
    "trade_category_clothes",
    "trade_category_luxury_items",
    "trade_category_incense",
    "trade_category_dyes",
}


def empire_core_opt_yield(o, has_special_mine, duchy_has_ports):
    """Source-grounded Lv10 resource tax + signature sub-building value for big-realm capital '改稻为桑' siting."""
    dn = o["district"]
    prim = set(o["primary_goods"])
    if dn == "silk_district":
        base = 4.25  # 2.00 primary + 2.00 Lv10 textiles_silk_building_10 + 0.25 artisan + 200 textiles
    elif dn in ("spices_district", "sugar_district"):
        base = 3.20  # 2.00 primary + feeds exploding luxury_consumption (Patrician / Lord's Chamber)
    elif dn == "mine_district":
        if has_special_mine:
            base = 3.80
        elif "trade_good_gold" in prim and "trade_good_silver" in prim:
            base = 3.40  # 1.75 primary + Mint V (+1.50 civic) + Jeweler V
        elif prim & MINE_PRECIOUS_GOODS:
            base = 2.80
        else:
            base = 1.85  # 1.75 primary + iron/copper stationed MAA buffs
    elif dn in ("ceramics_district", "ivory_district", "medicaments_district"):
        base = 2.15  # 2.00 primary
    elif dn == "flax_district":
        base = 1.85 if duchy_has_ports else 1.35  # Shipyards + Wharf specifically demand flax
    elif dn in ("cotton_district", "wool_district", "hemp_district", "tea_district", "fruit_district", "oil_district", "incense_district", "dyes_district"):
        base = 1.35
    else:
        base = 0.65  # 1.00 basic goods easily imported via free Distribution Routes
    return round(base + o["terrain_bonus"] * 0.25, 4)


def optimize_duchy_market(duchy_counties_data, good_to_cat, good_price, start_year=1066, empire_core=False, village_outputs=None,
                          food_rules=None):
    # Illustrative upgrade tiers, not historical building levels.
    start_village_lv = 1 if start_year < 1000 else (2 if start_year < 1150 else 3)
    village_outputs = village_outputs or {}
    n = len(duchy_counties_data)
    opts_per_c = [cd["district_options"] for cd in duchy_counties_data]

    best_assign = [None] * n
    cur_assign = [None] * n
    special_mine_flags = [any("mine" in s["slot"] for s in cd["special_slots"]) for cd in duchy_counties_data]

    nodes_visited = 0
    NODE_CAP = 250000

    if empire_core:
        # Big-realm capital "改稻为桑" objective:
        # Assume 16 is_basic goods arrive free via Distribution Routes from vassal duchies;
        # maximize 2.00-tax luxury districts (especially Silk Lv10 sub-building & Sugar/Spices),
        # gold/silver/special mines, and hard non-basic categories (luxury_consumption/fabrics/comforts/etc.).
        duchy_has_ports = any(cd["any_barony_port_ok"] for cd in duchy_counties_data)
        yield_per_c = [
            [empire_core_opt_yield(o, special_mine_flags[i], duchy_has_ports) for o in opts_per_c[i]]
            for i in range(n)
        ]
        suffix_max_y = [0.0] * (n + 1)
        suffix_hard = [set() for _ in range(n + 1)]
        for i in range(n - 1, -1, -1):
            suffix_max_y[i] = suffix_max_y[i + 1] + (max(yield_per_c[i]) if yield_per_c[i] else 0.0)
            sh = set(suffix_hard[i + 1])
            for o in opts_per_c[i]:
                sh |= (o["all_cats"] & EMPIRE_CORE_HARD_NON_BASIC_CATS)
            suffix_hard[i] = sh

        best_ec = (-1.0, -1, -1)

        def dfs_ec(idx, cur_y, cur_hard, cur_all, cur_mines):
            nonlocal best_ec, best_assign, nodes_visited
            nodes_visited += 1
            if nodes_visited > NODE_CAP:
                return
            if idx == n:
                sc = (round(cur_y + len(cur_hard) * 1.15, 4), cur_mines, len(cur_all))
                if sc > best_ec:
                    best_ec = sc
                    best_assign = list(cur_assign)
                return
            ub = round(cur_y + suffix_max_y[idx] + len(cur_hard | suffix_hard[idx]) * 1.15, 4)
            if ub < best_ec[0]:
                return
            opts = opts_per_c[idx]
            if not opts:
                cur_assign[idx] = None
                dfs_ec(idx + 1, cur_y, cur_hard, cur_all, cur_mines)
                return
            has_sm = special_mine_flags[idx]
            order = sorted(
                range(len(opts)),
                key=lambda k: (
                    yield_per_c[idx][k] + len((opts[k]["all_cats"] & EMPIRE_CORE_HARD_NON_BASIC_CATS) - cur_hard) * 1.15,
                    1 if (has_sm and opts[k]["district"] == "mine_district") else 0,
                ),
                reverse=True,
            )
            for k in order:
                opt = opts[k]
                cur_assign[idx] = opt
                mine_hit = 1 if (has_sm and opt["district"] == "mine_district") else 0
                dfs_ec(
                    idx + 1,
                    cur_y + yield_per_c[idx][k],
                    cur_hard | (opt["all_cats"] & EMPIRE_CORE_HARD_NON_BASIC_CATS),
                    cur_all | opt["all_cats"],
                    cur_mines + mine_hit,
                )

        dfs_ec(0, 0.0, set(), set(), 0)
    else:
        # Optional stress test: maximize gross demand covered, capping each side separately.
        # Remaining ties use the normal category, mine and export heuristic.
        demand = settled_food_demand(duchy_counties_data, food_rules) if food_rules else 0
        yields = []
        for county in duchy_counties_data:
            active = food_rules and any(b["is_capital"] and b["holding"] in SETTLED_HOLDINGS
                                        for b in county["baronies"])
            yields.append(food_rules["output"] if active else {})
        suffix_food = [(0, 0)] * (n + 1)
        best_score = (-1,) * 7

        suffix_low = [set() for _ in range(n + 1)]
        suffix_basic = [set() for _ in range(n + 1)]
        suffix_all = [set() for _ in range(n + 1)]
        suffix_mines = [0] * (n + 1)
        for i in range(n - 1, -1, -1):
            sl = set(suffix_low[i + 1])
            sb = set(suffix_basic[i + 1])
            sa = set(suffix_all[i + 1])
            for opt in opts_per_c[i]:
                sl |= opt["low_margin_cats"]
                sb |= opt["basic_cats"]
                sa |= opt["all_cats"]
            suffix_low[i] = sl
            suffix_basic[i] = sb
            suffix_all[i] = sa
            suffix_mines[i] = suffix_mines[i + 1] + (1 if special_mine_flags[i] else 0)
            amounts = [yields[i].get(opt["district"], (0, 0)) for opt in opts_per_c[i]]
            # Optimistic bound allows a county to produce both even if the districts compete.
            suffix_food[i] = tuple(suffix_food[i + 1][j] + max((a[j] for a in amounts), default=0)
                                   for j in (0, 1))

        def dfs(idx, cur_low, cur_basic, cur_all, cur_mines, cur_goods, cur_val, grain, meat):
            nonlocal best_score, best_assign, nodes_visited
            nodes_visited += 1
            if nodes_visited > NODE_CAP:
                return
            if idx == n:
                sc = (min(grain, demand) + min(meat, demand),
                      len(cur_basic & FOOD_CATEGORIES), len(cur_basic), len(cur_low),
                      len(cur_all), cur_mines, round(cur_val, 4))
                if sc > best_score:
                    best_score = sc
                    best_assign = list(cur_assign)
                return

            possible_basic = cur_basic | suffix_basic[idx]
            upper_bound = (
                min(grain + suffix_food[idx][0], demand) + min(meat + suffix_food[idx][1], demand),
                len(possible_basic & FOOD_CATEGORIES), len(possible_basic),
                len(cur_low | suffix_low[idx]), len(cur_all | suffix_all[idx]),
                cur_mines + suffix_mines[idx],
            )
            if upper_bound < best_score[:-1]:
                return

            opts = opts_per_c[idx]
            if not opts:
                cur_assign[idx] = None
                dfs(idx + 1, cur_low, cur_basic, cur_all, cur_mines, cur_goods, cur_val, grain, meat)
                return

            has_special_mine = special_mine_flags[idx]

            def opt_val(o):
                prim_set = set(o["primary_goods"])
                new_g = prim_set - cur_goods
                dup_g = prim_set & cur_goods
                # Avoid duplicating basic low-value surplus; reward distinct goods, high-value exports & terrain synergy
                v = sum(good_price.get(g, 0.03) + (0.04 if g in RARE_HIGH_VALUE_GOODS else 0.02) for g in new_g)
                v += sum(good_price.get(g, 0.03) * (0.65 if g in RARE_HIGH_VALUE_GOODS else 0.1) for g in dup_g)
                v += o["terrain_bonus"] * 0.12
                return v

            scored_opts = sorted(
                opts,
                key=lambda o: (
                    min(yields[idx].get(o["district"], (0, 0))[0], max(0, demand - grain))
                    + min(yields[idx].get(o["district"], (0, 0))[1], max(0, demand - meat)),
                    len((o["basic_cats"] - cur_basic) & FOOD_CATEGORIES),
                    1 if (has_special_mine and o["district"] == "mine_district") else 0,
                    len(o["basic_cats"] - cur_basic),
                    len(o["low_margin_cats"] - cur_low),
                    len(o["all_cats"] - cur_all),
                    opt_val(o),
                ),
                reverse=True,
            )
            for opt in scored_opts:
                cur_assign[idx] = opt
                g, m = yields[idx].get(opt["district"], (0, 0))
                mine_hit = 1 if (has_special_mine and opt["district"] == "mine_district") else 0
                dfs(
                    idx + 1,
                    cur_low | opt["low_margin_cats"],
                    cur_basic | opt["basic_cats"],
                    cur_all | opt["all_cats"],
                    cur_mines + mine_hit,
                    cur_goods | set(opt["primary_goods"]),
                    cur_val + opt_val(opt),
                    grain + g, meat + m,
                )

        dfs(0, set(), set(), set(), 0, set(), 0.0, 0, 0)

    potential_basic = set()
    potential_low = set()
    potential_all = set()
    village_freeride_cats = set()
    for cd in duchy_counties_data:
        sub_baronies = cd["settled_secondary_count"]
        for g in cd["potential_goods"]:
            if sub_baronies > 0 and g in village_outputs:
                if g in good_to_cat:
                    village_freeride_cats.add(good_to_cat[g])
                if g in ("trade_good_cattle", "trade_good_wool"):
                    village_freeride_cats.add("trade_category_comforts")
            if g in good_to_cat:
                cat = good_to_cat[g]
                potential_all.add(cat)
                if cat in BASIC_CATEGORIES:
                    potential_basic.add(cat)
                if cat in NON_BASIC_LOW_MARGIN_CATEGORIES:
                    potential_low.add(cat)
        for opt in cd["district_options"]:
            potential_all |= opt["all_cats"]
            potential_basic |= opt["basic_cats"]
            potential_low |= opt["low_margin_cats"]

    good_providers = collections.defaultdict(list)
    for cd in duchy_counties_data:
        for g in cd["potential_goods"]:
            good_providers[g].append(cd["id"])

    conflicts = []
    for i, cd in enumerate(duchy_counties_data):
        chosen = best_assign[i]
        chosen_goods = set(chosen["primary_goods"]) if chosen else set()
        dropped_unique = [g for g in cd["potential_goods"] if g not in chosen_goods and len(good_providers[g]) == 1]
        if dropped_unique and chosen:
            sub_b = cd["settled_secondary_count"]
            freeride_notes = {
                g: (
                    village_outputs[g][start_village_lv] * sub_b,
                    village_outputs[g][5] * sub_b,
                    start_village_lv,
                )
                for g in dropped_unique
                if sub_b > 0 and {start_village_lv, 5} <= village_outputs.get(g, {}).keys()
            }
            conflicts.append({
                "county": cd["id"],
                "chosen_district": chosen["district"],
                "chosen_primary": chosen["primary_goods"],
                "dropped_unique_goods": dropped_unique,
                "village_freeride_lv5": freeride_notes,
            })

    covered_low = set()
    covered_basic = set()
    covered_all = set()
    for opt in best_assign:
        if opt:
            covered_low |= opt["low_margin_cats"]
            covered_basic |= opt["basic_cats"]
            covered_all |= opt["all_cats"]

    covered_high = covered_all & set(NON_BASIC_HIGH_VALUE_CATEGORIES)
    primary_cats = {good_to_cat.get(g) for opt in best_assign if opt for g in opt["primary_goods"]}
    # Village cattle produce livestock and cheese. Meat requires a separate conversion.
    possible = covered_basic | village_freeride_cats
    if "trade_good_cattle" in village_outputs and any(
        cd["settled_secondary_count"] and "trade_good_cattle" in cd["potential_goods"]
        for cd in duchy_counties_data
    ):
        possible.add("trade_category_meat")
    if FOOD_CATEGORIES <= primary_cats:
        food_status = "主区可产谷和肉鱼"
    elif FOOD_CATEGORIES <= possible:
        food_status = "谷和肉鱼需加工或改建村庄补齐"
    else:
        missing = [label for cat, label in (("trade_category_cereals", "谷"), ("trade_category_meat", "肉鱼"))
                   if cat not in possible]
        food_status = "本方案缺" + "和".join(missing) + "来源"

    return {
        "food_status": food_status + ("（主产量见明细）" if food_rules else "（未核数量）"),
        "food_pair_primary": FOOD_CATEGORIES <= primary_cats,
        "food_pair_possible": FOOD_CATEGORIES <= possible,
        "search_truncated": nodes_visited > NODE_CAP,
        "best_low_margin_count": len(covered_low),
        "missing_low_margin_cats": [c for c in NON_BASIC_LOW_MARGIN_CATEGORIES if c not in covered_low],
        "village_covered_low_margin": sorted((village_freeride_cats & set(NON_BASIC_LOW_MARGIN_CATEGORIES)) - covered_low),
        "potential_low_margin_count": len(potential_low),
        "best_high_value_count": len(covered_high),
        "missing_high_value_cats": [c for c in NON_BASIC_HIGH_VALUE_CATEGORIES if c not in covered_high],
        "best_basic_count": len(covered_basic),
        "best_basic_cats": sorted(covered_basic),
        "missing_basic_cats": [c for c in BASIC_CATEGORIES if c not in covered_basic],
        "potential_basic_count": len(potential_basic),
        "potential_missing_basic": [c for c in BASIC_CATEGORIES if c not in potential_basic],
        "best_all_count": len(covered_all),
        "best_all_cats": sorted(covered_all),
        "potential_all_count": len(potential_all),
        "assignment": [
            {
                "county": duchy_counties_data[i]["id"],
                "district": best_assign[i]["district"] if best_assign[i] else None,
                "primary": best_assign[i]["primary_goods"] if best_assign[i] else [],
                "processed": best_assign[i]["processed_goods"] if best_assign[i] else [],
            }
            for i in range(n)
        ],
        "conflicts": conflicts,
    }


def resolve_target_duchies(targets, regions, empires, kingdoms, duchies, counties, raw_regions, resolve_region_duchies, loc):
    selected = []

    def add_duchy(d):
        if d in duchies and duchies[d]["counties"] and d not in selected:
            selected.append(d)

    for reg in regions:
        if reg in raw_regions:
            for d in resolve_region_duchies(reg):
                add_duchy(d)
        else:
            print(f"[WARN] Geographical region not found: {reg}", file=sys.stderr)

    for t in targets:
        if t in empires:
            for k in empires[t]["kingdoms"]:
                for d in kingdoms[k]["duchies"]:
                    add_duchy(d)
        elif t in kingdoms:
            for d in kingdoms[t]["duchies"]:
                add_duchy(d)
        elif t in duchies:
            add_duchy(t)
        elif t in counties and counties[t]["duchy"]:
            add_duchy(counties[t]["duchy"])
        else:
            # Explicit Paradox title ID (e.g. d_kent): never match unrelated substrings like d_kentarlau
            tl = t.lower()
            is_title_id = bool(re.match(r"^(h|e|k|d|c|b)_[a-z0-9_\-]+$", tl))
            if is_title_id:
                matched = []
                # 1. Exact case-insensitive match across pools
                for pool_name, pool in (("empire", empires), ("kingdom", kingdoms), ("duchy", duchies), ("county", counties)):
                    exact = [tid for tid in pool if tid.lower() == tl]
                    if exact:
                        matched = [(pool_name, tid) for tid in exact]
                        break
                # 2. If user guessed d_<stem> for a county like d_kent, resolve via c_<stem> -> its de jure duchy
                if not matched and tl.startswith(("d_", "k_")):
                    stem = tl[2:]
                    c_guess = "c_" + stem
                    if c_guess in counties and counties[c_guess]["duchy"]:
                        d_hit = counties[c_guess]["duchy"]
                        print(f"[INFO] Resolved '{t}' via county {c_guess} ({T(c_guess, loc)}) -> {d_hit} ({T(d_hit, loc)})", file=sys.stderr)
                        add_duchy(d_hit)
                        continue
                if matched:
                    for pool_name, tid in matched:
                        print(f"[INFO] Resolved '{t}' -> {tid} ({T(tid, loc)})", file=sys.stderr)
                        if pool_name == "empire":
                            for k in empires[tid]["kingdoms"]:
                                for d in kingdoms[k]["duchies"]:
                                    add_duchy(d)
                        elif pool_name == "kingdom":
                            for d in kingdoms[tid]["duchies"]:
                                add_duchy(d)
                        elif pool_name == "duchy":
                            add_duchy(tid)
                        elif pool_name == "county" and counties[tid]["duchy"]:
                            add_duchy(counties[tid]["duchy"])
                else:
                    pool_all = list(duchies.keys()) + list(kingdoms.keys()) + list(empires.keys()) + list(counties.keys())
                    sugg = difflib.get_close_matches(tl, pool_all, n=3, cutoff=0.72)
                    sugg_s = f" (did you mean: {', '.join(f'{s}({T(s, loc)})' for s in sugg)}?)" if sugg else ""
                    print(f"[WARN] Title ID not found: {t}{sugg_s}", file=sys.stderr)
                continue

            # Fuzzy search by Chinese / English name across kingdoms -> duchies -> empires
            matched = []
            for pool_name, pool in (("kingdom", kingdoms), ("duchy", duchies), ("empire", empires)):
                exact = [tid for tid in pool if T(tid, loc).lower() == tl or tid.lower() == tl]
                if exact:
                    matched = [(pool_name, tid) for tid in exact]
                    break
            if not matched:
                for pool_name, pool in (("kingdom", kingdoms), ("duchy", duchies), ("empire", empires)):
                    part = [tid for tid in pool if tl in T(tid, loc).lower() or tl in tid.lower()]
                    if part:
                        matched = [(pool_name, tid) for tid in part[:5]]
                        break
            if not matched:
                print(f"[WARN] Target not matched: {t}", file=sys.stderr)
            else:
                for pool_name, tid in matched:
                    print(f"[INFO] Resolved '{t}' -> {tid} ({T(tid, loc)})", file=sys.stderr)
                    if pool_name == "empire":
                        for k in empires[tid]["kingdoms"]:
                            for d in kingdoms[k]["duchies"]:
                                add_duchy(d)
                    elif pool_name == "kingdom":
                        for d in kingdoms[tid]["duchies"]:
                            add_duchy(d)
                    elif pool_name == "duchy":
                        add_duchy(tid)
    return selected


MINE_PRECIOUS_GOODS = {"trade_good_gold", "trade_good_silver", "trade_good_gems", "trade_good_jade"}
MINE_ALL_GOODS = MINE_PRECIOUS_GOODS | {"trade_good_iron", "trade_good_copper", "trade_good_salt", "trade_good_alum"}
VOTIVE_GOODS = {
    "trade_good_gold", "trade_good_silver", "trade_good_gems", "trade_good_jade",
    "trade_good_incense", "trade_good_wine", "trade_good_silk", "trade_good_beeswax",
    "trade_good_myrrh",
}


def score_tall_county(c):
    mine_slots = sum(1 for s in c["special_slots"] if "mine" in s["slot"].lower())
    other_slots = len(c["special_slots"]) - mine_slots
    score = (
        c["barony_count"] * 6.0
        + (4.0 if c["any_barony_port_ok"] else 0.0)
        + (1.5 if c["cap_port_ok"] else 0.0)
        + (5.0 if c["entrepot"] else 0.0)
        + mine_slots * 11.0
        + other_slots * 7.0
        + len(c["regional_modifiers"]) * 3.0
        + len(c["holy_sites"]) * 4.0
        + (3.0 if c["capital_terrain"] in ("farmlands", "floodplains", "plains") else 0.0)
        + len(c["potential_goods"]) * 1.2
        + sum(1.5 for g in c["potential_goods"] if g in RARE_HIGH_VALUE_GOODS)
        - (3.0 if c["disasters"] else 0.0)
    )
    return round(score, 4)


def score_duchy_for_sort(r, sort_by, cult_info):
    mo = r["market_opt"]
    if sort_by == "empire-core":
        ep = r["empire_core_profile"]
        score = (
            ep["est_res_tax_base"] * 2.2
            + ep["hard_non_basic_count"] * 2.0
            + ep["silk_counties"] * 2.5
            + ep["lux_cons_counties"] * 2.0
            + len(r.get("special_mine_slots", [])) * 3.0
            + min(r["special_slot_count"], 4) * 2.0
            + r["entrepot_count"] * 3.5
            + min(r["regional_modifier_count"], 3) * 1.8
            + min(r["total_baronies"], 30) * 0.55
            + min(r["port_ok_with_move"], 5) * 1.1
            + (2.0 if (r["port_ok_with_move"] > 0 and ep["has_flax"]) else 0.0)
            - r["disaster_counties"] * 1.2
        )
        return (round(score, 4), ep["est_res_tax_base"], ep["luxury_2g_count"])
    if sort_by == "nomad":
        np = r["nomad_profile"]
        score = (
            np["avg_county_fertility_cap"] * 1.4
            + np["avg_county_fertility_growth"] * 80.0
            + min(np["total_fertility_cap"], 900.0) * 0.12
            + np["best_county_fertility_cap"] * 0.4
        )
        return (round(score, 4), np["avg_county_fertility_cap"], np["total_fertility_cap"])
    if sort_by == "tall-county":
        c_scores = sorted((score_tall_county(c) for c in r["counties"]), reverse=True)
        top1 = c_scores[0] if c_scores else 0.0
        top2_avg = round(sum(c_scores[:2]) / max(1, min(2, len(c_scores))), 4)
        return (top1, top2_avg, r["total_baronies"])
    if sort_by == "mines":
        special_mines = len(r.get("special_mine_slots", []))
        precious_counties = sum(1 for c in r["counties"] if set(c["potential_goods"]) & MINE_PRECIOUS_GOODS)
        mine_counties = r.get("mine_counties_count", 0)
        food_ok = int(mo["food_pair_possible"])
        return (
            special_mines,
            precious_counties,
            mine_counties,
            food_ok,
            r["total_baronies"],
            mo["best_low_margin_count"],
            mo["best_basic_count"],
        )
    if sort_by == "baron":
        bp = r["baron_profile"]
        giant_sub_cities = sum(c["max_sub_cities"] for c in r["counties"] if c["max_sub_cities"] >= 3)
        food_ok = 1 if (bp["cereal_counties"] > 0 and bp["meat_counties"] > 0) else 0
        lux_ok = 1 if bp["local_lux_cons_goods_zh"] else 0
        comfort_ok = 1 if bp["comfort_counties"] > 0 else 0
        score = (
            giant_sub_cities
            + bp["total_max_sub_cities"] * 0.4
            + bp["siphon_cities_per_domain"] * 3.0
            + food_ok * 2.5
            # Local luxuries matter in proportion to the actual full-supply bonus.
            + lux_ok * bp["chamber_baron_tax_mult_lv5"] * 2
            + comfort_ok * 1.0
            - r["disaster_counties"] * 0.5
        )
        return (round(score, 4), bp["siphon_cities_per_domain"], bp["total_max_sub_cities"])
    if sort_by == "republic":
        rp = r["republic_profile"]
        has_port = 1 if r["port_ok_with_move"] > 0 else 0
        food_ok = int(rp["food_pair_possible"])
        score = (
            has_port * 25.0
            + r["entrepot_count"] * 12.0
            + min(r["total_baronies"], 35) * 1.2
            + food_ok * 6.0
            + rp["top12_clean_import_deficit_count"] * 1.0
            + len(rp["cheap_builders_present_zh"]) * 1.0
            + (2.0 if r["coastal_capitals"] > 0 else 0.0)
            - len(rp["raw_high_cannibalize_zh"]) * 1.2
            - r["disaster_counties"] * 1.5
        )
        return (round(score, 4), r["entrepot_count"], r["total_baronies"])
    if sort_by == "religious":
        has_gold = 1 if any("trade_good_gold" in c["potential_goods"] for c in r["counties"]) else 0
        votive_cnt = len({g for c in r["counties"] for g in c["potential_goods"] if g in VOTIVE_GOODS})
        food_ok = int(mo["food_pair_possible"])
        # Slight penalty if local culture has tradition_civic_religion (-25% religious tax & locks religious community district)
        civic_pen = 0.0
        local_cults = {c["culture"] for c in r["counties"] if c.get("culture")}
        if local_cults and all(
            any("公民宗教" in k or "世俗宗教" in k or "civic_religion" in k for k in cult_info.get(cid, {}).get("tall_traditions", {}))
            for cid in local_cults
        ):
            civic_pen = 2.5
        rel_bonus = 3.0 if r.get("matched_religion_counties", 0) > 0 else 0.0
        score = (
            r["holy_site_count"] * 10.0
            + r["total_baronies"] * 0.9
            + r["temple_barony_count"] * 1.5
            + has_gold * 4.0
            + votive_cnt * 1.5
            + food_ok * 4.0
            + mo["best_low_margin_count"] * 1.5
            + min(r["special_slot_count"], 4) * 1.5
            + rel_bonus
            - r["disaster_counties"] * 1.0
            - civic_pen
        )
        return (round(score, 4), r["holy_site_count"], r["total_baronies"])
    # Default: "feudal"
    food_pts = 10.0 if mo["food_pair_primary"] else (7.0 if mo["food_pair_possible"] else 0.0)
    low_eff = mo["best_low_margin_count"] + 0.5 * len(mo["village_covered_low_margin"])
    size_pts = min(r["total_baronies"], 30) * 0.65 + min(r["core_avg_baronies"], 6.0) * 2.5
    port_pts = min(r["port_ok_with_move"], 5) * 1.5 + min(r["port_ok_capitals"], 5) * 0.8
    bonus_pts = (
        r["entrepot_count"] * 4.0
        + min(r["special_slot_count"], 4) * 2.5
        + min(r["regional_modifier_count"], 3) * 2.0
    )
    score = (
        food_pts
        + low_eff * 3.5
        + mo["best_basic_count"] * 1.6
        + mo["best_all_count"] * 0.45
        + size_pts
        + port_pts
        + bonus_pts
        - r["disaster_counties"] * 1.5
    )
    return (round(score, 4), mo["best_low_margin_count"], mo["best_basic_count"], r["total_baronies"])


def load_chamber_rules(game_dir: Path):
    """Read the two independent supply bonuses once per baron analysis."""
    common = game_dir / "common"
    buildings = common / "buildings/regular_district_buildings/00_manor_houses_district_buildings.txt"
    values = common / "script_values/00_resource_building_values.txt"

    def field(block, key, default=None):
        return next((v for k, op, v in block if k == key and op == "="), default)

    try:
        amounts = parse_file(values)
        chamber = field(parse_file(buildings), "manor_chamber_blocks_5", [])
        needs = {field(v, "trade_good_category"): v for k, _, v in chamber if k == "trade_good_need"}
        luxury = needs["trade_category_luxury_consumption"]
        wood = needs["trade_category_carpentry_supplies"]

        def fills(need):
            return int(field(need, "can_be_filled_multiple_times", "1"))

        def quantity(need):
            amount = field(need, "amount")
            return float(field(amounts, amount, amount)) * fills(need)

        county = field(field(luxury, "modifiers", []), "county_modifier", [])
        bonus = float(field(county, "baron_tax_contribution_mult")) * fills(luxury)
        return quantity(luxury), quantity(wood), round(bonus, 6)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("无法解析家主厅 V 的供货或男爵税倍率，请核对当前版本的庄园建筑脚本") from exc


def run_analysis(game_dir: Path, selected_duchies, start_date, port_mode="all", include_neighbors=False, mode="feudal", sort_by=None, empire_core=False, world=None, use_cache=True, religion_match_fn=None, food_rules=None, start_only=False, write_cache=True):
    analyze_barons = mode == "baron" or sort_by == "baron"
    if analyze_barons:
        luxury_per_chamber, wood_per_chamber, chamber_bonus = load_chamber_rules(game_dir)
    if world is None:
        world = load_static_world(game_dir, use_cache=use_cache, write_cache=write_cache)
    loc = world["loc"]
    empires = world["empires"]
    kingdoms = world["kingdoms"]
    duchies = world["duchies"]
    counties = world["counties"]
    baronies = world["baronies"]
    prov_to_barony = world["prov_to_barony"]
    prov_terrain = world["prov_terrain"]
    default_land = world["default_land"]
    terrains = world["terrains"]
    winter_bias = world["winter_bias"]
    pid_to_name = world["pid_to_name"]
    sea_zones = world["sea_zones"]
    river_provinces = world["river_provinces"]
    climate = world["climate"]
    entrepot_counties = world["entrepot_counties"]
    entrepot_provinces = world["entrepot_provinces"]
    county_disasters = world["county_disasters"]
    prov_roads = world["prov_roads"]
    adj = world["full_adj"]
    county_goods = world["county_goods"]
    need_cats = world["need_cats"]
    good_to_cat = world["good_to_cat"]
    good_price = world["good_price"]
    res_districts = world["res_districts"]
    village_outputs = {} if start_only else load_village_outputs(game_dir)
    county_mods = world["county_mods"]
    mod_defs = world["mod_defs"]
    barony_gs_special = world["barony_gs_special"]
    county_hs = world["county_hs"]
    dist_to_pb = world["dist_to_pb"]
    bldg_mods = world["bldg_mods"]
    cult_info = world["cult_info"]
    culture_hist = world.get("culture_hist", {})
    duchy_adj = world.get("duchy_adj", {})

    def collect_pids(d_list):
        pids = set()
        for d in d_list:
            for c in duchies[d]["counties"]:
                for b in counties[c]["baronies"]:
                    if baronies[b]["province"] is not None:
                        pids.add(baronies[b]["province"])
        return pids

    if include_neighbors:
        target_pids = collect_pids(selected_duchies)
        extra_duchies = []
        for pid in list(target_pids):
            for npid in adj.get(pid, set()):
                nb = prov_to_barony.get(npid)
                if nb:
                    nd = baronies[nb]["duchy"]
                    if nd and nd not in selected_duchies and nd not in extra_duchies and duchies[nd]["counties"]:
                        extra_duchies.append(nd)
        if extra_duchies:
            selected_duchies = list(selected_duchies) + extra_duchies

    date_snap = load_date_snapshot(game_dir, world, start_date, use_cache=use_cache, write_cache=write_cache)
    prov_hist = date_snap["prov_hist"]
    title_hist = date_snap["title_hist"]
    # Group recorded county holders by ID, not by de jure boundaries or liege.
    higher_titles = collections.defaultdict(list)
    if start_only:
        for title, state in title_hist.items():
            holder = state.get("holder")
            if title.startswith(("k_", "d_")) and holder and holder != "0":
                higher_titles[holder].append(title)

    results = []
    seen_cultures = set()
    for d_id in selected_duchies:
        d_info = duchies[d_id]
        c_list = d_info["counties"]
        duchy_counties_data = []
        neighbor_duchies = set()

        for c_id in c_list:
            c_info = counties[c_id]
            cap_b = c_info["capital_barony"]
            cap_pid = baronies[cap_b]["province"] if cap_b else None
            cap_adj = adj.get(cap_pid, set()) if cap_pid else set()
            cap_coastal = bool(cap_adj & sea_zones)
            cap_river_pids = sorted(cap_adj & river_provinces)
            cap_river = bool(cap_river_pids)
            cap_port_ok = cap_coastal if port_mode == "sea-only" else (cap_coastal or cap_river)

            b_details = []
            special_slots = []
            holding_counts = collections.Counter()
            terrain_counts = collections.Counter()
            county_neighbor_counties = set()
            county_roads = set()

            for b_id in c_info["baronies"]:
                pid = baronies[b_id]["province"]
                ph = prov_hist.get(pid, {})
                ter = prov_terrain.get(pid, default_land)
                terrain_counts[ter] += 1
                holding_counts[ph.get("holding", "none")] += 1

                slot_candidates = []
                if ph.get("special_district_slot"):
                    slot_candidates.append(ph["special_district_slot"])
                if ph.get("special_building_slot"):
                    slot_candidates.append(ph["special_building_slot"])
                slot_candidates.extend(barony_gs_special.get(b_id, []))
                slot_candidates.extend(barony_gs_special.get(pid, []))
                for s_slot in slot_candidates:
                    pb = dist_to_pb.get(s_slot, s_slot)
                    if not any(x["slot"] == s_slot and x["barony"] == b_id for x in special_slots):
                        special_slots.append({
                            "barony": b_id,
                            "barony_zh": T(b_id, loc),
                            "slot": s_slot,
                            "slot_zh": T(s_slot, loc, T(pb, loc)),
                            "mods": bldg_mods.get(pb, {}),
                        })
                for dd in ph.get("districts", []):
                    dt = dd["type"]
                    if dt in dist_to_pb:
                        pb = dist_to_pb[dt]
                        existing = next((s for s in special_slots if s["slot"] == dt and s["barony"] == b_id), None)
                        if existing is not None:
                            existing["built_level"] = dd["level"]
                        else:
                            special_slots.append({
                                "barony": b_id,
                                "barony_zh": T(b_id, loc),
                                "slot": dt,
                                "slot_zh": T(dt, loc, T(pb, loc)),
                                "built_level": dd["level"],
                                "mods": bldg_mods.get(pb, {}),
                            })

                b_adj = adj.get(pid, set())
                b_coastal = bool(b_adj & sea_zones)
                b_river = bool(b_adj & river_provinces)
                b_port_ok = b_coastal if port_mode == "sea-only" else (b_coastal or b_river)

                for npid in b_adj:
                    nb = prov_to_barony.get(npid)
                    if nb:
                        nc = baronies[nb]["county"]
                        nd = baronies[nb]["duchy"]
                        if nc and nc != c_id:
                            county_neighbor_counties.add(nc)
                        if nd and nd != d_id:
                            neighbor_duchies.add(nd)

                for rname, rtier, is_sea in prov_roads.get(pid, []):
                    if not is_sea:
                        county_roads.add((rname, rtier))

                b_details.append({
                    "id": b_id,
                    "zh": T(b_id, loc),
                    "pid": pid,
                    "is_capital": b_id == cap_b,
                    "terrain": ter,
                    "terrain_zh": T(ter, loc),
                    "holding": ph.get("holding", "none"),
                    "province_size": ph.get("province_size", 1),
                    "districts": ph.get("districts", []),
                    "trade_post": ph.get("trade_post", False),
                    "entrepot_prov": pid in entrepot_provinces,
                    "is_coastal": b_coastal,
                    "is_river": b_river,
                    "port_ok": b_port_ok,
                })

            cap_ter = prov_terrain.get(cap_pid, default_land)
            cap_ter_info = terrains.get(cap_ter, {})
            cap_ph = prov_hist.get(cap_pid, {})
            if cap_ph.get("culture"):
                seen_cultures.add(cap_ph["culture"])
            c_th = title_hist.get(c_id, {})
            c_goods = county_goods.get(c_id, [])
            c_opts = [] if start_only else get_county_district_options(c_goods, res_districts, good_to_cat, cap_ter_info)

            # Annotate potential goods with capital terrain production modifier (e.g., 亚麻(+50%))
            g_mults = cap_ter_info.get("good_prod_mult", {})
            c_mults = cap_ter_info.get("cat_prod_mult", {})
            goods_annotated = []
            for g in c_goods:
                gm = g_mults.get(g, 0.0) + c_mults.get(good_to_cat.get(g, ""), 0.0)
                if gm != 0.0:
                    goods_annotated.append(f"{T(g, loc)}({gm:+.0%})")
                else:
                    goods_annotated.append(T(g, loc))

            mods_list = [{"id": mk, "zh": T(mk, loc), "effects": mod_defs.get(mk, {})} for mk in county_mods.get(c_id, [])]
            hs_raw = county_hs.get(c_id, [])
            if religion_match_fn is not None:
                hs_filtered = [hs for hs in hs_raw if any(religion_match_fn(f) for f in hs["faiths"])]
            else:
                hs_filtered = hs_raw
            hs_list = [
                {
                    "id": hs["id"],
                    "zh": T("holy_site_" + hs["id"] + "_name", loc, T(hs["id"], loc)),
                    "faiths": [T(f, loc) for f in hs["faiths"][:6]],
                    "mods": hs["mods"],
                }
                for hs in hs_filtered
            ]
            c_rite_key = cap_ph.get("rite") or cap_ph.get("religion")
            c_rel_matched = bool(
                religion_match_fn(cap_ph.get("rite")) or religion_match_fn(cap_ph.get("religion"))
            ) if religion_match_fn is not None else False

            # Sub-barony city urbanization potential (for --mode baron; respects CK3's 1-temple-before-2nd-city rule)
            settled_subs = [b for b in b_details if not b["is_capital"] and b["holding"] in SETTLED_HOLDINGS]
            sub_cities = sum(1 for b in settled_subs if b["holding"] == "city_holding")
            sub_empty = sum(1 for b in b_details if not b["is_capital"] and b["holding"] == "none")
            sub_locked = sum(1 for b in b_details if not b["is_capital"] and b["holding"] not in ("city_holding", "none"))
            has_temple_any = any(b["holding"] in ("church_holding", "temple_citadel_holding") for b in b_details)
            if has_temple_any:
                max_sub_cities = sub_cities + sub_empty
            elif sub_cities == 0 and sub_empty == 1:
                max_sub_cities = 1
            else:
                max_sub_cities = sub_cities + max(0, sub_empty - 1)

            # Per-barony nomad fertility summation (00_terrains.txt + 00_county_fertility.txt)
            c_fert_cap = round(sum(terrains.get(b["terrain"], {}).get("county_fertility", 0.0) for b in b_details), 1)
            c_fert_growth = round(sum(terrains.get(b["terrain"], {}).get("county_fertility_growth_add", 0.0) for b in b_details), 2)
            t0_fert_b = sum(1 for b in b_details if b["terrain"] in ("farmlands", "steppe", "oasis"))
            t1_fert_b = sum(1 for b in b_details if b["terrain"] in ("plains", "floodplains"))
            is_nomad_cap = (cap_ph.get("holding") in ("nomad_holding", "herder_holding"))

            duchy_counties_data.append({
                "id": c_id,
                "zh": T(c_id, loc),
                "is_duchy_capital": (d_info["capital"] == c_id),
                "barony_count": len(c_info["baronies"]),
                "baronies": b_details,
                "settled_secondary_count": len(settled_subs),
                "recorded_village_count": sum(
                    any(d["type"] == "villages_district" for d in b["districts"]) for b in settled_subs
                ),
                "holdings": dict(holding_counts),
                "fertility_cap": c_fert_cap,
                "fertility_growth": c_fert_growth,
                "t0_fert_baronies": t0_fert_b,
                "t1_fert_baronies": t1_fert_b,
                "is_nomad_start": is_nomad_cap,
                "sub_cities": sub_cities,
                "sub_empty": sub_empty,
                "sub_locked": sub_locked,
                "max_sub_cities": max_sub_cities,
                "capital_barony": cap_b,
                "capital_barony_zh": T(cap_b, loc) if cap_b else "",
                "capital_pid": cap_pid,
                "capital_terrain": cap_ter,
                "capital_terrain_zh": T(cap_ter, loc),
                "all_terrains": {T(k, loc): v for k, v in terrain_counts.items()},
                "cap_coastal": cap_coastal,
                "cap_river": cap_river,
                "cap_river_names": sorted({pid_to_name.get(rp, str(rp)) for rp in cap_river_pids}),
                "cap_port_ok": cap_port_ok,
                "any_barony_port_ok": any(b["port_ok"] for b in b_details),
                "alt_port_baronies_zh": [b["zh"] for b in b_details if b["port_ok"] and not b["is_capital"]],
                "entrepot": (c_id in entrepot_counties) or any(b["entrepot_prov"] for b in b_details),
                "trade_post": any(b["trade_post"] for b in b_details),
                "special_slots": special_slots,
                "regional_modifiers": mods_list,
                "holy_sites": hs_list,
                "disasters": county_disasters.get(c_id, []),
                "climate": climate.get(cap_pid, "no_winter"),
                "winter_bias": winter_bias.get(cap_pid, 0.0),
                "prosperity": c_th.get("prosperity", 0),
                "holder_id": c_th.get("holder") if c_th.get("holder") != "0" else None,
                "province_size": cap_ph.get("province_size", 1),
                "culture": cap_ph.get("culture"),
                "culture_zh": T(cap_ph.get("culture") or "", loc),
                "rite": c_rite_key,
                "rite_zh": T(c_rite_key or "", loc),
                "matches_religion_filter": c_rel_matched,
                "potential_goods": c_goods,
                "potential_goods_zh": goods_annotated,
                "district_options": c_opts,
                "road_count": len(county_roads),
                "neighbor_county_count": len(county_neighbor_counties),
            })

        matched_rel_counties = sum(1 for c in duchy_counties_data if c["matches_religion_filter"])
        matched_hs_count = sum(len(c["holy_sites"]) for c in duchy_counties_data)
        if religion_match_fn is not None and matched_rel_counties == 0 and matched_hs_count == 0:
            continue

        if start_only:
            for county in duchy_counties_data:
                del county["district_options"]
                county["holder_titles"] = sorted(higher_titles.get(county["holder_id"], ()))
            results.append({"duchy_id": d_id, "duchy_zh": T(d_id, loc), "counties": duchy_counties_data})
            continue

        use_empire_core = bool(empire_core or sort_by == "empire-core")
        market_opt = optimize_duchy_market(duchy_counties_data, good_to_cat, good_price, start_year=start_date[0],
                                           empire_core=use_empire_core, village_outputs=village_outputs,
                                           food_rules=food_rules)

        neighbor_supply = {}
        for miss_cat in market_opt["missing_basic_cats"]:
            cat_goods = set(need_cats.get(miss_cat, []))
            suppliers = []
            for nd in sorted(neighbor_duchies):
                nd_goods = set()
                for nc in duchies[nd]["counties"]:
                    nd_goods |= set(county_goods.get(nc, []))
                hits = nd_goods & cat_goods
                if miss_cat == "trade_category_alcohol" and "trade_good_grain" in nd_goods:
                    hits.add("trade_good_beer")
                if miss_cat == "trade_category_meat" and "trade_good_cattle" in nd_goods:
                    hits.add("trade_good_meat")
                if hits:
                    suppliers.append(f"{T(nd, loc)}({','.join(T(h, loc) for h in sorted(hits))})")
            neighbor_supply[T(miss_cat, loc)] = suppliers

        # Translate market_opt
        market_opt["missing_low_margin_cats_zh"] = [T(c, loc) for c in market_opt["missing_low_margin_cats"]]
        market_opt["village_covered_low_margin_zh"] = [T(c, loc) for c in market_opt["village_covered_low_margin"]]
        market_opt["missing_high_value_cats_zh"] = [T(c, loc) for c in market_opt["missing_high_value_cats"]]
        market_opt["best_basic_cats_zh"] = [T(c, loc) for c in market_opt["best_basic_cats"]]
        market_opt["missing_basic_cats_zh"] = [T(c, loc) for c in market_opt["missing_basic_cats"]]
        market_opt["potential_missing_basic_zh"] = [T(c, loc) for c in market_opt["potential_missing_basic"]]
        market_opt["best_all_cats_zh"] = [T(c, loc) for c in market_opt["best_all_cats"]]
        for a in market_opt["assignment"]:
            a["county_zh"] = T(a["county"], loc)
            a["district_zh"] = T(a["district"], loc) if a["district"] else "-"
            a["primary_zh"] = [T(g, loc) for g in a["primary"]]
            a["processed_zh"] = [T(g, loc) for g in a["processed"]]
        for cf in market_opt["conflicts"]:
            cf["county_zh"] = T(cf["county"], loc)
            cf["chosen_district_zh"] = T(cf["chosen_district"], loc)
            cf["chosen_primary_zh"] = [T(g, loc) for g in cf["chosen_primary"]]
            cf["dropped_unique_goods_zh"] = [
                f"{T(g, loc)}(已建副地产均改村庄后估算Lv{cf['village_freeride_lv5'][g][2]}+{cf['village_freeride_lv5'][g][0]}/满级+{cf['village_freeride_lv5'][g][1]})"
                if g in cf.get("village_freeride_lv5", {}) else T(g, loc)
                for g in cf["dropped_unique_goods"]
            ]
        for c in duchy_counties_data:
            del c["district_options"]

        # Republic-vassal-adjusted core metrics (reserve 1 worst non-capital county for a republic vassal)
        total_baronies = sum(c["barony_count"] for c in duchy_counties_data)
        avg_baronies = round(total_baronies / max(1, len(c_list)), 2)
        rep_candidate = None
        core_avg_baronies = avg_baronies
        if len(duchy_counties_data) >= 3:
            rep_candidate = min(
                duchy_counties_data,
                key=lambda c: (
                    1 if c["is_duchy_capital"] else 0,
                    1 if c["special_slots"] or c["entrepot"] else 0,
                    c["barony_count"],
                    1 if c["cap_port_ok"] else 0,
                ),
            )
            core_avg_baronies = round((total_baronies - rep_candidate["barony_count"]) / (len(duchy_counties_data) - 1), 2)

        special_mine_slots = [
            f"{s['slot_zh']}@{s['barony_zh']}"
            for c in duchy_counties_data
            for s in c["special_slots"]
            if "mine" in s["slot"].lower()
        ]
        mine_counties_count = sum(1 for c in duchy_counties_data if set(c["potential_goods"]) & MINE_ALL_GOODS)

        has_local_flax = any("trade_good_flax" in c["potential_goods"] for c in duchy_counties_data)
        port_with_move_cnt = sum(1 for c in duchy_counties_data if c["any_barony_port_ok"])
        nearest_flax = (
            find_nearest_flax_duchies(d_id, duchy_adj, duchies, county_goods, loc)
            if (port_with_move_cnt > 0 and not has_local_flax)
            else []
        )

        duchy_entry = {
            "duchy_id": d_id,
            "duchy_zh": T(d_id, loc),
            "kingdom_id": d_info["kingdom"],
            "kingdom_zh": T(d_info["kingdom"] or "", loc),
            "capital_county": d_info["capital"],
            "capital_county_zh": T(d_info["capital"] or "", loc),
            "county_count": len(c_list),
            "total_baronies": total_baronies,
            "avg_baronies": avg_baronies,
            "core_avg_baronies": core_avg_baronies,
            "suggested_republic_county": f"{rep_candidate['zh']}({rep_candidate['barony_count']}男)" if rep_candidate else "-",
            "coastal_capitals": sum(1 for c in duchy_counties_data if c["cap_coastal"]),
            "river_capitals": sum(1 for c in duchy_counties_data if c["cap_river"]),
            "port_ok_capitals": sum(1 for c in duchy_counties_data if c["cap_port_ok"]),
            "port_ok_with_move": port_with_move_cnt,
            "has_local_flax": has_local_flax,
            "nearest_flax_duchies": nearest_flax,
            "entrepot_count": sum(1 for c in duchy_counties_data if c["entrepot"]),
            "special_slot_count": sum(len(c["special_slots"]) for c in duchy_counties_data),
            "special_mine_slots": special_mine_slots,
            "mine_counties_count": mine_counties_count,
            "regional_modifier_count": sum(len(c["regional_modifiers"]) for c in duchy_counties_data),
            "holy_site_count": matched_hs_count,
            "matched_religion_counties": matched_rel_counties,
            "temple_barony_count": sum(c["holdings"].get("church_holding", 0) for c in duchy_counties_data),
            "disaster_counties": sum(1 for c in duchy_counties_data if c["disasters"]),
            "market_opt": market_opt,
            "neighbor_supply_for_missing_basic": neighbor_supply,
            "neighbor_duchies_zh": sorted(T(nd, loc) for nd in neighbor_duchies),
            "counties": duchy_counties_data,
        }

        if mode == "republic" or sort_by == "republic":
            top_tier_goods = sorted([g for g, pr in good_price.items() if pr >= 0.090], key=lambda g: (-good_price[g], g))
            local_raw_goods = set()
            for c in duchy_counties_data:
                local_raw_goods.update(c["potential_goods"])
            local_proc_goods = set()
            for a in market_opt["assignment"]:
                local_proc_goods.update(a["processed"])

            clean_top_deficits = [g for g in top_tier_goods if g not in local_raw_goods and g not in local_proc_goods]
            raw_cannibalize = sorted([g for g in local_raw_goods if good_price.get(g, 0.0) >= 0.075], key=lambda g: (-good_price[g], g))
            proc_cannibalize = sorted([g for g in (local_proc_goods - local_raw_goods) if good_price.get(g, 0.0) >= 0.075], key=lambda g: (-good_price[g], g))
            cheap_present = [g for g in ("trade_good_wood", "trade_good_stone") if g in local_raw_goods]
            cheap_missing = [g for g in ("trade_good_wood", "trade_good_stone") if g not in local_raw_goods]
            city_count = sum(c["holdings"].get("city_holding", 0) for c in duchy_counties_data)

            if total_baronies >= 18:
                container_tier = "超大市场(18+男)"
            elif total_baronies >= 12:
                container_tier = "大消费市场(12~17男)"
            elif total_baronies >= 7:
                container_tier = "中型市场(7~11男)"
            else:
                container_tier = "小型市场(<=6男)"

            duchy_entry["republic_profile"] = {
                "container_tier": container_tier,
                "starting_cities": city_count,
                "food_pair_possible": market_opt["food_pair_possible"],
                "food_self_sufficient": None,  # Unknown without actual supply and demand.
                "cheap_builders_present_zh": [T(g, loc) for g in cheap_present],
                "cheap_builders_missing_zh": [T(g, loc) for g in cheap_missing],
                "top12_clean_import_deficit_count": len(clean_top_deficits),
                "top12_total_count": len(top_tier_goods),
                "top12_clean_import_deficits_zh": [f"{T(g, loc)}({good_price[g]:.3f})" for g in clean_top_deficits],
                "raw_high_cannibalize_zh": [f"{T(g, loc)}({good_price[g]:.3f})" for g in raw_cannibalize],
                "proc_high_cannibalize_zh": [f"{T(g, loc)}({good_price[g]:.3f})" for g in proc_cannibalize],
            }

        if analyze_barons:
            # Capacity estimates assume one fully supplied Chamber V per county.
            total_sub_cities_cap = sum(c["max_sub_cities"] for c in duchy_counties_data)
            total_sub_cities_now = sum(c["sub_cities"] for c in duchy_counties_data)
            total_sub_empty = sum(c["sub_empty"] for c in duchy_counties_data)
            giant_counties = [c for c in duchy_counties_data if c["max_sub_cities"] >= 3]
            siphon_ratio = round(total_sub_cities_cap / max(1, len(c_list)), 2)

            # Food 50/50 explosion estimate: small Lv2 capitals (6 each) + sub-cities at Lv7 (36 each) or Lv9 (54 each)
            # Plus non-city locked sub-baronies at Lv2 (6 each)
            other_baronies = max(0, total_baronies - total_sub_cities_cap)
            food_each_lv7 = total_sub_cities_cap * 36 + other_baronies * 6
            food_each_lv9 = total_sub_cities_cap * 54 + other_baronies * 6
            cereal_counties = sum(1 for c in duchy_counties_data if any(g in ("trade_good_grain", "trade_good_rice", "trade_good_millet") for g in c["potential_goods"]))
            meat_counties = sum(1 for c in duchy_counties_data if any(g in ("trade_good_fish", "trade_good_cattle") for g in c["potential_goods"]))
            comfort_counties = sum(1 for c in duchy_counties_data if any(good_to_cat.get(g) == "trade_category_comforts" for g in c["potential_goods"]))
            lux_cons_local = sorted({T(g, loc) for c in duchy_counties_data for g in c["potential_goods"] if good_to_cat.get(g) == "trade_category_luxury_consumption"})
            chamber_lux_need = len(c_list) * luxury_per_chamber

            if cereal_counties == 0 or meat_counties == 0:
                food_pressure = "本地原料不全，查进口与配给"
            elif food_each_lv9 > 700:
                food_pressure = "极高，核对外援运量"
            elif food_each_lv9 > 400:
                food_pressure = "中高，核对专产区和配给"
            else:
                food_pressure = "仍需核对本地净产量"

            duchy_entry["baron_profile"] = {
                "total_max_sub_cities": total_sub_cities_cap,
                "starting_sub_cities": total_sub_cities_now,
                "starting_sub_empty": total_sub_empty,
                "siphon_cities_per_domain": siphon_ratio,
                "giant_counties_3plus_cities": [f"{c['zh']}({c['barony_count']}男→最多{c['max_sub_cities']}副城)" for c in giant_counties],
                "food_each_lv7": food_each_lv7,
                "food_each_lv9": food_each_lv9,
                "cereal_counties": cereal_counties,
                "meat_counties": meat_counties,
                "comfort_counties": comfort_counties,
                "food_pressure": food_pressure,
                "chamber_lux_need_lv5": chamber_lux_need,
                "chamber_carpentry_need_lv5": len(c_list) * wood_per_chamber,
                "chamber_baron_tax_mult_lv5": chamber_bonus,
                "local_lux_cons_goods_zh": lux_cons_local,
            }

        if mode == "nomad" or sort_by == "nomad":
            total_fc = round(sum(c["fertility_cap"] for c in duchy_counties_data), 1)
            total_fg = round(sum(c["fertility_growth"] for c in duchy_counties_data), 2)
            avg_fc = round(total_fc / max(1, len(c_list)), 1)
            avg_fg = round(total_fg / max(1, len(c_list)), 2)
            best_fc_c = max(duchy_counties_data, key=lambda c: (c["fertility_cap"], c["fertility_growth"]))
            t0_b = sum(c["t0_fert_baronies"] for c in duchy_counties_data)
            t1_b = sum(c["t1_fert_baronies"] for c in duchy_counties_data)
            nomad_start_cnt = sum(1 for c in duchy_counties_data if c["is_nomad_start"])
            duchy_entry["nomad_profile"] = {
                "total_fertility_cap": total_fc,
                "avg_county_fertility_cap": avg_fc,
                "best_county_fertility_cap": best_fc_c["fertility_cap"],
                "best_county_zh": f"{best_fc_c['zh']}({int(best_fc_c['fertility_cap'])}/{best_fc_c['fertility_growth']:+.2f})",
                "total_fertility_growth": total_fg,
                "avg_county_fertility_growth": avg_fg,
                "t0_baronies": t0_b,
                "t1_baronies": t1_b,
                "high_fert_ratio": round((t0_b + t1_b) / max(1, total_baronies), 2),
                "nomad_start_counties": nomad_start_cnt,
            }

        if sort_by == "tall-county" and duchy_counties_data:
            best_tc = max(duchy_counties_data, key=score_tall_county)
            spec_s = f",特{len(best_tc['special_slots'])}" if best_tc["special_slots"] else ""
            ent_s = ",货栈" if best_tc["entrepot"] else ""
            port_s = "有港" if best_tc["any_barony_port_ok"] else "无港"
            duchy_entry["best_tall_county"] = f"{best_tc['zh']}({best_tc['barony_count']}男,{best_tc['capital_terrain_zh']},{port_s}{spec_s}{ent_s})"

        if use_empire_core:
            duchy_has_ports = duchy_entry["port_ok_with_move"] > 0
            has_flax = any("trade_good_flax" in c["potential_goods"] for c in duchy_counties_data)
            lux_2g = [a for a in market_opt["assignment"] if a["district"] in LUXURY_2G_DISTRICTS]
            silk_cnt = sum(1 for a in market_opt["assignment"] if a["district"] == "silk_district")
            lux_cons_cnt = sum(1 for a in market_opt["assignment"] if a["district"] in ("spices_district", "sugar_district"))
            pm_cnt = sum(1 for a in market_opt["assignment"] if a["district"] == "mine_district" and (set(a["primary"]) & MINE_PRECIOUS_GOODS))
            hard_cats = sorted(set(market_opt["best_all_cats"]) & EMPIRE_CORE_HARD_NON_BASIC_CATS)
            est_tax = 0.0
            for idx_c, a in enumerate(market_opt["assignment"]):
                if not a["district"]:
                    continue
                has_sm = any("mine" in s["slot"].lower() for s in duchy_counties_data[idx_c]["special_slots"])
                est_tax += empire_core_opt_yield(
                    {"district": a["district"], "primary_goods": a["primary"], "terrain_bonus": 0.0},
                    has_sm,
                    duchy_has_ports,
                )
            duchy_entry["empire_core_profile"] = {
                "luxury_2g_count": len(lux_2g),
                "silk_counties": silk_cnt,
                "lux_cons_counties": lux_cons_cnt,
                "precious_mine_counties": pm_cnt,
                "hard_non_basic_count": len(hard_cats),
                "hard_non_basic_cats_zh": [T(c, loc) for c in hard_cats],
                "has_flax": has_flax,
                "est_res_tax_base": round(est_tax, 2),
            }

        results.append(duchy_entry)

    if sort_by:
        results.sort(key=lambda r: score_duchy_for_sort(r, sort_by, cult_info), reverse=True)

    cultures_summary = {}
    for c in sorted(seen_cultures):
        if c in cult_info:
            ci = dict(cult_info[c])
            era_zh, inv_cnt = get_culture_era_at_date(c, ci.get("heritage"), culture_hist, start_date)
            ci["start_era_zh"] = era_zh
            ci["start_innov_count"] = inv_cnt
            cultures_summary[c] = ci
    return results, cultures_summary


def resource_values(game_dir):
    path = game_dir / "common/script_values/00_resource_building_values.txt"
    entries = {k: v for k, _, v in parse_file(path) if isinstance(v, str)}

    def resolve(value):
        seen = set()
        while value in entries:
            if value in seen:
                raise ValueError(f"资源数值循环引用 {value}")
            seen.add(value)
            value = entries[value]
        return int(value)
    return resolve


def load_village_outputs(game_dir):
    """Only unconditional local potential lines in the five general village buildings."""
    value = resource_values(game_dir)
    path = game_dir / "common/buildings/regular_district_buildings/00_villages_district_buildings.txt"
    lines = {"meadowlands_pastures", "farming_fields", "communal_plantations", "communal_woodland", "pit_mining"}
    outputs = collections.defaultdict(dict)
    for key, _, block in parse_file(path):
        if not key or key.rpartition("_")[0] not in lines:
            continue
        tier = int(key.rpartition("_")[2])
        for field, _, effect in block:
            if field != "county_potential_trade_good_modifier":
                continue
            attrs = {k: v for k, _, v in effect}
            good = attrs["trade_good"]
            amount = attrs.get(good + "_production_add")
            if amount is not None:
                outputs[good][tier] = value(amount)
    return dict(outputs)


def load_food_rules(game_dir, tier):
    """Standard diet, base production only. No holdings are built by this projection."""
    common = game_dir / "common"
    value = resource_values(game_dir)
    district = {k: v for k, _, v in parse_file(common / "script_values/district_values.txt")}
    amount = value("food_resource_need")
    portion = int(district["holding_food_need_per_size_level_bonus"])
    demand = {i: int(district[f"province_size_level_{i}_food_requirement"]) * amount / (2 * portion)
              for i in range(11)}
    levels = {i: {} for i in range(1, 11)}
    for name in ("grain", "millet", "rice", "cattle", "fish"):
        path = common / f"buildings/resource_district_buildings/{name}_district_buildings.txt"
        buildings = {k: v for k, _, v in parse_file(path)}
        good = "meat" if name == "cattle" else name
        key = f"trade_good_{good}_production_add"
        for level, output in levels.items():
            block = buildings[f"{name}_resource_building_{level}"]
            qty, = [value(v) for field, _, effect in block
                    if field in ("province_modifier", "province_potential_trade_good_modifier", "province_rite_modifier",
                                 "county_potential_trade_good_modifier")
                    for k, _, v in effect if k == key]
            output[name + "_district"] = (qty, 0) if name in ("grain", "millet", "rice") else (0, qty)
    return {"tier": tier, "demand": demand, "output": levels[tier], "levels": levels}


def settled_food_demand(counties, rules):
    return sum(rules["demand"][b["province_size"]] for c in counties for b in c["baronies"]
               if b["holding"] in SETTLED_HOLDINGS)


def food_comparison(result, rules):
    selected = {item["county"]: item["district"] for item in result["market_opt"]["assignment"]}
    demand = settled_food_demand(result["counties"], rules)
    grain = meat = history_grain = history_meat = 0
    for county in result["counties"]:
        for b in county["baronies"]:
            if not b["is_capital"] or b["holding"] not in SETTLED_HOLDINGS:
                continue
            g, m = rules["output"].get(selected[county["id"]], (0, 0))
            grain += g
            meat += m
            for d in b.get("districts", []):
                hg, hm = rules["levels"].get(d["level"], {}).get(d["type"], (0, 0))
                history_grain += hg
                history_meat += hm
    return {"tier": rules["tier"], "gross_each": demand, "grain": grain, "meat_fish": meat,
            "history_grain": history_grain, "history_meat_fish": history_meat,
            "grain_gap": max(0, demand - grain), "meat_fish_gap": max(0, demand - meat)}


def load_control_rules(game_dir, tier):
    """Read a like-for-like construction scenario, independent of the market cache."""
    common = game_dir / "common"

    def fields(items):
        return {k: v for k, _, v in items}

    values = {}
    for filename in ("district_values", "regular_building_values"):
        values.update(fields(parse_file(common / "script_values" / (filename + ".txt"))))

    def number(v):
        return int(values.get(v, v))

    def province_control(items):
        return number(fields(fields(items).get("province_modifier", [])).get("control_baseline_add", "0"))

    buildings = {}
    for path in ("regular_primary_buildings", "holding_buildings/00_castle_buildings",
                 "regular_district_buildings/00_border_forts_district_buildings",
                 "regular_district_buildings/00_walls_district_buildings",
                 "regular_district_buildings/00_manor_houses_district_buildings"):
        buildings.update(fields(parse_file(common / "buildings" / (path + ".txt"))))

    sub = 5 if tier == 4 else tier

    def package(*lines):
        fixed = supplied = gold = 0
        for prefix, level in lines:
            for i in range(1, level + 1):
                block = buildings[prefix + str(i)]
                attrs = fields(block)
                if number(attrs.get("district_level_requirement", "1")) > tier:
                    raise ValueError(f"{prefix}{i} 需要更高区划等级，请复核游戏版本")
                gold += number(attrs["cost_gold"])
            # Upgrades replace the previous modifier. Only cost is cumulative.
            fixed += province_control(block)
            for key, _, need in block:
                if key != "trade_good_need":
                    continue
                row = fields(need)
                if "rite_parameter" in row:  # ordinary leather branch only
                    continue
                bonus = province_control(row.get("modifiers", []))
                if bonus:
                    supplied += bonus * number(row.get("can_be_filled_multiple_times", "1"))
        return {"fixed": fixed, "full": fixed + supplied, "gold": gold}

    defs = (common / "defines/00_defines.txt").read_text(encoding="utf-8-sig")
    base = int(re.search(r"(?m)^\s*COUNTY_CONTROL_DEFAULT_BASELINE\s*=\s*(\d+)", defs)[1])
    mods = fields(parse_file(common / "modifiers/00_basic_modifiers.txt"))
    penalties = {i: number(fields(mods[f"province_size_level_{i}"]).get("control_baseline_add", "0"))
                 for i in range(11)}
    wall = [("pb_walls_0", tier), ("gatehouses_", sub)]
    manor = [("pb_villages_0", 1), ("pb_manor_houses_0", tier), ("manor_chamber_blocks_", sub)]
    if tier == 4:
        manor.append(("manor_study_", sub))
    return {
        "tier": tier, "base": base, "size": penalties,
        "castle": province_control(buildings[f"castle_0{tier}"]),
        "gate": package(("pb_walls_0", tier), ("gatehouses_", 1)),
        "wall": package(*wall, ("city_watch_", sub), *([("ceremony_office_", sub)] if tier >= 3 else [])),
        "fort": package(("pb_villages_0", 1), ("pb_border_forts_0", tier),
                        ("watchtowers_", sub), ("toll_gates_", sub)),
        "manor": package(*manor),
    }


def control_comparison(county, target, rules):
    """Compare mutually exclusive budgets against the same holding/size assumptions."""
    sites = county["baronies"]
    if not any(b["is_capital"] and b["holding"] in SETTLED_HOLDINGS for b in sites):
        return None
    subs = [b for b in sites if not b["is_capital"] and b["holding"] in SETTLED_HOLDINGS]
    size = rules["size"]
    base = rules["base"] + size[target] + sum(size[b["province_size"]] for b in subs)
    base += rules["castle"] * sum(b["holding"] == "castle_holding" for b in sites)
    packages = ["fort" if b["holding"] in ("castle_holding", "temple_citadel_holding") else "manor"
                for b in subs if b["province_size"] >= 1]

    def scenario(names):
        fixed = base + sum(rules[name]["fixed"] for name in names)
        full = base + sum(rules[name]["full"] for name in names)
        return {"fixed": fixed, "full": full, "gap_to_50_fixed": max(0, 50 - fixed),
                "gold": sum(rules[name]["gold"] for name in names)}

    return {"target": target, "tier": rules["tier"], "base": base,
            "forts": packages.count("fort"), "manors": packages.count("manor"),
            "secondary_only": scenario(packages), "gate_only": scenario(["gate"]),
            "wall_only": scenario(["wall"])}


def format_control_comparison(plan):
    if plan is None:
        return "未按定居县建模"

    def label(key):
        item = plan[key]
        return f"{item['fixed']}/{item['full']}（{item['gold']}金，断供差{item['gap_to_50_fixed']}）"

    return (f"共同底数{plan['base']} | 墙配城楼 I {label('gate_only')} | 城墙全套 {label('wall_only')} | "
            f"只改副地产（边堡{plan['forts']} 庄园{plan['manors']}）{label('secondary_only')}")


def check_wiki_version(game_version, meta_path=None):
    """The wiki is optional. Only warn when its local snapshot is present but unreliable."""
    if meta_path is None:
        meta_path = WIKI_DATA / "meta.json"
    if not meta_path.is_file():
        return
    try:
        wiki_version = json.loads(meta_path.read_text(encoding="utf-8-sig")).get("raw_version")
    except (OSError, ValueError, AttributeError):
        wiki_version = None
    if not wiki_version or game_version == "unknown" or str(wiki_version) != game_version:
        print(f"[WARN] 游戏 {game_version}，Wiki {wiki_version or '未知'}。引用 Wiki 前先核对版本。", file=sys.stderr)
    return wiki_version


def find_building_tiers(buildings, query):
    """Exact IDs or local names, optionally with a :level suffix."""
    name, sep, level = query.strip().partition(":")
    name = name.casefold()
    for b in buildings:
        for tier in b["tiers"]:
            if sep and str(tier["level"]) != level:
                continue
            by_line = name in (b["id"].casefold(), b["name_zh"].casefold(), (b.get("name_en") or "").casefold())
            if name and ((by_line and (sep or tier["level"] == 1))
                         or name in (tier["id"].casefold(), tier["name_zh"].casefold())):
                yield b, tier


def compact_script(value):
    if not isinstance(value, list):
        return value
    return "{ " + " ".join(f"{k or ''}{op or ''}{compact_script(v)}" for k, op, v in value) + " }"


def district_primary_aliases(game_dir, rows):
    """Resolve wiki district labels to the scripted main building, excluding sub-buildings."""
    primary = {}
    for path in sorted((game_dir / "common" / "districts").glob("*.txt")):
        for district, _, fields in parse_file(path):
            if isinstance(fields, list):
                for key, _, building in fields:
                    if key == "primary_building" and isinstance(building, str):
                        primary[building] = district

    aliases = collections.defaultdict(set)
    for row in rows:
        building = row["id"]
        if building not in primary:
            continue
        aliases[primary[building]].add(building)
        for label in row.get("districts", []):
            aliases[label].add(building)
    return aliases


def print_buildings(game_dir, data_dir, queries, districts=()):
    rows = json.loads((data_dir / "buildings.json").read_text(encoding="utf-8-sig"))["buildings"]
    for district in districts:
        candidates = [b for b in rows if district in b["districts"]]
        if not candidates:
            options = sorted({d for b in rows for d in b["districts"] if district in d})
            print(f"{district} 未匹配。相近区划 {'、'.join(options[:10]) or '无'}")
            continue
        print(f"{district} | Wiki 所列建筑和首级原价，未筛本局资格")
        print("、".join(f"{b['name_zh']}({b['tiers'][0]['cost']})" for b in candidates if b["tiers"]))
    sources = {}
    aliases = None
    for query in queries:
        found = list(find_building_tiers(rows, query))
        if not found:
            name, sep, level = query.strip().partition(":")
            if aliases is None:
                aliases = district_primary_aliases(game_dir, rows)
            for building_id in sorted(aliases.get(name, ())):
                found.extend(find_building_tiers(rows, building_id + sep + level))
        if not found:
            matches = [b["name_zh"] for b in rows if query.partition(":")[0] in b["name_zh"]]
            print(f"{query} 未精确匹配。相近名称 {'、'.join(matches[:10]) or '无'}")
        for building, tier in found:
            source = building["source_file"]
            path = (game_dir / source).resolve()
            if not path.is_relative_to(game_dir.resolve()) or not path.is_file():
                print(f"{source} 不可用，跳过 {tier['id']}")
                continue
            if path not in sources:
                sources[path] = {k: v for k, _, v in parse_file(path)}
            block = sources[path].get(tier["id"])
            if not block:
                print(f"{tier['id']} 未在游戏文件中找到，需复核 Wiki")
                continue
            print(f"{tier['name_zh']} {tier['id']} | {tier['cost']} | {source}")
            print("  " + " · ".join(tier["modifiers"]))
            gates = [(k, v) for k, _, v in block if v and k in (
                "construction_time", "district_level_requirement", "can_construct", "can_construct_potential",
                "can_construct_showing_failures_only", "is_enabled")]
            for k, _, v in block:
                if k == "province_modifier":
                    gates.extend((key, val) for key, _, val in v if key == "building_slots_for_host_district")
            if gates:
                print("  " + " ".join(f"{k}={compact_script(v)}" for k, v in gates))


def history_districts(site, loc, detailed=True):
    existing = []
    for district in site["districts"]:
        title = T(district["type"], loc)
        buildings = "、".join(T(key, loc) for key in district["buildings"]) if detailed else ""
        existing.append(f"{title}{district['level']}" + (f"({buildings})" if buildings else ""))
    return "、".join(existing) or "未记录区划"


def print_starting_county(county, loc, detailed):
    sites = county["baronies"]
    capital = next((b for b in sites if b["is_capital"]), None)
    name = county["zh"] + ("[公首]" if county["is_duchy_capital"] else "")
    port = "可港" if county["cap_port_ok"] else "无首府港"
    goods = "、".join(county["potential_goods_zh"]) or "无"
    title = T(capital["holding"], loc) if capital and capital["holding"] != "none" else "空地"
    districts = history_districts(capital, loc, detailed) if capital else "未记录"
    context = ""
    if detailed:
        owner = county.get("holder_id") or "未记录"
        offices = "、".join(T(t, loc) + ("公国" if t.startswith("d_") else "王国")
                          for t in county.get("holder_titles", []))
        context = f" | 县主ID {owner}" + (f"（{offices}）" if offices else "")
        context += f" | {county.get('culture_zh') or '文化未记录'}/{county.get('rite_zh') or '礼仪未记录'}"
    print(f"{name} {county['id']} | {title} 规{county['province_size']} {county['capital_terrain_zh']} {port}{context} "
          f"| 副地产已建{sum(not b['is_capital'] and b['holding'] != 'none' for b in sites)} 空{county['sub_empty']} "
          f"| {districts} | 潜力 {goods}")
    if detailed:
        for b in sites:
            if not b["is_capital"] and b["holding"] != "none":
                print(f"  {b['zh']} {T(b['holding'], loc)} 规{b['province_size']} | {history_districts(b, loc)}")
        for slot in county.get("special_slots", []):
            if not slot.get("built_level"):
                print(f"  {slot['barony_zh']} 特殊槽候选 {slot['slot_zh']}（未见已建等级）")


def main():
    parser = argparse.ArgumentParser(description="CK3 1.21+ Tall-Play Territory & Duchy Market Analyzer")
    parser.add_argument("targets", nargs="*", help="Title IDs (e_*/k_*/d_*/c_*) or Chinese/English names (e.g. k_hungary 西西里)")
    parser.add_argument("--all", action="store_true", help="Scan all de jure duchies on the map (combine with --sort and --top)")
    parser.add_argument("--region", action="append", default=[], help="Geographical region ID from map_data/geographical_regions")
    parser.add_argument("--search", help="Search title IDs by Chinese/English keyword and exit")
    parser.add_argument("--date", default="1066", help="Start date: 867, 1066, 1178, or YYYY.M.D (default: 1066)")
    parser.add_argument("--mode", choices=["feudal", "republic", "baron", "nomad"], default="feudal", help="Analysis perspective: feudal (default), republic (merchant demand/arbitrage), baron (small-capital Lord's Chamber siphoning urbanized city barons), or nomad (county fertility/herd pasture)")
    parser.add_argument("--sort", choices=["feudal", "republic", "baron", "mines", "religious", "nomad", "tall-county", "empire-core"], default=None, help="Sort duchies by archetype fitness: feudal, republic, baron, mines, religious, nomad, tall-county, or empire-core")
    parser.add_argument("--religion", help="Filter duchies & holy sites by religion (e.g. christianity, islam, buddhism, 基督教)")
    parser.add_argument("--faith", help="Filter duchies & holy sites by specific faith or rite (e.g. catholic, orthodox, armenian_apostolic, 天主教)")
    parser.add_argument("--empire-core", action="store_true", help="Optimize resource districts for a big-realm capital ('改稻为桑': import 16 basic goods via free Distribution Routes, maximize 2.0-tax luxury/silk/spice/sugar/mine districts)")
    parser.add_argument("--top", type=int, default=None, help="Show only the top N duchies after sorting (or first N duchies)")
    parser.add_argument("--ports", choices=["all", "sea-only"], default="all", help="Port rule: all (sea+navigable river) or sea-only")
    parser.add_argument("--include-neighbors", action="store_true", help="Also include 1-hop neighboring duchies")
    parser.add_argument("--benchmark", action="store_true", help="Include d_sicily as S-tier benchmark reference")
    parser.add_argument("--start", action="store_true",
                        help="Show historical holdings and potentials only, without market optimization. Use c_* to narrow to counties and --details for sub-buildings.")
    parser.add_argument("--details", action="store_true", help="Print county breakdown and candidate resource plans")
    parser.add_argument("--food-tier", type=int, choices=range(1, 11), help="Compare proposed food district production at this tier with historical settled demand")
    parser.add_argument("--control-target", type=int, choices=range(1, 11), help="Compare control budgets at this seat size")
    parser.add_argument("--control-tier", type=int, choices=(2, 3, 4), default=3, help="Holding/district tier, IV uses V sub-buildings")
    parser.add_argument("--cultures", action="store_true", help="Print local culture trade tradition modifiers")
    cache_options = parser.add_mutually_exclusive_group()
    cache_options.add_argument("--warm-cache", action="store_true", help="Pre-build versioned static + 867/1066/1178 caches (exits immediately if up to date) and exit")
    cache_options.add_argument("--no-cache", action="store_true", help="Bypass and do not write local versioned cache (.cache/)")
    cache_options.add_argument("--read-only-cache", action="store_true",
                               help="Use existing versioned caches. On a miss compute in memory without writing or cleaning cache files.")
    parser.add_argument("--json-out", help="Write full structured JSON output to this path")
    parser.add_argument("--game-dir", default=str(DEFAULT_GAME_DIR), help="Path to CK3 game/ directory")
    parser.add_argument("--building", nargs="+", help="Look up wiki costs/effects and local game conditions by building ID, name or district name[:level] (main building), then exit")
    parser.add_argument("--district", nargs="+", help="List first-tier building prices by wiki district name, optionally with --building")
    args = parser.parse_args()

    if args.start and (args.food_tier or args.control_target or args.sort or args.empire_core
                       or args.mode != "feudal" or args.cultures):
        parser.error("--start 只查历史数据。使用模拟、评分、政体或文化分析时请去掉 --start。")

    game_dir = Path(args.game_dir)
    if not game_dir.exists():
        print(f"ERROR: CK3 game directory not found: {game_dir}", file=sys.stderr)
        sys.exit(1)

    if args.warm_cache:
        warm_all_caches(game_dir)
        return

    game_version = read_game_version(game_dir)
    wiki_version = check_wiki_version(game_version)
    if args.building or args.district:
        if args.targets or args.start or args.search or args.all or args.region:
            parser.error("--district 和 --building 是单独查询，请与地名分析分开运行。")
        if game_version == "unknown" or wiki_version != game_version or not (WIKI_DATA / "buildings.json").is_file():
            parser.error("请先同步本地 Wiki 的建筑数据，或直接查询游戏脚本。")
        print(f"CK3 {game_version} | Wiki 基础造价与本级总效果，游戏脚本条件另列。互斥分支分开看。")
        print_buildings(game_dir, WIKI_DATA, args.building or [], args.district or [])
        return
    use_cache = not args.no_cache
    world = load_static_world(game_dir, use_cache=use_cache, write_cache=not args.read_only_cache)
    loc = world["loc"]
    empires = world["empires"]
    kingdoms = world["kingdoms"]
    duchies = world["duchies"]
    counties = world["counties"]
    baronies = world["baronies"]
    prov_to_barony = world["prov_to_barony"]

    if args.search:
        kw = args.search.lower()
        print(f"=== Search results for '{args.search}' ===")
        for label, pool in (("Empire/Hegemony", empires), ("Kingdom", kingdoms), ("Duchy", duchies), ("County", counties)):
            hits = []
            for tid in pool:
                zh = T(tid, loc)
                if kw in zh.lower() or kw in tid.lower():
                    extra = ""
                    if label == "Kingdom":
                        extra = f" ({len(pool[tid]['duchies'])} duchies)"
                    elif label == "Duchy":
                        extra = f" ({len(pool[tid]['counties'])} counties, k={T(pool[tid]['kingdom'] or '', loc)})"
                    elif label == "County":
                        extra = f" ({len(pool[tid]['baronies'])} baronies, d={T(pool[tid]['duchy'] or '', loc)})"
                    hits.append(f"  {tid:<28} {zh}{extra}")
            if hits:
                print(f"[{label}] ({len(hits)}):")
                for h in hits[:25]:
                    print(h)
        return

    try:
        rel_filter_label, rel_match_fn = resolve_religion_filter(args.religion, args.faith, world["rel_hier"], loc)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if args.all:
        selected_duchies = [d for d in duchies if duchies[d]["counties"]]
    else:
        raw_regions = world["raw_regions"]
        resolve_region_duchies = make_region_resolver(raw_regions, duchies, counties, baronies, prov_to_barony)
        targets = list(args.targets)
        if args.benchmark and "d_sicily" not in targets:
            targets.insert(0, "d_sicily")

        selected_duchies = resolve_target_duchies(targets, args.region, empires, kingdoms, duchies, counties, raw_regions, resolve_region_duchies, loc)
    if not selected_duchies:
        print("No valid duchies resolved. Use --search <keyword>, --all, or pass title IDs like k_hungary d_sicily.", file=sys.stderr)
        sys.exit(1)

    start_date = parse_date_arg(args.date)
    use_empire_core = bool(args.empire_core or args.sort == "empire-core")
    food_rules = load_food_rules(game_dir, args.food_tier) if args.food_tier else None
    results, cultures_summary = run_analysis(
        game_dir,
        selected_duchies,
        start_date,
        port_mode=args.ports,
        include_neighbors=args.include_neighbors and not args.all,
        mode=args.mode,
        sort_by=args.sort,
        empire_core=use_empire_core,
        world=world,
        use_cache=use_cache,
        write_cache=not args.read_only_cache,
        religion_match_fn=rel_match_fn,
        food_rules=food_rules,
        start_only=args.start,
    )

    if (args.start and args.targets and not (args.all or args.region or args.include_neighbors or args.benchmark)
            and all(t in counties for t in args.targets)):
        for result in results:
            result["counties"] = [c for c in result["counties"] if c["id"] in args.targets]

    total_scanned = len(results)
    if args.top is not None and args.top > 0:
        results = results[: args.top]
        kept_cultures = {c["culture"] for r in results for c in r["counties"] if c.get("culture")}
        cultures_summary = {cid: ci for cid, ci in cultures_summary.items() if cid in kept_cultures}

    if args.food_tier:
        args.details = True
        for result in results:
            result["food_plan"] = food_comparison(result, food_rules)
        print(f"食物情景 | 已建定居地产按剧本规模和普通饮食，候选定居县主产区统一 {args.food_tier} 级。")
        print("帝国核心仍按经济权重选区。" if use_empire_core else "候选优先用主产填补两类需求，未计改建成本。")
        print("仅对比基础主产量和总需求。未计自带食物、村庄、其他消耗、修正、进出口及饮食禁忌。")
    if args.control_target:
        args.details = True
        rules = load_control_rules(game_dir, args.control_tier)
        for result in results:
            for county in result["counties"]:
                county["control_plan"] = control_comparison(county, args.control_target, rules)
        print(f"控制基线情景 | 县城规模{args.control_target}，地产和区划{args.control_tier}级（IV 配 V 子建），副地产沿用历史规模。")
        print("断供/满供，差额以50为目标。三方案独立，从空区划起算，未计地产升级、拆迁、已有投入和折扣。")
        print("假设可改建、槽位与革新满足。未计人物、教义、文化、民意、驻军、其他建筑及其扣控，须按面板补差。")

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps({"game_version": game_version, "date": args.date, "mode": "start" if args.start else args.mode, "sort": args.sort, "religion_filter": rel_filter_label, "port_mode": args.ports, "duchies": results, "cultures": cultures_summary}, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.start:
        print(f"CK3 {game_version} | {args.date} 剧本记录，潜力不代表产出")
        for result in results:
            print(f"[{result['duchy_zh']} {result['duchy_id']}]")
            for county in result["counties"]:
                print_starting_county(county, loc, args.details)
        return

    sort_hdr = f" | Sort={args.sort}" if args.sort else ""
    rel_hdr = f" | Filter={rel_filter_label}" if rel_filter_label else ""
    top_hdr = f"/{total_scanned}" if (args.top is not None and args.top > 0 and len(results) < total_scanned) else ""

    if args.mode == "republic":
        print(f"=== CK3 {game_version} Merchant Republic Siting Summary | Date={args.date} | Ports={args.ports} | Duchies={len(results)}{top_hdr}{sort_hdr}{rel_hdr} ===")
        for r in results:
            mo = r["market_opt"]
            rp = r["republic_profile"]
            food_tag = mo["food_status"]
            b_miss = f"缺{rp['cheap_builders_missing_zh']}" if rp["cheap_builders_missing_zh"] else "木石全"
            print(
                f"{r['duchy_zh']}({r['duchy_id']})[{r['kingdom_zh']}]: "
                f"容器:{r['county_count']}伯/{r['total_baronies']}男[{rp['container_tier']},开局城{rp['starting_cities']}] | "
                f"货栈候选县:{r['entrepot_count']} | 港:{r['port_ok_capitals']}->{r['port_ok_with_move']}(海{r['coastal_capitals']}/河{r['river_capitals']}) | "
                f"洪灾:{r['disaster_counties']} | 本地潜力:[食:{food_tag}; 建材:{b_miss}] | "
                f"高价品未见本地来源(需求待查):{rp['top12_clean_import_deficit_count']}/{rp['top12_total_count']} | "
                f"高价品潜力:原料{len(rp['raw_high_cannibalize_zh'])}/加工{len(rp['proc_high_cannibalize_zh'])}"
            )
    elif args.mode == "baron":
        print(f"=== CK3 {game_version} Baron-Siphon (小吸大·家主厅) Siting Summary | Date={args.date} | Duchies={len(results)}{top_hdr}{sort_hdr}{rel_hdr} ===")
        for r in results:
            bp = r["baron_profile"]
            lux_s = f"本地潜力{bp['local_lux_cons_goods_zh']}" if bp["local_lux_cons_goods_zh"] else "未见糖或香料潜力,查市场供货"
            print(
                f"{r['duchy_zh']}({r['duchy_id']})[{r['kingdom_zh']}]: "
                f"{r['county_count']}伯/{r['total_baronies']}男 | 副城容量估计:{bp['total_max_sub_cities']}座(均{bp['siphon_cities_per_domain']}/县,开局副城{bp['starting_sub_cities']}/空{bp['starting_sub_empty']}) | "
                f"3+副城巨县:{len(bp['giant_counties_3plus_cities'])} | "
                f"假设其余地产Lv2,谷物/肉鱼各需:副城Lv7为{bp['food_each_lv7']}/Lv9为{bp['food_each_lv9']}[{bp['food_pressure']}] | "
                f"每县一座家主厅V合计需奢侈消费品{bp['chamber_lux_need_lv5']:g}({lux_s})、木工料{bp['chamber_carpentry_need_lv5']:g} | "
                f"单座满供男爵税贡献倍率{bp['chamber_baron_tax_mult_lv5']:+.0%} | 舒适品潜力县:{bp['comfort_counties']}/{r['county_count']}"
            )
    elif args.mode == "nomad":
        print(f"=== CK3 {game_version} Nomad Pasture (游牧肥力/畜群) Siting Summary | Date={args.date} | Duchies={len(results)}{top_hdr}{sort_hdr}{rel_hdr} ===")
        for r in results:
            np = r["nomad_profile"]
            start_tag = f"开局游牧{np['nomad_start_counties']}/{r['county_count']}" if np["nomad_start_counties"] else "全定居(需夷平/转游牧)"
            print(
                f"{r['duchy_zh']}({r['duchy_id']})[{r['kingdom_zh']}]: "
                f"{r['county_count']}伯/{r['total_baronies']}男 | "
                f"肥力上限总:{int(np['total_fertility_cap'])}(均县{np['avg_county_fertility_cap']},最强:{np['best_county_zh']}) | "
                f"月肥力增长:总+{np['total_fertility_growth']:.2f}(均县+{np['avg_county_fertility_growth']:.2f}) | "
                f"高肥男爵(T0农田草原绿洲{np['t0_baronies']}+T1平原泛滥{np['t1_baronies']}={np['high_fert_ratio']:.0%}) | "
                f"{start_tag} | 洪灾:{r['disaster_counties']}"
            )
    else:
        ec_hdr = " | EmpireCore(改稻为桑)" if use_empire_core else ""
        print(f"=== CK3 {game_version} Tall-Play Summary | Date={args.date} | Ports={args.ports} | Duchies={len(results)}{top_hdr}{sort_hdr}{rel_hdr}{ec_hdr} ===")
        for r in results:
            mo = r["market_opt"]
            v_note = f"+村庄潜力{mo['village_covered_low_margin_zh']}" if mo["village_covered_low_margin_zh"] else ""
            sort_tag = ""
            if args.sort == "mines":
                m_slots = r.get("special_mine_slots", [])
                sort_tag = f" | ★特殊矿({len(m_slots)}):{m_slots} | 产矿伯:{r.get('mine_counties_count', 0)}/{r['county_count']}"
            elif args.sort == "religious":
                sort_tag = f" | 寺男:{r['temple_barony_count']}"
            elif args.sort == "baron":
                bp = r["baron_profile"]
                sort_tag = f" | 副城容量估计:{bp['total_max_sub_cities']}(均{bp['siphon_cities_per_domain']}/县,3+巨县:{len(bp['giant_counties_3plus_cities'])})"
            elif args.sort == "republic":
                rp = r["republic_profile"]
                sort_tag = f" | 高价品未见本地来源(需求待查):{rp['top12_clean_import_deficit_count']}/{rp['top12_total_count']}[{rp['container_tier']}]"
            elif args.sort == "nomad":
                np = r["nomad_profile"]
                sort_tag = f" | 肥力总:{int(np['total_fertility_cap'])}(均县{np['avg_county_fertility_cap']},月+{np['avg_county_fertility_growth']:.2f})"
            elif args.sort == "tall-county":
                sort_tag = f" | ★最强单县:{r.get('best_tall_county', '-')}"
            if rel_filter_label:
                sort_tag += f" | 信徒伯:{r['matched_religion_counties']}/{r['county_count']}"
            if use_empire_core:
                ep = r["empire_core_profile"]
                flax_s = "有亚麻✓" if ep["has_flax"] else ("⚠️无亚麻(港口流需补)" if r["port_ok_with_move"] > 0 else "无亚麻")
                sort_tag += f" | ★改稻为桑:2金主区×{ep['luxury_2g_count']}(丝{ep['silk_counties']}/糖香{ep['lux_cons_counties']}/贵矿{ep['precious_mine_counties']},估税权{ep['est_res_tax_base']}) | 难补非基础:{ep['hard_non_basic_count']}/7 | {flax_s}"
            print(
                f"{r['duchy_zh']}({r['duchy_id']})[{r['kingdom_zh']}]: "
                f"{r['county_count']}伯/{r['total_baronies']}男(均{r['avg_baronies']}/去低均{r['core_avg_baronies']},可选共和:{r['suggested_republic_county']}) | "
                f"港:{r['port_ok_capitals']}->{r['port_ok_with_move']}(海{r['coastal_capitals']}/河{r['river_capitals']}) | "
                f"货栈候选县:{r['entrepot_count']} | 特殊:{r['special_slot_count']} | 修正:{r['regional_modifier_count']} | "
                f"圣地:{r['holy_site_count']} | 洪灾:{r['disaster_counties']} | "
                f"食50/50:{mo['food_status']} | 可配给基础:{mo['best_basic_count']}/8 | "
                f"非基础低价死角:{mo['best_low_margin_count']}/4{v_note}(缺{mo['missing_low_margin_cats_zh']}) | "
                f"非基础高价:{mo['best_high_value_count']}/8 | 总:{mo['best_all_count']}/20{sort_tag}"
            )

    if any(r["market_opt"]["search_truncated"] for r in results):
        print("部分公国达到搜索上限，分配仅为候选。详见 JSON 的 search_truncated。")

    if args.details:
        for r in results:
            mo = r["market_opt"]
            if args.mode == "republic":
                rp = r["republic_profile"]
                print(f"\n>>> 【{r['duchy_zh']}】({r['duchy_id']}) [商共视角] 所属:{r['kingdom_zh']} | 首府:{r['capital_county_zh']} | 容器:{r['county_count']}伯/{r['total_baronies']}男({rp['container_tier']}) | 货栈候选县:{r['entrepot_count']} | 邻接:{','.join(r['neighbor_duchies_zh'])}")
                print(f"    本地潜力: 食50/50={mo['food_status']} | 低价建材有:{rp['cheap_builders_present_zh']} 缺:{rp['cheap_builders_missing_zh']}")
                print(f"    高价品未见本地来源({rp['top12_clean_import_deficit_count']}/{rp['top12_total_count']},需查实际需求与运力): {rp['top12_clean_import_deficits_zh']}")
                if rp["raw_high_cannibalize_zh"]:
                    print(f"    高价原料潜力(未核实际产量): {rp['raw_high_cannibalize_zh']}")
                if rp["proc_high_cannibalize_zh"]:
                    print(f"    模拟方案的高价加工品(另查货栈进口需求): {rp['proc_high_cannibalize_zh']}")
            elif args.mode == "baron":
                bp = r["baron_profile"]
                lux_s = f"本地潜力{bp['local_lux_cons_goods_zh']}" if bp["local_lux_cons_goods_zh"] else "未见糖或香料潜力,查市场供货"
                print(f"\n>>> 【{r['duchy_zh']}】({r['duchy_id']}) [小吸大·家主厅视角] 所属:{r['kingdom_zh']} | 首府:{r['capital_county_zh']} | 邻接:{','.join(r['neighbor_duchies_zh'])}")
                print(f"    副城容量估计: 共{bp['total_max_sub_cities']}座副城(均{bp['siphon_cities_per_domain']}/县) | 3+副城巨县:{bp['giant_counties_3plus_cities'] or '无'}")
                print(f"    假设其余地产Lv2: 副城Lv7需谷物/肉鱼各{bp['food_each_lv7']} | Lv9需各{bp['food_each_lv9']} ({bp['food_pressure']}; 谷潜力县{bp['cereal_counties']},肉鱼潜力县{bp['meat_counties']})")
                print(f"    家主厅V每县一座: 奢侈消费品共{bp['chamber_lux_need_lv5']:g}({lux_s})，单座满供男爵税贡献倍率{bp['chamber_baron_tax_mult_lv5']:+.0%}；木工料共{bp['chamber_carpentry_need_lv5']:g}，另计民政税。实际容量另查政体和地产要求。")
                if r["neighbor_supply_for_missing_basic"]:
                    print(f"    1跳邻补(配给路线候选): {r['neighbor_supply_for_missing_basic']}")
            elif args.mode == "nomad":
                np = r["nomad_profile"]
                print(f"\n>>> 【{r['duchy_zh']}】({r['duchy_id']}) [游牧牧场视角] 所属:{r['kingdom_zh']} | 首府:{r['capital_county_zh']} | 邻接:{','.join(r['neighbor_duchies_zh'])}")
                print(f"    牧场肥力总账: 总上限{int(np['total_fertility_cap'])}(均县{np['avg_county_fertility_cap']},最强:{np['best_county_zh']}) | 月增长总+{np['total_fertility_growth']:.2f}(均县+{np['avg_county_fertility_growth']:.2f})")
                print(f"    高肥地形构成: T0(农田/草原/绿洲){np['t0_baronies']}男 + T1(平原/泛滥){np['t1_baronies']}男 / 共{r['total_baronies']}男 ({np['high_fert_ratio']:.0%}) | 开局游牧县:{np['nomad_start_counties']}/{r['county_count']}")
            else:
                v_note = f" (改建村庄潜力:{mo['village_covered_low_margin_zh']})" if mo["village_covered_low_margin_zh"] else ""
                ec_tag = " [帝国核心·改稻为桑(基础16货走配给)]" if use_empire_core else ""
                print(f"\n>>> 【{r['duchy_zh']}】({r['duchy_id']}){ec_tag} 所属:{r['kingdom_zh']} | 首府:{r['capital_county_zh']} | 可选共和位:{r['suggested_republic_county']} | 邻接:{','.join(r['neighbor_duchies_zh'])}")
                if use_empire_core:
                    ep = r["empire_core_profile"]
                    flax_s = "有亚麻✓" if ep["has_flax"] else ("⚠️无亚麻(港口船坞/码头需外贸补)" if r["port_ok_with_move"] > 0 else "无亚麻")
                    print(f"    改稻为桑总账: 2金主区×{ep['luxury_2g_count']}(丝{ep['silk_counties']}/糖香{ep['lux_cons_counties']}/贵矿{ep['precious_mine_counties']},估税权{ep['est_res_tax_base']}) | 难补非基础({ep['hard_non_basic_count']}/7):{ep['hard_non_basic_cats_zh']} | 港口亚麻:{flax_s}")
                print(f"    食50/50:{mo['food_status']} | 可配给基础({mo['best_basic_count']}/8) 缺:{mo['missing_basic_cats_zh']} | 非基础低价死角({mo['best_low_margin_count']}/4){v_note} 缺:{mo['missing_low_margin_cats_zh']} | 非基础高价({mo['best_high_value_count']}/8) | 总({mo['best_all_count']}/20)")
                if r["neighbor_supply_for_missing_basic"]:
                    print(f"    1跳邻补(配给路线候选): {r['neighbor_supply_for_missing_basic']}")
                if r["port_ok_with_move"] > 0 and not r.get("has_local_flax", True):
                    nf = r.get("nearest_flax_duchies", [])
                    nf_s = ", ".join(nf) if nf else "周边5跳内均无(须海运/远贸进口)"
                    print(f"    ⚠️港口亚麻缺口: 本公国无亚麻(船坞/码头必吃,麻/棉/毛不可替) | 最近亚麻产地: {nf_s}")
                if mo["conflicts"]:
                    print(f"    互卡点: {[(x['county_zh'], '选:'+x['chosen_district_zh'], '弃独家:'+','.join(x['dropped_unique_goods_zh'])) for x in mo['conflicts']]}")
            if args.food_tier:
                food = r["food_plan"]
                print(f"    定居地产谷、肉鱼各需 {food['gross_each']:g} | 历史主产 {food['history_grain']}/{food['history_meat_fish']} | "
                      f"候选主产 {food['grain']}/{food['meat_fish']} | "
                      f"单靠主产尚差谷 {food['grain_gap']:g}、肉鱼 {food['meat_fish_gap']:g}")
            amap = {a["county"]: a for a in mo["assignment"]}
            for c in r["counties"]:
                a = amap[c["id"]]
                spec = []
                for s in c["special_slots"]:
                    status = f"已建{s['built_level']}级" if s.get("built_level") else "槽位候选"
                    ms = format_special_mods(s.get("mods", {}))
                    effects = f"，首级参考 {ms}" if ms else ""
                    spec.append(f"{s['slot_zh']}@{s['barony_zh']}({status}{effects})")
                hs = [f"{h['zh']}({','.join(h['faiths'][:3])}|mods={h['mods']})" for h in c["holy_sites"]]
                mods = [f"{m['zh']}({m['effects']})" for m in c["regional_modifiers"]]
                if c["cap_coastal"] and c["cap_river"]:
                    port_s = "海+河港"
                elif c["cap_coastal"]:
                    port_s = "海港"
                elif c["cap_river"]:
                    port_s = "河港"
                elif c["any_barony_port_ok"]:
                    port_s = f"候选港址，待核迁移权限->{','.join(c['alt_port_baronies_zh'])}"
                else:
                    port_s = "无港"
                dis = ",".join(c["disasters"]) if c["disasters"] else "-"
                h_sum = format_holdings_summary(c.get("holdings", {}), c["barony_count"])
                print(f"    - {c['zh']}({c['id']}){'[公首]' if c['is_duchy_capital'] else ''}: {c['barony_count']}男({h_sum}) | {c['capital_terrain_zh']} | {port_s} | 繁{c['prosperity']}/规{c['province_size']} | {c['culture_zh']}/{c['rite_zh']} | 路{c['road_count']} | 灾:{dis}")
                print(f"      已建定居副地产 {c['settled_secondary_count']}，其中历史记录村庄 {c['recorded_village_count']}，空地 {c['sub_empty']}")
                if args.control_target or args.food_tier:
                    for site in c["baronies"]:
                        if site["holding"] not in SETTLED_HOLDINGS:
                            continue
                        print(f"      {site['zh']} {T(site['holding'], loc)} 规{site['province_size']} | "
                              + history_districts(site, loc))
                if args.control_target:
                    print("      " + format_control_comparison(c["control_plan"]))
                if args.mode == "republic":
                    print(f"      潜力:{c['potential_goods_zh']} (参考封建自给方案:{a['district_zh']})")
                elif args.mode == "baron":
                    print(f"      副城容量估计: {c['max_sub_cities']}座副城 (已建副城{c['sub_cities']}+空地{c['sub_empty']}, 其他地产{c['sub_locked']}; 需核政体与建造资格)")
                    print(f"      潜力:{c['potential_goods_zh']} (参考主资源区:{a['district_zh']})")
                elif args.mode == "nomad":
                    start_h = "游牧/牧民" if c["is_nomad_start"] else "定居(需夷平)"
                    print(f"      ★牧场肥力: 上限{int(c['fertility_cap'])} | 月增长+{c['fertility_growth']:.2f} | 地形:{c['all_terrains']} | 开局:{start_h}")
                else:
                    print(f"      潜力:{c['potential_goods_zh']} => 推荐:{a['district_zh']}(主{a['primary_zh']}|加{a['processed_zh']})")
                if c["entrepot"]:
                    print("      ★货栈枢纽 (Entrepot)")
                if spec:
                    print(f"      ★特殊区划: {spec}")
                if mods:
                    print(f"      ★地区修正: {mods}")
                if hs:
                    print(f"      ★圣地: {hs}")

    if args.cultures and cultures_summary:
        print("\n=== 当地文化贸易传统（按脚本的扩展分支，实际启用内容另查） ===")
        for cid, ci in cultures_summary.items():
            if ci["trade_traditions"]:
                print(f"  {ci['zh']}({cid}): {ci['trade_traditions']}")
        print("\n=== Local Cultures Heritage Demands & Tall/District Traditions ===")
        for cid, ci in cultures_summary.items():
            parts = []
            if ci.get("votive_goods_zh"):
                parts.append(f"圣髑小堂供品:{','.join(ci['votive_goods_zh'])}")
            if ci.get("housing_goods_zh"):
                parts.append(f"住宅舒适品:{','.join(ci['housing_goods_zh'])}")
            if ci.get("finery_goods_zh"):
                parts.append(f"华服(王宫/贵人):{','.join(ci['finery_goods_zh'])}")
            reg_list = list(ci.get("regional_heritage_demands", []))
            if args.mode == "republic":
                reg_list.extend(ci.get("regional_heritage_republic_demands", []))
            if reg_list:
                parts.append(f"传承特色需求:{'; '.join(reg_list)}")
            if ci.get("tall_traditions"):
                t_items = [f"{k}({v})" for k, v in ci["tall_traditions"].items()]
                parts.append(f"区划/流派传统:{'; '.join(t_items)}")
            if parts:
                era_s = f" | {args.date}:{ci['start_era_zh']}({ci['start_innov_count']}革新)" if ci.get("start_era_zh") else ""
                print(f"  {ci['zh']}({cid})[{ci.get('heritage_zh', '')}{era_s}]: {' | '.join(parts)}")


if __name__ == "__main__":
    main()

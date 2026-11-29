"""Extract CK3 Modifiers (Character, House, Dynasty, County, Province) with source backlinks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .assets import AssetExporter
from .clausewitz import parse_text, resolve_local_vars
from .localization import LocalizationStore
from .modifiers import extract_modifiers_from_block
from .translator import ScriptRegistry


SCOPE_ZH = {
    "character": "角色修正",
    "house": "家族修正",
    "dynasty": "宗族修正",
    "county": "伯爵领修正",
    "province": "地产修正",
}

# Fast regex to capture both bare `add_<scope>_modifier = mod_id` (always permanent)
# and block `add_<scope>_modifier = { ... }` (permanent iff no years/months/days/weeks inside)
MOD_USAGE_RE = re.compile(
    r"add_(character|house|dynasty|county|province)_modifier\s*=\s*(?:\{([^}]{0,350})\}|([A-Za-z0-9_]+))",
    re.S,
)
BLOCK_MOD_NAME_RE = re.compile(r"\bmodifier\s*=\s*([A-Za-z0-9_]+)")
BLOCK_DURATION_RE = re.compile(r"\b(years|months|days|weeks)\s*=\s*([^\s}#]+)")

DURATION_UNIT_ZH = {"years": "年", "months": "个月", "days": "天", "weeks": "周"}

# Also detect scripted_effect calls inside decisions so indirect modifiers link back to decisions
EFFECT_CALL_RE = re.compile(r"\b([a-z][a-z0-9_]{4,})\s*=\s*yes\b")


def _extract_mod_call(m: re.Match) -> Optional[Tuple[str, str, Optional[str]]]:
    """Return (scope, mod_id, duration_label_or_None_if_permanent)."""
    sc = m.group(1)
    block_body = m.group(2)
    bare_id = m.group(3)
    if bare_id:
        return sc, bare_id, None
    if not block_body:
        return None
    nm = BLOCK_MOD_NAME_RE.search(block_body)
    if not nm:
        return None
    mid = nm.group(1)
    dm = BLOCK_DURATION_RE.search(block_body)
    if not dm:
        return sc, mid, None
    unit, val = dm.group(1), dm.group(2)
    return sc, mid, f"{val}{DURATION_UNIT_ZH[unit]}"


def _scan_modifier_usages(
    game_dir: Path,
    decisions: List[Dict[str, Any]],
    mod_dirs: Optional[List[Path]] = None,
) -> Tuple[Dict[str, Set[str]], Dict[str, List[str]], Dict[str, List[str]], Set[str], Dict[str, Set[str]]]:
    """
    Scan decisions, scripted_effects, events, and interactions/story_cycles to infer:
      - scopes per modifier_id
      - source_decisions per modifier_id
      - source_events per modifier_id
      - permanent_mods: set of modifier IDs granted permanently somewhere
      - timed_durations: modifier_id -> set of duration labels (e.g. {'10年'})
    """
    roots = [game_dir] + (mod_dirs or [])
    scopes_by_mod: Dict[str, Set[str]] = {}
    dec_sources: Dict[str, List[str]] = {}
    ev_sources: Dict[str, List[str]] = {}
    permanent_mods: Set[str] = set()
    timed_durations: Dict[str, Set[str]] = {}

    def record(sc: str, mid: str, dur: Optional[str]) -> None:
        scopes_by_mod.setdefault(mid, set()).add(sc)
        if dur is None:
            permanent_mods.add(mid)
        else:
            s = timed_durations.setdefault(mid, set())
            if len(s) < 3:
                s.add(dur)

    # 1. Scan scripted_effects: map effect_name -> list of (scope, mod_id, dur)
    eff_to_mods: Dict[str, List[Tuple[str, str, Optional[str]]]] = {}
    for root in roots:
        se_dir = root / "common" / "scripted_effects"
        if not se_dir.exists():
            continue
        for p in se_dir.rglob("*.txt"):
            try:
                text = p.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            ast = parse_text(text)
            for child in ast.children:
                if not child.key or not child.is_block:
                    continue
                raw = child.raw_slice(text)
                if "_modifier" not in raw:
                    continue
                for m in MOD_USAGE_RE.finditer(raw):
                    parsed = _extract_mod_call(m)
                    if parsed:
                        sc, mid, dur = parsed
                        record(sc, mid, dur)
                        eff_to_mods.setdefault(child.key, []).append(parsed)

    # 2. Scan Decisions (direct + 1-hop scripted_effect)
    for d in decisions:
        if d.get("is_debug"):
            continue
        did = d["id"]
        raw = d.get("raw_script", "")
        for m in MOD_USAGE_RE.finditer(raw):
            parsed = _extract_mod_call(m)
            if parsed:
                sc, mid, dur = parsed
                record(sc, mid, dur)
                lst = dec_sources.setdefault(mid, [])
                if did not in lst:
                    lst.append(did)
        for em in EFFECT_CALL_RE.finditer(raw):
            eff_name = em.group(1)
            if eff_name in eff_to_mods:
                for sc, mid, dur in eff_to_mods[eff_name]:
                    record(sc, mid, dur)
                    lst = dec_sources.setdefault(mid, [])
                    if did not in lst:
                        lst.append(did)

    # 3. Scan Events (fast regex per event block)
    ev_header_re = re.compile(r"(?m)^([A-Za-z0-9_]+\.\d+)\s*=\s*\{")
    for root in roots:
        ev_dir = root / "events"
        if not ev_dir.exists():
            continue
        for p in ev_dir.rglob("*.txt"):
            try:
                text = p.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            if "_modifier" not in text:
                continue
            matches = list(ev_header_re.finditer(text))
            for idx, hm in enumerate(matches):
                eid = hm.group(1)
                start = hm.start()
                end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
                chunk = text[start:end]
                if "_modifier" not in chunk:
                    continue
                for m in MOD_USAGE_RE.finditer(chunk):
                    parsed = _extract_mod_call(m)
                    if parsed:
                        sc, mid, dur = parsed
                        record(sc, mid, dur)
                        lst = ev_sources.setdefault(mid, [])
                        if eid not in lst and len(lst) < 8:
                            lst.append(eid)

    # 4. Also scan story_cycles / character_interactions / on_action for permanent vs timed duration coverage
    for root in roots:
        for sub in ("story_cycles", "character_interactions", "on_action", "activities"):
            folder = root / "common" / sub
            if not folder.exists():
                continue
            for p in folder.rglob("*.txt"):
                try:
                    text = p.read_text(encoding="utf-8-sig", errors="replace")
                except OSError:
                    continue
                if "_modifier" not in text:
                    continue
                for m in MOD_USAGE_RE.finditer(text):
                    parsed = _extract_mod_call(m)
                    if parsed:
                        record(*parsed)

    # Propagate event->decision links for decision-linked events
    ev_to_decs: Dict[str, List[str]] = {}
    for d in decisions:
        if d.get("is_debug"):
            continue
        for eid in d.get("all_linked_events", []):
            ev_to_decs.setdefault(eid, []).append(d["id"])

    for mid, eids in ev_sources.items():
        for eid in eids:
            for did in ev_to_decs.get(eid, []):
                lst = dec_sources.setdefault(mid, [])
                if did not in lst and len(lst) < 10:
                    lst.append(did)

    return scopes_by_mod, dec_sources, ev_sources, permanent_mods, timed_durations


def _infer_polarity(icon_name: str) -> str:
    low = (icon_name or "").lower()
    if "positive" in low:
        return "positive"
    if "negative" in low:
        return "negative"
    if "mixed" in low:
        return "mixed"
    return "neutral"


def extract_modifiers_module(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    decisions: List[Dict[str, Any]],
    mod_dirs: Optional[List[Path]] = None,
    assets: Optional[AssetExporter] = None,
) -> Dict[str, Any]:
    roots = [game_dir] + (mod_dirs or [])
    scopes_by_mod, dec_sources, ev_sources, permanent_mods, timed_durations = _scan_modifier_usages(
        game_dir, decisions, mod_dirs
    )

    mods_map: Dict[str, Dict[str, Any]] = {}

    for root in roots:
        folder = root / "common" / "modifiers"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            rel = str(p.relative_to(root)).replace("\\", "/")
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            ast = parse_text(text)
            lvars = resolve_local_vars(ast)
            low_rel = rel.lower()

            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                mid = child.key

                name_zh, name_en = loc.get_pair(mid)
                desc_zh, desc_en = loc.get_pair(f"{mid}_desc")
                if desc_zh == f"{mid}_desc":
                    desc_zh, desc_en = "", ""

                stats = extract_modifiers_from_block(child, loc, scripts, lvars)
                # Filter out `stacking` / `hide_effects` noise if present
                stats = [s for s in stats if not s.startswith(("stacking：", "hide_effects：", "scale："))]

                icon_name = (child.get_str("icon") or "").strip('"')
                polarity = _infer_polarity(icon_name)
                image_url = None
                if assets and icon_name:
                    ic_path = icon_name if icon_name.startswith("gfx/") else f"gfx/interface/icons/modifiers/{icon_name}.dds"
                    image_url = assets.export_dds(ic_path, "modifiers", max_size=(48, 48), slug=icon_name)

                # Determine scopes (from actual script usage, fallback to file/id hints)
                raw_scopes = set(scopes_by_mod.get(mid, set()))
                if not raw_scopes:
                    if "dynasty" in mid or "dynasty" in low_rel:
                        raw_scopes.add("dynasty")
                    elif "house" in mid or "house" in low_rel:
                        raw_scopes.add("house")
                    elif "county" in mid or "county" in low_rel:
                        raw_scopes.add("county")
                    elif "province" in mid or "province" in low_rel:
                        raw_scopes.add("province")
                    else:
                        raw_scopes.add("character")

                scope_order = ["dynasty", "house", "character", "county", "province"]
                sorted_scopes = [s for s in scope_order if s in raw_scopes]
                scopes_zh = [SCOPE_ZH[s] for s in sorted_scopes]

                s_decs = dec_sources.get(mid, [])
                s_evs = ev_sources.get(mid, [])
                is_perm = mid in permanent_mods
                durs = sorted(timed_durations.get(mid, set()))

                mods_map[mid] = {
                    "id": mid,
                    "source_file": rel,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "icon": icon_name,
                    "polarity": polarity,
                    "image_url": image_url,
                    "stats": stats,
                    "scopes": sorted_scopes,
                    "scopes_zh": scopes_zh,
                    "is_permanent": is_perm,
                    "durations": durs,
                    "source_decisions": s_decs,
                    "source_events": s_evs,
                    "raw_script": child.raw_slice(text).strip(),
                }

    # Sort: permanent + decision-granted + dynasty/house + rich modifiers first!
    mods_list = sorted(
        mods_map.values(),
        key=lambda m: (
            -(1 if m["is_permanent"] else 0),
            -(1 if m["source_decisions"] else 0),
            -(1 if ("dynasty" in m["scopes"] or "house" in m["scopes"]) else 0),
            -len(m["stats"]),
            m["name_zh"],
        ),
    )

    scope_counts: Dict[str, int] = {}
    perm_count = 0
    for m in mods_list:
        if m["is_permanent"]:
            perm_count += 1
        for sz in m["scopes_zh"]:
            scope_counts[sz] = scope_counts.get(sz, 0) + 1

    return {
        "modifiers": mods_list,
        "permanent_count": perm_count,
        "scopes": [
            {"name": SCOPE_ZH[s], "count": scope_counts.get(SCOPE_ZH[s], 0)}
            for s in ["character", "house", "dynasty", "county", "province"]
            if scope_counts.get(SCOPE_ZH[s], 0) > 0
        ],
    }

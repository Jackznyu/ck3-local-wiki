"""Main build pipeline: parse local CK3 files -> emit structured JSON for the Local Wiki."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

from ck3_parser.assets import AssetExporter
from ck3_parser.diff_tracker import update_snapshots_and_diff
from ck3_parser.economy_sentinel import update_economy_sentinel_and_logs
from ck3_parser.extract_buildings import extract_buildings_module
from ck3_parser.extract_cultures import extract_culture_module
from ck3_parser.extract_decisions import WIKI_TOPICS, extract_decision_groups, extract_decisions
from ck3_parser.extract_events import EventIndex, export_all_events_sharded, extract_linked_events
from ck3_parser.extract_legacies import extract_legacies_module
from ck3_parser.extract_maa import extract_maa_module
from ck3_parser.extract_modifiers import extract_modifiers_module
from ck3_parser.extract_religions import extract_religion_module
from ck3_parser.extract_stacking import extract_stacking_module
from ck3_parser.extract_traits import extract_traits_module
from ck3_parser.localization import LocalizationStore
from ck3_parser.translator import ScriptRegistry


def read_game_version(launcher_settings_path: Path) -> Tuple[str, str]:
    if launcher_settings_path.exists():
        try:
            data = json.loads(launcher_settings_path.read_text(encoding="utf-8-sig"))
            return (
                str(data.get("version", "Unknown")),
                str(data.get("rawVersion", "Unknown")),
            )
        except Exception:
            pass
    return "Unknown", "Unknown"


def build_wiki(config_path: Path, trigger_source: str = "manual_sync") -> Dict[str, Any]:
    t0 = time.perf_counter()
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    base_dir = config_path.parent

    game_dir = Path(cfg["ck3_game_dir"])
    launcher_path = Path(cfg.get("ck3_launcher_settings", game_dir.parent / "launcher" / "launcher-settings.json"))
    mod_dirs = [Path(p) for p in cfg.get("mods", []) if Path(p).exists()]
    output_dir = (base_dir / cfg.get("output_dir", "../frontend/public/data")).resolve()
    snapshot_dir = (base_dir / cfg.get("snapshot_dir", "./snapshots")).resolve()
    logs_dir = (base_dir / cfg.get("logs_dir", "../logs")).resolve()
    event_chain_max_depth = int(cfg.get("event_chain_max_depth", 4))
    scripted_expand_max_depth = int(cfg.get("scripted_expand_max_depth", 2))

    if not game_dir.exists():
        raise FileNotFoundError(f"CK3 game directory not found: {game_dir}")

    version_display, raw_version = read_game_version(launcher_path)
    print(f"[CK3 Wiki] Detected game version: {version_display}")

    # 1. Localization
    t1 = time.perf_counter()
    loc = LocalizationStore()
    loc.load_directory(game_dir, mod_dirs)
    print(f"[CK3 Wiki] Loaded localization: {len(loc.zh)} simp_chinese keys, {len(loc.en)} english keys ({time.perf_counter() - t1:.2f}s)")

    # 2. Scripted triggers / effects / values
    t2 = time.perf_counter()
    scripts = ScriptRegistry()
    scripts.load(game_dir, mod_dirs)
    print(
        f"[CK3 Wiki] Loaded scripts: {len(scripts.scripted_triggers)} triggers, "
        f"{len(scripts.scripted_effects)} effects, {len(scripts.script_values)} values ({time.perf_counter() - t2:.2f}s)"
    )

    # 3. Asset exporter + Decision groups & Decisions
    t3 = time.perf_counter()
    assets_dir = (output_dir.parent / "assets").resolve()
    assets = AssetExporter(game_dir, assets_dir, mod_dirs)
    groups = extract_decision_groups(game_dir, loc, mod_dirs)
    decisions = extract_decisions(
        game_dir=game_dir,
        loc=loc,
        scripts=scripts,
        groups=groups,
        mod_dirs=mod_dirs,
        max_expand_depth=scripted_expand_max_depth,
        assets=assets,
    )
    print(f"[CK3 Wiki] Extracted {len(decisions)} decisions across {len(groups)} groups ({time.perf_counter() - t3:.2f}s)")

    # 4. Event index & BFS linked events
    t4 = time.perf_counter()
    event_index = EventIndex()
    event_index.scan(game_dir, mod_dirs)
    events_map, decision_closures = extract_linked_events(
        decisions=decisions,
        event_index=event_index,
        loc=loc,
        scripts=scripts,
        max_depth=event_chain_max_depth,
        max_expand_depth=scripted_expand_max_depth,
    )

    # Attach full reachable event chain back onto each decision
    for d in decisions:
        closure = [eid for eid in decision_closures.get(d["id"], []) if eid in events_map]
        d["all_linked_events"] = closure
        d["direct_linked_events"] = [eid for eid in d.get("linked_events", []) if eid in events_map]

    # Compute related decisions graph (for discovering & comparing related decisions!)
    _attach_related_decisions(decisions)

    print(
        f"[CK3 Wiki] Indexed {len(event_index.event_to_file)} total game events, "
        f"extracted {len(events_map)} decision-linked events ({time.perf_counter() - t4:.2f}s)"
    )

    # 5. Extract Phase 2 & Phase 3 modules
    t5 = time.perf_counter()
    culture_data = extract_culture_module(game_dir, loc, scripts, decisions, mod_dirs, assets=assets)
    religion_data = extract_religion_module(game_dir, loc, scripts, decisions, mod_dirs, assets=assets)
    traits_data = extract_traits_module(game_dir, loc, scripts, decisions, mod_dirs, assets=assets)
    maa_data = extract_maa_module(game_dir, loc, scripts, mod_dirs, assets=assets)
    buildings_data = extract_buildings_module(game_dir, loc, scripts, mod_dirs, assets=assets)
    legacies_data = extract_legacies_module(game_dir, loc, scripts, mod_dirs, assets=assets)
    modifiers_data = extract_modifiers_module(game_dir, loc, scripts, decisions, mod_dirs, assets=assets)
    print(
        f"[CK3 Wiki] Extracted {len(culture_data['cultures'])} cultures, "
        f"{len(culture_data['traditions'])} traditions, {len(culture_data['innovations'])} innovations; "
        f"{len(religion_data['faiths'])} faiths, {len(religion_data['tenets'])} tenets, {len(religion_data['holy_sites'])} holy sites; "
        f"{len(traits_data['traits'])} traits; {len(maa_data['maa'])} MAA; "
        f"{len(buildings_data['buildings'])} building lines ({buildings_data['raw_levels_total']} levels); "
        f"{len(legacies_data['tracks'])} legacy tracks ({legacies_data['perks_total']} perks); "
        f"{len(modifiers_data['modifiers'])} modifiers ({time.perf_counter() - t5:.2f}s)"
    )

    # 5.5 Sharded Full Event Library (all ~10,835 events)
    t6 = time.perf_counter()
    output_dir.mkdir(parents=True, exist_ok=True)
    all_events_summary = export_all_events_sharded(event_index, events_map, loc, scripts, output_dir)
    print(
        f"[CK3 Wiki] Exported full event library: {all_events_summary['total']} events across "
        f"{all_events_summary['namespaces_count']} namespace shards ({time.perf_counter() - t6:.2f}s)"
    )
    print(
        f"[CK3 Wiki] Assets exported: {assets.converted_count} new WebP, "
        f"{assets.cached_count} cached, {assets.failed_count} failed"
    )

    # 6. Version snapshot & diff
    changelog = update_snapshots_and_diff(snapshot_dir, version_display, decisions, events_map)

    # Collect unique DLC tags, topics, and event namespaces for frontend filters
    dlc_counts: Dict[str, int] = {}
    group_counts: Dict[str, int] = {}
    topic_counts: Dict[str, int] = {}
    for d in decisions:
        group_counts[d["group_id"]] = group_counts.get(d["group_id"], 0) + 1
        topic_counts[d["topic_id"]] = topic_counts.get(d["topic_id"], 0) + 1
        for tag in d.get("dlc_tags", []):
            dlc_counts[tag] = dlc_counts.get(tag, 0) + 1

    namespace_counts: Dict[str, int] = {}
    for ev in events_map.values():
        ns = ev["namespace"]
        namespace_counts[ns] = namespace_counts.get(ns, 0) + 1

    enriched_groups = [
        {**g, "count": group_counts.get(g["id"], 0)}
        for g in groups
        if group_counts.get(g["id"], 0) > 0
    ]
    enriched_topics = [
        {"id": tid, "name_zh": title, "sort_order": order, "count": topic_counts.get(tid, 0)}
        for tid, title, order in WIKI_TOPICS
        if topic_counts.get(tid, 0) > 0
    ]

    meta = {
        "game_version": version_display,
        "raw_version": raw_version,
        "game_dir": str(game_dir),
        "mods": [str(p) for p in mod_dirs],
        "built_at": datetime.now(timezone.utc).isoformat(),
        "build_seconds": round(time.perf_counter() - t0, 2),
        "stats": {
            "decisions_total": len(decisions),
            "decisions_non_debug": sum(1 for d in decisions if not d["is_debug"]),
            "decisions_with_events": sum(1 for d in decisions if d["all_linked_events"]),
            "linked_events_total": len(events_map),
            "total_game_events_indexed": len(event_index.event_to_file),
            "loc_zh_keys": len(loc.zh),
            "loc_en_keys": len(loc.en),
            "cultures_total": len(culture_data["cultures"]),
            "traditions_total": len(culture_data["traditions"]),
            "innovations_total": len(culture_data["innovations"]),
            "faiths_total": len(religion_data["faiths"]),
            "tenets_total": len(religion_data["tenets"]),
            "holy_sites_total": len(religion_data["holy_sites"]),
            "traits_total": len(traits_data["traits"]),
            "maa_total": len(maa_data["maa"]),
            "buildings_total": len(buildings_data["buildings"]),
            "buildings_levels_total": buildings_data["raw_levels_total"],
            "legacies_tracks_total": len(legacies_data["tracks"]),
            "legacies_perks_total": legacies_data["perks_total"],
            "modifiers_total": len(modifiers_data["modifiers"]),
            "all_events_total": all_events_summary["total"],
        },
        "groups": enriched_groups,
        "topics": enriched_topics,
        "dlc_tags": [
            {"name": k, "count": v}
            for k, v in sorted(dlc_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "event_namespaces": [
            {"name": k, "count": v}
            for k, v in sorted(namespace_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "modules": [
            {"id": "decisions", "name": "决议百科", "status": "active", "count": len(decisions)},
            {"id": "events", "name": "关联事件库", "status": "active", "count": len(events_map)},
            {"id": "all_events", "name": "全量事件库", "status": "active", "count": all_events_summary["total"]},
            {"id": "cultures", "name": "文化 / 传统 / 革新", "status": "active", "count": len(culture_data["cultures"])},
            {"id": "religions", "name": "宗教 / 教义 / 圣地", "status": "active", "count": len(religion_data["faiths"])},
            {"id": "traits", "name": "特质图鉴", "status": "active", "count": len(traits_data["traits"])},
            {"id": "maa", "name": "兵种图鉴", "status": "active", "count": len(maa_data["maa"])},
            {"id": "buildings", "name": "建筑与奇观", "status": "active", "count": len(buildings_data["buildings"])},
            {"id": "legacies", "name": "宗族传承", "status": "active", "count": len(legacies_data["tracks"])},
            {"id": "changelog", "name": "版本变更追踪", "status": "active"},
        ],
    }

    # 7. Write JSON files
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "decisions.json").write_text(json.dumps(decisions, ensure_ascii=False), encoding="utf-8")
    (output_dir / "events.json").write_text(json.dumps(events_map, ensure_ascii=False), encoding="utf-8")
    (output_dir / "cultures.json").write_text(json.dumps(culture_data, ensure_ascii=False), encoding="utf-8")
    (output_dir / "religions.json").write_text(json.dumps(religion_data, ensure_ascii=False), encoding="utf-8")
    (output_dir / "traits.json").write_text(json.dumps(traits_data, ensure_ascii=False), encoding="utf-8")
    (output_dir / "maa.json").write_text(json.dumps(maa_data, ensure_ascii=False), encoding="utf-8")
    (output_dir / "buildings.json").write_text(json.dumps(buildings_data, ensure_ascii=False), encoding="utf-8")
    (output_dir / "legacies.json").write_text(json.dumps(legacies_data, ensure_ascii=False), encoding="utf-8")
    (output_dir / "modifiers.json").write_text(json.dumps(modifiers_data, ensure_ascii=False), encoding="utf-8")
    stacking_data = extract_stacking_module(game_dir, loc, scripts, mod_dirs=mod_dirs)
    (output_dir / "stacking.json").write_text(json.dumps(stacking_data, ensure_ascii=False), encoding="utf-8")
    (output_dir / "changelog.json").write_text(json.dumps(changelog, ensure_ascii=False, indent=2), encoding="utf-8")

    # 8. Economy / Trade / Food / Stacking diff sentinel & persistent logs/
    sentinel = update_economy_sentinel_and_logs(
        snapshot_dir=snapshot_dir,
        logs_dir=logs_dir,
        game_dir=game_dir,
        game_version=version_display,
        stacking_data=stacking_data,
        buildings_data=buildings_data,
        decision_changelog=changelog,
        trigger_source=trigger_source,
    )
    meta["sentinel"] = sentinel
    (output_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    elapsed = time.perf_counter() - t0
    print(
        f"[CK3 Wiki] Sentinel log written to {sentinel['latest_report']} "
        f"(economy_changes={sentinel['economy_changes']}, stacking_changes={sentinel['stacking_changes']})"
    )
    print(f"[CK3 Wiki] Done! Wrote data to {output_dir} in {elapsed:.2f}s.")
    return meta


def _attach_related_decisions(decisions: List[Dict[str, Any]], top_k: int = 8) -> None:
    """Compute top related decisions for each decision with human-readable Chinese relation reasons."""
    ent_weights = {
        "titles": (4, "头衔"),
        "regions": (4, "地区"),
        "cultures": (3, "文化"),
        "faiths": (3, "信仰"),
        "traits": (3, "特质"),
        "modifiers": (3, "修正"),
        "governments": (2, "政体"),
    }

    # Precompute sets for fast O(N^2) scoring (N ~ 580 -> ~0.15s)
    pre = []
    for d in decisions:
        ev_set = set(d.get("all_linked_events", []))
        ns_set = {eid.split(".", 1)[0] for eid in ev_set if "." in eid}
        ents = {k: set(v) for k, v in d.get("entities", {}).items() if v}
        pre.append((d, ev_set, ns_set, ents))

    for i, (da, ev_a, ns_a, ent_a) in enumerate(pre):
        if da.get("is_debug"):
            da["related_decisions"] = []
            continue
        scored = []
        for j, (db, ev_b, ns_b, ent_b) in enumerate(pre):
            if i == j or db.get("is_debug"):
                continue
            score = 0
            reasons: List[str] = []

            shared_ev = ev_a & ev_b
            if shared_ev:
                score += 10 * len(shared_ev)
                reasons.append("共享事件链")
            else:
                shared_ns = ns_a & ns_b
                if shared_ns:
                    score += 3 * min(len(shared_ns), 2)
                    reasons.append("同事件系列")

            if da["source_file"] == db["source_file"]:
                score += 5
                reasons.append("同专题文件")
            elif da["topic_id"] == db["topic_id"]:
                score += 2
                reasons.append(f"同专题")

            for ek, (w, label) in ent_weights.items():
                sa = ent_a.get(ek)
                sb = ent_b.get(ek)
                if sa and sb:
                    common = sorted(sa & sb)
                    if common:
                        score += w * min(len(common), 3)
                        reasons.append(f"同{label}：{common[0]}")

            if score >= 5:
                scored.append((score, db["id"], reasons[:3]))

        scored.sort(key=lambda x: (-x[0], x[1]))
        da["related_decisions"] = [
            {"id": rid, "score": sc, "reasons": rlist}
            for sc, rid, rlist in scored[:top_k]
        ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Build CK3 Local Wiki JSON data from local game files.")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).resolve().parent / "config.json",
        help="Path to config.json",
    )
    args = parser.parse_args()
    build_wiki(args.config)


if __name__ == "__main__":
    main()

"""Version snapshot and incremental diff tracking across CK3 updates."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def _make_snapshot(
    game_version: str,
    decisions: List[Dict[str, Any]],
    events_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "game_version": game_version,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "decisions": {
            d["id"]: {
                "title_zh": d["title_zh"],
                "group_id": d["group_id"],
                "group_name_zh": d["group_name_zh"],
                "content_hash": d["content_hash"],
                "cost_sig": json.dumps(d.get("cost", []), ensure_ascii=False),
                "events_sig": ",".join(d.get("linked_events", [])),
            }
            for d in decisions
        },
        "events": {
            eid: {
                "title_zh": ev["title_zh"],
                "namespace": ev["namespace"],
                "content_hash": ev["content_hash"],
                "options_count": len(ev.get("options", [])),
            }
            for eid, ev in events_map.items()
        },
    }


def _diff_entity_map(
    prev: Dict[str, Dict[str, Any]],
    curr: Dict[str, Dict[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    added = []
    modified = []
    removed = []

    for eid, item in curr.items():
        if eid not in prev:
            added.append({"id": eid, "title_zh": item["title_zh"], "meta": item})
        elif prev[eid].get("content_hash") != item.get("content_hash"):
            reasons = []
            if prev[eid].get("title_zh") != item.get("title_zh"):
                reasons.append("标题变更")
            if prev[eid].get("cost_sig") != item.get("cost_sig"):
                reasons.append("花费变更")
            if prev[eid].get("events_sig") != item.get("events_sig"):
                reasons.append("关联事件变更")
            if prev[eid].get("options_count") != item.get("options_count"):
                reasons.append("选项数量变更")
            if not reasons:
                reasons.append("条件/效果或文本脚本变更")
            modified.append({
                "id": eid,
                "title_zh": item["title_zh"],
                "prev_title_zh": prev[eid].get("title_zh"),
                "reasons": reasons,
                "meta": item,
            })

    for eid, item in prev.items():
        if eid not in curr:
            removed.append({"id": eid, "title_zh": item["title_zh"], "meta": item})

    return {
        "added": sorted(added, key=lambda x: x["id"]),
        "modified": sorted(modified, key=lambda x: x["id"]),
        "removed": sorted(removed, key=lambda x: x["id"]),
    }


def update_snapshots_and_diff(
    snapshot_dir: Path,
    game_version: str,
    decisions: List[Dict[str, Any]],
    events_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Save snapshot for current version and compute diff against the most recent previous snapshot."""
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    safe_ver = "".join(c if c.isalnum() or c in "._-" else "_" for c in game_version).strip("_") or "unknown"
    curr_snap = _make_snapshot(game_version, decisions, events_map)

    existing_files = sorted(
        snapshot_dir.glob("snapshot_*.json"),
        key=lambda p: p.stat().st_mtime,
    )

    prev_snap: Optional[Dict[str, Any]] = None
    # Prefer the latest snapshot with a different version; otherwise compare against latest previous run
    for p in reversed(existing_files):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("game_version") != game_version:
            prev_snap = data
            break
    if prev_snap is None and existing_files:
        try:
            prev_snap = json.loads(existing_files[-1].read_text(encoding="utf-8"))
        except Exception:
            prev_snap = None

    # Persist current snapshot
    snap_path = snapshot_dir / f"snapshot_{safe_ver}.json"
    snap_path.write_text(json.dumps(curr_snap, ensure_ascii=False, indent=2), encoding="utf-8")

    snapshots_meta = []
    for p in sorted(snapshot_dir.glob("snapshot_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            snapshots_meta.append({
                "file": p.name,
                "game_version": d.get("game_version", "unknown"),
                "created_at": d.get("created_at", ""),
                "decisions_count": len(d.get("decisions", {})),
                "events_count": len(d.get("events", {})),
            })
        except Exception:
            continue

    if prev_snap is None:
        return {
            "current_version": game_version,
            "previous_version": None,
            "is_initial_baseline": True,
            "generated_at": curr_snap["created_at"],
            "decisions": {"added": [], "modified": [], "removed": []},
            "events": {"added": [], "modified": [], "removed": []},
            "snapshots": snapshots_meta,
        }

    dec_diff = _diff_entity_map(prev_snap.get("decisions", {}), curr_snap["decisions"])
    ev_diff = _diff_entity_map(prev_snap.get("events", {}), curr_snap["events"])

    return {
        "current_version": game_version,
        "previous_version": prev_snap.get("game_version"),
        "is_initial_baseline": False,
        "generated_at": curr_snap["created_at"],
        "decisions": dec_diff,
        "events": ev_diff,
        "snapshots": snapshots_meta,
    }

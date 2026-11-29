"""Fast CK3 event indexer and BFS linked-event chain extractor."""

from __future__ import annotations

import hashlib
import json
import re
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .clausewitz import Node, parse_text, resolve_local_vars
from .localization import LocalizationStore
from .translator import (
    ScriptRegistry,
    TranslationContext,
    translate_effect_block,
    translate_trigger_block,
)


# Fast top-level event definition header matcher: `namespace.1234 = {`
EVENT_HEADER_RE = re.compile(r"(?m)^([A-Za-z0-9_]+\.\d+)\s*=\s*\{")

EVENT_TYPE_ZH = {
    "character_event": "角色事件",
    "letter_event": "信件事件",
    "activity_event": "活动事件",
    "court_event": "宫廷事件",
    "fullscreen_event": "全屏剧情事件",
    "duel_event": "决斗事件",
    "story_cycle": "故事线事件",
    "empty": "空/后台事件",
}


class EventIndex:
    """Fast scan of `events/` mapping event_id -> file path (only parses needed files)."""

    def __init__(self) -> None:
        self.event_to_file: Dict[str, Tuple[Path, str]] = {}
        self._parsed_cache: Dict[Path, Tuple[str, Node, Dict[str, str]]] = {}

    def scan(self, game_dir: Path, mod_dirs: Optional[List[Path]] = None) -> None:
        roots = [game_dir] + (mod_dirs or [])
        for root in roots:
            ev_root = root / "events"
            if not ev_root.exists():
                continue
            for p in sorted(ev_root.rglob("*.txt")):
                try:
                    text = p.read_text(encoding="utf-8-sig", errors="replace")
                except OSError:
                    continue
                rel = str(p.relative_to(root)).replace("\\", "/")
                for m in EVENT_HEADER_RE.finditer(text):
                    self.event_to_file[m.group(1)] = (p, rel)

    def get_event_ast(self, event_id: str) -> Optional[Tuple[Node, str, str, Dict[str, str]]]:
        info = self.event_to_file.get(event_id)
        if not info:
            return None
        path, rel = info
        if path not in self._parsed_cache:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            ast = parse_text(text)
            lvars = resolve_local_vars(ast)
            self._parsed_cache[path] = (text, ast, lvars)
        text, ast, lvars = self._parsed_cache[path]
        for child in ast.children:
            if child.key == event_id and child.is_block:
                return child, text, rel, lvars
        return None


def _extract_event_descs(desc_node: Optional[Node], loc: LocalizationStore, ctx: TranslationContext) -> List[Dict[str, Any]]:
    """Extract one or more narrative descriptions (handling triggered_desc / first_valid / random_valid)."""
    if desc_node is None:
        return []
    variants: List[Dict[str, Any]] = []

    def walk(node: Node) -> None:
        if isinstance(node.value, str):
            zh, en = loc.get_pair(node.value)
            variants.append({"key": node.value, "text_zh": zh, "text_en": en, "condition": []})
            return
        if not node.is_block:
            return
        for c in node.children:
            if c.key == "desc":
                walk(c)
            elif c.key == "triggered_desc" and c.is_block:
                trig = translate_trigger_block(c.get("trigger"), ctx)
                d_sub = c.get("desc")
                if d_sub and isinstance(d_sub.value, str):
                    zh, en = loc.get_pair(d_sub.value)
                    variants.append({"key": d_sub.value, "text_zh": zh, "text_en": en, "condition": trig})
                elif d_sub and d_sub.is_block:
                    walk(d_sub)
            elif c.key in ("first_valid", "random_valid") and c.is_block:
                walk(c)

    walk(desc_node)
    # Deduplicate identical keys while preserving order
    dedup: List[Dict[str, Any]] = []
    seen = set()
    for v in variants:
        sig = (v["key"], v["text_zh"])
        if sig not in seen:
            seen.add(sig)
            dedup.append(v)
    return dedup


def _extract_option_name(opt_node: Node, loc: LocalizationStore) -> Tuple[str, str]:
    name_node = opt_node.get("name")
    if name_node is None:
        return "（无选项文本）", ""
    if isinstance(name_node.value, str):
        return loc.get_pair(name_node.value)
    if name_node.is_block:
        # Dynamic option name (`trigger` + `text`)
        texts_zh = []
        texts_en = []
        for c in name_node.children:
            if c.key == "text" and isinstance(c.value, str):
                z, e = loc.get_pair(c.value)
                texts_zh.append(z)
                texts_en.append(e)
        if texts_zh:
            return " / ".join(texts_zh), " / ".join(texts_en)
    return "（动态选项）", ""


def extract_linked_events(
    decisions: List[Dict[str, Any]],
    event_index: EventIndex,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    max_depth: int = 4,
    max_expand_depth: int = 2,
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, List[str]]]:
    """
    BFS from all events triggered by decisions up to `max_depth`.
    Returns:
      - events_map: dict of event_id -> structured event dict
      - decision_event_closures: dict of decision_id -> ordered list of reachable event_ids
    """
    # Map event_id -> set of decision_ids that reach it (directly or indirectly)
    backlinks_direct: Dict[str, List[str]] = {}
    backlinks_all: Dict[str, List[str]] = {}

    queue: deque[Tuple[str, int, str]] = deque()
    decision_closures: Dict[str, List[str]] = {}

    for dec in decisions:
        did = dec["id"]
        decision_closures[did] = []
        for eid in dec.get("linked_events", []):
            backlinks_direct.setdefault(eid, [])
            if did not in backlinks_direct[eid]:
                backlinks_direct[eid].append(did)
            queue.append((eid, 0, did))

    events_map: Dict[str, Dict[str, Any]] = {}
    visited_per_decision: Dict[str, Set[str]] = {}

    while queue:
        eid, depth, origin_dec = queue.popleft()
        dec_seen = visited_per_decision.setdefault(origin_dec, set())
        if eid in dec_seen:
            continue
        dec_seen.add(eid)
        decision_closures[origin_dec].append(eid)

        backlinks_all.setdefault(eid, [])
        if origin_dec not in backlinks_all[eid]:
            backlinks_all[eid].append(origin_dec)

        if eid not in events_map:
            parsed = _parse_single_event(eid, event_index, loc, scripts, max_expand_depth)
            if parsed is None:
                continue
            events_map[eid] = parsed

        if depth < max_depth:
            for nxt_eid in events_map[eid].get("triggered_events", []):
                if nxt_eid not in dec_seen:
                    queue.append((nxt_eid, depth + 1, origin_dec))

    # Attach backlinks to each parsed event
    for eid, ev in events_map.items():
        ev["direct_decisions"] = backlinks_direct.get(eid, [])
        ev["referenced_by_decisions"] = backlinks_all.get(eid, [])

    return events_map, decision_closures


def _parse_single_event(
    event_id: str,
    event_index: EventIndex,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    max_expand_depth: int,
) -> Optional[Dict[str, Any]]:
    found = event_index.get_event_ast(event_id)
    if not found:
        return None
    node, full_text, rel_path, local_vars = found
    raw_script = node.raw_slice(full_text).strip()

    ev_type = node.get_str("type", "character_event") or "character_event"
    is_hidden = node.get_str("hidden") == "yes"
    theme = node.get_str("theme", "") or ""
    namespace = event_id.split(".", 1)[0]

    # Title (or letter opening)
    title_node = node.get("title") or node.get("opening")
    if title_node and isinstance(title_node.value, str):
        title_zh, title_en = loc.get_pair(title_node.value)
    elif title_node and title_node.is_block:
        title_keys: List[str] = []
        for c in title_node.children:
            if c.key == "desc" and isinstance(c.value, str):
                title_keys.append(c.value)
            elif c.is_block:
                dk = c.get_str("desc")
                if dk:
                    title_keys.append(dk)
        if title_keys:
            title_zh, title_en = loc.get_pair(title_keys[0])
        else:
            title_zh, title_en = event_id, event_id
    else:
        title_zh = f"隐藏事件 ({event_id})" if is_hidden else event_id
        title_en = event_id

    ctx = TranslationContext(
        loc=loc,
        scripts=scripts,
        local_vars=local_vars,
        max_expand_depth=max_expand_depth,
    )

    descs = _extract_event_descs(node.get("desc"), loc, ctx)
    trigger = translate_trigger_block(node.get("trigger"), ctx)
    immediate = translate_effect_block(node.get("immediate"), ctx)

    options: List[Dict[str, Any]] = []
    for idx, opt_node in enumerate(node.get_all("option")):
        if not opt_node.is_block:
            continue
        opt_ctx = TranslationContext(
            loc=loc,
            scripts=scripts,
            local_vars=local_vars,
            max_expand_depth=max_expand_depth,
        )
        name_zh, name_en = _extract_option_name(opt_node, loc)
        opt_trigger = translate_trigger_block(opt_node.get("trigger"), opt_ctx)
        flavor_node = opt_node.get("flavor")
        flavor_zh = loc.get(flavor_node.value, "zh") if (flavor_node and isinstance(flavor_node.value, str)) else ""

        # Translate option effects (everything inside option except metadata keys)
        skip_keys = {"name", "trigger", "flavor", "ai_chance", "trait", "skill", "highlight_portrait", "exclusive", "fallback", "show_as_unavailable", "clicksound"}
        fake_block = Node(
            key="option_effect",
            value=[c for c in opt_node.children if c.key not in skip_keys],
        )
        opt_effects = translate_effect_block(fake_block, opt_ctx)
        for te in opt_ctx.referenced_events:
            ctx.add_event(te)

        trait_badge = opt_node.get_str("trait")
        skill_badge = opt_node.get_str("skill")

        options.append({
            "index": idx + 1,
            "name_zh": name_zh,
            "name_en": name_en,
            "flavor_zh": flavor_zh,
            "trait_badge": loc.entity_name(trait_badge, "trait") if trait_badge else None,
            "skill_badge": loc.entity_name(skill_badge) if skill_badge else None,
            "trigger": opt_trigger,
            "effects": opt_effects,
            "triggered_events": list(opt_ctx.referenced_events),
        })

    after = translate_effect_block(node.get("after"), ctx)

    hash_payload = f"{title_zh}|{raw_script}".encode("utf-8", errors="replace")
    content_hash = hashlib.sha256(hash_payload).hexdigest()[:16]

    return {
        "id": event_id,
        "namespace": namespace,
        "source_file": rel_path,
        "type": ev_type,
        "type_zh": EVENT_TYPE_ZH.get(ev_type, ev_type),
        "is_hidden": is_hidden,
        "theme": theme,
        "title_zh": title_zh,
        "title_en": title_en,
        "descs": descs,
        "trigger": trigger,
        "immediate": immediate,
        "options": options,
        "after": after,
        "triggered_events": list(ctx.referenced_events),
        "raw_script": raw_script,
        "content_hash": content_hash,
    }


def export_all_events_sharded(
    event_index: EventIndex,
    linked_events_map: Dict[str, Dict[str, Any]],
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    output_dir: Path,
) -> Dict[str, Any]:
    """Parse ALL indexed game events, write compact search index + per-namespace lazy JSON chunks."""
    # Group event IDs by source file so each file is parsed at most once
    file_to_ids: Dict[Tuple[Path, str], List[str]] = {}
    for eid, path_pair in event_index.event_to_file.items():
        file_to_ids.setdefault(path_pair, []).append(eid)

    ns_buckets: Dict[str, Dict[str, Dict[str, Any]]] = {}
    index_rows: List[Dict[str, Any]] = []
    ns_counts: Dict[str, int] = {}

    for (path, rel), eids in file_to_ids.items():
        # Reuse already-parsed linked events when possible
        missing = [eid for eid in eids if eid not in linked_events_map]
        file_nodes: Dict[str, Node] = {}
        full_text = ""
        lvars: Dict[str, str] = {}
        if missing:
            try:
                full_text = path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            ast = parse_text(full_text)
            lvars = resolve_local_vars(ast)
            for c in ast.children:
                if c.key and "." in c.key and c.is_block:
                    file_nodes[c.key] = c

        for eid in eids:
            if eid in linked_events_map:
                ev = linked_events_map[eid]
            else:
                node = file_nodes.get(eid)
                if node is None:
                    continue
                ev = _parse_event_node(eid, node, full_text, rel, lvars, loc, scripts, max_expand_depth=0)

            ns = ev["namespace"]
            ns_buckets.setdefault(ns, {})[eid] = ev
            ns_counts[ns] = ns_counts.get(ns, 0) + 1
            index_rows.append({
                "id": eid,
                "ns": ns,
                "t_zh": ev["title_zh"],
                "t_en": ev["title_en"],
                "type_zh": ev["type_zh"],
                "hidden": ev["is_hidden"],
                "opts": len(ev["options"]),
                "decs": len(ev.get("referenced_by_decisions", [])),
                "file": ev["source_file"],
            })

    index_rows.sort(key=lambda r: r["id"])

    ns_dir = output_dir / "events_ns"
    ns_dir.mkdir(parents=True, exist_ok=True)
    for ns, bucket in ns_buckets.items():
        safe_ns = "".join(c if c.isalnum() or c in "_-" else "_" for c in ns)
        (ns_dir / f"{safe_ns}.json").write_text(
            json.dumps(bucket, ensure_ascii=False), encoding="utf-8"
        )

    namespaces_meta = [
        {"name": k, "count": v}
        for k, v in sorted(ns_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    index_payload = {
        "total": len(index_rows),
        "namespaces": namespaces_meta,
        "events": index_rows,
    }
    (output_dir / "all_events_index.json").write_text(
        json.dumps(index_payload, ensure_ascii=False), encoding="utf-8"
    )

    return {
        "total": len(index_rows),
        "namespaces_count": len(ns_buckets),
    }


def _parse_event_node(
    event_id: str,
    node: Node,
    full_text: str,
    rel_path: str,
    local_vars: Dict[str, str],
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    max_expand_depth: int,
) -> Dict[str, Any]:
    raw_script = node.raw_slice(full_text).strip()
    ev_type = node.get_str("type", "character_event") or "character_event"
    is_hidden = node.get_str("hidden") == "yes"
    theme = node.get_str("theme", "") or ""
    namespace = event_id.split(".", 1)[0]

    title_node = node.get("title") or node.get("opening")
    if title_node and isinstance(title_node.value, str):
        title_zh, title_en = loc.get_pair(title_node.value)
    elif title_node and title_node.is_block:
        title_keys: List[str] = []
        for c in title_node.children:
            if c.key == "desc" and isinstance(c.value, str):
                title_keys.append(c.value)
            elif c.is_block:
                dk = c.get_str("desc")
                if dk:
                    title_keys.append(dk)
        title_zh, title_en = loc.get_pair(title_keys[0]) if title_keys else (event_id, event_id)
    else:
        title_zh = f"隐藏事件 ({event_id})" if is_hidden else event_id
        title_en = event_id

    ctx = TranslationContext(
        loc=loc,
        scripts=scripts,
        local_vars=local_vars,
        max_expand_depth=max_expand_depth,
    )
    descs = _extract_event_descs(node.get("desc"), loc, ctx)
    trigger = translate_trigger_block(node.get("trigger"), ctx)
    immediate = translate_effect_block(node.get("immediate"), ctx)

    options: List[Dict[str, Any]] = []
    skip_keys = {"name", "trigger", "flavor", "ai_chance", "trait", "skill", "highlight_portrait", "exclusive", "fallback", "show_as_unavailable", "clicksound"}
    for idx, opt_node in enumerate(node.get_all("option")):
        if not opt_node.is_block:
            continue
        opt_ctx = TranslationContext(loc=loc, scripts=scripts, local_vars=local_vars, max_expand_depth=max_expand_depth)
        name_zh, name_en = _extract_option_name(opt_node, loc)
        opt_trigger = translate_trigger_block(opt_node.get("trigger"), opt_ctx)
        flavor_node = opt_node.get("flavor")
        flavor_zh = loc.get(flavor_node.value, "zh") if (flavor_node and isinstance(flavor_node.value, str)) else ""
        fake_block = Node(key="option_effect", value=[c for c in opt_node.children if c.key not in skip_keys])
        opt_effects = translate_effect_block(fake_block, opt_ctx)
        for te in opt_ctx.referenced_events:
            ctx.add_event(te)
        trait_badge = opt_node.get_str("trait")
        skill_badge = opt_node.get_str("skill")
        options.append({
            "index": idx + 1,
            "name_zh": name_zh,
            "name_en": name_en,
            "flavor_zh": flavor_zh,
            "trait_badge": loc.entity_name(trait_badge, "trait") if trait_badge else None,
            "skill_badge": loc.entity_name(skill_badge) if skill_badge else None,
            "trigger": opt_trigger,
            "effects": opt_effects,
            "triggered_events": list(opt_ctx.referenced_events),
        })

    after = translate_effect_block(node.get("after"), ctx)
    hash_payload = f"{title_zh}|{raw_script}".encode("utf-8", errors="replace")
    content_hash = hashlib.sha256(hash_payload).hexdigest()[:16]

    return {
        "id": event_id,
        "namespace": namespace,
        "source_file": rel_path,
        "type": ev_type,
        "type_zh": EVENT_TYPE_ZH.get(ev_type, ev_type),
        "is_hidden": is_hidden,
        "theme": theme,
        "title_zh": title_zh,
        "title_en": title_en,
        "descs": descs,
        "trigger": trigger,
        "immediate": immediate,
        "options": options,
        "after": after,
        "triggered_events": list(ctx.referenced_events),
        "direct_decisions": [],
        "referenced_by_decisions": [],
        "raw_script": raw_script,
        "content_hash": content_hash,
    }

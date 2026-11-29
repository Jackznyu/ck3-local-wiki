"""Extract CK3 decision group types and decisions."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .assets import AssetExporter
from .clausewitz import Node, parse_text, resolve_local_vars
from .localization import LocalizationStore
from .translator import (
    DLC_ZH_FALLBACK,
    ScriptRegistry,
    TranslationContext,
    translate_effect_block,
    translate_trigger_block,
)


FILE_DLC_HINTS = {
    "ep1": "皇家宫廷 (EP1)",
    "ep2": "锦标赛与巡游 (EP2)",
    "ep3": "权力之路 (EP3)",
    "ep4": "溥天之下 (EP4)",
    "tgp": "溥天之下 (EP4)",
    "east_asia": "溥天之下 (EP4)",
    "japan": "溥天之下 (EP4)",
    "fp1": "北方领主 (FP1)",
    "fp2": "伊比利亚的命运 (FP2)",
    "fp3": "波斯的遗产 (FP3)",
    "bp1": "挚友与宿敌 (BP1)",
    "bp2": "监护与教养 (BP2)",
    "bp_2": "监护与教养 (BP2)",
    "bp3": "游历贵族 (BP3)",
    "ce1": "亡者传奇 (CE1)",
    "mpo": "草原可汗 (MPO)",
    "nomad": "草原可汗 (MPO)",
    "ach": "加冕礼 (ACH)",
    "gdp": "共和国与商人 (GDP)",
    "pam": "教廷与神圣敕令 (PAM)",
}

WIKI_TOPICS = [
    ("major_general", "重要决议 · 通用与建国", 100),
    ("east_asia", "东亚 · 中原王朝、日本与东南亚", 95),
    ("roman_byzantine", "罗马帝国与拜占庭", 90),
    ("europe_major", "欧洲重大决议（不列颠 / 中欧 / 东欧 / 北欧）", 85),
    ("iberia_north_africa", "伊比利亚与北非", 80),
    ("middle_east_persia", "中东、波斯与伊斯兰/拜火教", 75),
    ("steppe_central_asia", "草原游牧、中亚与蒙古", 70),
    ("south_asia", "南亚与印度", 65),
    ("religion_papacy", "宗教、圣地、骑士团与教廷", 60),
    ("republic_merchant", "共和国、商业与归尔甫/吉伯林派", 55),
    ("admin_laamp", "行政帝国、无地冒险者与故事线", 50),
    ("oaths_legends", "加冕誓言与亡者传奇", 45),
    ("realm_court_life", "领地、家族、文化、宫廷与生活方式", 40),
    ("minor_misc", "普通与日常决议", 20),
    ("debug_test", "调试与测试决议", -10),
]

TOPIC_MAP = {tid: (title, order) for tid, title, order in WIKI_TOPICS}


def _classify_topic(rel_path: str, group_id: str, is_debug: bool) -> Tuple[str, str]:
    if is_debug:
        return "debug_test", TOPIC_MAP["debug_test"][0]
    p = rel_path.lower().replace("\\", "/")

    if any(k in p for k in ("east_asia", "japan", "tgp_china", "tgp_dynastic_cycle", "tgp_east_asia", "tgp_japan", "tgp_korea", "tgp_silk_road", "tgp_tribute", "tgp_culture", "tgp_tenet")):
        return "east_asia", TOPIC_MAP["east_asia"][0]
    if "roman" in p or group_id == "roman":
        return "roman_byzantine", TOPIC_MAP["roman_byzantine"][0]
    if any(k in p for k in ("british_isles", "middle_europe", "east_europe", "fp_1", "fp1_")):
        return "europe_major", TOPIC_MAP["europe_major"][0]
    if any(k in p for k in ("iberia", "fp2_")):
        return "iberia_north_africa", TOPIC_MAP["iberia_north_africa"][0]
    if any(k in p for k in ("middle_east", "fp3_", "fp_3")):
        return "middle_east_persia", TOPIC_MAP["middle_east_persia"][0]
    if any(k in p for k in ("central_asia", "nomad", "mongol", "mpo_", "tgp_steppe")) or group_id in ("nomad_major", "nomad_minor"):
        return "steppe_central_asia", TOPIC_MAP["steppe_central_asia"][0]
    if "south_asia" in p:
        return "south_asia", TOPIC_MAP["south_asia"][0]
    if any(k in p for k in ("religious", "holy_site", "holy_order", "clerical_chastity", "/pam/", "pam_")) or group_id == "religious":
        return "religion_papacy", TOPIC_MAP["religion_papacy"][0]
    if "/gdp/" in p or group_id in ("merchant_major", "republic", "republic_decree", "trade", "guelph_ghibelline"):
        return "republic_merchant", TOPIC_MAP["republic_merchant"][0]
    if any(k in p for k in ("ep3_", "ep_3/")) or group_id in ("admin", "adventurer", "adventurer_minor", "story_cycle_hasan"):
        return "admin_laamp", TOPIC_MAP["admin_laamp"][0]
    if any(k in p for k in ("ach_oath", "ce1_", "ce_1/")) or group_id == "oaths":
        return "oaths_legends", TOPIC_MAP["oaths_legends"][0]
    if "80_major_decisions.txt" in p or group_id == "major":
        return "major_general", TOPIC_MAP["major_general"][0]
    if any(k in p for k in ("unity", "cultural_tradition", "culture_conversion", "lifestyle", "trait", "dynasty", "artifact", "diarchy", "court", "activity", "ep1", "ep_1", "ep2", "ep_2", "bp_2", "bp3")):
        return "realm_court_life", TOPIC_MAP["realm_court_life"][0]
    return "minor_misc", TOPIC_MAP["minor_misc"][0]

COST_KEYS = {
    "gold": "金钱",
    "prestige": "威望",
    "piety": "虔诚",
    "renown": "宗族威望",
    "influence": "影响力",
    "merit": "功绩",
    "herd": "畜群",
    "provisions": "补给",
    "treasury": "国库",
    "barter_goods": "易货商品",
}


def extract_decision_groups(
    game_dir: Path,
    loc: LocalizationStore,
    mod_dirs: Optional[List[Path]] = None,
) -> List[Dict[str, Any]]:
    roots = [game_dir] + (mod_dirs or [])
    groups: Dict[str, Dict[str, Any]] = {}

    for root in roots:
        folder = root / "common" / "decision_group_types"
        if not folder.exists():
            continue
        for p in sorted(folder.rglob("*.txt")):
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            ast = parse_text(text)
            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue
                gid = child.key
                sort_order = int(child.get_str("sort_order", "0") or "0")
                important = child.get_str("important_decision_group") == "yes"
                loc_key = f"decision_group_type_{gid}"
                name_zh, name_en = loc.get_pair(loc_key)
                groups[gid] = {
                    "id": gid,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "sort_order": sort_order,
                    "important": important,
                }

    if "decisions" not in groups:
        groups["decisions"] = {
            "id": "decisions",
            "name_zh": "决议",
            "name_en": "Decisions",
            "sort_order": 10,
            "important": False,
        }

    return sorted(groups.values(), key=lambda g: -g["sort_order"])


def _extract_dynamic_text(node: Optional[Node], default_key: str, loc: LocalizationStore) -> Tuple[str, str]:
    """Extract (zh, en) for fields that can be a loc key OR a dynamic `first_valid` block."""
    if node is None:
        return loc.get_pair(default_key)
    if isinstance(node.value, str):
        return loc.get_pair(node.value)
    if node.is_block:
        # Collect first desc / triggered_desc key
        keys: List[str] = []
        _gather_desc_keys(node, keys)
        if keys:
            zh_parts = []
            en_parts = []
            seen = set()
            for k in keys:
                if k in seen:
                    continue
                seen.add(k)
                z, e = loc.get_pair(k)
                if z and z != k:
                    zh_parts.append(z)
                    en_parts.append(e)
            if zh_parts:
                return "\n---\n".join(zh_parts[:4]), "\n---\n".join(en_parts[:4])
    return loc.get_pair(default_key)


def _gather_desc_keys(block: Node, out: List[str]) -> None:
    for c in block.children:
        if c.key == "desc" and isinstance(c.value, str):
            out.append(c.value)
        elif c.is_block:
            _gather_desc_keys(c, out)


def _extract_cost(block: Optional[Node], ctx: TranslationContext) -> List[Dict[str, str]]:
    if block is None or not block.is_block:
        return []
    costs: List[Dict[str, str]] = []
    for c in block.children:
        if c.key in COST_KEYS:
            if isinstance(c.value, str):
                val = ctx.resolve_val(c.value)
                if val in ctx.scripts.script_values:
                    val = f"{ctx.scripts.script_values[val]} ({val})"
                costs.append({"resource": c.key, "label": COST_KEYS[c.key], "amount": val})
            elif c.is_block:
                # Dynamic formula block (e.g., `gold = { value = ... }`)
                v = c.get_str("value")
                disp = ctx.resolve_val(v) if v else "动态计算"
                costs.append({"resource": c.key, "label": COST_KEYS[c.key], "amount": disp})
    return costs


def _extract_cooldown(block: Optional[Node], ctx: TranslationContext) -> Optional[str]:
    if block is None or not block.is_block:
        return None
    parts = []
    for unit, label in (("years", "年"), ("months", "个月"), ("days", "天"), ("weeks", "周")):
        v = block.get_str(unit)
        if v:
            parts.append(f"{ctx.resolve_val(v)}{label}")
    return " ".join(parts) if parts else None


def _extract_widget_items(decision_node: Node, loc: LocalizationStore) -> List[Dict[str, Any]]:
    widget = decision_node.get("widget")
    if widget is None or not widget.is_block:
        return []
    items: List[Dict[str, Any]] = []
    for c in widget.children:
        if c.key == "item" and c.is_block:
            val_id = c.get_str("value", "")
            loc_key = c.get_str("localization") or val_id or ""
            name_zh, name_en = loc.get_pair(loc_key) if loc_key else ("", "")
            desc_key = f"{loc_key}_desc"
            desc_zh = loc.get(desc_key, "zh", default="") if loc.has_key(desc_key) else ""
            items.append({
                "id": val_id,
                "name_zh": name_zh,
                "name_en": name_en,
                "desc_zh": desc_zh,
                "is_default": c.get_str("is_default") == "yes",
            })
    return items


def _infer_dlc_tags(rel_path: str, ctx: TranslationContext) -> List[str]:
    tags: List[str] = []
    for feat in sorted(ctx.referenced_dlcs):
        name = ctx.loc.entity_name(feat, "dlc")
        if name == feat and feat in DLC_ZH_FALLBACK:
            name = DLC_ZH_FALLBACK[feat]
        if name not in tags:
            tags.append(name)

    low_path = rel_path.lower().replace("\\", "/")
    for token, label in FILE_DLC_HINTS.items():
        if re.search(rf"(^|[/_\d]){re.escape(token)}([/_\.]|$)", low_path):
            if label not in tags:
                tags.append(label)

    return tags if tags else ["基础游戏 / 通用"]


def extract_decisions(
    game_dir: Path,
    loc: LocalizationStore,
    scripts: ScriptRegistry,
    groups: List[Dict[str, Any]],
    mod_dirs: Optional[List[Path]] = None,
    max_expand_depth: int = 2,
    assets: Optional[AssetExporter] = None,
) -> List[Dict[str, Any]]:
    group_map = {g["id"]: g for g in groups}
    roots: List[Tuple[str, Path]] = [("vanilla", game_dir)]
    for idx, md in enumerate(mod_dirs or []):
        roots.append((f"mod_{idx}_{md.name}", md))

    decisions_by_id: Dict[str, Dict[str, Any]] = {}

    for source_label, root in roots:
        dec_root = root / "common" / "decisions"
        if not dec_root.exists():
            continue

        for file_path in sorted(dec_root.rglob("*.txt")):
            rel_path = str(file_path.relative_to(root)).replace("\\", "/")
            try:
                text = file_path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue

            ast = parse_text(text)
            local_vars = resolve_local_vars(ast)

            for child in ast.children:
                if not child.key or child.key.startswith("@") or not child.is_block:
                    continue

                dec_id = child.key
                raw_script = child.raw_slice(text).strip()

                group_id = child.get_str("decision_group_type")
                if not group_id:
                    group_id = "major" if child.get_str("major") == "yes" else "decisions"
                group_info = group_map.get(group_id, {"id": group_id, "name_zh": group_id, "name_en": group_id, "important": False})

                is_debug = (
                    group_id == "debug"
                    or "test_decision" in rel_path.lower()
                    or dec_id.startswith("debug_")
                    or dec_id.startswith("test_")
                )

                # Localized text fields
                title_zh, title_en = _extract_dynamic_text(child.get("title"), dec_id, loc)
                desc_zh, desc_en = _extract_dynamic_text(child.get("desc"), f"{dec_id}_desc", loc)
                tooltip_zh, tooltip_en = _extract_dynamic_text(
                    child.get("selection_tooltip"), f"{dec_id}_tooltip", loc
                )
                confirm_zh, confirm_en = _extract_dynamic_text(
                    child.get("confirm_text"), f"{dec_id}_confirm", loc
                )
                if confirm_zh == f"{dec_id}_confirm":
                    confirm_zh, confirm_en = "", ""
                if tooltip_zh == f"{dec_id}_tooltip":
                    tooltip_zh, tooltip_en = "", ""
                if desc_zh == f"{dec_id}_desc":
                    desc_zh, desc_en = "", ""

                ctx = TranslationContext(
                    loc=loc,
                    scripts=scripts,
                    local_vars=local_vars,
                    max_expand_depth=max_expand_depth,
                )

                is_shown = translate_trigger_block(child.get("is_shown"), ctx)
                is_valid = translate_trigger_block(child.get("is_valid"), ctx)
                is_valid_failures = translate_trigger_block(child.get("is_valid_showing_failures_only"), ctx)
                effect = translate_effect_block(child.get("effect"), ctx)
                cost = _extract_cost(child.get("cost"), ctx)
                min_cost = _extract_cost(child.get("minimum_cost"), ctx)
                cooldown = _extract_cooldown(child.get("cooldown"), ctx)
                widget_items = _extract_widget_items(child, loc)

                # Picture reference (first one) + export WebP banner thumbnail
                picture_ref = None
                for pic_node in child.get_all("picture"):
                    if isinstance(pic_node.value, str):
                        picture_ref = pic_node.value
                        break
                    elif pic_node.is_block:
                        ref = pic_node.get_str("reference")
                        if ref:
                            picture_ref = ref
                            break
                image_url = (
                    assets.export_dds(picture_ref, "decisions", max_size=(340, 150))
                    if (assets and picture_ref)
                    else None
                )

                # Approximate numeric cost sum for sorting
                cost_numeric = 0.0
                for ci in cost + min_cost:
                    try:
                        cost_numeric += float(ci["amount"].split()[0])
                    except ValueError:
                        pass

                dlc_tags = _infer_dlc_tags(rel_path, ctx)
                topic_id, topic_zh = _classify_topic(rel_path, group_id, is_debug)

                # Compute deterministic content hash for update diffs
                hash_payload = f"{title_zh}|{desc_zh}|{raw_script}".encode("utf-8", errors="replace")
                content_hash = hashlib.sha256(hash_payload).hexdigest()[:16]

                decisions_by_id[dec_id] = {
                    "id": dec_id,
                    "source": source_label,
                    "source_file": rel_path,
                    "topic_id": topic_id,
                    "topic_zh": topic_zh,
                    "group_id": group_id,
                    "group_name_zh": group_info["name_zh"],
                    "group_name_en": group_info["name_en"],
                    "is_major": bool(group_info.get("important")) or group_id in ("major", "nomad_major", "merchant_major", "oaths", "roman"),
                    "is_invisible": child.get_str("is_invisible") == "yes",
                    "is_debug": is_debug,
                    "sort_order": int(child.get_str("sort_order", "0") or "0") if (child.get_str("sort_order", "0") or "0").lstrip("-").isdigit() else 0,
                    "title_zh": title_zh,
                    "title_en": title_en,
                    "desc_zh": desc_zh,
                    "desc_en": desc_en,
                    "tooltip_zh": tooltip_zh,
                    "tooltip_en": tooltip_en,
                    "confirm_zh": confirm_zh,
                    "cost": cost,
                    "minimum_cost": min_cost,
                    "cost_numeric": round(cost_numeric, 1),
                    "cooldown": cooldown,
                    "widget_items": widget_items,
                    "is_shown": is_shown,
                    "is_valid": is_valid,
                    "is_valid_showing_failures_only": is_valid_failures,
                    "effect": effect,
                    "linked_events": list(ctx.referenced_events),
                    "dlc_tags": dlc_tags,
                    "entities": {k: sorted(v) for k, v in ctx.referenced_entities.items() if v},
                    "picture_ref": picture_ref,
                    "image_url": image_url,
                    "raw_script": raw_script,
                    "content_hash": content_hash,
                }

    # Sort: major/group sort_order desc, then sort_order desc, then Chinese title
    group_order = {g["id"]: g["sort_order"] for g in groups}
    result = sorted(
        decisions_by_id.values(),
        key=lambda d: (-group_order.get(d["group_id"], 0), -d["sort_order"], d["title_zh"]),
    )
    return result

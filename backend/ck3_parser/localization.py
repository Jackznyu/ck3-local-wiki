"""CK3 Localization loader and Paradox rich-text formatter."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# Matches:  key:0 "value"   or   key: "value"   (ignoring trailing comments after closing quote)
LOC_LINE_RE = re.compile(r'^\s*([^\s#:]+):\d*\s+"(.*)"\s*(?:#.*)?$')

# Paradox inline tokens
DOLLAR_REF_RE = re.compile(r"\$([A-Za-z0-9_.\-]+)(?:\|[^$]*)?\$")
SELECT_LOC_RE = re.compile(
    r"\[SelectLocalization\(\s*[^,]+?,\s*'([^']*)'\s*,\s*'([^']*)'\s*\)\]"
)
CONCEPT_RE = re.compile(r"\[([A-Za-z0-9_]+)\|([A-Za-z]*[Ee][A-Za-z]*)\]")
CONCEPT_FN_RE = re.compile(r"\[Concept\(\s*'([^']+)'\s*,\s*'([^']+)'\s*\)\|[A-Za-z]*\]")
CUSTOM_CONCEPT_RE = re.compile(r"\[([A-Za-z0-9_]+)\|([A-Za-z]+)\]")
GET_TITLE_RE = re.compile(r"\[GetTitleByKey\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_TRAIT_RE = re.compile(r"\[GetTrait\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_FAITH_RE = re.compile(r"\[GetFaithByKey\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_CULTURE_RE = re.compile(r"\[GetCultureByKey\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_HERITAGE_RE = re.compile(r"\[GetCulturePillar\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_DECISION_RE = re.compile(r"\[GetDecisionWithKey\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_GOV_RE = re.compile(r"\[GetGovernment\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_BUILDING_RE = re.compile(r"\[GetBuilding\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_INNOVATION_RE = re.compile(r"\[GetCultureInnovationType\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_TRADITION_RE = re.compile(r"\[GetCultureTradition\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_REGION_RE = re.compile(r"\[GetGeographicalRegion\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_NICKNAME_RE = re.compile(r"\[GetNickname\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_MODIFIER_RE = re.compile(r"\[GetModifier\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_RELIGION_RE = re.compile(r"\[GetReligionByKey\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_ACTIVITY_RE = re.compile(r"\[GetActivityType\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_STRUGGLE_RE = re.compile(r"\[GetStruggle\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_SITUATION_RE = re.compile(r"\[GetSituation\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_SCHEME_RE = re.compile(r"\[GetScheme\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_DISTRICT_RE = re.compile(r"\[GetDistrictType\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_TRADE_GOOD_RE = re.compile(r"\[GetTradeGoodType\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_DOCTRINE_RE = re.compile(r"\[GetFaithDoctrine\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_TENET_RE = re.compile(r"\[GetTenetType\(\s*'([^']+)'\s*\)\.[^\]|]+(?:\|[^\]]*)?\]")
GET_SCRIPT_VALUE_RE = re.compile(r"\[EmptyScope\.ScriptValue\(\s*'([^']+)'\s*\)\|?[^\]]*\]")

# Remaining bracket expressions like [ROOT.Char.GetTitledFirstName]
BRACKET_EXPR_RE = re.compile(r"\[([^\[\]]+)\]")

# Icon tags like @gold_icon!
ICON_MAP = {
    "gold_icon": "💰金钱",
    "prestige_icon": "👑威望",
    "piety_icon": "✝️虔诚",
    "renown_icon": "🏛️宗族威望",
    "stress_icon": "💢压力",
    "dread_icon": "💀恐惧",
    "provisions_icon": "🎒补给",
    "herd_icon": "🐎畜群",
    "influence_icon": "📜影响力",
    "merit_icon": "🎖️功绩",
    "legitimacy_icon": "⚖️正统性",
    "barter_goods_icon": "📦易货商品",
    "treasury_icon": "🏦国库",
    "warning_icon": "⚠️",
    "check_icon": "✓",
    "cross_icon": "✗",
    "soldier_icon": "⚔️士兵",
    "knight_icon": "🛡️骑士",
    "county_control_icon": "🏰控制度",
    "development_icon": "📈发展度",
    "opinion_icon": "💬好感",
    "martial_icon": "⚔️军事",
    "diplomacy_icon": "🕊️外交",
    "stewardship_icon": "🪙管理",
    "intrigue_icon": "🗡️谋略",
    "learning_icon": "📚学识",
    "prowess_icon": "💪勇武",
}
ICON_RE = re.compile(r"@([A-Za-z0-9_]+)!")

# Paradox formatting tags: #P, #N, #V, #E, #T, #X, #EMP, #bold, #high, #low, #weak, #I, #S, #L, #G, #R, #Y, #B, #W, #!
COLOR_TAG_RE = re.compile(r"#(?:!|[A-Za-z0-9_;]+(?:\s|$))")


def _friendly_scope_placeholder(expr: str) -> str:
    """Turn a runtime scope expression like ROOT.Char.GetFirstName into a readable Chinese token."""
    e = expr.strip()
    low = e.lower()

    if "getherhis" in low or "gethisher" in low:
        return "其"
    if "getshehe" in low or "getheshe" in low:
        return "其"
    if "getherhim" in low or "gethimher" in low:
        return "其"
    if "getherselfhimself" in low:
        return "自己"
    if "getwomanman" in low:
        return "此人"
    if "getwifehusband" in low or "spouse" in low:
        return "{配偶}"
    if "getmotherfather" in low:
        return "{父母}"
    if "getdaughter" in low or "getson" in low or "child" in low:
        return "{子女}"
    if "liege" in low:
        return "{领主}"
    if "vassal" in low:
        return "{封臣}"
    if "founder" in low:
        return "{建立者}"
    if "actor" in low:
        return "{发起者}"
    if "recipient" in low:
        return "{目标角色}"
    if "capital" in low:
        return "{首都}"
    if "primarytitle" in low or "highestheldtitle" in low:
        return "{主头衔}"
    if "getfaith" in low or "faith" in low:
        return "{信仰}"
    if "getculture" in low or "culture" in low:
        return "{文化}"
    if "gethouse" in low or "house" in low:
        return "{家族}"
    if "getdynasty" in low or "dynasty" in low:
        return "{宗族}"
    if "getrealm" in low or "realm" in low:
        return "{领地}"
    if "gettitle" in low or "title" in low:
        return "{头衔}"
    if "root" in low:
        if "name" in low or "title" in low or "char" in low:
            return "{主角}"
    if "scriptvalue" in low or "makevalue" in low or "getvalue" in low:
        return "{数值}"
    # Fallback: shorten to last meaningful segment
    parts = [p for p in re.split(r"[.\s()]+", e) if p]
    if parts:
        short = parts[0]
        if len(short) <= 18:
            return f"{{{short}}}"
    return "{动态文本}"


class LocalizationStore:
    """Loads and resolves CK3 localization strings with simp_chinese primary and english fallback."""

    def __init__(self) -> None:
        self.zh: Dict[str, str] = {}
        self.en: Dict[str, str] = {}

    def load_directory(self, game_dir: Path, mod_dirs: Optional[List[Path]] = None) -> None:
        roots = [game_dir]
        if mod_dirs:
            roots.extend(mod_dirs)

        for root in roots:
            loc_root = root / "localization"
            if not loc_root.exists():
                continue
            self._load_lang_folder(loc_root / "english", self.en)
            self._load_lang_folder(loc_root / "simp_chinese", self.zh)
            # Some mods put replace files under localization/replace/simp_chinese
            self._load_lang_folder(loc_root / "replace" / "english", self.en)
            self._load_lang_folder(loc_root / "replace" / "simp_chinese", self.zh)

    def _load_lang_folder(self, folder: Path, target: Dict[str, str]) -> None:
        if not folder.exists():
            return
        # Load normal files first, then `replace/` subfolder so overrides win
        normal_files: List[Path] = []
        replace_files: List[Path] = []
        for p in sorted(folder.rglob("*.yml")):
            if "replace" in p.parts:
                replace_files.append(p)
            else:
                normal_files.append(p)

        for yml_path in normal_files + replace_files:
            try:
                text = yml_path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            for line in text.splitlines():
                s = line.strip()
                if not s or s.startswith("#") or s.startswith("l_"):
                    continue
                m = LOC_LINE_RE.match(line)
                if m:
                    key, val = m.group(1), m.group(2)
                    # Unescape Paradox escaped quotes and newlines
                    val = val.replace('\\"', '"').replace("\\n", "\n")
                    target[key] = val

    def has_key(self, key: str, lang: str = "zh") -> bool:
        table = self.zh if lang == "zh" else self.en
        return key in table

    def raw(self, key: str, lang: str = "zh") -> Optional[str]:
        if lang == "zh":
            return self.zh.get(key) or self.en.get(key)
        return self.en.get(key) or self.zh.get(key)

    def _lookup_entity_name(self, key: str, lang: str) -> str:
        # Try direct key, then common CK3 prefixes/suffixes
        candidates = [
            key,
            f"trait_{key}",
            f"{key}_name",
            f"building_{key}",
            f"building_type_{key}",
            f"tradition_{key}_name",
            f"innovation_{key}",
            f"game_concept_{key}",
            f"nick_{key}",
        ]
        for cand in candidates:
            val = self.raw(cand, lang)
            if val:
                return self.resolve_text(val, lang=lang, depth=1)
        return key

    def resolve_text(self, text: str, lang: str = "zh", depth: int = 0) -> str:
        """Resolve $refs$, [concept|E], [GetTitleByKey(...)], icons, and strip formatting tags."""
        if not text or depth > 6:
            return text or ""

        out = text

        # 1. Expand $key$ references
        def _replace_dollar(m: re.Match) -> str:
            ref_key = m.group(1)
            val = self.raw(ref_key, lang)
            if val is not None:
                return self.resolve_text(val, lang=lang, depth=depth + 1)
            return ref_key

        out = DOLLAR_REF_RE.sub(_replace_dollar, out)

        # 2. Resolve [SelectLocalization(cond, 'a', 'b')]
        def _replace_select(m: re.Match) -> str:
            a, b = m.group(1), m.group(2)
            ra = self.raw(a, lang) or a
            rb = self.raw(b, lang) or b
            ra = self.resolve_text(ra, lang=lang, depth=depth + 1)
            rb = self.resolve_text(rb, lang=lang, depth=depth + 1)
            if ra == rb:
                return ra
            return f"{ra}/{rb}"

        out = SELECT_LOC_RE.sub(_replace_select, out)

        # 3. Resolve [Concept('key', 'label')|E]
        def _replace_concept_fn(m: re.Match) -> str:
            key, label = m.group(1), m.group(2)
            # In simp_chinese, label is often already Chinese or a loc key
            resolved = self.raw(label, lang)
            if resolved:
                return self.resolve_text(resolved, lang=lang, depth=depth + 1)
            if any("\u4e00" <= ch <= "\u9fff" for ch in label):
                return label
            concept = self.raw(f"game_concept_{key}", lang)
            if concept:
                return self.resolve_text(concept, lang=lang, depth=depth + 1)
            return label

        out = CONCEPT_FN_RE.sub(_replace_concept_fn, out)

        # 4. Resolve [GetTitleByKey('k_france').GetNameNoTier] etc.
        entity_patterns = [
            GET_TITLE_RE,
            GET_TRAIT_RE,
            GET_FAITH_RE,
            GET_CULTURE_RE,
            GET_HERITAGE_RE,
            GET_DECISION_RE,
            GET_GOV_RE,
            GET_BUILDING_RE,
            GET_INNOVATION_RE,
            GET_TRADITION_RE,
            GET_REGION_RE,
            GET_NICKNAME_RE,
            GET_MODIFIER_RE,
            GET_RELIGION_RE,
            GET_ACTIVITY_RE,
            GET_STRUGGLE_RE,
            GET_SITUATION_RE,
            GET_SCHEME_RE,
            GET_DISTRICT_RE,
            GET_TRADE_GOOD_RE,
            GET_DOCTRINE_RE,
            GET_TENET_RE,
        ]
        for pat in entity_patterns:
            out = pat.sub(lambda m: self._lookup_entity_name(m.group(1), lang), out)

        # 5. Resolve [concept|E]
        def _replace_concept(m: re.Match) -> str:
            key = m.group(1)
            for cand in (f"game_concept_{key}", f"game_concept_{key.lower()}", key):
                val = self.raw(cand, lang)
                if val:
                    return self.resolve_text(val, lang=lang, depth=depth + 1)
            return key

        out = CONCEPT_RE.sub(_replace_concept, out)

        # 6. ScriptValue expressions
        out = GET_SCRIPT_VALUE_RE.sub(lambda m: f"{{{m.group(1)}}}", out)

        # 7. Remaining bracket expressions
        def _replace_remaining_bracket(m: re.Match) -> str:
            inner = m.group(1)
            # Check if it's a known concept/loc key directly
            base = inner.split("|")[0].strip()
            if "|" in inner and re.fullmatch(r"[A-Za-z0-9_]+", base):
                val = self.raw(f"game_concept_{base}", lang) or self.raw(base, lang)
                if val:
                    return self.resolve_text(val, lang=lang, depth=depth + 1)
            return _friendly_scope_placeholder(inner)

        out = BRACKET_EXPR_RE.sub(_replace_remaining_bracket, out)

        # 8. Replace icons like @gold_icon!
        out = ICON_RE.sub(lambda m: ICON_MAP.get(m.group(1), ""), out)

        # 9. Strip Paradox color/style tags (#P, #N, #V, #!, etc.)
        out = re.sub(r"#!", "", out)
        out = re.sub(r"#(?:[A-Za-z0-9_;]+)\s*", "", out)

        # 10. Clean whitespace
        out = re.sub(r"[ \t]{2,}", " ", out)
        out = re.sub(r"\n{3,}", "\n\n", out)
        return out.strip()

    def get(self, key: str, lang: str = "zh", default: Optional[str] = None) -> str:
        val = self.raw(key, lang)
        if val is None:
            return default if default is not None else key
        return self.resolve_text(val, lang=lang)

    def get_pair(self, key: str) -> Tuple[str, str]:
        """Return (zh_text, en_text) for a localization key."""
        zh_val = self.zh.get(key)
        en_val = self.en.get(key)
        zh = self.resolve_text(zh_val, lang="zh") if zh_val is not None else (
            self.resolve_text(en_val, lang="en") if en_val is not None else key
        )
        en = self.resolve_text(en_val, lang="en") if en_val is not None else zh
        return zh, en

    def entity_name(self, raw_id: str, kind: Optional[str] = None, lang: str = "zh") -> str:
        """Resolve a game identifier (title, trait, culture, faith, modifier, etc.) to official Chinese name."""
        if not raw_id:
            return ""
        clean = raw_id
        # Strip scope prefixes like title:, trait:, culture:, faith:, flag:, government_type:
        if ":" in clean:
            prefix, rest = clean.split(":", 1)
            kind = kind or prefix
            clean = rest

        candidates: List[str] = []
        if kind == "trait":
            candidates.extend([f"trait_{clean}", clean])
        elif kind == "title":
            candidates.extend([clean, f"{clean}_article"])
        elif kind == "culture":
            candidates.extend([clean, f"{clean}_name"])
        elif kind == "heritage":
            candidates.extend([f"{clean}_name", clean])
        elif kind == "tradition":
            candidates.extend([f"{clean}_name", f"tradition_{clean}_name", clean])
        elif kind == "innovation":
            candidates.extend([clean, f"innovation_{clean}"])
        elif kind == "faith" or kind == "religion":
            candidates.extend([clean, f"{clean}_name"])
        elif kind == "government":
            candidates.extend([clean, f"{clean}_name"])
        elif kind == "region":
            candidates.extend([clean, f"geographical_region_{clean}"])
        elif kind == "dlc":
            candidates.extend([f"DLC_FEATURE_{clean}", f"dlc_feature_{clean}", clean])
        elif kind == "nickname":
            candidates.extend([clean, f"nick_{clean}"])
        elif kind == "building":
            candidates.extend([f"building_{clean}", f"building_type_{clean}", clean])
        elif kind == "modifier":
            candidates.extend([clean])
        else:
            candidates.extend([
                clean,
                f"trait_{clean}",
                f"{clean}_name",
                f"game_concept_{clean}",
            ])

        for cand in candidates:
            val = self.raw(cand, lang)
            if val:
                return self.resolve_text(val, lang=lang)
        return clean

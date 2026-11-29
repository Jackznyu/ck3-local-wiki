import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeft,
  BookMarked,
  Building2,
  Check,
  Compass,
  Crown,
  FileText,
  Flame,
  History,
  Languages,
  Layers,
  Library,
  Link2,
  Moon,
  RefreshCw,
  Scale,
  ScrollText,
  Search,
  Shield,
  Sparkles,
  Sun,
  Swords,
  Terminal,
  Wand2,
  X,
} from 'lucide-react';
import { AllEventsView } from './components/AllEventsView';
import { BuildingsView } from './components/BuildingsView';
import { ChangelogView } from './components/ChangelogView';
import { CompareMatrix } from './components/CompareMatrix';
import { ConsoleDrawer } from './components/ConsoleDrawer';
import { CulturesView } from './components/CulturesView';
import { DecisionDetail } from './components/DecisionDetail';
import { DocsView } from './components/DocsView';
import { EventDetail } from './components/EventDetail';
import { EventsTable } from './components/EventsTable';
import { LegaciesView } from './components/LegaciesView';
import { MaaView } from './components/MaaView';
import { ModifiersView } from './components/ModifiersView';
import { ReligionsView } from './components/ReligionsView';
import { StackingView, type StackingPayload, type WikiJumpTab } from './components/StackingView';
import { TraitsView } from './components/TraitsView';
import { WikiTable, type WikiChapter } from './components/WikiTable';
import { localDocs } from 'virtual:local-docs';
import type { ChangelogData, Decision, LinkedEvent, WikiMeta } from './types';
import type { CulturesPayload, ReligionsPayload, TraitsPayload } from './typesPhase2';
import type {
  AllEventsIndexPayload,
  BuildingsPayload,
  LegaciesPayload,
  MaaPayload,
  ModifiersPayload,
} from './typesPhase3';

type Tab =
  | 'decisions'
  | 'compare'
  | 'events'
  | 'all_events'
  | 'cultures'
  | 'religions'
  | 'traits'
  | 'modifiers'
  | 'maa'
  | 'buildings'
  | 'legacies'
  | 'stacking'
  | 'docs'
  | 'changelog';
type GroupByMode = 'topic' | 'group' | 'dlc';
type DecisionSort = 'default' | 'pinyin' | 'events' | 'cost_desc' | 'cost_asc' | 'related';
type EventSort = 'options' | 'decisions' | 'id' | 'pinyin';
type DrawerItem =
  | { kind: 'decision'; id: string }
  | { kind: 'event'; id: string }
  | { kind: 'raw'; title: string; subtitle: string; raw: string };

const EVENTS_PAGE_SIZE = 100;
const zhCollator = new Intl.Collator('zh-Hans-CN');
const TALL_SKILL_PATH = `${__PROJECT_ROOT__}\\local_skills\\ck3-tall-analyzer\\SKILL.md`;
const TALL_SKILL_PROMPT = `请先阅读本地 Skill：${TALL_SKILL_PATH}\n然后按其中的脚本与评估维度，帮我分析：【填写地区/剧本/偏好，例如：1066 意大利帝国 或 对比波希米亚和奥地利】`;

export default function App() {
  const [meta, setMeta] = useState<WikiMeta | null>(null);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [eventsMap, setEventsMap] = useState<Record<string, LinkedEvent>>({});
  const [changelog, setChangelog] = useState<ChangelogData | null>(null);

  // Lazy-loaded Phase 2 & Phase 3 Wiki datasets
  const [culturesData, setCulturesData] = useState<CulturesPayload | null>(null);
  const [religionsData, setReligionsData] = useState<ReligionsPayload | null>(null);
  const [traitsData, setTraitsData] = useState<TraitsPayload | null>(null);
  const [maaData, setMaaData] = useState<MaaPayload | null>(null);
  const [buildingsData, setBuildingsData] = useState<BuildingsPayload | null>(null);
  const [legaciesData, setLegaciesData] = useState<LegaciesPayload | null>(null);
  const [modifiersData, setModifiersData] = useState<ModifiersPayload | null>(null);
  const [stackingData, setStackingData] = useState<StackingPayload | null>(null);
  const [allEventsIndex, setAllEventsIndex] = useState<AllEventsIndexPayload | null>(null);
  const [loadedNsEvents, setLoadedNsEvents] = useState<Record<string, LinkedEvent>>({});

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // UI preferences
  const [theme, setTheme] = useState<'dark' | 'parchment'>('dark');
  const [showEnglish, setShowEnglish] = useState(true);
  const [toast, setToast] = useState<string | null>(null);
  const [rebuilding, setRebuilding] = useState(false);

  // Active tab & Wiki grouping
  const [activeTab, setActiveTab] = useState<Tab>('decisions');
  const [groupBy, setGroupBy] = useState<GroupByMode>('topic');
  const [decisionSort, setDecisionSort] = useState<DecisionSort>('default');
  const [eventSort, setEventSort] = useState<EventSort>('options');
  const [collapsedChapters, setCollapsedChapters] = useState<Record<string, boolean>>({});

  // Related-Decision Focus mode
  const [focusAnchorId, setFocusAnchorId] = useState<string | null>(null);

  // Side-by-side comparison pinned IDs (up to 4)
  const [compareIds, setCompareIds] = useState<string[]>([]);

  // Right slide-over detail drawer stack & optional CK3 Console Helper drawer
  const [drawerStack, setDrawerStack] = useState<DrawerItem[]>([]);
  const [consoleOpen, setConsoleOpen] = useState(false);
  const [skillCopied, setSkillCopied] = useState(false);

  // Search & Filters
  const [query, setQuery] = useState('');
  const [groupFilter, setGroupFilter] = useState<string>('all');
  const [dlcFilter, setDlcFilter] = useState<string>('all');
  const [hideDebug, setHideDebug] = useState(true);
  const [onlyWithEvents, setOnlyWithEvents] = useState(false);
  const [onlyWithWidgets, setOnlyWithWidgets] = useState(false);

  // Event filters
  const [nsFilter, setNsFilter] = useState<string>('all');
  const [hideHiddenEvents, setHideHiddenEvents] = useState(false);
  const [onlyEventsWithChoices, setOnlyEventsWithChoices] = useState(false);
  const [eventsLimit, setEventsLimit] = useState(EVENTS_PAGE_SIZE);

  const searchInputRef = useRef<HTMLInputElement>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => {
      setToast((prev) => (prev === msg ? null : prev));
    }, 3200);
  }, []);

  const handleCopyTallSkill = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(TALL_SKILL_PROMPT);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = TALL_SKILL_PROMPT;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    setSkillCopied(true);
    showToast('已复制种田分析 Skill 路径与提示词，直接粘贴给 AI 即可');
    window.setTimeout(() => setSkillCopied(false), 2000);
  }, [showToast]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    const bust = `?t=${Date.now()}`;
    try {
      const [metaRes, decRes, evRes, logRes] = await Promise.all([
        fetch(`/data/meta.json${bust}`),
        fetch(`/data/decisions.json${bust}`),
        fetch(`/data/events.json${bust}`),
        fetch(`/data/changelog.json${bust}`),
      ]);
      if (!metaRes.ok || !decRes.ok || !evRes.ok) {
        throw new Error('无法加载本地 Wiki 数据，请先运行 python backend/build_wiki.py');
      }
      const [metaJson, decJson, evJson, logJson] = await Promise.all([
        metaRes.json() as Promise<WikiMeta>,
        decRes.json() as Promise<Decision[]>,
        evRes.json() as Promise<Record<string, LinkedEvent>>,
        logRes.ok ? (logRes.json() as Promise<ChangelogData>) : Promise.resolve(null),
      ]);
      setMeta(metaJson);
      setDecisions(decJson);
      setEventsMap(evJson);
      setChangelog(logJson);
      // Reset lazy caches on rebuild
      setCulturesData(null);
      setReligionsData(null);
      setTraitsData(null);
      setMaaData(null);
      setBuildingsData(null);
      setLegaciesData(null);
      setModifiersData(null);
      setStackingData(null);
      setAllEventsIndex(null);
      setLoadedNsEvents({});
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Lazy-load Phase 2 & Phase 3 datasets on tab activation
  useEffect(() => {
    const bust = `?t=${Date.now()}`;
    if (activeTab === 'cultures' && !culturesData) {
      fetch(`/data/cultures.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setCulturesData(d)).catch(() => {});
    } else if (activeTab === 'religions' && !religionsData) {
      fetch(`/data/religions.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setReligionsData(d)).catch(() => {});
    } else if (activeTab === 'traits' && !traitsData) {
      fetch(`/data/traits.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setTraitsData(d)).catch(() => {});
    } else if (activeTab === 'maa' && !maaData) {
      fetch(`/data/maa.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setMaaData(d)).catch(() => {});
    } else if (activeTab === 'buildings' && !buildingsData) {
      fetch(`/data/buildings.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setBuildingsData(d)).catch(() => {});
    } else if (activeTab === 'legacies' && !legaciesData) {
      fetch(`/data/legacies.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setLegaciesData(d)).catch(() => {});
    } else if (activeTab === 'modifiers' && !modifiersData) {
      fetch(`/data/modifiers.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setModifiersData(d)).catch(() => {});
    } else if (activeTab === 'stacking' && !stackingData) {
      fetch(`/data/stacking.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setStackingData(d)).catch(() => {});
    } else if (activeTab === 'all_events' && !allEventsIndex) {
      fetch(`/data/all_events_index.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setAllEventsIndex(d)).catch(() => {});
    }
  }, [activeTab, culturesData, religionsData, traitsData, maaData, buildingsData, legaciesData, modifiersData, stackingData, allEventsIndex]);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  const ensureDataset = useCallback(
    (kind: 'events' | 'modifiers' | 'cultures' | 'religions' | 'traits' | 'maa' | 'legacies') => {
      const bust = `?t=${Date.now()}`;
      if (kind === 'cultures' && !culturesData) {
        fetch(`/data/cultures.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setCulturesData(d)).catch(() => {});
      } else if (kind === 'religions' && !religionsData) {
        fetch(`/data/religions.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setReligionsData(d)).catch(() => {});
      } else if (kind === 'traits' && !traitsData) {
        fetch(`/data/traits.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setTraitsData(d)).catch(() => {});
      } else if (kind === 'maa' && !maaData) {
        fetch(`/data/maa.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setMaaData(d)).catch(() => {});
      } else if (kind === 'legacies' && !legaciesData) {
        fetch(`/data/legacies.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setLegaciesData(d)).catch(() => {});
      } else if (kind === 'modifiers' && !modifiersData) {
        fetch(`/data/modifiers.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setModifiersData(d)).catch(() => {});
      } else if (kind === 'events' && !allEventsIndex) {
        fetch(`/data/all_events_index.json${bust}`).then((r) => (r.ok ? r.json() : null)).then((d) => d && setAllEventsIndex(d)).catch(() => {});
      }
    },
    [culturesData, religionsData, traitsData, maaData, legaciesData, modifiersData, allEventsIndex]
  );

  // Keyboard shortcuts: `/` focuses search, `Alt+C` toggles Console Helper, `Esc` closes drawers
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey && e.key.toLowerCase() === 'c') {
        e.preventDefault();
        setConsoleOpen((v) => !v);
        return;
      }
      if (e.key === 'Escape') {
        if (drawerStack.length > 0) {
          setDrawerStack([]);
          return;
        }
        if (consoleOpen) {
          setConsoleOpen(false);
          return;
        }
      }
      if (e.key === '/' && document.activeElement?.tagName !== 'INPUT') {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [drawerStack.length, consoleOpen]);

  const decisionsMap = useMemo(() => {
    const m: Record<string, Decision> = {};
    for (const d of decisions) m[d.id] = d;
    return m;
  }, [decisions]);

  const openDecisionDrawer = useCallback(
    (id: string) => {
      if (!decisionsMap[id]) return;
      setDrawerStack((prev) => [...prev, { kind: 'decision', id }]);
    },
    [decisionsMap]
  );

  const allEventsMap = useMemo(
    () => ({ ...loadedNsEvents, ...eventsMap }),
    [loadedNsEvents, eventsMap]
  );

  const openEventDrawer = useCallback(
    async (id: string, nsHint?: string) => {
      if (eventsMap[id] || loadedNsEvents[id]) {
        setDrawerStack((prev) => [...prev, { kind: 'event', id }]);
        return;
      }
      const ns = nsHint || (id.includes('.') ? id.split('.')[0] : '');
      if (!ns) {
        showToast(`事件 ${id} 未在本地索引中找到`);
        return;
      }
      const safeNs = ns.replace(/[^A-Za-z0-9_-]/g, '_');
      try {
        const res = await fetch(`/data/events_ns/${safeNs}.json`);
        if (!res.ok) throw new Error('not found');
        const bucket = (await res.json()) as Record<string, LinkedEvent>;
        setLoadedNsEvents((prev) => ({ ...prev, ...bucket }));
        if (bucket[id]) {
          setDrawerStack((prev) => [...prev, { kind: 'event', id }]);
        } else {
          showToast(`事件 ${id} 未在分片 ${ns} 中找到`);
        }
      } catch {
        showToast(`事件 ${id} 未在当前本地索引中找到`);
      }
    },
    [eventsMap, loadedNsEvents, showToast]
  );

  const openRawDrawer = useCallback((title: string, subtitle: string, raw: string) => {
    setDrawerStack((prev) => [...prev, { kind: 'raw', title, subtitle, raw }]);
  }, []);

  const toggleCompare = useCallback(
    (id: string) => {
      setCompareIds((prev) => {
        if (prev.includes(id)) return prev.filter((x) => x !== id);
        if (prev.length >= 4) {
          showToast('最多同时并排对比 4 个决议，请先移出一个');
          return prev;
        }
        return [...prev, id];
      });
    },
    [showToast]
  );

  const focusRelatedDecisions = useCallback((id: string) => {
    setActiveTab('decisions');
    setFocusAnchorId(id);
    setDrawerStack([]);
    setCollapsedChapters({});
  }, []);

  const handleRebuild = useCallback(async () => {
    setRebuilding(true);
    try {
      const res = await fetch('/api/rebuild', { method: 'POST' });
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || '重建失败');
      await loadData();
      showToast(`已同步最新 CK3 ${data.meta?.game_version ?? ''} 数据！`);
    } catch {
      showToast('未检测到后台服务，请在终端运行 python backend/build_wiki.py 后刷新');
    } finally {
      setRebuilding(false);
    }
  }, [loadData, showToast]);

  const handleCopy = useCallback(
    (text: string, label: string) => {
      navigator.clipboard?.writeText(text);
      showToast(`已复制${label}：${text}`);
    },
    [showToast]
  );

  const switchTab = (tab: Tab) => {
    setActiveTab(tab);
    setQuery('');
    setFocusAnchorId(null);
  };

  // Focus mode relation reasons lookup
  const { focusAnchor, focusReasonsMap } = useMemo(() => {
    if (!focusAnchorId || !decisionsMap[focusAnchorId]) {
      return { focusAnchor: null as Decision | null, focusReasonsMap: {} as Record<string, string[]> };
    }
    const anchor = decisionsMap[focusAnchorId];
    const reasons: Record<string, string[]> = {};
    for (const r of anchor.related_decisions || []) {
      reasons[r.id] = r.reasons;
    }
    return { focusAnchor: anchor, focusReasonsMap: reasons };
  }, [focusAnchorId, decisionsMap]);

  const filteredDecisions = useMemo(() => {
    if (focusAnchor) {
      const ids = [focusAnchor.id, ...(focusAnchor.related_decisions || []).map((r) => r.id)];
      return ids.map((id) => decisionsMap[id]).filter(Boolean);
    }

    const q = query.trim().toLowerCase();
    return decisions.filter((d) => {
      if (hideDebug && d.is_debug) return false;
      if (groupFilter !== 'all' && d.group_id !== groupFilter) return false;
      if (dlcFilter !== 'all' && !d.dlc_tags.includes(dlcFilter)) return false;
      if (onlyWithEvents && d.all_linked_events.length === 0) return false;
      if (onlyWithWidgets && d.widget_items.length === 0) return false;
      if (!q) return true;

      if (
        d.title_zh.toLowerCase().includes(q) ||
        d.title_en.toLowerCase().includes(q) ||
        d.id.toLowerCase().includes(q) ||
        d.desc_zh.toLowerCase().includes(q) ||
        d.tooltip_zh.toLowerCase().includes(q) ||
        d.group_name_zh.toLowerCase().includes(q) ||
        d.topic_zh.toLowerCase().includes(q)
      ) {
        return true;
      }
      for (const vals of Object.values(d.entities || {})) {
        if (vals.some((v) => v.toLowerCase().includes(q))) return true;
      }
      if (d.all_linked_events.some((eid) => eid.toLowerCase().includes(q))) return true;
      return false;
    });
  }, [
    focusAnchor,
    decisionsMap,
    decisions,
    query,
    groupFilter,
    dlcFilter,
    hideDebug,
    onlyWithEvents,
    onlyWithWidgets,
  ]);

  const chapters: WikiChapter[] = useMemo(() => {
    if (focusAnchor) {
      return [
        {
          id: 'related_focus',
          title: `关联决议聚焦：${focusAnchor.title_zh} 及其 ${Math.max(0, filteredDecisions.length - 1)} 个关联决议`,
          items: filteredDecisions,
        },
      ];
    }

    const buckets = new Map<string, { title: string; order: number; items: Decision[] }>();

    if (groupBy === 'topic') {
      const topicOrder = new Map<string, number>((meta?.topics || []).map((t) => [t.id, t.sort_order]));
      for (const d of filteredDecisions) {
        const key = d.topic_id || 'minor_misc';
        const existing = buckets.get(key);
        if (existing) existing.items.push(d);
        else buckets.set(key, { title: d.topic_zh || key, order: topicOrder.get(key) ?? 0, items: [d] });
      }
    } else if (groupBy === 'group') {
      const groupOrder = new Map<string, number>((meta?.groups || []).map((g) => [g.id, g.sort_order]));
      for (const d of filteredDecisions) {
        const key = d.group_id;
        const existing = buckets.get(key);
        if (existing) existing.items.push(d);
        else buckets.set(key, { title: d.group_name_zh, order: groupOrder.get(key) ?? 0, items: [d] });
      }
    } else {
      for (const d of filteredDecisions) {
        const key = d.dlc_tags[0] || '基础游戏 / 通用';
        const existing = buckets.get(key);
        if (existing) existing.items.push(d);
        else buckets.set(key, { title: key, order: key === '基础游戏 / 通用' ? -1 : 10, items: [d] });
      }
    }

    const sortDecisions = (list: Decision[]) => {
      return [...list].sort((a, b) => {
        if (decisionSort === 'pinyin') {
          return zhCollator.compare(a.title_zh, b.title_zh);
        }
        if (decisionSort === 'events') {
          return b.all_linked_events.length - a.all_linked_events.length || zhCollator.compare(a.title_zh, b.title_zh);
        }
        if (decisionSort === 'cost_desc') {
          return (b.cost_numeric ?? 0) - (a.cost_numeric ?? 0) || zhCollator.compare(a.title_zh, b.title_zh);
        }
        if (decisionSort === 'cost_asc') {
          return (a.cost_numeric ?? 0) - (b.cost_numeric ?? 0) || zhCollator.compare(a.title_zh, b.title_zh);
        }
        if (decisionSort === 'related') {
          return (b.related_decisions?.length ?? 0) - (a.related_decisions?.length ?? 0) || zhCollator.compare(a.title_zh, b.title_zh);
        }
        // Default: major first, then sort_order desc, then Pinyin
        if (a.is_major !== b.is_major) return a.is_major ? -1 : 1;
        if (b.sort_order !== a.sort_order) return b.sort_order - a.sort_order;
        return zhCollator.compare(a.title_zh, b.title_zh);
      });
    };

    return Array.from(buckets.entries())
      .sort((a, b) => b[1].order - a[1].order || b[1].items.length - a[1].items.length)
      .map(([id, b]) => ({ id, title: b.title, items: sortDecisions(b.items) }));
  }, [focusAnchor, filteredDecisions, groupBy, decisionSort, meta]);

  const eventsList = useMemo(
    () => Object.values(eventsMap),
    [eventsMap]
  );

  const filteredEvents = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matched = eventsList.filter((ev) => {
      if (nsFilter !== 'all' && ev.namespace !== nsFilter) return false;
      if (hideHiddenEvents && ev.is_hidden) return false;
      if (onlyEventsWithChoices && ev.options.length < 2) return false;
      if (!q) return true;

      if (
        ev.title_zh.toLowerCase().includes(q) ||
        ev.title_en.toLowerCase().includes(q) ||
        ev.id.toLowerCase().includes(q) ||
        ev.namespace.toLowerCase().includes(q)
      ) {
        return true;
      }
      if (ev.descs.some((d) => d.text_zh.toLowerCase().includes(q))) return true;
      if (ev.options.some((o) => o.name_zh.toLowerCase().includes(q))) return true;
      if (ev.referenced_by_decisions.some((did) => decisionsMap[did]?.title_zh.toLowerCase().includes(q))) {
        return true;
      }
      return false;
    });

    return [...matched].sort((a, b) => {
      if (eventSort === 'options') {
        return b.options.length - a.options.length || b.referenced_by_decisions.length - a.referenced_by_decisions.length || a.id.localeCompare(b.id);
      }
      if (eventSort === 'decisions') {
        return b.referenced_by_decisions.length - a.referenced_by_decisions.length || a.id.localeCompare(b.id);
      }
      if (eventSort === 'pinyin') {
        return zhCollator.compare(a.title_zh, b.title_zh);
      }
      return a.id.localeCompare(b.id);
    });
  }, [eventsList, query, nsFilter, hideHiddenEvents, onlyEventsWithChoices, eventSort, decisionsMap]);

  useEffect(() => {
    setEventsLimit(EVENTS_PAGE_SIZE);
  }, [query, nsFilter, hideHiddenEvents, onlyEventsWithChoices]);

  const jumpToChapter = (chapterId: string) => {
    setActiveTab('decisions');
    setCollapsedChapters((prev) => ({ ...prev, [chapterId]: false }));
    window.setTimeout(() => {
      document.getElementById(`chapter-${chapterId}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 30);
  };

  const expandAllChapters = () => setCollapsedChapters({});
  const collapseAllChapters = () => {
    const next: Record<string, boolean> = {};
    for (const ch of chapters) next[ch.id] = true;
    setCollapsedChapters(next);
  };

  const comparedDecisions = useMemo(
    () => compareIds.map((id) => decisionsMap[id]).filter(Boolean),
    [compareIds, decisionsMap]
  );

  const currentDrawer = drawerStack.length > 0 ? drawerStack[drawerStack.length - 1] : null;
  const showSearchTopbar = activeTab !== 'compare' && activeTab !== 'changelog';

  const searchPlaceholder: Record<Tab, string> = {
    decisions: '搜索决议名、ID、文化、信仰、头衔、地区、特质...（按 / 聚焦）',
    events: '搜索决议关联事件标题、ID、剧情、选项或来源决议...（按 / 聚焦）',
    all_events: '搜索全游戏 10,835 个事件的中文/英文标题、ID、命名空间或文件...（按 / 聚焦）',
    cultures: '搜索文化、传承、传统、革新、解锁兵种或修正效果...（按 / 聚焦）',
    religions: '搜索信仰、宗教、教义、圣地名称或加成效果...（按 / 聚焦）',
    traits: '搜索特质中英文名、分类、属性加成或互斥特质...（按 / 聚焦）',
    modifiers: '搜索修正名（如 强大的血脉 / 大器天成 / 众王之族）、效果（如 直辖上限 / 骑士效能 / 发展度）或来源...（按 / 聚焦）',
    maa: '搜索兵种名称、兵种类别、克制关系或地形加成...（按 / 聚焦）',
    buildings: '搜索特殊建筑、奇观、公国建筑、区划建筑或属性加成...（按 / 聚焦）',
    legacies: '搜索宗族传承路线、1~5级名称或修正效果...（按 / 聚焦）',
    stacking: '搜索区划、兵种、传统、教义、特质联动（如 鞍马为家 / 宗教社区 / 重骑兵 / 绿洲 / 建筑家）...（按 / 聚焦）',
    docs: '搜索本地攻略文档标题、分类或正文关键词（如 匈牙利 / 尼特拉 / 种田）...（按 / 聚焦）',
    compare: '',
    changelog: '',
  };

  if (loading) {
    return (
      <div className="empty-state" style={{ height: '100vh' }}>
        <Crown size={36} color="var(--gold)" />
        <div style={{ fontSize: 16, fontWeight: 600 }}>正在加载 CK3 本地中文维基...</div>
      </div>
    );
  }

  if (error || !meta) {
    return (
      <div className="empty-state" style={{ height: '100vh' }}>
        <div style={{ fontSize: 16, color: 'var(--crimson)', fontWeight: 600 }}>数据加载失败</div>
        <div style={{ fontSize: 13 }}>{error}</div>
        <button type="button" className="tool-btn primary" onClick={loadData}>
          重试
        </button>
      </div>
    );
  }

  return (
    <div className="app-shell">
      {/* Left Sidebar */}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-title">
            <Crown size={18} />
            <span>CK3 本地中文维基</span>
          </div>
          <div className="brand-sub">
            <span className="version-pill">{meta.game_version}</span>
          </div>
        </div>

        <div>
          <div className="nav-section-label">百科板块</div>
          <div className="nav-list">
            <button
              type="button"
              className={`nav-item ${activeTab === 'decisions' ? 'active' : ''}`}
              onClick={() => switchTab('decisions')}
            >
              <span className="nav-item-left">
                <BookMarked size={15} />
                <span>决议总表 (Wiki)</span>
              </span>
              <span className="nav-badge">{meta.stats.decisions_non_debug}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'cultures' ? 'active' : ''}`}
              onClick={() => switchTab('cultures')}
            >
              <span className="nav-item-left">
                <Sparkles size={15} />
                <span>文化 / 传统 / 革新</span>
              </span>
              <span className="nav-badge">{meta.stats.cultures_total ?? '—'}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'religions' ? 'active' : ''}`}
              onClick={() => switchTab('religions')}
            >
              <span className="nav-item-left">
                <Flame size={15} />
                <span>宗教 / 教义 / 圣地</span>
              </span>
              <span className="nav-badge">{meta.stats.faiths_total ?? '—'}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'traits' ? 'active' : ''}`}
              onClick={() => switchTab('traits')}
            >
              <span className="nav-item-left">
                <Shield size={15} />
                <span>特质图鉴</span>
              </span>
              <span className="nav-badge">{meta.stats.traits_total ?? '—'}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'modifiers' ? 'active' : ''}`}
              onClick={() => switchTab('modifiers')}
            >
              <span className="nav-item-left">
                <Wand2 size={15} />
                <span>修正百科 (Buff)</span>
              </span>
              <span className="nav-badge">{meta.stats.modifiers_total ?? '—'}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'maa' ? 'active' : ''}`}
              onClick={() => switchTab('maa')}
            >
              <span className="nav-item-left">
                <Swords size={15} />
                <span>兵种图鉴</span>
              </span>
              <span className="nav-badge">{meta.stats.maa_total ?? '—'}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'buildings' ? 'active' : ''}`}
              onClick={() => switchTab('buildings')}
            >
              <span className="nav-item-left">
                <Building2 size={15} />
                <span>建筑与奇观</span>
              </span>
              <span className="nav-badge">{meta.stats.buildings_total ?? '—'}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'legacies' ? 'active' : ''}`}
              onClick={() => switchTab('legacies')}
            >
              <span className="nav-item-left">
                <Crown size={15} />
                <span>宗族传承</span>
              </span>
              <span className="nav-badge">{meta.stats.legacies_tracks_total ?? '—'}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'events' ? 'active' : ''}`}
              onClick={() => switchTab('events')}
            >
              <span className="nav-item-left">
                <ScrollText size={15} />
                <span>决议关联事件</span>
              </span>
              <span className="nav-badge">{meta.stats.linked_events_total}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'all_events' ? 'active' : ''}`}
              onClick={() => switchTab('all_events')}
            >
              <span className="nav-item-left">
                <Library size={15} />
                <span>全量事件检索</span>
              </span>
              <span className="nav-badge">{meta.stats.all_events_total ?? meta.stats.total_game_events_indexed}</span>
            </button>
          </div>
        </div>

        <div>
          <div className="nav-section-label">攻略与工具</div>
          <div className="nav-list">
            <button
              type="button"
              className={`nav-item ${activeTab === 'stacking' ? 'active' : ''}`}
              onClick={() => switchTab('stacking')}
            >
              <span className="nav-item-left">
                <Layers size={15} />
                <span>构筑叠加图鉴</span>
              </span>
              <span className="nav-badge">{stackingData?.stats.total_entries ?? '全量'}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'docs' ? 'active' : ''}`}
              onClick={() => switchTab('docs')}
            >
              <span className="nav-item-left">
                <FileText size={15} />
                <span>攻略文档库</span>
              </span>
              <span className="nav-badge">{localDocs.length}</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'compare' ? 'active' : ''}`}
              onClick={() => setActiveTab('compare')}
            >
              <span className="nav-item-left">
                <Scale size={15} />
                <span>决议并排对比</span>
              </span>
              <span className="nav-badge">{compareIds.length}/4</span>
            </button>

            <button
              type="button"
              className={`nav-item ${activeTab === 'changelog' ? 'active' : ''}`}
              onClick={() => switchTab('changelog')}
            >
              <span className="nav-item-left">
                <History size={15} />
                <span>版本更新追踪</span>
              </span>
              <span className="nav-badge">v{meta.raw_version}</span>
            </button>
          </div>
        </div>

        {/* Sticky Chapter Table of Contents on Decisions tab */}
        {activeTab === 'decisions' && (
          <div className="toc-box">
            <div className="nav-section-label">章节目录（{chapters.length}）</div>
            {chapters.map((ch) => (
              <button
                key={ch.id}
                type="button"
                className="toc-item"
                onClick={() => jumpToChapter(ch.id)}
                title={ch.title}
              >
                <span className="toc-item-label">{ch.title}</span>
                <span className="nav-badge">{ch.items.length}</span>
              </button>
            ))}
          </div>
        )}

        {activeTab !== 'decisions' && <div style={{ flex: 1 }} />}

        <div className="sidebar-footer">
          <div className="tool-row">
            <button
              type="button"
              className="tool-btn"
              onClick={() => setTheme((t) => (t === 'dark' ? 'parchment' : 'dark'))}
            >
              {theme === 'dark' ? <Sun size={13} /> : <Moon size={13} />}
              <span>{theme === 'dark' ? '羊皮纸' : '暗夜'}</span>
            </button>
            <button
              type="button"
              className="tool-btn"
              onClick={() => setShowEnglish((v) => !v)}
            >
              <Languages size={13} />
              <span>{showEnglish ? '中英对照' : '仅中文'}</span>
            </button>
          </div>
          <button
            type="button"
            className={`tool-btn ${consoleOpen ? 'active' : ''}`}
            onClick={() => setConsoleOpen((v) => !v)}
            title="打开/收起右侧控制台命令助手 (Alt+C)"
          >
            <Terminal size={13} />
            <span>控制台助手 (Alt+C)</span>
          </button>
          <button
            type="button"
            className={`tool-btn ${skillCopied ? 'active' : ''}`}
            onClick={handleCopyTallSkill}
            title={`复制本地种田分析 Skill 路径与基础提示词（${TALL_SKILL_PATH}）`}
          >
            {skillCopied ? <Check size={13} /> : <Compass size={13} />}
            <span>{skillCopied ? '已复制 Skill 提示词' : '复制种田分析 Skill'}</span>
          </button>
          <button
            type="button"
            className="tool-btn primary"
            onClick={handleRebuild}
            disabled={rebuilding}
          >
            <RefreshCw size={13} />
            <span>{rebuilding ? '正在同步...' : '同步最新游戏数据'}</span>
          </button>
        </div>
      </aside>

      {/* Main Area */}
      <div className="main-area">
        {showSearchTopbar && (
          <header className="topbar">
            <div className="topbar-row">
              <div className="search-wrap">
                <Search size={15} className="search-icon" />
                <input
                  ref={searchInputRef}
                  type="text"
                  className="search-input"
                  value={query}
                  onChange={(e) => {
                    if (focusAnchorId) setFocusAnchorId(null);
                    setQuery(e.target.value);
                  }}
                  placeholder={searchPlaceholder[activeTab]}
                />
                {query && (
                  <button
                    type="button"
                    className="search-clear"
                    onClick={() => setQuery('')}
                  >
                    <X size={15} />
                  </button>
                )}
              </div>

              {activeTab === 'decisions' && (
                <>
                  <div className="segmented" title="切换 Wiki 章节组织方式">
                    <button
                      type="button"
                      className={groupBy === 'topic' ? 'on' : ''}
                      onClick={() => setGroupBy('topic')}
                    >
                      按地区/专题
                    </button>
                    <button
                      type="button"
                      className={groupBy === 'group' ? 'on' : ''}
                      onClick={() => setGroupBy('group')}
                    >
                      按游戏分组
                    </button>
                    <button
                      type="button"
                      className={groupBy === 'dlc' ? 'on' : ''}
                      onClick={() => setGroupBy('dlc')}
                    >
                      按 DLC
                    </button>
                  </div>

                  <button type="button" className="tool-btn" onClick={expandAllChapters}>
                    全部展开
                  </button>
                  <button type="button" className="tool-btn" onClick={collapseAllChapters}>
                    全部折叠
                  </button>
                </>
              )}

              {activeTab === 'decisions' && (
                <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
                  显示 {filteredDecisions.length} 个决议 · {chapters.length} 个章节
                </div>
              )}
              {activeTab === 'events' && (
                <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
                  显示 {filteredEvents.length} 个关联事件
                </div>
              )}
            </div>

            {activeTab === 'decisions' && !focusAnchor && (
              <div className="topbar-row" style={{ gap: 8 }}>
                <select
                  className="filter-select"
                  value={groupFilter}
                  onChange={(e) => setGroupFilter(e.target.value)}
                >
                  <option value="all">全部游戏分组</option>
                  {meta.groups.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name_zh} ({g.count})
                    </option>
                  ))}
                </select>

                <select
                  className="filter-select"
                  value={dlcFilter}
                  onChange={(e) => setDlcFilter(e.target.value)}
                >
                  <option value="all">全部 DLC / 来源</option>
                  {meta.dlc_tags.map((t) => (
                    <option key={t.name} value={t.name}>
                      {t.name} ({t.count})
                    </option>
                  ))}
                </select>

                <select
                  className="filter-select"
                  value={decisionSort}
                  onChange={(e) => setDecisionSort(e.target.value as DecisionSort)}
                  title="章内排序方式"
                >
                  <option value="default">章内排序：默认（重要性 + 拼音）</option>
                  <option value="pinyin">章内排序：中文拼音 A → Z</option>
                  <option value="events">章内排序：关联事件数多 → 少</option>
                  <option value="related">章内排序：关联决议数多 → 少</option>
                  <option value="cost_desc">章内排序：花费高 → 低</option>
                  <option value="cost_asc">章内排序：花费低 → 高</option>
                </select>

                <button
                  type="button"
                  className={`chip-toggle ${onlyWithEvents ? 'on' : ''}`}
                  onClick={() => setOnlyWithEvents((v) => !v)}
                >
                  仅看含关联事件
                </button>
                <button
                  type="button"
                  className={`chip-toggle ${onlyWithWidgets ? 'on' : ''}`}
                  onClick={() => setOnlyWithWidgets((v) => !v)}
                >
                  仅看含可选项
                </button>
                <button
                  type="button"
                  className={`chip-toggle ${hideDebug ? 'on' : ''}`}
                  onClick={() => setHideDebug((v) => !v)}
                >
                  隐藏调试决议
                </button>
              </div>
            )}

            {activeTab === 'decisions' && focusAnchor && (
              <div className="focus-banner">
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Link2 size={15} color="var(--gold)" />
                  <span>
                    正在聚焦查看 <strong>{focusAnchor.title_zh}</strong> 及其{' '}
                    <strong>{Math.max(0, filteredDecisions.length - 1)}</strong> 个关联决议
                  </span>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    type="button"
                    className="tool-btn primary"
                    onClick={() => {
                      const batch = filteredDecisions.slice(0, 4).map((d) => d.id);
                      setCompareIds(batch);
                      setActiveTab('compare');
                    }}
                  >
                    <Scale size={13} /> 将前 {Math.min(4, filteredDecisions.length)} 个直接并排对比
                  </button>
                  <button
                    type="button"
                    className="tool-btn"
                    onClick={() => setFocusAnchorId(null)}
                  >
                    <X size={13} /> 退出聚焦返回全表
                  </button>
                </div>
              </div>
            )}

            {activeTab === 'events' && (
              <div className="topbar-row" style={{ gap: 8 }}>
                <select
                  className="filter-select"
                  value={nsFilter}
                  onChange={(e) => setNsFilter(e.target.value)}
                >
                  <option value="all">全部命名空间（{meta.event_namespaces.length}）</option>
                  {meta.event_namespaces.map((ns) => (
                    <option key={ns.name} value={ns.name}>
                      {ns.name} ({ns.count})
                    </option>
                  ))}
                </select>
                <select
                  className="filter-select"
                  value={eventSort}
                  onChange={(e) => setEventSort(e.target.value as EventSort)}
                  title="事件排序方式"
                >
                  <option value="options">排序：选项多 → 少（多分支优先）</option>
                  <option value="decisions">排序：来源决议数多 → 少</option>
                  <option value="id">排序：事件 ID</option>
                  <option value="pinyin">排序：中文拼音 A → Z</option>
                </select>
                <button
                  type="button"
                  className={`chip-toggle ${onlyEventsWithChoices ? 'on' : ''}`}
                  onClick={() => setOnlyEventsWithChoices((v) => !v)}
                >
                  仅看多分支选项 (≥2)
                </button>
                <button
                  type="button"
                  className={`chip-toggle ${hideHiddenEvents ? 'on' : ''}`}
                  onClick={() => setHideHiddenEvents((v) => !v)}
                >
                  隐藏后台事件
                </button>
              </div>
            )}
          </header>
        )}

        {/* Active Tab Views */}
        {activeTab === 'decisions' && (
          <main className="wiki-scroll">
            <WikiTable
              chapters={chapters}
              collapsedMap={collapsedChapters}
              onToggleChapter={(cid) =>
                setCollapsedChapters((prev) => ({ ...prev, [cid]: !prev[cid] }))
              }
              eventsMap={eventsMap}
              showEnglish={showEnglish}
              compareIds={compareIds}
              focusAnchorId={focusAnchorId}
              focusReasonsMap={focusReasonsMap}
              onToggleCompare={toggleCompare}
              onOpenDecision={openDecisionDrawer}
              onOpenEvent={openEventDrawer}
              onFocusRelated={focusRelatedDecisions}
            />
          </main>
        )}

        {activeTab === 'compare' && (
          <CompareMatrix
            decisions={comparedDecisions}
            decisionsMap={decisionsMap}
            eventsMap={eventsMap}
            showEnglish={showEnglish}
            onRemoveCompare={(id) => setCompareIds((prev) => prev.filter((x) => x !== id))}
            onAddCompare={toggleCompare}
            onClearCompare={() => setCompareIds([])}
            onBackToWiki={() => setActiveTab('decisions')}
            onOpenDecision={openDecisionDrawer}
            onOpenEvent={openEventDrawer}
          />
        )}

        {activeTab === 'events' && (
          <main className="wiki-scroll">
            <EventsTable
              events={filteredEvents.slice(0, eventsLimit)}
              decisionsMap={decisionsMap}
              showEnglish={showEnglish}
              onOpenEvent={openEventDrawer}
              onOpenDecision={openDecisionDrawer}
            />
            {filteredEvents.length > eventsLimit && (
              <div style={{ textAlign: 'center', marginTop: 12 }}>
                <button
                  type="button"
                  className="tool-btn primary"
                  onClick={() => setEventsLimit((n) => n + EVENTS_PAGE_SIZE)}
                >
                  加载更多事件（剩余 {filteredEvents.length - eventsLimit} 个）
                </button>
              </div>
            )}
          </main>
        )}

        {activeTab === 'cultures' &&
          (culturesData ? (
            <CulturesView
              data={culturesData}
              decisionsMap={decisionsMap}
              query={query}
              showEnglish={showEnglish}
              onQueryChange={setQuery}
              onOpenDecision={openDecisionDrawer}
              onOpenRaw={openRawDrawer}
            />
          ) : (
            <div className="empty-state">正在加载文化、传统与革新数据...</div>
          ))}

        {activeTab === 'religions' &&
          (religionsData ? (
            <ReligionsView
              data={religionsData}
              decisionsMap={decisionsMap}
              query={query}
              showEnglish={showEnglish}
              onQueryChange={setQuery}
              onOpenDecision={openDecisionDrawer}
              onOpenRaw={openRawDrawer}
            />
          ) : (
            <div className="empty-state">正在加载宗教、教义与圣地数据...</div>
          ))}

        {activeTab === 'traits' &&
          (traitsData ? (
            <TraitsView
              data={traitsData}
              decisionsMap={decisionsMap}
              query={query}
              showEnglish={showEnglish}
              onQueryChange={setQuery}
              onOpenDecision={openDecisionDrawer}
              onOpenRaw={openRawDrawer}
            />
          ) : (
            <div className="empty-state">正在加载特质图鉴数据...</div>
          ))}

        {activeTab === 'modifiers' &&
          (modifiersData ? (
            <ModifiersView
              data={modifiersData}
              decisionsMap={decisionsMap}
              query={query}
              showEnglish={showEnglish}
              onOpenDecision={openDecisionDrawer}
              onOpenEvent={(id, ns) => openEventDrawer(id, ns)}
              onOpenRaw={openRawDrawer}
            />
          ) : (
            <div className="empty-state">正在加载全游戏 7,539 条修正数据...</div>
          ))}

        {activeTab === 'maa' &&
          (maaData ? (
            <MaaView
              data={maaData}
              query={query}
              showEnglish={showEnglish}
              onOpenRaw={openRawDrawer}
            />
          ) : (
            <div className="empty-state">正在加载兵种图鉴数据...</div>
          ))}

        {activeTab === 'buildings' &&
          (buildingsData ? (
            <BuildingsView
              data={buildingsData}
              query={query}
              showEnglish={showEnglish}
              onOpenRaw={openRawDrawer}
            />
          ) : (
            <div className="empty-state">正在加载建筑与奇观数据...</div>
          ))}

        {activeTab === 'legacies' &&
          (legaciesData ? (
            <LegaciesView
              data={legaciesData}
              query={query}
              showEnglish={showEnglish}
              onOpenRaw={openRawDrawer}
            />
          ) : (
            <div className="empty-state">正在加载宗族传承数据...</div>
          ))}

        {activeTab === 'all_events' &&
          (allEventsIndex ? (
            <AllEventsView
              data={allEventsIndex}
              query={query}
              showEnglish={showEnglish}
              onOpenEvent={(id, ns) => openEventDrawer(id, ns)}
            />
          ) : (
            <div className="empty-state">正在加载全量 10,835 条事件索引...</div>
          ))}

        {activeTab === 'stacking' &&
          (stackingData ? (
            <StackingView
              data={stackingData}
              query={query}
              showEnglish={showEnglish}
              onJump={(tab: WikiJumpTab, qText: string) => {
                setFocusAnchorId(null);
                setActiveTab(tab);
                setQuery(qText);
              }}
            />
          ) : (
            <div className="empty-state">正在加载构筑叠加图鉴...</div>
          ))}

        {activeTab === 'docs' && (
          <DocsView
            docs={localDocs}
            query={query}
            onCopy={handleCopy}
          />
        )}

        {activeTab === 'changelog' && (
          <ChangelogView
            meta={meta}
            changelog={changelog}
            rebuilding={rebuilding}
            onRebuild={handleRebuild}
            onSelectDecision={openDecisionDrawer}
            onSelectEvent={openEventDrawer}
          />
        )}

        {/* Floating Compare Dock */}
        {activeTab !== 'compare' && compareIds.length > 0 && (
          <div className="compare-dock">
            <div className="compare-dock-pills">
              <span style={{ fontSize: 12.5, fontWeight: 700, color: 'var(--text-secondary)' }}>
                待对比决议 ({compareIds.length}/4)：
              </span>
              {comparedDecisions.map((d) => (
                <span key={d.id} className="compare-pill">
                  <span>{d.title_zh}</span>
                  <button type="button" onClick={() => toggleCompare(d.id)} title="移除">
                    <X size={13} />
                  </button>
                </span>
              ))}
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button
                type="button"
                className="tool-btn active"
                onClick={() => setActiveTab('compare')}
              >
                <Scale size={14} /> 开始并排对比 ({compareIds.length})
              </button>
              <button type="button" className="tool-btn" onClick={() => setCompareIds([])}>
                清空
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Slide-Over Detail Drawer */}
      {currentDrawer && (
        <div
          className="drawer-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) setDrawerStack([]);
          }}
        >
          <div className="drawer-panel">
            <div className="drawer-topbar">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                {drawerStack.length > 1 && (
                  <button
                    type="button"
                    className="tool-btn"
                    onClick={() => setDrawerStack((prev) => prev.slice(0, -1))}
                  >
                    <ArrowLeft size={14} /> 返回上一条 ({drawerStack.length - 1})
                  </button>
                )}
                <span style={{ fontSize: 13, color: 'var(--text-muted)' }}>
                  {currentDrawer.kind === 'decision'
                    ? '决议完整详情'
                    : currentDrawer.kind === 'event'
                    ? '关联事件完整详情'
                    : '原始 Clausewitz 脚本'}
                  {' · 按 Esc 关闭'}
                </span>
              </div>
              <button type="button" className="tool-btn" onClick={() => setDrawerStack([])}>
                <X size={14} /> 关闭
              </button>
            </div>

            <div className="drawer-body">
              {currentDrawer.kind === 'decision' && decisionsMap[currentDrawer.id] && (
                <DecisionDetail
                  decision={decisionsMap[currentDrawer.id]}
                  decisionsMap={decisionsMap}
                  eventsMap={eventsMap}
                  showEnglish={showEnglish}
                  compareIds={compareIds}
                  onToggleCompare={toggleCompare}
                  onSelectDecision={openDecisionDrawer}
                  onFocusRelated={focusRelatedDecisions}
                  onSelectEvent={openEventDrawer}
                  onSearchTag={(tag) => {
                    setDrawerStack([]);
                    setFocusAnchorId(null);
                    setActiveTab('decisions');
                    setQuery(tag);
                  }}
                  onCopy={handleCopy}
                />
              )}

              {currentDrawer.kind === 'event' && allEventsMap[currentDrawer.id] && (
                <EventDetail
                  event={allEventsMap[currentDrawer.id]}
                  decisionsMap={decisionsMap}
                  eventsMap={allEventsMap}
                  showEnglish={showEnglish}
                  onSelectDecision={openDecisionDrawer}
                  onSelectEvent={openEventDrawer}
                  onCopy={handleCopy}
                />
              )}

              {currentDrawer.kind === 'raw' && (
                <div className="detail-container">
                  <div className="detail-header">
                    <h1 className="detail-title">{currentDrawer.title}</h1>
                    <div className="detail-subtitle">{currentDrawer.subtitle}</div>
                  </div>
                  <pre className="raw-pre" style={{ maxHeight: '75vh' }}>
                    {currentDrawer.raw}
                  </pre>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Optional Right-Side CK3 Console Helper Panel */}
      <ConsoleDrawer
        open={consoleOpen}
        onClose={() => setConsoleOpen(false)}
        onCopy={handleCopy}
        allEventsIndex={allEventsIndex}
        modifiersData={modifiersData}
        culturesData={culturesData}
        religionsData={religionsData}
        traitsData={traitsData}
        maaData={maaData}
        legaciesData={legaciesData}
        onEnsureDataset={ensureDataset}
      />

      {toast && <div className="toast-banner">{toast}</div>}
    </div>
  );
}

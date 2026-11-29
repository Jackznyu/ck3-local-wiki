import { useMemo, useState } from 'react';
import { Building2, Coins, ExternalLink, Info, Layers, Swords } from 'lucide-react';

export type WikiJumpTab = 'cultures' | 'religions' | 'legacies' | 'traits' | 'buildings' | 'maa';

export interface StackingEntry {
  id: string;
  name_zh: string;
  name_en: string;
  source_kind: 'tradition' | 'tenet' | 'doctrine' | 'legacy' | 'innovation' | 'trait_link';
  source_label: string;
  jump_tab: WikiJumpTab;
  jump_query: string;
  short_tag?: string;
  inline_summary?: string;
  stackable: 'stack' | 'switch' | 'terrain' | 'negative';
  stack_note?: string;
  condition?: string;
  carrier?: string;
  effects: string[];
  desc_zh?: string;
}

export interface DistrictStackRow {
  id: string;
  name_zh: string;
  code_key: string;
  early_unlock: StackingEntry[];
  extra_slots: StackingEntry[];
  max_extra_slots_note?: string;
  unique_buildings: StackingEntry[];
  direct_bonuses: StackingEntry[];
}

export interface EconomyStackRow {
  id: string;
  name_zh: string;
  subtitle: string;
  traditions: StackingEntry[];
  religions: StackingEntry[];
  legacies: StackingEntry[];
}

export interface MilitaryStackRow {
  id: string;
  name_zh: string;
  name_en: string;
  global_stats: StackingEntry[];
  size_cap: StackingEntry[];
  stationed_buildings: StackingEntry[];
  trait_links: StackingEntry[];
  tactics_control: StackingEntry[];
}

export interface StackingPayload {
  stats: {
    districts_rows: number;
    economy_rows: number;
    military_rows: number;
    total_entries: number;
  };
  rules: { title: string; desc: string }[];
  districts: DistrictStackRow[];
  economy: EconomyStackRow[];
  military: MilitaryStackRow[];
}

interface StackingViewProps {
  data: StackingPayload;
  query: string;
  showEnglish: boolean;
  onJump: (tab: WikiJumpTab, searchQuery: string) => void;
}

type SubSection = 'districts' | 'economy' | 'military';
type SourceFilter = 'all' | 'tradition' | 'religion' | 'legacy' | 'trait_link';
type DisplayMode = 'detailed' | 'compact';

const TAB_LABELS: Record<WikiJumpTab, string> = {
  cultures: '文化 / 传统 / 革新',
  religions: '宗教 / 教义 / 圣地',
  legacies: '宗族传承',
  traits: '特质图鉴',
  buildings: '建筑与奇观',
  maa: '兵种图鉴',
};

interface HoverState {
  entry: StackingEntry;
  x: number;
  y: number;
}

function matchesFilter(entry: StackingEntry, q: string, sf: SourceFilter, hideNeg: boolean): boolean {
  if (hideNeg && entry.stackable === 'negative') return false;
  if (sf === 'tradition' && entry.source_kind !== 'tradition' && entry.source_kind !== 'innovation') return false;
  if (sf === 'religion' && entry.source_kind !== 'tenet' && entry.source_kind !== 'doctrine') return false;
  if (sf === 'legacy' && entry.source_kind !== 'legacy') return false;
  if (sf === 'trait_link' && entry.source_kind !== 'trait_link') return false;
  if (!q) return true;
  return (
    entry.name_zh.toLowerCase().includes(q) ||
    entry.name_en.toLowerCase().includes(q) ||
    entry.source_label.toLowerCase().includes(q) ||
    (entry.short_tag || '').toLowerCase().includes(q) ||
    (entry.condition || '').toLowerCase().includes(q) ||
    (entry.carrier || '').toLowerCase().includes(q) ||
    entry.effects.some((e) => e.toLowerCase().includes(q))
  );
}

export function StackingView({ data, query, showEnglish, onJump }: StackingViewProps) {
  const [section, setSection] = useState<SubSection>('districts');
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>('all');
  const [displayMode, setDisplayMode] = useState<DisplayMode>('detailed');
  const [hideNegative, setHideNegative] = useState(false);
  const [hover, setHover] = useState<HoverState | null>(null);

  const q = query.trim().toLowerCase();

  const filteredDistricts = useMemo(() => {
    return data.districts
      .map((row) => {
        const rowHit = q && (row.name_zh.toLowerCase().includes(q) || row.code_key.toLowerCase().includes(q));
        const subQ = rowHit ? '' : q;
        const f = (arr: StackingEntry[]) => arr.filter((e) => matchesFilter(e, subQ, sourceFilter, hideNegative));
        const next = {
          ...row,
          early_unlock: f(row.early_unlock),
          extra_slots: f(row.extra_slots),
          unique_buildings: f(row.unique_buildings),
          direct_bonuses: f(row.direct_bonuses),
        };
        const count =
          next.early_unlock.length + next.extra_slots.length + next.unique_buildings.length + next.direct_bonuses.length;
        return { next, keep: !q || rowHit || count > 0 };
      })
      .filter((x) => x.keep)
      .map((x) => x.next);
  }, [data.districts, q, sourceFilter, hideNegative]);

  const filteredEconomy = useMemo(() => {
    return data.economy
      .map((row) => {
        const rowHit = q && (row.name_zh.toLowerCase().includes(q) || row.subtitle.toLowerCase().includes(q));
        const subQ = rowHit ? '' : q;
        const f = (arr: StackingEntry[]) => arr.filter((e) => matchesFilter(e, subQ, sourceFilter, hideNegative));
        const next = {
          ...row,
          traditions: f(row.traditions),
          religions: f(row.religions),
          legacies: f(row.legacies),
        };
        const count = next.traditions.length + next.religions.length + next.legacies.length;
        return { next, keep: !q || rowHit || count > 0 };
      })
      .filter((x) => x.keep)
      .map((x) => x.next);
  }, [data.economy, q, sourceFilter, hideNegative]);

  const filteredMilitary = useMemo(() => {
    return data.military
      .map((row) => {
        const rowHit = q && (row.name_zh.toLowerCase().includes(q) || row.name_en.toLowerCase().includes(q));
        const subQ = rowHit ? '' : q;
        const f = (arr: StackingEntry[]) => arr.filter((e) => matchesFilter(e, subQ, sourceFilter, hideNegative));
        const next = {
          ...row,
          global_stats: f(row.global_stats),
          size_cap: f(row.size_cap),
          stationed_buildings: f(row.stationed_buildings),
          trait_links: f(row.trait_links),
          tactics_control: f(row.tactics_control),
        };
        const count =
          next.global_stats.length +
          next.size_cap.length +
          next.stationed_buildings.length +
          next.trait_links.length +
          next.tactics_control.length;
        return { next, keep: !q || rowHit || count > 0 };
      })
      .filter((x) => x.keep)
      .map((x) => x.next);
  }, [data.military, q, sourceFilter, hideNegative]);

  const renderPills = (entries: StackingEntry[]) => {
    if (entries.length === 0) {
      return <span className="stack-empty">—</span>;
    }
    if (displayMode === 'detailed') {
      return (
        <div className="stack-detail-list">
          {entries.map((entry, idx) => {
            const kindCls =
              entry.source_kind === 'tradition'
                ? 'kind-trad'
                : entry.source_kind === 'tenet' || entry.source_kind === 'doctrine'
                ? 'kind-rel'
                : entry.source_kind === 'legacy'
                ? 'kind-leg'
                : entry.source_kind === 'trait_link'
                ? 'kind-trait'
                : 'kind-innov';
            const modeCls =
              entry.stackable === 'switch'
                ? 'mode-switch'
                : entry.stackable === 'negative'
                ? 'mode-neg'
                : '';
            const summary = entry.inline_summary || entry.effects.slice(0, 2).join(' · ');
            return (
              <button
                key={`${entry.id}-${idx}`}
                type="button"
                className={`stack-detail-row ${modeCls}`}
                onMouseEnter={(e) => {
                  const rect = e.currentTarget.getBoundingClientRect();
                  setHover({ entry, x: rect.left, y: rect.bottom });
                }}
                onMouseLeave={() => setHover(null)}
                onClick={() => {
                  setHover(null);
                  onJump(entry.jump_tab, entry.jump_query);
                }}
              >
                <span className={`stack-detail-badge ${kindCls}`}>{entry.source_label}</span>
                <span className="stack-detail-body">
                  <strong className="stack-detail-name">{entry.name_zh}</strong>
                  {entry.condition && entry.stackable === 'terrain' && (
                    <span className="stack-detail-cond">({entry.condition.replace('仅限地形：', '')})</span>
                  )}
                  <span className="stack-detail-text">{summary}</span>
                </span>
              </button>
            );
          })}
        </div>
      );
    }
    return (
      <div className="stack-pill-wrap">
        {entries.map((entry, idx) => {
          const kindCls =
            entry.source_kind === 'tradition'
              ? 'kind-trad'
              : entry.source_kind === 'tenet' || entry.source_kind === 'doctrine'
              ? 'kind-rel'
              : entry.source_kind === 'legacy'
              ? 'kind-leg'
              : entry.source_kind === 'trait_link'
              ? 'kind-trait'
              : 'kind-innov';
          const modeCls =
            entry.stackable === 'switch'
              ? 'mode-switch'
              : entry.stackable === 'negative'
              ? 'mode-neg'
              : entry.stackable === 'terrain'
              ? 'mode-terrain'
              : '';
          return (
            <button
              key={`${entry.id}-${idx}`}
              type="button"
              className={`stack-pill ${kindCls} ${modeCls}`}
              onMouseEnter={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                setHover({ entry, x: rect.left, y: rect.bottom });
              }}
              onMouseLeave={() => setHover(null)}
              onClick={() => {
                setHover(null);
                onJump(entry.jump_tab, entry.jump_query);
              }}
            >
              <span className="stack-pill-src">{entry.source_label}</span>
              <span className="stack-pill-name">{entry.name_zh}</span>
              {entry.short_tag && <span className="stack-pill-tag">{entry.short_tag}</span>}
            </button>
          );
        })}
      </div>
    );
  };

  // Compute safe floating tooltip position inside viewport
  const tooltipStyle = useMemo(() => {
    if (!hover) return undefined;
    const width = 360;
    const estHeight = 220;
    const vw = typeof window !== 'undefined' ? window.innerWidth : 1280;
    const vh = typeof window !== 'undefined' ? window.innerHeight : 800;
    let left = hover.x;
    if (left + width > vw - 16) left = Math.max(12, vw - width - 16);
    let top = hover.y + 8;
    if (top + estHeight > vh - 16) top = Math.max(12, hover.y - estHeight - 36);
    return { left, top, width };
  }, [hover]);

  return (
    <div className="page-scroll stack-page">
      {/* Top Rules Strip */}
      <div className="stack-rules-grid">
        {data.rules.map((r, i) => (
          <div key={i} className="stack-rule-card">
            <div className="stack-rule-title">
              <Info size={13} />
              <span>{r.title}</span>
            </div>
            <div className="stack-rule-desc">{r.desc}</div>
          </div>
        ))}
      </div>

      {/* Sub-navigation & filters */}
      <div className="stack-controls">
        <div className="segmented">
          <button
            type="button"
            className={section === 'districts' ? 'on' : ''}
            onClick={() => setSection('districts')}
          >
            <Building2 size={13} /> 区划与主地产 ({filteredDistricts.length})
          </button>
          <button
            type="button"
            className={section === 'economy' ? 'on' : ''}
            onClick={() => setSection('economy')}
          >
            <Coins size={13} /> 全局经济乘数 ({filteredEconomy.length})
          </button>
          <button
            type="button"
            className={section === 'military' ? 'on' : ''}
            onClick={() => setSection('military')}
          >
            <Swords size={13} /> 全兵种军事叠加 ({filteredMilitary.length})
          </button>
        </div>

        <div className="stack-filter-right">
          <div className="segmented" title="切换显示密度">
            <button
              type="button"
              className={displayMode === 'detailed' ? 'on' : ''}
              onClick={() => setDisplayMode('detailed')}
            >
              展开明细
            </button>
            <button
              type="button"
              className={displayMode === 'compact' ? 'on' : ''}
              onClick={() => setDisplayMode('compact')}
            >
              紧凑胶囊
            </button>
          </div>

          <div className="segmented">
            {(
              [
                ['all', '全部来源'],
                ['tradition', '传统/革新'],
                ['religion', '宗教信条/教义'],
                ['legacy', '宗族传承'],
                ['trait_link', '特质联动'],
              ] as [SourceFilter, string][]
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className={sourceFilter === k ? 'on' : ''}
                onClick={() => setSourceFilter(k)}
              >
                {lbl}
              </button>
            ))}
          </div>

          <label className="stack-check">
            <input
              type="checkbox"
              checked={hideNegative}
              onChange={(e) => setHideNegative(e.target.checked)}
            />
            <span>隐藏负面词条</span>
          </label>
        </div>
      </div>

      {/* Legend */}
      <div className="stack-legend">
        <span className="stack-legend-item">
          <Layers size={13} /> 悬停任意标签查看精确数值与触发条件 · 点击直接跳转到 Wiki 对应词条
        </span>
        <span className="stack-legend-badges">
          <span className="stack-pill kind-trad mini">传统</span>
          <span className="stack-pill kind-rel mini">信条/教义</span>
          <span className="stack-pill kind-leg mini">传承</span>
          <span className="stack-pill kind-trait mini">特质联动</span>
          <span className="stack-pill kind-trad mode-switch mini">虚线 = 同开关不叠</span>
          <span className="stack-pill kind-trad mode-neg mini">红框 = 负面代价</span>
        </span>
      </div>

      {/* Section 1: Districts & Holdings */}
      {section === 'districts' && (
        <div className="docs-table-wrap">
          <table className="docs-table stack-table">
            <thead>
              <tr>
                <th style={{ width: 150 }}>区划 / 地产</th>
                <th style={{ width: 190 }}>提前时代 / 降级 *(不叠)*</th>
                <th style={{ width: 250 }}>额外开格 *(线性叠加)*</th>
                <th style={{ width: 260 }}>解锁独特子建筑</th>
                <th>专属数值 / 驻军 / 造价加成</th>
              </tr>
            </thead>
            <tbody>
              {filteredDistricts.map((row) => (
                <tr key={row.id}>
                  <td>
                    <div className="stack-row-title">{row.name_zh}</div>
                    {showEnglish && <div className="stack-row-sub">{row.code_key}</div>}
                    {row.max_extra_slots_note && (
                      <div className="stack-max-badge">{row.max_extra_slots_note}</div>
                    )}
                  </td>
                  <td>{renderPills(row.early_unlock)}</td>
                  <td>{renderPills(row.extra_slots)}</td>
                  <td>{renderPills(row.unique_buildings)}</td>
                  <td>{renderPills(row.direct_bonuses)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Section 2: Global Economy */}
      {section === 'economy' && (
        <div className="docs-table-wrap">
          <table className="docs-table stack-table">
            <thead>
              <tr>
                <th style={{ width: 185 }}>经济乘数维度</th>
                <th>文化传统 & 特质联动</th>
                <th style={{ width: 320 }}>宗教信条 / 教义</th>
                <th style={{ width: 260 }}>宗族传承</th>
              </tr>
            </thead>
            <tbody>
              {filteredEconomy.map((row) => (
                <tr key={row.id}>
                  <td>
                    <div className="stack-row-title">{row.name_zh}</div>
                    <div className="stack-row-sub">{row.subtitle}</div>
                  </td>
                  <td>{renderPills(row.traditions)}</td>
                  <td>{renderPills(row.religions)}</td>
                  <td>{renderPills(row.legacies)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Section 3: Military by Unit Type */}
      {section === 'military' && (
        <div className="docs-table-wrap">
          <table className="docs-table stack-table">
            <thead>
              <tr>
                <th style={{ width: 135 }}>兵种类型</th>
                <th style={{ width: 250 }}>全局面板 *(线性叠加)*</th>
                <th style={{ width: 170 }}>兵团规模 / 上限</th>
                <th style={{ width: 260 }}>驻军建筑 *(军事/城堡/公国/种田)*</th>
                <th style={{ width: 220 }}>特质联动 *(条件触发)*</th>
                <th>战术专精 / 驻军控地 / 特色解锁</th>
              </tr>
            </thead>
            <tbody>
              {filteredMilitary.map((row) => (
                <tr key={row.id}>
                  <td>
                    <div className="stack-row-title">{row.name_zh}</div>
                    {showEnglish && <div className="stack-row-sub">{row.name_en}</div>}
                  </td>
                  <td>{renderPills(row.global_stats)}</td>
                  <td>{renderPills(row.size_cap)}</td>
                  <td>{renderPills(row.stationed_buildings)}</td>
                  <td>{renderPills(row.trait_links)}</td>
                  <td>{renderPills(row.tactics_control)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Floating Hover Tooltip */}
      {hover && tooltipStyle && (
        <div className="stack-tooltip" style={tooltipStyle}>
          <div className="stack-tooltip-head">
            <div>
              <div className="stack-tooltip-title">
                <span className="stack-tooltip-src">{hover.entry.source_label}</span>
                <span>{hover.entry.name_zh}</span>
              </div>
              {showEnglish && hover.entry.name_en && hover.entry.name_en !== hover.entry.name_zh && (
                <div className="stack-tooltip-en">{hover.entry.name_en}</div>
              )}
            </div>
            <span className={`stack-mode-badge ${hover.entry.stackable}`}>
              {hover.entry.stackable === 'switch'
                ? '开关不叠'
                : hover.entry.stackable === 'terrain'
                ? '地形限定'
                : hover.entry.stackable === 'negative'
                ? '负面代价'
                : '可叠加'}
            </span>
          </div>

          {hover.entry.carrier && (
            <div className="stack-tooltip-meta">
              <strong>作用载体：</strong>
              {hover.entry.carrier}
            </div>
          )}
          {hover.entry.condition && (
            <div className="stack-tooltip-meta">
              <strong>触发条件：</strong>
              {hover.entry.condition}
            </div>
          )}

          <ul className="stack-tooltip-effects">
            {hover.entry.effects.map((eff, i) => (
              <li key={i}>{eff}</li>
            ))}
          </ul>

          {hover.entry.stack_note && (
            <div className="stack-tooltip-note">{hover.entry.stack_note}</div>
          )}

          <div className="stack-tooltip-foot">
            <ExternalLink size={11} />
            <span>
              点击跳转至「{TAB_LABELS[hover.entry.jump_tab]}」检索「{hover.entry.jump_query}」
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

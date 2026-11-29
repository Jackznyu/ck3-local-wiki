import { useMemo, useState } from 'react';
import { Code2, Sparkles } from 'lucide-react';
import type { Decision } from '../types';
import type { ModifiersPayload } from '../typesPhase3';

type ModSort = 'default' | 'stats' | 'decisions' | 'pinyin';
const zhCollator = new Intl.Collator('zh-Hans-CN');
const PAGE_SIZE = 100;

const POLARITY_LABEL: Record<string, { label: string; cls: string }> = {
  positive: { label: '正面增益', cls: 'reason' },
  negative: { label: '负面减益', cls: 'dlc' },
  mixed: { label: '混合修正', cls: 'major' },
  neutral: { label: '中性', cls: '' },
};

interface ModifiersViewProps {
  data: ModifiersPayload;
  decisionsMap: Record<string, Decision>;
  query: string;
  showEnglish: boolean;
  onOpenDecision: (id: string) => void;
  onOpenEvent: (eventId: string, ns?: string) => void;
  onOpenRaw: (title: string, subtitle: string, raw: string) => void;
}

export function ModifiersView({
  data,
  decisionsMap,
  query,
  showEnglish,
  onOpenDecision,
  onOpenEvent,
  onOpenRaw,
}: ModifiersViewProps) {
  const [scopeFilter, setScopeFilter] = useState<string>('all');
  const [polarityFilter, setPolarityFilter] = useState<string>('all');
  const [onlyPermanent, setOnlyPermanent] = useState(false);
  const [onlyFromDecisions, setOnlyFromDecisions] = useState(false);
  const [onlyFromEvents, setOnlyFromEvents] = useState(false);
  const [sortBy, setSortBy] = useState<ModSort>('default');
  const [limit, setLimit] = useState(PAGE_SIZE);

  const q = query.trim().toLowerCase();

  const scopeButtons = [
    { key: 'all', label: `全部 (${data.modifiers.length})` },
    { key: '宗族修正', label: `宗族修正 (${data.scopes.find((s) => s.name === '宗族修正')?.count ?? 0})` },
    { key: '家族修正', label: `家族修正 (${data.scopes.find((s) => s.name === '家族修正')?.count ?? 0})` },
    { key: '角色修正', label: `角色修正 (${data.scopes.find((s) => s.name === '角色修正')?.count ?? 0})` },
    { key: '伯爵领修正', label: `伯爵领修正 (${data.scopes.find((s) => s.name === '伯爵领修正')?.count ?? 0})` },
    { key: '地产修正', label: `地产修正 (${data.scopes.find((s) => s.name === '地产修正')?.count ?? 0})` },
  ];

  const filtered = useMemo(() => {
    const matched = data.modifiers.filter((m) => {
      if (scopeFilter !== 'all' && !m.scopes_zh.includes(scopeFilter)) return false;
      if (polarityFilter !== 'all' && m.polarity !== polarityFilter) return false;
      if (onlyPermanent && !m.is_permanent) return false;
      if (onlyFromDecisions && m.source_decisions.length === 0) return false;
      if (onlyFromEvents && m.source_events.length === 0) return false;
      if (!q) return true;
      return (
        m.name_zh.toLowerCase().includes(q) ||
        m.name_en.toLowerCase().includes(q) ||
        m.id.toLowerCase().includes(q) ||
        m.desc_zh.toLowerCase().includes(q) ||
        m.stats.some((s) => s.toLowerCase().includes(q)) ||
        m.source_decisions.some((did) =>
          (decisionsMap[did]?.title_zh || did).toLowerCase().includes(q)
        ) ||
        m.source_events.some((eid) => eid.toLowerCase().includes(q))
      );
    });

    if (sortBy === 'default') return matched;
    return [...matched].sort((a, b) => {
      if (sortBy === 'stats') return b.stats.length - a.stats.length || zhCollator.compare(a.name_zh, b.name_zh);
      if (sortBy === 'decisions') return b.source_decisions.length - a.source_decisions.length || b.stats.length - a.stats.length;
      return zhCollator.compare(a.name_zh, b.name_zh);
    });
  }, [data.modifiers, scopeFilter, polarityFilter, onlyPermanent, onlyFromDecisions, onlyFromEvents, sortBy, q, decisionsMap]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div className="topbar" style={{ paddingTop: 8, paddingBottom: 10 }}>
        <div className="topbar-row" style={{ gap: 8 }}>
          <div className="segmented">
            {scopeButtons.map((sb) => (
              <button
                key={sb.key}
                type="button"
                className={scopeFilter === sb.key ? 'on' : ''}
                onClick={() => {
                  setScopeFilter(sb.key);
                  setLimit(PAGE_SIZE);
                }}
              >
                {sb.label}
              </button>
            ))}
          </div>
        </div>

        <div className="topbar-row" style={{ gap: 8 }}>
          <select
            className="filter-select"
            value={polarityFilter}
            onChange={(e) => {
              setPolarityFilter(e.target.value);
              setLimit(PAGE_SIZE);
            }}
          >
            <option value="all">全部极性（正面/负面/混合）</option>
            <option value="positive">仅正面增益</option>
            <option value="negative">仅负面减益</option>
            <option value="mixed">仅混合修正</option>
          </select>

          <select
            className="filter-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as ModSort)}
          >
            <option value="default">默认排序（决议/宗族/高数值优先）</option>
            <option value="stats">按属性词条数：多 → 少</option>
            <option value="decisions">按来源决议数：多 → 少</option>
            <option value="pinyin">中文拼音 A → Z</option>
          </select>

          <button
            type="button"
            className={`chip-toggle ${onlyPermanent ? 'on' : ''}`}
            onClick={() => {
              setOnlyPermanent((v) => !v);
              setLimit(PAGE_SIZE);
            }}
          >
            ★ 仅看永久修正{data.permanent_count ? ` (${data.permanent_count})` : ''}
          </button>

          <button
            type="button"
            className={`chip-toggle ${onlyFromDecisions ? 'on' : ''}`}
            onClick={() => setOnlyFromDecisions((v) => !v)}
          >
            仅看决议赋予
          </button>

          <button
            type="button"
            className={`chip-toggle ${onlyFromEvents ? 'on' : ''}`}
            onClick={() => setOnlyFromEvents((v) => !v)}
          >
            仅看事件赋予
          </button>

          <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
            匹配 {filtered.length.toLocaleString()} / {data.modifiers.length.toLocaleString()} 条修正
          </div>
        </div>
      </div>

      <main className="wiki-scroll">
        {filtered.length === 0 ? (
          <div className="empty-state">没有找到匹配的修正</div>
        ) : (
          <section className="wiki-chapter">
            <div className="table-wrap">
              <table className="wiki-table">
                <thead>
                  <tr>
                    <th style={{ width: '25%', minWidth: 210 }}>修正名称与原生图标</th>
                    <th style={{ width: '15%', minWidth: 130 }}>作用范围与极性</th>
                    <th style={{ width: '34%', minWidth: 260 }}>数值效果与加成</th>
                    <th style={{ width: '26%', minWidth: 220 }}>来源决议 / 来源事件（点击直达）</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.slice(0, limit).map((m) => {
                    const pol = POLARITY_LABEL[m.polarity] || POLARITY_LABEL.neutral;
                    return (
                      <tr key={m.id}>
                        <td>
                          <div className="media-row">
                            {m.image_url && (
                              <img
                                src={m.image_url}
                                alt={m.name_zh}
                                className="ck3-icon-trait"
                                style={{ width: 34, height: 34 }}
                                loading="lazy"
                              />
                            )}
                            <div style={{ minWidth: 0 }}>
                              <div className="dec-cell-title" style={{ cursor: 'default' }}>
                                {m.name_zh}
                              </div>
                              {showEnglish && m.name_en !== m.name_zh && (
                                <div className="dec-cell-en">{m.name_en}</div>
                              )}
                            </div>
                          </div>
                          {m.desc_zh && (
                            <div className="dec-cell-tooltip">
                              {m.desc_zh.length > 72 ? `${m.desc_zh.slice(0, 72)}…` : m.desc_zh}
                            </div>
                          )}
                          <div className="row-actions">
                            <span className="mini-badge">{m.id}</span>
                            <button
                              type="button"
                              className="row-btn"
                              onClick={() => onOpenRaw(m.name_zh, `${m.id} · ${m.source_file}`, m.raw_script)}
                            >
                              <Code2 size={11} /> 脚本
                            </button>
                          </div>
                        </td>

                        <td>
                          <div className="badge-row" style={{ marginTop: 0 }}>
                            {m.is_permanent && (
                              <span className="mini-badge major">★ 永久</span>
                            )}
                            {!m.is_permanent && m.durations && m.durations.length > 0 && (
                              <span className="mini-badge">限时 {m.durations.slice(0, 2).join('/')}</span>
                            )}
                            {m.scopes_zh.map((sc) => (
                              <span
                                key={sc}
                                className={`mini-badge ${sc === '宗族修正' || sc === '家族修正' ? 'major' : ''}`}
                              >
                                {sc}
                              </span>
                            ))}
                            <span className={`mini-badge ${pol.cls}`}>{pol.label}</span>
                          </div>
                        </td>

                        <td>
                          {m.stats.length > 0 ? (
                            <ul className="cell-ul">
                              {m.stats.map((s, idx) => (
                                <li key={idx} className={m.polarity === 'positive' ? 'is-tooltip' : undefined}>
                                  {s}
                                </li>
                              ))}
                            </ul>
                          ) : (
                            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                              纯标记/动态效果（见原始脚本）
                            </span>
                          )}
                        </td>

                        <td>
                          {m.source_decisions.length > 0 && (
                            <div style={{ marginBottom: 6 }}>
                              <span className="cell-section-tag shown">来自决议</span>
                              <div className="badge-row" style={{ marginTop: 2 }}>
                                {m.source_decisions.slice(0, 5).map((did) => (
                                  <button
                                    key={did}
                                    type="button"
                                    className="row-btn"
                                    style={{ borderColor: 'var(--border-gold)', color: 'var(--gold)' }}
                                    onClick={() => onOpenDecision(did)}
                                  >
                                    {decisionsMap[did]?.title_zh || did}
                                  </button>
                                ))}
                                {m.source_decisions.length > 5 && (
                                  <span className="mini-badge">+{m.source_decisions.length - 5}</span>
                                )}
                              </div>
                            </div>
                          )}

                          {m.source_events.length > 0 && (
                            <div>
                              <span className="cell-section-tag eff">来自事件</span>
                              <div className="badge-row" style={{ marginTop: 2 }}>
                                {m.source_events.slice(0, 4).map((eid) => (
                                  <button
                                    key={eid}
                                    type="button"
                                    className="event-link-chip"
                                    onClick={() => onOpenEvent(eid)}
                                  >
                                    <Sparkles size={10} />
                                    <span>{eid}</span>
                                  </button>
                                ))}
                                {m.source_events.length > 4 && (
                                  <span className="mini-badge">+{m.source_events.length - 4}</span>
                                )}
                              </div>
                            </div>
                          )}

                          {m.source_decisions.length === 0 && m.source_events.length === 0 && (
                            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                              机制 / 互动 / 活动 / 建筑 / 脚本来源
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {filtered.length > limit && (
          <div style={{ textAlign: 'center', marginTop: 12 }}>
            <button
              type="button"
              className="tool-btn primary"
              onClick={() => setLimit((n) => n + PAGE_SIZE)}
            >
              加载更多修正（剩余 {(filtered.length - limit).toLocaleString()} 条）
            </button>
          </div>
        )}
      </main>
    </div>
  );
}

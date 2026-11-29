import { ArrowLeft, ExternalLink, Scale, Sparkles, X } from 'lucide-react';
import type { Decision, LinkedEvent } from '../types';
import { LogicTree } from './LogicTree';

interface CompareMatrixProps {
  decisions: Decision[];
  decisionsMap: Record<string, Decision>;
  eventsMap: Record<string, LinkedEvent>;
  showEnglish: boolean;
  onRemoveCompare: (id: string) => void;
  onAddCompare: (id: string) => void;
  onClearCompare: () => void;
  onBackToWiki: () => void;
  onOpenDecision: (id: string) => void;
  onOpenEvent: (eventId: string) => void;
}

export function CompareMatrix({
  decisions,
  decisionsMap,
  eventsMap,
  showEnglish,
  onRemoveCompare,
  onAddCompare,
  onClearCompare,
  onBackToWiki,
  onOpenDecision,
  onOpenEvent,
}: CompareMatrixProps) {
  if (decisions.length === 0) {
    return (
      <div className="empty-state" style={{ flex: 1 }}>
        <Scale size={36} color="var(--gold)" />
        <div style={{ fontSize: 16, fontWeight: 600, color: 'var(--text-primary)' }}>
          尚未选择要对比的决议
        </div>
        <div style={{ fontSize: 13 }}>
          在「决议总表」中点击任意决议的「+ 对比」按钮（支持选择 2~4 个），即可在这里横向并排对比条件、花费、效果与事件。
        </div>
        <button type="button" className="tool-btn primary" onClick={onBackToWiki}>
          <ArrowLeft size={14} /> 返回决议总表
        </button>
      </div>
    );
  }

  // Find entity tags shared across >= 2 compared decisions to highlight them!
  const tagCounts: Record<string, number> = {};
  for (const d of decisions) {
    const seen = new Set<string>();
    for (const list of Object.values(d.entities || {})) {
      for (const item of list) seen.add(item);
    }
    for (const item of seen) {
      tagCounts[item] = (tagCounts[item] || 0) + 1;
    }
  }

  // Suggest related decisions not yet in comparison
  const comparedSet = new Set(decisions.map((d) => d.id));
  const suggestions: { dec: Decision; reason: string }[] = [];
  const seenSug = new Set<string>();
  for (const d of decisions) {
    for (const r of d.related_decisions || []) {
      if (!comparedSet.has(r.id) && !seenSug.has(r.id) && decisionsMap[r.id]) {
        seenSug.add(r.id);
        suggestions.push({ dec: decisionsMap[r.id], reason: r.reasons[0] || '关联决议' });
      }
      if (suggestions.length >= 6) break;
    }
  }

  return (
    <div className="compare-matrix-wrap">
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 10,
          marginBottom: 14,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <button type="button" className="tool-btn" onClick={onBackToWiki}>
            <ArrowLeft size={14} /> 返回总表
          </button>
          <h2 style={{ margin: 0, fontSize: 18, color: 'var(--gold)' }}>
            决议并排对比（{decisions.length} / 4）
          </h2>
        </div>

        <button type="button" className="tool-btn" onClick={onClearCompare}>
          清空全部对比
        </button>
      </div>

      {/* Quick add related decisions into comparison */}
      {decisions.length < 4 && suggestions.length > 0 && (
        <div
          style={{
            marginBottom: 14,
            padding: '10px 14px',
            borderRadius: 8,
            background: 'var(--bg-card)',
            border: '1px solid var(--border)',
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            gap: 8,
            fontSize: 12.5,
          }}
        >
          <span style={{ color: 'var(--text-muted)', fontWeight: 600 }}>快捷加入关联决议对比：</span>
          {suggestions.map(({ dec, reason }) => (
            <button
              key={dec.id}
              type="button"
              className="row-btn rel"
              onClick={() => onAddCompare(dec.id)}
            >
              <span>+ {dec.title_zh}</span>
              <span style={{ opacity: 0.75 }}>({reason})</span>
            </button>
          ))}
        </div>
      )}

      <div className="table-wrap">
        <table className="compare-table">
          <thead>
            <tr>
              <th className="field-col">对比维度</th>
              {decisions.map((d) => (
                <th key={d.id}>
                  {d.image_url && (
                    <div className="dec-thumb-wrap" style={{ maxWidth: '100%' }} onClick={() => onOpenDecision(d.id)}>
                      <img src={d.image_url} alt={d.title_zh} className="dec-thumb" loading="lazy" />
                    </div>
                  )}
                  <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 8 }}>
                    <div>
                      <div style={{ fontSize: 15.5, fontWeight: 700, color: 'var(--gold)' }}>
                        {d.title_zh}
                      </div>
                      {showEnglish && d.title_en !== d.title_zh && (
                        <div style={{ fontSize: 11.5, color: 'var(--text-muted)', fontWeight: 400 }}>
                          {d.title_en}
                        </div>
                      )}
                    </div>
                    <div style={{ display: 'flex', gap: 4, flexShrink: 0 }}>
                      <button
                        type="button"
                        className="row-btn"
                        onClick={() => onOpenDecision(d.id)}
                        title="查看完整详情"
                      >
                        <ExternalLink size={12} />
                      </button>
                      <button
                        type="button"
                        className="row-btn"
                        onClick={() => onRemoveCompare(d.id)}
                        title="移出对比"
                      >
                        <X size={12} />
                      </button>
                    </div>
                  </div>
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            <tr>
              <th className="field-col">专题 / 分组 / DLC</th>
              {decisions.map((d) => (
                <td key={d.id}>
                  <div className="badge-row" style={{ marginTop: 0 }}>
                    <span className="mini-badge major">{d.topic_zh}</span>
                    <span className="mini-badge">{d.group_name_zh}</span>
                    {d.dlc_tags.map((t) => (
                      <span key={t} className="mini-badge dlc">
                        {t}
                      </span>
                    ))}
                  </div>
                </td>
              ))}
            </tr>

            <tr>
              <th className="field-col">花费与冷却</th>
              {decisions.map((d) => (
                <td key={d.id}>
                  <div className="cost-stack">
                    {d.cost.map((c, i) => (
                      <div key={i} className="cost-chip">
                        <span>{c.label}</span>
                        <strong>{c.amount}</strong>
                      </div>
                    ))}
                    {d.minimum_cost.map((c, i) => (
                      <div key={`m-${i}`} className="cost-chip">
                        <span>最低{c.label}</span>
                        <strong>{c.amount}</strong>
                      </div>
                    ))}
                    {d.cooldown && <span className="mini-badge">冷却：{d.cooldown}</span>}
                    {d.cost.length === 0 && d.minimum_cost.length === 0 && !d.cooldown && (
                      <span style={{ color: 'var(--text-muted)' }}>无花费 / 无冷却</span>
                    )}
                  </div>
                </td>
              ))}
            </tr>

            <tr>
              <th className="field-col">决议提示 / 描述</th>
              {decisions.map((d) => (
                <td key={d.id}>
                  {d.tooltip_zh && (
                    <div style={{ color: 'var(--gold)', marginBottom: 6, fontWeight: 500 }}>
                      {d.tooltip_zh}
                    </div>
                  )}
                  <div style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>
                    {d.desc_zh || '—'}
                  </div>
                </td>
              ))}
            </tr>

            <tr>
              <th className="field-col">显现条件</th>
              {decisions.map((d) => (
                <td key={d.id}>
                  <LogicTree
                    nodes={d.is_shown}
                    eventsMap={eventsMap}
                    onSelectEvent={onOpenEvent}
                    emptyText="默认可见"
                  />
                </td>
              ))}
            </tr>

            <tr>
              <th className="field-col">生效条件</th>
              {decisions.map((d) => (
                <td key={d.id}>
                  <LogicTree
                    nodes={[...d.is_valid, ...d.is_valid_showing_failures_only]}
                    eventsMap={eventsMap}
                    onSelectEvent={onOpenEvent}
                    emptyText="无额外门槛"
                  />
                </td>
              ))}
            </tr>

            <tr>
              <th className="field-col">执行效果</th>
              {decisions.map((d) => (
                <td key={d.id}>
                  <LogicTree
                    nodes={d.effect}
                    eventsMap={eventsMap}
                    onSelectEvent={onOpenEvent}
                    emptyText="主要通过关联事件触发"
                  />
                </td>
              ))}
            </tr>

            <tr>
              <th className="field-col">关联事件与选项</th>
              {decisions.map((d) => {
                const evs = d.all_linked_events.map((id) => eventsMap[id]).filter(Boolean);
                return (
                  <td key={d.id}>
                    {evs.length === 0 ? (
                      <span style={{ color: 'var(--text-muted)' }}>无关联事件</span>
                    ) : (
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                        {evs.map((ev) => (
                          <div key={ev.id}>
                            <button
                              type="button"
                              className="event-link-chip"
                              onClick={() => onOpenEvent(ev.id)}
                            >
                              <Sparkles size={11} />
                              <span>{ev.title_zh}</span>
                            </button>
                            {ev.options.length > 0 && (
                              <div className="badge-row" style={{ marginTop: 3 }}>
                                {ev.options.map((o) => (
                                  <span key={o.index} className="mini-badge">
                                    {o.index}. {o.name_zh}
                                  </span>
                                ))}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </td>
                );
              })}
            </tr>

            <tr>
              <th className="field-col">关联词条（金色为共同项）</th>
              {decisions.map((d) => {
                const flatTags = Object.values(d.entities || {}).flat();
                return (
                  <td key={d.id}>
                    {flatTags.length === 0 ? (
                      <span style={{ color: 'var(--text-muted)' }}>—</span>
                    ) : (
                      <div className="badge-row" style={{ marginTop: 0 }}>
                        {flatTags.map((tag, i) => (
                          <span
                            key={`${tag}-${i}`}
                            className={`mini-badge ${(tagCounts[tag] || 0) >= 2 ? 'shared-tag' : ''}`}
                          >
                            {tag}
                          </span>
                        ))}
                      </div>
                    )}
                  </td>
                );
              })}
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}

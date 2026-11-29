import { ExternalLink, ScrollText } from 'lucide-react';
import type { Decision, LinkedEvent } from '../types';

interface EventsTableProps {
  events: LinkedEvent[];
  decisionsMap: Record<string, Decision>;
  showEnglish: boolean;
  onOpenEvent: (eventId: string) => void;
  onOpenDecision: (decisionId: string) => void;
}

export function EventsTable({
  events,
  decisionsMap,
  showEnglish,
  onOpenEvent,
  onOpenDecision,
}: EventsTableProps) {
  if (events.length === 0) {
    return <div className="empty-state">没有找到匹配的关联事件</div>;
  }

  return (
    <section className="wiki-chapter">
      <div className="table-wrap">
        <table className="wiki-table">
          <thead>
            <tr>
              <th style={{ width: '24%', minWidth: 210 }}>事件名称与 ID</th>
              <th style={{ width: '22%', minWidth: 190 }}>来源决议（点击查看）</th>
              <th style={{ width: '24%', minWidth: 210 }}>剧情摘要</th>
              <th style={{ width: '30%', minWidth: 240 }}>玩家选项与后续跳转</th>
            </tr>
          </thead>
          <tbody>
            {events.map((ev) => {
              const parents = ev.referenced_by_decisions
                .map((id) => decisionsMap[id])
                .filter(Boolean);
              return (
                <tr key={ev.id}>
                  <td>
                    <span
                      className="dec-cell-title"
                      role="button"
                      tabIndex={0}
                      onClick={() => onOpenEvent(ev.id)}
                      onKeyDown={(e) => e.key === 'Enter' && onOpenEvent(ev.id)}
                    >
                      {ev.title_zh}
                    </span>
                    {showEnglish && ev.title_en !== ev.title_zh && (
                      <div className="dec-cell-en">{ev.title_en}</div>
                    )}
                    <div className="badge-row">
                      <span className="mini-badge event">
                        <ScrollText size={10} /> {ev.is_hidden ? '隐藏事件' : ev.type_zh}
                      </span>
                      <span className="mini-badge">{ev.id}</span>
                    </div>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="row-btn"
                        onClick={() => onOpenEvent(ev.id)}
                      >
                        <ExternalLink size={11} /> 完整事件详情
                      </button>
                    </div>
                  </td>

                  <td>
                    <div className="badge-row" style={{ marginTop: 0 }}>
                      {parents.slice(0, 4).map((dec) => (
                        <button
                          key={dec.id}
                          type="button"
                          className="row-btn"
                          style={{ borderColor: 'var(--border-gold)', color: 'var(--gold)' }}
                          onClick={() => onOpenDecision(dec.id)}
                        >
                          {dec.title_zh}
                        </button>
                      ))}
                      {parents.length > 4 && (
                        <span className="mini-badge">+{parents.length - 4} 个决议</span>
                      )}
                    </div>
                  </td>

                  <td>
                    {ev.descs[0]?.text_zh ? (
                      <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                        {ev.descs[0].text_zh.length > 100
                          ? `${ev.descs[0].text_zh.slice(0, 100)}…`
                          : ev.descs[0].text_zh}
                      </div>
                    ) : (
                      <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                        {ev.is_hidden ? '无剧情弹窗（后台逻辑）' : '—'}
                      </span>
                    )}
                  </td>

                  <td>
                    {ev.options.length > 0 ? (
                      <ul className="cell-ul" style={{ marginBottom: 4 }}>
                        {ev.options.map((o) => (
                          <li key={o.index}>
                            <strong>选项 {o.index}：</strong>
                            {o.name_zh}
                            {o.effects.length > 0 && (
                              <span style={{ color: 'var(--text-muted)', marginLeft: 5 }}>
                                （{o.effects.slice(0, 2).map((e) => e.text).join('；')}）
                              </span>
                            )}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>无玩家选项</span>
                    )}

                    {ev.triggered_events.length > 0 && (
                      <div className="badge-row">
                        {ev.triggered_events.slice(0, 3).map((tid) => (
                          <button
                            key={tid}
                            type="button"
                            className="event-link-chip"
                            onClick={() => onOpenEvent(tid)}
                          >
                            → {tid}
                          </button>
                        ))}
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

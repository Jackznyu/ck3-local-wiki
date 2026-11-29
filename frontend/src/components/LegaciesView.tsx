import { useMemo } from 'react';
import { Code2 } from 'lucide-react';
import type { LegaciesPayload } from '../typesPhase3';

interface LegaciesViewProps {
  data: LegaciesPayload;
  query: string;
  showEnglish: boolean;
  onOpenRaw: (title: string, subtitle: string, raw: string) => void;
}

export function LegaciesView({ data, query, showEnglish, onOpenRaw }: LegaciesViewProps) {
  const q = query.trim().toLowerCase();

  const filteredTracks = useMemo(() => {
    if (!q) return data.tracks;
    return data.tracks.filter(
      (tr) =>
        tr.name_zh.toLowerCase().includes(q) ||
        tr.name_en.toLowerCase().includes(q) ||
        tr.desc_zh.toLowerCase().includes(q) ||
        tr.perks.some(
          (p) =>
            p.name_zh.toLowerCase().includes(q) ||
            p.modifiers.some((m) => m.toLowerCase().includes(q)) ||
            p.effects.some((e) => e.toLowerCase().includes(q))
        )
    );
  }, [data.tracks, q]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <main className="wiki-scroll">
        {filteredTracks.length === 0 && <div className="empty-state">没有找到匹配的宗族传承</div>}

        {filteredTracks.map((track) => (
          <section key={track.id} className="wiki-chapter">
            <div className="legacy-track-banner">
              {track.image_url && (
                <img
                  src={track.image_url}
                  alt={track.name_zh}
                  className="legacy-track-img"
                  loading="lazy"
                />
              )}
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
                  <div>
                    <h2 style={{ margin: 0, fontSize: 18, color: 'var(--gold)' }}>{track.name_zh}</h2>
                    {showEnglish && track.name_en !== track.name_zh && (
                      <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{track.name_en}</div>
                    )}
                  </div>
                  <span className="nav-badge">{track.perks.length} 级传承</span>
                </div>
                {track.desc_zh && (
                  <div style={{ marginTop: 6, fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                    {track.desc_zh}
                  </div>
                )}
                {track.is_shown.length > 0 && (
                  <div className="badge-row" style={{ marginTop: 6 }}>
                    {track.is_shown.slice(0, 3).map((cond, idx) => (
                      <span key={idx} className="mini-badge dlc">
                        解锁条件：{cond.text}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="table-wrap">
              <table className="wiki-table">
                <thead>
                  <tr>
                    <th style={{ width: '24%', minWidth: 200 }}>等级与传承名称</th>
                    <th style={{ width: '36%', minWidth: 250 }}>属性与修正加成</th>
                    <th style={{ width: '40%', minWidth: 260 }}>特殊解锁效果与描述</th>
                  </tr>
                </thead>
                <tbody>
                  {track.perks.map((pk) => (
                    <tr key={pk.id}>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <span className="option-index">{pk.tier}</span>
                          <div>
                            <div className="dec-cell-title" style={{ cursor: 'default' }}>
                              {pk.name_zh}
                            </div>
                            {showEnglish && pk.name_en !== pk.name_zh && (
                              <div className="dec-cell-en">{pk.name_en}</div>
                            )}
                          </div>
                        </div>
                        <div className="row-actions">
                          <button
                            type="button"
                            className="row-btn"
                            onClick={() => onOpenRaw(pk.name_zh, pk.id, pk.raw_script)}
                          >
                            <Code2 size={11} /> 原始脚本
                          </button>
                        </div>
                      </td>

                      <td>
                        {pk.modifiers.length > 0 ? (
                          <ul className="cell-ul">
                            {pk.modifiers.map((m, i) => (
                              <li key={i}>{m}</li>
                            ))}
                          </ul>
                        ) : (
                          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>无直接数值修正</span>
                        )}
                      </td>

                      <td>
                        {pk.effects.length > 0 && (
                          <ul className="cell-ul">
                            {pk.effects.map((e, i) => (
                              <li key={i} className="is-tooltip">
                                {e}
                              </li>
                            ))}
                          </ul>
                        )}
                        {pk.desc_zh && (
                          <div style={{ fontSize: 12, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                            {pk.desc_zh}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ))}
      </main>
    </div>
  );
}

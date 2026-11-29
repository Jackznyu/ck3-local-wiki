import { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Code2 } from 'lucide-react';
import type { MaaPayload } from '../typesPhase3';

type MaaSort = 'default' | 'damage' | 'toughness' | 'pursuit' | 'siege' | 'pinyin';
const zhCollator = new Intl.Collator('zh-Hans-CN');

interface MaaViewProps {
  data: MaaPayload;
  query: string;
  showEnglish: boolean;
  onOpenRaw: (title: string, subtitle: string, raw: string) => void;
}

export function MaaView({ data, query, showEnglish, onOpenRaw }: MaaViewProps) {
  const [typeFilter, setTypeFilter] = useState('all');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [sortBy, setSortBy] = useState<MaaSort>('default');
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const sourceTags = useMemo(() => {
    const s = new Set<string>();
    for (const m of data.maa) s.add(m.source_tag);
    return Array.from(s);
  }, [data.maa]);

  const q = query.trim().toLowerCase();

  const filtered = useMemo(() => {
    return data.maa.filter((m) => {
      if (typeFilter !== 'all' && m.type_zh !== typeFilter) return false;
      if (sourceFilter !== 'all' && m.source_tag !== sourceFilter) return false;
      if (!q) return true;
      return (
        m.name_zh.toLowerCase().includes(q) ||
        m.name_en.toLowerCase().includes(q) ||
        m.id.toLowerCase().includes(q) ||
        m.type_zh.toLowerCase().includes(q) ||
        m.desc_zh.toLowerCase().includes(q) ||
        m.counters.some((c) => c.toLowerCase().includes(q)) ||
        m.terrain_bonuses.some((t) => t.toLowerCase().includes(q))
      );
    });
  }, [data.maa, typeFilter, sourceFilter, q]);

  const groups = useMemo(() => {
    const m = new Map<string, { order: number; items: typeof filtered }>();
    for (const item of filtered) {
      const existing = m.get(item.type_zh);
      if (existing) existing.items.push(item);
      else m.set(item.type_zh, { order: item.type_order, items: [item] });
    }
    for (const grp of m.values()) {
      grp.items.sort((a, b) => {
        if (sortBy === 'damage') return b.damage - a.damage || zhCollator.compare(a.name_zh, b.name_zh);
        if (sortBy === 'toughness') return b.toughness - a.toughness || zhCollator.compare(a.name_zh, b.name_zh);
        if (sortBy === 'pursuit') return b.pursuit - a.pursuit || zhCollator.compare(a.name_zh, b.name_zh);
        if (sortBy === 'siege') return b.siege_value - a.siege_value || zhCollator.compare(a.name_zh, b.name_zh);
        if (sortBy === 'pinyin') return zhCollator.compare(a.name_zh, b.name_zh);
        return b.damage - a.damage || b.toughness - a.toughness || zhCollator.compare(a.name_zh, b.name_zh);
      });
    }
    return Array.from(m.entries())
      .sort((a, b) => a[1].order - b[1].order)
      .map(([k, v]) => [k, v.items] as const);
  }, [filtered, sortBy]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div className="topbar" style={{ paddingTop: 8, paddingBottom: 10 }}>
        <div className="topbar-row">
          <select className="filter-select" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="all">全部兵种类别 ({data.types.length})</option>
            {data.types.map((t) => (
              <option key={t.name} value={t.name}>
                {t.name} ({t.count})
              </option>
            ))}
          </select>

          <select className="filter-select" value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
            <option value="all">全部来源类型</option>
            {sourceTags.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select className="filter-select" value={sortBy} onChange={(e) => setSortBy(e.target.value as MaaSort)}>
            <option value="default">默认排序（兵种类型 + 攻击）</option>
            <option value="damage">攻击力：高 → 低</option>
            <option value="toughness">防御力：高 → 低</option>
            <option value="pursuit">追击力：高 → 低</option>
            <option value="siege">攻城值：高 → 低</option>
            <option value="pinyin">中文拼音 A → Z</option>
          </select>

          <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
            显示 {filtered.length} 种兵种
          </div>
        </div>
      </div>

      <main className="wiki-scroll">
        {groups.map(([typeZh, items]) => {
          const cid = `maa-${typeZh}`;
          const isCol = Boolean(collapsed[cid]);
          return (
            <section key={cid} className="wiki-chapter">
              <button
                type="button"
                className="chapter-header"
                onClick={() => setCollapsed((p) => ({ ...p, [cid]: !p[cid] }))}
              >
                <span className="chapter-title">
                  {isCol ? <ChevronRight size={16} /> : <ChevronDown size={16} />}
                  <span>{typeZh}</span>
                </span>
                <span className="nav-badge">{items.length} 种</span>
              </button>

              {!isCol && (
                <div className="table-wrap">
                  <table className="wiki-table">
                    <thead>
                      <tr>
                        <th style={{ width: '27%', minWidth: 230 }}>兵种与立绘</th>
                        <th style={{ width: '23%', minWidth: 200 }}>战斗面板（攻/防/追/掩/编制）</th>
                        <th style={{ width: '26%', minWidth: 210 }}>克制关系与地形加成</th>
                        <th style={{ width: '24%', minWidth: 200 }}>招募/维护花费与条件</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((m) => (
                        <tr key={m.id}>
                          <td>
                            <div className="media-row">
                              {m.image_url && (
                                <img
                                  src={m.image_url}
                                  alt={m.name_zh}
                                  className="ck3-icon-maa"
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
                                <div className="badge-row">
                                  <span className="mini-badge major">{m.source_tag}</span>
                                </div>
                              </div>
                            </div>
                            {m.desc_zh && (
                              <div className="dec-cell-tooltip">
                                {m.desc_zh.length > 78 ? `${m.desc_zh.slice(0, 78)}…` : m.desc_zh}
                              </div>
                            )}
                            <div className="row-actions">
                              <button
                                type="button"
                                className="row-btn"
                                onClick={() => onOpenRaw(m.name_zh, `${m.id} · ${m.source_file}`, m.raw_script)}
                              >
                                <Code2 size={11} /> 原始脚本
                              </button>
                            </div>
                          </td>

                          <td>
                            <div className="stat-pill-grid">
                              <span className="mini-badge major">⚔️ 攻击 {m.damage}</span>
                              <span className="mini-badge event">🛡️ 防御 {m.toughness}</span>
                              {m.pursuit > 0 && <span className="mini-badge">🏇 追击 {m.pursuit}</span>}
                              {m.screen > 0 && <span className="mini-badge">🌫️ 掩护 {m.screen}</span>}
                              {m.siege_value > 0 && (
                                <span className="mini-badge dlc">
                                  🏰 攻城 {m.siege_value}（{m.siege_tier}级）
                                </span>
                              )}
                              <span className="mini-badge">编制 {m.stack} 人</span>
                              {m.max_regiments && <span className="mini-badge">上限 {m.max_regiments} 队</span>}
                            </div>
                          </td>

                          <td>
                            {m.counters.length > 0 && (
                              <div style={{ marginBottom: 6 }}>
                                <span className="cell-section-tag valid">克制</span>
                                <div className="badge-row" style={{ marginTop: 2 }}>
                                  {m.counters.map((c, i) => (
                                    <span key={i} className="mini-badge reason">
                                      {c}
                                    </span>
                                  ))}
                                </div>
                              </div>
                            )}
                            {m.terrain_bonuses.length > 0 && (
                              <ul className="cell-ul">
                                {m.terrain_bonuses.map((tb, i) => (
                                  <li key={i}>{tb}</li>
                                ))}
                              </ul>
                            )}
                            {m.counters.length === 0 && m.terrain_bonuses.length === 0 && (
                              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>—</span>
                            )}
                          </td>

                          <td>
                            <div className="cost-stack" style={{ marginBottom: 6 }}>
                              {m.buy_cost && (
                                <div className="cost-chip">
                                  <span>招募</span>
                                  <strong>{m.buy_cost}</strong>
                                </div>
                              )}
                              {m.low_maint && (
                                <span className="mini-badge">平时维护：{m.low_maint}</span>
                              )}
                              {m.high_maint && (
                                <span className="mini-badge">征召维护：{m.high_maint}</span>
                              )}
                            </div>
                            {m.can_recruit.length > 0 && (
                              <ul className="cell-ul">
                                {m.can_recruit.slice(0, 3).map((n, i) => (
                                  <li key={i}>{n.text}</li>
                                ))}
                              </ul>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          );
        })}
      </main>
    </div>
  );
}

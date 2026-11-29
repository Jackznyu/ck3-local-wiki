import { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Code2 } from 'lucide-react';
import type { Decision } from '../types';
import type { TraitsPayload } from '../typesPhase2';

type TraitSort = 'default' | 'cost_desc' | 'cost_asc' | 'decisions' | 'pinyin';
const zhCollator = new Intl.Collator('zh-Hans-CN');

interface TraitsViewProps {
  data: TraitsPayload;
  decisionsMap: Record<string, Decision>;
  query: string;
  showEnglish: boolean;
  onQueryChange: (q: string) => void;
  onOpenDecision: (id: string) => void;
  onOpenRaw: (title: string, subtitle: string, raw: string) => void;
}

export function TraitsView({
  data,
  decisionsMap,
  query,
  showEnglish,
  onQueryChange,
  onOpenDecision,
  onOpenRaw,
}: TraitsViewProps) {
  const [catFilter, setCatFilter] = useState('all');
  const [sortBy, setSortBy] = useState<TraitSort>('default');
  const [onlyGenetic, setOnlyGenetic] = useState(false);
  const [onlyWithTracks, setOnlyWithTracks] = useState(false);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const q = query.trim().toLowerCase();

  const filteredTraits = useMemo(() => {
    return data.traits.filter((t) => {
      if (catFilter !== 'all' && t.category_zh !== catFilter) return false;
      if (onlyGenetic && !t.is_genetic) return false;
      if (onlyWithTracks && t.tracks.length === 0) return false;
      if (!q) return true;
      return (
        t.name_zh.toLowerCase().includes(q) ||
        t.name_en.toLowerCase().includes(q) ||
        t.id.toLowerCase().includes(q) ||
        t.desc_zh.toLowerCase().includes(q) ||
        t.category_zh.toLowerCase().includes(q) ||
        t.modifiers.some((m) => m.toLowerCase().includes(q))
      );
    });
  }, [data.traits, catFilter, onlyGenetic, onlyWithTracks, q]);

  const groups = useMemo(() => {
    const m = new Map<string, { order: number; items: typeof filteredTraits }>();
    for (const t of filteredTraits) {
      const existing = m.get(t.category_zh);
      if (existing) existing.items.push(t);
      else m.set(t.category_zh, { order: t.category_order ?? 99, items: [t] });
    }
    for (const grp of m.values()) {
      grp.items.sort((a, b) => {
        if (sortBy === 'cost_desc') {
          return (b.ruler_designer_cost ?? -999) - (a.ruler_designer_cost ?? -999) || zhCollator.compare(a.name_zh, b.name_zh);
        }
        if (sortBy === 'cost_asc') {
          return (a.ruler_designer_cost ?? 9999) - (b.ruler_designer_cost ?? 9999) || zhCollator.compare(a.name_zh, b.name_zh);
        }
        if (sortBy === 'decisions') {
          return b.related_decisions.length - a.related_decisions.length || zhCollator.compare(a.name_zh, b.name_zh);
        }
        if (sortBy === 'pinyin') {
          return zhCollator.compare(a.name_zh, b.name_zh);
        }
        // Default: keep same-group tiered traits (e.g. 1-4 star education) together by level, then Pinyin
        const ga = a.group || a.name_zh;
        const gb = b.group || b.name_zh;
        if (ga === gb) return (a.level ?? 0) - (b.level ?? 0);
        return zhCollator.compare(a.name_zh, b.name_zh);
      });
    }
    return Array.from(m.entries())
      .sort((a, b) => a[1].order - b[1].order)
      .map(([k, v]) => [k, v.items] as const);
  }, [filteredTraits, sortBy]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div className="topbar" style={{ paddingTop: 8, paddingBottom: 10 }}>
        <div className="topbar-row">
          <select
            className="filter-select"
            value={catFilter}
            onChange={(e) => setCatFilter(e.target.value)}
          >
            <option value="all">全部特质分类 ({data.categories.length})</option>
            {data.categories.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name} ({c.count})
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as TraitSort)}
            title="排序方式"
          >
            <option value="default">默认排序（同系星级 + 拼音）</option>
            <option value="cost_desc">捏人点数：高 → 低</option>
            <option value="cost_asc">捏人点数：低 → 高</option>
            <option value="decisions">按相关决议数</option>
            <option value="pinyin">中文拼音 A → Z</option>
          </select>

          <button
            type="button"
            className={`chip-toggle ${onlyGenetic ? 'on' : ''}`}
            onClick={() => setOnlyGenetic((v) => !v)}
          >
            仅看可遗传特质
          </button>

          <button
            type="button"
            className={`chip-toggle ${onlyWithTracks ? 'on' : ''}`}
            onClick={() => setOnlyWithTracks((v) => !v)}
          >
            仅看经验进阶特质
          </button>

          <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
            显示 {filteredTraits.length} 个特质
          </div>
        </div>
      </div>

      <main className="wiki-scroll">
        {groups.map(([cat, items]) => {
          const cid = `trait-${cat}`;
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
                  <span>{cat}</span>
                </span>
                <span className="nav-badge">{items.length} 个特质</span>
              </button>

              {!isCol && (
                <div className="table-wrap">
                  <table className="wiki-table">
                    <thead>
                      <tr>
                        <th style={{ width: '22%', minWidth: 190 }}>特质名称与标签</th>
                        <th style={{ width: '34%', minWidth: 250 }}>属性修正与经验进阶</th>
                        <th style={{ width: '18%', minWidth: 150 }}>互斥特质</th>
                        <th style={{ width: '26%', minWidth: 220 }}>描述与相关决议</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((t) => (
                        <tr key={t.id}>
                          <td>
                            <div className="media-row">
                              {t.image_url && (
                                <img
                                  src={t.image_url}
                                  alt={t.name_zh}
                                  className="ck3-icon-trait"
                                  loading="lazy"
                                />
                              )}
                              <div style={{ minWidth: 0 }}>
                                <div className="dec-cell-title" style={{ cursor: 'default' }}>
                                  {t.name_zh}
                                </div>
                                {showEnglish && t.name_en !== t.name_zh && (
                                  <div className="dec-cell-en">{t.name_en}</div>
                                )}
                              </div>
                            </div>
                            <div className="badge-row">
                              <span className="mini-badge">{t.id}</span>
                              {t.ruler_designer_cost !== null && (
                                <span className="mini-badge major">捏人 {t.ruler_designer_cost} 点</span>
                              )}
                              {t.is_genetic && <span className="mini-badge dlc">可遗传</span>}
                              {t.is_good && <span className="mini-badge reason">正面</span>}
                            </div>
                            <div className="row-actions">
                              <button
                                type="button"
                                className="row-btn"
                                onClick={() => onOpenRaw(t.name_zh, `${t.id} · ${t.source_file}`, t.raw_script)}
                              >
                                <Code2 size={11} /> 原始脚本
                              </button>
                            </div>
                          </td>

                          <td>
                            {t.modifiers.length > 0 && (
                              <ul className="cell-ul">
                                {t.modifiers.map((m, i) => (
                                  <li key={i}>{m}</li>
                                ))}
                              </ul>
                            )}
                            {t.tracks.map((tr) => (
                              <div key={tr.id} style={{ marginTop: 6 }}>
                                <span className="cell-section-tag eff">进阶路线：{tr.name_zh}</span>
                                <ul className="cell-ul">
                                  {tr.tiers.map((tier, ti) => (
                                    <li key={ti}>
                                      <strong>XP {tier.xp}：</strong>
                                      {tier.modifiers.join('；')}
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            ))}
                            {t.modifiers.length === 0 && t.tracks.length === 0 && (
                              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>特殊标记/剧情特质</span>
                            )}
                          </td>

                          <td>
                            <div className="badge-row" style={{ marginTop: 0 }}>
                              {t.opposites.map((op) => (
                                <button
                                  key={op.id}
                                  type="button"
                                  className="row-btn"
                                  onClick={() => onQueryChange(op.name_zh)}
                                >
                                  {op.name_zh}
                                </button>
                              ))}
                              {t.opposites.length === 0 && (
                                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>—</span>
                              )}
                            </div>
                          </td>

                          <td>
                            {t.desc_zh && (
                              <div className="dec-cell-tooltip" style={{ marginTop: 0, marginBottom: 6 }}>
                                {t.desc_zh.length > 90 ? `${t.desc_zh.slice(0, 90)}…` : t.desc_zh}
                              </div>
                            )}
                            {t.related_decisions.length > 0 && (
                              <div className="badge-row">
                                {t.related_decisions.slice(0, 4).map((did) => (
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
                                {t.related_decisions.length > 4 && (
                                  <span className="mini-badge">+{t.related_decisions.length - 4} 决议</span>
                                )}
                              </div>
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

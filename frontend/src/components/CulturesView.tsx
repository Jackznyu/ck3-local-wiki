import { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Code2, Sparkles } from 'lucide-react';
import type { Decision } from '../types';
import type { CulturesPayload } from '../typesPhase2';

type SubTab = 'cultures' | 'traditions' | 'innovations';
type CultureSort = 'default' | 'pinyin' | 'decisions' | 'traditions';

const zhCollator = new Intl.Collator('zh-Hans-CN');

interface CulturesViewProps {
  data: CulturesPayload;
  decisionsMap: Record<string, Decision>;
  query: string;
  showEnglish: boolean;
  onQueryChange: (q: string) => void;
  onOpenDecision: (id: string) => void;
  onOpenRaw: (title: string, subtitle: string, raw: string) => void;
}

export function CulturesView({
  data,
  decisionsMap,
  query,
  showEnglish,
  onQueryChange,
  onOpenDecision,
  onOpenRaw,
}: CulturesViewProps) {
  const [subTab, setSubTab] = useState<SubTab>('cultures');
  const [sortBy, setSortBy] = useState<CultureSort>('default');
  const [heritageFilter, setHeritageFilter] = useState('all');
  const [catFilter, setCatFilter] = useState('all');
  const [eraFilter, setEraFilter] = useState('all');
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const culturesMap = useMemo(() => {
    const m: Record<string, string> = {};
    for (const c of data.cultures) m[c.id] = c.name_zh;
    return m;
  }, [data.cultures]);

  const q = query.trim().toLowerCase();

  const filteredCultures = useMemo(() => {
    return data.cultures.filter((c) => {
      if (heritageFilter !== 'all' && c.heritage_zh !== heritageFilter) return false;
      if (!q) return true;
      return (
        c.name_zh.toLowerCase().includes(q) ||
        c.name_en.toLowerCase().includes(q) ||
        c.id.toLowerCase().includes(q) ||
        c.heritage_zh.toLowerCase().includes(q) ||
        c.ethos_zh.toLowerCase().includes(q) ||
        c.language_zh.toLowerCase().includes(q) ||
        c.traditions.some((t) => t.name_zh.toLowerCase().includes(q))
      );
    });
  }, [data.cultures, heritageFilter, q]);

  const cultureGroups = useMemo(() => {
    const m = new Map<string, typeof filteredCultures>();
    for (const c of filteredCultures) {
      const k = c.heritage_zh || '其他传承';
      const arr = m.get(k);
      if (arr) arr.push(c);
      else m.set(k, [c]);
    }
    for (const arr of m.values()) {
      arr.sort((a, b) => {
        if (sortBy === 'decisions') {
          return b.related_decisions.length - a.related_decisions.length || zhCollator.compare(a.name_zh, b.name_zh);
        }
        if (sortBy === 'traditions') {
          return b.traditions.length - a.traditions.length || zhCollator.compare(a.name_zh, b.name_zh);
        }
        return zhCollator.compare(a.name_zh, b.name_zh);
      });
    }
    return Array.from(m.entries()).sort((a, b) =>
      sortBy === 'pinyin'
        ? zhCollator.compare(a[0], b[0])
        : b[1].length - a[1].length || zhCollator.compare(a[0], b[0])
    );
  }, [filteredCultures, sortBy]);

  const filteredTraditions = useMemo(() => {
    return data.traditions.filter((t) => {
      if (catFilter !== 'all' && t.category_zh !== catFilter) return false;
      if (!q) return true;
      return (
        t.name_zh.toLowerCase().includes(q) ||
        t.name_en.toLowerCase().includes(q) ||
        t.id.toLowerCase().includes(q) ||
        t.desc_zh.toLowerCase().includes(q) ||
        t.parameters.some((p) => p.toLowerCase().includes(q)) ||
        t.modifiers.some((m) => m.toLowerCase().includes(q))
      );
    });
  }, [data.traditions, catFilter, q]);

  const traditionGroups = useMemo(() => {
    const m = new Map<string, { order: number; items: typeof filteredTraditions }>();
    for (const t of filteredTraditions) {
      const k = t.category_zh;
      const existing = m.get(k);
      if (existing) existing.items.push(t);
      else m.set(k, { order: t.category_order ?? 9, items: [t] });
    }
    for (const grp of m.values()) {
      grp.items.sort((a, b) => {
        if (sortBy === 'pinyin') return zhCollator.compare(a.name_zh, b.name_zh);
        return b.used_by_cultures.length - a.used_by_cultures.length || zhCollator.compare(a.name_zh, b.name_zh);
      });
    }
    return Array.from(m.entries())
      .sort((a, b) => a[1].order - b[1].order)
      .map(([k, v]) => [k, v.items] as const);
  }, [filteredTraditions, sortBy]);

  const filteredInnovations = useMemo(() => {
    return data.innovations.filter((i) => {
      if (eraFilter !== 'all' && i.era_zh !== eraFilter) return false;
      if (!q) return true;
      return (
        i.name_zh.toLowerCase().includes(q) ||
        i.name_en.toLowerCase().includes(q) ||
        i.id.toLowerCase().includes(q) ||
        i.desc_zh.toLowerCase().includes(q) ||
        i.region_zh.toLowerCase().includes(q) ||
        i.unlocks.some((u) => u.toLowerCase().includes(q)) ||
        i.modifiers.some((m) => m.toLowerCase().includes(q))
      );
    });
  }, [data.innovations, eraFilter, q]);

  const innovationGroups = useMemo(() => {
    const m = new Map<string, { order: number; items: typeof filteredInnovations }>();
    for (const i of filteredInnovations) {
      const existing = m.get(i.era_zh);
      if (existing) existing.items.push(i);
      else m.set(i.era_zh, { order: i.era_order, items: [i] });
    }
    for (const grp of m.values()) {
      grp.items.sort((a, b) =>
        sortBy === 'pinyin'
          ? zhCollator.compare(a.name_zh, b.name_zh)
          : zhCollator.compare(a.group_zh, b.group_zh) || zhCollator.compare(a.name_zh, b.name_zh)
      );
    }
    return Array.from(m.entries()).sort((a, b) => a[1].order - b[1].order);
  }, [filteredInnovations, sortBy]);

  const jumpToTradition = (tradName: string) => {
    setSubTab('traditions');
    setCatFilter('all');
    onQueryChange(tradName);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      {/* Sub-navigation & filters */}
      <div className="topbar" style={{ paddingTop: 8, paddingBottom: 10 }}>
        <div className="topbar-row">
          <div className="segmented">
            <button
              type="button"
              className={subTab === 'cultures' ? 'on' : ''}
              onClick={() => setSubTab('cultures')}
            >
              文化总表 ({data.cultures.length})
            </button>
            <button
              type="button"
              className={subTab === 'traditions' ? 'on' : ''}
              onClick={() => setSubTab('traditions')}
            >
              文化传统 ({data.traditions.length})
            </button>
            <button
              type="button"
              className={subTab === 'innovations' ? 'on' : ''}
              onClick={() => setSubTab('innovations')}
            >
              文化革新 ({data.innovations.length})
            </button>
          </div>

          {subTab === 'cultures' && (
            <select
              className="filter-select"
              value={heritageFilter}
              onChange={(e) => setHeritageFilter(e.target.value)}
            >
              <option value="all">全部文化传承 ({data.heritages.length})</option>
              {data.heritages.map((h) => (
                <option key={h.name} value={h.name}>
                  {h.name} ({h.count})
                </option>
              ))}
            </select>
          )}

          {subTab === 'traditions' && (
            <select
              className="filter-select"
              value={catFilter}
              onChange={(e) => setCatFilter(e.target.value)}
            >
              <option value="all">全部传统分类</option>
              {data.tradition_categories.map((c) => (
                <option key={c.name} value={c.name}>
                  {c.name} ({c.count})
                </option>
              ))}
            </select>
          )}

          {subTab === 'innovations' && (
            <select
              className="filter-select"
              value={eraFilter}
              onChange={(e) => setEraFilter(e.target.value)}
            >
              <option value="all">全部时代</option>
              {data.eras.map((e) => (
                <option key={e.name} value={e.name}>
                  {e.name} ({e.count})
                </option>
              ))}
            </select>
          )}

          <select
            className="filter-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as CultureSort)}
            title="排序方式"
          >
            <option value="default">默认排序（热门/分类优先）</option>
            <option value="pinyin">中文拼音 A → Z</option>
            {subTab === 'cultures' && <option value="decisions">按相关决议数</option>}
            {subTab === 'cultures' && <option value="traditions">按初始传统数</option>}
          </select>

          <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
            {subTab === 'cultures' && `显示 ${filteredCultures.length} 个文化`}
            {subTab === 'traditions' && `显示 ${filteredTraditions.length} 个传统`}
            {subTab === 'innovations' && `显示 ${filteredInnovations.length} 个革新`}
          </div>
        </div>
      </div>

      <main className="wiki-scroll">
        {/* SubTab 1: Cultures */}
        {subTab === 'cultures' &&
          cultureGroups.map(([heritage, items]) => {
            const cid = `cult-${heritage}`;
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
                    <span>{heritage}传承</span>
                  </span>
                  <span className="nav-badge">{items.length} 个文化</span>
                </button>
                {!isCol && (
                  <div className="table-wrap">
                    <table className="wiki-table">
                      <thead>
                        <tr>
                          <th style={{ width: '22%', minWidth: 180 }}>文化名称</th>
                          <th style={{ width: '20%', minWidth: 160 }}>理念 / 语言 / 尚武</th>
                          <th style={{ width: '36%', minWidth: 260 }}>初始文化传统（点击查详情）</th>
                          <th style={{ width: '22%', minWidth: 180 }}>相关决议与脚本</th>
                        </tr>
                      </thead>
                      <tbody>
                        {items.map((c) => (
                          <tr key={c.id}>
                            <td>
                              <div className="dec-cell-title" style={{ cursor: 'default' }}>
                                {c.name_zh}
                              </div>
                              {showEnglish && c.name_en !== c.name_zh && (
                                <div className="dec-cell-en">{c.name_en}</div>
                              )}
                              <div className="badge-row">
                                <span className="mini-badge">{c.id}</span>
                              </div>
                            </td>
                            <td>
                              <div className="badge-row" style={{ marginTop: 0 }}>
                                {c.ethos_zh && <span className="mini-badge major">理念：{c.ethos_zh}</span>}
                                {c.language_zh && <span className="mini-badge">语言：{c.language_zh}</span>}
                                {c.martial_zh && <span className="mini-badge">尚武：{c.martial_zh}</span>}
                              </div>
                            </td>
                            <td>
                              <div className="badge-row" style={{ marginTop: 0 }}>
                                {c.traditions.map((t) => (
                                  <button
                                    key={t.id}
                                    type="button"
                                    className="event-link-chip"
                                    onClick={() => jumpToTradition(t.name_zh)}
                                    title={t.dlc ? `需要 DLC：${t.dlc}` : '点击查看此传统效果'}
                                  >
                                    <Sparkles size={10} />
                                    <span>{t.name_zh}</span>
                                  </button>
                                ))}
                                {c.traditions.length === 0 && (
                                  <span style={{ color: 'var(--text-muted)', fontSize: 12 }}>无初始传统</span>
                                )}
                              </div>
                            </td>
                            <td>
                              <div className="badge-row" style={{ marginTop: 0 }}>
                                {c.related_decisions.slice(0, 4).map((did) => (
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
                                {c.related_decisions.length > 4 && (
                                  <span className="mini-badge">+{c.related_decisions.length - 4} 决议</span>
                                )}
                              </div>
                              <div className="row-actions">
                                <button
                                  type="button"
                                  className="row-btn"
                                  onClick={() => onOpenRaw(c.name_zh, `${c.id} · ${c.source_file}`, c.raw_script)}
                                >
                                  <Code2 size={11} /> 原始脚本
                                </button>
                              </div>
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

        {/* SubTab 2: Traditions */}
        {subTab === 'traditions' &&
          traditionGroups.map(([cat, items]) => {
            const cid = `trad-${cat}`;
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
                  <span className="nav-badge">{items.length} 个传统</span>
                </button>
                {!isCol && (
                  <div className="table-wrap">
                    <table className="wiki-table">
                      <thead>
                        <tr>
                          <th style={{ width: '23%', minWidth: 200 }}>传统名称与简介</th>
                          <th style={{ width: '25%', minWidth: 200 }}>属性与修正加成</th>
                          <th style={{ width: '32%', minWidth: 250 }}>特殊机制效果</th>
                          <th style={{ width: '20%', minWidth: 180 }}>初始拥有文化 / 条件</th>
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
                                    className="ck3-icon-tradition"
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
                              {t.desc_zh && (
                                <div className="dec-cell-tooltip">
                                  {t.desc_zh.length > 90 ? `${t.desc_zh.slice(0, 90)}…` : t.desc_zh}
                                </div>
                              )}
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
                              {t.modifiers.length > 0 ? (
                                <ul className="cell-ul">
                                  {t.modifiers.map((m, idx) => (
                                    <li key={idx}>{m}</li>
                                  ))}
                                </ul>
                              ) : (
                                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>无直接数值修正</span>
                              )}
                            </td>
                            <td>
                              {t.parameters.length > 0 ? (
                                <ul className="cell-ul">
                                  {t.parameters.map((p, idx) => (
                                    <li key={idx} className="is-tooltip">
                                      {p}
                                    </li>
                                  ))}
                                </ul>
                              ) : (
                                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>—</span>
                              )}
                            </td>
                            <td>
                              {t.used_by_cultures.length > 0 && (
                                <div className="badge-row" style={{ marginTop: 0, marginBottom: 6 }}>
                                  {t.used_by_cultures.slice(0, 8).map((cidRef) => (
                                    <button
                                      key={cidRef}
                                      type="button"
                                      className="row-btn"
                                      onClick={() => {
                                        setSubTab('cultures');
                                        setHeritageFilter('all');
                                        onQueryChange(culturesMap[cidRef] || cidRef);
                                      }}
                                    >
                                      {culturesMap[cidRef] || cidRef}
                                    </button>
                                  ))}
                                  {t.used_by_cultures.length > 8 && (
                                    <span className="mini-badge">+{t.used_by_cultures.length - 8}</span>
                                  )}
                                </div>
                              )}
                              {t.can_pick.length > 0 && (
                                <ul className="cell-ul">
                                  {t.can_pick.slice(0, 3).map((n, idx) => (
                                    <li key={idx}>{n.text}</li>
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

        {/* SubTab 3: Innovations */}
        {subTab === 'innovations' &&
          innovationGroups.map(([era, grp]) => {
            const cid = `era-${era}`;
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
                    <span>{era}</span>
                  </span>
                  <span className="nav-badge">{grp.items.length} 个革新</span>
                </button>
                {!isCol && (
                  <div className="table-wrap">
                    <table className="wiki-table">
                      <thead>
                        <tr>
                          <th style={{ width: '24%', minWidth: 200 }}>革新名称与分类</th>
                          <th style={{ width: '30%', minWidth: 230 }}>解锁内容（兵种 / 建筑 / 法律 / 机制）</th>
                          <th style={{ width: '24%', minWidth: 200 }}>属性修正</th>
                          <th style={{ width: '22%', minWidth: 180 }}>地区与前置条件</th>
                        </tr>
                      </thead>
                      <tbody>
                        {grp.items.map((inn) => (
                          <tr key={inn.id}>
                            <td>
                              <div className="media-row">
                                {inn.image_url && (
                                  <img
                                    src={inn.image_url}
                                    alt={inn.name_zh}
                                    className="ck3-icon-innovation"
                                    loading="lazy"
                                  />
                                )}
                                <div style={{ minWidth: 0 }}>
                                  <div className="dec-cell-title" style={{ cursor: 'default' }}>
                                    {inn.name_zh}
                                  </div>
                                  {showEnglish && inn.name_en !== inn.name_zh && (
                                    <div className="dec-cell-en">{inn.name_en}</div>
                                  )}
                                </div>
                              </div>
                              <div className="badge-row">
                                <span className="mini-badge major">{inn.group_zh}</span>
                                {inn.region_zh && <span className="mini-badge dlc">地区：{inn.region_zh}</span>}
                              </div>
                              {inn.desc_zh && (
                                <div className="dec-cell-tooltip">
                                  {inn.desc_zh.length > 80 ? `${inn.desc_zh.slice(0, 80)}…` : inn.desc_zh}
                                </div>
                              )}
                              <div className="row-actions">
                                <button
                                  type="button"
                                  className="row-btn"
                                  onClick={() => onOpenRaw(inn.name_zh, `${inn.id} · ${inn.source_file}`, inn.raw_script)}
                                >
                                  <Code2 size={11} /> 原始脚本
                                </button>
                              </div>
                            </td>
                            <td>
                              {inn.unlocks.length > 0 ? (
                                <ul className="cell-ul">
                                  {inn.unlocks.map((u, idx) => (
                                    <li key={idx} className="is-tooltip">
                                      {u}
                                    </li>
                                  ))}
                                </ul>
                              ) : (
                                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>—</span>
                              )}
                            </td>
                            <td>
                              {inn.modifiers.length > 0 ? (
                                <ul className="cell-ul">
                                  {inn.modifiers.map((m, idx) => (
                                    <li key={idx}>{m}</li>
                                  ))}
                                </ul>
                              ) : (
                                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>—</span>
                              )}
                            </td>
                            <td>
                              {inn.potential.length > 0 ? (
                                <ul className="cell-ul">
                                  {inn.potential.slice(0, 4).map((p, idx) => (
                                    <li key={idx}>{p.text}</li>
                                  ))}
                                </ul>
                              ) : (
                                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>所有文化通用</span>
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

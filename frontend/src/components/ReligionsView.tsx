import { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Code2, Flame, MapPin, Star } from 'lucide-react';
import type { Decision } from '../types';
import type { ReligionsPayload } from '../typesPhase2';

type SubTab = 'faiths' | 'tenets' | 'holy_sites';
type ReligionSort = 'default' | 'pinyin' | 'popular';

const zhCollator = new Intl.Collator('zh-Hans-CN');

interface ReligionsViewProps {
  data: ReligionsPayload;
  decisionsMap: Record<string, Decision>;
  query: string;
  showEnglish: boolean;
  onQueryChange: (q: string) => void;
  onOpenDecision: (id: string) => void;
  onOpenRaw: (title: string, subtitle: string, raw: string) => void;
}

export function ReligionsView({
  data,
  decisionsMap,
  query,
  showEnglish,
  onQueryChange,
  onOpenDecision,
  onOpenRaw,
}: ReligionsViewProps) {
  const [subTab, setSubTab] = useState<SubTab>('faiths');
  const [sortBy, setSortBy] = useState<ReligionSort>('default');
  const [familyFilter, setFamilyFilter] = useState('all');
  const [hsTypeFilter, setHsTypeFilter] = useState<'all' | 'fixed' | 'dynamic' | 'unused'>('all');
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  const faithsMap = useMemo(() => {
    const m: Record<string, string> = {};
    for (const f of data.faiths) m[f.id] = f.name_zh;
    return m;
  }, [data.faiths]);

  const q = query.trim().toLowerCase();

  const filteredFaiths = useMemo(() => {
    return data.faiths.filter((f) => {
      if (familyFilter !== 'all' && f.family_zh !== familyFilter) return false;
      if (!q) return true;
      return (
        f.name_zh.toLowerCase().includes(q) ||
        f.name_en.toLowerCase().includes(q) ||
        f.id.toLowerCase().includes(q) ||
        f.religion_zh.toLowerCase().includes(q) ||
        f.family_zh.toLowerCase().includes(q) ||
        f.tenets.some((t) => t.name_zh.toLowerCase().includes(q)) ||
        f.holy_sites.some((h) => h.name_zh.toLowerCase().includes(q))
      );
    });
  }, [data.faiths, familyFilter, q]);

  const faithGroups = useMemo(() => {
    const m = new Map<string, { order: number; items: typeof filteredFaiths }>();
    for (const f of filteredFaiths) {
      const k = `${f.family_zh} · ${f.religion_zh}`;
      const existing = m.get(k);
      if (existing) existing.items.push(f);
      else m.set(k, { order: f.family_order ?? 9, items: [f] });
    }
    for (const grp of m.values()) {
      grp.items.sort((a, b) => {
        if (sortBy === 'popular') {
          return b.related_decisions.length - a.related_decisions.length || zhCollator.compare(a.name_zh, b.name_zh);
        }
        return zhCollator.compare(a.name_zh, b.name_zh);
      });
    }
    return Array.from(m.entries())
      .sort((a, b) =>
        sortBy === 'pinyin'
          ? zhCollator.compare(a[0], b[0])
          : a[1].order - b[1].order || b[1].items.length - a[1].items.length || zhCollator.compare(a[0], b[0])
      )
      .map(([k, v]) => [k, v.items] as const);
  }, [filteredFaiths, sortBy]);

  const filteredTenets = useMemo(() => {
    const list = data.tenets.filter((t) => {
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
    return [...list].sort((a, b) =>
      sortBy === 'pinyin'
        ? zhCollator.compare(a.name_zh, b.name_zh)
        : b.used_by_faiths.length - a.used_by_faiths.length || zhCollator.compare(a.name_zh, b.name_zh)
    );
  }, [data.tenets, q, sortBy]);

  const filteredHolySites = useMemo(() => {
    const list = data.holy_sites.filter((h) => {
      if (hsTypeFilter === 'fixed' && (h.is_dynamic || h.used_by_faiths.length === 0)) return false;
      if (hsTypeFilter === 'dynamic' && !h.is_dynamic) return false;
      if (hsTypeFilter === 'unused' && (h.is_dynamic || h.used_by_faiths.length > 0)) return false;
      if (!q) return true;
      return (
        h.name_zh.toLowerCase().includes(q) ||
        h.name_en.toLowerCase().includes(q) ||
        h.county_zh.toLowerCase().includes(q) ||
        h.id.toLowerCase().includes(q) ||
        h.faith_modifiers.some((m) => m.toLowerCase().includes(q)) ||
        (h.faith_scaled_modifiers || []).some((m) => m.toLowerCase().includes(q)) ||
        h.holder_modifiers.some((m) => m.toLowerCase().includes(q)) ||
        h.used_by_faiths.some((fid) => (faithsMap[fid] || fid).toLowerCase().includes(q))
      );
    });
    return [...list].sort((a, b) =>
      sortBy === 'pinyin'
        ? zhCollator.compare(a.name_zh, b.name_zh)
        : (a.is_dynamic ? 1 : 0) - (b.is_dynamic ? 1 : 0) ||
          b.used_by_faiths.length - a.used_by_faiths.length ||
          zhCollator.compare(a.name_zh, b.name_zh)
    );
  }, [data.holy_sites, faithsMap, q, sortBy, hsTypeFilter]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div className="topbar" style={{ paddingTop: 8, paddingBottom: 10 }}>
        <div className="topbar-row">
          <div className="segmented">
            <button
              type="button"
              className={subTab === 'faiths' ? 'on' : ''}
              onClick={() => setSubTab('faiths')}
            >
              信仰总表 ({data.faiths.length})
            </button>
            <button
              type="button"
              className={subTab === 'tenets' ? 'on' : ''}
              onClick={() => setSubTab('tenets')}
            >
              核心教义 ({data.tenets.length})
            </button>
            <button
              type="button"
              className={subTab === 'holy_sites' ? 'on' : ''}
              onClick={() => setSubTab('holy_sites')}
            >
              圣地总表 ({data.holy_sites.length})
            </button>
          </div>

          {subTab === 'faiths' && (
            <select
              className="filter-select"
              value={familyFilter}
              onChange={(e) => setFamilyFilter(e.target.value)}
            >
              <option value="all">全部宗教组 ({data.families.length})</option>
              {data.families.map((f) => (
                <option key={f.name} value={f.name}>
                  {f.name} ({f.count})
                </option>
              ))}
            </select>
          )}

          {subTab === 'holy_sites' && (
            <select
              className="filter-select"
              value={hsTypeFilter}
              onChange={(e) => setHsTypeFilter(e.target.value as 'all' | 'fixed' | 'dynamic' | 'unused')}
            >
              <option value="all">全部圣地 ({data.holy_sites.length})</option>
              <option value="fixed">仅看已分配信仰的固定圣地</option>
              <option value="dynamic">仅看动态自建圣地模板</option>
              <option value="unused">仅看未分配信仰的备用/遗留圣地</option>
            </select>
          )}

          <select
            className="filter-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as ReligionSort)}
            title="排序方式"
          >
            <option value="default">默认排序（亚伯拉罕 → 东方 → 原始）</option>
            <option value="popular">按相关度 / 热门度</option>
            <option value="pinyin">中文拼音 A → Z</option>
          </select>

          <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
            {subTab === 'faiths' && `显示 ${filteredFaiths.length} 个信仰`}
            {subTab === 'tenets' && `显示 ${filteredTenets.length} 个教义`}
            {subTab === 'holy_sites' && `显示 ${filteredHolySites.length} 处圣地`}
          </div>
        </div>
      </div>

      <main className="wiki-scroll">
        {/* SubTab 1: Faiths */}
        {subTab === 'faiths' &&
          faithGroups.map(([grpTitle, items]) => {
            const cid = `faith-${grpTitle}`;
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
                    <span>{grpTitle}</span>
                  </span>
                  <span className="nav-badge">{items.length} 个信仰</span>
                </button>
                {!isCol && (
                  <div className="table-wrap">
                    <table className="wiki-table">
                      <thead>
                        <tr>
                          <th style={{ width: '22%', minWidth: 190 }}>信仰名称与简介</th>
                          <th style={{ width: '24%', minWidth: 200 }}>核心教义（点击查详情）</th>
                          <th style={{ width: '26%', minWidth: 210 }}>圣地（★ 显赫圣地）</th>
                          <th style={{ width: '28%', minWidth: 230 }}>专属教规与相关决议</th>
                        </tr>
                      </thead>
                      <tbody>
                        {items.map((f) => (
                          <tr key={f.id}>
                            <td>
                              <div className="media-row">
                                {f.image_url && (
                                  <img
                                    src={f.image_url}
                                    alt={f.name_zh}
                                    className="ck3-icon-faith"
                                    loading="lazy"
                                  />
                                )}
                                <div style={{ minWidth: 0 }}>
                                  <div className="dec-cell-title" style={{ cursor: 'default' }}>
                                    {f.name_zh}
                                  </div>
                                  {showEnglish && f.name_en !== f.name_zh && (
                                    <div className="dec-cell-en">{f.name_en}</div>
                                  )}
                                </div>
                              </div>
                              {f.desc_zh && (
                                <div className="dec-cell-tooltip">
                                  {f.desc_zh.length > 76 ? `${f.desc_zh.slice(0, 76)}…` : f.desc_zh}
                                </div>
                              )}
                              <div className="row-actions">
                                <button
                                  type="button"
                                  className="row-btn"
                                  onClick={() => onOpenRaw(f.name_zh, `${f.id} · ${f.source_file}`, f.raw_script)}
                                >
                                  <Code2 size={11} /> 原始脚本
                                </button>
                              </div>
                            </td>
                            <td>
                              <div className="badge-row" style={{ marginTop: 0 }}>
                                {f.tenets.map((t) => (
                                  <button
                                    key={t.id}
                                    type="button"
                                    className="event-link-chip"
                                    onClick={() => {
                                      setSubTab('tenets');
                                      onQueryChange(t.name_zh);
                                    }}
                                  >
                                    <Flame size={10} />
                                    <span>{t.name_zh}</span>
                                  </button>
                                ))}
                                {f.tenets.length === 0 && (
                                  <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>继承宗系默认</span>
                                )}
                              </div>
                            </td>
                            <td>
                              <div className="badge-row" style={{ marginTop: 0 }}>
                                {f.holy_sites.map((h) => (
                                  <button
                                    key={h.id}
                                    type="button"
                                    className="row-btn"
                                    style={
                                      h.eminent
                                        ? { borderColor: 'var(--border-gold)', color: 'var(--gold)' }
                                        : undefined
                                    }
                                    onClick={() => {
                                      setSubTab('holy_sites');
                                      onQueryChange(h.name_zh);
                                    }}
                                  >
                                    {h.eminent ? <Star size={10} /> : <MapPin size={10} />}
                                    <span>{h.name_zh}</span>
                                  </button>
                                ))}
                              </div>
                            </td>
                            <td>
                              {f.doctrines_zh.length > 0 && (
                                <div className="badge-row" style={{ marginTop: 0, marginBottom: 6 }}>
                                  {f.doctrines_zh.slice(0, 5).map((doc, idx) => (
                                    <span key={idx} className="mini-badge">
                                      {doc}
                                    </span>
                                  ))}
                                </div>
                              )}
                              {f.related_decisions.length > 0 && (
                                <div className="badge-row">
                                  {f.related_decisions.slice(0, 4).map((did) => (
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
                                  {f.related_decisions.length > 4 && (
                                    <span className="mini-badge">+{f.related_decisions.length - 4} 决议</span>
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

        {/* SubTab 2: Tenets */}
        {subTab === 'tenets' && (
          <section className="wiki-chapter">
            <div className="table-wrap">
              <table className="wiki-table">
                <thead>
                  <tr>
                    <th style={{ width: '24%', minWidth: 200 }}>教义名称与简介</th>
                    <th style={{ width: '24%', minWidth: 200 }}>属性修正</th>
                    <th style={{ width: '32%', minWidth: 240 }}>特殊机制效果</th>
                    <th style={{ width: '20%', minWidth: 180 }}>采用此教义的信仰</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredTenets.map((t) => (
                    <tr key={t.id}>
                      <td>
                        <div className="media-row">
                          {t.image_url && (
                            <img
                              src={t.image_url}
                              alt={t.name_zh}
                              className="ck3-icon-tenet"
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
                            {t.modifiers.map((m, i) => (
                              <li key={i}>{m}</li>
                            ))}
                          </ul>
                        ) : (
                          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>无直接数值修正</span>
                        )}
                      </td>
                      <td>
                        {t.parameters.length > 0 ? (
                          <ul className="cell-ul">
                            {t.parameters.map((p, i) => (
                              <li key={i} className="is-tooltip">
                                {p}
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>—</span>
                        )}
                      </td>
                      <td>
                        <div className="badge-row" style={{ marginTop: 0 }}>
                          {t.used_by_faiths.slice(0, 8).map((fid) => (
                            <button
                              key={fid}
                              type="button"
                              className="row-btn"
                              onClick={() => {
                                setSubTab('faiths');
                                setFamilyFilter('all');
                                onQueryChange(faithsMap[fid] || fid);
                              }}
                            >
                              {faithsMap[fid] || fid}
                            </button>
                          ))}
                          {t.used_by_faiths.length > 8 && (
                            <span className="mini-badge">+{t.used_by_faiths.length - 8}</span>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* SubTab 3: Holy Sites */}
        {subTab === 'holy_sites' && (
          <section className="wiki-chapter">
            <div className="table-wrap">
              <table className="wiki-table">
                <thead>
                  <tr>
                    <th style={{ width: '22%', minWidth: 190 }}>圣地名称与位置</th>
                    <th style={{ width: '28%', minWidth: 220 }}>全信仰角色加成</th>
                    <th style={{ width: '26%', minWidth: 210 }}>持有者加成与特效</th>
                    <th style={{ width: '24%', minWidth: 190 }}>关联信仰</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredHolySites.map((h) => (
                    <tr key={h.id}>
                      <td>
                        <div className="dec-cell-title" style={{ cursor: 'default' }}>
                          {h.name_zh}
                        </div>
                        {showEnglish && h.name_en !== h.name_zh && (
                          <div className="dec-cell-en">{h.name_en}</div>
                        )}
                        <div className="badge-row">
                          {h.is_dynamic && <span className="mini-badge dlc">动态自建模板</span>}
                          {!h.is_dynamic && h.used_by_faiths.length === 0 && (
                            <span className="mini-badge">未分配初始信仰</span>
                          )}
                          {h.county_zh && <span className="mini-badge">伯爵领：{h.county_zh}</span>}
                          {h.barony_zh && <span className="mini-badge">{h.barony_zh}</span>}
                        </div>
                        <div className="row-actions">
                          <button
                            type="button"
                            className="row-btn"
                            onClick={() => onOpenRaw(h.name_zh, `${h.id} · ${h.source_file}`, h.raw_script)}
                          >
                            <Code2 size={11} /> 原始脚本
                          </button>
                        </div>
                      </td>
                      <td>
                        {h.faith_modifiers.length > 0 && (
                          <ul className="cell-ul">
                            {h.faith_modifiers.map((m, i) => (
                              <li key={i} className="is-tooltip">
                                {m}
                              </li>
                            ))}
                          </ul>
                        )}
                        {h.faith_scaled_modifiers && h.faith_scaled_modifiers.length > 0 && (
                          <div style={{ marginTop: 4 }}>
                            <span className="cell-section-tag eff">按圣物稀有度缩放（全信仰）</span>
                            <ul className="cell-ul">
                              {h.faith_scaled_modifiers.map((m, i) => (
                                <li key={i}>{m}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {h.faith_modifiers.length === 0 && (!h.faith_scaled_modifiers || h.faith_scaled_modifiers.length === 0) && (
                          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>—</span>
                        )}
                      </td>
                      <td>
                        {h.holder_modifiers.length > 0 && (
                          <ul className="cell-ul">
                            {h.holder_modifiers.map((m, i) => (
                              <li key={i}>{m}</li>
                            ))}
                          </ul>
                        )}
                        {h.parameters.length > 0 && (
                          <ul className="cell-ul">
                            {h.parameters.map((p, i) => (
                              <li key={i} className="is-tooltip">
                                {p}
                              </li>
                            ))}
                          </ul>
                        )}
                        {h.county_scaled_modifiers && h.county_scaled_modifiers.length > 0 && (
                          <div style={{ marginTop: 4 }}>
                            <span className="cell-section-tag shown">按圣物稀有度缩放（伯爵领）</span>
                            <ul className="cell-ul">
                              {h.county_scaled_modifiers.slice(0, 4).map((m, i) => (
                                <li key={i}>{m}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {h.holder_modifiers.length === 0 &&
                          h.parameters.length === 0 &&
                          (!h.county_scaled_modifiers || h.county_scaled_modifiers.length === 0) && (
                            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>—</span>
                          )}
                      </td>
                      <td>
                        {h.used_by_faiths.length > 0 ? (
                          <div className="badge-row" style={{ marginTop: 0 }}>
                            {h.used_by_faiths.map((fid) => (
                              <button
                                key={fid}
                                type="button"
                                className="row-btn"
                                onClick={() => {
                                  setSubTab('faiths');
                                  setFamilyFilter('all');
                                  onQueryChange(faithsMap[fid] || fid);
                                }}
                              >
                                {faithsMap[fid] || fid}
                              </button>
                            ))}
                          </div>
                        ) : (
                          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                            {h.is_dynamic
                              ? '自建/重塑圣地时动态选择，效果随所选地点与圣物稀有度缩放'
                              : '当前版本无开局信仰直接引用（可能为遗留或事件备用）'}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}

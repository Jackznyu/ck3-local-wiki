import { useMemo, useState } from 'react';
import { Code2 } from 'lucide-react';
import type { BuildingLine, BuildingsPayload } from '../typesPhase3';

type BuildingSort = 'default' | 'levels' | 'pinyin';
const zhCollator = new Intl.Collator('zh-Hans-CN');
const PAGE_SIZE = 100;

interface BuildingsViewProps {
  data: BuildingsPayload;
  query: string;
  showEnglish: boolean;
  onOpenRaw: (title: string, subtitle: string, raw: string) => void;
}

function BuildingRow({
  line,
  showEnglish,
  onOpenRaw,
}: {
  line: BuildingLine;
  showEnglish: boolean;
  onOpenRaw: (title: string, subtitle: string, raw: string) => void;
}) {
  const [tierIdx, setTierIdx] = useState(0);
  const activeTier = line.tiers[tierIdx] || line.tiers[0];
  const districts = line.districts || [];

  return (
    <tr>
      <td style={{ width: '25%', minWidth: 220 }}>
        <div className="media-row">
          {line.image_url && (
            <div className="ck3-icon-building-wrap">
              <img src={line.image_url} alt={line.name_zh} className="ck3-icon-building" loading="lazy" />
            </div>
          )}
          <div style={{ minWidth: 0 }}>
            <div className="dec-cell-title" style={{ cursor: 'default' }}>
              {line.name_zh}
            </div>
            {showEnglish && line.name_en !== line.name_zh && (
              <div className="dec-cell-en">{line.name_en}</div>
            )}
            <div className="badge-row">
              <span className="mini-badge major">{line.category_zh.split('（')[0]}</span>
              <span className="mini-badge">{line.max_level} 级</span>
              {districts.slice(0, 3).map((d) => (
                <span key={d} className="mini-badge district-tag" title={`所属区划：${districts.join(' / ')}`}>
                  {d}
                </span>
              ))}
              {districts.length > 3 && (
                <span className="mini-badge" title={`全部所属区划：${districts.join(' / ')}`}>
                  +{districts.length - 3}区划
                </span>
              )}
            </div>
          </div>
        </div>
        {line.desc_zh && (
          <div className="dec-cell-tooltip">
            {line.desc_zh.length > 76 ? `${line.desc_zh.slice(0, 76)}…` : line.desc_zh}
          </div>
        )}
        <div className="row-actions">
          <button
            type="button"
            className="row-btn"
            onClick={() => onOpenRaw(line.name_zh, `${line.id} · ${line.source_file}`, line.raw_script)}
          >
            <Code2 size={11} /> 原始脚本
          </button>
        </div>
      </td>

      <td style={{ width: '19%', minWidth: 160 }}>
        {line.tiers.length > 1 && (
          <div className="badge-row" style={{ marginTop: 0, marginBottom: 8 }}>
            {line.tiers.map((t, i) => (
              <button
                key={t.id}
                type="button"
                className={`row-btn ${i === tierIdx ? 'pinned' : ''}`}
                onClick={() => setTierIdx(i)}
              >
                Lv.{t.level}
              </button>
            ))}
          </div>
        )}
        <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 4 }}>{activeTier?.name_zh}</div>
        <div className="badge-row" style={{ marginTop: 0, gap: 6 }}>
          {activeTier?.cost ? (
            <div className="cost-chip" style={{ width: 'fit-content' }}>
              <span>建造</span>
              <strong>{activeTier.cost}</strong>
            </div>
          ) : (
            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>特殊/免费或动态花费</span>
          )}
          {activeTier?.district_level_req != null && activeTier.district_level_req > 0 && (
            <span className="mini-badge" title="建造此等级建筑所需的所属区划主建筑等级">
              需区划 Lv.{activeTier.district_level_req}
            </span>
          )}
        </div>
      </td>

      <td style={{ width: '38%', minWidth: 280 }}>
        {activeTier && activeTier.modifiers.length > 0 ? (
          <ul className="cell-ul">
            {activeTier.modifiers.map((m, i) => (
              <li key={i} className={m.startsWith('[商品需求') || m.startsWith('[规模') ? 'bldg-need-li' : undefined}>
                {m}
              </li>
            ))}
          </ul>
        ) : (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>无直接数值修正（见原始脚本）</span>
        )}
      </td>

      <td style={{ width: '18%', minWidth: 170 }}>
        {line.can_construct.length > 0 ? (
          <ul className="cell-ul">
            {line.can_construct.slice(0, 4).map((c, i) => (
              <li key={i}>{c.text}</li>
            ))}
          </ul>
        ) : (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>通用 / 由槽位决定</span>
        )}
      </td>
    </tr>
  );
}

export function BuildingsView({ data, query, showEnglish, onOpenRaw }: BuildingsViewProps) {
  const [catFilter, setCatFilter] = useState('all');
  const [distFilter, setDistFilter] = useState('all');
  const [sortBy, setSortBy] = useState<BuildingSort>('default');
  const [limit, setLimit] = useState(PAGE_SIZE);

  const q = query.trim().toLowerCase();

  // Dynamically narrow district dropdown to districts present in the currently selected category
  const availableDistricts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const b of data.buildings) {
      if (catFilter !== 'all' && b.category_zh !== catFilter) continue;
      for (const d of b.districts || []) {
        counts.set(d, (counts.get(d) || 0) + 1);
      }
    }
    return [...counts.entries()]
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count || zhCollator.compare(a.name, b.name));
  }, [data.buildings, catFilter]);

  const filtered = useMemo(() => {
    const list = data.buildings.filter((b) => {
      if (catFilter !== 'all' && b.category_zh !== catFilter) return false;
      if (distFilter !== 'all' && !(b.districts || []).includes(distFilter)) return false;
      if (!q) return true;
      return (
        b.name_zh.toLowerCase().includes(q) ||
        b.name_en.toLowerCase().includes(q) ||
        b.id.toLowerCase().includes(q) ||
        b.desc_zh.toLowerCase().includes(q) ||
        (b.districts || []).some((d) => d.toLowerCase().includes(q)) ||
        b.tiers.some(
          (t) =>
            t.name_zh.toLowerCase().includes(q) ||
            t.modifiers.some((m) => m.toLowerCase().includes(q))
        )
      );
    });
    return [...list].sort((a, b) => {
      if (sortBy === 'levels') return b.max_level - a.max_level || zhCollator.compare(a.name_zh, b.name_zh);
      if (sortBy === 'pinyin') return zhCollator.compare(a.name_zh, b.name_zh);
      return a.category_order - b.category_order || b.max_level - a.max_level || zhCollator.compare(a.name_zh, b.name_zh);
    });
  }, [data.buildings, catFilter, distFilter, sortBy, q]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div className="topbar" style={{ paddingTop: 8, paddingBottom: 10 }}>
        <div className="topbar-row">
          <select
            className="filter-select"
            value={catFilter}
            onChange={(e) => {
              setCatFilter(e.target.value);
              setDistFilter('all');
              setLimit(PAGE_SIZE);
            }}
          >
            <option value="all">全部建筑类别 ({data.buildings.length} 条升级线)</option>
            {data.categories.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name} ({c.count})
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={distFilter}
            onChange={(e) => {
              setDistFilter(e.target.value);
              setLimit(PAGE_SIZE);
            }}
          >
            <option value="all">全部所属区划 ({availableDistricts.length} 种)</option>
            {availableDistricts.map((d) => (
              <option key={d.name} value={d.name}>
                {d.name} ({d.count})
              </option>
            ))}
          </select>

          <select className="filter-select" value={sortBy} onChange={(e) => setSortBy(e.target.value as BuildingSort)}>
            <option value="default">默认排序（分类 + 等级数）</option>
            <option value="levels">按最大等级数：高 → 低</option>
            <option value="pinyin">中文拼音 A → Z</option>
          </select>

          <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
            显示 {filtered.length} 条建筑线（全库 {data.raw_levels_total} 个独立等级）
          </div>
        </div>
      </div>

      <main className="wiki-scroll">
        <section className="wiki-chapter">
          <div className="table-wrap">
            <table className="wiki-table">
              <thead>
                <tr>
                  <th style={{ width: '25%', minWidth: 220 }}>建筑名称、图标与所属区划</th>
                  <th style={{ width: '19%', minWidth: 160 }}>等级切换与花费</th>
                  <th style={{ width: '38%', minWidth: 280 }}>当前选中等级的属性加成与商品需求</th>
                  <th style={{ width: '18%', minWidth: 170 }}>建造条件</th>
                </tr>
              </thead>
              <tbody>
                {filtered.slice(0, limit).map((line) => (
                  <BuildingRow
                    key={line.id}
                    line={line}
                    showEnglish={showEnglish}
                    onOpenRaw={onOpenRaw}
                  />
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {filtered.length > limit && (
          <div style={{ textAlign: 'center', marginTop: 12 }}>
            <button type="button" className="tool-btn primary" onClick={() => setLimit((n) => n + PAGE_SIZE)}>
              加载更多建筑（剩余 {filtered.length - limit} 条）
            </button>
          </div>
        )}
      </main>
    </div>
  );
}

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

  return (
    <tr>
      <td style={{ width: '25%', minWidth: 210 }}>
        <div className="media-row">
          {line.image_url && (
            <img src={line.image_url} alt={line.name_zh} className="ck3-icon-trait" loading="lazy" />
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

      <td style={{ width: '20%', minWidth: 160 }}>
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
        {activeTier?.cost ? (
          <div className="cost-chip" style={{ width: 'fit-content' }}>
            <span>建造</span>
            <strong>{activeTier.cost}</strong>
          </div>
        ) : (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>特殊/免费或动态花费</span>
        )}
      </td>

      <td style={{ width: '35%', minWidth: 260 }}>
        {activeTier && activeTier.modifiers.length > 0 ? (
          <ul className="cell-ul">
            {activeTier.modifiers.map((m, i) => (
              <li key={i}>{m}</li>
            ))}
          </ul>
        ) : (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>无直接数值修正（见原始脚本）</span>
        )}
      </td>

      <td style={{ width: '20%', minWidth: 180 }}>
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
  const [catFilter, setCatFilter] = useState(data.categories[0]?.name || 'all');
  const [sortBy, setSortBy] = useState<BuildingSort>('default');
  const [limit, setLimit] = useState(PAGE_SIZE);

  const q = query.trim().toLowerCase();

  const filtered = useMemo(() => {
    const list = data.buildings.filter((b) => {
      if (!q && catFilter !== 'all' && b.category_zh !== catFilter) return false;
      if (q && catFilter !== 'all' && b.category_zh !== catFilter) return false;
      if (!q) return true;
      return (
        b.name_zh.toLowerCase().includes(q) ||
        b.name_en.toLowerCase().includes(q) ||
        b.id.toLowerCase().includes(q) ||
        b.desc_zh.toLowerCase().includes(q) ||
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
  }, [data.buildings, catFilter, sortBy, q]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div className="topbar" style={{ paddingTop: 8, paddingBottom: 10 }}>
        <div className="topbar-row">
          <select
            className="filter-select"
            value={catFilter}
            onChange={(e) => {
              setCatFilter(e.target.value);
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
                  <th style={{ width: '25%', minWidth: 210 }}>建筑名称与图标</th>
                  <th style={{ width: '20%', minWidth: 160 }}>等级切换与花费</th>
                  <th style={{ width: '35%', minWidth: 260 }}>当前选中等级的属性加成</th>
                  <th style={{ width: '20%', minWidth: 180 }}>建造条件</th>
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

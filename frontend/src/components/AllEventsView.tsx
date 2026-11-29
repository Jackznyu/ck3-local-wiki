import { useMemo, useState } from 'react';
import { ExternalLink, ScrollText } from 'lucide-react';
import type { AllEventsIndexPayload } from '../typesPhase3';

type AllEventSort = 'options' | 'id' | 'pinyin' | 'decisions';
const zhCollator = new Intl.Collator('zh-Hans-CN');
const PAGE_SIZE = 100;

interface AllEventsViewProps {
  data: AllEventsIndexPayload;
  query: string;
  showEnglish: boolean;
  onOpenEvent: (eventId: string, namespace: string) => void;
}

export function AllEventsView({ data, query, showEnglish, onOpenEvent }: AllEventsViewProps) {
  const [nsFilter, setNsFilter] = useState('all');
  const [sortBy, setSortBy] = useState<AllEventSort>('options');
  const [hideHidden, setHideHidden] = useState(true);
  const [onlyMultiChoice, setOnlyMultiChoice] = useState(false);
  const [onlyDecisionLinked, setOnlyDecisionLinked] = useState(false);
  const [limit, setLimit] = useState(PAGE_SIZE);

  const q = query.trim().toLowerCase();

  const filtered = useMemo(() => {
    const matched = data.events.filter((ev) => {
      if (nsFilter !== 'all' && ev.ns !== nsFilter) return false;
      if (hideHidden && ev.hidden) return false;
      if (onlyMultiChoice && ev.opts < 2) return false;
      if (onlyDecisionLinked && ev.decs === 0) return false;
      if (!q) return true;
      return (
        ev.t_zh.toLowerCase().includes(q) ||
        ev.t_en.toLowerCase().includes(q) ||
        ev.id.toLowerCase().includes(q) ||
        ev.ns.toLowerCase().includes(q) ||
        ev.file.toLowerCase().includes(q)
      );
    });

    return [...matched].sort((a, b) => {
      if (sortBy === 'options') return b.opts - a.opts || a.id.localeCompare(b.id);
      if (sortBy === 'decisions') return b.decs - a.decs || b.opts - a.opts || a.id.localeCompare(b.id);
      if (sortBy === 'pinyin') return zhCollator.compare(a.t_zh, b.t_zh);
      return a.id.localeCompare(b.id);
    });
  }, [data.events, nsFilter, hideHidden, onlyMultiChoice, onlyDecisionLinked, sortBy, q]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div className="topbar" style={{ paddingTop: 8, paddingBottom: 10 }}>
        <div className="topbar-row" style={{ gap: 8 }}>
          <select
            className="filter-select"
            value={nsFilter}
            onChange={(e) => {
              setNsFilter(e.target.value);
              setLimit(PAGE_SIZE);
            }}
          >
            <option value="all">全部命名空间（{data.namespaces.length} 个分片）</option>
            {data.namespaces.map((ns) => (
              <option key={ns.name} value={ns.name}>
                {ns.name} ({ns.count})
              </option>
            ))}
          </select>

          <select className="filter-select" value={sortBy} onChange={(e) => setSortBy(e.target.value as AllEventSort)}>
            <option value="options">排序：选项多 → 少（剧情事件优先）</option>
            <option value="decisions">排序：决议关联优先</option>
            <option value="id">排序：事件 ID</option>
            <option value="pinyin">排序：中文拼音 A → Z</option>
          </select>

          <button
            type="button"
            className={`chip-toggle ${hideHidden ? 'on' : ''}`}
            onClick={() => setHideHidden((v) => !v)}
          >
            隐藏后台事件
          </button>
          <button
            type="button"
            className={`chip-toggle ${onlyMultiChoice ? 'on' : ''}`}
            onClick={() => setOnlyMultiChoice((v) => !v)}
          >
            多分支选项 (≥2)
          </button>
          <button
            type="button"
            className={`chip-toggle ${onlyDecisionLinked ? 'on' : ''}`}
            onClick={() => setOnlyDecisionLinked((v) => !v)}
          >
            仅看决议关联
          </button>

          <div style={{ marginLeft: 'auto', fontSize: 12.5, color: 'var(--text-muted)' }}>
            匹配 {filtered.length.toLocaleString()} / {data.total.toLocaleString()} 个全游戏事件
          </div>
        </div>
      </div>

      <main className="wiki-scroll">
        <section className="wiki-chapter">
          <div className="table-wrap">
            <table className="wiki-table">
              <thead>
                <tr>
                  <th style={{ width: '32%', minWidth: 240 }}>事件标题（点击按需加载完整剧情与选项）</th>
                  <th style={{ width: '18%', minWidth: 160 }}>事件 ID / 命名空间</th>
                  <th style={{ width: '18%', minWidth: 150 }}>类型与选项数</th>
                  <th style={{ width: '32%', minWidth: 220 }}>脚本来源路径</th>
                </tr>
              </thead>
              <tbody>
                {filtered.slice(0, limit).map((ev) => (
                  <tr key={ev.id}>
                    <td>
                      <span
                        className="dec-cell-title"
                        role="button"
                        tabIndex={0}
                        onClick={() => onOpenEvent(ev.id, ev.ns)}
                        onKeyDown={(e) => e.key === 'Enter' && onOpenEvent(ev.id, ev.ns)}
                      >
                        {ev.t_zh}
                      </span>
                      {showEnglish && ev.t_en !== ev.t_zh && (
                        <div className="dec-cell-en">{ev.t_en}</div>
                      )}
                    </td>
                    <td>
                      <span className="mini-badge">{ev.id}</span>
                    </td>
                    <td>
                      <div className="badge-row" style={{ marginTop: 0 }}>
                        <span className="mini-badge event">
                          <ScrollText size={10} /> {ev.hidden ? '隐藏事件' : ev.type_zh}
                        </span>
                        {ev.opts > 0 && <span className="mini-badge major">{ev.opts} 选项</span>}
                        {ev.decs > 0 && <span className="mini-badge reason">决议关联</span>}
                      </div>
                    </td>
                    <td>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                        <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>{ev.file}</span>
                        <button
                          type="button"
                          className="row-btn"
                          onClick={() => onOpenEvent(ev.id, ev.ns)}
                        >
                          <ExternalLink size={11} /> 查看
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {filtered.length > limit && (
          <div style={{ textAlign: 'center', marginTop: 12 }}>
            <button type="button" className="tool-btn primary" onClick={() => setLimit((n) => n + PAGE_SIZE)}>
              加载更多事件（剩余 {(filtered.length - limit).toLocaleString()} 个）
            </button>
          </div>
        )}
      </main>
    </div>
  );
}

import { useState } from 'react';
import {
  ChevronDown,
  ChevronRight,
  Clock,
  ExternalLink,
  Link2,
  Scale,
  Sparkles,
} from 'lucide-react';
import type { Decision, LinkedEvent, LogicNode } from '../types';

export interface WikiChapter {
  id: string;
  title: string;
  items: Decision[];
}

interface WikiTableProps {
  chapters: WikiChapter[];
  collapsedMap: Record<string, boolean>;
  onToggleChapter: (chapterId: string) => void;
  eventsMap: Record<string, LinkedEvent>;
  showEnglish: boolean;
  compareIds: string[];
  focusAnchorId: string | null;
  focusReasonsMap: Record<string, string[]>;
  onToggleCompare: (id: string) => void;
  onOpenDecision: (id: string) => void;
  onOpenEvent: (eventId: string) => void;
  onFocusRelated: (id: string) => void;
}

/** Flatten LogicNode tree into concise scannable lines for Wiki table cells */
function flattenSummary(nodes: LogicNode[], skipHidden = true): { text: string; kind: LogicNode['kind']; event_id?: string }[] {
  const out: { text: string; kind: LogicNode['kind']; event_id?: string }[] = [];

  function walk(list: LogicNode[], prefix = '', depth = 0) {
    for (const n of list) {
      if (skipHidden && n.kind === 'hidden') continue;
      if (n.kind === 'event' && n.event_id) {
        out.push({ text: n.text, kind: 'event', event_id: n.event_id });
        continue;
      }
      if (n.kind === 'tooltip') {
        out.push({ text: prefix ? `${prefix}${n.text}` : n.text, kind: 'tooltip' });
        continue;
      }
      if (n.children && n.children.length > 0) {
        if (depth >= 2) {
          out.push({ text: `${prefix}${n.text}（${n.children.length} 项）`, kind: n.kind });
        } else {
          // If it's a compact wrapper like "满足以下全部条件：", flatten children cleanly
          const cleanLabel = n.text.replace(/[：:]\s*$/, '');
          if (cleanLabel === '满足以下全部条件' || cleanLabel === '预期效果预览') {
            walk(n.children, prefix, depth + 1);
          } else if (n.children.length === 1 && !n.children[0].children?.length) {
            out.push({
              text: `${prefix}${cleanLabel} → ${n.children[0].text}`,
              kind: n.children[0].kind,
              event_id: n.children[0].event_id,
            });
          } else {
            out.push({ text: `${prefix}${n.text}`, kind: n.kind });
            walk(n.children, `${prefix}↳ `, depth + 1);
          }
        }
      } else {
        out.push({ text: prefix ? `${prefix}${n.text}` : n.text, kind: n.kind });
      }
    }
  }

  walk(nodes);
  return out;
}

function DecisionTableRow({
  dec,
  eventsMap,
  showEnglish,
  isPinned,
  isAnchor,
  relationReasons,
  onToggleCompare,
  onOpenDecision,
  onOpenEvent,
  onFocusRelated,
}: {
  dec: Decision;
  eventsMap: Record<string, LinkedEvent>;
  showEnglish: boolean;
  isPinned: boolean;
  isAnchor: boolean;
  relationReasons?: string[];
  onToggleCompare: (id: string) => void;
  onOpenDecision: (id: string) => void;
  onOpenEvent: (eventId: string) => void;
  onFocusRelated: (id: string) => void;
}) {
  const [expandReq, setExpandReq] = useState(false);
  const [expandEff, setExpandEff] = useState(false);

  const shownLines = flattenSummary(dec.is_shown, true);
  const validLines = flattenSummary([...dec.is_valid, ...dec.is_valid_showing_failures_only], true);
  const effLines = flattenSummary(dec.effect, true).filter((l) => l.kind !== 'event');

  const reqLimit = 4;
  const effLimit = 5;

  const shownVisible = expandReq ? shownLines : shownLines.slice(0, reqLimit);
  const validVisible = expandReq ? validLines : validLines.slice(0, reqLimit);
  const hiddenReqCount =
    Math.max(0, shownLines.length - reqLimit) + Math.max(0, validLines.length - reqLimit);

  const effVisible = expandEff ? effLines : effLines.slice(0, effLimit);
  const hiddenEffCount = Math.max(0, effLines.length - effLimit);

  const linkedEvents = (dec.all_linked_events || [])
    .map((id) => eventsMap[id])
    .filter(Boolean);

  const relCount = dec.related_decisions?.length || 0;

  return (
    <tr className={`${isAnchor ? 'row-anchor' : isPinned ? 'row-pinned' : ''}`}>
      {/* Col 1: Decision Name, Brief, Tags, Quick Actions */}
      <td className="col-dec">
        {dec.image_url && (
          <div className="dec-thumb-wrap" onClick={() => onOpenDecision(dec.id)}>
            <img
              src={dec.image_url}
              alt={dec.title_zh}
              className="dec-thumb"
              loading="lazy"
            />
          </div>
        )}
        <div>
          <span
            className="dec-cell-title"
            role="button"
            tabIndex={0}
            onClick={() => onOpenDecision(dec.id)}
            onKeyDown={(e) => e.key === 'Enter' && onOpenDecision(dec.id)}
          >
            {dec.title_zh}
          </span>
          {showEnglish && dec.title_en && dec.title_en !== dec.title_zh && (
            <div className="dec-cell-en">{dec.title_en}</div>
          )}
        </div>

        <div className="badge-row">
          {isAnchor && <span className="mini-badge major">当前中心决议</span>}
          <span className={`mini-badge ${dec.is_major ? 'major' : ''}`}>{dec.group_name_zh}</span>
          {dec.dlc_tags[0] && dec.dlc_tags[0] !== '基础游戏 / 通用' && (
            <span className="mini-badge dlc">{dec.dlc_tags[0].split(' ')[0]}</span>
          )}
          {relationReasons?.map((r) => (
            <span key={r} className="mini-badge reason">
              {r}
            </span>
          ))}
        </div>

        {(dec.tooltip_zh || dec.desc_zh) && (
          <div className="dec-cell-tooltip">
            {dec.tooltip_zh || (dec.desc_zh.length > 72 ? `${dec.desc_zh.slice(0, 72)}…` : dec.desc_zh)}
          </div>
        )}

        <div className="row-actions">
          <button
            type="button"
            className={`row-btn ${isPinned ? 'pinned' : ''}`}
            onClick={() => onToggleCompare(dec.id)}
            title="加入底部对比栏，横向对比多个决议"
          >
            <Scale size={11} />
            <span>{isPinned ? '已选对比' : '+ 对比'}</span>
          </button>

          {relCount > 0 && (
            <button
              type="button"
              className="row-btn rel"
              onClick={() => onFocusRelated(dec.id)}
              title="在表格中集中查看该决议及所有关联决议"
            >
              <Link2 size={11} />
              <span>关联 ({relCount})</span>
            </button>
          )}

          <button
            type="button"
            className="row-btn"
            onClick={() => onOpenDecision(dec.id)}
            title="打开右侧抽屉查看完整嵌套条件与原始脚本"
          >
            <ExternalLink size={11} />
            <span>详情</span>
          </button>
        </div>
      </td>

      {/* Col 2: Cost & Cooldown */}
      <td className="col-cost">
        <div className="cost-stack">
          {dec.cost.map((c, idx) => (
            <div key={`c-${idx}`} className="cost-chip">
              <span>{c.label}</span>
              <strong>{c.amount}</strong>
            </div>
          ))}
          {dec.minimum_cost.map((c, idx) => (
            <div key={`m-${idx}`} className="cost-chip" title="最低门槛">
              <span>最低{c.label}</span>
              <strong>{c.amount}</strong>
            </div>
          ))}
          {dec.cooldown && (
            <div className="mini-badge" style={{ width: 'fit-content' }}>
              <Clock size={11} /> 冷却 {dec.cooldown}
            </div>
          )}
          {dec.cost.length === 0 && dec.minimum_cost.length === 0 && !dec.cooldown && (
            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>无花费</span>
          )}
        </div>
      </td>

      {/* Col 3: Requirements (is_shown + is_valid) */}
      <td className="col-req">
        {shownLines.length > 0 && (
          <div>
            <span className="cell-section-tag shown">显现条件</span>
            <ul className="cell-ul">
              {shownVisible.map((l, idx) => (
                <li
                  key={`s-${idx}`}
                  className={l.kind === 'tooltip' ? 'is-tooltip' : l.kind === 'raw' ? 'is-raw' : undefined}
                >
                  {l.text}
                </li>
              ))}
            </ul>
          </div>
        )}

        {validLines.length > 0 && (
          <div>
            <span className="cell-section-tag valid">生效门槛</span>
            <ul className="cell-ul">
              {validVisible.map((l, idx) => (
                <li
                  key={`v-${idx}`}
                  className={l.kind === 'tooltip' ? 'is-tooltip' : l.kind === 'raw' ? 'is-raw' : undefined}
                >
                  {l.text}
                </li>
              ))}
            </ul>
          </div>
        )}

        {shownLines.length === 0 && validLines.length === 0 && (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>无特殊限制</span>
        )}

        {hiddenReqCount > 0 && (
          <button
            type="button"
            className="inline-expand-btn"
            onClick={() => setExpandReq((v) => !v)}
          >
            {expandReq ? '收起条件' : `展开其余 ${hiddenReqCount} 条条件`}
          </button>
        )}
      </td>

      {/* Col 4: Effects + Widget Options + Clickable Linked Events */}
      <td className="col-eff">
        {dec.widget_items.length > 0 && (
          <div style={{ marginBottom: 8 }}>
            <span className="cell-section-tag shown">决议内可选 ({dec.widget_items.length})</span>
            <div className="badge-row" style={{ marginTop: 2 }}>
              {dec.widget_items.map((w) => (
                <span key={w.id} className="mini-badge">
                  {w.name_zh || w.id}
                </span>
              ))}
            </div>
          </div>
        )}

        {effLines.length > 0 && (
          <div>
            <ul className="cell-ul">
              {effVisible.map((l, idx) => (
                <li
                  key={`e-${idx}`}
                  className={l.kind === 'tooltip' ? 'is-tooltip' : l.kind === 'raw' ? 'is-raw' : undefined}
                >
                  {l.text}
                </li>
              ))}
            </ul>
            {hiddenEffCount > 0 && (
              <button
                type="button"
                className="inline-expand-btn"
                onClick={() => setExpandEff((v) => !v)}
              >
                {expandEff ? '收起效果' : `展开其余 ${hiddenEffCount} 条效果`}
              </button>
            )}
          </div>
        )}

        {linkedEvents.length > 0 && (
          <div style={{ marginTop: effLines.length > 0 ? 8 : 0 }}>
            <span className="cell-section-tag eff">关联事件（点击查看选项）</span>
            <div className="badge-row" style={{ marginTop: 3 }}>
              {linkedEvents.slice(0, 4).map((ev) => (
                <button
                  key={ev.id}
                  type="button"
                  className="event-link-chip"
                  onClick={() => onOpenEvent(ev.id)}
                >
                  <Sparkles size={11} />
                  <span>
                    {ev.title_zh}
                    {ev.options.length > 1 ? ` (${ev.options.length}选项)` : ''}
                  </span>
                </button>
              ))}
              {linkedEvents.length > 4 && (
                <button
                  type="button"
                  className="row-btn"
                  onClick={() => onOpenDecision(dec.id)}
                >
                  +{linkedEvents.length - 4} 个事件
                </button>
              )}
            </div>
          </div>
        )}

        {effLines.length === 0 && linkedEvents.length === 0 && dec.widget_items.length === 0 && (
          <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>点开详情查看原始脚本</span>
        )}
      </td>
    </tr>
  );
}

export function WikiTable({
  chapters,
  collapsedMap,
  onToggleChapter,
  eventsMap,
  showEnglish,
  compareIds,
  focusAnchorId,
  focusReasonsMap,
  onToggleCompare,
  onOpenDecision,
  onOpenEvent,
  onFocusRelated,
}: WikiTableProps) {
  if (chapters.length === 0) {
    return <div className="empty-state">没有找到符合筛选条件的决议</div>;
  }

  return (
    <div>
      {chapters.map((chapter) => {
        const isCollapsed = Boolean(collapsedMap[chapter.id]);
        return (
          <section key={chapter.id} id={`chapter-${chapter.id}`} className="wiki-chapter">
            <button
              type="button"
              className="chapter-header"
              onClick={() => onToggleChapter(chapter.id)}
            >
              <span className="chapter-title">
                {isCollapsed ? <ChevronRight size={17} /> : <ChevronDown size={17} />}
                <span>{chapter.title}</span>
              </span>
              <span className="nav-badge">{chapter.items.length} 个决议</span>
            </button>

            {!isCollapsed && (
              <div className="table-wrap">
                <table className="wiki-table">
                  <thead>
                    <tr>
                      <th className="col-dec">决议名称与说明</th>
                      <th className="col-cost">花费 / 冷却</th>
                      <th className="col-req">显现与生效条件</th>
                      <th className="col-eff">核心效果与关联事件</th>
                    </tr>
                  </thead>
                  <tbody>
                    {chapter.items.map((dec) => (
                      <DecisionTableRow
                        key={dec.id}
                        dec={dec}
                        eventsMap={eventsMap}
                        showEnglish={showEnglish}
                        isPinned={compareIds.includes(dec.id)}
                        isAnchor={focusAnchorId === dec.id}
                        relationReasons={focusReasonsMap[dec.id]}
                        onToggleCompare={onToggleCompare}
                        onOpenDecision={onOpenDecision}
                        onOpenEvent={onOpenEvent}
                        onFocusRelated={onFocusRelated}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}

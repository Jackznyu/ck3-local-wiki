import { useState } from 'react';
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Code2,
  Coins,
  Copy,
  Eye,
  FileText,
  GitBranch,
  Layers,
  Link2,
  Scale,
  Sparkles,
  Tag,
} from 'lucide-react';
import type { Decision, LinkedEvent } from '../types';
import { LogicTree } from './LogicTree';

interface DecisionDetailProps {
  decision: Decision;
  decisionsMap: Record<string, Decision>;
  eventsMap: Record<string, LinkedEvent>;
  showEnglish: boolean;
  compareIds: string[];
  onToggleCompare: (id: string) => void;
  onSelectDecision: (id: string) => void;
  onFocusRelated: (id: string) => void;
  onSelectEvent: (eventId: string) => void;
  onSearchTag: (tag: string) => void;
  onCopy: (text: string, label: string) => void;
}

const ENTITY_LABELS: Record<string, string> = {
  titles: '头衔',
  traits: '特质',
  cultures: '文化',
  faiths: '信仰',
  regions: '地区',
  governments: '政体',
  modifiers: '修正',
};

export function DecisionDetail({
  decision,
  decisionsMap,
  eventsMap,
  showEnglish,
  compareIds,
  onToggleCompare,
  onSelectDecision,
  onFocusRelated,
  onSelectEvent,
  onSearchTag,
  onCopy,
}: DecisionDetailProps) {
  const [showRaw, setShowRaw] = useState(false);

  const directSet = new Set(decision.direct_linked_events || []);
  const linkedEvents = (decision.all_linked_events || [])
    .map((id) => eventsMap[id])
    .filter(Boolean);

  const relatedItems = (decision.related_decisions || [])
    .map((r) => ({ ref: r, dec: decisionsMap[r.id] }))
    .filter((x) => Boolean(x.dec));

  const allValidNodes = [
    ...decision.is_valid,
    ...decision.is_valid_showing_failures_only,
  ];

  const entityEntries = Object.entries(decision.entities || {}).filter(
    ([, list]) => list && list.length > 0
  );

  const isPinned = compareIds.includes(decision.id);

  return (
    <div className="detail-container">
      {/* Header */}
      <div className="detail-header">
        <div className="detail-badges">
          <span className="badge gold">{decision.topic_zh}</span>
          <span className={`badge ${decision.is_major ? 'gold' : ''}`}>
            {decision.group_name_zh}
          </span>
          {decision.dlc_tags.map((dlc) => (
            <span key={dlc} className="badge purple">
              {dlc}
            </span>
          ))}
          {decision.is_invisible && <span className="badge crimson">隐藏决议</span>}
        </div>

        <h1 className="detail-title">{decision.title_zh}</h1>
        {showEnglish && decision.title_en && decision.title_en !== decision.title_zh && (
          <div className="detail-subtitle">{decision.title_en}</div>
        )}

        <div className="id-row">
          <button
            type="button"
            className="code-pill"
            onClick={() => onCopy(decision.id, '决议 ID')}
          >
            <span>{decision.id}</span>
            <Copy size={12} />
          </button>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
            <FileText size={12} />
            {decision.source_file}
          </span>
          <div style={{ marginLeft: 'auto', display: 'flex', gap: 6 }}>
            <button
              type="button"
              className={`row-btn ${isPinned ? 'pinned' : ''}`}
              onClick={() => onToggleCompare(decision.id)}
            >
              <Scale size={12} />
              <span>{isPinned ? '已加入对比' : '+ 加入对比'}</span>
            </button>
            {relatedItems.length > 0 && (
              <button
                type="button"
                className="row-btn rel"
                onClick={() => onFocusRelated(decision.id)}
              >
                <Link2 size={12} />
                <span>在表中聚焦关联决议 ({relatedItems.length})</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Hero Artwork */}
      {decision.image_url && (
        <img
          src={decision.image_url}
          alt={decision.title_zh}
          className="dec-hero-banner"
        />
      )}

      {/* Lore / Description */}
      {(decision.desc_zh || decision.tooltip_zh) && (
        <div className="lore-box">
          {decision.desc_zh && <div>{decision.desc_zh}</div>}
          {showEnglish && decision.desc_en && decision.desc_en !== decision.desc_zh && (
            <div style={{ marginTop: 8, fontSize: 12.5, color: 'var(--text-muted)' }}>
              {decision.desc_en}
            </div>
          )}
          {decision.tooltip_zh && (
            <div className="lore-tooltip">
              <strong>决议提示：</strong>
              {decision.tooltip_zh}
            </div>
          )}
        </div>
      )}

      {/* Cost & Cooldown */}
      {(decision.cost.length > 0 || decision.minimum_cost.length > 0 || decision.cooldown) && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <Coins size={15} /> 花费与冷却
            </span>
          </h2>
          <div className="cost-strip">
            {decision.cost.map((c, i) => (
              <div key={`cost-${i}`} className="cost-pill">
                <span>{c.label}</span>
                <span className="cost-amount">{c.amount}</span>
              </div>
            ))}
            {decision.minimum_cost.map((c, i) => (
              <div key={`min-${i}`} className="cost-pill">
                <span>最低要求 · {c.label}</span>
                <span className="cost-amount">{c.amount}</span>
              </div>
            ))}
            {decision.cooldown && (
              <div className="cost-pill">
                <Clock size={13} />
                <span>冷却</span>
                <span className="cost-amount">{decision.cooldown}</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Widget Multi-Choice Options */}
      {decision.widget_items.length > 0 && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <Layers size={15} /> 决议内可选项（{decision.widget_items.length}）
            </span>
          </h2>
          <div className="event-cards-grid">
            {decision.widget_items.map((w) => (
              <div key={w.id} className="option-card">
                <div className="option-title">
                  <span>{w.name_zh || w.id}</span>
                  {w.is_default && <span className="mini-badge major">默认</span>}
                </div>
                {w.desc_zh && (
                  <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                    {w.desc_zh}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Conditions */}
      <div className="two-col">
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <Eye size={15} /> 显现条件
            </span>
          </h2>
          <LogicTree
            nodes={decision.is_shown}
            eventsMap={eventsMap}
            onSelectEvent={onSelectEvent}
            emptyText="所有角色默认可见"
          />
        </div>

        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <CheckCircle2 size={15} /> 生效条件
            </span>
          </h2>
          <LogicTree
            nodes={allValidNodes}
            eventsMap={eventsMap}
            onSelectEvent={onSelectEvent}
            emptyText="无额外门槛"
          />
        </div>
      </div>

      {/* Effect */}
      <div className="section-card">
        <h2 className="section-title">
          <span className="section-title-left">
            <Sparkles size={15} /> 执行效果
          </span>
        </h2>
        <LogicTree
          nodes={decision.effect}
          eventsMap={eventsMap}
          onSelectEvent={onSelectEvent}
          emptyText="效果主要在下方关联事件中触发"
        />
      </div>

      {/* Linked Event Chain */}
      {linkedEvents.length > 0 && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <GitBranch size={15} /> 关联事件链（{linkedEvents.length} 个）
            </span>
          </h2>
          <div className="event-cards-grid">
            {linkedEvents.map((ev) => {
              const isDirect = directSet.has(ev.id);
              return (
                <button
                  key={ev.id}
                  type="button"
                  className="event-preview-card"
                  onClick={() => onSelectEvent(ev.id)}
                >
                  <div className="event-preview-top">
                    <span className="event-preview-title">{ev.title_zh}</span>
                    <div style={{ display: 'flex', gap: 5, flexShrink: 0 }}>
                      <span className={`mini-badge ${isDirect ? 'major' : 'event'}`}>
                        {isDirect ? '直接触发' : '后续链事件'}
                      </span>
                      <span className="mini-badge">{ev.id}</span>
                    </div>
                  </div>
                  {ev.options.length > 0 && (
                    <div className="event-option-pills">
                      {ev.options.map((opt) => (
                        <span key={opt.index} className="option-pill">
                          选项 {opt.index}：{opt.name_zh}
                        </span>
                      ))}
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Related Decisions */}
      {relatedItems.length > 0 && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <Link2 size={15} /> 关联决议推荐（{relatedItems.length}）
            </span>
            <button
              type="button"
              className="row-btn rel"
              onClick={() => onFocusRelated(decision.id)}
            >
              在表格中集中对比
            </button>
          </h2>
          <div className="event-cards-grid">
            {relatedItems.map(({ ref, dec }) => {
              const relPinned = compareIds.includes(dec.id);
              return (
                <div
                  key={dec.id}
                  className="event-preview-card"
                  style={{ cursor: 'default' }}
                >
                  <div className="event-preview-top">
                    <button
                      type="button"
                      className="dec-cell-title"
                      style={{ border: 'none', background: 'transparent', padding: 0, textAlign: 'left' }}
                      onClick={() => onSelectDecision(dec.id)}
                    >
                      {dec.title_zh}
                    </button>
                    <div style={{ display: 'flex', gap: 5, flexShrink: 0 }}>
                      <button
                        type="button"
                        className={`row-btn ${relPinned ? 'pinned' : ''}`}
                        onClick={() => onToggleCompare(dec.id)}
                      >
                        <Scale size={11} /> {relPinned ? '已选' : '+ 对比'}
                      </button>
                      <button
                        type="button"
                        className="row-btn"
                        onClick={() => onSelectDecision(dec.id)}
                      >
                        查看
                      </button>
                    </div>
                  </div>
                  <div className="badge-row" style={{ marginTop: 2 }}>
                    <span className="mini-badge">{dec.group_name_zh}</span>
                    {ref.reasons.map((r) => (
                      <span key={r} className="mini-badge reason">
                        {r}
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Referenced Entities */}
      {entityEntries.length > 0 && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <Tag size={15} /> 关联词条（点击搜索所有同词条决议）
            </span>
          </h2>
          <div className="entity-groups">
            {entityEntries.map(([kind, items]) => (
              <div key={kind} className="entity-row">
                <span className="entity-label">{ENTITY_LABELS[kind] || kind}</span>
                {items.map((item) => (
                  <button
                    key={item}
                    type="button"
                    className="entity-tag"
                    onClick={() => onSearchTag(item)}
                  >
                    {item}
                  </button>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Raw Script */}
      <div className="section-card">
        <button
          type="button"
          className="raw-toggle"
          onClick={() => setShowRaw((v) => !v)}
        >
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            <Code2 size={15} /> 查看原始 Clausewitz 脚本
          </span>
          {showRaw ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
        </button>
        {showRaw && <pre className="raw-pre">{decision.raw_script}</pre>}
      </div>
    </div>
  );
}

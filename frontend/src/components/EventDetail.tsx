import { useState } from 'react';
import {
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  Copy,
  FileText,
  GitBranch,
  ListChecks,
  ScrollText,
  Sparkles,
  Zap,
} from 'lucide-react';
import type { Decision, LinkedEvent } from '../types';
import { LogicTree } from './LogicTree';

interface EventDetailProps {
  event: LinkedEvent;
  decisionsMap: Record<string, Decision>;
  eventsMap: Record<string, LinkedEvent>;
  showEnglish: boolean;
  onSelectDecision: (decisionId: string) => void;
  onSelectEvent: (eventId: string) => void;
  onCopy: (text: string, label: string) => void;
}

export function EventDetail({
  event,
  decisionsMap,
  eventsMap,
  showEnglish,
  onSelectDecision,
  onSelectEvent,
  onCopy,
}: EventDetailProps) {
  const [showRaw, setShowRaw] = useState(false);

  const parentDecisions = (event.referenced_by_decisions || [])
    .map((id) => decisionsMap[id])
    .filter(Boolean);

  const directDecSet = new Set(event.direct_decisions || []);

  const downstreamEvents = (event.triggered_events || [])
    .map((id) => eventsMap[id])
    .filter(Boolean);

  return (
    <div className="detail-container">
      {/* Header */}
      <div className="detail-header">
        <div className="detail-badges">
          <span className="badge sky">
            <ScrollText size={12} /> {event.type_zh}
          </span>
          <span className="badge">{event.namespace}</span>
          {event.is_hidden && <span className="badge purple">后台隐藏事件（无弹窗）</span>}
          {event.options.length > 0 && (
            <span className="badge gold">{event.options.length} 个玩家选项</span>
          )}
        </div>

        <h1 className="detail-title">{event.title_zh}</h1>
        {showEnglish && event.title_en && event.title_en !== event.title_zh && (
          <div className="detail-subtitle">{event.title_en}</div>
        )}

        <div className="id-row">
          <button
            type="button"
            className="code-pill"
            onClick={() => onCopy(event.id, '事件 ID')}
            title="点击复制事件 ID"
          >
            <span>{event.id}</span>
            <Copy size={12} />
          </button>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
            <FileText size={12} />
            {event.source_file}
          </span>
        </div>
      </div>

      {/* Backlinks: Parent Decisions */}
      {parentDecisions.length > 0 && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <ArrowLeft size={16} /> 关联来源决议（反向引用 · {parentDecisions.length}）
            </span>
          </h2>
          <div className="event-option-pills">
            {parentDecisions.map((dec) => (
              <button
                key={dec.id}
                type="button"
                className="event-link-chip"
                style={{
                  background: directDecSet.has(dec.id) ? 'var(--gold-soft)' : 'var(--bg-panel)',
                  borderColor: directDecSet.has(dec.id) ? 'var(--border-gold)' : 'var(--border-strong)',
                  color: directDecSet.has(dec.id) ? 'var(--gold)' : 'var(--text-primary)',
                }}
                onClick={() => onSelectDecision(dec.id)}
              >
                <span>{dec.title_zh}</span>
                <span style={{ fontSize: 11, opacity: 0.8 }}>
                  {directDecSet.has(dec.id) ? '直接触发' : '事件链'}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Event Descriptions / Narrative Variants */}
      {event.descs.length > 0 && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <BookOpen size={16} /> 事件剧情文本
              {event.descs.length > 1 ? `（共 ${event.descs.length} 个条件分支文案）` : ''}
            </span>
          </h2>
          <div className="event-cards-grid">
            {event.descs.map((d, i) => (
              <div key={`${d.key}-${i}`} className="lore-box">
                {d.condition && d.condition.length > 0 && (
                  <div
                    style={{
                      marginBottom: 8,
                      paddingBottom: 8,
                      borderBottom: '1px dashed var(--border)',
                    }}
                  >
                    <div style={{ fontSize: 11.5, color: 'var(--emerald)', marginBottom: 4, fontWeight: 600 }}>
                      分支文案触发条件：
                    </div>
                    <LogicTree
                      nodes={d.condition}
                      eventsMap={eventsMap}
                      onSelectEvent={onSelectEvent}
                    />
                  </div>
                )}
                <div>{d.text_zh}</div>
                {showEnglish && d.text_en && d.text_en !== d.text_zh && (
                  <div style={{ marginTop: 8, fontSize: 12.5, color: 'var(--text-muted)' }}>
                    {d.text_en}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Trigger & Immediate */}
      {(event.trigger.length > 0 || event.immediate.length > 0) && (
        <div className={event.trigger.length > 0 && event.immediate.length > 0 ? 'two-col' : undefined}>
          {event.trigger.length > 0 && (
            <div className="section-card">
              <h2 className="section-title">
                <span className="section-title-left">
                  <CheckCircle2 size={16} /> 事件触发条件 (`trigger`)
                </span>
              </h2>
              <LogicTree
                nodes={event.trigger}
                eventsMap={eventsMap}
                onSelectEvent={onSelectEvent}
              />
            </div>
          )}

          {event.immediate.length > 0 && (
            <div className="section-card">
              <h2 className="section-title">
                <span className="section-title-left">
                  <Zap size={16} /> 立即执行效果 (`immediate`)
                </span>
              </h2>
              <LogicTree
                nodes={event.immediate}
                eventsMap={eventsMap}
                onSelectEvent={onSelectEvent}
              />
            </div>
          )}
        </div>
      )}

      {/* Options */}
      <div className="section-card">
        <h2 className="section-title">
          <span className="section-title-left">
            <ListChecks size={16} /> 事件选项与收益（{event.options.length}）
          </span>
        </h2>
        {event.options.length === 0 ? (
          <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>
            该事件没有玩家交互选项（通常为自动执行的后台逻辑或触发后续事件）。
          </div>
        ) : (
          <div className="event-cards-grid">
            {event.options.map((opt) => (
              <div key={opt.index} className="option-card">
                <div className="option-header">
                  <div className="option-title">
                    <span className="option-index">{opt.index}</span>
                    <span>{opt.name_zh}</span>
                  </div>
                  <div style={{ display: 'flex', gap: 6 }}>
                    {opt.trait_badge && <span className="badge purple">特质：{opt.trait_badge}</span>}
                    {opt.skill_badge && <span className="badge emerald">属性：{opt.skill_badge}</span>}
                  </div>
                </div>

                {showEnglish && opt.name_en && opt.name_en !== opt.name_zh && (
                  <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{opt.name_en}</div>
                )}

                {opt.flavor_zh && (
                  <div style={{ fontSize: 12.5, color: 'var(--gold)', fontStyle: 'italic' }}>
                    “{opt.flavor_zh}”
                  </div>
                )}

                {opt.trigger.length > 0 && (
                  <div
                    style={{
                      padding: '8px 10px',
                      borderRadius: 6,
                      background: 'var(--bg-card)',
                      border: '1px solid var(--border)',
                    }}
                  >
                    <div style={{ fontSize: 11.5, color: 'var(--emerald)', fontWeight: 600, marginBottom: 4 }}>
                      选项出现条件：
                    </div>
                    <LogicTree
                      nodes={opt.trigger}
                      eventsMap={eventsMap}
                      onSelectEvent={onSelectEvent}
                    />
                  </div>
                )}

                <div>
                  <LogicTree
                    nodes={opt.effects}
                    eventsMap={eventsMap}
                    onSelectEvent={onSelectEvent}
                    emptyText="无额外效果（确认关闭事件）"
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* After */}
      {event.after.length > 0 && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <Sparkles size={16} /> 选后统一效果 (`after`)
            </span>
          </h2>
          <LogicTree
            nodes={event.after}
            eventsMap={eventsMap}
            onSelectEvent={onSelectEvent}
          />
        </div>
      )}

      {/* Downstream Chained Events */}
      {downstreamEvents.length > 0 && (
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <GitBranch size={16} /> 下游跳转事件（{downstreamEvents.length}）
            </span>
          </h2>
          <div className="event-cards-grid">
            {downstreamEvents.map((nxt) => (
              <button
                key={nxt.id}
                type="button"
                className="event-preview-card"
                onClick={() => onSelectEvent(nxt.id)}
              >
                <div className="event-preview-top">
                  <span className="event-preview-title">{nxt.title_zh}</span>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <span className="mini-badge event">{nxt.type_zh}</span>
                    <span className="mini-badge">{nxt.id}</span>
                  </div>
                </div>
              </button>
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
            <Code2 size={16} /> 查看事件原始 Clausewitz 脚本
          </span>
          {showRaw ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        </button>
        {showRaw && <pre className="raw-pre">{event.raw_script}</pre>}
      </div>
    </div>
  );
}

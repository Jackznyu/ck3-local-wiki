import { useState } from 'react';
import { ChevronDown, ChevronRight, Sparkles } from 'lucide-react';
import type { LinkedEvent, LogicNode } from '../types';

interface LogicTreeProps {
  nodes: LogicNode[];
  eventsMap: Record<string, LinkedEvent>;
  onSelectEvent: (eventId: string) => void;
  nested?: boolean;
  emptyText?: string;
}

function LogicNodeItem({
  node,
  eventsMap,
  onSelectEvent,
}: {
  node: LogicNode;
  eventsMap: Record<string, LinkedEvent>;
  onSelectEvent: (eventId: string) => void;
}) {
  const isHidden = node.kind === 'hidden';
  const [expanded, setExpanded] = useState(!isHidden);
  const hasChildren = Boolean(node.children && node.children.length > 0);

  if (node.kind === 'event' && node.event_id) {
    const ev = eventsMap[node.event_id];
    return (
      <li className="logic-item">
        <div className="logic-row">
          <span className="logic-dot effect" />
          <div>
            <button
              type="button"
              className="event-link-chip"
              onClick={() => onSelectEvent(node.event_id!)}
              title={`点击查看事件 ${node.event_id}`}
            >
              <Sparkles size={13} />
              <span>
                {ev ? `${ev.title_zh} (${node.event_id})` : node.text}
              </span>
            </button>
          </div>
        </div>
      </li>
    );
  }

  if (isHidden) {
    return (
      <li className="logic-item">
        <div className="logic-row">
          <span className="logic-dot hidden" />
          <div style={{ flex: 1 }}>
            <button
              type="button"
              className="logic-hidden-tag"
              onClick={() => setExpanded((v) => !v)}
            >
              {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              <span>
                {node.text}（{node.children?.length ?? 0} 项，点击{expanded ? '折叠' : '展开'}）
              </span>
            </button>
            {expanded && hasChildren && (
              <LogicTree
                nodes={node.children!}
                eventsMap={eventsMap}
                onSelectEvent={onSelectEvent}
                nested
              />
            )}
          </div>
        </div>
      </li>
    );
  }

  return (
    <li className="logic-item">
      <div className="logic-row">
        <span className={`logic-dot ${node.kind}`} />
        <div style={{ flex: 1 }}>
          <span
            className={
              node.kind === 'tooltip'
                ? 'logic-tooltip-text'
                : node.kind === 'raw'
                ? 'logic-raw-text'
                : undefined
            }
          >
            {node.text}
          </span>
          {hasChildren && (
            <LogicTree
              nodes={node.children!}
              eventsMap={eventsMap}
              onSelectEvent={onSelectEvent}
              nested
            />
          )}
        </div>
      </div>
    </li>
  );
}

export function LogicTree({
  nodes,
  eventsMap,
  onSelectEvent,
  nested = false,
  emptyText = '无特殊限制 / 无直接条目',
}: LogicTreeProps) {
  if (!nodes || nodes.length === 0) {
    if (nested) return null;
    return <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>{emptyText}</div>;
  }

  return (
    <ul className={`logic-list ${nested ? 'nested' : ''}`}>
      {nodes.map((node, idx) => (
        <LogicNodeItem
          key={`${idx}-${node.kind}-${node.text.slice(0, 20)}`}
          node={node}
          eventsMap={eventsMap}
          onSelectEvent={onSelectEvent}
        />
      ))}
    </ul>
  );
}

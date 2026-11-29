import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { BookOpen, Check, Copy, FileText, FolderOpen, List, PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen, Trash2 } from 'lucide-react';
import type { LocalDocItem } from 'virtual:local-docs';

const DELETABLE_CATEGORY = '地区种田分析';

interface DocsViewProps {
  docs: LocalDocItem[];
  query: string;
  onCopy: (text: string, label: string) => void;
  onDeleteDoc?: (doc: LocalDocItem) => Promise<void>;
}

interface HeadingTocItem {
  id: string;
  level: number;
  text: string;
}

type MdBlock =
  | { kind: 'heading'; level: number; text: string; id: string }
  | { kind: 'hr' }
  | { kind: 'alert'; alertType: 'NOTE' | 'TIP' | 'IMPORTANT' | 'WARNING' | 'CAUTION'; lines: string[] }
  | { kind: 'blockquote'; lines: string[] }
  | { kind: 'code'; lang: string; code: string }
  | { kind: 'table'; headers: string[]; aligns: ('left' | 'center' | 'right')[]; rows: string[][] }
  | { kind: 'list'; ordered: boolean; items: string[] }
  | { kind: 'paragraph'; text: string };

function slugify(text: string, idx: number): string {
  const clean = text
    .replace(/[`*_~]/g, '')
    .replace(/[^\p{L}\p{N}\s-]/gu, '')
    .trim()
    .replace(/\s+/g, '-')
    .toLowerCase();
  return `doc-h-${idx}-${clean || 'sec'}`;
}

function splitTableRow(line: string): string[] {
  let s = line.trim();
  if (s.startsWith('|')) s = s.slice(1);
  if (s.endsWith('|')) s = s.slice(0, -1);
  return s.split('|').map((c) => c.trim());
}

function isTableSeparator(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed.includes('|') || !trimmed.includes('-')) return false;
  const cells = splitTableRow(trimmed);
  return cells.length > 0 && cells.every((c) => /^:?-{2,}:?$/.test(c));
}

function parseAligns(line: string): ('left' | 'center' | 'right')[] {
  return splitTableRow(line).map((c) => {
    if (c.startsWith(':') && c.endsWith(':')) return 'center';
    if (c.endsWith(':')) return 'right';
    return 'left';
  });
}

function parseMarkdown(md: string): { blocks: MdBlock[]; toc: HeadingTocItem[] } {
  const lines = md.replace(/\r\n/g, '\n').split('\n');
  const blocks: MdBlock[] = [];
  const toc: HeadingTocItem[] = [];
  let i = 0;
  let hIdx = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const line = raw.trim();

    if (!line) {
      i++;
      continue;
    }

    // Fenced code block
    if (line.startsWith('```')) {
      const lang = line.slice(3).trim();
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      blocks.push({ kind: 'code', lang, code: codeLines.join('\n') });
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(line)) {
      blocks.push({ kind: 'hr' });
      i++;
      continue;
    }

    // Heading
    const hm = line.match(/^(#{1,4})\s+(.+)$/);
    if (hm) {
      const level = hm[1].length;
      const text = hm[2].trim();
      const id = slugify(text, hIdx++);
      blocks.push({ kind: 'heading', level, text, id });
      if (level === 2 || level === 3) {
        toc.push({ id, level, text: text.replace(/[`*]/g, '') });
      }
      i++;
      continue;
    }

    // Alert / Blockquote
    if (line.startsWith('>')) {
      const qLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        qLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i++;
      }
      const alertMatch = qLines[0]?.match(/^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]$/i);
      if (alertMatch) {
        blocks.push({
          kind: 'alert',
          alertType: alertMatch[1].toUpperCase() as 'NOTE' | 'TIP' | 'IMPORTANT' | 'WARNING' | 'CAUTION',
          lines: qLines.slice(1).filter((l) => l.length > 0),
        });
      } else {
        blocks.push({ kind: 'blockquote', lines: qLines.filter((l) => l.length > 0) });
      }
      continue;
    }

    // GFM Table
    if (line.includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(line);
      const aligns = parseAligns(lines[i + 1]);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().includes('|') && lines[i].trim() !== '') {
        rows.push(splitTableRow(lines[i]));
        i++;
      }
      blocks.push({ kind: 'table', headers, aligns, rows });
      continue;
    }

    // List (unordered or ordered)
    const ulMatch = raw.match(/^\s*[-*]\s+(.+)$/);
    const olMatch = raw.match(/^\s*\d+\.\s+(.+)$/);
    if (ulMatch || olMatch) {
      const ordered = Boolean(olMatch);
      const items: string[] = [];
      while (i < lines.length) {
        const cur = lines[i];
        const m = ordered ? cur.match(/^\s*\d+\.\s+(.+)$/) : cur.match(/^\s*[-*]\s+(.+)$/);
        if (m) {
          items.push(m[1].trim());
          i++;
        } else if (/^\s{2,}([-*]|\d+\.)\s+/.test(cur)) {
          // Nested sub-bullet appended cleanly with line break
          const sub = cur.trim().replace(/^[-*]\s+/, '• ');
          if (items.length > 0) items[items.length - 1] += `<br>${sub}`;
          i++;
        } else {
          break;
        }
      }
      blocks.push({ kind: 'list', ordered, items });
      continue;
    }

    // Paragraph
    const pLines: string[] = [line];
    i++;
    while (
      i < lines.length &&
      lines[i].trim() !== '' &&
      !lines[i].trim().startsWith('#') &&
      !lines[i].trim().startsWith('>') &&
      !lines[i].trim().startsWith('```') &&
      !/^(-{3,}|\*{3,}|_{3,})$/.test(lines[i].trim()) &&
      !(lines[i].includes('|') && i + 1 < lines.length && isTableSeparator(lines[i + 1])) &&
      !/^\s*([-*]|\d+\.)\s+/.test(lines[i])
    ) {
      pLines.push(lines[i].trim());
      i++;
    }
    blocks.push({ kind: 'paragraph', text: pLines.join(' ') });
  }

  return { blocks, toc };
}

function renderInline(text: string, keyPrefix = ''): ReactNode[] {
  // Split on <br> first
  const segments = text.split(/<br\s*\/?>/gi);
  const out: ReactNode[] = [];
  segments.forEach((seg, sIdx) => {
    if (sIdx > 0) out.push(<br key={`${keyPrefix}-br-${sIdx}`} />);
    // Tokenize inline markdown: code, bold, italic, [传统]/[教义]/[传承]/[革新] badges
    const tokenRe = /(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*|\[(?:传统|教义|传承|革新)\])/g;
    let last = 0;
    let m: RegExpExecArray | null;
    let tIdx = 0;
    while ((m = tokenRe.exec(seg)) !== null) {
      if (m.index > last) {
        out.push(seg.slice(last, m.index));
      }
      const tok = m[0];
      const k = `${keyPrefix}-${sIdx}-${tIdx++}`;
      if (tok.startsWith('`') && tok.endsWith('`')) {
        const inner = tok.slice(1, -1);
        if (inner === '[传统]' || inner === '[教义]' || inner === '[传承]' || inner === '[革新]') {
          const cls =
            inner === '[传统]'
              ? 'doc-tag-trad'
              : inner === '[教义]'
              ? 'doc-tag-faith'
              : inner === '[传承]'
              ? 'doc-tag-legacy'
              : 'doc-tag-innov';
          out.push(
            <span key={k} className={`doc-tag ${cls}`}>
              {inner.slice(1, -1)}
            </span>
          );
        } else {
          out.push(
            <code key={k} className="doc-inline-code">
              {inner}
            </code>
          );
        }
      } else if (tok.startsWith('**') && tok.endsWith('**')) {
        out.push(<strong key={k}>{renderInline(tok.slice(2, -2), k)}</strong>);
      } else if (tok.startsWith('*') && tok.endsWith('*')) {
        out.push(
          <em key={k} className="doc-em">
            {renderInline(tok.slice(1, -1), k)}
          </em>
        );
      } else {
        const cls =
          tok === '[传统]'
            ? 'doc-tag-trad'
            : tok === '[教义]'
            ? 'doc-tag-faith'
            : tok === '[传承]'
            ? 'doc-tag-legacy'
            : 'doc-tag-innov';
        out.push(
          <span key={k} className={`doc-tag ${cls}`}>
            {tok.slice(1, -1)}
          </span>
        );
      }
      last = m.index + tok.length;
    }
    if (last < seg.length) {
      out.push(seg.slice(last));
    }
  });
  return out;
}

const ALERT_LABELS: Record<'NOTE' | 'TIP' | 'IMPORTANT' | 'WARNING' | 'CAUTION', string> = {
  NOTE: '说明',
  TIP: '实战技巧',
  IMPORTANT: '重点提示',
  WARNING: '注意',
  CAUTION: '警告',
};

export function DocsView({ docs, query, onCopy, onDeleteDoc }: DocsViewProps) {
  const [selectedId, setSelectedId] = useState<string>(docs[0]?.id ?? '');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(true);
  const [tocOpen, setTocOpen] = useState<boolean>(true);
  const [tocH2Only, setTocH2Only] = useState<boolean>(false);
  const [activeHeadingId, setActiveHeadingId] = useState<string>('');
  const readerRef = useRef<HTMLDivElement | null>(null);

  const filteredDocs = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return docs;
    return docs.filter(
      (d) =>
        d.title.toLowerCase().includes(q) ||
        d.category.toLowerCase().includes(q) ||
        d.summary.toLowerCase().includes(q) ||
        d.filename.toLowerCase().includes(q) ||
        d.content.toLowerCase().includes(q)
    );
  }, [docs, query]);

  const groupedDocs = useMemo(() => {
    const groups: { category: string; items: LocalDocItem[] }[] = [];
    const map = new Map<string, LocalDocItem[]>();
    for (const d of filteredDocs) {
      const cat = d.category || '攻略笔记';
      let arr = map.get(cat);
      if (!arr) {
        arr = [];
        map.set(cat, arr);
        groups.push({ category: cat, items: arr });
      }
      arr.push(d);
    }
    return groups;
  }, [filteredDocs]);

  useEffect(() => {
    if (filteredDocs.length > 0 && !filteredDocs.some((d) => d.id === selectedId)) {
      setSelectedId(filteredDocs[0].id);
    }
  }, [filteredDocs, selectedId]);

  const activeDoc = filteredDocs.find((d) => d.id === selectedId) ?? filteredDocs[0] ?? null;

  useEffect(() => {
    readerRef.current?.scrollTo({ top: 0 });
  }, [activeDoc?.id]);

  const parsed = useMemo(() => {
    if (!activeDoc) return { blocks: [], toc: [] };
    return parseMarkdown(activeDoc.content);
  }, [activeDoc]);

  const visibleToc = useMemo(() => {
    if (!tocH2Only) return parsed.toc;
    return parsed.toc.filter((h) => h.level === 2);
  }, [parsed.toc, tocH2Only]);

  const hasSubHeadings = useMemo(() => parsed.toc.some((h) => h.level === 3), [parsed.toc]);

  useEffect(() => {
    setActiveHeadingId(parsed.toc[0]?.id ?? '');
  }, [activeDoc?.id, parsed.toc]);

  const scrollToHeading = (id: string) => {
    setActiveHeadingId(id);
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleCopyDoc = () => {
    if (!activeDoc) return;
    onCopy(activeDoc.content, `已复制文档《${activeDoc.title}》Markdown 源码`);
    setCopiedId(activeDoc.id);
    window.setTimeout(() => setCopiedId((prev) => (prev === activeDoc.id ? null : prev)), 1800);
  };

  const handleDeleteDoc = async (doc: LocalDocItem) => {
    if (!onDeleteDoc || doc.category !== DELETABLE_CATEGORY || deletingId) return;
    const ok = window.confirm(
      `确定删除这篇地区种田文档吗？\n\n《${doc.title}》\n文件：docs/${doc.filename}\n\n此操作会直接删除本地 Markdown 文件。`
    );
    if (!ok) return;
    setDeletingId(doc.id);
    try {
      await onDeleteDoc(doc);
    } catch {
      // Toast already handled by caller
    } finally {
      setDeletingId((prev) => (prev === doc.id ? null : prev));
    }
  };

  if (docs.length === 0) {
    return (
      <div className="page-scroll">
        <div className="empty-state">
          <BookOpen size={36} color="var(--gold)" />
          <div style={{ fontSize: 15, fontWeight: 600 }}>暂无本地攻略文档</div>
          <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>
            将任意 Markdown 文件放入 <code>{`${__PROJECT_ROOT__}\\docs\\`}</code> 目录即可自动显示。
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="docs-page">
      {/* Left compact vertical doc title list */}
      {sidebarOpen && (
        <aside className="docs-sidebar">
          <div className="docs-sidebar-head">
            <span className="docs-sidebar-title">
              <BookOpen size={14} color="var(--gold)" />
              <span>攻略文档 ({filteredDocs.length})</span>
            </span>
            <button
              type="button"
              className="docs-icon-btn"
              onClick={() => setSidebarOpen(false)}
              title="收起文档列表（宽屏阅读）"
            >
              <PanelLeftClose size={14} />
            </button>
          </div>

          <div className="docs-sidebar-list">
            {groupedDocs.length === 0 ? (
              <div className="docs-sidebar-empty">无匹配文档</div>
            ) : (
              groupedDocs.map((grp) => (
                <div key={grp.category} className="docs-sidebar-group">
                  <div className="docs-sidebar-group-label">
                    <span>{grp.category}</span>
                    <span className="docs-sidebar-group-count">{grp.items.length}</span>
                  </div>
                  <div className="docs-sidebar-items">
                    {grp.items.map((doc) => {
                      const isActive = activeDoc?.id === doc.id;
                      const canDelete = Boolean(onDeleteDoc && doc.category === DELETABLE_CATEGORY);
                      const isDeleting = deletingId === doc.id;
                      const tip = doc.summary
                        ? `${doc.title}\n${doc.summary}\n更新：${doc.updated}`
                        : `${doc.title} (${doc.updated})`;
                      return (
                        <div key={doc.id} className={`docs-nav-row ${isActive ? 'active' : ''}`}>
                          <button
                            type="button"
                            className={`docs-nav-item ${isActive ? 'active' : ''}`}
                            onClick={() => setSelectedId(doc.id)}
                            title={tip}
                          >
                            <FileText size={13} className="docs-nav-icon" />
                            <span className="docs-nav-title">{doc.title}</span>
                          </button>
                          {canDelete && (
                            <button
                              type="button"
                              className="docs-nav-del-btn"
                              disabled={isDeleting}
                              onClick={() => void handleDeleteDoc(doc)}
                              title={`删除 docs/${doc.filename}`}
                              aria-label={`删除 ${doc.title}`}
                            >
                              <Trash2 size={13} />
                            </button>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="docs-sidebar-foot" title={`${__PROJECT_ROOT__}\\docs\\`}>
            <FolderOpen size={12} />
            <span>
              目录：<code>docs/</code> · 自动热更新
            </span>
          </div>
        </aside>
      )}

      {/* Right independent scrollable reader */}
      <div className="docs-reader-pane" ref={readerRef}>
        {!activeDoc ? (
          <div className="empty-state" style={{ marginTop: 32 }}>
            未找到包含“{query}”的攻略文档
          </div>
        ) : (
          <div className="docs-reader-shell">
            {/* Compact single-row sticky toolbar (never wraps TOC into content) */}
            <div className="docs-toolbar">
              <div className="docs-toolbar-meta">
                {!sidebarOpen && (
                  <button
                    type="button"
                    className="tool-btn"
                    onClick={() => setSidebarOpen(true)}
                    title="展开左侧文档列表"
                  >
                    <PanelLeftOpen size={13} />
                    <span>文档列表 ({filteredDocs.length})</span>
                  </button>
                )}
                <span className="docs-cat-pill">{activeDoc.category}</span>
                <span className="docs-date">{activeDoc.updated}</span>
                <span className="docs-toc-sep" />
                <span className="docs-toolbar-doc-title" title={activeDoc.title}>
                  {activeDoc.title}
                </span>
              </div>
              <div className="docs-toolbar-actions">
                {parsed.toc.length > 0 && (
                  <button
                    type="button"
                    className={`tool-btn ${tocOpen ? 'active' : ''}`}
                    onClick={() => setTocOpen((v) => !v)}
                    title={tocOpen ? '收起右侧目录大纲' : '展开右侧目录大纲'}
                  >
                    {tocOpen ? <PanelRightClose size={13} /> : <PanelRightOpen size={13} />}
                    <span>目录 ({parsed.toc.length})</span>
                  </button>
                )}
                <button type="button" className="tool-btn" onClick={handleCopyDoc} title="复制完整 Markdown 原文">
                  {copiedId === activeDoc.id ? <Check size={13} /> : <Copy size={13} />}
                  <span>{copiedId === activeDoc.id ? '已复制原文' : '复制 Markdown'}</span>
                </button>
                {onDeleteDoc && activeDoc.category === DELETABLE_CATEGORY && (
                  <button
                    type="button"
                    className="tool-btn docs-del-btn"
                    disabled={deletingId === activeDoc.id}
                    onClick={() => void handleDeleteDoc(activeDoc)}
                    title={`删除本地文件 docs/${activeDoc.filename}`}
                  >
                    <Trash2 size={13} />
                    <span>{deletingId === activeDoc.id ? '删除中...' : '删除文档'}</span>
                  </button>
                )}
              </div>
            </div>

            {/* Rendered Markdown Article */}
            <article className="docs-article">
              {parsed.blocks.map((blk, bIdx) => {
                if (blk.kind === 'hr') {
                  return <hr key={bIdx} className="docs-hr" />;
                }
                if (blk.kind === 'heading') {
                  if (blk.level === 1) {
                    return (
                      <h1 key={bIdx} id={blk.id} className="docs-h1">
                        {renderInline(blk.text, `h-${bIdx}`)}
                      </h1>
                    );
                  }
                  if (blk.level === 2) {
                    return (
                      <h2 key={bIdx} id={blk.id} className="docs-h2">
                        {renderInline(blk.text, `h-${bIdx}`)}
                      </h2>
                    );
                  }
                  if (blk.level === 3) {
                    return (
                      <h3 key={bIdx} id={blk.id} className="docs-h3">
                        {renderInline(blk.text, `h-${bIdx}`)}
                      </h3>
                    );
                  }
                  return (
                    <h4 key={bIdx} id={blk.id} className="docs-h4">
                      {renderInline(blk.text, `h-${bIdx}`)}
                    </h4>
                  );
                }
                if (blk.kind === 'alert') {
                  return (
                    <div key={bIdx} className={`docs-alert docs-alert-${blk.alertType.toLowerCase()}`}>
                      <div className="docs-alert-title">{ALERT_LABELS[blk.alertType]}</div>
                      <div className="docs-alert-body">
                        {blk.lines.map((ln, li) => (
                          <p key={li}>{renderInline(ln, `al-${bIdx}-${li}`)}</p>
                        ))}
                      </div>
                    </div>
                  );
                }
                if (blk.kind === 'blockquote') {
                  return (
                    <blockquote key={bIdx} className="docs-quote">
                      {blk.lines.map((ln, li) => (
                        <p key={li}>{renderInline(ln, `bq-${bIdx}-${li}`)}</p>
                      ))}
                    </blockquote>
                  );
                }
                if (blk.kind === 'code') {
                  return (
                    <pre key={bIdx} className="docs-codeblock">
                      <code>{blk.code}</code>
                    </pre>
                  );
                }
                if (blk.kind === 'list') {
                  const Tag = blk.ordered ? 'ol' : 'ul';
                  return (
                    <Tag key={bIdx} className="docs-list">
                      {blk.items.map((it, ii) => (
                        <li key={ii}>{renderInline(it, `li-${bIdx}-${ii}`)}</li>
                      ))}
                    </Tag>
                  );
                }
                if (blk.kind === 'table') {
                  return (
                    <div key={bIdx} className="docs-table-wrap">
                      <table className="docs-table">
                        <thead>
                          <tr>
                            {blk.headers.map((h, hi) => (
                              <th key={hi} style={{ textAlign: blk.aligns[hi] ?? 'left' }}>
                                {renderInline(h, `th-${bIdx}-${hi}`)}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {blk.rows.map((row, ri) => (
                            <tr key={ri}>
                              {blk.headers.map((_, ci) => (
                                <td key={ci} style={{ textAlign: blk.aligns[ci] ?? 'left' }}>
                                  {renderInline(row[ci] ?? '', `td-${bIdx}-${ri}-${ci}`)}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  );
                }
                return (
                  <p key={bIdx} className="docs-p">
                    {renderInline(blk.text, `p-${bIdx}`)}
                  </p>
                );
              })}
            </article>
          </div>
        )}
      </div>

      {/* Right independent scrollable TOC outline (never overlays article content) */}
      {activeDoc && tocOpen && parsed.toc.length > 0 && (
        <aside className="docs-toc-aside">
          <div className="docs-sidebar-head">
            <span className="docs-sidebar-title">
              <List size={14} color="var(--gold)" />
              <span>本文目录 ({visibleToc.length})</span>
            </span>
            <div className="docs-toc-head-actions">
              {hasSubHeadings && (
                <button
                  type="button"
                  className={`docs-toc-mode-btn ${tocH2Only ? 'active' : ''}`}
                  onClick={() => setTocH2Only((v) => !v)}
                  title="切换仅显示一级章节或显示全部子标题"
                >
                  {tocH2Only ? '全部' : '仅大节'}
                </button>
              )}
              <button
                type="button"
                className="docs-icon-btn"
                onClick={() => setTocOpen(false)}
                title="收起目录"
              >
                <PanelRightClose size={14} />
              </button>
            </div>
          </div>
          <nav className="docs-toc-nav" aria-label="文档目录">
            {visibleToc.map((h) => (
              <button
                key={h.id}
                type="button"
                className={`docs-toc-item ${h.level === 3 ? 'sub' : 'main'} ${activeHeadingId === h.id ? 'active' : ''}`}
                onClick={() => scrollToHeading(h.id)}
                title={h.text}
              >
                <span className="docs-toc-item-text">{h.text}</span>
              </button>
            ))}
          </nav>
        </aside>
      )}
    </div>
  );
}

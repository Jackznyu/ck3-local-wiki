import { History, RefreshCw, Terminal } from 'lucide-react';
import type { ChangelogData, WikiMeta } from '../types';

interface ChangelogViewProps {
  meta: WikiMeta;
  changelog: ChangelogData | null;
  rebuilding: boolean;
  onRebuild: () => void;
  onSelectDecision: (id: string) => void;
  onSelectEvent: (id: string) => void;
}

export function ChangelogView({
  meta,
  changelog,
  rebuilding,
  onRebuild,
  onSelectDecision,
  onSelectEvent,
}: ChangelogViewProps) {
  const decDiff = changelog?.decisions;
  const evDiff = changelog?.events;

  return (
    <div className="page-scroll">
      <div className="detail-container">
        <div className="detail-header">
          <div className="detail-badges">
            <span className="badge gold">当前版本：{meta.game_version}</span>
            <span className="badge">上次构建耗时：{meta.build_seconds}s</span>
            <span className="badge sky">
              已同步官方简中词条：{meta.stats.loc_zh_keys.toLocaleString()} 条
            </span>
          </div>
          <h1 className="detail-title">版本快照与游戏更新追踪</h1>
          <div className="detail-subtitle">
            游戏路径：{meta.game_dir}
          </div>
        </div>

        {/* Stats */}
        <div className="stats-grid">
          <div className="stat-box">
            <div className="stat-value">{meta.stats.decisions_non_debug}</div>
            <div className="stat-label">正式决议（总计 {meta.stats.decisions_total}）</div>
          </div>
          <div className="stat-box">
            <div className="stat-value">{meta.stats.decisions_with_events}</div>
            <div className="stat-label">包含关联事件的决议</div>
          </div>
          <div className="stat-box">
            <div className="stat-value">{meta.stats.linked_events_total}</div>
            <div className="stat-label">已解析关联事件（含事件链）</div>
          </div>
          <div className="stat-box">
            <div className="stat-value">{meta.stats.total_game_events_indexed.toLocaleString()}</div>
            <div className="stat-label">全游戏已建立索引的事件总数</div>
          </div>
        </div>

        {/* How to update */}
        <div className="section-card">
          <h2 className="section-title">
            <span className="section-title-left">
              <Terminal size={16} /> 游戏更新后如何快速同步？
            </span>
            <button
              type="button"
              className="tool-btn primary"
              onClick={onRebuild}
              disabled={rebuilding}
            >
              <RefreshCw size={14} />
              <span>{rebuilding ? '正在扫描游戏文件...' : '立即同步本地游戏数据'}</span>
            </button>
          </h2>
          <div style={{ fontSize: 13.5, color: 'var(--text-secondary)', lineHeight: 1.7 }}>
            <div>
              每当 CK3 发布新 DLC 或补丁后，只需运行一次同步命令（约 8 秒完成全量提取、官方中文同步与差异对比）：
            </div>
            <pre className="raw-pre" style={{ maxHeight: 100 }}>
              python backend/build_wiki.py
            </pre>
            <div style={{ marginTop: 8, fontSize: 12.5, color: 'var(--text-muted)' }}>
              提示：如果同时运行了 <code>python backend/server.py</code>，可直接点击右上角「立即同步本地游戏数据」按钮自动刷新网页；也可以在 <code>backend/config.json</code> 的 <code>mods</code> 数组中加入 MOD 目录，叠加生成带 MOD 的本地维基。
            </div>
          </div>
        </div>

        {/* Diff summary */}
        {changelog && (
          <div className="section-card">
            <h2 className="section-title">
              <span className="section-title-left">
                <History size={16} />
                {changelog.is_initial_baseline
                  ? `已建立初始基线快照（${changelog.current_version}）`
                  : `版本对比：${changelog.previous_version} → ${changelog.current_version}`}
              </span>
            </h2>

            {changelog.is_initial_baseline ? (
              <div style={{ fontSize: 13.5, color: 'var(--text-secondary)', lineHeight: 1.7 }}>
                当前已保存 <strong>{changelog.current_version}</strong> 的完整哈希快照。下次游戏更新并重新运行同步后，这里会自动展示所有<strong>新增、条件/花费/效果改动、或被移除</strong>的决议与关联事件清单。
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                {/* Decisions diff */}
                <div>
                  <div style={{ fontSize: 13.5, fontWeight: 700, marginBottom: 8 }}>
                    决议变更：
                    <span style={{ color: 'var(--emerald)', marginLeft: 8 }}>
                      +{decDiff?.added.length ?? 0} 新增
                    </span>
                    <span style={{ color: 'var(--gold)', marginLeft: 10 }}>
                      ~{decDiff?.modified.length ?? 0} 改动
                    </span>
                    <span style={{ color: 'var(--crimson)', marginLeft: 10 }}>
                      -{decDiff?.removed.length ?? 0} 移除
                    </span>
                  </div>
                  <div className="diff-list">
                    {decDiff?.added.map((item) => (
                      <div
                        key={`add-${item.id}`}
                        className="diff-row"
                        onClick={() => onSelectDecision(item.id)}
                      >
                        <span>
                          <strong style={{ color: 'var(--emerald)' }}>[新增]</strong> {item.title_zh}
                        </span>
                        <span className="mini-badge">{item.id}</span>
                      </div>
                    ))}
                    {decDiff?.modified.map((item) => (
                      <div
                        key={`mod-${item.id}`}
                        className="diff-row"
                        onClick={() => onSelectDecision(item.id)}
                      >
                        <span>
                          <strong style={{ color: 'var(--gold)' }}>[改动]</strong> {item.title_zh}
                          {item.reasons && (
                            <span style={{ fontSize: 12, color: 'var(--text-muted)', marginLeft: 8 }}>
                              （{item.reasons.join('、')}）
                            </span>
                          )}
                        </span>
                        <span className="mini-badge">{item.id}</span>
                      </div>
                    ))}
                    {decDiff?.removed.map((item) => (
                      <div key={`rem-${item.id}`} className="diff-row" style={{ cursor: 'default' }}>
                        <span>
                          <strong style={{ color: 'var(--crimson)' }}>[移除]</strong> {item.title_zh}
                        </span>
                        <span className="mini-badge">{item.id}</span>
                      </div>
                    ))}
                    {decDiff &&
                      decDiff.added.length === 0 &&
                      decDiff.modified.length === 0 &&
                      decDiff.removed.length === 0 && (
                        <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>
                          与上次快照相比，决议无变化。
                        </div>
                      )}
                  </div>
                </div>

                {/* Events diff */}
                <div>
                  <div style={{ fontSize: 13.5, fontWeight: 700, marginBottom: 8 }}>
                    关联事件变更：
                    <span style={{ color: 'var(--emerald)', marginLeft: 8 }}>
                      +{evDiff?.added.length ?? 0} 新增
                    </span>
                    <span style={{ color: 'var(--gold)', marginLeft: 10 }}>
                      ~{evDiff?.modified.length ?? 0} 改动
                    </span>
                    <span style={{ color: 'var(--crimson)', marginLeft: 10 }}>
                      -{evDiff?.removed.length ?? 0} 移除
                    </span>
                  </div>
                  <div className="diff-list">
                    {evDiff?.added.slice(0, 40).map((item) => (
                      <div
                        key={`eadd-${item.id}`}
                        className="diff-row"
                        onClick={() => onSelectEvent(item.id)}
                      >
                        <span>
                          <strong style={{ color: 'var(--emerald)' }}>[新增]</strong> {item.title_zh}
                        </span>
                        <span className="mini-badge">{item.id}</span>
                      </div>
                    ))}
                    {evDiff?.modified.slice(0, 40).map((item) => (
                      <div
                        key={`emod-${item.id}`}
                        className="diff-row"
                        onClick={() => onSelectEvent(item.id)}
                      >
                        <span>
                          <strong style={{ color: 'var(--gold)' }}>[改动]</strong> {item.title_zh}
                        </span>
                        <span className="mini-badge">{item.id}</span>
                      </div>
                    ))}
                    {evDiff &&
                      evDiff.added.length === 0 &&
                      evDiff.modified.length === 0 &&
                      evDiff.removed.length === 0 && (
                        <div style={{ fontSize: 13, color: 'var(--text-muted)' }}>
                          与上次快照相比，关联事件无变化。
                        </div>
                      )}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Snapshots History */}
        {changelog && changelog.snapshots.length > 0 && (
          <div className="section-card">
            <h2 className="section-title">
              <span className="section-title-left">
                <History size={16} /> 已保存的历史快照（{changelog.snapshots.length}）
              </span>
            </h2>
            <div className="diff-list">
              {changelog.snapshots.map((s) => (
                <div key={s.file} className="diff-row" style={{ cursor: 'default' }}>
                  <div>
                    <strong>{s.game_version}</strong>
                    <span style={{ fontSize: 12, color: 'var(--text-muted)', marginLeft: 10 }}>
                      {new Date(s.created_at).toLocaleString('zh-CN')}
                    </span>
                  </div>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <span className="mini-badge">{s.decisions_count} 决议</span>
                    <span className="mini-badge event">{s.events_count} 事件</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

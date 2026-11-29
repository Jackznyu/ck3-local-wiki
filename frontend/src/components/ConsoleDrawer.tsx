import { useEffect, useMemo, useState } from 'react';
import { Copy, Search, Terminal, X } from 'lucide-react';
import type { CulturesPayload, ReligionsPayload, TraitsPayload } from '../typesPhase2';
import type {
  AllEventsIndexPayload,
  LegaciesPayload,
  MaaPayload,
  ModifiersPayload,
} from '../typesPhase3';

type ConsoleCategory =
  | 'quick'
  | 'events'
  | 'modifiers'
  | 'innovations'
  | 'cultures'
  | 'traditions'
  | 'traits'
  | 'faiths'
  | 'tenets'
  | 'maa'
  | 'legacies';

interface ConsoleDrawerProps {
  open: boolean;
  onClose: () => void;
  onCopy: (text: string, label: string) => void;
  // Shared already-loaded datasets (ConsoleDrawer can also request lazy load)
  allEventsIndex: AllEventsIndexPayload | null;
  modifiersData: ModifiersPayload | null;
  culturesData: CulturesPayload | null;
  religionsData: ReligionsPayload | null;
  traitsData: TraitsPayload | null;
  maaData: MaaPayload | null;
  legaciesData: LegaciesPayload | null;
  onEnsureDataset: (kind: 'events' | 'modifiers' | 'cultures' | 'religions' | 'traits' | 'maa' | 'legacies') => void;
}

interface CommandEntry {
  key: string;
  title: string;
  subtitle?: string;
  badge?: string;
  commands: { label: string; cmd: string }[];
}

const QUICK_CHEATS: { title: string; desc: string; cmd: (cid: string) => string }[] = [
  { title: '无视前置条件（决议/建筑/法律神器）', desc: '开关型命令，再输入一次关闭', cmd: () => 'bypass_requirements' },
  { title: 'AI 必定同意所有外交提议', desc: '开关型命令（Yesmen）', cmd: () => 'yesmen' },
  { title: '增加金钱 +5000', desc: '可自行修改末尾数值', cmd: () => 'gold 5000' },
  { title: '增加国库（Treasury）+5000', desc: '天朝/行政制国库，填角色 ID 可指定目标', cmd: (cid) => (cid ? `effect character:${cid} = { add_treasury = 5000 }` : 'effect add_treasury = 5000') },
  { title: '增加威望 +5000', desc: '主角威望', cmd: () => 'prestige 5000' },
  { title: '增加虔诚 +5000', desc: '主角虔诚', cmd: () => 'piety 5000' },
  { title: '增加功绩（Merit）+5000', desc: '天朝/贤能制功绩', cmd: (cid) => (cid ? `effect character:${cid} = { change_merit = 5000 }` : 'effect change_merit = 5000') },
  { title: '增加影响力（Influence）+5000', desc: '行政制影响力', cmd: (cid) => (cid ? `effect character:${cid} = { change_influence = 5000 }` : 'effect change_influence = 5000') },
  { title: '增加正统性（Legitimacy）+1000', desc: '快速提升统治正统性等级', cmd: (cid) => (cid ? `effect character:${cid} = { add_legitimacy = 1000 }` : 'effect add_legitimacy = 1000') },
  { title: '增加宗族威望（Renown）+5000', desc: '用于快速点满宗族传承', cmd: () => 'effect dynasty = { add_dynasty_prestige = 5000 }' },
  { title: '指定未成年孩子开启「命运之子」故事线', desc: '请在上方填写目标孩子的角色 ID（需 <16 岁）', cmd: (cid) => `effect character:${cid || '孩子ID'} = { save_scope_as = destiny_child add_character_modifier = { modifier = bp2_destined_modifier } set_variable = { name = destiny_child value = scope:destiny_child } } create_story = { type = story_destiny_child save_scope_as = story } scope:story = { set_variable = { name = destiny_child value = scope:destiny_child } }` },
  { title: '解锁当前文化全部时代革新', desc: '直接拉满当前文化科技', cmd: () => 'discover_all_eras' },
  { title: '全生活方式经验 +5000', desc: '同时增加五系生活方式经验', cmd: (cid) => (cid ? `add_lifestyle_xp_all 5000 ${cid}` : 'add_lifestyle_xp_all 5000') },
  { title: '六维基础属性各 +10', desc: '外交/军事/管理/谋略/学识/勇武', cmd: (cid) => (cid ? `effect character:${cid} = { add_diplomacy_skill = 10 add_martial_skill = 10 add_stewardship_skill = 10 add_intrigue_skill = 10 add_learning_skill = 10 add_prowess_skill = 10 }` : 'effect add_diplomacy_skill = 10 add_martial_skill = 10 add_stewardship_skill = 10 add_intrigue_skill = 10 add_learning_skill = 10 add_prowess_skill = 10') },
  { title: '清空所有压力', desc: '压力归零', cmd: (cid) => (cid ? `effect character:${cid} = { add_stress = -400 }` : 'effect add_stress = -400') },
  { title: '首都伯爵领发展度 +20', desc: '快速拉高首都发展度', cmd: () => 'effect capital_county = { change_development_level = 20 }' },
  { title: '移除全部特质', desc: '清空角色特质', cmd: (cid) => (cid ? `clear_traits ${cid}` : 'clear_traits') },
];

const CATEGORIES: { id: ConsoleCategory; label: string }[] = [
  { id: 'quick', label: '常用秘籍' },
  { id: 'events', label: '事件' },
  { id: 'modifiers', label: '修正' },
  { id: 'innovations', label: '革新' },
  { id: 'cultures', label: '文化' },
  { id: 'traditions', label: '传统' },
  { id: 'traits', label: '特质' },
  { id: 'faiths', label: '信仰' },
  { id: 'tenets', label: '教义' },
  { id: 'maa', label: '兵种' },
  { id: 'legacies', label: '宗族传承' },
];

export function ConsoleDrawer({
  open,
  onClose,
  onCopy,
  allEventsIndex,
  modifiersData,
  culturesData,
  religionsData,
  traitsData,
  maaData,
  legaciesData,
  onEnsureDataset,
}: ConsoleDrawerProps) {
  const [cat, setCat] = useState<ConsoleCategory>('events');
  const [search, setSearch] = useState('');
  const [charId, setCharId] = useState('');
  const [modYears, setModYears] = useState('');
  const [maaSize, setMaaSize] = useState('5');

  // Auto-load required dataset when switching console category
  useEffect(() => {
    if (!open) return;
    if (cat === 'events') onEnsureDataset('events');
    else if (cat === 'modifiers') onEnsureDataset('modifiers');
    else if (cat === 'innovations' || cat === 'cultures' || cat === 'traditions') onEnsureDataset('cultures');
    else if (cat === 'faiths' || cat === 'tenets') onEnsureDataset('religions');
    else if (cat === 'traits') onEnsureDataset('traits');
    else if (cat === 'maa') onEnsureDataset('maa');
    else if (cat === 'legacies') onEnsureDataset('legacies');
  }, [open, cat, onEnsureDataset]);

  const cid = charId.trim();
  const yrs = modYears.trim();
  const q = search.trim().toLowerCase();

  const entries: CommandEntry[] = useMemo(() => {
    if (!open) return [];

    const wrapCharScope = (inner: string) =>
      cid ? `effect character:${cid} = { ${inner} }` : `effect ${inner}`;

    if (cat === 'quick') {
      return QUICK_CHEATS.filter(
        (x) => !q || x.title.toLowerCase().includes(q) || x.desc.toLowerCase().includes(q) || x.cmd(cid).toLowerCase().includes(q)
      ).map((x, idx) => ({
        key: `q-${idx}`,
        title: x.title,
        subtitle: x.desc,
        commands: [{ label: '复制', cmd: x.cmd(cid) }],
      }));
    }

    if (cat === 'events') {
      if (!allEventsIndex) return [];
      const list = allEventsIndex.events.filter(
        (e) =>
          !q ||
          e.t_zh.toLowerCase().includes(q) ||
          e.t_en.toLowerCase().includes(q) ||
          e.id.toLowerCase().includes(q) ||
          e.ns.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map((e) => ({
        key: e.id,
        title: e.t_zh,
        subtitle: `${e.id}${e.t_en && e.t_en !== e.t_zh ? ` · ${e.t_en}` : ''}`,
        badge: e.hidden ? '隐藏事件' : `${e.opts}选项`,
        commands: [
          { label: '触发事件', cmd: cid ? `event ${e.id} ${cid}` : `event ${e.id}` },
        ],
      }));
    }

    if (cat === 'modifiers') {
      if (!modifiersData) return [];
      const list = modifiersData.modifiers.filter(
        (m) =>
          !q ||
          m.name_zh.toLowerCase().includes(q) ||
          m.name_en.toLowerCase().includes(q) ||
          m.id.toLowerCase().includes(q) ||
          m.stats.some((s) => s.toLowerCase().includes(q))
      );
      const durPart = yrs && /^\d+$/.test(yrs) ? ` years = ${yrs}` : '';
      return list.slice(0, 60).map((m) => {
        const primaryScope = m.scopes[0] || 'character';
        const cmds: { label: string; cmd: string }[] = [];
        if (primaryScope === 'dynasty') {
          cmds.push({
            label: durPart ? `添加宗族修正(${yrs}年)` : '添加永久宗族修正',
            cmd: wrapCharScope(`dynasty = { add_dynasty_modifier = { modifier = ${m.id}${durPart} } }`),
          });
          cmds.push({
            label: '移除',
            cmd: wrapCharScope(`dynasty = { remove_dynasty_modifier = ${m.id} }`),
          });
        } else if (primaryScope === 'house') {
          cmds.push({
            label: durPart ? `添加家族修正(${yrs}年)` : '添加永久家族修正',
            cmd: wrapCharScope(`house = { add_house_modifier = { modifier = ${m.id}${durPart} } }`),
          });
          cmds.push({
            label: '移除',
            cmd: wrapCharScope(`house = { remove_house_modifier = ${m.id} }`),
          });
        } else if (primaryScope === 'county') {
          cmds.push({
            label: durPart ? `首都伯爵领(${yrs}年)` : '添加首都永久修正',
            cmd: wrapCharScope(`capital_county = { add_county_modifier = { modifier = ${m.id}${durPart} } }`),
          });
          cmds.push({
            label: '移除',
            cmd: wrapCharScope(`capital_county = { remove_county_modifier = ${m.id} }`),
          });
        } else {
          cmds.push({
            label: durPart ? `添加角色修正(${yrs}年)` : '添加永久角色修正',
            cmd: wrapCharScope(`add_character_modifier = { modifier = ${m.id}${durPart} }`),
          });
          cmds.push({
            label: '移除',
            cmd: wrapCharScope(`remove_character_modifier = ${m.id}`),
          });
        }
        return {
          key: m.id,
          title: m.name_zh,
          subtitle: `${m.id} · ${m.stats.slice(0, 2).join('，')}`,
          badge: `${m.is_permanent ? '★永久 · ' : ''}${m.scopes_zh[0] || '角色修正'}`,
          commands: cmds,
        };
      });
    }

    if (cat === 'innovations') {
      if (!culturesData) return [];
      const list = culturesData.innovations.filter(
        (i) =>
          !q ||
          i.name_zh.toLowerCase().includes(q) ||
          i.name_en.toLowerCase().includes(q) ||
          i.id.toLowerCase().includes(q) ||
          i.era_zh.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map((i) => ({
        key: i.id,
        title: i.name_zh,
        subtitle: `${i.id} · ${i.era_zh}`,
        badge: i.group_zh,
        commands: [
          { label: '解锁革新', cmd: `discover_innovation ${i.id}` },
          { label: '通过 effect 添加', cmd: wrapCharScope(`culture = { add_innovation = ${i.id} }`) },
        ],
      }));
    }

    if (cat === 'cultures') {
      if (!culturesData) return [];
      const list = culturesData.cultures.filter(
        (c) =>
          !q ||
          c.name_zh.toLowerCase().includes(q) ||
          c.name_en.toLowerCase().includes(q) ||
          c.id.toLowerCase().includes(q) ||
          c.heritage_zh.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map((c) => ({
        key: c.id,
        title: c.name_zh,
        subtitle: `${c.id} · ${c.heritage_zh}传承`,
        badge: c.ethos_zh,
        commands: [
          { label: '设为角色文化', cmd: cid ? `set_culture ${c.id} ${cid}` : `set_culture ${c.id}` },
        ],
      }));
    }

    if (cat === 'traditions') {
      if (!culturesData) return [];
      const list = culturesData.traditions.filter(
        (t) =>
          !q ||
          t.name_zh.toLowerCase().includes(q) ||
          t.name_en.toLowerCase().includes(q) ||
          t.id.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map((t) => ({
        key: t.id,
        title: t.name_zh,
        subtitle: t.id,
        badge: t.category_zh,
        commands: [
          { label: '添加到当前文化', cmd: wrapCharScope(`culture = { add_culture_tradition = ${t.id} }`) },
          { label: '移除', cmd: wrapCharScope(`culture = { remove_culture_tradition = ${t.id} }`) },
        ],
      }));
    }

    if (cat === 'traits') {
      if (!traitsData) return [];
      const list = traitsData.traits.filter(
        (t) =>
          !q ||
          t.name_zh.toLowerCase().includes(q) ||
          t.name_en.toLowerCase().includes(q) ||
          t.id.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map((t) => ({
        key: t.id,
        title: t.name_zh,
        subtitle: `${t.id} · ${t.modifiers.slice(0, 2).join('，')}`,
        badge: t.category_zh,
        commands: [
          { label: '添加特质', cmd: cid ? `add_trait ${t.id} ${cid}` : `add_trait ${t.id}` },
          { label: '移除', cmd: cid ? `remove_trait ${t.id} ${cid}` : `remove_trait ${t.id}` },
        ],
      }));
    }

    if (cat === 'faiths') {
      if (!religionsData) return [];
      const list = religionsData.faiths.filter(
        (f) =>
          !q ||
          f.name_zh.toLowerCase().includes(q) ||
          f.name_en.toLowerCase().includes(q) ||
          f.id.toLowerCase().includes(q) ||
          f.religion_zh.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map((f) => ({
        key: f.id,
        title: f.name_zh,
        subtitle: `${f.id} · ${f.religion_zh}`,
        badge: f.family_zh,
        commands: [
          { label: '改信此信仰', cmd: cid ? `set_faith ${f.id} ${cid}` : `set_faith ${f.id}` },
        ],
      }));
    }

    if (cat === 'tenets') {
      if (!religionsData) return [];
      const list = religionsData.tenets.filter(
        (t) =>
          !q ||
          t.name_zh.toLowerCase().includes(q) ||
          t.name_en.toLowerCase().includes(q) ||
          t.id.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map((t) => ({
        key: t.id,
        title: t.name_zh,
        subtitle: t.id,
        commands: [
          { label: '添加到当前信仰 (1.21)', cmd: wrapCharScope(`faith = { add_tenet = ${t.id} }`) },
        ],
      }));
    }

    if (cat === 'maa') {
      if (!maaData) return [];
      const sz = /^\d+$/.test(maaSize.trim()) ? maaSize.trim() : '5';
      const list = maaData.maa.filter(
        (m) =>
          !q ||
          m.name_zh.toLowerCase().includes(q) ||
          m.name_en.toLowerCase().includes(q) ||
          m.id.toLowerCase().includes(q) ||
          m.type_zh.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map((m) => ({
        key: m.id,
        title: m.name_zh,
        subtitle: `${m.id} · 攻${m.damage}/防${m.toughness}`,
        badge: m.type_zh,
        commands: [
          {
            label: `生成 ${sz} 级兵团`,
            cmd: wrapCharScope(`create_maa_regiment = { type = ${m.id} check_can_recruit = no size = ${sz} }`),
          },
        ],
      }));
    }

    if (cat === 'legacies') {
      if (!legaciesData) return [];
      const flat = legaciesData.tracks.flatMap((tr) =>
        tr.perks.map((pk) => ({ tr, pk }))
      );
      const list = flat.filter(
        ({ tr, pk }) =>
          !q ||
          pk.name_zh.toLowerCase().includes(q) ||
          tr.name_zh.toLowerCase().includes(q) ||
          pk.id.toLowerCase().includes(q)
      );
      return list.slice(0, 60).map(({ tr, pk }) => ({
        key: pk.id,
        title: `${tr.name_zh} · Lv.${pk.tier} ${pk.name_zh}`,
        subtitle: pk.id,
        commands: [
          {
            label: '解锁该传承',
            cmd: wrapCharScope(`dynasty = { add_dynasty_perk = ${pk.id} }`),
          },
        ],
      }));
    }

    return [];
  }, [
    open,
    cat,
    q,
    cid,
    yrs,
    maaSize,
    allEventsIndex,
    modifiersData,
    culturesData,
    religionsData,
    traitsData,
    maaData,
    legaciesData,
  ]);

  if (!open) return null;

  return (
    <aside className="console-panel" aria-label="CK3 控制台命令助手">
      <div className="drawer-topbar">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: 'var(--gold)', fontWeight: 700 }}>
          <Terminal size={16} />
          <span>CK3 控制台命令助手</span>
        </div>
        <button type="button" className="tool-btn" onClick={onClose} title="收起控制台面板 (Alt+C)">
          <X size={14} /> 收起
        </button>
      </div>

      {/* Category Pills */}
      <div className="console-cats">
        {CATEGORIES.map((c) => (
          <button
            key={c.id}
            type="button"
            className={`chip-toggle ${cat === c.id ? 'on' : ''}`}
            onClick={() => setCat(c.id)}
          >
            {c.label}
          </button>
        ))}
      </div>

      {/* Search + Optional Parameters */}
      <div className="console-controls">
        <div className="search-wrap" style={{ maxWidth: 'none' }}>
          <Search size={14} className="search-icon" />
          <input
            type="text"
            className="search-input"
            style={{ paddingTop: 6, paddingBottom: 6, fontSize: 12.5 }}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="输入中文名、英文名、ID 或属性词条过滤..."
          />
          {search && (
            <button type="button" className="search-clear" onClick={() => setSearch('')}>
              <X size={14} />
            </button>
          )}
        </div>

        <div className="console-param-row">
          <label className="console-param">
            <span>目标角色 ID（留空=主角）</span>
            <input
              type="text"
              className="filter-select"
              value={charId}
              onChange={(e) => setCharId(e.target.value)}
              placeholder="例如 12345"
            />
          </label>
          {cat === 'modifiers' && (
            <label className="console-param">
              <span>持续年数（留空=永久）</span>
              <input
                type="text"
                className="filter-select"
                value={modYears}
                onChange={(e) => setModYears(e.target.value)}
                placeholder="永久"
              />
            </label>
          )}
          {cat === 'maa' && (
            <label className="console-param">
              <span>兵团规模 (size)</span>
              <input
                type="text"
                className="filter-select"
                value={maaSize}
                onChange={(e) => setMaaSize(e.target.value)}
                placeholder="5"
              />
            </label>
          )}
        </div>
      </div>

      {/* Command List */}
      <div className="console-list">
        {entries.length === 0 ? (
          <div className="empty-state" style={{ padding: '32px 12px' }}>
            {cat !== 'quick' && !search ? '正在加载或暂无数据...' : '没有匹配的命令条目'}
          </div>
        ) : (
          entries.map((entry) => (
            <div key={entry.key} className="console-card">
              <div className="console-card-head">
                <div style={{ minWidth: 0 }}>
                  <div className="console-card-title">{entry.title}</div>
                  {entry.subtitle && <div className="console-card-sub">{entry.subtitle}</div>}
                </div>
                {entry.badge && <span className="mini-badge major">{entry.badge}</span>}
              </div>

              <div className="console-cmd-list">
                {entry.commands.map((c, idx) => (
                  <div key={idx} className="console-cmd-row">
                    <code className="console-code">{c.cmd}</code>
                    <button
                      type="button"
                      className="row-btn pinned"
                      style={{ flexShrink: 0 }}
                      onClick={() => onCopy(c.cmd, `控制台命令 (${c.label})`)}
                      title={`点击复制：${c.cmd}`}
                    >
                      <Copy size={11} /> {c.label}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ))
        )}
      </div>

      <div className="console-foot">
        提示：游戏需以 <code>-debug_mode</code> 启动，按 <code>~</code> 打开控制台粘贴执行。
      </div>
    </aside>
  );
}

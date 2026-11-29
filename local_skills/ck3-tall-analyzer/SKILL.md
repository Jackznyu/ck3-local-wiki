---
name: ck3-tall-analyzer
description: CK3 1.21+ (Florin) 领地种田选址与公国市场分析。直读本地游戏文件获取精确地形、港口、特殊区划、货栈、地区修正、灾害、潜在特产、食物50/50保障、副男爵村庄白嫖潜力与公国市场最优分配，支持常规封建/氏族/行政/日本/曼荼罗、商共（--mode republic）、庄园小吸大（--mode baron）与游牧牧场（--mode nomad）多政体隔离视角。
---

# CK3 1.21+ 领地种田与公国市场分析

> **核心原则**：严禁凭记忆估算伯爵领/男爵领数、港口、特产、地形加成、特殊区划或地区修正，**始终先运行脚本读取本地源文件**。
> **上下文控制纪律**：本 `SKILL.md` 已涵盖全部常规封建分析规则，**常规任务无需读取长考据文档**；仅在涉及特化流派时，按下方「按需参考路由」读取对应的小体积 `references/*.md`（2~3 KB）。

---

## 一、脚本调用速查与大图两段式纪律

脚本：`f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py`
默认游戏目录：`C:\Program Files (x86)\Steam\steamapps\common\Crusader Kings III\game`

```powershell
# 1. 中文/模糊地名反查头衔 ID
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" --search 圭内斯

# 2. 中小王国/公国常规分析（<=10 公国可直接带 --details --cultures）
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" k_hungary --date 867 --details --cultures

# 3. 大型王国/帝国（>10 公国）两段式省上下文查询：先跑总览筛 T1/T2，再仅对选中的 2~4 个公国跑 --details
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" e_italy --date 1066
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" d_sicily d_lombardia --date 1066 --include-neighbors --details --cultures

# 4. 特化流派/政体隔离开关（不传 --mode 则 100% 为常规封建视角）
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" d_sicily d_venice --date 1066 --mode republic --details --cultures
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" k_hungary --date 867 --mode baron --details
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" --all --date 1066 --mode nomad --sort nomad --top 10

# 5. 全图/大区反查找地块（--all 扫全图，或换 e_*/--region 扫大区；先 --top N 筛榜，再对前 2~3 名跑 --details）
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" --all --date 1066 --sort mines --top 10
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" --all --date 1066 --mode baron --sort baron --top 10
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" --all --date 1066 --sort tall-county --top 10
```

关键参数：`--all`、`--sort feudal|republic|baron|mines|religious|nomad|tall-county`、`--top N`、`--date 867|1066|1178|YYYY.M.D`、`--mode feudal|republic|baron|nomad`、`--ports all|sea-only`、`--include-neighbors`、`--region <id>`、`--details`、`--cultures`、`--json-out <path>`。

### 按需参考路由（仅对应场景读取，避免冗余上下文）
| 触发场景 | 需读取的精简参考文件（位于本 Skill 目录 `references/`） |
| :--- | :--- |
| 宗教双区流 / 内陆无港娱乐区 / 9 税种×5 属性 / 传统村庄流与住宅共存 / 特殊矿山配村庄 / 车队驿站 | `references/tax-and-religious.md` |
| 商共 / 共和制选址（配 `--mode republic`） | `references/republic-siting.md` |
| 庄园家主厅「小吸大」男爵大城流 / 曼荼罗寺庙城堡（配 `--mode baron`） | `references/baron-siphon.md` |
| 氏族制 / 行政制 / 天朝制 / 贤能制 / 宫帐制（直辖城市、国库与庄园宅邸产货） | `references/governments-settled.md` |
| 日本律令制 / 总领制 / 东南亚曼荼罗制（低 `domain_limit_max` 卷单县 + 日本庄园集群，配 `--sort tall-county`） | `references/japan-and-mandala.md` |
| 游牧制牧场肥力 / 畜群 / 蒙古包选址（配 `--mode nomad`） | `references/nomad-siting.md` |
| 深入分析文化混融与 4 层传承需求（配合 `--cultures`） | `references/cultural-heritages.md` |
| 如游戏近期热修，查看版本平衡 Diff | `f:\Work\ck3-local-wiki\logs\latest_update_report.md` |

---

## 二、常规封建种田核心评估框架

1. **剧本时代与开局空地节奏锚点（禁止拿中晚满级画大饼）**：
   - **时代硬年份**：部落 `0`、中早 `843`（867 部落需先补满部落革新门槛）、**中盛最早 `1050`**、中晚 `1200`。
   - **区分总男爵槽与开局已建副男爵**：867 大量副男爵为空地（`none`），前期不能把空地算成现成村庄产能，须区分前期现成产能与中后期补满上限。
   - **三阶段产能锚点**：867 第 1 代锁部落（资源 **Lv2**、常规 **Lv1**、已建村庄 **+15**、1 级酿酒 **+40 啤**）；1066 起步中早（资源 **Lv4**、常规 **Lv2**、村庄 **+30**）；1050 中盛解锁资源 **Lv5~6**（酒石→明矾等加工链）与村庄 **+45**；1200 中晚解锁资源 **Lv7~10** 与村庄 **+75**。

2. **直辖上限、男爵分工与商路解法**：
   - **直辖上限**：1.21 管理不再加常规直辖上限（`STEWARDSHIP_SKILL_FOR_DOMAIN_LIMIT_INCREASE = 200`），常规稳定在 **6~10**（极限 **11~12**），方案须严格卡在此区间内。
   - **男爵分工**：伯爵领首府走城市化大城路线；非首府副男爵常规走「村庄区 + 宗教社区/神殿」多线白嫖本地潜力。
   - **商路补货**：有 1~2 块 2 孔烂地时封**伯爵级共和封臣**最省心（男爵级市长不能开线；伯爵共和自带 1 条自主利润线、运力 40、省 1 直辖）；全肥地公国用首府**邀请/赞助庇护商人**自主跑线，**委托路线**（200 威望、运力 35、继承易断）仅作小缺口应急。

3. **收入模型、食物 50/50 与三层商品物流**：
   - **非共和收入本质**：`建筑固定月税 × 税种倍率 × 地产总倍率`（繁荣 100 给 `+25%`）；商品核心价值是按份吃满 `trade_good_need`，低价基础品过量盈余对直辖税 0 边际提升。
   - **食物 50/50 铁律**：规模 1→10 级需求 `50/100/150/250/350/450/600/750/900/1100`，强制拆为 **50% 谷物 + 50% 肉/鱼**（9 级城吃 **54 谷 + 54 肉/鱼**；素食/禁肉换舒适品，允鱼限鱼）；**每缺 1 点食物 = 规模基线 -1、民众好感 -0.1**。
   - **三层商品物流**：
     - **① 可配给基础品（8 类 / 16 种 `is_basic = yes`）**：谷、肉鱼、牲畜、酒、木工、石、基础金属、贵金属。公爵及以上非共和自带免费**配给路线**（公 1/王 2/帝 3/霸 4），可跨公国从领内原料地免费抽调。
     - **② 非基础低价死角（4 类：舒适品、纺织原料、衣物、书纸）**：配给不能运且单价低、AI 商人前期极少主动运——选址最须盯紧本地潜力、副男爵村庄或行会转化。
     - **③ 非基础高价品（8 类：盐/明矾/染料/奢消/奢品/珍宝/香/药）**：后期高繁荣极易吸引商路进口。
   - **两大隐藏供货引擎**：① **副男爵村庄区**（满级每座同时白嫖本县未选潜力各 `+75`，露天矿明矾/盐 50、铁/铜 25、金/银/宝石/玉 10，牛羊送奶酪 30）；② **大城行会区**（不挑潜力转化啤酒 200 / 肉 300 / 皮革 300 / 书纸 300 / 纺织品 400 / 玻璃 50 / 珠宝 150）。

4. **港口、货栈、特殊区划与区域相对评价**：
   - **港口**：伯爵领首府临海或临**可通航大河**等效，区分默认首府与迁首府可港。
   - **货栈枢纽 (`Entrepot`)**：子建筑返还货带 `skip_internal_fulfillment = yes`（本地与配给均不可用），对非共和的核心价值是 `+20~+80` 规模基线与吸商。
   - **特殊区划与永久修正**：矿山、大学、奇观与 `game_start.txt` 永久修正优先（特殊矿山男爵领配 `村庄区` 叠采矿倍率，见 `references/tax-and-religious.md`）；圣地按实际收益/流派加分；提示洪灾风险。
   - **区域相对评价**：立足目标范围“矮子里拔将军”，无需强拉西西里对照；结合王国配给互补与当地文化/宗教特化（`--cultures` 检出异常或用户指定流派时再读对应 `references/*.md`）。

---

## 三、报告落盘与 Wiki 前端规范

1. **落盘路径与命名**：写入 `f:\Work\ck3-local-wiki\docs\`。先读 `C:\Program Files (x86)\Steam\steamapps\common\Crusader Kings III\launcher\launcher-settings.json` 的 `rawVersion`（如 `1.21.0.3`），扫描 `docs/` 已有数字前缀顺延命名为 **`NN-v<rawVersion>-<剧本年份>-<地区名>种田分析.md`**（同版本修订覆盖，新版本顺延新建）。
2. **必需 YAML Frontmatter**：
   ```yaml
   ---
   title: "[v1.21.0.3] <剧本年份> <地区名>种田与市场选址分析"
   category: 地区种田分析
   summary: <一句话浓缩核心亮点、直辖方案与短板解法>
   updated: YYYY-MM-DD
   ---
   ```
3. **文案与渲染规范**：使用标准 GFM（表格、列表、`> [!NOTE]`/`[!TIP]`/`[!WARNING]`），**避免 `mermaid` 代码块**，正文不带入 Skill 内部指令口号；落盘后在聊天中给可点击文件链接 + 2~3 条核心拍板结论即可。
4. **正文推荐结构**：① 剧本开局与代际节奏锚点 → ② 公爵领总览决策表（含伯/男均与去低均、港口、特殊/货栈/圣地/洪灾、食 50/50、基础 8 / 低价死角 4 / 高价 8 / 总 20）→ ③ 落地分流（T1 直辖严控 6~10、T2 原料库+配给连线、T3 放养）→ ④ 主力公国伯爵领明细与资源分配表（标出前期空地现状 vs 后期村庄白嫖、互卡与邻补）→ ⑤ 流派适配与避坑速查。

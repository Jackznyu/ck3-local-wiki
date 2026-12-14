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
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" --all --date 1066 --religion christianity --sort religious --top 15
python "f:\Work\ck3-local-wiki\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" --all --date 1066 --empire-core --sort empire-core --top 10
```

关键参数：`--all`、`--sort feudal|republic|baron|mines|religious|nomad|tall-county|empire-core`、`--religion <宗教>`、`--faith <信仰/礼仪>`、`--empire-core`（大帝国首都改稻为桑优化）、`--top N`、`--date 867|1066|1178|YYYY.M.D`、`--mode feudal|republic|baron|nomad`、`--ports all|sea-only`、`--include-neighbors`、`--region <id>`、`--details`、`--cultures`、`--no-cache`、`--json-out <path>`。

### 按需参考路由（仅对应场景读取，避免冗余上下文）
| 触发场景 | 需读取的精简参考文件（位于本 Skill 目录 `references/`） |
| :--- | :--- |
| **通用深度数值**：9 税种×5 属性、聚集地规模双口径验算（2-1-1 开荒→中盛白板保底 vs 满供）、控制力全量正负账本（含副男爵/副城扣控、经济建筑倒扣、驻军定值与宗教区/孔塔多替代稳控）、王/皇城区定位、公国首府取舍与瘟疫抗性闭环、核心区划税基/裁缝铺/港口吃亚麻、资源三档税基（含农业子建税种差）与锁槽 | `references/economy-and-districts.md` |
| **通用文化速查**：深入分析文化混融与 59 传承 4 层专属需求（含基础品供品配给参考，配合 `--cultures`） | `references/cultural-heritages.md` |
| **宗教/神权流**：宗教双区闭环、神权制与教会制、俗世神职全直辖神殿与建造回本参考（配 `--sort religious`） | `references/religious-and-theocracy.md` |
| **村庄/矿山流**：传统村庄叠槽、住宅+村庄共存、特殊矿山放大器与车队驿站（配 `--sort mines`） | `references/villages-and-mines.md` |
| **商共/共和流**：商共消费黑洞与套利选址（配 `--mode republic`） | `references/republic-siting.md` |
| **庄园小吸大流**：家主厅 V 虹吸男爵大城 / 曼荼罗寺庙城堡（配 `--mode baron`） | `references/baron-siphon.md` |
| **其他定居政体**：氏族制 / 行政 / 天朝 / 贤能 / 宫帐 / 部落与村社过渡（直辖城市、国库与宅邸产货） | `references/governments-settled.md` |
| **低直辖硬顶政体**：日本律令 / 总领制 / 东南亚曼荼罗制（卷单县 + 日本庄园集群，配 `--sort tall-county`） | `references/japan-and-mandala.md` |
| **游牧政体**：牧场肥力 / 畜群 / 蒙古包选址（配 `--mode nomad`） | `references/nomad-siting.md` |
| 如游戏近期热修，查看版本平衡 Diff | `f:\Work\ck3-local-wiki\logs\latest_update_report.md` |

---

## 二、常规封建种田核心评估框架

1. **实战规划锚点（以开荒 → 中盛成型为主，下调 1200+ 中晚权重，严禁按满级满供画大饼）**：
   - **时代硬年份**：部落 `0`、中早 `843`（867 部落需先补满部落革新门槛）、**中盛最早 `1050`**、中晚 `1200`。
   - **默认评估窗口**：**867 / 1066 剧本默认以「开荒期（资源 Lv2~4、常规区划 2-1-1 混搭过渡）→ 中盛主力成型期（1050，资源 Lv5~6、常规区划 3-2-2 → 3-3-3 渐进成型）」为核心决策权重**；**1200 中世纪晚期内容（`包买制` 资源 Lv7~10、4 级城堡、`dlr=4` 的行会大厅/主街集市、Lv5 满配）显著降权**，仅在 **1178 剧本**或用户明确要求大后期满配时再按终盘规划。
   - **区分总男爵槽与开局已建副男爵**：867 大量副男爵为空地（`none`），前期不能把空地算成现成村庄产能；三阶段实操锚点：867 部落（资源 **Lv2**、常规 **Lv1**、已建村庄 **+15**）、1066 中早（资源 **Lv4**、常规 **Lv1~2**、村庄 **+30**）、1050 中盛（资源 **Lv5~6**、常规 **Lv2~3**、村庄 **+45**）。
   - **双口径核账铁律（拒绝“时代解锁即满级满供”幻觉！）**：
     - 评估**聚集地规模**与**控制力**时，**严禁**默认区划与子建筑瞬间拉满时代上限、也**严禁**默认奢品/舒适品/金属/书纸/皮革 100% 不断供（尤其开荒期与偏远/非十全十美地区常态存在缺货与 2-1-1 过渡期）。
     - 凡涉及规模冲槽或控制力达标，必须按 **「① 断供/残供白板保底（0 奢品、过渡等级 2-1-1 / 3-2-2）」** 与 **「② 供货达标预期」** 双口径验算，优先用 **0 供给依赖的硬规模/硬稳控建筑** 兜底。
   - **聚集地规模与槽位真实门槛（`COUNTY_DISTRICT_SLOTS = 1 + district_slot_add`）**：
     - **Lv1~2 (100~299) = 2 槽 / Lv3~4 (300~499) = 3 槽 / Lv5~6 (500~699) = 4 槽 / Lv7~8 (700~899) = 5 槽 / Lv9~10 (900~1000) = 6 槽**（**700 即开第 5 常规槽，900 开第 6 槽**；缺粮每缺 1 点直接 `-1` 规模基线）。
     - 开荒期（Lv1~2）**港口区**（`dlr=0` 船坞/给养仓/码头，码头白板直给 `+25/+50/+70` 规模且不靠吃货）> **行会区**（保底稳但规模低）>> **市场区**（中盛 Lv3 裁缝铺才发力） / **贵族区**（前期缺奢品易成 0 税白板）。通用白板主建筑规模最高为 **住宅区 / 贵族区（`+50/+100/+110/+120`）**；**宗教区 `pb_temple` 通用白板仅 `+50/+70/+80/+100`**（仅带 `繁衍生息` 信条时才额外 `+10~+40`）。
   - **控制力完整账本与城墙取舍（严禁漏算全县扣控项！）**：
     - **目标分级线**：默认基础 `35`；**`<35` 为红线崩盘区（扣 30%~90% 税且每月繁荣度倒退）**；**`≥50` 为种田满税生死线（`all_tax_mult = 0`，55~100 不再增税，仅加征召兵/补员/防优势）**。
     - **必须全额计入的 5 类负向扣控**：① **县首府聚落等级**（Lv2 村庄 `-5` / Lv3 集镇 `-15` / Lv4 大市镇 `-20` / **Lv5 城市 `-25`** / Lv6 `-35` / Lv7 `-45` / Lv8 `-60` / Lv9 `-70` / Lv10 `-85`）；② **县内全部副男爵领的聚落等级叠加扣控**（每座升到 Lv2~5 的副男爵——尤其是 AI 爱建住宅的**副城市 `city_holding`**——同样会叠加扣本县 `-5 ~ -25`！副男爵拍村庄/宗教社区的隐藏核心价值就是把规模压死在 Lv1 避免扣控）；③ **经济/规模建筑倒扣**（住宅 `郊区 -1~-5`、港口 `水手酒馆 -1~-5`、娱乐 `酒馆街/妓院`、贸易中心 `城镇特许法庭 -1~-5`、`公社土地` 村庄 `-10`）；④ **民众好感负值连锁扣控**（高规模/缺粮/异文化/高恐怖值拖入负值再扣 `-3 ~ -15`）；⑤ **低正统性扣控**（`-5 ~ -20`）。
     - **城墙与官僚区硬规则**：`城墙区` 极度怕断供（Lv2 白板仅 `+30`、Lv3 白板仅 `+35`，满供 `+60/+95` 全靠吃金属/木工/皮革/珠宝）；驻扎常备军 `control_value` 为**固定单队值**（轻步/弓 `+2`、重步/轻骑 `+4`、重骑 `+8` + 城堡 `+2~+5`，**不按兵团规模乘算**）。因此：**① 王国/帝国首都**可用 **官僚区**（Lv2 白板 `+35` / Lv3 满 3 控建白板 `+75`，0 供给依赖，与行会法院/公证处互斥）替代城墙稳控（但 Lv7~9 大城仍须压死副城规模并叠加驻军/海事/特长）；**② 非首都大县（无论沿海还是内陆）常规均须保留城墙区**——港口 `海事法庭 Lv3` 白板仅 `+15`（有纸 `+20`，抵消 `水手酒馆 -3` 后仅净 `+12~+17`），绝不足以单独在非首都 Lv5~7 大城拆城墙稳 50 控；若本档恰好走 `律法主义` 宗教流（`pb_temple` 吃纸 + `教会法庭` 白板 + `游行步道` 蜂蜜，或拉丁系村庄 `城堡村`），经逐项核账亦可作非首都替代稳控参考。详表见 `references/economy-and-districts.md`。

2. **直辖上限、男爵分工与商路解法**：
   - **直辖上限与跨公国精挑**：1.21 管理不再加常规直辖上限（`STEWARDSHIP_SKILL_FOR_DOMAIN_LIMIT_INCREASE = 200`），常规稳定在 **6~10**（极限 **11~12**），方案须严格卡在此区间内；大帝国/多核心玩法不必强求整公国直辖，可持 **3 公爵头衔（仅 `-15` 好感）** 跨公国精挑 **3~6 男奇观/矿山/高税大县**（封建制给公爵头衔全挂封建选举可打包防分家，氏族未转行政前须控次子分家）。
   - **男爵分工与先建再封**：伯爵领首府走城市化大城路线；非首府副男爵常规走「村庄区 + 宗教社区（医务室叠全县瘟疫抗性）」多线白嫖本地潜力并压死 Lv1 防扣控。同公国内 2 男小县/烂地可先由玩家亲手拍好指定资源主区（15 金，AI 封臣通常不拆改）再分封，既控市场供给又不浪费直辖槽。
   - **商路补货与养商边界**：有 1~2 块 2 孔烂地时封**伯爵级共和封臣**最省心（男爵级市长不能开线；伯爵共和自带 1 条自主利润线、运力 40、省 1 直辖）；全肥地公国用首府**邀请/赞助庇护商人**自主跑线，**委托路线**（200 威望、运力 35、继承易断）仅作小缺口应急。庇护商人朝贡税（基 0%~30%，吃君权/封臣税倍率）属 0 直辖成本的锦上添花，收益量级远不及直辖增税建筑，切忌为喂商人利润而清空本公国粮食/刚需自产；规划已有封臣的原料库公国时须留意**无法直接改建封臣资源产地**，优先选原生分布契合或先收回/占领拍好主区再分封（详见 `references/economy-and-districts.md`）。

3. **收入模型、食物 50/50 与三层商品物流**：
   - **非共和收入本质**：`建筑固定月税 × 税种倍率 × 地产总倍率`（繁荣 100 给 `+25%`）；商品核心价值是按份吃满 `trade_good_need`，低价基础品过量盈余对直辖税 0 边际提升。
   - **食物 50/50 铁律**：规模 1→10 级需求 `50/100/150/250/350/450/600/750/900/1100`，强制拆为 **50% 谷物 + 50% 肉/鱼**（9 级城吃 **54 谷 + 54 肉/鱼**；素食/禁肉换舒适品，允鱼限鱼）；**每缺 1 点食物 = 规模基线 -1、民众好感 -0.1**。
   - **三层商品物流**：
     - **① 可配给基础品（8 类 / 16 种 `is_basic = yes`）**：谷、肉鱼、牲畜、酒、木工、石、基础金属、贵金属。公爵及以上非共和自带免费**配给路线**（公 1/王 2/帝 3/霸 4），可跨公国从领内原料地免费抽调。
     - **② 非基础低价死角（4 类：舒适品、纺织原料、衣物、书纸）**：配给不能运且单价低、AI 商人前期极少主动运——选址最须盯紧本地潜力、副男爵村庄或行会转化。
     - **③ 非基础高价品（8 类：盐/明矾/染料/奢消/奢品/珍宝/香/药）**：后期高繁荣极易吸引商路进口；但**奢侈消费品（糖/香料）**在贵族区与大城起量后需求极容易爆炸，大帝国核心公国本地自产价值极高。
   - **单公国自给 vs 大帝国首都「改稻为桑」**：小体量或无腹地时优先保本公国 8 基础+4 低价死角自给（默认模式）；王/帝级手握 2~4 条免费配给与封臣原料库时，首都核心公国可加 **`--empire-core`**，放弃用核心县种 `1.0` 税基的粮肉木石，优先保 **`2.0` 税基主区（丝绸/香料/糖/陶瓷/药材/象牙）与金银矿**（详细税基见 `references/economy-and-districts.md`）。
   - **两大隐藏供货引擎**：① **副男爵村庄区**（满级每座同时白嫖本县未选潜力各 `+75`，露天矿明矾/盐 50、铁/铜 25、金/银/宝石/玉 10，牛羊送奶酪 30）；② **大城行会区**（不挑潜力转化啤酒 200 / 肉 300 / 皮革 300 / 书纸 300 / 纺织品 400 / 玻璃 50 / 珠宝 150）。

4. **港口、货栈、特殊区划与区域相对评价**：
   - **港口**：伯爵领首府临海或临**可通航大河**等效，区分默认首府与迁首府可港；**船坞/码头点名硬吃 `亚麻 (flax)`**（棉/毛不能替代），主打港口流须核查本地亚麻或外贸补货方案。
   - **货栈枢纽 (`Entrepot`)**：子建筑返还货带 `skip_internal_fulfillment = yes`（本地与配给均不可用），对非共和的核心价值是 `+20~+80` 规模基线与吸商；若交由共和封臣吃货栈须封**伯爵级共和封臣**（男爵不可开线）。
   - **特殊区划与永久修正**：矿山、大学、奇观与 `game_start.txt` / `11_bounty_regions.txt` 丰饶区永久修正优先（特殊矿山男爵领配 `村庄区` 叠采矿倍率，见 `references/villages-and-mines.md`）；圣地按实际收益/流派加分；提示洪灾风险。
   - **区域相对评价与风味平衡**：立足目标范围“矮子里拔将军”，无需强拉西西里对照；结合王国配给互补与当地文化/宗教特化（`--cultures` 检出异常或用户指定流派时再读对应 `references/*.md`）。**所有流派套路、特定传承/教义/传统组合均定位为“平衡风味与强度的可选参考思路”，顺势契合时再推荐，绝不为了追求极限数值强行要求跨传承硬洗或死绑固定模板**。

---

## 三、报告落盘与 Wiki 前端规范

1. **落盘路径与命名**：写入 `f:\Work\ck3-local-wiki\docs\`。先读 `C:\Program Files (x86)\Steam\steamapps\common\Crusader Kings III\launcher\launcher-settings.json` 的 `rawVersion`（如 `1.21.1`），扫描 `docs/` 已有数字前缀顺延命名为 **`NN-v<rawVersion>-<剧本年份>-<地区名>种田分析.md`**（同版本修订覆盖，新版本顺延新建）。
2. **必需 YAML Frontmatter**：
   ```yaml
   ---
   title: "[v1.21.1] <剧本年份> <地区名>种田与市场选址分析"
   category: 地区种田分析
   summary: <一句话浓缩核心亮点、直辖方案与短板解法>
   updated: YYYY-MM-DD
   ---
   ```
3. **文案与渲染规范**：使用标准 GFM（表格、列表、`> [!NOTE]`/`[!TIP]`/`[!WARNING]`），**避免 `mermaid` 代码块**，正文不带入 Skill 内部指令口号；落盘后在聊天中给可点击文件链接 + 2~3 条核心拍板结论即可。
4. **正文推荐结构**：① 剧本开局与代际节奏锚点 → ② 公爵领总览决策表（含伯/男均与去低均、港口、特殊/货栈/圣地/洪灾、食 50/50、基础 8 / 低价死角 4 / 高价 8 / 总 20）→ ③ 落地分流（T1 直辖严控 6~10、T2 原料库+配给连线、T3 放养）→ ④ 主力公国伯爵领明细与资源分配表（标出前期空地现状 vs 后期村庄白嫖、互卡与邻补）→ ⑤ 流派适配与避坑速查。

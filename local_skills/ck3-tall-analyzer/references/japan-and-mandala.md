# 低直辖硬顶政体（日本律令/总领制 & 曼荼罗制）选址参考

> 适用政体：`japan_administrative_government`（律令制）、`japan_feudal_government`（总领制）、`mandala_government`（曼荼罗制）。
> **核心选址范式切换**：这三类政体开局均受 **`domain_limit_max` 硬上限** 强约束（前期仅 1~3 块直辖），**严禁套用常规封建“6~10 块直辖吃整公国拼图”的思路**；选址应优先使用脚本 `--sort tall-county` 筛出**单县质量极品（多男爵槽 + 港口 + 特殊矿/奇观 + 本地高价货）**的 1~3 个伯爵领精耕，再借宅邸/市场补足生态。

---

## 一、日本双政体（律令制 & 总领制）

### 1. 硬机制差异（源码核实）
- **极低直辖硬顶（`01_japan_government_types.txt`）**：
  - **律令制**：开局 `domain_limit_max = 1`，以**伯爵领**为行政层级（`main_administrative_tier = county`），自带 **`civic_tax_mult = +30%`**，且 `valid_holdings` 含 `city_holding`（可直辖城市）。
  - **总领制**：开局 `domain_limit_max = 2`，偏军事（骑士效能 `+10%`、骑士上限 `+2`、骑射/重步招募 `-25%`），不可无惩罚直辖城市。
  - **解封途径**：通过 `japanese_manor` 宅邸内 **3 档 `domain_limit_max +1`** 建筑、宗族同盟（`house_bloc` `+1`）与管理/巡游技能逐步抬高；前中期直辖体量仍远小于常规封建。
- **日本庄园（`japanese_manor`）的超高产能与“首都扎堆虚空产货”效应**：
  - `10_japanese_manor_buildings.txt` 共有 **10 条全 6 级主产链**（每条满级 **`+55` 固定产量 & `+24%` 省产出倍率**）+ **5 条 2 级副链**（每条满级 **`+20` & `+10%`**），覆盖 **10 种商品**：
    - **可双链/三链叠爆**：茶叶（主 55 + 抹茶 20 + 烘焙 20 = **`+95` / `+44%`**）、稻米（主 55 + 佃农 20 = **`+75` / `+34%`**）、葡萄酒/清酒（主 55 + 古酒窖 20 = **`+75` / `+34%`**）、马匹（主 55 + 种马场 20 = **`+75` / `+34%`**）。
    - **其余 6 条全 6 级主链（各 `+55` / `+24%`）**：牛、水果、木料、毛皮、漆器、药物；并附带 `agricultural_tax_mult` 与 `civic_tax_mult`。
  - **首都庄园集群效应**：律令日本大量公卿/豪族的 `japanese_manor` 扎堆在首都圈（如京都/畿内），每座宅邸的 `province_modifier` 都会直接向所在伯爵领市场倾倒商品并叠加增产倍率——即使本地没开对应资源主区，首都圈也能凭空形成极其夸张的米、酒、茶、木、果、牛、漆器、药物洪流，极大降低直辖伯爵领的食物与舒适品自给压力。
  - **选址结论**：在日本玩律令/总领时，**与其盯着缺不缺稻米/茶/木/果，不如死盯单县男爵槽数量、海港、特殊矿山（如北陆道佐渡金山/丝鱼川玉矿、但马/石见系矿区等）与首都圈高繁荣市场辐射**。

### 2. 进阶偏门思路：幕府 / 日本转共和套利（仅作机制说明）
- 正常 `gdp_adopt_republic_government_decision` 会屏蔽日本政体（`government_is_japanese_trigger = yes`），但通过建立幕府/政体流转或商共跨海在京都圈建立贸易站时，**京都十数家日本庄园持续虚空倾倒的低价大宗高价货（漆器、茶叶、药物、清酒、丝/木等）**会成为商共利润路线近乎无限的极低价进货源，跨东亚倒卖利润极其暴力（玩家若不走该邪道玩法，常规按律令/总领单县+庄园精耕即可）。

---

## 二、曼荼罗制（`mandala_government`）

### 1. 硬机制差异（源码核实）
- **开局直辖硬顶**：`domain_limit_max = 2`、`vassal_limit_max = 2`；通过建造/升级**首都神庙奇观大工程（`tgp_great_project_buildings.txt`）**逐级解锁 `domain_limit_max +1 / +2 / +3 / +5 / +7` 并叠加宗教税倍率 **`+10% → +35%`**。
- **主地产与专属区划**：
  - `primary_holding = temple_citadel_holding`（寺庙城堡），`required_county_holdings = { temple_citadel_holding city_holding }`——**建满副城无需额外强占神殿槽！**
  - 拥有专属首府区划 **`mandala_district`**（9 条宗教/朝贡/威望/税收子建筑），且自带 **`government_extra_temple_district_building_slot`** 与 **`government_gets_theocratic_building_modifiers`**（同时吃满神殿区额外建筑槽与神权修正）。
  - 1.21.2 的 `pb_mandala_04` 白板宗教月税 0.4，另需 20 铜才能补到 0.8。`devaraja_image_5` 的 0.5 宗教月税也依赖 25 铜。两者合计先预留 45 铜。

### 2. 选址铁律
- **前期（直辖 2~4）**：只看 **1~2 块终极单县**（优先 5~6 男爵槽巨县 + 本地高价值/香料/糖/矿 + 宗教税基础）；用 `--sort tall-county` 一眼挑出区域最强首府县。
- **中后期备选方案**
  1. **宗教税巅峰流**：首都神庙奇观（`+35%` 宗教税）+ 寺庙城堡自带 `mandala_district` + `temple_district` 额外槽位，叠加参考 `references/religious-and-theocracy.md`。
  2. **副城方案**可在六男爵县预留最多五座副城。家主厅 V 需 25 奢侈消费品才有 +10% 男爵税贡献倍率，先比较粮食与控制力成本，详见 `references/baron-siphon.md`。

---
name: ck3-tall-analyzer
description: 用本地 CK3 游戏数据回答选址、开局建设、种田、市场供需和政体玩法问题。支持给现有存档出主意、核验攻略和按需维护本地 Wiki。
---

# 从这局出发

按玩家本局目标取舍。已指定流派时，从[玩法与机制索引](references/README.md)选相关构筑，结合当地条件检查关键传统、建筑和替代路线。未指定时，从现有资产判断哪些路线值得尝试。

先看问题里哪项事实会改变选择。已有存档以玩家面板为准，剧本数据只能补背景。查机制可直接定位游戏文件，查地点再跑分析器。用查到的事实比较可行选择，包括保留现状。排名、旧攻略和 `references/` 中的案例只提供线索。遇到例外或版本冲突，核对触发条件、作用范围和实际供货再下结论。

## 按需取数

在仓库根目录运行。脚本按游戏版本自动选缓存，Wiki 版本不符会提示。只读查询可加 `--read-only-cache`，未命中时只在内存计算。

```powershell
$tool = "local_skills/ck3-tall-analyzer/scripts/ck3_tall_analyzer.py"
python $tool d_sicily --date 1066 --start --details --read-only-cache
```

- 查存量用 `--start`，加 `--details` 看子建筑，指定 `c_*` 只看该县。地名有歧义用 `--search`。
- `python $tool --district 行会区划 --building 行会区划:2` 可查候选原价和区划条件。用 `--building` 传多个中文名、名称:等级或 ID 批量对照。升级看前后差值。
- 比较选址或模拟时去掉 `--start`。大范围用 `--sort` 配 `--top` 缩短输出。按需看 `--food-tier` 的主产缺口、`--control-target` 与 `--control-tier` 的假设成本。模拟值与存档实际收支分开。
- 其他参数看 `--help`。查证方法和报告格式见 [按需查证](references/lookup.md)，只取相关段落。

直接回答玩家现在怎么选、依据是什么、什么情况会改选。信息不足时说明关键假设。需要精算、完整报告或更新 Wiki 时再展开。

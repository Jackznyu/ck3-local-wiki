# 按问题查证

先用能定案的最小证据。以下路径相对仓库，游戏根目录取 `backend/config.json` 的 `ck3_game_dir`。在 PowerShell 合并相关的只读查询可以减少工具往返。

| 需要确认什么 | 可查的位置 |
| --- | --- |
| 剧本已有地产、建筑和文化 | `--date 1066 --start --details` 同时列县持有人 ID、该人持有的公国与王国、当地文化和礼仪。按 ID 找同一人的直辖县，法理归属另看。原始条目见 `history/titles/`、`history/provinces/` |
| 成本、前置、替换和互斥 | 用 `--district` 列候选、`--building` 批量查各等级。区划名也可查主楼，如 `--building 矿业区划:3 小麦种植区划:4`。`frontend/public/data/buildings.json` 是单行大文件，需自行查时先解析筛选，再按需查游戏 `common/districts/`、`common/buildings/` 和 `common/scripted_triggers/` |
| 供货、税种、控制和规模 | 游戏 `common/script_values/`、`common/modifiers/`、`common/defines/`、`common/trade/`。分清固定值与条件值、持有人与地产，互斥分支分开算 |
| 政体、宗教与持有资格 | 游戏 `common/governments/`、`common/holdings/`、`common/religion/`。自建角色的文化和信仰可能与县内不同 |
| 游戏刚更新 | 对照启动器 `rawVersion` 和 `frontend/public/data/meta.json` 的 `raw_version`。Wiki 落后时先用本地游戏数据，按需同步并查看 `logs/latest_update_report.md`。缓存按版本自动切换，同版手改脚本可用 `--no-cache` 复核 |

## 工具边界

- `--start` 跳过市场分配。剧本可能未记录某些子建筑，动态开局和存档以界面为准。 县持有人不能证明下属男爵领由谁亲持。特殊槽候选、实际已建、当前启用分开看。
- `--food-tier N` 在普通模式下按统一资源等级、剧本规模和普通饮食对比主产量。净缺口还受副产、消耗和贸易影响。帝国核心模式仍使用自己的经济权重。
- `--control-target N --control-tier T` 以目标县城规模比较从空区划开始的建设情景。已有建筑、拆迁、资格、人物、教义、民意等需按本局补算。不要把情景总价当成下一笔支出。
- `--top` 只截短输出。限定地区可以少算公国。`--json-out` 可读结构化数据，`search_truncated` 表示搜索达到上限。
- [玩法与机制索引](README.md) 按构筑、政体和机制定位已有资料。专题提供经验和核对线索，适用性以本局为准。

## 写入本地 Wiki 时

沿用 `docs/` 的数字前缀及 `NN-v<rawVersion>-<剧本年份>-<地区名>种田分析.md` 命名，同版修订原文，新版顺延。采用 GFM，不使用 Mermaid。正文按问题组织，注明剧本、假设与关键证据。地区文档保留以下前置字段。

```yaml
---
title: "[v<rawVersion>] <剧本年份> <地区名>种田与市场选址分析"
category: 地区种田分析
summary: <一句话建议与适用条件>
updated: YYYY-MM-DD
---
```

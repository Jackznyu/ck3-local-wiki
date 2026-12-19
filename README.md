# CK3 本地中文维基（Crusader Kings III Local Wiki）

直接解析本地正版《十字军之王 3》（CK3 `1.21+ Florin`）游戏文件与官方简体中文本地化，生成可离线检索、随游戏热修一键同步的本地 Wiki 与种田/构筑辅助工具。

## 核心功能
- **全量百科模块**：决议百科、关联事件链、全量事件库（按命名空间分片）、文化/传统/革新、宗教/教义/圣地、特质、兵种、建筑与奇观、宗族传承、修正库。
- **构筑叠加图鉴（`StackingView`）**：自动从游戏源码聚合「区划与主地产 / 全局经济乘数 / 11 大兵种军事叠加」，支持展开明细 / 紧凑胶囊切换、悬浮详情与一键跳转百科。
- **本地攻略文档库（`DocsView`）**：将任意 `.md` 笔记放入根目录 `docs/` 即可自动收录、分类渲染与热更新；仓库内置一份通用的 CK3 1.21 经济考据参考 [docs/03-ck3-121-贸易供需与经济机制源码考据.md](docs/03-ck3-121-贸易供需与经济机制源码考据.md)（其余放入 `docs/` 的个人战报与地区笔记默认被 `.gitignore` 忽略）。
- **版本更新自动检测 & 平衡性 Diff 日志**：启动 Wiki 时后台自动检测游戏版本变化；每次同步（`sync-data.bat` / 网页按钮 / 启动自动同步）均在 `logs/latest_update_report.md` 留存经济、贸易、食物、地形与构筑图鉴的精确 `旧值 → 新值` Diff。
- **[种田选址与公国市场分析 Skill](local_skills/ck3-tall-analyzer/SKILL.md)** 支持查剧本已有地产和区划（`--start`）、批量核对建筑造价与条件（`--building`），也能对照地形、港口、资源分配、主产缺口和控制力情景。可按[玩法与机制索引](local_skills/ck3-tall-analyzer/references/README.md)查找构筑与政体专题。
- **MOD 叠加支持**：在 `backend/config.json` 的 `mods` 数组中填入本地 MOD 目录路径即可叠加解析。

## 快速使用（Windows）

### 1. 安装依赖
- 需要 **Python 3.10+** 与 **Node.js 18+**。
```powershell
pip install -r backend/requirements.txt
cd frontend
npm install
```

### 2. 配置游戏路径
检查 [backend/config.json](backend/config.json) 中的 `ck3_game_dir` 与 `ck3_launcher_settings` 是否指向你的 CK3 安装目录（默认指向 Steam 默认路径）。

### 3. 首次同步本地游戏数据（约 20~40 秒）
双击根目录 **`sync-data.bat`**，或运行：
```powershell
python backend/build_wiki.py
```

### 4. 启动本地 Wiki
双击根目录 **`start-wiki.bat`**（或运行 `.\start-wiki.ps1`），浏览器打开 `http://localhost:5173`。
以后游戏更新后，直接启动 Wiki 即可后台自动检测更新并同步数据与 Diff 日志。

---

## 免责声明
本项目仅包含解析器脚本、前端界面与分析工具代码，**不包含任何 Paradox Interactive / Crusader Kings III 的游戏原文件、美术图标或本地化文本**。使用者需自行拥有正版游戏，并在本地运行同步脚本生成离线数据。

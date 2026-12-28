# 弈策助手

面向《金铲铲之战》**Windows 官方电脑版**的本地视觉识别、策略推演与 AI 伴随决策助手。

> 本项目只做本地只读分析与实时策略提示（不替玩家操作对局），画面仅在内存中处理；不开启大模型时，本地规则引擎也可离线运行。

## 功能概览

- **Windows 原生取帧与本地识别**：窗口捕获 + 区域差分 + RapidOCR + 棋子外观特征匹配，实时识别回合、倒计时、金币、等级、经验、商店、羁绊、强化选项、散件/成装及场上/备战席单位。
- **透明穿透 HUD**：在游戏内显示顶部行动指令与商店三色高亮框（金框必拿、蓝框平替、红框卡对手三星）。
- **右侧伴随面板**：可拖动调整位置，标题栏「复位」恢复自动贴在游戏窗口旁；`F8` 聚焦 AI 输入框、`F9` 显隐 HUD、`F10` 切换阵容锁定。
- **独立桌面宠物**：透明置顶小精灵气泡播报建议与 AI 回复，可拖动并记住位置，双击打开主面板，右键显隐。
- **策略推演引擎**：风险加权效用、连胜连败经济、4-1 抢牌与同装平替、8/9/10 级路线、追三拦截、海克斯评分与刷新顺序、镜像站位与选秀推荐。
- **装备推荐**：展示目标阵容主/副 C 推荐装备，并按当前装备栏与已识别棋子给出合成/佩戴/备料安排。
- **四态 HUD**：常规运营 / 大 D 极简 / 决赛对位 / 选秀；连续刷牌自动切入极简模式。
- **侦察与可选云端 AI**：手动切屏被动吸收对手棋盘、一键快速侦察、AI 提案需确认后生效、每日预算独立记账（`var/ai_usage.jsonl`），支持 OpenAI 兼容接口（接口地址 + API Key + 模型选择）。
- **赛季资料库与回放**：同步当前赛季弈子、羁绊、装备、强化与阵容数据，支持脱敏局势录制与离线回放。

## 快速上手

### 方式一：源码运行（开发版）

环境要求：Windows 10/11、Python ≥ 3.11（推荐 `uv`）、Node.js 20.19+ 或 22.12+（构建前端时）。

```powershell
# 1. 创建虚拟环境并安装依赖
uv sync

# 2. 构建 Vue 3 前端静态资源
Push-Location web
npm ci
npm run build
Pop-Location

# 3. 同步当前赛季数据
.\.venv\Scripts\python.exe -m jccassistant.cli db sync

# 4. 启动桌面界面（或直接双击根目录的「启动弈策助手.cmd」）
.\.venv\Scripts\python.exe -m jccassistant.cli
```

### 方式二：打包 Windows 免安装包

确保已通过 `scripts/prepare_pc_embedder.py` 生成 INT8 特征模型并完成本地数据同步，然后执行：

```powershell
.\scripts\build_windows.ps1
```

产物位于 `dist\yice-assistant\`，双击其中的 `yice-assistant.exe` 即可运行（依赖系统自带的 Edge WebView2）。

### 局内常用工具

- **工具 → 检查游戏取帧**：验证是否连接到《金铲铲之战》Windows 窗口（推荐 16:9 窗口模式）。
- **工具 → 检查识别区域**：预览各 OCR 识别框位置。
- **工具 → 启动并记录局势 / 打开局势回放**：录制脱敏对局状态或离线回放验证策略。
- **顶部 AI 菜单**：按需填写接口地址、API Key 并检测连接，检测成功后可挑选模型；自动侦察分析与海克斯仲裁需在设置中填写对应每日预算，预算为 0 时停用自动调用。

## 测试与文档

核心回归测试：

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_pc_strategy_v24.py tests\test_pc_assistant.py tests\test_pc_ai.py tests\test_pc_units.py tests\test_position_advice.py tests\test_rules_v2.py tests\test_rules_sources.py tests\test_probability_semantics.py tests\test_odds.py tests\test_econ_v2.py tests\test_engine.py -q
```

相关文档：

- 系统分层与模块架构：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- 策略推演设计：[docs/策略推演设计.md](docs/策略推演设计.md)
- 读取字段说明：[docs/字段清单.md](docs/字段清单.md)
- 开发与提交规范：[docs/CONTRIBUTING.md](docs/CONTRIBUTING.md)

`scripts/dev/` 收纳评估、基准、样本生成与排查脚本，说明见 [scripts/dev/README.md](scripts/dev/README.md)。

## 已知限制

- Windows 视觉区域按 **16:9 游戏窗口**校准，非标准比例可能导致部分区域偏移或无法使用快扫。
- 解锁制赛季中，解锁类弈子的动态卡池权重尚未核实，不输出精确单卡概率；常规非解锁四费的抢牌与追三判断基于参考卡池口径并显式标注。
- 右侧玩家栏“双剑候选对手图标”识别预留了接口，待实机样本校准后开启；当前 5 阶段起优先通过已记录的战斗交手历史辅助排序。
- 「一键快速侦察」使用窗口消息切换视角，若被部分客户端环境拦截，直接手动点击右侧对手头像同样会自动被动入库侦察数据。

## 许可证与免责声明

本项目采用 **[GPL-3.0](LICENSE)** 许可证，详见仓库根目录 `LICENSE` 文件。

本项目为个人开发的非官方开源学习工具，与腾讯、拳头游戏及《金铲铲之战》官方无关；游戏名称、图片及数据版权归各自所有者所有。请遵守游戏用户协议，任何使用风险由使用者自行承担。

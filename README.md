# WS Terminal Sim · Weiss Schwarz 卡组评价

一个 [DeepSeek Harness](https://github.com/deepseek-ai) 技能（Skill）：接收 U-CLIMAX 分享链接 / 分享码 / 已解码卡表，用本地模拟器核心估计 Weiss Schwarz（黑白双翼）卡组的 **终端伤害、费用与稳定性**，补充 **一联 / 二联组件到位率、前期过渡顺滑度和换卡参考**，并按用途给出赛事环境分档。可生成一份带实卡卡图、概率曲线与换卡对照的离线图鉴网页。

> 它回答的是“这套牌通常能打多少、卡在哪里、前中期是否容易卡手、哪些卡位值得试换”，**不是整局胜率预测器，也不是‘哪些卡绝对废’的权威结论**。

## 功能

| 模块 | 内容 |
|---|---|
| 卡组识别 | 读取 U-CLIMAX 分享链接或分享码，识别构筑与对应的模拟 profile |
| 终端伤害 | 按指定终场场景运行主模拟（默认 30,000 次），给出均伤、分位、受伤分布、3–7 点斩杀率与 Wilson 置信区间 |
| 费用与稳定性 | 库存 / 手牌 / 场上资源的费用曲线、事件能否成立，以及关键组件到位率 |
| 对手与环境敏感性 | 不同墙值、对手场面或伤害场景；用网格扫描和独立概率校验辅助解释，而不是只报一个最大值 |
| 用途分档 | 给出客观模拟数据，并分开陈述 CN / JP 的店赛、大型赛事、纯娱乐用途判断；主观环境看法会明确标注 |
| 一联 / 二联 | 对具体构筑识别 `CX 联动`，统计组件在累计看过 5 / 10 / 15 / 20 / 25 张时的到位上界、备件组合与起手密度；没有对应联动就明确写不适用 |
| 前期顺滑度 | L0 / L1 / L2 可展开角色的密度、起手有低费角色的概率、过渡层厚度；以暴露模型补充，不冒充完整前期对局 AI |
| 废件与换卡 | 按卡效和构筑配额提出“可试换 / 可减配额”的候选，并给出同系列或同环境可试的替换方向；说明收益与风险 |
| 离线图鉴 | 可选生成单文件 HTML：角色路线、概率曲线、一联 / 二联、换卡前后卡图与原因、口径说明；点击卡图可看卡名、编号、属性和效果 |

### 当前精确覆盖范围

精确卡效模拟是**逐构筑建立的 profile**，不是任意卡组输入都应有同等置信度：

| Profile | 对应的示例构筑 | 模拟重点 |
|---|---|---|
| A | OS14 四色こなみ「恋樱」 | こなみ联动烧血、费用、墙高/库存/对手场景 |
| B | OS14 桜乃门扉「门库纯白」 | 桜乃门扉联动、多打与站起、场面和库存变化 |
| C | OS13 August「皇姬」 | 朱璃终场、宗仁 encore、滝集中烧血与红 CX 换牌 |

其他卡组会走通用的印刷数值基线；那只能作为白值参考，**不能据此给出可靠的精确斩杀率或赛事档位**。遇到未覆盖的新构筑，需要先补 profile、验算卡效和回归，再输出精确结论。

## 安装

### 环境要求

- **Python 3.11+**（实测 3.12.3；脚本只用标准库，**无需 `pip install`**）。
- **Node.js**（解码 U-CLIMAX 卡组时需要；实测 v24，仓库带内置解码脚本，无需安装 npm 依赖）。本机若 `node.exe` 不在 PATH，可用 `--node` 指定其完整路径。
- **Trial_WS_Simulator 的 Python 结算核心**：精确 profile 需要一个包含 `core/`、`simulator/` 的模拟器核心目录（本机部署为 `Trial_WS_Simulator_Re_0.1`）。请先访问作者 [Sillyslark/Trial_WS_Simulator](https://github.com/Sillyslark/Trial_WS_Simulator?tab=readme-ov-file) 的仓库，在该页面选择 **Code → Download ZIP** 并解压，或执行 `git clone https://github.com/Sillyslark/Trial_WS_Simulator.git`；上游 README 标注的 Python 版本为 3.11.4、项目采用 MIT 许可。这个目录**不在本仓库中，也不能由 `pip` 安装**；命令中用 `--sim-root` 指向解压后的核心目录（即其中直接有 `core/`、`simulator/` 的那层）。其脚本内的默认路径只是作者机器上的位置，换机器时不要依赖默认值。
- 只运行早期抽牌补充或已有 JSON 重新渲染图鉴时不需要启动模拟器，只需要 Python 和已有报告 JSON。

### 安装为 DSH 技能

技能仓库的根目录就是技能目录。Windows PowerShell：

```powershell
New-Item -ItemType Directory -Force "$HOME\.dsh\skills" | Out-Null
git clone https://github.com/iroerin/ws-terminal-sim.git "$HOME\.dsh\skills\ws-terminal-sim"
```

macOS / Linux：

```bash
mkdir -p ~/.dsh/skills
git clone https://github.com/iroerin/ws-terminal-sim.git ~/.dsh/skills/ws-terminal-sim
```

确认路径形如 `~/.dsh/skills/ws-terminal-sim/SKILL.md`，然后**重新打开 DSH 会话**。若你的 DSH 使用自定义技能目录，请改放对应位置。更新已有安装：

```powershell
git -C "$HOME\.dsh\skills\ws-terminal-sim" pull --ff-only
```

也可以下载仓库 ZIP 解压，把文件夹命名为 `ws-terminal-sim` 放进技能目录即可。

### 检查安装

```powershell
D:\path\to\python.exe -X utf8 "$HOME\.dsh\skills\ws-terminal-sim\scripts\evaluate.py" --help
```

看到 `deck` 位置参数及 `--html`、`--sim-root`、`--workers` 等选项即为脚本就绪。真机精确模拟前请确认 `--sim-root` 指向的目录下有 `core/engine.py`、`simulator/` 等文件。

## 使用方法

### 在 DSH 对话中调用

发送 U-CLIMAX 卡组分享链接、分享码，或已整理的 `summary.json`，用自己的话提问即可：

- “用 ws-terminal-sim 评价一下这套卡组，顺便看一联 / 二联复现率和前期顺不顺。”
- “这套终端通常多少伤？几成能打 5 点？库存够吗？适合国内店赛还是娱乐？”
- “把前期过渡和换卡对照做成带卡图的网页。”
- “哪些卡可能是废件？可以换什么？给出原因。”

DSH 会按 [SKILL.md](SKILL.md) 读取报告中的客观数字，再结合卡效、构筑逻辑与明确标注的赛事环境判断给出解释。**主观环境会根据时间变化，与一次模拟得到的客观概率不是一回事。**

### 命令行一键评估

以下是 Windows PowerShell 示例。把模拟器路径与你的分享码替换成自己的值：

```powershell
$skill = "$HOME\.dsh\skills\ws-terminal-sim"
$sim = "D:\tools\Trial_WS_Simulator-1.0.0\Trial_WS_Simulator_Re_0.1"
New-Item -ItemType Directory -Force ".\reports" | Out-Null

& python -X utf8 "$skill\scripts\evaluate.py" `
  "https://www.uclimax.top/share-decks/<分享码>" `
  --sim-root "$sim" `
  --out ".\reports\my-deck-terminal.md" `
  --json ".\reports\my-deck-terminal.json" `
  --html ".\reports\my-deck-early.html"
```

也可以把链接换成 6 位分享码，或在已经解码过一次后对本地 `summary.json` 加 `--offline`：

```powershell
& python -X utf8 "$skill\scripts\evaluate.py" `
  ".\analysis\ws-eval\<分享码>\summary.json" `
  --offline `
  --sim-root "$sim" `
  --out ".\reports\my-deck-terminal.md" `
  --json ".\reports\my-deck-terminal.json" `
  --html ".\reports\my-deck-early.html"
```

第一次联网解码会保存 `summary.json`；离线重跑不再访问 U-CLIMAX。若只要快速看终端、不想多输出早期补充，可加 `--no-early`；此时不能同时请求 `--html`。若要把之前已经生成的 JSON 重新渲染为更新后的卡图网页：

```powershell
& python -X utf8 "$skill\scripts\early_web.py" `
  ".\reports\my-deck-terminal.json" `
  ".\reports\my-deck-early.html"
```

重新渲染只读已有报告和缓存，不会重跑模拟。

### 常用参数

| 参数 | 默认 / 说明 |
|---|---|
| `deck` | U-CLIMAX 分享链接、分享码，或本地 `summary.json`（配合 `--offline`） |
| `--sim-root <目录>` | 指向 `Trial_WS_Simulator_Re_0.1`；换机器时务必显式传入 |
| `--node <node.exe>` | Node 不在 PATH 时传入，或设置环境变量 `WS_NODE` |
| `--trials <次数>` | 每个主场景的模拟次数，默认 **30000**；资源紧张或初期排查可减小，但报告精度会下降 |
| `--grid-trials <次数>` | 环境网格每个格子的次数，默认 **10000**；`--no-grid` 可跳过网格 |
| `--workers <数量>` | 独立场景并行进程数，默认 `0` 自动（最多 12）；`1` 强制单进程串行。也可用环境变量 `WS_SIM_WORKERS` |
| `--seed <整数>` | 随机种子，默认 20261223；同版本、参数一致时可复现实验 |
| `--out <文件>` | Markdown 报告路径；`--json` 另存完整结构化结果 |
| `--html <文件>` | 另存卡图版前期图鉴，必须保留 `early_game` 数据 |
| `--no-early` | 只运行终端模拟，不输出前期抽牌补充及换卡审计 |
| `--no-grid` | 跳过网格敏感性分析，降低耗时，但报告的结论覆盖面也会变窄 |
| `--offline` | 不调用 U-CLIMAX 解码器，把 `deck` 当作本地 `summary.json` |

默认 30k 主模拟 + 10k 网格在作者机器上三套 profile 的一次实测约 **2.9 / 6.8 / 2.3 秒**（A / B / C，含早期补充，Windows Python 3.12）。实际时间取决于 CPU、可用并行度和首次缓存，不应把该数字当成所有电脑的保证。

## 示例结果

下面数字来自 2026-12 的公开构筑快照，默认 `--trials 30000`、`--grid-trials 10000`。它们用于展示报告应如何阅读，不代表卡组在今天环境里的固定结论，也不能直接和别的时间/构筑混比。

### 1. 终端伤害：恋樱 `ieBpEJ`（profile A）

场景 `A_nowall` 的设定是「こなみ已经站场、场上无墙、2 库存、3 手牌」，只模拟终端回合，不是从开局打一整局：

| 指标 | 实测值 |
|---|---:|
| 平均伤害 | **7.042** |
| 伤害中位数 / P90 | 7 / 10 |
| 平均烧血伤害 / 平均攻击伤害 | 1.266 / 5.776 |
| 至少 1 点伤害 | 99.583% |
| 至少 5 点伤害 | **87.013%** |
| 至少 7 点伤害 | 57.897% |
| 0 伤概率 | 0.417% |

把墙改为 14000 时，同一个 profile 的均伤为 7.021、至少 5 点伤害为 86.973%：墙对这个终场的主要伤害路径影响有限，但仍应根据实际对手场面分场景看，不应只读无墙一行。

### 2. 一联 / 二联与前期开局：三套一起看

「见过 5 / 10 / 15 / 20 / 25 张」是累计看到的牌数，**不是第几回合**；一联 / 二联的“核心齐”统计的是关键组件至少各有 1 张在已见牌中，是**上限代理**，不等于当回合费用够、战斗打得过或效果一定结算。

| 构筑 | 一联 / 二联的核心到位（累计看过 5 → 25 张） | 起手 ≥1 张 L0 | 起手没有任何 L0 |
|---|---|---:|---:|
| A 恋樱 | 一联 `R14-031×4 + R14-041×4`：10.757% → **89.216%**；无二联 | 84.678% | 15.322% |
| B 门库纯白 | 一联 `R14-043×4 + R14-070×4`：10.757% → **89.216%**；无二联 | 93.274% | 6.726% |
| C 皇姬 | 一联是三张换装起手 `R13-038 + R13-046 + R13-050`：2.669% → 84.122%；二联 `R13-046×4 + R13-050×4`：10.757% → **89.216%** | 91.981% | 8.019% |

读法示例：A 一联在看过 10 张时核心到手概率为 34.958%；如果还要求 `031≥2 且 041≥1` 这种更厚的备件结构，则只有 9.421%。C 的一联三件套起手难度明显更高，不能把二联的单件概率当作“三件换装起手”的概率。报告还会给出 L0 / L1 / L2 数量与分阶段密度，用来看前期过渡和到 L2 的衔接，而不是只给一个“顺不顺”的主观词。

### 3. 可试换件示例

以 A 为例，报告可能给出：

- `R14-012 花壇の手入れ 美桜 ×1` → 可试换为 `R14-093 揺れる心 エレオノーラ` 的第 4 张。前者更像低费防守辅助；后者补高一层角色密度，并保有可回收角色 / 加攻的功能。**换入会减少一张防守选择，不是免费升级。**
- `R14-033 神出鬼没 アンジェ ×1` → 可试换 `R14-079 学食のウェイトレスバイト 夕莉`，用更稳定的 L1 身材与登场筛选补过渡。

这里的“疑似低效件”是**按卡效与单张配额给出的可实验假设**：用少一张针对卡 / 防守牌换密度或稳定性，是否值得取决于你店里实际对手与打法。没有充分候选池、没有经过对局验证时，不能把候选说成必删废件；报告会保留这个限制。

### 4. 图鉴网页

上面的恋樱 / 门库纯白 / 皇姬快照均已有生成图鉴。网页在一页内呈现：

- 构筑主题头图与起手密度；
- L0 / L1 / L2 角色分层卡图网格与累计到位概率；
- L3、CX、事件的折叠详情；
- 一联 / 二联组合卡图与概率曲线；
- 左侧候选、右侧替换卡的逐项对照和原因；
- 点击任意卡图打开大弹窗，查看卡名、编号、费用、力量、灵魂、颜色、触发与效果文本。

运行上面的 `--html` 命令即可在本机生成同版页面，无需联网。

## 口径与边界

- **终端模拟不是整局胜率**：它从指定场景开始，按已建模的卡效与结算核心估算伤害与费用；对手主动去除、手牌干扰、复杂攻防、错误选择和牌序运气等完整对局因素并未全部纳入。
- **抽牌暴露不是实际成功率**：累计见牌按均匀无放回超几何算组件是否“出现过”，不包含 mulligan、调度策略、费用或战斗成败、触发成功率和操作门槛。概率数字适合用来找瓶颈和比较卡位密度。
- **统计误差**：30,000 次模拟仍会存在蒙特卡洛误差与场景设定误差；报告给出置信区间与网格，目的正是避免把小数点后每个位都当成确定事实。
- **环境随时会变**：构筑热度、克制和环境共识有日期与地域差异；卡表/卡效缓存也可能滞后于发行。精确结论只对应给定的卡表、规则版本和场景。
- **换卡候选不是实测结论**：推理来自卡效、费用、角色等级衔接与牌组配额；实际替换应先在练习或有记录的店赛中验证。
- 卡图与卡效文本来自公开卡片资料，版权归原权利方；本仓库只做离线展示与分析缓存，不主张对第三方卡图享有机权。

更详细的模拟方法、一联 / 二联映射、候选审计与性能说明见 [SKILL.md](SKILL.md) 与 [references/early-game-and-audit.md](references/early-game-and-audit.md)。

## 数据与仓库结构

```text
ws-terminal-sim/
├── SKILL.md                         # DSH 技能说明：工作流、结论口径与维护规则
├── README.md
├── scripts/
│   ├── evaluate.py                  # 入口：解码 → 终端模拟 → 早期补充 → Markdown/JSON/HTML
│   ├── terminal_core.py             # OS14 四色こなみ profile A 与并行/公共统计
│   ├── os14_sakura_gate_profile.py  # profile B：桜乃门扉
│   ├── os13_august_profile.py       # profile C：皇姬
│   ├── early_game.py                # 超几何抽牌暴露、一联/二联、开局密度、换卡候选
│   ├── early_web.py                 # 自包含卡图图鉴渲染器（可单独运行）
│   ├── uclimax-deck.mjs             # U-CLIMAX 卡组解码（Node）
│   └── uclimax-crush.cjs            # 附带解码辅助
├── cache/                           # 卡表文本、效果与卡图离线缓存
│   ├── card_art.json
│   ├── card-images/                 # WebP 卡图，生成 HTML 时内嵌
│   └── os14-r14.json / os13-r13.json
└── references/                      # 方法口径、各 profile 卡效核验与环境参考资料
```

仓库不包含私有对局记录、浏览器配置、个人报告缓存或模拟器可执行文件。卡图已随仓库缓存，生成一次约 3–4 MB 的独立 HTML；图片和脚本全部内嵌，断网也能打开、点开卡图查看效果。

> **关于 Trial_WS_Simulator**：模拟器核心的作者是 [Sillyslark](https://github.com/Sillyslark)，源码、说明与下载入口请到 [Trial_WS_Simulator 官方仓库](https://github.com/Sillyslark/Trial_WS_Simulator?tab=readme-ov-file) 查看（作者说明其使用 Python 3.11.4，采用 MIT 许可）。本仓库只是调用它计算卡效与伤害，**不冒称作者，也不附带重新分发其可执行文件或完整源码**。若你需要从头安装，请从作者仓库取得对应版本并遵守许可；缺少该目录时，解码与通用印刷数值参考仍可运行，但三套精确 profile 的终端伤害不能计算。

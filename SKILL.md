---
name: ws-terminal-sim
description: >-
  用 Trial_WS_Simulator 的伤害结算核心，模拟 Weiss Schwarz / 黑白双翼卡组的终端回合：终场站位、理论伤害上限、实际伤害分布、每回合费用/库存与关键组件到位率，并补充一联/二联组件上手率、前期角色密度与可试换的低效件，可另存带实卡卡图与卡效的前期节奏图鉴网页；再按国内（CN）与日本（JP）的店赛、大型赛事（国家冠军赛/WGP/CS）和纯娱乐三种用途，给出客观模拟数据 + 主观环境判断的分档评价。用户发来 U-CLIMAX 分享链接（如 https://www.uclimax.top/share-decks/xxxx）、分享码，或说“帮我评价下这套卡组”“这套终端伤害多少 / 怎么终场 / 要多少费 / 能不能上饼图 / 适合店赛还是娱乐”“用模拟器跑一下这套 WS 卡组”“这套一联/二联复现率多少、前期顺不顺、哪些是废件、换什么卡”“做成带卡图的网页/图鉴看前期过渡和换卡对照”时使用。仅查看卡组、或只想把卡组上传到 ws-sim.dev 时不要用本 skill（那用 uclimax-to-ws-sim）。
---

# WS 终端伤害模拟与赛事评价

本 skill 把「U-CLIMAX 分享链接 → 终端回合模拟 → 中文评价报告」串成一条可复现流水线。默认按 **Weiss Schwarz（日文 WSR / 黑白双翼）** 规则建模，不适用于其他 TCG。

## 何时使用

满足任一条件即触发：

- 用户给出 U-CLIMAX 卡组链接/分享码，并要求评价、模拟、看终端、算伤害、算费用、判断赛事档位。
- 用户说“（链接）帮我评价下这套卡组”“这套能上饼图吗”“店赛能打吗”“终端怎么站”“要多少库存”“理论伤害/实际伤害是多少”。
- 用户要求把某套 WS 卡组接入模拟器做终端测试。

不要用于：

- 只解码/查看卡组，不做评价（可直接用 `scripts/uclimax-deck.mjs`）。
- 把卡组上传到 ws-sim.dev（用 `uclimax-to-ws-sim` skill）。
- 其他 TCG。

## 一键运行

在任意工作目录：

```powershell
$env:PYTHONIOENCODING='utf-8'
D:\python\python.exe -X utf8 C:\Users\Administrator\.dsh\skills\ws-terminal-sim\scripts\evaluate.py `
  "https://www.uclimax.top/share-decks/ieBpEJ" `
  --out .\reports\ieBpEJ-terminal.md `
  --json .\reports\ieBpEJ-terminal.json `
  --html .\reports\ieBpEJ-early.html `
  --trials 20000 --grid-trials 6000
```

默认输出两个文件：Markdown 报告 + 同结构 JSON。命令会打印绝对路径。只有显式传 `--html` 才额外输出一份自包含的前期节奏图鉴 HTML（不重跑模拟，只读已生成的报告/卡表/卡图缓存，约几十毫秒）；不需要网页时不要传。

**省时提示**：默认就会把独立场景分给多个进程并行跑，正常使用只运行一次，不要为了“快一点”擅自减少 `--trials` / `--grid-trials`。结果已经在 Markdown 里渲染好；回答时优先读 JSON 的关键字段，不必反复跑模拟或整篇重读报告。

已知三套 profile 还会自动追加一节**前期节奏补充**（纯标准库精确超几何，约毫秒级，不增加一次模拟，也不改写终场字段）：读取 `early_game` 的 `combos[].curve / deep_curve`、`opening`、`role_curve`、`transition_notes` 与 `card_audit`；Markdown 已排好表，给用户结论时只摘关键数字，不必重复推演。`--no-early` 可关闭补充，仅保留旧版终端报告。

可用参数：

| 参数 | 说明 |
|---|---|
| `deck` | U-CLIMAX 链接、分享码，或本地 `summary.json` 路径 |
| `--out` / `--json` | 输出路径；默认当前目录 `report-<code>.md/.json` |
| `--html` | 另存自包含的前期节奏图鉴 HTML（显式启用；需保留 `early_game`，不能与 `--no-early` 同用） |
| `--workdir` | 解码临时目录；默认 `./ws-terminal-sim-out` |
| `--node` | 指定 `node.exe`；默认自动找 DSH runtime 或 PATH |
| `--sim-root` | 指定 `Trial_WS_Simulator_Re_0.1` 目录 |
| `--trials` | 每个主场景模拟次数，默认 30000 |
| `--grid-trials` | N/c 网格每格次数，默认 10000 |
| `--workers` | 并行进程数；默认 `0` = 自动（最多 12，且不超过场景数），`1` = 单进程。也可用环境变量 `WS_SIM_WORKERS` 指定 |
| `--seed` | 随机种子，默认 20261223 |
| `--no-grid` | 跳过牌库厚度/高潮密度网格 |
| `--no-early` | 不追加一联/二联、前期抽牌暴露与可试换件补充；不改变终端模拟 |
| `--offline` | `deck` 视为本地 `summary.json`，不调用解码器 |
| `--collab-note` | 如实记录外部模型协作/失败；不传则报告声明本地独立完成 |

依赖路径（本机已验证）：

- Python：`D:\python\python.exe`（3.12.3；代码避免 3.11 不兼容语法）
- Node：`E:\tool\deepseek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe`
- 模拟器核心（本机副本）：`E:\tool\Trial_WS_Simulator-1.0.0\Trial_WS_Simulator_Re_0.1`。上游作者为 **[Sillyslark](https://github.com/Sillyslark)**，说明、源码与下载请引导用户访问 [Trial_WS_Simulator 作者仓库](https://github.com/Sillyslark/Trial_WS_Simulator?tab=readme-ov-file)；请勿把本 skill 的作者或本机路径当作模拟器的发布源。用户询问模拟器从哪下载时，先给作者仓库，引导其在页面选择 **Code → Download ZIP** 解压或 `git clone https://github.com/Sillyslark/Trial_WS_Simulator.git`（作者标注 Python 3.11.4、MIT）。
- 卡表缓存：`cache\os14-r14.json`（OS14/R14 全卡）、`cache\os13-r13.json`（OS13/R13 全卡）；两者都含名称、等级、战力、魂、费用、颜色、效果文本

如果路径变了：用 `--node`、`--sim-root` 覆盖；Node 也可用环境变量 `WS_NODE`。

并行只改变独立场景的执行方式，不改变场景定义、次数、随机种子和评价口径；相同 Python/模拟器环境下结果应与串行一致（仅报告生成时间不同）。每个子进程独立加载模拟器，首次启动有少量进程开销。若运行环境限制多进程（`BrokenProcessPool`、`PermissionError` 等），脚本会提示并自动串行回退；也可显式 `--workers 1` 排查问题。

## 工作流（必须按顺序）

1. **先解码，别猜卡**：脚本会自动调用 `scripts/uclimax-deck.mjs`。若解码失败，先检查链接/分享码和 Node 路径，不要手写卡表。
2. **判断 profile**（脚本自动按顺序匹配，不要手工跳过）：
   - 同时含 `OS14/R14-020`（こなみ L3）、`OS14/R14-039`（桜舞う通学路）、`OS14/R14-044`（みう L3）、`OS14/R14-093`（エレオノーラ L2），且四色齐 → **profile A：四色こなみ**（`terminal_core.py` + `evaluate.py`）。
   - 否则，若含 `R14-075`（桜乃 L3）≥2、`R14-098`（蓝门扉 CX）≥2、`R14-076`（新吾 L0）≥1 → **profile B：桜乃/门扉**（`os14_sakura_gate_profile.py`）。当前「门库纯白」NA9MTK 走此支路。
    - 否则，若含 `R13-053OFR/SSP`（朱璃 L3）≥3、`R13-070S`（宗仁）≥1、`R13-032S`（滸 L3）≥2、红 CX『歴史の果てまで、貫く忠義。』≥3 → **profile C：OS13 皇姬（朱璃/宗仁/滸）**（`os13_august_profile.py`）。当前 O1LPZK 走此支路。
    - 三者都不匹配 → **通用白板下限**。前提是卡表缓存里有该系列的 TS/CX 统计；若缓存缺失，脚本会报“无法运行通用白板下限”并退出，不得把缺卡表的通用结果当评价。回答里必须明确说“只算了印刷数值，未建模卡效，不能据此给可靠赛事档位”，并建议扩展 profile。
3. **读 JSON 关键字段**：
   - profile A：`simulation.by_key` 各场景的 `mean/median/p0/combo_rate/mean_burn/mean_attack/kill`；`simulation.validation` 方法校验；`ratings` 客观/主观档位；`limits` 局限。
    - profile B：`result.results`（每场景 `mean/median/p90/max/mean_burn/mean_attack/avg_attack_count/avg_stands/kill`）、`result.sensitivity`、`result.odds`（含 `at_least_one_each/core3/core2/core1`）、`result.assumptions`。报告由 `sg.render_report` 直接按数据渲染。
    - profile C：`result.scenarios`（每场景 `mean/sd/median/p90/max/p0/kill`）、`result.reorder_sensitivity`（`T3K_r0`..`T3K_r3`）、`result.odds`（`three_sakura/core3/core2/core2_tsuwu`）。报告由 `ap.render_report` 直接按数据渲染。
    - 三套 profile 的补充在 `early_game`：`combos[]` 的 `curve` 是核心组件齐的上手率、`deep_curve` 是更严格的备件门槛，`opening` 是起手 5 张结构，`role_curve` 看 L0→L1→L2 的密度过渡，`card_audit` 是带依据与替换的候选。没匹配 profile 时没有该字段。
4. **回答用户，不只给文件路径**：在最终回复中直接给出：
   - 终场前排/后场、战力与魂、颜色/门扉来源；
   - 理论最大伤害与“不是期望”的提醒；
    - 无墙/对应墙线的实际伤害与 5 点斩杀率（profile A 看 14000/17000/20000；profile B 看 12000/13000/14000；profile C 看标准终场、从零、2 朱璃+宗仁下限）；
    - 从零 / 已在场 / 满场三种费用与手牌需求（profile C 还要给顶 3 处理与 encore 的额外库存/手牌）；
   - 客观 + 主观的 CN/JP「店赛 / 上饼图 / 纯娱乐」档位与“能打到什么程度”；
   - 若用户关心节奏/复现或废件：给一联/二联的「组件到位率」与限定条件；明确它是上界代理，不是实际触发率或胜率。从 `card_audit` 摘 1–3 个最值得试换的候选，写清为何疑似低效、换什么、牺牲了什么，并标明“候选不是实测证明必删”。
   - 证据边界、未建模项、报告日期。
5. **附报告**：把 Markdown 路径链接给用户；若用户需要展示，用 `present` 或直接把关键表贴进回答。用户要“带卡图 / 网页 / 图鉴”或需要查看换卡对照时，运行/补传 `--html`，交付生成的 HTML；不要重复跑模拟。网页的 L0/L1/L2 三阶段卡图与概率、一联/二联曲线、换卡前后卡面、点击查看完整卡效均已排好，回答只摘结论并链接 HTML，不必逐张转述。

## 评价口径（硬性）

- **客观** = 可复核的模拟分布 + 可复核的公开赛事/规则资料。没有实赛成绩就写“截至 YYYY-MM-DD 未检索到”，**绝不虚构饼图、上位、胜率**。
- **主观** = 明确标注“主观预测”，给区间（如店赛 2-2~3-1）并写成立条件（墙高、库存、对手高潮密度）。
- **三种用途分开**：店赛 / 可上饼图（大型上位） / 纯娱乐；CN 与 JP 分栏。
- **区分“卡组介绍文章”和“赛事成绩”**：YuYu-Tei 新弹介绍、官方商品页不是成绩；别的构筑（如 8扉）不能算到本套上。
- **日期边界**：赛事/环境资料会过期。每次运行前若距 `references/tournament-evidence-2026-12-23.md` 的检索日超过约 2 周，先重新检索并在报告中更新日期与结论。
- **不泄露密钥**：不要在报告、日志、回答中复述 `.credentials.yaml`、API key、token。

### 前期抽牌暴露与“废件”口径（硬性）

- `early_game.MODEL_ID = early_draw_exposure_v1`：只计算在已见 n 张牌中，一联/二联所需组件（角色 + 指定 CX，按真实卡号/张数）是否都出现过。公式为无放回超几何精确枚举；`seen` 是累计看过的牌数，不是回合数。未模拟 mulligan、抽滤、检索、费用/颜色、位置、战斗倒置、高潮取消、CX 回手复用，所以只能叫**到位率/上手率上界**，不能叫实际成功触发率、场均回合数或整局胜率。
- 只把卡表里确实带 CX 联动且以该档级为条件的动作叫做「一联/二联」；“一联/二联”不是官方赛制档位。没有对应联动的构筑写 `not_applicable`，不拿白板 CX 或普通二费动作凑数；终场三件套/红 CX 联动不冒充二联。三套的映射：A 一联 R14-031×R14-041（无 L2 联动）；B 一联 R14-043×R14-070（无 L2 联动）；C 一联换装起手 R13-038+R13-046+R13-050，二联 R13-046+R13-050。
- L0/L1/L2「角色密度」只按等级做费用曲线代理，包含助太刀等非攻击件；事件与 CX 另列。密度高不等于展开一定顺，缺角色密度也不等于卡死，必须同时说检索/回收等未计入的缓冲与限制。
- 疑似废件只基于**可核对的卡效文本、实际投入张数、是否与主轴联动、资源成本与是否重复**；不确定只列为“可试换/可削配额候选”，绝不说成已被 30k 模拟证明弱。替换须优先同 OS/同构筑已有或缓存中真实存在的卡；缓存没有更多同系选项就直说没有可验证的外池，只给构筑内配额微调，不编造卡号。提醒替换是实验方向，不是上分保证。
- 图鉴网页只做可视化：不改动上述概率与终场数字，不把到位置信度画成“成功率”；替换卡可以是本构筑现有卡（标 `+1 张`）或同 OS 缓存里真实存在但尚未入构筑的参考卡（标 `未入构筑`）。卡面缓存来自 UCLIMAX 公开卡图（缺失的个别印刷使用已有 ws-rose 缓存回退），版权归原权利方；网页不依赖 CDN 或联网。

## 当前已建模的 profile

目前有三个精确模型，按上面的匹配顺序分流：

**profile A：OS14 ぱれっと「四色こなみ烧血」**

- 终端：こなみ L3（R14-020）磨 5 烧血 + みう L3（R14-044）+ 第三打手（花子 R14-057 / L1こなみ R14-031），后场 エレオノーラ L2（R14-093）+ 愛理 L0（R14-001）。
- 只有 CX 区是『桜舞う通学路』（R14-039）时才能发动こなみ联动；『溢れる想い』（R14-041）只是同面板白板高潮。
- 详细卡效、费用、阈值、场景定义见 `references/os14-palette-konami.md`。

**profile B：OS14 ぱれっと「桜乃/门扉」**

- 终端：3 面桜乃 L3（R14-075）+ 蓝门扉 CX『まだ色の決まってない二人』（R14-098）+ 后列 2 格放新吾 L0（R14-076）×1～2（若放愛理 R14-005，则只能新吾×1+愛理×1）；副打手みう L3（R14-044）。WS 只有 3 前+2 后=5 个角色位。
- 桜乃攻击时 CX 联动 1 烧，若当回合是第 4 次攻击则 2 烧；本回合从手牌登场的桜乃战倒对手时磨 1，磨到带魂图标则站起（每卡一回合 1 次）。
- **伤害在战斗力量比较前结算**：打不过高墙不等于 0 伤害；同战力双方同时倒置，且对手倒置仍触发桜乃的站起判定。13000/14000 墙下裸 3 桜乃平均仍约 7.9 点、5 点约 96%、7 点约 71%；有 1 新吾约 8.8/98.2%/78%。墙主要影响清场/站场与长线，不是吞基础伤害。
- 关键纠错：**门扉 CX 本身也有魂图标**（`trigger_soul_count=1`），所以站起/触发魂不是只按角色 TS1；终端牌库基准是 8/24（6 角色 + 2 门扉 CX）。红色 CX『愛することに臆病な君に』（R14-070）是 salvage 触发、不是门扉，也不触发桜乃烧血。
- 当前卡组是 **4 门扉 + 4 红色 1 连动 CX**，不是 8 门扉；不要混用 8 门构筑文章/成绩。
- 详细卡效、终场、费用、理论/实际伤害、组件率、未建模项见 `references/os14-palette-sakura-gate.md`。

**profile C：OS13 オーガスト「皇姬（朱璃/宗仁/滸）」**

- 终端：前 3 张朱璃 L3（R13-053OFR/SSP）+ 后场宗仁 L2（R13-070S）；朱璃 10000 + 宗仁 2000 + CX 1000 = 13000，红 CX 联动当次 +1000 = 14000。标准终场是 **4 名角色（3 前+1 后）**，不是 5 人场。
- 朱璃红 CX 联动：支付 1 库存+弃 1 手牌，看对手顶 3、选最多 3 张放回顶、**其余（含高潮）送休息室**；这是“滤掉高潮”而不是只能排序。命中后 3 魂攻击可正常结算，是终端伤害从 6.2 提到 9.0 的核心。
- **伤害在战斗判定前结算**：13000/14000 墙只影响战斗倒置/站场，不吞伤害；朱璃联动 14000 可过 13000 墙，14000 同归于尽。
- 费用：3 朱璃+宗仁从零 7 库存/5 手牌；已在场终端额外约 2–3 库存/3–4 手牌（2 次顶 3 + encore 预留）。2 朱璃+滸+宗仁从零 7/5，已在场额外 3 库存/4 手牌（2 次顶 3 + 滸集中 + encore）；2 朱璃+奏海+宗仁额外 2/4；2 朱璃+宗仁 5/4；1 朱璃+宗仁 3/3。
- 关键概率：3 朱璃+宗仁+红 CX 看 20 张约 5.2%，2 朱璃+宗仁+红 CX 17.3%，2 朱璃+滸+宗仁+红 CX 10.4%；30k 均伤：3 朱璃+宗仁 9.01（5 点 97.6%、7 点 94.8%），带滸的 2 朱璃+滸+宗仁+支援更高 9.54（98.8%/95.9%）；从零 6.15/72.0%。理论上限分别为 13 / 17（T2K1T 需 3 次 TS1 触发、滸翻 4 全 CX 且全不取消），不是期望值。
- 证据边界：WGP2026 的 August 系有 3 冠 4 个 2-4 位，但上位原型是 1 连动フィーナ+3 连动朱璃的門扉；本套是 4 绿宝蔵+4 红カムバック变体，无同表实绩。
- 详细卡效、费用、场景、评级与证据见 `references/os13-august-hime.md`。

## 扩展新 profile

当用户经常发同一系列/同一终端时，不要每次只给白板下限：

1. 新构筑优先独立成 `scripts/osXX_<theme>_profile.py`（参考 `os14_sakura_gate_profile.py` / `os13_august_profile.py`），在 `evaluate.py` 的 `is_profile/is_sakura/is_august` 链后加检测与渲染分支；不要改写已有 profile 的默认行为。若只是现有 profile 的小变体，再扩展对应文件的场景列表。写清：
   - 终场角色、基础战力、魂、颜色来源；
   - 联动费用、支付次数、磨牌/烧血/加战力规则；
   - CX 区是哪种高潮、trigger_soul 分布、对手牌库假设。
2. 在 `scripts/evaluate.py` 增加检测函数和渲染分支；保持 profile A、B、C、generic 四支路互不覆盖。
3. 用已知牌局手算 1–2 个边界值（如 X=0、X=max）对照模拟，再写进 `references/`。
4. 没有实赛数据时仍然只给“机制档位”，不要升格成“饼图认证”。

## 验证与维护

- 改代码后先：`python -m py_compile scripts\terminal_core.py scripts\evaluate.py scripts\os14_sakura_gate_profile.py scripts\os13_august_profile.py`，并用 `ast.parse(feature_version=(3,11))` 检查 3.11 兼容。
- 改前期模型后：编译 `scripts\early_game.py`，用少量 `math.comb` 穷举对照 `_prob_at_least`；用三套离线 summary 跑一次，去掉 `early_game`、生成时间与 `source` 后应与旧终端 JSON 完全相等，Markdown 只在原报告后追加。
- 跑一次 ieBpEJ（profile A）回归，确认 `A_nowall` 的 5 点斩杀仍在 86%–88%、14000～20000 墙也都约 86%–88%（墙不吞伤害）、`validation` 无大偏差。
- 跑一次 NA9MTK（profile B）回归，确认 `N3S0` w12 均值约 7.93、5 点约 95.8%、w13/w14 约 7.93/95.9%；`N3S1` w12 约 10.02/98.8%、w13/w14 约 8.8/98.2%；`N3S2` w12 约 11.14/99.2%；`N3S0_nogate`（红 CX）w12 约 6.19/71.2%。
- 跑一次 O1LPZK（profile C）回归，确认 `T3K_set` 均值约 9.0、5 点约 97.6%、7 点约 94.8%；`T2K1T_set` 约 9.54/98.8%/95.9%；`T2K1C_set` 约 9.01/97.7%；`T2K1T_green` 约 7.60/88.2%；`T2K_set` 约 6.07/86.3%；`T3K_zero` 约 6.15/72.0%。
- 若 Trial_WS_Simulator 升级导致 API 变化，只改 `terminal_core.load_simulator` 及调用处；不要复制整套 UI runner。
- 通用路径冒烟：删掉本地 summary 里的 R14-020 后用 `--offline` 跑，应输出“通用白板下限”而不是精确档位。

## 参考文件

- `references/rules-and-method.md`：WS 伤害/触发/刷新规则、模拟器 API、场景与公式、方法校验、未建模清单。
- `references/early-game-and-audit.md`：`early_draw_exposure_v1` 的精确公式、三套一联/二联映射、上手率口径、疑似低效件替换原则与卡图版图鉴的生成/缓存说明。
- `references/os14-palette-konami.md`：OS14 四色こなみ精确 profile（卡效、终场、费用、阈值、关键概率）。
- `references/os14-palette-sakura-gate.md`：OS14 桜乃/门扉精确 profile（卡效、站位、费用、上限、组件率/敏感度、未建模项）。
- `references/os13-august-hime.md`：OS13 皇姬（朱璃/宗仁/滸）精确 profile（卡效、终场、费用、伤害、评级、证据边界）。
- `references/tournament-rating-rubric.md`：CN/JP 赛事层级、客观/主观评分 rubric、档位定义与写作模板。
- `references/tournament-evidence-2026-12-23.md`：截至 2026-12-24 更新的公开证据与链接（含 OS14 无实赛成绩、OS13 WGP2026 核心成绩与本套无同表成绩的边界）。

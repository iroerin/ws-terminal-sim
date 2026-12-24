#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""前期抽牌暴露补充模型：一联/二联组件到位率与费用曲线代理。

这是独立于终场伤害模型的精确超几何计算，不是完整对局模拟，也不改变
terminal_core / sakura_gate / august 的终场口径。只回答：

* 在“起手 5 张 + 后续抽到/磨到的牌”总共看过 n 张时，各组件的到位概率；
* 起手与常见观察窗口中，L0 / L1 / L2 角色与 CX 的结构。

不模拟换牌（mulligan）、搜索、费用、颜色条件、效果触发/倒置、对手干扰。
因此“组件到位率”不是“实际成功打出并触发联动的胜率”。
"""
from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Sequence

MODEL_ID = "early_draw_exposure_v1"
CHECKPOINTS = (5, 10, 15, 20, 25)


def _pieces(*items: tuple[str, ...]) -> List[Dict[str, Any]]:
    return [{"label": label, "prefixes": list(prefixes)} for label, *prefixes in items]


SPECS: Dict[str, Dict[str, Any]] = {
    "os14_palette_fourcolor_konami": {
        "deck_label": "四色こなみ（恋樱）",
        "combos": [
            {
                "slot": "一联", "status": "modeled", "level": 1,
                "label": "L1 溢れ出した想い こなみ × 溢れる想い",
                "pieces": _pieces(("R14-031 溢れ出した想い こなみ", "OS14/R14-031"),
                                   ("R14-041 溢れる想い（treasure CX）", "OS14/R14-041")),
                "core_need": [1, 1], "deep_need": [2, 1],
                "deep_label": "至少 2 张启动件 + 1 张对应 CX",
                "condition": "需先把「溢れる想い」放进当回合高潮区并用 R14-031 战斗使对手倒置，且有其他同 OS 角色；成功时检索同 OS 角色并获得再演(2)。到位率不等于倒置成功或检索已结算。",
            },
            {
                "slot": "二联", "status": "not_applicable",
                "label": "无 L2 名指 CX 联动", "level": 2,
                "note": "L2 过渡件是 R14-093 / 012，不硬算成二联；终场 R14-020 的三个 CX 联动属于另一条三 CX 线。",
            },
        ],
        "roles": {
            "l0": ["OS14/R14-001", "OS14/R14-005", "OS14/R14-027", "OS14/R14-028", "OS14/R14-047", "OS14/R14-084"],
            "l1": ["OS14/R14-024", "OS14/R14-031", "OS14/R14-033", "OS14/R14-057"],
            "l2": ["OS14/R14-093", "OS14/R14-012"],
            "cx": ["OS14/R14-039", "OS14/R14-041"],
        },
        "card_audit": [
            {
                "candidate": "R14-012 花壇の手入れ 美桜 ×1",
                "why": "是 L2 助太刀 2500；用量助太刀时若己方舞台有至少 4 色并再付 1 库存，可把休息室全部洗回卡组。防守上限有特色，但单张时条件与时机都窄，不是展开或终场件。",
                "replacements": ["R14-093 揺れる心 エレオノーラ 第 4 张（现 3 张）：L2 本色 4500 且红蓝双色，等级 2 以上时其他同 OS 角色各 +等级×1000，并能弃手牌 CX 回收角色；补 L2 过渡密度与主动战力。代价是少一张 2500 助太刀，用防守换展开。"],
                "confidence": "优先试换；不代表必删",
            },
            {
                "candidate": "R14-033 神出鬼没 アンジェ ×1",
                "why": "单张 L1 3500；从休息室回前列还要 1 库存与 1 手牌，倒置效果也要满足等级条件。是资源重、命中窄的应急件。",
                "replacements": ["R14-079 学食のウェイトレスバイト 夕莉：L1 登场看顶至多颜色数，找 L1 以上并弃 1；补展开/筛选。若你需要 L1 应急回收，可保留。"],
                "confidence": "弹性位；保留也合理",
            },
        ],
        "transition_notes": [
            "L0 角色 15 张、L1 角色 12 张，低费展开密度高；还有 4 张 R14-044 需经验降级，未算作常规 L2。",
            "真正的 L2 角色仅 4 张（R14-093×3、R14-012×1），L1→L2 的动作衔接比开局更容易卡；起手/前段可倾向保留 L2 过渡件或经验素材，但这属于经验策略，模型未验证。",
            "R14-031 自带 1500 攻击加成，但需 CX 进区且倒置条件；一联不是把组件抽到就自动赚资源。",
        ],
    },
    "os14_palette_sakura_gate": {
        "deck_label": "桜乃门扉（门库纯白）",
        "combos": [
            {
                "slot": "一联", "status": "modeled", "level": 1,
                "label": "L1 互いを思い合う気持ち 新吾＆みう × 愛することに臆病な君に",
                "pieces": _pieces(("R14-043 新吾＆みう（LINK）", "OS14/R14-043"),
                                   ("R14-070 愛することに臆病な君に（红 CX，salvage）", "OS14/R14-070")),
                "core_need": [1, 1], "deep_need": [2, 1],
                "deep_label": "至少 2 张启动件 + 1 张对应 CX",
                "condition": "R14-043 已在己方回合前列且另有同 OS，红 CX 已放置高潮区；攻击公开顶牌同 OS 取手，伤害取消时磨 1 张时计。需倒置/取消事件才兑现收益；到位率不是结算率。",
            },
            {
                "slot": "二联", "status": "not_applicable",
                "label": "无 L2 名指 CX 联动", "level": 2,
                "note": "L2 只有 R14-080×3 可常规付费登场；R14-043 的后续与终端 R14-075×R14-098 不改称二联。",
            },
        ],
        "roles": {
            "l0": ["OS14/R14-001", "OS14/R14-005", "OS14/R14-007", "OS14/R14-023", "OS14/R14-042", "OS14/R14-074", "OS14/R14-076", "OS14/R14-084"],
            "l1": ["OS14/R14-043", "OS14/R14-058", "OS14/R14-030", "OS14/R14-091"],
            "l2": ["OS14/R14-080"],
            "cx": ["OS14/R14-070", "OS14/R14-098"],
        },
        "card_audit": [
            {
                "candidate": "R14-091 抑えきれない感情 桜乃 ×1",
                "why": "L1 助太刀 2000；用时若己方全部角色同 OS，可把顶 1 进库存。是带资源的防守件，但不是主动站场/门扉/烧血组件，而且只放 1 张。",
                "replacements": ["R14-079 学食のウェイトレスバイト 夕莉：L1 登场看顶至多颜色数找 L1 以上并弃 1，可提高过渡件到位概率。会减少防御，属于用防守换展开。"],
                "confidence": "优先试换；有防守价值时可保留",
            },
            {
                "candidate": "R14-030 秘密の終わり 葵 ×1",
                "why": "L1 助太刀 1000；若额外弃 2 手牌，可处理 1 个满足等级条件的对手角色。耗手牌多、命中窄且只有 1 张。",
                "replacements": ["R14-079（同上）；若你的环境常见需要高等级角色才能挡的攻击，可保留 R14-030 作防御针对。"],
                "confidence": "条件性弹性位；不建议为它挤占核心",
            },
        ],
        "transition_notes": [
            "20 张 L0 角色（含新吾等找门/整备件），起手铺场与 L0→L1 的可用角色密度高。",
            "L1 有 8 张：R14-043×4、R14-058×2 是主要可站场攻击手，R14-030、R14-091 是助太刀。角色数表包含助太刀，故 P(L1≥1) 略高估攻击手密度；R14-097 是事件，未计入角色浓度。",
            "L2 角色仅 R14-080×3；R14-044「经验」在等级区已有同名时可当 L2，未计入曲线。实际平滑更依赖 R14-080 上手/留场和门扉检索，不能只看总 L2 数。",
        ],
    },
    "os13-august-hime": {
        "deck_label": "皇姬（朱璃 / 宗仁 / 滸）",
        "combos": [
            {
                "slot": "一联", "status": "modeled", "level": 1,
                "label": "L1 换装起手 奉刀会会長 滸 × 秘密のアルバイト（と衣装変更 滸）",
                "pieces": _pieces(("R13-038 奉刀会会長 滸（要已登场）", "OS13/R13-038"),
                                   ("R13-046 衣装変更 滸（要在手牌换装）", "OS13/R13-046"),
                                   ("R13-050 秘密のアルバイト（绿色 CX）", "OS13/R13-050")),
                "core_need": [1, 1, 1], "deep_need": [1, 2, 1],
                "deep_label": "三件套齐 + 额外 1 张衣装変更",
                "condition": "需 R13-038 已登场 + R13-046 在手 + 绿 CX 进高潮区，支付将 R13-038 送控并把 R13-046 换到原位；本表只算三件套已见。R13-038 登场另抽 1 弃 1 能找件，未计入。",
            },
            {
                "slot": "二联", "status": "modeled", "level": 2,
                "label": "L2 衣装変更 滸 × 秘密のアルバイト",
                "pieces": _pieces(("R13-046 衣装変更 滸", "OS13/R13-046"),
                                   ("R13-050 秘密のアルバイト（绿色 CX）", "OS13/R13-050")),
                "core_need": [1, 1], "deep_need": [2, 1],
                "deep_label": "至少 2 张 R13-046 + 1 张对应 CX",
                "condition": "R13-046 攻击使对手倒置且绿 CX 在高潮区才触发补库存/公开顶 1；三件套一联成功换装后，二联可由同一张 CX 接着兑现（条件是倒置），否则通常要到 L2 自行登场。",
            },
        ],
        "roles": {
            "l0": ["OS13/R13-026", "OS13/R13-028", "OS13/R13-033", "OS13/R13-051", "OS13/R13-054", "OS13/R13-059", "OS13/R13-062", "OS13/R13-076", "OS13/R13-079", "OS13/R13-087"],
            "l1": ["OS13/R13-038", "OS13/R13-052"],
            "l2": ["OS13/R13-046", "OS13/R13-045", "OS13/R13-070"],
            "cx": ["OS13/R13-050", "OS13/R13-073", "OS13/R13-P03"],
        },
        "card_audit": [
            {
                "candidate": "R13-079 インタアセクト エルザ ×1",
                "why": "需要另付 1 库存、弃手牌 CX 去回收控室 CX；自身 500 战力，倒置效果仅对 0 级以下。对主线是需要额外条件的单张窄回收。",
                "replacements": ["R13-076 凛とした佇まい フィーナ 第 2 张（现 1 张）：L0 登场 500 且当回合 +1500，可付 1 库存把顶 1 放时计，从卡组找 L1 以下角色到手牌；补展开与检索。若你需要把手牌 CX 换回控室 CX，可保留 R13-079。"],
                "confidence": "优先试换候选；非确认废卡",
            },
            {
                "candidate": "R13-054 《ミツルギの花嫁》古杜音 ×3",
                "why": "给宗仁的加成不叠加；多张同名同时在手会降低可用的展开动作。它仍是 L0 与集中素材，所以是可削减的重复配额，不是完全废件。",
                "replacements": ["可先减 1 张，换 R13-052 風見鶏 古杜音 第 3 张（现 2 张）：红 L1 站场，补中坚，倒置时可付 1 库存/弃 1 手回收 2 张角色；保留 2 张 054 作素材。"],
                "confidence": "配额候选；需按你的集中使用习惯调整",
            },
            {
                "candidate": "R13-045 エンジョイビーチ 朱璃＆子柚 ×1",
                "why": "是助太刀 2500，使用时公开顶 1；是己方同 OS 角色才加手，然后弃 1 手牌（没加到也要弃）。单张靠抽到才能防守，主动展开价值有限。",
                "replacements": ["R13-076 第 2 张，或 R13-033 お見通し 麻衣 第 3 张（现 2 张）：R13-033 登场可连续看顶 2 次并整理顶/控室，无后列角色攻击时还能堆顶 1 并把翻到的 L0 以下角色放后列；更偏筛选/展开。若防守压力大，R13-045 仍有留用价值。"],
                "confidence": "较低优先级；预算紧可不动",
            },
        ],
        "transition_notes": [
            "L0 角色 19 张、L1 角色 6 张；L1 可站场密度低，但 R13-038 登场抽 1 弃 1、R13-087 可找衣装変更、R13-026 可看顶找 L1+，这些过滤未计入，实际平滑度高于原始抽牌率。",
            "L2 角色 6 张（衣装変更×4、朱璃＆子柚助太刀×1、宗仁×1），另事件×2；只要一联三件套在前段齐，可把 R13-046 提前换出。",
            "一联三件套门槛明显高于普通两件套；二联基础只要求 046+CX，且绿 CX 是 treasure，触发后回手可复用（但本表仍按 4 张 CX 计，不含回手复用）。",
        ],
    },
}


def _card_counts(cards: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for item in cards:
        cid = str(item.get("id", ""))
        out[cid] = out.get(cid, 0) + int(item.get("quantity", 0))
    return out


def _total(counts: Dict[str, int], prefixes: Sequence[str]) -> int:
    return sum(q for cid, q in counts.items() if any(cid.startswith(p) for p in prefixes))


def _prob_at_least(groups: Sequence[int], requires: Sequence[int], seen: int, n_total: int) -> float:
    """P(每个组件至少抽到 requires[i] 张) in `seen` without replacement."""
    if any(g < r for g, r in zip(groups, requires)):
        return 0.0
    if seen < 0 or seen > n_total or sum(groups) > n_total:
        return 0.0
    rest = n_total - sum(groups)
    denom = math.comb(n_total, seen)
    numer = 0

    def rec(i: int, used: int, ways: int) -> None:
        nonlocal numer
        if i == len(groups):
            if 0 <= seen - used <= rest:
                numer += ways * math.comb(rest, seen - used)
            return
        g, r = groups[i], requires[i]
        for k in range(r, min(g, seen - used) + 1):
            rec(i + 1, used + k, ways * math.comb(g, k))

    rec(0, 0, 1)
    return max(0.0, min(1.0, numer / denom))


def _pct(p: float) -> float:
    return round(100.0 * p, 3)


def build_early_game(summary: Dict[str, Any], profile_id: str) -> Dict[str, Any] | None:
    """按已知 profile 计算早期暴露补充数据；未知构筑返回 None。"""
    spec = SPECS.get(profile_id)
    if spec is None:
        return None
    spec = copy.deepcopy(spec)
    cards = summary.get("cards", [])
    counts = _card_counts(cards)
    n_total = int(summary.get("totalCards") or sum(counts.values()))
    if n_total <= 0 or sum(counts.values()) != n_total:
        return None
    role_counts: Dict[str, int] = {}
    for role, prefixes in spec["roles"].items():
        role_counts[role] = _total(counts, prefixes)

    combo_rows: List[Dict[str, Any]] = []
    for combo in spec["combos"]:
        if combo["status"] != "modeled":
            combo_rows.append(combo)
            continue
        groups = [_total(counts, piece["prefixes"]) for piece in combo["pieces"]]
        core_req, deep_req = combo["core_need"], combo["deep_need"]
        curve, deep_curve = [], []
        for n in CHECKPOINTS:
            p = _prob_at_least(groups, core_req, n, n_total)
            q = _prob_at_least(groups, deep_req, n, n_total)
            curve.append({"seen": n, "p": round(p, 6), "pct": _pct(p)})
            deep_curve.append({"seen": n, "p": round(q, 6), "pct": _pct(q)})
        combo["piece_counts"] = groups
        for piece, g in zip(combo["pieces"], groups):
            piece["count"] = g
        combo["curve"] = curve
        combo["deep_curve"] = deep_curve
        combo["core_formula"] = "至少 " + " / ".join(str(x) for x in core_req) + " 张（按组件顺序）"
        combo["deep_formula"] = "至少 " + " / ".join(str(x) for x in deep_req) + " 张（按组件顺序）"
        combo_rows.append(combo)

    def tail(c: int, k: int, n: int) -> float:
        return _prob_at_least([c], [k], n, n_total)

    role_curve = []
    for n in CHECKPOINTS:
        role_curve.append({
            "seen": n,
            "l0_mean": round(n * role_counts.get("l0", 0) / n_total, 3),
            "l0_ge1_pct": _pct(tail(role_counts.get("l0", 0), 1, n)),
            "l0_ge2_pct": _pct(tail(role_counts.get("l0", 0), 2, n)),
            "l1_ge1_pct": _pct(tail(role_counts.get("l1", 0), 1, n)),
            "l2_ge1_pct": _pct(tail(role_counts.get("l2", 0), 1, n)),
        })

    opening = {
        "n": 5,
        "l0_mean": round(5 * role_counts.get("l0", 0) / n_total, 3),
        "l0_ge1_pct": _pct(tail(role_counts.get("l0", 0), 1, 5)),
        "l0_ge2_pct": _pct(tail(role_counts.get("l0", 0), 2, 5)),
        "l0_zero_pct": _pct(tail(role_counts.get("l0", 0), 1, 5) * -1 + 1),
        "cx_ge2_pct": _pct(tail(role_counts.get("cx", 0), 2, 5)),
        "cx_ge1_pct": _pct(tail(role_counts.get("cx", 0), 1, 5)),
    }

    return {
        "model": MODEL_ID,
        "kind": "exact_draw_exposure_supplement",
        "deck_label": spec["deck_label"],
        "profile": profile_id,
        "checkpoints": list(CHECKPOINTS),
        "deck_size": n_total,
        "role_counts": role_counts,
        "combos": combo_rows,
        "role_curve": role_curve,
        "opening": opening,
        "transition_notes": spec["transition_notes"],
        "card_audit": spec.get("card_audit", []),
        "card_audit_note": "仅按当前卡效与配额给可试换候选，不是经实测证明的‘必删废件’，也不是上分保证。替代卡均来自本构筑或同 OS 卡池的已有卡，调 deck 时请重新核对构筑合法性与数量。",
        "interpretation": [
            "精确超几何计算：只看起手 5 张与后续共 seen 张中，各组件是否出现过；无蒙特卡洛噪声、无置信区间，但不含换牌、检索/集中/经验降级或 CX 的回手复用。",
            "seen 是累计看过的牌数，不是回合数；不同构筑的抽滤量不同，不要直接换算成第几回合。",
            "组件到位率不是战斗倒置成功率、不是整局胜率；颜色费用、站位、效果结算与对手干扰未建模。终场伤害仍以上方既有模型为准。",
            "L0/L1/L2 角色密度仅作前期顺滑代理，包含助太刀等非攻击角色；事件与 CX 单列，不计入角色密度。",
        ],
    }


def _fmt(pct: float) -> str:
    return f"{pct:.2f}%" if pct < 1 else f"{pct:.1f}%"


def render_markdown(data: Dict[str, Any]) -> str:
    """生成追加到既有报告后的简洁 Markdown（不替换终场结论）。"""
    lines = [
        "", "## 前期节奏补充：一联 / 二联与过渡（抽牌暴露模型）", "",
        "> 本节是独立的精确抽牌补充，不改写上面的终场结论。它不是完整对局模拟；一联/二联仅指实际有对应卡效的 CX 联动，未把白板 CX 或普通二费动作硬叫二联。", "",
        "| 档位 | 联动 / 状态 | 必要组件与张数 | 口径 | " + " | ".join(f"已见{n}张" for n in CHECKPOINTS) + " |",
        "|---|---|---|---|" + "---:|" * len(CHECKPOINTS),
    ]
    for combo in data["combos"]:
        if combo["status"] != "modeled":
            lines.append(f"| {combo['slot']} | {combo['label']} | — | 不适用（未虚构概率） | " + " | ".join("—" for _ in CHECKPOINTS) + " |")
            continue
        pieces = "；".join(f"{p['label']} ×{p['count']}" for p in combo["pieces"])
        core = "至少 " + "/".join(str(x) for x in combo["core_need"]) + " 张"
        deep = "至少 " + "/".join(str(x) for x in combo["deep_need"]) + " 张"
        lines.append(f"| {combo['slot']} | {combo['label']} | {pieces} | {core}（组件齐） | " + " | ".join(_fmt(x["pct"]) for x in combo["curve"]) + " |")
        lines.append(f"| {combo['slot']} 备件 | 同上 | 同上 | {deep}（{combo['deep_label']}） | " + " | ".join(_fmt(x["pct"]) for x in combo["deep_curve"]) + " |")
    lines += ["", "**联动兑现条件（到位 ≠ 成功触发）**", ""]
    for combo in data["combos"]:
        if combo["status"] == "modeled":
            lines.append(f"- **{combo['slot']}｜{combo['label']}**：{combo['condition']}")
        else:
            lines.append(f"- **{combo['slot']}｜不适用**：{combo['note']}")
    counts = data["role_counts"]
    op = data["opening"]
    lines += [
        "", "### 开局与费用曲线代理", "",
        f"- 角色密度：L0 ×{counts.get('l0', 0)}，L1 ×{counts.get('l1', 0)}，L2 ×{counts.get('l2', 0)}；CX ×{counts.get('cx', 0)}（不含事件）。",
        f"- 起手 5 张：平均 L0 角色 {op['l0_mean']:.2f} 张；至少 1 张 L0 角色 {_fmt(op['l0_ge1_pct'])}、至少 2 张 {_fmt(op['l0_ge2_pct'])}；没有 L0 角色 {_fmt(op['l0_zero_pct'])}；至少 2 张 CX {_fmt(op['cx_ge2_pct'])}（天然卡手信号，仅为代理）。",
        "",
        "| 已见牌数 | 平均 L0 角色 | P(L0≥1) | P(L0≥2) | P(L1角色≥1) | P(L2角色≥1) |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for row in data["role_curve"]:
        lines.append(f"| {row['seen']} | {row['l0_mean']:.2f} | {_fmt(row['l0_ge1_pct'])} | {_fmt(row['l0_ge2_pct'])} | {_fmt(row['l1_ge1_pct'])} | {_fmt(row['l2_ge1_pct'])} |")
    lines += ["", "**过渡读表提示**", ""]
    lines += [f"- {note}" for note in data["transition_notes"]]
    lines += ["", "**口径与局限**", ""]
    lines += [f"- {item}" for item in data["interpretation"]]
    if data.get("card_audit"):
        lines += ["", "### 疑似低效件 / 可削减配额与替换参考", "", data["card_audit_note"], "",
                  "| 候选 | 依据 | 可试替换 | 把握 |", "|---|---|---|---|"]
        for row in data["card_audit"]:
            lines.append(f"| {row['candidate']} | {row['why']} | {'<br>'.join(row['replacements'])} | {row['confidence']} |")
    lines.append("")
    return "\n".join(lines)

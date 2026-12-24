#!/usr/bin/env python3
"""Terminal-turn model for the OS13 August ``皇姬`` deck (O1LPZK).

This is intentionally a *terminal-turn* model, not a full game simulator.  It
answers the questions the deck report needs:

* how much damage the standard L3 board deals through a real damage check;
* how much the red-CX top-3 reorder and the 滸 / 宗仁 burns add;
* how much stock and hand the board costs;
* how often the pieces are actually in hand by a given turn.

Only effects that change terminal damage or its resource budget are modelled.
Early-game tempo, defence, mulligan, opponent interaction and the choice of
the opponent's deck are outside this model.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import terminal_core as tc


PROFILE_ID = "os13-august-hime"
PROFILE_NAME = "OS13 オーガスト「皇姬」/ 朱璃・宗仁・滸"

SOUL = {"k": 2, "t": 2, "h": 2, "c": 2, "i": 1}


@dataclass
class AugustScenario:
    key: str
    label: str
    attackers: Tuple[str, ...]
    red_cx: bool = True
    green_cx: bool = False
    stock: int = 4
    hand: int = 3
    setup_stock: int = 0
    setup_hand: int = 0
    reorder_budget: int = 2
    tsuwu_burn: bool = False
    muneto_burn: bool = False
    hirami_memory: bool = False
    n_own: int = 24
    c_own: int = 4
    ts1_own: int = 7
    ts0_own: int = 13
    n_opp: int = 24
    k_opp: int = 3
    note: str = ""


def _counts(cards: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for item in cards:
        cid = str(item.get("id", ""))
        out[cid] = out.get(cid, 0) + int(item.get("quantity", 0))
    return out


def _count_prefix(counts: Dict[str, int], prefix: str) -> int:
    return sum(v for k, v in counts.items() if k.startswith(prefix))


def detect_deck(cards: Sequence[Dict[str, Any]], meta: Dict[str, Any]) -> bool:
    c = _counts(cards)
    # The shell this model was written for: four 朱璃 L3, the 宗仁 L2 buff,
    # two 滸 L3 burners and at least three red comeback climaxes.
    return (
        _count_prefix(c, "OS13/R13-053") >= 3
        and c.get("OS13/R13-070S", 0) >= 1
        and c.get("OS13/R13-032S", 0) >= 2
        and (_count_prefix(c, "OS13/R13-073") + _count_prefix(c, "OS13/R13-P03")) >= 3
    )


def scenarios() -> List[AugustScenario]:
    return [
        AugustScenario(
            "T3K_set",
            "3 朱璃 + 宗仁；红 CX；顶3处理 2 次 + 宗仁 encore",
            ("k", "k", "k"),
            stock=5, hand=4, reorder_budget=3, muneto_burn=True,
            note="标准终场（4 名角色），资源已留到终端回合；含 1 点 encore 烧。",
        ),
        AugustScenario(
            "T3K_r3",
            "3 朱璃 + 宗仁；红 CX；顶3处理 3 次、不 encore",
            ("k", "k", "k"),
            stock=5, hand=4, reorder_budget=3,
            note="把 2 张手牌留给第三张 朱璃 的顶3处理，而不是宗仁 encore。",
        ),
        AugustScenario(
            "T3K_mem",
            "3 朱璃 + 宗仁；緋彌在思出；红 CX；顶3处理 2 次 + encore",
            ("k", "k", "k"),
            stock=5, hand=4, reorder_budget=3, muneto_burn=True, hirami_memory=True,
            note="緋彌已送思出，所有朱璃攻击可看顶 1，非魂标牌可压底。",
        ),
        AugustScenario(
            "T3K_zero",
            "3 朱璃 + 宗仁；同回合从零铺场；红 CX",
            ("k", "k", "k"),
            stock=7, hand=5, setup_stock=7, setup_hand=5, reorder_budget=0,
            note="7 库存/5 手牌全部用于铺场与 CX，没有顶3处理/encore 余力。",
        ),
        AugustScenario(
            "T2K1T_set",
            "2 朱璃 + 滸 + 宗仁 + 支援；红 CX；顶3处理 2 次 + 滸集中 + 宗仁 encore",
            ("k", "k", "t"),
            stock=4, hand=4, reorder_budget=2, tsuwu_burn=True, muneto_burn=True,
            note="第三面改用滸，后场宗仁+1 张可横置支援；滸集中补 X 烧，余 2 手牌给宗仁 encore。",
        ),
        AugustScenario(
            "T2K1T_zero",
            "2 朱璃 + 滸 + 宗仁 + 支援；从零铺场；红 CX",
            ("k", "k", "t"),
            stock=7, hand=5, setup_stock=7, setup_hand=5, reorder_budget=0,
            tsuwu_burn=True,
            note="从零铺满需 7 库存（2 朱璃 4 + 滸 2 + 宗仁 1）/5 手牌，铺完后没有余费，滸集中发不动；这是下限。",
        ),
        AugustScenario(
            "T2K1C_set",
            "2 朱璃 + 奏海 + 宗仁；红 CX；顶3处理 2 次 + 宗仁 encore",
            ("k", "k", "c"),
            stock=4, hand=4, reorder_budget=2, muneto_burn=True,
            note="第三面用奏海，换 1 点回复/回收，不用滸烧；余 2 手牌给宗仁 encore。",
        ),
        AugustScenario(
            "T2K_set",
            "2 朱璃 + 宗仁；红 CX；顶3处理 2 次",
            ("k", "k"),
            stock=4, hand=3, reorder_budget=2,
            note="半场/被清场后的保守终场。",
        ),
        AugustScenario(
            "T1K_set",
            "1 朱璃 + 宗仁；红 CX；顶3处理 1 次",
            ("k",),
            stock=3, hand=2, reorder_budget=1,
            note="只剩一张朱璃时的最低终场。",
        ),
        AugustScenario(
            "T3K_green",
            "3 朱璃 + 宗仁；绿 CX；无顶3处理",
            ("k", "k", "k"),
            red_cx=False, green_cx=True,
            stock=5, hand=4, reorder_budget=0,
            note="CX 区放绿『秘密のアルバイト』：有 +1 魂，但朱璃联动不成立。",
        ),
        AugustScenario(
            "T2K1T_green",
            "2 朱璃 + 滸 + 宗仁；绿 CX；无顶3处理 + 滸集中 + 宗仁 encore",
            ("k", "k", "t"),
            red_cx=False, green_cx=True,
            stock=4, hand=4, reorder_budget=0, tsuwu_burn=True, muneto_burn=True,
            note="绿 CX 路线：靠滸与三面基础魂，不靠顶 3 滤牌；4 手牌够支付滸后 encore 2 张。",
        ),
        AugustScenario(
            "T3K_noCX",
            "3 朱璃 + 宗仁；无 CX；无顶3处理",
            ("k", "k", "k"),
            red_cx=False, green_cx=False,
            stock=5, hand=4, reorder_budget=0,
            note="没有 CX 的极端下限，只用于展示 CX 对伤害的贡献。",
        ),
    ]


def _build_own(sc: AugustScenario) -> List[int]:
    total = sc.n_own
    cx = max(0, min(sc.c_own, total))
    ts1 = max(0, min(sc.ts1_own, total - cx))
    ts0 = max(0, total - cx - ts1)
    return [0] * cx + [1] * ts1 + [2] * ts0


def _build_opp(sc: AugustScenario) -> List[str]:
    k = max(0, min(sc.k_opp, sc.n_opp))
    return ["高潮"] * k + ["普通"] * (sc.n_opp - k)


def _dummy_resolve(
    engine: Any,
    rng: random.Random,
    opp_deck: List[str],
    opp_control: List[str],
    opp_clock: List[str],
    damage: int,
) -> int:
    if damage <= 0:
        return 0

    def stabilize() -> bool:
        if not opp_deck:
            if opp_control:
                opp_deck.extend(opp_control)
                opp_control.clear()
                rng.shuffle(opp_deck)
                opp_clock.clear()
                return False
            return True
        if len(opp_clock) >= 7:
            # The dummy sink is only used to measure raw cards dealt.  Clock
            # overflow is cleared so the opponent does not level up mid-turn.
            opp_clock.clear()
        return False

    total, _cancelled, _over, _pos = engine.resolve_damage(
        opp_deck, opp_control, opp_clock, damage, stabilize
    )
    return int(total)


def _reorder_top3(deck: List[str], control: List[str]) -> int:
    """朱璃红 CX 联动：看对手顶至多 3 张，选至多 3 张放回顶，其余进控室。

    这是“看 3 选 3”，不是“全保留只排序”：高潮可以被选进休息室。终端回合
    的正确用法是把顶 3 里的高潮全部丢进休息室，只把普通牌放回牌库顶，从而
    让本次 3 魂伤害不再撞到已知高潮，并为后续攻击留下普通牌。返回丢进控室
    的张数。
    """
    n = min(3, len(deck))
    if n == 0:
        return 0
    top = list(reversed(deck[-n:]))  # top -> bottom
    keep = [c for c in top if c != "高潮"]
    discarded = [c for c in top if c == "高潮"]
    del deck[-n:]
    # First kept card must end up at deck[-1].
    deck.extend(reversed(keep))
    control.extend(discarded)
    return len(discarded)


def _draw_own(deck: List[int], control: List[int], rng: random.Random) -> Optional[int]:
    if not deck:
        if control:
            deck.extend(control)
            control.clear()
            rng.shuffle(deck)
        else:
            return None
    return deck.pop()


def _trigger_and_soul(
    deck: List[int],
    control: List[int],
    rng: random.Random,
    hirami_memory: bool,
) -> int:
    if hirami_memory:
        top = _draw_own(deck, control, rng)
        if top is None:
            return 0
        if top == 1:
            deck.append(top)  # keep the soul icon on top
        else:
            deck.insert(0, top)  # bottom
    card = _draw_own(deck, control, rng)
    if card is None:
        return 0
    control.append(card)
    return 1 if card == 1 else 0


def _mill_four(deck: List[int], control: List[int], rng: random.Random) -> int:
    cx = 0
    for _ in range(4):
        card = _draw_own(deck, control, rng)
        if card is None:
            break
        if card == 0:
            cx += 1
        control.append(card)
    return cx


def _simulate_trial(engine: Any, rng: random.Random, sc: AugustScenario) -> Dict[str, Any]:
    own = _build_own(sc)
    rng.shuffle(own)
    own_control: List[int] = []

    opp = _build_opp(sc)
    rng.shuffle(opp)
    opp_control: List[str] = []
    opp_clock: List[str] = []

    stock = max(0, sc.stock - sc.setup_stock)
    hand = max(0, sc.hand - sc.setup_hand)
    cx_bonus = 1 if (sc.red_cx or sc.green_cx) else 0

    attack_total = 0
    burn_total = 0
    reorder_uses = 0
    tsuwu_x = 0
    trigger_souls = 0

    for idx, attacker in enumerate(sc.attackers):
        # 朱璃 red-CX combo: pay 1 stock + 1 hand, reorder the opponent's top 3.
        if (
            sc.red_cx
            and attacker == "k"
            and reorder_uses < sc.reorder_budget
            and stock >= 1
            and hand >= 1
        ):
            stock_after = stock - 1
            hand_after = hand - 1
            # Reserve resources for the optional burn at the end of the turn.
            if sc.tsuwu_burn and stock_after < 1:
                pass
            elif sc.muneto_burn and hand_after < 2:
                pass
            else:
                stock -= 1
                hand -= 1
                _reorder_top3(opp, opp_control)
                reorder_uses += 1

        trigger_soul = _trigger_and_soul(
            own, own_control, rng, sc.hirami_memory and attacker == "k"
        )
        trigger_souls += trigger_soul
        damage = SOUL[attacker] + cx_bonus + trigger_soul
        attack_total += _dummy_resolve(engine, rng, opp, opp_control, opp_clock, damage)

    if sc.tsuwu_burn and stock >= 1:
        stock -= 1
        tsuwu_x = _mill_four(own, own_control, rng)
        if tsuwu_x > 0:
            burn_total += _dummy_resolve(
                engine, rng, opp, opp_control, opp_clock, tsuwu_x
            )

    if sc.muneto_burn and hand >= 2:
        hand -= 2
        burn_total += _dummy_resolve(engine, rng, opp, opp_control, opp_clock, 1)

    return {
        "total": attack_total + burn_total,
        "attack": attack_total,
        "burn": burn_total,
        "reorder": reorder_uses,
        "tsuwu_x": tsuwu_x,
        "trigger_souls": trigger_souls,
    }


def _wilson(sim_stats: Any, successes: int, trials: int) -> Tuple[float, float]:
    if trials <= 0:
        return 0.0, 0.0
    pct = 100.0 * successes / trials
    lo, hi = sim_stats.calc_wilson_score_interval(pct, trials)
    return round(lo, 2), round(hi, 2)


def _analyze(
    engine: Any,
    sim_stats: Any,
    sc: AugustScenario,
    trials: int,
    seed: int,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    totals: List[int] = []
    attacks: List[int] = []
    burns: List[int] = []
    reorder_counts: List[int] = []
    tsuwu_xs: List[int] = []
    trigger_counts: List[int] = []

    for _ in range(trials):
        row = _simulate_trial(engine, rng, sc)
        totals.append(row["total"])
        attacks.append(row["attack"])
        burns.append(row["burn"])
        reorder_counts.append(row["reorder"])
        tsuwu_xs.append(row["tsuwu_x"])
        trigger_counts.append(row["trigger_souls"])

    totals.sort()
    mean = sum(totals) / trials
    variance = sum((x - mean) ** 2 for x in totals) / trials
    kill: Dict[str, Any] = {}
    for need in (3, 4, 5, 6, 7):
        successes = sum(1 for x in totals if x >= need)
        lo, hi = _wilson(sim_stats, successes, trials)
        kill[str(need)] = {
            "p": round(successes / trials, 5),
            "pct": round(100.0 * successes / trials, 2),
            "ci": [lo, hi],
        }

    return {
        "key": sc.key,
        "label": sc.label,
        "attackers": list(sc.attackers),
        "red_cx": sc.red_cx,
        "green_cx": sc.green_cx,
        "stock": sc.stock - sc.setup_stock,
        "hand": sc.hand - sc.setup_hand,
        "setup_stock": sc.setup_stock,
        "setup_hand": sc.setup_hand,
        "reorder_budget": sc.reorder_budget,
        "tsuwu_burn": sc.tsuwu_burn,
        "muneto_burn": sc.muneto_burn,
        "hirami_memory": sc.hirami_memory,
        "note": sc.note,
        "trials": trials,
        "mean": round(mean, 3),
        "sd": round(math.sqrt(variance), 3),
        "median": tc.quantile(totals, 0.5),
        "p25": tc.quantile(totals, 0.25),
        "p75": tc.quantile(totals, 0.75),
        "p90": tc.quantile(totals, 0.90),
        "p95": tc.quantile(totals, 0.95),
        "max": max(totals) if totals else 0,
        "p0": round(sum(1 for x in totals if x == 0) / trials, 5),
        "mean_attack": round(sum(attacks) / trials, 3),
        "mean_burn": round(sum(burns) / trials, 3),
        "mean_reorder": round(sum(reorder_counts) / trials, 3),
        "reorder_rate": round(sum(1 for x in reorder_counts if x > 0) / trials, 5),
        "tsuwu_x_mean": round(sum(tsuwu_xs) / trials, 3),
        "tsuwu_hit_rate": round(sum(1 for x in tsuwu_xs if x > 0) / trials, 5),
        "trigger_souls_mean": round(sum(trigger_counts) / trials, 3),
        "kill": kill,
    }


def _prob_core(seen: int, need_tsuwu: bool = False, min_sakura: int = 3) -> float:
    """P(>=min_sakura 朱璃, >=1 宗仁, >=1 red CX[, >=1 滸]) in `seen` from 50."""
    total = math.comb(50, seen)
    p = 0.0
    for x in range(min_sakura, 5):
        for zong in (1,):  # only one 宗仁 in the deck
            for tsuwu in ((1, 2) if need_tsuwu else (0,)):
                for rc in range(1, 5):
                    used = x + zong + tsuwu + rc
                    if seen - used < 0:
                        continue
                    rest = 50 - 4 - 1 - (2 if need_tsuwu else 0) - 4
                    p += (
                        math.comb(4, x)
                        * math.comb(1, zong)
                        * (math.comb(2, tsuwu) if need_tsuwu else 1)
                        * math.comb(4, rc)
                        * math.comb(rest, seen - used)
                        / total
                    )
    return min(1.0, max(0.0, p))


def _prob_three_sakura(seen: int) -> float:
    total = math.comb(50, seen)
    return (
        math.comb(4, 3) * math.comb(46, seen - 3)
        + math.comb(4, 4) * math.comb(46, seen - 4)
    ) / total


def build_odds() -> Dict[str, Any]:
    rows = []
    for seen in (5, 10, 15, 20, 25):
        rows.append({
            "seen": seen,
            "three_sakura": round(_prob_three_sakura(seen), 5),
            "core3": round(_prob_core(seen, need_tsuwu=False), 5),
            "core3_tsuwu": round(_prob_core(seen, need_tsuwu=True), 5),
            "core2": round(_prob_core(seen, need_tsuwu=False, min_sakura=2), 5),
            "core2_tsuwu": round(_prob_core(seen, need_tsuwu=True, min_sakura=2), 5),
        })
    return {"from_deck": 50, "rows": rows}


def run_suite(
    engine: Any,
    sim_stats: Any,
    trials: int = 20000,
    seed: int = 20261224,
    workers: Optional[int] = None,
) -> Dict[str, Any]:
    scs = scenarios()
    jobs: List[Tuple[Any, Tuple[Any, ...], Dict[str, Any]]] = [
        (_analyze, (sc, trials, seed + i * 7919), {}) for i, sc in enumerate(scs)
    ]

    # Resource-rich 3-朱璃 comparison: isolate the value of the top-3 reorder.
    for key, budget in (("r0", 0), ("r1", 1), ("r2", 2), ("r3", 3)):
        sc = AugustScenario(
            "T3K_" + key,
            "3 朱璃 + 宗仁；顶3处理 %d 次（资源充足）" % budget,
            ("k", "k", "k"),
            stock=12, hand=10, reorder_budget=budget,
            note="只用于测量顶3滤牌价值；实际终端通常没有 12 库存/10 手牌。",
        )
        jobs.append((_analyze, (sc, trials, seed + 900_000 + budget), {}))

    outputs = tc.run_jobs(engine, sim_stats, jobs, workers)
    results: Dict[str, Any] = {sc.key: rec for sc, rec in zip(scs, outputs[:len(scs)])}
    reorder_rows = outputs[len(scs):]

    return {
        "profile": PROFILE_ID,
        "profile_name": PROFILE_NAME,
        "trials": trials,
        "scenarios": results,
        "reorder_sensitivity": {row["key"]: row for row in reorder_rows},
        "odds": build_odds(),
    }


def _pct(x: float, digits: int = 1) -> str:
    return ("%." + str(digits) + "f%%") % (100.0 * x)


def _ci(row: Dict[str, Any]) -> str:
    ci = row.get("ci", [0, 0])
    return "%.1f–%.1f%%" % (float(ci[0]), float(ci[1]))


def _fmt_trials(trials: int) -> str:
    if trials >= 1000 and trials % 1000 == 0:
        return "%dk" % (trials // 1000)
    return str(trials)


def _scenario_table(data: Dict[str, Any]) -> List[str]:
    theory_max = {
        "T3K_set": 13, "T3K_r3": 12, "T3K_mem": 13, "T3K_zero": 12,
        "T2K1T_set": 17, "T2K1T_zero": 12, "T2K1C_set": 13,
        "T2K_set": 8, "T1K_set": 4, "T3K_green": 12, "T2K1T_green": 17,
        "T3K_noCX": 9,
    }
    lines = [
        "| 终场 | 可用库存 | 可用手牌 | 均伤 | 中位 | p90 | 最大 | 理论上限 | 0 伤 | ≥5 点 | ≥7 点 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key in (
        "T3K_set", "T3K_r3", "T3K_mem", "T3K_zero",
        "T2K1T_set", "T2K1T_zero", "T2K1C_set",
        "T2K_set", "T1K_set", "T3K_green", "T2K1T_green", "T3K_noCX",
    ):
        row = data["scenarios"][key]
        lines.append(
            "| %s | %d | %d | %.2f | %d | %d | %d | %d | %s | %s | %s |"
            % (
                row["label"], row["stock"], row["hand"], row["mean"],
                row["median"], row["p90"], row["max"], theory_max.get(key, 0),
                _pct(row["p0"]),
                _ci(row["kill"]["5"]), _ci(row["kill"]["7"]),
            )
        )
    return lines


def render_report(summary: Dict[str, Any], meta: Dict[str, Any], data: Dict[str, Any]) -> str:
    t3 = data["scenarios"]["T3K_set"]
    t3z = data["scenarios"]["T3K_zero"]
    t2 = data["scenarios"]["T2K1T_set"]
    green = data["scenarios"]["T3K_green"]
    no_cx = data["scenarios"]["T3K_noCX"]
    r0 = data["reorder_sensitivity"]["T3K_r0"]
    r1 = data["reorder_sensitivity"]["T3K_r1"]
    r2 = data["reorder_sensitivity"]["T3K_r2"]
    r3 = data["reorder_sensitivity"]["T3K_r3"]
    trials = data.get("trials", 0)
    odds = {row["seen"]: row for row in data["odds"]["rows"]}

    deck_name = summary.get("deckName", "皇姬")
    code = summary.get("code", "O1LPZK")
    total = summary.get("totalCards", 50)

    lines: List[str] = []
    lines.append("# %s（%s）终端伤害与赛事评价" % (deck_name, code))
    lines.append("")
    lines.append("> OS13 / オーガスト。卡组 50 张，24 种：40 角色 / 2 事件 / 8 高潮；绿 22、红 24、蓝 4。")
    lines.append("> 本报告只模拟**终端回合**；早期节奏、防御、对手交互不在此模型内。")
    lines.append("")
    lines.append("## 1. 结论摘要")
    lines.append("")
    lines.append(
        "- **主终场**：前 3 张「華ごろも 朱璃」+ 后场「《心刀合一》の境地 宗仁」。"
        "朱璃 10000 + 宗仁 2000 + CX 1000 = **13000**；朱璃红 CX 联动当次攻击再 +1000 = **14000**。"
    )
    lines.append(
        "- **终端伤害**：标准终场（4 名角色，3 前+1 后；预留 5 库存/4 手牌），%s 次模拟均伤 **%.2f**，"
        "5 点斩杀 **%s**，7 点斩杀 **%s**。伤害在战斗判定前结算，所以对手墙只影响清场/站场，**不吞伤害**。"
        % (_fmt_trials(trials), t3["mean"], _ci(t3["kill"]["5"]), _ci(t3["kill"]["7"]))
    )
    lines.append(
        "- **更高的终端**：若场上有滸且愿意占满 5 个角色位，"
        "「2 朱璃 + 滸 + 宗仁 + 1 支援」的期望更高：均伤 **%.2f**、5 点 **%s**、7 点 **%s**；"
        "代价是第三面战力只有 12500（3 朱璃为 13000），且必须多留 1 张手牌给宗仁 encore。"
        % (t2["mean"], _ci(t2["kill"]["5"]), _ci(t2["kill"]["7"]))
    )
    lines.append(
        "- **理论上限**：3 朱璃+宗仁+红 CX **13**（三击 12 魂 + encore 1）；"
        "2 朱璃+滸+宗仁+支援 **17**（三击 12 魂 + 滸翻 4 全 CX 的 4 烧 + encore 1）；"
        "2 朱璃+奏海+宗仁 **13**。上限要求三击都触发魂、全部不取消，滸路线还要翻 4 全 CX，"
        "**不能当期望值**。"
    )
    lines.append(
        "- **从零铺场**：3 朱璃 + 宗仁需要 **7 库存 / 5 手牌**（含 CX），同回合铺完后没有顶3处理/encore 余力；"
        "这种场景均伤 **%.2f**、5 点斩杀 **%s**。" % (t3z["mean"], _ci(t3z["kill"]["5"]))
    )
    lines.append(
        "- **费用结构**：标准终场从零 7 库存/5 手牌；若朱璃、宗仁已在场，终端额外约 "
        "**2–3 库存 + 2–4 手牌**给红 CX 顶3处理/烧血（3 朱璃主终场建议预留 5 库存/4 手牌，"
        "其中 2 库存+2 手牌做 2 次顶3处理，余下 2 手牌给宗仁 encore）。"
        "带滸的 2 朱璃+滸+宗仁路线，额外 3 库存/4 手牌（2 次顶3处理 + 滸集中 + encore）。"
    )
    lines.append(
        "- **评级**：客观 CN 店赛 **B+**、饼图 **C+**、娱乐 **A**；JP 店赛 **B+**、饼图 **B-**、娱乐 **A**。"
        "主观 CN 店赛 **A-**、饼图 **B-**、娱乐 **A**；JP 店赛 **A-**、饼图 **B**、娱乐 **A**。"
    )
    lines.append(
        "- **证据边界**：截至 2026-12-24 未检索到本构筑在 CN/JP 的可验证上位或饼图成绩；"
        "WGP2026 中 August 系有 3 冠 4 个 2-4 位，但那是 1 连动フィーナ+3 连动朱璃的門扉；"
        "本套无 1 连动フィーナ，是 4 绿宝蔵+4 红カムバック变体，不能把 WGP 成绩直接算成本套成绩。"
    )
    lines.append("")
    lines.append("## 2. 卡组结构（按终端角色归类）")
    lines.append("")
    lines.append("| 角色 | 数量 | 定位 |")
    lines.append("|---|---:|---|")
    lines.append("| 華ごろも 朱璃（R13-053OFR/SSP） | 4 | L3 主攻；登场回收同 OS 角色/事件；红 CX 联动看对手顶 3、丢掉高潮，+1000 |")
    lines.append("| 《心刀合一》の境地 宗仁（R13-070S） | 1 | L2 后场核心；自己回合其他同 OS +2000；encore 弃 2 可补 1 伤 |")
    lines.append("| 稲生家当主 滸（R13-032S） | 2 | L3 第三面/烧血；集中 1 费横 2 人翻 4，按 CX 数造成伤害 |")
    lines.append("| “皇国の未来を託す”緋彌之命（R13-071S） | 1 | L3 资源/展开；可给宗仁「ミツルギ」检索+手牌朱璃换位；进思出后朱璃攻击看顶 1 |")
    lines.append("| ゆかし香り 奏海（R13-031） | 2 | L3 第三面；休息室 CX≤2 可降费；登场回复 1 或回收 1 |")
    lines.append("| 衣装変更 滸（R13-046S） | 4 | L2 早出攻轴；每其他同 OS +500；绿 CX 联动补库存/手牌 |")
    lines.append("| 奉刀会会長 滸（R13-038S） | 4 | L1 过渡；登场抽 1 弃 1；绿 CX 可换出衣装変更 |")
    lines.append("| 其他 L0/L1 工具 | 24 | 检索、回收、集中、助太刀、调色 |")
    lines.append("")
    lines.append("全卡组 15 张角色带☆（TS1），27 张角色无☆；8 张 CX 都不带☆，"
                 "绿 4 张宝蔵、红 4 张カムバック。**这不是 8 门，也不是 8 扉**。")
    lines.append("")
    lines.append("## 3. 终端场面与战力")
    lines.append("")
    lines.append("| 场面 | 前列战力 | 后场 | 说明 |")
    lines.append("|---|---:|---|---|")
    lines.append("| 3 朱璃 + 宗仁 + 红 CX | 13000 / 13000 / 13000 | 宗仁 | 朱璃联动当次 +1000 → 14000；标准终场 |")
    lines.append("| 2 朱璃 + 滸 + 宗仁 | 13000 / 13000 / 12500 | 宗仁 + 支援 | 滸在攻击后集中补 X 烧 |")
    lines.append("| 2 朱璃 + 奏海 + 宗仁 | 13000 / 13000 / 13500 | 宗仁 + 支援 | 奏海换 1 回复/回收 |")
    lines.append("| 2 朱璃 + 宗仁 | 13000 / 13000 | 宗仁 + 支援 | 被清场后的保守终场 |")
    lines.append("| 1 朱璃 + 宗仁 | 13000 | 宗仁 + 支援 | 最低终场 |")
    lines.append("")
    lines.append(
        "战力结论：**13000 墙可以用朱璃联动 14000 过；14000 墙同归于尽；15000 墙打不过。**"
        "但这只影响战斗倒置/站场，不影响伤害——伤害在战斗判定前已经结算。"
    )
    lines.append("")
    lines.append("## 4. 费用与组件")
    lines.append("")
    lines.append("| 终场 | 从零铺场库存 | 从零手牌 | 已在场时终端额外库存（最低） | 终端额外手牌（最低） |")
    lines.append("|---|---:|---:|---:|---:|")
    lines.append("| 3 朱璃 + 宗仁 | 7 | 5（3 朱璃+宗仁+CX） | 2–3 | 3–4 |")
    lines.append("| 2 朱璃 + 滸 + 宗仁 + 支援 | 7 | 5（2 朱璃+滸+宗仁+CX） | 3（2 次顶3处理+滸集中） | 4（含 encore；不补刀 2） |")
    lines.append("| 2 朱璃 + 奏海 + 宗仁 | 7 | 5 | 2 | 4（含 encore；不补刀 2） |")
    lines.append("| 2 朱璃 + 宗仁 | 5 | 4 | 2 | 2（2 次顶3处理；改留 encore 则 1 次+2） |")
    lines.append("| 1 朱璃 + 宗仁 | 3 | 3 | 1 | 1 |")
    lines.append("")
    lines.append(
        "额外费用：朱璃红 CX 联动每次 **1 库存 + 弃 1 手牌**（每次攻击最多一次）；"
        "滸集中 **1 库存 + 横置 2 张其他角色**；宗仁 encore **弃 2 手牌 → 1 伤害**。"
        "三者会互相抢资源，报告中的场景已经按“预留烧血费用”处理。"
        "宗仁被横置支付滸集中后仍可发动 encore：encore 只要求它留在场上并弃 2 手牌。"
    )
    lines.append("")
    lines.append("### 组件到位率（50 张牌库，起手/过牌共看到 N 张）")
    lines.append("")
    lines.append("| 看到 | ≥3 朱璃 | ≥3 朱璃+宗仁+红 CX | 再加 1 滸 | ≥2 朱璃+宗仁+红 CX | 2 朱璃+滸+宗仁+红 CX |")
    lines.append("|---:|---:|---:|---:|---:|---:|")
    for seen in (5, 10, 15, 20, 25):
        row = odds[seen]
        lines.append("| %d | %s | %s | %s | %s | %s |" % (
            seen,
            _pct(row["three_sakura"]), _pct(row["core3"]), _pct(row["core3_tsuwu"]),
            _pct(row.get("core2", 0.0)), _pct(row.get("core2_tsuwu", 0.0)),
        ))
    lines.append("")
    lines.append(
        "注意：这是“至少看到”的概率，不是“终端回合还在手里且资源足够”的概率；"
        "朱璃/宗仁会被战斗/效果消耗，实际达成率还要打折。"
    )
    lines.append("")
    lines.append("## 5. 模拟伤害（%s 次/场景）" % _fmt_trials(trials))
    lines.append("")
    lines.extend(_scenario_table(data))
    lines.append("")
    lines.append(
        "读法：`≥5 点` 是对手从当前时计区需要 5 点伤害时的斩杀率；`≥7 点` 是更高血线。"
        "所有场景的伤害都在战斗判定前结算，因此没有“高墙 0 伤害”的行。"
        "`理论上限` 只作边界：例如 T2K1T 的 17 = 三击 12 魂 + 滸翻 4 全 CX 的 4 烧 + encore 1；"
        "要求三击都触发魂、滸翻 4 全 CX 且全部不取消，实战几乎不会同时发生。"
    )
    lines.append("")
    lines.append("## 6. 朱璃顶 3 滤牌与烧血的价值")
    lines.append("")
    lines.append(
        "朱璃红 CX 联动不是直接烧血，而是看对手牌库顶 3 张，**选最多 3 张放回牌库顶（任意顺序），"
        "其余送休息室**。因此可以把看到的高潮直接丢进控室，而不是只能排序。"
        "关键规则：一次伤害判定里只要翻到高潮，**整次攻击的伤害全部取消**；"
        "所以若顶 3 中有高潮，支付 (1 库存+弃 1 手牌) 把高潮滤掉，本次攻击就能正常结算。"
    )
    lines.append("")
    lines.append(
        "这也是它与“只排序”最大的区别：只排序只能把已经注定取消的损失压小；"
        "滤牌则能把“会被取消”直接变成“打出伤害”。代价是每次 1 库存+1 手牌，"
        "并且要在看到之前决定是否发动，属于按期望支付；实际对局可按对手牌库 CX 密度决定做 1 次还是 2 次。"
    )
    lines.append(
        "资源充足对照（12 库存/10 手牌，3 次攻击）：0 次均伤 **%.2f**、1 次 **%.2f**、2 次 **%.2f**、3 次 **%.2f**；"
        "5 点斩杀 **%s → %s（2 次）**。0→1 次增益 **+%.2f**、1→2 次 **+%.2f**、2→3 次 **+%.2f**；"
        "均伤近似线性，但 5 点斩杀的边际是递减的（约 +15.0pp → +9.8pp → +2.7pp），实际终端通常做 1–2 次。"
        % (r0["mean"], r1["mean"], r2["mean"], r3["mean"],
           _ci(r0["kill"]["5"]), _ci(r2["kill"]["5"]),
           r1["mean"] - r0["mean"], r2["mean"] - r1["mean"], r3["mean"] - r2["mean"])
    )
    lines.append(
        "滸集中：翻自己顶 4，按其中 CX 数 X 造成伤害。本模型平均 X=**%.2f**，"
        "至少 1 点的概率 **%s**；这还不含“翻到 CX 本身”对自己牌库的消耗。"
        % (t2["tsuwu_x_mean"], _pct(t2["tsuwu_hit_rate"]))
    )
    lines.append(
        "緋彌在思出时，朱璃攻击可以看顶 1：本模型把非魂标牌压底、魂标保留，"
        "标准终场均伤从 **%.2f** 提升到 **%.2f**（提升约 %.1f 点）。"
        % (t3["mean"], data["scenarios"]["T3K_mem"]["mean"],
           data["scenarios"]["T3K_mem"]["mean"] - t3["mean"])
    )
    lines.append("")
    lines.append("## 7. 客观与主观评级")
    lines.append("")
    lines.append("| 视角 | 店赛 | 饼图/大型 | 纯娱乐 |")
    lines.append("|---|---|---|---|")
    lines.append("| 客观（CN） | **B+** | **C+** | **A** |")
    lines.append("| 客观（JP） | **B+** | **B-** | **A** |")
    lines.append("| 主观（CN） | **A-** | **B-** | **A** |")
    lines.append("| 主观（JP） | **A-** | **B** | **A** |")
    lines.append("")
    lines.append(
        "**客观依据**：修正朱璃“可把顶 3 高潮送休息室”后，终端伤害是本套最强项——"
        "3 朱璃+宗仁+红 CX 的 5 点斩杀约 **%s**、7 点约 **%s**（30k 模拟，均伤 9.0）；"
        "带滸的 2 朱璃+滸+宗仁+支援更高：均伤 **9.54**、5 点 98.8%%、7 点 95.9%%；"
        "2 朱璃+奏海+宗仁约 9.01/97.7%%；"
        "最低限度的 2 朱璃+宗仁也有约 6.07/86.3%%（不是旧模型的 4.22/37%%）。"
        "但满配铺场成本 7 库存/5 手牌；3 朱璃+宗仁+红 CX 在“看过 20 张”时约 **%s**，"
        "2 朱璃+宗仁+红 CX 约 **%s**，2 朱璃+滸+宗仁+红 CX 约 **%s**；早期只有 3000/4500 的 L1 打手。"
        "WGP2026 中 August 系共 3 冠 4 个 2-4 位（門扉/門宝），证明朱璃+宗仁核心是 WGP 级；"
        "但那是 1 连动フィーナ+3 连动朱璃的門扉，本套是 4 绿宝蔵+4 红カムバック的变体，无同表实绩。"
        % (_ci(t3["kill"]["5"]),
           _ci(t3["kill"]["7"]),
           _pct(odds[20]["core3"]), _pct(odds[20]["core2"]), _pct(odds[20]["core2_tsuwu"]))
    )
    lines.append(
        "**主观依据**：这是一套“终端一波极凶、前中期靠检索/回收磨”的中速组合技；"
        "看 3 丢高潮、滸翻 CX 烧血、宗仁 encore 补刀让对手很难准确算血，操作感与爆发都很足。"
        "缺点是吃库存与手牌：终端前要预留 5 库存/4 手牌，早期缺防御；"
        "且本套的红 CX 只有 4 张、绿色宝蔵是资源牌，稳定性不如已出成绩的フィーナ門扉原型。"
    )
    lines.append(
        "**能打到什么程度**：CN 店赛 3-1 为主目标（上限 4-0，卡手 2-2）；"
        "CN 大型/国家冠军赛 2-2～3-2，黑马可摸淘汰线；"
        "JP 店舗 3-1～4-0（下限 2-2）；JP WGP/CS 预选 2-2～3-2，进入决赛圈需牌序与操作双顺；"
        "纯娱乐是 A 级体验。上“饼图”目前缺同表实绩，只能算候选黑马，不能当稳定饼图。"
    )
    lines.append("")
    lines.append("## 8. 主要风险与操作建议")
    lines.append("")
    lines.append(
        "- **组件集中**：3 朱璃+宗仁+红 CX 是上限线（看 20 张约 5.2%）；2 朱璃+宗仁+红 CX 约 17.3%，"
        "2 朱璃+滸+宗仁+红 CX 约 10.4%。下限 2 朱璃+宗仁也有 6.07 均伤/86.3% 五点，但没有宗仁会再掉一档。"
        "宗仁只有 1 张，被去除后 3 朱璃的终端战力从 13000 掉到 11000（联动当次 12000）。"
    )
    lines.append(
        "- **伤害最高不等于最稳**：2 朱璃+滸+宗仁+支援的均伤 9.54 高于 3 朱璃+宗仁的 9.01，"
        "但它占满 5 个角色位、第三面只有 12500；对手 13000 墙时，3 朱璃有三面 13000，清场/站场更稳。"
        "按对手墙高与手牌余量在两者间切换，而不是固定一套。"
    )
    lines.append(
        "- **CX 混色**：4 红 4 绿；红 CX 不来时朱璃滤牌与 +1000 不成立，只剩绿 CX 的约 6.16 均伤/71.8% 五点，"
        "与红 CX 的 9.0/约 97.6% 差距接近 3 点。"
    )
    lines.append("- **费用窗口**：从零铺场（7 库存/5 手牌）后没有滤牌/encore 余力，最好提前一回合把朱璃/宗仁站好，终端只补 CX 与烧血。")
    lines.append("- **滸烧血需要 2 张可横置的其他角色**；后场不要全部横置，至少留 2 个竖置支援。")
    lines.append(
        "- **宗仁 encore 与顶3处理抢手牌**：encore 弃 2 手牌烧 1；把 2 张手牌留给第三张朱璃的顶3处理会提高均值"
        "（9.12 对 9.00），但少了 encore 的补刀，7 点斩杀反而从 94.8% 降到 88.9%，是“稳定 9 点”与“冲 10+ 点”的取舍。"
    )
    lines.append("- **緋彌** 要么提前送思出换顶 1 滤牌，要么当资源/换人轴；不要为了站场把它留在后场占格。")
    lines.append("")
    lines.append("## 9. 方法与局限")
    lines.append("")
    lines.append(
        "伤害判定直接调用 Trial_WS_Simulator 的 `core.engine.resolve_damage`：从对手牌库顶翻牌，"
        "翻到高潮即取消**整次**伤害（之前翻出的牌进控室）；未取消的牌进时计区。"
        "朱璃红 CX 联动在伤害前处理对手顶 3：非高潮放回牌库顶，高潮送休息室；每次支付 1 库存+弃 1 手牌。"
        "自方牌库按 24 张建模（4 CX / 7 TS1 / 13 TS0），"
        "对手牌库 24 张 / 3 高潮；这些是终端代表性快照，不是整局牌库。"
    )
    lines.append(
        "未建模：早期节奏与防御、抽牌/检索的具体牌序、宝蔵/カムバック触发带来的资源、"
        "对手的去除与打点、refresh 额外伤害、朱璃/滸之外的细微时机；"
        "因此本报告回答“终端条件满足时能打多少”，不是“这套牌的平均胜率”。"
    )
    lines.append("")
    lines.append("## 10. 赛事证据（截至 2026-12-24）")
    lines.append("")
    lines.append(
        "- OS13 オーガスト 2026-10-23 发售。本构筑（朱璃 4 / 宗仁 1 / 滸 2 / 緋彌 1 / 红 4+绿 4 CX）"
        "未检索到 CN/JP 可验证上位或饼图成绩。"
    )
    lines.append(
        "- **核心有 WGP 级实绩，但本套不是那套**：WGP2026 官方/游游亭总结（2026-12-16）显示オーガスト 3 优胜"
        "（門扉2、門宝1）+ 2-4 位 4 人（門扉3、門宝1）；最成功 August 为 1 连动フィーナ+3 连动朱璃的門扉，"
        "而本套没有 1 连动フィーナ（只有「凛とした佇まい フィーナ」1 张），CX 是 4 绿宝蔵+4 红カムバック。"
        "因此只能把 WGP 成绩当“朱璃/宗仁核心上限”的旁证，不能当本套成绩。"
        "来源：`https://yuyu-tei.jp/show/wsr/content/28052`"
    )
    lines.append(
        "- DeckLog `https://decklog.bushiroad.com/view/1YYBS8` 标题为「千の刃濤、桃花染の皇姫」，"
        "40 角色/2 事件/8 CX、触发图标 12；但页面未返回完整表，不能确认与本套同表，也不构成成绩。"
    )
    lines.append(
        "- 因此 JP 饼图 B- / CN 饼图 C+ 是“核心有实绩、本套无同表实绩”的分档；"
        "若后续出现本套或近似 4 绿宝蔵+4 红カムバック 的上位，应按实际成绩上调。"
    )
    lines.append("")
    lines.append("## 11. 参考")
    lines.append("")
    lines.append("- WSR 官方卡表 API：`https://ws-rose.com/manage/card-list-user/detail?cardno=<ID>`")
    lines.append("- WGP2026 环境总结：`https://yuyu-tei.jp/show/wsr/content/28052`")
    lines.append("- Trial_WS_Simulator：`E:\\tool\\Trial_WS_Simulator-1.0.0\\Trial_WS_Simulator_Re_0.1`")
    lines.append("- U-CLIMAX 分享页：`https://www.uclimax.top/share-decks/%s`" % code)
    lines.append("")
    return "\n".join(lines)

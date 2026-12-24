#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OS14 ぱれっと / 桜乃 gate-combo terminal profile.

This is the second built-in profile for ws-terminal-sim.  It models the
"8門 / 桜乃" axis rather than the four-colour こなみ axis:

  * 3 front attackers (兄妹から恋人へ 桜乃 / ティッシュ配りのバイト みう)
  * まだ色の決まってない二人 in the climax zone (blue gate, +1000/+1)
  * 桜乃's on-play stand text: after she reverses a battle opponent, mill 1;
    if the milled card has a soul icon, stand her once.
  * 桜乃's CX combo: on attack, deal 1 damage; if this is the 4th attack of
    the turn, deal 2 instead.
  * 新吾's climax-phase +1000 (0/1/2 copies) and 愛理 R14-005's CX-entry
    +500 (0/1 copy).  Both are optional terminal supports, not assumed to be
    free.

The simulation is deliberately explicit about what it does NOT model:
early-game search, 新吾's stock->hand swap, gate/salvage trigger recursion,
the event's top-7 search, defensive assists, and the opponent's own plan.
It is a terminal-turn floor/ceiling model, not a full-game win-rate model.

Only the Python standard library is used; core.engine.resolve_damage is used
for the opponent's damage checks, exactly like terminal_core.py.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import terminal_core as tc

PROFILE_ID = "os14_palette_sakura_gate"


@dataclass
class SakuraScenario:
    key: str
    label: str
    # front attackers: (kind, power, soul, can_stand, new_this_turn)
    front: List[Tuple[str, int, int, bool, bool]]
    fields: List[Tuple[str, List[int]]]
    stock_cost: int
    hand_cost: int
    gate: bool = True
    note: str = ""
    back_same_os: int = 0  # 后列同 OS 角色数：新吾（R14-076）每张算 1


def _sakura(power: int, soul: int = 3, can_stand: bool = True, new: bool = True) -> Tuple[str, int, int, bool, bool]:
    return ("sakura", power, soul, can_stand, new)


def _miu(power: int, soul: int = 3, new: bool = True) -> Tuple[str, int, int, bool, bool]:
    return ("miu", power, soul, False, new)


def _fields() -> List[Tuple[str, List[int]]]:
    return [
        ("empty", [0, 0, 0]),
        ("w10", [10000, 10000, 10000]),
        ("w11", [11000, 11000, 11000]),
        ("w12", [12000, 12000, 12000]),
        ("w13", [13000, 13000, 13000]),
        ("w14", [14000, 14000, 14000]),
        ("mix14_10", [14000, 10000, 10000]),
        ("mix14_11", [14000, 11000, 11000]),
        ("mix14_12", [14000, 12000, 12000]),
        ("mix13_11", [13000, 11000, 11000]),
    ]


def scenarios() -> List[SakuraScenario]:
    """Headline terminal configurations and the fields that matter for them."""
    f = dict(_fields())
    return [
        SakuraScenario(
            "N3S0",
            "3×桜乃全为新登场 · 无新吾（11500/11500/11500）",
            [_sakura(11500), _sakura(11500), _sakura(11500)],
            [(k, f[k]) for k in ("empty", "w10", "w11", "w12", "w13", "w14", "mix14_10", "mix14_12")],
            stock_cost=6,
            hand_cost=4,
            note="从零铺 3 桜乃 + 门扉 CX；6 库存、4 手牌（3 桜乃 + CX）",
        ),
        SakuraScenario(
            "N3S1",
            "3×桜乃全为新登场 · 1 新吾（12500/11500/11500）",
            [_sakura(12500), _sakura(11500), _sakura(11500)],
            [(k, f[k]) for k in ("w12", "w13", "w14", "mix14_11", "mix14_12")],
            stock_cost=6,
            hand_cost=5,
            note="3 桜乃 + 门扉 CX + 新吾；6 库存、5 手牌",
            back_same_os=1,
        ),
        SakuraScenario(
            "N3S2",
            "3×桜乃 · 2 新吾（12500/12500/11500）",
            [_sakura(12500), _sakura(12500), _sakura(11500)],
            [(k, f[k]) for k in ("w12", "w13", "w14", "mix14_12")],
            stock_cost=6,
            hand_cost=6,
            note="3 桜乃 + 门扉 CX + 2 新吾（后列 2 格满）；6 库存、6 手牌；12500 可过 12000 两面，仍过不了 13000 墙",
            back_same_os=2,
        ),
        SakuraScenario(
            "M2S1",
            "2×桜乃(新) + みう · 1 新吾（12500/11500 + 11000）",
            [_sakura(12500), _sakura(11500), _miu(11000)],
            [(k, f[k]) for k in ("w11", "w12", "w13", "w14", "mix14_11")],
            stock_cost=6,
            hand_cost=5,
            note="2 桜乃 + みう + 门扉 + 新吾；6 库存（みう经验成立时 5）",
            back_same_os=1,
        ),
        SakuraScenario(
            "O2S1",
            "半场：2 旧桜乃 + 1 新桜乃 · 1 新吾",
            [_sakura(12500, new=True), _sakura(11500, can_stand=False, new=False), _sakura(11500, can_stand=False, new=False)],
            [(k, f[k]) for k in ("w12", "w13", "w14", "mix14_11")],
            stock_cost=2,
            hand_cost=3,
            note="旧桜乃不能站；本回合只拍 1 张新桜乃，2 库存 + 3 手牌；先前已投入 4 库存",
            back_same_os=1,
        ),
        SakuraScenario(
            "M1S1O1",
            "半场：旧桜乃 + 旧みう + 新桜乃 · 1 新吾",
            [_sakura(12500), _sakura(11500, can_stand=False, new=False), _miu(11000)],
            [(k, f[k]) for k in ("w11", "w12", "w13", "w14", "mix14_11")],
            stock_cost=2,
            hand_cost=3,
            note="旧桜乃 + みう已站，补 1 张新桜乃；2 库存 + 3 手牌",
            back_same_os=1,
        ),
        SakuraScenario(
            "S1M2",
            "1 新桜乃 + 2 みう · 1 新吾",
            [_sakura(12500), _miu(11000), _miu(11000)],
            [(k, f[k]) for k in ("w11", "w12", "w14", "mix14_11")],
            stock_cost=6,
            hand_cost=5,
            note="从零、1 桜乃 + 2 みう；6 库存（双经验成立时 4）",
            back_same_os=1,
        ),
        SakuraScenario(
            "N3S0_nogate",
            "3×桜乃 · 无门扉，改用红 CX R14-070（+1000/+1，无烧血）",
            [_sakura(11500, soul=3), _sakura(11500, soul=3), _sakura(11500, soul=3)],
            [(k, f[k]) for k in ("w10", "w11", "w12", "w14")],
            stock_cost=6,
            hand_cost=4,
            gate=False,
            note="高潮区不是「まだ色の決まってない二人」，而是红 CX R14-070：仍 +1000/+1，但无烧血/无第4击加成",
        ),
    ]


def _own_draw(
    rng: random.Random,
    deck: List[int],
    waiting: List[int],
) -> Optional[int]:
    if not deck:
        if not waiting:
            return None
        deck.extend(waiting)
        waiting.clear()
        rng.shuffle(deck)
    if not deck:
        return None
    return deck.pop()


def _simulate_trial(
    rng: random.Random,
    engine: Any,
    sc: SakuraScenario,
    opp_lib: int = 24,
    opp_cx: int = 3,
    own_lib: int = 24,
    own_gate: int = 2,
    own_salvage: int = 2,
    own_ts1: int = 6,
) -> Dict[str, Any]:
    """One terminal turn under the profile assumptions."""
    own_ts0 = own_lib - own_gate - own_salvage - own_ts1
    if own_ts0 < 0:
        raise ValueError("own deck counts invalid")
    # 1 = trigger marker has a soul icon (TS1 character or soul/gate CX);
    # 0 = no soul icon (TS0 character/event or the red salvage CX).
    # The red salvage CX has trigger_soul_count=0; the blue gate CX has
    # trigger_soul_count=1 (soul + gate).  A soul-icon climax milled by
    # 桜乃's stand effect *does* satisfy "trigger marker has a soul icon".
    own_deck: List[int] = [1] * (own_ts1 + own_gate) + [0] * (own_ts0 + own_salvage)
    rng.shuffle(own_deck)
    own_waiting: List[int] = []

    opp_deck: List[str] = ["高潮"] * opp_cx + ["普通"] * (opp_lib - opp_cx)
    rng.shuffle(opp_deck)
    opp_control: List[str] = []
    opp_clock: List[str] = []
    total = 0
    refresh_damage = 0
    burn_damage = 0
    attack_damage = 0
    self_loss = False

    def opp_stabilize() -> bool:
        nonlocal total, refresh_damage
        if not opp_deck and opp_control:
            opp_deck.extend(opp_control)
            opp_control.clear()
            rng.shuffle(opp_deck)
            top = opp_deck.pop()
            opp_clock.append(top)
            total += 1
            refresh_damage += 1
        if len(opp_clock) >= 7:
            opp_clock.clear()
        return not opp_deck and not opp_control

    def opp_damage(amount: int, kind: str) -> None:
        nonlocal total, burn_damage, attack_damage
        before_refresh = refresh_damage
        added, _cancelled, _over, _position = engine.resolve_damage(
            opp_deck, opp_control, opp_clock, amount, opp_stabilize
        )
        total += added
        refresh_here = refresh_damage - before_refresh
        if kind == "burn":
            burn_damage += added + refresh_here
        else:
            attack_damage += added + refresh_here

    def trigger_soul() -> int:
        nonlocal self_loss
        card = _own_draw(rng, own_deck, own_waiting)
        if card is None:
            self_loss = True
            return 0
        own_waiting.append(card)
        return 1 if card == 1 else 0

    def stand_mill() -> bool:
        """Mill 1; stand only if the card has a soul icon (type 1)."""
        nonlocal self_loss
        card = _own_draw(rng, own_deck, own_waiting)
        if card is None:
            self_loss = True
            return False
        own_waiting.append(card)
        return card == 1

    lanes: List[int] = list(sc.field) if hasattr(sc, "field") else []
    # SakuraScenario stores field separately in the public suite; keep this
    # helper usable for a single field as well.
    if not lanes:
        lanes = [0, 0, 0]

    # Ordered attack queue: みう first (so the 4th attack is a 桜乃 whenever
    # possible), then new 桜乃 by descending power, then old 桜乃.
    miu = [a for a in sc.front if a[0] == "miu"]
    new_sak = sorted([a for a in sc.front if a[0] == "sakura" and a[4]], key=lambda a: -a[1])
    old_sak = [a for a in sc.front if a[0] == "sakura" and not a[4]]
    ordered = miu + new_sak + old_sak
    queue: List[Dict[str, Any]] = [
        {"uid": uid, "kind": a[0], "power": a[1], "soul": a[2], "can_stand": a[3] and a[0] == "sakura",
         "second": False, "stood_used": False}
        for uid, a in enumerate(ordered)
    ]
    # 所有前列角色都是同 OS；倒置的会离场，不再能充当“其他同 OS 角色”。
    front_alive: set = set(range(len(ordered)))
    back_same_os = int(getattr(sc, "back_same_os", 0))

    attack_count = 0
    attack_attempts = 0
    attack_hits = 0
    burn_attempts = 0
    burn_hits = 0
    stand_attempts = 0
    stand_success = 0
    fourth_burn = 0

    def remaining_new_sakura(i: int) -> int:
        n = 0
        for q in queue[i + 1:]:
            if (q["kind"] == "sakura" and q["can_stand"] and
                    not q["second"] and not q["stood_used"]):
                n += 1
        return n

    def choose_lane(attacker: Dict[str, Any], i: int) -> int:
        empties = [j for j, p in enumerate(lanes) if p == 0]
        beatable = [j for j, p in enumerate(lanes) if p > 0 and attacker["power"] > p]
        if attacker["kind"] == "sakura" and not attacker["second"] and attacker["can_stand"] and not attacker["stood_used"]:
            if beatable:
                return max(beatable, key=lambda j: lanes[j])
            if empties:
                return empties[0]
            return min(range(3), key=lambda j: lanes[j])

        # みう / old 桜乃 / already-stood 桜乃: don't consume a low lane that a
        # not-yet-attacked new 桜乃 still needs to trigger her stand.
        need = remaining_new_sakura(i)
        if empties:
            return empties[0]
        if beatable:
            if len(beatable) > need:
                return max(beatable, key=lambda j: lanes[j])
            # Not enough low lanes to spare: attack a high lane and keep the
            # low one for a stand-capable 桜乃.
            high = [j for j, p in enumerate(lanes) if p > 0 and attacker["power"] <= p]
            if high:
                return min(high, key=lambda j: lanes[j])
            return min(beatable, key=lambda j: lanes[j])
        return min(range(3), key=lambda j: lanes[j])

    i = 0
    while i < len(queue):
        if self_loss:
            break
        attacker = queue[i]
        attack_count += 1
        attack_attempts += 1
        is_sakura = attacker["kind"] == "sakura"
        has_other_same_os = (len(front_alive - {attacker["uid"]}) + back_same_os) > 0
        if sc.gate and is_sakura and has_other_same_os:
            dmg = 1 + (1 if attack_count == 4 else 0)
            if attack_count == 4:
                fourth_burn += 1
            burn_attempts += 1
            before = burn_damage
            opp_damage(dmg, "burn")
            if burn_damage > before:
                burn_hits += 1
            if self_loss:
                break

        soul = attacker["soul"] + trigger_soul()
        if self_loss:
            break

        target = choose_lane(attacker, i)
        lane_power = lanes[target]

        # WS damage is dealt in the damage step, BEFORE the battle power
        # comparison.  An attacker that is about to be reversed by a bigger
        # wall still deals its full soul damage.
        attack_hits += 1
        opp_damage(max(0, soul), "attack")
        if self_loss:
            break

        if lane_power == 0:
            # Direct attack at an empty lane: no battle opponent, no stand.
            pass
        elif attacker["power"] > lane_power:
            lanes[target] = 0
            if is_sakura and attacker["can_stand"] and not attacker["second"] and not attacker["stood_used"]:
                attacker["stood_used"] = True
                stand_attempts += 1
                if stand_mill():
                    stand_success += 1
                    second = dict(attacker)
                    second["second"] = True
                    second["can_stand"] = False
                    queue.insert(i + 1, second)
        elif attacker["power"] == lane_power:
            # Official WS rule: equal power reverses BOTH characters.  The
            # lane is cleared.  For a new 桜乃 the battle opponent WAS
            # reversed, so her "battle opponent reversed" trigger still
            # activates: mill for a soul icon and stand her if it hits.
            # If the mill misses, she is reversed and leaves the stage.
            lanes[target] = 0
            if is_sakura and attacker["can_stand"] and not attacker["second"] and not attacker["stood_used"]:
                attacker["stood_used"] = True
                stand_attempts += 1
                if stand_mill():
                    stand_success += 1
                    second = dict(attacker)
                    second["second"] = True
                    second["can_stand"] = False
                    queue.insert(i + 1, second)
                elif attacker["uid"] in front_alive:
                    front_alive.discard(attacker["uid"])
            elif attacker["uid"] in front_alive:
                front_alive.discard(attacker["uid"])
        else:
            # Attacker is reversed and leaves the stage: no stand, and it can
            # no longer be the "other same-OS character" for later attacks.
            if attacker["uid"] in front_alive:
                front_alive.discard(attacker["uid"])
        i += 1

    return {
        "total": total,
        "burn": burn_damage,
        "attack": attack_damage,
        "refresh": refresh_damage,
        "attacks": attack_attempts,
        "hits": attack_hits,
        "burns": burn_attempts,
        "burn_hits": burn_hits,
        "stands": stand_attempts,
        "stand_success": stand_success,
        "fourth_burn": fourth_burn,
        "self_loss": self_loss,
    }


def _run_one(
    engine: Any,
    sim_stats: Any,
    sc: SakuraScenario,
    field_name: str,
    field: List[int],
    trials: int,
    seed: int,
    opp_lib: int = 24,
    opp_cx: int = 3,
    own_ts1: int = 6,
    own_gate: int = 2,
    own_salvage: int = 2,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    totals: List[int] = []
    burns: List[int] = []
    attacks: List[int] = []
    stands: List[int] = []
    attack_counts: List[int] = []
    self_losses = 0
    burn_hits = 0
    attack_hits = 0
    fourth = 0
    for _ in range(trials):
        sc2 = SakuraScenario(sc.key, sc.label, sc.front, [(field_name, field)], sc.stock_cost, sc.hand_cost, sc.gate, sc.note, sc.back_same_os)
        sc2.field = field  # type: ignore[attr-defined]
        r = _simulate_trial(
            rng, engine, sc2,
            opp_lib=opp_lib, opp_cx=opp_cx, own_ts1=own_ts1,
            own_gate=own_gate, own_salvage=own_salvage,
        )
        totals.append(r["total"])
        burns.append(r["burn"])
        attacks.append(r["attack"])
        stands.append(r["stand_success"])
        attack_counts.append(r["attacks"])
        burn_hits += r["burn_hits"]
        attack_hits += r["hits"]
        fourth += r["fourth_burn"]
        self_losses += 1 if r["self_loss"] else 0
    totals.sort()
    mean = sum(totals) / trials
    var = sum((v - mean) ** 2 for v in totals) / max(1, trials - 1)
    kill: Dict[str, Any] = {}
    for L in range(1, 8):
        c = sum(1 for v in totals if v >= L)
        lo, hi = tc._wilson_from_stats(sim_stats, c, trials) if hasattr(tc, "_wilson_from_stats") else (
            100.0 * (c / trials), 100.0 * (c / trials)
        )
        kill[str(L)] = {"p": round(c / trials, 5), "ci95": [lo, hi], "successes": c}
    return {
        "scenario": sc.key,
        "label": sc.label,
        "field": field_name,
        "field_powers": field,
        "gate": sc.gate,
        "stock_cost": sc.stock_cost,
        "hand_cost": sc.hand_cost,
        "back_same_os": sc.back_same_os,
        "note": sc.note,
        "trials": trials,
        "mean": round(mean, 3),
        "sd": round(math.sqrt(var), 3),
        "median": tc.quantile(totals, 0.5),
        "p25": tc.quantile(totals, 0.25),
        "p75": tc.quantile(totals, 0.75),
        "p90": tc.quantile(totals, 0.9),
        "p95": tc.quantile(totals, 0.95),
        "max": max(totals) if totals else 0,
        "p0": round(totals.count(0) / trials, 5),
        "mean_burn": round(sum(burns) / trials, 3),
        "mean_attack": round(sum(attacks) / trials, 3),
        "avg_attack_count": round(sum(attack_counts) / trials, 3),
        "avg_stands": round(sum(stands) / trials, 3),
        "burn_hit_rate": round(burn_hits / max(1, trials), 4),
        "attack_hit_rate": round(attack_hits / max(1, trials), 4),
        "fourth_attack_rate": round(fourth / trials, 4),
        "self_loss_rate": round(self_losses / trials, 6),
        "kill": kill,
    }


def _group_odds(groups: Dict[str, int], thresholds: Dict[str, int], seen: int, deck: int = 50) -> float:
    """Exact multivariate hypergeometric probability (small group count)."""
    names = list(groups)
    denom = math.comb(deck, seen)
    other = deck - sum(groups.values())
    ways = 0
    def rec(idx: int, left: int, prod: int) -> None:
        nonlocal ways
        if idx == len(names):
            # The remaining cards are the "other" bucket; without this term
            # the probability is zero whenever seen > sum(groups).
            ways += prod * math.comb(other, left)
            return
        name = names[idx]
        cnt = groups[name]
        need = thresholds.get(name, 0)
        for k in range(need, min(cnt, left) + 1):
            rec(idx + 1, left - k, prod * math.comb(cnt, k))
    rec(0, seen, 1)
    return ways / denom if denom else 0.0


def _p_at_least(group: int, seen: int, deck: int = 50, need: int = 1) -> float:
    denom = math.comb(deck, seen)
    return sum(math.comb(group, k) * math.comb(deck - group, seen - k) for k in range(need, min(group, seen) + 1)) / denom


def run_suite(
    engine: Any,
    sim_stats: Any,
    trials: int = 12000,
    seed: int = 20261223,
    workers: Optional[int] = None,
) -> Dict[str, Any]:
    scs = scenarios()
    jobs: List[Tuple[Any, Tuple[Any, ...], Dict[str, Any]]] = []
    for sc in scs:
        for field_name, field in sc.fields:
            jobs.append((_run_one, (sc, field_name, field, trials, seed + 1009 * len(jobs)), {}))
    main_count = len(jobs)

    # Sensitivities on the 3-sakura / 1-shin / 12000-wall baseline.
    base = next(x for x in scs if x.key == "N3S1")
    sens_specs: List[Tuple[Tuple[Any, ...], Dict[str, Any], str]] = []
    for opp_cx in (0, 2, 4):
        sens_specs.append((
            (base, f"opp_cx{opp_cx}", [12000, 12000, 12000], trials // 2, seed + 7001 + opp_cx),
            {"opp_cx": opp_cx},
            f"对手牌库 24 张 / {opp_cx} 高潮",
        ))
    for own_ts1 in (5, 7):
        sens_specs.append((
            (base, f"own_ts1{own_ts1}", [12000, 12000, 12000], trials // 2, seed + 7101 + own_ts1),
            {"own_ts1": own_ts1},
            f"自方终端牌库 24 张 / {own_ts1} 张角色 TS1（另 2 张门扉 CX）",
        ))
    sens_specs.append((
        (base, "opp32_cx4", [12000, 12000, 12000], trials // 2, seed + 7201),
        {"opp_lib": 32, "opp_cx": 4},
        "对手牌库 32 张 / 4 高潮",
    ))
    for args, kwargs, _label in sens_specs:
        jobs.append((_run_one, args, kwargs))

    outputs = tc.run_jobs(engine, sim_stats, jobs, workers)
    results: List[Dict[str, Any]] = outputs[:main_count]
    sens: List[Dict[str, Any]] = []
    for rec, (_args, _kwargs, label) in zip(outputs[main_count:], sens_specs):
        rec["sensitivity"] = label
        sens.append(rec)

    groups = {"sakura_l3": 4, "gate_cx": 4, "shin": 4, "miu_l3": 3, "red_cx": 4}
    odds = {}
    for seen in (5, 10, 15, 20, 25):
        odds[str(seen)] = {
            "at_least_one_each": round(_group_odds(groups, {k: 1 for k in groups}, seen), 5),
            "core3": round(_group_odds({"sakura_l3": 4, "gate_cx": 4, "shin": 4}, {"sakura_l3": 3, "gate_cx": 1, "shin": 1}, seen), 5),
            "core2": round(_group_odds({"sakura_l3": 4, "gate_cx": 4, "shin": 4}, {"sakura_l3": 2, "gate_cx": 1, "shin": 1}, seen), 5),
            "core1": round(_group_odds({"sakura_l3": 4, "gate_cx": 4, "shin": 4}, {"sakura_l3": 1, "gate_cx": 1, "shin": 1}, seen), 5),
            "sakura_ge2": round(_p_at_least(4, seen, need=2), 5),
            "sakura_ge3": round(_p_at_least(4, seen, need=3), 5),
            "gate_ge1": round(_p_at_least(4, seen, need=1), 5),
            "shin_ge1": round(_p_at_least(4, seen, need=1), 5),
            "miu_ge1": round(_p_at_least(3, seen, need=1), 5),
        }
    return {
        "profile": PROFILE_ID,
        "trials": trials,
        "results": results,
        "sensitivity": sens,
        "odds": odds,
        "assumptions": {
            "own_lib": 24,
            "own_gate": 2,
            "own_salvage": 2,
            "own_ts1": 6,
            "opp_lib": 24,
            "opp_cx": 3,
            "gate": "まだ色の決まってない二人 在 CX 区",
            "note": "终端牌库 24 张按比例折成：6 张带魂标角色（全卡组 12 张 TS1 角色）+2 张蓝色门扉 CX（魂+门）+2 张红色回收 CX（无魂）+14 张无魂标角色/事件；门扉 CX 也有魂图标，所以站起/触发魂概率按 (6+2)/24，而不是 6/24。",
        },
    }


def _fmt_pct(x: float) -> str:
    return f"{100.0 * x:.1f}%"


def render_report(summary: Dict[str, Any], meta: Dict[str, Any], data: Dict[str, Any]) -> str:
    deck_name = summary.get("deckName") or "门库纯白"
    code = summary.get("code") or ""
    results = data["results"]
    by = {(r["scenario"], r["field"]): r for r in results}

    lines: List[str] = []
    lines.append(f"# 终端伤害与赛事评价报告：{deck_name}（{code}）")
    lines.append("")
    lines.append("> 模式：**OS14 ぱれっと / 桜乃门扉组合精确模型（第二 profile）**｜"
                 f"主场景每格 {data['trials']:,} 次（敏感度每格 {data['trials'] // 2:,} 次）｜"
                 "自方终端牌库 24 张（8 张带魂标 = 6 角色 + 2 门扉 CX）｜对手 24 张/3 高潮")
    lines.append("")
    lines.append("## 0. 结论摘要")
    lines.append("")
    lines.append("这套牌的主终端不是四色こなみ，而是 **3 面『兄妹から恋人へ 桜乃』+ 蓝色门扉高潮**：")
    lines.append("每次桜乃攻击有 CX 联动 1 点烧血；若当回合是第 4 次攻击则改为 2 点。"
                 "桜乃在本回合从手牌登场、且战斗对手被倒置时，磨 1 张；磨到带魂图标（TS1）就竖置，"
                 "可再攻击一次。因此上限来自“多次站起 + 第 4 击 2 烧”，而不是高战力硬破墙。")
    lines.append("")
    lines.append("**核心结论：**")
    lines.append("")
    lines.append("- **先记住 WS 的伤害时点**：伤害步骤在战斗力量比较之前；攻击方就算随后被更大的墙倒置，也已结算全部魂伤害。"
                 "所以“打不过墙”并不等于“这次攻击 0 伤害”：墙只决定攻击者是否倒置、能否站起、该列是否清空和后续还能打几次。")
    lines.append("- 合法 5 人场里，能击破的墙最高是 **12999**：3 桜乃 +1 新吾 +1 愛理把两个 buff 叠在同一列可到 13000；"
                 "**打不过 13000 及以上的墙**（13000 对 13000 为同战力，双方同时倒置；14000 则攻击方倒置）。"
                 "裸 3 桜乃 11500 只能压过 ≤11499 的墙（如 11000）；3 桜乃 +1 新吾 为 12500/11500/11500（压 1 面 12000）；"
                 "3 桜乃 +2 新吾 为 12500/12500/11500（压 2 面 12000）。"
                 "边角：3 桜乃 +1 新吾 +1 愛理叠到 13000 时与 13000 墙打平，双方倒置仍可触发新桜乃的站起判定；对 14000 无效，未单列情景。")
    lines.append("- **高墙下的实际终端**：3 面 13000/14000 墙时，裸 3 桜乃三面都会倒、不能站起，但仍各结算 3 魂攻击伤害，"
                 "平均约 7.93 点、5 点斩杀约 95.8～95.9%；有 1 张新吾（或其他同 OS 后场）时烧血从 2 点变 3 点，平均约 8.8、5 点约 98%。"
                 "这里没有“攻击伤害归零”，墙带来的损失是**不能站起/不能反复站场**，不是基础三击不打伤害。")
    lines.append("- **烧血不看战力**：只要门扉 CX 在区、桜乃攻击，就至少 1 点；若当回合是第 4 次攻击则改为 2 点。"
                 "有 10000～11000 边路（或 12000 且你有新吾/同 OS 后场）时可靠“打能压过的边路→站起→再打”滚雪球；"
                 "若三面 12000 且无新吾，三张都不能站，三击仍结算但只靠前两张的 2 点烧血；"
                 "若高潮区不是门扉而是红 CX，则没有烧血，只剩攻击魂。")
    lines.append("- 站起是 **概率事件**：终端牌库带魂标共约 8/24（33.3%；6 张 TS1 角色 + 2 张门扉 CX，门扉 CX 本身也有魂图标），"
                 "3 张全部站起约 3%（按 8/24 无放回约 2.8%）；这是本套与四色こなみ最大的稳定性差距。"
                 "同战力时对手也倒置，因此“此卡的战斗对手倒置时”仍会触发站起判定（同战力本身仍不算压过墙）。")
    lines.append("")
    lines.append("## 1. 卡组识别与构成")
    lines.append("")
    lines.append(f"- 卡组名：**{deck_name}**；分享码：`{code}`；总张数 **{summary.get('totalCards')}**"
                 f"（角色 {summary.get('characters')} / 事件 {summary.get('events')} / 高潮 {summary.get('climaxes')}）")
    lines.append(f"- 系列：`{summary.get('seriesId')}`；颜色："
                 + "，".join(f"{k} {v}" for k, v in (summary.get("colors") or {}).items()))
    lines.append("- 等级曲线：" + "，".join(f"{'CX' if k in ('-', 'CX') else 'L' + str(k)} {v}" for k, v in (summary.get("levels") or {}).items()))
    lines.append("")
    lines.append("| 张数 | 卡号 | 名称 | 等级 | 战力 | 魂 | 费用 | 颜色 | 终端作用 |")
    lines.append("|---:|---|---|---:|---:|---:|---:|---|---|")
    role = {
        "R14-075": "主终端：门扉 CX 联动 1/2 烧 + 站起",
        "R14-044": "副打手/经验降费；全体同 OS 时 10000→11000",
        "R14-076": "后场：高潮阶段 +1000；从库存换桜乃上手",
        "R14-098": "门扉 CX：全体 +1000/+1，触发回高潮",
        "R14-070": "红色 1 连动 CX：+1000/+1，触发回角色",
        "R14-005": "后场黄色：CX 入场给 1 人 +500",
        "R14-097": "事件：看顶 7 找同 OS；思出后给名字卡 LINK",
        "R14-080": "L2：可无视颜色；对手库存重置/时计警铃",
        "R14-043": "L1 连动：6000 打手 + 取消时清时计",
        "R14-058": "L1 5000；倒置时把顶牌进库存（补费）",
    }
    for c in summary.get("cards", []):
        cid = c["id"]
        d = meta.get(cid, {})
        lines.append(
            f"| {c.get('quantity')} | `{cid}` | {d.get('name','?')} | {d.get('level','-')} | "
            f"{d.get('power','-')} | {d.get('soul','-')} | {d.get('cost','-')} | {d.get('color','-')} | "
            f"{role.get(cid.split('/')[-1], '')} |"
        )
    lines.append("")
    lines.append("## 2. 终场形态与费用")
    lines.append("")
    lines.append("### 2.1 主终场：3 面桜乃 + 门扉")
    lines.append("")
    lines.append("```text")
    lines.append("前列：桜乃 L3（R14-075）｜桜乃 L3｜桜乃 L3")
    lines.append("后列（2 格）：新吾 L0（R14-076）×1 或 ×2；若要放愛理 R14-005，只能与新吾各 1 张（后列满，不能再放第 2 新吾）")
    lines.append("高潮区：まだ色の決まってない二人（R14-098，蓝门扉）")
    lines.append("```")
    lines.append("")
    lines.append("| 终场 | 本回合库存 | 本回合手牌 | 战力（含 CX） | 说明 |")
    lines.append("|---|---:|---:|---|---|")
    lines.append("| 3 桜乃（全为新登场），无新吾 | 6 | 4（3 桜乃+门扉） | 11500×3 | 最便宜的上限线；6 库存从零铺 |")
    lines.append("| 3 桜乃 + 1 新吾 | 6 | 5（+新吾） | 12500/11500/11500 | 1 张能过 12000 墙 |")
    lines.append("| 3 桜乃 + 2 新吾 | 6 | 6（+2 新吾） | 12500/12500/11500 | 后列 2 格满；2 面能过 12000 墙，仍过不了 13000 墙 |")
    lines.append("| 半场：2 旧桜乃 + 拍 1 新桜乃 | 2（先前 4） | 3（新桜乃+门扉+新吾） | 12500/11500/11500 | 只有新桜乃能站；旧桜乃只打 1 次 |")
    lines.append("| 2 桜乃 + みう + 1 新吾 | 6（经验 5） | 5 | 12500/11500/11000 | 多一个 3 魂打手；みう不能站 |")
    lines.append("| 1 新桜乃 + 2 みう + 1 新吾 | 6（双经验 4） | 5 | 12500/11000/11000 | 上限最低，通常只作为资源不足时的 Plan B |")
    lines.append("")
    lines.append("**费用口径：** “本回合库存”只算本回合从手牌打出所需；从零铺 3 桜乃=3×2=6 库存。"
                 "如果桜乃已在场，只补 1 张=2 库存。门扉 CX 本身不花库存，但必须从手牌放；新吾/愛理是 0 费后场。"
                 "みう的经验（等级区有同名）可把 2 费降到 1 费，但终端回合不保证已经成立，主表按 2 费计。")
    lines.append("")
    lines.append("> 场地容量：WS 只有 **3 前 +2 后 =5 个角色位**，所以“3 桜乃 +2 新吾 +愛理”是 6 个角色，不合法。"
                 "合法的补强是 3 桜乃 +2 新吾（后列满），或 3 桜乃 +1 新吾 +1 愛理。后者把新吾的 +1000 与愛理的 +500 叠在同一列可到 13000（上限 12999），"
                 "但对 12000 三面仍只压 1 面，另外两面只有 11500、压不过 12000，不如 2 新吾的 2 面；且愛理的 +500 需在 CX 入场时她已在后场。"
                 "表中的战力只影响战斗倒置与站起；伤害在战斗之前已经结算。")
    lines.append("")
    lines.append("## 3. 理论伤害上限")
    lines.append("")
    lines.append("| 终场 | 最大攻击次数 | 理论最大攻击魂 | 理论最大烧血 | 理论最大总伤害 | 条件 |")
    lines.append("|---|---:|---:|---:|---:|---|")
    lines.append("| 3 桜乃全为新登场 | 6 | 6×3 + 5 次触发魂 = 23 | 7 | **30** | 3 次站起全成（耗 3 张带魂标），牌库 8 张带魂标还剩 5 张可作触发魂；对手不取消 |")
    lines.append("| 3 桜乃 + 1 新吾 | 6 | 23 | 7 | **30** | 同上；战力只影响能否站起 |")
    lines.append("| 2 桜乃 + みう | 5 | 5×3 + 5 次触发魂 = 20 | 5 | **25** | 2 次站起全成（耗 2 张），5 次攻击最多 5 张带魂标作触发魂 |")
    lines.append("| 2 旧桜乃 + 1 新桜乃 | 4 | 16 | 4+1=5 | **21** | 新桜乃站起一次；旧桜乃各 1 次 |")
    lines.append("| 无门扉，改用红 CX R14-070 | 3（或站起后 6） | 9～23 | 0 | **9～23** | 仍 +1000/+1，无烧血；不站起 3 攻击=9 魂；6 攻击+5 触发魂最多 23 魂 |")
    lines.append("")
    lines.append("> 注意：30 是“所有随机都成功、对手一张高潮都不翻”的理论值，不是期望值；"
                 "实际第 4 节表格的 mean/median 才是决策参考。")
    lines.append("")
    lines.append("## 4. 实际模拟：不同终场 × 不同对手前场")
    lines.append("")
    lines.append("### 4.1 主终场 3 桜乃（无新吾）")
    lines.append("")
    lines.append("| 对手前场 | 平均 | 中位 | p90 | 最大 | 平均烧 | 平均攻击 | 平均攻击次数 | 5 点斩杀 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in ("empty", "w10", "w11", "w12", "w13", "w14", "mix14_10", "mix14_12"):
        r = by[("N3S0", key)]
        lines.append(f"| {_field_label(key)} | {r['mean']:.2f} | {r['median']:.1f} | {r['p90']:.1f} | {r['max']} | "
                     f"{r['mean_burn']:.2f} | {r['mean_attack']:.2f} | {r['avg_attack_count']:.2f} | {_fmt_pct(r['kill']['5']['p'])} |")
    lines.append("")
    lines.append("### 4.2 其他终场（关键墙）")
    lines.append("")
    lines.append("| 终场 | 对手前场 | 平均 | 5 点斩杀 | 第 4 击率 | 平均站起 | 库存/手牌 |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for key in ("N3S1", "N3S2", "M2S1", "O2S1", "M1S1O1", "S1M2"):
        short_label = {
            "N3S1": "3 桜乃+1 新吾",
            "N3S2": "3 桜乃+2 新吾",
            "M2S1": "2 桜乃+みう+新吾",
            "O2S1": "半场补新桜乃",
            "M1S1O1": "半场旧桜乃+みう",
            "S1M2": "1 桜乃+2 みう",
        }[key]
        for field_key in ("w12", "w13", "w14", "mix14_11"):
            if (key, field_key) not in by:
                continue
            r = by[(key, field_key)]
            lines.append(f"| {short_label} | {_field_label(field_key)} | {r['mean']:.2f} | "
                         f"{_fmt_pct(r['kill']['5']['p'])} | {_fmt_pct(r['fourth_attack_rate'])} | "
                         f"{r['avg_stands']:.2f} | {r['stock_cost']}/{r['hand_cost']} |")
    lines.append("")
    lines.append("### 4.3 无门扉 / 取消密度 / 牌库厚度")
    lines.append("")
    lines.append("| 场景 | 平均 | 5 点斩杀 | 说明 |")
    lines.append("|---|---:|---:|---|")
    for key in ("w10", "w11", "w12", "w14"):
        r = by[("N3S0_nogate", key)]
        lines.append(f"| 无门扉 · {_field_label(key)} | {r['mean']:.2f} | {_fmt_pct(r['kill']['5']['p'])} | 仅普通攻击，无烧血 |")
    for r in data["sensitivity"]:
        lines.append(f"| {r['sensitivity']} | {r['mean']:.2f} | {_fmt_pct(r['kill']['5']['p'])} | 3 桜乃 + 1 新吾 / 12000 墙 |")
    lines.append("")
    lines.append("## 5. 关键组件到位率")
    lines.append("")
    lines.append("| 已见张数 | 五组各至少 1 张 | ≥2 桜乃 | ≥3 桜乃 | 门扉≥1 | 新吾≥1 | みう L3≥1 |")
    lines.append("|---:|---:|---:|---:|---:|---:|---:|")
    for seen in ("5", "10", "15", "20", "25"):
        o = data["odds"][seen]
        lines.append(f"| {seen} | {_fmt_pct(o['at_least_one_each'])} | {_fmt_pct(o['sakura_ge2'])} | "
                     f"{_fmt_pct(o['sakura_ge3'])} | {_fmt_pct(o['gate_ge1'])} | {_fmt_pct(o['shin_ge1'])} | {_fmt_pct(o['miu_ge1'])} |")
    lines.append("")
    o20 = data["odds"]["20"]
    lines.append("> 五组 = 桜乃 L3×4 / 门扉 CX×4 / 新吾×4 / みう L3×3 / 红色 CX×4。"
                 f"20 张已见时“五组各至少 1”为 {_fmt_pct(o20['at_least_one_each'])}，但“3 张桜乃 + 1 门扉 + 1 新吾”同时到位只有 "
                 f"{_fmt_pct(o20['core3'])}（2 桜乃 + 门扉 + 新吾为 {_fmt_pct(o20['core2'])}），说明**凑齐主终端组件本身就是主要风险**。"
                 "新吾的库存换手（从库存找桜乃、把手牌等量放回）、R14-097 的顶 7 检索、R14-042/023 的 L0 检索会在一定程度上改善，但本文未把这些交互计入。")
    lines.append("")
    lines.append("## 6. 客观评价（CN / JP）")
    lines.append("")
    lines.append("### 6.1 客观数据能说明什么")
    lines.append("")
    lines.append("- **对 10000～12000 前场**：裸 3 桜乃打 11000 三面可以站起滚雪球，平均 12.25、5 点 99.5%；"
                 "打 12000 三面无新吾时三张都压不过、不能站，但三击仍结算，平均 7.93、5 点 95.8%；"
                 "有 1 张新吾后 12500 可压过 12000 并站起，平均 10.02、5 点 98.8%；2 新吾可压两面，平均 11.14、5 点 99.2%。")
    lines.append("- **对 13000 及以上三面墙**：这不是“攻击伤害 0”。裸 3 桜乃压不过墙、不能站起，但三次攻击的魂伤害照常进，"
                 "平均 7.93、5 点 95.9%、7 点约 71%；有 1 张新吾/同 OS 后场时烧血 3 点，平均约 8.8、5 点 98.2%、7 点约 78%。"
                 "墙的代价是清不掉正面、战不了场，以及 7 点以上的长斩杀变差。")
    lines.append("- **对空场**：没有战斗对手，所以不能站起；但 3 次直接攻击仍然打满魂，平均 8.82、5 点 98.3%，"
                 "不能把空场当成能刷站起的局（均值也低于 11000 边路的 12.25）。")
    lines.append("- **稳定性**：站起成功依赖带魂标（终端牌库约 8/24 = 33.3%/次）；3 张全成功约 3%（无放回约 2.8%），"
                 "2 张及以上约 25%；大多数终端是 3～5 次攻击，而不是理论 6 次。主终端还要同时凑 3 桜乃 + 门扉 + 新吾："
                 "20 张已见时只有 12.2%；从零要 6 库存/4 手牌，半场补 1 张只要 2 库存/3 手牌。")
    lines.append("")
    lines.append("### 6.2 客观档位")
    lines.append("")
    lines.append("| 地区 | 店赛 | 可上饼图 | 纯娱乐（半客观） |")
    lines.append("|---|---|---|---|")
    lines.append("| CN | **B**：对 12000～14000 三面墙仍能用三击结算 7.9～8.8 点（5 点 95.8～98.2%），终端火力足以支撑店赛；扣分在 3 桜乃+门扉+新吾 20 张仅 12.2% 到位、从零 6 库存/4 手牌，属于可打 rogue 而非稳定主线 | **C+**：无同构筑实赛成绩；火力有潜力，但长瑞士轮要求连续凑齐主终端，目前只能算潜在黑马 | **A**：门扉+桜乃站起+第 4 击 2 烧的主题与记忆点完整，赢法清楚 |")
    lines.append("| JP | **B-**：BO1 店赛可凭终端火力与信息差拿 2-2～3-1；高墙不减少基础三击伤害，但会清空场面，7 点斩杀回落到约 71～78% | **C+**：没有可验证上位；门扉/桜乃轴仍属开发期，WGP/CS 连续瑞士轮未证明 | **A**：门扉+站起 combo 有爽感，主题完整；依赖抽牌是主要体验风险 |")
    lines.append("")
    lines.append("> 说明：纯娱乐列无法由赛果客观衡量，这里按 combo 完整度、记忆点、容错做“半客观”评分；"
                 "店赛/饼图两列才是终端模拟 + 环境判断的档位。")
    lines.append("")
    lines.append("## 7. 主观评价（明确标注：预测）")
    lines.append("")
    lines.append("| 地区 | 店赛 | 上饼图 | 纯娱乐（主观） |")
    lines.append("|---|---|---|---|")
    lines.append("| CN | **B+**：高墙不吞伤害，熟练 pilot 找到 3 桜乃+门扉后即使 14000 墙也有约 96% 的 5 点线，顺时 3-1、签运好可 4-0；被组件/费用卡住时 1-2～2-2 | **C+**：有黑马潜力，但需连续稳定凑组件；无实绩前不调高 | **A**：主题和 combo 都成立，玩起来有记忆点 |")
    lines.append("| JP | **B**：BO1 单局火力足，可 2-2～3-1；WGP 级连战仍需更多稳定性 | **C+**：需要签运和组件到位，当前无证据支持稳定入賞 | **A**：门扉/桜乃轴的体验完整 |")
    lines.append("")
    lines.append("## 8. 能打到什么程度")
    lines.append("")
    lines.append("| 赛事层级 | 预期 | 成立条件 | 主要风险 |")
    lines.append("|---|---|---|---|")
    lines.append("| CN 店赛 / 积分赛 | 2-2～3-1；顺时 4-0 | 能凑 3 桜乃+门扉（最好 1 新吾）；留 6 库存从零铺，或半场 2 库存补 1 张；对手高潮不密集 | 20 张时 3 桜乃+门扉+新吾仅 12.2%；费用/颜色事故；7 点以上长斩杀对高墙回落 |")
    lines.append("| CN 大型赛（国家冠军赛/巡回赛） | 1-2～2-2，黑马可冲 3-2；难稳定进淘汰赛 | 需要连续瑞士轮都顺利凑主终端，且高墙下靠三击/短烧收尾 | 无实赛证据；长赛程放大组件方差；7 点线对 14000 墙约 71% |")
    lines.append("| JP 店舗大会 | 2-2～3-1 | BO1 + 先手/信息差；能用门扉弹 CX 后打三击+烧血结算 | 同上；JP 高强度 BO1 对失误惩罚大 |")
    lines.append("| JP WGP/CS | 预选 1-2～2-2，入賞需要连顺 | 需要组件连续到位 + 对手高潮不密；高墙时依靠 7.9～8.8 的基础伤害 | 无实赛数据；连续作战对稳定性要求高于本套当前证据 |")
    lines.append("| 纯娱乐/主题 | 很合适 | 喜欢门扉/桜乃；接受“站起看脸” | 组件多、费用偏紧，连败时体验差 |")
    lines.append("")
    lines.append("## 9. 操作建议")
    lines.append("")
    lines.append("1. **先确认对手前场与你的压线**：有能压过的边路就优先打边路，让新桜乃站起滚雪球；若三面都压不过（如 14000 三面），三击魂伤害仍然照常结算，不要误判成 0 伤害，但也不要期待站起。")
    lines.append("2. **攻击顺序**：みう先打（不抢桜乃能压过的低墙），新桜乃打能压过的最高边路，旧桜乃最后补位；目标是让第 4 击落在桜乃身上。若只能打高墙，顺序不影响三击基础伤害，重点是保住当回合的烧血条件。")
    lines.append("3. **站起不是必成**：终端牌库带魂标约 8/24（33.3%，含 2 张门扉 CX）；如果只有 1 张新桜乃，不要把它当稳定 4 击，按 3 击 + 3 烧做预算。")
    lines.append("4. **费用**：从零 3 桜乃要 6 库存；半场补 1 张只要 2。能留场就不要每回合重建。")
    lines.append("5. **Plan B**：如果门扉 CX 不在手，不要硬等；用普通攻击/新吾 +1000 过 11000～12000 边路，或转 みう 面。")
    lines.append("6. **不要把 8 门文章里的其他构筑成绩算到本套**：本套是 4 门扉 + 4 红色 1 连动 CX，不是 8 门扉纯构成。")
    lines.append("")
    lines.append("## 10. 方法与局限")
    lines.append("")
    lines.append("- 自方终端牌库：24 张 = 6 张带魂标角色（全卡组 12 张 TS1 角色）+ 2 张蓝色门扉 CX（魂+门）+ 2 张红色回收 CX（无魂）+ 14 张无魂标角色/事件。"
                 "门扉 CX 的 `trigger_soul_count=1`，红色回收 CX 为 0；因此站起/触发魂按 8/24 计，而不是只按角色 TS1 的 6/24。"
                 "这是按全卡组比例折算的终端快照，不是精确的剩余牌库清单。")
    lines.append("- 对手：24 张 / 3 高潮的伤害沙包；每次伤害独立翻牌，翻到高潮取消；牌库空时刷新并吃 1 点刷新伤害。")
    lines.append("- 已建模：桜乃 CX 联动 1/2 烧、第 4 击判定、站起磨 1 看魂图标（门扉 CX 也能触发站起）、新吾 +1000、"
                 "攻击魂/触发魂、对手取消与刷新、不同前场列、红 CX 替代门扉的无烧血情景。"
                 "伤害在战斗力量比较前结算：即使攻击方被墙倒置，也先结算魂伤害；同战力双方同时倒置，且战斗对手倒置仍触发桜乃的站起判定。"
                 "愛理 +500 只在“13000 上限”说明中考虑，未进主模拟。")
    lines.append("- 未建模：L0 检索/集中/事件顶 7、新吾库存换手与换人、门扉回高潮/红色回收角色的触发效果、助太刀/再演、"
                 "对手的反击与回合计划、手牌上限与颜色事故；3 桜乃+1 新吾+1 愛理在 13000 墙打平后站起的边角线也未单独模拟。")
    lines.append("- 攻击策略是启发式（新桜乃优先找能压过的列，みう先打，旧桜乃补位），未做全博弈搜索；这是**终端回合的伤害分布模型**，不是整局胜率，赛事档位是“终端数据 + 环境判断”的映射。")
    lines.append("")
    lines.append("## 11. 赛事证据（检索日 2026-12-23）")
    lines.append("")
    lines.append("- OS14『ぱれっと』2026-12-18 发售；截至检索日，**未检索到本套『门库纯白』或同构筑的可验证上位/饼图记录**。")
    lines.append("- 2026-12-23 公开的『ぱれっと 8 门』是另一套构筑（含ティナ、椋梨隼太、花子、家庭的な妹 桜乃 4 张等），"
                 "不能把它的成绩算到本套；本套是 4 门扉 + 4 红色 1 连动 CX 的变体。来源："
                 "https://yuyu-tei.jp/show/wsr/content/28133")
    lines.append("- JP 赛事：WGP2026 七会场 + 全国决赛 2027-01-30；官方店舗大会 Neo Standard / BO1 35 分。"
                 "来源：https://ws-rose.com/wgp2026/ 、https://ws-rose.com/event/shopevent/")
    lines.append("- CN 赛事：国家冠军赛 2026 四大赛区 + 全国决赛；2027-01 起巡回赛（简中/日文版个人赛与组队赛）。"
                 "OS14 是日文商品，能否参加以赛事语言/合法性公告为准。")
    lines.append("")
    lines.append("## 12. 一句话")
    lines.append("")
    lines.append("**上限 30 点；高墙（13000/14000 三面）下三击仍约 7.9～8.8 点、5 点斩杀约 96～98%，站起约 1/3 的门扉/桜乃 combo："
                 "客观店赛 B（CN）/B-（JP）、饼图 C+（无实绩）、纯娱乐 A；主观 CN B+ / JP B、饼图 C+、娱乐 A。**")
    lines.append("")
    return "\n".join(lines)


def _field_label(key: str) -> str:
    return {
        "empty": "空场",
        "w10": "10000×3",
        "w11": "11000×3",
        "w12": "12000×3",
        "w13": "13000×3",
        "w14": "14000×3",
        "mix14_10": "14000/10000/10000",
        "mix14_11": "14000/11000/11000",
        "mix14_12": "14000/12000/12000",
        "mix13_11": "13000/11000/11000",
    }.get(key, key)


def detect_deck(cards: List[Dict[str, Any]], meta: Dict[str, Any]) -> bool:
    """Detect the OS14 sakura/gate terminal shell from the card ids."""
    ids = {c.get("id", "").split("/")[-1]: int(c.get("quantity", 0)) for c in cards}
    return (
        ids.get("R14-075", 0) >= 2
        and ids.get("R14-098", 0) >= 2
        and ids.get("R14-076", 0) >= 1
    )

#!/usr/bin/env python3
"""Terminal-turn damage simulator for Weiss Schwarz Rose decks.

The uncertain part of a terminal turn (trigger checks, treasure, mills,
damage cancellation, refresh damage and clock) is rolled directly on the
checked-out Trial_WS_Simulator core:

    core.engine.resolve_damage(deck, control, clock, damage, stabilize)

We keep the simulator import lazy so that the deck-decoding and report code
still works on machines without the simulator checkout.
"""

from __future__ import annotations

import itertools
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple


SIM_DEFAULT = Path(r"E:\tool\Trial_WS_Simulator-1.0.0\Trial_WS_Simulator_Re_0.1")


def load_simulator(root: Optional[str] = None) -> Tuple[Any, Any, str]:
    """Import core.engine and simulator.statistics from the checkout."""
    root = root or os.environ.get("WS_SIMULATOR_ROOT") or str(SIM_DEFAULT)
    root_path = Path(root)
    if not (root_path / "core" / "engine.py").exists():
        raise FileNotFoundError(
            f"Trial_WS_Simulator core not found at {root_path}. "
            "Pass --sim-root or set WS_SIMULATOR_ROOT."
        )
    if str(root_path) not in sys.path:
        sys.path.insert(0, str(root_path))
    from core import engine  # type: ignore
    from simulator import statistics as sim_stats  # type: ignore
    return engine, sim_stats, str(root_path)


# Scenario simulations are independent and CPU-bound (the simulator core is
# pure Python).  Fan them out across cores so a normal evaluation does not sit
# on one core for tens of seconds.  Each job has its own explicitly seeded RNG,
# and results are collected in submission order, so this changes only wall time.
_WORKER_STATE: Dict[str, Any] = {}


def _worker_init(sim_root: str) -> None:
    engine, sim_stats, _ = load_simulator(sim_root)
    _WORKER_STATE["engine"] = engine
    _WORKER_STATE["stats"] = sim_stats


def _worker_call(job: Tuple[Callable[..., Any], Tuple[Any, ...], Dict[str, Any]]) -> Any:
    fn, args, kwargs = job
    return fn(_WORKER_STATE["engine"], _WORKER_STATE["stats"], *args, **kwargs)


def run_jobs(
    engine: Any,
    sim_stats: Any,
    jobs: Sequence[Tuple[Callable[..., Any], Tuple[Any, ...], Dict[str, Any]]],
    workers: Optional[int] = None,
) -> List[Any]:
    """Run independent ``(function, args, kwargs)`` jobs in parallel.

    Functions must be module-level and take ``(engine, sim_stats, ...)`` as
    their first two arguments.  ``WS_SIM_WORKERS`` (or ``workers``) overrides
    the automatic worker count; 1 forces an in-process run.  If spawning is
    unavailable, the same jobs are safely replayed serially in this process.
    """
    if not jobs:
        return []
    if workers is None or workers <= 0:
        try:
            workers = int(os.environ.get("WS_SIM_WORKERS", "0") or 0)
        except ValueError:
            workers = 0
        if workers <= 0:
            workers = min(12, os.cpu_count() or 1)
    workers = max(1, min(workers, len(jobs)))
    _WORKER_STATE["engine"] = engine
    _WORKER_STATE["stats"] = sim_stats
    if workers == 1:
        return [_worker_call(job) for job in jobs]
    try:
        root = str(Path(engine.__file__).resolve().parents[1])
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=_worker_init,
            initargs=(root,),
        ) as pool:
            return list(pool.map(_worker_call, jobs))
    except (BrokenProcessPool, OSError, PermissionError) as exc:
        print(
            f"[ws-terminal-sim] 并行启动不可用（{exc}），回退单进程运行",
            file=sys.stderr,
            flush=True,
        )
        return [_worker_call(job) for job in jobs]


def _wilson_from_stats(sim_stats: Any, successes: int, trials: int, z: float = 1.96) -> Tuple[float, float]:
    """Return a 95% Wilson interval in percent, using the simulator helper."""
    if trials <= 0:
        return 0.0, 0.0
    pct = 100.0 * successes / trials
    lo, hi = sim_stats.calc_wilson_score_interval(pct, trials, z=z)
    return round(lo, 2), round(hi, 2)


def _pct(x: float, digits: int = 1) -> float:
    return round(100.0 * x, digits)


def quantile(sorted_values: Sequence[int], q: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, max(0, int(math.ceil(q * len(sorted_values))) - 1))
    return float(sorted_values[idx])


# ---------------------------------------------------------------------------
# Hypergeometric and draw-odds helpers
# ---------------------------------------------------------------------------


def hypergeom_pmf(N: int, K: int, n: int) -> Dict[int, float]:
    """P(X=x) for X = number of K successes in n draws without replacement."""
    denom = math.comb(N, n)
    out: Dict[int, float] = {}
    lo = max(0, n - (N - K))
    hi = min(K, n)
    for x in range(lo, hi + 1):
        out[x] = math.comb(K, x) * math.comb(N - K, n - x) / denom
    return out


def hypergeom_summary(N: int, c: int, n: int = 5) -> Dict[str, Any]:
    pmf = hypergeom_pmf(N, c, n)
    mean = n * c / N
    return {
        "N": N,
        "c": c,
        "n": n,
        "mean_x": round(mean, 4),
        "mean_burn": round(2 * mean, 4),
        "max_x": min(n, c),
        "max_burn": 2 * min(n, c),
        "p0": round(pmf.get(0, 0.0), 6),
        "p1": round(pmf.get(1, 0.0), 6),
        "p2plus": round(sum(v for k, v in pmf.items() if k >= 2), 6),
        "p3plus": round(sum(v for k, v in pmf.items() if k >= 3), 6),
        "p4plus": round(sum(v for k, v in pmf.items() if k >= 4), 6),
        "p5": round(pmf.get(5, 0.0), 6),
        "pmf": {str(k): round(v, 6) for k, v in sorted(pmf.items())},
    }


def draw_odds_exact(deck_size: int, groups: Dict[str, int], seen: int) -> Dict[str, Any]:
    """Exact P(at least one card from every required disjoint group is seen).

    Uses inclusion-exclusion. `groups` counts must sum to <= deck_size.
    """
    names = list(groups)
    total = math.comb(deck_size, seen)
    prob = 0.0
    for r in range(len(names) + 1):
        for combo in itertools.combinations(names, r):
            removed = sum(groups[n] for n in combo)
            if deck_size - removed < seen:
                term = 0.0
            else:
                term = math.comb(deck_size - removed, seen) / total
            prob += (-1) ** r * term
    prob = min(1.0, max(0.0, prob))
    individual: Dict[str, float] = {}
    for n in names:
        if deck_size - groups[n] < seen:
            individual[n] = 1.0
        else:
            individual[n] = 1.0 - math.comb(deck_size - groups[n], seen) / total
    return {
        "seen": seen,
        "deck_size": deck_size,
        "groups": groups,
        "p_all_present": round(prob, 5),
        "p_each": {k: round(v, 5) for k, v in individual.items()},
    }


# ---------------------------------------------------------------------------
# OS14 ぱれっと four-colour こなみ profile
# ---------------------------------------------------------------------------


@dataclass
class ProfileScenario:
    key: str
    label: str
    wall: int = 0
    stock: int = 2
    hand: int = 3
    konami_on_board: bool = True
    sakura_in_hand: bool = True
    n_own: int = 24
    c_own: int = 4
    ts1_own: int = 7
    n_opp: int = 24
    k_opp: int = 3


def _core_scenario_defaults() -> Dict[str, Any]:
    return dict(
        own_lib=24,
        own_cx=4,
        own_ts1=7,
        own_ts0=13,
        opp_lib=24,
        opp_cx=3,
    )


def _simulate_profile_trial(
    rng: random.Random,
    engine: Any,
    sc: ProfileScenario,
    mode: str = "dummy",
    kill_q: int = 2,
) -> Dict[str, Any]:
    """Roll one OS14 terminal turn.

    mode="dummy": opponent is a damage sink, all attacks/combo instances are
        resolved; clock overflow is cleared. P(total >= 7-q) is the kill rate.
    mode="real": opponent has a real clock (kill_q cards at level 3) and
        core.engine.stabilize decides when the game ends. Used to validate
        the P(total >= L) derivation; stops rolling once the opponent dies.
    """
    if sc.ts1_own < 0 or sc.c_own < 0 or sc.n_own - sc.c_own - sc.ts1_own < 0:
        raise ValueError(f"bad own deck counts in {sc.key}")
    own_cards: List[int] = [1] * sc.ts1_own + [2] * (sc.n_own - sc.c_own - sc.ts1_own) + [0] * sc.c_own
    my_deck = own_cards[:]
    rng.shuffle(my_deck)
    my_control: List[int] = []
    my_clock: List[int] = []
    my_level_count = 3
    hand = sc.hand
    stock = sc.stock
    self_loss = False
    real = mode == "real"
    killed = False

    opp_deck = ["高潮"] * sc.k_opp + ["普通"] * (sc.n_opp - sc.k_opp)
    rng.shuffle(opp_deck)
    opp_control: List[str] = []
    opp_clock: List[str] = ["普通"] * (kill_q if real else 0)
    opp_level: List[str] = ["普通"] * 3 if real else []
    out_total = 0
    burn_damage = 0
    attack_damage = 0
    refresh_damage = 0
    X = 0
    combo_used = False
    trigger_souls = 0
    attack_hits = 0
    attack_attempts = 0

    def own_refresh() -> bool:
        nonlocal my_clock, my_deck, my_control, self_loss
        if my_deck:
            return False
        if not my_control:
            self_loss = True
            return True
        my_deck.extend(my_control)
        my_control.clear()
        rng.shuffle(my_deck)
        if not my_deck:
            self_loss = True
            return True
        clock_card = my_deck.pop()
        my_clock.append(clock_card)
        if len(my_clock) >= 7:
            # At level 3 a 7th clock card is a level-up to level 4 = loss.
            self_loss = True
            return True
        return False

    def opp_stabilize() -> bool:
        nonlocal out_total, refresh_damage
        if real:
            return engine.stabilize(opp_deck, opp_control, opp_level, opp_clock)
        if not opp_deck and opp_control:
            opp_deck.extend(opp_control)
            opp_control.clear()
            rng.shuffle(opp_deck)
            top = opp_deck.pop()
            opp_clock.append(top)
            out_total += 1
            refresh_damage += 1
        if len(opp_clock) >= 7:
            # Dummy opponent: level up silently, no game-over truncation.
            opp_clock.clear()
        return not opp_deck and not opp_control

    def opp_damage(amount: int, kind: str) -> bool:
        nonlocal out_total, burn_damage, attack_damage, killed, refresh_damage
        before_refresh = refresh_damage
        before_total = out_total
        added, cancelled, over, position = engine.resolve_damage(
            opp_deck, opp_control, opp_clock, amount, opp_stabilize
        )
        out_total += added
        refresh_here = refresh_damage - before_refresh
        if kind == "burn":
            burn_damage += added + refresh_here
        else:
            attack_damage += added + refresh_here
        if real and over:
            killed = True
            return True
        return False

    def trigger_check() -> int:
        """Return trigger soul for this attack; treasure takes top card to stock."""
        nonlocal stock, hand, trigger_souls, self_loss
        if not my_deck:
            own_refresh()
            if self_loss or not my_deck:
                return 0
        card = my_deck.pop()
        if card == 0:  # climax: treasure (all 8 climaxes are treasure)
            hand += 1
            if not my_deck:
                own_refresh()
                if self_loss:
                    return 0
            if my_deck:
                my_deck.pop()  # top card goes to stock
                stock += 1
            return 0
        if card == 1:
            my_control.append(card)
            trigger_souls += 1
            return 1
        my_control.append(card)
        return 0

    def mill_five() -> int:
        """Mill top 5, returning X = climaxes put into waiting room by this effect.

        If the deck empties mid-mill, the simulator's refresh rule is applied:
        the whole waiting room (including climaxes already milled) is shuffled
        back, so only climaxes milled after the last refresh still count as X.
        """
        nonlocal self_loss
        count = 0
        for _ in range(5):
            if not my_deck:
                if own_refresh():
                    break
                count = 0  # earlier milled CX were shuffled back into the deck
            if not my_deck:
                break
            card = my_deck.pop()
            my_control.append(card)
            if card == 0:
                count += 1
        return count

    # --- main phase: play a climax, and play こなみ if she is still in hand ---
    cx_active = False
    sakura_active = False
    if hand >= 1:
        cx_active = True
        sakura_active = bool(sc.sakura_in_hand)
        hand -= 1
    konami_on_board = bool(sc.konami_on_board)
    if not konami_on_board:
        if stock >= 2 and hand >= 1:
            stock -= 2
            hand -= 1
            konami_on_board = True

    attackers: List[str] = ["miu", "l1"]
    if konami_on_board:
        # こなみ has to be in front. Against walls >= 14000 she goes first when
        # the combo is already affordable; otherwise the other two attack first
        # to dig for treasure stock/hand.
        combo_pre = konami_on_board and sakura_active and stock >= 2 and hand >= 1
        if sc.wall >= 14000 and combo_pre:
            attackers = ["konami", "miu", "l1"]
        else:
            attackers = ["miu", "l1", "konami"]

    wall_left = sc.wall if sc.wall > 0 else 0
    base_soul = {"miu": 3 if cx_active else 2, "l1": 2 if cx_active else 1, "konami": 3 if cx_active else 2}
    base_power = {
        "miu": 14000 if cx_active else 13000,
        "l1": 10000 if cx_active else 7500,
        # 10000 printed + 3000 (エレオノーラ) + 1000 (CX zone) = 14000.
        # 愛理 sits in the back row for the yellow colour; it does NOT buff
        # こなみ. (杏 is the card that gives the centre +500, but then yellow
        # would have to come from another slot; see the report's alternatives.)
        "konami": 14000 if cx_active else 13000,
    }

    for who in attackers:
        if self_loss:
            break
        if real and killed:
            break
        attack_attempts += 1
        power = base_power[who]
        if who == "konami" and not combo_used and cx_active and sakura_active and stock >= 2 and hand >= 1:
            # Pay the combo cost once. The +2500 per burn is applied X times.
            stock -= 2
            hand -= 1
            combo_used = True
            X = mill_five()
            power += 2500 * X
            for _ in range(X):
                if self_loss:
                    break
                if opp_damage(2, "burn"):
                    break
        if self_loss or (real and killed):
            break
        soul = base_soul[who] + trigger_check()
        if self_loss:
            break
        # WS damage is dealt before the battle power comparison: even a
        # character that will be reversed by a bigger wall still deals its
        # soul damage.  The wall therefore changes survival / lane clearing,
        # not whether this attack's soul damage is dealt.
        attack_hits += 1
        opp_damage(max(0, soul), "attack")
        if wall_left > 0:
            if power > wall_left:
                wall_left = 0          # defender is reversed; lane becomes empty
            elif power == wall_left:
                # Official WS rule: equal power reverses BOTH characters.
                # The lane is cleared for later attackers, but this attacker
                # does not survive (and cannot stand; こなみ has no stand anyway).
                wall_left = 0
            # else: attacker is reversed, wall remains for later attackers

    return {
        "total": out_total if not self_loss else 0,
        "burn": burn_damage,
        "attack": attack_damage,
        "refresh": refresh_damage,
        "x": X,
        "combo": bool(combo_used),
        "killed": bool(killed),
        "trigger_souls": trigger_souls,
        "attack_hits": attack_hits,
        "attack_attempts": attack_attempts,
        "self_loss": bool(self_loss),
    }


def run_profile_scenario(
    engine: Any,
    sim_stats: Any,
    sc: ProfileScenario,
    trials: int,
    seed: int,
    mode: str = "dummy",
    kill_q: int = 2,
) -> Dict[str, Any]:
    if mode == "real":
        # engine.stabilize uses the module-level random generator.
        random.seed(seed)
    rng = random.Random(seed)
    totals: List[int] = []
    burns: List[int] = []
    attacks: List[int] = []
    xs: List[int] = []
    combo = killed = 0
    refreshes: List[int] = []
    self_losses = 0
    for _ in range(trials):
        r = _simulate_profile_trial(rng, engine, sc, mode=mode, kill_q=kill_q)
        totals.append(r["total"])
        burns.append(r["burn"])
        attacks.append(r["attack"])
        xs.append(r["x"])
        refreshes.append(r["refresh"])
        combo += 1 if r["combo"] else 0
        killed += 1 if r["killed"] else 0
        self_losses += 1 if r["self_loss"] else 0
    totals.sort()
    burn_mean = sum(burns) / trials
    attack_mean = sum(attacks) / trials
    refresh_mean = sum(refreshes) / trials
    mean = sum(totals) / trials
    var = sum((v - mean) ** 2 for v in totals) / max(1, trials - 1)
    kill: Dict[str, Any] = {}
    if mode == "dummy":
        for L in range(1, 8):
            c = sum(1 for v in totals if v >= L)
            lo, hi = _wilson_from_stats(sim_stats, c, trials)
            kill[str(L)] = {"p": round(c / trials, 5), "ci95": [lo, hi], "successes": c}
    else:
        lo, hi = _wilson_from_stats(sim_stats, killed, trials)
        kill[str(7 - kill_q)] = {"p": round(killed / trials, 5), "ci95": [lo, hi], "successes": killed}
    hist = {str(k): totals.count(k) for k in range(0, max(21, (max(totals) if totals else 0) + 1))}
    return {
        "scenario": asdict(sc),
        "mode": mode,
        "trials": trials,
        "mean": round(mean, 3),
        "sd": round(math.sqrt(var), 3),
        "median": quantile(totals, 0.5),
        "p25": quantile(totals, 0.25),
        "p75": quantile(totals, 0.75),
        "p90": quantile(totals, 0.9),
        "p95": quantile(totals, 0.95),
        "max": max(totals) if totals else 0,
        "p0": round(totals.count(0) / trials, 5),
        "combo_rate": round(combo / trials, 5),
        "avg_x": round(sum(xs) / trials, 4),
        "p_x0": round(xs.count(0) / trials, 5),
        "mean_burn": round(burn_mean, 3),
        "mean_attack": round(attack_mean, 3),
        "mean_refresh": round(refresh_mean, 3),
        "health_loss_rate": round(self_losses / trials, 6),
        "kill": kill,
        "histogram": hist,
    }


def os14_scenarios() -> List[ProfileScenario]:
    """Headline and sensitivity scenarios for the four-colour こなみ build."""
    common = dict(n_own=24, c_own=4, ts1_own=7, n_opp=24, k_opp=3)
    return [
        ProfileScenario("A_nowall", "こなみ已站场 · 无墙 · 2库存3手牌", wall=0, stock=2, hand=3, **common),
        ProfileScenario("A_wall14000", "こなみ已站场 · 14000墙 · 2库存3手牌", wall=14000, stock=2, hand=3, **common),
        ProfileScenario("A_wall15000", "こなみ已站场 · 15000墙 · 2库存3手牌", wall=15000, stock=2, hand=3, **common),
        ProfileScenario("A_wall17000", "こなみ已站场 · 17000墙 · 2库存3手牌", wall=17000, stock=2, hand=3, **common),
        ProfileScenario("A_wall20000", "こなみ已站场 · 20000墙 · 2库存3手牌", wall=20000, stock=2, hand=3, **common),
        ProfileScenario("A_lowstock", "こなみ已站场 · 无墙 · 1库存3手牌（靠宝藏补费）", wall=0, stock=1, hand=3, **common),
        ProfileScenario("B_stock4", "こなみ本回合手牌登场 · 4库存4手牌 · 无墙", wall=0, stock=4, hand=4, konami_on_board=False, **common),
        ProfileScenario("B_stock3", "こなみ本回合手牌登场 · 3库存4手牌 · 无墙", wall=0, stock=3, hand=4, konami_on_board=False, **common),
        ProfileScenario("B_stock2", "こなみ本回合手牌登场 · 2库存4手牌 · 无墙", wall=0, stock=2, hand=4, konami_on_board=False, **common),
        ProfileScenario("S_opp_k0", "对手牌库无高潮（不取消）", wall=0, stock=2, hand=3, **{**common, "k_opp": 0}),
        ProfileScenario("S_opp_k2", "对手牌库24张2高潮", wall=0, stock=2, hand=3, **{**common, "k_opp": 2}),
        ProfileScenario("S_opp_k4", "对手牌库24张4高潮", wall=0, stock=2, hand=3, **{**common, "k_opp": 4}),
        ProfileScenario("S_opp32_k4", "对手牌库32张4高潮", wall=0, stock=2, hand=3, **{**common, "n_opp": 32, "k_opp": 4}),
        ProfileScenario("S_sakura0", "CX区是溢れる想い（无こなみ联动）· 无墙", wall=0, stock=2, hand=3, sakura_in_hand=False, **common),
    ]


def run_os14_suite(
    engine: Any,
    sim_stats: Any,
    trials: int = 30000,
    grid_trials: int = 12000,
    seed: int = 20261223,
    include_grid: bool = True,
    include_validation: bool = True,
    workers: Optional[int] = None,
) -> Dict[str, Any]:
    """Run all scenarios, the N/c grid, and reference calculations."""
    jobs: List[Tuple[Callable[..., Any], Tuple[Any, ...], Dict[str, Any]]] = []
    main_scenarios = os14_scenarios()
    for i, sc in enumerate(main_scenarios):
        jobs.append((run_profile_scenario, (sc, trials, seed + 101 * i), {}))
    grid_scenarios: List[ProfileScenario] = []
    if include_grid:
        for gi, (N, c) in enumerate([(N, c) for N in (16, 20, 24, 28, 32) for c in (3, 4, 5, 6)]):
            normals = N - c
            ts1 = max(0, min(normals, round(normals * 7 / 20)))
            sc = ProfileScenario(
                f"G_N{N}_c{c}",
                f"N={N}, c={c}",
                wall=0,
                stock=2,
                hand=3,
                n_own=N,
                c_own=c,
                ts1_own=ts1,
                n_opp=24,
                k_opp=3,
            )
            grid_scenarios.append(sc)
            jobs.append((run_profile_scenario, (sc, grid_trials, seed + 5000 + 37 * gi), {}))
    validation_specs = [(2, 0), (4, 0)] if include_validation else []
    for j, (q, idx) in enumerate(validation_specs):
        jobs.append((
            run_profile_scenario,
            (main_scenarios[idx], max(5000, trials // 2), seed + 9000 + q),
            {"mode": "real", "kill_q": q},
        ))

    outputs = run_jobs(engine, sim_stats, jobs, workers)
    main: List[Dict[str, Any]] = []
    for sc, rec in zip(main_scenarios, outputs[:len(main_scenarios)]):
        rec["label"] = sc.label
        main.append(rec)
    by_key = {r["scenario"]["key"]: r for r in main}

    grid: List[Dict[str, Any]] = []
    start = len(main_scenarios)
    for sc, rec in zip(grid_scenarios, outputs[start:start + len(grid_scenarios)]):
        rec["label"] = sc.label
        grid.append(rec)

    hyper = {}
    for N, c in [(24, 3), (24, 4), (24, 5), (24, 6), (20, 4), (16, 4), (28, 4), (32, 4)]:
        hyper[f"{N}_{c}"] = hypergeom_summary(N, c)

    groups = {"konami_L3": 4, "sakura_CX": 4, "miu_L3": 3, "blue": 4, "yellow": 5}
    draw_odds = {str(t): draw_odds_exact(50, groups, t) for t in (15, 20, 25)}

    validation: Dict[str, Any] = {}
    if include_validation:
        val_start = start + len(grid_scenarios)
        for j, (q, idx) in enumerate(validation_specs):
            sc = main_scenarios[idx]
            dummy = by_key["A_nowall"]
            real = outputs[val_start + j]
            need = 7 - q
            stated = dummy["kill"].get(str(need), {}).get("p", 0.0)
            validation[f"q{q}"] = {
                "kill_q": q,
                "need": need,
                "dummy_total_ge_need": stated,
                "real_engine_stabilize_kill": real["kill"].get(str(need), {}).get("p", 0.0),
                "real_trials": real["trials"],
                "real_ci95": real["kill"].get(str(need), {}).get("ci95", []),
            }

    return {
        "profile": "OS14_palette_fourcolor_konami",
        "trials": trials,
        "grid_trials": grid_trials,
        "seed": seed,
        "main": main,
        "by_key": by_key,
        "grid": grid,
        "hypergeom": hyper,
        "draw_odds": draw_odds,
        "validation": validation,
    }


# ---------------------------------------------------------------------------
# Generic no-effect baseline (for decks without a hand-modelled profile)
# ---------------------------------------------------------------------------


def run_generic_baseline(
    engine: Any,
    sim_stats: Any,
    attackers: Sequence[Dict[str, Any]],
    own_cx: int,
    own_ts1: int,
    own_ts0: int,
    trials: int = 15000,
    seed: int = 424242,
) -> Dict[str, Any]:
    """Naive three-attacker baseline: printed power/soul, +1 soul from a CX.

    No card effects are modelled. It uses core.engine.resolve_damage for the
    opponent's cancellation/refresh randomness. This is a clearly labelled
    fallback for decks that do not match the OS14 profile, not a verdict on
    the deck's actual ceiling.
    """
    rng = random.Random(seed)
    if own_cx + own_ts1 + own_ts0 <= 0:
        raise ValueError(
            "本卡组没有可用的 TS/CX 统计（卡表缓存缺失）。通用白板下限至少需要 "
            "own_cx + own_ts1 + own_ts0 > 0；请先为本系列补充 cache/<series>.json，"
            "或等待专用 profile 建模。"
        )
    own_spec = [1] * own_ts1 + [2] * own_ts0 + [0] * own_cx
    n_own = len(own_spec)
    totals: List[int] = []
    for _ in range(trials):
        my_deck = own_spec[:]
        rng.shuffle(my_deck)
        opp_deck = ["高潮"] * 3 + ["普通"] * 21
        rng.shuffle(opp_deck)
        opp_control: List[str] = []
        opp_clock: List[str] = []
        out = 0
        refresh = 0

        def opp_stab() -> bool:
            nonlocal out, refresh
            if not opp_deck and opp_control:
                opp_deck.extend(opp_control)
                opp_control.clear()
                rng.shuffle(opp_deck)
                opp_clock.append(opp_deck.pop())
                out += 1
                refresh += 1
            if len(opp_clock) >= 7:
                opp_clock.clear()
            return not opp_deck and not opp_control

        my_control: List[int] = []
        for atk in attackers:
            if not my_deck:
                if my_control:
                    my_deck.extend(my_control)
                    my_control.clear()
                    rng.shuffle(my_deck)
                else:
                    break
            card = my_deck.pop()
            trig = 0
            if card == 0:
                if my_deck:
                    my_deck.pop()
            elif card == 1:
                trig = 1
                my_control.append(card)
            else:
                my_control.append(card)
            soul = int(atk.get("soul", 1)) + 1 + trig
            added, cancelled, over, pos = engine.resolve_damage(
                opp_deck, opp_control, opp_clock, max(0, soul), opp_stab
            )
            out += added
        totals.append(out)
    totals.sort()
    mean = sum(totals) / trials
    var = sum((v - mean) ** 2 for v in totals) / max(1, trials - 1)
    hp = hypergeom_summary(len(own_spec), own_cx, 5)
    return {
        "trials": trials,
        "mean": round(mean, 3),
        "sd": round(math.sqrt(var), 3),
        "median": quantile(totals, 0.5),
        "p90": quantile(totals, 0.9),
        "max": max(totals),
        "attackers": list(attackers),
        "raw_max": sum(int(a.get("soul", 1)) + 1 for a in attackers),
        "hypergeom": hp,
        "kill": {
            str(L): {
                "p": round(sum(1 for v in totals if v >= L) / trials, 5),
                "ci95": list(_wilson_from_stats(sim_stats, sum(1 for v in totals if v >= L), trials)),
            }
            for L in range(1, 8)
        },
    }


if __name__ == "__main__":
    engine, sim_stats, root = load_simulator()
    print("loaded", root, engine.__file__)
    res = run_os14_suite(engine, sim_stats, trials=2000, grid_trials=500, include_grid=False, include_validation=False)
    for r in res["main"]:
        print(r["scenario"]["key"], r["mean"], r["kill"].get("5", {}).get("p"))

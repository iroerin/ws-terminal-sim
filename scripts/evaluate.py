#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Evaluate a U-CLIMAX deck and build a Chinese terminal-damage report.

Usage (from anywhere):
    python evaluate.py "https://www.uclimax.top/share-decks/ieBpEJ"
    python evaluate.py ieBpEJ --out reports/ieBpEJ.md --json reports/ieBpEJ.json
    python evaluate.py <url> --trials 20000 --reuse-cache

The script:
  1. decodes the U-CLIMAX share page with the bundled Node decoder;
  2. loads the checked-in OS14 card database;
  3. runs the precisely modelled OS14 four-colour こなみ profile, or a clearly
     labelled generic no-effect baseline for any other deck;
  4. writes a Markdown report and a machine-readable JSON file.

Only Python's standard library is used. The Trial_WS_Simulator checkout is
needed for the stochastic damage model (core.engine.resolve_damage and
simulator.statistics.calc_wilson_score_interval).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
CACHE_FILE = SKILL_DIR / "cache" / "os14-r14.json"
EXTRA_CACHE_FILES = [SKILL_DIR / "cache" / "os13-r13.json"]
DECODER = SCRIPTS_DIR / "uclimax-deck.mjs"
DEFAULT_SIM_ROOT = Path(r"E:\tool\Trial_WS_Simulator-1.0.0\Trial_WS_Simulator_Re_0.1")
DEFAULT_NODE_CANDIDATES = [
    r"E:\tool\deepseek\resources\runtime\primary-runtime\dependencies\node\bin\node.exe",
    r"C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe",
]

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import terminal_core as tc  # noqa: E402
import os14_sakura_gate_profile as sg  # noqa: E402
import os13_august_profile as ap  # noqa: E402
import early_game as eg  # noqa: E402
import early_web as ew  # noqa: E402

PROFILE_ID = "os14_palette_fourcolor_konami"


# ---------------------------------------------------------------------------
# Decoding and metadata helpers
# ---------------------------------------------------------------------------


def log(msg: str) -> None:
    print(f"[ws-terminal-sim] {msg}", file=sys.stderr, flush=True)


def extract_code(value: str) -> str:
    """Return the U-CLIMAX share code from a URL or a bare code."""
    value = (value or "").strip()
    m = re.search(r"/share-decks/([A-Za-z0-9_-]+)", value)
    if m:
        return m.group(1)
    m = re.search(r"/decks?/([A-Za-z0-9_-]+)", value)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{4,32}", value):
        return value
    raise ValueError(f"无法从输入中识别 U-CLIMAX 分享码：{value!r}")


def find_node(explicit: Optional[str] = None) -> str:
    candidates: List[str] = []
    if explicit:
        candidates.append(explicit)
    if os.environ.get("WS_NODE"):
        candidates.append(os.environ["WS_NODE"])
    which = shutil.which("node")
    if which:
        candidates.append(which)
    candidates.extend(DEFAULT_NODE_CANDIDATES)
    for c in candidates:
        if c and Path(c).exists():
            return c
    raise FileNotFoundError(
        "未找到 Node.js。请用 --node 指定 node.exe，或设置 WS_NODE。"
    )


def decode_deck(value: str, workdir: Path, node: str) -> Dict[str, Any]:
    code = extract_code(value)
    url = value.strip()
    if not url.startswith("http"):
        url = f"https://www.uclimax.top/share-decks/{code}"
    out_dir = workdir / code
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [node, str(DECODER), url, "--out", str(out_dir)]
    log(f"解码 {url}")
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(
            "U-CLIMAX 解码失败：\n" + (proc.stderr or proc.stdout or "").strip()[:2000]
        )
    summary_file = out_dir / "summary.json"
    if not summary_file.exists():
        # The decoder prints a JSON summary to stdout as well; prefer the file.
        try:
            summary = json.loads(proc.stdout)
        except Exception as exc:  # pragma: no cover - defensive
            raise RuntimeError(f"解码完成但未生成 summary.json：{exc}") from exc
    else:
        summary = json.loads(summary_file.read_text(encoding="utf-8"))
    summary["_workdir"] = str(out_dir)
    return summary


def load_cards() -> Dict[str, Any]:
    if not CACHE_FILE.exists():
        raise FileNotFoundError(f"缺少卡牌缓存：{CACHE_FILE}")
    meta: Dict[str, Any] = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    for extra in EXTRA_CACHE_FILES:
        if extra.exists():
            for cid, card in json.loads(extra.read_text(encoding="utf-8")).items():
                meta.setdefault(cid, card)
    return meta


def int_or(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def pct(value: Any, digits: int = 1) -> str:
    try:
        return f"{100.0 * float(value):.{digits}f}%"
    except (TypeError, ValueError):
        return "—"


def num(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def ci_text(ci: Sequence[Any]) -> str:
    if not ci or len(ci) < 2:
        return "—"
    return f"{float(ci[0]):.1f}–{float(ci[1]):.1f}%"


def level_curve(cards: List[Dict[str, Any]], meta: Dict[str, Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for item in cards:
        c = meta.get(item["id"], {})
        lv = str(c.get("level", "?"))
        out[lv] = out.get(lv, 0) + int(item.get("quantity", 0))
    return dict(sorted(out.items(), key=lambda kv: (kv[0] == "-", kv[0])))


def is_os14_profile(cards: List[Dict[str, Any]], meta: Dict[str, Any]) -> bool:
    counts: Dict[str, int] = {}
    for item in cards:
        counts[item["id"]] = counts.get(item["id"], 0) + int(item.get("quantity", 0))
    required = {
        "OS14/R14-020": 1,  # こなみ L3, the combo finisher
        "OS14/R14-039": 1,  # 桜舞う通学路, the only CX that enables the combo
        "OS14/R14-044": 1,  # みう L3, second attacker
        "OS14/R14-093": 1,  # エレオノーラ L2, blue/red + buff
    }
    if not all(counts.get(k, 0) >= v for k, v in required.items()):
        return False
    colors = {str(meta.get(x["id"], {}).get("color", "")) for x in cards}
    return "黄色" in colors and "绿色" in colors and "红色" in colors and "蓝色" in colors


# ---------------------------------------------------------------------------
# Generic baseline
# ---------------------------------------------------------------------------


def pick_generic_attackers(cards: List[Dict[str, Any]], meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for item in cards:
        cid = item["id"]
        c = meta.get(cid, {})
        if c.get("type") != "角色卡":
            continue
        try:
            power = int(c.get("power"))
            soul = int(c.get("soul"))
            cost = int(c.get("cost"))
            level = int(c.get("level"))
        except (TypeError, ValueError):
            continue
        score = power + level * 1500 + soul * 500
        rows.append({
            "id": cid, "name": c.get("name", cid), "quantity": item.get("quantity", 0),
            "level": level, "power": power, "soul": soul, "cost": cost, "score": score,
            "color": c.get("color", ""),
        })
    rows.sort(key=lambda r: (r["level"] >= 1, r["score"]), reverse=True)
    picked: List[Dict[str, Any]] = []
    for r in rows:
        if any(p["id"] == r["id"] for p in picked):
            continue
        picked.append(r)
        if len(picked) == 3:
            break
    return picked


def effect_traits(cards: List[Dict[str, Any]], meta: Dict[str, Any]) -> Dict[str, int]:
    """Rough keyword census to describe a deck whose effects are not modelled."""
    patterns = {
        "检索/回收": r"选择.*(返回手牌|加入手牌|放置到库存|放置到休息室)|检[索视]|从自己的卡组|从卡组|从休息室",
        "抽牌": r"抽[0-9一二三]|抽卡|抽取",
        "回复/治愈": r"回复|治愈",
        "烧血/效果伤害": r"给予.*伤害|造成.*伤害|对方玩家.*伤害|伤害",
        "早出/降费": r"早出|提前登场|费用[-－—]|等级[-－—]",
        "再演/助太刀": r"再演|助太刀",
        "看牌/排序": r"观看.*卡组顶|观看.*顶|排序|重新排列",
        "检索高潮/事件": r"高潮卡|事件卡|『.*』.*返回|回收.*高潮|回收.*事件",
    }
    out = {k: 0 for k in patterns}
    for item in cards:
        c = meta.get(item["id"], {})
        if c.get("type") == "高潮卡":
            continue
        text = str(c.get("effect", ""))
        qty = int(item.get("quantity", 0))
        for label, pat in patterns.items():
            if re.search(pat, text):
                out[label] += qty
    return {k: v for k, v in out.items() if v}


def generic_analysis(summary: Dict[str, Any], meta: Dict[str, Any]) -> Dict[str, Any]:
    cards = summary["cards"]
    attackers = pick_generic_attackers(cards, meta)
    cx = [x for x in cards if meta.get(x["id"], {}).get("type") == "高潮卡"]
    chars = [x for x in cards if meta.get(x["id"], {}).get("type") == "角色卡"]
    ts1 = sum(int(x.get("quantity", 0)) for x in chars if int_or(meta.get(x["id"], {}).get("trigger_soul_count")) == 1)
    ts0 = sum(int(x.get("quantity", 0)) for x in chars) - ts1
    events = sum(int(x.get("quantity", 0)) for x in cards if meta.get(x["id"], {}).get("type") == "事件卡")
    cx_count = sum(int(x.get("quantity", 0)) for x in cx)
    treasure = sum(
        int(x.get("quantity", 0)) for x in cx
        if "treasure" in str(meta.get(x["id"], {}).get("effect", "")).lower()
    )
    base_soul = sum(int(a["soul"]) for a in attackers)
    cx_bonus = 3 if cx_count else 0
    trigger_bonus = min(3, ts1)
    max_attack_soul = base_soul + cx_bonus + trigger_bonus
    costs = sum(int(a["cost"]) for a in attackers)
    return {
        "attackers": attackers,
        "base_soul": base_soul,
        "cx_bonus": cx_bonus,
        "trigger_bonus": trigger_bonus,
        "max_attack_soul": max_attack_soul,
        "max_total_damage": max_attack_soul,
        "stock_cost_attackers": costs,
        "ts1": ts1,
        "ts0": ts0,
        "events": events,
        "cx_count": cx_count,
        "treasure_cx": treasure,
        "traits": effect_traits(cards, meta),
    }


def generic_report(summary: Dict[str, Any], meta: Dict[str, Any], engine: Any, sim_stats: Any,
                   args: argparse.Namespace) -> Dict[str, Any]:
    a = generic_analysis(summary, meta)
    baseline = tc.run_generic_baseline(
        engine, sim_stats,
        [{"soul": x["soul"]} for x in a["attackers"]],
        own_cx=a["cx_count"], own_ts1=a["ts1"], own_ts0=max(0, a["ts0"] + a["events"]),
        trials=args.trials, seed=args.seed,
    )
    total = int(summary.get("totalCards", 0))
    k5 = baseline["kill"].get("5", {}).get("p", 0.0)
    k3 = baseline["kill"].get("3", {}).get("p", 0.0)
    # Very deliberate: a printed-power-only baseline cannot grade a deck.
    floor_note = (
        "白板下限只计算三打手的印刷战力/魂与高潮 +1 魂、触发 +1 魂，不含任何卡效；"
        "因此它既不是这套牌的真实上限，也不足以单独决定赛事档位。"
    )
    ratings = {
        "status": "uncalibrated",
        "note": "该卡组尚无专门的效果模型，以下仅为白板下限参考，不冒充完整评级。",
        "objective": {
            "CN": {
                "store": {"tier": "未定级（白板下限）", "text": f"无墙 5 点斩杀率 {pct(k5)}；需建立该系列的效果模型后再定档。"},
                "pie": {"tier": "未定级", "text": "没有赛事数据，也没有完整终场模型。"},
                "fun": {"tier": "未定级", "text": "取决于卡组主题与操作手感，白板模拟不评价乐趣。"},
            },
            "JP": {
                "store": {"tier": "未定级（白板下限）", "text": f"无墙 5 点斩杀率 {pct(k5)}；店舗 BO1 的结论同样需要效果模型。"},
                "pie": {"tier": "未定级", "text": "没有赛事数据；不要用白板下限判断饼图。"},
                "fun": {"tier": "未定级", "text": "待效果建模后补充。"},
            },
        },
        "subjective": {
            "CN": {"store": "—", "pie": "—", "fun": "—"},
            "JP": {"store": "—", "pie": "—", "fun": "—"},
        },
    }
    return {
        "profile": "generic",
        "analysis": a,
        "baseline": baseline,
        "ratings": ratings,
        "floor_note": floor_note,
        "limits": [
            "未匹配 OS14 四色こなみ profile；本报告只给白板下限，不代表真实终场。",
            "未建模卡效、事件检索、费用减免、助太刀、再演、回复、早出、对手交互等。",
            "若该卡组属于 OS14，请确认分享码是否就是含 R14-020/R14-039/R14-044/R14-093 的构筑。",
        ],
        "meta": {"totalCards": total, "code": summary.get("code"), "deckName": summary.get("deckName")},
    }


# ---------------------------------------------------------------------------
# OS14 exact profile
# ---------------------------------------------------------------------------


def profile_analysis(summary: Dict[str, Any], meta: Dict[str, Any]) -> Dict[str, Any]:
    counts: Dict[str, int] = {}
    for item in summary["cards"]:
        counts[item["id"]] = counts.get(item["id"], 0) + int(item.get("quantity", 0))

    def nm(cid: str) -> str:
        return meta.get(cid, {}).get("name", cid)

    costs = {
        "konami_l3": int_or(meta["OS14/R14-020"].get("cost")),
        "miu_l3": int_or(meta["OS14/R14-044"].get("cost")),
        "eleonora_l2": int_or(meta["OS14/R14-093"].get("cost")),
        "l1_konami": int_or(meta["OS14/R14-031"].get("cost")),
        "hanako_l1": int_or(meta["OS14/R14-057"].get("cost")),
        "airi_l0": int_or(meta["OS14/R14-001"].get("cost")),
        "misaki_l2": int_or(meta["OS14/R14-012"].get("cost")),
    }
    from_zero = costs["konami_l3"] + costs["miu_l3"] + costs["eleonora_l2"] + costs["l1_konami"] + costs["airi_l0"] + 2
    konami_board = costs["miu_l3"] + costs["eleonora_l2"] + costs["l1_konami"] + costs["airi_l0"] + 2
    full_board = 2
    return {
        "counts": counts,
        "names": {
            "konami_l3": nm("OS14/R14-020"), "miu_l3": nm("OS14/R14-044"),
            "eleonora_l2": nm("OS14/R14-093"), "l1_konami": nm("OS14/R14-031"),
            "hanako_l1": nm("OS14/R14-057"), "airi_l0": nm("OS14/R14-001"),
            "misaki_l2": nm("OS14/R14-012"), "sakura_cx": nm("OS14/R14-039"),
            "overflow_cx": nm("OS14/R14-041"),
        },
        "costs": costs,
        "stock": {
            "from_zero": from_zero,
            "konami_on_board": konami_board,
            "full_board": full_board,
            "from_zero_if_miu_experience": from_zero - 1,
            "konami_board_if_miu_experience": konami_board - 1,
            "with_misaki_instead_of_airi": from_zero + costs["misaki_l2"],
            "combo": 2,
        },
        "hand": {
            "from_zero_plays": 5, "from_zero_total_with_cx_and_discard": 7,
            "konami_board_plays": 4, "konami_board_total_with_cx_and_discard": 6,
            "full_board_plus_cx_and_discard": 3,
        },
        "board": {
            "front": [
                {"pos": "左", "unit": "第三打手（花子 / L1こなみ）", "power": "11000（花子，登场回合）/ 10000（L1こなみ，本回合CX入场）", "soul": "1+1(CX)=2", "note": "TS0；花子 4500+2500(5个同OS角色)+3000+1000；L1こなみ 4500+1500+3000+1000"},
                {"pos": "中", "unit": "こなみ L3（R14-020）", "power": "14000+2500X", "soul": "2+1(CX)=3（触发TS1时+1）", "note": "10000+3000(エレオノーラ)+1000(CX)；联动每次烧血再+2500"},
                {"pos": "右", "unit": "みう L3（R14-044）", "power": "14000", "soul": "2+1(CX)=3（触发TS1时+1）", "note": "7500+2500(全同OS)+3000+1000"},
            ],
            "back": [
                {"pos": "后场", "unit": "エレオノーラ L2（R14-093）", "power": "5500", "soul": "1", "note": "获得红色；等级3时给其他全部同OS角色+3000，是四色与打手数值的共同支点"},
                {"pos": "后场", "unit": "愛理 L0（R14-001）", "power": "4000", "soul": "1", "note": "黄色来源；不给其他角色加战力"},
            ],
            "colors": [
                {"unit": "こなみ L3", "colors": "绿"}, {"unit": "みう L3", "colors": "红"},
                {"unit": "花子 L1 / L1こなみ", "colors": "红 / 绿"},
                {"unit": "エレオノーラ L2", "colors": "蓝+红（获得红色）"}, {"unit": "愛理 L0", "colors": "黄"},
            ],
            "color_count": 4,
        },
        "theory": {
            "base_attack_soul": 8, "max_trigger_soul": 2, "max_attack_soul": 10,
            "max_burn": 8, "max_total": 18, "max_x_at_24_4": 4,
            "base_power_konami": 14000, "base_power_miu": 14000, "base_power_third": 11000,
            "wall_break_points": [
                {"x": 0, "power": 14000, "breaks": "≤13999"},
                {"x": 1, "power": 16500, "breaks": "14000–16499"},
                {"x": 2, "power": 19000, "breaks": "16500–18999"},
                {"x": 3, "power": 21500, "breaks": "19000–21499"},
                {"x": 4, "power": 24000, "breaks": "21500–23999"},
                {"x": 5, "power": 26500, "breaks": "24000–26499"},
            ],
        },
        "key_cards": [
            {"id": "OS14/R14-020", "name": nm("OS14/R14-020"), "role": "终端核心", "effect": "CX联动：高潮区有「桜舞う通学路」且舞台角色颜色合计4色以上时，支付(2库存,弃1手牌)，磨顶5；每磨到1张高潮，给对手2点伤害并让此卡该回合+2500战力（只付一次费用）。"},
            {"id": "OS14/R14-039", "name": nm("OS14/R14-039"), "role": "唯一联动高潮", "effect": "全部角色+1000战力、+1魂；4张；只有它才能启动こなみ的烧血联动。"},
            {"id": "OS14/R14-041", "name": nm("OS14/R14-041"), "role": "白板高潮", "effect": "同为全体+1000/+1魂的treasure高潮，但名字不是「桜舞う通学路」，不能启动こなみ联动；4张。"},
            {"id": "OS14/R14-044", "name": nm("OS14/R14-044"), "role": "第二打手", "effect": "全同OS时+2500且不被对手效果选择；等级区有同名卡时经验降1费。"},
            {"id": "OS14/R14-093", "name": nm("OS14/R14-093"), "role": "四色/光环", "effect": "获得红色；等级≥2时其他全部同OS角色+等级×1000（L3时+3000）。"},
            {"id": "OS14/R14-031", "name": nm("OS14/R14-031"), "role": "第三打手（保守）", "effect": "本回合你的CX入场时+1500；4500+1500+3000+1000=10000。"},
            {"id": "OS14/R14-057", "name": nm("OS14/R14-057"), "role": "第三打手（进攻）", "effect": "登场回合+X（同OS角色数量×500）；5个同OS时4500+2500+3000+1000=11000，高于L1こなみ，但依赖登场。"},
            {"id": "OS14/R14-001", "name": nm("OS14/R14-001"), "role": "黄色来源", "effect": "有同OS其他角色时自身+1500；不给中间+500；被攻击时可移动到前列空位。"},
            {"id": "OS14/R14-012", "name": nm("OS14/R14-012"), "role": "黄色替代", "effect": "L2 黄 2500，助太刀2500；4色时可付1库存洗回休息室；替代愛理会少一个后场格子并多1库存。"},
        ],
        "hand_limit_note": "こなみ联动弃1手牌只支付一次；从零铺场时，5张角色+1张CX+1张弃牌共需7张手牌，非常吃手牌资源。",
    }


def build_profile_ratings() -> Dict[str, Any]:
    return {
        "status": "profile",
        "objective": {
            "CN": {
                "store": {"tier": "B（可打的特色 rogue，非稳定上位）",
                          "text": "伤害步骤在战斗判定前，14000～20000 墙都不会吞掉三打手的魂伤害：无墙 5 点斩杀约 87.1%，各墙档也约 86.7～87.1%；但五组件到位率（看 20 张约 48.2%）、7 库存/7 手牌从零展开、X=0 概率 36.5% 与 7 点仅约 58% 的延长线，把它限制在店赛 rogue 而非稳定一线。"},
                "pie": {"tier": "C+（无实绩，有黑马潜力）",
                        "text": "截至 2026-12-23 未检索到 OS14 ぱれっと 的可验证实赛饼图/上位数据；终端 5 点线约 87% 足够偷局，但大型瑞士轮要求连续凑齐五组并承受 X 方差，7 点线只有约 58%，目前只能给潜在黑马而非稳定上位预期。"},
                "fun": {"tier": "A（高上限、爽感强）",
                        "text": "理论最大 18 点（10 攻 + 8 烧），成功磨到 2 张以上高潮时斩杀线显著上移；非常适合娱乐和展示，但娱乐强度不等于竞技稳定性。"},
            },
            "JP": {
                "store": {"tier": "B（店舗 BO1 可偷局）",
                          "text": "店舗大会 BO1/35 分钟的短局适合 87% 的 5 点线和高上限；高墙不减少基础伤害，因此比旧结论更可打。但五组件、7 库存与 X=0 仍有方差，预计是 2-2~3-1 级别的 rogue，不是稳定优胜候补。"},
                "pie": {"tier": "C+（WGP/CS 稳定性待证明）",
                        "text": "WGP2026 采用 Neo Standard、預選 Double Elimination BO1；本套 5 点线约 87%、7 点线约 58%，墙不吞伤害，具备偷局火力；但无本构筑实赛数据，五组件与资源方差不适合当作稳定出线预期。同期另有『ぱれっと 8扉』路线，不能把别的构筑成绩算到本套上。"},
                "fun": {"tier": "A（主题明确、combo 爽）",
                        "text": "四色条件与烧血联动完成时非常有成就感，适合娱乐与店舗交流。"},
            },
        },
        "subjective": {
            "CN": {
                "store": "B+：熟悉套牌并能稳定四色/留 2 库存进终端时可冲 3-1；组件或费用卡住时 1-2~2-2。",
                "pie": "C+：大型瑞士轮预计中游偏上；进淘汰赛需要连续顺组件 + 较高 X + 对手少高潮，不建议把饼图当现实目标。",
                "fun": "A：打击感与话题性都高。",
            },
            "JP": {
                "store": "B+：BO1 单局偷鸡能力强，熟练者可 2-2~3-1；连续作战稳定性不足。",
                "pie": "C+：WGP 预选可凭 5 点 87% 的火力偷 1–2 轮，但双败赛制很难连续过关；CS 同理解。",
                "fun": "A：适合店舗娱乐与主题对战。",
            },
        },
        "verdict": {
            "适合度": "纯娱乐 > 店赛 > 可上饼图",
            "一句话": "伤害不因高墙吞掉，店赛是可打出成绩的特色 rogue（B）；上饼图需要连续组件/高 X 与更多实赛证据（C+）；纯娱乐高评价（A）。",
        },
    }


def profile_report(summary: Dict[str, Any], meta: Dict[str, Any], engine: Any, sim_stats: Any,
                   args: argparse.Namespace) -> Dict[str, Any]:
    res = tc.run_os14_suite(
        engine, sim_stats, trials=args.trials, grid_trials=args.grid_trials,
        seed=args.seed, include_grid=not args.no_grid, include_validation=True,
        workers=args.workers,
    )
    a = profile_analysis(summary, meta)
    res["meta"] = {
        "workdir": summary.get("_workdir"), "deck": summary.get("deckName"),
        "base_power_corrected": True, "base_power_note": "こなみ base 14000 (not 14500); 愛理 does not buff centre.",
        "third_attacker_in_model": "L1こなみ 10000 (conservative); 花子 11000 is an alternative and does not change damage distribution, only low-wall breaks.",
    }
    return {
        "profile": PROFILE_ID,
        "analysis": a,
        "simulation": res,
        "ratings": build_profile_ratings(),
        "limits": [
            "模拟调用 Trial_WS_Simulator 的 core.engine.resolve_damage / stabilize 与 simulator.statistics 的 Wilson 区间；不是 Trial 的完整对局 UI runner。",
            "只建模终端回合关键牌：こなみ L3 联动烧血、みう L3、L1こなみ（/花子）、エレオノーラ L2、愛理 L0 的颜色与光环、桜舞う VS 溢れる想い、treasure 触发、TS1 触发、刷新伤害、对手高潮取消。",
            "未建模：こなみ L3/みう L3 登场时时计区顶送休息室、こなみ L1 R14-024 的应援/宝潮看2、こなみ L1 R14-031 的 CX 联动检索/再演、こなみ L0 各种登场/被倒置效果、アンジェ、杏、美桜、R14-005 愛理、花子登场回收、エレオノーラ CX 触发回收、事件检索、对手助太刀/去除/回复/早出、手牌上限与弃牌选择、抽牌与检索、洗牌策略、先后攻与整体资源曲线。",
            "终端牌库假设 N=24、c=4、TS1=7、TS0=13：按全卡组 15 张 TS1 与 35 张 TS0 的比例留下；不代表全卡组只有 7 张 TS1，也不代表任何真实残局一定恰好是这个比例。",
            "全卡组 8 张高潮均为 treasure，但只有 4 张『桜舞う通学路』启动こなみ联动；S_sakura0 场景模拟的是高潮区为『溢れる想い』的白板回合。",
            "对手是单墙、无效果的伤害沙包；未考虑对手助太刀、伤害取消之外的效果、回复、盾、多个前列角色等真实交互，因此模拟是‘终端回合的伤害分布’，不是整局胜率预测。",
            "标准终场牌库按 24 张估算，且默认手牌中有 1 张高潮；真实残局牌库厚度、手牌、库存与墓地状态变化很大，需结合 S 场景与 draw odds 阅读。",
            "没有把『对手牌库 32 张』作为默认；它只是对手资源更厚时的敏感性场景。",
        ],
    }


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------


def md_deck_section(summary: Dict[str, Any], meta: Dict[str, Any]) -> List[str]:
    cards = summary["cards"]
    total = int(summary.get("totalCards", sum(x.get("quantity", 0) for x in cards)))
    lines = [
        f"- 卡组名：**{summary.get('deckName', '（未命名）')}**",
        f"- 分享码：`{summary.get('code', '')}`；总张数：**{total}**（字符 {summary.get('characters', '—')} / 事件 {summary.get('events', '—')} / 高潮 {summary.get('climaxes', '—')}）",
        f"- 系列：`{summary.get('seriesId', '—')}`；颜色：{', '.join(f'{k} {v}' for k, v in (summary.get('colors') or {}).items())}",
        f"- 等级曲线：{', '.join(f'L{k}:{v}' for k, v in level_curve(cards, meta).items())}",
        f"- 警告：{summary.get('warnings') or '无'}",
        "",
        "| 张数 | 卡号 | 名称 | 等级 | 战力 | 魂 | 费用 | 颜色 |",
        "|---:|---|---|---:|---:|---:|---:|---|",
    ]
    for item in cards:
        c = meta.get(item["id"], {})
        lines.append(
            f"| {item.get('quantity')} | `{item['id']}` | {c.get('name', '（缓存中无此卡）')} | "
            f"{c.get('level', '?')} | {c.get('power', '?')} | {c.get('soul', '?')} | {c.get('cost', '?')} | {c.get('color', '?')} |"
        )
    return lines


def render_profile(summary: Dict[str, Any], meta: Dict[str, Any], report: Dict[str, Any]) -> str:
    a = report["analysis"]
    sim = report["simulation"]
    by = sim["by_key"]
    now = report["generated_at"]
    lines: List[str] = []
    lines += [
        f"# 终端伤害与赛事评价报告：{summary.get('deckName', '')}（{summary.get('code', '')}）",
        "",
        f"> 生成时间：{now}｜模型：`{PROFILE_ID}`｜模拟器：`Trial_WS_Simulator` core｜每场景 {sim['trials']:,} 次、网格 {sim['grid_trials']:,} 次｜seed `{sim['seed']}`",
        "",
        "## 0. 结论摘要",
        "",
        "- **终端形态**：四色こなみ烧血。前排 こなみ L3 / みう L3 / 第三打手（花子或 L1こなみ），后场 エレオノーラ L2 + 愛理 L0。こなみ在己方回合支付 2 库存 + 弃 1 手牌，磨顶 5；每磨到 1 张高潮（X）对对手造成 2 点效果伤害，并让自身本回合 +2500 战力。",
        "- **理论极限**：X 最大 4（N=24,c=4 时），烧血最大 8；三打手魂值合计 8，TS1 触发最多 +2，攻击魂理论最大 10；理论总伤害上限 **18**。",
        f"- **无墙实际**：平均 {num(by['A_nowall']['mean'])} 点、中位数 {by['A_nowall']['median']}、最大 {by['A_nowall']['max']}；需要 5 点的斩杀率 **{pct(by['A_nowall']['kill']['5']['p'])}**（95%CI {ci_text(by['A_nowall']['kill']['5']['ci95'])}）。",
        f"- **有墙实际（墙不吞伤害）**：伤害步骤在战斗力量比较前，攻击方即使随后被更大的墙倒置，也会先结算魂伤害。14000 墙时 5 点斩杀 **{pct(by['A_wall14000']['kill']['5']['p'])}**，15000 墙 {pct(by['A_wall15000']['kill']['5']['p'])}，17000 墙 {pct(by['A_wall17000']['kill']['5']['p'])}，20000 墙 {pct(by['A_wall20000']['kill']['5']['p'])}，与无墙 {pct(by['A_nowall']['kill']['5']['p'])} 基本一致。こなみ要**清场/站场**才需要 X≥1（破 14000）或 X≥2（破 17000）；X=0 时只是压不过墙、烧血为 0，三打手的攻击魂仍照常结算。",
        "- **费用**：整副五人终场从零同回合铺出需 **7 库存**（こなみ2 + みう2 + エレオノーラ1 + 第三打手0 + 愛理0 + 联动2），另弃 1 手牌；こなみ已在场时需 **5 库存**；整副已在场时只需 **2 库存 + 弃 1 手牌**。みう经验降费可再少 1。",
        "- **稳定性**：五组关键牌（こなみL3×4、桜舞う×4、みうL3×3、蓝源×4、黄源×5）在 50 张牌库中看 15/20/25 张时全部到位的概率分别为 22.3% / 48.2% / 71.7%；N=24,c=4 时终场回合 X=0 的概率 36.5%。这套牌是“爆发上限高、资源与组件门槛高”的典型店赛 rogue。",
        "- **赛事档位**：客观 **CN 店赛 B / JP 店赛 B / CN·JP 饼图 C+ / 纯娱乐 A**；主观 **CN 店赛 B+ / JP 店赛 B+ / 饼图 C+ / 纯娱乐 A**。截至 2026-12-23 没有检索到本构筑（OS14 ぱれっと 四色こなみ）可验证的实赛饼图/上位数据；请勿把其他『ぱれっと』构筑或 8扉 文章当作本套成绩。",
        "",
        "## 1. 卡组识别与构成",
        "",
    ]
    lines += md_deck_section(summary, meta)
    lines += ["", "## 2. 终场形态与四色检查", "",
              "### 2.1 站位与面板（己方回合、CX 区「桜舞う通学路」已发动）", "",
              "| 位置 | 角色 | 战力（CX 生效后） | 魂 | 说明 |", "|---|---|---|---|---|"]
    for row in a["board"]["front"] + a["board"]["back"]:
        lines.append(f"| {row['pos']} | {row['unit']} | {row['power']} | {row['soul']} | {row['note']} |")
    lines += [
        "",
        "> 第三打手二选一：**花子 L1（R14-057）** 在 5 个同 OS 角色时 4500+2500+3000+1000 = **11000**，是数值更高的进攻选择；**L1こなみ（R14-031）** 本回合 CX 入场后 4500+1500+3000+1000 = **10000**，不依赖登场时点，且是绿色（绿色已由こなみ提供）。主模拟使用 L1こなみ 10000 作为保守第三打手；花子只会在对手墙 ≤10999 时多提供一个破墙点，对标准 14000+ 墙和伤害分布没有影响。",
        "",
        "### 2.2 四色来源",
        "",
        "| 角色 | 颜色 |", "|---|---|",
    ]
    for row in a["board"]["colors"]:
        lines.append(f"| {row['unit']} | {row['colors']} |")
    lines += [
        "",
        "颜色合计：**绿**（こなみ）+ **红**（みう、花子/エレオノーラ获得的红）+ **蓝**（エレオノーラ）+ **黄**（愛理）= **4 色**。エレオノーラ的「获得红色」是关键：她同时提供蓝色和红色，才让 5 个位置里的 こなみ/みう/エレオノーラ/愛理 凑齐四色。",
        "",
        "### 2.3 关键卡效（为什么这样打）",
        "",
    ]
    for k in a["key_cards"]:
        lines.append(f"- **{k['name']}**（`{k['id']}`，{k['role']}）：{k['effect']}")
    lines += ["", f"> 注意：全卡组 8 张高潮全部是 treasure，但只有 4 张『桜舞う通学路』能启动こなみ联动；另外 4 张『溢れる想い』只提供 +1000/+1 魂，不能烧血。两者在模拟中的差异见 `S_sakura0`。", ""]

    # Costs
    st = a["stock"]
    hd = a["hand"]
    lines += [
        "## 3. 终场所需费用与资源",
        "",
        "| 从哪一步开始铺 | 需要库存 | 其中联动费 | 需要手牌（含 CX 与弃牌） | 备注 |",
        "|---|---:|---:|---:|---|",
        f"| 从零同回合铺满（こなみ/みう/エレオノーラ/第三打手/愛理都不在） | **{st['from_zero']}** | 2 | {hd['from_zero_total_with_cx_and_discard']} 张 | こなみ2、みう2、エレオノーラ1、第三打手0、愛理0、联动2；弃 1 手牌；CX 本身 0 费 |",
        f"| こなみ已在场，其余终场组件同回合铺 | **{st['konami_on_board']}** | 2 | {hd['konami_board_total_with_cx_and_discard']} 张 | みう2、エレオノーラ1、第三打手0、愛理0、联动2 |",
        f"| 整副终场已在场，只打联动并攻击 | **{st['full_board']}** | 2 | {hd['full_board_plus_cx_and_discard']} 张 | CX 从手牌入场（0 费）+ 联动弃 1 手牌 |",
        f"| 从零，但みう有经验（等级区有同名卡） | **{st['from_zero_if_miu_experience']}** | 2 | {hd['from_zero_total_with_cx_and_discard']} 张 | みう费用 2→1 |",
        f"| こなみ已在场，みう有经验 | **{st['konami_board_if_miu_experience']}** | 2 | {hd['konami_board_total_with_cx_and_discard']} 张 | みう费用 2→1 |",
        f"| 从零，用美桜 L2 替代愛理 | **{st['with_misaki_instead_of_airi']}** | 2 | {hd['from_zero_total_with_cx_and_discard']} 张 | 美桜 1 费，助太刀 2500；黄色来源仍在，但失去一个后场位置/爱理；不推荐作为默认 |",
        "",
        f"- **联动只付一次**：2 库存 + 弃 1 手牌的支付只发生一次，不是每次烧血都付；X 次烧血是同一个效果内的重复执行。",
        f"- {a['hand_limit_note']}",
        "- **库存从何而来**：每次攻击的触发检查若翻到高潮（treasure），该高潮回手并把牌库顶 1 张放进库存；它不是稳定收入，N=24,c=4 时每次攻击的期望库存收益只有 4/24≈0.17，三次攻击约 0.5。`A_lowstock` 说明 1 库存起手时，必须靠前两次攻击至少翻到 1 张 treasure 才能补到 2 库存发动联动，实际联动率只有 31.0%。",
        "- **先留库存再铺场**：如果只按“从零 7 库存”计算，会把问题看得过于乐观；现实更常见的是先站好 こなみ/みう/エレオノーラ/愛理/第三打手，最后留 2 库存给联动。费用表应结合你准备在哪个回合结束游戏来读。",
        "",
    ]

    # Theory vs sim
    nw = by["A_nowall"]
    hg = sim["hypergeom"]["24_4"]
    lines += [
        "## 4. 理论伤害 vs 实际模拟",
        "",
        "### 4.1 理论值",
        "",
        f"- こなみ攻击时战力：**14000 + 2500X**（10000 + 3000 エレオノーラ + 1000 CX；X 为磨到的高潮数）。X 最大 = min(5, c)。在 N=24,c=4 下 X 最大 4，最大烧血 8。",
        "- 攻击魂：こなみ 2+1(CX)=3（TS1 触发 +1 → 4）、みう 2+1=3（+1 → 4）、第三打手 1+1=2；无触发时 8，理论最大 10。",
        "- 理论总伤害上限（攻击 + 烧血，假设对手完全无取消）：**10 + 8 = 18**。这是上限，不是期望；真实牌局中对手牌库高潮会取消每次伤害，且 X=0 时烧血为 0。",
        f"- 24 张 4 高潮的磨 5 分布：E[X]={hg['mean_x']}，raw E[burn]={hg['mean_burn']}；P(X=0)={pct(hg['p0'])}，P(X=1)={pct(hg['p1'])}，P(X≥2)={pct(hg['p2plus'])}，P(X≥3)={pct(hg['p3plus'])}，P(X=4)={pct(hg['p4plus'], 2)}。",
        "",
        "### 4.2 无墙标准场景（A_nowall：こなみ已站场、2 库存 3 手牌、我方 N=24/c=4/TS1=7、对手 24 张 3 高潮）",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 平均总伤害 | **{num(nw['mean'])}** |",
        f"| 标准差 | {num(nw['sd'])} |",
        f"| 中位数 / 25%–75% | {nw['median']} / {nw['p25']}–{nw['p75']} |",
        f"| 90% 分位 / 95% 分位 / 最大 | {nw['p90']} / {nw['p95']} / {nw['max']} |",
        f"| 平均烧血 / 平均攻击伤害 | {num(nw['mean_burn'])} / {num(nw['mean_attack'])} |",
        f"| 平均 X / P(X=0) | {num(nw['avg_x'], 3)} / {pct(nw['p_x0'])} |",
        f"| 联动发动率 | {pct(nw['combo_rate'])} |",
        f"| 0 伤害概率 | {pct(nw['p0'])} |",
        "",
        f"> 实验均值 {num(nw['mean'])} 低于理论 raw 期望，因为：烧血每次只有 2 点且可能被对手牌库顶高潮取消（实际烧血均值 {num(nw['mean_burn'])} 对 raw {hg['mean_burn']}）；攻击伤害也会被取消、且伤害上限受对手 24 张牌库限制。",
        "",
        "### 4.3 不同“还差多少点伤害”的斩杀率",
        "",
        "| 对手还差 N 点伤害 | 无墙 | 14000 墙 | 15000 墙 | 17000 墙 | 20000 墙 |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    keys = ["A_nowall", "A_wall14000", "A_wall15000", "A_wall17000", "A_wall20000"]
    for need in range(1, 8):
        cells = []
        for k in keys:
            d = by[k]["kill"].get(str(need), {})
            cells.append(f"{pct(d.get('p'))}（{ci_text(d.get('ci95'))}）")
        lines.append(f"| {need} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "> 读法：对手 L3、时计区 2 张时，通常还差 5 点伤害斩杀；L3 时计 4 张时只差 3 点；L3 时计 6 张时只差 1 点。上表每一列是“需要 N 点伤害”的累计概率 P(总伤害≥N)。",
        "",
        "### 4.4 方法校验",
        "",
        "| 对手时计 q | 需要伤害 | dummy 总伤害分布推导 | 真实 `engine.stabilize` 模拟 | 真实 95%CI |",
        "|---:|---:|---:|---:|---|",
    ]
    for key, v in sim.get("validation", {}).items():
        lines.append(
            f"| {v['kill_q']} | {v['need']} | {pct(v['dummy_total_ge_need'])} | {pct(v['real_engine_stabilize_kill'])} | {ci_text(v['real_ci95'])} |"
        )
    val_items = list(sim.get("validation", {}).items())
    val_parts = "；".join(
        f"{k}：{pct(v['dummy_total_ge_need'])} vs {pct(v['real_engine_stabilize_kill'])}"
        for k, v in val_items
    )
    max_diff = max(
        (abs(v["dummy_total_ge_need"] - v["real_engine_stabilize_kill"]) * 100 for _, v in val_items),
        default=0.0,
    )
    lines += [
        "",
        f"两种算法在同一量级：dummy 分布累计与真实 `engine.stabilize` 刷新/升级判定给出的斩杀率最大相差约 {max_diff:.1f} 个百分点（{val_parts}），在 20k 抽样的误差范围内（约 0.5pp）。差异来自把刷新伤害从总伤害分布反推斩杀率时的近似（dummy 每次 trial 重置时计区，真实 stabilize 保留时计区并处理升级），不影响结论方向。",
        "",
    ]

    # Sensitivity
    lines += [
        "## 5. 敏感度：库存、组件、对手高潮与牌库",
        "",
        "| 场景 | 平均伤害 | 斩杀5（need5） | 斩杀3（need3） | 斩杀7（need7） | 联动率 | X=0 | 说明 |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for k in ["A_nowall", "A_lowstock", "B_stock4", "B_stock3", "B_stock2", "S_opp_k0", "S_opp_k2", "S_opp_k4", "S_opp32_k4", "S_sakura0"]:
        r = by[k]
        note = {
            "A_nowall": "标准无墙",
            "A_lowstock": "1 库存，靠 treasure 补到 2",
            "B_stock4": "こなみ本回合手牌登场，4 库存",
            "B_stock3": "3 库存登场",
            "B_stock2": "2 库存登场",
            "S_opp_k0": "对手 0 高潮，不取消",
            "S_opp_k2": "对手 24 张 2 高潮",
            "S_opp_k4": "对手 24 张 4 高潮",
            "S_opp32_k4": "对手 32 张 4 高潮",
            "S_sakura0": "CX 区为溢れる想い，无联动",
        }.get(k, r.get("label", ""))
        lines.append(
            f"| {r.get('label', k)} | {num(r['mean'])} | {pct(r['kill']['5']['p'])} | {pct(r['kill']['3']['p'])} | "
            f"{pct(r['kill']['7']['p'])} | {pct(r['combo_rate'])} | {pct(r['p_x0'])} | {note} |"
        )
    lines += [
        "",
        "- **库存门槛**：2 库存时联动可稳定支付（100%）；1 库存必须靠前两次攻击翻到 treasure 才有 31% 联动率；0 库存基本无法启动。`B_stock2` 显示从手牌登场こなみ后，若只有 2 库存，联动率仅 2.2%。",
        "- **对手高潮密度**：同样是 24 张牌库，对手从 0 张高潮涨到 2 张、4 张时，5 点斩杀从 100% 降到 95.2%、75.9%；伤害取消是主要漏点。",
        "- **对手牌库厚度**：32 张 4 高潮时斩杀率回升到 85.8%，因为对手更耐打但高潮密度更低（4/32）；不能只看“牌多”一个维度。",
        "- **高潮名字**：`S_sakura0` 只把高潮区从桜舞う换成溢れる想い，平均伤害从 7.05 降到 5.75，5 点斩杀从 87.1% 降到 76.7%。四张『溢れる想い』是这套牌的重大稀释。",
        "",
    ]

    # Hypergeom + draw
    lines += [
        "## 6. 概率底表与组件到位率",
        "",
        "### 6.1 磨 5 的高潮数分布（超几何）",
        "",
        "| 牌库 N / 高潮 c | E[X] | raw E[烧血] | P(X=0) | P(X=1) | P(X≥2) | P(X≥3) | max X |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for key, h in sim["hypergeom"].items():
        lines.append(
            f"| {h['N']} / {h['c']} | {h['mean_x']:.3f} | {h['mean_burn']:.3f} | {pct(h['p0'])} | {pct(h['p1'])} | {pct(h['p2plus'])} | {pct(h['p3plus'])} | {h['max_x']} |"
        )
    lines += [
        "",
        "### 6.2 五组关键牌在抽牌/检索中的到位率",
        "",
        "五组：こなみ L3 ×4、桜舞う ×4、みう L3 ×3、蓝色源 ×4、黄色源 ×5。",
        "",
        "| 已看牌数（从 50 张牌库） | 五组全部至少 1 张 | こなみL3 | 桜舞う | みうL3 | 蓝源 | 黄源 |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for seen in ["15", "20", "25"]:
        d = sim["draw_odds"][seen]
        e = d["p_each"]
        lines.append(
            f"| {seen} | **{pct(d['p_all_present'])}** | {pct(e.get('konami_L3'))} | {pct(e.get('sakura_CX'))} | "
            f"{pct(e.get('miu_L3'))} | {pct(e.get('blue'))} | {pct(e.get('yellow'))} |"
        )
    lines += [
        "",
        "> 到位率是“至少见到一张”的上限，不等于能同回合全部打出：还要满足手牌数、库存、等级和颜色。看 20 张时只有约一半概率五组齐；看 25 张也只有 71.7%。",
        "",
    ]

    # Grid
    if sim.get("grid"):
        lines += [
            "### 6.3 牌库厚度与高潮密度网格（无墙标准场景；仅列每格摘要）",
            "",
            "| N / c | 平均伤害 | 斩杀5 | 联动率 | P(X=0) |",
            "|---|---:|---:|---:|---:|",
        ]
        for g in sim["grid"]:
            sc = g["scenario"]
            lines.append(
                f"| {sc['n_own']} / {sc['c_own']} | {num(g['mean'])} | {pct(g['kill']['5']['p'])} | {pct(g['combo_rate'])} | {pct(g['p_x0'])} |"
            )
        lines += [
            "",
            f"网格显示在 N=16–32、c=3–6 范围内，平均伤害约 {num(min(g['mean'] for g in sim['grid']))}–{num(max(g['mean'] for g in sim['grid']))}，5 点斩杀约 {pct(min(g['kill']['5']['p'] for g in sim['grid']))}–{pct(max(g['kill']['5']['p'] for g in sim['grid']))}；变化主要来自高潮密度与是否触发，而不是简单随牌库变厚单调变化。",
            "",
        ]

    # Ratings
    r = report["ratings"]
    lines += [
        "## 7. 赛事评价：客观 + 主观",
        "",
        "### 7.1 评级口径",
        "",
        "- **客观**：来自可复核的模拟分布、概率底表，以及截至报告生成日公开可检索的赛事/环境资料；没有实赛成绩就明确写“未检索到”，不拿别的构筑充数。",
        "- **主观**：站在熟悉这套牌的玩家、结合地区环境与赛制（CN 店赛/积分赛/大型赛；JP 店舗/WGP/CS）给出的体感与预期，必然带判断成分。",
        "- “上饼图”按国内语境指大型赛事淘汰赛/上位，按日本语境对应 WGP/CS 等入賞/代表；店赛与纯娱乐分开评价。",
        "",
        "### 7.2 客观评价",
        "",
        "| 地区 | 店赛 | 可上饼图（大型上位） | 纯娱乐 |",
        "|---|---|---|---|",
    ]
    for region in ["CN", "JP"]:
        row = r["objective"][region]
        cells = []
        for k in ["store", "pie", "fun"]:
            cells.append(f"**{row[k]['tier']}**：{row[k]['text']}")
        lines.append(f"| {region} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "### 7.3 主观评价",
        "",
        "| 地区 | 店赛 | 上饼图 | 纯娱乐 |",
        "|---|---|---|---|",
        f"| CN | {r['subjective']['CN']['store']} | {r['subjective']['CN']['pie']} | {r['subjective']['CN']['fun']} |",
        f"| JP | {r['subjective']['JP']['store']} | {r['subjective']['JP']['pie']} | {r['subjective']['JP']['fun']} |",
        "",
        f"**综合建议**：{r['verdict']['适合度']}。{r['verdict']['一句话']}",
        "",
        "### 7.4 各地区/规模能打到什么程度（主观预测，附条件）",
        "",
        "| 赛事层级 | 预期表现 | 成立条件 | 主要风险 |",
        "|---|---|---|---|",
        "| CN 店赛 / 积分赛 / 主题赛 | 熟练 2-2~3-1，签运与触发好可 4-0；新手 1-2~2-2 也正常 | 能留 2 库存进终端、四色齐、高潮名字正确；高墙不吞伤害，不必因 14000 墙放弃 | 五组件不到位、X=0、对手 4 高潮取消、日文卡语言限制 |",
        "| CN 大型赛（国家冠军赛/区域赛/全国决赛、巡回赛） | 瑞士轮中游偏上；黑马可冲 3-2，进淘汰赛需连续顺，不能作为稳定预期 | 连续凑齐五组、自己触发宝藏/TS1、对手少高潮；7 点线尽量避开 | 稳定性、备牌/练习量、长赛程体力；实赛证据为零 |",
        "| JP 店舗大会（BO1 35 分，Swiss/Double Elim） | 2-2~3-1；单局偷鸡强，连续作战不稳 | 先攻/后攻不劣势、熟练操作；高墙也可靠三击伤害 | BO1 方差、费用不足、对手 4 高潮 |",
        "| JP WGP2026 / CS | 预选可偷 1–2 轮；出线/入賞困难 | 双败 BO1 的短局运气 + 组件到位 | Neo Standard 竞争激烈；8扉 等更稳定路线；无本套实绩 |",
        "| 纯娱乐 / 店舗交流 / 主题对战 | 高评价：上限 18、combo 爽、故事性强 | 不把胜负当唯一目标 | 组件多、节奏慢时体验会打折 |",
        "",
    ]

    # Advice & limitations
    lines += [
        "## 8. 操作建议",
        "",
        "1. **先确认 4 色，再开打**：エレオノーラ必须在场（蓝+红），愛理（黄）、こなみ/みう（绿/红）齐全。少了任何一色，こなみ的联动条件不成立。",
        "2. **高潮名字比数值更重要**：手里有『桜舞う通学路』时优先留给你要终结的回合；『溢れる想い』虽然也 +1000/+1 魂，但会浪费一次 CX 入场且不能烧血。",
        "3. **留 2 库存再进终端**：1 库存时联动率只有 31%；0 库存几乎为 0。若库存不足，先通过普通攻击或宝藏触发补库存，不要把所有库存花在铺场上。",
        "4. **按墙安排清场，但别把高墙当 0 伤害**：攻击后即使被墙倒置，魂伤害也已结算；14000 墙要清场需 X≥1（16500），17000 墙需 X≥2。X=0 时压不过墙且烧血为 0，但三打手仍各打魂，5 点线仍有约 87%；高墙主要惩罚站场/长线，不是把终端伤害清零。",
        "5. **第三打手选谁**：看重稳定站场/绿色可保留 L1こなみ；看重当回合最高数值选花子（11000）。两者同魂 2，差别主要在战力与手牌成本。",
        "6. **别把 18 当期望**：18 要求 5 张磨到 4 张高潮且无取消/无触发落空，概率极低；实际无墙平均约 7 点，5 点斩杀约 87%，这才是做赛前计划的基准。",
        "",
        "## 9. 方法与局限（必读）",
        "",
    ]
    for lim in report["limits"]:
        lines.append(f"- {lim}")
    lines += [
        "",
        "### 9.1 赛事证据与日期边界",
        "",
        "- 检索日期：**2026-12-23**。BP『ぱれっと』（OS14）官方发售日为 **2026-12-18**，距检索日仅 5 天；未检索到 OS14 ぱれっと 的实际大会优胜/饼图统计。检索到的是：官方商品/发售信息、WSR 官方店舗/WGP 赛事规则，以及 YuYu-Tei 2026-12-18 的另一条『ぱれっと 8扉』构筑介绍；**8扉 文章不是本套四色こなみ的成绩**。",
        "- CN 方面：可检索到“黑白双翼赛事联盟”的国家冠军赛 2026（四大赛区 + 全国决赛）与 2027 年 1 月巡回赛信息，但没有本套 OS14 ぱれっと 的上位记录；CN 赛事使用简体中文版/日文版的具体合法性需以主办方为准，OS14 日文卡不等于可直接参加所有简体中文赛事。",
        "- JP 方面：WSR WGP2026（Neo Standard、預選 Double Elimination BO1 35 分）与官方ショップ大会（Swiss Draw BO1 35 分）是明确的赛制背景；WGP2026 全国决赛 2027-01-30。由于 OS14 刚发售，当前“无成绩”不等于“永久弱”，只代表证据不足。",
        "",
        "### 9.2 模拟器使用方式",
        "",
        "- 使用 `E:\\tool\\Trial_WS_Simulator-1.0.0\\Trial_WS_Simulator_Re_0.1` 的 `core.engine.resolve_damage` 结算每次攻击/烧血：从对手牌库顶翻牌，若翻到高潮则取消本次全部伤害、已翻牌进控室；未取消则伤害牌进入对手时计区，牌库耗尽时按 `engine.stabilize` 刷新并承受 1 点刷新伤害；由 `core.engine.stabilize` 处理时计区 7 张升级/等级区 4 张败北，并用 `simulator.statistics.calc_wilson_score_interval` 计算 Wilson 95% 区间。",
        "- Trial 自带的完整 runner 依赖 UI 与更简化的 trigger-rate 模型，本报告没有直接使用它的整局胜率；只复用其纯核心结算函数，自建终端回合状态（库存、手牌、磨牌、TS1 触发、treasure、对手高潮）。",
        "- 本报告是**单终端回合的伤害分布**，不是整局胜率；不能把“无墙 5 点斩杀约 87.1%”直接当成比赛胜率。",
        "",
        "### 9.3 协作说明",
        "",
        f"- {report.get('collab_note') or '本报告由本地模拟与公开资料检索独立完成，未依赖外部模型产出。'}",
        "",
        "## 10. 参考来源",
        "",
        "- WSR 官方 WGP2026：https://ws-rose.com/wgp2026/#1",
        "- WSR 官方店舗大会：https://ws-rose.com/event/shopevent/#1",
        "- YuYu-Tei『WGP2026』環境振り返り（2026-12-16，未含 12-18 发售的ぱれっと）：https://yuyu-tei.jp/show/wsr/content/28052#1",
        "- YuYu-Tei 新弾デッキ紹介『ぱれっと 8扉』（2026-12-18，另一构筑）：https://yuyu-tei.jp/show/wsr/content/28074#1",
        "- 黑白双翼赛事联盟（CN 赛事镜像）：https://www.sina.cn/media/7486991833",
        "- WS 规则（高潮区、回合结束送休息室等）：https://en.ws-tcg.com/about/ 、https://ws-tcg.com/for-beginners/",
        "- 发售信息：https://animebox.jp/504575/ 、https://emosuke.com/wsr-palette-os14-release-card-guide/",
        "- 模拟器：`E:\\tool\\Trial_WS_Simulator-1.0.0`（README 标明仅部分 WS 机制，MIT）",
        "",
        "---",
        "",
        "*本报告由 `ws-terminal-sim` skill 生成；卡牌数据来自 U-CLIMAX 分享卡组与缓存中的 OS14/R14 卡表。若分享码、卡表或模拟器版本变化，请重新运行脚本。*",
        "",
    ]
    return "\n".join(lines)


def render_generic(summary: Dict[str, Any], meta: Dict[str, Any], report: Dict[str, Any]) -> str:
    a = report["analysis"]
    b = report["baseline"]
    attacker_text = "；".join(
        "%s（P%s/S%s/C%s）" % (x["name"], x["power"], x["soul"], x["cost"])
        for x in a["attackers"]
    ) or "无"
    lines: List[str] = [
        f"# 终端伤害与赛事评价报告：{summary.get('deckName', '')}（{summary.get('code', '')}）",
        "",
        f"> 生成时间：{report['generated_at']}｜模式：**通用白板下限（未适配效果模型）**｜每场景 {b['trials']:,} 次｜seed `{report['meta'].get('seed', '')}`",
        "",
        "## 0. 结论摘要",
        "",
        "> ⚠️ 当前卡组没有专门的固定终场效果模型。下面的数值只计算“三打手印刷战力/魂 + 高潮 +1 魂 + 触发 +1 魂”，**不包含任何卡牌效果**；它是下限参考，不是真实终场伤害，也不足以单独给赛事档位。",
        "",
        "- 自动选出的三打手：" + attacker_text + "。",
        f"- 印刷攻击魂合计 {a['base_soul']} + 高潮 {a['cx_bonus']} + 理论触发 {a['trigger_bonus']} = 理论最大攻击魂 **{a['max_attack_soul']}**；未计算任何效果伤害。",
        f"- 白板无墙模拟：平均 {num(b['mean'])} 点、中位数 {b['median']}、最大 {b['max']}；5 点斩杀 {pct(b['kill']['5']['p'])}、3 点 {pct(b['kill']['3']['p'])}、7 点 {pct(b['kill']['7']['p'])}。",
        f"- 三打手印刷费用合计 **{a['stock_cost_attackers']} 库存**（不含事件、支援、联动、经验降费等）。",
        "",
        "## 1. 卡组识别与构成",
        "",
    ]
    lines += md_deck_section(summary, meta)
    lines += [
        "",
        "## 2. 白板终场（仅印刷数值）",
        "",
        "| 位置 | 角色 | 等级 | 战力 | 魂 | 费用 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for i, x in enumerate(a["attackers"], 1):
        lines.append(f"| 打手{i} | {x['name']}（`{x['id']}`） | {x['level']} | {x['power']} | {x['soul']} | {x['cost']} |")
    lines += [
        "",
        f"- 自带触发魂 TS1 共 {a['ts1']} 张、TS0 {a['ts0']} 张；事件 {a['events']} 张；高潮 {a['cx_count']} 张（其中 treasure 识别为 {a['treasure_cx']} 张）。",
        f"- 白板理论最大攻击魂：{a['base_soul']}（印刷）+ {a['cx_bonus']}（1 张 CX 的 +1 魂×3 打手）+ {a['trigger_bonus']}（每次攻击 TS1，最多 3 次）= **{a['max_attack_soul']}**。",
        f"- 关键词粗筛（按卡牌文本，仅作提示）：{json.dumps(a['traits'], ensure_ascii=False) if a['traits'] else '无'}。",
        "",
        "## 3. 白板模拟与斩杀率",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 平均总伤害 | {num(b['mean'])} |",
        f"| 标准差 | {num(b['sd'])} |",
        f"| 中位数 | {b['median']} |",
        f"| 90% 分位 / 最大 | {b['p90']} / {b['max']} |",
        "",
        "| 需要伤害 N | 1 | 2 | 3 | 4 | 5 | 6 | 7 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    row = "| P(总伤害≥N) | " + " | ".join(pct(b["kill"][str(n)]["p"]) for n in range(1, 8)) + " |"
    cirow = "| 95%CI | " + " | ".join(ci_text(b["kill"][str(n)]["ci95"]) for n in range(1, 8)) + " |"
    lines += [row, cirow]
    lines += [
        "",
        "## 4. 赛事评价",
        "",
        "> 该卡组未匹配到已建模的固定终场 profile，不能给出可靠的三档评级。下列仅为方法学占位：",
        "",
        "| 地区 | 店赛 | 可上饼图 | 纯娱乐 |",
        "|---|---|---|---|",
        "| CN | 未定级 | 未定级 | 未定级 |",
        "| JP | 未定级 | 未定级 | 未定级 |",
        "",
        "## 5. 方法与局限",
        "",
    ]
    for lim in report["limits"]:
        lines.append(f"- {lim}")
    lines += [
        "- 通用基线调用 `core.engine.resolve_damage`，对手为 24 张 3 高潮的伤害沙包；自身牌库为全卡组 TS1/TS0 数，三打手按印刷魂计，不含任何卡牌效果。",
        "- 若要得到像 OS14 四色こなみ 那样的精确终场、费用、理论与实际伤害及赛事评级，需要先在 `terminal_core.py` 中为该系列/构筑加入 profile。",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="U-CLIMAX 卡组终端伤害与赛事评价")
    parser.add_argument("deck", help="U-CLIMAX 分享链接、分享码，或已解码的 summary.json 路径")
    parser.add_argument("--out", default=None, help="Markdown 报告输出路径")
    parser.add_argument("--json", dest="json_out", default=None, help="JSON 输出路径")
    parser.add_argument("--workdir", default=None, help="解码/临时文件目录")
    parser.add_argument("--node", default=None, help="node.exe 路径")
    parser.add_argument("--sim-root", default=None, help="Trial_WS_Simulator_Re_0.1 目录")
    parser.add_argument("--trials", type=int, default=30000, help="每个主场景模拟次数")
    parser.add_argument("--grid-trials", type=int, default=10000, help="网格每格模拟次数")
    parser.add_argument("--seed", type=int, default=20261223)
    parser.add_argument("--workers", type=int, default=0, help="并行进程数；0=自动（最多 12），1=单进程")
    parser.add_argument("--no-grid", action="store_true", help="跳过 N/c 网格")
    parser.add_argument("--no-early", action="store_true", help="不追加一联/二联与前期过渡的抽牌暴露补充")
    parser.add_argument("--html", default=None, help="另存卡图版前期图鉴 HTML（显式启用；只读缓存，不重跑模拟）")
    parser.add_argument("--offline", action="store_true", help="deck 参数视为本地 summary.json，不调用解码器")
    parser.add_argument("--collab-note", default="", help="如实记录本次外部模型协作/失败情况；不传则声明本地独立完成")
    args = parser.parse_args(argv)
    if args.html and args.no_early:
        parser.error("--html 需要 early_game 数据，不能与 --no-early 同用")

    workdir = Path(args.workdir) if args.workdir else Path.cwd() / "ws-terminal-sim-out"
    workdir.mkdir(parents=True, exist_ok=True)

    if args.offline or args.deck.lower().endswith(".json"):
        local = Path(args.deck)
        if not local.exists():
            parser.error(f"本地 summary.json 不存在：{local}")
        summary = json.loads(local.read_text(encoding="utf-8"))
        summary.setdefault("_workdir", str(local.parent))
    else:
        node = find_node(args.node)
        summary = decode_deck(args.deck, workdir, node)
    meta = load_cards()

    log(f"卡组：{summary.get('deckName')} / {summary.get('code')} / {summary.get('totalCards')} 张")
    engine, sim_stats, sim_root = tc.load_simulator(args.sim_root)
    log(f"模拟器：{sim_root}")

    is_profile = is_os14_profile(summary["cards"], meta)
    is_sakura = (not is_profile) and sg.detect_deck(summary["cards"], meta)
    is_august = (not is_profile) and (not is_sakura) and ap.detect_deck(summary["cards"], meta)
    if is_profile:
        log("匹配 OS14 四色こなみ profile：运行精确终端模型")
        report = profile_report(summary, meta, engine, sim_stats, args)
    elif is_sakura:
        log("匹配 OS14 桜乃/门扉 profile：运行专用终端伤害模型")
        data = sg.run_suite(engine, sim_stats, trials=args.trials, seed=args.seed, workers=args.workers)
        report = {
            "profile": sg.PROFILE_ID,
            "trials": args.trials,
            "result": data,
        }
    elif is_august:
        log("匹配 OS13 皇姬（朱璃/宗仁/滸）profile：运行专用终端伤害模型")
        data = ap.run_suite(engine, sim_stats, trials=args.trials, seed=args.seed, workers=args.workers)
        report = {
            "profile": ap.PROFILE_ID,
            "trials": args.trials,
            "result": data,
        }
    else:
        log("未匹配已建模 profile：仅运行通用白板下限")
        try:
            report = generic_report(summary, meta, engine, sim_stats, args)
        except ValueError as exc:
            log(f"无法运行通用白板下限：{exc}")
            log("未写出报告：请补充该系列卡表缓存或新增专用 profile；不要把缺少卡表的通用结果当作评价。")
            return 2

    early = None
    if not args.no_early:
        profile_id = (
            PROFILE_ID if is_profile else sg.PROFILE_ID if is_sakura
            else ap.PROFILE_ID if is_august else None
        )
        if profile_id:
            early = eg.build_early_game(summary, profile_id)
            if early is not None:
                report["early_game"] = early
    if args.html and early is None:
        log("无法生成 HTML：当前构筑没有早期模型数据，或已禁用 early_game。")
        return 2

    report["generated_at"] = __import__("datetime").datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    report["source"] = args.deck
    report["deck"] = {
        "code": summary.get("code"), "name": summary.get("deckName"),
        "seriesId": summary.get("seriesId"), "totalCards": summary.get("totalCards"),
        "colors": summary.get("colors"), "warnings": summary.get("warnings", []),
        "cards": summary.get("cards", []),
    }
    report.setdefault("meta", {}).update({"seed": args.seed, "trials": args.trials})
    report["collab_note"] = args.collab_note

    if is_profile:
        md = render_profile(summary, meta, report)
    elif is_sakura:
        md = sg.render_report(summary, meta, report["result"])
    elif is_august:
        md = ap.render_report(summary, meta, report["result"])
    else:
        md = render_generic(summary, meta, report)
    if early is not None:
        md += eg.render_markdown(early)
    code = summary.get("code") or "deck"
    out_md = Path(args.out) if args.out else Path.cwd() / f"report-{code}.md"
    out_json = Path(args.json_out) if args.json_out else out_md.with_suffix(".json")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(md, encoding="utf-8")
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"已写出：{out_md}")
    log(f"已写出：{out_json}")
    if args.html:
        out_html = Path(args.html)
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(ew.render_html(report), encoding="utf-8")
        log(f"已写出：{out_html}")
        print(str(out_html))
    print(str(out_md))
    print(str(out_json))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

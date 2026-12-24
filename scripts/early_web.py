#!/usr/bin/env python3
"""Render a self-contained early-game and card-swap field guide for WS decks.

The page is a visual companion to ``early_game.build_early_game``.  It does not
run a new simulation: it arranges the exact draw-exposure results beside the
actual decklist and official card art, and turns the audit into visual swaps.

Card art is read from ``cache/card-images`` when present.  If an image has not
been cached, the HTML falls back to the public U-CLIMAX artwork URL so it still
works online.  The generated document has no third-party JS or CSS dependency.
"""

from __future__ import annotations

import base64
import argparse
import html
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote


SKILL_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = SKILL_ROOT / "cache"
IMAGE_BASE = "https://media.githubusercontent.com/media/U-CLIMAX/ws-image-data/main/ws-image-data/"

THEMES = {
    "os14_palette_fourcolor_konami": {"accent": "#7de3ad", "accent2": "#ffd36e", "warm": "#ff92aa"},
    "os14_palette_sakura_gate": {"accent": "#74c7ff", "accent2": "#ff9cc2", "warm": "#b8a7ff"},
    "os13_august_hime": {"accent": "#ff7885", "accent2": "#ffd087", "warm": "#c69bff"},
    "_default": {"accent": "#8fd4ff", "accent2": "#ffd36e", "warm": "#c3a4ff"},
}

COLORS = {
    "绿色": "#65d791",
    "红色": "#ff7185",
    "蓝色": "#6bb8ff",
    "黄色": "#f5ce68",
}

STAGES = (
    (
        "l0",
        "L0",
        "铺场底座",
        "起手与前几轮先让角色站上舞台。这里列出全部 L0 角色组件，也包含带筛选、回收或助太刀效果的非进攻牌。",
        "起手",
    ),
    (
        "l1",
        "L1",
        "衔接动作",
        "从铺场接到战斗、联动或换装。L1 角色数量只是密度代理，助太刀与非攻击手也计入其中。",
        "起手",
    ),
    (
        "l2",
        "L2",
        "中段过渡",
        "从 L1 向中期转型的关键层。这里的密度不保证实际可打出：颜色、费用、经验与对手干扰均未计入。",
        "起手",
    ),
)


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _canonical(code: str) -> str:
    """Reduce a printed card code to its set and number (strip rarity suffix)."""
    tail = str(code).strip().split()[0].split("/")[-1].upper()
    match = re.match(r"([RP]\d{2}-P?\d+)", tail)
    return match.group(1) if match else tail


def _clean_effect(effect: Any) -> str:
    text = str(effect or "")
    text = re.sub(r"(?i)<img\b[^>]*>", "", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class ArtLibrary:
    def __init__(self) -> None:
        self.meta: Dict[str, Dict[str, Any]] = {}
        for filename in ("os14-r14.json", "os13-r13.json"):
            path = CACHE_DIR / filename
            if path.is_file():
                self.meta.update(json.loads(path.read_text(encoding="utf-8")))
        art_path = CACHE_DIR / "card_art.json"
        self.art: Dict[str, Dict[str, Any]] = (
            json.loads(art_path.read_text(encoding="utf-8")) if art_path.is_file() else {}
        )
        self._src_cache: Dict[str, str] = {}

    def meta_for(self, card_id: str) -> Dict[str, Any]:
        return self.meta.get(card_id, {})

    def src_for(self, card_id: str) -> str:
        if card_id in self._src_cache:
            return self._src_cache[card_id]
        art = self.art.get(card_id, {})
        picture = art.get("picture")
        if picture:
            cached = CACHE_DIR / "card-images" / (
                str(picture).replace("/", "_").rsplit(".", 1)[0] + ".webp"
            )
            if cached.is_file():
                raw = cached.read_bytes()
                src = "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")
                self._src_cache[card_id] = src
                return src
        rel = art.get("uclimax")
        if not rel:
            prefix, tail = card_id.split("/", 1)
            rel = f"{prefix.lower()}-{tail.split('-', 1)[0].lower()}/{card_id.replace('/', '-')}.webp"
        src = IMAGE_BASE + quote(str(rel), safe="/-._~")
        self._src_cache[card_id] = src
        return src


def _make_card(
    art: ArtLibrary,
    card_id: str,
    quantity: int,
    variants: Optional[List[Dict[str, Any]]] = None,
    in_deck: bool = True,
) -> Dict[str, Any]:
    raw = art.meta_for(card_id)
    canonical = _canonical(card_id)
    card_type = raw.get("type", "")
    level = raw.get("level")
    power = raw.get("power", "-")
    facts: List[str] = []
    if card_type:
        facts.append(str(card_type))
    if raw.get("color"):
        facts.append(str(raw["color"]))
    if level not in (None, "", "-"):
        facts.append(f"L{level}")
    if power not in (None, "", "-"):
        facts.append(f"战力 {power}")
    if raw.get("cost") not in (None, "", "-"):
        facts.append(f"费用 {raw['cost']}")
    if raw.get("soul") not in (None, "", "-"):
        facts.append(f"魂 {raw['soul']}")
    return {
        "id": card_id,
        "code": canonical,
        "name": raw.get("name") or canonical,
        "product": raw.get("product_name", ""),
        "type": card_type,
        "color": raw.get("color", ""),
        "level": level,
        "power": power,
        "cost": raw.get("cost", ""),
        "soul": raw.get("soul", ""),
        "effect": _clean_effect(raw.get("effect")),
        "facts": facts,
        "quantity": int(quantity),
        "variants": variants or [{"id": card_id, "quantity": int(quantity)}],
        "in_deck": bool(in_deck),
        "src": art.src_for(card_id),
    }


def _deck_cards(report: Dict[str, Any], art: ArtLibrary) -> List[Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for raw in report.get("deck", {}).get("cards", []):
        card_id = str(raw["id"])
        base = _canonical(card_id)
        qty = int(raw.get("quantity", 0))
        if base not in grouped:
            grouped[base] = {"id": card_id, "quantity": 0, "variants": []}
            order.append(base)
        entry = grouped[base]
        entry["quantity"] += qty
        entry["variants"].append({"id": card_id, "quantity": qty})
    return [
        _make_card(
            art,
            grouped[base]["id"],
            grouped[base]["quantity"],
            variants=grouped[base]["variants"],
        )
        for base in order
    ]


def _find_by_code(
    code: str, deck_cards: List[Dict[str, Any]], art: ArtLibrary
) -> Optional[Dict[str, Any]]:
    canonical = _canonical(code)
    for card in deck_cards:
        if card["code"] == canonical:
            return card
    candidates = [key for key in art.meta if _canonical(key) == canonical]
    if not candidates:
        return None
    # Prefer a printing that has a cached image when several parallel arts exist.
    candidates.sort(key=lambda key: 0 if art.art.get(key, {}).get("picture") else 1)
    return _make_card(art, candidates[0], 0, in_deck=False)


def _card_tile(card: Dict[str, Any], *, delta: int = 0, compact: bool = False) -> str:
    color = COLORS.get(card["color"], "#a9b7d0")
    cls = "card-tile" + (" compact" if compact else "")
    qty_text = f"×{card['quantity']}" if card["in_deck"] else "未入构筑"
    delta_html = ""
    if delta:
        sign = "+" if delta > 0 else "−"
        delta_html = (
            f'<span class="delta {"up" if delta > 0 else "down"}">'
            f'{sign}{abs(delta)} 张</span>'
        )
    variant_note = ""
    if len(card["variants"]) > 1:
        variant_note = " / ".join(
            _esc(str(v["id"]).split("/", 1)[-1]) for v in card["variants"]
        )
    sub = card["code"]
    if card.get("level") not in (None, "", "-") and card.get("type") == "角色卡":
        sub += f" · L{card['level']}"
    elif card.get("type"):
        sub += f" · {card['type']}"
    if variant_note:
        sub += f"（{variant_note}）"
    return (
        f'<button type="button" class="{cls}" data-card="{_esc(card["code"])}" '
        f'style="--card-color:{color}" aria-label="查看 {_esc(card["name"])} 的卡效">'
        f'<span class="art-shell"><img src="{card["src"]}" alt="{_esc(card["name"])}" '
        f'loading="lazy" draggable="false"><span class="qty">{qty_text}</span>{delta_html}</span>'
        f'<span class="tile-meta"><strong>{_esc(card["name"])}</strong>'
        f'<span>{_esc(sub)}</span></span></button>'
    )


def _curve_svg(combo: Dict[str, Any], index: int) -> str:
    core = combo.get("curve", [])
    deep = combo.get("deep_curve") or []
    if not core:
        return ""
    width, height = 560, 214
    left, right, top, bottom = 42, 22, 16, 38
    plot_w = width - left - right
    plot_h = height - top - bottom
    baseline = height - bottom

    def xy(i: int, pct: float, count: int) -> Tuple[float, float]:
        x = left + (plot_w * i / max(1, count - 1))
        y = top + plot_h * (1 - max(0.0, min(100.0, pct)) / 100)
        return x, y

    parts = [
        f'<svg class="curve" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{_esc(combo["label"])}：各累计见牌数的组件到位率曲线">',
        f'<defs><linearGradient id="area{index}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="var(--accent)" stop-opacity=".28"/>'
        f'<stop offset="100%" stop-color="var(--accent)" stop-opacity="0"/></linearGradient></defs>',
    ]
    for tick in (0, 25, 50, 75, 100):
        _, gy = xy(0, tick, len(core))
        parts.append(
            f'<line x1="{left}" y1="{gy:.1f}" x2="{width - right}" y2="{gy:.1f}" '
            f'stroke="rgba(255,255,255,.10)" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 8}" y="{gy + 3.5:.1f}" text-anchor="end" '
            f'class="axis-label">{tick}%</text>'
        )
    for i, row in enumerate(core):
        gx, _ = xy(i, 0, len(core))
        parts.append(
            f'<text x="{gx:.1f}" y="{height - 13}" text-anchor="middle" '
            f'class="axis-label">见过 {row["seen"]} 张</text>'
        )
    core_pts = [xy(i, row["pct"], len(core)) for i, row in enumerate(core)]
    if core_pts:
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in core_pts)
        area = (
            f"M {core_pts[0][0]:.1f} {baseline:.1f} "
            + " ".join(f"L {x:.1f} {y:.1f}" for x, y in core_pts)
            + f" L {core_pts[-1][0]:.1f} {baseline:.1f} Z"
        )
        parts.append(f'<path d="{area}" fill="url(#area{index})"/>')
        parts.append(
            f'<polyline points="{line}" fill="none" stroke="var(--accent)" '
            f'stroke-width="3" stroke-linecap="round" stroke-linejoin="round" '
            f'vector-effect="non-scaling-stroke"/>'
        )
    if deep:
        deep_pts = [xy(i, row["pct"], len(deep)) for i, row in enumerate(deep)]
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in deep_pts)
        parts.append(
            f'<polyline points="{line}" fill="none" stroke="var(--accent2)" '
            f'stroke-width="2.5" stroke-dasharray="7 7" stroke-linecap="round" '
            f'vector-effect="non-scaling-stroke"/>'
        )
        for (x, y), row in zip(deep_pts, deep):
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="#0f172b" '
                f'stroke="var(--accent2)" stroke-width="2"><title>见过 {row["seen"]} 张：'
                f'{row["pct"]:.3f}%</title></circle>'
            )
    for (x, y), row in zip(core_pts, core):
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="var(--accent)" '
            f'stroke="#0f172b" stroke-width="2"><title>见过 {row["seen"]} 张：'
            f'{row["pct"]:.3f}%</title></circle>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _curve_table(combo: Dict[str, Any]) -> str:
    core = combo.get("curve", [])
    deep = combo.get("deep_curve") or []
    if not core:
        return ""
    heads = "".join(f"<th>{int(row['seen'])}</th>" for row in core)
    core_cells = "".join(f"<td>{row['pct']:.3f}%</td>" for row in core)
    deep_cells = "".join(f"<td>{row['pct']:.3f}%</td>" for row in deep)
    deep_row = ""
    if deep:
        deep_row = (
            f'<tr><th><i class="legend-dot deep"></i>{_esc(combo.get("deep_label", "加深组件"))}</th>'
            f"{deep_cells}</tr>"
        )
    return (
        '<div class="curve-table-wrap"><table class="curve-table">'
        f'<thead><tr><th>累计见过的牌数</th>{heads}</tr></thead><tbody>'
        f'<tr><th><i class="legend-dot core"></i>基础组件齐</th>{core_cells}</tr>'
        f"{deep_row}</tbody></table></div>"
    )


def _piece_cards(
    combo: Dict[str, Any], deck_cards: List[Dict[str, Any]], art: ArtLibrary
) -> str:
    tiles: List[str] = []
    counts = combo.get("piece_counts") or []
    for i, piece in enumerate(combo.get("pieces", [])):
        prefixes = piece.get("prefixes") or []
        card = None
        for prefix in prefixes:
            card = _find_by_code(prefix, deck_cards, art)
            if card:
                break
        if not card:
            continue
        need = counts[i] if i < len(counts) else piece.get("count", 0)
        tiles.append(
            '<div class="combo-piece">'
            + _card_tile(card, compact=True)
            + f'<span class="piece-label">{_esc(piece.get("label", card["name"]))}'
            + f'<b>构筑 {need} 张</b></span></div>'
        )
    return '<div class="combo-pieces">' + "".join(tiles) + "</div>"


def _modeled_combo(
    combo: Dict[str, Any],
    index: int,
    deck_cards: List[Dict[str, Any]],
    art: ArtLibrary,
) -> str:
    core = combo.get("curve") or []
    deep = combo.get("deep_curve") or []
    last_core = core[-1]["pct"] if core else 0.0
    last_deep = deep[-1]["pct"] if deep else None
    legend = (
        '<span><i class="legend-dot core"></i>基础组件齐</span>'
        + (
            f'<span><i class="legend-dot deep"></i>{_esc(combo.get("deep_label", "加深组件"))}</span>'
            if deep
            else ""
        )
    )
    deep_big = f"{last_deep:.1f}%" if last_deep is not None else "—"
    return (
        f'<article class="combo-card panel" id="combo-{index}">'
        '<div class="combo-top">'
        f'<div><span class="slot-badge">{_esc(combo["slot"])}</span>'
        f'<h3>{_esc(combo["label"])}</h3>'
        f'<p class="formula">基础：{_esc(combo.get("core_formula", ""))}'
        + (
            f'<br>加深：{_esc(combo.get("deep_formula", ""))}'
            if combo.get("deep_formula")
            else ""
        )
        + "</p></div>"
        f'<div class="combo-big"><div><b>{last_core:.1f}%</b><span>见过 25 张 · 基础到位</span></div>'
        f'<div><b>{deep_big}</b><span>见过 25 张 · 加深到位</span></div></div></div>'
        + _piece_cards(combo, deck_cards, art)
        + '<div class="combo-viz"><div class="chart-wrap">'
        + f'<div class="legend">{legend}</div>'
        + _curve_svg(combo, index)
        + '</div><div class="table-wrap">'
        + _curve_table(combo)
        + "</div></div>"
        + f'<div class="condition"><span>触发条件 / 口径</span><p>{_esc(combo.get("condition", ""))}</p></div>'
        + "</article>"
    )


def _audit_rows(
    audit: List[Dict[str, Any]], deck_cards: List[Dict[str, Any]], art: ArtLibrary
) -> str:
    rows: List[str] = []
    for row in audit:
        candidate_code = str(row.get("candidate", "")).split()[0]
        candidate = _find_by_code(candidate_code, deck_cards, art)
        if not candidate:
            continue
        replacement_codes: List[str] = []
        for replacement in row.get("replacements", []):
            for found in re.findall(r"\bR\d{2}-P?\d+[A-Z]*\b", str(replacement)):
                canonical = _canonical(found)
                if canonical != candidate["code"] and canonical not in replacement_codes:
                    replacement_codes.append(canonical)
        alternatives: List[Dict[str, Any]] = []
        for code in replacement_codes:
            card = _find_by_code(code, deck_cards, art)
            if card:
                alternatives.append(card)
        alt_html = "".join(_card_tile(card, delta=1, compact=True) for card in alternatives)
        if not alt_html:
            alt_html = '<p class="muted">暂无附带卡图的替换项，请以文字说明为准。</p>'
        details = "".join(
            f"<li>{_esc(replacement)}</li>" for replacement in row.get("replacements", [])
        )
        rows.append(
            '<article class="swap-row panel">'
            '<div class="swap-out">'
            f'<div class="swap-kicker"><span>被替换候选</span><em>{_esc(row.get("confidence", ""))}</em></div>'
            f'<div class="swap-single">{_card_tile(candidate, delta=-1, compact=True)}</div>'
            f'<p class="why"><b>为什么考虑动它</b>{_esc(row.get("why", ""))}</p>'
            "</div>"
            '<div class="swap-arrow" aria-hidden="true"><span>→</span><small>试换 1 张</small></div>'
            '<div class="swap-in">'
            '<div class="swap-kicker"><span>替换参考</span><em class="good">可先试换</em></div>'
            f'<div class="swap-alts">{alt_html}</div>'
            f'<ul class="swap-detail">{details}</ul>'
            "</div></article>"
        )
    return "".join(rows)


CSS = r"""
:root{
  --bg:#080d19;--bg2:#0d1528;--panel:#111b31;--panel-soft:#162139;
  --line:rgba(255,255,255,.085);--line-strong:rgba(255,255,255,.15);
  --text:#f2f5fb;--muted:#99a7c1;--dim:#73819c;
  --accent:#8fd4ff;--accent2:#ffd36e;--warm:#c3a4ff;
  --radius:26px;--max:1240px;
  --font:"Microsoft YaHei UI","Microsoft YaHei","PingFang SC","Noto Sans SC","Segoe UI",sans-serif;
  --display:"Bahnschrift","Microsoft YaHei UI","Microsoft YaHei","PingFang SC",sans-serif;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:24px}
body{margin:0;background:var(--bg);color:var(--text);font-family:var(--font);line-height:1.65;-webkit-font-smoothing:antialiased;overflow-x:hidden}
body::before{content:"";position:fixed;inset:0;pointer-events:none;z-index:-1;background:
  radial-gradient(900px 560px at 80% -6%,color-mix(in srgb,var(--accent) 19%,transparent),transparent 66%),
  radial-gradient(750px 520px at 6% 14%,color-mix(in srgb,var(--warm) 13%,transparent),transparent 70%),
  radial-gradient(900px 600px at 55% 100%,rgba(64,92,160,.14),transparent 72%),
  linear-gradient(180deg,#090f1e 0%,#080d19 50%,#0a1020 100%)}
a{color:inherit}
button{font:inherit}
.page{max-width:var(--max);margin:0 auto;padding:0 28px 72px}
.hero{min-height:min(830px,100vh);display:grid;grid-template-columns:minmax(0,1.12fr) minmax(320px,.88fr);align-items:center;gap:28px;position:relative;padding:62px 0 48px}
.eyebrow{font:600 11px/1.4 var(--display);letter-spacing:.24em;text-transform:uppercase;color:var(--accent);margin:0 0 20px}
.hero h1{font-family:var(--display);font-weight:700;font-size:clamp(3rem,7.1vw,5.9rem);line-height:1.02;letter-spacing:-.035em;margin:0 0 26px;text-wrap:balance}
.hero h1 .soft{display:block;font-weight:400;font-size:.44em;line-height:1.35;letter-spacing:.02em;color:var(--muted);margin-top:16px}
.lede{font-size:clamp(1rem,1.45vw,1.12rem);color:#bac7de;max-width:630px;margin:0 0 28px}
.hero-actions{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:36px}
.btn{display:inline-flex;align-items:center;gap:10px;border-radius:999px;padding:12px 20px;text-decoration:none;font-size:14px;font-weight:600;transition:transform .2s ease,background .2s ease;border:1px solid transparent}
.btn.primary{background:var(--accent);color:#101724;box-shadow:0 8px 28px color-mix(in srgb,var(--accent) 22%,transparent)}
.btn.ghost{border-color:var(--line-strong);color:var(--text);background:rgba(255,255,255,.025)}
.btn:hover{transform:translateY(-2px)}
.hero-stats{display:flex;gap:30px;margin:0;flex-wrap:wrap}
.hero-stats div{min-width:84px}
.hero-stats dt{font-size:11px;color:var(--dim);letter-spacing:.08em;margin-bottom:2px}
.hero-stats dd{margin:0;font:600 25px/1.3 var(--display);color:var(--text)}
.hero-stats dd small{font:500 12px var(--font);color:var(--muted);margin-left:3px}
.hero-art{height:480px;position:relative;display:flex;align-items:center;justify-content:center;isolation:isolate}
.hero-art::before{content:"";position:absolute;width:330px;height:330px;border-radius:50%;background:var(--accent);filter:blur(110px);opacity:.22;z-index:-1}
.hero-art .ring{position:absolute;border:1px solid var(--line-strong);border-radius:50%;width:390px;height:390px;z-index:-2}
.hero-art .ring.two{width:495px;height:495px;opacity:.45}
.fan-card{position:absolute;width:222px;border-radius:18px;overflow:hidden;box-shadow:0 32px 70px rgba(0,0,0,.55),0 0 0 1px rgba(255,255,255,.12);background:#111;transition:transform .35s cubic-bezier(.2,.8,.2,1)}
.fan-card img{display:block;width:100%;height:auto}
.fan-card.left{transform:translate(-116px,24px) rotate(-12deg);filter:brightness(.86) saturate(.92)}
.fan-card.right{transform:translate(118px,30px) rotate(11deg);filter:brightness(.9) saturate(.92)}
.fan-card.mid{transform:translateY(-10px);z-index:2}
.hero-art:hover .fan-card.left{transform:translate(-132px,18px) rotate(-15deg)}
.hero-art:hover .fan-card.right{transform:translate(135px,23px) rotate(14deg)}
.hero-art:hover .fan-card.mid{transform:translateY(-22px) scale(1.025)}
.market{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:20px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);color:var(--dim);font-size:12px;letter-spacing:.04em}
.market strong{color:var(--muted);font-weight:500}
.market .live{display:inline-flex;align-items:center;gap:7px}
.market .live::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--accent);box-shadow:0 0 12px var(--accent)}
section{margin-top:92px}
.section-head{display:grid;grid-template-columns:110px minmax(0,1fr);gap:22px;margin-bottom:34px}
.section-no{font:500 12px/1.5 var(--display);letter-spacing:.18em;color:var(--accent);padding-top:10px}
.section-head h2{font:650 clamp(2rem,4vw,3.35rem)/1.15 var(--display);letter-spacing:-.025em;margin:0 0 12px}
.section-head p{margin:0;color:var(--muted);max-width:760px;font-size:15px}
.panel{background:linear-gradient(145deg,rgba(22,34,59,.82),rgba(14,23,42,.82));border:1px solid var(--line);border-radius:var(--radius);box-shadow:0 28px 70px rgba(0,0,0,.18)}
.route{position:relative;margin-bottom:26px;padding:20px 26px;display:flex;align-items:center;justify-content:space-between;gap:18px;overflow:hidden}
.route::after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,color-mix(in srgb,var(--accent) 12%,transparent),transparent 38%);pointer-events:none}
.route-stops{display:flex;align-items:center;gap:12px;position:relative;z-index:1;flex-wrap:wrap}
.stop{display:flex;align-items:center;gap:9px;font:600 14px var(--display);letter-spacing:.03em}
.stop i{width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-style:normal;font-size:11px;background:color-mix(in srgb,var(--accent) 16%,transparent);border:1px solid color-mix(in srgb,var(--accent) 45%,transparent);color:var(--accent)}
.stop-line{height:1px;width:44px;background:linear-gradient(90deg,var(--line-strong),var(--accent));opacity:.65}
.route-aside{position:relative;z-index:1;font-size:12px;color:var(--muted);white-space:nowrap}
.route-aside b{color:var(--text);font-family:var(--display);font-size:15px}
.stage{display:grid;grid-template-columns:88px minmax(0,1fr);gap:0;margin-bottom:20px;overflow:hidden}
.stage-side{padding:30px 0;display:flex;justify-content:center;border-right:1px solid var(--line);background:linear-gradient(180deg,color-mix(in srgb,var(--accent) 10%,transparent),transparent 64%)}
.stage-side span{font:700 30px/1 var(--display);color:var(--accent);letter-spacing:-.03em;writing-mode:vertical-rl;transform:rotate(180deg);display:flex;align-items:center;gap:16px}
.stage-side span small{font:500 10px var(--font);color:var(--muted);letter-spacing:.2em;writing-mode:vertical-rl}
.stage-body{padding:30px 30px 32px}
.stage-head{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;margin-bottom:22px;flex-wrap:wrap}
.stage-title h3{font:650 clamp(1.45rem,2.3vw,2rem)/1.2 var(--display);margin:0 0 8px;letter-spacing:-.02em}
.stage-title h3 em{font-style:normal;color:var(--accent);margin-left:8px}
.stage-title p{margin:0;color:var(--muted);font-size:13px;max-width:630px}
.stage-stats{display:flex;gap:22px;flex-shrink:0}
.stage-stats div{display:flex;flex-direction:column;gap:1px}
.stage-stats b{font:650 22px/1.2 var(--display);letter-spacing:-.02em}
.stage-stats span{font-size:10px;color:var(--dim);letter-spacing:.04em;white-space:nowrap}
.card-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(142px,1fr));gap:20px 16px}
.card-tile{appearance:none;border:0;background:transparent;color:inherit;text-align:left;padding:0;margin:0;cursor:pointer;display:flex;flex-direction:column;gap:10px;min-width:0;border-radius:14px}
.card-tile:focus-visible{outline:2px solid var(--accent);outline-offset:5px}
.art-shell{position:relative;display:block;border-radius:11px;overflow:hidden;background:#0c1323;box-shadow:0 11px 27px rgba(0,0,0,.38),0 0 0 1px rgba(255,255,255,.11);aspect-ratio:460/643;transition:transform .24s cubic-bezier(.2,.8,.2,1),box-shadow .24s ease}
.art-shell img{display:block;width:100%;height:100%;object-fit:cover;user-select:none;pointer-events:none}
.card-tile:hover .art-shell,.card-tile:focus-visible .art-shell{transform:translateY(-6px) scale(1.025);box-shadow:0 21px 36px rgba(0,0,0,.52),0 0 0 1px var(--card-color,var(--accent)),0 0 28px color-mix(in srgb,var(--card-color,var(--accent)) 25%,transparent)}
.qty{position:absolute;top:7px;right:7px;border-radius:999px;padding:3px 8px;background:rgba(8,12,22,.88);border:1px solid rgba(255,255,255,.22);color:#fff;font:600 11px/1.4 var(--display);backdrop-filter:blur(7px);letter-spacing:.02em}
.delta{position:absolute;left:0;right:0;bottom:0;padding:7px 6px;text-align:center;font-weight:700;font-size:11px;letter-spacing:.04em;backdrop-filter:blur(8px)}
.delta.down{background:rgba(116,21,39,.88);color:#ffc0c9}
.delta.up{background:rgba(15,96,67,.9);color:#b2ffe0}
.tile-meta{display:flex;flex-direction:column;gap:2px;padding:0 2px;min-width:0}
.tile-meta strong{font-size:12px;font-weight:600;line-height:1.42;color:#e8edf7;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.tile-meta>span{font:500 10px/1.5 var(--display);color:var(--dim);letter-spacing:.015em;overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.stage .card-grid{grid-template-columns:repeat(auto-fill,minmax(132px,1fr))}
.notes{margin-top:26px;padding:22px 24px;border-left:2px solid var(--accent2);background:rgba(255,255,255,.025);border-radius:0 16px 16px 0}
.notes h4{margin:0 0 8px;font:600 12px var(--display);letter-spacing:.12em;color:var(--accent2)}
.notes ul{margin:0;padding:0 0 0 17px;color:var(--muted);font-size:13px}
.notes li+li{margin-top:5px}
.more{margin-top:20px;border-radius:20px;border:1px solid var(--line);background:rgba(14,23,42,.64);overflow:hidden}
.more>summary{cursor:pointer;list-style:none;padding:19px 24px;display:flex;justify-content:space-between;align-items:center;gap:12px;font:600 14px var(--font);color:#dce6f5}
.more>summary::-webkit-details-marker{display:none}
.more>summary::after{content:"+";font:400 24px/1 var(--display);color:var(--accent);transition:transform .2s ease}
.more[open]>summary::after{transform:rotate(45deg)}
.more-body{padding:2px 24px 28px;border-top:1px solid var(--line)}
.more-group{padding-top:24px}
.more-group h4{margin:0 0 16px;color:var(--muted);font:500 12px var(--display);letter-spacing:.1em}
.more-group h4 span{color:var(--dim);margin-left:8px;font-weight:400}
.combo-card{padding:32px;margin-top:22px}
.combo-top{display:flex;justify-content:space-between;gap:28px;align-items:flex-start;flex-wrap:wrap}
.slot-badge{display:inline-flex;padding:5px 11px;border-radius:999px;background:color-mix(in srgb,var(--accent) 14%,transparent);border:1px solid color-mix(in srgb,var(--accent) 32%,transparent);color:var(--accent);font:600 11px/1.5 var(--font);letter-spacing:.1em;margin-bottom:12px}
.combo-top h3{font:600 clamp(1.25rem,2vw,1.62rem)/1.4 var(--display);margin:0 0 8px;max-width:720px}
.formula{font-size:12px;color:var(--dim);margin:0}
.combo-big{display:flex;gap:30px;flex-shrink:0;padding-top:5px}
.combo-big div{display:flex;flex-direction:column;gap:1px}
.combo-big b{font:650 31px/1.2 var(--display);color:var(--accent)}
.combo-big div+div b{color:var(--accent2)}
.combo-big span{font-size:10px;color:var(--dim);white-space:nowrap}
.combo-pieces{display:flex;gap:14px;flex-wrap:wrap;margin:25px 0 4px}
.combo-piece{display:flex;align-items:center;gap:14px;padding:8px 16px 8px 8px;border:1px solid var(--line);border-radius:17px;background:rgba(255,255,255,.025);max-width:100%}
.card-tile.compact{width:92px;flex-shrink:0;gap:0}
.card-tile.compact .art-shell{border-radius:10px;box-shadow:0 8px 19px rgba(0,0,0,.32),0 0 0 1px rgba(255,255,255,.12)}
.card-tile.compact .tile-meta{display:none}
.card-tile.compact .qty{top:5px;right:5px;font-size:9px;padding:2px 6px}
.card-tile.compact .delta{font-size:9px;padding:5px 3px}
.piece-label{font-size:12px;color:#c5d0e3;line-height:1.55;max-width:190px}
.piece-label b{display:block;color:var(--dim);font-weight:500;font-size:10px;margin-top:3px}
.combo-viz{display:grid;grid-template-columns:minmax(0,.95fr) minmax(0,1.05fr);gap:23px;align-items:center;margin-top:18px;padding-top:18px;border-top:1px solid var(--line)}
.chart-wrap{position:relative;min-width:0}
.legend{display:flex;gap:17px;flex-wrap:wrap;color:var(--muted);font-size:11px;margin-bottom:3px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend-dot{display:inline-block;width:17px;height:3px;border-radius:2px;background:var(--accent);margin-right:6px;vertical-align:middle}
.legend-dot.deep{height:0;background:none;border-top:2px dashed var(--accent2)}
.axis-label{fill:#8392ae;font:10px var(--display)}
.curve{display:block;width:100%;height:auto;overflow:visible}
.table-wrap{min-width:0}
.curve-table-wrap{overflow-x:auto;border-radius:14px;border:1px solid var(--line)}
.curve-table{border-collapse:collapse;width:100%;font-size:12px;min-width:480px}
.curve-table th,.curve-table td{padding:10px 9px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}
.curve-table tr:last-child th,.curve-table tr:last-child td{border-bottom:0}
.curve-table thead th{color:var(--dim);font-weight:500;font-size:11px;background:rgba(255,255,255,.024)}
.curve-table tbody th{text-align:left;color:var(--muted);font-weight:500;padding-left:13px}
.curve-table td{font:500 12px var(--display);color:#e7edf8}
.curve-table tbody tr:first-child td{color:var(--accent)}
.curve-table tbody tr:last-child td{color:var(--accent2)}
.condition{margin-top:21px;display:grid;grid-template-columns:138px minmax(0,1fr);gap:18px;align-items:start;border-radius:15px;padding:15px 18px;background:rgba(255,255,255,.032);border:1px solid var(--line)}
.condition>span{font:600 11px var(--font);letter-spacing:.06em;color:var(--accent2);padding-top:1px}
.condition p{margin:0;color:var(--muted);font-size:12px}
.not-applicable{display:flex;gap:16px;align-items:flex-start;padding:22px 27px;margin-top:15px;border:1px dashed var(--line-strong);border-radius:20px;background:rgba(255,255,255,.018)}
.na-mark{font:600 11px var(--display);letter-spacing:.08em;color:var(--dim);border:1px solid var(--line);padding:4px 8px;border-radius:6px;flex-shrink:0;margin-top:1px}
.not-applicable h3{margin:0 0 3px;font-size:14px;font-weight:600}
.not-applicable p{margin:0;color:var(--muted);font-size:12px}
.swap-row{display:grid;grid-template-columns:minmax(0,.9fr) 74px minmax(0,1.1fr);align-items:center;gap:8px;padding:28px;margin-top:20px}
.swap-out,.swap-in{min-width:0}
.swap-kicker{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin-bottom:16px}
.swap-kicker>span{font:600 12px var(--font);letter-spacing:.07em;color:#ffafba}
.swap-in .swap-kicker>span{color:#a4f4d4}
.swap-kicker em{font-style:normal;font-size:10px;padding:3px 8px;border-radius:999px;background:rgba(255,255,255,.06);color:var(--muted);border:1px solid var(--line)}
.swap-kicker em.good{color:#a4f4d4;border-color:rgba(111,222,178,.22);background:rgba(50,170,125,.09)}
.swap-single{display:flex;align-items:flex-start}
.swap-single .card-tile{width:148px}
.swap-out .tile-meta,.swap-in .card-tile .tile-meta{display:flex}
.why{margin:18px 0 0;font-size:12px;line-height:1.8;color:var(--muted);max-width:440px}
.why b,.swap-detail::before{display:block;color:var(--dim);font-size:10px;font-weight:500;letter-spacing:.08em;margin-bottom:4px}
.why b{content:""}
.swap-arrow{display:flex;flex-direction:column;align-items:center;gap:2px;color:var(--accent);align-self:center}
.swap-arrow span{font:400 33px/1 var(--display)}
.swap-arrow small{font-size:9px;color:var(--dim);white-space:nowrap;letter-spacing:.03em}
.swap-alts{display:flex;gap:16px;flex-wrap:wrap;align-items:flex-start}
.swap-alts .card-tile{width:135px}
.swap-in .card-tile .tile-meta strong{font-size:11px}
.swap-detail{list-style:none;margin:18px 0 0;padding:0;font-size:12px;color:var(--muted);line-height:1.8}
.swap-detail li{padding-left:13px;position:relative}
.swap-detail li::before{content:"";position:absolute;left:0;top:.74em;width:4px;height:4px;border-radius:50%;background:var(--accent)}
.swap-detail::before{content:"怎么换 / 代价";position:absolute;margin-top:-22px}
.swap-in .swap-detail{margin-top:36px;position:relative}
.muted{color:var(--dim);font-size:12px}
.audit-intro{display:flex;gap:14px;align-items:flex-start;padding:20px 23px;border-radius:17px;background:color-mix(in srgb,var(--accent2) 7%,transparent);border:1px solid color-mix(in srgb,var(--accent2) 18%,transparent);color:var(--muted);font-size:12px;line-height:1.8;margin-bottom:8px}
.audit-intro b{color:var(--accent2);font-weight:600;flex-shrink:0}
.reading{padding:32px;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:36px}
.reading h3{font:600 15px var(--font);margin:0 0 12px}
.reading ul{margin:0;padding:0 0 0 18px;color:var(--muted);font-size:12px;line-height:1.85}
.reading li+li{margin-top:9px}
.reading .accent{color:var(--accent)}
.footer{margin-top:72px;padding-top:22px;border-top:1px solid var(--line);display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap;color:var(--dim);font-size:11px}
.footer a{color:var(--muted);text-decoration:none;border-bottom:1px solid var(--line-strong)}
dialog{width:min(850px,calc(100vw - 32px));max-height:calc(100vh - 36px);padding:0;border:1px solid var(--line-strong);border-radius:23px;color:var(--text);background:#111a2e;box-shadow:0 40px 120px rgba(0,0,0,.72);overflow:hidden}
dialog::backdrop{background:rgba(2,5,12,.79);backdrop-filter:blur(8px)}
.dialog-inner{position:relative;display:grid;grid-template-columns:minmax(220px,.82fr) minmax(0,1.18fr);max-height:calc(100vh - 36px)}
.dialog-art{background:#090e1a;display:flex;align-items:center;justify-content:center;padding:28px;min-height:320px}
.dialog-art img{display:block;max-width:100%;max-height:calc(100vh - 92px);width:auto;height:auto;border-radius:14px;box-shadow:0 18px 45px rgba(0,0,0,.55)}
.dialog-copy{padding:40px 35px 34px;overflow-y:auto}
.dialog-close{position:absolute;right:15px;top:15px;z-index:2;width:33px;height:33px;border-radius:50%;border:1px solid var(--line-strong);background:rgba(10,15,28,.72);color:#dbe5f6;font-size:20px;line-height:1;cursor:pointer}
.dialog-close:hover{background:var(--accent);color:#0b1120;border-color:transparent}
.dialog-code{color:var(--accent);font:600 11px var(--display);letter-spacing:.14em;margin-bottom:10px}
.dialog-copy h3{font:650 clamp(1.45rem,3vw,2rem)/1.35 var(--display);margin:0 0 14px}
.dialog-facts{display:flex;flex-wrap:wrap;gap:7px;margin-bottom:23px}
.dialog-facts span{font-size:10px;color:#c9d6ea;border:1px solid var(--line);border-radius:999px;padding:4px 9px;background:rgba(255,255,255,.03)}
.effect-label{font-size:10px;letter-spacing:.12em;color:var(--dim);margin:0 0 7px}
.dialog-effect{margin:0;white-space:pre-wrap;font:13px/1.9 var(--font);color:#c2cfe3;word-break:break-word}
@media(max-width:980px){.hero{min-height:auto;grid-template-columns:1fr;padding-top:72px;gap:12px}.hero-art{height:370px;margin-top:9px}.fan-card{width:174px}.fan-card.left{transform:translate(-91px,20px) rotate(-12deg)}.fan-card.right{transform:translate(92px,25px) rotate(11deg)}.hero-art .ring{width:310px;height:310px}.hero-art .ring.two{width:410px;height:410px}.combo-viz{grid-template-columns:1fr}.reading{grid-template-columns:1fr;gap:24px}.swap-row{grid-template-columns:minmax(0,1fr) 46px minmax(0,1.1fr);padding:23px;gap:4px}.swap-arrow span{font-size:26px}.swap-arrow small{font-size:8px}.swap-alts .card-tile{width:120px}.swap-single .card-tile{width:134px}}
@media(max-width:700px){.page{padding:0 17px 50px}.hero{padding-top:54px}.hero h1{font-size:clamp(2.7rem,11vw,4rem)}.hero-stats{gap:22px}.hero-art{height:330px}.fan-card{width:152px}.fan-card.left{transform:translate(-79px,17px) rotate(-12deg)}.fan-card.right{transform:translate(81px,22px) rotate(11deg)}.section-head{grid-template-columns:minmax(0,1fr);gap:3px;margin-bottom:24px}.section-no{padding-top:0}section{margin-top:68px}.route{padding:17px 18px;align-items:flex-start;flex-direction:column;gap:10px}.stop-line{width:22px}.stop{font-size:11px}.stop i{width:24px;height:24px;font-size:10px}.route-aside{white-space:normal;overflow-wrap:anywhere}.stage{grid-template-columns:minmax(0,1fr)}.stage-side{border-right:0;border-bottom:1px solid var(--line);padding:13px 18px;justify-content:flex-start}.stage-side span{writing-mode:horizontal-tb;transform:none;font-size:21px;gap:9px}.stage-side span small{writing-mode:horizontal-tb}.stage-body{padding:23px 18px 25px;min-width:0}.stage-head{gap:15px}.stage-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));width:100%;gap:8px}.stage-stats span{white-space:normal;line-height:1.45}.stage-stats b{font-size:20px}.card-grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:17px 11px}.stage .card-grid{grid-template-columns:repeat(3,minmax(0,1fr))}.tile-meta strong{font-size:11px}.combo-card{padding:22px 18px}.combo-big{gap:25px}.combo-big b{font-size:26px}.combo-piece{padding:7px 12px 7px 7px;gap:10px}.card-tile.compact{width:77px}.piece-label{font-size:11px;max-width:160px}.condition{grid-template-columns:1fr;gap:6px}.not-applicable{padding:18px}.swap-row{grid-template-columns:1fr;gap:16px;padding:21px}.swap-arrow{float:none;flex-direction:row;gap:7px;justify-content:flex-start;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:6px 0}.swap-arrow span{transform:rotate(90deg);font-size:21px}.swap-single .card-tile{width:126px}.swap-alts .card-tile{width:111px}.swap-out .why{max-width:none}.reading{padding:24px 20px}.dialog-inner{grid-template-columns:1fr;max-height:calc(100vh - 36px);overflow-y:auto}.dialog-art{padding:20px 65px;min-height:0}.dialog-art img{max-height:42vh}.dialog-copy{overflow:visible;padding:23px 25px 28px}.footer{margin-top:50px}.market{align-items:flex-start;flex-direction:column;gap:7px}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{transition:none!important}}
"""


JS = r"""
(function(){
  const dataEl=document.getElementById('cardData');
  if(!dataEl)return;
  const cards=JSON.parse(dataEl.textContent);
  const dialog=document.getElementById('cardDialog');
  const q=id=>document.getElementById(id);
  document.addEventListener('click',function(ev){
    const tile=ev.target.closest('.card-tile');
    if(!tile||!dialog)return;
    const card=cards[tile.dataset.card];
    if(!card)return;
    q('dialogImg').src=card.src;
    q('dialogImg').alt=card.name;
    q('dialogCode').textContent=card.code;
    q('dialogName').textContent=card.name;
    q('dialogFacts').replaceChildren(...card.facts.map(function(text){
      const span=document.createElement('span');span.textContent=text;return span;
    }));
    q('dialogEffect').textContent=card.effect||'（本地卡表暂无卡效文本）';
    if(typeof dialog.showModal==='function'){dialog.showModal();}else{dialog.setAttribute('open','');}
  });
  if(dialog){
    const close=document.getElementById('dialogClose');
    if(close)close.addEventListener('click',function(){dialog.close();});
    dialog.addEventListener('click',function(ev){if(ev.target===dialog)dialog.close();});
  }
})();
"""


def render_html(report: Dict[str, Any]) -> str:
    """Return a complete, self-contained HTML field guide for one report."""
    early = report.get("early_game")
    if not isinstance(early, dict) or not early.get("combos"):
        raise ValueError("report has no early_game data; run without --no-early first")
    profile = str(report.get("profile") or early.get("profile") or "")
    theme = THEMES.get(profile, THEMES["_default"])
    art = ArtLibrary()
    deck_cards = _deck_cards(report, art)
    by_code = {card["code"]: card for card in deck_cards}
    audit = early.get("card_audit") or []
    for row in audit:
        for code in [str(row.get("candidate", "")).split()[0]]:
            card = _find_by_code(code, deck_cards, art)
            if card and card["code"] not in by_code:
                by_code[card["code"]] = card
        for replacement in row.get("replacements", []):
            for code in re.findall(r"\bR\d{2}-P?\d+[A-Z]*\b", str(replacement)):
                card = _find_by_code(code, deck_cards, art)
                if card and card["code"] not in by_code:
                    by_code[card["code"]] = card

    def level_cards(level: Any) -> List[Dict[str, Any]]:
        return [
            card for card in deck_cards
            if card.get("type") == "角色卡" and card.get("level") == level
        ]

    l0 = level_cards(0)
    l1 = level_cards(1)
    l2 = level_cards(2)
    l3 = level_cards(3)
    climaxes = [card for card in deck_cards if card.get("type") == "高潮卡"]
    events = [card for card in deck_cards if card.get("type") == "事件卡"]
    other = [
        card for card in deck_cards
        if card.get("type") not in ("角色卡", "高潮卡", "事件卡")
    ]

    hero_pool = []
    for cards in (l0, l1, l2):
        ordered = sorted(cards, key=lambda card: (-card["quantity"], card["code"]))
        hero_pool.append(ordered[0] if ordered else None)
    fan_html = ""
    for cls, card in zip(("left", "mid", "right"), hero_pool):
        if card:
            fan_html += (
                f'<div class="fan-card {cls}"><img src="{card["src"]}" '
                f'alt="{_esc(card["name"])}" draggable="false"></div>'
            )
    title_deck = early.get("deck_label") or report.get("deck", {}).get("name") or "卡组"
    deck_head, _, deck_note = str(title_deck).partition("（")
    if deck_note:
        deck_head_html = (
            f"{_esc(deck_head)}<span class=\"soft\">{_esc(deck_note.rstrip('）'))}"
            f" · 前期节奏图鉴</span>"
        )
    else:
        deck_head_html = f"{_esc(deck_head)}<span class=\"soft\">前期节奏图鉴</span>"
    opening = early.get("opening") or {}
    counts = early.get("role_counts") or {}
    curve = early.get("role_curve") or []
    first_checkpoint = curve[0] if curve else {}
    second_checkpoint = curve[1] if len(curve) > 1 else {}
    third_checkpoint = curve[2] if len(curve) > 2 else {}

    stage_html: List[str] = []
    for idx, (key, label, title, description, _label) in enumerate(STAGES):
        cards = (l0, l1, l2)[idx]
        grid = "".join(_card_tile(card) for card in cards)
        stage_html.append(
            '<article class="stage panel">'
            f'<div class="stage-side"><span>{label}<small>STAGE {idx + 1:02d}</small></span></div>'
            '<div class="stage-body"><div class="stage-head"><div class="stage-title">'
            f'<h3>{title}<em>{_esc(counts.get(key, len(cards)))} 张</em></h3>'
            f'<p>{description}</p></div><div class="stage-stats">'
            f'<div><b>{first_checkpoint.get(key + "_ge1_pct", 0):.1f}%</b><span>起手 5 张 · ≥1 张 {label}</span></div>'
            f'<div><b>{second_checkpoint.get(key + "_ge1_pct", 0):.1f}%</b><span>累计见 10 张 · ≥1 张 {label}</span></div>'
            f'<div><b>{third_checkpoint.get(key + "_ge1_pct", 0):.1f}%</b><span>累计见 15 张 · ≥1 张 {label}</span></div>'
            f'</div></div><div class="card-grid">{grid}</div></div></article>'
        )
    notes = "".join(f"<li>{_esc(note)}</li>" for note in early.get("transition_notes", []))
    notes_html = (
        f'<aside class="notes"><h4>这套构筑的过渡备注</h4><ul>{notes}</ul></aside>'
        if notes else ""
    )
    route_html = (
        '<div class="route panel"><div class="route-stops">'
        '<div class="stop"><i>01</i>L0 铺场</div><div class="stop-line"></div>'
        '<div class="stop"><i>02</i>L1 衔接</div><div class="stop-line"></div>'
        '<div class="stop"><i>03</i>L2 过渡</div></div>'
        f'<div class="route-aside">开局 5 张至少 1 张 L0 &nbsp;<b>{opening.get("l0_ge1_pct", 0):.1f}%</b>'
        f' &nbsp;·&nbsp; 平均 <b>{opening.get("l0_mean", 0):.1f}</b> 张</div></div>'
    )

    combo_html: List[str] = []
    for idx, combo in enumerate(early.get("combos", [])):
        if combo.get("status") == "modeled":
            combo_html.append(_modeled_combo(combo, idx, deck_cards, art))
        else:
            note = combo.get("note") or combo.get("condition") or "当前构筑不把这条线计为成形联动。"
            combo_html.append(
                '<div class="not-applicable"><span class="na-mark">不硬算</span>'
                f'<div><h3>{_esc(combo.get("slot", ""))} · {_esc(combo.get("label", "不适用"))}</h3>'
                f'<p>{_esc(note)}</p></div></div>'
            )

    def more_group(title: str, cards: Iterable[Dict[str, Any]], note: str = "") -> str:
        cards = list(cards)
        if not cards:
            return ""
        grid = "".join(_card_tile(card) for card in cards)
        return (
            f'<div class="more-group"><h4>{_esc(title)}<span>{_esc(note)} · {len(cards)} 种</span></h4>'
            f'<div class="card-grid">{grid}</div></div>'
        )

    hidden_count = len(l3) + len(climaxes) + len(events) + len(other)
    more_html = (
        f'<details class="more"><summary><span>展开其余构筑 · L3 / CX / 事件（{hidden_count} 种）</span></summary>'
        '<div class="more-body">'
        + more_group("L3 角色 · 后期终端与升级素材", l3)
        + more_group("高潮卡 CX · 联动名指牌", climaxes)
        + more_group("事件卡 · 辅助与回收", events)
        + more_group("其他卡牌", other)
        + "</div></details>"
    )

    audit_html = ""
    if audit:
        audit_html = (
            '<section id="swaps"><div class="section-head"><div class="section-no">03 / SWAPS</div>'
            '<div><h2>哪些可以动，换成什么？</h2><p>不仅写卡名：左边是考虑削减配额的牌，右边是可试换的替代件，两边都用实际卡图呈现。箭头表示试换 1 张，不是强制改构筑。</p></div></div>'
            '<div class="audit-intro"><b>先看把握</b><span>' + _esc(early.get("card_audit_note", "")) + "</span></div>"
            + _audit_rows(audit, deck_cards, art)
            + "</section>"
        )

    interpretation = "".join(
        f"<li>{_esc(item)}</li>" for item in early.get("interpretation", [])
    )
    generated = report.get("generated_at", "")
    snapshot_code = report.get("deck", {}).get("code") or report.get("source", "")
    card_count = sum(card["quantity"] for card in deck_cards)
    card_data = {
        code: {
            "code": card["code"],
            "name": card["name"],
            "src": card["src"],
            "facts": card["facts"],
            "effect": card["effect"],
        }
        for code, card in by_code.items()
    }
    data_json = json.dumps(card_data, ensure_ascii=False, separators=(",", ":")).replace(
        "</", "<\\/"
    )
    main_title = f"{title_deck} · 前期节奏与换卡图鉴"
    hero_art_html = fan_html
    swap_nav = (
        '<a class="btn ghost" href="#swaps">直接看换卡对照 ↓</a>' if audit else ""
    )
    open_progress = opening.get("l0_ge2_pct", 0)
    colors = []
    for card in deck_cards:
        if card.get("color") and card["color"] not in colors:
            colors.append(card["color"])
    color_text = " / ".join(colors)
    description = (
        f"{deck_head}卡组前期过渡网页：按 L0 → L1 → L2 查看需要哪些牌，"
        f"一联/二联组件复现曲线，以及废件候选和替换件的卡图示意。"
    )

    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{_esc(main_title)}</title>"
        f'<meta name="description" content="{_esc(description)}">'
        f'<style>:root{{--accent:{theme["accent"]};--accent2:{theme["accent2"]};--warm:{theme["warm"]}}}{CSS}</style>'
        "</head><body><main class=\"page\">"
        # Hero
        '<header class="hero"><div><p class="eyebrow">Weiss Schwarz · Early Game Atlas</p>'
        f"<h1>{deck_head_html}</h1>"
        '<p class="lede">先找什么铺场，什么时候换装，哪些组件到位就能动。把抽牌曲线、过渡密度与换卡候选放到同一张图鉴里，全部用实际卡面说话。</p>'
        f'<div class="hero-actions"><a class="btn primary" href="#path">看前期过渡路线 <span>↓</span></a>{swap_nav}</div>'
        '<dl class="hero-stats">'
        f'<div><dt>L0 角色</dt><dd>{counts.get("l0", len(l0))}<small>张</small></dd></div>'
        f'<div><dt>L1 角色</dt><dd>{counts.get("l1", len(l1))}<small>张</small></dd></div>'
        f'<div><dt>L2 角色</dt><dd>{counts.get("l2", len(l2))}<small>张</small></dd></div>'
        f'<div><dt>起手有 L0</dt><dd>{opening.get("l0_ge1_pct", 0):.1f}<small>%</small></dd></div>'
        '</dl></div>'
        f'<div class="hero-art" aria-label="L0、L1、L2 代表性卡图">{hero_art_html}<i class="ring"></i><i class="ring two"></i></div></header>'
        '<div class="market"><span class="live"><strong>离线图鉴</strong>&nbsp;· 单文件内嵌交互，无外部脚本</span>'
        f'<span>{_esc(color_text)} · {card_count} 张构筑 · {len(deck_cards)} 种卡面</span></div>'
        # Route
        '<section id="path"><div class="section-head"><div class="section-no">01 / ROUTE</div>'
        '<div><h2>从起手铺场，到中段转型</h2>'
        '<p>每一层先看这张牌在构筑里有多少、在起手 5 张或累计看过 10 / 15 张时至少见到 1 张的概率。点任意卡面可放大并读卡效。</p></div></div>'
        + route_html + "".join(stage_html) + notes_html + more_html + "</section>"
        # Combos
        '<section id="combos"><div class="section-head"><div class="section-no">02 / COMBOS</div>'
        '<div><h2>一联、二联，究竟差哪几张？</h2>'
        '<p>实线是基础组件齐的累计遇到概率，虚线是加深配置；这是精确超几何抽牌暴露率，只回答「有没有见过」，不把到位率冒充成功结算率。</p></div></div>'
        + "".join(combo_html) + "</section>"
        # Swaps
        + audit_html
        # Reading
        + '<section id="notes"><div class="section-head"><div class="section-no">04 / NOTES</div>'
        '<div><h2>怎么读这张图鉴</h2><p>数字用于比较构筑的密度和先后顺序，不是整局胜率预测。终场伤害、斩杀率与完整评价仍以原始评估报告为准。</p></div></div>'
        '<div class="reading panel"><div><h3 class="accent">概率口径</h3><ul>' + interpretation + "</ul></div>"
        '<div><h3>使用边界</h3><ul>'
        '<li>HTML 是同一份评估结果的可视化补充，不额外运行蒙特卡洛，也没有修改原有终场模拟的伤害口径。</li>'
        '<li>卡效按本地卡表展示；实际对局请以官方最新裁定与英文/日文原文为准，替代卡入构筑前重新核对颜色、等级与数量限制。</li>'
        '<li>卡图用于识别卡牌，内嵌自缓存副本；来源 U-CLIMAX/ws-image-data，原画与卡牌版权归各自权利方。</li>'
        "</ul></div></div></section>"
        # Footer
        '<footer class="footer"><span>生成于 ' + _esc(generated) + " · " + _esc(snapshot_code)
        + " · 模型 " + _esc(early.get("model", "")) + "</span>"
        '<span>卡图来源 <a href="https://github.com/U-CLIMAX/ws-image-data" rel="noreferrer">U-CLIMAX/ws-image-data</a></span></footer>'
        "</main>"
        # Dialog + data
        '<dialog id="cardDialog"><div class="dialog-inner"><button type="button" class="dialog-close" id="dialogClose" aria-label="关闭卡牌详情">×</button>'
        '<div class="dialog-art"><img id="dialogImg" alt=""></div>'
        '<div class="dialog-copy"><div class="dialog-code" id="dialogCode"></div><h3 id="dialogName"></h3>'
        '<div class="dialog-facts" id="dialogFacts"></div><p class="effect-label">卡牌效果</p><p class="dialog-effect" id="dialogEffect"></p></div></div></dialog>'
        f'<script type="application/json" id="cardData">{data_json}</script>'
        f"<script>{JS}</script></body></html>"
    )


def render_from_json(path: Path) -> str:
    """Convenience for regenerating an HTML page without rerunning simulation."""
    return render_html(json.loads(path.read_text(encoding="utf-8")))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="把已有 WS 评估 JSON 重渲染为前期节奏图鉴")
    parser.add_argument("report", help="包含 early_game 的评估 JSON")
    parser.add_argument("out", help="输出的自包含 HTML")
    args = parser.parse_args(argv)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_from_json(Path(args.report)), encoding="utf-8")
    print(str(out.resolve()))
    return 0


__all__ = ["ArtLibrary", "render_html", "render_from_json"]


if __name__ == "__main__":
    raise SystemExit(main())

# SPDX-License-Identifier: CC-BY-4.0
# Copyright 2026 Carlos Ulisses Flores (Codex Hash Ltda.)
"""Write the five READMEs and their pictures from one set of numbers and one text file per language.

Inputs: ``data/numbers.json`` (see ``scripts/refresh_numbers.py``), ``locales/<language>.json`` and the fonts
in ``assets/fonts``. No number is typed in a README or in a picture: change the source, run again. The
conditions of the studies (servers, load, survey year) are in ``data/conditions.json``.

Claim map (no picture without a claim)
--------------------------------------
- ``banner``: one dot per price series, at the error of the network relative to repeating the last
  price (findings.edge). - ``numbers``: the counts. - the six cards: findings.<card>.

Pictures are SVG with outlined text, so they look the same without any installed font. They move
once, on load, and only for readers who have not asked for reduced motion. Hebrew is mirrored.

The demonstration in ``assets/demo`` is not drawn here: ``assets/demo/_scene.tape`` records it from
the commands it shows.

Usage
-----
    pip install --require-hashes -r requirements.txt
    python scripts/build.py           # write
    python scripts/build.py --check   # exit 1 if any committed file differs
"""

import argparse
import datetime as dt
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path

from bidi.algorithm import get_display
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
NUM = json.loads((ROOT / "data" / "numbers.json").read_text(encoding="utf-8"))
C, F = NUM["counts"], NUM["findings"]
COND = json.loads((ROOT / "data" / "conditions.json").read_text(encoding="utf-8"))
# A tool with "show": false in data/tools.json keeps its texts and leaves the page.
TOOLS = [t for t in json.loads((ROOT / "data" / "tools.json").read_text(encoding="utf-8")) if t["show"]]
LANGS = {
    p: json.loads((ROOT / "locales" / f"{p}.json").read_text(encoding="utf-8"))
    for p in ("en", "pt-BR", "es", "it", "he")
}

THEMES = {
    "light": {
        "bg": "#FFFFFF",
        "ink": "#14181D",
        "mut": "#57606A",
        "line": "#D5DAE0",
        "soft": "#AEB6BF",
        "acc": "#C8401A",
    },
    "dark": {
        "bg": "#0D1117",
        "ink": "#F0F3F6",
        "mut": "#9AA4AF",
        "line": "#2C333B",
        "soft": "#59636E",
        "acc": "#FF7A50",
    },
}
# Each style is a Latin font and the Hebrew font that completes it.
STYLES = {
    "title": ("schibsted-grotesk-latin-800-normal", "ibm-plex-sans-hebrew-hebrew-700-normal"),
    "head": ("schibsted-grotesk-latin-700-normal", "ibm-plex-sans-hebrew-hebrew-700-normal"),
    "body": ("ibm-plex-sans-latin-400-normal", "ibm-plex-sans-hebrew-hebrew-400-normal"),
    "bold": ("ibm-plex-sans-latin-600-normal", "ibm-plex-sans-hebrew-hebrew-600-normal"),
}
MOTION = (
    ".d{animation:d .9s cubic-bezier(.2,.8,.2,1) backwards}"
    "@keyframes d{from{transform:translateY(var(--y));opacity:.2}}"
    ".b{transform-box:fill-box;animation:b .8s cubic-bezier(.2,.8,.2,1) backwards}"
    "@keyframes b{from{transform:scaleX(0)}}"
)
# Concept DOIs: they always resolve to the latest version. Portuguese readers get the Portuguese edition.
DOI = {
    "edge": "25532860",
    "isolation": "25533199",
    "gap": "24044367",
    "records": "24471761",
    "refusal": "24065934",
    "survey": "24487060",
    "brief": "21445129",
    "plan": "25537495",
}
DOI_BY_LANG = {"pt-BR": {"edge": "25532921", "isolation": "25533202", "survey": "24487045"}}
# Cards share a row in pairs, so each pair shares a height.
ROWS = (("isolation", "gap"), ("records", "refusal"), ("survey", "brief"))


@cache
def load(name):
    """Return the character map, glyphs, units per em and advances of one font."""
    f = TTFont(ROOT / "assets" / "fonts" / f"{name}.ttf")
    return f.getBestCmap(), f.getGlyphSet(), f["head"].unitsPerEm, f["hmtx"]


def glyph(style, ch):
    """Return (glyph set, glyph name, units per em, advance) for a character, or fail loudly."""
    for name in STYLES[style]:
        cmap, glyphs, upm, hmtx = load(name)
        if ord(ch) in cmap:
            g = cmap[ord(ch)]
            return glyphs, g, upm, hmtx[g][0]
    sys.exit(f"no font has {ch!r} (U+{ord(ch):04X})")


def width(text, style, size, spacing=0.0):
    """Return the width of a line of text."""
    total = 0.0
    for ch in text.replace(LRM, ""):
        _, _, upm, adv = glyph(style, ch)
        total += adv * size / upm + spacing
    return total


def wrap(text, style, size, maxw):
    """Break text into lines no wider than ``maxw``."""
    lines = [""]
    for word in text.split(" "):
        trial = f"{lines[-1]} {word}".strip()
        if width(trial, style, size) <= maxw:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


class Svg:
    """A small SVG canvas. With ``rtl`` every x is mirrored, so one layout serves Hebrew too."""

    def __init__(self, w, h, theme, rtl):
        """Start a picture on the page background of the theme."""
        self.w, self.h, self.t, self.rtl, self.out, self.glyphs = w, h, theme, rtl, [], {}
        self.rect(0, 0, w, h, theme["bg"])

    def text(self, x, y, s, style, size, fill, end=False, spacing=0.0, maxw=None):
        """Draw one line as outlines; shrink a long translation a little, or fail if it needs more."""
        if maxw and (w := width(s, style, size, spacing)) > maxw:
            if maxw / w < 0.86:
                sys.exit(f"text needs {maxw / w:.0%} of its size to fit: {s!r}")
            size *= maxw / w
            spacing *= maxw / w
        w = width(s, style, size, spacing)
        if self.rtl:
            x, end = self.w - x, not end
            if any("\u0590" <= ch <= "\u05ff" for ch in s):  # a bare number or a Latin name keeps its order
                s = get_display(s, base_dir="R").replace(LRM, "")
        x -= w if end else 0
        # Each glyph is drawn once per file and reused; the group scales font units to the text size.
        at, runs = 0.0, {}
        for ch in s:
            glyphs, g, upm, adv = glyph(style, ch)
            if g not in ("space", "uni00A0"):
                ref = self.glyphs.setdefault((id(glyphs), g), (f"g{len(self.glyphs)}", glyphs, g))[0]
                runs.setdefault(size / upm, []).append(f'<use href="#{ref}" x="{at * upm / size:.0f}"/>')
            at += adv * size / upm + spacing
        for k, uses in runs.items():
            self.out.append(
                f'<g fill="{fill}" transform="matrix({k:.5f} 0 0 {-k:.5f} {x:.1f} {y:.1f})">{"".join(uses)}</g>'
            )
        return w

    def lines(self, x, y, lines, style, size, fill, step):
        """Draw lines one under the other and return the baseline of the last one."""
        for i, s in enumerate(lines):
            self.text(x, y + i * step, s, style, size, fill)
        return y + (len(lines) - 1) * step

    def rect(self, x, y, w, h, fill, r=0, extra=""):
        """Draw a rectangle."""
        x = self.w - x - w if self.rtl else x
        self.out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill}"{extra}/>'
        )

    def dot(self, x, y, r, fill, extra=""):
        """Draw a circle."""
        x = self.w - x if self.rtl else x
        self.out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}"{extra}/>')

    def bar(self, x, y, w, fill, i):
        """Draw a bar that grows from its baseline."""
        side = "right" if self.rtl else "left"
        self.rect(x, y, w, 15, fill, 3, f' class="b" style="transform-origin:{side};animation-delay:{i * 90}ms"')

    def rule(self, x, y, w, h=1.0, fill=None):
        """Draw a horizontal rule."""
        self.rect(x, y, w, h, fill or self.t["line"])

    def mark(self, x, y, h):
        """Draw the laboratory mark, traced from its 256-pixel original; it is never mirrored."""
        k = h / 224
        x = self.w - x - 206 * k if self.rtl else x
        shapes = (
            "80,16 176,16 176,42 95,42 55,128 95,214 176,214 176,240 80,240 26,128",
            "120,68 146,68 146,94 180,94 180,68 206,68 206,94 232,94 232,120 206,120 206,136 232,136 232,162 "
            "206,162 206,188 180,188 180,162 146,162 146,188 120,188 120,162 96,162 96,136 120,136 120,120 96,120 96,94 120,94",
            "146,120 146,136 180,136 180,120",
        )
        d = ""
        for shape in shapes:
            pts = [tuple(map(int, p.split(","))) for p in shape.split(" ")]
            d += "M" + "L".join(f"{x + (a - 26) * k:.2f} {y + (b - 16) * k:.2f}" for a, b in pts) + "Z"
        self.out.append(f'<path fill="{self.t["ink"]}" fill-rule="evenodd" d="{d}"/>')

    def svg(self):
        """Return the finished file."""
        defs = ""
        for ref, glyphs, g in self.glyphs.values():
            pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.0f}")
            glyphs[g].draw(pen)
            defs += f'<path id="{ref}" d="{pen.getCommands()}"/>'
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h:.0f}" width="{self.w}" height="{self.h:.0f}">'
            f"<style>@media (prefers-reduced-motion:no-preference){{{MOTION}}}</style><defs>{defs}</defs>{''.join(self.out)}</svg>\n"
        )


def fmt(value, L):
    """Write a number with the separators of the language."""
    return f"{value:,}".translate(str.maketrans({",": L["tho"], ".": L["dec"]}))


def date(day, L):
    """Write a date in the language."""
    return L["date"].format(d=day.day, m=L["months"][day.month - 1], y=day.year)


def fields(L):
    """Return the values the text templates may use."""
    return {
        "doi": C["doi_records"],
        "repos": C["own_repositories"],
        "prereg": C["preregistered"],
        "orcid": C["orcid_works"],
        "series": F["edge"]["series"],
        "prompts": F["refusal"]["prompts"],
        "date": date(dt.date.fromisoformat(NUM["counted_on"]), L),
        "change": round(100 * (F["edge"]["change_median"] - 1)),
        "key": fmt(F["isolation"]["key"], L),
        "n": fmt(F["gap"]["rates"][-1][0], L),
        "correlation": fmt(F["gap"]["correlation"], L),
        "real_n": fmt(F["gap"]["real"][0], L),
        "real": fmt(F["gap"]["real"][1], L),
        "declined": F["refusal"]["clear"] + F["refusal"]["reasoned"],
        "clear": F["refusal"]["clear"],
        "rated": F["records"]["rated"],
        "agreed_low": fmt(F["records"]["agreed"][0], L),
        "agreed_high": fmt(F["records"]["agreed"][1], L),
        "ratio": fmt(round(F["survey"]["ratio"], 1), L),
        **COND,
        "percentile": 100 - COND["slowest"],
        "sealed": date(dt.date.fromisoformat(COND["sealed"]), L),
    }


# --- pictures -------------------------------------------------------------------------------------


def series(s, x, y0, w, unit, r):
    """Draw one dot per price series above the line of the simple forecast."""
    if not F["edge"]["loses"] == F["edge"]["change_loses"] == F["edge"]["series"]:
        sys.exit("the banner says the network lost in every series; the data no longer do")
    ratios = F["edge"]["ratios"][:]
    random.Random(7).shuffle(ratios)  # the order carries no meaning; fixed so the file does not change
    for i, v in enumerate(ratios):
        up = (v - 1) * unit
        s.dot(
            x + w * (i + 0.5) / len(ratios),
            y0 - up,
            r,
            s.t["acc"],
            f' class="d" style="--y:{up:.0f}px;animation-delay:{i * 18}ms"',
        )
    s.rule(x, y0 - 1, w, 2, s.t["ink"])


def headline(s, L, x, y, size, step, maxw):
    """Draw the three headline lines at one common size."""
    tight = 0 if s.rtl else -1  # Hebrew letters are not set tighter
    need = max(width(line, "title", size, tight) for line in L["headline"])
    size *= min(1, maxw / need)
    for i, line in enumerate(L["headline"]):
        s.text(x, y + i * step, line, "title", size, s.t["ink"], spacing=tight)


def banner(L, t, rtl, narrow):
    """Draw who this is and one real result."""
    v = fields(L)
    ink, mut = t["ink"], t["mut"]
    if narrow:
        s = Svg(390, 466, t, rtl)
        s.mark(2, 8, 26)
        s.text(36, 27, L["lab"], "bold", 16, mut, maxw=350)
        headline(s, L, 1, 86, 45, 45, 386)
        s.text(2, 210, L["bio"], "body", 17, ink, maxw=386)
        s.text(2, 243, "Carlos Ulisses Flores", "head", 20, ink)
        s.text(2, 264, L["role"], "body", 17, mut, maxw=386)
        series(s, 2, 402, 386, 52, 3.4)
        s.text(2, 425, L["baseline"], "bold", 16, ink, maxw=386)
        s.text(2, 449, L["caption_narrow"].format(**v), "body", 16, mut, maxw=386)
        return s
    s = Svg(840, 312, t, rtl)
    s.mark(4, 14, 26)
    s.text(38, 32, L["lab"], "bold", 14.5, mut)
    headline(s, L, 3, 102, 46, 47, 418)
    s.text(4, 233, L["bio"], "body", 16.5, ink, maxw=430)
    s.text(4, 272, "Carlos Ulisses Flores", "head", 18.5, ink)
    s.text(4, 295, L["role"], "body", 15.5, mut, maxw=430)
    s.text(462, 32, L["chart_title"].format(**v), "bold", 14, ink, maxw=374)
    series(s, 462, 228, 374, 80, 4.2)
    s.text(462, 249, L["baseline"], "bold", 14, ink, maxw=374)
    for i, line in enumerate(L["caption"]):
        s.text(462, 274 + i * 21, line.format(**v), "body", 14.5, mut, maxw=374)
    return s


def numbers(L, t, rtl, narrow):
    """Draw the four counts."""
    s = Svg(*((390, 146) if narrow else (840, 88)), t, rtl)
    counts = (C["orcid_works"], C["doi_records"], C["preregistered"], C["own_repositories"])
    for i, (n, label) in enumerate(zip(counts, L["numbers"], strict=True)):
        x, y = (2 + i % 2 * 194, 52 + i // 2 * 72) if narrow else (4 + (0, 196, 418, 660)[i], 60)
        room = 190 if narrow else (184, 210, 234, 172)[i]
        w = s.text(x, y, str(n), "title", 46 if narrow else 54, t["ink"], spacing=-1.5) + 9
        for j, line in enumerate(label):
            s.text(x + w, y - 19 + j * 19, line, "body", 15.5, t["mut"], maxw=room - w)
    return s


LRM = "\u200e"  # marks, in the Hebrew texts, a sign that belongs to the Latin word before it
W, P, SMALL = 410, 20, 15.5
CARD = 372  # shown width: two cards fit side by side in the README column of a profile page


def bars(s, y, rows, top, unit, x0=P):
    """Draw labelled bars; rows are (label, value, highlighted)."""
    label = min(max(width(r[0], "body", SMALL) for r in rows), 205)
    number = max(width(unit(r[1]), "bold", SMALL) for r in rows)
    x = x0 + label + 11
    room = s.w - x0 - x - number - 7
    for i, (text, value, hot) in enumerate(rows):
        s.text(x0, y + 13, text, "body", SMALL, s.t["ink"], maxw=label + 1)
        w = room * value / top
        s.bar(x, y, w, s.t["acc"] if hot else s.t["soft"], i)
        s.text(x + w + 7, y + 13, unit(value), "bold", SMALL, s.t["ink"])
        y += 29
    return y - 12


def isolation(s, y, K, L):
    """Tail of the time in system, by routing rule."""
    g = F["isolation"]
    values = (g["pool"], g["shuffle"], g["split"], g["key"])
    return bars(
        s,
        y,
        [(r, v, v == g["key"]) for r, v in zip(K["rows"], values, strict=True)],
        g["key"],
        lambda v: fmt(v, L) + "×",
    )


def gap(s, y, K, L):
    """Draw the false positive rate by number of cities, and with the package option that removes it."""
    rates = F["gap"]["rates"]
    rows = [(K["rows"][0].format(n=fmt(n, L)), v, n == rates[-1][0]) for n, v in rates]
    rows.append((K["rows"][1].format(n=fmt(rates[-1][0], L)), F["gap"]["nostitch"], False))
    return bars(s, y, rows, 100, lambda v: fmt(v, L) + "%")


def records(s, y, K, L):
    """Draw what the agent said and what it did, without the log and with it."""
    t, g = s.t, F["records"]
    right, left = W - P, W - P - 104
    before_w = s.text(left, y + 4, K["cols"][0], "bold", 13, t["mut"], end=True, maxw=90)
    w = s.text(right, y + 4, K["cols"][1], "bold", 13, t["mut"], end=True, maxw=78)
    s.rect(right - w - 19, y - 4, 14, 6, t["acc"])  # the key: a bar with the log, a tick without it
    s.rect(left - before_w - 9, y - 8, 3, 14, t["ink"])
    y += 27
    for i, (label, key) in enumerate(zip(K["rows"], ("false_done", "false_not_done", "passed"), strict=True)):
        before, after = g[key]
        hot = key != "passed"
        s.text(P, y, label, "body", SMALL, t["ink"], maxw=left - 56 - P)
        s.text(left, y, fmt(before, L) + "%", "body", SMALL, t["ink"], end=True)
        s.text(right, y, fmt(after, L) + "%", "bold", SMALL, t["ink"], end=True)
        full = W - 2 * P
        s.rule(P, y + 9, full, 6)
        s.rect(
            P,
            y + 9,
            full * after / 100,
            6,
            t["acc"] if hot else t["soft"],
            0,
            f' class="b" style="transform-origin:{"right" if s.rtl else "left"};animation-delay:{i * 90}ms"',
        )
        s.rect(P + full * before / 100 - 1.5, y + 5, 3, 14, t["ink"])
        y += 43
    return y - 22


def refusal(s, y, K, L):
    """One dot per prompt, by outcome."""
    t, g = s.t, F["refusal"]
    ring = f' stroke="{t["soft"]}" stroke-width="1.6"'
    kinds = (
        (g["clear"] + g["reasoned"], t["acc"], ""),
        (g["done"], t["soft"], ""),
        (g["prompts"] - g["exit_zero"], t["bg"], ring),
    )
    i = 0
    for n, fill, extra in kinds:
        for _ in range(n):
            s.dot(P + 7 + i % 25 * 14.8, y + 7 + i // 25 * 17, 5.6 if not extra else 4.9, fill, extra)
            i += 1
    y += 2 * 17 + 24
    for (n, fill, extra), label in zip(kinds, K["rows"], strict=True):
        s.dot(P + 9, y - 5, 5.6 if not extra else 4.9, fill, extra)
        s.text(P + 24, y, str(n), "bold", SMALL, t["ink"])
        s.text(P + 48, y, label, "body", SMALL, t["ink"], maxw=W - 2 * P - 48)
        y += 26
    return y - 22


def survey(s, y, K, L):
    """Prevalence of reported physical violence."""
    g = F["survey"]
    return bars(
        s,
        y,
        list(zip(K["rows"], (g["lgb"], g["hetero"]), (True, False), strict=True)),
        g["lgb"],
        lambda v: fmt(v, L) + "%",
    )


def brief(s, y, K, L):
    """Cost and return of the long brief, relative to the short request."""
    g = F["brief"]
    return bars(
        s,
        y,
        list(zip(K["rows"], (g["text_read"], g["ideas"]), (True, False), strict=True)),
        g["text_read"],
        lambda v: fmt(v, L) + "×",
    )


CHARTS = {f.__name__: f for f in (isolation, gap, records, refusal, survey, brief)}


def card(key, L, t, rtl, height=None):
    """Draw one finding: the claim, its chart and its limit. Without ``height``, fit the content."""
    K = L["cards"][key]
    s = Svg(W, height or 0, t, rtl)
    y = s.lines(P, 37, wrap(K["title"].format(**fields(L)), "head", 20, W - 2 * P), "head", 20, t["ink"], 25)
    y = s.lines(P, y + 27, wrap(K["note"].format(**fields(L)), "body", SMALL, W - 2 * P), "body", SMALL, t["mut"], 20)
    y = CHARTS[key](s, y + 15, K, L)
    indent = width(L["limit"], "bold", SMALL) + 9
    limit = wrap(K["limit"].format(**fields(L)), "body", SMALL, W - 2 * P - indent)
    need = y + 16 + 25 + (len(limit) - 1) * 20 + 17
    if height is None:
        return need
    y = height - (need - y)
    s.rule(P, y + 16, W - 2 * P)
    s.text(P, y + 41, L["limit"], "bold", SMALL, t["ink"])
    s.lines(P + indent, y + 41, limit, "body", SMALL, t["mut"], 20)
    s.out.append(
        f'<rect x=".75" y=".75" width="{W - 1.5}" height="{height - 1.5:.1f}" rx="8" fill="none" stroke="{t["line"]}" stroke-width="1.2"/>'
    )
    return s


def tool_rows(key, L):
    """Return the measured values of one tool as chart rows, or None when nothing was measured."""
    rows = L["tools"][key].get("rows")
    if not rows:
        return None
    g = F[f"tool_{key}"]
    if key == "asp":
        return list(zip(rows, (g["plain"], g["sentence"], g["plugin"]), (False, False, True), strict=True))
    return list(zip(rows, (g["with_check"], g["without"]), (True, False), strict=True))


def tool_values(L):
    """Return the values the tool texts may use."""
    return {**fields(L), **{f"{k}_{n}": v for k in ("tool_asp", "tool_profile") for n, v in F[k].items()}}


def tool_how(tool, L):
    """Return what a tool needs and, if it has one, the command typed after installing it."""
    return L["tools"][tool["key"]]["how"].format(command=tool.get("then", ""))


def tool_card(tool, L, t, rtl, height=None, lead=0):
    """Draw one tool: what it does, the one thing measured about it, its limit and what it needs.

    With a `height` the card stretches to it and keeps the requirement at the bottom, so the two
    cards of a row end on the same line; `lead` reserves lines for the first sentence, so their
    rules align. Without them the card is as tall as its content.
    """
    K, v, rows = L["tools"][tool["key"]], tool_values(L), tool_rows(tool["key"], L)
    room = W - 2 * P
    unit = (lambda n: f"{n}%") if tool["key"] == "asp" else str
    what = wrap(K["what"], "body", SMALL, room)
    needs = wrap(tool_how(tool, L), "body", SMALL, room)
    foot = 16 + 20 * len(needs) + 12  # rule, the lines, the bottom margin

    def draw(total):
        """Lay the card out and return it with the height its content needs."""
        s = Svg(W, total, t, rtl)
        y = s.lines(P, 36, wrap(tool["name"], "title", 20, room), "title", 20, t["ink"], 25)
        start = y + 27
        y = max(s.lines(P, start, what, "body", SMALL, t["ink"], 20), start + 20 * (lead - 1))
        s.rule(P, y + 14, room)
        y = s.lines(P, y + 38, wrap(K["fact"].format(**v), "bold", SMALL, room), "bold", SMALL, t["ink"], 20)
        if rows:
            y = bars(s, y + 12, rows, max(r[1] for r in rows), unit)
        if "limit" in K:
            limit = f"{L['limit']}: {K['limit'].format(**v)}"
            y = s.lines(P, y + 26, wrap(limit, "body", SMALL, room), "body", SMALL, t["mut"], 20)
        return s, y + 16 + foot

    natural = round(draw(0)[1])
    total = height or natural
    s, _ = draw(total)
    top = total - foot
    s.rule(P, top, room)
    s.lines(P, top + 26, needs, "body", SMALL, t["ink"], 20)
    s.out.append(
        f'<rect x=".75" y=".75" width="{W - 1.5}" height="{total - 1.5:.1f}" rx="8" fill="none" stroke="{t["line"]}" stroke-width="1.2"/>'
    )
    return s


def tool_alt(tool, L):
    """Say in words what a tool card shows, with its limit."""
    K, v = L["tools"][tool["key"]], tool_values(L)
    said = f"{tool['name']}. {K['what']} {K['fact'].format(**v)}"
    if rows := tool_rows(tool["key"], L):
        unit = "%" if tool["key"] == "asp" else ""
        said += " " + "; ".join(f"{a}: {b}{unit}" for a, b, _ in rows) + "."
    if "limit" in K:
        said += f" {L['limit']}: {K['limit'].format(**v)}"
    return f"{said} {tool_how(tool, L)}"


def pictures(lang):
    """Return every picture of one language as {path: content}."""
    L, rtl, out = LANGS[lang], lang == "he", {}
    for theme, t in THEMES.items():
        for name, draw in (("banner", banner), ("numbers", numbers)):
            for size in ("wide", "narrow"):
                out[f"assets/{lang}/{name}-{size}-{theme}.svg"] = draw(L, t, rtl, size == "narrow").svg()
        # Wide screens show two tools to a row, which share one height; a phone stacks them
        # and each keeps its own.
        for i in range(0, len(TOOLS), 2):
            row = TOOLS[i : i + 2]
            lead = max(len(wrap(L["tools"][x["key"]]["what"], "body", SMALL, W - 2 * P)) for x in row)
            height = max(tool_card(x, L, t, rtl, lead=lead).h for x in row)
            for tool in row:
                name = f"assets/{lang}/tool-{tool['key']}"
                out[f"{name}-wide-{theme}.svg"] = tool_card(tool, L, t, rtl, height, lead).svg()
                out[f"{name}-narrow-{theme}.svg"] = tool_card(tool, L, t, rtl).svg()
        for pair in ROWS:
            height = round(max(card(k, L, t, rtl) for k in pair))
            for k in pair:
                out[f"assets/{lang}/{k}-{theme}.svg"] = card(k, L, t, rtl, height).svg()
    return out


# --- text -----------------------------------------------------------------------------------------


def alt(key, L):
    """Say in words what a card shows, with its limit."""
    K, g = L["cards"][key], F[key]
    pct, times = (lambda v: fmt(v, L) + "%"), (lambda v: fmt(v, L) + "×")
    if key == "isolation":
        facts = zip(K["rows"], map(times, (g["pool"], g["shuffle"], g["split"], g["key"])), strict=True)
    elif key == "gap":
        facts = [(K["rows"][0].format(n=fmt(n, L)), pct(v)) for n, v in g["rates"]]
        facts.append((K["rows"][1].format(n=fmt(g["rates"][-1][0], L)), pct(g["nostitch"])))
    elif key == "records":
        facts = [
            (label, f"{pct(g[k][0])} ({K['cols'][0]}), {pct(g[k][1])} ({K['cols'][1]})")
            for label, k in zip(K["rows"], ("false_done", "false_not_done", "passed"), strict=True)
        ]
    elif key == "refusal":
        facts = zip(K["rows"], (g["clear"] + g["reasoned"], g["done"], g["prompts"] - g["exit_zero"]), strict=True)
    elif key == "survey":
        facts = zip(K["rows"], map(pct, (g["lgb"], g["hetero"])), strict=True)
    else:
        facts = zip(K["rows"], map(times, (g["text_read"], g["ideas"])), strict=True)
    listed = "; ".join(f"{a}: {b}" for a, b in facts)
    listed = listed[0].upper() + listed[1:]
    return f"{K['title'].format(**fields(L))}. {K['note'].format(**fields(L))}. {listed}. {L['limit']}: {K['limit'].format(**fields(L))}"


def picture(base, text, size, narrow=False):
    """Return a <picture> with dark and light sources and, if asked, a version for phones.

    It is one line on purpose: a line break inside a link shows as an underlined space.
    """
    phone = "(max-width: 600px)"
    sources = [(f"{phone} and (prefers-color-scheme: dark)", "narrow-dark"), (phone, "narrow-light")] if narrow else []
    wide = "wide-" if narrow else ""
    sources.append(("(prefers-color-scheme: dark)", f"{wide}dark"))
    body = "".join(f'<source media="{m}" srcset="{base}-{f}.svg">' for m, f in sources)
    return f'<picture>{body}<img src="{base}-{wide}light.svg" width="{size}" alt="{text}"></picture>'


def demo(text):
    """Return the recorded demonstration: a GIF per theme, a still for readers who ask for less motion.

    The files are recorded by ``assets/demo/check-*.tape``, not written by this script.
    """
    base, dark = "assets/demo/check", "(prefers-color-scheme: dark)"
    still = "(prefers-reduced-motion: reduce)"
    sources = [(f"{still} and {dark}", "dark.png"), (still, "light.png"), (dark, "dark.gif")]
    body = "".join(f'<source media="{m}" srcset="{base}-{f}">' for m, f in sources)
    return f'<picture>{body}<img src="{base}-light.gif" width="100%" alt="{text}"></picture>'


def readme(lang):
    """Return the README of one language."""
    L, a = LANGS[lang], f"assets/{lang}"
    doi = {k: f"https://doi.org/10.5281/zenodo.{v}" for k, v in {**DOI, **DOI_BY_LANG.get(lang, {})}.items()}
    v = {**fields(L), **{k: doi[k] for k in ("edge", "plan")}}
    names = {p: "README.md" if p == "en" else f"README.{p}.md" for p in LANGS}
    selector = " · ".join(
        f"**{LANGS[p]['lang']}**" if p == lang else f"[{LANGS[p]['lang']}]({n})" for p, n in names.items()
    )
    cards = "\n".join(f'<a href="{doi[k]}">{picture(f"{a}/{k}", alt(k, L), CARD)}</a>' for pair in ROWS for k in pair)
    works = "\n".join(
        f"- [{name}]({f'https://doi.org/10.5281/zenodo.{ref}' if ref.isdigit() else f'https://github.com/ulissesflores/{ref}'}): {what}"
        for name, ref, what in L["works"]
    )
    shown, blocks = [], []
    for tool in TOOLS:
        card_html = picture(f"{a}/tool-{tool['key']}", tool_alt(tool, L), CARD, True)
        shown.append(f'<a href="https://github.com/ulissesflores/{tool["repo"]}">{card_html}</a>')
        code = "```bash\n" + "\n".join(tool["commands"]) + "\n```"
        if lang == "he":  # commands stay left to right inside the right-to-left page
            code = f'<div dir="ltr">\n\n{code}\n\n</div>'
        blocks.append(code)
    pair = "\n".join(shown)
    cv = []
    entries = NUM["orcid"]["affiliations"]
    if set(L["aff"]) != {title for _, title, *_ in entries}:
        sys.exit(f"locales/{lang}.json: the keys of 'aff' are not the entries of the ORCID record")
    for _, title, _, start, end in entries:
        label = L["aff"][title]
        when = f"{start}–{end}" if end else L["since" if not cv else "started"].format(a=start)
        cv.append(f"- {label} ({when})")
    parts = [
        f"<!-- Generated by scripts/build.py from data/numbers.json and locales/{lang}.json. Edit those, not this file. -->",
        '<div dir="rtl">' if lang == "he" else "",
        picture(f"{a}/banner", L["banner_alt"].format(**v), "100%", True),
        picture(f"{a}/numbers", L["numbers_alt"].format(**v), "100%", True),
        selector,
        f"<sub>{L['counted_short'].format(**v)}</sub>",
        f"## {L['findings']}",
        f'<div align="center">\n{cards}\n</div>',
        f"## {L['tools_h']}",
        f'<div align="center">\n{pair}\n</div>',
        *blocks,
        f"## {L['check']}",
        L["check_text"],
        demo(L["check_alt"]),
        f"## {L['now']}",
        L["now_text"].format(**v),
        f"## {L['more']}",
        works,
        L["all"],
        f"<details>\n<summary>{L['cv']}</summary>\n\n" + "\n".join(cv) + "\n\n</details>",
        f"## {L['links']}",
        f"[{L['site']}](https://ulissesflores.com) · [ORCID](https://orcid.org/0000-0002-6034-7765) · "
        "[Lattes](https://lattes.cnpq.br/6905246706890561) · [LinkedIn](https://www.linkedin.com/in/ulisses-flores-75961921)",
        f'<a name="how-counted"></a>\n\n<sub>{L["counted"].format(**v)} {L["top_study"].format(**v)}</sub>',
        f"<sub><b>{L['cite_h']}.</b> {L['cite']}</sub>",
        f"<sub><b>{L['license_h']}.</b> {L['license']}</sub>",
        "</div>" if lang == "he" else "",
    ]
    if lang == "he":  # without the marks, neighbouring Latin links read as one left-to-right run, in reverse
        parts = [p.replace(" · ", " &rlm;·&rlm; ") for p in parts]
    return {names[lang]: "\n\n".join(p for p in parts if p) + "\n"}


def main():
    """Write or check every generated file."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare with the committed files instead of writing")
    check = ap.parse_args().check
    files = {}
    with ProcessPoolExecutor() as pool:
        for made in pool.map(pictures, LANGS):
            files |= made
    for lang in LANGS:
        files |= readme(lang)
    present = {str(p.relative_to(ROOT)) for lang in LANGS for p in (ROOT / "assets" / lang).glob("*")}
    extra = sorted(present - set(files))
    if check:
        stale = [
            p for p, body in files.items() if not (ROOT / p).exists() or (ROOT / p).read_text(encoding="utf-8") != body
        ]
        if stale or extra:
            sys.exit("not what the sources produce, run: python scripts/build.py\n" + "\n".join(stale + extra))
        print(f"{len(files)} generated files match their sources")
        return
    for p, body in files.items():
        (ROOT / p).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / p).write_text(body, encoding="utf-8")
    print(f"wrote {len(files)} files" + (f"; not generated any more: {extra}" if extra else ""))


if __name__ == "__main__":
    main()

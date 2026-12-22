# SPDX-License-Identifier: CC-BY-4.0
# Copyright 2026 Carlos Ulisses Flores (Codex Hash Ltda.)
"""Draw the profile banner as code, in the five languages of the READMEs, light and dark.

The banner carries identity and areas of work, and no number: the profile publishes no figure that a
reader cannot check at the ORCID record or at the site.

Claim map (no picture without a claim)
--------------------------------------
- ``banner-<lang>-{light,dark}.svg``: the name, the role and the areas of work stated in the ORCID
  biography (https://orcid.org/0000-0002-6034-7765) and at https://ulissesflores.com.

Hebrew pictures are drawn mirrored, right to left. Text is converted to outlines and the SVG hash
salt is fixed, so the pictures look the same without any installed font and do not change between
runs. Bidirectional text needs matplotlib 3.11 or newer.

Outputs
-------
- Deterministic SVG files in ``assets/brand/``; one summary line is printed.

Usage
-----
    PYTHONDONTWRITEBYTECODE=1 python assets/brand/make_brand.py

Author
------
Carlos Ulisses Flores, ORCID https://orcid.org/0000-0002-6034-7765
"""

import logging
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

REPO = "ulissesflores"
ACCENT = ("#1D4ED8", "#6EA8FE")
SECOND = ("#0F766E", "#2DD4BF")
CARDS = False


def numbers(lang):
    """Return the fields the banner needs; there is no headline number on purpose.

    Parameters
    ----------
    lang : str
        Language key of ``LANGS``.

    Returns
    -------
    dict
        ``hero`` (none) and ``sub`` (no placeholders).
    """
    return {"hero": None, "sub": {}, "cards": []}


def mark(c, t, x, y):
    """Draw the mark: a citation bracket pair around a dot.

    Parameters
    ----------
    c : Canvas
        Drawing surface.
    t : dict
        Theme colours.
    x, y : float
        Left end and height of the mark.
    """
    for bx, sign in ((x, 1), (x + 46, -1)):
        c.rect(bx, y - 9, 1.6, 18, fc=t["accent"], ec="none")
        c.rect(
            bx, y + 7.4, 7 * sign if sign > 0 else -7, 1.6, fc=t["accent"], ec="none"
        )
        c.rect(bx, y - 9, 7 * sign if sign > 0 else -7, 1.6, fc=t["accent"], ec="none")
    c.dot(x + 23, y, 5, fc=t["accent"], ec="none")


LANGS = {
    "en": {
        "dec": ".",
        "rtl": False,
        "kicker": "CODEX HASH RESEARCH LABORATORY",
        "title": ("Carlos Ulisses Flores", "applied AI, reproducible research."),
        "thesis": "Economist, CTO and Chief Researcher. Papers, data and code published openly, with DOIs.",
        "sub": "ORCID 0000-0002-6034-7765 · ulissesflores.com",
    },
    "pt-BR": {
        "dec": ",",
        "rtl": False,
        "kicker": "CODEX HASH RESEARCH LABORATORY",
        "title": ("Carlos Ulisses Flores", "IA aplicada, pesquisa reproduzível."),
        "thesis": "Economista, CTO e Pesquisador Chefe. Artigos, dados e código abertos, com DOI.",
        "sub": "ORCID 0000-0002-6034-7765 · ulissesflores.com",
    },
    "es": {
        "dec": ",",
        "rtl": False,
        "kicker": "CODEX HASH RESEARCH LABORATORY",
        "title": ("Carlos Ulisses Flores", "IA aplicada, investigación reproducible."),
        "thesis": "Economista, CTO e Investigador Jefe. Artículos, datos y código abiertos, con DOI.",
        "sub": "ORCID 0000-0002-6034-7765 · ulissesflores.com",
    },
    "it": {
        "dec": ",",
        "rtl": False,
        "kicker": "CODEX HASH RESEARCH LABORATORY",
        "title": ("Carlos Ulisses Flores", "IA applicata, ricerca riproducibile."),
        "thesis": "Economista, CTO e Ricercatore Capo. Articoli, dati e codice aperti, con DOI.",
        "sub": "ORCID 0000-0002-6034-7765 · ulissesflores.com",
    },
    "he": {
        "dec": ".",
        "rtl": True,
        "kicker": "CODEX HASH RESEARCH LABORATORY",
        "title": ("Carlos Ulisses Flores", "בינה מלאכותית יישומית, מחקר ניתן לשחזור."),
        "thesis": "כלכלן, CTO וחוקר ראשי. מאמרים, נתונים וקוד פתוחים, עם DOI.",
        "sub": "ORCID 0000-0002-6034-7765 · ulissesflores.com",
    },
}


# ---------------------------------------------------------------------------------------------
# Drawing engine (shared by the repositories; the content above it is the only difference)
# ---------------------------------------------------------------------------------------------
OUT = Path(__file__).resolve().parent


def themes():
    """Return the light and dark colour sets, built from the accent colours of this repository.

    Returns
    -------
    dict
        Theme name -> colours.
    """
    base = {
        "light": {
            "bg": "#F6F8FA",
            "ink": "#0B1B2B",
            "muted": "#5B6B7B",
            "line": "#D8DEE4",
            "card": "#FFFFFF",
        },
        "dark": {
            "bg": "#0D1117",
            "ink": "#E6EDF3",
            "muted": "#9BA7B4",
            "line": "#30363D",
            "card": "#161B22",
        },
    }
    for i, name in enumerate(("light", "dark")):
        base[name]["accent"] = ACCENT[i]
        base[name]["second"] = SECOND[i]
    return base


def setup():
    """Fix the backend, the font list and the SVG hash salt, so the output does not vary."""
    matplotlib.use("Agg")
    logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
    fonts = globals().get("FONTS", ["DejaVu Sans"])
    plt.rcParams.update(
        {"font.family": fonts, "svg.fonttype": "path", "svg.hashsalt": REPO}
    )


def localize(value, lang):
    """Write a number in the format of one language.

    Parameters
    ----------
    value : str
        The number as English writes it (``,`` for thousands, ``.`` for decimals).
    lang : str
        Language key of ``LANGS``.

    Returns
    -------
    str
        The same number with the separators of ``lang``.
    """
    if LANGS[lang]["dec"] == ".":
        return value
    return value.translate(str.maketrans({",": ".", ".": ","}))


class Canvas:
    """A figure whose axes span the whole canvas in points, drawn from the left or the right.

    With ``rtl`` true every x coordinate is mirrored and the horizontal alignment flips, so one
    layout serves Hebrew too.

    Parameters
    ----------
    width, height : int
        Canvas size in points (one unit is one point, so font sizes share the scale).
    color : str
        Background colour.
    rtl : bool
        Draw mirrored, right to left.
    """

    def __init__(self, width, height, color, rtl=False):
        """Create the figure and its full-canvas axes (see the class docstring)."""
        self.fig = plt.figure(figsize=(width / 72, height / 72), facecolor=color)
        self.ax = self.fig.add_axes((0, 0, 1, 1))
        self.ax.set_xlim(0, width)
        self.ax.set_ylim(0, height)
        self.ax.axis("off")
        self.width, self.rtl = width, rtl

    def _x(self, x, w=0):
        """Return the left edge of a box that starts at ``x`` in the left-to-right layout."""
        return self.width - x - w if self.rtl else x

    def box(self, x, y, w, h, radius, **kw):
        """Draw a rounded rectangle, mirrored when ``rtl``.

        Parameters
        ----------
        x, y : float
            Lower-left corner in the left-to-right layout.
        w, h : float
            Width and height.
        radius : float
            Corner radius.
        **kw
            Passed to ``FancyBboxPatch``.
        """
        style = f"round,pad=0,rounding_size={radius}"
        self.ax.add_patch(
            FancyBboxPatch((self._x(x, w), y), w, h, boxstyle=style, **kw)
        )

    def rect(self, x, y, w, h, **kw):
        """Draw a plain rectangle, mirrored when ``rtl``.

        Parameters
        ----------
        x, y : float
            Lower-left corner in the left-to-right layout.
        w, h : float
            Width and height.
        **kw
            Passed to ``Rectangle``.
        """
        self.ax.add_patch(Rectangle((self._x(x, w), y), w, h, **kw))

    def dot(self, x, y, r, **kw):
        """Draw a circle centred at (x, y), mirrored when ``rtl``.

        Parameters
        ----------
        x, y : float
            Centre in the left-to-right layout.
        r : float
            Radius.
        **kw
            Passed to ``Circle``.
        """
        self.ax.add_patch(Circle((self._x(x), y), r, **kw))

    def text(self, x, y, s, maxw=None, ha="left", **kw):
        """Write ``s`` at (x, y); shrink the font if it is wider than ``maxw`` points.

        Parameters
        ----------
        x, y : float
            Anchor point in the left-to-right layout.
        s : str
            Text.
        maxw : float, optional
            Maximum width in points; translations differ in length and must not overflow.
        ha : str
            Horizontal alignment (``left``, ``right`` or ``center``), flipped when ``rtl``.
        **kw
            Passed to ``Axes.text``.
        """
        if self.rtl:
            x, ha = self.width - x, {"left": "right", "right": "left"}.get(ha, ha)
        t = self.ax.text(x, y, s, ha=ha, **kw)
        if maxw:
            width = (
                t.get_window_extent(self.fig.canvas.get_renderer()).width
                * 72
                / self.fig.dpi
            )
            if width > maxw:
                factor = maxw / width * 0.98
                t.set_fontsize(t.get_fontsize() * factor)
                if factor < 0.9:
                    print(f"warning: text shrunk to {factor:.0%}: {s!r}")

    def save(self, path, color):
        """Write the SVG with no date in its metadata and close the figure.

        Parameters
        ----------
        path : pathlib.Path
            Output file.
        color : str
            Background colour.
        """
        self.fig.savefig(path, facecolor=color, metadata={"Date": None})
        plt.close(self.fig)


def stem(piece, lang, theme):
    """Name one brand picture: English keeps ``<piece>-<theme>.svg``, the others add the language.

    Parameters
    ----------
    piece : str
        ``banner`` or ``cards``.
    lang : str
        Language key of ``LANGS``.
    theme : str
        ``light`` or ``dark``.

    Returns
    -------
    pathlib.Path
        The output path.
    """
    return OUT / (
        f"{piece}-{theme}.svg" if lang == "en" else f"{piece}-{lang}-{theme}.svg"
    )


def banner(lang, theme, t, nums):
    """Draw the README banner: kicker, two-line title, thesis, subtitle and one headline number.

    Parameters
    ----------
    lang : str
        Language key of ``LANGS``.
    theme : str
        Theme name, used in the file name.
    t : dict
        Theme colours.
    nums : dict
        Output of ``numbers()``.
    """
    L = LANGS[lang]
    c = Canvas(1280, 320, t["bg"], L["rtl"])
    c.rect(0, 312, 1280, 8, fc=t["accent"], ec="none")
    mark(c, t, 64, 268)
    c.text(150, 266, L["kicker"], maxw=700, color=t["muted"], fontsize=13, va="center")
    hero = nums.get("hero")
    wide = 820 if hero else 1150
    bold = {"color": t["ink"], "fontsize": 40, "fontweight": "bold"}
    c.text(64, 206, L["title"][0], maxw=wide, **bold)
    c.text(64, 150, L["title"][1], maxw=wide, **bold)
    c.text(64, 92, L["thesis"], maxw=wide, color=t["accent"], fontsize=17)
    c.text(
        64, 52, L["sub"].format(**nums["sub"]), maxw=wide, color=t["muted"], fontsize=13
    )
    if hero:
        c.box(930, 52, 286, 216, 10, fc=t["card"], ec=t["line"], lw=1)
        c.text(
            954,
            196,
            hero["value"],
            maxw=240,
            color=t["accent"],
            fontsize=54,
            fontweight="bold",
        )
        c.text(954, 150, L["hero"], maxw=240, color=t["ink"], fontsize=14, va="top")
        if hero.get("bar") is not None:
            c.box(954, 72, 238, 14, 4, fc=t["line"], ec="none")
            c.box(954, 72, max(238 * hero["bar"], 8), 14, 4, fc=t["accent"], ec="none")
    c.save(stem("banner", lang, theme), t["bg"])


def cards(lang, theme, t, nums):
    """Draw the row of finding cards: a number, what it counts and a short reading.

    Parameters
    ----------
    lang : str
        Language key of ``LANGS``.
    theme : str
        Theme name, used in the file name.
    t : dict
        Theme colours.
    nums : dict
        Output of ``numbers()``.
    """
    L = LANGS[lang]
    n = len(L["cards"])
    gap, margin = 20, 30
    w = (1280 - 2 * margin - gap * (n - 1)) / n
    c = Canvas(1280, 300, t["bg"], L["rtl"])
    for i, ((label, note), card) in enumerate(
        zip(L["cards"], nums["cards"], strict=True)
    ):
        x = margin + i * (w + gap)
        c.box(x, 24, w, 252, 10, fc=t["card"], ec=t["line"], lw=1)
        c.rect(
            x + 22, 246, 36, 4, fc=t["accent"] if i % 2 == 0 else t["second"], ec="none"
        )
        c.text(
            x + 22, 222, label, maxw=w - 44, color=t["muted"], fontsize=12, va="center"
        )
        c.text(
            x + 22,
            160,
            card["value"],
            maxw=w - 44,
            color=t["ink"],
            fontsize=46,
            fontweight="bold",
        )
        if card.get("bar") is not None:
            c.box(x + 22, 128, w - 44, 10, 3, fc=t["line"], ec="none")
            c.box(
                x + 22,
                128,
                max((w - 44) * card["bar"], 6),
                10,
                3,
                fc=t["accent"],
                ec="none",
            )
        note = note.format(**card.get("fmt", {}))
        c.text(
            x + 22,
            108,
            note,
            maxw=w - 44,
            color=t["ink"],
            fontsize=13,
            va="top",
            linespacing=1.4,
        )
    c.save(stem("cards", lang, theme), t["bg"])


def main():
    """Draw every banner and every card row, in every language, light and dark."""
    setup()
    nums_by_lang = {lang: numbers(lang) for lang in LANGS}
    for lang in LANGS:
        for theme, t in themes().items():
            banner(lang, theme, t, nums_by_lang[lang])
            if globals().get("CARDS", True):
                cards(lang, theme, t, nums_by_lang[lang])
    write_sheet = globals().get("sheet")
    if write_sheet:
        write_sheet()
    per_language = 4 if globals().get("CARDS", True) else 2
    print(f"drew {len(LANGS) * per_language} pictures in {OUT}")


if __name__ == "__main__":
    main()

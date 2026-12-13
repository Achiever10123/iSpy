"""Dynamic interior designs. Every book gets its own look, and a new design must differ
from every earlier book's design in at least MIN_DIFF of the style choices."""
import colorsys
import json
import random
from pathlib import Path

from . import util
from .fonts import BODY, DISPLAY

REGISTRY = util.DATA / "_designs.json"
MIN_DIFF = 4
CHOICES = {
    "opener": ["number_big", "label_rule", "centered_ornament", "left_bar", "boxed_number"],
    "ornament": ["rule", "double_rule", "dots", "diamond", "short_rule"],
    "para": ["indent", "block"],
    "align": ["justify"],
    "heading_case": ["normal", "upper"],
    "pagenum": ["center", "outer", "center_dash", "outer_bar"],
    "tip": ["filled", "outline", "bar"],
    "quote": ["italic_center", "bar_left", "boxed"],
    "lines": ["solid", "dotted", "dashed"],
}
HUES = {  # hue ranges (0-1) that suit each mood
    "faith": [(.07, .14), (.55, .66), (.93, 1.0), (.22, .38)],
    "kids": [(0, 1)],
    "cozy": [(.0, .12), (.25, .4), (.93, 1.0)],
    "warm": [(.02, .12), (.8, .97), (.25, .45)],
    "classic": [(.55, .7), (.95, 1.0), (.3, .45), (.08, .12)],
    "modern": [(.5, .75), (.0, .05), (.4, .5)],
}
FINGER = ["body", "display", "opener", "ornament", "para", "pagenum", "tip", "quote", "hue"]


def _hex(h, l, s):
    r, g, b = colorsys.hls_to_rgb(h % 1, l, s)
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


def _make(mood, rng, prefs=None):
    prefs = prefs or {}
    bodies = [k for k, v in BODY.items() if mood in v[2]] or list(BODY)
    displays = [k for k, v in DISPLAY.items() if mood in v[1]] + ["(body bold)"]
    # a pen name's saved preferences narrow the choices (every book is still different from the others)
    only = [b for b in prefs.get("bodies") or [] if b in BODY]
    if only:
        bodies = only
    only = [x for x in prefs.get("displays") or [] if x in DISPLAY or x == "(body bold)"]
    if only:
        displays = only
    lo, hi = rng.choice(HUES.get(mood, HUES["modern"]))
    hue = rng.uniform(lo, hi)
    kids = mood == "kids"
    d = {k: rng.choice(v) for k, v in CHOICES.items()}
    d.update({
        "mood": mood, "body": rng.choice(bodies), "display": rng.choice(displays),
        "hue": round(hue * 12) % 12,
        "accent": _hex(hue, rng.uniform(.28, .4), rng.uniform(.4, .7)),
        "accent2": _hex(hue + rng.choice([.08, -.08, .5, .33]), rng.uniform(.35, .45), rng.uniform(.35, .6)),
        "tint": _hex(hue, rng.uniform(.93, .96), rng.uniform(.35, .6)),
        "ink": _hex(hue, .12, .15),
        "body_size": rng.choice([13, 13.5, 14]) if kids else rng.choice([10.5, 10.75, 11, 11.25, 11.5]),
        "leading": round(rng.uniform(1.32, 1.48), 2),
        "outer": rng.choice([.5, .55, .6, .65, .75]),
        "inner_extra": rng.choice([.2, .25, .3, .35]),
        "top": rng.choice([.65, .7, .75, .85]), "bottom": rng.choice([.7, .75, .8, .9]),
        "opener_drop": rng.choice([.6, .9, 1.2, 1.6, 2.0]),
        "title_scale": rng.choice([1.9, 2.2, 2.5, 2.8]),
        "line_gap": .42 if kids else rng.choice([.3, .32, .34]),
    })
    if DISPLAY.get(d["display"], ("", "", False))[2]:
        d["heading_case"] = "normal"
    for k in ("outer", "top", "bottom", "inner_extra", "body_size"):
        try:
            v = float(prefs.get(k))
        except (TypeError, ValueError):
            continue
        d[k] = round(max(8.0, min(20.0, v)) if k == "body_size" else max(.3, min(1.5, v)), 3)
    return d


def _load():
    return util.read_json(REGISTRY, {}) or {}


def _differs(a, b):
    return sum(a.get(k) != b.get(k) for k in FINGER) >= MIN_DIFF


def new_design(slug, mood, seed=None, prefs=None):
    """Make a design no earlier book shares, and record it. prefs: optional pen-name preferences
    (allowed body/heading fonts, fixed margins or body size)."""
    reg = _load()
    others = [v for k, v in reg.items() if k != slug]
    rng = random.Random(seed)
    for _ in range(500):
        d = _make(mood, rng, prefs)
        if all(_differs(d, o) for o in others):
            break
    reg[slug] = {k: d[k] for k in FINGER}
    util.write_json(REGISTRY, reg)
    return d


def forget(slug):
    reg = _load()
    if reg.pop(slug, None) is not None:
        util.write_json(REGISTRY, reg)


def describe(d):
    disp = d["display"] if d["display"] != "(body bold)" else d["body"] + " Bold"
    return ("%s body %.2gpt, %s headings, %s chapter openers, %s ornaments, %s paragraphs, "
            "page numbers %s" % (d["body"], d["body_size"], disp, d["opener"].replace("_", " "),
                                 d["ornament"].replace("_", " "), d["para"], d["pagenum"].replace("_", " ")))

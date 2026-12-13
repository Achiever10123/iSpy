"""Pen-name presets: the settings you reuse for every book under one pen name (author, style, trim size,
house rules, writing lines, output folder, favourite fonts and margins). Stored in projects/_presets.json."""
from pathlib import Path

from . import fonts, kdp, util

FILE = util.DATA / "_presets.json"
KEYS = ("author", "style", "audience", "trim", "pages", "format", "out_dir", "house_style", "q_lines", "w_lines",
        "pad_notes", "art_style", "instructions", "design_prefs")


def load():
    """{name: preset}."""
    raw = util.read_json(FILE, {}) or {}
    return {n: normalize(p) for n, p in (raw.get("presets") or {}).items() if isinstance(p, dict)}


def normalize(p):
    """Clean one preset: unknown keys dropped, numbers clamped, fonts checked against the font list."""
    out = {}
    for k in ("author", "style", "audience", "out_dir", "house_style", "art_style", "instructions"):
        if str(p.get(k) or "").strip():
            out[k] = str(p[k]).strip()[:2000]
    if p.get("trim") in kdp.TRIMS:
        out["trim"] = p["trim"]
    pg = p.get("pages")
    if isinstance(pg, (list, tuple)) and len(pg) == 2:
        try:
            lo, hi = sorted(int(x) for x in pg)
            out["pages"] = [max(kdp.MIN_PAGES, lo), min(600, max(hi, kdp.MIN_PAGES + 2))]
        except (TypeError, ValueError):
            pass
    if p.get("format") in ("PDF", "DOCX", "Both"):
        out["format"] = p["format"]
    for k, lo, hi in (("q_lines", 1, 15), ("w_lines", 1, 25)):
        try:
            out[k] = max(lo, min(hi, int(p[k])))
        except (KeyError, TypeError, ValueError):
            pass
    if "pad_notes" in p:
        out["pad_notes"] = bool(p["pad_notes"])
    dp = p.get("design_prefs") or {}
    clean = {}
    bodies = [b for b in dp.get("bodies") or [] if b in fonts.BODY]
    if bodies:
        clean["bodies"] = bodies
    displays = [x for x in dp.get("displays") or [] if x in fonts.DISPLAY or x == "(body bold)"]
    if displays:
        clean["displays"] = displays
    for k in ("outer", "top", "bottom", "inner_extra", "body_size"):
        try:
            clean[k] = float(dp[k])
        except (KeyError, TypeError, ValueError):
            pass
    if clean:
        out["design_prefs"] = clean
    return out


def save(name, preset):
    name = " ".join(str(name).split())[:60]
    if not name:
        raise ValueError("Give the preset a name (your pen name works well).")
    raw = util.read_json(FILE, {}) or {}
    raw.setdefault("presets", {})[name] = normalize(preset)
    util.write_json(FILE, raw)
    return name


def delete(name):
    raw = util.read_json(FILE, {}) or {}
    if raw.get("presets", {}).pop(name, None) is not None:
        util.write_json(FILE, raw)

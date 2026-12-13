"""Book blueprints: what each kind of book is made of and how its parts are written.
Add a new niche by adding an entry here, or describe it in plain words on the Tools tab (the AI blueprint
maker saves it to projects/_blueprints.json and it appears in the book type list)."""
import re
from pathlib import Path

from . import util

BLOCK_TYPES = ("heading{text}, para{text}, quote{text,cite}, prayer{text}, list{items,ordered}, "
               "tip{title,text}, question{text}, writing{label}, meta{items}, break{}")
IMAGE_TYPE = ", image{prompt,caption}"
IMAGE_RULE = ("'image' blocks: prompt = 40-80 words describing exactly what the picture shows (subject, "
              "setting, composition, mood), with no text, letters or logos in the picture; caption = a short "
              "caption, or empty for children's books.")

BLUEPRINTS = {
    "nonfiction": dict(
        label="Nonfiction / how-to / self-help", unit="Chapter", units=(8, 14), mood="modern",
        toc=True, intro=True, closing=True, words=(1200, 6000), questions=0, writing=False, require=[],
        guide="Teach clearly and practically. Use 2-5 'heading' sub-sections, short paragraphs, an "
              "occasional bullet 'list', and end with a 'tip' box giving one practical takeaway."),
    "devotional": dict(
        label="Devotional (daily readings)", unit="Day", units=(30, 31), mood="faith",
        toc=True, intro=True, closing=True, words=(250, 900), questions=1.5, writing=False,
        require=["quote", "prayer", "question"],
        guide="Each day: start with one 'quote' block holding a Bible verse (text, and cite with "
              "reference and translation; use the KJV unless told otherwise), then 3-5 'para' blocks "
              "of reflection, then a 'prayer' block, then 1-2 'question' blocks for reflection."),
    "workbook": dict(
        label="Workbook / Bible study / guided journal", unit="Lesson", units=(8, 12), mood="warm",
        toc=True, intro=True, closing=True, words=(300, 2000), questions=4.5, writing=True,
        require=["question", "writing"],
        guide="Each lesson: a short teaching section ('para' blocks, optional 'heading' and 'quote'), "
              "then 3-6 'question' blocks the reader answers in writing, and finish with exactly one "
              "'writing' block labelled 'In my own words'."),
    "cookbook": dict(
        label="Cookbook", unit="Recipe", units=(30, 60), mood="cozy", toc=True, intro=True,
        closing=False, words=(180, 700), questions=0, writing=False, require=["list"], numbered=False,
        guide="Each entry is one recipe: 1-2 short 'para' blocks of introduction, a 'meta' block "
              "(items like 'Serves 6', 'Prep 15 min', 'Cook 40 min'), 'heading' Ingredients followed by "
              "a 'list' with exact amounts, 'heading' Instructions followed by an ordered 'list', and an "
              "optional 'tip'. Amounts and times must be realistic and safe."),
    "fiction": dict(
        label="Fiction / novel / short stories", unit="Chapter", units=(12, 24), mood="classic",
        toc=False, intro=False, closing=False, words=(1500, 5000), questions=0, writing=False, require=[],
        guide="Only 'para' blocks, plus 'break' between scenes. Show, don't tell; put dialogue in "
              "quotation marks; keep strict continuity with the story so far."),
    "travel": dict(
        label="Travel guide", unit="Chapter", units=(8, 16), mood="modern", toc=True, intro=True,
        closing=True, words=(1500, 5000), questions=0, writing=False, require=["heading"], images=True,
        research=True,
        guide="Write a professional, practical travel guide chapter. Use 'heading' sub-sections, short "
              "'para' blocks, a 'meta' block of quick facts (e.g. best time to visit, getting there, budget "
              "level), 'list' blocks for places, food or itineraries (name + one line on why), and 'tip' boxes "
              "titled 'Insider tip' or 'Good to know'. Add 1-2 'image' blocks showing the place. Take every "
              "price, opening time, address, phone number, fee and rule ONLY from the research notes; if the "
              "notes don't have it, describe the place without that detail. Never invent specifics."),
    "product": dict(
        label="Product / device user guide", unit="Chapter", units=(10, 18), mood="modern", toc=True,
        intro=True, closing=True, words=(1200, 4500), questions=0, writing=False, require=["list"],
        images=True, research=True, product=True,
        guide="Write a clear, beginner-friendly how-to chapter for the product. Use 'heading' sub-sections, "
              "short 'para' blocks, numbered step-by-step 'list' blocks (ordered: true) with exact menu paths, "
              "and 'tip' boxes titled 'Tip' or 'Troubleshooting'. Add 1-3 'image' blocks for screenshots or "
              "photos, where prompt says exactly which screen or part of the product to show. Take every "
              "spec, price, menu name and setting ONLY from the research notes; if a detail is not in the "
              "notes, explain the task in general terms instead of guessing."),
    "kids_picture": dict(
        label="Children's picture book (story)", unit="Page", units=(22, 30), mood="kids", toc=False,
        intro=False, closing=False, words=(10, 60), questions=0, writing=False, require=["image"],
        images=True, layout="page", numbered=False,
        guide="This is one page of a picture book read aloud to young children. Return exactly one 'image' "
              "block (the illustration for this page) and 1-3 short 'para' blocks of story text, simple "
              "words, gentle rhythm, nothing scary. Keep characters, names and looks consistent with earlier "
              "pages; describe recurring characters the same way in every image prompt."),
    "kids_learning": dict(
        label="Children's learning book (ABC, counting, first words)", unit="Page", units=(24, 30),
        mood="kids", toc=False, intro=False, closing=False, words=(4, 40), questions=0, writing=False,
        require=["image", "heading"], images=True, layout="page", numbered=False,
        guide="This is one page of a learning book for young children. Return one 'heading' block with the "
              "big thing being learned (e.g. 'Aa', '3', 'Apple'), one 'image' block showing it clearly and "
              "simply, and one short 'para' (one or two easy sentences, e.g. 'A is for apple. Crunch!')."),
    "kids_bedtime": dict(
        label="Children's bedtime story collection", unit="Story", units=(8, 15), mood="kids", toc=True,
        intro=False, closing=False, words=(400, 1500), questions=0, writing=False, require=["image"],
        images=True,
        guide="Write one complete, gentle bedtime story with a beginning, a small problem and a calm, happy "
              "ending that winds down toward sleep. Use 'para' blocks with short sentences and add 1-2 "
              "'image' blocks at natural moments. Nothing scary or sad."),
    "kids_reader": dict(
        label="Children's early reader / chapter book", unit="Chapter", units=(6, 12), mood="kids",
        toc=True, intro=False, closing=False, words=(300, 1800), questions=0, writing=False,
        require=["image"], images=True,
        guide="Write one chapter for young independent readers at the age in the audience: short sentences, "
              "familiar words, lots of dialogue, a little humour, and a hook at the end of the chapter. Use "
              "'para' blocks (and 'break' between scenes) plus one 'image' block. Keep characters consistent."),
    "ispy": dict(
        label="I Spy book (look-and-find, ages 2-5)", unit="Scene", units=(12, 40), mood="kids", toc=False,
        intro=False, closing=False, words=(0, 0), questions=0, writing=False, require=[], images=True,
        special="ispy", layout="pz",
        guide="Each scene is one I Spy picture: one clear, cheerful setting packed with easy-to-recognise "
              "things to find and count. Every scene is a different place or moment."),
    "puzzle": dict(
        label="Puzzle book (word search, sudoku, mazes, logic grids)", unit="Puzzle", units=(10, 250),
        mood="modern", toc=False, intro=False, closing=False, words=(0, 0), questions=0, writing=False,
        require=[], special="puzzle", layout="pz", kinds=["wordsearch", "sudoku", "maze", "logic"],
        kinds_default=["wordsearch", "sudoku", "maze", "logic"],
        guide="Each entry is one puzzle."),
    "activity": dict(
        label="Kids activity book (dot-to-dot, tracing, counting, patterns, matching, mazes)", unit="Activity",
        units=(12, 120), mood="kids", toc=False, intro=False, closing=False, words=(0, 0), questions=0,
        writing=False, require=[], special="puzzle", layout="pz",
        kinds=["dots", "trace", "count", "odd", "pattern", "match", "maze", "wordsearch"],
        kinds_default=["dots", "trace", "count", "odd", "pattern", "match", "maze"],
        guide="Each entry is one activity page for young children. Every page is built and checked in code."),
    "coloring": dict(
        label="Coloring book (one picture per page)", unit="Page", units=(20, 80), mood="auto", toc=False,
        intro=False, closing=False, words=(0, 0), questions=0, writing=False, require=[], images=True,
        special="coloring", layout="pz",
        guide="Each page is one coloring picture: a single clear subject or scene drawn as simple black outline "
              "art with big shapes and open areas that are easy to color. Every page is a different subject "
              "within the book's theme."),
    "journal": dict(
        label="Guided journal (prompts + writing lines)", unit="Day", units=(30, 90), mood="warm", toc=True,
        intro=True, closing=False, words=(40, 160), questions=3, writing=True, require=["question", "writing"],
        guide="Each entry: one short 'quote' or 'para' block (1-3 sentences) that sets the theme for the day, "
              "then exactly 3 'question' blocks (prompts the reader answers by writing), then one 'writing' "
              "block labelled 'Free write'. Keep every sentence warm and specific; no filler."),
    "affirmations": dict(
        label="Daily affirmations (one page per day)", unit="Day", units=(30, 60), mood="warm", toc=True,
        intro=True, closing=True, words=(30, 100), questions=0, writing=True, require=["heading", "writing"],
        guide="Each entry is one daily affirmation page: a 'heading' block holding the affirmation itself (one "
              "short first-person sentence, e.g. 'I am calm and capable.'), then 1-2 short 'para' blocks of "
              "encouragement (what it means and how to live it today), one 'tip' block titled 'Try this today' "
              "with one tiny action, and one 'writing' block labelled 'My reflection'."),
    "kids_jokes": dict(
        label="Children's joke & riddle book", unit="Page", units=(24, 40), mood="kids", toc=False, intro=False,
        closing=False, words=(8, 45), questions=0, writing=False, require=["image"], images=True,
        layout="page", numbered=False,
        guide="This is one page of a joke-and-riddle book for children. Return exactly one 'image' block (a funny "
              "illustration for the joke) and two short 'para' blocks: first the joke or riddle question, then "
              "the answer. Keep it clean, kind and original; never copy jokes from other books."),
    "custom": dict(
        label="Other niche (describe the structure)", unit="Section", units=(8, 20), mood="auto",
        toc=True, intro=True, closing=True, words=(200, 6000), questions=0, writing=False, require=[],
        guide=""),
}

COPYRIGHT = {
    "devotional": "Scripture quotations are taken from the King James Version (KJV), which is in the "
                  "public domain.",
    "workbook": "Scripture quotations, where used, are taken from the King James Version (KJV), which "
                "is in the public domain.",
    "cookbook": "The author has made every effort to ensure the recipes are accurate. Readers with food "
                "allergies or dietary restrictions should check every ingredient and follow safe food "
                "handling practices.",
    "nonfiction": "This book is for general information only and is not a substitute for professional "
                  "advice. The author and publisher are not liable for any use of its contents.",
    "travel": "Travel information was researched and checked at the time of writing. Prices, opening "
              "hours, routes and entry rules change often; confirm details with official sources before you "
              "travel. The author and publisher are not responsible for any loss or inconvenience.",
    "product": "This is an independent, unofficial guide. It is not affiliated with, authorised or endorsed "
               "by the product's manufacturer. All product names and trademarks belong to their owners. "
               "Features and menus can change with software updates.",
    "puzzle": "All puzzles in this book are original. Solutions to every puzzle are at the back of the book.",
    "activity": "All activities in this book are original. Answers to the puzzles are at the back of the book.",
    "coloring": "All pictures in this book are original. Please color safely: use non-toxic crayons, pencils or "
                "markers, and keep small pieces away from very young children.",
    "journal": "This journal is for personal reflection and is not a substitute for professional advice.",
    "affirmations": "This book is for encouragement and personal reflection and is not a substitute for "
                    "professional advice.",
    "fiction": "This is a work of fiction. Names, characters, places and incidents are products of the "
               "author's imagination; any resemblance to actual persons or events is coincidental.",
}


def mood_for(btype, title, audience):
    mood = BLUEPRINTS[btype]["mood"]
    text = (title + " " + audience).lower()
    if any(w in text for w in ("kid", "child", "toddler", "preschool", "ages ", "boys", "girls")):
        return "kids"
    if mood == "auto":
        if any(w in text for w in ("god", "bible", "pray", "faith", "jesus", "christ", "scripture", "devotion")):
            return "faith"
        if any(w in text for w in ("recipe", "cook", "bake", "kitchen", "meal")):
            return "cozy"
        return "modern"
    return mood


def copyright_lines(btype, author, year):
    lines = ["Copyright \u00a9 %s %s" % (year, author),
             "All rights reserved. No part of this book may be reproduced in any form without written "
             "permission from the author, except for brief quotations in reviews."]
    text = BLUEPRINTS.get(btype, {}).get("copyright")
    if not text:
        if btype.startswith("kids_") or btype == "ispy":
            btype = "fiction" if btype not in ("kids_learning", "kids_jokes", "ispy") else ""
        text = COPYRIGHT.get(btype)
    if text:
        lines.append(text)
    return lines


# ======================= custom blueprints (made on the Tools tab) =======================
CUSTOM_FILE = util.DATA / "_blueprints.json"
BUILTIN = set(BLUEPRINTS)
BLOCK_NAMES = ("heading", "para", "quote", "prayer", "list", "tip", "question", "writing", "meta", "break", "image")
MOODS = ("modern", "faith", "warm", "cozy", "classic", "kids", "auto")


def _int(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError):
        return default


def _float(v, lo, hi, default):
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return default


def _flag(v, default=False):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "on")
    return bool(v) if v is not None else default


def _pair(v, default, lo, hi):
    v = list(v) if isinstance(v, (list, tuple)) else []
    v = (v + list(default))[:2] if len(v) < 2 else v[:2]
    a, b = _int(v[0], lo, hi, default[0]), _int(v[1], lo, hi, default[1])
    return min(a, b), max(a, b)


def sanitize(spec):
    """Turn an untrusted dict (from the AI, or a hand-edited file) into a safe blueprint.
    Returns (blueprint, key, notes). Nothing in a spec can run code: only known fields, all clamped."""
    from . import kdp
    spec = spec if isinstance(spec, dict) else {}
    notes = []
    label = re.sub(r"\s+", " ", str(spec.get("label") or "")).strip()[:80]
    if not label:
        label = "Custom book"
        notes.append("No name given - called it 'Custom book'.")
    key = str(spec.get("key") or "")
    if not re.fullmatch(r"c_[a-z0-9_]{3,40}", key):
        key = "c_" + (re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:36] or "book")
    layout = "page" if str(spec.get("layout")) == "page" else "flow"
    lo, hi = _pair(spec.get("units"), (8, 20), 1, 400)
    wl, wh = _pair(spec.get("words"), (200, 2000), 0, 9000)
    if layout == "page":
        wl, wh = min(wl, 60), min(max(wh, wl), 120)
    questions = _float(spec.get("questions"), 0, 12, 0)
    writing = _flag(spec.get("writing"))
    images = _flag(spec.get("images"))
    require = [b for b in dict.fromkeys(str(x).lower() for x in (spec.get("require") or [])) if b in BLOCK_NAMES]
    if writing and "writing" not in require:
        require.append("writing")
    if questions and "question" not in require:
        require.append("question")
    if "image" in require:
        images = True
    if images and layout == "page" and "image" not in require:
        require.append("image")
    mood = str(spec.get("mood") or "auto").lower()
    if mood not in MOODS:
        notes.append("Look '%s' isn't one of the known looks - using auto." % mood)
        mood = "auto"
    guide = re.sub(r"[ \t]+", " ", str(spec.get("guide") or "")).strip()[:1500]
    if not guide:
        guide = ("Write clear, specific, original text for this part using 'heading' sub-sections and short "
                 "'para' blocks, and finish with one 'tip' block.")
        notes.append("No writing instructions given - added a plain default.")
    kw = []
    for w in (spec.get("keywords") or [])[:12]:
        w = re.sub(r"\s+", " ", str(w).lower()).strip()[:30]
        if len(w) >= 3 and w not in kw:
            kw.append(w)
    bp = dict(label=label, unit=re.sub(r"\s+", " ", str(spec.get("unit", "Section"))).strip()[:20], units=(lo, hi),
              mood=mood, toc=_flag(spec.get("toc"), True), intro=_flag(spec.get("intro"), True),
              closing=_flag(spec.get("closing"), True), words=(wl, wh), questions=round(questions, 1),
              writing=writing, require=require, guide=guide, layout=layout, numbered=_flag(spec.get("numbered"), True),
              custom=True, description=str(spec.get("description") or "")[:600])
    if images:
        bp["images"] = True
    if _flag(spec.get("research")):
        bp.update(research=True,
                  research_what=re.sub(r"\s+", " ", str(spec.get("research_what") or "topic")).strip()[:40])
    if spec.get("copyright"):
        bp["copyright"] = str(spec["copyright"]).strip()[:600]
    if kw:
        bp["keywords"] = kw
    if spec.get("trim") in kdp.TRIMS:
        bp["trim"] = spec["trim"]
    if spec.get("icon"):
        bp["icon"] = str(spec["icon"])[:4]
    if layout == "page":
        bp.update(toc=False, intro=False, closing=False, numbered=False)
    return bp, key, notes


def load_custom():
    """(Re)load projects/_blueprints.json into BLUEPRINTS, in place (every module sees the same dict)."""
    for k in [k for k, v in BLUEPRINTS.items() if v.get("custom")]:
        del BLUEPRINTS[k]
    raw = util.read_json(CUSTOM_FILE, {}) or {}
    for key, spec in (raw.get("blueprints") or {}).items():
        bp, k, _ = sanitize(dict(spec, key=key))
        if k not in BUILTIN:
            BLUEPRINTS[k] = bp
    return [k for k, v in BLUEPRINTS.items() if v.get("custom")]


def save_custom(spec):
    """Save (or replace) one custom blueprint. Returns its key."""
    bp, key, _ = sanitize(spec)
    raw = util.read_json(CUSTOM_FILE, {}) or {}
    raw.setdefault("blueprints", {})[key] = {k: (list(v) if isinstance(v, tuple) else v) for k, v in bp.items()}
    util.write_json(CUSTOM_FILE, raw)
    load_custom()
    return key


def delete_custom(key):
    raw = util.read_json(CUSTOM_FILE, {}) or {}
    if raw.get("blueprints", {}).pop(key, None) is not None:
        util.write_json(CUSTOM_FILE, raw)
    load_custom()


load_custom()

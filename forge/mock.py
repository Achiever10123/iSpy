"""Fake model replies so layouts can be tested without Groq."""
import random
import re

W = ("grace light morning quiet patience steady hope river window kindness garden promise season "
     "gentle courage table story harvest simple rest journey faithful practice heart small daily").split()


def _n(key, text, default):
    m = re.search(key + r":\s*(\d+)", text)
    return int(m.group(1)) if m else default


def _sent(rng):
    s = " ".join(rng.choice(W) for _ in range(rng.randint(8, 16)))
    return s[0].upper() + s[1:] + "."


def _para(rng, words):
    out = []
    while sum(len(x.split()) for x in out) < words:
        out.append(_sent(rng))
    return " ".join(out)


def respond(system, prompt):
    rng = random.Random(prompt[-200:])
    task = re.search(r"TASK:\s*(\w+)", prompt).group(1)
    if task == "suggest":
        return {"type": "workbook", "audience": "Adults", "style": "Warm and conversational",
                "unit_label": "Lesson"}
    if task == "outline":
        n = _n("ENTRIES", prompt, 10)
        return {"book_summary": "A test book.",
                "units": [{"title": "Test Title Number %d" % (i + 1), "brief": _sent(rng)} for i in range(n)]}
    if task == "themes":
        n = _n("ENTRIES", prompt, 10)
        return {"themes": [{"title": "Test Theme %d" % (i + 1), "brief": _sent(rng)} for i in range(n)]}
    if task == "wordlist":
        pool = ("SNOWMAN SLEIGH REINDEER COCOA MITTENS SCARF CANDLE WREATH STAR ANGEL BELLS CAROL GIFT RIBBON "
                "TINSEL COOKIE GINGER PINE HOLLY FROST WINTER CHIMNEY STOCKING LANTERN SNOWFLAKE IGLOO SKATES "
                "SLED ELF TOYS NORTH PUDDING FIREPLACE BLANKET").split()
        rng.shuffle(pool)
        return {"words": pool}
    if task == "logic":
        n = _n("ITEMS", prompt, 4)
        cats = [{"name": "Friend", "items": ["Mia", "Leo", "Ava", "Sam", "Zoe"][:n]},
                {"name": "Pet", "items": ["parrot", "cat", "dog", "hamster", "rabbit"][:n], "pos": "owns the {x}",
                 "neg": "does not own the {x}"},
                {"name": "Colour", "items": ["red", "blue", "green", "yellow", "purple"][:n], "pos": "likes {x}",
                 "neg": "does not like {x}"},
                {"name": "Town", "items": ["Paris", "Rome", "Oslo", "Lima", "Cairo"][:n], "pos": "lives in {x}",
                 "neg": "does not live in {x}"}]
        return {"intro": _para(rng, 30), "noun": "friend", "categories": cats[:_n("CATS", prompt, 3)]}
    if task == "coloring":
        return {"scene": _para(rng, 45), "caption": "A friendly little friend"}
    if task == "blueprint":
        m = re.search(r"DESCRIPTION:\s*(.+)", prompt, re.S)
        desc = (m.group(1) if m else "test niche").strip()[:200]
        words = re.findall(r"[A-Za-z]+", desc)[:4] or ["Test", "Niche"]
        return {"label": " ".join(words).title(), "unit": "Entry", "units": [10, 20], "mood": "auto", "toc": True,
                "intro": True, "closing": True, "words": [300, 900], "questions": 1, "writing": True,
                "require": ["question", "writing"], "images": False, "layout": "flow", "numbered": True,
                "guide": "Write one short entry: a few 'para' blocks, then one 'question' block and one 'writing' block.",
                "keywords": [w.lower() for w in words if len(w) > 3][:3], "description": desc}
    if task == "ispy":
        names = ["candy cane", "snowman", "mitten", "star", "teddy bear", "gift", "bell", "sled"]
        rng.shuffle(names)
        return {"setting": _para(rng, 45), "items": [{"name": nm, "plural": nm + "s", "count": rng.randint(1, 5)}
                                                     for nm in names[:_n("ITEMS", prompt, 5)]]}
    target = _n("TARGET_WORDS", prompt, 600)
    blocks, words = [], 0
    if "layout: page" in system:
        if "'heading'" in system and "learning" in system:
            blocks.append({"type": "heading", "text": rng.choice("ABCDEFG") + rng.choice("abcdefg")})
        blocks.append({"type": "image", "prompt": "A friendly fox in a sunny meadow. " + _sent(rng), "caption": ""})
        blocks.append({"type": "para", "text": _para(rng, max(5, target - 10))})
        return {"summary": "Test page.", "blocks": blocks}
    if "'image'" in system:
        blocks.append({"type": "image", "prompt": _para(rng, 40), "caption": "A view of " + rng.choice(W)})
    if "'quote'" in system:
        blocks.append({"type": "quote", "text": _sent(rng), "cite": "Psalm 23:1 (KJV)"})
    while words < target * 0.8:
        if len(blocks) % 5 == 2:
            blocks.append({"type": "heading", "text": "A " + rng.choice(W).title() + " Heading"})
        p = _para(rng, max(10, min(80, target // 2 if target < 160 else target)))
        words += len(p.split())
        blocks.append({"type": "para", "text": p})
        if len(blocks) == 6 and "'list'" in system:
            blocks.append({"type": "list", "ordered": False, "items": [_sent(rng) for _ in range(3)]})
            blocks.append({"type": "tip", "title": "Try this", "text": _sent(rng) + " " + _sent(rng)})
    if "'prayer'" in system:
        blocks.append({"type": "prayer", "text": _para(rng, 40)})
    if "'question'" in system:
        blocks += [{"type": "question", "text": _sent(rng)[:-1] + "?"} for _ in range(2)]
    if "'writing'" in system:
        blocks.append({"type": "writing", "label": "In my own words"})
    return {"summary": "Test summary.", "blocks": blocks}


def research(prompt):
    return "- Test fact one (source: https://example.com)\n- Test fact two (source: https://example.com)"

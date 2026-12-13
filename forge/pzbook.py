"""Puzzle books and I Spy books: page planning, outline (with the mix selector) and writing.
The AI only supplies themes, word lists, logic-puzzle casts and I Spy scenes; the puzzles themselves
are built and checked in code (puzzles.py)."""
import math
import random
import re
import time
import uuid

from . import actpuz as A, kdp, llm, puzzles as P
from .blueprints import BLUEPRINTS

LEVEL_CHOICES = ["Easy", "Medium", "Hard", "Easy to hard (progressive)"]
ORDER_CHOICES = ["Mixed throughout", "Grouped by type"]


def special(s):
    return BLUEPRINTS[s["type"]].get("special")


def per_solution_page(s):
    return 2 if s.get("large_print") else 4


# ---------- planning ----------
def plan(s, d, n):
    sp = special(s)
    if sp == "ispy":
        est, ppu = 3 + 2 * n, 2
    elif sp == "coloring":
        ppu = 2 if s.get("color_blank_back", True) else 1
        est = 3 + ppu * n
    else:
        est, ppu = 3 + n + math.ceil(n / per_solution_page(s)), 1
    return {"words": 0, "words_per_page": 0, "pages_per_unit": ppu, "est_pages": est}


def suggest_units(s, d):
    lo, hi = BLUEPRINTS[s["type"]]["units"]
    target = sum(s["pages"]) / 2
    return min(range(lo, hi + 1), key=lambda n: abs(plan(s, d, n)["est_pages"] - target))


def _levels(choice, count):
    if (choice or "").startswith("Easy to"):
        return [P.LEVELS[min(2, i * 3 // max(1, count))] for i in range(count)]
    lv = (choice or "Medium").lower()
    return [lv if lv in P.LEVELS else "medium"] * count


def _mix(s, n):
    """[(ptype, level)] for n puzzles from the mix selector."""
    bp = BLUEPRINTS[s["type"]]
    allowed = bp.get("kinds") or P.ADULT_KINDS
    default = bp.get("kinds_default") or allowed
    kinds = [k for k in s.get("pz_kinds") or default if k in allowed] or list(default)[:1]
    wts = {k: max(1, int((s.get("pz_weights") or {}).get(k, 3))) for k in kinds}
    tot = sum(wts.values())
    raw = {k: n * wts[k] / tot for k in kinds}
    cnt = {k: int(raw[k]) for k in kinds}
    for k in sorted(kinds, key=lambda k: raw[k] - cnt[k], reverse=True)[:n - sum(cnt.values())]:
        cnt[k] += 1
    if n >= len(kinds):  # every chosen type appears at least once
        for k in kinds:
            if not cnt[k]:
                big = max(cnt, key=cnt.get)
                cnt[big] -= 1
                cnt[k] = 1
    items = []
    for ki, k in enumerate(kinds):
        for j, lv in enumerate(_levels(s.get("pz_level"), cnt[k])):
            items.append(((j + .5) / cnt[k], ki, k, lv))
    if s.get("pz_order") == ORDER_CHOICES[1]:
        items.sort(key=lambda t: (t[1], t[0]))
    else:
        items.sort(key=lambda t: (t[0], t[1]))
    return [(k, lv) for _, _, k, lv in items]


# ---------- outline ----------
def _themes(s, kind, n):
    from .books import _book_lines
    themes, feedback = [], ""
    for _ in range(3):
        data = llm.chat_json(
            "You are a puzzle-book editor planning an original book for Amazon KDP. Reply only with JSON.",
            "TASK: themes\n%s\nENTRIES: %d\nPuzzle type: %s\nSuggest %d different, specific themes for the %s "
            "puzzles in this book, all fitting the book's subject and audience. No two themes alike.\n"
            'Reply as {"themes": [{"title": "2-5 word theme title", "brief": "one sentence on what it covers"}]}%s'
            % (_book_lines(s), n, P.SINGULAR[kind], n, P.SINGULAR[kind].lower(), feedback), temperature=.9)
        themes = [t for t in data.get("themes", []) if isinstance(t, dict) and str(t.get("title", "")).strip()]
        if len(themes) >= n:
            break
        feedback = "\nYou returned %d themes; return exactly %d." % (len(themes), n)
    if not themes:
        raise llm.LLMError("The model returned no themes. Press the button again.")
    out = []
    for i in range(n):
        t = themes[i % len(themes)]
        out.append((str(t["title"]).strip() + ("" if i < len(themes) else " %d" % (i // len(themes) + 1)),
                    str(t.get("brief", "")).strip()))
    return out


def make_outline(p, n):
    s = p.settings
    mix = _mix(s, n)
    need = {k: sum(1 for x, _ in mix if x == k) for k in ("wordsearch", "logic")}
    themes = {k: iter(_themes(s, k, c)) for k, c in need.items() if c}
    seen, rows = {}, []
    for k, lv in mix:
        seen[k] = seen.get(k, 0) + 1
        title, brief = next(themes[k]) if k in themes else ("%s %d" % (P.SINGULAR[k], seen[k]), "")
        rows.append({"uid": uuid.uuid4().hex[:8], "include": True, "kind": "unit", "title": title,
                     "brief": brief, "ptype": k, "level": lv})
    return p.save_outline({"summary": "", "rows": rows})


# ---------- writing ----------
def _aspect(s):
    w, h = kdp.TRIMS[s["trim"]]
    return (w - 1.4) / max(1.0, h - 2.6)  # space left for the maze under the page header


def _wordlist(s, row, n, want):
    from .books import _book_lines
    feedback = ""
    for _ in range(3):
        data = llm.chat_json(
            "You write word lists for word search puzzles. Reply only with JSON.",
            "TASK: wordlist\n%s\nTheme: %s - %s\nWORDS: %d\nList %d different words or short phrases for a "
            "word search on this theme. Each at most %d letters long (spaces don't count), well known to the "
            "audience, family-friendly. No duplicates, no plural of another word on the list, no word that "
            "contains another word on the list.\nReply as {\"words\": [\"...\"]}%s"
            % (_book_lines(s), row["title"], row["brief"], want + 10, want + 10, n, feedback), temperature=.8)
        words = [str(w) for w in data.get("words", []) if str(w).strip()]
        if len(P.ws_words(words, n)) >= max(6, int(want * .8)):
            return words
        feedback = "\nToo few usable words last time: keep every word %d letters or fewer." % n
    return words


def _logic_theme(s, row, level):
    from .books import _book_lines
    k, n = P.lg_size(level)
    feedback = ""
    for _ in range(3):
        data = llm.chat_json(
            "You create logic grid puzzles. Reply only with JSON.",
            "TASK: logic\n%s\nTheme: %s - %s\nCATS: %d\nITEMS: %d\nCreate the cast for one logic grid puzzle with "
            "exactly %d categories of exactly %d items each. The first category is the people (or main things). "
            "Every other category needs a 'pos' and 'neg' phrase containing {x} that completes the sentence "
            "\"Mia ___\", e.g. pos \"owns the {x}\", neg \"does not own the {x}\"; pos \"lives in {x}\", neg "
            "\"does not live in {x}\". Items are 1-3 words, all different.\nReply as {\"intro\": \"2-3 sentence "
            "story that sets up the puzzle without giving any answer away\", \"noun\": \"singular word for the "
            "first category, e.g. friend\", \"categories\": [{\"name\": \"Friend\", \"items\": [...]}, "
            "{\"name\": \"Pet\", \"items\": [...], \"pos\": \"owns the {x}\", \"neg\": \"does not own the {x}\"}]}%s"
            % (_book_lines(s), row["title"], row["brief"], k, n, k, n, feedback), temperature=.8)
        cats = data.get("categories") or []
        ok = len(cats) >= k
        clean = []
        for i, c in enumerate(cats[:k]):
            items = list(dict.fromkeys(str(x).strip() for x in (c.get("items") or []) if str(x).strip()))
            if len(items) < n:
                ok = False
                break
            cat = {"name": str(c.get("name") or "Category %d" % (i + 1)).strip(), "items": items[:n]}
            if i:
                pos, neg = str(c.get("pos") or ""), str(c.get("neg") or "")
                if pos.count("{x}") != 1 or neg.count("{x}") != 1:
                    pos, neg = "goes with {x}", "does not go with {x}"
                cat.update(pos=pos.strip(), neg=neg.strip())
            clean.append(cat)
        all_items = [x for c in clean for x in c["items"]]
        if ok and len(set(all_items)) == len(all_items):
            return {"intro": str(data.get("intro", "")).strip(), "noun": str(data.get("noun") or "person").strip().lower(),
                    "cats": clean}
        feedback = "\nLast answer was unusable: give exactly %d categories with %d different items each." % (k, n)
    raise llm.LLMError("The model couldn't build this logic puzzle's cast. Press the button again.")


def write_puzzle(p, row):
    s = p.settings
    kind, level = row.get("ptype") or "wordsearch", row.get("level") or "medium"
    large, rng = bool(s.get("large_print")), random.Random()
    if kind == "wordsearch":
        n, want = P.ws_size(level, large)
        words = _wordlist(s, row, n, want)
        try:
            data = P.make_wordsearch(words, level, large, rng)
        except ValueError as e:
            raise llm.LLMError("Word search '%s': %s. Press the button again." % (row["title"], e))
    elif kind in A.KINDS:
        idx, used = 0, []
        for r in p.rows():
            if r["uid"] == row["uid"]:
                break
            if r.get("ptype") == kind:
                idx += 1
                if kind == "dots":
                    used += [b["data"]["shape"] for b in (p.unit(r["uid"]) or {}).get("blocks", []) if b.get("ptype") == "dots"]
        data = A.make(kind, level, rng, idx, used)
    elif kind == "sudoku":
        data = P.make_sudoku(level, rng)
    elif kind == "maze":
        data = P.make_maze(level, large, _aspect(s), rng)
    else:
        data = P.make_logic(_logic_theme(s, row, level), level, rng)
    if not P.verify(kind, data):
        raise llm.LLMError("A puzzle failed its check; press the button again.")
    u = {"title": row["title"], "blocks": [{"type": "puzzle", "ptype": kind, "level": level, "data": data}],
         "summary": "%s (%s)" % (P.SINGULAR[kind], level), "words": 0, "target": 0,
         "written": time.strftime("%Y-%m-%d %H:%M")}
    p.save_unit(row["uid"], u)
    return u


def write_spy(p, row):
    from .books import _book_lines
    s = p.settings
    m, mx = int(s.get("spy_items", 5)), int(s.get("spy_max", 5))
    rows = p.rows()
    used = []
    for r in rows:
        if r["uid"] == row["uid"]:
            break
        for b in (p.unit(r["uid"]) or {}).get("blocks", []):
            used += [it["name"] for it in b.get("items", []) if isinstance(it, dict)]
    feedback = ""
    for _ in range(3):
        data = llm.chat_json(
            "You plan I Spy picture books for young children. Reply only with JSON.",
            "TASK: ispy\n%s\nScene: %s - %s\nITEMS: %d\nMAX: %d\nThings already used in earlier scenes (pick "
            "different ones where you can): %s\nPlan one I Spy scene. Choose exactly %d different, easy-to-recognise "
            "things that belong in this scene, each with a count from 1 to %d (use a mix of counts).\nReply as "
            "{\"setting\": \"40-70 words describing the scene for the illustrator: place, mood, colours, "
            "composition; don't list the counts\", \"items\": [{\"name\": \"candy cane\", \"plural\": \"candy canes\", "
            "\"count\": 3}]}%s"
            % (_book_lines(s), row["title"], row["brief"], m, mx, ", ".join(used[-60:]) or "none", m, mx, feedback),
            temperature=.8)
        items, names = [], set()
        for it in data.get("items") or []:
            if not isinstance(it, dict):
                continue
            name = re.sub(r"\s+", " ", str(it.get("name", ""))).strip().lower()
            if not name or name in names:
                continue
            try:
                cnt = min(mx, max(1, int(it.get("count", 1))))
            except (TypeError, ValueError):
                cnt = 1
            names.add(name)
            items.append({"name": name, "plural": str(it.get("plural") or name + "s").strip().lower(), "count": cnt})
        if len(items) >= min(3, m) and str(data.get("setting", "")).strip():
            break
        feedback = "\nLast answer was unusable: give a setting and exactly %d items." % m
    else:
        raise llm.LLMError("The model couldn't plan scene '%s'. Press the button again." % row["title"])
    items = items[:m]
    show = ", ".join("%d %s" % (it["count"], it["name"] if it["count"] == 1 else it["plural"]) for it in items)
    friend = (s.get("spy_friend") or "").strip()
    prompt = ("%s The picture must clearly show exactly %s, each one easy to see and not overlapping the others%s. "
              "Bright, busy but uncluttered, friendly for ages 2-5."
              % (str(data["setting"]).strip().rstrip("."), show,
                 (", plus %s peeking out somewhere small but findable" % friend) if friend else ""))
    blk = {"type": "ispy", "setting": str(data["setting"]).strip(), "items": items, "prompt": prompt, "friend": friend}
    u = {"title": row["title"], "blocks": [blk], "summary": "Find: " + show, "words": 0, "target": 0,
         "written": time.strftime("%Y-%m-%d %H:%M")}
    p.save_unit(row["uid"], u)
    return u


def write_coloring(p, row):
    from .books import _book_lines
    s = p.settings
    feedback, scene, data = "", "", {}
    for _ in range(3):
        data = llm.chat_json(
            "You plan coloring books for Amazon KDP. Reply only with JSON.",
            "TASK: coloring\n%s\nPage: %s - %s\nPlan one coloring page. Reply as {\"scene\": \"40-70 words describing "
            "exactly what the picture shows: the main subject, what it is doing, a few simple background things and the "
            "composition; no text or letters in the picture\", \"caption\": \"a short friendly caption of at most 8 "
            "words (a fun fact or a phrase), or empty\"}%s" % (_book_lines(s), row["title"], row["brief"], feedback),
            temperature=.8)
        scene = str(data.get("scene") or data.get("prompt") or "").strip()
        if scene:
            break
        feedback = "\nLast answer was unusable: give a scene description."
    else:
        raise llm.LLMError("The model couldn't plan page '%s'. Press the button again." % row["title"])
    prompt = ("%s. Coloring-book page: clean bold black outlines of even thickness on a plain white background, no "
              "shading, no gray, no solid black areas, large simple shapes with open spaces that are easy to color, "
              "nothing touching the page edges, no text or letters." % scene.rstrip("."))
    blk = {"type": "coloring", "scene": scene, "caption": str(data.get("caption") or "").strip()[:80], "prompt": prompt}
    u = {"title": row["title"], "blocks": [blk], "summary": scene[:120], "words": 0, "target": 0,
         "written": time.strftime("%Y-%m-%d %H:%M")}
    p.save_unit(row["uid"], u)
    return u


def write_unit(p, row):
    sp = special(p.settings)
    if sp == "ispy":
        return write_spy(p, row)
    if sp == "coloring":
        return write_coloring(p, row)
    return write_puzzle(p, row)

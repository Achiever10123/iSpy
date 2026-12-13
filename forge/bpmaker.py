"""AI blueprint maker: describe a new kind of book in plain words, get a blueprint for it.
The AI only fills in a small fixed form (see blueprints.sanitize); nothing it writes can run as code."""
import os
import shutil
import tempfile
from pathlib import Path

from . import blueprints as B, llm

SYSTEM = ("You design book blueprints for a KDP manuscript generator. A blueprint says what one entry of a book "
          "is made of, so the generator can write every entry with the right pieces. Reply only with JSON.")

SCHEMA = """Reply as one JSON object with exactly these keys:
{"label": "short name of this kind of book, 2-6 words",
 "unit": "what one entry is called, singular, e.g. Trip, Day, Recipe, Lesson, Page",
 "units": [fewest, most],   // how many entries such a book usually has
 "words": [fewest, most],   // words in one entry (a page-per-entry book is 10-150; a chapter is 600-3000)
 "mood": "one of: modern, faith, warm, cozy, classic, kids, auto",
 "toc": true or false, "intro": true or false, "closing": true or false,
 "questions": average number of 'question' blocks per entry (0 if none),
 "writing": true if each entry ends with blank writing lines,
 "images": true if entries have pictures, "layout": "flow" (text flows over pages) or "page" (exactly one printed page per entry, for picture books),
 "require": ["block types every entry must contain"],
 "guide": "2-5 sentences telling the writer exactly which blocks to produce for ONE entry and in what order, naming them in single quotes",
 "copyright": "one-sentence disclaimer for the copyright page, or empty",
 "keywords": ["3-8 lowercase words or phrases a title of this kind of book contains"],
 "research": true if entries need current facts from the web (prices, hours, specs), "research_what": "what is researched, e.g. fishing spot",
 "icon": "one emoji", "description": "one sentence summary"}
Block types you may use in 'require' and 'guide': heading{text}, para{text}, quote{text,cite}, prayer{text}, list{items,ordered}, tip{title,text}, question{text}, writing{label}, meta{items}, break{}, image{prompt,caption}.
Rules: 'question' blocks are prompts the reader answers on lined space; 'writing' is a block of blank lines for free writing. Never invent block types. Keep the guide concrete and specific to this niche."""

EXAMPLE = ('Example for "a fishing log book for beginners": {"label": "Fishing log book", "unit": "Trip", "units": [30, 60], '
           '"words": [40, 140], "mood": "modern", "toc": true, "intro": true, "closing": false, "questions": 4, "writing": true, '
           '"images": false, "layout": "flow", "require": ["meta", "question", "writing"], "guide": "Each entry is one fishing trip: '
           'start with a \'meta\' block (items like Date, Place, Weather, Water), then 4 \'question\' blocks (what was caught, what '
           'bait worked, what to do differently, what was learned), then one \'writing\' block labelled \'Notes\'.", "copyright": "", '
           '"keywords": ["fishing", "angler", "catch log"], "research": false, "icon": "\\U0001F3A3", "description": "A trip-by-trip '
           'fishing diary."}')


def draft(description, current=None, change=""):
    """Ask the AI for a blueprint. Returns (spec dict, notes list). `current` + `change` revise an earlier draft."""
    description = (description or "").strip()
    if len(description) < 8:
        raise llm.LLMError("Describe the kind of book in a sentence or two first.")
    if current and change.strip():
        import json
        prompt = ("TASK: blueprint\nDESCRIPTION: %s\nThis is the current blueprint:\n%s\nThe author wants this change: %s\n"
                  "Return the complete updated blueprint.\n%s" % (description, json.dumps(current, ensure_ascii=False), change.strip(), SCHEMA))
    else:
        prompt = "TASK: blueprint\nDESCRIPTION: %s\n%s\n%s" % (description, SCHEMA, EXAMPLE)
    data = llm.chat_json(SYSTEM, prompt, temperature=.5, max_tokens=2500)
    if not isinstance(data, dict):
        raise llm.LLMError("The model's answer wasn't a blueprint. Press the button again.")
    bp, key, notes = B.sanitize(data)
    spec = {k: (list(v) if isinstance(v, tuple) else v) for k, v in bp.items() if k != "custom"}
    spec["key"] = key
    spec["description"] = spec.get("description") or description[:300]
    return spec, notes


def selftest(spec):
    """Build a tiny sample book from the blueprint in test mode (no Groq, nothing saved) to prove it works.
    Returns {"ok": bool, "pages": int, "pdf": bytes|None, "problems": [str]}."""
    from . import books, build
    bp, key, _ = B.sanitize(spec)
    problems = []
    tmp = Path(tempfile.mkdtemp(prefix="ispy-selftest-"))
    had = key in B.BLUEPRINTS
    old_bp = B.BLUEPRINTS.get(key)
    old_mock = os.environ.get("BOOKFORGE_MOCK")
    os.environ["BOOKFORGE_MOCK"] = "1"
    B.BLUEPRINTS[key] = bp
    p = None
    try:
        s = dict(title="Blueprint selftest sample", subtitle="", author="Test Author", type=key, audience="general readers",
                 unit_label=bp["unit"], style="Clear and friendly", instructions="", house_style="",
                 trim=bp.get("trim") or ("8.5 x 8.5 in" if bp["layout"] == "page" else "6 x 9 in"), pages=[24, 60],
                 format="PDF", out_dir=str(tmp), q_lines=4, w_lines=6, pad_notes=True, art_style="", research=False)
        p = books.Project.create(s)
        n = max(2, min(4, bp["units"][0]))
        books.make_outline(p, n)
        for r in p.rows():
            books.write_unit(p, r, int(sum(bp["words"]) / 2) or 100)
        for r, st, u in p.statuses():
            if st != "written":
                problems.append("'%s' didn't get written" % r["title"])
        res = build.build(p, log=lambda *a: None)
        pdf = Path(res["pdf"]).read_bytes() if Path(res["pdf"]).exists() else None
        return {"ok": not problems and pdf is not None, "pages": res["pages"], "pdf": pdf, "problems": problems}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "pages": 0, "pdf": None, "problems": ["%s: %s" % (type(e).__name__, e)]}
    finally:
        if had:
            B.BLUEPRINTS[key] = old_bp
        else:
            B.BLUEPRINTS.pop(key, None)
        if old_mock is None:
            os.environ.pop("BOOKFORGE_MOCK", None)
        else:
            os.environ["BOOKFORGE_MOCK"] = old_mock
        if p is not None:
            p.delete()
        shutil.rmtree(tmp, ignore_errors=True)


def used_by(key):
    """Titles of books that use this blueprint (a blueprint in use can't be deleted)."""
    from . import books
    out = []
    for slug in books.Project.all():
        try:
            s = books.Project(slug).settings
        except Exception:  # noqa: BLE001
            continue
        if s.get("type") == key:
            out.append(s.get("title", slug))
    return out

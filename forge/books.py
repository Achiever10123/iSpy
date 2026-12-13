"""Projects on disk, page planning, outline and chapter writing."""
import json
import math
import re
import time
import uuid
from pathlib import Path

from . import design as D, kdp, llm, pzstyle, style as mystyle, util
from .blueprints import BLUEPRINTS, BLOCK_TYPES, IMAGE_RULE, IMAGE_TYPE, mood_for
from .fonts import BODY

ROOT = Path(__file__).resolve().parent.parent
PROJECTS = util.DATA
PART_WORDS = 1300  # longest piece asked for in one call (keeps requests inside free-tier limits)
_GEN, _TOUCH, _INFO = {}, {}, {}  # per-book save counter / last-save time / cached sidebar info (this session)


def slugify(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:60] or "book"


class Project:
    def __init__(self, slug):
        self.slug, self.dir = slug, PROJECTS / slug

    def _rw(self, name, value=None, default=None):
        """Read (value=None) or save a JSON file of this book. Saves are atomic, so stopping the app in the
        middle of a save can't leave a half-written file; a damaged file reads as `default`."""
        p = self.dir / name
        if value is None:
            return util.read_json(p, default)
        util.write_json(p, value)
        _GEN[self.slug] = _GEN.get(self.slug, 0) + 1
        _TOUCH[self.slug] = time.time()
        return value

    def _mt(self, name):
        try:
            return (self.dir / name).stat().st_mtime_ns
        except OSError:
            return 0

    settings = property(lambda s: s._rw("settings.json", default={}))
    design = property(lambda s: s._rw("design.json", default={}))
    outline = property(lambda s: s._rw("outline.json", default={"rows": []}))

    def save_settings(self, v): return self._rw("settings.json", v)
    def save_design(self, v): return self._rw("design.json", v)
    def save_outline(self, v): return self._rw("outline.json", v)
    def unit(self, uid): return self._rw("units/%s.json" % uid)
    def save_unit(self, uid, v): return self._rw("units/%s.json" % uid, v)

    def rows(self):
        return [r for r in self.outline.get("rows", []) if r.get("include", True)]

    def status(self, row):
        u = self.unit(row["uid"])
        if not u:
            return "to write"
        return "written" if u.get("title") == row["title"] else "title changed"

    def statuses(self, rows=None):
        """[(row, status, unit)] reading each part's file once (the Write tab used to read every file 3-4 times)."""
        out = []
        for r in (self.rows() if rows is None else rows):
            u = self.unit(r["uid"])
            st = "to write" if not u else ("written" if u.get("title") == r["title"] else "title changed")
            out.append((r, st, u))
        return out

    def new_design(self, seed=None):
        s = self.settings
        d = D.new_design(self.slug, mood_for(s["type"], s["title"], s.get("audience", "")), seed,
                         prefs=s.get("design_prefs"))
        d["pz"] = pzstyle.pick(seed, self.other_looks())
        return self.save_design(d)

    def other_looks(self):
        """Puzzle/activity looks of every other book, so this one can be made different."""
        out = []
        for f in PROJECTS.glob("*/design.json"):
            if f.parent.name != self.slug:
                try:
                    out.append(json.loads(f.read_text(encoding="utf-8")).get("pz"))
                except ValueError:
                    pass
        return [o for o in out if o]

    def ensure_look(self):
        d = self.design
        if "pz" not in d:
            d["pz"] = pzstyle.pick(None, self.other_looks())
            self.save_design(d)
        return d

    @staticmethod
    def all():
        """Slugs, most recently worked-on first."""
        ps = [p for p in PROJECTS.glob("*") if (p / "settings.json").exists()]

        def touched(p):
            """Three stat calls per book instead of one per written part (a 250-puzzle book has 250 files)."""
            t = [_TOUCH.get(p.name, 0)]
            for f in ("settings.json", "outline.json", "units"):
                try:
                    t.append((p / f).stat().st_mtime)
                except OSError:
                    pass
            return max(t)
        return [p.name for p in sorted(ps, key=touched, reverse=True)]

    def info(self):
        """Title, type and progress for the sidebar list."""
        key = (_GEN.get(self.slug, 0), self._mt("settings.json"), self._mt("outline.json"))
        hit = _INFO.get(self.slug)
        if not hit or hit[0] != key:  # the sidebar asks for every book on every click: only re-read on a change
            s = self.settings
            rows = self.rows()
            sts = self.statuses(rows)
            done = sum(1 for _, st, _ in sts if st == "written")
            words = sum((u or {}).get("words", 0) or 0 for _, _, u in sts)
            hit = _INFO[self.slug] = (key, {"title": s.get("title", self.slug), "type": s.get("type", ""),
                                            "done": done, "total": len(rows), "words": words})
        return dict(hit[1], built=(self.dir / "last_build.json").exists())

    def words(self):
        return sum((self.unit(r["uid"]) or {}).get("words", 0) or 0 for r in self.rows())

    def delete(self):
        import shutil
        D.forget(self.slug)
        shutil.rmtree(self.dir, ignore_errors=True)

    @classmethod
    def create(cls, settings):
        base = slug = slugify(settings["title"])
        k = 2
        while (PROJECTS / slug / "settings.json").exists():  # never overwrite another book
            slug = "%s-%d" % (base, k)
            k += 1
        p = cls(slug)
        p.save_settings(settings)
        if not p.design:
            p.new_design()
        return p


# ---------- page planning ----------
def words_per_page(s, d, pages):
    w, h = kdp.TRIMS[s["trim"]]
    g = kdp.geometry(s["trim"], d, pages)
    tw, th = (w - g["inner"] - g["outer"]) * 72, (h - g["top"] - g["bottom"]) * 72
    cpl = tw / (d["body_size"] * BODY[d["body"]][1])
    return cpl * th / (d["body_size"] * d["leading"]) * .78 / 5.9


def plan(s, d, n_units):
    """Words per unit that lands the book inside the page range. Every part starts on a new page,
    so short parts are sized to fill whole pages instead of leaving half-empty ones."""
    bp = BLUEPRINTS[s["type"]]
    if bp.get("special"):
        from . import pzbook
        return pzbook.plan(s, d, n_units)
    lo, hi = s["pages"]
    target = (lo + hi) / 2
    fixed = 2 + ((1 + n_units // 30) if bp["toc"] else 0)
    if bp.get("layout") == "page":  # one part = one printed page
        return {"words": int(sum(bp["words"]) / 2), "words_per_page": 0, "pages_per_unit": 1,
                "est_pages": fixed + n_units}
    th = kdp.TRIMS[s["trim"]][1] - d["top"] - d["bottom"]
    gap = d["line_gap"]
    extra = (bp["questions"] * (s.get("q_lines", 4) * gap + .45)
             + (s.get("w_lines", 6) * gap + .5 if bp["writing"] else 0)) / th
    pu = max(.6, (target - fixed) / max(1, n_units))
    pu_eff = pu if pu >= 3 else max(1, math.floor(pu + .25))
    wpp = words_per_page(s, d, target)
    opener = .35 if pu_eff >= 2 else .55  # a part that must fit on one or two pages: its heading takes a bigger share
    if pu_eff - opener - extra < .4:  # heading + writing lines leave no room for text: use whole extra pages
        pu_eff = math.ceil(opener + extra + .4)
    words = int(max(.4, pu_eff - opener - extra) * wpp * .92)
    return {"words": words, "words_per_page": int(wpp), "pages_per_unit": round(pu_eff, 2),
            "est_pages": int(fixed + n_units * max(pu_eff, math.ceil(opener + extra + .01)))}


def suggest_units(s, d):
    bp = BLUEPRINTS[s["type"]]
    if bp.get("special"):
        from . import pzbook
        return pzbook.suggest_units(s, d)
    lo, hi = bp["units"]
    target = sum(s["pages"]) / 2
    best = None
    for n in range(lo, max(lo, hi) + 1):
        pl = plan(s, d, n)
        w = pl["words"]
        off = 0 if bp["words"][0] <= w <= bp["words"][1] else min(abs(w - bp["words"][0]), abs(w - bp["words"][1])) / 50
        score = off + abs(pl["est_pages"] - target) / 2
        if best is None or score < best[0]:
            best = (score, n)
    return best[1]


# ---------- prompts ----------
def _book_lines(s):
    bp = BLUEPRINTS[s["type"]]
    out = ['Book: "%s"%s by %s' % (s["title"], (": " + s["subtitle"]) if s.get("subtitle") else "", s["author"]),
           "Kind of book: %s" % (s.get("custom_kind") or bp["label"]),
           "Audience: %s" % (s.get("audience") or "general adult readers"),
           "Writing style: %s" % (s.get("style") or "clear and engaging")]
    if s.get("instructions"):
        out.append("Author's instructions: " + s["instructions"])
    if bp.get("images"):
        out.append("Illustration / photo style for image prompts: %s" % (s.get("art_style") or "matches the book"))
    if s.get("house_style"):
        out.append("House style rules (follow exactly): " + s["house_style"])
    out += mystyle.prompt_lines(s.get("my_style"))
    return "\n".join(out)


# Keyword rules: (type, pattern, weight). Strong, unambiguous niche words score high.
RULES = [
    ("coloring", r"colou?ring (books?|pages?)|colou?ring|colou?r(ing)? by number|mandalas?", 11),
    ("activity", r"activity (books?|workbooks?)|dot[- ]to[- ]dot|connect the dots|tracing|odd one out|"
                 r"matching games?|games? for kids|brain games for kids", 10),
    ("journal", r"journal|diary|gratitude|log ?book|notebook", 8),
    ("affirmations", r"affirmations?", 9),
    ("kids_jokes", r"jokes?|riddles?|knock[- ]knock|tongue twisters?", 8),
    ("puzzle", r"word ?searche?s?|word ?finds?|sudokus?|mazes?|logic (grids?|puzzles?)|crosswords?|brain ?teasers?|"
               r"puzzles?", 10),
    ("ispy", r"\bi[ -]?spy\b|look[ -]and[ -]find|seek[ -]and[ -]find|hidden picture", 12),
    ("cookbook", r"cook ?book|recipes?|baking|kitchen|meals?|dishes|soul food|slow cooker|air fryer|casserole|"
                 r"dinner|desserts?|cookies|soups?|grill(ing)?|vegan|keto", 8),
    ("devotional", r"devotional|devotions?|daily (readings?|prayers?)|\d+[- ]days? (of|with|to) |advent|lent\b|"
                   r"scripture for each day", 8),
    ("workbook", r"workbook|bible study|guided journal|journal|study guide|prompts|reflection|planner|tracker|"
                 r"worksheets?|exercises", 7),
    ("kids_learning", r"\babc\b|alphabet|counting|first words|numbers? 1|shapes and colou?rs|learn(ing)? to (read|count)", 9),
    ("kids_bedtime", r"bedtime|goodnight|good night|sleepy|tuck(ed)? in", 8),
    ("kids_reader", r"early reader|chapter book|first reader|level \d reader", 8),
    ("kids_picture", r"picture book|read[- ]aloud|story ?book", 7),
    ("kids_picture", r"for (toddlers|preschoolers|little ones)|ages? [1-6]( ?(-|to) ?[2-8])?", 2),
    ("travel", r"travel guide|travel|itinerar(y|ies)|things to do|visit(ing)?|vacation|holiday guide|\btrip\b", 6),
    ("product", r"user guide|user manual|beginner'?s guide to (the )?(iphone|ipad|kindle|android|alexa|echo|samsung|"
                r"galaxy|apple watch|macbook|windows)|iphone|ipad|kindle|macbook|chromebook|apple watch|"
                r"galaxy s\d+|pixel \d+|for seniors.*(phone|tablet)|step[- ]by[- ]step manual", 9),
    ("fiction", r"\bnovel\b|a novel|short stories|a (mystery|thriller|romance)|murder|detective|saga|chronicles|"
                r"book (one|two|1|2) of|a tale", 6),
    ("nonfiction", r"how to|guide|handbook|secrets|the art of|strategies|habits|mindset|biography|history of|"
                   r"essentials|101|for beginners|complete guide|blueprint", 4),
]
KIDS = r"\bkids?\b|children'?s?|toddlers?|preschool|ages? \d|boys|girls|little ones|baby|babies"
PUZZLE_KINDS = [("wordsearch", r"word ?search|word ?find"), ("sudoku", r"sudoku"), ("maze", r"mazes?\b"),
                ("logic", r"logic|brain ?teaser")]
TRIM_FOR = {"puzzle": "8.5 x 11 in", "ispy": "8.5 x 8.5 in", "kids_picture": "8.5 x 8.5 in",
            "kids_learning": "8.5 x 8.5 in", "cookbook": "8 x 10 in", "workbook": "8.5 x 11 in",
            "activity": "8.5 x 11 in", "coloring": "8.5 x 11 in", "journal": "6 x 9 in",
            "affirmations": "5.5 x 8.5 in", "kids_jokes": "8.5 x 8.5 in"}
PUZZLE_KINDS_EXTRA = [("dots", r"dot[- ]to[- ]dot|connect the dots"), ("trace", r"tracing|trace"),
                      ("count", r"counting|count"), ("odd", r"odd one out"), ("pattern", r"patterns?"),
                      ("match", r"matching")]


def detect_rules(title, subtitle=""):
    """Score every type from keywords. Returns [(type, score, matched words)], best first."""
    t = (" %s %s " % (title, subtitle)).lower()
    kids = bool(re.search(KIDS, t))
    scores = {}
    custom = [(k, "|".join(re.escape(w) for w in bp["keywords"]), 8) for k, bp in BLUEPRINTS.items() if bp.get("keywords")]
    for typ, pat, w in RULES + custom:
        hits = [m.group(0).strip() for m in re.finditer(r"\b(?:%s)\b" % pat, t)]
        if hits and typ in scores:  # a second rule for the same type adds to it
            scores[typ] = (scores[typ][0] + w, sorted(set(scores[typ][1] + hits)))
            continue
        if hits:
            sc = w + 2 * (len(set(hits)) - 1)
            if typ.startswith("kids_") or typ in ("ispy", "activity"):
                sc += 4 if kids else -2
            elif typ == "coloring" and kids:
                sc += 2
            elif kids and typ in ("fiction", "nonfiction"):
                sc -= 3
            if typ == "puzzle" and "logic" in t and re.search(r"murder|mystery|detective|case", t):
                sc += 4  # murder-mystery logic puzzle books are still puzzle books
            if typ == "fiction" and re.search(r"\b(?:%s)\b" % RULES[0][1], t):
                sc -= 6
            scores[typ] = (sc, sorted(set(hits)))
    if kids and not any(k.startswith("kids_") or k in ("ispy", "activity", "coloring") for k in scores):
        scores["kids_picture"] = (5, ["kids"])
    return sorted(((k, v[0], v[1]) for k, v in scores.items()), key=lambda x: -x[1])


def detect_extras(title, subtitle, typ):
    t = ("%s %s" % (title, subtitle)).lower()
    out = {}
    if typ == "puzzle":
        kinds = [k for k, pat in PUZZLE_KINDS if re.search(r"\b(?:%s)" % pat, t)]
        out["pz_kinds"] = kinds or ["wordsearch", "sudoku", "maze", "logic"]
        out["large_print"] = bool(re.search(r"large[- ]print|big print|seniors|low vision", t))
        if re.search(r"easy|beginner|kids", t):
            out["pz_level"] = "Easy"
        elif re.search(r"hard|expert|difficult|challeng", t):
            out["pz_level"] = "Hard"
    if typ == "activity":
        kinds = [k for k, pat in PUZZLE_KINDS_EXTRA + PUZZLE_KINDS if re.search(r"\b(?:%s)" % pat, t)]
        out["pz_kinds"] = kinds or list(BLUEPRINTS["activity"]["kinds_default"])
    if typ in TRIM_FOR:
        out["trim"] = TRIM_FOR[typ]
    elif BLUEPRINTS.get(typ, {}).get("trim"):
        out["trim"] = BLUEPRINTS[typ]["trim"]
    m = re.search(r"ages? (\d{1,2}) ?(?:-|to|–) ?(\d{1,2})", t)
    if m:
        out["audience_hint"] = "children ages %s-%s" % m.groups()
    return out


def suggest(title, subtitle=""):
    """Keyword rules first (instant, free, works offline), then the model for the fine detail.
    Strong keyword matches win over the model; when Groq is unavailable the rules alone answer."""
    ranked = detect_rules(title, subtitle)
    rule_type = ranked[0][0] if ranked else None
    strong = bool(ranked) and ranked[0][1] >= 8 and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= 3)
    desc = "\n".join("- %s: %s. %s" % (k, v["label"], v["guide"][:160]) for k, v in BLUEPRINTS.items())
    data, note = {}, ""
    try:
        data = llm.chat_json(
            "You are a publishing expert who knows Amazon KDP niches. Reply only with JSON.",
            "TASK: suggest\nBook title: %s\nSubtitle: %s\nKeyword check suggests: %s\nBook types:\n%s\n"
            "Pick the type whose STRUCTURE fits this book best (what its pages contain), not just its topic. "
            "A Bible study with questions is a workbook; a recipe book on any theme is a cookbook; activity books "
            "of puzzles are puzzle books; an I Spy / look-and-find book is ispy.\n"
            'Reply as {"type": "...", "runner_up": "...", "confidence": 0.0-1.0, "why": "one short sentence", '
            '"audience": "who it is for, specific", "style": "one sentence writing style", '
            '"unit_label": "what each part is called, e.g. Chapter, Day, Lesson, Recipe, Puzzle, Scene"}'
            % (title, subtitle, ", ".join("%s (%d)" % (k, sc) for k, sc, _ in ranked[:3]) or "nothing clear", desc),
            temperature=.2, max_tokens=1500, fast=True)
    except llm.LLMError as e:
        note = "The AI couldn't help (%s), so this was worked out from keywords. Check the book type." % str(e).rstrip(".")
    typ = data.get("type") if data.get("type") in BLUEPRINTS else None
    if strong or not typ:
        if typ and typ != rule_type and rule_type:
            data["runner_up"] = typ
        typ = rule_type or typ or "nonfiction"
        if ranked and ranked[0][2]:
            data["why"] = "The title mentions: %s." % ", ".join(ranked[0][2][:3])
    data["type"] = typ
    if data.get("runner_up") not in BLUEPRINTS or data.get("runner_up") == typ:
        data["runner_up"] = next((k for k, _, _ in ranked if k != typ), None)
    extras = detect_extras(title, subtitle, typ)
    if not data.get("audience") and extras.get("audience_hint"):
        data["audience"] = extras["audience_hint"]
    if not data.get("unit_label") or typ in ("puzzle", "ispy", "activity", "coloring"):
        data["unit_label"] = BLUEPRINTS[typ]["unit"]
    data.update({k: v for k, v in extras.items() if k != "audience_hint"})
    data["note"] = note
    return data


def make_outline(p, n):
    s = p.settings
    bp = BLUEPRINTS[s["type"]]
    if bp.get("special") == "puzzle":
        from . import pzbook
        return pzbook.make_outline(p, n)
    unit = s.get("unit_label") or bp["unit"]
    system = ("You are an experienced author and editor planning a book for Amazon KDP. "
              "Plan original content; never copy other books. Reply only with JSON.")
    prompt = ("TASK: outline\n%s\nENTRIES: %d\nPlan exactly %d entries; each entry is one %s.\n%s\n"
              'Reply as {"book_summary": "4-6 sentences: the promise of the book, its voice and arc", '
              '"units": [{"title": "short, specific title", "brief": "2-3 sentences on what this %s covers"}]}'
              % (_book_lines(s), n, n, unit.lower() or "section", bp["guide"], unit.lower() or "section"))
    feedback = ""
    for _ in range(3):
        data = llm.chat_json(system, prompt + feedback, temperature=.8)
        units = [u for u in data.get("units", []) if isinstance(u, dict) and u.get("title")]
        if len(units) >= n:
            break
        feedback = "\n\nYou returned %d entries; return exactly %d." % (len(units), n)
    if not units:
        raise llm.LLMError("The AI returned no chapters, so your current list was left unchanged. Press the button again.")
    rows = []
    if bp["intro"]:
        rows.append({"uid": uuid.uuid4().hex[:8], "include": True, "kind": "intro", "title": "Introduction",
                     "brief": "Welcome the reader, the promise of the book and how to use it."})
    for u in units[:n]:
        rows.append({"uid": uuid.uuid4().hex[:8], "include": True, "kind": "unit",
                     "title": str(u["title"]).strip(), "brief": str(u.get("brief", "")).strip()})
    if bp["closing"] or s["type"] == "cookbook":
        rows.append({"uid": uuid.uuid4().hex[:8], "include": True, "kind": "closing", "title": "Conclusion",
                     "brief": "A short, encouraging closing that sends the reader forward."})
    return p.save_outline({"summary": data.get("book_summary", ""), "rows": rows})


# ---------- writing ----------
def clean_blocks(blocks):
    out = []
    for b in blocks or []:
        if not isinstance(b, dict):
            continue
        t = str(b.get("type", "para")).lower()
        if t in ("list", "meta"):
            items = [str(i).strip() for i in (b.get("items") or []) if str(i).strip()]
            if items:
                out.append({"type": t, "items": items, "ordered": bool(b.get("ordered"))})
        elif t == "break":
            out.append({"type": "break"})
        elif t == "image":
            pr = str(b.get("prompt") or b.get("text") or "").strip()
            if pr:
                out.append({"type": "image", "prompt": pr, "caption": str(b.get("caption") or "").strip()})
        elif t == "writing":
            out.append({"type": "writing", "label": str(b.get("label") or "In my own words")})
        else:
            text = str(b.get("text", "")).strip()
            if not text:
                continue
            if t not in ("heading", "para", "quote", "prayer", "tip", "question"):
                t = "para"
            nb = {"type": t, "text": text}
            if t == "quote" and b.get("cite"):
                nb["cite"] = str(b["cite"]).strip()
            if t == "tip":
                nb["title"] = str(b.get("title") or "Tip").strip()
            out.append(nb)
    return out


def count_words(blocks):
    n = 0
    for b in blocks:
        if b.get("type") == "image":
            continue
        n += len(b.get("text", "").split()) + sum(len(i.split()) for i in b.get("items", []) if isinstance(i, str))
    return n


def write_unit(p, row, target, progress=None):
    """Write one part. Long parts are written in pieces; each piece is saved as a draft at once, so
    if Groq stops (limits, connection) pressing the button again carries on from the last piece."""
    if row.get("manual") and p.unit(row["uid"]):  # typed by the author: never rewritten by the AI
        return p.unit(row["uid"])
    s = p.settings
    bp = BLUEPRINTS[s["type"]]
    say = progress or (lambda *a: None)
    if bp.get("special"):
        from . import pzbook
        return pzbook.write_unit(p, row)
    unit = s.get("unit_label") or bp["unit"]
    rows = p.rows()
    idx = next(i for i, r in enumerate(rows) if r["uid"] == row["uid"])
    if row["kind"] == "unit":
        guide, require = bp["guide"], bp["require"]
        n = sum(1 for r in rows[:idx + 1] if r["kind"] == "unit")
        label = "%s %d" % (unit, n) if unit else "Part %d" % n
    else:
        guide = ("Write the book's %s using 'para' blocks and at most two 'heading' blocks. No questions."
                 % ("introduction" if row["kind"] == "intro" else "closing word"))
        guide = row.get("guide") or guide
        require, label = [], row["title"]
        target = min(target, 900)
    system = ("You are an experienced, careful author writing a book for publication on Amazon KDP.\n"
              + _book_lines(s) + "\n" + guide +
              "\nWrite original, specific, publish-ready text: no filler, no placeholders like [insert], "
              "never mention being an AI, no song lyrics or long quotations from copyrighted books. "
              "Use **bold** and *italic* sparingly.\n"
              + ("Each part is one printed page (layout: page), so keep the text short.\n" if bp.get("layout") == "page" else "")
              + (IMAGE_RULE + "\n" if bp.get("images") else "")
              + "Reply only with JSON: "
              '{"summary": "2 sentences summing up this part", "blocks": [ ... ]}\nBlock types: '
              + BLOCK_TYPES + (IMAGE_TYPE if bp.get("images") else ""))
    notes = research(p, row) if bp.get("research") and s.get("research", True) else ""
    before = [(r["title"], (p.unit(r["uid"]) or {}).get("summary", "")) for r in rows[:idx]][-12:]
    after = [r["title"] for r in rows[idx + 1: idx + 6]]
    context = ("Book summary: %s\nEarlier parts: %s\nComing next: %s\n" % (
        p.outline.get("summary", ""), "; ".join("%s (%s)" % b if b[1] else b[0] for b in before) or "none",
        ", ".join(after) or "none"))
    if notes:
        context += ("RESEARCH NOTES (current facts from the web; use these for every specific detail and "
                    "never contradict them):\n%s\n" % notes[:9000])
    parts = 1 if bp.get("layout") == "page" else max(1, math.ceil(target / PART_WORDS))
    per = target if (bp.get("layout") == "page" or parts == 1) else max(150, target // parts)  # tiny parts (affirmations, journal days) keep their small target
    blocks, summary, start = [], "", 0
    draft_name = "units/%s.draft.json" % row["uid"]
    draft = p._rw(draft_name)
    if draft and draft.get("title") == row["title"] and draft.get("parts") == parts and draft.get("target") == target:
        blocks, summary, start = draft["blocks"], draft.get("summary", ""), draft["done"]
    for k in range(start, parts):
        say(count_words(blocks), target, k, parts)
        if parts == 1:
            part_note = ""
        elif k < parts - 1:
            part_note = ("This is part %d of %d of the same %s; continue seamlessly and do not "
                         "include the closing elements yet.\n" % (k + 1, parts, unit.lower() or "section"))
        else:
            part_note = "This is the final part (%d of %d); finish the %s.\n" % (k + 1, parts, unit.lower() or "section")
        tail = " ".join(b.get("text", "") for b in blocks[-2:])[-1200:]
        prompt = ("TASK: unit\n%sNow write: %s - \"%s\"\nWhat it covers: %s\n%sTARGET_WORDS: %d\n"
                  "Write about %d words of finished text.%s"
                  % (context, label, row["title"], row["brief"], part_note, per, per,
                     ("\nThe text so far ends with: " + tail) if tail else ""))
        feedback = ""
        for attempt in range(3):
            data = llm.chat_json(system, prompt + feedback, temperature=.8)
            got = clean_blocks(data.get("blocks"))
            wc = count_words(got)
            need = [t for t in require if k == parts - 1 and t not in {b["type"] for b in blocks + got}]
            errs = []
            if wc < per * .6:
                errs.append("too short: %d words, write about %d" % (wc, per))
            if need:
                errs.append("missing required block types: " + ", ".join(need))
            if not errs or attempt == 2:
                break
            feedback = "\n\nYour last answer had problems, fix them: " + "; ".join(errs)
        blocks += got
        summary = str(data.get("summary", summary))
        if parts > 1 and k < parts - 1:
            p._rw(draft_name, {"title": row["title"], "parts": parts, "target": target, "done": k + 1,
                               "blocks": blocks, "summary": summary})
    say(count_words(blocks), target, parts, parts)
    u = {"title": row["title"], "blocks": blocks, "summary": summary, "words": count_words(blocks),
         "target": target, "written": time.strftime("%Y-%m-%d %H:%M")}
    p.save_unit(row["uid"], u)
    (p.dir / draft_name).unlink(missing_ok=True)
    return u


def research(p, row):
    """Web research for one part, cached so rewrites don't pay for it again."""
    cached = p._rw("units/%s.research.json" % row["uid"])
    if cached and cached.get("title") == row["title"]:
        return cached["notes"]
    s = p.settings
    what = BLUEPRINTS[s["type"]].get("research_what") or ("travel destination" if s["type"] == "travel" else "product")
    system = ("You are a meticulous fact researcher for a professional %s guide. Search the web and "
              "report only facts you found in current, reliable sources (official sites first). Never "
              "guess; write 'not found' instead." % what)
    prompt = ("Book: %s %s\nChapter: %s\nWhat it covers: %s\n\nResearch the specific facts this chapter "
              "needs (names, addresses, prices with currency, opening hours, fees, transport, seasons, rules, "
              "specs, model numbers, menu paths, settings, as relevant). Return a bullet list; end each "
              "bullet with its source URL in brackets. Note today's date at the top."
              % (s["title"], s.get("subtitle", ""), row["title"], row["brief"]))
    notes = llm.research(system, prompt)
    p._rw("units/%s.research.json" % row["uid"], {"title": row["title"], "notes": notes,
                                                    "when": time.strftime("%Y-%m-%d")})
    return notes

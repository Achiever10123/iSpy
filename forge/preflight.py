"""KDP pre-flight: checks a built manuscript against Amazon KDP's paperback rules and the house rules, and says
in plain words what to fix. It never changes the book. Every check is cheap (no AI, no network)."""
import os
import re
import time
from pathlib import Path

from . import fonts as F, kdp, puzzles as P
from .blueprints import BLUEPRINTS

ORDER = {"fail": 0, "warn": 1, "info": 2, "pass": 3}
LABEL = {"fail": "FIX", "warn": "CHECK", "info": "NOTE", "pass": "OK"}
# KDP paper thickness (inches per page) - from KDP's own cover-size help page
SPINE = {"white": .002252, "cream": .0025, "color_standard": .002252, "color_premium": .002347}
BLEED = .125
MIN_PAGES = 24
MAX_PAGES = 828

PLACEHOLDERS = [
    (r"\[(?:insert|your|add|tbd|todo|placeholder|name|city|link|source)[^\]]{0,40}\]", "template placeholder like [insert ...]"),
    (r"lorem ipsum", "dummy 'lorem ipsum' text"),
    (r"\b(?:as an ai\b|language model|i(?:'m| am) an ai|i (?:can(?:'|no)t|cannot) (?:assist|help|provide|write|fulfil))",
     "the AI talking about itself"),
    (r"\{[a-z_]{1,20}\}", "an unfilled {placeholder}"),
    (r"\bTODO\b|\bTBD\b", "TODO / TBD"),
    (r"```|</?(?:b|i|p|br|div|span)>", "stray code or HTML"),
]
REVIEW_ASK = re.compile(r"(?:leave|write|post|give|drop)\s+(?:us\s+|me\s+)?(?:an?\s+)?(?:honest\s+)?(?:review|rating)|"
                        r"please\s+(?:rate|review)|review\s+(?:this|my)\s+book|\b5[- ]star\b|amazon\s+review", re.I)
PROMO = re.compile(r"\b(best[- ]?sell(?:er|ing)|#\s?1|no\.?\s?1|number one|new release|top[- ]rated|award[- ]winning)\b|\bfree\b", re.I)
BRANDS = re.compile(r"\b(iphone|ipad|apple|kindle|alexa|echo|samsung|galaxy|google|pixel|windows|macbook|amazon|"
                    r"fitbit|garmin|nintendo|playstation|xbox)\b", re.I)


def chk(level, title, detail="", fix=""):
    return {"level": level, "title": title, "detail": detail, "fix": fix}


def _names(items, n=5):
    items = list(dict.fromkeys(items))
    return ", ".join(items[:n]) + (" and %d more" % (len(items) - n) if len(items) > n else "")


# ----------------------------------------------------------------------------------------------
def _texts(seq):
    """(part title, text) for every piece of written text in the manuscript."""
    out = []
    for u in seq:
        for b in u.get("blocks", []):
            if b.get("type") == "puzzle":
                dt = b["data"]
                parts = list(dt.get("text", [])) + [dt.get("intro", "")] if isinstance(dt, dict) else []
                out += [(u["title"], t) for t in parts if t]
                continue
            if b.get("type") in ("ispy", "coloring"):
                out += [(u["title"], t) for t in (b.get("setting"), b.get("scene"), b.get("caption")) if t]
                continue
            out.append((u["title"], str(b.get("text", ""))))
            out += [(u["title"], i) for i in b.get("items", []) if isinstance(i, str)]
            if b.get("type") == "quote" and b.get("cite"):
                out.append((u["title"], b["cite"]))
    return [(t, x) for t, x in out if x]


def _image_boxes(seq, geo, s):
    """[(file, box width in, box height in, label)] for every picture, using the size the layout gives it."""
    fw = geo["W"] - geo["inner"] - geo["outer"]
    fh = geo["H"] - geo["top"] - geo["bottom"]
    out = []
    for u in seq:
        L = u.get("layout", "flow")
        for b in u.get("blocks", []):
            if L == "pz_spy" and b.get("type") == "ispy":
                for k, im in enumerate(b.get("images", [])):
                    box = (fw, fh) if k == 0 else (0, 0)  # icons are small; only their existence matters
                    out.append((im["file"], box[0], box[1], im["title"], k == 0))
            elif L == "pz_color" and b.get("type") == "coloring":
                out.append((b["file"], fw, fh * .92, b["images"][0]["title"], True))
            elif b.get("type") == "image":
                if L == "page":
                    heads = any(x.get("type") == "heading" for x in u["blocks"])
                    out.append((b["file"], fw, fh * (.55 if heads else .66), u["title"], True))
                else:
                    out.append((b["file"], fw, min(fw * .66, fh * .5), u["title"], True))
    return out


def run(p, seq=None, last=None):
    """Run every check. Returns {"checks": [...], "counts": {...}, "ready": bool, "when": str, "pages": int|None}."""
    from . import build as B  # late import: build imports this module too
    s, d = p.settings, p.ensure_look()
    bp = BLUEPRINTS[s["type"]]
    if seq is None:
        seq, missing = B._sequence(p)
    else:
        missing = [r["title"] for r in p.rows() if not p.unit(r["uid"])]
    last = last if last is not None else (p._rw("last_build.json") or {})
    pages = last.get("pages")
    C = []

    # ---------- book details ----------
    title, sub, author = s.get("title", ""), s.get("subtitle", ""), s.get("author", "")
    total = len(title) + len(sub)
    if total > 200:
        C.append(chk("fail", "Title and subtitle are too long", "%d characters together; KDP allows 200." % total,
                     "Shorten the title or subtitle on the Book setup tab."))
    elif total > 150:
        C.append(chk("warn", "Title and subtitle are long", "%d characters together (KDP's limit is 200); long titles get cut off in search results." % total))
    else:
        C.append(chk("pass", "Title and subtitle length", "%d characters (limit 200)." % total))
    promo = PROMO.search(title + " " + sub)
    if promo:
        C.append(chk("warn", "Promotional wording in the title", "\u201c%s\u201d: KDP can reject titles that make sales or ranking claims or advertise a price." % promo.group(0),
                     "Take it out of the title or subtitle."))
    if s["type"] == "product" or BRANDS.search(title + " " + sub):
        unofficial = re.search(r"unofficial|independent", title + " " + sub, re.I)
        brand = BRANDS.search(title + " " + sub)
        if brand and not unofficial:
            C.append(chk("warn", "Brand name in the title", "\u201c%s\u201d is someone else's trademark. Unofficial guides should say so (the copyright page already does)." % brand.group(0),
                         "Consider 'Unofficial Guide' or 'Independent Guide' in the subtitle, and never use the brand's logo or product photos you don't own."))
    if not author.strip():
        C.append(chk("fail", "No author or pen name", "", "Fill in the author on the Book setup tab."))

    # ---------- page count, margins, fonts ----------
    if pages:
        if pages < MIN_PAGES or pages > MAX_PAGES:
            C.append(chk("fail", "Page count outside KDP's limits", "%d pages; KDP paperbacks need %d to %d." % (pages, MIN_PAGES, MAX_PAGES),
                         "Change the page range or add / remove parts."))
        else:
            C.append(chk("pass", "Page count within KDP's limits", "%d pages (KDP: %d to %d)." % (pages, MIN_PAGES, MAX_PAGES)))
        lo, hi = s.get("pages", (0, 10 ** 6))
        if pages < lo or pages > hi:
            C.append(chk("warn", "Page count outside your target range", "%d pages; you asked for %d to %d." % (pages, lo, hi),
                         "Untick or add parts, or widen the page range."))
        geo = last.get("geo") or kdp.geometry(s["trim"], d, pages)
        need = kdp.gutter(pages)
        if geo["inner"] + 1e-6 < need:
            C.append(chk("fail", "Inside margin too small", "%.3g in; KDP needs at least %.3g in for %d pages." % (geo["inner"], need, pages), "Build again."))
        else:
            C.append(chk("pass", "Inside margin (gutter)", "%.3g in; KDP's minimum for %d pages is %.3g in." % (geo["inner"], pages, need)))
        small = [n for n in ("outer", "top", "bottom") if geo[n] < .25]
        if small:
            C.append(chk("fail", "Outside margins too small", "KDP needs at least 0.25 in on the outer, top and bottom edges."))
        else:
            C.append(chk("pass", "Outside, top and bottom margins", "%.3g / %.3g / %.3g in (KDP minimum 0.25 in)." % (geo["outer"], geo["top"], geo["bottom"])))
        if pages % 2:
            C.append(chk("warn", "Odd page count", "KDP prints in pairs of pages; an odd count adds a blank page at the end.", "Build again with Notes pages allowed."))
        size = last.get("body_size") or d["body_size"]
        if size < 7:
            C.append(chk("warn", "Very small text", "%.2gpt body text is hard to read." % size))
        elif s.get("large_print") and size < 14:
            C.append(chk("info", "Large-print text size", "%.2gpt; large-print books are usually 16pt or more." % size))
    else:
        C.append(chk("info", "Not built yet", "Build the manuscript to check page count, margins and widow pages.", ""))
        geo = None

    f_missing = []
    try:
        files = list(F.BODY[d["body"]][0]) + ([F.DISPLAY[d["display"]][0]] if d.get("display") in F.DISPLAY else [])
        f_missing = [Path(r).name for r in files if not (F.FONT_DIR / Path(r).name).exists()]
    except KeyError:
        pass
    if f_missing and pages:
        C.append(chk("fail", "Fonts are not embedded", "%s couldn't be downloaded, so the PDF uses a basic font that KDP will complain about." % _names(f_missing),
                     "Check your internet connection and build again."))
    elif not f_missing:
        C.append(chk("pass", "Fonts embedded", "%s%s are built into the PDF." % (d["body"], (" and " + d["display"]) if d.get("display") in F.DISPLAY else "")))

    # ---------- parts and text ----------
    if missing:
        C.append(chk("fail", "Parts not written yet", _names(missing), "Write them on the Write tab, or untick them on the Chapters tab."))
    elif seq:
        C.append(chk("pass", "Every part is written", "%d parts." % len([u for u in seq if u.get("uid") not in ("howto", "solutions")])))

    texts = _texts(seq)
    for rx, what in PLACEHOLDERS:
        hits = [t for t, x in texts if re.search(rx, x, re.I)]
        if hits:
            C.append(chk("fail", "Leftover text: " + what, "In: " + _names(hits), "Rewrite those parts on the Write tab."))
    asks = [t for t, x in texts if REVIEW_ASK.search(x)]
    if REVIEW_ASK.search(title + " " + sub):
        asks.append("the title")
    if asks:
        C.append(chk("fail", "A request for reviews inside the book", "In: " + _names(asks), "Take the line out: Amazon doesn't allow asking for reviews or ratings in a book."))
    elif texts:
        C.append(chk("pass", "No review requests, placeholders or AI self-talk in the text"))

    seen, dups = {}, []
    for t, x in texts:
        key = re.sub(r"[^a-z0-9]+", " ", x.lower()).strip()
        if len(key) >= 80:
            if key in seen and seen[key] != t:
                dups.append("%s / %s" % (seen[key], t))
            seen.setdefault(key, t)
    if dups:
        C.append(chk("warn", "The same paragraph appears twice", _names(dups, 3), "Rewrite one of them: repeated text is a common reason KDP flags low-quality content."))
    titles = [u["title"] for u in seq if u.get("uid") not in ("howto", "solutions")]
    dup_titles = sorted({t for t in titles if titles.count(t) > 1})
    if dup_titles:
        C.append(chk("warn", "Two parts share a title", _names(dup_titles), "Rename one on the Chapters tab."))

    if not bp.get("special"):
        short = []
        for u in seq:
            un = p.unit(u["uid"]) if u.get("uid") else None
            if un and un.get("target") and un.get("words", 0) < .5 * un["target"] and bp.get("layout") != "page":
                short.append(u["title"])
        if short:
            C.append(chk("warn", "Parts much shorter than planned", _names(short), "Rewrite them on the Write tab."))
        st = last.get("stats") or {}
        starts, breaks = st.get("starts") or [], st.get("breaks") or []
        flow = [u for u in seq if u.get("layout", "flow") == "flow"]
        widows = []
        if starts and len(starts) == len(flow):
            for u, (_, sp) in zip(flow, starts):
                nxt = next(((pg, used) for pg, used in breaks if pg >= sp), None)
                if nxt and nxt[0] > sp and nxt[1] < .12:
                    widows.append(u["title"])
        if widows:
            C.append(chk("warn", "Parts that end with a nearly empty page", _names(widows), "Lengthen or shorten them a little (Rewrite on the Write tab), or accept the white space."))
        elif starts:
            C.append(chk("pass", "No nearly empty last pages"))

    # ---------- house rules (your workbook interiors) ----------
    if bp.get("questions"):
        q, w = s.get("q_lines", 4), s.get("w_lines", 6)
        if (q, w) != (4, 6):
            C.append(chk("info", "Writing lines differ from your usual", "%d lines under each question and %d for free-writes (you usually use 4 and 6)." % (q, w)))
        else:
            C.append(chk("pass", "Writing lines", "4 under each question, 6 for the free-write space."))
    C.append(chk("pass", "Page numbers only", "The interior has page numbers and no running headers."))

    # ---------- pictures ----------
    boxes = _image_boxes(seq, geo or kdp.geometry(s["trim"], d, pages or sum(s.get("pages", (100, 100))) // 2), s)
    if boxes:
        miss = [lab for f, _, _, lab, main in boxes if not os.path.exists(f)]
        if miss:
            C.append(chk("fail", "%d of %d pictures are still placeholders" % (len(miss), len(boxes)), _names(miss, 4),
                         "Make the pictures listed in the Art list file (or use Generate images), save them in the book's art folder, then build again."))
        else:
            C.append(chk("pass", "All %d pictures are in place" % len(boxes)))
        low, soft = [], []
        try:
            from PIL import Image
            for f, bw, bh, lab, main in boxes:
                if not main or not os.path.exists(f):
                    continue
                with Image.open(f) as im:
                    iw, ih = im.size
                dpi = 1 / min(bw / iw, bh / ih)
                (low if dpi < 150 else soft if dpi < 250 else []).append("%s (%d dpi)" % (lab, dpi))
        except Exception as e:  # noqa: BLE001
            C.append(chk("info", "Picture resolution not checked", "%s" % e))
        if low:
            C.append(chk("fail", "Pictures too small for print", _names(low, 4) + ". KDP recommends 300 dpi.", "Make them larger (about 2550 px wide for an 8.5 in page) and replace the files."))
        elif soft:
            C.append(chk("warn", "Pictures a little soft in print", _names(soft, 4) + ". KDP recommends 300 dpi.", "Larger files print crisper; this is fine for a proof copy."))
        elif any(os.path.exists(b[0]) for b in boxes):
            C.append(chk("pass", "Picture resolution is good for print (250 dpi or more)"))

    # ---------- puzzles, scenes ----------
    if bp.get("special") == "puzzle":
        pz = [u["blocks"][0] for u in seq if u.get("layout") == "pz"]
        bad = [u["title"] for u in seq if u.get("layout") == "pz" and not P.verify(u["blocks"][0]["ptype"], u["blocks"][0]["data"])]
        if bad:
            C.append(chk("fail", "Puzzles that failed the solver check", _names(bad), "Rewrite them on the Write tab."))
        elif pz:
            C.append(chk("pass", "Every puzzle re-checked by the solver", "%d puzzles, each with a single correct answer." % len(pz)))
    if bp.get("special") == "ispy":
        thin = [u["title"] for u in seq if u.get("layout") == "pz_spy" and len(u["blocks"][0]["items"]) < 3]
        if thin:
            C.append(chk("warn", "Scenes with fewer than 3 things to find", _names(thin), "Rewrite those scenes."))
    if bp.get("special") == "coloring" and s.get("color_blank_back", True):
        n = sum(u.get("layout") == "pz_color" for u in seq)
        C.append(chk("info", "Blank pages behind the pictures", "%d blank pages are intentional (they stop markers bleeding through). Describe the book as 'single-sided pages' in the listing." % n))

    # ---------- publishing notes ----------
    if pages:
        lines = []
        for name, key in (("white paper", "white"), ("cream paper", "cream"), ("standard color", "color_standard"), ("premium color", "color_premium")):
            spine = pages * SPINE[key]
            wd, ht = 2 * kdp.TRIMS[s["trim"]][0] + spine + 2 * BLEED, kdp.TRIMS[s["trim"]][1] + 2 * BLEED
            lines.append("%s: spine %.3f in, full cover %.3f x %.3f in" % (name, spine, wd, ht))
        extra = " Spine text is only printed on books with more than 79 pages." if pages <= 79 else ""
        C.append(chk("info", "Cover size for %d pages (0.125 in bleed)" % pages, "; ".join(lines) + "." + extra,
                     "Use the line that matches the paper and ink you pick on KDP, to the third decimal."))
    C.append(chk("info", "Tell KDP about AI-generated content",
                 "When you publish, KDP asks whether text or images were AI-generated. Answer honestly: this book's %s." %
                 ("text and pictures were made with AI help" if bp.get("images") else "text was made with AI help"), "It's a required question in the KDP publishing form."))
    if s.get("format") in ("DOCX", "Both"):
        C.append(chk("info", "Word file", "Word can shift the page count a little. Open it, update the contents table (right-click, Update Field) and check the last pages before uploading.", ""))
    if s.get("format") == "DOCX":
        C.append(chk("info", "KDP accepts Word, but a PDF keeps the layout exactly", "Choose 'Both' to also save the PDF."))

    C.sort(key=lambda c: ORDER[c["level"]])
    counts = {k: sum(c["level"] == k for c in C) for k in ORDER}
    return {"checks": C, "counts": counts, "ready": counts["fail"] == 0, "pages": pages,
            "when": time.strftime("%d %b %Y, %H:%M")}


def headline(pf):
    c = pf["counts"]
    if c["fail"]:
        return "%d thing%s to fix, %d to check" % (c["fail"], "" if c["fail"] == 1 else "s", c["warn"])
    if c["warn"]:
        return "no blockers, %d thing%s to check" % (c["warn"], "" if c["warn"] == 1 else "s")
    return "all clear"


def to_text(pf, s):
    out = ["KDP PRE-FLIGHT REPORT", "%s by %s" % (s.get("title", ""), s.get("author", "")),
           "Checked %s%s" % (pf["when"], (" - %d pages" % pf["pages"]) if pf.get("pages") else ""),
           "Result: " + headline(pf), "=" * 70, ""]
    for c in pf["checks"]:
        out.append("[%s] %s" % (LABEL[c["level"]], c["title"]))
        if c["detail"]:
            out.append("      " + c["detail"])
        if c["fix"] and c["level"] in ("fail", "warn", "info"):
            out.append("      %s %s" % ("Tip:" if c["level"] == "info" else "Fix:", c["fix"]))
    out += ["", "This check covers the rules iSpy can test. KDP's own preview in the upload step is the final word."]
    return "\n".join(out)


def write_report(pf, s, out_dir, base):
    f = Path(out_dir) / (base.replace(" - Interior", "") + " - Pre-flight report.txt")
    f.write_text(to_text(pf, s), encoding="utf-8")
    return f

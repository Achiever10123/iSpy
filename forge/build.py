"""Assemble the manuscript, fit it into the page range, save PDF and/or DOCX to the output folder."""
import os
import re
import shutil
import time
from pathlib import Path

from . import docx_out, kdp, matter, pdf, puzzles as P, util
from .blueprints import BLUEPRINTS, copyright_lines


def _sequence(p):
    s = p.settings
    bp = BLUEPRINTS[s["type"]]
    unit = s.get("unit_label", bp["unit"])
    seq, missing, n = [], [], 0
    special, sols = bp.get("special"), []
    rows = p.rows()
    units = {r["uid"]: p.unit(r["uid"]) for r in rows}  # each part's file is read once
    if special:
        kinds, noun = {}, "person"
        for r in rows:
            for b in (units[r["uid"]] or {}).get("blocks", []):
                if b["type"] == "puzzle":
                    kinds.setdefault(b["ptype"], set()).add(b["level"])
                    if b["ptype"] == "logic":
                        noun = b["data"].get("noun")
        seq.append({"label": "", "num": None, "uid": "howto", "blocks": [], "layout": "pz_howto", "kinds": kinds,
                    "noun": noun, "spy": special == "ispy", "color": special == "coloring",
                    "title": {"ispy": "How to Play", "coloring": "This Book Belongs To"}.get(special, "How to Solve")})
    for r in rows:
        u = units[r["uid"]]
        if r["kind"] == "unit":
            n += 1
        if not u:
            missing.append(r["title"])
            continue
        num = n if r["kind"] == "unit" and bp.get("numbered", True) else None
        label = ("%s %d" % (unit, n)) if num and unit else ""
        if special == "ispy":
            b = dict(u["blocks"][0])
            b["rel"], b["file"] = matter.art_path(p.dir, "art/%02d-scene-%s.png" % (n, r["uid"]), "*-scene-%s.png" % r["uid"])
            b["images"] = [{"rel": b["rel"], "file": b["file"], "prompt": b["prompt"], "title": "Scene %d: %s" % (n, r["title"])}]
            items = []
            for k, it in enumerate(b["items"], 1):
                it = dict(it)
                if s.get("spy_icons", True):
                    it["rel"], it["file"] = matter.art_path(p.dir, "art/%02d-scene-%s-icon-%d.png" % (n, r["uid"], k),
                                                            "*-scene-%s-icon-%d.png" % (r["uid"], k))
                    b["images"].append({"rel": it["rel"], "file": it["file"], "title": "Scene %d icon: %s" % (n, it["name"]),
                                        "prompt": "A single %s on a plain white background, simple, centred, sticker-style "
                                                  "icon in the same style as the book's pictures" % it["name"]})
                items.append(it)
            b["items"] = items
            seq.append({"label": label, "num": num, "title": r["title"], "blocks": [b], "layout": "pz_spy", "uid": r["uid"]})
            continue
        if special == "coloring":
            b = dict(u["blocks"][0])
            b["rel"], b["file"] = matter.art_path(p.dir, "art/%02d-page-%s.png" % (n, r["uid"]), "*-page-%s.png" % r["uid"])
            b["images"] = [{"rel": b["rel"], "file": b["file"], "prompt": b["prompt"],
                            "title": "Page %d: %s" % (n, r["title"])}]
            seq.append({"label": label, "num": num, "title": r["title"], "blocks": [b], "layout": "pz_color", "uid": r["uid"]})
            continue
        if special == "puzzle":
            b = u["blocks"][0]
            seq.append({"label": label, "num": num, "title": r["title"], "blocks": [b], "layout": "pz", "uid": r["uid"]})
            if P.HAS_SOLUTION.get(b["ptype"], True):
                sols.append({"num": num, "title": r["title"], "ptype": b["ptype"], "level": b["level"], "data": b["data"]})
            continue
        blocks, k = [], 0
        for b in u["blocks"]:
            if b["type"] == "image":
                k += 1
                rel, file = matter.art_path(p.dir, "art/%02d-%s-%d.png" % (len(seq) + 1, r["uid"], k),
                                            "*-%s-%d.png" % (r["uid"], k))
                b = dict(b, rel=rel, file=file, title=r["title"])
            blocks.append(b)
        blocks = matter.tidy(blocks)
        if s.get("add_images") and r["kind"] == "unit" and not k:
            blocks.insert(0, matter.chapter_art(p, r, r["title"]))
        seq.append({"label": label, "num": num, "title": r["title"], "blocks": blocks,
                    "layout": bp.get("layout", "flow") if r["kind"] == "unit" else "flow", "uid": r["uid"]})
    if sols:
        seq.append({"label": "", "num": None, "title": "Solutions", "blocks": [], "layout": "pz_solutions",
                    "uid": "solutions", "sols": sols})
    return seq, missing


def extras(p, s, seq, out_dir, base):
    """Art list (image prompts + file names) and research notes, saved beside the manuscript."""
    out = []
    art = []
    for u in seq:
        for b in u["blocks"]:
            for im in b.get("images", []):
                art.append("%s\n  File: %s%s\n  Prompt: %s%s. %s\n" % (
                    im["title"], Path(im["rel"]).name, "  (added)" if Path(im["file"]).exists() else "",
                    (s.get("art_style") + ". ") if s.get("art_style") else "", im["prompt"].rstrip("."),
                    "No text, letters or logos in the image"))
            if b["type"] == "image":
                art.append("%s\n  File: %s%s\n  Prompt: %s%s. %s\n" % (
                    u["title"], Path(b["rel"]).name, "  (added)" if Path(b["file"]).exists() else "",
                    (s.get("art_style") + ". ") if s.get("art_style") else "", b["prompt"].rstrip("."),
                    "No text, letters or logos in the image"))
    if art:
        (p.dir / "art").mkdir(exist_ok=True)
        f = out_dir / (base.replace(" - Interior", "") + " - Art list.txt")
        f.write_text("IMAGES TO MAKE (%d)\nSave each one with the file name shown, inside:\n%s\n"
                     "then build again and they replace the placeholders.\n%s\n%s"
                     % (len(art), p.dir / "art", "=" * 70, "\n".join(art)), encoding="utf-8")
        out.append(f)
    notes = []
    for u in seq:
        r = p._rw("units/%s.research.json" % u["uid"])
        if r:
            notes.append("### %s  (researched %s)\n%s\n" % (u["title"], r.get("when", ""), r["notes"]))
    if notes:
        f = out_dir / (base.replace(" - Interior", "") + " - Research notes.txt")
        f.write_text("Facts the AI used, with sources. Spot-check prices, hours and specs before publishing.\n\n"
                     + "\n".join(notes), encoding="utf-8")
        out.append(f)
    return out


def output_dir(p, s):
    """Where finished files go. On a server a Windows path means nothing, so each book keeps its own output folder."""
    if util.HOSTED:
        return p.dir / "output"
    return Path(s.get("out_dir") or Path.home() / "Downloads")


def build(p, log=print):
    s, bp = p.settings, BLUEPRINTS[p.settings["type"]]
    d = dict(p.ensure_look())
    seq, missing = _sequence(p)
    if not seq:
        raise RuntimeError("Nothing written yet.")
    lo, hi = s["pages"]
    everything, no_art = seq, 0
    seq = []
    for u in everything:  # optional chapter pictures not made yet are left out, never printed as grey boxes
        keep = [b for b in u["blocks"] if not (b.get("optional") and not os.path.exists(b["file"]))]
        no_art += len(u["blocks"]) - len(keep)
        seq.append(dict(u, blocks=keep))
    meta = {"title": s["title"], "subtitle": s.get("subtitle", ""), "author": s["author"]}
    cr = copyright_lines(s["type"], s["author"], time.strftime("%Y"))
    kids = d["mood"] == "kids"
    min_sz, max_sz = (12, 16) if kids else (10, 12.5)
    work = p.dir / "build"
    work.mkdir(parents=True, exist_ok=True)
    tmp = work / "interior.pdf"
    guess, pages = (lo + hi) // 2, 0
    for _ in range(14):
        geo = kdp.geometry(s["trim"], d, guess)
        if bp.get("special"):  # fixed one-page puzzles and scenes: only the gutter needs settling
            log("Drawing the pages...")
            pages = pdf.render(tmp, meta, s, d, seq, geo, cr, bp["toc"])
            if kdp.gutter(pages) > kdp.gutter(guess):
                guess = pages
                continue
            break
        log("Laying out at %.2gpt body text..." % d["body_size"])
        pages = pdf.render(tmp, meta, s, d, seq, geo, cr, bp["toc"])
        if kdp.gutter(pages) > kdp.gutter(guess):  # more pages need a wider gutter
            guess = pages
            continue
        if pages > hi and d["body_size"] > min_sz:
            d["body_size"] = round(d["body_size"] - .25, 2)
            d["leading"] = round(max(1.25, d["leading"] - .02), 2)
        elif pages < lo and d["body_size"] < max_sz:
            d["body_size"] = round(d["body_size"] + .25, 2)
            d["leading"] = round(min(1.55, d["leading"] + .02), 2)
        else:
            break
    notes = 0
    if s.get("pad_notes", True):
        notes = max(0, lo - pages)
        if (pages + notes) % 2:
            notes += 1
        if notes:
            log("Adding %d Notes page(s)..." % notes)
            pages = pdf.render(tmp, meta, s, d, seq, geo, cr, bp["toc"], notes)
    out_dir = output_dir(p, s)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = re.sub(r'[<>:"/\\|?*]+', "", s["title"]).strip()[:80] + " - Interior"
    files = []
    if s.get("format", "PDF") in ("PDF", "Both"):
        dst = out_dir / (base + ".pdf")
        shutil.copy(tmp, dst)
        files.append(dst)
    if s.get("format") in ("DOCX", "Both"):
        log("Writing Word file...")
        dst = out_dir / (base + ".docx")
        docx_out.render(dst, meta, s, d, seq, geo, cr, bp["toc"], notes, cache_dir=work / "page-cache")
        files.append(dst)
    files += extras(p, s, everything, out_dir, base)
    words = sum(len(" ".join(b.get("text", "") + " ".join(i for i in b.get("items", []) if isinstance(i, str))
                             for b in u["blocks"]).split()) for u in seq)
    rep = ["Pages: %d (target %d-%d)" % (pages, lo, hi),
           "Trim %s, inside margin %.3g in (KDP minimum %.3g), outside %.3g in" % (
               s["trim"], geo["inner"], kdp.gutter(pages), geo["outer"]),
           "Body text %.2gpt, %d words, %d parts" % (d["body_size"], words, len(seq))]
    if bp.get("special") == "puzzle":
        pz = [b for u in seq if u["layout"] == "pz" for b in u["blocks"]]
        bad = [u["title"] for u in seq if u["layout"] == "pz" and not P.verify(u["blocks"][0]["ptype"], u["blocks"][0]["data"])]
        rep[2] = "%d %s: %s%s" % (len(pz), "activities" if s["type"] == "activity" else "puzzles", ", ".join(
            "%d %s" % (sum(b["ptype"] == k for b in pz), v.lower()) for k, v in P.KINDS.items() if any(b["ptype"] == k for b in pz)),
            "; answers at the back" if any(P.HAS_SOLUTION.get(b["ptype"], True) for b in pz) else "")
        rep.append("PUZZLES THAT FAILED THE CHECK (rewrite them): " + ", ".join(bad) if bad else
                   "Every puzzle re-checked by the solver: each has exactly one solution")
    elif bp.get("special") == "coloring":
        n_pg = sum(u["layout"] == "pz_color" for u in seq)
        rep[2] = "%d coloring pages%s, %d images in the Art list" % (
            n_pg, " (each with a blank page behind it)" if s.get("color_blank_back", True) else "", n_pg)
    elif bp.get("special") == "ispy":
        n_img = sum(len(b.get("images", [])) for u in seq for b in u["blocks"])
        rep[2] = "%d scenes (list page on the left, picture on the right), %d images in the Art list" % (
            sum(u["layout"] == "pz_spy" for u in seq), n_img)
    if notes:
        rep.append("%d Notes page(s) added (to reach the minimum or make the page count even)" % notes)
    if pages > hi:
        rep.append("OVER the range by %d pages: untick some parts or raise the maximum" % (pages - hi))
    if pages < lo and not notes:
        rep.append("UNDER the range by %d pages: add parts, rewrite longer, or allow Notes pages" % (lo - pages))
    if no_art:
        rep.append("%d chapter picture(s) Not written into the book yet: press 'Generate missing images', then build again" % no_art)
    if missing:
        rep.append("Not written yet (left out): " + ", ".join(missing))
    if s.get("format") in ("DOCX", "Both"):
        rep.append("Word may shift the page count slightly; check it in Word and update the contents table")
    p._rw("last_build.json", {"pages": pages, "when": time.strftime("%d %b, %H:%M"), "stats": dict(pdf.LAST),
                              "notes": notes, "geo": geo, "body_size": d["body_size"]})
    last_info = p._rw("last_build.json")
    pf = None
    try:  # the KDP pre-flight check must never be able to break a build
        from . import preflight
        pf = preflight.run(p, seq=seq)
        p._rw("last_preflight.json", pf)
        rep.append("KDP pre-flight: %s" % preflight.headline(pf))
        files.append(preflight.write_report(pf, s, out_dir, base))
    except Exception as e:  # noqa: BLE001
        rep.append("KDP pre-flight check couldn't run (%s: %s); the manuscript itself was built fine" % (type(e).__name__, e))
    p._rw("last_build.json", {**last_info, "files": [str(f) for f in files]})  # for the download buttons
    return {"files": files, "report": rep, "pages": pages, "pdf": tmp, "preflight": pf}

"""Back matter, chapter pictures and manuscript tidying."""
import re
import time
import uuid
from pathlib import Path

# name -> what the AI is asked to write (None = the author types it, so nothing is ever made up about them)
BACK = {
    "Conclusion": "Draw the book's main threads together, remind the reader how far they have come and give a clear, "
                  "warm sense of completion. Do not just list the chapters.",
    "Next Steps": "A practical plan for what to do after finishing: a few 'heading' sections and short 'list' blocks.",
    "Quick Reference": "An appendix summing up the most useful points of the book in 'heading' and 'list' blocks.",
    "Glossary": "Define 12-25 terms actually used in this book, alphabetically, one 'para' each, as **Term**: meaning.",
    "Acknowledgments": None,
    "About the Author": None,
}


def add_back_matter(p, names, typed):
    """Add the chosen sections at the end of the chapter list, in publishing order. Returns how many were added."""
    outline = p.outline
    rows = list(outline.get("rows", []))
    have = {r["title"].strip().lower() for r in rows}
    added = 0
    for name in BACK:
        if name not in names or name.lower() in have:
            continue
        text = (typed.get(name) or "").strip()
        if BACK[name] is None and not text:
            continue
        row = {"uid": uuid.uuid4().hex[:8], "include": True, "kind": "closing", "title": name,
               "brief": BACK[name] or "Written by the author."}
        if BACK[name]:
            row["guide"] = ("Write the book's %s section. %s Never invent facts, names, links or statistics. "
                            "Never ask for a review. No questions or writing lines." % (name, BACK[name]))
        else:
            row["manual"] = True
            blocks = [{"type": "para", "text": t.strip()} for t in re.split(r"\n+", text) if t.strip()]
            p.save_unit(row["uid"], {"title": name, "blocks": blocks, "summary": "", "words": len(text.split()),
                                     "target": 0, "written": time.strftime("%Y-%m-%d %H:%M")})
        rows.append(row)
        added += 1
    order = list(BACK)
    front = [r for r in rows if r["title"] not in order]
    back = sorted((r for r in rows if r["title"] in order), key=lambda r: order.index(r["title"]))
    p.save_outline({**outline, "rows": front + back})
    return added


def tidy(blocks):
    """Editor's clean-up: one paragraph per block, and no stray Markdown marks in the printed text."""
    out = []
    for b in blocks:
        if b.get("type") != "para":
            out.append(b)
            continue
        for line in re.split(r"\n+", b.get("text", "")):
            line = re.sub(r"[ \t]{2,}", " ", line).strip()
            head = re.match(r"#{1,6}\s+(.*)", line)
            if head:
                out.append({"type": "heading", "text": head.group(1)})
            elif line:
                out.append({**b, "text": line})
    return out


def art_path(folder, rel, pattern):
    """Keep finding a picture made under an older number (parts were added, removed or reordered since)."""
    if not (folder / rel).exists():
        old = sorted((folder / "art").glob(pattern))
        if old:
            rel = "art/" + old[0].name
    return rel, str(folder / rel)


def chapter_art(p, row, title):
    rel, file = art_path(p.dir, "art/%s-chapter.png" % row["uid"], "*%s-chapter.png" % row["uid"])
    return {"type": "image", "rel": rel, "file": file, "title": title, "caption": "", "optional": True,
            "prompt": "An illustration for a book chapter called '%s'. %s" % (title, row.get("brief", "")[:400])}

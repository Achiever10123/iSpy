"""PDF interior: mirrored KDP margins, unit openers, blocks, TOC, page numbers - all styled by the design."""
import html
import os
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, KeepInFrame, KeepTogether, ListFlowable,
                                ListItem, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

from . import fonts as F, pzdraw
from .fonts import DISPLAY


LAST = {}  # page statistics of the most recent render(), used by the KDP pre-flight check


def fmt(t):
    t = html.escape(str(t), quote=False).replace("\r\n", "\n").replace("\n", "<br/>")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"(?<![\*\w])\*(?!\s)(.+?)(?<!\s)\*(?![\*\w])", r"<i>\1</i>", t)


def caps(d, text):
    return text.upper() if d["heading_case"] == "upper" else text


class Flag(Flowable):
    """Zero-size marker that switches page numbering on."""
    def __init__(self, doc, **kw):
        Flowable.__init__(self)
        self.doc, self.kw = doc, kw

    def wrap(self, aw, ah):
        return 0, 0

    def draw(self):
        self.doc.__dict__.update(self.kw)


class TocMark(Flag):
    def __init__(self, doc, text):
        Flag.__init__(self, doc)
        self.text = text


class Ornament(Flowable):
    def __init__(self, kind, color, align="center", h=16):
        Flowable.__init__(self)
        self.kind, self.color, self.align, self.h = kind, colors.HexColor(color), align, h

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, self.h

    def draw(self):
        c, k, y = self.canv, self.kind, self.h / 2
        cx = self.aw / 2 if self.align == "center" else 45
        c.setStrokeColor(self.color)
        c.setFillColor(self.color)
        if k == "rule":
            c.setLineWidth(.8)
            c.line(cx - 55, y, cx + 55, y)
        elif k == "double_rule":
            c.setLineWidth(.7)
            c.line(cx - 50, y + 2, cx + 50, y + 2)
            c.line(cx - 50, y - 2, cx + 50, y - 2)
        elif k == "dots":
            for dx in (-14, 0, 14):
                c.circle(cx + dx, y, 2, stroke=0, fill=1)
        elif k == "diamond":
            c.setLineWidth(.7)
            c.line(cx - 45, y, cx - 8, y)
            c.line(cx + 8, y, cx + 45, y)
            pth = c.beginPath()
            pth.moveTo(cx, y + 5); pth.lineTo(cx + 5, y); pth.lineTo(cx, y - 5); pth.lineTo(cx - 5, y); pth.close()
            c.drawPath(pth, stroke=0, fill=1)
        else:
            c.setLineWidth(2.4)
            c.line(cx - 20, y, cx + 20, y)


class Lines(Flowable):
    """Writing lines for questions, free-writes and Notes pages."""
    def __init__(self, n, gap, style):
        Flowable.__init__(self)
        self.n, self.gap, self.style = n, gap * inch, style

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, self.n * self.gap + 4

    def draw(self):
        c = self.canv
        c.setStrokeColor(colors.HexColor("#9A9A9A"))
        c.setLineWidth(.6)
        c.setDash(*{"solid": ([], 0), "dotted": ([1, 2.5], 0), "dashed": ([4, 3], 0)}[self.style])
        for i in range(self.n):
            y = (self.n - i - 1) * self.gap + 2
            c.line(0, y, self.aw, y)


class ArtBox(Flowable):
    """An image if its file exists, otherwise a placeholder telling you which file to add."""
    def __init__(self, path, rel, title, w, h, fn):
        Flowable.__init__(self)
        self.path, self.rel, self.title, self.bw, self.bh, self.fn = path, rel, title, w, h, fn
        self.exists = bool(path) and os.path.exists(path)
        if self.exists:
            iw, ih = ImageReader(path).getSize()
            k = min(w / iw, h / ih)
            self.dw, self.dh = iw * k, ih * k
        else:
            self.dw, self.dh = w, h

    def wrap(self, aw, ah):
        self.aw = aw
        return aw, self.dh

    def draw(self):
        c, x = self.canv, (self.aw - self.dw) / 2
        if self.exists:
            c.drawImage(self.path, x, 0, self.dw, self.dh, preserveAspectRatio=True, mask="auto")
            return
        c.setFillColor(colors.HexColor("#E9EEF2"))
        c.setStrokeColor(colors.HexColor("#9AA9B5"))
        c.roundRect(x, 0, self.dw, self.dh, 10, stroke=1, fill=1)
        c.setFillColor(colors.HexColor("#6B7B88"))
        cx, cy = self.aw / 2, self.dh / 2
        c.setFont(self.fn["bold"], 16)
        c.drawCentredString(cx, cy + 12, "ART PLACEHOLDER")
        c.setFont(self.fn["body"], 10)
        if self.title:
            c.drawCentredString(cx, cy - 6, self.title[:70])
        c.drawCentredString(cx, cy - 22, "Add image: " + (self.rel or ""))


class PzPage(Flowable):
    """One whole puzzle / I Spy page, drawn as vector graphics."""
    def __init__(self, w, h, drawer, fn, d):
        Flowable.__init__(self)
        self.w, self.h, self.drawer, self.fn, self.d = w, h - 1, drawer, fn, d

    def wrap(self, aw, ah):
        return self.w, self.h

    def draw(self):
        if self.drawer:  # None = an intentionally blank page
            self.drawer(pzdraw.RLPen(self.canv, self.h, self.fn, self.d), self.w, self.h)


class BookDoc(BaseDocTemplate):
    def __init__(self, path, geo, d, fn, meta):
        W, H = geo["W"] * inch, geo["H"] * inch
        BaseDocTemplate.__init__(self, path, pagesize=(W, H), title=meta["title"], author=meta["author"],
                                 leftMargin=0, rightMargin=0, topMargin=0, bottomMargin=0)
        self.geo, self.d, self.fn = geo, d, fn
        self.fw = W - (geo["inner"] + geo["outer"]) * inch
        self.fh = H - (geo["top"] + geo["bottom"]) * inch

        def frame(x, i):
            return Frame(x * inch, geo["bottom"] * inch, self.fw, self.fh, id=i,
                         leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates([
            PageTemplate("odd", [frame(geo["inner"], "o")], onPageEnd=self.deco, autoNextPageTemplate="even"),
            PageTemplate("even", [frame(geo["outer"], "e")], onPageEnd=self.deco, autoNextPageTemplate="odd")])
        self.numbering = False

    def beforeDocument(self):
        self.numbering = False
        self.starts, self.breaks = [], []  # (title, first page) of every part; (page, share of page used)

    def handle_pageBreak(self, slow=None):
        fr = self.frame
        try:
            used = (fr._y1 + fr._height - fr._y) / float(fr._height or 1)
            self.breaks.append((self.page, max(0.0, min(1.0, used))))
        except AttributeError:
            pass
        BaseDocTemplate.handle_pageBreak(self, slow)

    def afterFlowable(self, f):
        if isinstance(f, TocMark):
            self.notify("TOCEntry", (0, f.text, self.page))
            self.starts.append((f.text, self.page))

    def deco(self, c, doc):
        if not self.numbering:
            return
        d, g, n = self.d, self.geo, self.page
        W = g["W"] * inch
        y = g["bottom"] * inch * .45
        c.setFont(self.fn["body"], max(8.5, d["body_size"] - 1.5))
        c.setFillColor(colors.HexColor(d["ink"]))
        style = d["pagenum"]
        if style.startswith("center"):
            c.drawCentredString(W / 2, y, ("\u2014  %d  \u2014" if style == "center_dash" else "%d") % n)
            return
        odd = n % 2 == 1
        x = W - g["outer"] * inch if odd else g["outer"] * inch
        (c.drawRightString if odd else c.drawString)(x, y, str(n))
        if style == "outer_bar":
            c.setStrokeColor(colors.HexColor(d["accent"]))
            c.setLineWidth(1.5)
            c.line(x - (18 if odd else 0), y + 12, x + (0 if odd else 18), y + 12)


def make_styles(d, fn):
    sz, lead = d["body_size"], d["body_size"] * d["leading"]
    ink, acc, acc2 = (colors.HexColor(d[k]) for k in ("ink", "accent", "accent2"))
    disp = fn["display"]
    script = DISPLAY.get(d["display"], ("", "", False))[2]
    S = lambda name, **kw: ParagraphStyle(name, **{"fontName": fn["body"], "fontSize": sz, "leading": lead,
                                                     "textColor": ink, "allowWidows": 0, "allowOrphans": 0,
                                                     **({"hyphenationLang": "en_US"} if kw.get("alignment") == TA_JUSTIFY else {}),
                                                     **kw})
    indent = d["para"] == "indent"
    al = TA_JUSTIFY  # body text is always justified, as in a professionally set book
    ts = sz * d["title_scale"] * (1.15 if script else 1)
    return {
        "body": S("body", alignment=al, firstLineIndent=sz * 1.4 if indent else 0, spaceAfter=0 if indent else lead * .6),
        "first": S("first", alignment=al, spaceAfter=0 if indent else lead * .6),
        "h2": S("h2", fontName=disp, fontSize=sz * 1.35, leading=sz * 1.7, textColor=acc,
                spaceBefore=lead, spaceAfter=lead * .35, keepWithNext=1),
        "h3": S("h3", fontName=fn["bold"], fontSize=sz, textColor=acc2, spaceBefore=lead * .6,
                spaceAfter=lead * .2, keepWithNext=1),
        "label": S("label", fontName=fn["bold"], fontSize=sz * .85, textColor=acc2, alignment=TA_CENTER,
                   spaceAfter=6),
        "label_l": S("label_l", fontName=fn["bold"], fontSize=sz * .85, textColor=acc2, spaceAfter=4),
        "bignum": S("bignum", fontName=disp, fontSize=sz * 4.5, leading=sz * 4.8, textColor=acc, alignment=TA_CENTER),
        "boxnum": S("boxnum", fontName=disp, fontSize=sz * 2.2, leading=sz * 2.4, textColor=colors.white,
                    alignment=TA_CENTER),
        "utitle_c": S("utitle_c", fontName=disp, fontSize=ts, leading=ts * 1.2, textColor=acc, alignment=TA_CENTER,
                      spaceAfter=8),
        "utitle_l": S("utitle_l", fontName=disp, fontSize=ts, leading=ts * 1.2, textColor=acc, spaceAfter=4),
        "quote": S("quote", fontName=fn["italic"], fontSize=sz * 1.05, leading=lead * 1.05, alignment=TA_CENTER,
                   leftIndent=sz * 2, rightIndent=sz * 2),
        "quote_l": S("quote_l", fontName=fn["italic"], fontSize=sz * 1.05, leading=lead * 1.05, alignment=al),
        "cite": S("cite", fontName=fn["bold"], fontSize=sz * .85, textColor=acc2, alignment=TA_RIGHT,
                  spaceAfter=lead * .8),
        "prayer": S("prayer", fontName=fn["italic"], alignment=al, spaceAfter=lead * .6),
        "question": S("question", fontName=fn["bold"], spaceBefore=lead * .5, spaceAfter=2, keepWithNext=1),
        "meta": S("meta", fontName=fn["bold"], fontSize=sz * .9, textColor=acc2, alignment=TA_CENTER,
                  spaceAfter=lead * .6),
        "tip_t": S("tip_t", fontName=fn["bold"], textColor=acc, spaceAfter=3),
        "list": S("list", alignment=al),
        "btitle": S("btitle", fontName=disp, fontSize=sz * 3.4, leading=sz * 3.9, textColor=acc, alignment=TA_CENTER),
        "bsub": S("bsub", fontName=fn["italic"], fontSize=sz * 1.35, leading=sz * 1.8, alignment=TA_CENTER),
        "bauthor": S("bauthor", fontName=fn["bold"], fontSize=sz * 1.5, leading=sz * 2, textColor=acc2,
                     alignment=TA_CENTER),
        "small": S("small", fontSize=sz * .82, leading=sz * 1.2, spaceAfter=7),
        "toc_h": S("toc_h", fontName=disp, fontSize=sz * 2.2, leading=sz * 2.6, textColor=acc,
                   alignment=TA_CENTER, spaceAfter=sz * 1.5),
        "toc": S("toc", leading=lead * 1.25),
        "caption": S("caption", fontName=fn["italic"], fontSize=sz * .85, leading=sz * 1.15,
                     alignment=TA_CENTER, spaceBefore=4, spaceAfter=lead * .7),
        "kidtext": S("kidtext", fontSize=sz * 1.3, leading=sz * 1.85, alignment=TA_CENTER, spaceAfter=sz * .6),
        "kidhead": S("kidhead", fontName=disp, fontSize=sz * 4, leading=sz * 4.4, textColor=acc,
                     alignment=TA_CENTER, spaceAfter=sz * .5),
    }


def opener(doc, d, st, label, title, num):
    acc = colors.HexColor(d["accent"])
    t = caps(d, title)
    out = [TocMark(doc, ("%s: %s" % (label, title)) if label else title), Spacer(1, d["opener_drop"] * inch)]
    o = d["opener"]
    if o == "number_big" and num:
        out += [Paragraph(str(num), st["bignum"]), Paragraph(fmt(t), st["utitle_c"]), Ornament(d["ornament"], d["accent"])]
    elif o in ("left_bar", "boxed_number"):
        if o == "boxed_number" and num:
            tbl = Table([[Paragraph(str(num), st["boxnum"]), Paragraph(fmt(t), st["utitle_l"])]],
                        colWidths=[.75 * inch, doc.fw - .75 * inch])
            tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), acc), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                     ("LEFTPADDING", (1, 0), (1, 0), 12)]))
        else:
            cell = ([Paragraph(fmt(label.upper()), st["label_l"])] if label else []) + [Paragraph(fmt(t), st["utitle_l"])]
            tbl = Table([[cell]], colWidths=[doc.fw])
            tbl.setStyle(TableStyle([("LINEBEFORE", (0, 0), (0, 0), 4, acc), ("LEFTPADDING", (0, 0), (0, 0), 12)]))
        out.append(tbl)
    else:
        if label:
            out.append(Paragraph(fmt(label.upper()), st["label"]))
        if o == "label_rule":
            out += [Ornament(d["ornament"], d["accent"]), Spacer(1, 6), Paragraph(fmt(t), st["utitle_c"])]
        else:
            out += [Paragraph(fmt(t), st["utitle_c"]), Ornament(d["ornament"], d["accent"])]
    out.append(Spacer(1, d["body_size"] * 2))
    return out


def box(d, st, doc, inner):
    tbl = Table([[inner]], colWidths=[doc.fw])
    acc = colors.HexColor(d["accent"])
    cmd = {"filled": [("BACKGROUND", (0, 0), (0, 0), colors.HexColor(d["tint"]))],
           "outline": [("BOX", (0, 0), (0, 0), 1, acc)],
           "bar": [("LINEBEFORE", (0, 0), (0, 0), 3, acc)]}[d["tip"]]
    tbl.setStyle(TableStyle(cmd + [("LEFTPADDING", (0, 0), (0, 0), 12), ("RIGHTPADDING", (0, 0), (0, 0), 12),
                                   ("TOPPADDING", (0, 0), (0, 0), 9), ("BOTTOMPADDING", (0, 0), (0, 0), 9)]))
    return [Spacer(1, 6), tbl, Spacer(1, 10)]


def render_blocks(doc, d, st, fn, blocks, s):
    out, after_head, q = [], True, 0
    gap, ls = d["line_gap"], d["lines"]
    for b in blocks:
        t = b["type"]
        if t == "heading":
            out.append(Paragraph(fmt(caps(d, b["text"])), st["h2"]))
            after_head = True
            continue
        if t == "para":
            out.append(Paragraph(fmt(b["text"]), st["first" if after_head else "body"]))
        elif t == "quote":
            cite = [Paragraph(fmt("\u2014 " + b["cite"]), st["cite"])] if b.get("cite") else [Spacer(1, 8)]
            if d["quote"] == "italic_center":
                out += [Spacer(1, 4), Paragraph(fmt(b["text"]), st["quote"])] + cite
            elif d["quote"] == "boxed" and len(b["text"]) < 900:
                out += box(dict(d, tip="filled"), st, doc, [Paragraph(fmt(b["text"]), st["quote_l"])] + cite)
            else:
                out += box(dict(d, tip="bar"), st, doc, [Paragraph(fmt(b["text"]), st["quote_l"])] + cite)
        elif t == "prayer":
            out += [Paragraph(caps(d, "Prayer"), st["h3"]), Paragraph(fmt(b["text"]), st["prayer"])]
        elif t == "list":
            items = [ListItem(Paragraph(fmt(i), st["list"]), leftIndent=16) for i in b["items"]]
            kw = dict(bulletType="1", bulletFormat="%s.") if b.get("ordered") else dict(bulletType="bullet", start="\u2022")
            out += [ListFlowable(items, bulletFontName=fn["bold"], bulletFontSize=d["body_size"],
                                 bulletColor=colors.HexColor(d["accent"]), leftIndent=16, **kw), Spacer(1, 8)]
        elif t == "tip":
            if len(b["text"]) < 900:
                out += box(d, st, doc, [Paragraph(fmt(b["title"]), st["tip_t"]), Paragraph(fmt(b["text"]), st["list"])])
            else:
                out += [Paragraph(fmt(b["title"]), st["h3"]), Paragraph(fmt(b["text"]), st["body"])]
        elif t == "question":
            q += 1
            out.append(KeepTogether([Paragraph(fmt("%d. %s" % (q, b["text"])), st["question"]),
                                     Lines(s.get("q_lines", 4), gap, ls)]))
        elif t == "writing":
            out.append(KeepTogether([Paragraph(fmt(caps(d, b["label"])), st["h3"]),
                                     Lines(s.get("w_lines", 6), gap, ls)]))
        elif t == "meta":
            out.append(Paragraph(fmt("   \u00b7   ".join(b["items"])), st["meta"]))
        elif t == "break":
            out += [Spacer(1, 6), Ornament(d["ornament"], d["accent"]), Spacer(1, 6)]
        elif t == "image":
            out += [Spacer(1, 6), ArtBox(b.get("file"), b.get("rel"), b.get("caption") or b.get("title", ""),
                                         doc.fw, min(doc.fw * .66, doc.fh * (.34 if b.get("optional") else .5)), fn)]
            out.append(Paragraph(fmt(b["caption"]), st["caption"]) if b.get("caption") else Spacer(1, 10))
        after_head = t == "break"
    return out


def page_layout(doc, d, st, fn, u):
    """One picture-book page: optional big heading, large illustration, short centred text."""
    imgs = [b for b in u["blocks"] if b["type"] == "image"][:1]
    heads = [b for b in u["blocks"] if b["type"] == "heading"][:1]
    texts = [b for b in u["blocks"] if b["type"] in ("para", "quote")]
    out = [Spacer(1, doc.fh * .02)]
    if heads:
        out.append(Paragraph(fmt(heads[0]["text"]), st["kidhead"]))
    h = doc.fh * (.55 if heads else .66)
    if imgs:
        out += [ArtBox(imgs[0].get("file"), imgs[0].get("rel"), u["title"], doc.fw, h, fn), Spacer(1, doc.fh * .04)]
    out += [Paragraph(fmt(b["text"]), st["kidtext"]) for b in texts]
    return out


def render(path, meta, s, d, seq, geo, copyright_lines, toc=True, notes=0):
    """seq: list of {label, num, title, blocks}. Returns page count."""
    fn = F.register(d)
    doc = BookDoc(str(path), geo, d, fn, meta)
    st = make_styles(d, fn)
    fh, fw = doc.fh, doc.fw
    title = [Spacer(1, fh * .18), Paragraph(fmt(caps(d, meta["title"])), st["btitle"]), Spacer(1, 12),
             Ornament(d["ornament"], d["accent"]), Spacer(1, 12)]
    if meta.get("subtitle"):
        title.append(Paragraph(fmt(meta["subtitle"]), st["bsub"]))
    title += [Spacer(1, fh * .22), Paragraph(fmt(meta["author"]), st["bauthor"])]
    story = [KeepInFrame(fw, fh, title, mode="shrink"), PageBreak(),
             KeepInFrame(fw, fh, [Spacer(1, fh * .5)] + [Paragraph(fmt(x), st["small"]) for x in copyright_lines],
                         mode="shrink"), PageBreak()]
    if toc:
        t = TableOfContents(dotsMinLevel=0)
        t.levelStyles = [st["toc"]]
        story += [Paragraph(caps(d, "Contents"), st["toc_h"]), t, PageBreak()]
    story.append(Flag(doc, numbering=True))
    for u in seq:
        if u.get("layout", "").startswith("pz"):
            for drawer, num in pzdraw.pages_for(u, s, d):
                story += [Flag(doc, numbering=num), PzPage(fw, fh, drawer, fn, d), PageBreak()]
            continue
        if u.get("layout") == "page":
            story += [KeepInFrame(fw, fh, page_layout(doc, d, st, fn, u), mode="shrink"), PageBreak()]
            continue
        story += opener(doc, d, st, u["label"], u["title"], u["num"])
        story += render_blocks(doc, d, st, fn, u["blocks"], s)
        story.append(PageBreak())
    if notes:
        story.append(Flag(doc, numbering=True))
    n_lines = int((fh - d["body_size"] * 5) / (d["line_gap"] * inch)) - 1
    for _ in range(notes):
        story += [Paragraph(caps(d, "Notes"), st["toc_h"]), Lines(n_lines, d["line_gap"], d["lines"]), PageBreak()]
    if story and isinstance(story[-1], PageBreak):
        story.pop()
    if toc:
        doc.multiBuild(story)  # needs a second pass to fill in the contents page numbers
    else:
        doc.build(story)       # no contents table: one pass is enough (half the time on big puzzle books)
    LAST.clear()
    LAST.update(starts=list(doc.starts), breaks=list(doc.breaks), pages=doc.page)
    return doc.page

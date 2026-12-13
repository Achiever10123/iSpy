"""Word interior with the same design: mirrored margins, styled openers, outer/centered page numbers,
TOC field, writing-line tables. Install the files in ./fonts on Windows so Word shows the right fonts."""
import hashlib
import json
import os
import re
import shutil
import tempfile

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from . import fonts as F, pzdraw
from .fonts import DISPLAY

AL = {"center": WD_ALIGN_PARAGRAPH.CENTER, "left": WD_ALIGN_PARAGRAPH.LEFT,
      "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}
ORN = {"rule": "\u2014\u2014\u2014\u2014\u2014", "double_rule": "\u2550\u2550\u2550\u2550\u2550",
       "dots": "\u2022   \u2022   \u2022", "diamond": "\u2014\u2014  \u25c6  \u2014\u2014", "short_rule": "\u2014\u2014"}


def _rgb(h):
    return RGBColor.from_string(h.lstrip("#").upper())


def _font(target, name=None, size=None, color=None, bold=None, italic=None):
    f = target.font
    if name:
        f.name = name
        rpr = target.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rpr.insert(0, rf)
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(a), None)
        for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rf.set(qn(a), name)
    if size:
        f.size = Pt(size)
    if color:
        f.color.rgb = _rgb(color)
        c = target.element.rPr.find(qn("w:color"))
        if c is not None:
            for a in ("w:themeColor", "w:themeShade", "w:themeTint"):
                c.attrib.pop(qn(a), None)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic


def _field(par, instr, placeholder="1"):
    def fc(kind):
        r = par.add_run()
        e = OxmlElement("w:fldChar")
        e.set(qn("w:fldCharType"), kind)
        r._r.append(e)
    fc("begin")
    r = par.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = instr
    r._r.append(it)
    fc("separate")
    par.add_run(placeholder)
    fc("end")


def _settings(doc):
    s = doc.settings.element
    zoom = s.find(qn("w:zoom"))
    mm = OxmlElement("w:mirrorMargins")
    zoom.addnext(mm) if zoom is not None else s.insert(0, mm)
    uf = OxmlElement("w:updateFields")
    uf.set(qn("w:val"), "true")
    anchor = next((s.find(qn(t)) for t in ("w:hdrShapeDefaults", "w:footnotePr", "w:endnotePr", "w:compat")
                   if s.find(qn(t)) is not None), None)
    anchor.addprevious(uf) if anchor is not None else s.append(uf)
    hy = OxmlElement("w:autoHyphenation")  # keeps justified lines evenly spaced
    mm.addnext(hy)
    doc.settings.odd_and_even_pages_header_footer = True


def _pbdr(par, side, size, color):
    ppr = par._p.get_or_add_pPr()
    b = ppr.find(qn("w:pBdr"))
    if b is None:
        b = OxmlElement("w:pBdr")
        ppr.append(b)
    e = OxmlElement("w:" + side)
    for k, v in (("val", "single"), ("sz", str(size)), ("space", "8"), ("color", color.lstrip("#"))):
        e.set(qn("w:" + k), v)
    b.append(e)


def _cell_style(cell, fill=None, borders=None):
    tcpr = cell._tc.get_or_add_tcPr()
    if fill:
        sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill.lstrip("#"))
        tcpr.append(sh)
    if borders:
        tb = OxmlElement("w:tcBorders")
        for side in ("top", "left", "bottom", "right"):
            e = OxmlElement("w:" + side)
            spec = borders.get(side)
            if spec:
                e.set(qn("w:val"), spec[0]); e.set(qn("w:sz"), str(spec[1])); e.set(qn("w:color"), spec[2].lstrip("#"))
            else:
                e.set(qn("w:val"), "nil")
            tb.append(e)
        tcpr.append(tb)


class Writer:
    def __init__(self, s, d, geo, meta):
        self.s, self.d, self.meta = s, d, meta
        self.doc = doc = Document()
        sec = doc.sections[0]
        sec.page_width, sec.page_height = Inches(geo["W"]), Inches(geo["H"])
        sec.left_margin, sec.right_margin = Inches(geo["inner"]), Inches(geo["outer"])
        sec.top_margin, sec.bottom_margin = Inches(geo["top"]), Inches(geo["bottom"])
        sec.footer_distance = Inches(geo["bottom"] * .4)
        sec.header_distance = Inches(.3)
        _settings(doc)
        self.fw = geo["W"] - geo["inner"] - geo["outer"]
        script = DISPLAY.get(d["display"], ("", "", False))[2]
        self.disp = d["body"] if d["display"] == "(body bold)" else d["display"]
        self.disp_bold = d["display"] == "(body bold)"
        sz = d["body_size"]
        n = doc.styles["Normal"]
        _font(n, d["body"], sz, d["ink"])
        pf = n.paragraph_format
        pf.line_spacing = d["leading"] * .87
        pf.space_after = Pt(0 if d["para"] == "indent" else sz * d["leading"] * .6)
        pf.space_before = Pt(0)
        pf.alignment = AL["justify"]
        pf.widow_control = True
        h1 = doc.styles["Heading 1"]
        _font(h1, self.disp, sz * d["title_scale"] * (1.15 if script else 1), d["accent"], self.disp_bold, False)
        h1.paragraph_format.keep_with_next = True
        h1.paragraph_format.space_before = Pt(0)
        h1.paragraph_format.space_after = Pt(6)
        h1.paragraph_format.line_spacing = 1.0
        h2 = doc.styles["Heading 2"]
        _font(h2, self.disp, sz * 1.35, d["accent"], self.disp_bold, False)
        h2.paragraph_format.keep_with_next = True
        h2.paragraph_format.alignment = AL["left"]
        h2.paragraph_format.space_before = Pt(sz * 1.2)
        h2.paragraph_format.space_after = Pt(sz * .4)
        self.first_para = True

    # ----- helpers -----
    def caps(self, t):
        return t.upper() if self.d["heading_case"] == "upper" else t

    def para(self, text="", style=None, align=None, size=None, color=None, bold=None, italic=None,
             before=None, after=None, indent=None):
        p = self.doc.add_paragraph(style=style)
        if text:
            self.runs(p, text, size, color, bold, italic)
        pf = p.paragraph_format
        if align:
            pf.alignment = AL[align]
        if before is not None:
            pf.space_before = Pt(before)
        if after is not None:
            pf.space_after = Pt(after)
        if indent is not None:
            pf.first_line_indent = Pt(indent)
        return p

    def runs(self, p, text, size=None, color=None, bold=None, italic=None):
        for part in re.split(r"(\*\*.+?\*\*|(?<![\*\w])\*(?!\s).+?(?<!\s)\*(?![\*\w]))", text):
            if not part:
                continue
            b = part.startswith("**") and part.endswith("**") and len(part) > 4
            i = not b and len(part) > 2 and part.startswith("*") and part.endswith("*")
            r = p.add_run(part[2:-2] if b else part[1:-1] if i else part)
            if b or bold:
                r.bold = True
            if i or italic:
                r.italic = True
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = _rgb(color)

    def font_run(self, p, name, bold=None):
        for r in p.runs:
            _font(r, name, bold=bold)

    def ornament(self, align="center"):
        self.para(ORN[self.d["ornament"]], align=align, color=self.d["accent"], before=4, after=8)

    def lines(self, n):
        t = self.doc.add_table(rows=n, cols=1)
        t.autofit = False
        style = {"solid": "single", "dotted": "dotted", "dashed": "dashed"}[self.d["lines"]]
        for row in t.rows:
            row.height = Inches(self.d["line_gap"])
            row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
            row.cells[0].width = Inches(self.fw)
            _cell_style(row.cells[0], borders={"bottom": (style, 4, "9A9A9A")})
            row.cells[0].paragraphs[0].paragraph_format.keep_with_next = True
        self.para(after=4)

    def box(self, kind, fill_paras):
        t = self.doc.add_table(rows=1, cols=1)
        c = t.rows[0].cells[0]
        c.width = Inches(self.fw)
        acc = self.d["accent"]
        if kind == "filled":
            _cell_style(c, fill=self.d["tint"], borders={})
        elif kind == "outline":
            _cell_style(c, borders={k: ("single", 8, acc) for k in ("top", "left", "bottom", "right")})
        else:
            _cell_style(c, borders={"left": ("single", 24, acc)})
        c.paragraphs[0].text = ""
        first = True
        for text, kw in fill_paras:
            p = c.paragraphs[0] if first else c.add_paragraph()
            first = False
            self.runs(p, text, bold=kw.get("bold"), italic=kw.get("italic"), color=kw.get("color"))
            p.paragraph_format.alignment = AL[kw.get("align", "justify")]
            p.paragraph_format.first_line_indent = Pt(0)
            p.paragraph_format.space_after = Pt(4)
        self.para(after=4)

    # ----- pages -----
    def front(self, copyright_lines, toc):
        d, sz = self.d, self.d["body_size"]
        p = self.para(self.caps(self.meta["title"]), align="center", size=sz * 3.2, color=d["accent"],
                      bold=self.disp_bold, before=sz * 10)
        self.font_run(p, self.disp)
        self.ornament()
        if self.meta.get("subtitle"):
            self.para(self.meta["subtitle"], align="center", size=sz * 1.3, italic=True, after=sz * 10)
        self.para(self.meta["author"], align="center", size=sz * 1.4, bold=True, color=d["accent2"])
        self.page_break()
        self.para(before=sz * 22)
        for line in copyright_lines:
            self.para(line, size=sz * .82, after=6, indent=0, align="left")
        if toc:
            self.page_break()
            p = self.para(self.caps("Contents"), align="center", size=sz * 2.2, color=d["accent"],
                          bold=self.disp_bold, after=sz * 1.5)
            self.font_run(p, self.disp)
            _field(self.para(indent=0), 'TOC \\o "1-1" \\h \\z \\u',
                   "Right-click here and choose Update Field to build the contents.")
        sec = self.doc.add_section(WD_SECTION.ODD_PAGE if False else WD_SECTION.NEW_PAGE)
        sec.footer.is_linked_to_previous = False
        sec.even_page_footer.is_linked_to_previous = False
        style = d["pagenum"]
        for foot, side in ((sec.footer, "right"), (sec.even_page_footer, "left")):
            p = foot.paragraphs[0]
            p.paragraph_format.alignment = AL["center" if style.startswith("center") else side]
            if style == "center_dash":
                p.add_run("\u2014  ")
            _field(p, "PAGE")
            if style == "center_dash":
                p.add_run("  \u2014")
            for r in p.runs:
                _font(r, d["body"], max(8.5, sz - 1.5), d["ink"])
        self.started = True

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def unit(self, u, first):
        d, sz = self.d, self.d["body_size"]
        if not first:
            self.page_break()
        o, label, num = d["opener"], u["label"], u["num"]
        self.para(before=d["opener_drop"] * 72 * .8, after=0)
        center = o not in ("left_bar", "boxed_number")
        if o == "number_big" and num:
            p = self.para(str(num), align="center", size=sz * 4.5, color=d["accent"], bold=self.disp_bold, after=0)
            self.font_run(p, self.disp)
        elif o == "boxed_number" and num:
            p = self.para(" %d " % num, align="left", size=sz * 2, color="#FFFFFF", bold=True, after=4)
            for r in p.runs:
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), d["accent"].lstrip("#"))
                r._r.get_or_add_rPr().append(shd)
        elif label:
            self.para(label.upper(), align="center" if center else "left", size=sz * .85, bold=True,
                      color=d["accent2"], after=4, indent=0)
            if o == "label_rule":
                self.ornament()
        h = self.doc.add_paragraph(self.caps(u["title"]), style="Heading 1")
        h.paragraph_format.alignment = AL["center" if center else "left"]
        if o == "left_bar":
            _pbdr(h, "left", 24, d["accent"])
        if o in ("number_big", "centered_ornament"):
            self.ornament()
        self.para(after=sz)
        self.blocks(u["blocks"])

    def blocks(self, blocks):
        d, sz = self.d, self.d["body_size"]
        indent = sz * 1.4 if d["para"] == "indent" else 0
        after_head, q = True, 0
        for b in blocks:
            t = b["type"]
            if t == "heading":
                self.doc.add_paragraph(self.caps(b["text"]), style="Heading 2")
                after_head = True
                continue
            if t == "para":
                self.para(b["text"], indent=0 if after_head else indent)
            elif t == "quote":
                cite = ("\u2014 " + b["cite"]) if b.get("cite") else ""
                if d["quote"] == "italic_center":
                    self.para(b["text"], align="center", italic=True, before=4, after=2, indent=0)
                    if cite:
                        self.para(cite, align="right", size=sz * .85, bold=True, color=d["accent2"], after=sz)
                else:
                    self.box("filled" if d["quote"] == "boxed" else "bar",
                             [(b["text"], {"italic": True})] + ([(cite, {"bold": True, "align": "right",
                                                                        "color": d["accent2"]})] if cite else []))
            elif t == "prayer":
                self.para(self.caps("Prayer"), bold=True, color=d["accent2"], before=sz * .6, after=2, indent=0)
                self.para(b["text"], italic=True, indent=0, after=sz * .6)
            elif t == "list":
                for i, item in enumerate(b["items"], 1):
                    if b.get("ordered"):
                        p = self.para("%d.\t%s" % (i, item), align="justify", after=3)
                        p.paragraph_format.left_indent = Inches(.3)
                        p.paragraph_format.first_line_indent = Inches(-.3)
                        p.paragraph_format.tab_stops.add_tab_stop(Inches(.3))
                    else:
                        self.para(item, style="List Bullet", align="justify", after=3, indent=None)
                self.para(after=2)
            elif t == "tip":
                self.box(d["tip"], [(b["title"], {"bold": True, "color": d["accent"]}), (b["text"], {})])
            elif t == "question":
                q += 1
                p = self.para("%d. %s" % (q, b["text"]), bold=True, before=sz * .5, after=2, indent=0, align="left")
                p.paragraph_format.keep_with_next = True
                self.lines(self.s.get("q_lines", 4))
            elif t == "writing":
                p = self.para(self.caps(b["label"]), bold=True, color=d["accent2"], before=sz * .6, after=2, indent=0)
                p.paragraph_format.keep_with_next = True
                self.lines(self.s.get("w_lines", 6))
            elif t == "meta":
                self.para("   \u00b7   ".join(b["items"]), align="center", bold=True, size=sz * .9,
                          color=d["accent2"], indent=0)
            elif t == "break":
                self.ornament()
            elif t == "image":
                self.image(b, min(self.fw * .66, 2.8 if b.get("optional") else 4.0))
            after_head = t == "break"

    def image(self, b, max_h, title=""):
        """The image if its file exists, otherwise a grey placeholder naming the file to add."""
        path = b.get("file")
        if path and os.path.exists(path):
            from PIL import Image
            with Image.open(path) as im:
                iw, ih = im.size
            k = min(self.fw / iw, max_h / ih)
            self.doc.add_picture(path, width=Inches(iw * k))
            self.doc.paragraphs[-1].paragraph_format.alignment = AL["center"]
            self.doc.paragraphs[-1].paragraph_format.first_line_indent = Pt(0)
        else:
            t = self.doc.add_table(rows=1, cols=1)
            row = t.rows[0]
            row.height = Inches(max_h)
            row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
            c = row.cells[0]
            c.width = Inches(self.fw)
            _cell_style(c, fill="#E9EEF2", borders={k: ("single", 6, "9AA9B5") for k in ("top", "left", "bottom", "right")})
            p = c.paragraphs[0]
            p.paragraph_format.space_before = Pt(max_h * 72 * .38)
            p.paragraph_format.alignment = AL["center"]
            p.paragraph_format.first_line_indent = Pt(0)
            r = p.add_run("ART PLACEHOLDER")
            r.bold = True
            for line in ([title] if title else []) + ["Add image: " + (b.get("rel") or "")]:
                q = c.add_paragraph(line)
                q.paragraph_format.alignment = AL["center"]
                q.paragraph_format.first_line_indent = Pt(0)
        if b.get("caption"):
            self.para(b["caption"], align="center", italic=True, size=self.d["body_size"] * .85, indent=0, after=8)
        else:
            self.para(after=4)

    def page(self, u, first, geo):
        """One picture-book page."""
        if not first:
            self.page_break()
        sz, d = self.d["body_size"], self.d
        fh = geo["H"] - geo["top"] - geo["bottom"]
        heads = [b for b in u["blocks"] if b["type"] == "heading"][:1]
        if heads:
            p = self.para(heads[0]["text"], align="center", size=sz * 4, color=d["accent"], bold=self.disp_bold,
                          indent=0, after=6)
            self.font_run(p, self.disp)
        for b in [b for b in u["blocks"] if b["type"] == "image"][:1]:
            self.image(dict(b, caption=""), fh * (.5 if heads else .6), u["title"])
        for b in u["blocks"]:
            if b["type"] in ("para", "quote"):
                self.para(b["text"], align="center", size=sz * 1.3, indent=0, after=sz * .6)

    def picture_page(self, png, first, w_in):
        """A whole puzzle / I Spy page as a 300 dpi picture, on its own page."""
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = AL["center"]
        pf.space_before = pf.space_after = Pt(0)
        pf.first_line_indent = Pt(0)
        pf.line_spacing = 1.0
        pf.page_break_before = not first  # a property of the paragraph: reliable in Word and LibreOffice
        p.add_run().add_picture(png, width=Inches(w_in))

    def blank_page(self, first):
        """An intentionally empty page (no picture needed): one empty paragraph that starts a new page."""
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = pf.space_after = Pt(0)
        pf.page_break_before = not first

    def notes(self, n, geo):
        rows = int((geo["H"] - geo["top"] - geo["bottom"] - .9) / self.d["line_gap"]) - 1  # a little slack: a full page
        for _ in range(n):                                                             # of lines used to spill over
            p = self.para(self.caps("Notes"), align="center", size=self.d["body_size"] * 2,
                          color=self.d["accent"], bold=self.disp_bold, after=10)
            p.paragraph_format.page_break_before = True  # starts the page itself: no separate break paragraph (which made a blank page)
            self.font_run(p, self.disp)
            self.lines(rows)


def _files_in(obj, out):
    """Every image file path mentioned inside a unit (so a changed picture invalidates the cached page)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "file" and isinstance(v, str):
                try:
                    st = os.stat(v)
                    out.append((v, st.st_size, int(st.st_mtime)))
                except OSError:
                    out.append((v, 0, 0))
            else:
                _files_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _files_in(v, out)


def _page_key(i, u, s, d, fw, fh):
    files = []
    _files_in(u, files)
    keys = ("large_print", "spy_icons", "spy_friend", "color_titles", "color_captions", "color_blank_back")
    blob = json.dumps({"i": i, "u": u, "d": d, "s": {k: s.get(k) for k in keys}, "f": files,
                       "size": [round(fw, 3), round(fh, 3)]}, sort_keys=True, default=str)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:20]


def render(path, meta, s, d, seq, geo, copyright_lines, toc=True, notes=0, cache_dir=None):
    """cache_dir: folder where finished puzzle/scene page pictures are kept, so building again only redraws
    the pages that changed (the 300 dpi pictures are by far the slowest part of a Word build)."""
    w = Writer(s, d, geo, meta)
    w.front(copyright_lines, toc)
    fw, fh = geo["W"] - geo["inner"] - geo["outer"], geo["H"] - geo["top"] - geo["bottom"]
    tmp, k, fn = None, 0, None
    if cache_dir:
        cache_dir = os.fspath(cache_dir)
        os.makedirs(cache_dir, exist_ok=True)
    used = set()
    for i, u in enumerate(seq):
        if u.get("layout", "").startswith("pz"):
            if fn is None:
                fn = F.register(d)
            for j, (drawer, _num) in enumerate(pzdraw.pages_for(u, s, d)):
                k += 1
                if drawer is None:
                    w.blank_page(k == 1)
                    continue
                if cache_dir:
                    name = _page_key("%d.%d" % (i, j), u, s, d, fw, fh) + ".png"
                    png = os.path.join(cache_dir, name)
                    used.add(name)
                else:
                    if tmp is None:
                        tmp = tempfile.mkdtemp(prefix="ispy-")
                    png = os.path.join(tmp, "page%04d.png" % k)
                if not os.path.exists(png):
                    part = png + ".part.png"
                    pzdraw.to_png(drawer, fw * 72, fh * 72, fn, d, part)
                    os.replace(part, png)
                w.picture_page(png, k == 1, fw * .96)
            continue
        if u.get("layout") == "page":
            w.page(u, i == 0, geo)
        else:
            w.unit(u, i == 0)
    w.notes(notes, geo)
    w.doc.save(str(path))
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    if cache_dir:  # forget pages from earlier builds that are no longer used
        for f in os.listdir(cache_dir):
            if f.endswith(".png") and f not in used:
                try:
                    os.remove(os.path.join(cache_dir, f))
                except OSError:
                    pass

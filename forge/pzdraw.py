"""Puzzle and I Spy pages. Each page is drawn once through a small 'pen': RLPen writes vector PDF,
PILPen writes a 300 dpi PNG (anti-aliased) for the Word file, so both files look the same."""
import math
import os

from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics

from . import actpuz as A
from . import puzzles as P
from .fonts import DISPLAY

WHITE = "#FFFFFF"


# ======================= pens =======================
class Pen:
    def __init__(self, fn, d):
        self.fn, self.d = fn, d

    def wrap(self, text, font, size, width):
        lines, cur = [], ""
        for w in str(text).split():
            t = (cur + " " + w).strip()
            if not cur or self.width(t, font, size) <= width:
                cur = t
            else:
                lines.append(cur)
                cur = w
        return lines + ([cur] if cur else [])

    def para(self, x, y, text, font, size, width, color, lead=1.32, align="l", indent=0):
        """Wrapped text; y is the top. Returns the y under the last line."""
        for i, line in enumerate(self.wrap(text, font, size, width - indent)):
            xx = x + indent if align == "l" else x + width / 2 if align == "c" else x + width
            self.text(xx, y + size * .85 + i * size * lead, line, font, size, color, align)
            last = i
        return y + (last + 1) * size * lead if text else y

    def fit(self, text, font, size, width, low=.55):
        """Font size that fits text into width (never below low * size)."""
        w = self.width(text, font, size)
        return size if w <= width else max(size * low, size * width / w)


class RLPen(Pen):
    def __init__(self, c, h, fn, d):
        Pen.__init__(self, fn, d)
        self.c, self.h = c, h

    def _y(self, y):
        return self.h - y

    def _set(self, stroke=None, fill=None, lw=1, dash=None, alpha=1, cap=1):
        c = self.c
        c.saveState()
        if stroke:
            c.setStrokeColor(colors.HexColor(stroke))
        if fill:
            c.setFillColor(colors.HexColor(fill))
        c.setLineWidth(lw)
        c.setLineCap(cap)
        c.setLineJoin(1)
        if dash:
            c.setDash(*dash)
        if alpha < 1:
            c.setStrokeAlpha(alpha)
            c.setFillAlpha(alpha)

    def line(self, x1, y1, x2, y2, w=1, color="#000000", dash=None, cap=1, alpha=1):
        self._set(stroke=color, lw=w, dash=dash, alpha=alpha, cap=cap)
        self.c.line(x1, self._y(y1), x2, self._y(y2))
        self.c.restoreState()

    def polyline(self, pts, w=1, color="#000000", alpha=1):
        self._set(stroke=color, lw=w, alpha=alpha)
        p = self.c.beginPath()
        p.moveTo(pts[0][0], self._y(pts[0][1]))
        for x, y in pts[1:]:
            p.lineTo(x, self._y(y))
        self.c.drawPath(p, stroke=1, fill=0)
        self.c.restoreState()

    def rect(self, x, y, w, h, stroke=None, fill=None, lw=1, r=0, dash=None):
        self._set(stroke, fill, lw, dash)
        if r:
            self.c.roundRect(x, self._y(y + h), w, h, r, stroke=1 if stroke else 0, fill=1 if fill else 0)
        else:
            self.c.rect(x, self._y(y + h), w, h, stroke=1 if stroke else 0, fill=1 if fill else 0)
        self.c.restoreState()

    def circle(self, cx, cy, r, stroke=None, fill=None, lw=1):
        self._set(stroke, fill, lw)
        self.c.circle(cx, self._y(cy), r, stroke=1 if stroke else 0, fill=1 if fill else 0)
        self.c.restoreState()

    def poly(self, pts, stroke=None, fill=None, lw=1):
        self._set(stroke, fill, lw)
        p = self.c.beginPath()
        p.moveTo(pts[0][0], self._y(pts[0][1]))
        for x, y in pts[1:]:
            p.lineTo(x, self._y(y))
        p.close()
        self.c.drawPath(p, stroke=1 if stroke else 0, fill=1 if fill else 0)
        self.c.restoreState()

    def text(self, x, y, s, font="body", size=10, color="#000000", anchor="l"):
        self._set(fill=color)
        self.c.setFont(self.fn[font], size)
        {"l": self.c.drawString, "c": self.c.drawCentredString, "r": self.c.drawRightString}[anchor](x, self._y(y), s)
        self.c.restoreState()

    def vtext(self, x, y, s, font="body", size=10, color="#000000"):
        """Text reading bottom-to-top, starting at y, baseline at x (glyphs sit left of x)."""
        self._set(fill=color)
        self.c.translate(x, self._y(y))
        self.c.rotate(90)
        self.c.setFont(self.fn[font], size)
        self.c.drawString(0, 0, s)
        self.c.restoreState()

    def width(self, s, font="body", size=10):
        return pdfmetrics.stringWidth(s, self.fn[font], size)

    def image(self, path, x, y, w, h):
        self.c.drawImage(path, x, self._y(y + h), w, h, preserveAspectRatio=True, anchor="c", mask="auto")


_PATHS = {}


def font_path(name, key):
    if (name, key) in _PATHS:
        return _PATHS[(name, key)]
    path = None
    try:
        f = getattr(pdfmetrics.getFont(name), "face", None)
        fname = getattr(f, "filename", None)
        if isinstance(fname, str) and os.path.exists(fname):
            path = fname
    except Exception:
        pass
    if not path:
        import reportlab
        base = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
        win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        files = {"bold": ("arialbd.ttf", "DejaVuSans-Bold.ttf", "VeraBd.ttf"),
                 "display": ("arialbd.ttf", "DejaVuSans-Bold.ttf", "VeraBd.ttf"),
                 "italic": ("ariali.ttf", "DejaVuSans-Oblique.ttf", "VeraIt.ttf")}.get(key, ("arial.ttf", "DejaVuSans.ttf", "Vera.ttf"))
        for p in (os.path.join(win, files[0]), "/usr/share/fonts/truetype/dejavu/" + files[1], os.path.join(base, files[2])):
            if os.path.exists(p):
                path = p
                break
    _PATHS[(name, key)] = path
    return path


class PILPen(Pen):
    SS = 2  # draw at 2x, then shrink: smooth lines and letters

    def __init__(self, w, h, fn, d, dpi=300):
        from PIL import Image, ImageDraw
        Pen.__init__(self, fn, d)
        self.k = dpi / 72 * self.SS
        self.out = (max(1, round(w * dpi / 72)), max(1, round(h * dpi / 72)))
        self.img = Image.new("RGBA", (math.ceil(w * self.k), math.ceil(h * self.k)), (255, 255, 255, 255))
        self.dr = ImageDraw.Draw(self.img)
        self._f = {}

    def _font(self, font, size):
        from PIL import ImageFont
        px = max(1, int(round(size * self.k)))
        key = (font, px)
        if key not in self._f:
            path = font_path(self.fn[font], font)
            self._f[key] = ImageFont.truetype(path, px) if path else ImageFont.load_default(px)
        return self._f[key]

    @staticmethod
    def _c(color, alpha=1):
        h = color.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (int(255 * alpha),)

    def _layer(self, pts_pad, draw, alpha):
        """Draw onto a small transparent layer, then blend it in (for see-through highlights)."""
        from PIL import Image, ImageDraw
        xs, ys = [p[0] for p in pts_pad[0]], [p[1] for p in pts_pad[0]]
        pad = pts_pad[1]
        x0, y0 = int(max(0, min(xs) - pad)), int(max(0, min(ys) - pad))
        x1, y1 = int(min(self.img.width, max(xs) + pad + 1)), int(min(self.img.height, max(ys) + pad + 1))
        if x1 <= x0 or y1 <= y0:
            return
        lay = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        draw(ImageDraw.Draw(lay), x0, y0)
        a = lay.getchannel("A").point(lambda v: int(v * alpha))
        lay.putalpha(a)
        self.img.alpha_composite(lay, (x0, y0))

    def _stroke(self, dr, pts, w, col, ox=0, oy=0):
        k = self.k
        q = [(x * k - ox, y * k - oy) for x, y in pts]
        wp = max(1, round(w * k))
        dr.line(q, fill=col, width=wp, joint="curve")
        for x, y in (q[0], q[-1]):
            dr.ellipse((x - wp / 2, y - wp / 2, x + wp / 2, y + wp / 2), fill=col)

    def line(self, x1, y1, x2, y2, w=1, color="#000000", dash=None, cap=1, alpha=1):
        if dash:
            on, off = dash[0][0], dash[0][1] if len(dash[0]) > 1 else dash[0][0]
            L = math.hypot(x2 - x1, y2 - y1) or 1
            t = 0
            while t < L:
                t2 = min(L, t + on)
                self.line(x1 + (x2 - x1) * t / L, y1 + (y2 - y1) * t / L, x1 + (x2 - x1) * t2 / L,
                          y1 + (y2 - y1) * t2 / L, w, color, None, 0, alpha)
                t = t2 + off
            return
        self.polyline([(x1, y1), (x2, y2)], w, color, alpha, cap)

    def polyline(self, pts, w=1, color="#000000", alpha=1, cap=1):
        k = self.k
        if alpha < 1:
            self._layer(([(x * k, y * k) for x, y in pts], w * k), lambda dr, ox, oy: self._stroke(dr, pts, w, self._c(color), ox, oy), alpha)
        elif cap:
            self._stroke(self.dr, pts, w, self._c(color))
        else:
            self.dr.line([(x * k, y * k) for x, y in pts], fill=self._c(color), width=max(1, round(w * k)))

    def rect(self, x, y, w, h, stroke=None, fill=None, lw=1, r=0, dash=None):
        k = self.k
        box = (x * k, y * k, (x + w) * k, (y + h) * k)
        if dash and stroke:
            if fill:
                self.rect(x, y, w, h, fill=fill, r=r)
            for a, b in (((x, y), (x + w, y)), ((x + w, y), (x + w, y + h)), ((x + w, y + h), (x, y + h)), ((x, y + h), (x, y))):
                self.line(*a, *b, w=lw, color=stroke, dash=dash)
            return
        self.dr.rounded_rectangle(box, radius=r * k, fill=self._c(fill) if fill else None,
                                  outline=self._c(stroke) if stroke else None, width=max(1, round(lw * k)) if stroke else 0)

    def circle(self, cx, cy, r, stroke=None, fill=None, lw=1):
        k = self.k
        self.dr.ellipse(((cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k), fill=self._c(fill) if fill else None,
                        outline=self._c(stroke) if stroke else None, width=max(1, round(lw * k)) if stroke else 0)

    def poly(self, pts, stroke=None, fill=None, lw=1):
        k = self.k
        q = [(x * k, y * k) for x, y in pts]
        if fill:
            self.dr.polygon(q, fill=self._c(fill))
        if stroke:
            self._stroke(self.dr, list(pts) + [pts[0]], lw, self._c(stroke))

    def text(self, x, y, s, font="body", size=10, color="#000000", anchor="l"):
        self.dr.text((x * self.k, y * self.k), s, font=self._font(font, size), fill=self._c(color),
                     anchor={"l": "ls", "c": "ms", "r": "rs"}[anchor])

    def vtext(self, x, y, s, font="body", size=10, color="#000000"):
        from PIL import Image, ImageDraw
        f = self._font(font, size)
        asc, desc = f.getmetrics()
        tw = max(1, int(f.getlength(s)) + 2)
        tmp = Image.new("RGBA", (tw, asc + desc), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((0, 0), s, font=f, fill=self._c(color), anchor="la")
        tmp = tmp.rotate(90, expand=True)
        self.img.alpha_composite(tmp, (max(0, int(x * self.k - asc)), max(0, int(y * self.k - tw))))

    def width(self, s, font="body", size=10):
        return self._font(font, size).getlength(s) / self.k

    def image(self, path, x, y, w, h):
        from PIL import Image
        with Image.open(path) as im:
            im = im.convert("RGBA")
            s = min(w * self.k / im.width, h * self.k / im.height)
            im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
            self.img.alpha_composite(im, (int(x * self.k + (w * self.k - im.width) / 2),
                                          int(y * self.k + (h * self.k - im.height) / 2)))

    def save(self, path):
        """Shrink the 2x drawing by exact box averaging (fast, same smoothness) and save a 300 dpi PNG.
        (The old LANCZOS resize + optimize pass took ~1 s per page; this takes a fraction of that.)"""
        from PIL import Image
        im = self.img.convert("RGB")
        if self.SS > 1:
            im = im.reduce(self.SS)
        if im.size != self.out:
            im = im.resize(self.out, Image.BOX)
        im.save(path, dpi=(300, 300), compress_level=3)


def to_png(drawer, w, h, fn, d, path):
    pen = PILPen(w, h, fn, d)
    drawer(pen, w, h)
    pen.save(path)


# ======================= shared pieces =======================
def _c(d):
    return d["ink"], d["accent"], d["accent2"], d["tint"]


def _pz(d):
    from .pzstyle import default
    return d.get("pz") or default()


def _lf(d):
    """Font for puzzle letters and numbers."""
    pz = _pz(d)
    script = DISPLAY.get(d.get("display"), ("", "", False))[2]
    if pz["letters"] == "display" and not script and d.get("display") != "(body bold)":
        return "display"
    return "bold" if pz["letters"] != "body" else "body"


def page_frame(pen, W, H, d):
    k, (ink, acc, acc2, tint) = _pz(d)["frame"], _c(d)
    if k == "thin":
        pen.rect(0, 0, W, H, stroke=acc, lw=.8)
    elif k == "rounded":
        pen.rect(0, 0, W, H, stroke=acc, lw=1.4, r=14)
    elif k == "double":
        pen.rect(0, 0, W, H, stroke=acc, lw=1.6)
        pen.rect(4, 4, W - 8, H - 8, stroke=acc, lw=.5)
    elif k == "corners":
        L = 24
        for x, y, sx, sy in ((0, 0, 1, 1), (W, 0, -1, 1), (0, H, 1, -1), (W, H, -1, -1)):
            pen.polyline([(x + sx * L, y), (x, y), (x, y + sy * L)], 2, acc)
    else:
        return 0
    return 14


def badge(pen, cx, cy, r, text, d, kind=None):
    kind, acc = kind or _pz(d)["badge"], d["accent"]
    if kind == "circle":
        pen.circle(cx, cy, r, fill=acc)
    elif kind == "square":
        pen.rect(cx - r, cy - r, 2 * r, 2 * r, fill=acc, r=r * .22)
    elif kind == "hexagon":
        pen.poly([(cx + r * math.cos(math.radians(30 + 60 * i)), cy + r * math.sin(math.radians(30 + 60 * i)))
                  for i in range(6)], fill=acc)
    elif kind == "ribbon":
        pen.poly([(cx - r, cy - .78 * r), (cx + r * 1.1, cy - .78 * r), (cx + r * .7, cy), (cx + r * 1.1, cy + .78 * r),
                  (cx - r, cy + .78 * r)], fill=acc)
    else:
        pen.rect(cx - 1.3 * r, cy - .78 * r, 2.6 * r, 1.56 * r, fill=acc, r=.78 * r)
    sz = pen.fit(text, "bold", r * (.95 if len(text) <= 2 else .78), r * (2.2 if kind == "pill" else 1.55))
    pen.text(cx, cy + sz * .36, text, "bold", sz, WHITE, "c")


def header(pen, x, y, W, title, num, sub, d):
    """Page header in this book's header style. Returns the y where the content starts."""
    hs, b = _pz(d)["header"], d["body_size"]
    ink, acc, acc2, tint = _c(d)
    ts = pen.fit(title, "display", b * 2.0, W * .66)
    n = str(num) if num else ""
    sub = sub or ""
    if hs == "band":
        h = ts * 2.2
        pen.rect(x, y, W, h, fill=acc)
        pen.text(x + ts * .6, y + h / 2 + ts * .35, title, "display", ts, WHITE)
        right = "   ".join(t for t in (sub.upper(), ("NO. " + n) if n else "") if t)
        if right:
            pen.text(x + W - ts * .6, y + h / 2 + b * .3, right, "bold", b * .78, WHITE, "r")
        return y + h + b * 1.3
    if hs in ("tab", "left_badge"):
        r = ts * .82
        tx = x
        if n:
            badge(pen, x + r * 1.05, y + r * 1.1, r, n, d, "square" if hs == "tab" else None)
            tx = x + r * 2.5
        pen.text(tx, y + r * 1.1 + ts * .35, title, "display", ts, acc)
        if hs == "tab":
            if sub:
                pen.text(x + W, y + r * 1.1 + b * .3, sub.upper(), "bold", b * .75, acc2, "r")
            pen.line(x, y + r * 2.35, x + W, y + r * 2.35, 1.1, acc)
            return y + r * 2.35 + b * 1.3
        if sub:
            pen.text(tx, y + r * 1.1 + ts * .35 + b * 1.35, sub, "italic", b * .9, acc2)
        return y + r * 2.2 + b * 1.6
    if hs == "boxed_title":
        h, top = ts * 2.3, y + b * 1.3
        pen.rect(x, top, W, h, stroke=acc, lw=1.3, r=7)
        pen.text(x + W / 2, top + h / 2 + ts * .35, title, "display", ts, acc, "c")
        if n:
            badge(pen, x + b * 1.8, top, b * 1.15, n, d, "circle")
        if sub:
            pen.text(x + W - b * .8, top + h - b * .55, sub.upper(), "bold", b * .62, acc2, "r")
        return top + h + b * 1.3
    if hs == "underline_caps":
        t = title.upper()
        ts2 = pen.fit(t, "bold", b * 1.7, W * .7)
        pen.text(x, y + ts2 * 1.1, t, "bold", ts2, acc)
        pen.rect(x, y + ts2 * 1.5, 54, 4, fill=acc2)
        if n:
            pen.text(x + W, y + ts2 * 1.25, n, "display", ts2 * 1.5, acc2, "r")
        if sub:
            pen.text(x, y + ts2 * 1.5 + b * 1.6, sub, "body", b * .85, ink)
        return y + ts2 * 1.5 + b * (2.8 if sub else 1.6)
    # centered_rule
    top = "  \u00b7  ".join(t for t in ((("No. " + n) if n else ""), sub) if t).upper()
    yy = y
    if top:
        pen.text(x + W / 2, y + b * .9, top, "bold", b * .72, acc2, "c")
        yy += b * 1.3
    pen.text(x + W / 2, yy + ts * 1.05, title, "display", ts, acc, "c")
    pen.line(x + W / 2 - 30, yy + ts * 1.55, x + W / 2 + 30, yy + ts * 1.55, 2, acc)
    return yy + ts * 1.55 + b * 1.3


def _sub(blk):
    if blk["ptype"] in A.KINDS:
        from . import actdraw
        return actdraw.sub_for(blk)
    return "%s \u00b7 %s" % (P.SINGULAR[blk["ptype"]], blk["level"].title())


def _content(pen, W, H, d):
    p = page_frame(pen, W, H, d)
    return p, p, W - 2 * p, H - p


def art_or_placeholder(pen, path, rel, x, y, w, h, title, small=False):
    if path and os.path.exists(path):
        pen.image(path, x, y, w, h)
        return
    pen.rect(x, y, w, h, stroke="#9AA9B5", fill="#E9EEF2", lw=1, r=min(10, w * .08), dash=[[4, 3]] if small else None)
    if small:
        pen.text(x + w / 2, y + h / 2 + 3, "icon", "body", min(8, w * .22), "#6B7B88", "c")
        return
    pen.text(x + w / 2, y + h / 2 - 8, "ART PLACEHOLDER", "bold", 15, "#6B7B88", "c")
    if title:
        pen.text(x + w / 2, y + h / 2 + 10, title[:70], "body", 10, "#6B7B88", "c")
    pen.text(x + w / 2, y + h / 2 + 26, "Add image: " + (rel or ""), "body", 9, "#6B7B88", "c")


# ======================= word search =======================
def draw_ws(pen, x, y, w, h, data, d, solution=False, bank=True, large=False):
    pz, (ink, acc, acc2, tint), b = _pz(d), _c(d), d["body_size"]
    n, words = data["n"], data["words"]
    bank_h = 0
    if bank:
        bs = b * (1.2 if large else .95)
        cols = 2 if large or w < 300 else 3
        names = sorted(wd["show"].upper() for wd in words)
        colw = w / cols
        widest = max(pen.width(t, "bold", bs) for t in names)
        room = colw - bs * (2.6 if pz["bank"] in ("checkbox", "pills") else 1.2)
        if widest > room:
            bs *= room / widest
        rows, lh = math.ceil(len(names) / cols), bs * (1.6 if large else 1.85)
        bank_h = rows * lh + bs * (3.4 if pz["bank"] == "boxed" else 1.6)
    cell = min(w / n, (h - bank_h) / n)
    gs = cell * n
    gx, gy = x + (w - gs) / 2, y
    g = pz["grid"]
    if g == "zebra":
        for r in range(0, n, 2):
            pen.rect(gx, gy + r * cell, gs, cell, fill=tint)
        pen.rect(gx, gy, gs, gs, stroke=ink, lw=.8)
    elif g == "soft_cells":
        for r in range(n):
            for c in range(n):
                pen.rect(gx + c * cell + cell * .07, gy + r * cell + cell * .07, cell * .86, cell * .86, fill=tint, r=cell * .2)
    elif g == "rounded":
        pen.rect(gx - cell * .2, gy - cell * .2, gs + cell * .4, gs + cell * .4, stroke=acc, lw=1.6, r=cell * .6)
    elif g == "heavy_outer":
        pen.rect(gx, gy, gs, gs, stroke=acc, lw=3)
    else:
        pen.rect(gx, gy, gs, gs, stroke=ink, lw=1.2)
    if solution:
        hl = pz["highlight"]
        for wd in words:
            L = len(wd["key"]) - 1
            x1, y1 = gx + (wd["c"] + .5) * cell, gy + (wd["r"] + .5) * cell
            x2, y2 = x1 + wd["dc"] * L * cell, y1 + wd["dr"] * L * cell
            if hl == "capsule":
                pen.line(x1, y1, x2, y2, cell * .76, acc, alpha=.3)
            elif hl == "strike":
                pen.line(x1, y1, x2, y2, max(1, cell * .13), acc2, alpha=.85)
            else:
                a = math.atan2(y2 - y1, x2 - x1)
                rr = cell * .4
                pts = [(x2 + rr * math.cos(a + math.pi / 2 - t * math.pi / 8), y2 + rr * math.sin(a + math.pi / 2 - t * math.pi / 8)) for t in range(9)]
                pts += [(x1 + rr * math.cos(a - math.pi / 2 - t * math.pi / 8), y1 + rr * math.sin(a - math.pi / 2 - t * math.pi / 8)) for t in range(9)]
                pen.poly(pts, stroke=acc2, lw=max(.6, cell * .05))
    lf, ls = _lf(d), cell * .56
    for r, row in enumerate(data["grid"]):
        for c, ch in enumerate(row):
            pen.text(gx + (c + .5) * cell, gy + (r + .5) * cell + ls * .36, ch, lf, ls, ink, "c")
    if not bank:
        return
    by = gy + gs + bs * 1.3
    style = pz["bank"]
    if style == "boxed":
        pen.rect(x, by - bs * .4, w, bank_h - bs * .5, fill=tint, r=8)
        pen.text(x + w / 2, by + bs * 1.0, "FIND THESE WORDS", "bold", bs * .75, acc, "c")
        by += bs * 1.8
    for i, t in enumerate(names):
        col, row = i // rows, i % rows
        cx, cy = x + col * colw, by + row * lh
        if style == "checkbox":
            sq = bs * .8
            pen.rect(cx + bs * .6, cy, sq, sq, stroke=acc, lw=1)
            pen.text(cx + bs * .6 + sq + bs * .5, cy + sq * .85, t, "bold", bs, ink)
        elif style == "pills":
            tw = pen.width(t, "bold", bs)
            pen.rect(cx + bs * .5, cy - bs * .2, tw + bs * 1.3, bs * 1.45, fill=tint, r=bs * .72)
            pen.text(cx + bs * 1.15, cy + bs * .95, t, "bold", bs, ink)
        else:
            pen.text(cx + colw / 2, cy + bs * .95, t, "bold" if style == "boxed" else "body", bs, ink, "c")


# ======================= sudoku =======================
def draw_sudoku(pen, x, y, size, data, d, solution=False):
    pz, (ink, acc, acc2, tint) = _pz(d), _c(d)
    cell, g = size / 9, pz["grid"]
    if g == "zebra":
        for br in range(3):
            for bc in range(3):
                if (br + bc) % 2 == 0:
                    pen.rect(x + bc * 3 * cell, y + br * 3 * cell, 3 * cell, 3 * cell, fill=tint)
    elif g == "soft_cells":
        for i in range(81):
            r, c = divmod(i, 9)
            pen.rect(x + c * cell + cell * .06, y + r * cell + cell * .06, cell * .88, cell * .88, fill=tint, r=cell * .16)
    thin = .5 if g != "soft_cells" else .3
    for i in range(1, 9):
        w = 1.8 if i % 3 == 0 else thin
        col = ink if i % 3 == 0 else "#8A8A8A"
        pen.line(x + i * cell, y, x + i * cell, y + size, w, col, cap=0)
        pen.line(x, y + i * cell, x + size, y + i * cell, w, col, cap=0)
    if g == "rounded":
        pen.rect(x, y, size, size, stroke=ink, lw=2.2, r=cell * .35)
    else:
        pen.rect(x, y, size, size, stroke=acc if g == "heavy_outer" else ink, lw=3.2 if g == "heavy_outer" else 2.2)
    lf, ls = _lf(d), cell * .56
    for i, ch in enumerate(data["givens"]):
        r, c = divmod(i, 9)
        cx, cy = x + (c + .5) * cell, y + (r + .5) * cell + ls * .36
        if ch != "0":
            pen.text(cx, cy, ch, lf, ls, ink, "c")
        elif solution:
            pen.text(cx, cy, data["solution"][i], "body", ls, acc, "c")


# ======================= mazes =======================
def _star(cx, cy, r):
    return [(cx + (r if i % 2 == 0 else r * .45) * math.cos(math.radians(-90 + 36 * i)),
             cy + (r if i % 2 == 0 else r * .45) * math.sin(math.radians(-90 + 36 * i))) for i in range(10)]


def draw_maze(pen, x, y, w, h, data, d, solution=False, marks=True):
    pz, (ink, acc, acc2, tint), b = _pz(d), _c(d), d["body_size"]
    cols, rows, cells = data["cols"], data["rows"], data["cells"]
    extra = 3.2 if marks else 1.4
    cell = min(w / cols, h / (rows + extra))
    mw, mh = cols * cell, rows * cell
    gx, gy = x + (w - mw) / 2, y + (h - mh) / 2
    g = pz["grid"]
    if g in ("zebra", "soft_cells"):
        pen.rect(gx - cell * .35, gy - cell * .35, mw + cell * .7, mh + cell * .7, fill=tint, r=cell * .5)
    lw = max(.7, min(2.6, cell * .1))
    for i, v in enumerate(cells):
        r, c = divmod(i, cols)
        x0, y0 = gx + c * cell, gy + r * cell
        if not v & P.N:
            pen.line(x0, y0, x0 + cell, y0, lw, ink)
        if not v & P.W:
            pen.line(x0, y0, x0, y0 + cell, lw, ink)
        if c == cols - 1 and not v & P.E:
            pen.line(x0 + cell, y0, x0 + cell, y0 + cell, lw, ink)
        if r == rows - 1 and not v & P.S:
            pen.line(x0, y0 + cell, x0 + cell, y0 + cell, lw, ink)
    if g == "heavy_outer":
        pen.rect(gx - lw * 1.5, gy - lw * 1.5, mw + lw * 3, mh + lw * 3, stroke=acc, lw=lw * 1.3)
    sx, ex = gx + (data["start"] % cols + .5) * cell, gx + (data["end"] % cols + .5) * cell
    if solution:
        pts = [(sx, gy - cell * .5)] + [(gx + (i % cols + .5) * cell, gy + (i // cols + .5) * cell) for i in data["path"]]
        pts.append((ex, gy + mh + cell * .5))
        pen.polyline(pts, max(1, cell * .3), acc, alpha=.85)
    if not marks:
        return
    m = pz["maze_marks"]
    s = min(cell * .9, b * 1.4)
    if m == "arrows":
        for cx, cy in ((sx, gy - s * 1.4), (ex, gy + mh + s * .4)):
            pen.poly([(cx - s * .55, cy), (cx + s * .55, cy), (cx, cy + s * .95)], fill=acc)
    elif m == "stars":
        pen.poly(_star(sx, gy - s * .9, s * .75), fill=acc)
        pen.poly(_star(ex, gy + mh + s * .9, s * .75), fill=acc2)
    else:
        pen.text(sx, gy - s * .55, "START", "bold", b * .8, acc, "c")
        pen.text(ex, gy + mh + b * 1.25, "FINISH", "bold", b * .8, acc, "c")


# ======================= logic grids =======================
def draw_logic(pen, x, y, w, h, data, d, large=False):
    pz, (ink, acc, acc2, tint) = _pz(d), _c(d)
    cats, k, n = data["cats"], data["k"], data["n"]
    base = d["body_size"] * (1.15 if large else 1)
    for f in (1, .93, .86, .8, .74, .68, .62, .56):
        fs = base * f
        intro = pen.wrap(data["intro"], "italic", fs, w) if data.get("intro") else []
        clue_lines = [pen.wrap(t, "body", fs, w - fs * 2.2) for t in data["text"]]
        text_h = len(intro) * fs * 1.3 + (fs * .7 if intro else 0) + fs * 1.9 + sum(len(c) for c in clue_lines) * fs * 1.3 + fs
        ls = fs * (1.05 if k == 3 else .9)
        lab = max(pen.width(it, "body", ls) for c in cats for it in c["items"]) + ls * .8
        catw = ls * 1.6
        cell = min((w - catw - lab) / ((k - 1) * n), (h - text_h - fs - catw - lab) / ((k - 1) * n), fs * 3.4)
        if cell >= max(ls * 1.3, 9):
            break
    yy = y
    if intro:
        yy = pen.para(x, yy, data["intro"], "italic", fs, w, ink, 1.3) + fs * .7
    pen.text(x, yy + fs * 1.1, "CLUES", "bold", fs * .85, acc)
    yy += fs * 1.9
    for i, lines in enumerate(clue_lines):
        pen.text(x + fs * 1.6, yy + fs * .85, "%d." % (i + 1), "bold", fs, acc2, "r")
        for j, line in enumerate(lines):
            pen.text(x + fs * 2.2, yy + fs * .85 + j * fs * 1.3, line, "body", fs, ink)
        yy += len(lines) * fs * 1.3
    gw = catw + lab + (k - 1) * n * cell
    gh = catw + lab + (k - 1) * n * cell
    ox = x + (w - gw) / 2 + catw + lab
    oy = yy + fs + (y + h - yy - fs - gh) / 2 + catw + lab
    tops, left = list(range(1, k)), [0] + list(range(k - 1, 1, -1))
    g = pz["grid"]
    for bi, ci in enumerate(tops):
        bx = ox + bi * n * cell
        nm = cats[ci]["name"].upper()
        pen.text(bx + n * cell / 2, oy - lab - ls * .5, nm, "bold", pen.fit(nm, "bold", ls, n * cell), acc, "c")
        for j, it in enumerate(cats[ci]["items"]):
            pen.vtext(bx + (j + .5) * cell + ls * .35, oy - ls * .45, it, "body", ls, ink)
    for ri, ci in enumerate(left):
        by = oy + ri * n * cell
        nm = cats[ci]["name"].upper()
        sz = pen.fit(nm, "bold", ls, n * cell)
        pen.vtext(ox - lab - ls * .5, by + n * cell / 2 + pen.width(nm, "bold", sz) / 2, nm, "bold", sz, acc)
        for j, it in enumerate(cats[ci]["items"]):
            pen.text(ox - ls * .45, by + (j + .5) * cell + ls * .36, it, "body", ls, ink, "r")
        for bj in range(k - 1 - ri):
            bx = ox + bj * n * cell
            if g == "zebra" and (ri + bj) % 2 == 0:
                pen.rect(bx, by, n * cell, n * cell, fill=tint)
            if g == "soft_cells":
                for a in range(n):
                    for c in range(n):
                        pen.rect(bx + c * cell + cell * .08, by + a * cell + cell * .08, cell * .84, cell * .84, fill=tint, r=cell * .15)
            else:
                for i in range(1, n):
                    pen.line(bx + i * cell, by, bx + i * cell, by + n * cell, .5, "#8A8A8A", cap=0)
                    pen.line(bx, by + i * cell, bx + n * cell, by + i * cell, .5, "#8A8A8A", cap=0)
            pen.rect(bx, by, n * cell, n * cell, stroke=acc if g == "heavy_outer" else ink,
                     lw=2 if g == "heavy_outer" else 1.3, r=cell * .3 if g == "rounded" else 0)


def draw_logic_solution(pen, x, y, w, h, data, d):
    ink, acc, acc2, tint = _c(d)
    cats, k, n, sol = data["cats"], data["k"], data["n"], data["solution"]
    rh = min(h / (n + 1), d["body_size"] * 2)
    cw = w / k
    fs = min(rh * .5, d["body_size"] * .9)
    pen.rect(x, y, w, rh, fill=tint)
    for c in range(k):
        nm = cats[c]["name"]
        pen.text(x + (c + .5) * cw, y + rh * .5 + fs * .36, nm, "bold", pen.fit(nm, "bold", fs, cw * .92), acc, "c")
        for a in range(n):
            t = cats[c]["items"][sol[c][a] if c else a]
            pen.text(x + (c + .5) * cw, y + (a + 1.5) * rh + fs * .36, t, "body", pen.fit(t, "body", fs, cw * .92), ink, "c")
    for a in range(1, n + 1):
        pen.line(x, y + a * rh, x + w, y + a * rh, .5, "#9A9A9A", cap=0)
    pen.rect(x, y, w, rh * (n + 1), stroke=ink, lw=1)


# ======================= pages =======================
def puzzle_page(pen, W, H, u, d, s):
    blk = u["blocks"][0]
    x, y, w, bottom = _content(pen, W, H, d)
    y = header(pen, x, y, w, u["title"], u.get("num"), _sub(blk), d)
    h, kind, large = bottom - y, blk["ptype"], s.get("large_print")
    if kind == "wordsearch":
        draw_ws(pen, x, y, w, h, blk["data"], d, large=large)
    elif kind == "sudoku":
        size = min(w, h - d["body_size"] * 2)
        draw_sudoku(pen, x + (w - size) / 2, y + (h - size) / 2 - d["body_size"] * .5, size, blk["data"], d)
    elif kind == "maze":
        draw_maze(pen, x, y, w, h, blk["data"], d)
    elif kind in A.KINDS:
        from . import actdraw
        actdraw.draw(kind, pen, x, y, w, h, blk["data"], d, large)
    else:
        draw_logic(pen, x, y, w, h, blk["data"], d, large)


def solutions_page(pen, W, H, chunk, d, s, first):
    x, y, w, bottom = _content(pen, W, H, d)
    y = header(pen, x, y, w, "Solutions" if first else "Solutions (continued)", None, "", d)
    large = s.get("large_print")
    cols, rows = (1, 2) if large else (2, 2)
    gap = d["body_size"] * 1.4
    sw, sh = (w - gap * (cols - 1)) / cols, (bottom - y - gap * (rows - 1)) / rows
    ink, acc, acc2, tint = _c(d)
    for i, sol in enumerate(chunk):
        sx, sy = x + (i % cols) * (sw + gap), y + (i // cols) * (sh + gap)
        lab = "%s. %s" % (sol["num"], sol["title"])
        fs = pen.fit(lab, "bold", d["body_size"] * .85, sw)
        pen.text(sx, sy + fs, lab, "bold", fs, acc2)
        ay, ah = sy + fs * 1.8, sh - fs * 1.8
        k, data = sol["ptype"], sol["data"]
        if k == "wordsearch":
            draw_ws(pen, sx, ay, sw, ah, data, d, solution=True, bank=False)
        elif k == "sudoku":
            size = min(sw, ah)
            draw_sudoku(pen, sx + (sw - size) / 2, ay, size, data, d, solution=True)
        elif k == "maze":
            draw_maze(pen, sx, ay, sw, ah, data, d, solution=True, marks=False)
        elif k in A.KINDS:
            from . import actdraw
            actdraw.draw_solution(k, pen, sx, ay, sw, ah, data, d)
        else:
            draw_logic_solution(pen, sx, ay, sw, ah, data, d)


HOWTO = {
    "sudoku": "Fill the grid so that every row, every column and every 3 \u00d7 3 box contains the numbers 1 to 9 "
              "exactly once. Each puzzle has one solution, which you can reach by logic alone, no guessing needed.",
    "logic": "Each %s matches exactly one item from every other category. Read the clues and use the grid: put an "
             "X where a pairing is impossible and a dot where it must be true. When a row has only one empty box left, "
             "it must be the answer. Every puzzle has exactly one solution.",
}


HOWTO_SHORT = {
    "Word Search": "Find every word on the list in the grid and circle it. Words can run in several directions.",
    "Sudoku": "Fill the grid so every row, column and box holds each number once.",
    "Mazes": "Find the one path from the start to the finish. Don't cross a wall.",
    "Logic Puzzles": "Use the clues to work out who goes with what. Cross things off as you go.",
    "Dot-to-Dot": "Join the dots in number order, then color the picture.",
    "Tracing": "Follow the faded letters, numbers and dashed lines with a pencil.",
    "Counting": "Count each kind of shape and write the number in the box.",
    "Odd One Out": "Circle the picture in each row that is different.",
    "Patterns": "Find the pattern, then pick A, B or C to say what comes next.",
    "Matching": "Draw a line from each picture to its pair.",
    "Solutions": "The answers are at the back of the book.",
}


def howto_page(pen, W, H, u, d, s):
    x, y, w, bottom = _content(pen, W, H, d)
    ink, acc, acc2, tint = _c(d)
    b = d["body_size"]
    y = header(pen, x, y, w, u["title"], None, "", d) + b
    secs = []
    if u.get("color"):
        from . import actdraw
        return actdraw.belongs_page(pen, W, H, u, d, s)
    if u.get("spy"):
        fr = s.get("spy_friend")
        secs.append(("Look and find", "Look closely at each picture. The page beside it shows what to find and how "
                     "many. Count each one, then tick it off!"))
        if fr:
            secs.append(("A little extra", "%s is hiding in every picture. Can you spot %s every time?" % (fr[0].upper() + fr[1:], "it")))
        secs.append(("For grown-ups", "Point to each thing as your child finds it and count out loud together. Talk "
                     "about colours, shapes and sizes, or take turns saying \u201cI spy...\u201d about the picture."))
    else:
        kinds = u.get("kinds", {})
        if "wordsearch" in kinds:
            lv = kinds["wordsearch"]
            dirs = "; ".join("%s puzzles: %s" % (l.title(), P.WS_DIR_TEXT[l]) for l in P.LEVELS if l in lv) if len(lv) > 1 \
                else P.WS_DIR_TEXT[next(iter(lv))]
            secs.append(("Word Search", "Find every word from the list hidden in the grid. Words run %s. Circle each "
                         "word as you find it and tick it off the list. Spaces in a phrase are left out of the grid." % dirs))
        if "sudoku" in kinds:
            secs.append(("Sudoku", HOWTO["sudoku"]))
        if "maze" in kinds:
            m = _pz(d)["maze_marks"]
            start = {"arrows": "the arrow at the top", "stars": "the star at the top", "labels": "START"}[m]
            secs.append(("Mazes", "Begin at %s and find the one path that leads out at the bottom. You may not cross a "
                         "wall. Every maze has exactly one route through." % start))
        if "logic" in kinds:
            secs.append(("Logic Puzzles", HOWTO["logic"] % u.get("noun", "person")))
        from . import actdraw
        secs += actdraw.howto_secs(kinds, s)
        if any(A.HAS_SOLUTION.get(k, True) for k in kinds):
            secs.append(("Solutions", "The answers are at the back of the book, numbered to match."))
    fs = b * (1.25 if s.get("large_print") or u.get("spy") else 1.05)

    fs0 = fs

    def fits(items, size):
        return y + sum(size * 3.3 + len(pen.wrap(body, "body", size, w)) * size * 1.45 for _, body in items) <= bottom
    while fs > b * .85 and not fits(secs, fs):  # many kinds of puzzle in one book: shrink a little first...
        fs -= b * .04
    if not fits(secs, fs):  # ...then switch to the short wording, and shrink more if it still doesn't fit
        secs = [(t, HOWTO_SHORT.get(t, body)) for t, body in secs]
        fs = fs0
        while fs > b * .62 and not fits(secs, fs):
            fs -= b * .04
    for t, body in secs:
        pen.text(x, y + fs * 1.1, t.upper(), "bold", fs * .9, acc)
        pen.rect(x, y + fs * 1.45, 28, 2.2, fill=acc2)
        y = pen.para(x, y + fs * 2.0, body, "body", fs, w, ink, 1.45) + fs * 1.3


def spy_list_page(pen, W, H, u, d, s):
    blk = u["blocks"][0]
    x, y, w, bottom = _content(pen, W, H, d)
    ink, acc, acc2, tint = _c(d)
    b = d["body_size"]
    y = header(pen, x, y, w, u["title"], u.get("num"), "", d)
    pen.text(x + w / 2, y + b * 1.3, "I spy with my little eye...", "italic", b * 1.3, ink, "c")
    y += b * 2.6
    friend = blk.get("friend")
    if friend:
        bottom -= b * 2.4
        pen.text(x + w / 2, bottom + b * 1.6, "Can you also find %s?" % friend, "italic", b * 1.05, acc2, "c")
    items, icons = blk["items"], s.get("spy_icons", True)
    style, m = _pz(d)["spy_list"], len(items)

    def label(it):
        return it["name"] if it["count"] == 1 else it["plural"]

    def icon(it, ix, iy, side):
        if icons:
            art_or_placeholder(pen, it.get("file"), it.get("rel"), ix, iy, side, side, "", small=True)

    avail = bottom - y
    if style == "tiles":
        cols = 2 if m > 3 else 1
        rows = math.ceil(m / cols)
        gap = b * .9
        tw, th = (w - gap * (cols - 1)) / cols, min((avail - gap * (rows - 1)) / rows, b * 9)
        y += (avail - rows * th - gap * (rows - 1)) / 2
        for i, it in enumerate(items):
            tx, ty = x + (i % cols) * (tw + gap), y + (i // cols) * (th + gap)
            pen.rect(tx, ty, tw, th, fill=tint, r=b)
            side = min(th * .62, tw * .36)
            icon(it, tx + b * .9, ty + (th - side) / 2, side)
            cx = tx + (b * 1.8 + side if icons else b * 1.2)
            ns = min(th * .4, b * 3.2)
            pen.text(cx, ty + th / 2 + ns * .1, str(it["count"]), "display", ns, acc)
            lab = label(it)
            pen.text(cx, ty + th / 2 + ns * .1 + b * 1.5, lab, "bold", pen.fit(lab, "bold", b * 1.05, tw - (cx - tx) - b * .6), ink)
        return
    rh = min(avail / m, b * 5.2)
    y += (avail - rh * m) / 2
    for i, it in enumerate(items):
        ry, cy = y + i * rh, y + (i + .5) * rh
        lab = label(it)
        side = rh * .7
        if style == "checklist":
            sq = rh * .36
            pen.rect(x + b * .4, cy - sq / 2, sq, sq, stroke=acc, lw=2, r=3)
            nx = x + b * .4 + sq + b * 1.2
            ns = rh * .5
            pen.text(nx, cy + ns * .36, str(it["count"]), "display", ns, acc)
            tx = nx + pen.width("10", "display", ns) + b * .8
            icon(it, x + w - side - b * .2, cy - side / 2, side)
            pen.text(tx, cy + b * .45, lab, "bold", pen.fit(lab, "bold", b * 1.25, x + w - side - b - tx), ink)
            if i < m - 1:
                pen.line(x, ry + rh, x + w, ry + rh, .6, "#BBBBBB", dash=[[1, 3]])
        elif style == "bubbles":
            r = rh * .32
            badge(pen, x + r + b * .3, cy, r, str(it["count"]), d, "circle")
            icon(it, x + 2 * r + b * 1.2, cy - side / 2, side)
            tx = x + 2 * r + b * (2 if icons else 1.2) + (side if icons else 0)
            pen.text(tx, cy + b * .45, lab, "bold", pen.fit(lab, "bold", b * 1.3, x + w - tx), ink)
        else:  # rows: "Find 3 candy canes" with the picture on the right
            icon(it, x + w - side, cy - side / 2, side)
            t1, n = "Find ", str(it["count"])
            fs = b * 1.3
            pen.text(x, cy + fs * .36, t1, "body", fs, ink)
            nx = x + pen.width(t1, "body", fs)
            pen.text(nx, cy + fs * .4, n, "display", fs * 1.5, acc)
            tx = nx + pen.width(n, "display", fs * 1.5) + fs * .3
            pen.text(tx, cy + fs * .36, lab, "bold", pen.fit(lab, "bold", fs, x + w - side - b - tx), ink)
            pen.line(x, ry + rh, x + w, ry + rh, .8, acc2) if i < m - 1 else None


def spy_art_page(pen, W, H, u, d, s):
    blk = u["blocks"][0]
    ink, acc, acc2, tint = _c(d)
    f, rel, st = blk.get("file"), blk.get("rel"), _pz(d)["art_frame"]
    if st == "rounded":
        pen.rect(2, 2, W - 4, H - 4, stroke=acc, lw=3, r=18)
        art_or_placeholder(pen, f, rel, 12, 12, W - 24, H - 24, u["title"])
    elif st == "thick":
        art_or_placeholder(pen, f, rel, 9, 9, W - 18, H - 18, u["title"])
        pen.rect(3, 3, W - 6, H - 6, stroke=acc, lw=6)
    elif st == "polaroid":
        b = d["body_size"]
        pen.rect(5, 5, W - 6, H - 6, fill="#DADADA")
        pen.rect(0, 0, W - 6, H - 6, fill=WHITE, stroke="#C8C8C8", lw=.8)
        art_or_placeholder(pen, f, rel, 14, 14, W - 34, H - 34 - b * 2.6, u["title"])
        pen.text((W - 6) / 2, H - 6 - b * 1.1, u["title"], "display", pen.fit(u["title"], "display", b * 1.3, W - 40), acc, "c")
    elif st == "inset":
        pen.rect(0, 0, W, H, stroke=acc, lw=1.2)
        pen.rect(5, 5, W - 10, H - 10, stroke=acc, lw=.5)
        art_or_placeholder(pen, f, rel, 12, 12, W - 24, H - 24, u["title"])
    else:
        art_or_placeholder(pen, f, rel, 0, 0, W, H, u["title"])


def pages_for(u, s, d):
    """[(drawer(pen, W, H), show_page_number)] for one sequence entry."""
    L = u["layout"]
    if L == "pz_howto":
        return [(lambda pen, W, H: howto_page(pen, W, H, u, d, s), True)]
    if L == "pz_color":
        from . import actdraw
        pg = [(lambda pen, W, H: actdraw.color_art_page(pen, W, H, u, d, s), False)]
        if s.get("color_blank_back", True):
            pg.append((None, False))  # blank page behind the picture so markers can't bleed through
        return pg
    if L == "pz_spy":
        return [(lambda pen, W, H: spy_list_page(pen, W, H, u, d, s), True),
                (lambda pen, W, H: spy_art_page(pen, W, H, u, d, s), False)]
    if L == "pz":
        return [(lambda pen, W, H: puzzle_page(pen, W, H, u, d, s), True)]
    per = 2 if s.get("large_print") else 4
    sols = u.get("sols", [])
    return [(lambda pen, W, H, ch=sols[i:i + per], f=(i == 0): solutions_page(pen, W, H, ch, d, s, f), True)
            for i in range(0, len(sols), per)]

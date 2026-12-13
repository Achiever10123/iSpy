"""Drawing for the kids' activity pages (actpuz.py) and coloring-book pages. Uses the same 'pen' as
pzdraw.py, so the PDF (vector) and the Word file (300 dpi picture) look identical."""
import math

from . import actpuz as A
from . import pzdraw as Z

FADED = "#C4C4C4"
GUIDE = "#A9A9A9"


# ======================= small helpers =======================
def _mix(h, other, t):
    a, b = h.lstrip("#"), other.lstrip("#")
    return "#%02X%02X%02X" % tuple(round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t) for i in (0, 2, 4))


def pal(d):
    return [d["accent"], d["accent2"], _mix(d["accent"], "#FFFFFF", .4), _mix(d["accent2"], "#000000", .3)]


def shape_color(d, kind):
    return pal(d)[A.SHAPES.index(kind) % 4] if kind in A.SHAPES else d["accent"]


def shape_pts(kind, cx, cy, r, turn=0):
    if kind == "circle":
        base = [(math.cos(2 * math.pi * i / 64), math.sin(2 * math.pi * i / 64)) for i in range(64)]
    elif kind == "square":
        base = [(-.82, -.82), (.82, -.82), (.82, .82), (-.82, .82)]
    elif kind == "triangle":
        base = [(0, -1.05), (1.0, .72), (-1.0, .72)]
    elif kind == "diamond":
        base = [(0, -1.15), (.8, 0), (0, 1.15), (-.8, 0)]
    elif kind == "hexagon":
        base = [(math.cos(math.radians(60 * i)), math.sin(math.radians(60 * i))) for i in range(6)]
    elif kind == "star":
        base = [((1.15 if i % 2 == 0 else .5) * math.cos(math.radians(-90 + 36 * i)),
                 (1.15 if i % 2 == 0 else .5) * math.sin(math.radians(-90 + 36 * i)) + .06) for i in range(10)]
    else:  # heart
        base = []
        for i in range(36):
            t = 2 * math.pi * i / 36
            base.append((16 * math.sin(t) ** 3 / 16.5,
                         -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16.5 + .05))
    ca, sa = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return [(cx + r * (x * ca - y * sa), cy + r * (x * sa + y * ca)) for x, y in base]


def draw_shape(pen, kind, cx, cy, r, fill=None, stroke=None, lw=1.4, turn=0):
    if kind == "circle":
        pen.circle(cx, cy, r, stroke=stroke, fill=fill, lw=lw)
    else:
        pen.poly(shape_pts(kind, cx, cy, r, turn), stroke=stroke, fill=fill, lw=lw)


def dashed(pen, pts, on, off, w, color):
    """A dashed line along a list of points (same look in PDF and PNG)."""
    seg, drawing, need = [pts[0]], True, on
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        pos = 0.0
        while L - pos > 1e-9:
            step = min(need, L - pos)
            px, py = x0 + (x1 - x0) * (pos + step) / L, y0 + (y1 - y0) * (pos + step) / L
            if drawing:
                seg.append((px, py))
            pos += step
            need -= step
            if need <= 1e-9:
                if drawing and len(seg) > 1:
                    pen.polyline(seg, w, color)
                drawing = not drawing
                need = on if drawing else off
                seg = [(px, py)] if drawing else []
    if drawing and len(seg) > 1:
        pen.polyline(seg, w, color)


def instr(pen, x, y, w, text, d, solution=False):
    """One centred instruction line. Returns the y under it."""
    if solution:
        return y
    b = d["body_size"]
    fs = pen.fit(text, "italic", b * 1.15, w)
    pen.text(x + w / 2, y + fs, text, "italic", fs, d["ink"], "c")
    return y + fs * 2.1


def sub_for(blk):
    k, dt = blk["ptype"], blk["data"]
    base = "%s \u00b7 %s" % (A.SINGULAR[k], blk["level"].title())
    if k == "trace":
        return "%s \u00b7 %s" % (A.SINGULAR[k], " ".join(dt["items"][:4]))
    if k == "dots":
        return "%s \u00b7 %s" % (A.SINGULAR[k], dt["shape"].title())
    return base


# ======================= dot-to-dot =======================
def _outward(pts, i):
    n = len(pts)
    p, c, q = pts[i - 1], pts[i], pts[(i + 1) % n]

    def nrm(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1
        return dy / L, -dx / L
    n1, n2 = nrm(p, c), nrm(c, q)
    vx, vy = n1[0] + n2[0], n1[1] + n2[1]
    L = math.hypot(vx, vy)
    return (vx / L, vy / L) if L > 1e-6 else n1


def draw_dots(pen, x, y, w, h, data, d, solution=False):
    ink, acc, acc2, tint = Z._c(d)
    b = d["body_size"]
    y = instr(pen, x, y, w, "Connect the dots from 1 to %d, then color the picture!" % data["n"], d, solution)
    side = max(10, min(w, h - (b * 1.5 if not solution else 0)))
    ox, oy = x + (w - side) / 2, y + max(0, (h - side - (b * 1.5 if not solution else 0)) / 2)
    pad = side * (.05 if solution else .09)
    pts = [(ox + pad + px * (side - 2 * pad), oy + pad + py * (side - 2 * pad)) for px, py in data["pts"]]
    if solution:
        pen.poly(pts, stroke=acc, fill=tint, lw=1.6)
        return
    r = max(2.4, min(b * .3, side * .011))
    fs = max(7, min(b * 1.1, side * .042))
    for i, (px, py) in enumerate(pts):
        nx, ny = _outward(pts, i)
        pen.circle(px, py, r * (1.5 if i == 0 else 1), fill=acc if i == 0 else ink)
        off = r + fs * .75
        pen.text(px + nx * off, py + ny * off + fs * .36, str(i + 1), "bold", fs, acc if i == 0 else ink, "c")
    nx, ny = _outward(pts, 0)
    off = r + fs * 2.1
    pen.text(pts[0][0] + nx * off, pts[0][1] + ny * off + fs * .2, "START", "bold", fs * .62, acc, "c")


# ======================= tracing =======================
def trace_path(name, n=240):
    """Normalised path (u in 0..1, v in -1..1) for a tracing line."""
    if name == "steps":  # square wave with vertical edges
        pts = []
        for s in range(7):
            lv = -1 if s % 2 == 0 else 1
            pts += [(s / 6, lv), ((s + 1) / 6, lv)]
        return pts
    out = []
    for i in range(n + 1):
        t = i / n
        if name == "zigzag":
            out.append((t, abs(((t * 6) % 1) - .5) * 4 - 1))
        elif name == "wave":
            out.append((t, -math.sin(t * 2 * math.pi * 3)))
        elif name == "loops":
            u = t * 2 * math.pi * 4
            out.append((u - 1.7 * math.sin(u), -math.cos(u)))
        elif name == "arches":
            out.append((t, 1 - 2 * abs(math.sin(t * math.pi * 5))))
        else:  # spikes: a saw tooth
            out.append((t, 1 - 2 * ((t * 6) % 1)))
    if name == "loops":
        lo, hi = min(p[0] for p in out), max(p[0] for p in out)
        out = [((p[0] - lo) / (hi - lo), p[1]) for p in out]
    return out


def _guides(pen, x, w, yb, cap, d):
    pen.line(x, yb - cap, x + w, yb - cap, .7, GUIDE)
    pen.line(x, yb - cap * .55, x + w, yb - cap * .55, .6, GUIDE, dash=[[3, 3]])
    pen.line(x, yb, x + w, yb, .9, GUIDE)


def draw_trace(pen, x, y, w, h, data, d, solution=False):
    ink, acc, acc2, tint = Z._c(d)
    b, mode, items = d["body_size"], data["mode"], data["items"]
    text = {"letters": "Trace each letter with your finger first, then with a pencil.",
            "words": "Trace each word, then write it again on the line.",
            "numbers": "Trace each number, then write your own.",
            "lines": "Start at the dot and follow the dashed line to the star.",
            "shapes": "Trace each shape. Start at the dot!"}[mode]
    y = instr(pen, x, y, w, text, d)
    h -= (b * 2.4)
    if mode in ("letters", "words", "numbers"):
        per = 2 if mode == "words" else 3
        rows = len(items) * per
        rh = min(h / rows, b * 6.4)
        y += (h - rh * rows) / 2
        cap = rh * .5
        fs = cap / .72
        r = 0
        for it in items:
            font = "body"
            tw = pen.width(it, font, fs)
            cell = tw + fs * (.55 if mode != "words" else .9)
            cells = max(1, int(w // cell))
            for k in range(per):
                yb = y + r * rh + rh * .74
                _guides(pen, x, w, yb, cap, d)
                if k < per - 1:
                    for c in range(cells):
                        pen.text(x + c * cell + (cell - tw) / 2, yb, it, font, fs, ink if (c == 0 and k == 0) else FADED)
                r += 1
        return
    if mode == "lines":
        rows = 6
        rh = h / rows
        for r in range(rows):
            name = items[r % len(items)]
            cy, amp = y + (r + .5) * rh, rh * .3
            path = trace_path(name)
            pts = [(x + w * .06 + u * w * .86, cy + v * amp) for u, v in path]
            dashed(pen, pts, 6, 5, 2, acc2)
            pen.circle(pts[0][0], pts[0][1], 4.5, fill=acc)
            ex, ey = pts[-1]
            pen.poly(shape_pts("star", ex, ey, 8), fill=acc)
        return
    rows, cols = 3, 2
    cw, ch = w / cols, h / rows
    for i, name in enumerate(items[:6]):
        cx, cy = x + (i % cols + .5) * cw, y + (i // cols + .5) * ch
        rad = min(cw, ch) * .34
        pts = shape_pts(name, cx, cy, rad)
        dashed(pen, pts + [pts[0]], 6, 5, 2.2, ink)
        pen.circle(pts[0][0], pts[0][1], 4.5, fill=acc)


# ======================= counting =======================
def draw_count(pen, x, y, w, h, data, d, solution=False):
    ink, acc, acc2, tint = Z._c(d)
    b = d["body_size"]
    y = instr(pen, x, y, w, "Count each kind of shape and write the number in the box.", d, solution)
    h -= (b * 2.4 if not solution else 0)
    g = len(data["groups"])
    row_h = min(b * 4, h * .12) if not solution else 0
    bw = w
    bh = min(h - row_h * g - b, bw * data["aspect"])
    pen.rect(x, y, bw, bh, stroke=acc, fill=tint if solution else None, lw=1.6, r=12)
    for it in data["items"]:
        draw_shape(pen, it["shape"], x + it["x"] * bw, y + it["y"] * bw, it["r"] * bw,
                   fill=shape_color(d, it["shape"]), turn=it.get("turn", 0))
    if solution:
        return
    yy = y + bh + b * 1.2
    for gr in data["groups"]:
        ic = row_h * .34
        draw_shape(pen, gr["shape"], x + w * .22, yy + row_h * .42, ic, fill=shape_color(d, gr["shape"]))
        pen.text(x + w * .22 + ic * 1.8, yy + row_h * .42 + b * .4, "How many?", "body", b * 1.15, ink)
        pen.rect(x + w * .68, yy + row_h * .08, w * .22, row_h * .72, stroke=acc, lw=1.6, r=8)
        yy += row_h


# ======================= odd one out =======================
def draw_odd(pen, x, y, w, h, data, d, solution=False):
    ink, acc, acc2, tint = Z._c(d)
    b = d["body_size"]
    y = instr(pen, x, y, w, "Circle the one that is different.", d, solution)
    h -= (b * .8 if not solution else 0)
    n = len(data["rows"])
    rh = min((h - (b * .8 if not solution else 0)) / n, b * 7.5)
    y += ((h - rh * n) / 2 if not solution else 0)
    per = len(data["rows"][0]["items"])
    left = x + b * 2.6
    slot = (x + w - left) / per
    r0 = min(rh * .34, slot * .36)
    colors = pal(d)
    for i, row in enumerate(data["rows"]):
        cy = y + (i + .5) * rh
        Z.badge(pen, x + b * 1.1, cy, b * .9, str(i + 1), d, "circle")
        for j, it in enumerate(row["items"]):
            cx = left + (j + .5) * slot
            draw_shape(pen, it["shape"], cx, cy, r0 * it["size"], fill=colors[row["color"] % 4], turn=it["turn"])
            if solution and j == row["odd"]:
                pen.circle(cx, cy, r0 * 1.35, stroke=acc2, lw=2.4)
        if i < n - 1 and not solution:
            pen.line(x, y + (i + 1) * rh, x + w, y + (i + 1) * rh, .6, "#BBBBBB", dash=[[1, 3]])


# ======================= patterns =======================
def draw_pattern(pen, x, y, w, h, data, d, solution=False):
    ink, acc, acc2, tint = Z._c(d)
    b = d["body_size"]
    y = instr(pen, x, y, w, "What comes next? Circle the right answer.", d, solution)
    h -= (b * .8 if not solution else 0)
    rows = data["rows"]
    n = len(rows)
    rh = min(h / n, b * 8.5)
    y += (h - rh * n) / 2 if not solution else 0
    colors_of = lambda s: shape_color(d, s)
    for i, row in enumerate(rows):
        top = y + i * rh
        seq = row["seq"]
        cells = len(seq) + 1
        side = min(w * .92 / cells, rh * .36)
        sx = x + (w - side * cells) / 2
        cy = top + rh * .3
        for k, s in enumerate(seq):
            draw_shape(pen, s, sx + (k + .5) * side, cy, side * .38, fill=colors_of(s))
        qx = sx + (len(seq) + .5) * side
        if solution:
            ans = row["choices"][row["answer"]]
            draw_shape(pen, ans, qx, cy, side * .38, fill=colors_of(ans))
            pen.circle(qx, cy, side * .5, stroke=acc2, lw=2)
        else:
            pen.rect(qx - side * .42, cy - side * .42, side * .84, side * .84, stroke=acc, lw=1.6, r=5, dash=[[3, 3]])
            pen.text(qx, cy + side * .2, "?", "bold", side * .6, acc, "c")
        cy2 = top + rh * .74
        slot = min(w * .26, side * 2.6)
        cx0 = x + w / 2 - slot * 1.5
        for k, s in enumerate(row["choices"]):
            cx = cx0 + (k + .5) * slot
            pen.rect(cx - slot * .42, cy2 - side * .5, slot * .84, side, stroke=acc2 if not (solution and k == row["answer"]) else acc,
                     fill=tint if solution and k == row["answer"] else None, lw=1.2 if not solution else 2, r=7)
            draw_shape(pen, s, cx + slot * .12, cy2, side * .3, fill=colors_of(s))
            pen.text(cx - slot * .26, cy2 + b * .38, "ABC"[k], "bold", b * 1.05, acc)
        if i < n - 1 and not solution:
            pen.line(x, top + rh, x + w, top + rh, .6, "#BBBBBB", dash=[[1, 3]])


# ======================= matching =======================
def _dot_group(pen, cx, cy, count, size, color):
    cols = max(1, math.ceil(count / 2)) if count > 3 else count
    rows = math.ceil(count / cols)
    gap = size
    k = 0
    for r in range(rows):
        inrow = min(cols, count - k)
        for c in range(inrow):
            pen.circle(cx + (c - (inrow - 1) / 2) * gap, cy + (r - (rows - 1) / 2) * gap, size * .36, fill=color)
            k += 1


def draw_match(pen, x, y, w, h, data, d, solution=False):
    ink, acc, acc2, tint = Z._c(d)
    b = d["body_size"]
    count = data["mode"] == "count"
    y = instr(pen, x, y, w, "Draw a line to match each picture with its pair." if not count else
              "Count the dots and draw a line to the right number.", d, solution)
    h -= (b * .8 if not solution else 0)
    n = len(data["left"])
    rh = min(h / n, b * 6.2)
    y += (h - rh * n) / 2 if not solution else 0
    bw = min(w * .3, rh * 1.9)
    lx, rx = x + w * .08, x + w - w * .08 - bw
    cols = pal(d)
    pts_l, pts_r = [], []
    for i in range(n):
        cy = y + (i + .5) * rh
        bh = rh * .82
        # left card
        pen.rect(lx, cy - bh / 2, bw, bh, stroke=acc, lw=1.4, r=8)
        v = data["left"][i]
        if count:
            _dot_group(pen, lx + bw / 2, cy, v, min(bh * .26, bw * .13), acc)
        else:
            draw_shape(pen, v, lx + bw / 2, cy, bh * .32, fill=shape_color(d, v))
        pen.circle(lx + bw, cy, 4, fill=acc)
        pts_l.append((lx + bw, cy))
        # right card
        j = data["right"][i]
        pen.rect(rx, cy - bh / 2, bw, bh, stroke=acc2, lw=1.4, r=8)
        if count:
            fs = bh * .6
            pen.text(rx + bw / 2, cy + fs * .36, str(j), "display", fs, ink, "c")
        else:
            draw_shape(pen, j, rx + bw / 2, cy, bh * .32, stroke=shape_color(d, j), lw=2.4)
        pen.circle(rx, cy, 4, fill=acc2)
        pts_r.append((rx, cy))
    if solution:
        for i, a in enumerate(data["answer"]):
            pen.line(pts_l[i][0], pts_l[i][1], pts_r[a][0], pts_r[a][1], 2, acc, alpha=.9)


# ======================= dispatch =======================
DRAW = {"dots": draw_dots, "trace": draw_trace, "count": draw_count, "odd": draw_odd, "pattern": draw_pattern,
        "match": draw_match}


def draw(kind, pen, x, y, w, h, data, d, large=False):
    DRAW[kind](pen, x, y, w, h, data, d)


def draw_solution(kind, pen, x, y, w, h, data, d):
    ds = dict(d, body_size=d["body_size"] * .6)
    if kind == "count":
        ink, acc, acc2, tint = Z._c(d)
        b = d["body_size"] * .95
        rh = min(h / (len(data["groups"]) + .5), b * 2.6)
        for i, g in enumerate(data["groups"]):
            cy = y + (i + .6) * rh
            draw_shape(pen, g["shape"], x + w * .3, cy, rh * .34, fill=shape_color(d, g["shape"]))
            pen.text(x + w * .3 + rh * .7, cy + b * .38, "= %d" % g["count"], "bold", b * 1.1, ink)
        return
    DRAW[kind](pen, x, y, w, h, data, ds, solution=True)
    if kind == "dots":
        pen.text(x + w / 2, y + h - 2, data["shape"].title(), "italic", ds["body_size"] * 1.1, d["ink"], "c")


def howto_secs(kinds, s):
    """(heading, text) sections for the 'How to Solve' page of an activity book."""
    out = []
    if "dots" in kinds:
        out.append(("Dot-to-Dot", "Start at the dot marked 1 and draw a line to 2, then 3, and keep going in order. "
                                   "When you reach the last number, join it back to the start, then color your picture."))
    if "trace" in kinds:
        out.append(("Tracing", "Follow the faded letters, numbers and dashed lines with a pencil. Start where the dot is. "
                               "Take your time: neat and slow is better than fast."))
    if "count" in kinds:
        out.append(("Counting", "Touch each shape as you count it so you don't miss one. Write how many you found "
                                "in the box."))
    if "odd" in kinds:
        out.append(("Odd One Out", "Look at the pictures in each row. All of them match except one. Circle the one that "
                                   "is different."))
    if "pattern" in kinds:
        out.append(("Patterns", "Say the pictures out loud and listen for the pattern. Then pick the picture, A, B or C, "
                                "that comes next."))
    if "match" in kinds:
        out.append(("Matching", "Use a pencil to draw a line from each picture on the left to its pair on the right."))
    return out


# ======================= coloring-book pages =======================
def framed_art(pen, d, st, f, rel, x, y, W, H, title):
    ink, acc, acc2, tint = Z._c(d)
    if st == "rounded":
        pen.rect(x + 2, y + 2, W - 4, H - 4, stroke=acc, lw=3, r=18)
        Z.art_or_placeholder(pen, f, rel, x + 12, y + 12, W - 24, H - 24, title)
    elif st == "thick":
        Z.art_or_placeholder(pen, f, rel, x + 9, y + 9, W - 18, H - 18, title)
        pen.rect(x + 3, y + 3, W - 6, H - 6, stroke=acc, lw=6)
    elif st == "inset":
        pen.rect(x, y, W, H, stroke=acc, lw=1.2)
        pen.rect(x + 5, y + 5, W - 10, H - 10, stroke=acc, lw=.5)
        Z.art_or_placeholder(pen, f, rel, x + 12, y + 12, W - 24, H - 24, title)
    elif st == "polaroid":
        pen.rect(x + 1, y + 1, W - 2, H - 2, stroke="#C8C8C8", lw=.8)
        Z.art_or_placeholder(pen, f, rel, x + 12, y + 12, W - 24, H - 24, title)
    else:
        Z.art_or_placeholder(pen, f, rel, x, y, W, H, title)


def color_art_page(pen, W, H, u, d, s):
    blk = u["blocks"][0]
    ink, acc, acc2, tint = Z._c(d)
    b = d["body_size"]
    show_title = s.get("color_titles", True)
    cap = blk.get("caption") if s.get("color_captions") else ""
    foot = (b * 2.3 if show_title else 0) + (b * 1.9 if cap else 0)
    st = Z._pz(d)["art_frame"]
    framed_art(pen, d, st, blk.get("file"), blk.get("rel"), 0, 0, W, H - foot, u["title"])
    yy = H - foot
    if show_title:
        ts = pen.fit(u["title"], "display", b * 1.5, W * .9)
        pen.text(W / 2, yy + b * 1.7, u["title"], "display", ts, acc, "c")
        yy += b * 2.3
    if cap:
        cs = pen.fit(cap, "italic", b * 1.05, W * .92)
        pen.text(W / 2, yy + b * 1.1, cap, "italic", cs, ink, "c")


def belongs_page(pen, W, H, u, d, s):
    ink, acc, acc2, tint = Z._c(d)
    x, y, w, bottom = Z._content(pen, W, H, d)
    b = d["body_size"]
    y = Z.header(pen, x, y, w, "This Book Belongs To", None, "", d) + b * 2
    pen.line(x + w * .1, y + b * 3, x + w * .9, y + b * 3, 2, acc, dash=[[1, 5]])
    pen.text(x + w / 2, y + b * 4.8, "my name", "italic", b * .9, acc2, "c")
    y += b * 7.5
    tips = [("Coloring tips", "Use crayons, colored pencils or markers. If you use markers or paint, slip a piece of "
                              "card behind the page so the color can't reach the next picture."),
            ("Be brave", "There is no wrong color. A purple sky or a green dog is perfectly fine."),
            ("For grown-ups", "Each picture has a blank page behind it so markers won't bleed through. Tear out the "
                              "pages you love and put them on the fridge.")]
    if not s.get("color_blank_back", True):
        tips[2] = ("For grown-ups", "Place a sheet of card behind the page while your child colors, and tear out the "
                                    "pages you love to put on the fridge.")
    fs = b * (1.2 if d.get("mood") == "kids" else 1.05)
    for t, body in tips:
        pen.text(x, y + fs * 1.1, t.upper(), "bold", fs * .9, acc)
        pen.rect(x, y + fs * 1.45, 28, 2.2, fill=acc2)
        y = pen.para(x, y + fs * 2.0, body, "body", fs, w, ink, 1.45) + fs * 1.3

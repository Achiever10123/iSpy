"""Kids' activity pages built and checked in code (no AI, no images needed): dot-to-dot, tracing, counting,
odd one out, patterns and matching. Every generator returns plain data; verify() re-checks it at build time."""
import math

KINDS = {"dots": "Dot-to-dot", "trace": "Tracing", "count": "Counting", "odd": "Odd one out",
         "pattern": "Patterns", "match": "Matching"}
SINGULAR = {"dots": "Dot-to-Dot", "trace": "Tracing", "count": "Counting", "odd": "Odd One Out",
            "pattern": "Pattern", "match": "Matching"}
HAS_SOLUTION = {"dots": True, "trace": False, "count": True, "odd": True, "pattern": True, "match": True}

SHAPES = ["circle", "square", "triangle", "star", "heart", "diamond", "hexagon"]
TURN_SHAPES = ["triangle", "star", "heart"]  # shapes whose upside-down version looks different


# ======================= dot-to-dot =======================
def _heart(n=16):
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n + math.pi  # start at the top dip... rotated so dot 1 is the top-left lobe
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((.5 + x / 34.0, .46 - y / 34.0))
    return pts


def _star():
    return [(.5 + (.5 if i % 2 == 0 else .2) * math.cos(math.radians(-90 + 36 * i)),
             .53 + (.5 if i % 2 == 0 else .2) * math.sin(math.radians(-90 + 36 * i))) for i in range(10)]


DOT_SHAPES = {
    "star": _star(),
    "heart": _heart(),
    "house": [(.5, .02), (.98, .45), (.82, .45), (.82, .98), (.58, .98), (.58, .64), (.42, .64), (.42, .98),
              (.18, .98), (.18, .45), (.02, .45)],
    "Christmas tree": [(.5, .02), (.72, .3), (.62, .3), (.88, .62), (.66, .62), (.96, .9), (.56, .9), (.56, .99),
                       (.44, .99), (.44, .9), (.04, .9), (.34, .62), (.12, .62), (.38, .3), (.28, .3)],
    "crown": [(.02, .85), (.02, .25), (.25, .5), (.5, .1), (.75, .5), (.98, .25), (.98, .85)],
    "fish": [(.02, .5), (.25, .25), (.5, .15), (.72, .28), (.82, .45), (.98, .2), (.98, .8), (.82, .55), (.72, .72),
             (.5, .85), (.25, .75)],
    "sailboat": [(.5, .02), (.9, .62), (.56, .62), (.56, .72), (.98, .72), (.8, .96), (.2, .96), (.02, .72), (.44, .72),
                 (.44, .62), (.1, .62)],
    "rocket": [(.5, .02), (.66, .22), (.66, .66), (.9, .84), (.9, .98), (.62, .9), (.54, .98), (.46, .98), (.38, .9),
               (.1, .98), (.1, .84), (.34, .66), (.34, .22)],
    "butterfly": [(.5, .3), (.7, .05), (.95, .1), (.98, .4), (.8, .55), (.97, .75), (.8, .95), (.6, .8), (.5, .62),
                  (.4, .8), (.2, .95), (.03, .75), (.2, .55), (.02, .4), (.05, .1), (.3, .05)],
    "gem": [(.25, .02), (.75, .02), (.98, .35), (.5, .98), (.02, .35)],
    "bell": [(.5, .02), (.62, .08), (.7, .25), (.72, .55), (.92, .78), (.98, .88), (.6, .88), (.56, .98), (.44, .98),
             (.4, .88), (.02, .88), (.08, .78), (.28, .55), (.3, .25), (.38, .08)],
    "ice cream": [(.5, .02), (.72, .12), (.85, .3), (.8, .45), (.5, .98), (.2, .45), (.15, .3), (.28, .12)],
}
DOT_TARGET = {"easy": 13, "medium": 26, "hard": 42}


def _area(pts):
    return sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts))) / 2


def _seg_x(a, b, c, d):
    """Do segments ab and cd properly cross?"""
    def o(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) < 1e-12 else (1 if v > 0 else -1)
    return o(a, b, c) != o(a, b, d) and o(c, d, a) != o(c, d, b) and 0 not in (o(a, b, c), o(a, b, d), o(c, d, a), o(c, d, b))


def _simple(pts):
    n = len(pts)
    for i in range(n):
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or (i + 1) % n == j:
                continue
            if _seg_x(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]):
                return False
    return True


def make_dots(level, rng, used=()):
    names = [k for k in DOT_SHAPES if k not in used] or list(DOT_SHAPES)
    name = rng.choice(names)
    pts = [list(p) for p in DOT_SHAPES[name]]
    if _area(pts) < 0:
        pts.reverse()
    target = min(60, max(len(pts), DOT_TARGET[level]))
    while len(pts) < target:  # split the longest edge: keeps the outline unchanged and simple
        i = max(range(len(pts)), key=lambda k: math.dist(pts[k], pts[(k + 1) % len(pts)]))
        a, b = pts[i], pts[(i + 1) % len(pts)]
        pts.insert(i + 1, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2])
    return {"shape": name, "pts": [[round(x, 4), round(y, 4)] for x, y in pts], "n": len(pts), "level": level}


def verify_dots(p):
    pts = p["pts"]
    if len(pts) != p["n"] or len(pts) < 5 or p["shape"] not in DOT_SHAPES:
        return False
    if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in pts):
        return False
    if min(math.dist(pts[i], pts[j]) for i in range(len(pts)) for j in range(i + 1, len(pts))) < .03:
        return False
    return _simple(pts)


# ======================= tracing =======================
TRACE_LINES = ["zigzag", "wave", "steps", "loops", "arches", "spikes"]
TRACE_SHAPES = ["circle", "square", "triangle", "star", "heart", "diamond"]
TRACE_WORDS = ["cat", "sun", "dog", "hat", "bus", "pig", "red", "map", "fox", "cup", "bed", "bug", "net", "pen",
               "jam", "van", "zip", "log", "box", "web"]
TRACE_CYCLE = ["letters", "numbers", "lines", "shapes"]


def make_trace(level, rng, idx=0):
    mode, sub = TRACE_CYCLE[idx % 4], idx // 4
    if mode == "letters":
        if level == "hard":
            start = (sub * 3) % len(TRACE_WORDS)
            return {"mode": "words", "items": [TRACE_WORDS[(start + i) % len(TRACE_WORDS)] for i in range(3)], "level": level}
        start = (sub * 3) % 26
        letters = [chr(65 + (start + i) % 26) for i in range(3)]
        return {"mode": "letters", "items": [(c + c.lower()) if level == "medium" else c for c in letters], "level": level}
    if mode == "numbers":
        start = (sub * 4) % 20 + 1
        return {"mode": "numbers", "items": [str(start + i) for i in range(4) if start + i <= 20] or ["1", "2", "3", "4"],
                "level": level}
    if mode == "lines":
        start = (sub * 4) % len(TRACE_LINES)
        return {"mode": "lines", "items": [TRACE_LINES[(start + i) % len(TRACE_LINES)] for i in range(4)], "level": level}
    return {"mode": "shapes", "items": list(TRACE_SHAPES), "level": level}


def verify_trace(p):
    return p.get("mode") in ("letters", "words", "numbers", "lines", "shapes") and bool(p.get("items"))


# ======================= counting =======================
COUNT_LV = {"easy": (2, 5, .06), "medium": (3, 8, .05), "hard": (4, 12, .042)}  # groups, biggest count, radius
COUNT_ASPECT = .72


def make_count(level, rng):
    g, mx, r = COUNT_LV[level]
    shapes = rng.sample(SHAPES, g)
    counts = rng.sample(range(1, mx + 1), g)
    todo = [(s, c) for s, c in zip(shapes, counts) for _ in range(c)]
    rng.shuffle(todo)
    for shrink in (1, .9, .8, .7, .6):
        rad, placed = r * shrink, []
        ok = True
        for s, _ in todo:
            for _ in range(400):
                x, y = rng.uniform(rad * 1.3, 1 - rad * 1.3), rng.uniform(rad * 1.3, COUNT_ASPECT - rad * 1.3)
                if all(math.hypot(x - q["x"], y - q["y"]) >= rad * 2.5 for q in placed):
                    placed.append({"shape": s, "x": round(x, 4), "y": round(y, 4), "r": rad,
                                   "turn": rng.choice([0, 0, 180]) if s in TURN_SHAPES else 0})
                    break
            else:
                ok = False
                break
        if ok:
            return {"groups": [{"shape": s, "count": c} for s, c in zip(shapes, counts)], "items": placed,
                    "aspect": COUNT_ASPECT, "level": level}
    raise ValueError("could not place the counting objects")


def verify_count(p):
    items = p["items"]
    for g in p["groups"]:
        if sum(1 for it in items if it["shape"] == g["shape"]) != g["count"]:
            return False
    if len(items) != sum(g["count"] for g in p["groups"]):
        return False
    if len({g["count"] for g in p["groups"]}) != len(p["groups"]):
        return False
    return all(math.hypot(a["x"] - b["x"], a["y"] - b["y"]) >= 1.9 * max(a["r"], b["r"])
               for i, a in enumerate(items) for b in items[i + 1:])


# ======================= odd one out =======================
ODD_LV = {"easy": (4, 4, "shape"), "medium": (5, 4, "size"), "hard": (5, 5, "turn")}  # rows, items per row, difference


def _odd_item(shape, size=1.0, turn=0):
    return {"shape": shape, "size": size, "turn": turn}


def make_odd(level, rng):
    rows_n, per, attr = ODD_LV[level]
    rows = []
    for _ in range(rows_n):
        if attr == "shape":
            base, other = rng.sample(SHAPES, 2)
            same, odd = _odd_item(base), _odd_item(other)
        elif attr == "size":
            base = rng.choice(SHAPES)
            same, odd = _odd_item(base), _odd_item(base, .6)
        else:
            base = rng.choice(TURN_SHAPES)
            same, odd = _odd_item(base), _odd_item(base, 1.0, 180)
        at = rng.randrange(per)
        rows.append({"items": [dict(odd) if i == at else dict(same) for i in range(per)], "odd": at,
                     "color": rng.randrange(4)})
    return {"rows": rows, "diff": attr, "level": level}


def verify_odd(p):
    for row in p["rows"]:
        keys = [(it["shape"], it["size"], it["turn"]) for it in row["items"]]
        odd = [i for i, k in enumerate(keys) if keys.count(k) == 1]
        if len(keys) < 3 or odd != [row["odd"]]:
            return False
        if len(set(keys)) != 2:
            return False
    return True


# ======================= patterns =======================
PAT_LV = {"easy": ["AB", "AAB", "ABB", "AB"], "medium": ["ABC", "AABB", "AAB", "ABB", "ABC"],
          "hard": ["ABCD", "AABC", "ABAC", "ABCB", "ABBC"]}


def _next_by_period(seq):
    for p in range(1, len(seq) // 2 + 1):
        if all(seq[i] == seq[i + p] for i in range(len(seq) - p)):
            return p, seq[len(seq) % p]
    return None, None


def make_pattern(level, rng):
    rows = []
    for pat in PAT_LV[level]:
        letters = sorted(set(pat))
        shp = dict(zip(letters, rng.sample(SHAPES, len(letters))))
        n = 2 * len(pat) + (1 if len(pat) <= 2 else 0)
        seq = [shp[(pat * 4)[i]] for i in range(n)]
        _, nxt = _next_by_period(seq)
        pool = [s for s in SHAPES if s != nxt]
        wrong = rng.sample([s for s in dict.fromkeys(seq) if s != nxt] + [x for x in pool if x not in seq], 2)
        wrong = list(dict.fromkeys(wrong))
        while len(wrong) < 2:
            wrong.append(rng.choice([s for s in pool if s not in wrong]))
        choices = [nxt] + wrong[:2]
        rng.shuffle(choices)
        rows.append({"seq": seq, "choices": choices, "answer": choices.index(nxt), "pattern": pat})
    return {"rows": rows, "level": level}


def verify_pattern(p):
    for r in p["rows"]:
        per, nxt = _next_by_period(r["seq"])
        if per is None or per != len(r["pattern"]):
            return False
        if len(set(r["choices"])) != 3 or r["choices"].count(nxt) != 1 or r["choices"][r["answer"]] != nxt:
            return False
    return True


# ======================= matching =======================
MATCH_N = {"easy": 4, "medium": 5, "hard": 6}


def make_match(level, rng):
    n = MATCH_N[level]
    mode = rng.choice(["count", "shape"])
    if mode == "count":
        left = rng.sample(range(1, 7 if level == "easy" else 11), n)
        right = sorted(left)
        rng.shuffle(right)
    else:
        left = rng.sample(SHAPES, n)
        right = left[:]
        rng.shuffle(right)
    return {"mode": mode, "left": left, "right": right, "answer": [right.index(v) for v in left], "level": level}


def verify_match(p):
    L, R, A = p["left"], p["right"], p["answer"]
    return (len(L) == len(R) == len(A) and len(set(L)) == len(L) and len(set(R)) == len(R)
            and sorted(A) == list(range(len(L))) and all(R[A[i]] == L[i] for i in range(len(L))))


# ======================= entry points =======================
def make(kind, level, rng, idx=0, used=()):
    if kind == "dots":
        return make_dots(level, rng, used)
    if kind == "trace":
        return make_trace(level, rng, idx)
    return {"count": make_count, "odd": make_odd, "pattern": make_pattern, "match": make_match}[kind](level, rng)


def verify(kind, data):
    try:
        return {"dots": verify_dots, "trace": verify_trace, "count": verify_count, "odd": verify_odd,
                "pattern": verify_pattern, "match": verify_match}[kind](data)
    except Exception:
        return False

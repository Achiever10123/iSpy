"""Puzzle generators. Every puzzle is checked in code before it is saved, and again at build time:
word search (every word appears exactly once), sudoku (exactly one solution, rated by the techniques
it needs), mazes (perfect maze: exactly one path), logic grids (the clues allow exactly one answer)."""
import itertools
import random
import re
import unicodedata

KINDS = {"wordsearch": "Word search", "sudoku": "Sudoku", "maze": "Mazes", "logic": "Logic grids"}
SINGULAR = {"wordsearch": "Word Search", "sudoku": "Sudoku", "maze": "Maze", "logic": "Logic Puzzle"}
LEVELS = ("easy", "medium", "hard")


# ======================= word search =======================
WS_SIZE = {False: {"easy": (11, 10), "medium": (13, 15), "hard": (15, 20)},
           True: {"easy": (10, 8), "medium": (12, 12), "hard": (13, 15)}}
ALL8 = [(0, 1), (1, 0), (1, 1), (-1, 1), (0, -1), (-1, 0), (-1, -1), (1, -1)]
WS_DIRS = {"easy": [(0, 1), (1, 0)], "medium": [(0, 1), (1, 0), (1, 1), (-1, 1)], "hard": ALL8}
WS_DIR_TEXT = {"easy": "across and down", "medium": "across, down and diagonally",
               "hard": "in every direction, including backwards and diagonally"}


def ws_size(level, large=False):
    return WS_SIZE[bool(large)][level]


def _ascii(w):
    return unicodedata.normalize("NFKD", str(w)).encode("ascii", "ignore").decode()


def ws_words(words, n):
    """Usable (shown, KEY) pairs: 3..n letters, no duplicates, no palindromes, and no word hidden
    inside another (forwards or backwards), because those would be findable twice."""
    out = []
    for w in words:
        show = re.sub(r"\s+", " ", _ascii(w)).strip(" .,-")
        k = re.sub(r"[^A-Z]", "", show.upper())
        if 3 <= len(k) <= n and k != k[::-1] and k not in {x for _, x in out}:
            out.append((show, k))
    return [(s, k) for s, k in out if not any(k != k2 and (k in k2 or k[::-1] in k2) for _, k2 in out)]


def _count(grid, key):
    n, L, hits = len(grid), len(key), 0
    for r in range(n):
        for c in range(n):
            if grid[r][c] != key[0]:
                continue
            for dr, dc in ALL8:
                er, ec = r + dr * (L - 1), c + dc * (L - 1)
                if 0 <= er < n and 0 <= ec < n and all(grid[r + dr * i][c + dc * i] == key[i] for i in range(L)):
                    hits += 1
    return hits


def make_wordsearch(words, level, large=False, rng=None):
    rng = rng or random.Random()
    n, want = ws_size(level, large)
    cands = ws_words(words, n)
    need = max(6, int(want * .8))
    if len(cands) < need:
        raise ValueError("only %d usable words (need %d)" % (len(cands), need))
    dirs = WS_DIRS[level]
    for attempt in range(40):
        chosen = cands[:want] if attempt < 15 else rng.sample(cands, min(want, len(cands)))
        grid, placed = [[""] * n for _ in range(n)], []
        for show, k in sorted(chosen, key=lambda t: -len(t[1])):
            L = len(k)
            spots = [(r, c, dr, dc) for dr, dc in dirs for r in range(n) for c in range(n)
                     if 0 <= r + dr * (L - 1) < n and 0 <= c + dc * (L - 1) < n]
            rng.shuffle(spots)
            for r, c, dr, dc in spots:
                if all(grid[r + dr * i][c + dc * i] in ("", k[i]) for i in range(L)):
                    for i in range(L):
                        grid[r + dr * i][c + dc * i] = k[i]
                    placed.append({"show": show, "key": k, "r": r, "c": c, "dr": dr, "dc": dc})
                    break
        if len(placed) < need:
            continue
        pool = "".join(w["key"] for w in placed) + "ABCDEFGHIKLMNOPRSTUWY"
        for _ in range(20):
            g = [[ch or rng.choice(pool) for ch in row] for row in grid]
            if all(_count(g, w["key"]) == 1 for w in placed):
                return {"n": n, "grid": ["".join(r) for r in g], "words": placed, "level": level}
    raise ValueError("could not build a clean grid from these words")


def verify_wordsearch(p):
    g = p["grid"]
    if len(g) != p["n"] or any(len(r) != p["n"] for r in g):
        return False
    for w in p["words"]:
        k, L = w["key"], len(w["key"])
        if "".join(g[w["r"] + w["dr"] * i][w["c"] + w["dc"] * i] for i in range(L)) != k or _count(g, k) != 1:
            return False
    return True


# ======================= sudoku =======================
UNITS = ([[r * 9 + c for c in range(9)] for r in range(9)] + [[r * 9 + c for r in range(9)] for c in range(9)]
         + [[(br + a) * 9 + bc + b for a in range(3) for b in range(3)] for br in (0, 3, 6) for bc in (0, 3, 6)])
SD_TARGET = {"easy": (36, 40), "medium": (30, 34), "hard": (25, 29)}


def sd_solve(grid, limit=2, rng=None):
    """Count solutions (stops at limit). Returns (count, first solution)."""
    g = list(grid)
    R, C, B = [0] * 9, [0] * 9, [0] * 9
    for i, v in enumerate(g):
        if v:
            r, c = divmod(i, 9)
            b, m = r // 3 * 3 + c // 3, 1 << v
            if (R[r] | C[c] | B[b]) & m:
                return 0, None
            R[r] |= m; C[c] |= m; B[b] |= m
    res = [0, None]

    def rec(rem):
        if not rem:
            res[0] += 1
            if res[1] is None:
                res[1] = g[:]
            return res[0] >= limit
        best, bm, bc = None, 0, 10
        for i in rem:
            r, c = divmod(i, 9)
            m = 0x3FE & ~(R[r] | C[c] | B[r // 3 * 3 + c // 3])
            k = bin(m).count("1")
            if k < bc:
                best, bm, bc = i, m, k
                if k <= 1:
                    break
        if bc == 0:
            return False
        rest = [i for i in rem if i != best]
        r, c = divmod(best, 9)
        b = r // 3 * 3 + c // 3
        ds = [v for v in range(1, 10) if bm >> v & 1]
        if rng:
            rng.shuffle(ds)
        for v in ds:
            m = 1 << v
            g[best] = v; R[r] |= m; C[c] |= m; B[b] |= m
            if rec(rest):
                return True
            g[best] = 0; R[r] ^= m; C[c] ^= m; B[b] ^= m
        return False

    rec([i for i in range(81) if not g[i]])
    return res[0], res[1]


def sd_by_logic(grid, hidden):
    """Can it be finished with naked singles (and hidden singles if hidden=True) alone?"""
    g = list(grid)
    while 0 in g:
        cand = {}
        for i in range(81):
            if not g[i]:
                r, c = divmod(i, 9)
                used = set(g[r * 9:r * 9 + 9]) | {g[j * 9 + c] for j in range(9)} | {
                    g[(r // 3 * 3 + a) * 9 + c // 3 * 3 + b] for a in range(3) for b in range(3)}
                cand[i] = [v for v in range(1, 10) if v not in used]
                if not cand[i]:
                    return False
        prog = False
        for i, cs in cand.items():
            if len(cs) == 1:
                g[i], prog = cs[0], True
        if not prog and hidden:
            for unit in UNITS:
                for v in range(1, 10):
                    spots = [i for i in unit if not g[i] and v in cand[i]]
                    if len(spots) == 1:
                        g[spots[0]], prog = v, True
                        break
                if prog:
                    break
        if not prog:
            return False
    return True


def make_sudoku(level, rng=None):
    rng = rng or random.Random()
    lo, hi = SD_TARGET[level]
    for _ in range(40):
        _, full = sd_solve([0] * 81, 1, rng)
        g, target = full[:], rng.randint(lo, hi)
        pairs = list(range(41))
        rng.shuffle(pairs)
        for i in pairs:  # remove in symmetric pairs, keeping exactly one solution
            j = 80 - i
            keep = (g[i], g[j])
            g[i] = g[j] = 0
            if sd_solve(g, 2)[0] != 1:
                g[i], g[j] = keep
            elif sum(1 for v in g if v) <= target:
                break
        clues = sum(1 for v in g if v)
        if clues > hi:
            continue
        if (level == "easy" and not sd_by_logic(g, False)) or (level == "medium" and not sd_by_logic(g, True)):
            continue
        return {"givens": "".join(map(str, g)), "solution": "".join(map(str, full)), "clues": clues, "level": level}
    raise ValueError("could not make a %s sudoku" % level)


def verify_sudoku(p):
    g = [int(ch) for ch in p["givens"]]
    n, sol = sd_solve(g, 2)
    return n == 1 and "".join(map(str, sol)) == p["solution"]


# ======================= mazes =======================
MZ_COLS = {False: {"easy": 10, "medium": 16, "hard": 24}, True: {"easy": 8, "medium": 12, "hard": 17}}
N, E, S, W = 1, 2, 4, 8
MOVE = {N: (-1, 0, S), E: (0, 1, W), S: (1, 0, N), W: (0, -1, E)}


def _maze_path(cells, cols, rows, start, end):
    prev, todo = {start: None}, [start]
    while todo:
        cur = todo.pop(0)
        r, c = divmod(cur, cols)
        for d, (dr, dc, _) in MOVE.items():
            nr, nc = r + dr, c + dc
            if cells[cur] & d and 0 <= nr < rows and 0 <= nc < cols and nr * cols + nc not in prev:
                prev[nr * cols + nc] = cur
                todo.append(nr * cols + nc)
    if end not in prev:
        return [], len(prev)
    path, cur = [], end
    while cur is not None:
        path.append(cur)
        cur = prev[cur]
    return path[::-1], len(prev)


def make_maze(level, large=False, aspect=.8, rng=None):
    rng = rng or random.Random()
    cols = MZ_COLS[bool(large)][level]
    rows = max(5, round(cols / max(.4, aspect)))
    cells = [0] * (cols * rows)
    start = 0 if level == "easy" else rng.randrange(cols)
    end = rows * cols - 1 if level == "easy" else (rows - 1) * cols + rng.randrange(cols)
    p_new = {"easy": .95, "medium": .75, "hard": .5}[level]  # growing tree: winding vs. branchy
    seen, active = {start}, [start]
    while active:
        idx = len(active) - 1 if rng.random() < p_new else rng.randrange(len(active))
        cur = active[idx]
        r, c = divmod(cur, cols)
        nb = [(d, (r + dr) * cols + c + dc, back) for d, (dr, dc, back) in MOVE.items()
              if 0 <= r + dr < rows and 0 <= c + dc < cols and (r + dr) * cols + c + dc not in seen]
        if not nb:
            active.pop(idx)
            continue
        d, nx, back = rng.choice(nb)
        cells[cur] |= d
        cells[nx] |= back
        seen.add(nx)
        active.append(nx)
    cells[start] |= N
    cells[end] |= S
    m = {"cols": cols, "rows": rows, "cells": cells, "start": start, "end": end, "level": level}
    m["path"] = _maze_path(cells, cols, rows, start, end)[0]
    return m


def verify_maze(m):
    cols, rows, cells = m["cols"], m["rows"], m["cells"]
    links = sum(1 for i, v in enumerate(cells) if v & E and i % cols < cols - 1) + \
        sum(1 for i, v in enumerate(cells) if v & S and i // cols < rows - 1)
    path, reached = _maze_path(cells, cols, rows, m["start"], m["end"])
    # a connected maze with exactly cells-1 passages is a tree: exactly one route between any two cells
    return links == cols * rows - 1 and reached == cols * rows and path == m["path"]


# ======================= logic grids =======================
LG_SIZE = {"easy": (3, 4), "medium": (4, 4), "hard": (4, 5)}


def lg_size(level):
    return LG_SIZE[level]


def _val(sol, c, a):
    return a if c == 0 else sol[c][a]


def _true(cl, sol, n):
    (c1, i1), (c2, i2) = cl[1], cl[2]
    a = next(x for x in range(n) if _val(sol, c1, x) == i1)
    v = _val(sol, c2, a)
    if cl[0] == "is":
        return v == i2
    if cl[0] == "not":
        return v != i2
    return v in (i2, cl[3][1])  # either


def lg_count(k, n, clues, limit=2):
    perms = list(itertools.permutations(range(n)))
    by = {c: [cl for cl in clues if max(cl[1][0], cl[2][0]) == c] for c in range(k)}
    sol, res = [tuple(range(n))] + [None] * (k - 1), [0, None]

    def rec(c):
        if c == k:
            res[0] += 1
            if res[1] is None:
                res[1] = [list(x) for x in sol]
            return res[0] >= limit
        for p in perms:
            sol[c] = p
            if all(_true(cl, sol, n) for cl in by[c]) and rec(c + 1):
                return True
        sol[c] = None
        return False

    rec(1)
    return res[0], res[1]


def make_logic(theme, level, rng=None):
    """theme: {intro, noun, cats: [{name, items, pos, neg}]} (cats[0] = the people / main things)."""
    rng = rng or random.Random()
    k, n = LG_SIZE[level]
    cats = theme["cats"][:k]
    w = {"is": {"easy": 3, "medium": 1.4, "hard": .5}[level], "not": 1.0,
         "either": {"easy": .5, "medium": 1.0, "hard": 1.5}[level]}
    for _ in range(12):
        sol = [list(range(n))] + [rng.sample(range(n), n) for _ in range(k - 1)]
        cand = []
        for c1 in range(k):
            for c2 in range(c1 + 1, k):
                for a in range(n):
                    i1, i2 = _val(sol, c1, a), _val(sol, c2, a)
                    cand.append(["is", [c1, i1], [c2, i2]])
                    for j in range(n):
                        if j != i2:
                            cand.append(["not", [c1, i1], [c2, j]])
                            pair = [[c2, i2], [c2, j]]
                            rng.shuffle(pair)
                            cand.append(["either", [c1, i1]] + pair)
        cand.sort(key=lambda cl: -rng.random() ** (1 / w[cl[0]]))
        clues = []
        for cl in cand:
            clues.append(cl)
            if lg_count(k, n, clues)[0] == 1:
                break
        for cl in rng.sample(clues, len(clues)):  # drop every clue that isn't needed
            trial = [x for x in clues if x is not cl]
            if lg_count(k, n, trial)[0] == 1:
                clues = trial
        cnt, found = lg_count(k, n, clues)
        if cnt != 1 or found != sol:
            continue
        rng.shuffle(clues)
        return {"k": k, "n": n, "cats": cats, "noun": theme.get("noun") or "person", "intro": theme.get("intro", ""),
                "clues": clues, "text": [clue_text(cl, cats, theme.get("noun") or "person") for cl in clues],
                "solution": sol, "level": level}
    raise ValueError("could not build a logic puzzle with one solution")


def clue_text(cl, cats, noun):
    def item(c, i):
        return cats[c]["items"][i]

    def say(c, i, key="pos"):
        return cats[c][key].replace("{x}", item(c, i))

    def subj(c, i):
        return item(0, i) if c == 0 else "the %s who %s" % (noun, say(c, i))

    (c1, i1), (c2, i2) = cl[1], cl[2]
    if cl[0] == "is":
        s = "%s %s" % (subj(c1, i1), say(c2, i2))
    elif cl[0] == "not":
        s = "%s %s" % (subj(c1, i1), say(c2, i2, "neg"))
    else:
        pre, _, post = cats[c2]["pos"].partition("{x}")
        if not post.strip():  # "lives in {x}" -> "lives in either Oslo or Lima"
            s = "%s %seither %s or %s" % (subj(c1, i1), pre, item(c2, i2), item(c2, cl[3][1]))
        else:
            s = "%s either %s or %s" % (subj(c1, i1), say(c2, i2), say(c2, cl[3][1]))
    return s[0].upper() + s[1:] + "."


def verify_logic(p):
    cnt, found = lg_count(p["k"], p["n"], p["clues"])
    return cnt == 1 and found == p["solution"]


def verify(ptype, data):
    try:
        return {"wordsearch": verify_wordsearch, "sudoku": verify_sudoku, "maze": verify_maze,
                "logic": verify_logic}[ptype](data)
    except Exception:
        return False


# ======================= kids' activity kinds (see actpuz.py) =======================
from . import actpuz as _A  # noqa: E402

ADULT_KINDS = ["wordsearch", "sudoku", "maze", "logic"]
KINDS.update(_A.KINDS)
SINGULAR.update(_A.SINGULAR)
HAS_SOLUTION = dict({k: True for k in ADULT_KINDS}, **_A.HAS_SOLUTION)
_verify_adult = verify


def verify(ptype, data):  # noqa: F811
    if ptype in _A.KINDS:
        return _A.verify(ptype, data)
    return _verify_adult(ptype, data)

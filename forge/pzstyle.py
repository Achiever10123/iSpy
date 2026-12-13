"""Interior 'look' for puzzle and I Spy pages. Each book gets a combination that differs from every
other book on at least MIN_DIFF of these features (on top of the fonts and colours from design.py)."""
import random
import time

OPTIONS = {
    "header": ["band", "tab", "centered_rule", "left_badge", "boxed_title", "underline_caps"],
    "frame": ["none", "thin", "rounded", "double", "corners"],
    "grid": ["classic", "rounded", "heavy_outer", "zebra", "soft_cells"],
    "badge": ["circle", "square", "hexagon", "ribbon", "pill"],
    "bank": ["columns", "checkbox", "pills", "boxed"],
    "letters": ["body", "bold", "display"],
    "spy_list": ["tiles", "checklist", "bubbles", "rows"],
    "art_frame": ["plain", "rounded", "thick", "polaroid", "inset"],
    "maze_marks": ["arrows", "labels", "stars"],
    "highlight": ["capsule", "outline", "strike"],
}
MIN_DIFF = 7
NAMES = {"band": "colour-band headers", "tab": "tab headers", "centered_rule": "centred headers",
         "left_badge": "badge headers", "boxed_title": "boxed headers", "underline_caps": "capitals headers"}


def distance(a, b):
    return sum(a.get(k) != b.get(k) for k in OPTIONS)


def pick(seed=None, others=()):
    """The candidate furthest from every other book's look (at least MIN_DIFF features apart)."""
    rng = random.Random(seed if seed is not None else time.time())
    others = [o for o in others if o]
    best, best_d = None, -1
    for _ in range(3000):
        cand = {k: rng.choice(v) for k, v in OPTIONS.items()}
        d = min((distance(cand, o) for o in others), default=len(OPTIONS))
        if d > best_d:
            best, best_d = cand, d
        if d >= MIN_DIFF + 1:
            break
    return best


def default():
    return pick(seed=0)


def describe(pz):
    if not pz:
        return ""
    return ("Puzzle & activity pages: %s, %s page frame, %s grids, %s number badges, %s word lists, "
            "%s I Spy lists, %s art frames" % (NAMES.get(pz["header"], pz["header"]), pz["frame"].replace("_", " "),
                                               pz["grid"].replace("_", " "), pz["badge"], pz["bank"],
                                               pz["spy_list"], pz["art_frame"]))

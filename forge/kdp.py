"""Amazon KDP paperback numbers: trim sizes and inside-margin (gutter) rules."""
TRIMS = {
    "5 x 8 in": (5, 8), "5.25 x 8 in": (5.25, 8), "5.5 x 8.5 in": (5.5, 8.5),
    "6 x 9 in": (6, 9), "7 x 10 in": (7, 10), "8 x 10 in": (8, 10),
    "8.25 x 11 in": (8.25, 11), "8.5 x 8.5 in": (8.5, 8.5), "8.5 x 11 in": (8.5, 11),
}
MIN_PAGES, MAX_PAGES = 24, 828


def gutter(pages):
    """Minimum inside margin KDP requires for a page count (no bleed)."""
    for limit, g in ((150, .375), (300, .5), (500, .625), (700, .75)):
        if pages <= limit:
            return g
    return .875


def geometry(trim, design, pages):
    w, h = TRIMS[trim]
    return {"W": w, "H": h, "inner": round(gutter(pages) + design["inner_extra"], 3),
            "outer": design["outer"], "top": design["top"], "bottom": design["bottom"]}

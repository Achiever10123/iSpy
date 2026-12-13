"""Open-licence Google fonts, downloaded once into ./fonts and registered for PDF output."""
from pathlib import Path

import requests
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping

FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"
BASE = "https://raw.githubusercontent.com/google/fonts/main/"

# body families: (regular, bold, italic), average character width (em), moods
BODY = {
    "Crimson Text": (("ofl/crimsontext/CrimsonText-Regular.ttf", "ofl/crimsontext/CrimsonText-Bold.ttf",
                      "ofl/crimsontext/CrimsonText-Italic.ttf"), .44, {"faith", "classic", "warm", "cozy"}),
    "Lato": (("ofl/lato/Lato-Regular.ttf", "ofl/lato/Lato-Bold.ttf", "ofl/lato/Lato-Italic.ttf"),
             .49, {"modern", "cozy", "warm"}),
    "PT Serif": (("ofl/ptserif/PT_Serif-Web-Regular.ttf", "ofl/ptserif/PT_Serif-Web-Bold.ttf",
                  "ofl/ptserif/PT_Serif-Web-Italic.ttf"), .5, {"modern", "classic", "warm"}),
    "Gentium Book Plus": (("ofl/gentiumbookplus/GentiumBookPlus-Regular.ttf",
                           "ofl/gentiumbookplus/GentiumBookPlus-Bold.ttf",
                           "ofl/gentiumbookplus/GentiumBookPlus-Italic.ttf"), .47, {"classic", "faith", "warm"}),
    "Andika": (("ofl/andika/Andika-Regular.ttf", "ofl/andika/Andika-Bold.ttf", "ofl/andika/Andika-Italic.ttf"),
               .5, {"kids"}),
    "Spectral": (("ofl/spectral/Spectral-Regular.ttf", "ofl/spectral/Spectral-Bold.ttf",
                  "ofl/spectral/Spectral-Italic.ttf"), .5, {"faith", "modern", "classic"}),
    "Cardo": (("ofl/cardo/Cardo-Regular.ttf", "ofl/cardo/Cardo-Bold.ttf", "ofl/cardo/Cardo-Italic.ttf"),
              .47, {"classic", "faith", "cozy"}),
    "Poppins": (("ofl/poppins/Poppins-Regular.ttf", "ofl/poppins/Poppins-Bold.ttf",
                 "ofl/poppins/Poppins-Italic.ttf"), .55, {"kids", "modern", "cozy"}),
    "PT Sans": (("ofl/ptsans/PT_Sans-Web-Regular.ttf", "ofl/ptsans/PT_Sans-Web-Bold.ttf",
                 "ofl/ptsans/PT_Sans-Web-Italic.ttf"), .47, {"modern", "kids", "warm"}),
}
# display (heading) fonts: file, moods, script (never set in capitals)
DISPLAY = {
    "Abril Fatface": ("ofl/abrilfatface/AbrilFatface-Regular.ttf", {"modern", "cozy", "classic"}, False),
    "Pacifico": ("ofl/pacifico/Pacifico-Regular.ttf", {"cozy", "kids"}, True),
    "Bebas Neue": ("ofl/bebasneue/BebasNeue-Regular.ttf", {"modern"}, False),
    "Amatic SC": ("ofl/amaticsc/AmaticSC-Bold.ttf", {"cozy", "kids"}, False),
    "Patrick Hand": ("ofl/patrickhand/PatrickHand-Regular.ttf", {"kids", "warm"}, False),
    "Sniglet": ("ofl/sniglet/Sniglet-Regular.ttf", {"kids"}, False),
    "Great Vibes": ("ofl/greatvibes/GreatVibes-Regular.ttf", {"faith", "warm"}, True),
    "Yeseva One": ("ofl/yesevaone/YesevaOne-Regular.ttf", {"faith", "warm", "classic"}, False),
    "Righteous": ("ofl/righteous/Righteous-Regular.ttf", {"modern", "kids"}, False),
    "Lobster": ("ofl/lobster/Lobster-Regular.ttf", {"cozy"}, True),
    "Chewy": ("apache/chewy/Chewy-Regular.ttf", {"kids"}, False),
    "Sorts Mill Goudy": ("ofl/sortsmillgoudy/SortsMillGoudy-Regular.ttf", {"classic", "faith", "warm"}, False),
}
FALLBACK = ("Times-Roman", "Times-Bold", "Times-Italic")


def _get(rel):
    """Local path of a font file, downloading it the first time. None if unavailable."""
    p = FONT_DIR / Path(rel).name
    if not p.exists():
        try:
            r = requests.get(BASE + rel, timeout=60)
            r.raise_for_status()
            FONT_DIR.mkdir(exist_ok=True)
            p.write_bytes(r.content)
        except Exception:
            return None
    return p


def _reg(path):
    name = path.stem
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(path)))
    return name


def register(design):
    """Returns PDF font names {'body','bold','italic','display'} for a design."""
    paths = [_get(r) for r in BODY[design["body"]][0]]
    if all(paths):
        body, bold, ital = (_reg(p) for p in paths)
        addMapping(body, 0, 0, body)
        addMapping(body, 1, 0, bold)
        addMapping(body, 0, 1, ital)
        addMapping(body, 1, 1, bold)
    else:
        body, bold, ital = FALLBACK
    disp = bold
    if design.get("display") in DISPLAY:
        p = _get(DISPLAY[design["display"]][0])
        if p:
            disp = _reg(p)
    return {"body": body, "bold": bold, "italic": ital, "display": disp}


def font_files(design):
    """Downloaded font files a design uses (for installing on Windows for Word)."""
    rels = list(BODY[design["body"]][0])
    if design.get("display") in DISPLAY:
        rels.append(DISPLAY[design["display"]][0])
    return [p for p in (_get(r) for r in rels) if p]

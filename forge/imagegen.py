"""Picture maker: fills the book's Art list with Cloudflare Workers AI (FLUX.1 schnell).
- Slots come from the same list the build uses, so file names always match what the build looks for.
- Pictures you add yourself are never overwritten unless you press the replace button on that picture.
- Each picture is enlarged (about 2.5x) and sharpened for 300 dpi print. Icons stay small.
- The free daily allowance runs out? It stops with a clear message; press the button again to carry on."""
import base64
from . import util
import io
import json
import os
import random
import time
from pathlib import Path

import requests

from . import llm  # loads the .env file
from .build import _sequence

ROOT = Path(__file__).resolve().parent.parent
MODEL = "@cf/black-forest-labs/flux-1-schnell"
STYLE_LINE = ("children's picture-book illustration, flat vector style, bold clean outlines, bright cheerful "
              "colours, soft shading, friendly rounded shapes")
NO_TEXT = "No text, letters, numbers, logos or watermarks"
ICON_LINE = "one single object, centred, on a plain solid pure white background, no shadow, no floor, no other objects"
COLORING_LINE = ("black and white coloring book page, line art only, clean bold black outlines of even thickness, "
                 "pure white background, no color, no gray, no shading, no filled black areas, simple large shapes "
                 "with open spaces to color in")
UPSCALE = 2.5
ICON_PX = 768
# Cloudflare charges 4.8 "neurons" per 512x512 tile and 9.6 per step; a 1024x1024 picture is 4 tiles. The free
# allowance is 10,000 neurons a day. FLUX schnell is built for 4 steps: 8 steps costs about 40% more for no real gain.
STEPS = 4
FREE_PER_DAY = int(10000 / (4 * 4.8 + STEPS * 9.6))  # about 173 pictures a day
USAGE = util.DATA / "_imagegen_usage.json"


class ImageError(RuntimeError):
    pass


class ImageLimit(ImageError):
    """Stops the whole run (daily allowance, bad keys)."""


class SkipImage(ImageError):
    """Only this picture failed (e.g. flagged by the safety filter); carry on with the others."""


def mock_on():
    return os.environ.get("BOOKFORGE_MOCK") == "1"


def setup_missing():
    """Names of the .env settings that are still empty."""
    if mock_on():
        return []
    out = []
    for k in ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"):
        v = os.environ.get(k, "").strip()
        if not v or v.startswith("your_"):
            out.append(k)
    return out


# ---------- usage counter (for the "made today" note) ----------
def made_today():
    try:
        u = json.loads(USAGE.read_text(encoding="utf-8"))
        return u["n"] if u.get("date") == time.strftime("%Y-%m-%d", time.gmtime()) else 0
    except (OSError, ValueError, KeyError):
        return 0


def _count_one():
    try:
        USAGE.parent.mkdir(parents=True, exist_ok=True)
        USAGE.write_text(json.dumps({"date": time.strftime("%Y-%m-%d", time.gmtime()), "n": made_today() + 1}),
                         encoding="utf-8")
    except OSError:
        pass


# ---------- slots ----------
def slots(p):
    """Every picture the book needs: scenes/page pictures first, small icons last."""
    seq, _ = _sequence(p)
    out, seen = [], set()

    def add(im, uid, title, coloring=False):
        rel = im["rel"]
        if rel in seen:
            return
        seen.add(rel)
        out.append({"rel": rel, "file": im["file"], "name": Path(rel).name, "prompt": im["prompt"],
                    "title": im.get("title") or title, "uid": uid, "icon": "-icon-" in rel, "coloring": coloring})

    for u in seq:
        coloring = u.get("layout") == "pz_color"
        for b in u["blocks"]:
            if b.get("images"):
                for im in b["images"]:
                    add(im, u["uid"], u["title"], coloring)
            elif b.get("type") == "image" and b.get("rel"):
                add(b, u["uid"], u["title"])
    return sorted(out, key=lambda x: x["icon"])  # stable: scenes first, then icons


def _manifest(p):
    return p._rw("art/_manifest.json", default={})


def _prompts(p):
    return p._rw("art/_prompts.json", default={})


def state(p, slot, manifest=None):
    """'missing', 'ai' (made here) or 'yours' (a file that iSpy didn't make)."""
    if not os.path.exists(slot["file"]):
        return "missing"
    return "ai" if slot["name"] in (manifest if manifest is not None else _manifest(p)) else "yours"


def current_prompt(p, slot):
    return _prompts(p).get(slot["name"]) or slot["prompt"]


def set_prompt(p, slot, text):
    pr = _prompts(p)
    pr[slot["name"]] = text.strip()
    p._rw("art/_prompts.json", pr)


def full_prompt(p, slot):
    """Book style + fixed style line on every picture, so scenes and icons look like one book."""
    base = current_prompt(p, slot).strip().rstrip(".")
    style = (p.settings.get("art_style") or "").strip().rstrip(".")
    if slot.get("coloring"):  # a coloring page must be black outlines on white: the colourful picture-book style would ruin it
        parts = [base, COLORING_LINE, NO_TEXT]
        return (". ".join(x for x in parts if x) + ".")[:2000]
    kids = slot["icon"] or p.design.get("mood") == "kids"
    look = STYLE_LINE if kids else "tasteful editorial book illustration, refined colours, soft natural light, calm composition"
    parts = [style, base, look, ICON_LINE if slot["icon"] else "", NO_TEXT]
    return (". ".join(x for x in parts if x) + ".")[:2000]


# ---------- Cloudflare call ----------
def _cf_error(r):
    try:
        errs = r.json().get("errors") or []
        return " ".join(str(e.get("message", "")) for e in errs), [e.get("code") for e in errs]
    except ValueError:
        return r.text[:300], []


def _request(prompt, steps=STEPS):
    """Returns PNG/JPEG bytes. Raises ImageLimit / SkipImage / ImageError."""
    acct, tok = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(), os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    url = "https://api.cloudflare.com/client/v4/accounts/%s/ai/run/%s" % (acct, MODEL)
    err = "unknown"
    for attempt in range(5):
        try:
            r = requests.post(url, headers={"Authorization": "Bearer " + tok},
                              json={"prompt": prompt, "steps": steps}, timeout=120)
        except requests.Timeout:
            err = "Cloudflare took too long to answer"
            llm._wait(8 * (attempt + 1), err)
            continue
        except requests.RequestException as e:
            err = "no connection to Cloudflare (%s)" % e.__class__.__name__
            llm._wait(8 * (attempt + 1), "No internet connection")
            continue
        if r.status_code == 200:
            if r.headers.get("content-type", "").startswith("image/"):
                return r.content
            try:
                b64 = r.json()["result"]["image"]
                return base64.b64decode(b64)
            except (ValueError, KeyError, TypeError):
                err = "unexpected reply from Cloudflare"
                continue
        msg, codes = _cf_error(r)
        low = msg.lower()
        if r.status_code in (401, 403) or 10000 in codes:
            raise ImageLimit("Cloudflare rejected the account ID or token (%s). Check CLOUDFLARE_ACCOUNT_ID and "
                             "CLOUDFLARE_API_TOKEN in the .env file (the token needs Workers AI permission), "
                             "then restart iSpy." % (msg[:120] or r.status_code))
        if 4006 in codes or "daily" in low or "neurons" in low or "allocation" in low:
            raise ImageLimit("Today's free Cloudflare allowance is used up. It resets at 00:00 UTC (in Nigeria "
                             "that is 1 am). Everything already made is saved; press the button again after that "
                             "to carry on.")
        if r.status_code == 404:
            raise ImageLimit("Cloudflare can't find the account or the picture model (%s). Check the Account ID "
                             "in the .env file." % msg[:120])
        if 3030 in codes or "nsfw" in low or "flagged" in low or "safety" in low:
            raise SkipImage("Cloudflare's safety filter blocked this prompt; edit the prompt and try again.")
        if r.status_code == 400:
            raise SkipImage("Cloudflare didn't accept this prompt (%s). Edit the prompt and try again." % msg[:150])
        if r.status_code == 429:
            err = "Cloudflare is busy (too many requests)"
            llm._wait(15 * (attempt + 1), err)
            continue
        if r.status_code >= 500:
            err = "Cloudflare server problem (%d)" % r.status_code
            llm._wait(10 * (attempt + 1), err)
            continue
        raise ImageError("Cloudflare error %d: %s" % (r.status_code, msg[:200]))
    raise ImageError("Cloudflare kept failing (%s). Wait a few minutes and press the button again." % err)


def _mock(prompt):
    from PIL import Image, ImageDraw
    rng = random.Random(prompt)
    im = Image.new("RGB", (1024, 1024), tuple(rng.randint(150, 240) for _ in range(3)))
    d = ImageDraw.Draw(im)
    for _ in range(14):
        x, y, r = rng.randint(0, 1024), rng.randint(0, 1024), rng.randint(40, 160)
        d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(rng.randint(60, 255) for _ in range(3)))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def finish(raw, icon, path, coloring=False):
    """Enlarge + sharpen for print (icons: just a sensible size), save as a 300 dpi PNG.
    Coloring pages are also cleaned to crisp black lines on pure white, which prints much better."""
    from PIL import Image, ImageFilter, ImageOps
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    if coloring:
        g = ImageOps.autocontrast(im.convert("L"), cutoff=1)
        g = g.resize((round(g.width * UPSCALE), round(g.height * UPSCALE)), Image.LANCZOS)
        g = g.point([0 if v < 70 else 255 if v > 190 else round((v - 70) * 255 / 120) for v in range(256)])
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        g.convert("RGB").save(path, "PNG", dpi=(300, 300), optimize=True)
        thumb(path, force=True)
        return
    if icon:
        k = ICON_PX / max(im.size)
        if k < 1:
            im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    else:
        im = im.resize((round(im.width * UPSCALE), round(im.height * UPSCALE)), Image.LANCZOS)
        im = im.filter(ImageFilter.UnsharpMask(radius=2.2, percent=85, threshold=3))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "PNG", dpi=(300, 300), optimize=True)
    thumb(path, force=True)


def thumb(path, force=False):
    """Small JPEG for the gallery (the full-size print files are too heavy to show 30 at a time)."""
    from PIL import Image
    path = Path(path)
    t = path.parent / "_thumbs" / (path.stem + ".jpg")
    if force or not t.exists() or t.stat().st_mtime < path.stat().st_mtime:
        t.parent.mkdir(exist_ok=True)
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((360, 360))
            im.save(t, "JPEG", quality=82)
    return str(t)


# ---------- actions ----------
def generate(p, slot):
    """Make one picture and save it where the build looks for it. Replaces whatever is there."""
    prompt = full_prompt(p, slot)
    raw = _mock(prompt) if mock_on() else _request(prompt)
    finish(raw, slot["icon"], slot["file"], slot.get("coloring", False))
    m = _manifest(p)
    m[slot["name"]] = {"when": time.strftime("%Y-%m-%d %H:%M")}
    p._rw("art/_manifest.json", m)
    _count_one()


def generate_missing(p, progress=None):
    """Fill only the empty slots (scenes first). Returns {'made', 'failed', 'stopped', 'left'}."""
    todo = [s for s in slots(p) if state(p, s) == "missing"]
    res = {"made": 0, "failed": [], "stopped": "", "left": 0}
    for i, s in enumerate(todo):
        if progress:
            progress(i, len(todo), s)
        try:
            generate(p, s)
            res["made"] += 1
        except SkipImage as e:
            res["failed"].append("%s: %s" % (s["title"], e))
        except (OSError, ValueError) as e:  # a bad download or a locked file must not stop the whole run
            res["failed"].append("%s: couldn't save the picture (%s)" % (s["title"], e))
        except ImageError as e:
            res["stopped"] = str(e)
            res["left"] = len(todo) - i
            break
    if progress:
        progress(len(todo), len(todo), None)
    return res


def save_upload(p, slot, data):
    """Use a picture the person supplied. It isn't marked as AI-made, so it's protected."""
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        Path(slot["file"]).parent.mkdir(parents=True, exist_ok=True)
        im.save(slot["file"], "PNG", dpi=(300, 300), optimize=True)
    m = _manifest(p)
    if m.pop(slot["name"], None) is not None:
        p._rw("art/_manifest.json", m)
    thumb(slot["file"], force=True)


def test_connection():
    """One tiny, cheap picture to prove the keys work. Returns JPEG/PNG bytes."""
    if mock_on():
        return _mock("test")
    return _request("a red apple on a white table, simple flat illustration", steps=2)

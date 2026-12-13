"""Publishing helpers: password gate, downloads, backup/restore, cover calculator and listing helper."""
import hmac
import io
import json
import os
import zipfile
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw

from . import kdp, llm, util
from .preflight import BLEED, SPINE

PAPERS = {"Black & white, white paper": "white", "Black & white, cream paper": "cream",
          "Standard color": "color_standard", "Premium color": "color_premium"}
SKIP = {"build", "output", "__pycache__"}


def require_password():
    """Online, nobody gets in without APP_PASSWORD (otherwise strangers could spend your AI allowance)."""
    pw = os.environ.get("APP_PASSWORD", "")
    if not pw:
        if util.HOSTED:
            st.error("Set APP_PASSWORD in your host's environment variables, then restart.")
            st.stop()
        return
    if st.session_state.get("_in"):
        return
    typed = st.text_input("Password", type="password")
    if typed and hmac.compare_digest(typed.encode(), pw.encode()):
        st.session_state["_in"] = True
        st.rerun()
    if typed:
        st.error("Wrong password.")
    st.stop()


def downloads(proj):
    """Download buttons for the last build; they stay on screen after a click."""
    files = [Path(f) for f in (proj._rw("last_build.json") or {}).get("files", [])]
    for i, f in enumerate(x for x in files if x.exists()):
        st.download_button("Download " + f.name, f.read_bytes(), file_name=f.name,
                           key="dl:%s:%d" % (proj.slug, i), on_click="ignore")


def make_backup():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in util.DATA.rglob("*"):
            rel = f.relative_to(util.DATA)
            if f.is_file() and not SKIP.intersection(rel.parts):
                z.write(f, rel.as_posix())
    return buf.getvalue()


def restore_backup(data):
    """Unpack a backup into the data folder. Only .json and picture files, never outside the folder."""
    root, n = util.DATA.resolve(), 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for m in z.infolist():
            dst = (root / m.filename).resolve()
            if m.is_dir() or root not in dst.parents or dst.suffix.lower() not in (".json", ".png", ".jpg", ".jpeg", ".webp"):
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(z.read(m))
            n += 1
    return n


def backup_box():
    with st.expander("Backup & restore"):
        if st.button("Prepare backup"):
            st.session_state["_backup"] = make_backup()
        if "_backup" in st.session_state:
            st.download_button("Download backup", st.session_state["_backup"], "ispy-backup.zip",
                               "application/zip", on_click="ignore")
        up = st.file_uploader("Restore a backup", type="zip")
        if up and st.button("Restore (replaces books with the same name)"):
            try:
                st.session_state["_toast"] = "Restored %d files." % restore_backup(up.getvalue())
                st.rerun()
            except zipfile.BadZipFile:
                st.error("That isn't a valid backup zip.")


def cover_size(trim, pages, paper):
    w, h = kdp.TRIMS[trim]
    spine = pages * SPINE[paper]
    return spine, 2 * w + spine + 2 * BLEED, h + 2 * BLEED


def cover_template(trim, pages, paper, dpi=300):
    """A guide image to lay your cover over: trim edges (red), spine folds (blue), barcode area (yellow)."""
    spine, width, height = cover_size(trim, pages, paper)
    px = lambda v: round(v * dpi)
    im = Image.new("RGB", (px(width), px(height)), "white")
    g = ImageDraw.Draw(im)
    g.rectangle([px(BLEED), px(BLEED), px(width - BLEED), px(height - BLEED)], outline="red", width=4)
    left = BLEED + kdp.TRIMS[trim][0]
    for x in (left, left + spine):
        g.line([px(x), 0, px(x), px(height)], fill="blue", width=4)
    bx, by = left - .25, height - BLEED - .25  # back cover, lower right: 2 x 1.2 in
    g.rectangle([px(bx - 2), px(by - 1.2), px(bx), px(by)], fill="#FFE45C")
    out = io.BytesIO()
    im.save(out, "PNG", dpi=(dpi, dpi))
    return out.getvalue()


def make_listing(s, rows):
    if llm.mock_on():
        return {"description": "(Test mode) Description of %s." % s["title"], "keywords": ["test"] * 7,
                "categories": ["Test category"] * 3}
    prompt = json.dumps({"title": s["title"], "subtitle": s.get("subtitle", ""), "audience": s.get("audience", ""),
                         "book_type": s.get("type", ""), "contents": [r["title"] for r in rows][:60]})
    return llm.chat_json(
        "You write Amazon KDP paperback listings. Reply with JSON: {\"description\": string of 150-250 words, "
        "\"keywords\": 7 search phrases of at most 50 characters each, \"categories\": 3 category suggestions}. "
        "Describe only what the contents show. No bestseller or award claims, no other authors, brands or "
        "trademarks, no requests for reviews, no prices.", prompt)


def tab(proj, fail):
    s = proj.settings if proj else {}
    st.subheader("Cover calculator")
    last = (proj._rw("last_build.json") or {}) if proj else {}
    c1, c2, c3 = st.columns(3)
    trims = list(kdp.TRIMS)
    key = proj.slug if proj else "new"
    trim = c1.selectbox("Trim size", trims, trims.index(s.get("trim", "6 x 9 in")), key="cv_t:" + key)
    pages = c2.number_input("Final page count", kdp.MIN_PAGES, kdp.MAX_PAGES,
                            min(kdp.MAX_PAGES, max(kdp.MIN_PAGES, last.get("pages", 120))), key="cv_p:" + key)
    paper = PAPERS[c3.selectbox("Paper and ink", list(PAPERS), key="cv_i:" + key)]
    spine, w, h = cover_size(trim, pages, paper)
    st.write("Spine **%.3f in** · full cover **%.3f x %.3f in** · %d x %d px at 300 dpi"
             % (spine, w, h, round(w * 300), round(h * 300)))
    if pages <= 79:
        st.caption("KDP only prints spine text on books with more than 79 pages.")
    st.download_button("Download cover guide (PNG)", cover_template(trim, pages, paper), "cover-guide.png",
                       "image/png", on_click="ignore")
    st.caption("Red = trim edge, blue = spine folds, yellow = keep clear for the barcode. Check it against "
               "KDP's own cover template before uploading.")
    st.divider()
    st.subheader("Listing helper")
    if not proj:
        st.info("Save a book first.")
        return
    if st.button("Draft description, keywords and categories"):
        box = st.empty()
        try:
            with llm.live(lambda m: box.info(m, icon="\U0001F9E0"), 180):
                proj._rw("listing.json", make_listing(s, proj.rows()))
            box.empty()
        except Exception as e:
            box.empty()
            fail(e, "Drafting the listing")
    r = proj._rw("listing.json")
    if r:
        st.text_area("Description", str(r.get("description", "")), height=260)
        st.text_area("Keywords (one per box on KDP)", "\n".join(map(str, r.get("keywords") or [])), height=190)
        st.text_area("Category ideas", "\n".join(map(str, r.get("categories") or [])), height=110)
        st.caption("A draft: check every claim, and confirm the categories exist in KDP's picker.")

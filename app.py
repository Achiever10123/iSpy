"""iSpy - give it a title, pick the settings, get a finished KDP manuscript.
Start with start.bat (or: python launch.py)."""
import os
import re
import time
import traceback
from pathlib import Path

import streamlit as st

from forge import books, build, design as D, imagegen, kdp, publish, util, matter, style as mystyle, llm, pzbook, pzstyle, puzzles as PZ, ui_extra
from forge.blueprints import BLUEPRINTS
from forge.fonts import font_files

DEFAULT_OUT = str(Path.home() / "Downloads")
HOUSE = ("Hyphenate compound modifiers before a noun (best-known). Put a comma after introductory "
         "phrases (At the end of the week,). Write 'everything' as one word, even inside KJV quotes.")
STYLES = ["Warm and conversational", "Gentle and encouraging", "Clear, practical and step-by-step",
          "Authoritative and well-researched", "Playful and simple (for kids)", "Lyrical and literary",
          "Custom..."]
ICONS = {"nonfiction": "\U0001F4D8", "devotional": "\u271D\uFE0F", "workbook": "\U0001F4DD", "cookbook": "\U0001F373",
         "fiction": "\U0001F4D6", "travel": "\U0001F9ED", "product": "\U0001F4F1", "kids_picture": "\U0001F9F8",
         "kids_learning": "\U0001F524", "kids_bedtime": "\U0001F319", "kids_reader": "\U0001F4DA",
         "ispy": "\U0001F50E", "puzzle": "\U0001F9E9", "custom": "\u2728", "activity": "\U0001F9E0",
         "coloring": "\U0001F3A8", "journal": "\U0001F4D3", "affirmations": "\U0001F305", "kids_jokes": "\U0001F604"}
SPECIAL_KEYS = ("pz_kinds", "pz_weights", "pz_order", "pz_level", "large_print",
                "spy_friend", "spy_items", "spy_max", "spy_icons",
                "color_blank_back", "color_titles", "color_captions")
UNIT_NOUN = {"puzzle": "Puzzles", "activity": "Activities", "coloring": "Pictures", "ispy": "Scenes"}

st.set_page_config(page_title="iSpy", page_icon="\U0001F4DA", layout="wide")
st.markdown("""<style>
section[data-testid="stSidebar"] .stButton button {justify-content:flex-start; text-align:left; padding:.35rem .7rem}
section[data-testid="stSidebar"] .stButton button p {white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {margin:-.55rem 0 .25rem .9rem}
div[data-testid="stMetricValue"] {font-size:1.6rem}
</style>""", unsafe_allow_html=True)
publish.require_password()
types = list(BLUEPRINTS)
if "_toast" in st.session_state:
    st.toast(st.session_state.pop("_toast"), icon="\u2705")


def wide_button(where, label, **kw):
    """st.button stretched to its column, on old and new Streamlit versions."""
    try:
        return where.button(label, width="stretch", **kw)
    except TypeError:
        return where.button(label, use_container_width=True, **kw)


def fail(e, what):
    """Explain an error in plain words; keep the technical detail one click away."""
    if isinstance(e, llm.LLMError):
        st.error(str(e), icon="\u26A0\uFE0F")
    else:
        st.error("%s stopped because of an unexpected problem: %s. Your saved work is safe; please send me the "
                 "details below if it happens again." % (what, e), icon="\u26A0\uFE0F")
        with st.expander("Technical details"):
            st.code(traceback.format_exc())


# ---------------- sidebar: every book on its own line ----------------
slugs = books.Project.all()
if st.session_state.get("slug") not in slugs:
    st.session_state.slug = None
with st.sidebar:
    st.markdown("## \U0001F4DA iSpy")
    if wide_button(st, "\uFF0B  New book", type="primary" if not st.session_state.slug else "secondary"):
        st.session_state.slug = None
        st.rerun()
    find = st.text_input("Find a book", placeholder="Search your books", label_visibility="collapsed") \
        if len(slugs) > 6 else ""
    st.caption("YOUR BOOKS (%d)" % len(slugs) if slugs else "No books yet - start one above.")
    for sl in slugs:
        info = books.Project(sl).info()
        if find and find.lower() not in info["title"].lower():
            continue
        cur = sl == st.session_state.slug
        label = "%s  %s" % (ICONS.get(info["type"]) or BLUEPRINTS.get(info["type"], {}).get("icon") or "\U0001F4D8", info["title"])
        if wide_button(st, label, key="pick_" + sl, type="primary" if cur else "secondary", help=info["title"]):
            st.session_state.slug = sl
            st.rerun()
        kind = BLUEPRINTS.get(info["type"], {}).get("label", "").split(" (")[0]
        prog = ("%d/%d written" % (info["done"], info["total"])) if info["total"] else "no chapter list yet"
        st.caption("%s \u00b7 %s%s" % (kind, prog, " \u00b7 built" if info["built"] else ""))
    publish.backup_box()
    st.divider()
    test = st.toggle("Test mode (no Groq)", value=os.environ.get("BOOKFORGE_MOCK") == "1",
                     help="Fills chapters with dummy text so you can check layouts for free.")
    os.environ["BOOKFORGE_MOCK"] = "1" if test else "0"
    st.caption("Writing: %s \u00b7 Quick tasks: %s" % (llm.model_name(), llm.model_name(fast=True)))
    if llm.USAGE["calls"]:
        st.caption("This session: %d Groq calls, %s tokens%s" % (
            llm.USAGE["calls"], format(llm.USAGE["tokens"], ","),
            (" \u00b7 %s requests left today" % format(llm.USAGE["requests_left"], ","))
            if llm.USAGE["requests_left"] is not None else ""))

slug = st.session_state.slug
proj = books.Project(slug) if slug else None
s = dict(proj.settings) if proj else {}
if proj and s.get("type") not in BLUEPRINTS:  # a custom book type that was deleted or its file edited by hand
    st.title(s.get("title", slug))
    if not s.get("type"):
        st.error("This book's settings file is damaged (probably the app was closed while saving). A copy was kept as "
                 "settings.json.bad in the book's folder: %s. Your written parts are untouched." % proj.dir)
    else:
        st.error("This book uses the book type \u201c%s\u201d, which isn't available any more (its blueprint was deleted)." % s.get("type"))
        if st.button("Switch this book to the general 'Other niche' type"):
            proj.save_settings({**s, "type": "custom"})
            st.rerun()
    st.stop()

# ---------------- header ----------------
if proj:
    st.title(s.get("title", slug))
    st.caption("%s%s \u00b7 %s \u00b7 %s" % ((s["subtitle"] + " \u00b7 ") if s.get("subtitle") else "", s.get("author", ""),
                                            BLUEPRINTS[s["type"]]["label"], s.get("trim", "")))
    rows_all = proj.rows()
    info = proj.info()
    last = proj._rw("last_build.json") or {}
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Parts written", "%d / %d" % (info["done"], info["total"]) if info["total"] else "-")
    if BLUEPRINTS[s["type"]].get("special"):
        m2.metric(UNIT_NOUN.get(s["type"], "Parts"), info["done"])
    else:
        m2.metric("Words written", format(info["words"], ","))
    m3.metric("Target pages", "%d-%d" % tuple(s.get("pages", (0, 0))))
    m4.metric("Last build", "%s pages" % last["pages"] if last.get("pages") else "not built", last.get("when", ""),
              delta_color="off")
else:
    st.title("New book")
    st.caption("Give it a title, let iSpy detect the kind of book, check the settings and save.")
    info = {"done": 0, "total": 0}

done_setup = bool(proj)
done_ch = bool(proj and proj.rows())
done_wr = bool(proj and info["total"] and info["done"] == info["total"])
tick = lambda ok: " \u2705" if ok else ""
tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs(["1 \u00b7 Book setup" + tick(done_setup), "2 \u00b7 Chapters" + tick(done_ch),
                                        "3 \u00b7 Write" + tick(done_wr), "4 \u00b7 Design & export", "\U0001F6E0 Tools", "My style", "Cover & listing"])

# ---------------- 1. setup ----------------
K = (slug or "new") + ":"


def field(name, default):
    """Session key for a setup field of this book, seeded from its saved settings once."""
    k = K + name
    if k not in st.session_state:
        st.session_state[k] = default
    return k


with tab1:
    ui_extra.preset_bar(K, s, STYLES)
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        with st.container(border=True):
            st.markdown("**Title & author**")
            title = st.text_input("Complete book title", key=field("title", s.get("title", "")))
            subtitle = st.text_input("Subtitle", key=field("subtitle", s.get("subtitle", "")))
            author = st.text_input("Author / pen name", key=field("author", s.get("author", "")))
            if st.button("\U0001F50D  Detect the book type from the title", disabled=not title.strip()):
                box = st.empty()
                with st.spinner("Reading the title..."), llm.live(box.info, 45):
                    try:
                        g = books.suggest(title, subtitle)
                    except Exception as e:  # detection should never break the page
                        g = {"type": (books.detect_rules(title, subtitle) or [("nonfiction",)])[0][0], "note": "Detection failed (%s), so this is a keyword guess. Check the book type." % e}
                st.session_state[K + "type"] = g["type"]
                for f in ("audience", "unit_label", "trim"):
                    if g.get(f):
                        st.session_state[K + f] = g[f]
                if g.get("style"):
                    st.session_state[K + "style_pick"] = g["style"] if g["style"] in STYLES else "Custom..."
                    st.session_state[K + "style_custom"] = "" if g["style"] in STYLES else g["style"]
                for f in ("pz_kinds", "large_print", "pz_level"):
                    if f in g:
                        st.session_state[K + f] = g[f]
                st.session_state[K + "guess"] = g
                st.rerun()
            g = st.session_state.get(K + "guess")
            if g:
                msg = "**Detected: %s.** %s" % (BLUEPRINTS[g["type"]]["label"], g.get("why", ""))
                st.success(msg)
                if g.get("note"):
                    st.warning(g["note"])
                ru = g.get("runner_up")
                if ru in BLUEPRINTS and st.button("Use \u201c%s\u201d instead" % BLUEPRINTS[ru]["label"]):
                    st.session_state[K + "type"] = ru
                    st.session_state[K + "unit_label"] = BLUEPRINTS[ru]["unit"]
                    st.session_state.pop(K + "guess")
                    st.rerun()

        with st.container(border=True):
            st.markdown("**Kind of book & voice**")
            btype = st.selectbox("Book type", types, format_func=lambda k: "%s  %s" % (ICONS.get(k, ""), BLUEPRINTS[k]["label"]),
                                 key=field("type", s.get("type", "nonfiction")),
                                 on_change=lambda: (st.session_state.__setitem__(
                                     K + "unit_label", BLUEPRINTS[st.session_state[K + "type"]]["unit"]),
                                     st.session_state.pop(K + "pz_kinds", None)))
            if proj and btype != s.get("type") and proj.rows():
                st.warning("This book already has a chapter list for another type. After saving, make a new "
                           "chapter list on the Chapters tab.")
            bpx = BLUEPRINTS[btype]
            custom_kind = ""
            if btype == "custom":
                custom_kind = st.text_area("Describe the book's structure", key=field("custom_kind", s.get("custom_kind", "")),
                                           placeholder="e.g. A gratitude journal: each section has a short reflection, "
                                                       "3 prompts with writing lines and a quote")
            cc1, cc2 = st.columns(2)
            audience = cc1.text_input("Audience", key=field("audience", s.get("audience", "")),
                                      placeholder="e.g. women in their 40s new to Bible study")
            unit_label = cc2.text_input("What is each part called?", key=field("unit_label", s.get("unit_label") or bpx["unit"]),
                                        help="Chapter, Day, Lesson, Recipe... leave blank for none")
            cur = s.get("style", STYLES[0])
            sty = st.selectbox("Writing style", STYLES, key=field("style_pick", cur if cur in STYLES else "Custom..."))
            style = st.text_input("Describe the style", key=field("style_custom", "" if cur in STYLES else cur)) \
                if sty == "Custom..." else sty
            instructions = st.text_area("Extra instructions for the AI (optional)", key=field("instructions", s.get("instructions", "")))
            with st.expander("House style rules"):
                house = st.text_area("Rules every chapter must follow", key=field("house", s.get("house_style", HOUSE)))
            art_style = s.get("art_style", "")
            if bpx.get("images"):
                art_style = st.text_input("Illustration / photo style (added to every image prompt)",
                                          key=field("art_style", art_style),
                                          placeholder="e.g. soft watercolour, warm pastel colours, rounded friendly shapes")
            research_on = s.get("research", True)
            if bpx.get("research"):
                research_on = st.checkbox("Research facts on the web before writing each chapter", key=field("research", research_on),
                                          help="Uses Groq's browser search tool. Web "
                                               "searches are billed by Groq separately; results are cached.")

        pzs = {k: s.get(k) for k in SPECIAL_KEYS}
        if bpx.get("special") == "puzzle":
            with st.container(border=True):
                st.markdown("**Puzzle mix**")
                kinds = list(bpx.get("kinds") or PZ.ADULT_KINDS)
                dflt = list(bpx.get("kinds_default") or kinds)
                if K + "pz_kinds" in st.session_state:  # a type change must not leave choices the new type doesn't have
                    st.session_state[K + "pz_kinds"] = [k for k in st.session_state[K + "pz_kinds"] if k in kinds] or dflt
                pzs["pz_kinds"] = st.multiselect("Activity types in this book" if btype == "activity" else "Puzzle types in this book",
                                                 kinds, format_func=lambda k: PZ.KINDS[k],
                                                 key=field("pz_kinds", [k for k in (s.get("pz_kinds") or dflt) if k in kinds] or dflt))
                if pzs["pz_kinds"]:
                    cols = st.columns(len(pzs["pz_kinds"]))
                    pzs["pz_weights"] = {k: cols[i].slider("%s share" % PZ.KINDS[k], 1, 5,
                                                           key=field("w_" + k, (s.get("pz_weights") or {}).get(k, 3)))
                                         for i, k in enumerate(pzs["pz_kinds"])}
                else:
                    st.warning("Pick at least one puzzle type.")
                pc1, pc2 = st.columns(2)
                pzs["pz_order"] = pc1.radio("Order", pzbook.ORDER_CHOICES, key=field("pz_order", s.get("pz_order") or pzbook.ORDER_CHOICES[0]))
                pzs["pz_level"] = pc2.selectbox("Difficulty", pzbook.LEVEL_CHOICES,
                                                key=field("pz_level", s.get("pz_level") or pzbook.LEVEL_CHOICES[3]))
                pzs["large_print"] = st.checkbox("Large print (bigger grids and letters, 2 solutions per page)",
                                                 key=field("large_print", bool(s.get("large_print"))))
                st.caption("Every puzzle is built and checked in code: one solution each, solutions at the back.")
        if bpx.get("special") == "coloring":
            with st.container(border=True):
                st.markdown("**Coloring book settings**")
                pzs["color_blank_back"] = st.checkbox("Blank page behind every picture (stops markers bleeding through)",
                                                      key=field("color_blank_back", s.get("color_blank_back", True) is not False))
                pzs["color_titles"] = st.checkbox("Small title under each picture",
                                                  key=field("color_titles", s.get("color_titles", True) is not False))
                pzs["color_captions"] = st.checkbox("Short fun caption under each picture",
                                                    key=field("color_captions", bool(s.get("color_captions"))))
                st.caption("Each picture is made as black outline art from the prompts in the Art list, so it can be "
                           "colored in. Use a pen-and-ink or line-art look in the illustration style field.")
        if bpx.get("special") == "ispy":
            with st.container(border=True):
                st.markdown("**I Spy settings**")
                pzs["spy_friend"] = st.text_input("Hidden friend on every page (optional)", key=field("spy_friend", s.get("spy_friend", "")),
                                                  placeholder="e.g. a little mouse in a red scarf")
                ic1, ic2 = st.columns(2)
                pzs["spy_items"] = ic1.slider("Things to find in each scene", 3, 8, key=field("spy_items", s.get("spy_items") or 5))
                pzs["spy_max"] = ic2.slider("Most of one thing to count", 1, 10, key=field("spy_max", s.get("spy_max") or 5))
                pzs["spy_icons"] = st.checkbox("Small picture beside each thing to find (adds icon images to the Art list)",
                                               key=field("spy_icons", s.get("spy_icons", True) is not False))
    with c2:
        with st.container(border=True):
            st.markdown("**Print format & output**")
            trims = list(kdp.TRIMS)
            trim = st.selectbox("Trim size", trims, key=field("trim", s.get("trim", "6 x 9 in")))
            pages = st.slider("Page range", kdp.MIN_PAGES, 600, key=field("pages", tuple(s.get("pages", (100, 140)))), step=2)
            fmt = st.radio("Output format", ["PDF", "DOCX", "Both"], horizontal=True, key=field("format", s.get("format", "PDF")))
            out_dir = s.get("out_dir", DEFAULT_OUT)
            if util.HOSTED:
                st.caption("Finished files are downloaded from the Design & export tab.")
            else:
                out_dir = st.text_input("Save finished manuscript to", key=field("out_dir", out_dir))
            q_lines, w_lines = s.get("q_lines", 4), s.get("w_lines", 6)
            if not bpx.get("special"):
                lc1, lc2 = st.columns(2)
                q_lines = lc1.number_input("Lines under each question", 1, 15, key=field("q_lines", q_lines))
                w_lines = lc2.number_input("Lines for free-write spaces", 1, 25, key=field("w_lines", w_lines))
            pad = st.checkbox("Add Notes pages if the book comes out short", key=field("pad", s.get("pad_notes", True)))
            st.caption("Margins follow KDP rules automatically: the inside margin grows with the page count, "
                       "and each book's design sets the rest.")
        missing = [n for n, v in (("title", title), ("author / pen name", author)) if not v.strip()]
        no_mix = bpx.get("special") == "puzzle" and not pzs.get("pz_kinds")
        if missing:
            st.caption("Still needed: " + ", ".join(missing))
        if wide_button(st, "Save book setup" if proj else "Create this book", type="primary",
                       disabled=bool(missing) or no_mix):
            new = dict(title=title.strip(), subtitle=subtitle.strip(), author=author.strip(), type=btype,
                       custom_kind=custom_kind, audience=audience, unit_label=unit_label.strip(), style=style,
                       instructions=instructions, house_style=house, trim=trim, pages=list(pages), format=fmt,
                       out_dir=out_dir.strip(), q_lines=int(q_lines), w_lines=int(w_lines), pad_notes=pad,
                       art_style=art_style, research=research_on,
                       **{k: v for k, v in pzs.items() if v is not None})
            new.update(ui_extra.carry_over(K))
            try:
                if proj:
                    proj.save_settings({**s, **new})
                    st.session_state["_toast"] = "Book setup saved."
                else:
                    proj = books.Project.create(new)
                    for k in [k for k in st.session_state if str(k).startswith("new:")]:
                        del st.session_state[k]
                st.session_state.slug = proj.slug
                st.session_state.pop(K + "guess", None)
                st.rerun()
            except Exception as e:
                fail(e, "Saving")
        if proj:
            with st.expander("Delete this book"):
                st.write("Removes the book's settings, chapter list, written parts and art folder from iSpy. "
                         "Manuscripts already saved to your output folder are not touched.")
                sure = st.text_input("Type the book's title to confirm", key=K + "del")
                if st.button("Delete for good", disabled=sure.strip() != s.get("title", "").strip()):
                    proj.delete()
                    st.session_state.slug = None
                    st.rerun()

with tab5:
    ui_extra.tools_tab(wide_button, fail, STYLES)

with tab6:
    mystyle.tab(st, proj)

with tab7:
    publish.tab(proj, fail)

if not proj:
    for t in (tab2, tab3, tab4):
        t.info("Fill in and save the book setup first.")
    st.stop()

s, d = proj.settings, proj.design
spc = BLUEPRINTS[s["type"]].get("special")
unit_word = (s.get("unit_label") or ("part" if not spc else BLUEPRINTS[s["type"]]["unit"])).lower()

# ---------------- 2. chapters ----------------
with tab2:
    rows = proj.outline.get("rows", [])
    n_default = books.suggest_units(s, d)
    c1, c2 = st.columns([1, 3])
    n = c1.number_input("How many %ss?" % unit_word, 1, 400, min(400, max(1, n_default)))
    pl = books.plan(s, d, n)
    if spc:
        c2.caption("About %d pages in total%s, for a target of %d-%d pages."
                   % (pl["est_pages"], " with the solutions" if spc == "puzzle" else "", *s["pages"]))
    else:
        c2.caption("Planned length: about %s words each, to land inside %d-%d pages."
                   % (format(pl["words"], ","), *s["pages"]))
        if pl["words"] > 8000:
            c2.warning("That's very long for one %s (%s words, written in about %d pieces). More %ss make "
                       "smoother progress; about %d would suit this page range."
                       % (unit_word, format(pl["words"], ","), -(-pl["words"] // books.PART_WORDS), unit_word, n_default))
    if c1.button("Suggest chapters" if not rows else "Suggest a new list", type="primary"):
        box = st.empty()
        with st.spinner("Planning the book..."), llm.live(box.info, 240):
            try:
                books.make_outline(proj, n)
                st.rerun()
            except Exception as e:
                fail(e, "Planning")
        box.empty()
    if rows:
        st.write("Tick the parts you want, rename them, edit what each covers, or add rows at the bottom. "
                 "Change **order** numbers to reorder.")
        is_pz = spc == "puzzle"
        table = [{"order": i + 1, "include": r.get("include", True), "kind": r["kind"], "title": r["title"],
                  **({"puzzle": r.get("ptype", "wordsearch"), "level": r.get("level", "medium")} if is_pz else {}),
                  "brief": r["brief"], "uid": r["uid"]} for i, r in enumerate(rows)]
        cfg = {"uid": None, "kind": st.column_config.SelectboxColumn(options=["intro", "unit", "closing"]),
               "brief": st.column_config.TextColumn(width="large")}
        if is_pz:
            cfg.update(kind=None, puzzle=st.column_config.SelectboxColumn(options=list(BLUEPRINTS[s["type"]].get("kinds") or PZ.ADULT_KINDS)),
                       level=st.column_config.SelectboxColumn(options=list(PZ.LEVELS)))
            st.caption("Changing a puzzle's type or level? Rewrite it on the Write tab afterwards.")
        ed = st.data_editor(table, num_rows="dynamic", width="stretch", hide_index=True, column_config=cfg,
                            key="ed_%s_%d_%s" % (slug, len(rows), rows[0]["uid"]))
        if st.button("Save chapter list"):
            import uuid
            new = []
            old = {r["uid"]: r for r in rows}
            for r in sorted(ed, key=lambda r: (r.get("order") or 999)):
                if not str(r.get("title") or "").strip():
                    continue
                row = {"uid": r.get("uid") or uuid.uuid4().hex[:8], "include": bool(r.get("include", True)),
                       "kind": r.get("kind") or "unit", "title": str(r["title"]).strip(),
                       "brief": str(r.get("brief") or "")}
                if is_pz:
                    row.update(kind="unit", ptype=r.get("puzzle") or (s.get("pz_kinds") or ["wordsearch"])[0],
                               level=r.get("level") or "medium")
                new.append({**old.get(row["uid"], {}), **row})  # keeps back-matter details
            proj.save_outline({**proj.outline, "rows": new})
            st.session_state["_toast"] = "Chapter list saved."
            st.rerun()

# ---------------- 3. write ----------------
with tab3:
    rows = proj.rows()
    if not rows:
        st.info("Make the chapter list first.")
    else:
        n_units = sum(r["kind"] == "unit" for r in rows)
        target = books.plan(s, d, n_units)["words"]

        ST = proj.statuses(rows)  # every part's file is read once per click
        UNITS = {r["uid"]: u for r, _, u in ST}

        def status_of(r, x):
            if x != "written" and (proj.dir / "units" / ("%s.draft.json" % r["uid"])).exists():
                dr = proj._rw("units/%s.draft.json" % r["uid"]) or {}
                return "partly written (%d of %d pieces)" % (dr.get("done", 0), dr.get("parts", 0))
            return x

        stat = [(r, status_of(r, x)) for r, x, _ in ST]
        done = sum(x == "written" for _, x in stat)
        words = sum((u or {}).get("words", 0) or 0 for u in UNITS.values())
        if spc:
            label = "%d of %d %ss ready" % (done, len(rows), unit_word)
        else:
            label = "%d of %d %ss written \u00b7 %s words written so far (aiming for about %s each, %s in total)" % (
                done, len(rows), unit_word, format(words, ","), format(target, ","), format(target * n_units, ","))
        st.progress(done / len(rows), label)
        bc1, bc2, bc3 = st.columns([2, 2, 3])
        go_all = wide_button(bc1, "Write all unwritten" if done == 0 else "Continue writing", type="primary",
                             disabled=done == len(rows))
        redo = bc3.multiselect("Rewrite these", [r["uid"] for r in rows], label_visibility="collapsed",
                               placeholder="Pick parts to rewrite...",
                               format_func=lambda u: next(r["title"] for r in rows if r["uid"] == u))
        go_redo = wide_button(bc2, "Rewrite selected", disabled=not redo)
        todo = [r for r, x in stat if x != "written"] if go_all else [r for r in rows if r["uid"] in redo] if go_redo else []
        if todo:
            box = st.container(border=True)
            head, bar, sub, wait = box.empty(), box.progress(0.0), box.empty(), box.empty()
            llm.STATUS = lambda m: wait.info(m, icon="\U0001F9E0")
            t0, base = time.time(), words
            for i, r in enumerate(todo, 1):
                head.markdown("**Writing %d of %d: %s**" % (i, len(todo), r["title"]))
                bar.progress((i - 1) / len(todo))

                def progress(w, tgt, k, parts, i=i):
                    wait.empty()
                    frac = (i - 1 + (k / parts if parts else 0)) / len(todo)
                    bar.progress(min(1.0, frac), "Piece %d of %d" % (min(k + 1, parts), parts) if parts > 1 else None)
                    sub.caption("%s words in this %s so far \u00b7 %s words in the book \u00b7 %s elapsed" % (
                        format(w, ","), unit_word, format(proj.words() + w, ","),
                        time.strftime("%M:%S", time.gmtime(time.time() - t0))))

                try:
                    books.write_unit(proj, r, target, progress=progress)
                except Exception as e:
                    llm.STATUS = None
                    wait.empty()
                    head.markdown("**Stopped at: %s**" % r["title"])
                    fail(e, "Writing")
                    break
            else:
                llm.STATUS = None
                bar.progress(1.0, "Done.")
                st.session_state["_toast"] = "Finished writing %d %s(s)." % (len(todo), unit_word)
                st.rerun()
            llm.STATUS = None
        st.dataframe([{"#": i + 1, "part": r["title"], "status": x,
                       "words": (UNITS.get(r["uid"]) or {}).get("words", "") if not spc else ""}
                      for i, (r, x) in enumerate(stat)], width="stretch", hide_index=True,
                     column_config={"words": None} if spc else None)
        written = [r for r in rows if UNITS.get(r["uid"])]
        if written:
            pick = st.selectbox("Read a part", [r["uid"] for r in written],
                                format_func=lambda u: next(r["title"] for r in written if r["uid"] == u))
            u = proj.unit(pick)
            with st.expander(u["title"], expanded=False):
                for b in u["blocks"]:
                    if b["type"] == "puzzle":
                        dt = b["data"]
                        st.markdown("**%s, %s**" % (PZ.SINGULAR[b["ptype"]], b["level"]))
                        if b["ptype"] == "wordsearch":
                            st.markdown("Words: " + ", ".join(w["show"] for w in dt["words"]))
                        elif b["ptype"] == "logic":
                            st.markdown(dt.get("intro", ""))
                            st.markdown("\n".join("%d. %s" % (i + 1, t) for i, t in enumerate(dt["text"])))
                        elif b["ptype"] == "sudoku":
                            st.markdown("%d given numbers" % dt["clues"])
                        elif b["ptype"] == "maze":
                            st.markdown("%d x %d maze" % (dt["cols"], dt["rows"]))
                        else:
                            st.markdown(ui_extra.describe_activity(b["ptype"], dt))
                    elif b["type"] == "coloring":
                        st.markdown(b["scene"])
                        if b.get("caption"):
                            st.caption("Caption: " + b["caption"])
                    elif b["type"] == "ispy":
                        st.markdown(b["setting"])
                        st.markdown("\n".join("- %d %s" % (it["count"], it["name"] if it["count"] == 1 else it["plural"])
                                              for it in b["items"]))
                    elif b["type"] == "heading":
                        st.markdown("#### " + b["text"])
                    elif "items" in b:
                        st.markdown("\n".join("- " + i for i in b["items"] if isinstance(i, str)))
                    elif b["type"] == "writing":
                        st.markdown("*%s: (writing lines)*" % b["label"])
                    elif b["type"] == "image":
                        st.markdown("*[Image: %s]*" % b["prompt"][:160])
                    elif b.get("text"):
                        st.markdown(("**Q:** " if b["type"] == "question" else "") + b["text"])

# ---------------- 4. design & export ----------------
with tab4:
    dc1, dc2 = st.columns([3, 2], gap="large")
    with dc1:
        st.write("**This book's design:** " + D.describe(d))
        if spc:
            st.write(pzstyle.describe(proj.ensure_look().get("pz")))
        sw = "".join('<span style="display:inline-block;width:42px;height:42px;border-radius:6px;margin-right:6px;'
                     'background:%s;border:1px solid #ccc"></span>' % d[k] for k in ("accent", "accent2", "tint", "ink"))
        st.markdown(sw, unsafe_allow_html=True)
        if st.button("New design for this book"):
            proj.new_design()
            st.rerun()
        st.caption("Every new design is checked against all your earlier books, so no two interiors match.")
        if BLUEPRINTS[s["type"]].get("images"):
            st.info("Images: use **Pictures** below to make them automatically, or save your own into `%s` using the file "
                    "names in the Art list. Build again to replace the placeholders."
                    % (proj.dir / "art"))
    with dc2:
        not_done = sum(1 for r in proj.rows() if proj.status(r) != "written")
        if not_done:
            st.warning("%d %s(s) aren't written yet; they'll be left out of the build." % (not_done, unit_word))
        if wide_button(st, "Build the manuscript", type="primary", disabled=not proj.rows()):
            log = st.empty()
            try:
                if not util.HOSTED and not Path(s.get("out_dir") or DEFAULT_OUT).exists():
                    raise llm.LLMError("The output folder doesn't exist: %s. Fix it on the Book setup tab." % s.get("out_dir"))
                res = build.build(proj, log=lambda m: log.info(m))
                log.empty()
                st.success("Built: " + ", ".join(Path(f).name for f in res["files"]))
                for line in res["report"]:
                    (st.warning if line.isupper() or "OVER" in line or "UNDER" in line or "Not written" in line
                     or "FAILED" in line or "to fix" in line else st.write)(line)
                if s.get("format") in ("DOCX", "Both") and font_files(d):
                    st.info("For Word to show this design's fonts, install them once from: %s "
                            "(select the files, right-click, Install)." % Path(font_files(d)[0]).parent)
            except PermissionError as e:
                log.empty()
                st.error("Couldn't save the file - it's probably open in Word or a PDF viewer. Close it and build "
                         "again. (%s)" % e, icon="\u26A0\uFE0F")
            except Exception as e:
                log.empty()
                fail(e, "Building")
        publish.downloads(proj)


# ---------------- pictures (Generate images) ----------------
SETUP_HELP = """**One-time setup (about 5 minutes, free, no card needed)**

1. Go to **dash.cloudflare.com** and sign up (or log in).
2. **Account ID:** after logging in, click **Workers & Pages** in the left menu. Your **Account ID** is shown on that
   page on the right-hand side, with a copy button. (It also appears in the address bar: the long code after
   `dash.cloudflare.com/`.)
3. **API token:** open **dash.cloudflare.com/profile/api-tokens**, click **Create Token**, find the template
   **Workers AI** and click **Use template**, then **Continue to summary**, then **Create Token**.
   Copy the token straight away: Cloudflare shows it only once.
4. Open the **.env** file next to app.py (the one that holds your Groq key) and add these two lines, with your
   own values and no spaces or quotes:
5. Save the file, close iSpy (close the black window) and start it again with start.bat.
6. Come back here and press **Test the connection**."""


def pictures_ui():
    st.subheader("Pictures")
    miss = imagegen.setup_missing()
    with st.expander("Set up free picture-making (Cloudflare)" if miss else "Picture setup and connection test",
                     expanded=bool(miss)):
        st.markdown(SETUP_HELP)
        st.code("CLOUDFLARE_ACCOUNT_ID=paste_your_account_id_here\nCLOUDFLARE_API_TOKEN=paste_your_token_here")
        if miss:
            st.warning("Still missing in the .env file: " + ", ".join(miss))
        elif st.button("Test the connection"):
            try:
                with st.spinner("Making a small test picture..."):
                    st.image(imagegen.test_connection(), caption="It works. Pictures will look like this kind of thing.", width=200)
            except imagegen.ImageError as e:
                st.error(str(e), icon="\u26A0\uFE0F")
    sl = imagegen.slots(proj)
    if not sl:
        st.info("Write at least one part first; the pictures each part needs show up here.")
        return
    man = imagegen._manifest(proj)
    stt = {x["name"]: imagegen.state(proj, x, man) for x in sl}
    n_miss = sum(v == "missing" for v in stt.values())
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pictures needed", len(sl))
    c2.metric("Made by iSpy", sum(v == "ai" for v in stt.values()))
    c3.metric("Added by you", sum(v == "yours" for v in stt.values()))
    c4.metric("Still empty", n_miss)
    st.caption("Free allowance: about %d pictures a day (resets at 00:00 UTC). Made today on this computer: %d. "
               "Scene pictures are made first, then the small icons. Pictures you add yourself are never overwritten "
               "by 'Generate missing images'." % (imagegen.FREE_PER_DAY, imagegen.made_today()))
    if wide_button(st, "Generate missing images (%d)" % n_miss, type="primary", disabled=bool(miss) or not n_miss):
        bar, box = st.progress(0.0), st.empty()
        llm.STATUS = lambda m: box.info(m)

        def prog(i, total, slot):
            bar.progress(min(1.0, i / max(1, total)), "Picture %d of %d: %s" % (min(i + 1, total), total, slot["title"] if slot else "done"))
        try:
            res = imagegen.generate_missing(proj, prog)
        finally:
            llm.STATUS = None
        box.empty()
        if res["stopped"]:
            st.error(res["stopped"] + " (%d pictures still to make.)" % res["left"], icon="\u26A0\uFE0F")
        for f in res["failed"]:
            st.warning(f)
        if not res["stopped"] and not res["failed"]:
            st.session_state["_toast"] = "Made %d picture(s)." % res["made"]
            st.rerun()
        st.success("Made %d picture(s). Reload the gallery below by pressing any button or switching tab." % res["made"]) if res["made"] else None
    st.write("**Gallery**")
    g1, g2 = st.columns([2, 1])
    show = g1.radio("Show", ["Everything", "Scenes / page pictures", "Icons", "Empty only"], horizontal=True, label_visibility="collapsed")
    view = [x for x in sl if (show == "Everything" or (show == "Empty only" and stt[x["name"]] == "missing")
                              or (show == "Scenes / page pictures" and not x["icon"]) or (show == "Icons" and x["icon"]))]
    per = 12
    pages = max(1, -(-len(view) // per))
    pg = g2.number_input("Page", 1, pages, 1) if pages > 1 else 1
    ups = st.session_state.setdefault("_up_n", {})
    for row in range(0, len(view[(pg - 1) * per:pg * per]), 4):
        cols = st.columns(4)
        for col, x in zip(cols, view[(pg - 1) * per:pg * per][row:row + 4]):
            with col:
                state = stt[x["name"]]
                if state == "missing":
                    st.markdown('<div style="height:150px;border:1px dashed #9AA9B5;border-radius:8px;background:#E9EEF2;'
                                'display:flex;align-items:center;justify-content:center;color:#6B7B88">empty</div>',
                                unsafe_allow_html=True)
                else:
                    st.image(imagegen.thumb(x["file"]))
                st.caption("%s%s" % (x["title"][:48], {"missing": "", "ai": " \u00b7 AI", "yours": " \u00b7 yours"}[state]))
                label = "Regenerate" if state != "yours" else "Replace with AI"
                if state == "missing":
                    label = "Make this one"
                if st.button(label, key="rg:" + x["name"], disabled=bool(miss)):
                    try:
                        with st.spinner("Making the picture..."):
                            imagegen.generate(proj, x)
                        st.rerun()
                    except imagegen.ImageError as e:
                        st.error(str(e), icon="\u26A0\uFE0F")
                with st.expander("Edit prompt / upload"):
                    txt = st.text_area("Prompt", imagegen.current_prompt(proj, x), key="pt:" + x["name"], height=140)
                    if st.button("Edit prompt and regenerate", key="ep:" + x["name"], disabled=bool(miss)):
                        imagegen.set_prompt(proj, x, txt)
                        try:
                            with st.spinner("Making the picture..."):
                                imagegen.generate(proj, x)
                            st.rerun()
                        except imagegen.ImageError as e:
                            st.error(str(e), icon="\u26A0\uFE0F")
                    up = st.file_uploader("Upload my own", type=["png", "jpg", "jpeg", "webp"],
                                          key="up:%s:%d" % (x["name"], ups.get(x["name"], 0)))
                    if up is not None:
                        try:
                            imagegen.save_upload(proj, x, up.getvalue())
                            ups[x["name"]] = ups.get(x["name"], 0) + 1
                            st.rerun()
                        except (OSError, ValueError):
                            st.error("That file isn't a picture that can be opened.")


if not spc and proj.rows():
    with tab2:
        with st.expander("Back matter (conclusion, about the author and more)"):
            names = st.multiselect("Sections to add at the end", list(matter.BACK), default=["Conclusion"], key="bm:" + slug)
            typed = {n: st.text_area(n + " (your own words)", key="bm:%s:%s" % (slug, n))
                     for n in names if matter.BACK[n] is None}
            if st.button("Add back matter", key="bm_add:" + slug):
                added = matter.add_back_matter(proj, names, typed)
                st.session_state["_toast"] = ("Added %d section(s). Write them on the Write tab, then build." % added
                                              if added else "Nothing added: already there, or the text box is empty.")
                st.rerun()

if not spc or BLUEPRINTS[s["type"]].get("images"):
    with tab4:
        st.divider()
        has_own = BLUEPRINTS[s["type"]].get("images")
        if not has_own:
            want = st.checkbox("Add a picture to each chapter", value=bool(s.get("add_images")), key="addimg:" + slug)
            if want != bool(s.get("add_images")):
                proj.save_settings({**s, "add_images": want})
                st.rerun()
        if has_own or s.get("add_images"):
            pictures_ui()


with tab4:
    ui_extra.preflight_panel(proj)

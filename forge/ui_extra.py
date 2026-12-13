"""Screens added in phases 3-4: pen-name presets, the AI blueprint maker and the KDP pre-flight panel.
app.py only calls the functions at the bottom of each section."""
import streamlit as st

from . import blueprints as B, bpmaker, fonts, kdp, llm, preflight, presets

def _btn(where, label, **kw):
    """st.button stretched to its column on old and new Streamlit versions."""
    try:
        return where.button(label, width="stretch", **kw)
    except TypeError:
        return where.button(label, use_container_width=True, **kw)


ICON = {"fail": "\u274C", "warn": "\u26A0\uFE0F", "info": "\u2139\uFE0F", "pass": "\u2705"}
CUSTOM_STYLE = "Custom..."


# ======================= pen-name presets (Book setup tab) =======================
def _apply(K, name, styles):
    """Button callback: copy a preset into this book's setup fields (they update on the next run)."""
    p = presets.load().get(name)
    if not p:
        return
    S = st.session_state

    def put(key, v):
        if v not in (None, ""):
            S[K + key] = v
    put("author", p.get("author"))
    if p.get("style"):
        if p["style"] in styles:
            S[K + "style_pick"], S[K + "style_custom"] = p["style"], ""
        else:
            S[K + "style_pick"], S[K + "style_custom"] = CUSTOM_STYLE, p["style"]
    put("trim", p.get("trim"))
    if p.get("pages"):
        S[K + "pages"] = tuple(p["pages"])
    put("format", p.get("format"))
    put("out_dir", p.get("out_dir"))
    put("house", p.get("house_style"))
    put("q_lines", p.get("q_lines"))
    put("w_lines", p.get("w_lines"))
    if "pad_notes" in p:
        S[K + "pad"] = p["pad_notes"]
    put("art_style", p.get("art_style"))
    S[K + "design_prefs"] = p.get("design_prefs") or {}
    S["_toast"] = "Applied the \u201c%s\u201d preset. Check the fields, then save." % name


def capture(K, s):
    """The reusable settings of the book being set up, read from the form."""
    S = st.session_state
    g = lambda k, d=None: S.get(K + k, d)  # noqa: E731
    style = g("style_custom", "") if g("style_pick") == CUSTOM_STYLE else g("style_pick")
    out = {"author": g("author"), "style": style, "trim": g("trim"), "pages": list(g("pages") or ()),
           "format": g("format"), "out_dir": g("out_dir"), "house_style": g("house"), "q_lines": g("q_lines"),
           "w_lines": g("w_lines"), "pad_notes": g("pad"), "art_style": g("art_style"),
           "design_prefs": g("design_prefs", s.get("design_prefs"))}
    return {k: v for k, v in out.items() if v not in (None, "", [], {})}


def carry_over(K):
    """Settings that live outside the form fields but must be saved with the book."""
    S = st.session_state
    return {"design_prefs": S[K + "design_prefs"] or None} if K + "design_prefs" in S else {}


def preset_bar(K, s, styles):
    pr = presets.load()
    with st.expander("\U0001F3AD  Pen-name presets: reuse your usual settings" + (" (%d saved)" % len(pr) if pr else "")):
        if pr:
            if st.session_state.get(K + "preset_pick") not in pr:
                st.session_state.pop(K + "preset_pick", None)
            c1, c2 = st.columns([3, 1])
            pick = c1.selectbox("Saved presets", list(pr), key=K + "preset_pick", label_visibility="collapsed")
            _btn(c2, "Apply", key=K + "preset_apply", on_click=_apply, args=(K, pick, styles))
            p = pr[pick]
            bits = [p.get("author"), p.get("trim"), ("%d-%d pages" % tuple(p["pages"])) if p.get("pages") else None,
                    p.get("format"), "custom fonts/margins" if p.get("design_prefs") else None]
            st.caption(" \u00b7 ".join(b for b in bits if b))
        else:
            st.caption("Save the settings you reuse under one pen name (author, style, trim size, page range, output "
                       "folder, house rules, writing lines, favourite fonts) and apply them to any new book in one click.")
        c1, c2 = st.columns([3, 1])
        name = c1.text_input("Save the current settings as a preset", key=K + "preset_name",
                             placeholder="Preset name, e.g. your pen name", label_visibility="collapsed")
        if _btn(c2, "Save preset", key=K + "preset_save", disabled=not name.strip()):
            try:
                saved = presets.save(name, capture(K, s))
                st.session_state["_toast"] = "Saved the \u201c%s\u201d preset." % saved
                st.rerun()
            except ValueError as e:
                st.error(str(e))
        st.caption("Presets don't include the title, audience or extra instructions: those belong to each book. "
                   "Fonts and margins in a preset narrow the choices for new designs, but every book still gets its own look.")


# ======================= pre-flight panel (Design & export tab) =======================
def show_preflight(pf, s):
    c = pf["counts"]
    st.caption("Checked %s%s" % (pf["when"], (" \u00b7 %d pages" % pf["pages"]) if pf.get("pages") else ""))
    m = st.columns(4)
    m[0].metric("To fix", c["fail"])
    m[1].metric("To check", c["warn"])
    m[2].metric("Notes", c["info"])
    m[3].metric("Passed", c["pass"])
    if pf["ready"] and not c["warn"]:
        st.success("Ready for KDP: nothing blocks this manuscript.")
    elif pf["ready"]:
        st.info("No blockers. Look at the items to check, then you're ready to upload.")
    else:
        st.error("Fix the items below before uploading to KDP.")
    for lvl, fn in (("fail", st.error), ("warn", st.warning)):
        for ck in (x for x in pf["checks"] if x["level"] == lvl):
            fn("**%s**\n\n%s%s" % (ck["title"], ck["detail"], ("\n\n\u27A1\uFE0F " + ck["fix"]) if ck["fix"] else ""),
               icon=ICON[lvl])
    for lvl, head in (("info", "Notes"), ("pass", "Passed")):
        items = [x for x in pf["checks"] if x["level"] == lvl]
        if items:
            with st.expander("%s (%d)" % (head, len(items))):
                for ck in items:
                    st.markdown("%s **%s**%s" % (ICON[lvl], ck["title"], ("  \n" + ck["detail"]) if ck["detail"] else ""))
                    if lvl == "info" and ck["fix"]:
                        st.caption(ck["fix"])
    st.download_button("Download the pre-flight report (.txt)", preflight.to_text(pf, s),
                       file_name="%s - Pre-flight report.txt" % s.get("title", "book")[:60], mime="text/plain")


def preflight_panel(proj):
    st.divider()
    st.subheader("\U0001F6EB  KDP pre-flight")
    pf = proj._rw("last_preflight.json")
    if st.button("Run the pre-flight check now" if pf else "Run the pre-flight check"):
        with st.spinner("Checking the manuscript against KDP's rules..."):
            try:
                pf = proj._rw("last_preflight.json", preflight.run(proj))
            except Exception as e:  # noqa: BLE001
                st.error("The pre-flight check stopped because of an unexpected problem: %s" % e)
                return
    if not pf:
        st.caption("Checks page count, margins, fonts, pictures, puzzles and text against Amazon KDP's rules, and your "
                   "house rules. It also runs by itself after every build.")
        return
    show_preflight(pf, proj.settings)


# ======================= Tools tab: blueprint maker =======================
FORM = ("label", "unit", "units_lo", "units_hi", "words_lo", "words_hi", "mood", "toc", "intro", "closing", "questions",
        "writing", "images", "layout", "require", "guide", "copyright", "keywords", "research", "research_what", "icon",
        "trim", "description", "key")
ANY_TRIM = "(any)"


def _load_form(spec):
    """Put a blueprint spec into the editor's fields (call from a callback or before the fields are drawn)."""
    bp, key, _ = B.sanitize(spec)
    S = st.session_state
    S.update({"bpf_label": bp["label"], "bpf_unit": bp["unit"], "bpf_units_lo": bp["units"][0], "bpf_units_hi": bp["units"][1],
              "bpf_words_lo": bp["words"][0], "bpf_words_hi": bp["words"][1], "bpf_mood": bp["mood"], "bpf_toc": bp["toc"],
              "bpf_intro": bp["intro"], "bpf_closing": bp["closing"], "bpf_questions": float(bp["questions"]),
              "bpf_writing": bp["writing"], "bpf_images": bool(bp.get("images")), "bpf_layout": bp["layout"],
              "bpf_require": list(bp["require"]), "bpf_guide": bp["guide"], "bpf_copyright": bp.get("copyright", ""),
              "bpf_keywords": ", ".join(bp.get("keywords", [])), "bpf_research": bool(bp.get("research")),
              "bpf_research_what": bp.get("research_what", "topic"), "bpf_icon": bp.get("icon", ""),
              "bpf_trim": bp.get("trim", ANY_TRIM), "bpf_description": bp.get("description", ""), "bpf_key": key,
              "bpf_loaded": True})
    S.pop("bpf_test", None)


def _spec_from_form():
    S = st.session_state
    return {"key": S.get("bpf_key", ""), "label": S["bpf_label"], "unit": S["bpf_unit"],
            "units": [S["bpf_units_lo"], S["bpf_units_hi"]], "words": [S["bpf_words_lo"], S["bpf_words_hi"]],
            "mood": S["bpf_mood"], "toc": S["bpf_toc"], "intro": S["bpf_intro"], "closing": S["bpf_closing"],
            "questions": S["bpf_questions"], "writing": S["bpf_writing"], "images": S["bpf_images"],
            "layout": S["bpf_layout"], "require": S["bpf_require"], "guide": S["bpf_guide"],
            "copyright": S["bpf_copyright"], "research": S["bpf_research"], "research_what": S["bpf_research_what"],
            "keywords": [k.strip() for k in S["bpf_keywords"].split(",") if k.strip()], "icon": S["bpf_icon"],
            "trim": None if S["bpf_trim"] == ANY_TRIM else S["bpf_trim"], "description": S["bpf_description"]}


def _blueprint_maker(wide_button, fail):
    S = st.session_state
    if "bpf_pending" in S:  # a draft/revision made on the last click: load it before the fields are drawn
        spec, notes = S.pop("bpf_pending")
        _load_form(spec)
        S["bpf_notes"] = notes
    st.markdown("Describe a kind of book in plain words and iSpy drafts a **blueprint** for it: what each "
                "entry is made of, how many entries, how long, and how the AI should write them. Review it, run a "
                "free test build, then save it. It then appears in the **Book type** list.")
    st.caption("Blueprints make text books: chapters or one-page entries with headings, lists, tips, question and "
               "writing-line spaces and picture placeholders. Puzzle-style pages are built into the types above.")
    desc = st.text_area("What kind of book is it?", key="bp_desc", height=90,
                        placeholder="e.g. A fishing log book for beginners: one page per trip with date, place, weather, "
                                    "what was caught, what bait worked, and a few tips")
    if wide_button(st, "\u2728  Draft the blueprint", type="primary", disabled=len(desc.strip()) < 8):
        box = st.empty()
        with st.spinner("Designing the blueprint..."), llm.live(box.info, 180):
            try:
                S["bpf_pending"] = bpmaker.draft(desc)
                st.rerun()
            except Exception as e:  # noqa: BLE001
                fail(e, "Drafting the blueprint")
    if "bpf_loaded" not in S:
        _load_form({"label": "", "guide": ""})
        S["bpf_loaded"] = False
    if S.get("bpf_loaded"):
        for n in S.get("bpf_notes", []):
            st.caption("\u2139\uFE0F " + n)
        with st.container(border=True):
            st.markdown("**Blueprint** \u00b7 edit anything, then test and save")
            c1, c2, c3 = st.columns([3, 2, 1])
            c1.text_input("Name of this kind of book", key="bpf_label")
            c2.text_input("Each entry is called", key="bpf_unit", help="Day, Trip, Recipe, Lesson, Page...")
            c3.text_input("Icon", key="bpf_icon", max_chars=4)
            c1, c2, c3, c4 = st.columns(4)
            c1.number_input("Fewest entries", 1, 400, key="bpf_units_lo")
            c2.number_input("Most entries", 1, 400, key="bpf_units_hi")
            c3.number_input("Fewest words per entry", 0, 9000, step=10, key="bpf_words_lo")
            c4.number_input("Most words per entry", 0, 9000, step=10, key="bpf_words_hi")
            c1, c2, c3 = st.columns(3)
            c1.selectbox("Look", B.MOODS, key="bpf_mood", help="auto picks a look from the title and audience")
            c2.radio("Layout", ["flow", "page"], key="bpf_layout", horizontal=True,
                     help="flow: text runs over as many pages as it needs. page: exactly one printed page per entry.")
            c3.selectbox("Best trim size", [ANY_TRIM] + list(kdp.TRIMS), key="bpf_trim")
            c1, c2, c3, c4 = st.columns(4)
            c1.checkbox("Contents page", key="bpf_toc")
            c2.checkbox("Introduction", key="bpf_intro")
            c3.checkbox("Closing chapter", key="bpf_closing")
            c4.checkbox("Pictures", key="bpf_images")
            c1, c2, c3 = st.columns([2, 2, 3])
            c1.slider("Question prompts per entry", 0.0, 10.0, step=0.5, key="bpf_questions")
            c2.checkbox("Blank writing lines at the end", key="bpf_writing")
            c3.checkbox("Research facts on the web first", key="bpf_research")
            if S["bpf_research"]:
                st.text_input("What is researched?", key="bpf_research_what", help="e.g. fishing spot, product, destination")
            st.multiselect("Every entry must contain", B.BLOCK_NAMES, key="bpf_require",
                           help="heading, para, quote, prayer, list, tip, question, writing, meta, break, image")
            st.text_area("How the AI should write one entry", key="bpf_guide", height=130,
                         help="Name the pieces in order, e.g. a 'meta' block of quick facts, then three 'para' blocks, then a 'tip'.")
            st.text_input("Words that identify this kind of book in a title (comma separated)", key="bpf_keywords",
                          help="Used by 'Detect the book type from the title'.")
            st.text_area("Copyright-page disclaimer (optional)", key="bpf_copyright", height=70)
            st.text_input("One-line description (optional)", key="bpf_description")
            spec = _spec_from_form()
            bp, key, notes = B.sanitize(spec)
            if bp["layout"] == "page":
                st.caption("One entry per page: words are capped at 120 and the contents page, introduction and "
                           "closing chapter are left out.")
            b1, b2 = st.columns(2)
            if wide_button(b1, "\U0001F9EA  Run a free test build (no Groq)"):
                with st.spinner("Building a small sample book..."):
                    S["bpf_test"] = bpmaker.selftest(spec)
            if wide_button(b2, "\U0001F4BE  Save this blueprint", type="primary", disabled=not bp["label"].strip()):
                try:
                    k = B.save_custom(spec)
                    S["bpf_key"] = k
                    S["_toast"] = "Saved \u201c%s\u201d. Pick it as the Book type on the setup tab." % bp["label"]
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    fail(e, "Saving the blueprint")
            t = S.get("bpf_test")
            if t:
                if t["ok"]:
                    st.success("The test build worked: a sample book of %d pages was made from this blueprint." % t["pages"])
                    if t.get("pdf"):
                        st.download_button("Download the sample PDF", t["pdf"], file_name="blueprint sample.pdf",
                                           mime="application/pdf")
                    st.caption("The sample uses dummy text, so it only proves the layout works. The real writing "
                               "quality depends on the instructions above.")
                else:
                    st.error("The test build failed: " + "; ".join(t["problems"]))
            with st.expander("Ask the AI to change it"):
                chg = st.text_input("What should change?", key="bpf_change", placeholder="e.g. make each entry shorter and add a quote")
                if st.button("Revise", disabled=len(chg.strip()) < 4):
                    with st.spinner("Revising..."):
                        try:
                            new, notes2 = bpmaker.draft(S["bpf_description"] or S["bpf_label"] or "book", current=spec, change=chg)
                            new["key"] = S.get("bpf_key", new["key"])
                            S["bpf_pending"] = (new, notes2)
                            st.rerun()
                        except Exception as e:  # noqa: BLE001
                            fail(e, "Revising the blueprint")
    mine = {k: v for k, v in B.BLUEPRINTS.items() if v.get("custom")}
    st.markdown("**Your saved blueprints (%d)**" % len(mine))
    if not mine:
        st.caption("None yet.")
    for k, bp in mine.items():
        with st.expander("%s  %s" % (bp.get("icon") or "\U0001F9E9", bp["label"])):
            st.caption(bp.get("description") or "")
            st.write("%s \u00b7 %d-%d %ss \u00b7 %d-%d words each%s" % (
                "One page per entry" if bp["layout"] == "page" else "Flowing text", *bp["units"], bp["unit"].lower(),
                *bp["words"], " \u00b7 with pictures" if bp.get("images") else ""))
            users = bpmaker.used_by(k)
            c1, c2 = st.columns(2)
            _btn(c1, "Edit", key="bpe_" + k, on_click=_load_form, args=({**bp, "key": k},))
            if _btn(c2, "Delete", key="bpd_" + k, disabled=bool(users),
                    help=("Used by: " + ", ".join(users)) if users else None):
                B.delete_custom(k)
                st.rerun()
            if users:
                st.caption("Used by %s, so it can't be deleted." % ", ".join(users))


# ======================= Tools tab: preset manager =======================
def _pm_save(sel, NEW, name, data):
    """Button callbacks run before the page is redrawn, so they may change the selector's value."""
    S = st.session_state
    try:
        if sel != NEW and name.strip() != sel:
            presets.delete(sel)  # renamed
        saved = presets.save(name, data)
        S["pm_sel"] = saved
        S["_toast"] = "Saved the \u201c%s\u201d preset." % saved
    except ValueError as e:
        S["_pm_error"] = str(e)


def _pm_delete(sel, NEW):
    presets.delete(sel)
    st.session_state["pm_sel"] = NEW
    st.session_state["_toast"] = "Deleted the \u201c%s\u201d preset." % sel


def _preset_manager(wide_button, styles):
    pr = presets.load()
    NEW = "\uFF0B New preset"
    sel = st.selectbox("Preset", [NEW] + list(pr), key="pm_sel", label_visibility="collapsed")
    p = pr.get(sel, {})
    k = "pm_%s_" % sel
    name = st.text_input("Preset name (your pen name works well)", value="" if sel == NEW else sel, key=k + "name")
    c1, c2 = st.columns(2)
    author = c1.text_input("Author / pen name", value=p.get("author", ""), key=k + "author")
    cur = p.get("style", styles[0])
    sty = c2.selectbox("Writing style", styles, index=styles.index(cur) if cur in styles else len(styles) - 1, key=k + "sty")
    style = st.text_input("Describe the style", value="" if cur in styles else cur, key=k + "sty2") if sty == CUSTOM_STYLE else sty
    c1, c2, c3 = st.columns(3)
    trims = list(kdp.TRIMS)
    trim = c1.selectbox("Trim size", trims, index=trims.index(p["trim"]) if p.get("trim") in trims else 3, key=k + "trim")
    fmt = c2.radio("Output format", ["PDF", "DOCX", "Both"], index=["PDF", "DOCX", "Both"].index(p.get("format", "PDF")),
                   horizontal=True, key=k + "fmt")
    pad = c3.checkbox("Add Notes pages if short", value=p.get("pad_notes", True), key=k + "pad")
    lo, hi = p.get("pages", (100, 140))
    pages = st.slider("Page range", kdp.MIN_PAGES, 600, (max(kdp.MIN_PAGES, lo), min(600, hi)), step=2, key=k + "pages")
    out_dir = st.text_input("Save finished manuscripts to", value=p.get("out_dir", ""), key=k + "out")
    c1, c2 = st.columns(2)
    q = c1.number_input("Lines under each question", 1, 15, p.get("q_lines", 4), key=k + "q")
    w = c2.number_input("Lines for free-write spaces", 1, 25, p.get("w_lines", 6), key=k + "w")
    house = st.text_area("House style rules", value=p.get("house_style", ""), key=k + "house", height=90)
    art = st.text_input("Illustration style (added to every image prompt)", value=p.get("art_style", ""), key=k + "art")
    dp = p.get("design_prefs", {})
    with st.expander("Fonts and margins for this pen name (optional)"):
        st.caption("Narrow the choices for new designs. Leave empty for fully random designs. Every book still gets a "
                   "different look from all your other books.")
        bodies = st.multiselect("Body fonts to use", list(fonts.BODY), default=dp.get("bodies", []), key=k + "bodies")
        disp = st.multiselect("Heading fonts to use", list(fonts.DISPLAY) + ["(body bold)"], default=dp.get("displays", []),
                              key=k + "disp")
        fix = st.checkbox("Use the same margins in every book", value=any(x in dp for x in ("outer", "top", "bottom")),
                          key=k + "fix")
        m1, m2, m3 = st.columns(3)
        outer = m1.number_input("Outside margin (in)", .3, 1.5, float(dp.get("outer", .6)), step=.05, key=k + "outer", disabled=not fix)
        top = m2.number_input("Top margin (in)", .3, 1.5, float(dp.get("top", .75)), step=.05, key=k + "top", disabled=not fix)
        bottom = m3.number_input("Bottom margin (in)", .3, 1.5, float(dp.get("bottom", .8)), step=.05, key=k + "bottom", disabled=not fix)
        st.caption("The inside margin always follows KDP's page-count rule.")
    prefs = {"bodies": bodies, "displays": disp}
    if fix:
        prefs.update(outer=outer, top=top, bottom=bottom)
    data = {"author": author, "style": style, "trim": trim, "pages": list(pages), "format": fmt, "out_dir": out_dir,
            "house_style": house, "q_lines": int(q), "w_lines": int(w), "pad_notes": pad, "art_style": art,
            "design_prefs": prefs}
    b1, b2 = st.columns(2)
    _btn(b1, "Save preset", type="primary", disabled=not name.strip(), key="pm_save",
         on_click=_pm_save, args=(sel, NEW, name, data))
    if sel != NEW:
        _btn(b2, "Delete this preset", key="pm_delete", on_click=_pm_delete, args=(sel, NEW))
    if st.session_state.get("_pm_error"):
        st.error(st.session_state.pop("_pm_error"))


def _ai_connection(wide_button):
    st.markdown("iSpy can write with **Gemini** (Google) and **Groq**. It uses whichever keys are in the `.env` "
                "file, tries them in order, and moves on by itself when one runs out of its free daily allowance.")
    if llm.mock_on():
        st.info("Test mode is switched on in the sidebar, so no real AI is used. Switch it off to test the connections.")
        return
    keys = {p: llm._has_key(p) for p in ("gemini", "groq")}
    c1, c2 = st.columns(2)
    c1.metric("Gemini key", "found" if keys["gemini"] else "missing")
    c2.metric("Groq key", "found" if keys["groq"] else "missing")
    chain = llm._chain()
    st.write("**Order used:** " + "  \u2192  ".join("`%s`" % m for m in chain))
    st.caption("Writing starts with the first one. When its daily allowance is used up, the next one takes over. "
               "Web research for travel and product guides always uses Groq.")
    if wide_button(st, "\U0001F50C  Test the connections", type="primary"):
        with st.spinner("Asking each service a tiny question..."):
            res = llm.test_providers()
        for r in res:
            if r["ok"]:
                st.success("**%s** (%s): %s" % (r["provider"], r["model"], r["message"]))
            elif "No key" in r["message"]:
                st.caption("%s: %s" % (r["provider"], r["message"]))
            else:
                st.error("**%s** (%s): %s" % (r["provider"], r["model"] or "-", r["message"]))
    with st.expander("Settings you can put in the .env file"):
        st.code("GEMINI_API_KEY=your_gemini_key\n"
                "# GEMINI_MODEL=      (leave empty: iSpy picks the newest Flash model your key can use)\n"
                "# LLM_PRIMARY=groq   (try Groq first instead of Gemini)\n"
                "# GEMINI_MIN_GAP=4   (seconds between Gemini requests)\n"
                "# GROQ_FALLBACK_MODELS=openai/gpt-oss-20b,llama-3.3-70b-versatile", language="text")
        st.caption("Restart iSpy after changing the .env file.")


def tools_tab(wide_button, fail, styles):
    t1, t2, t3 = st.tabs(["\U0001F9E9  Blueprint maker", "\U0001F3AD  Pen-name presets", "\U0001F50C  AI connection"])
    with t1:
        _blueprint_maker(wide_button, fail)
    with t2:
        _preset_manager(wide_button, styles)
    with t3:
        _ai_connection(wide_button)


def describe_activity(kind, dt):
    """One readable line about an activity page (Write tab, 'Read a part')."""
    if kind == "dots":
        return "%s: %d dots" % (dt["shape"].title(), dt["n"])
    if kind == "trace":
        return "Trace %s: %s" % (dt["mode"], ", ".join(dt["items"]))
    if kind == "count":
        return "Count: " + ", ".join("%d %s" % (g["count"], g["shape"]) for g in dt["groups"])
    if kind == "odd":
        return "%d rows, the odd one differs by %s" % (len(dt["rows"]), dt["diff"])
    if kind == "pattern":
        return "%d patterns: %s" % (len(dt["rows"]), ", ".join(r["pattern"] for r in dt["rows"]))
    if kind == "match":
        return "Match %d pairs (%s)" % (len(dt["left"]), "count to number" if dt["mode"] == "count" else "shapes")
    return ""

BOOKFORGE - PHASE 3 + 4 UPDATE
==============================
HOW TO INSTALL
1. Close the BookForge window (the black start.bat window).
2. Unzip this file INTO your BookForge folder and say yes to "replace files".
   (app.py goes next to start.bat; everything else goes into the forge folder.)
3. Double-click start.bat again. No new libraries are needed.

NOTE: the app.py you uploaded did not have the "Generate images" (Cloudflare) section and
forge/imagegen.py was not in the upload, so this app.py is built on what you uploaded.
If you already installed that update, do NOT overwrite your app.py: send it to me and I will merge.

NEW BOOK TYPES (Book type list)
- Coloring book: one picture per page, optional blank page behind each picture, "This book belongs to"
  page, optional titles/captions. Pictures come from the Art list like the I Spy book.
- Kids activity book: dot-to-dot, tracing (letters, numbers, words, lines, shapes), counting, odd one out,
  patterns, matching, mazes, word search. All built and re-checked in code, answers at the back.
- Guided journal, Daily affirmations, Children's joke & riddle book.

AI BLUEPRINT MAKER (Tools tab)
Describe any niche in plain words -> the AI drafts a blueprint -> you edit it -> run a free test build ->
save. It then appears in the Book type list, and "Detect the book type from the title" can pick it.

PEN-NAME PRESETS
Book setup tab: "Pen-name presets" saves author, style, trim, page range, output folder, house rules,
writing lines, art style and your favourite fonts/margins, and applies them to any new book in one click.
Edit them on the Tools tab. Every book still gets its own unique interior design.

KDP PRE-FLIGHT (Design & export tab, and a .txt report saved beside every build)
Checks title length, page count, gutter and margins, embedded fonts, picture placeholders and picture
resolution (dpi), leftover placeholder text, review requests, repeated paragraphs, widow pages, puzzle
solver re-check, your workbook rules (4 / 6 writing lines, page numbers only), plus cover size and
spine width for the real page count, and a reminder about KDP's AI-content question.

BUGS FIXED AND SPEEDS
- Word (DOCX) export of puzzle/I Spy books: 86 s -> 34 s first build, ~5 s on later builds (pages are cached).
- Notes pages in the Word file each created an extra blank page: fixed.
- Writing never asked for fewer than 150 words per part (broke short entries): fixed.
- Page planner promised 1 page per entry when heading + writing lines could not fit: fixed.
- Saves are now crash-safe (a half-written file can no longer break the app); damaged files are set aside.
- Sidebar no longer re-reads every written part on every click; Write tab reads each file once.
- PDF of books without a contents page is built in one pass instead of two.
- "How to Solve" page overflowed with many puzzle kinds: now fits automatically.

FILES: changed app.py + forge/{blueprints,books,build,design,docx_out,mock,pdf,puzzles,pzbook,pzdraw}.py
       new forge/{actpuz,actdraw,bpmaker,preflight,presets,ui_extra,util}.py

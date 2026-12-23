# Project memory — at1viewer tool

Last updated: 2026-12-23. This file covers ONLY the at1viewer tool (decoder + GUI).
Hardware/project context lives elsewhere (separate session, separate file in ~/ai).

## What this is

- `/Users/kachlera/ai/at1viewer` — git repo (GitHub `git@github.com:psykok/at1viewer.git`, branch `main`,
  remote tracks origin/main). Decodes Audio Precision System One `.at1` files:
  - `at1view.py` — decoder + CLI (`csv` subcommand). Public API: `At1File` with
    `traces`, `funcs`, `comments`, `trace_funcs[cyc][ti]`, `sweep` (dict with `start_hz`/`stop_hz`), `title`, `notes`, `eq_path`.
  - `at1gui.py` — Tkinter GUI (classes `At1Gui`, `At1Tab`; NOT At1App/AT1File).
  - `METADATA.md` — full `.at1` format catalog. `README.md` — user docs.
- **Originals on /Volumes/data/Sav/Apwin/ must NEVER be modified** — work on local copies in the repo.
  17+ `.at1` files live in the repo (gitignored; `Last.at1` appeared 2026-12-23, user's own).

## Git state

- HEAD `fcf7c33` pushed ("GUI: canvas-drawn icon buttons in the action bar").
- History: `44870d7` initial → `c4bbd52` screenshot → `a8c7a16` wheel-zoom/sash/comments → `e39ba09` hover+zoom-strip → `0dfeffe` AGENTS.md docs → `3aa480b` cursors → `3503012` AGENTS.md docs → `6a1283b` bold line + PNG export → `c9db8a5` AGENTS.md docs → `65d3142` PDF export → `fcf7c33` icon buttons.
- Commit identity (repo-local): `psykok <psykok@users.noreply.github.com>`.
- `.gitignore` excludes `*.at1`, `*.csv`, `__pycache__/`.
- Workflow rule: **commit + push only after the user confirms a feature works** (test in the running GUI first).

## Decoder facts (proven on all 17 files)

- `.at1` OLE decode is the data path (WMF abandoned).
- Record layout: uniform "Variant B" (25 B stride, flag `0x03` = first record of cycle); Variant A kept as auto-detected fallback.
- Column0 = frequency axis; freq-type files have per-file constant scale c (0.628902 / 0.859611) — decoder must NOT assume c==1.
  Scale-detection filter: `r[2] > 0 and math.isfinite(r[1]) and abs(r[1]) < 500`.
- Dual-trace GraphInfo carries TWO entries per cycle: type-1 `Anlr.Ampl (2-Ch.)` + type-2 `Anlr.Level A`.
- SweepInfo labels: sweep DESCENDS 100 kHz → 10 Hz (THD) / 20 Hz (freq), step ratio ~0.8318.
- `emt_039_freq.at1` + `emt_039_thd.at1` are the primary visual-confirmation files.

## GUI features (all user-confirmed working)

Multi-tab per file (✕ close), Hide/Show all, action bar + top menu, dark/light theme
(AP-style plot: black bg, 5 dB majors + minors), AP-style trace table (Sweep | Trace | Color |
Line Style | Thick | Data | Axis | Comment | **Cur 1 | Cur 2**; ✕ toggle, row select, zebra rows,
scroll, full-text Comment cells, dynamic column widths), note strip + EQ banner, hover crosshair
(**selected row only**: `sweep nb | trace nb | value`, values right-aligned in trace colour —
snaps to nearest measured point), **fixed cursors** (Cur 1/Cur 2 buttons place at geometric
centre of visible range; drag within 6 px of the line; out-of-range kept but hidden; the two
table columns show every trace's value at each cursor via log10(f) interpolation between sweep
points, live while dragging — `tab.cursors = [None, None]` per tab, `_cur_value` ~652), plot zoom
(drag band, wheel, trackpad gesture around cursor; double-click reset), **zoom-overview strip**
(`zbar`, ZBAR_H=14 px, under plot only while zoomed; drag pans, click outside jumps, clamped to
full range), resizable graph/table sash (SASH_H=7, double-click = auto), window title without
file name, opens empty with no file argument. Legend scrollbar is packed into `legend` above the
header (not inside the body canvas) so header/body widths stay aligned when it appears.
**Selected row's trace drawn bold** (4 px vs 2 px; `row_select()` re-strokes via `draw()`).
**PNG export** ("Export PNG…" action bar + File menu + Cmd+Shift+E; `At1Tab.render_png(width=2400,
ss=3)` / `export_png()`): mirrors `draw()` at export px, 3× supersampled + LANCZOS downscale for
anti-aliasing; selected+visible row → that trace alone (bold, y-range from it, `*_sel.png`);
Pillow imported lazily with install-hint error dialog; renders before asking for filename so
"nothing to export" never opens a dead-end save dialog.
**PDF export** (Cmd+Shift+P; `export_pdf()`): same render pipeline saved as a 2-page PDF via
Pillow (`img.save(path, "PDF", save_all=True, append_images=[table_img], resolution=200)`);
page 1 = graph, page 2 = trace table (`render_table()`); table-only PDF when all rows hidden.
**Icon action bar**: all action-bar buttons except Cur 1/Cur 2 (kept as text) are canvas-drawn
vector icons — `_icon_btns` list + `_icon_label()` factory + `_draw_icon(cv)`; kinds: folder
(Open…), eye (Show all), eye_off (Hide all), zoom (Reset zoom = magnifier with page inside),
png/pdf (page with folded corner + bold Helvetica size-8 label), moon (dark mode; cut-out oval
uses button bg so every icon redraws on hover/theme change via `apply_theme()`).  Canvas 36×30
(`ICON_W/ICON_H`), 16×16 design grid scaled 1.5× and centred (png/pdf pages use raw full-canvas
coords); whole canvas is the hit target; hover repaints + shows `hint` in the status bar
(save/restore previous status text).  macOS draws tk.Button natively (Aqua) ignoring bg/fg —
all chrome is label/canvas-based (`_chrome_label`).

## Test suites (headless, in /private/var/folders/z3/0tz0gb491rb829mwfkbp05_h0000gn/T/opencode/)

`at1_geometry_check.py` (94), `at1_zoom_check.py` (30), `at1_hover_check.py` (21),
`at1_zbar_check.py` (38), `at1_sash_check.py` (32), `at1_smoke.py`, `at1_notebar_check.py`,
`at1_render_all.py` (all files), `at1_startup_check.py`, `at1_cursor_check.py` (42),
`at1_export_check.py` (33), `at1_pdf_check.py` (28).
**All 12 green as of HEAD.**
Run: `cd <dir> && /opt/homebrew/bin/python3.14 -u <suite>.py`.
Note: this temp dir may be wiped by the OS — if suites are missing, recreate from the check
patterns below (fake `tk.Event()` objects, direct handler calls, real mapped GUI).

## Environment quirks (critical)

- Python: MUST use `/opt/homebrew/bin/python3.14 -u` (olefile 0.47, Tk 9.1.0, Pillow 13.0.0 in
  user site — installed with `pip install --user --break-system-packages Pillow`; Homebrew py
  blocks plain pip installs, PEP 668).
  `/usr/bin/python3` (3.9.6 Apple Tk 8.5) renders blank — `at1gui.py` has a re-exec guard.
- PNG-export tests: LANCZOS downscale blends edge pixels, so exact-colour assertions must render
  with `ss=1`; AA is verified by colour-count growth at default `ss=3`. Paired traces (Ampl vs
  Level A) differ by <0.2 dB — on a raster the later-drawn line can fully cover its twin (the Tk
  canvas still lists both fills); check per-row via selected single-trace renders.
- Headless GUI tests: do NOT `withdraw()`; `gui.tabs` is populated by `_initial_open` via
  `root.after_idle` — call `root.update()` after `At1Gui(root)` BEFORE touching `gui.tabs[0]`.
  Pattern: `sys.argv=['at1gui', FILE]; root=tk.Tk(); gui=At1Gui(root); root.update();
  tab=gui.tabs[0]; gui.select_tab(tab); tab.draw(); root.update()`.
- Background-shell pitfall: passing `timeout` to a background GUI launch kills it when elapsed —
  launch GUIs with no timeout.
- Tk 9 facts: macOS trackpad = `<TouchpadScroll>`; `event.delta` low 16 bits = dy sign-extended;
  `tk.Event()` takes NO kwargs (set attributes after); `event_generate` accepts `rooty=` but
  coordinate kwargs suppress dispatch; `<Double-Button-1>` cannot be event_generated (verify via `bind()`);
  Tk does NOT bubble child-widget events to parent bindings (bind both sash frame and grip canvas).
- Tk font facts: bold weight is `tk.font.BOLD` (there is NO `tk.BOLD`); negative `size` in
  `tkfont.Font` = pixel height; Helvetica bold width of "PNG": size 6 → 17 px, size 8 → 24 px
  (icon-bar label font is size 8, page interior ~29 px).
- Pack order in `At1Tab.__init__` (side=BOTTOM, later = higher on screen): legend → sash → notebar →
  (zbar, packed dynamically only while zoomed) → plot (fill=BOTH expand).
- Fonts: `gui.font` Helvetica 11, `gui.small` Helvetica 9 (table cells + tooltip — measure with same font).
- Edit-tool hazard: some unicode lines (em-dash) fail exact match — patch via python heredoc if needed.
- GUI restart: `kill <PID>`, then `/opt/homebrew/bin/python3.14 -u at1gui.py` in background from the repo dir.
- macOS TCC: osascript System Events lacks assistive access (-1719); window capture only via
  `capwin.py` (ctypes CGWindowList + `screencapture -l`).

## Open tool threads / next candidates

1. **#4** per-cycle summary panel (GUI).
2. **#6** SweepInfo deep-dive (160 B variant + timestamp tail).
3. **#7** marker-record content probe.
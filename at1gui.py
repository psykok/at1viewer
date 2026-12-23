#!/usr/bin/env python3
"""at1gui.py — Tkinter GUI for Audio Precision System One .at1 files.

Multiple .at1 files can be open at once, one per tab:

  - action bar (top)      icon buttons: Open…, Show all, Hide all,
                          Reset zoom, Export PNG…, Export PDF…, Dark
                          mode (hover shows the label); Cur 1 / Cur 2
                          stay text buttons
  - tab strip             one tab per file, titled by file name, ✕ closes
  - plot, note strip and an AP-style trace table at the bottom
    (Sweep | Trace | Color | Line Style | Thick | Data | Axis | Comment
    | Cur 1 | Cur 2);
    click ✕ to show/hide a trace, click a row to select it
  - drag on the plot      zoom to a frequency range
  - wheel / trackpad over plot: zoom around the cursor frequency
  - double-click plot     reset zoom
  - zoom strip under plot (while zoomed): shows the zoom window inside
    the full sweep range; drag it left/right to pan, click outside the
    window to jump there
  - drag the sash above the table: resize table vs. plot; double-click
    the sash to restore the automatic height
  - hover on the plot     crosshair: sweep no., trace no., value
  - Cur 1 / Cur 2         fixed frequency cursors (action-bar buttons):
                          drag them on the plot; the table's Cur columns
                          show every trace's value at each cursor
  - Export PNG            saves the plot as a 2400-px-wide PNG; with a
                          row selected, exports that trace alone
  - Export PDF            two-page PDF: the plot (same rules as PNG)
                          and the full trace table
  - Cmd+O open / Cmd+W close tab / Cmd+E export CSV / Cmd+Shift+E export
    PNG / Cmd+Shift+P export PDF

Run:  python3 at1gui.py [FILE.at1 ...]
Requires: olefile (see at1view.py); Pillow for PNG/PDF export
"""
import math
import os
import sys

# Apple's system python (3.9 / Tk 8.5) shows blank, undrawn windows on recent
# macOS. If we were started with it (terminal `python3`, double-click, ...),
# transparently re-exec under a modern interpreter before tkinter is touched.
if sys.version_info < (3, 10):
    for _cand in ("/opt/homebrew/bin/python3.14", "/opt/homebrew/bin/python3",
                  "/usr/local/bin/python3.14", "/usr/local/bin/python3"):
        if os.path.isfile(_cand):
            os.execv(_cand, [_cand] + sys.argv)

import tkinter as tk
import tkinter.font
from tkinter import filedialog, messagebox

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from at1view import At1File, cmd_csv

PALETTE = [
    "#e6194B", "#3cb44b", "#4363d8", "#f58231", "#911eb4",
    "#42d4f4", "#f032e6", "#6c8b00", "#f0329d", "#469990",
    "#9a6324", "#800000", "#000075", "#808000", "#505050",
    "#1f77b4", "#d62728",
]
# brighter variants of the same hues for the dark (AP-style) theme
PALETTE_DARK = [
    "#ff6b6b", "#5ce65c", "#6b8bff", "#ffab5c", "#c86bff",
    "#5cd6ff", "#ff6bdc", "#a3cc2e", "#ff6bba", "#5cbdb3",
    "#c99a5c", "#d45c5c", "#7c7cff", "#cccc5c", "#9a9a9a",
    "#5c9ce6", "#ff5252",
]
THEMES = {
    "light": {
        "win": "#f0f0f0", "plot_bg": "#ffffff", "legend_bg": "#f4f4f4",
        "row_alt": "#e7e7e7",
        "grid_major": "#c9c9c9", "grid_minor": "#ececec",
        "axis": "#444444", "frame": "#888888",
        "empty": "#999999", "hint": "#666666",
        "hover": "#e2e2e2",
        "legend_text": "#000000", "row_off": "#c8c8c8",
        "row_off_text": "#999999",
        "header_bg": "#e4e4e4", "header_fg": "#222222",
        "cell_line": "#d4d4d4", "select_bg": "#316ac5", "select_fg": "#ffffff",
        "cross": "#666666", "box_fill": "#ffffe5", "box_outline": "#999999",
        "box_text": "#000000", "box_sub": "#333333", "band": "#3cb44b",
        "cur1": "#1565c0", "cur2": "#e65100",
    },
    "dark": {
        "win": "#2b2b2b", "plot_bg": "#000000", "legend_bg": "#1a1a1a",
        "row_alt": "#242424",
        "grid_major": "#5a5a5a", "grid_minor": "#262626",
        "axis": "#c8c8c8", "frame": "#777777",
        "empty": "#8a8a8a", "hint": "#9a9a9a",
        "hover": "#3d3d3d",
        "legend_text": "#eeeeee", "row_off": "#444444",
        "row_off_text": "#777777",
        "header_bg": "#3a3a3a", "header_fg": "#e8e8e8",
        "cell_line": "#333333", "select_bg": "#2f6fb4", "select_fg": "#ffffff",
        "cross": "#aaaaaa", "box_fill": "#262626", "box_outline": "#777777",
        "box_text": "#ffffff", "box_sub": "#cccccc", "band": "#42d442",
        "cur1": "#64b5f6", "cur2": "#ffb74d",
    },
}
PALETTES = {"light": PALETTE, "dark": PALETTE_DARK}
# AP-style color names shown in the Color column (parallel to PALETTE)
COLOR_NAMES = [
    "Red", "Green", "Blue", "Orange", "Violet", "Cyan", "Magenta", "Olive",
    "Pink", "Teal", "Brown", "Maroon", "Navy", "Olive", "Gray", "Sky",
    "Crimson",
]
ML, MR, MT, MB = 62, 14, 12, 34   # plot margins: left/right/top/bottom
ROW_H = 24        # target height of one trace-list row (px)
MAX_ROWS = 7      # trace rows visible before the list scrolls vertically
SASH_H = 7        # draggable separator above the trace table (px)
MIN_PLOT_H = 140  # plot keeps at least this much height while resizing
ZBAR_H = 14       # zoom-overview strip below the plot (px)
CUR_GRAB = 6      # press within this many px of a cursor line grabs it
# trace-list table columns, like the AP original: (header, min width px).
# The Comment column absorbs extra width when the table is stretched;
# the two cursor columns are fixed width.
COLS = [
    ("", 30),          # toggle cell (AP shows a blue checkbox header)
    ("Sweep", 52),
    ("Trace", 46),
    ("Color", 96),
    ("Line Style", 72),
    ("Thick", 42),
    ("Data", 170),
    ("Axis", 44),
    ("Comment", 170),
    ("Cur 1", 64),
    ("Cur 2", 64),
]


def db_ticks(lo, hi, major_step=5.0):
    """Y ticks in dB, AP-style: 5 dB majors, adaptive when zoomed in."""
    span = hi - lo
    if span <= 0:
        return [lo], major_step
    # adapt step so we get a readable tick count (~4..22 majors)
    step = major_step
    while span / step > 22:
        step *= 2.0
    while span / step < 4:
        step /= 2.0
    out = []
    t = math.ceil(lo / step) * step
    while t <= hi + 1e-9:
        out.append(round(t, 6))
        t += step
    return out, step


def fmt_hz(f):
    return f"{f:g}"


def fmt_axis(f):
    """Compact axis label: 10k, 250, 1.5k ..."""
    if f >= 1000:
        return f"{f / 1000:g}k"
    return f"{f:g}"


def touchpad_dy(raw):
    """Decode the vertical component of a Tk 9 <TouchpadScroll> delta.

    Tk 9 on macOS (and Windows) delivers trackpad gestures as
    <TouchpadScroll> instead of <MouseWheel>, and packs two signed
    16-bit values into event.delta: low 16 bits = dy, high 16 = dx,
    each sign-extended.  So 0xFFE2 means dy = -30."""
    dy = raw & 0xFFFF
    if dy >= 0x8000:
        dy -= 0x10000
    return dy


def zoom_factor(raw):
    """Zoom factor from a signed wheel-like delta, for plot zooming.

    One full notch (|raw| = 120) zooms 1.25x; trackpad pixel deltas
    (~±40 per event) scale proportionally so gestures feel smooth
    instead of stepping.  1-unit events (some Aqua builds) count as a
    full notch.  Per-event exponent is capped at ±2 notches so a fast
    flick cannot overshoot into absurd ranges."""
    if raw == 0:
        return 1.0
    e = raw / 120.0
    if abs(raw) <= 2:
        e = math.copysign(1.0, raw)
    return 1.25 ** max(min(e, 2.0), -2.0)


class At1Tab(tk.Frame):
    """One open .at1 file: trace list + plot pane and all of its state."""

    def __init__(self, master, gui, at1):
        super().__init__(master, bg=gui.t["win"])
        self.gui = gui
        self.at1 = at1
        # one legend row per (cycle, data-column) pair — the AP table lists
        # Sweep | Trace | Color | ... | Comment, one row per data series
        self.rows = []                  # (cyc, trace_idx, label)
        for cyc in range(at1.ncyc):
            for ti in range(len(at1.traces)):
                # base label = analyzer function (e.g. "Anlr.THD+N Ratio");
                # _row_func gives the per-trace function (dual-trace files
                # list Ampl + Level); the comment is appended separately —
                # names[] prefers the comment and would print it twice.
                lab = f"cy{cyc + 1:2d}  {self._row_func(cyc, ti)}"
                if len(at1.traces) > 1:
                    lab += f"  ch{ti + 1}"
                if at1.comments[cyc]:
                    lab += f"  {at1.comments[cyc]}"
                self.rows.append((cyc, ti, lab))
        self.visible = [True] * len(self.rows)
        self.zoom = None            # (f_lo, f_hi) or None = full range
        self._cross = []            # crosshair item ids
        self._band = None           # rubber-band rectangle id
        self._band_x0 = 0
        self._geo = None
        self.cursors = [None, None]   # fixed cursor frequencies (Hz),
        self._cur_drag = None         # None = no cursor drag in progress
        self._cur_cells = [[], []]    # per-cursor table cells, by row index
        self.t = gui.t
        self.pal = gui.pal

        # trace list table at the very bottom, styled like the AP original:
        # frozen column header + scrolling body with one row per data series
        # (toggle | Sweep | Trace | Color | Line Style | Thick | Data |
        # Axis | Comment). Height is capped at MAX_ROWS rows so the list can
        # never squeeze the plot; longer lists scroll vertically (scrollbar
        # + mouse wheel). Click the toggle cell to show/hide a trace, click
        # anywhere else on the row to select it (AP-style blue highlight).
        # Packed first (side=BOTTOM) so it ends up below the note strip.
        self._legend_w = -1
        self._selected = -1           # selected table row index (-1 = none)
        self._rows_widgets = []       # per-row widget lists, for rebuilds
        self._list_px = None          # sash-set table body height (None = auto)
        self._sash_y0 = None          # drag baseline (root y at press)
        self._sash_h0 = 0             # canvas height at press
        self._sash_plot0 = 0          # plot height at press
        self.legend = tk.Frame(self, bg=self.t["legend_bg"],
                               highlightthickness=1,
                               highlightbackground=self.t["grid_major"],
                               highlightcolor=self.t["grid_major"])
        self.legend.pack(side=tk.BOTTOM, fill=tk.X)
        self.legend_header = tk.Frame(self.legend, bg=self.t["header_bg"])
        self.legend_header.pack(side=tk.TOP, fill=tk.X)
        self.legend_body = tk.Frame(self.legend, bg=self.t["legend_bg"])
        self.legend_body.pack(side=tk.TOP, fill=tk.X)
        # The scrollbar is a child of legend (not legend_body) and packs
        # before the header, so header and body share the same reduced
        # width and their columns stay aligned while it is visible.
        self.legend_scroll = tk.Scrollbar(self.legend, orient=tk.VERTICAL)
        self.legend_canvas = tk.Canvas(
            self.legend_body, bg=self.t["legend_bg"], highlightthickness=0,
            yscrollcommand=self.legend_scroll.set)
        self.legend_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.legend_scroll.configure(command=self._legend_scroll)
        self.legend_list = tk.Frame(self.legend_canvas,
                                    bg=self.t["legend_bg"])
        self._list_item = self.legend_canvas.create_window(
            0, 0, window=self.legend_list, anchor=tk.NW)
        self.legend_canvas.bind("<Configure>", self._legend_configure)
        self._bind_wheel(self.legend_canvas)

        # Draggable sash above the trace table: drag up/down to trade height
        # between the table and the plot, double-click to restore the
        # automatic capped height. Packed (side=BOTTOM) right after the
        # legend so it lands between the note strip and the table.
        self.sash = tk.Frame(self, bg=self.t["win"], height=SASH_H)
        self.sash.pack(side=tk.BOTTOM, fill=tk.X)
        self.sash.pack_propagate(False)     # keep the fixed 7 px frame
        self._sash_grip = tk.Canvas(self.sash, bg=self.t["win"],
                                    highlightthickness=0)
        self._sash_grip.pack(fill=tk.BOTH, expand=True)
        self._sash_grip.bind("<Configure>", lambda e: self._draw_sash_grip())
        try:
            self.sash.configure(cursor="sb_v_resize")
        except tk.TclError:
            self.sash.configure(cursor="double_arrow")
        # Pointer events land on the grip canvas (it covers the whole
        # frame) — Tk does not bubble child events to parent bindings —
        # so bind the drag handlers on the canvas as well as the frame.
        for w in (self.sash, self._sash_grip):
            w.bind("<ButtonPress-1>", self._sash_press)
            w.bind("<B1-Motion>", self._sash_move)
            w.bind("<Double-Button-1>", self._sash_reset)
        self._draw_sash_grip()

        # GeepChassis strip below the plot: graph title + operator note,
        # plus an EQ banner (EQMan) showing the active curve file
        self.notebar = tk.Frame(self, bg=self.t["win"])
        self.note_top = tk.Frame(self.notebar, bg=self.t["win"])
        self.note_title = tk.Label(self.note_top, bg=self.t["win"],
                                   fg=self.t["axis"], font=self.gui.font,
                                   anchor=tk.W, justify=tk.LEFT)
        self.eq_label = tk.Label(self.note_top, bg=self.t["win"],
                                 fg=self.t["band"], font=self.gui.font,
                                 anchor=tk.W, justify=tk.LEFT)
        self.note_text = tk.Label(self.notebar, bg=self.t["win"],
                                  fg=self.t["legend_text"], font=self.gui.small,
                                  anchor=tk.W, justify=tk.LEFT)
        self.note_text.bind(
            "<Configure>",
            lambda e: self.note_text.configure(
                wraplength=max(e.width - 16, 200)))
        if self.at1.title or self.at1.notes or self.at1.eq_path:
            self.note_top.pack(fill=tk.X, padx=8, pady=(3, 0))
            self.note_text.pack(fill=tk.X, padx=8, pady=(0, 4))
            self.notebar.pack(side=tk.BOTTOM, fill=tk.X)
        self.update_notebar()

        # Zoom-overview strip directly below the plot: while zoomed it
        # shows where the zoom window sits inside the full sweep range;
        # drag it left/right to pan the window (click outside the window
        # jumps the window there). Packed (side=BOTTOM) after the note
        # strip; only mapped while a zoom is active.
        self.zbar = tk.Canvas(self, bg=self.t["win"], height=ZBAR_H,
                              highlightthickness=0)
        self._zbar_off = None       # log-units from window left to grab
        self.zbar.bind("<Configure>", lambda e: self._update_zbar())
        self.zbar.bind("<ButtonPress-1>", self._zbar_press)
        self.zbar.bind("<B1-Motion>", self._zbar_move)
        self.zbar.bind("<ButtonRelease-1>", self._zbar_release)

        self.plot = tk.Canvas(self, bg=self.t["plot_bg"],
                              highlightthickness=0)
        self.plot.pack(fill=tk.BOTH, expand=True)

        p = self.plot
        p.bind("<Configure>", lambda e: self.draw())
        p.bind("<Motion>", self.on_motion)
        p.bind("<Leave>", lambda e: self.clear_cross())
        p.bind("<ButtonPress-1>", self.band_start)
        p.bind("<B1-Motion>", self.band_move)
        p.bind("<ButtonRelease-1>", self.band_end)
        p.bind("<Double-Button-1>", lambda e: self.reset_zoom())
        # wheel / trackpad zoom around the cursor frequency
        p.bind("<MouseWheel>", self._plot_wheel, add="+")
        p.bind("<Button-4>", self._plot_wheel, add="+")
        p.bind("<Button-5>", self._plot_wheel, add="+")
        p.bind("<TouchpadScroll>", self._plot_touchpad, add="+")
        self.build_legend()

    # ----------------------------------------------------------- helpers
    @property
    def name(self):
        return os.path.basename(self.at1.path)

    def info_text(self):
        a = self.at1
        ntr = len(a.traces)
        return (f"{self.name}   —   {a.ncyc} cycles × {ntr} traces × "
                f"{a.npt} points, "
                f"{a.sweep['stop_hz']:g} Hz … {a.sweep['start_hz']:g} Hz, "
                f"step ×{a.sweep['step_ratio']:.4f}")

    def _row_func(self, cyc, ti):
        """Analyzer function for one row: per-trace when the file has one
        (dual-trace files list 'Anlr.Ampl (2-Ch.)' + 'Anlr.Level A'), else
        the per-cycle function."""
        tf = self.at1.trace_funcs[cyc]
        return tf[ti] if ti < len(tf) else self.at1.funcs[cyc]

    def set_all(self, on):
        self.visible = [on] * len(self.rows)
        self.build_legend()
        self.draw()

    def apply_theme(self):
        self.t = self.gui.t
        self.pal = self.gui.pal
        self.configure(bg=self.t["win"])
        self.legend.configure(bg=self.t["legend_bg"],
                              highlightbackground=self.t["grid_major"],
                              highlightcolor=self.t["grid_major"])
        self.legend_header.configure(bg=self.t["header_bg"])
        self.legend_body.configure(bg=self.t["legend_bg"])
        self.legend_canvas.configure(bg=self.t["legend_bg"])
        self.legend_list.configure(bg=self.t["legend_bg"])
        self.legend_scroll.configure(bg=self.t["legend_bg"],
                                     troughcolor=self.t["header_bg"])
        self.plot.configure(bg=self.t["plot_bg"])
        self.zbar.configure(bg=self.t["win"])
        self.sash.configure(bg=self.t["win"])
        self._draw_sash_grip()
        self.update_notebar()
        self.build_legend()
        self.draw()

    def update_notebar(self):
        """Show the GeepChassis title/note strip + EQ banner."""
        t = self.t
        self.notebar.configure(bg=t["win"])
        self.note_top.configure(bg=t["win"])
        self.note_title.configure(bg=t["win"], fg=t["axis"],
                                  text=self.at1.title or "")
        if self.at1.eq_path:
            # os.path.basename won't split Windows separators on macOS
            eq_name = self.at1.eq_path.replace("\\", "/").rsplit("/", 1)[-1]
            self.eq_label.configure(bg=t["win"], fg=t["band"],
                                    text="EQ: " + eq_name)
        else:
            self.eq_label.configure(bg=t["win"], fg=t["hint"],
                                    text="EQ: flat")
        self.note_text.configure(bg=t["win"], fg=t["legend_text"],
                                 text="\n".join(self.at1.notes))
        if self.at1.title:
            self.note_title.pack(side=tk.LEFT)
        else:
            self.note_title.pack_forget()
        self.eq_label.pack(side=tk.LEFT, padx=(16, 0))

    def export_csv(self):
        p = filedialog.asksaveasfilename(
            defaultextension=".csv", title="Export CSV",
            initialfile=os.path.splitext(self.name)[0] + ".csv")
        if p:
            cmd_csv(self.at1, p)
            self.gui.status.config(text=f"wrote {p}")

    # ------------------------------------------------------- PNG export
    @staticmethod
    def _export_font(size):
        """TrueType font for the PNG export; system Helvetica/DejaVu when
        available, else Pillow's bundled font."""
        from PIL import ImageFont
        for p in ("/System/Library/Fonts/Helvetica.ttc",
                  "/System/Library/Fonts/HelveticaNeue.ttc",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                  "/usr/share/fonts/truetype/liberation/"
                  "LiberationSans-Regular.ttf"):
            if os.path.isfile(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
        return ImageFont.load_default(size)

    def render_png(self, width=2400, ss=3):
        """Render the current plot view to a PIL image (PNG-ready).

        Mirrors draw(): same grid, ticks, labels, palette and cursors, at
        `width` export pixels. Drawn at `ss`× supersampling and
        downscaled (LANCZOS) so lines and labels come out smooth. When a
        row is selected only that trace is exported (y-range from it
        alone, drawn bold); otherwise every visible trace is drawn.
        Returns None when there is nothing to draw."""
        from PIL import Image, ImageDraw
        cw = max(self.plot.winfo_width(), 80)
        ch = max(self.plot.winfo_height(), 80)
        Ht = max(int(round(width * ch / cw)), 300)   # final export height
        W = width * ss                               # supersampled canvas
        H = Ht * ss
        t = self.t
        img = Image.new("RGB", (W, H), t["plot_bg"])
        d = ImageDraw.Draw(img)
        s = W / cw                            # screen px -> export px

        def col(h):
            h = h.lstrip("#")
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

        px0, px1 = ML * s, W - MR * s
        py0, py1 = MT * s, H - MB * s
        flo, fhi = self._range()
        lf = math.log10(flo)
        lh = math.log10(fhi) - lf
        # rows to export: a visible selection wins, else all visible rows
        sel = self._selected if 0 <= self._selected < len(self.rows) \
            and self.visible[self._selected] else -1
        idxs = [sel] if sel >= 0 else \
            [i for i in range(len(self.rows)) if self.visible[i]]
        lo = hi = None
        for i in idxs:
            cyc, ti, _ = self.rows[i]
            for _, v in self.at1.trace(ti).cycles[cyc]:
                lo = v if lo is None or v < lo else lo
                hi = v if hi is None or v > hi else hi
        if lo is None:
            return None
        pad = max((hi - lo) * 0.08, 0.5)
        ymin, ymax = lo - pad, hi + pad

        def X(f):
            return px0 + (math.log10(f) - lf) / lh * (px1 - px0)

        def Y(v):
            return py1 - (v - ymin) / (ymax - ymin) * (py1 - py0)

        fs = max(12, int(round(H * 0.026)))   # tick-label font size
        font = self._export_font(fs)
        lw = max(2, int(round(2 * s)))        # normal trace width
        lw_b = max(lw + 2, int(round(4 * s)))  # bold (selected) width

        # minor x grid (wide views) + minor y grid, like draw()
        wide = lh >= 1.5
        if wide:
            for dd in range(math.floor(lf), math.ceil(math.log10(fhi)) + 1):
                for m in range(2, 10):
                    f = m * 10 ** dd
                    if flo <= f <= fhi:
                        gx = X(f)
                        d.line((gx, py0, gx, py1), fill=col(t["grid_minor"]))
        yticks, ystep = db_ticks(ymin, ymax)
        half = ystep / 2
        v = math.ceil(ymin / half) * half
        major = set(yticks)
        while v <= ymax + 1e-9:
            if not any(abs(v - mv) < half * 0.01 for mv in major):
                d.line((px0, Y(v), px1, Y(v)), fill=col(t["grid_minor"]))
            v += half
        # major grid + axis labels
        for f, major_x in self.xticks(flo, fhi):
            gx = X(f)
            d.line((gx, py0, gx, py1),
                   fill=col(t["grid_major"] if major_x else t["grid_minor"]))
            if major_x:
                d.text((gx, py1 + 4 * s), fmt_axis(f), font=font,
                       fill=col(t["axis"]), anchor="mt")
        for tv in yticks:
            gy = Y(tv)
            d.line((px0, gy, px1, gy), fill=col(t["grid_major"]))
            lbl = f"{tv:g}" if ystep >= 1 else f"{tv:.1f}"
            d.text((px0 - 6 * s, gy), lbl, font=font, fill=col(t["axis"]),
                   anchor="rm")
        d.rectangle((px0, py0, px1, py1), outline=col(t["frame"]),
                    width=max(1, int(round(s))))
        # traces
        for i in idxs:
            cyc, ti, _ = self.rows[i]
            pts = [(X(f), Y(v))
                   for f, v in self.at1.trace(ti).cycles[cyc]
                   if f > 0 and math.isfinite(v)]
            if len(pts) >= 2:
                d.line(pts, fill=col(self.pal[i % len(self.pal)]),
                       width=lw_b if i == sel else lw, joint="curve")
        # fixed cursors (kept only when inside the visible range)
        for k in (0, 1):
            fc = self.cursors[k]
            if fc is None or not (flo <= fc <= fhi):
                continue
            cx = X(fc)
            cc = col(t["cur1"] if k == 0 else t["cur2"])
            d.line((cx, py0, cx, py1), fill=cc, width=max(1, int(round(s))))
            if cx < (px0 + px1) / 2:
                d.text((cx + 4 * s, py0 + 3 * s), f"C{k + 1}  {fmt_axis(fc)}",
                       font=font, fill=cc, anchor="la")
            else:
                d.text((cx - 4 * s, py0 + 3 * s), f"C{k + 1}  {fmt_axis(fc)}",
                       font=font, fill=cc, anchor="ra")
        if ss > 1:
            img = img.resize((width, Ht), Image.LANCZOS)
        return img

    def export_png(self):
        """Save the current plot as a PNG (action bar / File menu /
        Cmd+Shift+E). A selected row exports that trace alone."""
        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            messagebox.showerror(
                "Export PNG",
                "PNG export needs Pillow:\n\n"
                "  python3 -m pip install --user Pillow")
            return
        img = self.render_png()
        if img is None:
            self.gui.status.config(text="nothing to export — no visible rows")
            return
        sel = 0 <= self._selected < len(self.rows) \
            and self.visible[self._selected]
        p = filedialog.asksaveasfilename(
            defaultextension=".png", title="Export PNG",
            initialfile=os.path.splitext(self.name)[0]
            + ("_sel" if sel else "") + ".png")
        if not p:
            return
        img.save(p)
        self.gui.status.config(text=f"wrote {p}")

    # ------------------------------------------------------- PDF export
    def render_table(self, width=2400, ss=3):
        """Render the trace table (all rows) to a PIL image.

        Mirrors build_legend(): title strip (file title + EQ), header row
        (toggle cell in select blue), zebra rows, colour swatches,
        selection highlight and the live cursor values. Returns None
        when the file has no rows."""
        from PIL import Image, ImageDraw
        if not self.rows:
            return None
        t = self.t

        def col(h):
            h = h.lstrip("#")
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

        total_min = sum(w for _, w in COLS)
        cw = [max(int(round(w * width / total_min)), 30) for _, w in COLS]
        row_h = max(44, int(round(width * 0.027)))   # final-px row height
        title_h = int(round(width * 0.042))
        W = width * ss
        H = (title_h + row_h * (len(self.rows) + 1) + 6) * ss
        img = Image.new("RGB", (W, H), t["legend_bg"])
        d = ImageDraw.Draw(img)
        s = ss
        font = self._export_font(int(row_h * 0.52) * s)
        pad = int(row_h * 0.28) * s
        ntr = len(self.at1.traces)

        def fit(txt, maxw, f):
            """Shrink-then-truncate so cell text never overflows."""
            if d.textlength(txt, font=f) <= maxw:
                return txt, f
            size = f.size
            while size > f.size * 0.62 and d.textlength(txt, font=f) > maxw:
                size -= max(1, f.size // 20)
                f = self._export_font(size)
            if d.textlength(txt, font=f) <= maxw:
                return txt, f
            while txt and d.textlength(txt + "…", font=f) > maxw:
                txt = txt[:-1]
            return (txt + "…") if txt else "", f

        # title strip: file title left, EQ name right (like the note bar)
        d.rectangle((0, 0, W, title_h * s), fill=col(t["win"]))
        tf = self._export_font(int(title_h * 0.44) * s)
        d.text((pad, title_h * s // 2), self.at1.title or self.name,
               font=tf, fill=col(t["axis"]), anchor="lm")
        if self.at1.eq_path:
            eq_name = self.at1.eq_path.replace("\\", "/").rsplit("/", 1)[-1]
            eq, eq_c = "EQ: " + eq_name, t["band"]
        else:
            eq, eq_c = "EQ: flat", t["hint"]
        eq, _ = fit(eq, W // 3, tf)
        d.text((W - pad, title_h * s // 2), eq, font=tf, fill=col(eq_c),
               anchor="rm")

        # header row
        xs = [0]
        for w in cw:
            xs.append(xs[-1] + w * s)
        y0 = title_h * s
        y1 = y0 + row_h * s
        for j, (name, _) in enumerate(COLS):
            bg, fg = ((t["select_bg"], t["select_fg"]) if j == 0
                      else (t["header_bg"], t["header_fg"]))
            d.rectangle((xs[j], y0, xs[j + 1], y1), fill=col(bg))
            d.rectangle((xs[j], y0, xs[j + 1], y1),
                        outline=col(t["cell_line"]), width=s)
            if name:
                d.text(((xs[j] + xs[j + 1]) // 2, (y0 + y1) // 2), name,
                       font=font, fill=col(fg), anchor="mm")

        # body rows
        for i, (cyc, ti, _label) in enumerate(self.rows):
            on = self.visible[i]
            sel = (i == self._selected)
            base = t["row_alt"] if i % 2 else t["legend_bg"]
            if sel:
                bg, fg = t["select_bg"], t["select_fg"]
            elif on:
                bg, fg = base, t["legend_text"]
            else:
                bg, fg = base, t["row_off_text"]
            color = self.pal[i % len(self.pal)] if on else t["row_off"]
            y0 = y1
            y1 = y0 + row_h * s
            d.rectangle((0, y0, W, y1), fill=col(bg))
            txt = {
                0: "✕" if on else "",
                1: f"cy{cyc + 1}",
                2: f"ch{ti + 1}" if ntr > 1 else "",
                4: "Solid",
                5: "2",
                6: self._row_func(cyc, ti),
                7: "Left",
                8: self.at1.comments[cyc],
                9: self._cur_cell_text(i, 0),
                10: self._cur_cell_text(i, 1),
            }
            for j in range(len(COLS)):
                x0, x1 = xs[j], xs[j + 1]
                d.rectangle((x0, y0, x1, y1),
                            outline=col(t["cell_line"]), width=s)
                if j == 3:                    # Color: swatch + name
                    cy = (y0 + y1) // 2
                    sx0 = x0 + int(row_h * 0.4) * s
                    d.line((sx0, cy, sx0 + int(row_h * 0.9) * s, cy),
                           fill=col(color), width=max(2, s * 2))
                    nm, nm_f = fit(COLOR_NAMES[i % len(COLOR_NAMES)],
                                   x1 - sx0 - int(row_h * 1.2) * s, font)
                    d.text((sx0 + int(row_h * 1.2) * s, cy), nm, font=nm_f,
                           fill=col(fg), anchor="lm")
                    continue
                txt2, f2 = fit(txt[j], x1 - x0 - 2 * pad, font)
                anchor = ("rm" if j in (9, 10)
                          else "lm" if j in (6, 8) else "mm")
                x = x1 - pad if anchor == "rm" else \
                    x0 + pad if anchor == "lm" else (x0 + x1) // 2
                d.text((x, (y0 + y1) // 2), txt2, font=f2, fill=col(fg),
                       anchor=anchor)
        d.line((0, H - s, W, H - s), fill=col(t["cell_line"]), width=s)
        if ss > 1:
            img = img.resize((width, H // ss), Image.LANCZOS)
        return img

    def export_pdf(self):
        """Save the plot and the trace table as a two-page PDF (action
        bar / File menu / Cmd+Shift+P). Page 1 follows the PNG export
        rules (selected row → that trace alone); page 2 is the table."""
        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            messagebox.showerror(
                "Export PDF",
                "PDF export needs Pillow:\n\n"
                "  python3 -m pip install --user Pillow")
            return
        graph = self.render_png()
        table = self.render_table()
        pages = [p for p in (graph, table) if p is not None]
        if not pages:
            self.gui.status.config(text="nothing to export — no visible rows")
            return
        sel = 0 <= self._selected < len(self.rows) \
            and self.visible[self._selected]
        p = filedialog.asksaveasfilename(
            defaultextension=".pdf", title="Export PDF",
            initialfile=os.path.splitext(self.name)[0]
            + ("_sel" if sel else "") + ".pdf")
        if not p:
            return
        pages[0].save(p, "PDF", save_all=True, append_images=pages[1:],
                      resolution=200)
        self.gui.status.config(text=f"wrote {p}")

    # ------------------------------------------------------- trace list
    def _bind_wheel(self, w):
        """Vertical wheel bindings that work on macOS/Windows (<MouseWheel>),
        X11 (<Button-4/5>) and Tk 9 trackpad gestures (<TouchpadScroll>)."""
        w.bind("<MouseWheel>", self._legend_wheel, add="+")
        w.bind("<Button-4>", self._legend_wheel, add="+")
        w.bind("<Button-5>", self._legend_wheel, add="+")
        w.bind("<TouchpadScroll>", self._legend_touchpad, add="+")

    def _legend_wheel(self, event):
        """Scroll the trace list ~25% of the visible span per wheel notch."""
        if getattr(event, "num", 0) == 4 or event.delta > 0:
            step = -1
        elif getattr(event, "num", 0) == 5 or event.delta < 0:
            step = 1
        else:
            return
        first, last = self.legend_canvas.yview()
        span = last - first
        if span >= 1.0 - 1e-6:
            return                       # everything fits; nothing to scroll
        frac = max(0.0, min(first + step * span * 0.25, 1.0 - span))
        self.legend_canvas.yview_moveto(frac)

    def _legend_touchpad(self, event):
        """Tk 9 trackpad gesture: scroll proportionally to the pixel delta.

        dy < 0 (fingers toward the user, "natural" direction) scrolls the
        list down, matching the CustomTkinter #2858 workaround.  The "break"
        stop keeps the app-wide bind_all fallback from scrolling twice."""
        dy = touchpad_dy(event.delta)
        first, last = self.legend_canvas.yview()
        span = last - first
        if span >= 1.0 - 1e-6:
            return "break"               # everything fits; nothing to scroll
        list_h = max(self.legend_list.winfo_height(), 1)
        frac = max(0.0, min(first - dy / list_h, 1.0 - span))
        self.legend_canvas.yview_moveto(frac)
        return "break"

    def _legend_scroll(self, *args):
        self.legend_canvas.yview(*args)

    def _legend_configure(self, ev):
        """Rebuild rows when the width changes (columns re-sized to
        content); anything else just needs a scroll-layout refresh."""
        if ev.width != self._legend_w:
            self._legend_w = ev.width
            self.build_legend()
        else:
            self._legend_layout()

    def _grid_cols(self, frame):
        """Apply the AP table column layout (per-column min widths —
        text columns widened to their widest content in build_legend —
        last column stretches) to a header or body frame."""
        widths = getattr(self, "_col_w", [w for _, w in COLS])
        for j, w in enumerate(widths):
            frame.columnconfigure(j, minsize=w)
        # the Comment column absorbs the stretch (cursor cols stay fixed)
        cj = next((j for j, (n, _) in enumerate(COLS) if n == "Comment"),
                  len(COLS) - 1)
        frame.columnconfigure(cj, weight=1)

    def _build_header(self):
        """Frozen column header, AP style: solid cells with the toggle
        column highlighted in select blue."""
        t, gui = self.t, self.gui
        for w in getattr(self, "_hdr_widgets", []):
            w.destroy()
        self._hdr_widgets = []
        self._grid_cols(self.legend_header)
        for j, (name, _) in enumerate(COLS):
            if j == 0:
                bg, fg = t["select_bg"], t["select_fg"]
            else:
                bg, fg = t["header_bg"], t["header_fg"]
            cell = tk.Label(self.legend_header, bg=bg, fg=fg, font=gui.small,
                            anchor=tk.CENTER, bd=0,
                            highlightthickness=1,
                            highlightbackground=t["cell_line"],
                            highlightcolor=t["cell_line"], text=name,
                            padx=4, pady=3)
            cell.grid(row=0, column=j, sticky="nsew")
            self._hdr_widgets.append(cell)

    def build_legend(self):
        """Rebuild the AP-style trace table: frozen header + one row per
        data series (toggle | Sweep | Trace | Color | Line Style | Thick |
        Data | Axis | Comment | Cur 1 | Cur 2). The body is height-capped
        (MAX_ROWS rows) and scrolls when longer, so the plot always keeps
        its space."""
        t, gui = self.t, self.gui
        for widgets in self._rows_widgets:
            for w in widgets:
                w.destroy()
        self._rows_widgets = []
        self._cur_cells = [[], []]
        # grid_rowconfigure entries survive widget destruction: clear the
        # minsize of rows from a previous (possibly longer) build, or the
        # list keeps its old height and the scrollbar never hides.
        for r in range(1, getattr(self, "_n_grid_rows", 0) + 1):
            self.legend_list.grid_rowconfigure(r, minsize=0)
        self._n_grid_rows = len(self.rows) + 2      # rows 0 .. hint row
        # widen the Data/Comment columns to the widest text they must
        # show, so long comments are never truncated or clipped
        widths = [w for _, w in COLS]
        for j, texts in ((6, [self._row_func(c, t) for c, t, _ in self.rows]),
                         (8, [self.at1.comments[c] for c, _, _ in self.rows])):
            if texts:
                need = max(gui.small.measure(s) for s in texts) + 18
                widths[j] = max(widths[j], need)
        self._col_w = widths
        self._build_header()
        self._grid_cols(self.legend_list)
        ntr = len(self.at1.traces)
        for i, (cyc, ti, label) in enumerate(self.rows):
            on = self.visible[i]
            sel = (i == self._selected)
            # zebra striping: alternate rows get a slightly different bg so
            # long tables are easier to follow; selection overrides it
            base = t["row_alt"] if i % 2 else t["legend_bg"]
            if sel:
                bg, fg = t["select_bg"], t["select_fg"]
            elif on:
                bg, fg = base, t["legend_text"]
            else:
                bg, fg = base, t["row_off_text"]
            color = self.pal[i % len(self.pal)] if on else t["row_off"]
            cells = []
            for j, (name, _) in enumerate(COLS):
                if j == 3:                       # Color: swatch + name
                    cell = tk.Frame(self.legend_list, bg=bg, bd=0,
                                    highlightthickness=1,
                                    highlightbackground=t["cell_line"],
                                    highlightcolor=t["cell_line"])
                    sw = tk.Canvas(cell, width=22, height=10, bg=bg,
                                   highlightthickness=0)
                    sw.create_line(2, 5, 20, 5, fill=color, width=3)
                    sw.pack(side=tk.LEFT, padx=(8, 4))
                    nm = tk.Label(cell, bg=bg, fg=fg, font=gui.small,
                                  anchor=tk.W,
                                  text=COLOR_NAMES[i % len(COLOR_NAMES)])
                    nm.pack(side=tk.LEFT)
                    widgets = (cell, sw, nm)
                else:
                    txt = {
                        0: "✕" if on else "",
                        1: f"cy{cyc + 1}",
                        2: f"ch{ti + 1}" if ntr > 1 else "",
                        4: "Solid",
                        5: "2",
                        6: self._row_func(cyc, ti),
                        7: "Left",
                        8: self.at1.comments[cyc],
                        9: self._cur_cell_text(i, 0),
                        10: self._cur_cell_text(i, 1),
                    }[j]
                    cell = tk.Label(self.legend_list, bg=bg, fg=fg,
                                    font=gui.small,
                                    anchor=(tk.E if j in (9, 10)
                                            else tk.W if j in (6, 8)
                                            else tk.CENTER),
                                    bd=0, highlightthickness=1,
                                    highlightbackground=t["cell_line"],
                                    highlightcolor=t["cell_line"], text=txt,
                                    padx=4)
                    widgets = (cell,)
                cell.grid(row=i + 1, column=j, sticky="nsew")
                # toggle cell hides/shows; the rest of the row selects it
                handler = self.row_toggle if j == 0 else self.row_select
                for w in widgets:
                    w.bind("<Button-1>", lambda e, k=i, h=handler: h(k))
                    self._bind_wheel(w)
                if j in (9, 10):      # cursor value cells, kept for
                    self._cur_cells[j - 9].append(cell)   # drag updates
                cells.extend(widgets)
            self.legend_list.rowconfigure(i + 1, minsize=ROW_H)
            self._rows_widgets.append(cells)
        hint = tk.Label(self.legend_list, bg=t["legend_bg"], anchor=tk.W,
                        font=gui.small, fg=t["hint"], padx=6, pady=2,
                        text="click ✕ to show / hide   —   "
                             "click a row to select")
        hint.grid(row=len(self.rows) + 1, column=0, columnspan=len(COLS),
                  sticky="w")
        self._bind_wheel(hint)
        self._rows_widgets.append((hint,))
        self._legend_layout()

    def _legend_layout(self):
        """Size the list canvas (capped), stretch the table to full width,
        auto-hide the scrollbar when all rows fit, and keep the scroll
        position valid after rebuilds."""
        self.legend_list.update_idletasks()
        lh = self.legend_list.winfo_height()
        cap = (MAX_ROWS + 1) * ROW_H + 4        # ~7 rows + hint row
        # A sash-set height wins over the automatic cap; dragging the sash
        # up grows the table, down shrinks it (plot keeps MIN_PLOT_H).
        h = self._list_px if self._list_px is not None else min(lh + 4, cap)
        if self.legend_canvas.winfo_height() != h:
            self.legend_canvas.configure(height=h)
        cw = self.legend_canvas.winfo_width()
        if cw <= 1:
            cw = 900                            # not mapped yet
        # Never configure() the inner list's own width option: mutating it
        # makes winfo_height() read 1 until the geometry pass completes,
        # which freezes the scrollregion height at 1 and hides the
        # scrollbar. Stretch via the canvas window item instead; the grid
        # weight on the Comment column absorbs the extra width.
        self.legend_canvas.itemconfigure(self._list_item, width=cw)
        self.legend_canvas.configure(scrollregion=(0, 0, cw, lh))
        if lh <= h:
            if self.legend_scroll.winfo_manager():
                self.legend_scroll.pack_forget()
            self.legend_canvas.yview_moveto(0)
        else:
            if not self.legend_scroll.winfo_manager():
                self.legend_scroll.pack(side=tk.RIGHT, fill=tk.Y,
                                        before=self.legend_header)
            first, last = self.legend_canvas.yview()
            if last > 1.0 + 1e-9:
                self.legend_canvas.yview_moveto(max(0.0, 1.0 - (last - first)))

    def row_toggle(self, i):
        self.visible[i] = not self.visible[i]
        self.build_legend()
        self.draw()

    def row_select(self, i):
        """AP-style selection: click a row to highlight it, click the
        selected row again to clear the selection. The selected row's
        trace is drawn with a bolder line on the plot."""
        self._selected = -1 if self._selected == i else i
        self.clear_cross()   # drop a stale readout until the mouse moves
        self.build_legend()
        self.draw()          # re-stroke the traces at the new thickness

    # ----------------------------------------------------- fixed cursors
    def _cur_value(self, cyc, ti, fc):
        """Value of trace (cyc, ti) at cursor frequency fc. Sweep points
        may be stored in descending frequency order (THD sweeps run
        100 kHz -> 10 Hz), so sort first and interpolate linearly in
        log10(f) between neighbouring points; outside the data range the
        first/last value is returned. None when no usable points."""
        pts = sorted(((f, v) for f, v in self.at1.trace(ti).cycles[cyc]
                      if f > 0 and math.isfinite(v)), key=lambda p: p[0])
        if not pts:
            return None
        if fc <= pts[0][0]:
            return pts[0][1]
        if fc >= pts[-1][0]:
            return pts[-1][1]
        lf = math.log10(fc)
        for (fa, va), (fb, vb) in zip(pts, pts[1:]):
            if fa <= fc <= fb:
                la, lb = math.log10(fa), math.log10(fb)
                if lb == la:
                    return va
                return va + (lf - la) / (lb - la) * (vb - va)
        return None

    def _cur_cell_text(self, i, k):
        """Table text of cursor cell k for row i: the trace value at the
        cursor frequency, or an em-dash when the cursor is off / the
        trace has no usable points."""
        fc = self.cursors[k]
        if fc is None:
            return "—"
        cyc, ti, _ = self.rows[i]
        v = self._cur_value(cyc, ti, fc)
        return "—" if v is None else f"{v:.1f}"

    def _update_cur_cells(self):
        """Refresh just the cursor value cells (used while dragging a
        cursor; a full build_legend would be wasteful per motion event)."""
        for k in (0, 1):
            for i, cell in enumerate(self._cur_cells[k]):
                cell.configure(text=self._cur_cell_text(i, k))

    def toggle_cursor(self, k):
        """Action-bar Cur k button: show/hide the fixed cursor. Placing
        it puts it at the geometric centre of the current (possibly
        zoomed) frequency range."""
        if self.cursors[k] is not None:
            self.cursors[k] = None
        else:
            flo, fhi = self._range()
            self.cursors[k] = math.sqrt(flo * fhi)
        self.build_legend()
        self.draw()
        self.gui._update_cur_btns()

    def _cursor_at(self, x):
        """Index of the drawn cursor whose line is within CUR_GRAB px of
        plot x, else None. Decides whether a press starts a cursor drag
        or a rubber-band zoom."""
        geo = getattr(self, "_geo", None)
        if not geo:
            return None
        flo, fhi = self._range()
        for k in (0, 1):
            fc = self.cursors[k]
            if fc is None or not (flo <= fc <= fhi):
                continue
            if abs(x - self._x(fc)) <= CUR_GRAB:
                return k
        return None

    def _drag_cursor(self, k, x):
        """Move cursor k to plot x (clamped to the visible range) and
        refresh the table cells and the plot."""
        geo = getattr(self, "_geo", None)
        if not geo:
            return
        px0, px1 = geo[0], geo[1]
        flo, fhi = geo[4], geo[5]
        lf, lh = math.log10(flo), math.log10(fhi) - math.log10(flo)
        ax = min(max(x, px0), px1)
        self.cursors[k] = 10 ** (lf + (ax - px0) / (px1 - px0) * lh)
        self._update_cur_cells()
        self.draw()

    # ------------------------------------------------------------- sash
    def _sash_rooty(self, ev):
        """Root-space y of a sash event. Synthetic events generated in
        tests may lack y_root; fall back to window y (consistent within
        one drag either way)."""
        y = getattr(ev, "y_root", None)
        return ev.y if y is None else y

    def _draw_sash_grip(self):
        """Thin separator line with three grip dots in the middle."""
        c = self._sash_grip
        c.configure(bg=self.t["win"])
        c.delete("all")
        w = c.winfo_width()
        if w <= 1:
            w = 900                            # not mapped yet
        y = SASH_H // 2
        col = self.t["row_off"]
        c.create_line(0, y, w, y, fill=col)
        cx = w // 2
        for dx in (-12, 0, 12):
            c.create_oval(cx + dx - 1, y - 1, cx + dx + 1, y + 1,
                          fill=col, outline=col)

    def _sash_press(self, ev):
        """Remember the drag baseline: sash position, table and plot size."""
        self._sash_y0 = self._sash_rooty(ev)
        self._sash_h0 = self.legend_canvas.winfo_height()
        self._sash_plot0 = self.plot.winfo_height()

    def _sash_move(self, ev):
        """Drag the sash: up grows the table, down shrinks it. The plot
        keeps at least MIN_PLOT_H; the table at least ~one row."""
        if self._sash_y0 is None:
            return
        delta = self._sash_y0 - self._sash_rooty(ev)
        lo = ROW_H + 8
        hi = self._sash_h0 + max(self._sash_plot0 - MIN_PLOT_H, 0)
        self._list_px = max(lo, min(self._sash_h0 + delta, hi))
        self._legend_layout()

    def _sash_reset(self, ev):
        """Double-click the sash: back to the automatic capped height."""
        self._list_px = None
        self._legend_layout()
    # ------------------------------------------------------- plot geometry
    def xticks(self, flo, fhi):
        """Frequency ticks: decades when wide, 1-2-5 style when zoomed in."""
        wide = math.log10(fhi / flo) >= 1.5
        ticks = []
        for d in range(math.floor(math.log10(flo)),
                        math.ceil(math.log10(fhi)) + 1):
            for m in ((1,) if wide else range(1, 10)):
                f = m * 10 ** d
                if flo <= f <= fhi:
                    ticks.append((f, m == 1))
        return ticks

    def _full_range(self):
        """Full sweep frequency range (lo, hi); falls back to the decoded
        frequency axis when the sweep bounds are missing."""
        sw = self.at1.sweep
        lo, hi = sorted((sw["stop_hz"], sw["start_hz"]))
        if not (lo > 0 and hi > 0):
            # fall back to the decoded frequency axis
            fs = [f for f, _ in self.at1.trace(0).cycles[0] if f > 0]
            if fs:
                lo, hi = min(fs), max(fs)
        return lo, hi

    def _range(self):
        return self.zoom or self._full_range()

    # ------------------------------------------------- zoom-overview strip
    def _zbar_geom(self):
        """Pixel mapping of the zoom strip: (px0, px1, L0, S0) where L0 is
        the log10 of the low full-range frequency and S0 the full log
        span.  Returns None when the strip has no usable size."""
        w = self.zbar.winfo_width()
        if w < 40:
            return None
        lo, hi = self._full_range()
        if not (lo > 0 and hi > 0 and hi > lo):
            return None
        pad = 6
        return pad, w - pad, math.log10(lo), math.log10(hi) - math.log10(lo)

    def _update_zbar(self):
        """Map the strip while a zoom is active, hide it otherwise, and
        draw the full-range axis line plus the zoom window rectangle."""
        z = self.zbar
        if self.zoom:
            if not z.winfo_manager():
                z.pack(side=tk.BOTTOM, fill=tk.X)
            t = self.t
            z.configure(bg=t["win"], cursor="sb_h_double_arrow")
            z.delete("all")
            g = self._zbar_geom()
            if g is None:
                return
            px0, px1, L0, S0 = g
            y0, y1 = 3, ZBAR_H - 3
            z.create_line(px0, (y0 + y1) / 2, px1, (y0 + y1) / 2,
                          fill=t["grid_major"])
            flo, fhi = self.zoom
            lf = math.log10(max(flo, 10 ** L0))
            xa = px0 + (lf - L0) / S0 * (px1 - px0)
            xb = px0 + (math.log10(fhi) - L0) / S0 * (px1 - px0)
            xa = min(max(xa, px0), px1)
            xb = min(max(xb, px0), px1)
            if xb < xa:
                xa, xb = xb, xa
            z.create_rectangle(xa, y0, xb, y1,
                               fill=t["select_bg"],
                               outline=t["select_bg"])
        elif z.winfo_manager():
            z.pack_forget()

    def _zbar_press(self, ev):
        """Grab inside the window to drag it; click outside to jump the
        window there (centred on the click) and keep dragging."""
        g = self._zbar_geom()
        if g is None or not self.zoom:
            return
        px0, px1, L0, S0 = g
        lf, lh = math.log10(self.zoom[0]), \
            math.log10(self.zoom[1]) - math.log10(self.zoom[0])
        lc = L0 + (min(max(ev.x, px0), px1) - px0) / (px1 - px0) * S0
        wa = (lf - L0) / S0 * (px1 - px0)      # window left edge, px
        if wa <= ev.x <= wa + lh / S0 * (px1 - px0):
            self._zbar_off = lc - lf           # grab point inside window
        else:                                  # click outside: jump there
            nlh = min(lh, S0)
            nlf = min(max(lc - nlh / 2, L0), L0 + S0 - nlh)
            self.zoom = (10 ** nlf, 10 ** (nlf + nlh))
            self.clear_cross()
            self.draw()
            # grab point relative to the (possibly edge-clamped) window
            self._zbar_off = min(max(lc - nlf, 0.0), nlh)

    def _zbar_move(self, ev):
        """Pan the zoom window: keep its span, follow the cursor."""
        if self._zbar_off is None or not self.zoom:
            return
        g = self._zbar_geom()
        if g is None:
            return
        px0, px1, L0, S0 = g
        lf, lh = math.log10(self.zoom[0]), \
            math.log10(self.zoom[1]) - math.log10(self.zoom[0])
        lc = L0 + (min(max(ev.x, px0), px1) - px0) / (px1 - px0) * S0
        nlf = min(max(lc - self._zbar_off, L0), L0 + S0 - lh)
        if abs(nlf - lf) > 1e-12:
            self.zoom = (10 ** nlf, 10 ** (nlf + lh))
            self.clear_cross()
            self.draw()

    def _zbar_release(self, ev):
        self._zbar_off = None

    # ------------------------------------------------------------- drawing
    def draw(self):
        self._update_zbar()
        c = self.plot
        c.delete("all")
        self._cross = []
        w, h = c.winfo_width(), c.winfo_height()
        if w < 80 or h < 80:
            self._geo = None
            return
        at1 = self.at1
        t = self.t
        flo, fhi = self._range()
        px0, px1, py0, py1 = ML, w - MR, MT, h - MB
        lf = math.log10(flo)
        lh = math.log10(fhi) - lf

        # y range from every point of the visible rows
        lo = hi = None
        for i, (cyc, ti, _) in enumerate(self.rows):
            if self.visible[i]:
                for _, v in self.at1.trace(ti).cycles[cyc]:
                    lo = v if lo is None or v < lo else lo
                    hi = v if hi is None or v > hi else hi
        if lo is None:
            self._geo = None
            c.create_text((px0 + px1) // 2, (py0 + py1) // 2, fill=t["empty"],
                          font=self.gui.font,
                          text="no traces visible — click rows in the list")
            return
        pad = max((hi - lo) * 0.08, 0.5)
        ymin, ymax = lo - pad, hi + pad
        # full geometry only once we know there is something to draw;
        # handlers (crosshair, band zoom) bail out when _geo is None
        self._geo = (px0, px1, py0, py1, flo, fhi, ymin, ymax)

        def x(f):
            return px0 + (math.log10(f) - lf) / lh * (px1 - px0)

        def y(v):
            return py1 - (v - ymin) / (ymax - ymin) * (py1 - py0)

        # grid: minor x lines (2..9 × decades in wide view), minor y lines
        wide = math.log10(fhi / flo) >= 1.5
        if wide:
            for d in range(math.floor(lf), math.ceil(math.log10(fhi)) + 1):
                for m in range(2, 10):
                    f = m * 10 ** d
                    if flo <= f <= fhi:
                        gx = x(f)
                        c.create_line(gx, py0, gx, py1, fill=t["grid_minor"])
        yticks, ystep = db_ticks(ymin, ymax)
        half = ystep / 2
        v = math.ceil(ymin / half) * half
        major = set(yticks)
        while v <= ymax + 1e-9:
            if not any(abs(v - mv) < half * 0.01 for mv in major):
                c.create_line(px0, y(v), px1, y(v), fill=t["grid_minor"])
            v += half

        # major grid + axis labels
        for f, major_x in self.xticks(flo, fhi):
            gx = x(f)
            c.create_line(gx, py0, gx, py1,
                          fill=t["grid_major"] if major_x else t["grid_minor"])
            if major_x:
                c.create_text(gx, py1 + 12, text=fmt_axis(f),
                              font=self.gui.small, fill=t["axis"])
        for v in yticks:
            gy = y(v)
            c.create_line(px0, gy, px1, gy, fill=t["grid_major"])
            lbl = f"{v:g}" if ystep >= 1 else f"{v:.1f}"
            c.create_text(px0 - 6, gy, anchor=tk.E, text=lbl,
                          font=self.gui.small, fill=t["axis"])
        c.create_rectangle(px0, py0, px1, py1, outline=t["frame"])

        # traces (segments clipped to the plot area so zoom looks clean)
        def clip_seg(p, q):
            (xa, ya), (xb, yb) = p, q
            dx = xb - xa
            if abs(dx) < 1e-12:
                return None if not px0 <= xa <= px1 else (p, q)
            ta, tb = (px0 - xa) / dx, (px1 - xa) / dx
            if ta > tb:
                ta, tb = tb, ta
            if tb < 0 or ta > 1:
                return None
            ta, tb = max(ta, 0.0), min(tb, 1.0)
            return ((xa + ta * dx, ya + ta * (yb - ya)),
                    (xa + tb * dx, ya + tb * (yb - ya)))

        for i, (cyc, ti, _) in enumerate(self.rows):
            if not self.visible[i]:
                continue
            pts = [(x(f), y(v)) for f, v in self.at1.trace(ti).cycles[cyc]
                   if f > 0 and math.isfinite(v)]
            flat = []
            for p, q in zip(pts, pts[1:]):
                seg = clip_seg(p, q)
                if seg:
                    flat += list(seg[0]) + list(seg[1])
            if len(flat) >= 4:
                # the selected row's trace is drawn boldest
                c.create_line(*flat, fill=self.pal[i % len(self.pal)],
                              width=4 if i == self._selected else 2,
                              joinstyle=tk.ROUND)

        # fixed cursors: vertical line + label at the top. Cursors
        # outside the visible range are kept in state but not drawn.
        for k in (0, 1):
            fc = self.cursors[k]
            if fc is None or not (flo <= fc <= fhi):
                continue
            cx = x(fc)
            col = t["cur1"] if k == 0 else t["cur2"]
            c.create_line(cx, py0, cx, py1, fill=col, width=1)
            anchor = tk.NW if cx < (px0 + px1) / 2 else tk.NE
            lx = cx + 4 if anchor == tk.NW else cx - 4
            c.create_text(lx, py0 + 3, anchor=anchor, font=self.gui.small,
                          fill=col, text=f"C{k + 1}  {fmt_axis(fc)}")

        self._x, self._y, self._px = x, y, (px0, px1, py0, py1)

    # ---------------------------------------------------------- crosshair
    def clear_cross(self):
        for it in self._cross:
            self.plot.delete(it)
        self._cross = []

    def on_motion(self, ev):
        geo = getattr(self, "_geo", None)
        if not geo:
            return
        px0, px1, py0, py1, flo, fhi, ymin, ymax = geo
        if not (px0 <= ev.x <= px1 and py0 <= ev.y <= py1):
            self.clear_cross()
            return
        at1, t = self.at1, self.t
        lf, lh = math.log10(flo), math.log10(fhi) - math.log10(flo)
        ftar = 10 ** (lf + (ev.x - px0) / (px1 - px0) * lh)
        # snap to the nearest point of the shared sweep grid (cycle 0 axis);
        # all cycles share the same frequency range, and every row is
        # indexed by position within its cycle
        grid = [f for f, _ in at1.trace(0).cycles[0] if f > 0]
        if not grid:
            return
        bi = min(range(len(grid)),
                 key=lambda j: abs(math.log10(grid[j]) - math.log10(ftar)))
        gx = self._x(grid[bi])
        c = self.plot
        self.clear_cross()
        self._cross.append(c.create_line(gx, py0, gx, py1,
                                         fill=t["cross"], dash=(2, 3)))
        rows = []
        sel = self._selected
        for i, (cyc, ti, label) in enumerate(self.rows):
            # a table selection restricts the readout to that trace
            if sel >= 0 and i != sel:
                continue
            if not self.visible[i]:
                continue
            pts = at1.trace(ti).cycles[cyc]
            if bi >= len(pts):
                continue
            v = pts[bi][1]
            gy = self._y(v)
            rows.append((v, i, label, gy))
            self._cross.append(c.create_oval(
                gx - 3, gy - 3, gx + 3, gy + 3,
                fill=self.pal[i % len(self.pal)], outline=""))
        rows.sort(key=lambda r: -r[0])          # worst (highest dB) first
        # minimal readout: one line per visible trace (or only the
        # selected table row) — sweep number,
        # trace number (as in the table's Sweep/Trace columns) and
        # value; the values form one right-aligned vertical column,
        # each in its trace's palette colour.
        small = self.gui.small
        entries = []
        for v, i, label, _ in rows:
            cyc, ti, _ = self.rows[i]
            entries.append((f"cy{cyc + 1}", f"ch{ti + 1}",
                            f"{v:7.1f} dB",
                            self.pal[i % len(self.pal)]))
        if not entries:
            # selected trace is hidden: nothing to read out
            self.clear_cross()
            return
        pad, gap = 8, 16
        ws = max(small.measure(e[0]) for e in entries)
        wv = max(small.measure(e[2]) for e in entries)
        wt = max(small.measure(e[1]) for e in entries)
        bw = pad * 2 + ws + gap + wt + gap + wv
        bh = len(entries) * 15 + 10
        bx = gx + 12
        if bx + bw > px1:
            bx = gx - 12 - bw
        by = min(max(ev.y - bh // 2, py0 + 2), py1 - bh - 2)
        self._cross.append(c.create_rectangle(
            bx, by, bx + bw, by + bh, fill=t["box_fill"],
            outline=t["box_outline"]))
        for k, (no, tn, vs, col) in enumerate(entries):
            yk = by + 12 + k * 15
            self._cross.append(c.create_text(
                bx + pad, yk, anchor=tk.W, font=small,
                fill=t["box_text"], text=no))
            self._cross.append(c.create_text(
                bx + pad + ws + gap, yk, anchor=tk.W, font=small,
                fill=t["box_text"], text=tn))
            self._cross.append(c.create_text(
                bx + bw - pad, yk, anchor=tk.E, font=small,
                fill=col, text=vs))

    # ------------------------------------------------------- rubber-band zoom
    def band_start(self, ev):
        # a press near a drawn cursor line drags that cursor instead of
        # starting a rubber-band zoom
        self._cur_drag = self._cursor_at(ev.x)
        self._band_x0 = ev.x
        self._band = None

    def band_move(self, ev):
        if self._cur_drag is not None:
            self._drag_cursor(self._cur_drag, ev.x)
            return
        geo = getattr(self, "_geo", None)
        if self._band is not None:
            self.plot.delete(self._band)
            self._band = None
        if geo and abs(ev.x - self._band_x0) > 3:
            self._band = self.plot.create_rectangle(
                self._band_x0, geo[2], ev.x, geo[3],
                outline=self.t["band"], dash=(4, 3), width=2)

    def band_end(self, ev):
        if self._cur_drag is not None:
            # this press moved (or just grabbed) a cursor: never treat
            # it as a band zoom, even for a tiny drag
            self._cur_drag = None
            self._band_x0 = None
            return
        if self._band is not None:
            self.plot.delete(self._band)
            self._band = None
        if self._band_x0 is None:
            return                              # already handled this release
        x0, x1 = self._band_x0, ev.x
        self._band_x0 = None
        geo = getattr(self, "_geo", None)
        if not geo or abs(x1 - x0) < 8:
            return                              # tiny drag = click, ignore
        px0, px1 = geo[0], geo[1]
        flo, fhi = geo[4], geo[5]
        lf, lh = math.log10(flo), math.log10(fhi) - math.log10(flo)
        fa = 10 ** (lf + (min(x0, x1) - px0) / (px1 - px0) * lh)
        fb = 10 ** (lf + (max(x0, x1) - px0) / (px1 - px0) * lh)
        self.zoom = (max(fa, flo), min(fb, fhi))
        self.clear_cross()
        self.draw()

    def reset_zoom(self):
        if self.zoom:
            self.zoom = None
            self.clear_cross()
            self.draw()

    # ------------------------------------------------ wheel / gesture zoom
    def _plot_wheel(self, ev):
        """Mouse wheel / X11 Button-4/5 over the plot: zoom in (up) or
        out (down) around the cursor.  "break" keeps the app-wide
        <TouchpadScroll> fallback from also seeing wheel events."""
        raw = getattr(ev, "delta", 0)
        num = getattr(ev, "num", 0)
        if num == 4:
            raw = 120
        elif num == 5:
            raw = -120
        if raw:
            self._zoom_at(getattr(ev, "x", 0), zoom_factor(raw))
        return "break"

    def _plot_touchpad(self, ev):
        """Tk 9 trackpad gesture over the plot: zoom proportionally.
        dy > 0 (away from the user) zooms in, mirroring wheel-up."""
        dy = touchpad_dy(ev.delta)
        if dy:
            self._zoom_at(getattr(ev, "x", 0), zoom_factor(dy))
        return "break"

    def _zoom_at(self, anchor_x, factor):
        """Scale the frequency axis by `factor` (>1 in, <1 out) keeping
        the frequency under anchor_x fixed; clamped to the full sweep
        range, and snapping back to the full view when zoomed all the
        way out."""
        geo = getattr(self, "_geo", None)
        if geo is None:
            return
        px0, px1 = geo[0], geo[1]
        if px1 <= px0:
            return
        flo, fhi = self._range()
        lf = math.log10(flo)
        lh = math.log10(fhi) - lf
        sw = self.at1.sweep
        lo0, hi0 = sorted((sw["stop_hz"], sw["start_hz"]))
        if not (lo0 > 0 and hi0 > 0):
            lo0, hi0 = flo, fhi        # no sweep bounds: clamp to view
        L0 = math.log10(lo0)
        S0 = math.log10(hi0) - L0
        ax = min(max(anchor_x, px0), px1)
        la = lf + (ax - px0) / (px1 - px0) * lh   # anchor in log space
        nlh = lh / factor
        if nlh >= S0 - 1e-9:               # eps: 1.25/0.8 round-trips
            if self.zoom:
                self.zoom = None
                self.clear_cross()
                self.draw()
            return
        nlh = max(nlh, math.log10(1.05))          # ~5% min span
        nlf = la - (la - lf) / factor
        nlf = min(max(nlf, L0), L0 + S0 - nlh)
        self.zoom = (10 ** nlf, 10 ** (nlf + nlh))
        self.clear_cross()
        self.draw()


class At1Gui:
    """Window chrome: menu, action bar, tab strip, status bar, tab manager."""

    def __init__(self, root):
        self.root = root
        self.tabs = []              # list of At1Tab, in open order
        self.current = None         # selected At1Tab or None
        self._icon_btns = []        # canvas icon buttons (action bar)
        self.dark_var = tk.BooleanVar(value=False)
        self.t = THEMES["light"]
        self.pal = PALETTE
        self.font = tk.font.Font(family="Helvetica", size=11)
        self.small = tk.font.Font(family="Helvetica", size=9)
        self.icon_font = tk.font.Font(family="Helvetica", size=8,
                                      weight=tk.font.BOLD)

        root.title("at1 viewer")
        root.geometry("1180x680")
        root.configure(bg=self.t["win"])
        self._build_menu()
        # Tk 9 trackpad gestures that land on widgets without their own
        # binding (e.g. the frozen column header) still scroll the table
        root.bind_all("<TouchpadScroll>", self._touchpad_fallback, add="+")

        # ------------------------------------------------------ action bar
        self.abar = tk.Frame(root, bg=self.t["win"])
        self.abar.pack(fill=tk.X, side=tk.TOP)
        self.open_btn = self._icon_label(self.abar, "folder", self.ask_open,
                                         hint="Open…  (Cmd+O)",
                                         padx=(8, 2))
        self.show_btn = self._icon_label(self.abar, "eye",
                                         lambda: self.set_all(True),
                                         hint="Show all traces")
        self.hide_btn = self._icon_label(self.abar, "eye_off",
                                         lambda: self.set_all(False),
                                         hint="Hide all traces")
        self.reset_btn = self._icon_label(self.abar, "zoom", self.reset_zoom,
                                          hint="Reset zoom")
        self.cur1_btn = self._chrome_label(self.abar, "Cur 1",
                                           lambda: self._cur_toggle(0))
        self.cur2_btn = self._chrome_label(self.abar, "Cur 2",
                                           lambda: self._cur_toggle(1))
        self.export_btn = self._icon_label(self.abar, "png", self.export_png,
                                           hint="Export PNG…  (Cmd+Shift+E)")
        self.pdf_btn = self._icon_label(self.abar, "pdf", self.export_pdf,
                                        hint="Export PDF…  (Cmd+Shift+P)")
        self.theme_btn = self._icon_label(
            self.abar, "moon", self._toggle_dark, hint="Dark mode",
            side=tk.RIGHT, padx=(2, 10))

        # ------------------------------------------------------- tab strip
        self.tabstrip = tk.Frame(root, bg=self.t["win"])
        self.tabstrip.pack(fill=tk.X, side=tk.TOP)

        # --------------------------------------------------- content stack
        self.content = tk.Frame(root, bg=self.t["win"])
        self.content.pack(fill=tk.BOTH, expand=True)
        self.empty = tk.Label(self.content, bg=self.t["win"],
                              fg=self.t["empty"], font=self.font,
                              text="File → Open…   (Cmd+O)")

        # ------------------------------------------------------ status bar
        sbar = tk.Frame(root, bd=1, relief=tk.SUNKEN, bg=self.t["win"])
        sbar.pack(fill=tk.X, side=tk.BOTTOM)
        self.status = tk.Label(sbar, anchor=tk.W, padx=6, pady=2,
                               font=self.small, bg=self.t["win"],
                               fg=self.t["axis"])
        self.status.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.root.after_idle(self._initial_open)

    def _chrome_label(self, parent, text, command, fg=None, bg=None,
                      side=tk.LEFT, padx=(2, 2), pady=3, font=None):
        """Flat label styled as a toolbar button.

        macOS draws tk.Button/tk.Checkbutton natively (Aqua) and ignores
        bg/fg, which breaks the dark theme; tk.Label honors both on every
        platform, so all in-window chrome is label-based.
        """
        bg = self.t["win"] if bg is None else bg
        fg = self.t["axis"] if fg is None else fg
        lbl = tk.Label(parent, text=text, font=font or self.small,
                       bg=bg, fg=fg, padx=9, pady=4, cursor="hand2",
                       highlightthickness=0)
        lbl.pack(side=side, padx=padx, pady=pady)
        lbl._base_bg = bg
        lbl._command = command
        lbl.bind("<Button-1>", lambda e, l=lbl: l._command())
        lbl.bind("<Enter>",
                 lambda e, l=lbl: l.configure(bg=self.t["hover"]))
        lbl.bind("<Leave>",
                 lambda e, l=lbl: l.configure(bg=l._base_bg))
        return lbl

    # ------------------------------------------- icon toolbar buttons
    ICON_W, ICON_H = 36, 30

    def _icon_label(self, parent, kind, command, hint=None,
                    side=tk.LEFT, padx=(2, 2)):
        """Canvas-drawn icon button.

        Vector drawing (no font/emoji dependency, Mac + Linux safe);
        the whole canvas is the hit target.  Hover repaints the icon on
        the hover bg and shows `hint` in the status bar."""
        bg = self.t["win"]
        cv = tk.Canvas(parent, width=self.ICON_W, height=self.ICON_H,
                       bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        cv.pack(side=side, padx=padx, pady=3)
        cv._kind = kind
        cv._base_bg = bg
        cv._command = command
        cv._hint = hint
        self._icon_btns.append(cv)
        self._draw_icon(cv)
        cv.bind("<Button-1>", lambda e, c=cv: c._command())

        def _enter(e, c=cv):
            c.configure(bg=self.t["hover"])
            self._draw_icon(c)
            if c._hint:
                c._prev_status = self.status.cget("text")
                self.status.config(text=c._hint)

        def _leave(e, c=cv):
            c.configure(bg=c._base_bg)
            self._draw_icon(c)
            if c._hint:
                self.status.config(text=getattr(c, "_prev_status", ""))

        cv.bind("<Enter>", _enter)
        cv.bind("<Leave>", _leave)
        return cv

    def _draw_icon(self, cv):
        """Draw the vector icon for `cv`.  Icons live on a 16x16 design
        grid scaled 1.5x (24 px square) and centred in the canvas; the
        png/pdf pages use the full canvas; redrawn on every theme/hover
        change so the moon cut-out always matches the button bg."""
        t = self.t
        kind = cv._kind
        fg = t["select_fg"] if cv._base_bg == t["select_bg"] else t["axis"]
        bg = cv.cget("bg")
        cv.delete("all")
        s = 1.5
        ox = (self.ICON_W - 16 * s) / 2
        oy = (self.ICON_H - 16 * s) / 2

        def X(x):
            return ox + x * s

        def Y(y):
            return oy + y * s

        if kind == "folder":
            cv.create_polygon(X(1), Y(3), X(6), Y(3), X(7.5), Y(5), X(15), Y(5),
                              X(15), Y(13), X(1), Y(13),
                              fill=fg, outline=fg)
        elif kind == "eye":
            cv.create_oval(X(1), Y(4), X(15), Y(12), outline=fg, width=2)
            cv.create_oval(X(5.5), Y(5.5), X(10.5), Y(10.5),
                           fill=fg, outline=fg)
        elif kind == "eye_off":
            cv.create_oval(X(1), Y(4), X(15), Y(12), outline=fg, width=2)
            cv.create_oval(X(5.5), Y(5.5), X(10.5), Y(10.5),
                           fill=fg, outline=fg)
            cv.create_line(X(2), Y(14), X(14), Y(2), fill=bg, width=4)
            cv.create_line(X(2), Y(14), X(14), Y(2), fill=fg, width=2)
        elif kind == "zoom":
            # magnifying glass with a small page (folded corner) inside
            cv.create_oval(X(1), Y(1), X(11), Y(11), outline=fg, width=2)
            cv.create_line(X(10), Y(10), X(15), Y(15), fill=fg, width=2)
            cv.create_polygon(X(4), Y(3.5), X(6.5), Y(3.5), X(8), Y(5),
                              X(8), Y(8.5), X(4), Y(8.5),
                              outline=fg, width=1)
            cv.create_line(X(6.5), Y(3.5), X(6.5), Y(5), X(8), Y(5),
                           fill=fg, width=1)
        elif kind in ("png", "pdf"):
            # file page (folded corner) filling the button, readable label
            cv.create_polygon(2, 2, 23, 2, 33, 12, 33, 28, 2, 28,
                              outline=fg, width=2, fill="")
            cv.create_line(23, 2, 23, 12, 33, 12, fill=fg, width=2)
            cv.create_text(17.5, 19, text=kind.upper(), fill=fg,
                           font=self.icon_font)
        elif kind == "moon":
            cv.create_oval(X(1), Y(1), X(14), Y(14), fill=fg, outline=fg)
            cv.create_oval(X(7), Y(-1), X(17), Y(9), fill=bg, outline=bg)

    def _toggle_dark(self):
        self.dark_var.set(not self.dark_var.get())
        self.apply_theme()

    def _touchpad_fallback(self, event):
        """Route unconsumed <TouchpadScroll> gestures (Tk 9 trackpad) to
        the table of the tab under the pointer.  Widgets with their own
        binding consume the event with "break", so this only sees events
        over chrome like the frozen column header."""
        w = self.root.winfo_containing(event.x_root, event.y_root)
        while w is not None:
            for tab in self.tabs:
                if w is tab.legend:
                    tab._legend_touchpad(event)
                    return "break"
            w = w.master

    def _initial_open(self):
        for p in sys.argv[1:]:
            self.open_file(p)
        if not self.tabs:
            # no files given: start empty, don't pop the open dialog
            self.empty.pack(fill=tk.BOTH, expand=True)
            self.status.config(text="no file open")

    # ------------------------------------------------------------- menu
    def _build_menu(self):
        m = tk.Menu(self.root)
        fm = tk.Menu(m, tearoff=0)
        fm.add_command(label="Open…", accelerator="Cmd+O",
                       command=self.ask_open)
        fm.add_command(label="Close tab", accelerator="Cmd+W",
                       command=self.close_current)
        fm.add_command(label="Export CSV…", accelerator="Cmd+E",
                       command=self.export_csv)
        fm.add_command(label="Export PNG…", accelerator="Cmd+Shift+E",
                       command=self.export_png)
        fm.add_command(label="Export PDF…", accelerator="Cmd+Shift+P",
                       command=self.export_pdf)
        fm.add_separator()
        fm.add_command(label="Quit", accelerator="Cmd+Q",
                       command=self.root.destroy)
        m.add_cascade(label="File", menu=fm)

        vm = tk.Menu(m, tearoff=0)
        vm.add_command(label="Show all", command=lambda: self.set_all(True))
        vm.add_command(label="Hide all", command=lambda: self.set_all(False))
        vm.add_command(label="Reset zoom", command=self.reset_zoom)
        vm.add_separator()
        vm.add_checkbutton(label="Dark mode", variable=self.dark_var,
                           command=self.apply_theme)
        m.add_cascade(label="View", menu=vm)

        hm = tk.Menu(m, tearoff=0)
        hm.add_command(label="About / format", command=self.about)
        m.add_cascade(label="Help", menu=hm)
        self.root.config(menu=m)
        self.root.bind("<Command-o>", lambda e: self.ask_open())
        self.root.bind("<Command-w>", lambda e: self.close_current())
        self.root.bind("<Command-e>", lambda e: self.export_csv())
        self.root.bind("<Command-Shift-E>", lambda e: self.export_png())
        self.root.bind("<Command-Shift-P>", lambda e: self.export_pdf())

    def about(self):
        messagebox.showinfo(
            "at1 viewer",
            "Audio Precision System One .at1 viewer.\n\n"
            "Data: OLE streams DataMan/.../Column0 (frequency) and\n"
            "Column1..N (analyzer traces); 25-byte records, float64 fields.\n"
            "Cycle names/comments from GraphInfo; notes and graph title\n"
            "from GeepChassis.\n\n"
            "Several files can be open, one per tab (✕ closes).\n"
            "Legend click toggles a trace.  Drag, or wheel / two-finger\n"
            "gesture over the plot, zooms around the cursor;\n"
            "double-click resets.  See README.md for the format.")

    # ---------------------------------------------------------- file ops
    def ask_open(self):
        paths = filedialog.askopenfilenames(
            title="Open .at1 file(s)",
            filetypes=[("AP1 capture", "*.at1"), ("All files", "*")])
        for p in paths:
            self.open_file(p)

    def open_file(self, path):
        # already open? just select its tab
        for tab in self.tabs:
            if os.path.realpath(tab.at1.path) == os.path.realpath(path):
                self.select_tab(tab)
                return
        try:
            at1 = At1File(path)
        except Exception as exc:
            messagebox.showerror("Open failed", f"{path}\n\n{exc}")
            return
        tab = At1Tab(self.content, self, at1)
        # widget first: _unique_label reads tab_btn off every open tab
        self._add_tab_widget(tab)
        self.tabs.append(tab)
        self.select_tab(tab)

    def close_tab(self, tab):
        idx = self.tabs.index(tab)
        tab.widget.destroy()
        tab.destroy()          # remove the tab frame from content too
        self.tabs.remove(tab)
        if self.tabs:
            self.select_tab(self.tabs[min(idx, len(self.tabs) - 1)])
        else:
            self.current = None
            self._update_cur_btns()
            self.empty.pack(fill=tk.BOTH, expand=True)
            self.root.title("at1 viewer")
            self.status.config(text="no file open")

    def close_current(self):
        if self.current is not None:
            self.close_tab(self.current)

    def select_tab(self, tab):
        self.empty.pack_forget()
        for other in self.tabs:
            other.pack_forget()
        tab.pack(fill=tk.BOTH, expand=True)
        self.current = tab
        self._restyle_tabs()
        self._update_cur_btns()
        self.status.config(text=tab.info_text())
        tab.after_idle(tab.draw)

    # -------------------------------------------------------- tab widgets
    def _unique_label(self, name):
        taken = {t.tab_btn.cget("text") for t in self.tabs}
        if name not in taken:
            return name
        n = 2
        while f"{name} ({n})" in taken:
            n += 1
        return f"{name} ({n})"

    def _add_tab_widget(self, tab):
        cont = tk.Frame(self.tabstrip, bg=self.t["win"])
        tab.widget = cont
        tab.tab_btn = self._chrome_label(
            cont, self._unique_label(tab.name),
            lambda t=tab: self.select_tab(t))
        tab.close_btn = self._chrome_label(
            cont, "✕", lambda t=tab: self.close_tab(t),
            fg=self.t["row_off_text"], padx=(1, 7))
        cont.pack(side=tk.LEFT, padx=(4, 0), pady=(3, 0))

    def _restyle_tabs(self):
        for tab in self.tabs:
            sel = tab is self.current
            base = self.t["legend_bg"] if sel else self.t["win"]
            for b in (tab.tab_btn, tab.close_btn):
                b._base_bg = base
                b.configure(bg=base)
            tab.tab_btn.configure(fg=self.t["legend_text"] if sel
                                  else self.t["axis"])
            tab.close_btn.configure(fg=self.t["row_off_text"])
            tab.widget.configure(bg=self.t["win"])

    # ------------------------------------------------------------- theme
    def apply_theme(self):
        name = "dark" if self.dark_var.get() else "light"
        self.t = THEMES[name]
        self.pal = PALETTES[name]
        t = self.t
        self.root.configure(bg=t["win"])
        self.abar.configure(bg=t["win"])
        self.tabstrip.configure(bg=t["win"])
        self.content.configure(bg=t["win"])
        self.empty.configure(bg=t["win"], fg=t["empty"])
        self.status.configure(bg=t["win"], fg=t["axis"])
        for b in (self.cur1_btn, self.cur2_btn):
            b._base_bg = t["win"]
            b.configure(bg=t["win"], fg=t["axis"])
        for cv in self._icon_btns:
            # moon stays highlighted while dark mode is on
            cv._base_bg = (t["select_bg"]
                           if cv._kind == "moon" and self.dark_var.get()
                           else t["win"])
            cv.configure(bg=cv._base_bg)
            self._draw_icon(cv)
        self._update_cur_btns()
        self._restyle_tabs()
        for tab in self.tabs:
            tab.apply_theme()

    # --------------------------------------------------- actions on active tab
    def set_all(self, on):
        if self.current is not None:
            self.current.set_all(on)

    def reset_zoom(self):
        if self.current is not None:
            self.current.reset_zoom()

    def _cur_toggle(self, k):
        if self.current is not None:
            self.current.toggle_cursor(k)

    def _update_cur_btns(self):
        """Highlight the Cur buttons while the active tab has that
        cursor on (selection blue), like the other toggles."""
        t = self.t
        for k, btn in enumerate((self.cur1_btn, self.cur2_btn)):
            on = (self.current is not None
                  and self.current.cursors[k] is not None)
            bg = t["select_bg"] if on else t["win"]
            btn._base_bg = bg
            btn.configure(bg=bg, fg=t["select_fg"] if on else t["axis"])

    def export_csv(self):
        if self.current is not None:
            self.current.export_csv()

    def export_png(self):
        if self.current is not None:
            self.current.export_png()

    def export_pdf(self):
        if self.current is not None:
            self.current.export_pdf()


def main():
    root = tk.Tk()
    At1Gui(root)
    root.mainloop()


if __name__ == "__main__":
    main()
# ap1-viewer — Audio Precision System One `.at1` file decoder

![at1 viewer screenshot](screenshot.png)

`at1view.py` decodes and displays `.at1` capture files written by APwin
(Audio Precision System One / "Gen/Cycad"-era PC software). Reverse-engineered
from the 17 captures in this directory (originals on `/Volumes` are never
modified; work on local copies only).

## Usage

```
at1view.py FILE info                 OLE streams, sweep parameters, traces, metadata
at1view.py FILE summary              per-cycle statistics table
at1view.py FILE table CYCLE          point-by-point table for one cycle
at1view.py FILE plot CYCLE           ASCII log-frequency plot of one cycle
at1view.py FILE csv [OUTFILE]        wide CSV export (freq + dB + linear per cycle)
at1view.py FILE streams              list OLE streams
```

Argument order is `FILE COMMAND`. Requires `olefile`:
`python3 -m pip install --user --break-system-packages olefile`

## GUI

`at1gui.py` (Tkinter, no matplotlib) is a multi-tab viewer — every open
`.at1` file gets its own tab with an independent legend, zoom and crosshair:

```
python3 at1gui.py [FILE.at1 ...]
```

Launching without a file opens an empty state (no file dialog). Layout: menu
bar on top, an action bar below it (**Open…**, **Show all**, **Hide all**,
**Reset zoom**, **Dark mode** toggle), then the tab strip, then the plot, the
GeepChassis note strip and the trace list at the very bottom, and a status bar
at the bottom.

- **Tabs**: File → Open… (Cmd+O) accepts multiple files at once; each tab is
  titled with the file name (duplicates get a "(2)" suffix) and has a ✕
  button. Re-opening an already-open file just selects its tab.
  Cmd+W closes the current tab. The window title is always "at1 viewer".
- **Trace table** (bottom, AP-original style): a column table —
  `toggle | Sweep | Trace | Color | Line Style | Thick | Data | Axis |
  Comment` — with a frozen header row and one row per (cycle × data
  column) pair. The Data column shows the GraphInfo `Anlr.*` analyzer
  function, Comment the file's per-cycle comment, and Color a swatch in
  the trace's plot colour plus its palette name. Click the ✕ toggle cell
  → show/hide that trace; click anywhere else on the row → select it
  (AP-style blue highlight; click again to clear). Show all / Hide all act
  on the current tab. The table defaults to a ~7-row cap so the plot
  keeps most of the space; longer lists scroll vertically (scrollbar,
  mouse wheel, or Tk 9 trackpad gesture — gestures over the frozen
  header scroll the list too).
- drag the sash above the table → resize the table vs. the plot (the
  plot keeps a minimum height); double-click the sash to restore the
  automatic cap
- drag on the plot → zoom to that frequency range; mouse wheel or
  two-finger trackpad gesture over the plot → zoom around the cursor
  frequency; double-click → reset
- zoom strip: while zoomed, a thin strip below the plot shows where the
  zoom window sits inside the full sweep range — drag it left/right to
  pan the window, click outside it to jump the window there
- hover → crosshair readout at the nearest sweep point: one line per
  visible trace with sweep number, trace number and value — values in
  a right-aligned column, each coloured like its trace; worst
  (highest dB) first
- **Note strip**: below the plot, the GeepChassis graph title (bold-ish,
  axis colour) and the operator's measurement note (wraps to the window
  width) are shown per tab — both follow the dark/light theme. Next to the
  title, an **EQ banner** shows the active EQMan curve (green, e.g.
  `EQ: Riaa-pre.adq`) or `EQ: flat` in grey.
- File → Export CSV (Cmd+E) writes the same wide CSV as `at1view.py csv`
- Dark mode: action-bar toggle or View → Dark mode (AP-style black plot
  background, brighter trace palette); Y axis uses 5 dB AP-style majors
  with minor gridlines, adapting when zoomed in

Needs `tkinter` (on homebrew python: `brew install python-tk@3.14`).
Works on macOS and Linux; on macOS the system Python 3.9 Tk is too old —
use homebrew python3.14 (the app re-execs into a working interpreter).

## Decoded format

Verified across all 17 files in this directory. `.at1` is an OLE
(compound-file) container.

### File structure

| Stream | Contents |
|---|---|
| `DataMan/SweepData/DataObject/Data/Column0` | frequency axis (X values) |
| `DataMan/SweepData/DataObject/Data/Column1` … `ColumnN` | analyzer traces (Y) |
| `DataMan/SweepData/DataObject/SweepInfo` | sweep geometry |
| `DataMan/SweepData/DataObject/GraphInfo` | cycle names + comments |
| `ChassisMan/GeepChassis` | user note + graph title |
| `ChassisMan/TimeChassis` | 7 instrument config parameters |
| `ChassisMan/S1Chassis` | analyzer/generator config (@564 = display scale) |

### Data records — "Variant B" (all 17 files)

Relative to each preamble `PRE = 18 00 01 00` at stream offset `p`:

```
p+0   18 00 01 00            preamble
p+4   float64 LE  f1         primary value
p+14  01 00
p+16  float64 LE  f2         secondary value
p+22  flag                     0x03 = first point of a cycle, 0x01 = other
p+23  82
p+24  00                       stride = 25 bytes
```

Record count = int32 LE at `p − 4` (the four bytes before the first
preamble), exact in every file. An older layout ("Variant A") is kept as an
auto-detected fallback, gated on the byte pattern preceding the preamble.

**Cycle semantics**: flag `0x03` marks the first data point of each cycle;
`0x01` marks the others. A "marker" record (flag 0x03, real data) is part of
its cycle — a cycle of N records includes the marker (51 = 50 pts + 1,
21 = 20 + 1). Non-axis columns reuse Column0's cycle boundaries.

### Column semantics

- **Column0** is the frequency axis: `f2 == f1` in every record.
- **THD-type files**: Column1 `f2 == 10^(f1/20)` exactly — f1 = THD+N in dB,
  f2 = linear ratio.
- **Freq-type files** (8 of 17): each extra column is a *separate analyzer
  trace* with a constant per-file scale `c`: `f2 = c · 10^(f1/20)`, where
  `c = 0.628902` (emt_088_freq, emt_039_freq, alex_raia_2, opamp_inverter_freq,
  emt_k2_riaa) or `c = 0.859611` (emp_088_freq and the lundahl freq-type).
  The viewer exposes this as `trace.scale` and never assumes `c == 1`.

### Sweep geometry (SweepInfo, 120 bytes)

Float64 LE fields:

| Offset | Meaning |
|---|---|
| 8 | start frequency, Hz |
| 16 | stop frequency, Hz |
| 44 | **points per sweep cycle** (int32; 50 / 20 / 60 across the files) |
| 48 | unknown (−1999.8 in emt_039_thd) |
| 56 | per-step ratio (geometric sweep, high → low) |
| 70 / 78 | probably display range, dB |

### Trace names & comments (GraphInfo)

Entry layout (variable-length, entries need not be contiguous — the decoder
scans with `find`):

```
+0   1c 00
+2   int32 type      1 = cycle group start ("Anlr.*" trace),
                     2 = attaches to current group ("Anlr.Level A")
+4   2-byte field
+8   77 06 75 06     marker
+12  namelen (0x11 / 0x10 / 0x0c — varies; read dynamically)
+13  name (cp1252, must start with "Anlr." to be accepted)
      01 20 [clen] [comment]
```

A type-1 entry starts a cycle group; type-2 entries attach to it. A comment
may attach to *either* entry in a group — non-empty comments are joined per
group. `len(groups) == ncyc` in all 17 files. The viewer exposes:
`names`, `comments`, `funcs` (per-cycle), and `title`/`notes` (below).

### GeepChassis (note + title)

~10-byte binary header (`33 00 8b 13 …`), text from offset ~10. The **note**
is the first printable run with ≥3 alpha chars, joined across exactly `\r\n`
gaps. The **title** is the printable text immediately before the
`01 00 01 00` terminator; note and title are separated by `0x1a`, `0x15`,
or inline `" / "` (rsplit on the last one). Title requires ≥3 alpha chars.

### ChassisMan (instrument configuration)

- **TimeChassis** (516 B): 12-byte header (`72 00` | 3×2-byte pointers |
  `00 00` | record count u16 @10), then 7 records × 72 B from offset 12.
  Per record: id u16 @+0, float64 value @+7. The id→value map is identical
  in all 17 files: `0x186b→1.0, 0x186c→4.0, 0x186d→0.5, 0x186e→0.03,
  0x186f/70/71→1.0`. Exposed as `at1.time_params` (dict id→value).
- **S1Chassis** (23335 B): float64 @564 equals the per-trace display scale
  in all 8 freq-type files (THD-type files hold the 0.387298 chassis
  constant there instead). @594 is the constant 0.38729833 = √0.6/2 =
  √0.15 (half the 600 Ω dBu reference) in all 17 files. Remaining level-like
  fields do not decode safely and are left unparsed (see METADATA.md).
  Exposed as `at1.s1_scale`.
- **AuxChassis** (748 B) / **RegChassis** (503 B, 5/17 files): byte-identical
  across the files that contain them — no per-file information, not parsed.
- `at1.chassis_streams` lists every `ChassisMan/*` stream with its size.

### EQMan (EQ curve)

`EQMan/BaseStream` is `[98 00 02 00][len][path (len bytes)]` + trailer.
`len == 0` (`00 ff 00 ff`) means no EQ (flat); otherwise the path is a
Windows-style `.adq` file, e.g. `C:\Apwin\Eq\Riaa-pre.adq`. 8 of 17 captures
ran with the RIAA-pre curve; exposed as `at1.eq_path` (`str | None`).

### LimitsInfo (pass/fail limits)

`DataMan/.../LimitsInfo` is the identical 14-byte filler (`11 00` + 7×`82 00`)
in all 17 captures, and no limit values exist anywhere else in the files —
none of these sweeps ever defined pass/fail limits, so the viewer draws none.

## Python API

```python
from at1view import At1File
at1 = At1File(path)

at1.cycle(cyc, trace=0)      # [(freq_hz, db), ...] for one cycle of a trace
at1.cycle_lin(cyc, trace=0)  # same, linear amplitude
at1.trace(i)                 # Trace with .column, .cycles, .scale
at1.traces                   # list of Trace (index 0 = frequency axis)
at1.ncyc, at1.npt            # cycles, points per cycle
at1.cyc_bounds(cyc)          # record range of a cycle (shared across columns)
at1.names, at1.comments      # per-cycle GraphInfo name / comment
at1.funcs                    # per-cycle analyzer function string
at1.notes, at1.title         # GeepChassis note and graph title
at1.eq_path                  # EQMan EQ curve file (str) or None (flat)
at1.chassis_streams          # {name: size B} for every ChassisMan/* stream
at1.time_params              # TimeChassis {id: value} (static across files)
at1.s1_scale                 # S1Chassis @564 display-scale field (float)
at1.sweep                    # dict: start_hz, stop_hz, ratio, pts_per_cycle, ...
```

The old flat `at1.vals` / `at1.freqs` attributes no longer exist — the
viewer and CLI use the per-cycle API above.

## emt_039_thd.at1 — measurement notes

- Sweep: 51 points, 100 kHz → 10 Hz, ratio 0.83176/step.
- THD+N measured over the full 10 Hz–100 kHz bandwidth, 80 kHz notch filter,
  at board output +20 dBu (7.75 V rms); AP1 generates 5 mV rms with inverted
  RIAA EQ into the RIAA first stage, so the AP1 residual (cy7/cy8,
  ≈ −53.6 dB / −67.5 dB) reads worse in dB than it would at board-level
  signal.
- Key traces: cy8 "ap1 80khz" = generator floor −67.5 dB flat; cy12
  "088 mod right" best board-alone result (−75.0 dB @ 158.5 Hz, midband mean
  −70.0); cy13/14 "039 + 088 mod 600R xlr right/left" = the emt_039 front
  end in chain: −42.7 / −49.6 dB midband mean, rising steeply to ≈ −3.9 dB
  at 100 kHz — the front end is the dominant noise contributor and shows an
  unexplained HF rise (suspect: HF instability or notch failure; check ±17 V
  rails and OPA726 outputs for MHz oscillation).
- Companion files here: `emt_039_freq.at1` (frequency response),
  `Last.at1` (most recent capture, Jun 14 2026).
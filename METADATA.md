# `.at1` metadata catalog & integration suggestions

Deeper file-format analysis over all 17 captures in this directory.
Companion to README.md (format reference) — this file lists *everything*
available in the container and what the viewer could still integrate.

## 1. Stream inventory (17/17 files unless noted)

| Stream | Present | Contents | Status |
|---|---|---|---|
| `DataMan/.../Data/Column0..N` | 17 (Column2 in 5) | sweep records: freq axis + analyzer traces | **decoded** |
| `DataMan/.../SweepInfo` | 17 | start/stop Hz, ratio, points-per-cycle @+44 | **decoded** (partial) |
| `DataMan/.../GraphInfo` | 17 | per-cycle trace names + comments (Anlr.*); 5 dual-trace files carry a second entry per cycle | **decoded** (`funcs`, `comments`, `trace_funcs`) |
| `DataMan/.../LimitsInfo` | 17 | pass/fail limit lines per sweep | **decoded (empty)** — identical 14-byte filler `11 00` + 7×`82 00` in every capture |
| `ChassisMan/GeepChassis` | 17 | user note + graph title | **decoded** |
| `ChassisMan/TimeChassis` | 17 | 7 instrument time/config params (id → float64) | **decoded** (`time_params`) |
| `ChassisMan/S1Chassis` | 17 | analyzer/generator config; @564 = trace display scale | **partially decoded** (`s1_scale`) |
| `ChassisMan/AuxChassis` | 17 | instrument aux config | byte-identical in all 17 (not parsed) |
| `ChassisMan/RegChassis` | 5/17 | instrument registration | byte-identical in the 5 (not parsed) |
| `PanelMan/Panel 0..120` + `PanelMan/Graph` | 17 | APwin UI state: panel layouts, graph windows | not decoded |
| `EQMan/BaseStream` | 17 | RIAA/EQ filter settings per sweep | **decoded** (`eq_path`) |
| `PrintSetup`, `SweepHistory/...` | 17 | print config; sweep history | **byte-identical in all 17** (not parsed) |
| `*/BaseStream` | 17 | OLE boilerplate padding | ignored |

## 2. What is already decoded & exposed

1. **Record layout (Variant B)** — 25-byte records keyed on preamble
   `18 00 01 00`; float64 f1 @+4, f2 @+16, flag @+22 (`0x03` = cycle first
   point), `82 00` tail; record count = int32 at `p−4`. Variant A kept as
   gated fallback. Proven on all 17 files.
2. **Cycle semantics** — marker record belongs to its cycle (51 = 50+1,
   21 = 20+1); non-axis columns share Column0's cycle boundaries.
3. **Column semantics** — Column0 = frequency; THD files: f2 = 10^(f1/20);
   freq-type files: per-trace constant scale c (0.628902 / 0.859611),
   exposed as `trace.scale`.
4. **GraphInfo grouping** — entry layout `1c 00 [type] [2B] [77 06 75 06]
   [namelen][name] [01 20 [clen][comment]]`; type-1 starts a cycle group,
   type-2 attaches to it. The 5 dual-trace captures (alex_raia_2,
   emt_039_freq, emt_088_freq, emt_k2_riaa, opamp_inverter_freq — exactly
   the RegChassis/160 B-SweepInfo files) carry **two entries per cycle**:
   type-1 `Anlr.Ampl (2-Ch.)` + type-2 `Anlr.Level A`; the other 12 files
   have one type-1 entry per cycle. A comment may attach to either entry
   (emt_k2_riaa: type-1; emt_039_freq/emt_088_freq/opamp_inverter_freq:
   type-2; alex_raia_2: none). Exposed as `names`, `comments`, `funcs`
   (per cycle) and `trace_funcs[cyc][ti]` (per trace — the GUI Data column
   and row labels use it, so dual-trace rows show Ampl / Level A
   separately).
5. **GeepChassis** — note (joined `\r\n` runs) + title (before `01 00 01 00`
   terminator; separated by `0x1a` / `0x15` / `" / "`). Exposed as `notes`,
   `title`.
6. **SweepInfo** — start/stop Hz, per-step ratio, points-per-cycle @+44.
7. **ChassisMan** — `chassis_streams` inventory (name → size), `time_params`
   (TimeChassis id → value), `s1_scale` (S1Chassis @564). Details:
   - **TimeChassis**: 12-byte header (`72 00` | 3×2-byte pointers | `00 00` |
     record count u16 @10), then 7 records × 72 B starting at offset 12;
     per record: id u16 @+0, float64 @+7. Single static map in all 17:
     `0x186b→1.0, 0x186c→4.0, 0x186d→0.5, 0x186e→0.03, 0x186f/70/71→1.0`.
   - **S1Chassis @564**: equals the per-trace display scale in all 8 freq-type
     files (0.628902 / 0.859611); THD-type files carry the 0.387298 chassis
     constant there (matching scale 1.0).
   - **S1Chassis @594**: 0.38729833 = √0.6/2 = √0.15 exactly — half the
     600 Ω / 1 mW dBu reference (0.7746 V); constant in all 17 files.
     0.7746 also appears at S1 @19314 in some files.
   - **S1Chassis remainder NOT parsed**: level-like fields (@17994, @17864,
     @20754, @21394, @22092, @22649) do not decode safely (e.g. @17994 spans
     0.0003–1.23, @20754 = 0.9966 for all THD files but 0.000019–9.98 for
     freq files, emt_amp anomalies) — documented rather than speculatively
     parsed, same lesson as LimitsInfo.
   - **AuxChassis** (748 B): one distinct hash across all 17 files.
     **RegChassis** (503 B): one distinct hash across the 5 files that have
     it. Both left unparsed — identical content carries no per-file info.
     Same story for **PrintSetup** (48 B, md5 `8bb4aa11`),
     **SweepHistory/BaseStream** (2 B) and **SweepHistoryObject/BaseStream**
     (10894 B, md5 `2a40fffd`): byte-identical in all 17 captures, so no
     per-file provenance info exists to parse.

## 3. Integration suggestions (priority order)

**High value, low effort**

1. **Show `notes` + `title` in the GUI** — **done**: note strip below the
   plot (title + wrapped note, theme-aware).
2. **EQMan decode → RIAA/EQ banner** — **done**: `EQMan/BaseStream` =
   `[98 00 02 00][len][path]`; `len==0` = flat. Exposed as `eq_path`;
   GUI shows a green `EQ: Riaa-pre.adq` banner (grey `EQ: flat` otherwise)
   next to the graph title. 8/17 captures ran with the RIAA-pre curve —
   note `emp_088_thd` had EQ but `emp_088_freq` did not.
3. **LimitsInfo overlay** — **done with finding: no overlay possible**.
   `LimitsInfo` is the same 14-byte filler (`11 00` + 7×`82 00`) in all 17
   captures, and no limit-like strings exist in any stream of any file —
   none of these captures ever defined pass/fail limits, so there is
   nothing to draw. Documented rather than built speculatively.
4. **Per-cycle summary table in GUI** — the CLI `summary` (midband mean,
   min/max per cycle) as a viewable panel; useful for quickly comparing the
   17 captures without the terminal.

**Medium value, medium effort**

5. **ChassisMan decode** (S1/Reg/Aux/TimeChassis) — **done (conservative
   scope)**: `chassis_streams` inventory, `time_params` (TimeChassis
   id→value), `s1_scale` (@564) exposed in `at1view.py` + `info` CLI;
   TimeChassis table and S1Chassis field survey documented in section 2.
   Level-like S1 fields left undecoded (unsafe); Aux/Reg are byte-identical
   across files so parsing them adds nothing per-file.
6. **SweepInfo deep-dive** — offsets 48/70/78 (display range etc.) and any
   trigger/settling fields; richer status line ("sweep: 20 Hz–20 kHz,
   50 pts, ratio 1.26").
7. **Marker-record content** — the flag-0x03 "marker" records carry real
   data; verify whether they are duplicates of the first point or carry
   per-cycle status (settled flag) and surface them in `table` output.

**Low priority / archival**

8. **PanelMan/Graph decode** — APwin window/panel geometry; only useful for
   faithfully reproducing the original on-screen layout.
9. **PrintSetup / SweepHistory** — provenance info (print config, capture
   ordering); could feed a "file history" tooltip.
10. **Round-trip writer** — emit `.at1`-compatible OLE files so external
    tools can re-ingest our CSVs; only needed if we want APwin to open
    viewer output (APwin is Windows-era; probably not worth it).

## 4. Verified invariants (regression anchors)

- `len(GraphInfo groups) == ncyc` — all 17 files.
- `len(trace_funcs[cyc]) == len(traces)` and `trace_funcs[cyc][0] ==
  funcs[cyc]` — all 17 files; the 5 dual-trace captures list exactly
  `[Anlr.Ampl (2-Ch.), Anlr.Level A]` per cycle.
- Record count @ `p−4` matches decoded record count — all 17 files.
- THD files: `|f2 − 10^(f1/20)|` within ~1e-15 relative — all records.
- Freq-type scale constant per file: c ∈ {0.628902, 0.859611} — all 8 files.
- emt_039_thd `summary` midband means unchanged from pre-refactor baseline
  (cy7 −53.643 … cy16 −58.769).
- TimeChassis id→value map identical in all 17 files (single distinct map).
- S1Chassis @564 == per-trace scale in all 8 freq-type files; @594 ==
  0.38729833 (√0.15) in all 17 files.
- Trace scale detection: all 8 freq files detect the @564 constant exactly;
  THD-type files detect scale 1.0 (f2 == 10^(f1/20), c == 1).
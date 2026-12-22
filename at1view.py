#!/usr/bin/env python3
"""at1view.py — display the contents of Audio Precision System One .at1 files.

Decodes the OLE compound-file structure used by APwin:
  DataMan/SweepData/DataObject/Data/Column0..N -> one float stream each
      Column0 = sweep frequency (log axis); Column1 (and Column2 where
      present) = analyzer traces
  DataMan/SweepData/DataObject/SweepInfo  -> sweep parameters, points/cycle
  DataMan/SweepData/DataObject/GraphInfo  -> per-cycle function + comment
      (dual-trace files carry a second entry: the trace-2 function)
  ChassisMan/GeepChassis                  -> free-form user notes

Record layout (25 bytes, uniform across all known files):
  [0:4]   18 00 01 00          fixed preamble (records start here)
  [4:12]  float64 LE           field 1
  [12:14] 01 00
  [14:22] float64 LE           field 2
  [22]    point flag: 0x03 = first point of a sweep cycle, 0x01 = others
  [23:25] 82 00
  An int32 record count sits immediately before the first record.

Column semantics (verified over all sample files):
  Column0            field1 == field2 == frequency in Hz
  THD-type files     Column1 field1 = ratio in dB,
                     field2 = 10**(dB/20) exactly
  Freq-type files    Column1/Column2 are two separate analyzer traces,
                     field2 = c * 10**(dB/20) with a per-file scale c
                     (e.g. 0.628902, 0.859611) — never assume c == 1.

Cycle segmentation uses the flag==3 boundaries of Column0 and applies the
same boundaries to every column (Column1/2 may lack interior boundaries).

Usage:
  at1view.py FILE info                 streams, sweep parameters, traces
  at1view.py FILE summary              per-cycle statistics table
  at1view.py FILE table CYCLE          full point-by-point table for one cycle
  at1view.py FILE plot CYCLE           ASCII log-frequency plot of one cycle
  at1view.py FILE csv [OUTFILE]        wide CSV export (freq + dB per cycle)
  at1view.py FILE streams              list OLE streams
Requires: olefile  (python3 -m pip install --user --break-system-packages olefile)
"""
import math
import re
import struct
import sys

try:
    import olefile
except ImportError:
    sys.exit("olefile is required: python3 -m pip "
             "install --user --break-system-packages olefile")

DATA = "DataMan/SweepData/DataObject/Data"
PRE = b"\x18\x00\x01\x00"      # start of every 25-byte record
REC_SIZE = 25


class Trace:
    """One analyzer trace (a data column), split into cycles."""

    def __init__(self, column, cycles, scale=None):
        self.column = column          # "Column0", "Column1", ...
        self.cycles = cycles          # list of lists of (freq, value)
        self.scale = scale            # f2 == scale * 10**(dB/20), or None


class At1File:
    def __init__(self, path):
        self.path = path
        self.ole = olefile.OleFileIO(path)
        streams = ["/".join(s) for s in self.ole.listdir()]
        self.columns = {}             # "ColumnN" -> list[(flag, f1, f2)]
        for name in sorted(streams):
            m = re.fullmatch(re.escape(DATA) + r"/Column(\d+)", name)
            if m:
                recs = self._decode_column(name)
                if recs:
                    self.columns["Column" + m.group(1)] = recs
        if "Column0" not in self.columns:
            raise ValueError("no Column0 data stream found")
        self.freq_recs = self.columns["Column0"]
        # cycle boundaries: flag==3 marks the first record of each cycle
        self.cyc_bounds = [i for i, r in enumerate(self.freq_recs)
                           if r[0] == 3] or [0, len(self.freq_recs)]
        if self.cyc_bounds[-1] != len(self.freq_recs):
            self.cyc_bounds.append(len(self.freq_recs))
        self.ncyc = len(self.cyc_bounds) - 1
        # cycle lengths must agree with the frequency axis
        lens = {self.cyc_bounds[k + 1] - self.cyc_bounds[k]
                for k in range(self.ncyc)}
        if len(lens) != 1:
            print(f"warning: cycles have unequal lengths {sorted(lens)}",
                  file=sys.stderr)
        self.npt = self.cyc_bounds[1] - self.cyc_bounds[0]
        self.traces = []              # data traces (Column1, Column2, ...)
        for cname in sorted(k for k in self.columns if k != "Column0"):
            self.traces.append(self._make_trace(cname))
        self.sweep = self._sweep_info()
        fc = self._graph_info()             # per-cycle (func, comment, tfuncs)
        self.funcs = [f for f, _, _ in fc]
        self.comments = [c for _, c, _ in fc]
        self.trace_funcs = [tf for _, _, tf in fc]
        self.names = [c if c else f for f, c, _ in fc]
        self.notes, self.title = self._geep_notes()
        self.eq_path = self._eq_path()
        self.chassis_streams = self._chassis_streams()
        self.time_params = self._time_params()
        self.s1_scale = self._s1_scale()

    # ------------------------------------------------------------- decoding
    def _decode_column(self, name):
        """Decode one ColumnN stream into [(flag, f1, f2), ...].

        Auto-detects the record region: the first PRE preamble starts record
        0.  Two layouts exist; all sample files use variant B:
          A: [flag][82][00 18 00 01 00][f1:8][01 00][f2:8]  flag @ rec+0
          B: [18 00 01 00][f1:8][01 00][f2:8][flag][82][00] flag @ rec+22
        """
        s = self.ole.openstream(name).read()
        p = s.find(PRE)
        if p < 0:
            return []
        if p >= 3 and s[p - 3] in (1, 3) and s[p - 2] == 0x82 and s[p - 1] == 0:
            start, flag_at = p - 3, 0          # variant A
        else:
            start, flag_at = p, 22             # variant B
        n = (len(s) - start) // REC_SIZE
        if n <= 0:
            return []
        # sanity: the int32 just before the data region is the record count
        if start >= 4:
            cnt = struct.unpack_from("<i", s, start - 4)[0]
            if 0 < cnt != n:
                print(f"warning: {name}: count anchor {cnt} != {n} records",
                      file=sys.stderr)
        recs = []
        for k in range(n):
            o = start + k * REC_SIZE
            f1 = struct.unpack_from("<d", s, o + 4)[0]
            f2 = struct.unpack_from("<d", s, o + 14)[0]
            recs.append((s[o + flag_at], f1, f2))
        return recs

    def _make_trace(self, cname):
        """Build a Trace from a ColumnN stream using Column0's boundaries.

        Each point pairs the frequency axis (Column0 f1) with this column's
        f1, which is the value in dB.
        """
        recs = self.columns[cname]
        freqs = self.freq_recs
        cycles = []
        for k in range(self.ncyc):
            a, b = self.cyc_bounds[k], min(self.cyc_bounds[k + 1], len(recs))
            a = min(a, len(recs))
            cycles.append([(freqs[a + j][1], recs[a + j][1])
                           for j in range(b - a)])
        # scale factor: f2 == c * 10**(f1/20)?  (THD files: c == 1 exactly)
        # f1 is in dB and is normally negative, so we must NOT require f1 > 0
        # (that missed every all-negative sweep, e.g. emt_k2_riaa / THD files).
        # We only need f2 > 0 (a positive linear amplitude) and a finite,
        # moderate f1 so 10**(f1/20) cannot overflow.
        scale = None
        sample = [(r[1], r[2]) for r in recs
                  if r[2] > 0 and math.isfinite(r[1]) and abs(r[1]) < 500][:8]
        if sample:
            cs = [f2 / 10.0 ** (f1 / 20.0) for f1, f2 in sample]
            c = sum(cs) / len(cs)
            if all(abs(v - c) < 1e-6 * max(c, 1e-12) for v in cs):
                scale = c
        return Trace(cname, cycles, scale)

    def _sweep_info(self):
        si = self.ole.openstream(
            "DataMan/SweepData/DataObject/SweepInfo").read()
        f = lambda o: struct.unpack_from("<d", si, o)[0]
        info = {"start_hz": f(8), "stop_hz": f(16),
                "step_ratio": f(56), "f48": f(48),
                "f70": f(70), "f78": f(78),
                "pts_per_cycle": None}
        # int32 at index 11 (byte 44): points per sweep cycle
        if len(si) >= 48:
            v = struct.unpack_from("<i", si, 44)[0]
            if 0 < v <= 100000:
                info["pts_per_cycle"] = v
        return info

    @staticmethod
    def _graph_entries(gi):
        """Parse a GraphInfo blob into [(type, name, comment), ...].

        Entry layout (uniform across all sample files):
          1c 00 | int32 type | 2-byte field | 77 06 75 06 | namelen | name
          | 01 20 | clen | comment
        type 1 entries are analyzer functions ('Anlr.*') and start a cycle
        group; type 2 entries ('Anlr.Level A') attach to the current group.
        namelen varies per entry (0x0c / 0x10 / 0x11 seen) and must be read
        dynamically.  Entries need not be contiguous — scan forward.
        """
        entries = []
        n = len(gi)
        i = 0
        while True:
            p = gi.find(b"\x1c\x00", i)
            if p < 0:
                return entries
            j, k, ok = p + 2, 0, False
            if j + 6 <= n:
                typ = struct.unpack_from("<i", gi, j)[0]
                k = j + 6
                if gi[k:k + 4] == b"\x77\x06\x75\x06":
                    k += 4
                    if k < n:
                        nl = gi[k]
                        k += 1
                        if 0 < nl <= 64 and k + nl <= n:
                            try:
                                name = gi[k:k + nl].decode("cp1252")
                            except UnicodeDecodeError:
                                name = None
                            if name and name.startswith("Anlr."):
                                k += nl
                                if gi[k:k + 2] == b"\x01\x20":
                                    k += 2
                                    if k < n:
                                        cl = gi[k]
                                        k += 1
                                        if k + cl <= n:
                                            com = gi[k:k + cl].decode(
                                                "cp1252", "replace")
                                            k += cl
                                            entries.append((typ, name, com))
                                            ok = True
            i = k if ok else p + 1

    def _graph_info(self):
        """Group GraphInfo entries into per-cycle (function, comment, tfuncs).

        A type-1 entry starts a new cycle group; type-2 entries append to
        the current group.  The number of groups equals the cycle count in
        every sample file; anything else is padded/truncated with warnings.
        Dual-trace files carry two entries per cycle (type 1 + type 2);
        tfuncs[c] lists one function name per data column for that cycle.
        """
        try:
            gi = self.ole.openstream(
                "DataMan/SweepData/DataObject/GraphInfo").read()
        except Exception:
            return [("trace 0", "", ["trace 0"])] * self.ncyc
        groups = []
        for typ, name, com in self._graph_entries(gi):
            if typ == 1 or not groups:
                # type 1 starts a cycle group; its own entry heads the tail
                groups.append([name, [(name, com)]])
            else:
                groups[-1][1].append((name, com))
        funcs, comments, tfuncs = [], [], []
        for name, tail in groups:
            funcs.append(name)
            # a comment may attach to either entry of the group
            comments.append(" ".join(c.strip() for _, c in tail if c.strip()))
            # one function name per trace: type-1 first, type-2 entries
            # (e.g. 'Anlr.Level A') after — dual-trace files carry one
            # GraphInfo entry pair per cycle
            tfuncs.append([n for n, _ in tail])
        if len(groups) != self.ncyc:
            print(f"warning: GraphInfo has {len(groups)} groups but "
                  f"{self.ncyc} cycles", file=sys.stderr)
        while len(funcs) < self.ncyc:
            funcs.append(f"trace {len(funcs)}")
            comments.append("")
            tfuncs.append([funcs[-1]])
        return list(zip(funcs[:self.ncyc], comments[:self.ncyc],
                        tfuncs[:self.ncyc]))

    def _geep_notes(self):
        """(notes, title) from ChassisMan/GeepChassis.

        The stream is a ~10-byte binary header followed by free-form user
        text.  Line breaks inside the text are 0d 0a, so one note spans
        several printable runs — runs separated by exactly \\r\\n are joined.
        The graph title is the text right before the 01 00 01 00 terminator,
        separated from the note by one of: 0x1a, 0x15, or an inline " / ".
        """
        try:
            d = self.ole.openstream("ChassisMan/GeepChassis").read()
        except Exception:
            return [], None
        # -- title: printable text immediately before \x01\x00\x01\x00 --
        title = None
        term = d.find(b"\x01\x00\x01\x00")
        if 0 < term < len(d):
            s = term
            while s > 0 and 0x20 <= d[s - 1] <= 0x7e:
                s -= 1
            seg = d[s:term].decode("cp1252", "replace")
            if s > 0 and d[s - 1] in (0x1A, 0x15):    # separator byte form
                t = seg.strip()
                if sum(c.isalpha() for c in t) >= 3:
                    title = t
            elif " / " in seg:                        # " / " inline form
                t = seg.rsplit(" / ", 1)[1].strip()
                if sum(c.isalpha() for c in t) >= 3:
                    title = t
        # -- note: first real-word run, joined across \r\n gaps --
        runs = [(m.start(), m.end(), m.group().decode("cp1252", "replace"))
                for m in re.finditer(rb"[\x20-\x7e]{6,}", d)]
        start = next((k for k, (_, _, s) in enumerate(runs)
                      if sum(c.isalpha() for c in s) >= 3), None)
        if start is None:
            return [], title
        parts = [runs[start][2]]
        k = start + 1
        while k < len(runs) and d[runs[k - 1][1]:runs[k][0]] == b"\r\n":
            parts.append(runs[k][2])
            k += 1
        note = "\n".join(p.rstrip() for p in parts).strip()
        # strip an inline " / title" tail from the note if present
        if title and note.endswith(title):
            note = note[: -len(title)].rstrip().rstrip("/").rstrip()
        return ([note] if note else []), title

    def _eq_path(self):
        """EQ curve file from EQMan/BaseStream, or None if flat.

        Layout: [98 00 02 00][len][path (len bytes)][trailer].  len == 0
        means no EQ ("00 ff 00 ff"); otherwise the path is a Windows-style
        .adq file, e.g. C:\\Apwin\\Eq\\Riaa-pre.adq.
        """
        try:
            d = self.ole.openstream("EQMan/BaseStream").read()
        except Exception:
            return None
        if len(d) < 5 or d[:4] != b"\x98\x00\x02\x00":
            return None
        n = d[4]
        if n == 0 or 5 + n > len(d):
            return None
        path = d[5:5 + n].decode("ascii", "replace").strip()
        return path or None

    def _chassis_streams(self):
        """{stream name: byte size} for every ChassisMan/* entry."""
        out = {}
        try:
            entries = ["/".join(e) for e in self.ole.listdir()]
        except Exception:
            return out
        for e in entries:
            if e.startswith("ChassisMan/"):
                try:
                    out[e.split("/", 1)[1]] = self.ole.get_size(e)
                except Exception:
                    pass
        return out

    def _time_params(self):
        """{id: value} from ChassisMan/TimeChassis.

        Layout: 12-byte header (72 00 | 3 x 2-byte pointers | 00 00 |
        record count u16 @10), then 7 records of 72 bytes starting at
        offset 12.  Each record: id u16 @+0, float64 value @+7.
        The id -> value map is identical in every sample file (e.g.
        0x186b -> 1.0, 0x186c -> 4.0, 0x186d -> 0.5, 0x186e -> 0.03).
        """
        try:
            d = self.ole.openstream("ChassisMan/TimeChassis").read()
        except Exception:
            return {}
        if len(d) < 12:
            return {}
        count = struct.unpack_from("<H", d, 10)[0]
        out = {}
        off = 12
        for _ in range(count):
            if off + 72 > len(d):
                break
            rid = struct.unpack_from("<H", d, off)[0]
            val = struct.unpack_from("<d", d, off + 7)[0]
            if math.isfinite(val):
                out[rid] = val
            off += 72
        return out

    def _s1_scale(self):
        """float64 @564 of ChassisMan/S1Chassis.

        In the 8 freq-type files this equals the per-trace display scale
        (0.628902 or 0.859611); THD-type files carry the 0.387298 chassis
        constant there instead, matching every trace's scale of 1.0.
        """
        try:
            d = self.ole.openstream("ChassisMan/S1Chassis").read()
        except Exception:
            return None
        if len(d) < 572:
            return None
        v = struct.unpack_from("<d", d, 564)[0]
        return v if math.isfinite(v) else None

    # -------------------------------------------------------------- access
    def trace(self, i):
        """Trace i (0-based) across all cycles."""
        if not 0 <= i < len(self.traces):
            sys.exit(f"trace must be 0..{len(self.traces) - 1}")
        return self.traces[i]

    def cycle(self, cyc, trace=0):
        """(freqs, values) for one cycle of one trace."""
        if not 0 <= cyc < self.ncyc:
            sys.exit(f"cycle must be 0..{self.ncyc - 1}")
        t = self.trace(trace)
        pts = t.cycles[cyc]
        return [p[0] for p in pts], [p[1] for p in pts]

    def cycle_lin(self, cyc, trace=0):
        """Linear values for one cycle: 10**(dB/20) (scale cancels out)."""
        t = self.trace(trace)
        return [10.0 ** (v / 20.0) for _, v in t.cycles[cyc]]


def cmd_streams(at1):
    for s in sorted(at1.ole.listdir()):
        print(f"  {'/'.join(s):<50} {at1.ole.get_size('/'.join(s)):>8} B")


def cmd_info(at1):
    print(f"file: {at1.path}")
    print("\nOLE streams:")
    cmd_streams(at1)
    s = at1.sweep
    print("\nsweep parameters (SweepInfo):")
    print(f"  start freq   : {s['start_hz']:g} Hz")
    print(f"  stop freq    : {s['stop_hz']:g} Hz")
    print(f"  step ratio   : {s['step_ratio']:.6f} per point "
          f"(geometric, high -> low)")
    print(f"  pts/cycle    : {s['pts_per_cycle']} "
          f"(decoded cycles: {at1.ncyc} x {at1.npt} records)")
    print(f"  field @48    : {s['f48']!r}  (unknown)")
    print(f"  field @70/78 : {s['f70']:g} / {s['f78']:g}  "
          "(probably display range, dB)")
    print(f"\ndata columns: {', '.join(sorted(at1.columns))}")
    for t in at1.traces:
        sc = f", scale {t.scale:.6f}" if t.scale else ""
        print(f"  {t.column}: {len(t.cycles)} cycles x {len(t.cycles[0])} "
              f"points{sc}")
    if at1.notes:
        print("\nnotes (GeepChassis):")
        for n in at1.notes:
            print(f"  {n}")
    if at1.title:
        print(f"\ngraph title: {at1.title}")
    print(f"\nEQ (EQMan): {at1.eq_path or 'none (flat)'}")
    if at1.chassis_streams:
        print("\nchassis streams (ChassisMan):")
        for name in sorted(at1.chassis_streams):
            print(f"  {name:<14} {at1.chassis_streams[name]:>7} B")
    if at1.time_params:
        print("\ntime parameters (TimeChassis):")
        for rid in sorted(at1.time_params):
            print(f"  id 0x{rid:04x}: {at1.time_params[rid]:g}")
    if at1.s1_scale is not None:
        print(f"\nS1Chassis scale field @564: {at1.s1_scale:.6f}")
    print("\ntraces (cycle index -> function(s) / comment, from GraphInfo):")
    for i in range(at1.ncyc):
        tf = at1.trace_funcs[i]
        fun = " + ".join(tf) if len(tf) > 1 else tf[0]
        print(f"  cy{i:2d}  {fun:<38} {at1.comments[i]}")


def _mid_indices(freqs):
    return [i for i, f in enumerate(freqs) if 1000 <= f <= 10000]


def cmd_summary(at1):
    freqs, _ = at1.cycle(0)
    mid = _mid_indices(freqs)
    w = max(len(n) for n in at1.names) + 2
    hdr = (f"{'cy':>3} {'trace':<{w}} {'mid-mean':>9} {'best':>9} "
           f"{'@f':>9} {'worst':>9} {'@f':>9}")
    print(hdr)
    print("-" * len(hdr))
    for cyc in range(at1.ncyc):
        fs, vals = at1.cycle(cyc)
        m = sum(vals[i] for i in mid if i < len(vals)) / max(
            len(mid), 1) if mid else float("nan")
        lo = min(range(len(vals)), key=lambda i: vals[i])
        hi = max(range(len(vals)), key=lambda i: vals[i])
        print(f"{cyc:>3} {at1.names[cyc]:<{w}} {m:9.3f} {vals[lo]:9.3f} "
              f"{fs[lo]:9.4g} {vals[hi]:9.3f} {fs[hi]:9.4g}")


def cmd_table(at1, cyc):
    freqs, vals = at1.cycle(cyc)
    lins = at1.cycle_lin(cyc)
    print(f"cycle {cyc}: {at1.names[cyc]}")
    print(f"{'#':>3} {'freq [Hz]':>12} {'dB':>10} {'linear':>12}")
    for i in range(len(freqs)):
        print(f"{i:>3} {freqs[i]:12.6g} {vals[i]:10.3f} {lins[i]:12.6g}")


def cmd_plot(at1, cyc):
    freqs, vals = at1.cycle(cyc)
    W, H = 76, 22
    lo, hi = min(vals), max(vals)
    if hi == lo:
        hi = lo + 1
    pad = (hi - lo) * 0.05
    hi, lo = hi + pad, lo - pad

    def col(f):
        return round((math.log10(f) - math.log10(freqs[-1]))
                     / (math.log10(freqs[0]) - math.log10(freqs[-1]))
                     * (W - 1))

    def row(v):
        return round((hi - v) / (hi - lo) * (H - 1))

    grid = [[" "] * W for _ in range(H)]
    pts = [(col(f), row(v)) for f, v in zip(freqs, vals)]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for k in range(steps + 1):
            x = round(x0 + (x1 - x0) * k / steps)
            y = round(y0 + (y1 - y0) * k / steps)
            grid[y][x] = "*"
    for x, y in pts:
        grid[y][x] = "#"
    print(f"cycle {cyc}: {at1.names[cyc]}")
    print(f"dB range {lo:.1f} .. {hi:.1f}")
    for y in range(H):
        v = hi - (hi - lo) * y / (H - 1)
        print(f"{v:7.1f} |" + "".join(grid[y]))
    print(" " * 8 + "+" + "-" * W)
    for f in (1e2, 1e3, 1e4, 1e5):
        if freqs[-1] <= f <= freqs[0]:
            print(" " * 8 + " " * col(f) + f"{f:g}")
    print(" " * 8 + f"{freqs[-1]:g}" + " " * (W - 12) + f"{freqs[0]:g} Hz")


def cmd_csv(at1, outfile):
    freqs = [p[0] for p in at1.trace(0).cycles[0]]
    cols = []
    for t in at1.traces:
        for cyc in range(at1.ncyc):
            vals = [v for _, v in t.cycles[cyc]]
            lins = at1.cycle_lin(cyc, at1.traces.index(t))
            name = f"{t.column}[{at1.names[cyc]}]".replace(",", ";")
            cols.append((name, vals, lins))
    fh = sys.stdout if outfile == "-" else open(outfile, "w")
    try:
        fh.write("# freq_Hz")
        for name, _, _ in cols:
            fh.write(f",cy[{name}]_dB,cy[{name}]_lin")
        fh.write("\n")
        for i, f in enumerate(freqs):
            fh.write(f"{f:.9g}")
            for _, vals, lins in cols:
                if i < len(vals):
                    fh.write(f",{vals[i]:.6f},{lins[i]:.9g}")
                else:
                    fh.write(",,")
            fh.write("\n")
    finally:
        if fh is not sys.stdout:
            fh.close()
            print(f"wrote {outfile}")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    path, cmd = sys.argv[1], sys.argv[2]
    at1 = At1File(path)
    if cmd == "streams":
        cmd_streams(at1)
    elif cmd == "info":
        cmd_info(at1)
    elif cmd == "summary":
        cmd_summary(at1)
    elif cmd in ("table", "plot"):
        if len(sys.argv) < 4:
            listing = "\n".join(f"  cy{i:2d}  {n}"
                                for i, n in enumerate(at1.names))
            sys.exit(f"{cmd} needs a cycle number (0..{at1.ncyc - 1}):\n"
                     f"{listing}")
        cyc = int(sys.argv[3])
        cmd_table(at1, cyc) if cmd == "table" else cmd_plot(at1, cyc)
    elif cmd == "csv":
        cmd_csv(at1, sys.argv[3] if len(sys.argv) > 3 else "-")
    else:
        sys.exit(f"unknown command: {cmd}\n\n{__doc__}")


if __name__ == "__main__":
    main()
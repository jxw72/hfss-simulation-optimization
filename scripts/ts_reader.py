"""Universal Touchstone reader (1..N ports, MA/RI/DB, HZ/KHZ/MHZ/GHZ).

Why this exists: the project's original ``metrics.read_s4p`` hard-codes 4 ports and
32 floats per record and infers Hz from ``f > 1e6``. It works for this project but
breaks on s2p / s3p and on GHz files whose values exceed 1e6 (never happens here).

Index convention (IMPORTANT, differs from the legacy helper on paper only):
    Touchstone stores one input port at a time:  S11 S21 S31 S41 | S12 S22 ...
    so a record reshaped to (n, n) is [input, output].
    ``Touchstone.s`` is stored as [freq, out, in] -- i.e. ``s[:, 1, 0]`` is S21
    (output 2, input 1), which is the academically standard S_ij ordering.
    The legacy ``metrics.read_s4p`` keeps [input, output] and labels it S21 anyway;
    for a reciprocal device (S21 == S12) the numbers are identical, which is why
    the mislabel never surfaced. Regression tests assert the equivalence on the
    real corpus, and ``sparameter-analysis.md`` records the caveat.

CLI:
    python ts_reader.py out/s4p_TAG.s4p [more.s4p ...]
    python ts_reader.py --json out/ts_index.json out/*.s4p
"""
from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass, field

import numpy as np

FREQ_UNITS = {"HZ": 1e-9, "KHZ": 1e-6, "MHZ": 1e-3, "GHZ": 1.0}


@dataclass
class Touchstone:
    """Parsed Touchstone file.

    Attributes
    ----------
    freq_ghz : (nf,) float            frequency axis in GHz
    s        : (nf, n, n) complex     s[:, out, in]  (out/in are 0-based)
    z0       : float                  reference impedance (ohm)
    n_ports  : int
    fmt      : "MA" | "RI" | "DB"
    freq_unit: "HZ" | "KHZ" | "MHZ" | "GHZ"
    source   : str
    warnings : list[str]              non-fatal parse notes
    """

    freq_ghz: np.ndarray
    s: np.ndarray
    z0: float = 50.0
    n_ports: int = 4
    fmt: str = "MA"
    freq_unit: str = "GHZ"
    source: str = ""
    warnings: list = field(default_factory=list)

    # -- accessors ---------------------------------------------------------
    def sij(self, i: int, j: int) -> np.ndarray:
        """Complex S_ij using 1-based port numbers (S21 -> sij(2, 1))."""
        return self.s[:, i - 1, j - 1]

    def db(self, i: int, j: int) -> np.ndarray:
        return to_db(self.sij(i, j))

    def at(self, freq_ghz: float, i: int, j: int) -> float:
        """Interpolated |S_ij| in dB at one frequency."""
        return float(np.interp(freq_ghz, self.freq_ghz, self.db(i, j)))

    # -- diagnostics -------------------------------------------------------
    def max_singular(self) -> tuple:
        """(worst sigma_max, its frequency) -- passivity needs sigma_max <= 1."""
        sv = np.array([np.linalg.svd(self.s[k], compute_uv=False).max()
                       for k in range(len(self.freq_ghz))])
        k = int(np.argmax(sv))
        return float(sv[k]), float(self.freq_ghz[k])

    def reciprocity(self) -> tuple:
        """(max |S_ij - S_ji|, pair label, frequency)."""
        dev = np.abs(self.s - np.transpose(self.s, (0, 2, 1)))
        n = self.n_ports
        best, label, bf = 0.0, "", float("nan")
        for a in range(n):
            for b in range(a + 1, n):
                k = int(np.argmax(dev[:, a, b]))
                if dev[k, a, b] > best:
                    best = float(dev[k, a, b])
                    label = "S%d%d" % (a + 1, b + 1)
                    bf = float(self.freq_ghz[k])
        return best, label, bf

    def describe(self) -> dict:
        sv, svf = self.max_singular()
        rec, rlabel, _ = self.reciprocity()
        return {
            "file": self.source,
            "n_ports": self.n_ports,
            "points": int(len(self.freq_ghz)),
            "f_min_ghz": float(self.freq_ghz[0]),
            "f_max_ghz": float(self.freq_ghz[-1]),
            "step_mhz": float(1000 * (self.freq_ghz[1] - self.freq_ghz[0]))
            if len(self.freq_ghz) > 1 else float("nan"),
            "z0": self.z0,
            "format": self.fmt,
            "freq_unit": self.freq_unit,
            "sv_max": round(sv, 6),
            "sv_max_f_ghz": svf,
            "passive": bool(sv <= 1.0 + 1e-9),
            "reciprocity_max": rec,
            "reciprocity_pair": rlabel,
            "warnings": self.warnings,
        }


def to_db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1e-12))


def _ports_from_name(path: str):
    base = os.path.basename(path).lower()
    for n in (16, 12, 9, 8, 6, 4, 3, 2, 1):
        if ".s%d" % n in base:
            return n
    return None


def read_touchstone(path: str, n_ports: int | None = None) -> Touchstone:
    """Parse a Touchstone 1.x/2.0 file.

    Handles: ``!`` comments, ``#`` option line, wrapped records, CRLF, trailing
    junk after a complete record. Raises ValueError on structurally broken input.
    """
    fmt, z0, unit = "MA", 50.0, "GHZ"
    port_hint = _ports_from_name(path)
    n_ports = n_ports or port_hint
    warn: list = []
    rows = []          # (freq, [values...])
    cur_f = None
    pending: list = []
    unit_seen = False

    with open(path, encoding="utf-8", errors="ignore") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("!"):
                continue
            if line.startswith("#"):
                up = line.upper().replace(",", " ").split()
                for tok in up:
                    if tok in ("MA", "RI", "DB"):
                        fmt = tok
                    elif tok in FREQ_UNITS:
                        unit = tok
                        unit_seen = True
                if "R" in up:
                    try:
                        z0 = float(up[up.index("R") + 1])
                    except (ValueError, IndexError):
                        warn.append("bad reference impedance in option line")
                continue
            tok = line.split()
            try:
                vals = [float(t) for t in tok]
            except ValueError:
                warn.append("skipped non-numeric line: %r" % line[:40])
                continue
            if len(vals) % 2 == 1:                 # new record: f + 2*n*n values
                if pending and cur_f is not None:
                    warn.append("truncated record at %g GHz" % cur_f)
                cur_f, pending = vals[0], vals[1:]
            else:                                  # continuation of same record
                if cur_f is None:
                    warn.append("continuation line without a record start")
                    continue
                pending.extend(vals)
            if n_ports is None and len(pending) >= 2:
                n_ports = max(1, int(round(math.sqrt(len(pending) / 2.0))))
                if 2 * n_ports * n_ports != len(pending):
                    # fall back: assume the record is complete on this line
                    n_ports = int((len(pending) // 2) ** 0.5)
                    warn.append("inferred %d ports from %d values" % (n_ports, len(pending)))
            need = 2 * (n_ports or 0) ** 2
            while need and len(pending) >= need:
                rows.append((cur_f, pending[:need]))
                pending = pending[need:]
                cur_f = None

    if not rows:
        raise ValueError("no complete Touchstone record in %s" % path)
    if pending:
        warn.append("%d dangling values ignored" % len(pending))

    n = n_ports or 4
    freq, mats = [], []
    scale = FREQ_UNITS[unit]
    for f, vals in rows:
        if f is None:
            warn.append("record without frequency ignored")
            continue
        m = np.array(vals).reshape(n, n, 2)
        mag, ang = m[:, :, 0], m[:, :, 1]
        if fmt == "MA":
            block = mag * np.exp(1j * np.deg2rad(ang))
        elif fmt == "DB":
            block = 10 ** (mag / 20.0) * np.exp(1j * np.deg2rad(ang))
        else:
            block = mag + 1j * ang
        freq.append(f * scale)
        mats.append(block)          # [input, output]
    S = np.array(mats)
    S = np.transpose(S, (0, 2, 1))  # -> [freq, out, in]

    order = np.argsort(np.array(freq))
    if not np.all(order == np.arange(len(freq))):
        warn.append("frequency axis was not monotonic; sorted")
        freq = [freq[i] for i in order]
        S = S[order]

    if not unit_seen:
        warn.append("no frequency unit in option line; assumed GHz")
    return Touchstone(freq_ghz=np.array(freq, dtype=float), s=S, z0=z0,
                      n_ports=n, fmt=fmt, freq_unit=unit, source=path,
                      warnings=warn)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    out = None
    if "--json" in argv:
        out = argv[argv.index("--json") + 1]
        args = [a for a in args if a != out]
    if not args:
        print(__doc__)
        return 1
    rows = []
    for p in args:
        if not os.path.exists(p):
            print("MISSING %s" % p, file=sys.stderr)
            continue
        ts = read_touchstone(p)
        d = ts.describe()
        rows.append(d)
        print("%-34s %2dp %4d pts %6.3f-%6.3f GHz  sv=%.4f %s  recip=%.1e"
              % (os.path.basename(p), d["n_ports"], d["points"], d["f_min_ghz"],
                 d["f_max_ghz"], d["sv_max"], "PASSIVE" if d["passive"] else "ACTIVE",
                 d["reciprocity_max"]))
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=1)
        print("wrote %s (%d files)" % (out, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

"""Worst-case values taken from discrete-sweep points, not from an interpolation.

Why this exists: the report number "worst S41 = -24.44 dB @ 0.88 GHz" was once
quoted for a candidate whose true worst point sat at 2.11 GHz, because the
summary came from a 311-point interpolated sweep while the discrete check was
read at a probe frequency. The rule now enforced here is:

    worst <=> the LARGEST dB value among the measured points in the band,
             reported together with the frequency where it occurs.

Interpolating first and then applying argmax is allowed only for the 311-point
adaptive sweep; for a discrete sweep the measured points ARE the evidence.

Each npz written by discrete_check.py stores `f` (n,) plus `s11/s21/s31/s41`
with shape (2, n): row 1 is the data, row 0 is a copy of the frequency axis.

Usage
-----
    python discrete_worst.py --dir out --pattern "disc_*.npz"
    python discrete_worst.py --dir out --pattern "disc_R21_c1*" --config my.yaml --json out/dw.json
    python discrete_worst.py --dir out --pattern "disc_R21_c2*" --attribute R20_D08u05_ds0025 R21_c1_ds0025

`--config` turns on the interpolation cross-check (needs the candidate tag to be
inferable from the file name or given by --tag); `--attribute` decides which
geometry a discrete record really came from by comparing the measured points
against every candidate's interpolated S4P.
"""
import argparse
import glob
import json
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics      # noqa: E402
import ts_reader    # noqa: E402

PORTS = {"s11": (1, 1), "s21": (2, 1), "s31": (3, 1), "s41": (4, 1)}


def db(x):
    return 20.0 * np.log10(np.maximum(np.abs(x), 1e-12))


def load_npz(path):
    z = np.load(path, allow_pickle=True)
    f = np.asarray(z["f"], float)
    data = {k: (z[k][1] if z[k].ndim == 2 else z[k]) for k in PORTS if k in z}
    return f, data


def worst_point(f, y_db):
    i = int(np.argmax(y_db))
    return float(y_db[i]), float(f[i]), i


def interp(cfg, tag, f_disc, key):
    p = metrics.s4p_path(cfg, tag)
    if not os.path.exists(p):
        return None
    ts = ts_reader.read_touchstone(p)
    i, j = PORTS[key]
    y = ts.sij(i, j)
    return np.interp(f_disc, ts.freq_ghz, y.real) + 1j * np.interp(f_disc, ts.freq_ghz, y.imag)


def fit_error(cfg, tag, f, data):
    errs = []
    for key in ("s21", "s41", "s11"):
        if key not in data:
            continue
        ref = interp(cfg, tag, f, key)
        if ref is not None:
            errs.append(float(np.max(np.abs(db(data[key]) - db(ref)))))
    return max(errs) if errs else None


def guess_tag(path):
    stem = os.path.basename(path)
    for pre in ("disc_", "disc_R21d_"):
        if stem.startswith(pre):
            stem = stem[len(pre):]
    for suf in ("_hf_data.npz", ".npz"):
        if stem.endswith(suf):
            stem = stem[: -len(suf)]
    for band in ("_lo", "_mid", "_hi"):
        if stem.endswith(band):
            stem = stem[: -len(band)]
            break
    # discrete tags carry a round prefix (R21d_, R22d_) that the S4P name does not
    stem = re.sub(r"^[A-Za-z]+\d+d_", "", stem)
    return stem


def main(argv=None):
    ap = argparse.ArgumentParser(description="worst values from discrete points")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--dir", default="out")
    ap.add_argument("--pattern", default="disc_*.npz")
    ap.add_argument("--config")
    ap.add_argument("--tag", help="reference tag for the interpolation cross-check")
    ap.add_argument("--attribute", nargs="*", default=[], help="candidates to compare against")
    ap.add_argument("--json")
    a = ap.parse_args(argv)

    files = a.files or sorted(glob.glob(os.path.join(a.dir, a.pattern)))
    if not files:
        print("no discrete npz matched %s/%s" % (a.dir, a.pattern))
        return 2
    cfg = metrics.load_config(a.config) if a.config else None

    rows = []
    for path in files:
        f, data = load_npz(path)
        rec = dict(file=os.path.basename(path), band=[float(f[0]), float(f[-1])], n=len(f))
        for key in ("s41", "s11", "s21"):
            if key in data:
                v, fv, _ = worst_point(f, db(data[key]))
                rec["worst_" + key] = v
                rec["at_" + key] = fv
        if "s21" in data:
            v, fv, _ = worst_point(f, db(data["s21"]))
            rec["max_s21"] = v
            rec["at_max_s21"] = fv
        if cfg:
            tag = a.tag or guess_tag(path)
            ref = interp(cfg, tag, f, "s41")
            if ref is not None:
                rec["interp_s41_at_worst"] = float(db(ref)[int(np.argmax(db(data["s41"])))])
                rec["interp_worst_s41"] = float(db(ref).max())
                rec["interp_worst_s41_at"] = float(f[int(np.argmax(db(ref)))])
            if a.attribute:
                fits = {}
                for t in a.attribute:
                    e = fit_error(cfg, t, f, data)
                    if e is not None:
                        fits[t] = round(e, 4)
                if fits:
                    rec["fit"] = dict(sorted(fits.items(), key=lambda kv: kv[1]))
                    rec["attributed_to"] = min(fits, key=fits.get)
                    if len(fits) > 1:
                        v = sorted(fits.values())
                        rec["fit_gap_db"] = round(v[1] - v[0], 4)
        rows.append(rec)

    print("| discrete file | band GHz | worst S41 | at | interp worst | at | worst S11 | at |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        iw = ("%.3f" % r["interp_worst_s41"]) if "interp_worst_s41" in r else "-"
        ia = ("%.2f" % r["interp_worst_s41_at"]) if "interp_worst_s41_at" in r else "-"
        print("| %s | %.2f-%.2f | %.3f | %.2f | %s | %s | %.3f | %.2f |" % (
            r["file"], r["band"][0], r["band"][1], r["worst_s41"], r["at_s41"],
            iw, ia, r["worst_s11"], r["at_s11"]))
    if any("attributed_to" in r for r in rows):
        print("\n| discrete file | attributed | fit gap dB | (smaller = closer) |")
        print("|---|---|---|---|")
        for r in rows:
            if "attributed_to" not in r:
                continue
            print("| %s | %s | %s | %s |" % (
                r["file"], r["attributed_to"], r.get("fit_gap_db", "-"),
                ", ".join("%s %.4f" % kv for kv in r["fit"].items())))
    print("\n  worst = largest dB among measured points; the frequency is mandatory,"
          " because a discrete sweep does not resolve a peak between points.")

    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
        print("wrote %s" % a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())

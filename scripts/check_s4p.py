#!/usr/bin/env python
"""Passivity and reciprocity check for Touchstone files.

Passivity: the largest singular value of S at every frequency must be <= 1
(+ numerical slack). Reciprocity: max |S_ij - S_ji| must be ~0 for structures
that are physically reciprocal.

    python check_s4p.py --json out/passive.json out/s4p_A.s4p out/s4p_B.s4p
    python check_s4p.py --config base.yaml --tags A B --json out/passive.json

Exit code 0 when every file is passive and reciprocal, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ts_reader import read_touchstone  # noqa: E402

SIGMA_SLACK = 1e-3
RECIP_TOL = 1e-6


def check(path: str) -> dict:
    ts = read_touchstone(path)
    sv, f_sv = ts.max_singular()
    rec, pair, f_rec = ts.reciprocity()
    return {
        "file": os.path.basename(path),
        "path": path,
        "points": int(ts.freq_ghz.size),
        "n_ports": int(ts.n_ports),
        "sv_max": float(sv),
        "sv_max_ghz": float(f_sv),
        "passive": bool(sv <= 1.0 + SIGMA_SLACK),
        "reciprocity": float(rec),
        "reciprocity_ghz": float(f_rec),
        "reciprocity_pair": pair,
        "reciprocal": bool(rec <= RECIP_TOL),
        "warnings": list(ts.warnings),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--config")
    ap.add_argument("--tags", nargs="*", default=[])
    ap.add_argument("--json")
    args = ap.parse_args(argv)

    files = list(args.files)
    if args.config:
        from metrics import load_config, s4p_path

        cfg = load_config(args.config)
        files += [s4p_path(cfg, t) for t in args.tags]

    if not files:
        ap.print_help()
        return 2

    rows, bad = [], 0
    for p in files:
        if not os.path.exists(p):
            print(f"MISSING {p}", file=sys.stderr)
            bad += 1
            continue
        r = check(p)
        rows.append(r)
        flag = "PASSIVE" if r["passive"] else "ACTIVE!"
        print(f"{r['file']:<38} sv={r['sv_max']:.6f} @{r['sv_max_ghz']:.3f} GHz "
              f"{flag:<8} recip={r['reciprocity']:.2e} ({r['reciprocity_pair']}) "
              f"{'OK' if r['reciprocal'] else 'ASYM!'}")
        if not (r["passive"] and r["reciprocal"]):
            bad += 1
    if args.json:
        merged = {}
        if os.path.exists(args.json):
            try:
                merged = json.load(open(args.json, encoding="utf-8"))
            except Exception:  # noqa: BLE001
                merged = {}
        for r in rows:
            merged[r["file"]] = r
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        json.dump(merged, open(args.json, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print(f"wrote {args.json} ({len(merged)} files)")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

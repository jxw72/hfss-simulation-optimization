#!/usr/bin/env python
"""End-to-end offline demo: S4P -> metrics -> Pareto -> report, no AEDT.

    python examples/demo_offline.py --config ../../wideband-coupler-project/config/coupler_r20.yaml

Prints the metric table, the Pareto front and writes `demo_report.md` next to
this file's output directory. If a step cannot run, it says which dependency is
missing instead of failing silently.
"""

from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "scripts")))

import metrics  # noqa: E402
import pareto  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--base", default="R20_D08u05_ds0025")
    ap.add_argument("--tags", nargs="+",
                    default=["R20_D08u05_ds0025", "R21_c1_ds0025",
                             "R21_c2_ds0025"])
    args = ap.parse_args()

    cfg = metrics.load_config(os.path.abspath(args.config))
    rows = []
    for tag in args.tags:
        path = metrics.s4p_path(cfg, tag)
        if not os.path.exists(path):
            print(f"SKIP {tag}: missing {path}")
            continue
        rows.append(metrics.analyse(cfg, tag, path))

    if not rows:
        print("no S4P found — nothing to analyse")
        return 2

    print(f"\n{'tag':<26} {'ripple':>7} {'Dmin':>7} {'S11w':>8} {'S41w':>8} "
          f"{'margin':>7} {'band':>7}")
    for r in rows:
        print(f"{r['tag']:<26} {r['ripple']:7.3f} {r['dmin']:7.3f} "
              f"{r['s11w']:8.2f} {r['s41w']:8.2f} "
              f"{r['margin_nominal']:7.3f} {r['band']:7.1f}")

    fronts = pareto.fronts(rows, pareto.DEFAULT_OBJECTIVES)
    print("\nPareto front(s):")
    for i, f in enumerate(fronts, 1):
        names = [x["tag"] if isinstance(x, dict) else x for x in f]
        print(f"  rank {i}: {', '.join(names)}")

    out = os.path.join(HERE, "demo_report.md")
    md = pareto.markdown(rows, pareto.DEFAULT_OBJECTIVES)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("# offline demo\n\n" + md + "\n")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

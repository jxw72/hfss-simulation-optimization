"""Pareto (non-dominated) selection over coupler metrics.

Rules of engagement for this project (see references/optimization-strategy.md):
  * never pick a winner by counting met targets or by an undisclosed weight;
  * keep the whole non-dominated set and argue on physical grounds;
  * a candidate that is dominated on EVERY objective cannot be defended.

Objectives are declared in the config block ``pareto.objectives``:
    {name: ripple, dir: min, tol: 0.01}      tol = numeric uncertainty
A candidate is dominated when another is >= in all objectives and > in at least
one by more than its tolerance (tolerance suppresses numerical noise, e.g.
0.002 dB differences that are below the strict-grade error bar).

CLI
    python pareto.py --rows metrics.json [--json out/pareto.json]
    python pareto.py --config CFG.yaml --tags A B C --json out/pareto.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEFAULT_OBJECTIVES = [
    {"name": "ripple", "dir": "min", "tol": 0.01},
    {"name": "dmin", "dir": "max", "tol": 0.01},
    {"name": "s11w", "dir": "min", "tol": 0.01},
    {"name": "s41w", "dir": "min", "tol": 0.01},
    {"name": "margin_nominal", "dir": "max", "tol": 0.01},
    {"name": "band", "dir": "max", "tol": 1.0},
]


def _val(row, obj):
    v = row.get(obj["name"])
    if v is None:
        raise KeyError("objective %r missing from row %r" % (obj["name"], row.get("tag")))
    v = float(v)
    return v if obj["dir"] == "max" else -v


def dominates(a, b, objectives):
    """True when a dominates b with tolerance-aware comparisons."""
    better_somewhere = False
    for obj in objectives:
        va, vb = _val(a, obj), _val(b, obj)
        tol = float(obj.get("tol", 0.0))
        if va < vb - tol:
            return False
        if va > vb + tol:
            better_somewhere = True
    return better_somewhere


def fronts(rows, objectives, max_fronts=None):
    remaining = list(rows)
    out, k = [], 1
    while remaining and (max_fronts is None or k <= max_fronts):
        front = [r for r in remaining
                 if not any(dominates(o, r, objectives) for o in remaining if o is not r)]
        if not front:
            front = remaining[:1]
        for r in front:
            r["pareto_rank"] = k
        out.append(front)
        ids = {id(r) for r in front}
        remaining = [r for r in remaining if id(r) not in ids]
        k += 1
    for r in remaining:
        r["pareto_rank"] = k
    return out


def dominate_matrix(rows, objectives):
    """{tag: [tags that dominate it]} plus a per-row list of proof objectives."""
    out = {}
    for r in rows:
        killers = []
        for o in rows:
            if o is r:
                continue
            if dominates(o, r, objectives):
                killers.append(o["tag"])
        out[r["tag"]] = killers
    return out


def markdown(rows, objectives, dt=None):
    objs = [o["name"] for o in objectives]
    lines = ["| rank | tag | " + " | ".join(objs) + " | dominated by |",
             "|---|---|" + "---|" * (len(objs) + 1)]
    for r in sorted(rows, key=lambda x: (x.get("pareto_rank", 99), x.get("tag", ""))):
        cells = ["%.4g" % float(r[o]) if isinstance(r.get(o), (int, float)) else str(r.get(o))
                 for o in objs]
        dm = ", ".join(dt.get(r["tag"], [])) if dt else ""
        lines.append("| %s | %s | %s | %s |" % (r.get("pareto_rank"), r["tag"],
                                                " | ".join(cells), dm or "-"))
    return "\n".join(lines)


def rows_from_metrics(cfg, tags):
    from metrics import analyse
    return [analyse(cfg, t) for t in tags]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pareto selection")
    ap.add_argument("--rows", help="JSON list of metric rows (metrics.py --json)")
    ap.add_argument("--config")
    ap.add_argument("--tags", nargs="*")
    ap.add_argument("--objectives", help="JSON file with an objectives list")
    ap.add_argument("--json")
    ap.add_argument("--md")
    a = ap.parse_args(argv)

    if a.rows:
        rows = json.load(open(a.rows, encoding="utf-8"))
    elif a.config and a.tags:
        from metrics import load_config
        cfg = load_config(a.config)
        rows = rows_from_metrics(cfg, a.tags)
    else:
        ap.error("give --rows or --config + --tags")

    objectives = DEFAULT_OBJECTIVES
    if a.objectives:
        objectives = json.load(open(a.objectives, encoding="utf-8"))
    elif a.config and os.path.exists(a.config):
        try:
            from metrics import load_config
            cfg = load_config(a.config)
            objectives = cfg.get("pareto", {}).get("objectives", objectives)
        except Exception:
            pass

    fronts_ = fronts(rows, objectives)
    dt = dominate_matrix(rows, objectives)
    md = markdown(rows, objectives, dt)
    print("objectives: " + ", ".join("%s(%s)" % (o["name"], o["dir"]) for o in objectives))
    print("front 1: " + ", ".join(r["tag"] for r in fronts_[0]))
    print(md)
    if a.json:
        json.dump({"objectives": objectives,
                   "fronts": [[r["tag"] for r in f] for f in fronts_],
                   "dominated_by": dt,
                   "rows": rows}, open(a.json, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print("\nwrote %s" % a.json)
    if a.md:
        open(a.md, "w", encoding="utf-8").write(md + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

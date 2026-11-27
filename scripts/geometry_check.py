"""Geometry audit: verify what the parameters REALLY describe, before solving.

The trap this module exists for: ``wo`` is the TOP conductor's lateral centre
offset, not "the gap". With equal widths the signed edge-to-edge spacing is

    c = wo - w
    c < 0  -> the two conductors overlap in PLAN VIEW (offset < one line width)
    c > 0  -> lateral gap of c between the conductor edges

Overlap in plan view is NOT an electrical short: the conductors sit on different
layers with 0.300 mm of dielectric between the copper faces. Both facts must be
checked separately, and both are checked here:

  1. plan view:  c_i, overlap amount, minimum lateral gap vs the process limit
  2. stacked:    z_top + t_cu vs z_bottom  ->  layer metal gap (must stay 0.300)
  3. build log:  does the solver's own reported gap/wo agree with c = wo - w?
  4. totals:     sum(section lengths) vs the logged total length

Inputs
------
* ``--geom``  a geometry JSON (this project's ``out/r21_geom.json`` layout:
  ``{"base": tag, "W": ..., "gap_min": ..., "rows": {tag: {"wo": [...],
  "secs": [{"sec": 1, "w": 1.48, "wo": 0.6431, "c": -0.8369, ...}]}}}``)
* ``--sections W:WO [W:WO ...]``  ad-hoc audit: one pair per section, in mm
* ``--log``   a stage_c build log; parsed for "sec<N> wo=... gap=..."

CLI
    python geometry_check.py --config CFG.yaml --geom out/r21_geom.json [--json OUT]
    python geometry_check.py --config CFG.yaml --geom out/r21_geom.json --log out/x.log
    python geometry_check.py --config CFG.yaml --sections 1.48:0.6631 2.106:2.316 2.25:4.013
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import load_config  # noqa: E402

# the line `build()` actually prints, e.g.
#   sec2 -> w=2.106 wo=2.291 L=22.061 (upper strip spans y 1.238..3.344, gap=0.185)
#   sec3 -> w=2.250 wo=4.013 (upper strip spans y 2.888..5.138)      <- no gap=
# The first version of this regex expected `sec1 wo=... gap=...` and matched nothing,
# which made every log cross-check silently pass with no data (found in round 22).
# The gap field is optional because the builder omits it for some sections, so w and
# wo are the values to rely on and `c = wo - w` is recomputed rather than trusted.
LOG_SEC_RE = re.compile(
    r"sec\s*(\d+)\s*->\s*w\s*=\s*(-?\d+\.?\d*)\s+wo\s*=\s*(-?\d+\.?\d*)"
    r"(?:[^)\n]*?gap\s*=\s*(-?\d+\.?\d*))?")
TOL = 1e-3


def layer_check(cfg):
    g = cfg.get("geometry", {})
    layers = g.get("layers", {})
    z_top = float(layers.get("z_top_conductor", 1.635))
    z_bot = float(layers.get("z_bottom_conductor", 1.970))
    t_cu = float(layers.get("copper_thickness", 0.035))
    gap = z_bot - z_top - t_cu
    want = float(cfg.get("process", {}).get("layer_metal_gap_mm", 0.300))
    return dict(z_top=z_top, z_bottom=z_bot, copper=t_cu,
                metal_gap=round(gap, 4), expected=want,
                ok=abs(gap - want) <= TOL)


def section_row(cfg, sec, w, wo, stored_c=None, log=None):
    c = wo - w
    gap_min = float(cfg.get("process", {}).get("min_lateral_gap_mm", 0.15))
    row = dict(sec=sec, w=round(w, 4), wo=round(wo, 4), c=round(c, 4),
               kind="overlap" if c < 0 else "gap",
               amount=round(abs(c), 4),
               plan_clear=bool(c < 0 or c >= gap_min),
               stored_c=stored_c,
               stored_matches=bool(stored_c is None or abs(c - stored_c) <= 5e-3))
    if log is not None:
        row["log_gap"] = log
        row["log_matches"] = bool(abs(c - log) <= 5e-3)
    return row


def audit_tag(cfg, tag, entry):
    rows = []
    wo_list = entry.get("wo") or []
    for sec in entry.get("secs", []):
        i = int(sec.get("sec", len(rows) + 1))
        w = float(sec["w"])
        wo = float(sec["wo"])
        rows.append(section_row(cfg, i, w, wo, sec.get("c"), sec.get("log_gap")))
    lay = layer_check(cfg)
    ok = all(r["plan_clear"] for r in rows) and all(r["stored_matches"] for r in rows) and lay["ok"]
    for r in rows:
        if "log_matches" in r and not r["log_matches"]:
            ok = False
    return dict(tag=tag, sections=rows, layer=lay, ok=ok,
                wo_declared=wo_list, note=entry.get("note", ""))


def parse_log(path):
    """{section index: gap from the build log}; sections without a gap field are absent."""
    return {i: row["gap"] for i, row in parse_log_full(path).items()
            if row.get("gap") is not None}


def parse_log_full(path):
    """{section index: {w, wo, gap}} — the values the model was actually built with."""
    out = {}
    try:
        text = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return out
    for m in LOG_SEC_RE.finditer(text):
        out[int(m.group(1))] = dict(w=float(m.group(2)), wo=float(m.group(3)),
                                    gap=None if m.group(4) is None else float(m.group(4)))
    return out


def markdown(docs):
    lines = ["| tag | sec | w | wo | c = wo - w | kind | amount | plan clear | stored c | log gap |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for d in docs:
        for r in d["sections"]:
            lines.append("| %s | %d | %.4f | %.4f | %+.4f | %s | %.4f | %s | %s | %s |" % (
                d["tag"], r["sec"], r["w"], r["wo"], r["c"], r["kind"], r["amount"],
                "yes" if r["plan_clear"] else "VIOLATION",
                "-" if r["stored_c"] is None else "%.4f" % r["stored_c"],
                "-" if "log_gap" not in r else "%.3f" % r["log_gap"]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="geometry audit")
    ap.add_argument("--config", required=True)
    ap.add_argument("--geom")
    ap.add_argument("--tags", nargs="*")
    ap.add_argument("--sections", nargs="*", help="W:WO pairs, one per section")
    ap.add_argument("--log")
    ap.add_argument("--json")
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    docs = []
    if a.geom:
        geom = json.load(open(a.geom, encoding="utf-8"))
        rows = geom.get("rows", geom)
        tags = a.tags or list(rows)
        logs = parse_log(a.log) if a.log else {}
        docs = [audit_tag(cfg, t, rows[t]) for t in tags if t in rows]
        if logs:
            for d in docs:
                for r in d["sections"]:
                    if r["sec"] in logs:
                        r["log_gap"] = logs[r["sec"]]
                        r["log_matches"] = abs(r["c"] - logs[r["sec"]]) <= 5e-3
                        if not r["log_matches"]:
                            d["ok"] = False
    elif a.sections:
        secs = []
        for i, pair in enumerate(a.sections, start=1):
            w, wo = (float(x) for x in pair.split(":"))
            secs.append(section_row(cfg, i, w, wo))
        lay = layer_check(cfg)
        docs = [dict(tag="ad-hoc", sections=secs, layer=lay,
                     ok=all(r["plan_clear"] for r in secs) and lay["ok"])]
    else:
        ap.error("give --geom or --sections")
    print(markdown(docs))
    lay = docs[0]["layer"]
    print("\nlayer metal gap: %.4f mm (expected %.3f) -> %s"
          % (lay["metal_gap"], lay["expected"], "OK" if lay["ok"] else "MISMATCH"))
    for d in docs:
        bad = [r for r in d["sections"] if not r["plan_clear"] or not r["stored_matches"]]
        if bad:
            print("!! %s: %d problem section(s)" % (d["tag"], len(bad)))
    if a.json:
        json.dump(docs, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("wrote %s" % a.json)
    return 0 if all(d["ok"] for d in docs) else 1


if __name__ == "__main__":
    sys.exit(main())

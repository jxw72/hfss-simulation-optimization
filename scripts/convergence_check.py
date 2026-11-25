"""Convergence audit from HFSS .profile logs.

A single final Delta S below the limit is NOT evidence of a converged mesh.
This module extracts the full adaptive history and applies the project rule:

    converged  := at least ``min_converged_passes`` CONSECUTIVE passes with
                  Max Mag. Delta S <= max_delta_s
    reliable   := converged and the run did not stop on MaximumPasses

What the .profile looks like (2024 R2, Terminal solution, design "Coupler"):

    ... sExpression="'Max Mag.\\ Delta S' 0.00276" ... Maximum Passes 34 ...
    ... sExpression="'Max Mag.\\ Delta S' 0.00294" ...

The value is wrapped in an sExpression string and the space after the dot is
escaped as a literal backslash, so the naive pattern ``Max Mag. Delta S`` that
worked in early rounds silently matches nothing. Both forms are accepted here.

CLI
    python convergence_check.py --config CFG.yaml TAG [TAG ...] [--json OUT]
    python convergence_check.py --text out/x.profile --ds 0.0025 --min-converged 3
    python convergence_check.py --dir out --pattern "StageC_{tag}.aedtresults/Coupler.results/*.profile" TAG...
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import load_config, workspace  # noqa: E402

DELTA_RE = re.compile(
    r"Max\s*Mag\.?\s*\\?\s*Delta\s*S.{0,24}?([-+]?\d*\.\d+(?:[eE][-+]?\d+)?)")
MAXPASS_RE = re.compile(r"Maximum\s*Passes\D{0,6}(\d+)")
PASS_RE = re.compile(r"Pass\s*(?:number)?\s*(\d+)", re.I)


def parse_profile(text: str, ds: float | None = None, min_converged: int = 3) -> dict:
    """Extract passes, deltas, consecutive-under-limit count and a verdict."""
    flat = text.replace("\\\\", "\\")
    deltas = [float(m.group(1)) for m in DELTA_RE.finditer(flat)]
    mp = MAXPASS_RE.search(flat)
    max_passes = int(mp.group(1)) if mp else None
    passes = len(deltas)
    if not deltas:
        passes = len(PASS_RE.findall(flat))
    out = dict(passes=passes, deltas=deltas, max_passes=max_passes,
               n_deltas=len(deltas), ds=ds)
    out["last"] = deltas[-1] if deltas else None
    out["last5"] = [round(d, 5) for d in deltas[-5:]]
    if ds is not None and deltas:
        consec = 0
        for d in reversed(deltas):
            if d <= ds:
                consec += 1
            else:
                break
        out["consec"] = consec
        out["converged"] = consec >= min_converged
        out["hit_max"] = bool(max_passes and passes >= max_passes)
        out["reliable"] = bool(out["converged"] and not out["hit_max"])
        out["trapped_last_only"] = bool(out["last"] is not None and out["last"] <= ds
                                        and consec < min_converged)
        out["monotone"] = bool(len(deltas) >= 3 and all(
            b <= a for a, b in zip(deltas[-4:-1], deltas[-3:])))
    if not deltas:
        out["verdict"] = "NO-DELTA-FOUND"
    elif out.get("hit_max") and not out.get("converged"):
        out["verdict"] = "MAX-PASSES-NOT-CONVERGED"
    elif out.get("trapped_last_only"):
        out["verdict"] = "LAST-PASS-ONLY"
    elif out.get("converged"):
        out["verdict"] = "CONVERGED"
    else:
        out["verdict"] = "NOT-CONVERGED"
    return out


def find_profiles(cfg: dict, tag: str) -> list:
    p = cfg.get("paths", {})
    ws = workspace(cfg)
    pat = p.get("profile_glob", "out/StageC_{tag}.aedtresults/Coupler.results/*.profile")
    hits = sorted(glob.glob(os.path.join(ws, pat.format(tag=tag))))
    return hits


def check_tag(cfg: dict, tag: str, grade_name: str = "strict") -> dict:
    g = cfg.get("grades", {}).get(grade_name, {})
    ds = g.get("max_delta_s")
    mc = int(g.get("min_converged_passes", 3))
    files = find_profiles(cfg, tag)
    res = dict(tag=tag, grade=grade_name, ds=ds, min_converged=mc,
               profiles=[os.path.basename(f) for f in files])
    if not files:
        res.update(verdict="NO-PROFILE", passes=0, deltas=[], consec=0,
                   converged=False, reliable=False)
        return res
    text = ""
    for f in files:
        try:
            text += open(f, encoding="utf-8", errors="ignore").read() + "\n"
        except OSError as exc:
            res.setdefault("errors", []).append("%s: %s" % (f, exc))
    res.update(parse_profile(text, ds=ds, min_converged=mc))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="HFSS convergence audit")
    ap.add_argument("--config")
    ap.add_argument("tags", nargs="*")
    ap.add_argument("--text")
    ap.add_argument("--dir")
    ap.add_argument("--pattern", default="*.profile")
    ap.add_argument("--ds", type=float)
    ap.add_argument("--min-converged", type=int, default=3)
    ap.add_argument("--grade", default="strict")
    ap.add_argument("--json")
    a = ap.parse_args(argv)

    if a.text:
        r = parse_profile(open(a.text, encoding="utf-8", errors="ignore").read(),
                          ds=a.ds, min_converged=a.min_converged)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0 if r.get("converged") else 1

    if a.config is None:
        ap.error("--config is required unless --text is used")
    cfg = load_config(a.config)
    rows = [check_tag(cfg, t, a.grade) for t in a.tags]
    if a.dir:
        for f in sorted(glob.glob(os.path.join(a.dir, a.pattern))):
            rows.append(dict(tag=os.path.basename(f),
                             **parse_profile(open(f, encoding="utf-8", errors="ignore").read(),
                                             ds=a.ds, min_converged=a.min_converged)))
    print("| tag | passes | consec | last5 | maxP | verdict |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        print("| %s | %s | %s | %s | %s | %s |" % (
            r.get("tag"), r.get("passes"), r.get("consec"),
            "/".join("%.4g" % x for x in r.get("last5", [])),
            r.get("max_passes"), r.get("verdict")))
    if a.json:
        json.dump(rows, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("\nwrote %s" % a.json)
    bad = [r for r in rows if not r.get("reliable")]
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())

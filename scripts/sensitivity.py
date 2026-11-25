"""Sensitivity and shape analysis: what did a geometry change actually do?

Answers, per frequency, "is this a rigid shift, a tilt, or a ripple change?"
and, per band, "did the extremum move, or just change amplitude at the same
frequency?" -- the question round 21 got wrong once and had to redo.

Outputs
-------
delta(f)        candidate - base for S21, S41, S11, D  (dB, same frequency grid)
shape           decomposition of dS21 over the window into
                  shift  = mean(dS21)              rigid level translation
                  tilt   = 0.5*(d_end - d_start)   linear trend across the band
                  resid  = std(dS21 - shift - trend)  everything else
extremes        location and value of every in-window extremum for both rows,
                plus whether the frequency moved by more than ``move_tol_ghz``
complementarity from single-variable rows, which parameter pairs act on the
                same metric in opposite directions (a defensible combination)

CLI
    python sensitivity.py --config CFG.yaml --base BASE TAG [TAG ...] --json OUT
    python sensitivity.py --rows before.json after.json      (two metric rows)
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import analyse, load_config, s4p_path  # noqa: E402
from ts_reader import read_touchstone  # noqa: E402


def curves(cfg, tag):
    ro = cfg["roles"]
    ts = read_touchstone(s4p_path(cfg, tag))
    f = ts.freq_ghz
    return dict(
        f=f,
        s11=ts.db(*ro["return_loss"]),
        s21=ts.db(*ro["coupling"]),
        s31=ts.db(*ro["through"]),
        s41=ts.db(*ro["isolation"]),
        d=ts.db(*ro["coupling"]) - ts.db(*ro["isolation"]),
    )


def on_grid(base, cand, key, grid=None, window=None):
    """Interpolate both curves onto a common grid and return (f, db_delta)."""
    if grid is None:
        lo, hi = window or (max(base["f"][0], cand["f"][0]),
                            min(base["f"][-1], cand["f"][-1]))
        n = min(len(base["f"]), len(cand["f"])) * 2
        grid = np.linspace(lo, hi, n)
    b = np.interp(grid, base["f"], base[key])
    c = np.interp(grid, cand["f"], cand[key])
    return grid, c - b


def shape_of(f, d):
    """Rigid shift / tilt / residual decomposition of a delta curve."""
    shift = float(np.mean(d))
    span = float(f[-1] - f[0])
    tilt = float(0.5 * (d[-1] - d[0])) if span else 0.0
    trend = np.linspace(d[0], d[-1], len(d)) - np.mean(np.linspace(d[0], d[-1], len(d)))
    resid = d - shift - trend
    return dict(shift=round(shift, 3), tilt=round(tilt, 3),
                resid_std=round(float(np.std(resid)), 4),
                kind=("shift" if abs(shift) > 3 * abs(tilt) and np.std(resid) < 0.02
                      else "tilt" if abs(tilt) >= abs(shift) else "ripple"),
                d_start=round(float(d[0]), 3), d_end=round(float(d[-1]), 3))


def extremes(y, f, window):
    w = (f >= window[0]) & (f <= window[1])
    fw, yw = f[w], y[w]
    imax, imin = int(np.argmax(yw)), int(np.argmin(yw))
    return dict(max=round(float(yw[imax]), 3), f_max=float(fw[imax]),
                min=round(float(yw[imin]), 3), f_min=float(fw[imin]))


def compare(cfg, base_tag, cand_tag, move_tol=0.02):
    b, c = curves(cfg, base_tag), curves(cfg, cand_tag)
    win = cfg["metrics"]["window"]
    window = (float(win["lo_ghz"]), float(win["hi_ghz"]))
    out = dict(base=base_tag, cand=cand_tag, window=list(window), channels={})
    for key in ("s21", "s41", "s11", "d"):
        f, d = on_grid(b, c, key, window=window)
        out["channels"][key] = dict(shape=shape_of(f, d),
                                    extremes_base=extremes(b[key], b["f"], window),
                                    extremes_cand=extremes(c[key], c["f"], window),
                                    worst_up=round(float(d.max()), 3),
                                    worst_dn=round(float(d.min()), 3),
                                    f_worst_up=float(f[int(np.argmax(d))]),
                                    f_worst_dn=float(f[int(np.argmin(d))]))
        eb = out["channels"][key]["extremes_base"]
        ec = out["channels"][key]["extremes_cand"]
        out["channels"][key]["moved"] = bool(
            abs(ec["f_min"] - eb["f_min"]) > move_tol or abs(ec["f_max"] - eb["f_max"]) > move_tol)
    return out


def complementarity(rows, base_tag):
    """Which single-variable moves improve the same metric with opposite signs?

    A pair is complementary when both change a metric in the SAME favourable
    direction (so combining should add), and antagonistic when they fight.
    """
    objs = {"ripple": "min", "dmin": "max", "s11w": "min", "s41w": "min",
            "margin_nominal": "max", "band": "max"}
    base = next((r for r in rows if r["tag"] == base_tag), None)
    if not base:
        return {}
    res = {}
    for name, direction in objs.items():
        gains, losses = {}, {}
        for r in rows:
            if r is base or name not in r:
                continue
            dv = float(r[name]) - float(base[name])
            good = dv < 0 if direction == "min" else dv > 0
            if good and abs(dv) > 0.005:
                gains[r["tag"]] = round(dv, 3)
            elif (not good) and abs(dv) > 0.005:
                losses[r["tag"]] = round(dv, 3)
        res[name] = dict(direction=direction, improved=gains, worsened=losses,
                         complementary_pairs=[[a, b] for a in gains for b in gains if a < b],
                         antagonistic_pairs=[[a, b] for a in gains for b in losses])
    return res


def markdown(docs):
    lines = ["| channel | worst dS21(+/-) | f(+) | f(-) | shape | shift | tilt | resid | ext moved |",
             "|---|---|---|---|---|---|---|---|---|"]
    for doc in docs:
        for ch, v in doc["channels"].items():
            s = v["shape"]
            lines.append("| %s | %+0.3f / %+0.3f | %.2f | %.2f | %s | %+.3f | %+.3f | %.3f | %s |"
                         % (ch, v["worst_up"], v["worst_dn"], v["f_worst_up"], v["f_worst_dn"],
                            s["kind"], s["shift"], s["tilt"], s["resid_std"],
                            "YES" if v["moved"] else "no"))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="sensitivity / shape analysis")
    ap.add_argument("--config")
    ap.add_argument("--base")
    ap.add_argument("tags", nargs="*")
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--move-tol", type=float, default=0.02)
    a = ap.parse_args(argv)
    if not a.config or not a.base:
        ap.error("--config and --base are required")
    cfg = load_config(a.config)
    rows = [analyse(cfg, t) for t in [a.base] + a.tags]
    docs = [compare(cfg, a.base, t, a.move_tol) for t in a.tags]
    md = markdown(docs)
    print(md)
    comp = complementarity(rows, a.base)
    print("\n### complementarity")
    for name, v in comp.items():
        if v["improved"]:
            print("- %s (%s): improved by %s | worsened by %s" % (
                name, v["direction"],
                ", ".join("%s %+0.3f" % kv for kv in v["improved"].items()),
                ", ".join("%s %+0.3f" % kv for kv in v["worsened"].items()) or "-"))
    if a.json:
        json.dump({"comparisons": docs, "complementarity": comp}, open(a.json, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print("\nwrote %s" % a.json)
    if a.md:
        open(a.md, "w", encoding="utf-8").write(md + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

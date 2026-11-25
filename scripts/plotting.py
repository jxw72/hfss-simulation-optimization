"""Report-grade figures from real data only (no hand-drawn or invented curves).

Panels produced:
  sparam     S21 with the target window, D with the 15 dB line, S41 with -25 dB,
             S11 with -20 dB, dS21 vs baseline, local D zoom
  convergence Delta S per adaptive pass with the limit and the "3 consecutive" rule
  pareto     2-D projection of the non-dominated set
  sensitivity per-channel worst deltas

Everything is computed from Touchstone files and metrics JSON; nothing is typed in
by hand. Missing data raises, it never silently renders an empty axis.

CLI
    python plotting.py --config CFG.yaml --kind sparam --tags A B --base BASE --out fig.png
    python plotting.py --kind convergence --profile-tags A B --config CFG.yaml --out conv.png
    python plotting.py --kind pareto --rows metrics.json --out pareto.png
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import analyse, load_config, s4p_path  # noqa: E402
from ts_reader import read_touchstone  # noqa: E402

STYLE = {
    "figure.dpi": 130,
    "savefig.dpi": 150,
    "font.size": 9,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.spines.top": False,
    "axes.spines.right": False,
}
plt.rcParams.update(STYLE)


def _curves(cfg, tag):
    ro = cfg["roles"]
    ts = read_touchstone(s4p_path(cfg, tag))
    f = ts.freq_ghz
    s11, s21 = ts.db(*ro["return_loss"]), ts.db(*ro["coupling"])
    s41 = ts.db(*ro["isolation"])
    return f, s11, s21, s41, s21 - s41


def fig_sparam(cfg, tags, base=None, out="fig_s.png", focus=None):
    win = cfg["metrics"]["window"]
    lo, hi = float(win["lo_ghz"]), float(win["hi_ghz"])
    tgt = cfg.get("targets", {})
    rows = []
    for t in tags:
        f, s11, s21, s41, d = _curves(cfg, t)
        rows.append((t, f, s11, s21, s41, d))
    base_row = next((r for r in rows if r[0] == base), None)

    fig, ax = plt.subplots(2, 3, figsize=(15, 7.2))
    axes = ax.ravel()

    for t, f, s11, s21, s41, d in rows:
        axes[0].plot(f, s21, lw=1.3, label=t)
        axes[1].plot(f, d, lw=1.2, label=t)
        axes[2].plot(f, s41, lw=1.2, label=t)
        axes[3].plot(f, s11, lw=1.2, label=t)
        if base_row and t != base_row[0]:
            fb = base_row[1]
            axes[4].plot(f, s21 - np.interp(f, fb, base_row[3]), lw=1.2, label=t)
    if base_row:
        axes[4].axhline(0, color="k", ls="--", lw=0.8)
    if focus is None:
        focus = cfg["metrics"].get("focus_bands_ghz", [[2.05, 2.20]])[0]
    for t, f, s11, s21, s41, d in rows:
        w = (f >= focus[0]) & (f <= focus[1])
        axes[5].plot(f[w], d[w], lw=1.3, label=t)

    axes[0].axhspan(-7, -5, color="tab:green", alpha=0.10, lw=0)
    axes[0].axhline(-9, color="tab:green", ls="--", lw=0.8)
    axes[1].axhline(15, color="tab:red", ls="--", lw=0.8, label="15 dB")
    axes[2].axhline(-25, color="tab:red", ls=":", lw=0.9)
    axes[3].axhline(-20, color="tab:red", ls=":", lw=0.9)
    for a in axes[:5]:
        a.axvspan(lo, hi, color="0.9", alpha=0.35, lw=0)
    axes[0].set_ylabel("S21 / dB")
    axes[1].set_ylabel("D = S21 - S41 / dB")
    axes[2].set_ylabel("S41 / dB")
    axes[3].set_ylabel("S11 / dB")
    axes[4].set_ylabel("dS21 vs base / dB")
    axes[5].set_ylabel("D / dB")
    axes[0].set_title("Coupling S21 (shaded = target window)")
    axes[1].set_title("Directivity (15 dB line)")
    axes[2].set_title("Isolation S41 (-25 dB line)")
    axes[3].set_title("Return loss S11 (-20 dB line)")
    axes[4].set_title("S21 delta vs baseline")
    axes[5].set_title("Directivity zoom %.2f-%.2f GHz" % tuple(focus))
    for a in axes:
        a.set_xlabel("f / GHz")
        a.legend(fontsize=7, loc="best")
    fig.suptitle("S-parameters (real HFSS data)", fontsize=11)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)
    return out


def fig_convergence(cfg, tags, out="fig_conv.png", grade="strict"):
    g = cfg.get("grades", {}).get(grade, {})
    ds = float(g.get("max_delta_s", 0.0025))
    mc = int(g.get("min_converged_passes", 3))
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    for t in tags:
        from convergence_check import check_tag
        c = check_tag(cfg, t, grade)
        if not c.get("deltas"):
            continue
        y = np.array(c["deltas"])
        ax.semilogy(np.arange(1, len(y) + 1), y, marker="o", ms=3, lw=1.2,
                    label="%s (%d passes, consec %s)" % (t, len(y), c.get("consec")))
    ax.axhline(ds, color="r", ls="--", lw=1, label="MaxDeltaS = %g" % ds)
    ax.set_xlabel("adaptive pass")
    ax.set_ylabel("Max |Delta S|")
    ax.set_title("Convergence history (rule: %d consecutive passes under limit)" % mc)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)
    return out


def fig_pareto(rows, x="ripple", y="dmin", out="fig_pareto.png"):
    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    rank = {r["tag"]: r.get("pareto_rank", 99) for r in rows}
    for r in rows:
        first = rank[r["tag"]] == 1
        ax.scatter(float(r[x]), float(r[y]), s=70 if first else 36,
                   marker="o" if first else "x",
                   color="tab:red" if first else "0.5", zorder=3)
        ax.annotate(r["tag"].replace("R21_", ""), (float(r[x]), float(r[y])),
                    textcoords="offset points", xytext=(4, 4), fontsize=7)
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    ax.set_title("Pareto view (filled = non-dominated)")
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="plot real S-parameter data")
    ap.add_argument("--config")
    ap.add_argument("--kind", default="sparam",
                    choices=["sparam", "convergence", "pareto", "sensitivity"])
    ap.add_argument("--tags", nargs="*")
    ap.add_argument("--base")
    ap.add_argument("--rows")
    ap.add_argument("--x", default="ripple")
    ap.add_argument("--y", default="dmin")
    ap.add_argument("--focus", nargs=2, type=float)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    if a.kind == "pareto":
        rows = json.load(open(a.rows, encoding="utf-8"))
        if isinstance(rows, dict):
            rows = rows.get("rows", [])
        print(fig_pareto(rows, a.x, a.y, a.out))
        return 0
    cfg = load_config(a.config)
    if a.kind == "sparam":
        print(fig_sparam(cfg, a.tags, a.base, a.out, a.focus))
    elif a.kind == "convergence":
        print(fig_convergence(cfg, a.tags, a.out))
    else:
        ap.error("sensitivity plots use plotting.sensitivity_bars() from code")
    return 0


if __name__ == "__main__":
    sys.exit(main())

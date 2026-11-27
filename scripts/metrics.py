"""Config-driven S-parameter metrics for the 3-section coupled-line coupler family.

All thresholds, windows and port roles come from a project config YAML
(see wideband-coupler-project/config/coupler_r20.yaml). Nothing here is hard-coded
to a specific baseline, so a new baseline or a new target set is a config edit.

Metric definitions (frozen project standard since round 10, re-verified in R21):

    band      low edge  = first RISING  crossing of S21 = -9 dB
              high edge = min(first FALLING S21 = -9 dB, first FALLING D = 15 dB)
              band width = high - low, in MHz, both edges linearly interpolated
    ripple    max(S21) - min(S21) over the metric window
    D         D(f) = S21(f) - S41(f) at the SAME frequency, then min over window
    margin    two-sided coupling margin on a target window [lo, hi]:
              m_up = hi - max(S21),  m_low = min(S21) - lo,  m = min(m_up, m_low)
    A         S21 outside [-9, -3] dB      (0.8-2.5 GHz)
    B         D < 15 dB                    (0.8-2.8 GHz)
    C         S21 outside [-7, -5] dB      (0.8-2.5 GHz)
    tA/tB/tC  the tighter reporting counts (-7.5..-4.5 / -8.5..-3.5+D15 / C)

CLI
    python metrics.py --config CFG.yaml TAG [TAG ...] [--base TAG] [--json OUT] [--md OUT]
    python metrics.py --config CFG.yaml --file out/s4p_X.s4p --tag X
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ts_reader import read_touchstone, to_db  # noqa: E402

NAN = float("nan")


# --------------------------------------------------------------------------- #
# config helpers
# --------------------------------------------------------------------------- #
def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    if not isinstance(cfg, dict):
        raise ValueError("config %s is not a mapping" % path)
    cfg["_config_path"] = os.path.abspath(path)
    return cfg


def workspace(cfg: dict) -> str:
    return cfg.get("paths", {}).get("workspace") or os.path.dirname(
        os.path.dirname(os.path.abspath(cfg["_config_path"])))


def s4p_path(cfg: dict, tag: str) -> str:
    p = cfg.get("paths", {})
    rel = p.get("s4p_pattern", "s4p_{tag}.s4p").format(tag=tag)
    base = p.get("s4p_dir", "out")
    return os.path.join(workspace(cfg), base, rel)


def grade(cfg: dict, name: str) -> dict:
    return cfg.get("grades", {}).get(name, {})


# --------------------------------------------------------------------------- #
# primitive curve operations
# --------------------------------------------------------------------------- #
def first_cross(f, y, level, rising=True):
    """Linearly interpolated first crossing of y = level (nan when absent)."""
    s = np.sign(y - level)
    for i in range(len(f) - 1):
        if rising and s[i] < 0 <= s[i + 1]:
            a, b = y[i], y[i + 1]
            return float(f[i] + (level - a) * (f[i + 1] - f[i]) / (b - a))
        if (not rising) and s[i] > 0 >= s[i + 1]:
            a, b = y[i], y[i + 1]
            return float(f[i] + (level - a) * (f[i + 1] - f[i]) / (b - a))
    return NAN


def band_edges(cfg: dict, f, s21, d):
    """Project band rule: (lo, hi, limiting_signal)."""
    b = cfg.get("metrics", {}).get("band", {})
    lvl = float(b.get("coupling_level_db", -9.0))
    dmin = float(b.get("directivity_min_db", 15.0))
    # NOTE: crossings are searched on the FULL sweep, not inside the 0.8-2.5
    # working window -- the historical definition (r11core, round 10) does the
    # same and yields lo ~ 0.34 GHz. Clipping to the window produces NaN.
    lo = first_cross(f, s21, lvl, rising=True)
    e9 = first_cross(f, s21, lvl, rising=False)
    e15 = first_cross(f, d, dmin, rising=False)
    edge = float(np.nanmin([e9, e15])) if not (np.isnan(e9) and np.isnan(e15)) else NAN
    if np.isnan(e15) or (not np.isnan(e9) and e9 < e15):
        lim = "coupling"
    else:
        lim = "directivity"
    return lo, edge, lim, e9, e15


def violations(f, y, lo, hi, window):
    w = (f >= window[0]) & (f <= window[1])
    m = w & ((y < lo) | (y > hi))
    return [round(float(x), 3) for x in f[m]]


def margins(s21min, s21max, window):
    """Two-sided coupling margin on a dB target window [lo, hi].

    m_up  = hi - max(S21)      headroom before the coupling gets too weak
    m_low = min(S21) - lo      headroom before it gets too strong
    m     = min(m_up, m_low)   the binding one; >= 0 means inside the window

    The min/max come from the metric window only -- do NOT re-slice by the dB
    window (a classic bug: comparing GHz against dB yields an empty mask -> NaN).
    """
    lo, hi = float(window[0]), float(window[1])
    m_up = hi - float(s21max)
    m_low = float(s21min) - lo
    return dict(m_up=m_up, m_low=m_low, m_worst=min(m_up, m_low),
                window=[lo, hi])


# --------------------------------------------------------------------------- #
# main analysis
# --------------------------------------------------------------------------- #
def analyse(cfg: dict, tag: str, path: str | None = None) -> dict:
    ro = cfg["roles"]
    path = path or s4p_path(cfg, tag)
    ts = read_touchstone(path)
    if ts.n_ports < 4:
        raise ValueError("%s has %d ports; this metric set needs 4" % (path, ts.n_ports))

    f = ts.freq_ghz
    s11 = ts.db(*ro["return_loss"])
    s21 = ts.db(*ro["coupling"])
    s31 = ts.db(*ro["through"])
    s41 = ts.db(*ro["isolation"])
    d = s21 - s41

    mw = cfg["metrics"]["window"]
    w = (f >= float(mw["lo_ghz"])) & (f <= float(mw["hi_ghz"]))
    fw = f[w]

    lo, hi, lim, e9, e15 = band_edges(cfg, f, s21, d)
    band = 1000.0 * (hi - lo) if not (np.isnan(lo) or np.isnan(hi)) else NAN

    s21min, s21max = float(s21[w].min()), float(s21[w].max())
    dmin = float(d[w].min())
    wB = (f >= 0.8) & (f <= 2.8)
    dmin_b = float(d[wB].min()) if wB.any() else NAN

    tv = cfg["metrics"]["tighter_counts"]
    yv = cfg["metrics"]["violations"] if "violations" in cfg["metrics"] else {}
    tc = cfg["metrics"]["targets_core"]

    violA = violations(f, s21, tc["A"]["lo_db"], tc["A"]["hi_db"], tc["A"]["window"])
    violC = violations(f, s21, tc["C"]["lo_db"], tc["C"]["hi_db"], tc["C"]["window"])
    violB = violations(f, d, tc["B"]["min_db"], 1e9, tc["B"]["window"])
    tA = len(violations(f, s21, tv["tA"]["lo_db"], tv["tA"]["hi_db"], tv["tA"]["window"]))
    tC = len(violations(f, s21, tv["tC"]["lo_db"], tv["tC"]["hi_db"], tv["tC"]["window"]))
    tB = len(violations(f, s21, tv["tB"]["lo_db"], tv["tB"]["hi_db"], tv["tB"]["window"]))
    if "also_directivity_min_db" in tv["tB"]:
        wb2 = (f >= tv["tB"]["window"][0]) & (f <= tv["tB"]["window"][1])
        tB += int(np.sum(d[wb2] < tv["tB"]["also_directivity_min_db"]))
    _ = yv

    res = dict(
        tag=tag,
        s21min=s21min, s21max=s21max, ripple=float(s21max - s21min),
        dmin=dmin, dmin_b=dmin_b,
        s11w=float(s11[w].max()), s41w=float(s41[w].max()),
        s41min=float(s41[w].min()), s31w=float(s31[w].max()),
        tA=tA, tB=tB, tC=tC, violC=violC, violA=violA, violB=violB,
        lo=lo, e9_hi=e9, e15_hi=e15, edge=hi, lim=lim, band=band,
        n=int(len(f)), f0=float(f[0]), f1=float(f[-1]),
        step=float(1000 * (f[1] - f[0])) if len(f) > 1 else NAN,
        f_dmin=float(fw[int(np.argmin(d[w]))]),
        f_s11w=float(fw[int(np.argmax(s11[w]))]),
        f_s41w=float(fw[int(np.argmax(s41[w]))]),
        f_s21max=float(fw[int(np.argmax(s21[w]))]),
        f_s21min=float(fw[int(np.argmin(s21[w]))]),
        file=os.path.basename(path),
        n_ports=int(ts.n_ports),
    )

    # two-sided margins for each configured window ("nominal_db" -> margin_nominal)
    for name, win in cfg["metrics"].get("margins", {}).items():
        key = name[:-3] if name.endswith("_db") else name
        m = margins(s21min, s21max, win)
        res["margin_%s" % key] = round(m["m_worst"], 4)
        res["margin_%s_up" % key] = round(m["m_up"], 4)
        res["margin_%s_low" % key] = round(m["m_low"], 4)
    if "margin_nominal" in res:                     # legacy-compatible aliases
        res["m_up"] = res["margin_nominal_up"]
        res["m_low"] = res["margin_nominal_low"]
        res["m_worst"] = res["margin_nominal"]

    for fx in cfg["metrics"].get("probes_ghz", []):
        key = "p_%03d" % int(round(fx * 100))
        res[key] = dict(
            f_ghz=float(fx),
            s21=round(float(np.interp(fx, f, s21)), 4),
            s41=round(float(np.interp(fx, f, s41)), 4),
            s11=round(float(np.interp(fx, f, s11)), 4),
            d=round(float(np.interp(fx, f, d)), 4),
        )

    for i, (a, b) in enumerate(cfg["metrics"].get("focus_bands_ghz", [])):
        wf = (f >= a) & (f <= b)
        if wf.any():
            k = int(np.argmin(d[wf]))
            res["focus%d" % i] = dict(
                window=[a, b], dmin=round(float(d[wf].min()), 4),
                f_dmin=float(f[wf][k]),
                s41w=round(float(s41[wf].max()), 4),
                s11w=round(float(s11[wf].max()), 4),
            )

    sv, svf = ts.max_singular()
    rec, rlabel, _rf = ts.reciprocity()
    res["sv_max"] = round(sv, 6)
    res["sv_max_f_ghz"] = svf
    res["passive"] = bool(sv <= 1.0 + 1e-9)
    res["reciprocity_max"] = rec
    res["reciprocity_pair"] = rlabel

    t = cfg.get("targets", {})
    checks = {
        "ripple": res["ripple"] <= float(t.get("ripple_le_db", 1.40)),
        "dmin": dmin >= float(t.get("dmin_ge_db", 18.0)),
        "s11": res["s11w"] <= float(t.get("s11_max_le_db", -20.0)),
        "s41": res["s41w"] <= float(t.get("s41_max_le_db", -25.0)),
        "margin": res.get("margin_nominal", NAN) >= float(t.get("margin_ge_db", 0.30)),
        "band": band >= float(t.get("band_ge_mhz", 2600.0)),
        "violations": (tA + tB + tC) == 0,
    }
    res["pass"] = checks
    res["pass_count"] = int(sum(checks.values()))
    res["pass_all"] = all(checks.values())
    return res


def delta(row: dict, base: dict) -> dict:
    keys = ["ripple", "dmin", "s11w", "s41w", "band", "margin_nominal", "tC",
            "s21max", "s21min", "margin_strict"]
    out = {}
    for k in keys:
        if k in row and k in base:
            out[k] = round(float(row[k]) - float(base[k]), 4)
    return out


def table(cfg: dict, tags, base=None, rows=None):
    rows = rows or [analyse(cfg, t) for t in tags]
    base_row = next((r for r in rows if r["tag"] == base), None)
    lines = []
    lines.append("| tag | S21max | S21min | ripple | Dmin | f(Dmin) | S11w | f(S11w) | S41w | f(S41w) | m_up | m_low | m7 | binding | band MHz | tC | pass |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        m_up = r.get("margin_nominal_up", NAN)
        m_low = r.get("margin_nominal_low", NAN)
        lines.append("| %s | %.3f | %.3f | %.3f | %.3f | %.2f | %.3f | %.2f | %.3f | %.2f | %+.4f | %+.4f | %.4f | %s | %.1f | %d | %d/7 |" % (
            r["tag"], r["s21max"], r["s21min"], r["ripple"], r["dmin"], r["f_dmin"],
            r["s11w"], r["f_s11w"], r["s41w"], r["f_s41w"],
            m_up, m_low, r.get("margin_nominal", NAN),
            "upper" if m_up < m_low else "lower",
            r["band"], r["tC"], r["pass_count"]))
    lines.append("")
    lines.append("  pass = 7 checks (ripple<=1.40, Dmin>=18, S11w<=-20, S41w<=-25, m7>=0.30,"
                 " band>=2600 MHz, tC==0); thresholds live in targets: of the config.")
    lines.append("  m_up = -5.00 - S21max, m_low = S21min + 7.00, m7 = min(m_up, m_low).")
    lines.append("  m7 >= 0.30 <=> S21 inside [-6.70,-5.30] <=> m5 = m7 - 0.30 >= 0"
                 " (strict window JSON key margin_strict). The binding side is the one"
                 " that must move to buy margin.")
    if base_row:
        lines.append("")
        lines.append("| tag | dRipple | dDmin | dS11 | dS41 | dBand MHz | dMargin(m7) | dS41@2.10 | dDmin@2.12 |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            dd = delta(r, base_row)
            lines.append("| %s | %+.3f | %+.3f | %+.3f | %+.3f | %+.1f | %+.4f | %+.3f | %+.3f |" % (
                r["tag"], dd.get("ripple", NAN), dd.get("dmin", NAN), dd.get("s11w", NAN),
                dd.get("s41w", NAN), dd.get("band", NAN), dd.get("margin_nominal", NAN),
                r["p_210"]["s41"] - base_row["p_210"]["s41"],
                r["p_212"]["d"] - base_row["p_212"]["d"]))
    return rows, "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="coupler S-parameter metrics")
    ap.add_argument("--config", required=True)
    ap.add_argument("tags", nargs="*")
    ap.add_argument("--base")
    ap.add_argument("--file")
    ap.add_argument("--tag")
    ap.add_argument("--json")
    ap.add_argument("--md")
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    if a.file:
        rows = [analyse(cfg, a.tag or os.path.basename(a.file), a.file)]
        print(json.dumps(rows[0], ensure_ascii=False, indent=1))
        if a.json:
            json.dump(rows, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return 0

    missing = [t for t in a.tags if not os.path.exists(s4p_path(cfg, t))]
    tags = [t for t in a.tags if t not in missing]
    if missing:
        print("MISSING s4p: %s" % ", ".join(missing), file=sys.stderr)
    if not tags:
        print("nothing to do", file=sys.stderr)
        return 2
    base = a.base or cfg.get("baselines", {}).get("current")
    rows, md = table(cfg, tags, base if base in tags else None)
    print(md)
    if a.json:
        json.dump(rows, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("\nwrote %s" % a.json)
    if a.md:
        open(a.md, "w", encoding="utf-8").write(md + "\n")
        print("wrote %s" % a.md)
    return 0


if __name__ == "__main__":
    sys.exit(main())

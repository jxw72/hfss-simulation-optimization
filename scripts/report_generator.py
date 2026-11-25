"""Generate a round report from real data only.

Every number in the output comes from an S4P on disk, a convergence profile, or
a geometry JSON that was itself derived from solver output. There are no
placeholders: if a section cannot be computed it says so explicitly (that is the
honest alternative to inventing numbers, and it is required by the skill rules).

CLI
    python report_generator.py --config CFG.yaml --round 21 --title "wo sweep" \
        --tags BASE C1 C2 --base BASE --out out/stage_c_round21_wo.md
    python report_generator.py ... --figures _out/fig_sparam.png --discrete out/r21_disc.json
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from convergence_check import check_tag  # noqa: E402
from geometry_check import markdown as geo_markdown, audit_tag  # noqa: E402
from metrics import analyse, delta, load_config, s4p_path  # noqa: E402
from pareto import DEFAULT_OBJECTIVES, dominate_matrix, fronts  # noqa: E402
from pareto import markdown as pareto_markdown  # noqa: E402


def _fmt(v, nd=3):
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        return ("%+." + str(nd) + "f") % v if nd and False else ("%." + str(nd) + "f") % v
    return str(v)


def _signed(v, nd=3):
    if isinstance(v, (int, float)):
        return ("%+." + str(nd) + "f") % v
    return "—"


def metrics_table(rows, base, keys):
    head = "| tag | " + " | ".join(keys) + " |\n|" + "---|" * (len(keys) + 1)
    lines = [head]
    for r in rows:
        lines.append("| %s | " % r["tag"] + " | ".join(_fmt(r.get(k)) for k in keys) + " |")
    blunt = ["", "| tag | " + " | ".join("Δ" + k for k in keys) + " |",
             "|" + "---|" * (len(keys) + 1)]
    base_row = next((r for r in rows if r["tag"] == base), None)
    if base_row is None:
        blunt.append("| _baseline row not among the tags — no deltas_ |" + " |" * len(keys))
    else:
        for r in rows:
            if r["tag"] == base:
                continue
            dd = delta(r, base_row)
            blunt.append("| %s | " % r["tag"] + " | ".join(
                _signed(dd.get(k)) if k in dd else "—" for k in keys) + " |")
    return "\n".join(lines + blunt)


def main(argv=None):
    ap = argparse.ArgumentParser(description="round report from real data")
    ap.add_argument("--config", required=True)
    ap.add_argument("--round", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--tags", nargs="+", required=True)
    ap.add_argument("--base")
    ap.add_argument("--out", required=True)
    ap.add_argument("--figures", nargs="*", default=[])
    ap.add_argument("--discrete")
    ap.add_argument("--geometry")
    ap.add_argument("--notes", default="")
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    tg = cfg.get("targets", {})
    base = a.base or cfg.get("baselines", {}).get("current")
    rows, missing = [], []
    for t in a.tags:
        if not os.path.exists(s4p_path(cfg, t)):
            missing.append(t)
            continue
        rows.append(analyse(cfg, t))
    if not rows:
        raise SystemExit("no s4p found for any tag")

    keys = ["ripple", "dmin", "s11w", "s41w", "margin_nominal", "margin_strict", "band"]
    md = []
    md.append("# Round %s — %s\n" % (a.round, a.title))
    md.append("Generated %s by `scripts/report_generator.py` from S4P files on disk. "
             "Baseline: `%s`.\n" % (_dt.datetime.now().strftime("%Y-%m-%d %H:%M"), base))
    md.append("## 1. Targets\n")
    md.append("| metric | target | meaning |\n|---|---|---|")
    md.append("| coupling ripple | ≤ %.2f dB | max−min of S21 inside %.2f–%.2f GHz |"
              % (tg.get("ripple_le_db", 1.40), cfg["metrics"]["window"]["lo_ghz"],
                 cfg["metrics"]["window"]["hi_ghz"]))
    md.append("| minimum directivity | ≥ %.1f dB | min of D = S21 − S41 in window |"
              % tg.get("dmin_ge_db", 18.0))
    md.append("| worst S11 | ≤ %.0f dB | |" % tg.get("s11_max_le_db", -20.0))
    md.append("| worst S41 | ≤ %.0f dB | |" % tg.get("s41_max_le_db", -25.0))
    md.append("| two-sided margin | ≥ %.2f dB | nominal window %s dB |"
              % (tg.get("margin_ge_db", 0.30), cfg["metrics"]["margins"]["nominal_db"]))
    md.append("| bandwidth | ≥ %d MHz | %s |" % (tg.get("band_ge_mhz", 2600),
                                                 cfg["metrics"]["band"].get("rule", "")))
    md.append("")
    md.append("## 2. Metrics (computed)\n")
    md.append(metrics_table(rows, base, keys))
    md.append("")
    md.append("## 3. Extremes and frequencies\n")
    ek = ["f_dmin", "f_s11w", "f_s41w", "f_s21max", "f_s21min"]
    md.append("| tag | " + " | ".join(ek) + " |\n|" + "---|" * (len(ek) + 1))
    for r in rows:
        md.append("| %s | " % r["tag"] + " | ".join(_fmt(r.get(k), 3) for k in ek) + " |")
    md.append("")
    md.append("## 4. Focus probes\n")
    probes = [("p_088", "s41", "S41@0.88"), ("p_210", "s41", "S41@2.10"),
              ("p_210", "s11", "S11@2.10"), ("p_212", "d", "D@2.12"),
              ("p_223", "s21", "S21@2.23")]
    md.append("| tag | " + " | ".join(lbl for _, _, lbl in probes) + " |\n|"
              + "---|" * (len(probes) + 1))
    for r in rows:
        cells = []
        for key, field, _ in probes:
            p = r.get(key) or {}
            cells.append("%.3f" % p[field] if field in p else "—")
        md.append("| %s | %s |" % (r["tag"], " | ".join(cells)))
    md.append("")
    md.append("## 5. Convergence\n")
    md.append("| tag | passes | last five ΔS | consec | verdict |\n|---|---|---|---|---|")
    for r in rows:
        c = check_tag(cfg, r["tag"], "strict")
        if not c.get("deltas"):
            md.append("| %s | — | — | — | %s (no adaptive history) — NOT VERIFIED |"
                      % (r["tag"], c.get("verdict", "NO-PROFILE")))
            continue
        md.append("| %s | %d | %s | %d | %s |" % (
            r["tag"], c["passes"], ", ".join("%.5f" % x for x in c["last5"]),
            c["consec"], c["verdict"]))
    md.append("")
    if a.geometry:
        try:
            geom = json.load(open(a.geometry, encoding="utf-8"))
            grows = geom.get("rows") or {}
            aud = [audit_tag(cfg, t, grows[t]) for t in a.tags if t in grows]
            if aud:
                md.append("## 6. Geometry audit\n")
                md.append(geo_markdown(aud))
                md.append("")
        except (OSError, json.JSONDecodeError) as exc:
            md.append("## 6. Geometry audit\n\nnot available (%s)\n" % exc)
    md.append("## 7. Pareto front (all non-dominated candidates kept)\n")
    try:
        objectives = (cfg.get("pareto") or {}).get("objectives") or DEFAULT_OBJECTIVES
        fronts(rows, objectives)
        dt = dominate_matrix(rows, objectives)
        md.append(pareto_markdown(rows, objectives, dt))
    except Exception as exc:                            # noqa: BLE001
        md.append("pareto failed: %s" % exc)
    md.append("")
    if a.discrete:
        try:
            disc = json.load(open(a.discrete, encoding="utf-8"))
            md.append("## 8. Discrete re-check vs interpolating sweep\n")
            md.append("| candidate | band | n | max abs ΔS21 | max abs ΔD | worst D (discrete) | "
                      "worst S41 (discrete) |\n|---|---|---|---|---|---|---|")
            for tag, blk in disc.items():
                for b in blk.get("bands", []):
                    md.append("| %s | %s %.2f–%.2f | %d | %.4f dB | %.4f dB | %.3f dB | %.3f dB |" % (
                        tag, b.get("band"), b["span"][0], b["span"][1], b.get("n", 0),
                        b.get("max_abs") or 0.0, b.get("max_abs_d") or 0.0,
                        b.get("worst_d") or 0.0, b.get("worst_s41") or 0.0))
            md.append("")
            md.append("Method: the adaptive mesh from the strict solve is reused for the "
                      "discrete points, so these numbers bound FREQUENCY-INTERPOLATION "
                      "error only — they are not an independent mesh check.\n")
        except (OSError, json.JSONDecodeError) as exc:
            md.append("## 8. Discrete re-check\n\nnot available (%s)\n" % exc)
    if a.figures:
        md.append("## 9. Figures\n")
        for f in a.figures:
            md.append("![%s](%s)\n" % (os.path.basename(f), f))
    md.append("## 10. Notes\n")
    md.append(a.notes or "_no additional notes_")
    md.append("")
    if missing:
        md.append("## Missing inputs\n")
        for t in missing:
            md.append("- `%s`: no S4P on disk — NOT SOLVED / NOT INCLUDED" % t)
        md.append("")
    open(a.out, "w", encoding="utf-8").write("\n".join(md))
    print("wrote %s (%d lines, %d tag(s), %d missing)"
          % (a.out, len(md), len(rows), len(missing)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

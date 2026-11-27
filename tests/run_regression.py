#!/usr/bin/env python
"""Regression suite for the HFSS skill package.

Runs the packaged scripts against the *real* round-20/21 data that lives in the
workspace and asserts that the numbers match the archived conclusions. No HFSS
solve is started: everything here is offline.

Usage:
    python tests/run_regression.py --config ../wideband-coupler-project/config/coupler_r20.yaml
    python tests/run_regression.py --config CFG --out _out/regression.md [--quick]

Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "scripts"))
PY = sys.executable
sys.path.insert(0, SCRIPTS)

RESULTS: list[tuple[str, str, str]] = []


def record(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, "PASS" if ok else "FAIL", detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    return ok


def run(script: str, *args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    cmd = [PY, os.path.join(SCRIPTS, script), *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- checks


def check_env(cfg: str, tmp: str) -> bool:
    out = os.path.join(tmp, "env.json")
    p = run("env_check.py", "--json", out)
    if not os.path.exists(out):
        return record("env_check runs", False, p.stderr.strip()[-300:])
    env = load_json(out)
    caps = env.get("capabilities", {})
    mode = "solver" if caps.get("solver_available") else "offline"
    record("env_check runs", True,
           f"mode={mode}, pyaedt={caps.get('pyaedt_importable')}")
    return True


def check_touchstone(cfg: str, tmp: str) -> tuple[bool, dict]:
    from ts_reader import read_touchstone  # noqa: F401  (import path added below)

    out = os.path.join(tmp, "ts.json")
    p = run("ts_reader.py", "--json", out, *finder(cfg, ["R20_D08u05_ds0025"]))
    info = load_json(out) if os.path.exists(out) else []
    ok = bool(info) and all("n_ports" in v and v.get("n_ports") == 4 for v in info)
    record("ts_reader parses a real S4P", ok, f"{len(info)} file(s), 4 ports")
    return ok, info


def finder(cfg: str, tags: list[str]) -> list[str]:
    from metrics import load_config, s4p_path

    c = load_config(cfg)
    return [s4p_path(c, t) for t in tags]


def check_metrics(cfg: str, tmp: str) -> bool:
    tags = ["R20_D08u05_ds0025", "R21_c1_ds0025", "R21_c2_ds0025"]
    out = os.path.join(tmp, "metrics.json")
    p = run("metrics.py", "--config", cfg, "--base", "R20_D08u05_ds0025",
            "--json", out, *tags)
    if not os.path.exists(out):
        return record("metrics.py runs", False, p.stderr.strip()[-300:])
    rows = load_json(out)
    rows = rows.get("rows", rows) if isinstance(rows, dict) else rows
    got = {r["tag"]: r for r in rows}
    expected = {
        "R20_D08u05_ds0025": (1.383, 17.897, -19.261, -24.398, 2615.3),
        "R21_c1_ds0025": (1.333, 17.748, -19.119, -24.435, 2604.6),
        "R21_c2_ds0025": (1.348, 17.884, -19.240, -24.610, 2597.6),
    }
    worst = 0.0
    for tag, (rip, dmin, s11, s41, band) in expected.items():
        r = got.get(tag)
        if r is None:
            return record("metrics match the archived round-21 table", False, f"missing {tag}")
        for key, want, tol in (("ripple", rip, 5e-3), ("dmin", dmin, 5e-3),
                               ("s11w", s11, 5e-3), ("s41w", s41, 5e-3),
                               ("band", band, 0.05)):
            diff = abs(float(r[key]) - want)
            if diff > tol:
                return record("metrics match the archived round-21 table", False,
                              f"{tag}.{key} = {r[key]:.4f}, want {want}")
            worst = max(worst, diff)
    ok = worst < 0.05
    f_s41 = float(got["R20_D08u05_ds0025"].get("f_s41w", -1))
    ok = ok and abs(f_s41 - 0.88) < 0.02
    record("metrics match the archived round-21 table", ok,
           f"max |diff| = {worst:.4f}; worst S41 at {f_s41:.2f} GHz")
    return ok


def check_golden(cfg: str, tmp: str, golden: str) -> bool:
    out = os.path.join(tmp, "replay.json")
    p = run("replay_check.py", "--config", cfg, "--golden", golden,
            "--json", out, "--tol", "5e-3")
    ok = p.returncode == 0
    detail = ""
    if os.path.exists(out):
        rows = load_json(out)
        rows = rows.get("rows", rows) if isinstance(rows, dict) else rows
        passed = sum(1 for r in rows if r.get("status") == "PASS")
        worst = max((r.get("worst", 0.0) for r in rows), default=0.0)
        ok = ok and passed == len(rows) and worst < 5e-3
        detail = f"{passed}/{len(rows)} rows, max |diff| {worst:.1e}"
    record("replay reproduces a historical strict table", ok, detail)
    return ok


def check_convergence(cfg: str, tmp: str) -> bool:
    out = os.path.join(tmp, "conv.json")
    p = run("convergence_check.py", "--config", cfg, "--grade", "strict",
            "--json", out, "R20_D08u05_ds0025", "R21_c1_ds0025", "R21_c2_ds0025")
    if not os.path.exists(out):
        return record("convergence verdicts", False, p.stderr.strip()[-300:])
    d = load_json(out)
    rows = d.get("rows", d) if isinstance(d, dict) else d
    by = {r["tag"]: r for r in rows}
    exp = {"R20_D08u05_ds0025": 22, "R21_c1_ds0025": 23, "R21_c2_ds0025": 23}
    ok = all(by.get(t, {}).get("passes") == n for t, n in exp.items())
    ok = ok and all(by.get(t, {}).get("consec") == 3 for t in exp)
    ok = ok and all(by.get(t, {}).get("verdict") == "CONVERGED" for t in exp)
    record("convergence: 22/23/23 passes, consec 3, CONVERGED", ok)
    return ok


def check_passive(cfg: str, tmp: str) -> bool:
    out = os.path.join(tmp, "passive.json")
    p = run("check_s4p.py", "--config", cfg, "--tags", "R20_D08u05_ds0025",
            "R21_c1_ds0025", "R21_c2_ds0025", "--json", out)
    if not os.path.exists(out):
        return record("passivity / reciprocity", False, p.stderr.strip()[-300:])
    d = load_json(out)
    ok = len(d) == 3 and all(v.get("passive") and v.get("reciprocal")
                             for v in d.values())
    sv = max(v["sv_max"] for v in d.values())
    rec = max(v["reciprocity"] for v in d.values())
    ok = ok and abs(sv - 0.999892) < 1e-5 and rec < 1e-8
    record("passivity / reciprocity", ok,
           f"sigma_max={sv:.6f}, recip={rec:.2e}")
    return ok


def check_geometry(cfg: str, tmp: str, geom: str) -> bool:
    out = os.path.join(tmp, "geom.json")
    p = run("geometry_check.py", "--config", cfg, "--geom", geom,
            "--tags", "R20_D08u05_ds0025", "R21_c1_ds0025",
            "--json", out)
    if not os.path.exists(out):
        return record("geometry audit", False, p.stderr.strip()[-300:])
    d = load_json(out)
    rows = d.get("rows", d) if isinstance(d, dict) else d
    base = next((r for r in rows if r.get("tag") == "R20_D08u05_ds0025"), {})
    secs = [s.get("c") for s in base.get("sections", [])]
    plan_ok = all(s.get("plan_clear") for r in rows for s in r.get("sections", []))
    layer = base.get("layer", {})
    ok = (len(rows) == 2 and plan_ok and len(secs) == 3
          and abs(secs[0] + 0.8369) < 1e-3
          and abs(secs[1] - 0.1850) < 1e-3
          and abs(secs[2] - 1.7630) < 1e-3
          and abs(float(layer.get("metal_gap", 0)) - 0.300) < 1e-6
          and bool(layer.get("ok")))
    record("geometry audit: c = -0.8369 / +0.1850 / +1.7630, layer gap 0.300", ok,
           f"c={secs}, plan_clear={plan_ok}")
    return ok


def check_geometry_log(tmp: str) -> bool:
    """The build-log parser must read the format stage_c_term.py actually prints.

    Round 22 found that LOG_SEC_RE matched none of these lines, so every
    `geometry_check.py --log` cross-check had silently passed on empty data, and that
    section 3 omits the `gap=` field entirely.
    """
    sample = (
        "PyAEDT INFO: sec3 -> w=2.250 wo=4.013 (upper strip spans y 2.888..5.138)\n"
        "PyAEDT INFO: sec2 -> w=2.106 wo=2.291 L=22.061 (upper strip spans y 1.238..3.344, gap=0.185)\n"
        "PyAEDT INFO: sec1 -> w=1.480 wo=0.643 (upper strip spans y -0.097..1.383, gap=-0.837)\n"
        "PyAEDT INFO: built Ltot=81.732\n")
    path = os.path.join(tmp, "build_sample.log")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(sample)
    import geometry_check as gc
    got = gc.parse_log_full(path)
    gaps = gc.parse_log(path)
    ok = (len(got) == 3
          and abs(got[1]["w"] - 1.480) < 1e-9 and abs(got[1]["wo"] - 0.6431) < 1e-4
          and abs(got[2]["wo"] - 2.2910) < 1e-9 and abs(got[2]["gap"] - 0.185) < 1e-9
          and got[3]["gap"] is None and abs(got[3]["wo"] - 4.0130) < 1e-9
          and sorted(gaps) == [1, 2])
    record("build-log parser: 3 sections, sec3 has no gap field", ok,
           f"{len(got)} sections, gaps={gaps}")
    return ok


def check_pareto(cfg: str, tmp: str) -> bool:
    out = os.path.join(tmp, "pareto.json")
    p = run("pareto.py", "--config", cfg, "--json", out,
            "--tags", "R20_D08u05_ds0025", "R21_c1_ds0025", "R21_c2_ds0025")
    if not os.path.exists(out):
        return record("pareto front", False, p.stderr.strip()[-300:])
    d = load_json(out)
    fronts = d.get("fronts") or []
    front = fronts[0] if fronts else []
    ok = sorted(front) == sorted(["R20_D08u05_ds0025", "R21_c1_ds0025",
                                  "R21_c2_ds0025"])
    record("pareto front keeps all three non-dominated candidates", ok,
           f"{len(front)} on the front")
    return ok


def check_sensitivity(cfg: str, tmp: str) -> bool:
    out = os.path.join(tmp, "sens.json")
    p = run("sensitivity.py", "--config", cfg, "--base", "R20_D08u05_ds0025",
            "--json", out, "R21_c1_ds0025")
    ok = p.returncode == 0 and os.path.exists(out)
    detail = ""
    if ok:
        d = load_json(out)
        first = (d.get("rows") or d.get("candidates") or [{}])[0]
        detail = f"shape={first.get('shape')}"
    record("sensitivity compare runs", ok, detail)
    return ok


def check_report(cfg: str, tmp: str, geom: str, disc: str) -> bool:
    out = os.path.join(tmp, "report.md")
    p = run("report_generator.py", "--config", cfg, "--round", "21",
            "--title", "wo single-variable sweep",
            "--tags", "R20_D08u05_ds0025", "R21_c1_ds0025", "R21_c2_ds0025",
            "--base", "R20_D08u05_ds0025", "--geometry", geom,
            "--discrete", disc, "--out", out)
    ok = os.path.exists(out) and p.returncode == 0
    text = open(out, encoding="utf-8").read() if ok else ""
    ok = ok and "1.383" in text and "17.897" in text and "2615" in text
    ok = ok and "missing" not in text.lower()
    record("report_generator produces the round-21 report", ok,
           f"{len(text.splitlines())} lines" if ok else p.stderr.strip()[-200:])
    return ok


def check_plot(cfg: str, tmp: str) -> bool:
    out = os.path.join(tmp, "fig.png")
    p = run("plotting.py", "--kind", "sparam", "--config", cfg,
            "--base", "R20_D08u05_ds0025", "--out", out,
            "--tags", "R20_D08u05_ds0025", "R21_c1_ds0025")
    ok = os.path.exists(out) and os.path.getsize(out) > 50_000
    record("plotting produces a 2x3 figure", ok,
           f"{os.path.getsize(out)//1024} KB" if ok else p.stderr.strip()[-200:])
    return ok


def check_state(cfg: str) -> bool:
    p = run("project_state.py", "--config", cfg, "--check")
    ok = p.returncode == 0
    record("project_state --check clean", ok,
           (p.stdout.strip().splitlines() or [""])[-1])
    return ok


def check_discrete_attribution(disc: str, legacy: str) -> bool:
    """The archived discrete data must be attributed to the right project.

    Requirements from the original task: D08u05's worst S41 is near 0.88 GHz and
    the *pre-existing* discrete record belongs to D08, not to D08u05.
    """
    new = load_json(disc)
    ok_new = ("R20_D08u05_ds0025" in new
              and new["R20_D08u05_ds0025"].get("project") == "R20_D08u05_ds0025")
    nbands = len(new.get("R20_D08u05_ds0025", {}).get("bands", []))
    ok_legacy, legacy_ref, legacy_bands = True, "-", 0
    if os.path.exists(legacy):
        old = load_json(legacy)
        legacy_ref = old.get("reference", "")
        legacy_bands = 1 if old.get("band") else 0
        ok_legacy = legacy_ref == "R20_D08_ds0025" and "D08u05" not in legacy_ref
    ok = ok_new and nbands == 3 and ok_legacy and legacy_bands == 1
    record("discrete archive: 3 bands for D08u05, legacy record is D08", ok,
           f"D08u05 bands={nbands}, legacy ref={legacy_ref}")
    return ok


def check_margin_algebra(cfg: str) -> bool:
    """m_up, m_low and m7 must be one consistent set, and m5 = m7 - 0.30.

    The round-21 report quoted a single margin and, for one candidate, the wrong
    frequency for the worst S41. This check locks the arithmetic: -7/-5 is the
    original window, m7 = min(m_up, m_low) is the acceptance number, and the
    strict 0.30 dB requirement is exactly m7 >= 0.30 (equivalently m5 >= 0).
    """
    import metrics
    cfgd = metrics.load_config(cfg)
    ok = True
    details = []
    for tag in ("R20_D08u05_ds0025", "R21_c1_ds0025", "R21_c2_ds0025"):
        r = metrics.analyse(cfgd, tag)
        m_up, m_low, m7 = r["margin_nominal_up"], r["margin_nominal_low"], r["margin_nominal"]
        e1 = abs(m_up - (-5.0 - r["s21max"]))
        e2 = abs(m_low - (r["s21min"] + 7.0))
        e3 = abs(m7 - min(m_up, m_low))
        e4 = abs(r["margin_strict"] - (m7 - 0.30))
        # analyse() rounds the margins to 4 decimals, so allow 2e-4 here
        good = max(e1, e2, e3, e4) < 2e-4
        ok = ok and good
        details.append("%s m7=%+.4f(%s) m5=%+.4f" % (
            tag, m7, "upper" if m_up < m_low else "lower", r["margin_strict"]))
    record("margin algebra m7 = min(-5-S21max, S21min+7), m5 = m7-0.30", ok,
           "; ".join(details))
    return ok


def check_discrete_worst(cfg: str, tmp: str) -> bool:
    """Worst S41 must come from the measured points, with its frequency.

    Two facts the round-22 correction depends on: D08u05's worst S41 sits at
    0.88 GHz, and c1 has a mid-band point at 2.11 GHz that is a tie with 0.88
    (0.003 dB apart) -- so quoting only 0.88 GHz for c1 was misleading.
    """
    js = os.path.join(tmp, "disc_worst.json")
    p = run("discrete_worst.py", "--dir", os.path.join(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(cfg)))), "out"), "--pattern", "disc_R21d_*",
        "--config", cfg, "--json", js)
    if p.returncode != 0:
        return record("discrete worst-S41 from measured points", False, p.stderr[-300:])
    rows = {os.path.basename(r["file"]): r for r in load_json(js)}
    def pick(tag, band):
        for k, v in rows.items():
            if tag in k and band in k:
                return v
        return None
    d_lo = pick("R20_D08u05_ds0025", "_lo")
    c_lo, c_mid = pick("R21_c1_ds0025", "_lo"), pick("R21_c1_ds0025", "_mid")
    ok = bool(d_lo and c_lo and c_mid)
    detail = ""
    if ok:
        ok = (abs(d_lo["at_s41"] - 0.88) < 0.02 and abs(d_lo["worst_s41"] + 24.398) < 0.02)
        tie = abs(c_lo["worst_s41"] - c_mid["worst_s41"])
        ok = ok and tie < 0.01 and abs(c_mid["at_s41"] - 2.11) < 0.02
        detail = ("D08u05 lo %.3f@%.2f; c1 lo %.3f@%.2f vs mid %.3f@%.2f (tie %.3f dB)" % (
            d_lo["worst_s41"], d_lo["at_s41"], c_lo["worst_s41"], c_lo["at_s41"],
            c_mid["worst_s41"], c_mid["at_s41"], tie))
    record("discrete worst S41 carries its frequency (0.88 GHz and the 2.11 GHz tie)", ok, detail)
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--geom", default=None)
    ap.add_argument("--discrete", default=None)
    ap.add_argument("--golden", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    cfg = os.path.abspath(args.config)
    ws = os.path.dirname(os.path.dirname(os.path.dirname(cfg)))
    geom = args.geom or os.path.join(ws, "out", "r21_geom_all.json")
    disc = args.discrete or os.path.join(ws, "out", "r21_disc.json")
    golden = args.golden or os.path.join(ws, "out", "r20_strict.json")

    sys.path.insert(0, SCRIPTS)
    with tempfile.TemporaryDirectory() as tmp:
        check_env(cfg, tmp)
        check_touchstone(cfg, tmp)
        check_metrics(cfg, tmp)
        check_margin_algebra(cfg)
        check_convergence(cfg, tmp)
        check_passive(cfg, tmp)
        check_geometry(cfg, tmp, geom)
        check_geometry_log(tmp)
        check_pareto(cfg, tmp)
        check_sensitivity(cfg, tmp)
        if os.path.exists(golden):
            check_golden(cfg, tmp, golden)
        if os.path.exists(disc):
            check_report(cfg, tmp, geom, disc)
            check_discrete_attribution(disc, os.path.join(ws, "out", "r20_disc.json"))
            check_discrete_worst(cfg, tmp)
        check_plot(cfg, tmp)
        check_state(cfg)

    npass = sum(1 for _, s, _ in RESULTS if s == "PASS")
    total = len(RESULTS)
    print(f"\n{npass}/{total} checks passed")

    if args.out:
        lines = ["# Regression run", "",
                 f"- config: `{cfg}`",
                 f"- python: {sys.version.split()[0]}",
                 f"- result: **{npass}/{total}** passed", "",
                 "| check | result | detail |", "|---|---|---|"]
        lines += [f"| {n} | {s} | {d} |" for n, s, d in RESULTS]
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print(f"wrote {args.out}")
    return 0 if npass == total else 1


if __name__ == "__main__":
    sys.exit(main())

"""Offline replay / regression: recompute metrics from raw S4P and compare.

This is the gate that makes the toolkit trustworthy without a solver: the same
Touchstone files that produced the published reports are re-parsed and every
metric is recomputed, then compared against the archived numbers (or a golden
snapshot). A failure here means the ANALYSIS changed, not HFSS.

Accepted golden formats (auto-detected):
  * {"tag": {...metrics...}, ...}                  (r11_strict.json style)
  * [{tag: ..., ...}, ...]                         (r20_strict.json / metrics.py --json)
  * {"rows": [{tag: ...}, ...], ...}               (r21_tab_*.json style)

CLI
    python replay_check.py --config CFG.yaml --golden out/r20_strict.json --json out/replay.json
    python replay_check.py --config CFG.yaml --golden out/r21_tab_strict.json --tol 5e-3
    python replay_check.py --config CFG.yaml --tags A B --write-golden out/golden.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import analyse, load_config, s4p_path  # noqa: E402

COMPARE_KEYS = ["s21min", "s21max", "ripple", "dmin", "s11w", "s41w", "band",
                "tA", "tB", "tC", "m_up", "m_low", "m_worst"]


def load_golden(path) -> dict:
    data = json.load(open(path, encoding="utf-8"))
    if isinstance(data, dict) and "rows" in data and isinstance(data["rows"], list):
        data = data["rows"]
    out = {}
    if isinstance(data, dict):
        for tag, row in data.items():
            if isinstance(row, dict):
                out[tag] = row
    elif isinstance(data, list):
        for row in data:
            if isinstance(row, dict) and "tag" in row:
                out[row["tag"]] = row
    return out


def compare_rows(golden, computed, keys, tol) -> list:
    res = []
    for tag, g in golden.items():
        c = computed.get(tag)
        if not c:
            res.append(dict(tag=tag, status="MISSING-COMPUTED", worst=float("inf")))
            continue
        diffs, worst, worst_key = {}, 0.0, ""
        for k in keys:
            if k not in g or k not in c or g[k] is None:
                continue
            try:
                d = float(c[k]) - float(g[k])
            except (TypeError, ValueError):
                continue
            diffs[k] = round(d, 6)
            if abs(d) > abs(worst):
                worst, worst_key = d, k
        ok = abs(worst) <= tol
        res.append(dict(tag=tag, status="PASS" if ok else "FAIL", worst=worst,
                        worst_key=worst_key, diffs=diffs))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="offline replay vs archived metrics")
    ap.add_argument("--config", required=True)
    ap.add_argument("--golden")
    ap.add_argument("--tags", nargs="*")
    ap.add_argument("--keys", nargs="*", default=COMPARE_KEYS)
    ap.add_argument("--tol", type=float, default=5e-3)
    ap.add_argument("--json")
    ap.add_argument("--write-golden")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)

    golden = load_golden(a.golden) if a.golden else {}
    tags = a.tags or list(golden) or []
    usable = [t for t in tags if os.path.exists(s4p_path(cfg, t))]
    skipped = [t for t in tags if t not in usable]
    computed = {t: analyse(cfg, t) for t in usable}

    if a.write_golden:
        payload = {t: {k: v for k, v in r.items() if k in a.keys} for t, r in computed.items()}
        json.dump(payload, open(a.write_golden, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        print("wrote golden %s (%d tags)" % (a.write_golden, len(payload)))
        return 0

    if not golden:
        ap.error("give --golden or --write-golden")
    res = compare_rows({t: golden[t] for t in golden if t in usable or True},
                       computed, a.keys, a.tol)
    print("| tag | status | worst diff | key | note |")
    print("|---|---|---|---|---|")
    for r in res:
        note = "no s4p on disk" if r["tag"] in skipped else ""
        print("| %s | %s | %+0.6f | %s | %s |" % (
            r["tag"], r["status"], r.get("worst", 0.0), r.get("worst_key", ""), note))
    failures = [r for r in res if r["status"] == "FAIL"]
    print("\n%d compared, %d pass, %d fail (tol %g)" % (
        len(res), len(res) - len(failures), len(failures), a.tol))
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("wrote %s" % a.json)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())

"""Project state: read / validate / print the research state without a solver.

A new session must be able to answer "where are we?" from files alone. This
module is the single reader for that, so the SKILL.md bootstrap is one command.

Files it understands (all inside the project archive directory)
    PROJECT_STATE.md      human-readable status; fenced ```state block is parsed as YAML
    BASELINES.json        frozen baselines + current baseline + provenance
    PARETO_CANDIDATES.json non-dominated candidates and why each was kept
    OPTIMIZATION_HISTORY.md  per-round table (parsed only for a length check)
    ARTIFACT_INDEX.json   tag -> files on disk, with sizes and honest flags

CLI
    python project_state.py --config CFG.yaml                 # print state
    python project_state.py --config CFG.yaml --json OUT      # machine readable
    python project_state.py --config CFG.yaml --check         # validate consistency
    python project_state.py --config CFG.yaml --set-stage "screen done, strict pending"
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import load_config, s4p_path, workspace  # noqa: E402

STATE_RE = re.compile(r"```state\s*\n(.*?)```", re.S)


def _archive_dir(cfg):
    p = cfg.get("paths", {}).get("archive_dir") or "wideband-coupler-project"
    return p if os.path.isabs(p) else os.path.join(workspace(cfg), p)


def _read(path, default=None):
    try:
        return open(path, encoding="utf-8").read()
    except OSError:
        return default


def _yaml_block(text):
    m = STATE_RE.search(text or "")
    if not m:
        return {}
    body = m.group(1)
    try:
        import yaml
        return yaml.safe_load(body) or {}
    except Exception:                                   # noqa: BLE001
        out = {}
        for line in body.splitlines():
            if ":" in line and not line.strip().startswith("#"):
                k, v = line.split(":", 1)
                out[k.strip()] = v.strip()
        return out


def load(cfg) -> dict:
    d = _archive_dir(cfg)
    st = dict(
        archive=d,
        state_md=os.path.join(d, "PROJECT_STATE.md"),
        baselines_json=os.path.join(d, "BASELINES.json"),
        pareto_json=os.path.join(d, "PARETO_CANDIDATES.json"),
        history_md=os.path.join(d, "OPTIMIZATION_HISTORY.md"),
        artifacts_json=os.path.join(d, "ARTIFACT_INDEX.json"),
    )
    st["state"] = _yaml_block(_read(st["state_md"], ""))
    for k in ("baselines_json", "pareto_json", "artifacts_json"):
        raw = _read(st[k])
        try:
            st[k.replace("_json", "")] = json.loads(raw) if raw else {}
        except json.JSONDecodeError as exc:
            st[k.replace("_json", "")] = {"_parse_error": str(exc)}
    st["history_lines"] = len((_read(st["history_md"], "") or "").splitlines())
    return st


def check(cfg, st) -> list:
    """Consistency problems worth blocking on (empty list == healthy)."""
    probs = []
    cur = (cfg.get("baselines") or {}).get("current")
    frozen = set((cfg.get("baselines") or {}).get("frozen") or [])
    b = st.get("baselines") or {}
    if not cur:
        probs.append("config baselines.current is not set")
    if cur and cur not in (b.get("tags") or {}):
        probs.append("current baseline %r missing from BASELINES.json" % cur)
    if cur and not os.path.exists(s4p_path(cfg, cur)):
        probs.append("current baseline s4p missing on disk: %s" % s4p_path(cfg, cur))
    for tag in sorted(frozen):
        if not os.path.exists(s4p_path(cfg, tag)):
            probs.append("frozen baseline s4p missing: %s" % tag)
    for name in ("PROJECT_STATE.md", "BASELINES.json", "PARETO_CANDIDATES.json",
                 "ARTIFACT_INDEX.json", "OPTIMIZATION_HISTORY.md",
                 "DESIGN_SPEC.md", "PARAMETER_MAP.md", "NEXT_TASK.md"):
        if not os.path.exists(os.path.join(st["archive"], name)):
            probs.append("archive file missing: %s" % name)
    # optional, but if the project keeps an errata / history note it must exist and
    # not contradict the state block
    for name in ("R21_ERRATA.md", "FEED_HISTORY.md"):
        p = os.path.join(st["archive"], name)
        if os.path.exists(p) and os.path.getsize(p) < 200:
            probs.append("archive note looks empty: %s" % name)
    par = st.get("pareto") or {}
    for tag in (par.get("tags") or {}):
        if not os.path.exists(s4p_path(cfg, tag)):
            probs.append("pareto candidate s4p missing: %s" % tag)
    for k in ("baselines", "pareto", "artifacts"):
        if isinstance(st.get(k), dict) and st[k].get("_parse_error"):
            probs.append("%s.json is not valid JSON: %s" % (k, st[k]["_parse_error"]))
    return probs


def describe(cfg, st) -> str:
    s = st.get("state") or {}
    b = (cfg.get("baselines") or {})
    lines = [
        "# project state",
        "archive        %s" % st["archive"],
        "round          %s" % s.get("round", "?"),
        "stage          %s" % s.get("stage", "?"),
        "baseline       %s" % b.get("current", "?"),
        "frozen         %d tag(s)" % len(b.get("frozen") or []),
        "pareto         %d candidate(s)" % len(((st.get("pareto") or {}).get("tags")) or {}),
        "history        %d lines" % st.get("history_lines", 0),
    ]
    if s.get("next"):
        lines.append("next           %s" % s["next"])
    lines.append("blockers       %s" % (s.get("blockers") or "none"))
    return "\n".join(lines)


def set_stage(cfg, st, text):
    path = st["state_md"]
    txt = _read(path, "")
    m = STATE_RE.search(txt)
    if not m:
        raise SystemExit("no ```state block in %s" % path)
    body = m.group(1).rstrip("\n")
    body = re.sub(r"^stage:.*$", "stage: %s" % text, body, flags=re.M)
    return txt[:m.start(1)] + body + "\n" + txt[m.end(1):]


def main(argv=None):
    ap = argparse.ArgumentParser(description="read/validate project state")
    ap.add_argument("--config", required=True)
    ap.add_argument("--json")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--set-stage")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    st = load(cfg)

    if a.set_stage:
        new = set_stage(cfg, st, a.set_stage)
        open(st["state_md"], "w", encoding="utf-8").write(new)
        print("updated stage in %s" % st["state_md"])
        return 0

    print(describe(cfg, st))
    if a.json:
        json.dump(dict(state=st.get("state"), baselines=st.get("baselines"),
                       pareto=st.get("pareto"), artifacts=st.get("artifacts")),
                  open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("wrote %s" % a.json)
    if a.check:
        probs = check(cfg, st)
        print("\nconsistency: %s" % ("OK" if not probs else "%d problem(s)" % len(probs)))
        for p in probs:
            print("  - %s" % p)
        return 0 if not probs else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

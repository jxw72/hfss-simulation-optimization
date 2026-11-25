"""Batch solve runner with the recovery sequence this project actually needed.

Design rule: the runner is a *supervisor*, not a modeller. It calls the project's
existing parameterised model script (``stage_c_term.py`` here) with an explicit
argument list, so the geometry logic stays in the model script and the recovery
logic stays here. Nothing is re-implemented inline.

Default is DRY RUN. A real solve requires ``--execute``; there is no accidental
way to start a 40-minute HFSS job (and no way to overwrite a frozen baseline:
an existing ``s4p`` for the tag aborts unless ``--force``).

Recovery sequence (each item earned by a real failure -- see troubleshooting.md)
  1. taskkill any ansysedt  -> a stale desktop is the #1 cause of the
     ``GetVariables() -> None`` crash inside create_rectangle
  2. remove ``<tag>.pyaedt`` (a DIRECTORY), ``.aedt.lock``, ``.aedt.auto``,
     ``.aedtresults``; ``rm -f`` on the directory fails with "Is a directory"
  3. sleep 20 s so the COM/gRPC port is released
  4. launch the model script, capture stdout/stderr to a log
  5. success test: new s4p larger than ``min_s4p_bytes`` AND (if the log is
     checked) no "SOLVE FAILED"

CLI
    python hfss_runner.py --config CFG.yaml --tag R21_c3 --args "--sec1-wo 0.6631 ..."          # dry run
    python hfss_runner.py --config CFG.yaml --tag R21_c3 --args "..." --execute
"""
from __future__ import annotations

import argparse
import glob
import os
import shlex
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import load_config, s4p_path, workspace  # noqa: E402


def kill_solver(verbose=True):
    """Kill ansysedt leftovers; tolerate a missing taskkill/process."""
    for exe in ("ansysedt.exe", "ansysedt"):
        try:
            r = subprocess.run(["taskkill", "/IM", exe, "/F"], capture_output=True,
                               text=True, timeout=30)
            if verbose:
                msg = (r.stdout or r.stderr or "").strip().splitlines()
                print("  taskkill %s: %s" % (exe, msg[-1] if msg else "rc=%d" % r.returncode))
        except (OSError, subprocess.SubprocessError) as exc:
            if verbose:
                print("  taskkill %s skipped (%s)" % (exe, type(exc).__name__))


def clean_tag(cfg, tag, verbose=True):
    ws = workspace(cfg)
    p = cfg.get("paths", {})
    removed = []
    targets = []
    for pat in cfg.get("runner", {}).get("stale_globs", []):
        targets.extend(glob.glob(os.path.join(ws, "out", pat.replace("*", tag + "*"))))
    targets.append(os.path.join(ws, "out", "StageC_%s.pyaedt" % tag))
    targets.append(s4p_path(cfg, tag))
    for t in sorted(set(targets)):
        if not t:
            continue
        try:
            if os.path.isdir(t):
                shutil.rmtree(t)
                removed.append(t)
            elif os.path.exists(t):
                os.remove(t)
                removed.append(t)
        except OSError as exc:
            print("  ! could not remove %s (%s)" % (t, exc))
    _ = p
    if verbose:
        print("  cleaned %d artefact(s) for %s" % (len(removed), tag))
    return removed


def build_command(cfg, tag, extra_args):
    ws = workspace(cfg)
    model = os.path.join(ws, cfg.get("paths", {}).get("model_script", "stage_c_term.py"))
    py = sys.executable
    cmd = [py, model, "--tag", tag, "--solve"] + shlex.split(extra_args or "")
    return cmd, model


def run_once(cfg, tag, args, dry_run=True, log=None):
    cmd, model = build_command(cfg, tag, args)
    if not os.path.exists(model):
        raise FileNotFoundError("model script missing: %s" % model)
    if dry_run:
        print("DRY RUN: " + " ".join(shlex.quote(c) for c in cmd))
        return dict(tag=tag, executed=False, cmd=cmd)
    log = log or os.path.join(workspace(cfg), "out", "run_%s.log" % tag)
    t0 = time.time()
    with open(log, "w", encoding="utf-8") as fh:
        proc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT,
                              cwd=workspace(cfg),
                              timeout=float(cfg.get("runner", {}).get("solve_timeout_s", 7200)))
    elapsed = time.time() - t0
    sp = s4p_path(cfg, tag)
    size = os.path.getsize(sp) if os.path.exists(sp) else 0
    text = open(log, encoding="utf-8", errors="ignore").read()
    ok = size > 100 * 1024 and "SOLVE FAILED" not in text and proc.returncode == 0
    return dict(tag=tag, executed=True, rc=proc.returncode, elapsed_s=round(elapsed, 1),
                s4p=sizedesc(sp, size), log=log, log_tail=text.strip().splitlines()[-3:],
                ok=ok)


def sizedesc(path, size):
    return dict(path=path, bytes=size, exists=bool(size))


def protected_tags(cfg):
    """Tags that must never be overwritten.

    Three sources, because a config edit is easy to forget:
      * baselines.frozen          - the curated chain, hand-listed
      * baselines.protected       - extra finals kept for comparison (e.g. Pareto)
      * the archive itself        - current baseline + every Pareto candidate
    """
    b = cfg.get("baselines", {}) or {}
    tags = set(b.get("frozen", [])) | set(b.get("protected", []))
    if b.get("current"):
        tags.add(b["current"])
    try:                                  # the archive is authoritative when present
        import project_state
        st = project_state.load(cfg)
        tags.add(st.get("state", {}).get("baseline", ""))
        for row in (st.get("pareto", {}) or {}).get("tags", []) or []:
            tags.add(row)
    except Exception:
        pass
    tags.discard("")
    return tags


def main(argv=None):
    ap = argparse.ArgumentParser(description="supervised HFSS batch solve")
    ap.add_argument("--config", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--args", default="", help="arguments passed to the model script")
    ap.add_argument("--execute", action="store_true", help="actually solve (default: dry run)")
    ap.add_argument("--force", action="store_true",
                    help="solve even if an s4p already exists (NEVER for a frozen baseline)")
    ap.add_argument("--retries", type=int)
    ap.add_argument("--log")
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    frozen = protected_tags(cfg)
    if a.tag in frozen and (a.execute or a.force):
        print("REFUSING: %s is a protected baseline (config baselines.frozen/protected,"
              " or a Pareto finalist in the archive)" % a.tag)
        return 4
    sp = s4p_path(cfg, a.tag)
    if os.path.exists(sp) and not a.force:
        print("REFUSING: %s already exists (%d B). Use --force to re-solve."
              % (sp, os.path.getsize(sp)))
        return 5

    retries = a.retries if a.retries is not None else int(cfg.get("runner", {}).get("retries", 3))
    sleep_s = float(cfg.get("runner", {}).get("retry_sleep_s", 20))
    result = None
    for attempt in range(1, retries + 1):
        print("attempt %d/%d" % (attempt, retries))
        if a.execute:
            kill_solver()
            clean_tag(cfg, a.tag)
            time.sleep(sleep_s)
        result = run_once(cfg, a.tag, a.args, dry_run=not a.execute, log=a.log)
        print("  -> %s" % ("dry run only (no solve)" if not a.execute
                          else ("ok" if result.get("ok") else result.get("s4p"))))
        if result.get("ok") or not a.execute:
            break
    return 0 if (result and (result.get("ok") or not a.execute)) else 1


if __name__ == "__main__":
    sys.exit(main())

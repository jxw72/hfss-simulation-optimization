# Changelog

## v1.0 — 2026-11-25

First release, built from 21 real optimisation rounds and the round-20/21
archive. Everything below was executed against real data in this workspace.

### Added — scripts (14)

| script | function | state |
|---|---|---|
| `ts_reader.py` | Touchstone reader, 1..N ports, MA/RI/DB, unit handling, passivity/reciprocity | tested on 60+ files |
| `metrics.py` | config-driven metrics: ripple, Dmin, S11w, S41w, band, A/B/C, margins, probes, extremes+frequencies | reproduces rounds 13–21 |
| `convergence_check.py` | `.profile` parsing, 5 verdicts, consecutive-convergence rule | 22/23/23 passes reproduced |
| `geometry_check.py` | `c = wo − w`, overlap vs gap, layer metal gap, log cross-check | audit of 9 rows clean |
| `check_s4p.py` | passivity (σ_max) and reciprocity per file | σ_max 0.999892 reproduced |
| `pareto.py` | Pareto fronts with per-objective tolerances | 3 candidates on the front |
| `sensitivity.py` | shift/tilt/residual decomposition, extreme tracking, complementarity | round-21 c1 vs base |
| `plotting.py` | 2×3 S-parameter figure, convergence, Pareto | 237 KB PNG verified visually |
| `report_generator.py` | 10-section round report from disk data | 93-line report, 0 missing inputs |
| `replay_check.py` | compare a recomputation against a stored table | 6/6 rows to 6e−8 |
| `project_state.py` | read/validate/update the project archive | `--check` clean |
| `env_check.py` | python/module/AEDT/license capability probe, offline vs solver mode | solver mode detected |
| `hfss_runner.py` | guarded solve: frozen-tag refusal, recovery sequence, success criteria | dry run only (no solve in this pass) |
| `discrete_check.py` | fixed-frequency Discrete sweep against an interpolating S4P (lazy PyAEDT import, so `--help` works offline) | ported, `--help` verified; not re-executed in this pass |

### Added — knowledge base

* `references/lessons-learned.md` — L1–L18 plus anti-lessons, each tagged
  `[verified]`, `[observed]` or `[hypothesis]`, with the numbers that produced it.
* `references/troubleshooting.md` — 11 failures: PyAEDT `GetVariables → None`,
  `_get_target_processes` AccessDenied, three kinds of `SOLVE FAILED`, escaped
  `.profile` text, index-order mismatch, two causes of NaN bandwidth, the
  `pyaedt` rename, `CreateFileMapping` collisions, results-disk blowup, report/
  JSON divergence.
* `references/convergence.md`, `geometry-audit.md`, `sparameter-analysis.md`,
  `optimization-strategy.md`, `manufacturing-tolerance.md`, `hfss-workflow.md`.

### Added — project archive

* `PROJECT_STATE.md`, `DESIGN_SPEC.md`, `PARAMETER_MAP.md`,
  `OPTIMIZATION_HISTORY.md`, `NEXT_TASK.md`, `BASELINES.json` (16 tags),
  `PARETO_CANDIDATES.json` (3), `ARTIFACT_INDEX.json`, `mk_archive.py`.

### Fixed during construction (kept here because they are real traps)

1. Bandwidth NaN — the edge search must run on the full sweep, not inside the
   0.8–2.5 GHz window (the low edge is at 0.34 GHz).
2. Two-sided margin NaN — never slice the frequency array with a dB window
   (`f >= -7`); compute the margin from the window's min/max instead.
3. `.profile` regex — the value follows an escaped quote and a comma, so a
   `[^,]*` pattern matches nothing and silently degrades to counting "Pass"
   strings (46/48 fake passes).
4. `metrics.delta()` returns bare keys, not `d_`-prefixed ones.
5. `pareto.fronts()` takes a row list; `DEFAULT_OBJECTIVES` must be imported
   alongside.
6. `env_check` — `pyaedt` is gone; probe `ansys.aedt.core` too, and treat a
   solver as available when the import works and the AEDT install exists, even
   with no license environment variable (local license manager).

### Known limitations

* No HFSS solve was started for this release (per the task), so the solver path
  is verified only as far as dry-run + argument construction + recovery logic.
* Discrete verification here reuses the adaptive mesh; independent-mesh
  re-verification is available via `run_r21d.sh` but takes ~1h48m for 9 bands.
* Robustness/corner study remains undone for every candidate.

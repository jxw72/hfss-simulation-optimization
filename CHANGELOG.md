# Changelog

## v1.2 — 2026-11-27

Round-22 field fixes. Both were found by running the gates on fresh data, and both
would have produced a *silently wrong* batch rather than an error.

* **`geometry_check.py`** — `LOG_SEC_RE` matched none of the lines `stage_c_term.py`
  actually prints (`sec2 -> w=2.106 wo=2.291 L=22.061 (... gap=0.185)`), so every
  `--log` cross-check had been passing on an empty parse. Regex rewritten; new
  `parse_log_full()` returns `{sec: {w, wo, gap}}`; `gap` is optional because
  section 3 prints no `gap=` field. Suite is now **16/16**.
* **`tests/run_regression.py`** — new `check_geometry_log` built from a literal
  sample of the real build line, asserting three sections, the values, and the
  missing-gap case.
* **`references/lessons-learned.md`** — L24 (a parser that matches nothing looks
  like a pass; assert the count) and L25 (`Ltot` right does not mean the geometry
  is right; `wo` does not enter the length, so a length guard cannot catch a wrong
  `wo` — assert the three `sec N -> w=... wo=...` lines instead).

## v1.1 — 2026-11-26

Round-22 corrections. The round-21 report had a bookkeeping defect: one margin
column with no statement of which side binds, and a worst-S41 frequency that was
right for the baseline but wrong for one candidate. Fixed in code, tests and docs
so the next round cannot repeat it. Details: `wideband-coupler-project/R21_ERRATA.md`.

* **`metrics.py`** — table now prints `m_up`, `m_low`, `m7`, `m5` and a `binding`
  column, plus the legend `m7 ≥ 0.30 ⇔ S21 ⊂ [−6.70,−5.30] ⇔ m5 = m7 − 0.30 ≥ 0`.
  `margin_strict` documented as `min(−5.30 − S21max, S21min + 6.70)`; the reference
  doc had `−6.70` on the upper bound (typo, fixed here).
* **`discrete_worst.py`** — new. Worst S41/S11 taken as the **largest dB among the
  measured points**, with the frequency, plus geometry attribution: it interpolates
  every candidate's S4P at the same 11 points and reports the fit gap, so a
  copy-paste slip between c1/c2/D08u05 records is caught instead of published.
* **`tests/run_regression.py`** — two new checks: margin algebra (`m7 = min(m_up,
  m_low)`, `m5 = m7 − 0.30`) and discrete worst-with-frequency including the
  `R21_c1` 0.88/2.11 GHz tie. Suite is **15/15** (16/16 from v1.2).
* **`references/sparameter-analysis.md`** — two-sided margin section with the
  full 16-row recomputed table, and the "measured points are the evidence" rule.
* **`references/lessons-learned.md`** — L13 tightened (the 0.30 shift is exact,
  never subtract twice); new L19 (a worst point can be a tie), L20 (`wo1` up is
  *less* overlap, not more coupling), L21 (screen-to-strict gain is not
  transferable, up to 0.168 dB), L22 (pay a length change back where it does not
  confound the answer), L23 (`feed_w` had never been swept — 112 occurrences, all
  1.60 mm).
* **`references/convergence.md`** — why a Discrete re-check at the strict grid
  nodes is meaningful (interpolating vs discrete sweep) and why it still is not a
  mesh test; plus the `export_touchstone` → `get_solution_data` fallback evidence.
* **`SKILL.md`** — rules 6–7 and gate 8 now carry the margin definition and the
  discrete-worst rule; script map has 15 entries.
* **`VERIFICATION.md`** — the new rows for v1.1 checks.

## v1.0 — 2026-11-25

First release, built from 21 real optimisation rounds and the round-20/21
archive. Everything below was executed against real data in this workspace.

### Added — scripts (15)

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

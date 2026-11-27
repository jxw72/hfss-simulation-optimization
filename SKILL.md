---
name: hfss-simulation-optimization
description: HFSS 微波器件仿真与优化技能包：环境自检、参数化建模审计、分级求解（初筛 0.005 / 严档 0.0025）、收敛历史判定、S 参数指标与余量计算、Discrete 局部复核、灵敏度与 Pareto 筛选、论文级绘图、自动报告、项目状态恢复与离线回放。用于「新建/优化 HFSS 耦合器、功分器、滤波器等无源器件」「对现有 AEDT 工程做参数扫描」「用 S4P 离线复算指标或复核历史结论」「接手之前的 HFSS 优化项目」。Also for creating or auditing HFSS/AEDT models, sweeps, convergence checks, Touchstone post-processing and design reports.
---

# HFSS simulation & optimization (packaged from 21 real rounds)

This skill turns a task like "optimize this coupled-line coupler" into a
repeatable sequence with hard gates, using scripts that have been run against
real solver output. It is not a tutorial collection: every rule below exists
because something failed without it.

## 0. Two entry modes — decide this first

| mode | needs | what works | start here |
|---|---|---|---|
| **offline** | S4P + logs/JSON only | every metric, plot, report, convergence audit, geometry audit, replay regression | `scripts/metrics.py`, nothing else |
| **solver** | AEDT + PyAEDT (`ansys.aedt.core`) + license | the above plus new solves and Discrete re-checks | `scripts/env_check.py`, then `scripts/hfss_runner.py` |

`python <skill>/scripts/env_check.py [--json out/env.json]` prints which mode
you are in (it takes **no** `--config`). It checks `pyaedt` **and**
`ansys.aedt.core` because PyAEDT was renamed: an install that only provides
`ansys.aedt.core` is fine, and a bare `pyaedt` import test would wrongly report
"no solver".

**Working directory convention for every command in this file:** run from the
directory that contains both the skill folder and the project archive (for this
workspace: the HFSS root). Paths below are therefore written either
`hfss-simulation-optimization/scripts/...` or `<skill>/scripts/...`; convert
`<cfg>` to the real archive path, e.g.
`wideband-coupler-project/config/coupler_r20.yaml`.

## 1. Bootstrap a session (never start from a blank page)

```bash
python <skill>/scripts/project_state.py --config <project>/config/<cfg>.yaml --check
```

It prints round / stage / baseline / blockers and validates that the archive
still matches the S4P files on disk. Then read, in this order, from the project
archive (`wideband-coupler-project/` in this workspace — the same directory that
holds `config/`, `BASELINES.json` and the docs):
`PROJECT_STATE.md` → `DESIGN_SPEC.md` → `PARAMETER_MAP.md` →
`OPTIMIZATION_HISTORY.md` → `NEXT_TASK.md`. Only then propose work.

Two optional notes repay a look when they exist: `R21_ERRATA.md` (a worked
example of correcting a published evaluation — margin definition, extremum
frequency tie, discrete-data attribution) and `FEED_HISTORY.md` (what the feed
line actually did across rounds; it is the file that stops you re-solving a
bracket that was already closed).

If `--check` fails, fix the archive *before* touching geometry. A stale baseline
pointer is how a round silently optimizes the wrong structure.

## 2. Hard rules (violating these invalidates a round)

1. **Frozen baselines are read-only.** `BASELINES.json` lists them, and so do
   `baselines.frozen` / `baselines.protected` in the config (Pareto finalists
   that are not part of the chain go in `protected`). `hfss_runner.py` refuses
   all of them plus the archive's current baseline (`exit 4`), and every new
   candidate gets its own tag.
2. **Never compare across grades.** Screen (MaxDeltaS 0.005) decides *what to
   solve next*; strict (0.0025) decides *what is true*. Two rounds were wasted
   on cross-grade deltas (rounds 16 and 19: Dmin gain shrank 6×).
3. **A single final DeltaS below target is not convergence.** Require
   `MinConvergedPasses` consecutive passes under the limit, and check that the
   run did not stop on MaximumPasses (`scripts/convergence_check.py`).
4. **Re-search the extremum for every candidate.** The worst point moves with
   geometry; a delta taken at the old `f_worst` is a number about nothing.
5. **D = S21 − S41 at the same frequency, then take the minimum.** Mixing
   minima from different frequencies overstates directivity.
6. **Coupling margin is two-sided and must be shown both ways.** With the
   original window W = [−7, −5] dB:
   `m_up = −5 − S21max`, `m_low = S21min + 7`, `m7 = min(m_up, m_low)`.
   Acceptance `m7 ≥ 0.30` ⇔ `S21 ⊂ [−6.70, −5.30]` ⇔ `m5 = m7 − 0.30 ≥ 0`.
   Report `m_up`, `m_low` and which side binds — never a single number, and
   never subtract 0.30 twice (`metrics.py` prints all three columns).
7. **For a discrete sweep, worst = largest dB among the measured points, with
   its frequency** (`discrete_worst.py`). Interpolate first only for the
   311-point adaptive sweep. A peak between two discrete points is not resolved
   and must not be quoted as a value.
8. **Discrete-vs-interpolating on the same mesh is interpolation error only.**
   It does not prove mesh independence. Say which one you measured.
9. **No invented numbers.** If a metric was not computed from an S4P, it does
   not go in the report. Report the gap, not a plausible value.
10. **Keep the whole Pareto set.** "Met 6 of 7 targets" is not an optimization
    criterion and neither is an undisclosed weighted sum.

## 3. Standard round (10 gates)

| # | gate | command / check | must hold |
|---|---|---|---|
| 1 | confirm baseline | `project_state.py --check`, compare `baselines.current` with the task book | same tag, same grade |
| 2 | confirm port map & definitions | `DESIGN_SPEC.md` §2–3 | S21 = coupled, S41 = isolated, window & band rule unchanged |
| 3 | geometry audit | `geometry_check.py --config <cfg> --geom <geom.json>`; `r22_geom.py`-style log check | `c = wo − w` per section, plan-view clear, layer metal gap 0.300; the build log must yield **3** sections with the intended `wo` (length alone cannot catch a wrong `wo`) |
| 4 | candidate generation | one variable per candidate, physically motivated | no blind grid |
| 5 | screen solve | `hfss_runner.py --execute` (dry run first) | s4p > 100 KB, no `SOLVE FAILED` |
| 6 | convergence | `convergence_check.py --config <cfg> <tags>` | ≥3 consecutive, not max-passes |
| 7 | metrics | `metrics.py --config <cfg> --json <out> <tags>` | window/probes/band from config |
| 8 | extremum re-search | `metrics.py` f(Dmin)/f(S11w)/f(S41w); `discrete_worst.py` for measured points | worst value **and** its frequency recorded even if it moved; ties named |
| 9 | strict + discrete | strict for finalists; 3 bands × 11 points for the baseline and finalists | discrete Δ printed, method declared |
| 10 | compare, report, update state | `pareto.py`, `plotting.py`, `report_generator.py`, then PROJECT_STATE / BASELINES / HISTORY | deltas vs the *strict* baseline |

Stop-conditions belong to the round's task book, not to the skill. The skill
only enforces that the gates were actually executed.

## 4. Script map

| script | does | key CLI |
|---|---|---|
| `env_check.py` | mode detection, versions, AEDT installs | `--json --strict` (no `--config`) |
| `ts_reader.py` | any Touchstone 1..N ports, MA/RI/DB, units | `FILES... --json` |
| `metrics.py` | S-parameter metrics, margins, bandwidth, pass counts | `--config --base --json --md` |
| `convergence_check.py` | `.profile` → passes/last5/consec/verdict | `--config TAG... --json` |
| `geometry_check.py` | `c = wo − w`, overlap vs gap, layer clearance, log agreement | `--config --geom GEOM.json [--tags ...]` / `--config --sections W:WO` |
| `sensitivity.py` | shift/tilt/ripple decomposition between a candidate and its base | `--config --base TAG...` |
| `pareto.py` | tolerance-aware non-dominated fronts | `--config --tags ...` |
| `plotting.py` | 2×3 S-parameter sheet, convergence, Pareto | `--kind ... --out` |
| `report_generator.py` | the round report, every number from data | `--round --tags --base --out` |
| `project_state.py` | read/validate patch the archive | `--check --set-stage` |
| `hfss_runner.py` | supervised solve + recovery, dry run by default | `--tag --args ... --execute` |
| `check_s4p.py` | passivity (σ_max) and reciprocity per file | `--config --tags ... --json` |
| `replay_check.py` | regression: recompute vs archived numbers | `--golden FILE --tol` |
| `discrete_check.py` | Discrete sweep vs interpolating S4P (needs AEDT) | `--src --work --start --stop --num --tag --reference` |
| `discrete_worst.py` | worst S41/S11 **from measured points**, with frequency, plus which geometry a record came from | `--dir out --pattern "disc_*" --config CFG [--attribute TAG...]` |

Every script is standalone (`python scripts/x.py --help`), imports only the
sibling modules, and needs numpy (+ matplotlib for plots, PyYAML for configs).

## 5. Configuration over code

All project specifics live in a YAML file (see
`templates/project_config.yaml` and the live example
`wideband-coupler-project/config/coupler_r20.yaml`): paths, port map, metric
windows, A/B/C definitions, band rule, margins, targets, grades, process
limits, baselines. Change the config when the device or the target changes;
change code only when the *algorithm* changes.

## 6. References

`references/hfss-workflow.md` (end-to-end, with the recovery sequences),
`geometry-audit.md` (`wo` trap, overlap vs short), `convergence.md` (three
different kinds of "converged"), `sparameter-analysis.md` (Touchstone pitfalls,
metric algorithms), `optimization-strategy.md` (when a round is worth running),
`manufacturing-tolerance.md` (what "nominal pass" means at 0.03–0.15 dB),
`lessons-learned.md` (18 verified lessons with evidence and counter-examples),
`troubleshooting.md` (real errors and what actually fixed them).

## 7. Proof it works

`tests/run_regression.py` re-derives the published strict numbers from the S4P
files (ripple/Dmin/S11/S41/band to ≤0.04 dB — the residual is the bandwidth
edge interpolation — and bit-for-bit against `r20_strict.json` via
`replay_check.py`, max |diff| 6e−8), re-parses convergence profiles, re-audits
geometry, and regenerates a report. Run it after any change:

```bash
python <skill>/tests/run_regression.py --config <project>/config/<cfg>.yaml
```

Expected: `13/13 checks passed` — metrics with `f_s41w = 0.88 GHz` on the
baseline, convergence `22/23/23` passes with `consec 3`, `CONVERGED`,
σ_max 0.999892, geometry `c = −0.8369 / +0.1850 / +1.7630` and layer gap
0.300 mm, three candidates on the Pareto front, `consistency: OK`.

## 8. Known limits

* Solver mode needs Windows + AEDT + license; nothing here can fake that.
* The bundled metrics implementation is validated for 4-port, 50 Ω, reciprocal
  passive devices with the documented port map. Other device classes need a new
  port map and a new band rule, not a new copy of the script.
* Discrete re-checks so far reuse the adaptive mesh (declared in every report).

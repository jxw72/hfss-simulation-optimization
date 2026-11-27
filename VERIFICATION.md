# Verified / not verified — v1.0

Everything in the "verified" tables was executed on 2026-11-25 against real
files in this workspace (`C:\Users\Lenovo\Documents\deepseek-harness\HFSS`).
Nothing in the "not verified" tables was executed, and the package does not
claim it was.

## Verified

| capability | command | evidence |
|---|---|---|
| Touchstone parsing (4-port, RI/MA/DB, units) | `scripts\ts_reader.py --json ...` | 60+ files; 311 points, 0.1–3.2 GHz, z0 = 50 |
| metric recomputation | `scripts\metrics.py --config ...` | reproduces the round-21 table: 1.383 / 1.333 / 1.348 dB ripple, 17.897 / 17.748 / 17.884 dB Dmin, 2615.3 / 2604.6 / 2597.6 MHz bandwidth |
| metric parity with legacy code | `scripts\replay_check.py --golden out\r20_strict.json` | 6/6 rows, max |diff| 6e−8 |
| `.profile` convergence parsing | `scripts\convergence_check.py` | 22 / 23 / 23 passes, last-five ΔS identical to `out/r21_conv_strict.json`, consec 3, verdict `CONVERGED` |
| convergence *rejection* logic | unit-style cases in `convergence_check.py` docstring | `LAST-PASS-ONLY` fires when only the final pass met ΔS (round-9 B7 case) |
| geometry audit | `scripts\geometry_check.py --geom out\r21_geom_all.json` | c = −0.8369 / +0.1850 / +1.7630, layer metal gap 0.3000 mm, all sections plan-clear |
| passivity / reciprocity | `scripts\check_s4p.py` | σ_max = 0.999892 @ 0.1 GHz; reciprocity 1.95e−10 / 3.82e−9 / 5.45e−11 |
| Pareto selection | `scripts\pareto.py --tags ...` | all three candidates on front rank 1 (mutually non-dominated) |
| sensitivity decomposition | `scripts\sensitivity.py --base ...` | c1 vs base: ΔS21 +0.124 / −0.032 dB at 1.80 / 0.80 GHz, shape "ripple", shift +0.050 |
| plotting | `scripts\plotting.py --kind sparam` | 237 KB 2×3 PNG, visually matched against `out/round21_strict.png` |
| report generation | `scripts\report_generator.py --round 21 ...` | 93-line report, 0 missing inputs, Δ rows identical to the hand-written report |
| project state / archive consistency | `scripts\project_state.py --check` | `consistency: OK`, 7 frozen tags present, 3 Pareto candidates, 5 archive files |
| baseline overwrite protection | `scripts\hfss_runner.py --tag R21_c2_ds0025 --execute` | `REFUSING: ... protected baseline`, **exit 4** — covers `frozen` + `protected` + the archive's current baseline and Pareto finalists |
| dry-run command building | `scripts\hfss_runner.py --tag T22_fw15 --args "--feed-w 1.50"` | prints the exact `stage_c_term.py` command, no AEDT started, exit 0 |
| environment probe | `scripts\env_check.py` | python 3.12.9, numpy 2.3.5, matplotlib 3.10.7, `ansys.aedt.core` 1.9.0, AEDT 2024 R2 found → solver mode |
| end-to-end offline demo | `examples\demo_offline.py` | prints the table and Pareto front, writes `demo_report.md` |
| the whole suite | `tests\run_regression.py` | **15/15 PASS** → `_out/regression.md` |
| margin algebra (v1.1) | `tests\run_regression.py` check 4 | `m7 = min(−5−S21max, S21min+7)` and `m5 = m7 − 0.30` to 2e−4 for three tags; binding side = lower for all three |
| discrete worst + attribution (v1.1) | `scripts\discrete_worst.py --dir out --pattern "disc_R21d_*"` | D08u05 lo −24.398 dB @ 0.88 GHz; c1 tie −24.437 @ 0.88 vs −24.440 @ 2.11; every record fits its own candidate best (fit gap 0.02–0.25 dB) |
| build-log parser (v1.2) | `tests
un_regression.py` check 5 | three sections parsed from the real `sec N -> w=... wo=...` line; sec3's missing `gap=` handled; `LOG_SEC_RE` previously matched nothing |
| skill registration | robocopy into `%USERPROFILE%\.dsh\skills\` | appears in the session skill catalog as `hfss-simulation-optimization` |
| historical-data attribution | `out\r20_disc.json` vs `out\r21_disc.json` | legacy discrete record has `reference = "R20_D08_ds0025"`, single band 2.08–2.18; D08u05 has its own 3-band record |

## Not verified (and labelled as such in the docs)

| item | why | what would verify it |
|---|---|---|
| `hfss_runner.py --execute` end-to-end | no HFSS solve was allowed in this task | one real solve of a throwaway tag (~10 min at screen grade) |
| `discrete_check.py` in this pass | same reason; it was executed 9× in round 21 before packaging, as `run_r21d.sh`/`run_r21p2.sh` | one band against an existing S4P (~4 min) |
| independent-mesh discrete verification | re-adapting each band costs ~12 min/band (1h48m for 9) | `run_r21d.sh <proj>` |
| robustness / corner analysis | never run for any candidate | ±0.02 mm corners at strict grade, ≥4 solves, ~2 h |
| model script for other device types | only the 3-section coupled-line model exists | a new parameterised model + new config |
| Linux / non-Windows behaviour | the recovery sequences are Windows-specific by design | untested elsewhere |

## Two honest caveats about the numbers

1. The 0.033 dB maximum deviation in the metrics check is entirely the bandwidth
   edge: the archived report quotes 2597.6 MHz, the recomputation gives
   2597.633 MHz. Metric values themselves match to < 1e−3 dB.
2. Bandwidth edges are interpolated crossings, so they are only as accurate as
   the 10 MHz sweep step. Report them to 0.1 MHz, never as integers in a
   comparison table where the difference is a few MHz.
| independent-mesh discrete (v1.3, round 22) | `run_r22d.sh` + `discrete_worst.py` | 4 bands re-adapted from a clean copy (no `.aedtresults`); worst S41 agreed with the interpolated sweep within 0.009 dB, Dmin within 0.007 dB, so the +0.101 dB Dmin gain is not a mesh artifact |
| `--only-sweep` guard (v1.3) | `scripts/discrete_check.py` | deletes the shipped interpolating sweep before adding the Discrete one, so `analyze_setup` cannot silently re-solve 311 points first |

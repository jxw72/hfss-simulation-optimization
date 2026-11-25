# hfss-simulation-optimization

A DeepSeek Harness **skill** plus a standalone Python toolkit for HFSS /
ANSYS Electronics Desktop microwave passive-device work: parameterised model
audit, graded solving, convergence adjudication, Touchstone post-processing,
discrete spot checks, sensitivity and Pareto selection, publication figures and
report generation.

It is not a "run this and get a coupler" script. It encodes the working
discipline of 21 optimisation rounds on a 3-section wideband coupled-line
directional coupler (0.8-2.5 GHz): which knobs paid, what each cost, when a
round was worth running, and how a plausible-looking result was falsified.

## Two entry points

| you have | you can do | start here |
|---|---|---|
| S-parameter files + logs | every metric, figure, table and report in this repo | `python scripts/metrics.py --config my-project/config/my_device.yaml TAG...` |
| AEDT + PyAEDT + license | all of the above, plus real solves and mesh-refined spot checks | `python scripts/env_check.py` then `scripts/hfss_runner.py` |

## Layout

```
SKILL.md            the skill itself: entry modes, 10 gates, hard rules
references/         8 documents: lessons L1-L18, convergence, geometry, S-params,
                    strategy, tolerances, workflow, troubleshooting
scripts/            14 tools (metrics, convergence, geometry, pareto, sensitivity,
                    plotting, report, runner, replay, discrete, passivity, state)
templates/          config + plan + report skeletons for a new device
tests/              run_regression.py - 13 checks over real archived data
examples/           shortest command list + an offline end-to-end demo
```

The worked-example archive (one coupler's spec, parameter map, 21-round history
and baseline JSON) is deliberately **not** in this repository: start from
`templates/project_config.yaml` and point it at your own Touchstone files.

## Quick start

```powershell
python scripts/env_check.py                       # solver or offline mode?
python scripts/project_state.py --config my-project/config/my_device.yaml --check
python scripts/metrics.py --config my-project/config/my_device.yaml --base BASE_TAG NEW_TAG
python tests/run_regression.py --config my-project/config/my_device.yaml
```

`metrics.py` prints ripple, minimum directivity, worst S11/S41 with the
frequencies where they occur, the two-sided margin and the effective bandwidth,
then a delta table against the baseline.

## Status

Read `VERIFICATION.md` before trusting anything: it separates what was actually
executed (19 items) from what was not (6 items, e.g. an end-to-end `--execute`
solve). No HFSS solve was launched while packaging.

## License

MIT - see `LICENSE`.

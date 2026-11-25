# Shortest working invocations

All commands assume the workspace root (`...\deepseek-harness\HFSS`) as CWD.
`$S` = `hfss-simulation-optimization\scripts`, `$C` =
`wideband-coupler-project\config\coupler_r20.yaml`.

## 1. One tag, all metrics

```powershell
python $S\metrics.py --config $C R20_D08u05_ds0025
```

## 2. Three tags against a baseline, as a table

```powershell
python $S\metrics.py --config $C --base R20_D08u05_ds0025 `
    R20_D08u05_ds0025 R21_c1_ds0025 R21_c2_ds0025 --json out\m.json --md out\m.md
```

## 3. Did it converge, and how?

```powershell
python $S\convergence_check.py --config $C --grade strict R21_c1_ds0025
```

## 4. Is the geometry safe?

```powershell
python $S\geometry_check.py --config $C --sections 1.48:0.6631 2.106:2.316 2.25:4.013
```

## 5. Is the S4P physical?

```powershell
python $S\check_s4p.py --config $C --tags R21_c1_ds0025 --json out\passive.json
```

## 6. Which candidates survive?

```powershell
python $S\pareto.py --config $C --tags R20_D08u05_ds0025 R21_c1_ds0025 R21_c2_ds0025 --md out\pareto.md
```

## 7. What changed versus the base?

```powershell
python $S\sensitivity.py --config $C --base R20_D08u05_ds0025 R21_c1_ds0025
```

## 8. A figure

```powershell
python $S\plotting.py --kind sparam --config $C --base R20_D08u05_ds0025 `
    --tags R20_D08u05_ds0025 R21_c1_ds0025 --out out\fig.png
```

## 9. A whole round report

```powershell
python $S\report_generator.py --config $C --round 21 --title "wo single-variable sweep" `
    --tags R20_D08u05_ds0025 R21_c1_ds0025 R21_c2_ds0025 --base R20_D08u05_ds0025 `
    --geometry out\r21_geom_all.json --discrete out\r21_disc.json `
    --out out\stage_c_round21_wo.md
```

## 10. Am I still where I think I am?

```powershell
python $S\project_state.py --config $C --check
```

## 11. Solve a new candidate (needs AEDT + license)

```powershell
python $S\hfss_runner.py --config $C --tag R22_fw150 --args "--feed-w 1.50"            # dry run
python $S\hfss_runner.py --config $C --tag R22_fw150 --args "--feed-w 1.50" --execute  # really solve
```

## 12. Everything at once (the regression)

```powershell
python hfss-simulation-optimization\tests\run_regression.py --config $C `
    --out hfss-simulation-optimization\_out\regression.md
```

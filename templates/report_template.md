# Round <NN> — <topic>

> Generated skeleton. `report_generator.py` fills sections 2–8 from disk data;
> sections 1, 9 and 10 need a human sentence — never invent numbers there.

## 1. Summary

- Baseline: `<tag>`, ripple `<x>` dB, Dmin `<x>` dB, bandwidth `<x>` MHz.
- Solved `<n>` candidates at screen grade, `<m>` at strict grade.
- Result: <best candidate or "no improvement">, gap to target `<x>` dB.
- Recommendation: <keep baseline / switch to X / stop this direction>.

## 2. Targets (from DESIGN_SPEC)

| metric | target | baseline | best candidate |
|---|---|---|---|

## 3. Metrics at the reported grade

| tag | ripple | Dmin | S11w | S41w | margin | band | grade |
|---|---|---|---|---|---|---|---|

## 4. Delta versus baseline

| tag | Δripple | ΔDmin | ΔS11w | ΔS41w | Δmargin | Δband |

## 5. Extremes and where they moved

| tag | min D | @ GHz | worst S11 | @ GHz | worst S41 | @ GHz |
|---|---|---|---|---|---|---|

## 6. Probes (narrative only — not metrics)

| tag | S41@0.88 | S41@2.10 | S11@2.10 | D@2.12 | S21 min 2.20–2.30 |
|---|---|---|---|---|---|

## 7. Convergence

| tag | passes | last five ΔS | consecutive | verdict |
|---|---|---|---|---|

## 8. Geometry audit

| tag | c1 | c2 | c3 | layer gap | verdict |
|---|---|---|---|---|---|

## 9. Discrete check

Bands, points, mesh policy, max |ΔS21|, max |ΔD|, and the sentence that says what
this does and does not prove.

## 10. Judgement

- What the data shows (facts with numbers).
- What is inferred (mechanism, labelled as hypothesis).
- What is still missing, in dB, per metric.
- Whether to change the baseline, and why.

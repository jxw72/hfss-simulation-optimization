# Convergence — what "converged" actually has to mean

Four different things get called "converged" in an HFSS workflow. They fail
independently, and this project has been bitten by all four.

| # | question | evidence | this project's rule |
|---|---|---|---|
| 1 | did the adaptive solver converge? | `.profile` DeltaS history | ≥ 3 **consecutive** passes ≤ MaxDeltaS **and** not stopped by MaximumPasses |
| 2 | is the mesh stable? | independent remesh, or a different MaxDeltaS | not measured here; a converged DeltaS is necessary, not sufficient |
| 3 | is the frequency interpolation accurate? | Discrete sweep on the same mesh | measured for the R21 set (Δ ≤ 0.002 dB) |
| 4 | was the data exported correctly? | compare re-parsed S4P with the report | `replay_check.py` reproduces the archive bit-for-bit |

## 1. Reading the adaptive history

`Coupler.results/*.profile` holds one entry per pass:

```text
ProfileItem('', 0, 0, 0, 0, 0, 'I(1, 3, \'Max Mag. Delta S\', 0.00276, \'%.5f\')', false, true)
```

Parsing rules that matter:

* the label is an escaped string, so `Max Mag.\ Delta S` in raw text — accept an
  optional backslash and optional dot;
* extract **all** values in order (they are the adaptive history), not the first;
* `Maximum Passes` appears once; if `passes >= max_passes` the run stopped on
  the cap, and a low final DeltaS then means "still walking", not "converged".

Verdicts produced by `convergence_check.py`:

| verdict | meaning |
|---|---|
| `CONVERGED` | ≥ min_converged consecutive passes under limit, cap not hit |
| `NOT-CONVERGED` | the last passes are still above the limit |
| `MAX-PASSES-NOT-CONVERGED` | hit the cap while above the limit |
| `LAST-PASS-ONLY` | exactly the failure mode of round 9: only the final pass is under limit |
| `NO-DELTA-FOUND` | regex/label mismatch — treat as "not verified", fix the parser |

Typical sequences here (Terminal solution, 0.1–3.2 GHz, 311 points):

```text
R20_D08u05_ds0025  22 passes  ... 0.00309 0.00265 0.00243 0.00248 0.00168  consec 3  CONVERGED
R21_c1_ds0025      23 passes  ... 0.00370 0.00265 0.00206 0.00163 0.00087  consec 3  CONVERGED
R21_c2_ds0025      23 passes  ... 0.00276 0.00294 0.00146 0.00208 0.00164  consec 3  CONVERGED
```

A ΔS floor of 0.001–0.002 on this structure is normal (mesh noise), so a
"0.0025 limit reached with 0.00168" is not sloppy — it is the noise floor.

## 2. Grade settings (validated, not universal)

| grade | MaxDeltaS | MinConvergedPasses | MaxPasses | purpose |
|---|---|---|---|---|
| screen | 0.005 | 3 | 34 | rank candidates, cheap |
| strict | 0.0025 | 3 | 34 | the numbers that get published |
| discrete | n/a | n/a | n/a | frequency-domain check at fixed mesh |

Do not invent a third grade for a single candidate "to be safe": a strict solve
plus the discrete check is the ceiling of what this project has validated.

## 3. What a converged ΔS does not prove

* **Mesh independence** — one mesh, converged. A different seeding can give a
  slightly different answer; the only honest test is an independent remesh, and
  for this structure the cost is ~12 min/band.
* **Deep-null accuracy** — near an isolation null (1.5 GHz here) an
  interpolation error of 0.001 dB becomes tens of dB in the *difference*
  channel. Judge near-null behaviour by shape and depth, not by point-wise delta.
* **Robustness** — a converged nominal design can still fail at ±0.02 mm; that
  is a tolerance question (`manufacturing-tolerance.md`), not a convergence one.

## 4. Discrete check protocol (project-validated)

Bands: 0.83–0.93 / 2.08–2.18 / 2.20–2.30 GHz, 11 points, 10 MHz step, Discrete
sweep, mesh reused from the strict solve (copy `.aedt` + `.aedtresults`).

* reuses the mesh → bounds interpolation error only; **declare this**;
* the npz row 0 is a copy of the frequency axis, data starts at row 1 — a
  classic off-by-one that produces a plausible and wrong offset;
* compare `|S21_discrete − S21_interp|`, `|D|` difference and the worst values,
  then state the method.

Measured on the R21 set: max|ΔS21| 0.0004 / 0.0019 / 0.0002 dB, max|ΔD| 0.004 /
0.014 / 0.000 dB — i.e. interpolation was not a factor at these bands. That is a
result about the *sweep*, not a proof of mesh independence.

### Why the comparison is meaningful at all

The strict sweep in `stage_c_term.py` is created with `sweep_type="Interpolating"`
(311 points interpolated from the adaptively solved frequencies), while the
re-check creates `sweep_type="Discrete"` at the same 11 frequencies. So the same
frequency grid is exactly what makes the test valid: both solutions exist at those
points, one interpolated, one solved. The 11 points land on the 311-point grid to
0.000 MHz for all nine R21 bands (checked round 22) — that is not a coincidence to
be "fixed", it is the intended design.

Two consequences worth stating in a report:

* a Discrete re-check at the *nodes* tests the interpolating sweep's error, and
  cannot reveal an error between nodes;
* it still reuses the mesh, so it says nothing about discretization error — an
  independent re-adapt (~12 min/band) is the only thing that does.

The export path matters as well: in this PyAEDT version
`post.export_touchstone` no longer exists on `PostProcessorHFSS`, so
`discrete_check.py` falls back to
`get_solution_data(..., setup_sweep_name="Setup1 : <tag>")` and writes the npz.
If that string named the wrong sweep, the fallback would return empty data rather
than silently substituting the interpolating one — the log line
`export attempts: [('get_solution_data -> npz', True)]` is therefore evidence that
the named Discrete sweep was read.

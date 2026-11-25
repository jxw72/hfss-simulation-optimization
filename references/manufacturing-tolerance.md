# Manufacturing tolerance and what a "pass" is worth

## 1. The uncertainty budget of a nominal pass

Numbers from this project, all strict grade:

| source | magnitude | where it was seen |
|---|---|---|
| adaptive mesh noise (ΔS21 between converged runs) | ≤ 0.11 dB | round 11 note, round 9 B7 |
| grade change (0.005 → 0.0025) | up to 1 dB in Dmin | rounds 16, 19 |
| frequency interpolation (discrete check, mesh reused) | 0.0002–0.0019 dB in S21 | R21 9 bands |
| **fabrication** ±0.02 mm on `wo` | 0.02–0.16 dB in the metrics | R21 single-variable table |
| **fabrication** ±0.05 mm on `wo` | roughly 2.5× the ±0.02 effect (not measured) | extrapolation — label it as such |

Consequence: a nominal margin of 0.03 dB (round 11) or even 0.10 dB is not a
pass, it is a coin flip. A defensible pass needs a margin larger than the
combined mesh + fabrication sensitivity, i.e. ≳0.2 dB on this structure.

## 2. Why lateral offset is the sensitive knob

`wo` moves the coupling level by shifting both edges of each section. Its effect
is nearly a pure level shift (round 12: +0.1 mm raised peak and trough by the
same 0.05 dB), so it also walks straight into the margin windows: a change that
helps the lower side hurts the upper one by the same amount. Tolerance on `wo`
therefore enters the two-sided margin *twice*.

## 3. Process limits that bind before the electrical target

| limit | value | where it binds |
|---|---|---|
| minimum lateral gap | 0.15 mm | baseline sec2 0.185 mm → only +0.025 mm of freedom |
| copper thickness | 0.035 mm | fixed; the layer gap is computed from it |
| layer metal gap | 0.300 mm | constant, any change is a new stack-up |
| minimum feature (stub width etc.) | not characterised | one reason stubs were dropped |

The 0.185 mm gap is the concrete reason the R21 sweep stopped at `wo2 +0.025`:
going further would have violated a 0.15 mm process limit before it changed the
electrics.

## 4. How to report a marginal candidate

Do all four:

1. quote the margin and the metric;
2. quote the uncertainty that applies (mesh and, if a tolerance study exists,
   fabrication);
3. say explicitly "nominal pass, margin below uncertainty" when margin < 0.2 dB;
4. state what would settle it (e.g. a ±0.02 mm corner run, or an independent
   remesh), and that it has not been run.

## 5. Robustness study — status

Not run for any candidate in this project. Doing it properly means solving a
corner set (e.g. ±0.02 mm on `wo1/wo3`, ±0.02 mm on `w3`) at strict grade and
reporting the worst corner against the targets — at least 4 solves ≈ 2 hours.
Until that exists, every recommendation is a *nominal* recommendation.

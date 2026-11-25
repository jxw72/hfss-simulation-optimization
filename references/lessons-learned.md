# Lessons learned (verified, with evidence)

Each entry: what it costs to ignore, where the evidence is, and the condition
under which the lesson stops being true. Tags in brackets: **[verified]** came
from solver output and a reproducible comparison; **[observed]** is a
data-consistent trend without an independent check; **[hypothesis]** is a
mechanism story used to guide design and *not* proven.

---

## L1. A screen-grade improvement can vanish at strict grade [verified]

Round 19: the feed taper change (1.67 → 1.30 mm) gave Dmin **+0.77 dB** at
ΔS = 0.005 and only **+0.124 dB** at 0.0025 (16 % survived). Round 16 saw the
same pattern at ~20 %. The screen grade is a *ranking* tool, not a measurement.

**Condition**: true for this geometry, where the worst point sits on a shallow
2.0–2.2 GHz saddle. A design whose worst point is a deep narrow notch behaves
differently — the mesh error there is larger, not smaller.

## L2. Consecutive-passes convergence is not bureaucratic [verified]

Round 9: B7's ripple read 2.28 dB and 1.81 dB in two different runs. The
history shows the run that reported the better number had only its last pass
under limit — a mesh still walking. Requiring 3 consecutive passes and checking
`MaximumPasses` catches both "stopped early" and "never converged".

**Condition**: the 3-pass rule is calibrated for this structure's DeltaS
sequence; a much simpler device may need fewer, a resonant one more.

## L3. Cross-grade subtraction is meaningless [verified]

`ΔDmin = 0.377 dB` (round 20) was measured with both endpoints at strict grade.
The same pair at mixed grades gives numbers that differ by tenths of a dB —
compare only same-grade rows, and mark the others as historical.

## L4. Local stubs at the inter-section transition push the wrong way [verified]

Rounds 14–16: four stub geometries at section 1 and between sections all made
ripple worse (+0.06…+0.13 dB), and enlarging the stub 5× amplified the harm
2–2.4×. The ΔS21 shape was identical each time: it lowered 2.4–2.5 GHz instead
of lifting it. The problem was the **sign** of the loading, not the size.

**Condition**: this says "series/parallel stubs at those two locations" for
*this* tapered stack-up. A different stack-up can present the opposite sign.

## L5. Paired layer capacitance trades flatness for matching and directivity [observed]

Round 17's paired-patch mechanism only reached ripple 1.496 dB (vs 1.622 for
R13) while the strict-grade verification of the patch itself was never run; the
reported benefit came from the accompanying neck change. Treat "paired
capacitance can flatten S21" as unproven for this family: the measured cost is
Dmin and S11, and the measured benefit is smaller than the strict noise floor.

## L6. Taper-mid length plus length payback gives compound gains [verified]

Rounds 18–19: taper-mid 0.67 → 2.01 → 2.345 mm improved ripple (1.622 → 1.496 →
1.342 dB), Dmin (+0.26, +0.41 dB) and bandwidth, **only when** the added taper
length was paid back by shortening the three sections to keep Ltot = 81.732 mm.
The first round-18 attempt forgot 0.35 mm of payback and was voided.

## L7. Re-allocating coupling strength improves isolation but shifts the level [verified]

Round 20: the "D" pattern (sec1 weaker, sec3 stronger) bought ΔDmin +0.377,
ΔS41 −0.359, ΔS11 −0.316 dB at the cost of Δripple +0.041 and Δband −13 MHz
(later +13 MHz after the u05 step). The opposite pattern (A) cost 0.54 dB of
Dmin and 0.78 dB of S41. Direction matters more than magnitude: the same ±0.08 mm
applied the other way is strictly worse.

## L8. The old worst frequency is not the new worst frequency [verified]

R21: `f_s41w` is 0.88 GHz for the baseline and `wo1 +0.02` candidates, but
2.11 GHz for `R21_c1`. A delta quoted at 0.88 GHz for c1 would have read
+0.04 dB (noise) while the real change was at 2.11 GHz. Always re-search.

## L9. A physical story is not a mechanism [verified]

Round 17 inverted an apparent Z0e/Z0o trend from the S21 curve and used it to
predict that the low end would rise by 0.41× the high-end gain. The extrapolation
was plausible, internally consistent and **never validated**; the round's actual
strict check was a different geometry change. Label such reasoning [hypothesis]
and never let it into a conclusion column.

## L10. You cannot invert real odd/even impedances from a multi-section S21 [verified]

The three-section coupler's S21 is the interference of three coupled sections
with frequency-dependent electrical lengths; a single real Z0e/Z0o number per
section does not exist for it. Inversions that assume one do reproduce the curve
locally and mislead globally. Use them as a trend indicator only.

## L11. More rounds do not imply a better design [verified]

Rounds 5–7 (k = 0.94/0.92/0.90) moved nothing but bandwidth; rounds 12, 14–17
produced no strict-grade improvement at all. A round is worth running only when
it has a *hypothesis with a predicted sign and a magnitude above the noise
floor*, not because the previous round ended.

## L12. Optimization gain and manufacturing risk trade against each other [observed]

Round 11's target-C "pass" rested on 0.03 dB of margin at 2.44–2.50 GHz while
the known mesh uncertainty is ≤0.11 dB — i.e. nominal, not real. Round 12 then
bought 0.05 dB of level for 0.05 dB of upper-side margin and was rejected for
exactly that reason. Report margins *and* the uncertainty that makes them
credible.

## L13. Never compare a dB margin computed at different levels [verified]

`margin_nominal` (window [−7, −5], "m7") and `margin_strict` ([−6.7, −5.3],
"m5") differ by up to 0.4 dB on the same data. The project's historic "0.208 dB"
number is m7. Mixing the two makes a failing design look like a passing one.

## L14. A 0.30 dB two-sided margin and a 1.40 dB ripple target are incompatible here [verified]

Margin 0.30 in the m7 window requires S21 ∈ [−6.70, −5.30] (ripple ≤ 0.80 dB
centred on −6.00). The best ripple achieved on this structure is 1.333 dB.
Both numbers are real; the *target pair* is not simultaneously reachable by
tuning `wo`. Say so instead of chasing it.

## L15. Port-map errors are silent [verified]

Early scratch work computed D as `min(S21) − min(S41)` over the band and got
values up to 60 dB (the two minima sit at different frequencies, one of them
near an isolation null). Point-wise subtraction then minimum gives 17–19 dB.
Any directivity number above ~30 dB in-band should be treated as a bug.

## L16. Deep isolation nulls make point-wise deltas useless [verified]

`R21_c1` vs baseline shows +14.2 dB in a single-frequency difference channel at
1.50–1.53 GHz because the isolation null shifts slightly. A per-point delta plot
is a diagnostic, not a metric; quote the windowed worst values.

## L17. Recovery, not patience, fixes a hung PyAEDT session [verified]

The `GetVariables() -> None` crash inside `create_rectangle` is not a geometry
bug and not a license problem: the desktop session is stale. The fix that worked
was taskkill → delete `<tag>.pyaedt` (**a directory**) / `.aedt.lock` /
`.aedt.auto` / `.aedtresults` / s4p → sleep 20 s → relaunch; first attempt after
that succeeded (round-21 c2, 21:10:56). Retrying without cleaning failed three
times in a row.

## L18. Discrete re-check on a reused mesh is a weaker claim than it looks [verified]

All nine R21 discrete bands copied `.aedt` + `.aedtresults` and reused the
adaptive mesh: max|ΔS21| = 0.0002–0.0019 dB. That bounds *frequency-interpolation*
error only. An independent mesh (re-adapt per band, ~12 min/band) is the only
thing that bounds discretization error, and it was not run.

---

## Anti-lessons (things that looked like lessons and are not)

* "The stub got worse when bigger, so the stub idea is dead" — no: the *sign*
  was wrong. A differently placed stub could still help (untested).
* "Strict grade is too slow, screen is enough for ranking" — ranking yes,
  deciding no; the error is systematic, not random, so it does not average out.
* "The solver reports DeltaS 0.0021, so the mesh is fine" — that is one pass.

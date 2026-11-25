# Optimization strategy — when a round is worth its 40 minutes

## 1. The unit of work is a hypothesis, not a grid

A candidate is worth solving when you can state, before the solve:

* **which** parameter,
* **which direction**,
* **which metric** it should move,
* **how much** (compared with the noise floor of the grade you will use),
* and what would falsify it.

Round 19 is the positive example: "feed taper shorter → less series reactance at
the launch → better matching at 2.1 GHz, expected +0.1 dB Dmin at strict grade".
Measured: +0.124 dB Dmin, −0.139 dB S11. Round 14 is the negative example: four
stub lengths with no predicted sign, all failed, and the sign was the problem.

## 2. Screen first, strict for the finalists — but never subtract across grades

| step | grade | decision it is allowed to make |
|---|---|---|
| screening | ΔS 0.005 | which 1–3 candidates deserve a strict solve |
| strict | ΔS 0.0025 | publish, compare, recommend |
| discrete | fixed mesh, 3 bands | interpolation-error statement |

Screen-to-strict shrinkage observed here: 16 % (round 19) and ~20 % (round 16).
Treat a screen-grade delta as ~1/6 of its face value when planning.

## 3. One variable at a time, until the deltas are known

Rounds 10–13 established single-variable effects; rounds 18–19 combined them
only after the single effects were measured. Combinations attempted before the
singles were known (round 17's paired patch + neck) produced a result that could
not be attributed to either change.

## 4. Frozen baselines and tags

* baseline tags (`*_ds0025`) are read-only; the runner refuses to overwrite;
* every candidate gets its own tag, including its grade (`_ds0025` suffix when it
  is a strict solve) and its round prefix (`R21_...`);
* the frozen set is a research asset: it is what makes replay regression
  possible years later.

## 5. Pareto, not "targets met / 7"

When several candidates trade metrics (R21: c1 has the best ripple and margin,
c2 the best S41 and Dmin, the baseline the best bandwidth), the answer is a set,
not a winner. `pareto.py` uses per-objective tolerances so that 0.002 dB
differences (below the strict noise floor) cannot decide domination. Choosing
inside the front is a **documented engineering judgement**, and the reason has to
be written down (here: the binding gap is S11, so the candidate that does not
make S11 worse wins).

## 6. Budgets

| activity | cost on this machine |
|---|---|
| screen solve | 8–12 min |
| strict solve | 25–40 min |
| discrete band (mesh reused) | 3.5–4.5 min |
| discrete band (independent mesh) | ~12 min |
| metrics on 20 tags | < 5 s |

Plan a round as: 5–6 screen solves, 1–2 strict, 3 discrete bands for the
baseline and the winner. Anything beyond that needs a stated reason.

## 7. Stop conditions (project-validated)

Stop and report when:

1. two consecutive single-variable candidates move the binding metric by less
   than the noise floor (0.10 dB strict);
2. a candidate improves one metric by less than it degrades another that is
   further from target;
3. bandwidth leaves the target window;
4. the physics of the remaining gap is structural (e.g. S11 needs an impedance
   step, not a lateral offset) — continuing to tune is then a waste of solves.

## 8. What never counts as progress

* a metric that improved only at screen grade;
* a target that "passes" with margin below the mesh uncertainty (round 11's
  0.03 dB);
* a round with more solver time but no change to the Pareto set;
* an explanation that arrives after the measurement only because it fits.

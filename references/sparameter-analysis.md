# S-parameter analysis — algorithms and traps

## 1. Touchstone parsing

`ts_reader.py` handles 1..N ports, `MA` / `RI` / `DB` formats, `HZ` / `KHZ` /
`MHZ` / `GHZ` frequency units, `!` comments, continuation lines and CRLF. Two
things that silently corrupt results if ignored:

* **index order.** Touchstone is `S_out,in`. Some in-house readers store
  `[in, out]`. For reciprocal devices the values coincide, so the bug hides
  until you compare a non-reciprocal case or an asymmetric port reference.
  `ts_reader` documents its convention in the class docstring: `s[n, out, in]`.
* **frequency units.** A file in Hz with values up to 3.2e9 is parsed as GHz
  only if the unit token says so (or, in the legacy reader, if `f > 1e6`). Check
  `freq_ghz[0]` and `[-1]` on the first load of any new file set.

Port order is a project fact, not a parsing fact: `S21` is only "coupling"
because port 2 is the coupled port for *this* device. The config's `ports` and
`roles` blocks encode it, and every threshold depends on it.

## 2. Metric definitions used here

Given `S` on a grid `f` and the window `[0.8, 2.5] GHz`:

| metric | algorithm |
|---|---|
| `s21min`, `s21max` | min/max of S21 dB inside the window |
| `ripple` | `s21max − s21min` |
| `dmin` | `min(S21 − S41)` — point-wise difference **then** min |
| `s11w`, `s41w` | max (least negative) dB inside the window |
| bandwidth | low edge: first rising crossing of S21 = −9 dB; high edge: earlier of first falling S21 = −9 dB and first falling D = 15 dB; linear interpolation, searched on the full sweep |
| `margin_nominal` (m7) | `min(−5.00 − s21max, s21min + 7.00)` |
| `margin_strict` (m5) | `min(−6.70 − s21max, s21min + 6.70)` |
| A/B/C | counts of out-of-window points (see DESIGN_SPEC §3) |

`D = S21 − S41` at the **same** frequency. Computing `min(S21) − min(S41)` gave
60 dB "directivity" in early scratch work because the isolation minimum sits at
a different frequency (1.5 GHz) than the coupling minimum (2.2 GHz).

## 3. Extremes must be re-searched per candidate

R21 is the clean example: the baseline's worst S41 is at 0.88 GHz, while the
`wo2 +0.025 / wo3 −0.020` combination moves it to 2.11 GHz. A fixed-frequency
probe table is useful for narrative but is not a metric. Every table produced by
the packaged scripts prints `f_dmin`, `f_s11w`, `f_s41w`, `f_s21max`,
`f_s21min` next to the values.

## 4. Passivity and reciprocity

`check_s4p.py` (and `ts_reader.max_singular()`):

* passivity: at each frequency, σ_max(S) ≤ 1 (+ numerical slack ~1e-4). The R21
  set: 0.999892 @ 0.100 GHz — passive, with the worst point at the band edge
  where the sweep is not fully resolved;
* reciprocity: max|S_ij − S_ji|. R21 set: 1.95e−10 (S12), 3.82e−9 (S13),
  5.45e−11 (S34) — i.e. numerically reciprocal.

A passivity violation above ~1.001 means a bad export or a non-physical model,
not "a new design".

## 5. Deltas

* always subtract the **same grade** of the same structure;
* always report the delta at the same frequency when comparing a probe, and the
  windowed worst when comparing performance;
* deltas below the grade's noise floor (≈0.01 dB metric, ≈0.11 dB in ΔS21 for
  this structure) are not improvements — say "inside noise".

## 6. Sanity checks before believing a table

1. `n_points` and `f0/f1` match the config (311 points, 0.1–3.2 GHz).
2. `S11` at DC-ish frequencies is near 0 dB (open) — if it is −20 dB everywhere,
   the port mapping is probably rotated.
3. Bandwidth is between 2400 and 2700 MHz for this family; outside that, check
   the edge rule before reporting.
4. Re-run one archived tag through `replay_check.py` — if it does not reproduce
   to 5e-3, the analysis changed, not the device.

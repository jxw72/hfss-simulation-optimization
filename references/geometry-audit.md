# Geometry audit — verify what the parameters move, before solving

A 40-minute solve is a bad way to discover that `wo` is not what you assumed.
This audit runs in under a second and has caught every geometry mistake in this
project before the solver did.

## 1. The parameter that lies

`wo` reads like "offset/gap". It is the **top conductor's lateral centre
offset**; the bottom conductor is centred on zero. With equal widths:

```text
c_i = wo_i - w_i          signed edge-to-edge spacing, section i
c < 0   -> the two conductors overlap in PLAN VIEW by |c|
c > 0   -> lateral clearance of c between facing edges
```

Verified against the solver's own build log for the baseline:
`sec1 wo=0.643 gap=-0.837`, w = 1.48 → c = −0.8369. The audit fails the tag if
the stored/logged value disagrees with the formula by more than 1e-3 mm — that
is the tripwire against "parameters renamed, geometry unchanged".

## 2. Overlap is not a short — check the two things separately

| check | pass condition | what it protects |
|---|---|---|
| plan view | `c < 0` (overlap) or `c ≥ min_lateral_gap` | manufacturability / unintended coupling |
| stacked | `z_bottom − z_top − t_cu = layer_metal_gap` | electrical short between conductors |

Baseline: c = −0.8369 / +0.1850 / +1.7630 mm, layer gap = 1.970 − 1.635 − 0.035
= 0.3000 mm. Section 1 overlaps in plan view and is perfectly fine electrically;
a candidate that closed the *layer* gap would be a short even with a clean plan
view. Both numbers appear in the audit output for exactly this reason.

## 3. Total length is part of the audit

`Ltot = Σ L_sections + Σ taper`. Baseline 81.732 mm (unrounded). Any taper
change must be paid back in section length, or the bandwidth comparison is
between two different devices. Round 18's first attempt was 0.35 mm out and was
voided rather than explained.

## 4. Ports and reference planes

Audit before the first solve of a new project:

* port count and numbering match the config `ports` block (2 = coupled,
  3 = through, 4 = isolated here);
* all ports 50 Ω, Terminal solution type for coupled-line ports;
* port sheet position/orientation consistent with the line ends (the failing
  call in the PyAEDT crash was `create_rectangle(PortSheet1, orientation=YZ,
  origin=[0,-10,0], size=[20,3.64])` — check that this sheet actually crosses
  the trace and the ground);
* no port sitting on a taper, no port inside a shield wall.

## 5. What the audit cannot see

* conductor-to-conductor contact elsewhere in the model (only the intended
  overlap is checked);
* mesh seeding near a 0.185 mm gap — electrically legal, numerically hard;
* fabrication tolerances of the taper profile.

Those stay on the human checklist, which is why the SKILL workflow has a
"geometry audit" gate *and* a "manufacturability" reference.

## 6. Command

```bash
# from a stored geometry JSON (one entry per solved tag)
python scripts/geometry_check.py --config <cfg> --geom out/r21_geom_all.json --json out/audit.json

# ad hoc, one W:WO pair per section
python scripts/geometry_check.py --config <cfg> --sections 1.48:0.6631 2.106:2.316 2.25:4.013

# cross-check against the solver's build log
python scripts/geometry_check.py --config <cfg> --geom out/r21_geom.json --log out/r21_R21_c2_ds0025.log
```

Exit code 0 = every audited tag clears both checks; 1 = at least one violation
(the offending rows are marked `VIOLATION`).

## 7. Where the geometry JSON comes from

The model script writes a per-tag geometry record at solve time
(`out/r21_geom.json`: `{base, W, gap_min, rows:{tag:{wo:[...], secs:[{sec,w,wo,c,...}]}}}`).
If a tag was solved by a wrapper script without that record, **derive it from
the recorded solve parameters and label the provenance** — the packaged
`r21_geom_all.json` does this for the two combination points and says so in its
`note` and top-level `provenance`. Never present a derived geometry as a live
AEDT query.

# Troubleshooting — errors that actually happened here

Every entry is a failure observed on this machine (Windows 11, AEDT 2024.2,
PyAEDT `ansys.aedt.core` 1.9.0), what it looked like, and what fixed it. If a
symptom below matches, do the fix, do not retry the failed call.

---

## 1. `create_rectangle` dies with `'NoneType' object is not iterable`

```text
File ".../ansys/aedt/core/application/variables.py", line 1696, in _update_variable_dict
    var_list += [i for i in list(desktop_object.GetVariables())]
TypeError: 'NoneType' object is not iterable
```

**Cause**: the AEDT desktop session died or detached; `GetVariables()` returned
`None`. It is *not* a geometry error even though the traceback points at
`create_rectangle(PortSheet1, ...)`.

**Fix** (worked on first try after three failures without it):

1. `taskkill /IM ansysedt.exe /F` (or `ansysedt`)
2. delete `out/StageC_<tag>.pyaedt` — **it is a directory**; `rm -f` fails with
   "Is a directory", use `rm -rf`
3. delete `out/StageC_<tag>.aedt.lock`, `.aedt.auto`, `<tag>.aedtresults`, and
   the stale `s4p`
4. sleep 20 s (ports/COM release)
5. relaunch the model script

`scripts/hfss_runner.py` does exactly this; use it instead of retrying by hand.

## 2. `_get_target_processes` → AccessDenied, then `getprojectlist` on None

```text
self._get_target_processes() -> AccessDenied
AttributeError: 'NoneType' object has no attribute 'getprojectlist'
  in __release_and_close_desktop
```

**Cause**: the sandbox/policy forbade enumerating processes (psutil), so PyAEDT
could not see its own desktop. Every solve and every discrete band failed in
<1 s, which looks like a license or geometry problem but is neither.

**Fix**: allow process enumeration (on this host: relax the file/process policy)
or run outside the confinement. Confirmed by `taskkill` then succeeding.

## 3. `SOLVE FAILED` after a long silence

Check, in this order:

1. the log stopped at `Solving design setup Setup1` and the s4p is missing →
   the process was killed (host sleep, OOM, or the parent job died). Re-run;
   this is the case that produced the round-21 c2 gap.
2. `.aedtresults` exists but the s4p does not → the solve finished and the
   export failed; re-run the export path only.
3. a stale `.aedt.lock` remains with no `ansysedt` process → remove the lock and
   retry (case 1 recovery, steps 2–5).

## 4. The convergence regex finds nothing

`Max Mag. Delta S` is stored inside an escaped string, so the literal text is
`` Max Mag.\\ Delta S ``. A naive pattern silently matches zero values and any
fallback counter (e.g. counting "Pass") then reports a wrong pass count (46
instead of 23). The shipped regex tolerates the escaped backslash and an
optional dot; always sanity-check `n_deltas` against the number of adaptive
passes you expect (20–25 for this structure).

## 5. `read_s4p` transposes the matrix

Old project code (`metrics.read_s4p`) stores `S[n, in, out]`; the packaged
`ts_reader` uses the Touchstone convention `S[n, out, in]`. For reciprocal
devices the numbers agree, which is why the mismatch survived: check on a
non-reciprocal or lossy case before trusting an index-by-index comparison.

## 6. Bandwidth becomes NaN after a refactor

The band edges must be searched on the **full** sweep axis. Clipping to
0.8–2.5 GHz first and then hunting the −9 dB crossing loses the low edge
(it lives near 0.34 GHz for this coupler) and leaves an empty mask.

## 7. Margin becomes NaN

Never slice the frequency array with the dB window (`f >= -7` is an empty
mask). Compute `min/max` of S21 inside the *frequency* window, then apply the
dB window arithmetically.

## 8. `pyaedt` import fails but solves worked yesterday

PyAEDT was renamed: the module is `ansys.aedt.core` (1.9.0 here). Probe both;
a "no solver" verdict from a bare `import pyaedt` test is a false negative.

## 9. Two solves at once

The bash/executor layer on this host broke with
`CreateFileMapping ... Win32 error 5` when a background job and a foreground
call overlapped. One solver process at a time; kill leftovers before starting.

## 10. Disk fills after a few rounds

Each solve leaves an `.aedtresults` of ~1.2–1.4 GB. Prune with a curated list
(keep one result set per frozen baseline), not `rm -rf out/*`. The round-20
cleanup took 46 GB → 8 GB by keeping 7 result sets out of 66.

## 11. Report numbers do not match the JSON

Almost always a units or window mismatch: metrics in dB vs linear, or a window
of 0.8–2.5 vs 0.8–2.8 GHz. `report_generator.py` reads the window from the
config; if a hand-written report disagrees, the report is wrong.

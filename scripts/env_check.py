"""Environment probe: what can this machine actually do right now?

Three capability tiers, reported separately because they fail independently:

  offline     python + numpy (+ matplotlib/yaml) -- parsing, metrics, plots, replay
  solver      PyAEDT + an AEDT installation + a license -- any real HFSS solve
  pyaedt-api  importable PyAEDT at all (version compatibility with the AEDT build)

Known failure modes from this project (see references/troubleshooting.md):
  * PyAEDT raises AccessDenied inside ``_get_target_processes`` when the host
    sandbox forbids process enumeration -> every solve dies at
    ``__release_and_close_desktop`` with "'NoneType' object has no attribute
    'getprojectlist'". Nothing is wrong with AEDT; the sandbox is.
  * ``desktop_object.GetVariables()`` returns None when the desktop session has
    gone stale -> ``TypeError: 'NoneType' object is not iterable`` inside
    ``variables.py`` while creating a port rectangle. Fix: kill ansysedt, delete
    the ``*.pyaedt`` directory / ``*.aedt.lock`` / ``*.aedt.auto``, relaunch.

CLI
    python env_check.py [--json OUT] [--strict]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import shutil
import sys

AEDT_HINTS = [
    r"E:\AnsysEM24\AnsysEM\v242\Win64",
    r"C:\Program Files\AnsysEM",
    r"C:\Program Files\Ansys Inc",
]


def probe() -> dict:
    rep = dict(python=sys.version.split()[0], platform=platform.platform(),
               execuable=sys.executable, modules={}, aedt={}, capabilities={})
    for mod in ("numpy", "matplotlib", "yaml", "pyaedt", "ansys.aedt.core"):
        try:
            m = __import__(mod, fromlist=["__version__"])
            rep["modules"][mod] = getattr(m, "__version__", "present")
        except Exception as exc:                       # noqa: BLE001
            rep["modules"][mod] = "MISSING (%s)" % type(exc).__name__

    found = []
    for hint in AEDT_HINTS:
        if os.path.isdir(hint):
            found.append(hint)
            for exe in glob.glob(os.path.join(hint, "ansysedt.exe")):
                found.append(exe)
    rep["aedt"]["install_dirs"] = found
    rep["aedt"]["ansysedt"] = shutil.which("ansysedt") or (
        found[1] if len(found) > 1 else None)
    rep["aedt"]["license_env"] = {k: os.environ[k] for k in
                                  ("ANSYSLMD_LICENSE_FILE", "ANSYSLI_SERVERS",
                                   "ANSYSLIC_DIR")
                                  if k in os.environ}
    rep["aedt"]["install_env"] = {k: os.environ[k] for k in
                                  ("ANSYSEM_ROOT242", "ANSYS_EM_ROOT", "AWP_ROOT242")
                                  if k in os.environ}

    offline_ok = not str(rep["modules"]["numpy"]).startswith("MISSING")
    # PyAEDT was renamed: modern installs import as ``ansys.aedt.core`` and no
    # longer provide a top-level ``pyaedt`` module. Accept either.
    pyaedt_ok = not (str(rep["modules"]["pyaedt"]).startswith("MISSING")
                     and str(rep["modules"]["ansys.aedt.core"]).startswith("MISSING"))
    solver_ok = bool(pyaedt_ok and rep["aedt"]["install_dirs"])
    rep["capabilities"] = {
        "offline_analysis": offline_ok,
        "plotting": offline_ok and not str(rep["modules"]["matplotlib"]).startswith("MISSING"),
        "config_loading": not str(rep["modules"]["yaml"]).startswith("MISSING"),
        "pyaedt_importable": pyaedt_ok,
        "solver_available": solver_ok,
        "license_env_present": bool(rep["aedt"]["license_env"]),
        "solver_note": ("PyAEDT importable and AEDT installation found; a license is "
                        "still required at run time (env vars optional if a local "
                        "license manager is configured)"
                        if solver_ok else
                        "solving requires PyAEDT + AEDT install + license; "
                        "everything else works offline"),
    }
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description="environment probe")
    ap.add_argument("--json")
    ap.add_argument("--strict", action="store_true",
                    help="exit non-zero unless solver_available")
    a = ap.parse_args(argv)
    rep = probe()
    print("python      %s  (%s)" % (rep["python"], rep["execuable"]))
    print("platform    %s" % rep["platform"])
    for k, v in rep["modules"].items():
        print("module      %-11s %s" % (k, v))
    print("aedt dirs   %s" % (rep["aedt"]["install_dirs"] or "none found"))
    print("ansysedt    %s" % (rep["aedt"]["ansysedt"] or "not found"))
    print("license env %s" % (rep["aedt"]["license_env"] or "none set"))
    print("\ncapabilities")
    for k, v in rep["capabilities"].items():
        print("  %-18s %s" % (k, v))
    if a.json:
        json.dump(rep, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("\nwrote %s" % a.json)
    if a.strict and not rep["capabilities"]["solver_available"]:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

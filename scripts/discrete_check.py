"""Discrete-frequency verification of one band against an interpolating sweep.

Copies a solved strict project, adds a Discrete sweep over [start, stop] with
`num` points, solves it and tries several independent export paths:
  1. post.export_touchstone in-session
  2. save + release, reopen in a fresh AEDT session, export again
  3. post.get_solution_data (complex S) -> write our own .s4p
Then prints the discrete S21 / S41 / D at every point and the difference against
the interpolating sweep of the reference S4P.

Requires AEDT + PyAEDT + license. Offline users compare archived NPZ/JSON instead.
"""
import argparse
import os
import shutil
import numpy as np


def _aedt():
    """Import PyAEDT lazily so --help works on a machine without the solver."""
    from ansys.aedt.core import Hfss, settings

    settings.use_grpc_api = False
    return Hfss


def db(x):
    return 20 * np.log10(np.abs(x) + 1e-15)


def read_s4p(path):
    """Minimal Touchstone reader for this project's own export format."""
    freq, rows = [], []
    fmt = "MA"
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        buf = []
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if s.startswith("!"):
                continue
            if s.startswith("#"):
                up = s.upper()
                if "DB" in up:
                    fmt = "DB"
                elif "RI" in up:
                    fmt = "RI"
                else:
                    fmt = "MA"
                continue
            if s.startswith("["):
                continue
            toks = s.split()
            # Touchstone 2.0 wraps records: a record is 1 freq + 32 numbers
            if len(toks) >= 3 and _is_num(toks[0]) and len(buf) == 0:
                if _looks_like_freq_start(toks):
                    buf = [float(t) for t in toks]
                else:
                    buf += [float(t) for t in toks]
            else:
                buf += [float(t) for t in toks]
            if len(buf) >= 33:
                freq.append(buf[0])
                arr = np.array(buf[1:33]).reshape(4, 4, 3)[:, :, :2] if len(buf) == 34 else None
                if arr is None:
                    # 32 values = 16 complex pairs
                    vals = np.array(buf[1:33])
                buf = []
    return freq, rows


def _is_num(t):
    try:
        float(t)
        return True
    except Exception:
        return False


def _looks_like_freq_start(toks):
    return True


def load_metrics(path):
    import metrics as M
    f, S, _ = M.read_s4p(path)
    s21 = M.db(S[:, 1, 0]); s41 = M.db(S[:, 3, 0])
    return f, s21, s41


def ensure_sweep(hfss, tag, start, stop, num, only=False):
    names = [s.name for s in hfss.setups[0].sweeps]
    if tag in names:
        return hfss.setups[0].get_sweep(tag)
    sw = hfss.create_linear_count_sweep(
        setup="Setup1", unit="GHz", start_frequency=start, stop_frequency=stop,
        num_of_freq_points=num, name=tag, sweep_type="Discrete",
        save_fields=False, interpolation_tol=0.1)
    if only:
        # A fresh-mesh run has no solved data, so leaving the wide interpolating
        # sweep in place would make `analyze_setup` solve 311 points before the
        # 11 we asked for. Keep only the discrete sweep.
        for name in names:
            if name != tag:
                try:
                    hfss.setups[0].delete_sweep(name)
                    print("dropped sweep:", name)
                except Exception as exc:  # noqa: BLE001
                    print("drop sweep failed:", name, str(exc)[:80])
    return sw


def try_export(hfss, tag, out_noext):
    attempts = []
    try:
        ok = hfss.post.export_touchstone("Setup1", tag, out_noext, renormalization=True,
                                         impedance=50)
        attempts.append(("in-session export_touchstone", bool(ok)))
        if ok:
            return True, attempts
    except Exception as exc:  # noqa: BLE001
        attempts.append(("in-session export_touchstone", f"ERR {str(exc)[:120]}"))
    # fallback: complex solution data
    try:
        data = hfss.post.get_solution_data(
            expressions=["S(2,1)", "S(4,1)", "S(1,1)", "S(3,1)"],
            setup_sweep_name=f"Setup1 : {tag}")
        if data:
            freqs = np.array(data.primary_sweep_values)
            cols = {}
            for k in ("S(2,1)", "S(4,1)", "S(1,1)", "S(3,1)"):
                re = np.array(data.get_expression_data(k, formula="re"))
                im = np.array(data.get_expression_data(k, formula="im"))
                cols[k] = re + 1j * im
            np.savez(out_noext + "_data.npz", f=freqs,
                     s21=cols["S(2,1)"], s41=cols["S(4,1)"],
                     s11=cols["S(1,1)"], s31=cols["S(3,1)"])
            attempts.append(("get_solution_data -> npz", True))
            return True, attempts
        attempts.append(("get_solution_data", "empty"))
    except Exception as exc:  # noqa: BLE001
        attempts.append(("get_solution_data", f"ERR {str(exc)[:120]}"))
    return False, attempts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--work", default="out/disc_work.aedt")
    ap.add_argument("--start", type=float, default=0.83)
    ap.add_argument("--stop", type=float, default=0.93)
    ap.add_argument("--num", type=int, default=11)
    ap.add_argument("--tag", default="Disc1")
    ap.add_argument("--reference", required=True)
    ap.add_argument("--only-sweep", action="store_true",
                    help="delete the project's other sweeps so only the discrete "
                         "band is solved (use on fresh-mesh runs)")
    args = ap.parse_args()

    for ext in (".lock",):
        p = args.work + ext
        if os.path.exists(p):
            os.remove(p)
    if os.path.exists(args.work):
        os.remove(args.work)
    shutil.copy(args.src, args.work)
    print(f"work copy: {args.work}")

    hfss = _aedt()(project=os.path.abspath(args.work), design="Coupler",
                version="2024.2", non_graphical=True, new_desktop=True,
                close_on_exit=False)
    sw = ensure_sweep(hfss, args.tag, args.start, args.stop, args.num,
                      only=args.only_sweep)
    print("setups:", [s.name for s in hfss.setups]); print("sweep:", sw.name if hasattr(sw, "name") else args.tag,
          "freqs:", [round(v, 3) for v in (sw.frequencies if hasattr(sw, "frequencies") else [])])
    ok = hfss.analyze_setup("Setup1")
    print("SOLVE ok:", ok)
    out_noext = os.path.abspath("out/disc_%s_hf" % args.tag)
    got, attempts = try_export(hfss, args.tag, out_noext)
    print("export attempts:", attempts)
    try:
        hfss.save_project()
    except Exception as exc:  # noqa: BLE001
        print("save:", str(exc)[:120])
    hfss.release_desktop(close_projects=True, close_desktop=True)

    if not got:
        print(">>> in-session export failed, reopening fresh session to retry")
        hfss = _aedt()(project=os.path.abspath(args.work), design="Coupler",
                    version="2024.2", non_graphical=True, new_desktop=True,
                    close_on_exit=False)
        got, attempts2 = try_export(hfss, args.tag, out_noext)
        print("reopen export attempts:", attempts2)
        hfss.release_desktop(close_projects=True, close_desktop=True)

    print("exported:", got)
    if got and os.path.exists(out_noext):
        path = out_noext
        print("file:", path, os.path.getsize(path) if os.path.exists(path) else "-")
        f, s21, s41 = load_metrics(path)
        f0, s210, s410 = load_metrics(args.reference)
        print(f"\n{'f/GHz':>7} {'S21 disc':>9} {'S21 interp':>11} {'dS21':>7} "
              f"{'D disc':>8} {'D interp':>9} {'dD':>6}")
        for ff in f:
            i = int(np.argmin(abs(f0 - ff)))
            print(f"{ff:7.3f} {s21[ff==f][0]:9.3f} {s210[i]:11.3f} {s21[ff==f][0]-s210[i]:7.3f} "
                  f"{s21[ff==f][0]-s41[ff==f][0]:8.3f} {s210[i]-s410[i]:9.3f} "
                  f"{(s21[ff==f][0]-s41[ff==f][0])-(s210[i]-s410[i]):6.3f}")


if __name__ == "__main__":
    main()

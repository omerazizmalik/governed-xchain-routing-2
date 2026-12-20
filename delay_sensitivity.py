"""Sensitivity of the router table to committee-relay delay: re-evaluate routers with the relay delays measured
on the multi-chain testbed (testbed2/, p95 about 4 s) instead of the assumed 30 s / 15 s.

Usage: python delay_sensitivity.py --delay 4 --out results/delay4
"""
import argparse, csv, os, sys
import multiprocessing as mp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _set_delay(delay):
    from xchain import params as P
    for i, b in enumerate(P.BRIDGES):
        if b[2] in ("relay", "fastrelay"):
            P.BRIDGES[i] = (b[0], b[1], b[2], float(delay), *b[4:])


def _job(args):
    name, delay, n_per = args
    _set_delay(delay)
    import run_experiments as R
    return R._eval_job((name, 0, None, n_per))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=4.0)
    ap.add_argument("--methods", nargs="+", default=["priced", "cheap", "origin", "oracle"])
    ap.add_argument("--eval-per", type=int, default=3)
    ap.add_argument("--out", default="results/delay4")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with mp.get_context("spawn").Pool(a.workers) as pool:
        rows = [r for rs in pool.map(_job, [(m, a.delay, a.eval_per) for m in a.methods]) for r in rs]
    with open(os.path.join(a.out, "eval.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print("wrote", os.path.join(a.out, "eval.csv"), len(rows), "rows")

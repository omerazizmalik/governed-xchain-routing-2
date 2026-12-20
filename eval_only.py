"""Re-evaluate saved policies and all baselines (incl. the hindsight knapsack) on the evaluation set.

Usage: python eval_only.py --policies results/run2 --out results/run3 --seeds 0 1 2
"""
import argparse, csv, os, shutil, sys
import multiprocessing as mp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_experiments import _eval_job

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--policies", default="results/run2")
    ap.add_argument("--out", default="results/run3")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--eval-per", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for f in os.listdir(a.policies):
        if f.startswith(("policy_", "train_")):
            shutil.copy(os.path.join(a.policies, f), a.out)
    J = [(m, 0, a.out, a.eval_per) for m in ("oracle", "origin", "cheap", "static", "greedy", "priced")]
    J += [(m, s, a.out, a.eval_per) for s in a.seeds for m in ("Governed-RL", "Unconstrained-RL")]
    rows = []
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for r in pool.imap_unordered(_eval_job, J):
            rows += r; print("evaluated", r[0]["method"], r[0]["seed"], flush=True)
    with open(os.path.join(a.out, "eval.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print("done", len(rows))

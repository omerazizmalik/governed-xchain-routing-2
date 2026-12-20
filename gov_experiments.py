"""Governance-layer experiments for Paper 2 (the contribution after the 2026-12-20 reframing).

G1  price of governance: value missed, fees and realized loss vs the exposure budget B^X
G2  guardian detection delay: realized loss when a committee relay is compromised, vs the delay
    before the guardian removes it, for several budgets; compared with the Theorem 3 bound
G3  captured vote: a minority passes a loosening that allows a risky fast relay, which the attacker
    then compromises; loss vs the timelock T_lock, with an honest guardian veto after detect_s

Routers: Greedy+price (the default pluggable router) and Cheapest-fee (a risk-blind router behind
the same shield). Writes gov.csv and gov_summary.md in --out.
"""
import argparse
import csv
import multiprocessing as mp
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

INF = 1e9


def _job(args):
    exp, router, fam, kw, seed, budget, t_lock = args
    from xchain import agents as AG
    from xchain.env import XEnv
    from xchain.workload import make_trace
    tr = make_trace(fam, np.random.default_rng(seed), hours=24, **kw)
    pol = AG.PricedGreedy() if router == "priced" else AG.CheapestFee()
    env = XEnv(shield=True, budget=True, budget_x=budget, t_lock=t_lock)
    s = AG.run_episode(env, tr, pol)
    return dict(exp=exp, router=pol.name, family=fam, attack=kw.get("attack", ""),
                detect_s=kw.get("detect_s", ""), seed=seed, budget=budget, t_lock=t_lock,
                **{k: float(v) for k, v in s.items()})


def jobs(seeds):
    J = []
    for B in (0.25, 0.5, 1.0, 2.0, 4.0, INF):
        for fam, kw in (("X1", {}), ("X2", {}), ("X4", {"attack": "bridge"})):
            for sd in seeds:
                J.append(("G1", "priced", fam, kw, sd, B, 12))
    for B in (0.5, 1.0, 2.0, INF):
        for det in (300, 900, 1800, 3600, None):
            for sd in seeds:
                for router in ("priced", "cheap"):
                    J.append(("G2", router, "X4", {"attack": "bridge", "detect_s": det}, sd, B, 12))
    for tl in (0, 3, 6, 12):
        for sd in seeds:
            for router in ("priced", "cheap"):
                J.append(("G3", router, "X4", {"attack": "capture", "passed": True, "detect_s": 1800,
                                               "target": "relay"}, sd, 1.0, tl))
    return J


def summarize(rows, out):
    import pandas as pd
    d = pd.DataFrame(rows)
    d["budget_s"] = d.budget.map(lambda b: "unlimited" if b >= INF else f"{b:g}")
    L = ["# Governance experiments (Paper 2)", "",
         "Each cell: mean over 3 traces of 24 h. Value units as in the simulator (loan = 100, provenance = 10).", ""]
    g1 = d[d.exp == "G1"].copy()
    g1["scen"] = g1.family + g1.attack
    L += ["## G1 Price of governance (Greedy+price)", "",
          "| Budget per epoch | Scenario | Value missed | Fees $/day | Value lost | Max exposure/epoch |", "|---|---|---|---|---|---|"]
    for (b, sc), x in g1.groupby(["budget", "scen"]):
        L.append(f"| {x.budget_s.iloc[0]} | {sc} | {x.miss_value_rate.mean():.1%} | {x.fee_usd.mean():,.0f} | "
                 f"{x.loss_value.mean():,.0f} | {x.max_epoch_X.mean():.2f} |")
    g2 = d[d.exp == "G2"].copy()
    g2["det"] = g2.detect_s.map(lambda v: "never" if v in ("", None) or (isinstance(v, float) and np.isnan(v)) else f"{int(float(v)) // 60} min")
    L += ["", "## G2 Guardian detection delay, committee relay A to B compromised", "",
          "Theorem 3 bound on value routed over the bridge after compromise: (epochs until removal + 1) x B / r_b, "
          "with r_b = 2e-4 and 5-min epochs.", "",
          "| Router | Budget | Detection | Value lost | Bound |", "|---|---|---|---|---|"]
    for (r, b, det), x in g2.groupby(["router", "budget", "det"], sort=False):
        if det == "never" or b >= INF:
            bound = "none"
        else:
            ep = int(det.split()[0]) * 60 / 300.0
            bound = f"{(np.ceil(ep) + 1) * b / 2e-4:,.0f}"
        L.append(f"| {r} | {x.budget_s.iloc[0]} | {det} | {x.loss_value.mean():,.0f} | {bound} |")
    g3 = d[d.exp == "G3"]
    L += ["", "## G3 Captured vote re-allows the known-compromised A-to-B relay (and doubles the budget); guardian veto after 30 min", "",
          "| Router | Timelock (5-min epochs) | Value lost | Value missed | Max exposure/epoch |", "|---|---|---|---|---|"]
    for (r, tl), x in g3.groupby(["router", "t_lock"]):
        L.append(f"| {r} | {tl} | {x.loss_value.mean():,.0f} | {x.miss_value_rate.mean():.1%} | {x.max_epoch_X.mean():.2f} |")
    open(os.path.join(out, "gov_summary.md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[101, 102, 103])
    ap.add_argument("--out", default="results/gov")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", nargs="+", default=["G1", "G2", "G3"])
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    J = [j for j in jobs(a.seeds) if j[0] in a.only]
    rows = []
    with mp.get_context("spawn").Pool(a.workers) as pool:
        for i, r in enumerate(pool.imap_unordered(_job, J)):
            rows.append(r)
            if i % 20 == 0:
                print(f"{i + 1}/{len(J)}", flush=True)
    with open(os.path.join(a.out, "gov.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    summarize(rows, a.out)
    print("done", len(rows))

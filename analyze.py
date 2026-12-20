"""Summarize results/<run>/eval.csv into a markdown table per scenario and method."""
import csv, sys, os
from collections import defaultdict
import numpy as np

run = sys.argv[1] if len(sys.argv) > 1 else "results/first"
rows = list(csv.DictReader(open(os.path.join(run, "eval.csv"))))
ORDER = ["Origin-only", "Cheapest-fee", "Static-policy", "Greedy", "Greedy+price", "Hindsight-knapsack", "Unconstrained-RL", "Governed-RL"]
METRICS = [("cost_per_req", "cost/req", 4), ("miss_rate", "miss", 3), ("miss_value_rate", "value missed", 3),
           ("mean_latency", "latency s", 1), ("fee_usd", "fees $", 0), ("max_epoch_X", "max X/epoch", 2),
           ("budget_viol_epochs", "over-budget epochs", 1), ("rule_viol", "rule-violating req", 0),
           ("loss_value", "value lost", 0), ("cross_frac", "cross-chain", 2)]


def scen(r):
    s = r["family"]
    if r["attack"]:
        s += "-" + r["attack"] + ("-passed" if r["attack"] == "capture" and r["passed"] == "True" else "")
    return s


g = defaultdict(list)
for r in rows:
    g[(scen(r), r["method"])].append(r)
out = []
for sc in sorted({k[0] for k in g}):
    out.append(f"\n### {sc}\n")
    out.append("| Method | " + " | ".join(m[1] for m in METRICS) + " |")
    out.append("|---" * (len(METRICS) + 1) + "|")
    for m in ORDER:
        rs = g.get((sc, m))
        if not rs:
            continue
        cells = []
        for key, _, d in METRICS:
            v = np.array([float(r[key]) for r in rs])
            cells.append(f"{v.mean():.{d}f}" + (f" ± {v.std(ddof=1):.{d}f}" if key == "cost_per_req" and len(v) > 1 else ""))
        out.append(f"| {m} | " + " | ".join(cells) + " |")
txt = "\n".join(out)
open(os.path.join(run, "summary.md"), "w").write("# Evaluation summary (mean over seeds x traces)\n" + txt + "\n")
print(txt)

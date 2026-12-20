"""Draws governance_tradeoffs.pdf (Fig. price) from xchain_sim/results/gov/gov.csv.
Usage: python make_governance_figure.py [path/to/gov.csv]"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
csv = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "results/gov/gov.csv"
plt.rcParams.update({"font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9, "legend.fontsize": 8,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False,
                     "axes.spines.right": False, "legend.frameon": False, "axes.titlelocation": "left",
                     "pdf.fonttype": 42, "savefig.bbox": "tight"})
d = pd.read_csv(csv)
INF = 1e9
fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 2.7), gridspec_kw=dict(wspace=0.38))

g1 = d[d.exp == "G1"].copy()
g1["scen"] = g1.family + g1.attack.fillna("")
xpos = {0.25: 0.25, 0.5: 0.5, 1.0: 1, 2.0: 2, 4.0: 4, INF: 8}
style = {"X1": ("Benign load", "#8C8C8C", "o"), "X2": ("Exhibition burst", "#1F5FA8", "s"),
         "X4bridge": ("Burst + hacked relay", "#B05A00", "^")}
for sc, (lab, col, mk) in style.items():
    m = g1[g1.scen == sc].groupby("budget").miss_value_rate.agg(["mean", "min", "max"])
    x = np.array([xpos[b] for b in m.index])
    a1.plot(x, 100 * m["mean"], marker=mk, color=col, lw=1.4, ms=4, label=lab)
    a1.fill_between(x, 100 * m["min"], 100 * m["max"], color=col, alpha=0.15, lw=0)
a1.set_xscale("log", base=2)
a1.set_xticks([0.25, 0.5, 1, 2, 4, 8]); a1.set_xticklabels(["0.25", "0.5", "1", "2", "4", "none"])
a1.axvline(1, color="#6B6B6B", lw=0.6, ls=":")
a1.set(xlabel="Exposure budget per 5-min epoch (value units)", ylabel="Value missed (%)",
       title="Missed value falls as the budget grows", ylim=(-2, 38), xlim=(0.2, 10))
a1.legend(loc="upper right")
a1.text(-0.18, 1.02, "a", transform=a1.transAxes, fontweight="bold", fontsize=10)

g2 = d[(d.exp == "G2") & (d.router == "Greedy+price") & d.detect_s.notna()].copy()
g2["det_min"] = g2.detect_s.astype(float) / 60
for b, col, mk in [(0.5, "#9DB9DD", "o"), (1.0, "#1F5FA8", "s"), (2.0, "#0B2E59", "D")]:
    s = g2[g2.budget == b].groupby("det_min").loss_value.mean()
    x = s.index.values
    a2.plot(x, s.values / 1e3, marker=mk, color=col, lw=1.4, ms=4, label=f"budget {b:g}")
    a2.plot(x, (np.ceil(x * 60 / 300) + 1) * b / 2e-4 / 1e3, color=col, lw=0.9, ls="--")
a2.plot([], [], color="#6B6B6B", ls="--", lw=0.9, label="Theorem 3 bound")
a2.set(xlabel="Guardian detection delay (min)", ylabel="Value lost (thousand units)",
       title="Loss stays under the Theorem 3 bound", ylim=(-5, 165), xticks=[5, 15, 30, 60])
a2.legend(loc="upper left")
a2.text(-0.18, 1.02, "b", transform=a2.transAxes, fontweight="bold", fontsize=10)
fig.savefig(HERE / "governance_tradeoffs.pdf")

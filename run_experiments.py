"""Train the governed router (and the unconstrained ablation), then evaluate all methods on held-out traces.

Usage: python run_experiments.py --seeds 0 1 2 --episodes 40 --out results/first
Each (method, seed) training job runs in its own process with one torch thread.
"""
import argparse, json, os, sys, time
import multiprocessing as mp
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

EVAL_SET = [("X1", {}), ("X2", {}), ("X3", {}), ("X4", {"attack": "bridge"}), ("X4", {"attack": "relayer"}),
            ("X4", {"attack": "chainA"}), ("X4", {"attack": "capture", "passed": False}),
            ("X4", {"attack": "capture", "passed": True})]


def eval_traces(n_per=3, seed=9_000):
    from xchain.workload import make_trace
    rng = np.random.default_rng(seed)
    out = []
    for fam, kw in EVAL_SET:
        for i in range(n_per):
            out.append((fam, kw, make_trace(fam, rng, hours=24, **kw)))
    return out


def _train_job(args):
    seed, shield, episodes, out = args
    import torch
    torch.set_num_threads(1)
    from xchain import agents as AG
    hp = dict(AG.HP, episodes=episodes)
    t0 = time.time()
    net, mu, hist = AG.train(seed, shield=shield, budget=shield, hp=hp, log=None)
    tag = ("gov" if shield else "unc") + f"_s{seed}"
    torch.save(net.state_dict(), os.path.join(out, f"policy_{tag}.pt"))
    json.dump(dict(mu=mu, hist=hist, train_s=time.time() - t0), open(os.path.join(out, f"train_{tag}.json"), "w"), default=float)
    return tag


def _eval_job(args):
    name, seed, out, n_per = args
    import torch
    torch.set_num_threads(1)
    from xchain import agents as AG, env as E
    if name in ("Governed-RL", "Unconstrained-RL"):
        tag = ("gov" if name == "Governed-RL" else "unc") + f"_s{seed}"
        net = AG.mlp(E.XEnv.OBS_DIM, AG.P.NA)
        net.load_state_dict(torch.load(os.path.join(out, f"policy_{tag}.pt")))
        pol = AG.DQNRouter(net, name)
        env = E.XEnv(shield=(name == "Governed-RL"), budget=(name == "Governed-RL"))
    else:
        pol = dict(origin=AG.OriginOnly(), cheap=AG.CheapestFee(), static=AG.StaticPolicy(), greedy=AG.Greedy(),
                   priced=AG.PricedGreedy(), oracle=AG.HindsightKnapsack())[name]
        env = E.XEnv(shield=True, budget=name in ("greedy", "priced", "origin", "oracle"))
    rows = []
    for fam, kw, tr in eval_traces(n_per):
        s = AG.run_episode(env, tr, pol)
        rows.append(dict(method=pol.name, seed=seed, family=fam, attack=kw.get("attack", ""),
                         passed=kw.get("passed", ""), **{k: float(v) for k, v in s.items()}))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--episodes", type=int, default=40)
    ap.add_argument("--eval-per", type=int, default=3)
    ap.add_argument("--out", default="results/first")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    ctx = mp.get_context("spawn")
    with ctx.Pool(a.workers) as pool:
        jobs = [(s, sh, a.episodes, a.out) for s in a.seeds for sh in (True, False)]
        for tag in pool.imap_unordered(_train_job, jobs):
            print("trained", tag, flush=True)
        ejobs = [(m, 0, a.out, a.eval_per) for m in ("origin", "cheap", "static", "greedy", "priced")]
        ejobs += [(m, s, a.out, a.eval_per) for s in a.seeds for m in ("Governed-RL", "Unconstrained-RL")]
        rows = []
        for r in pool.imap_unordered(_eval_job, ejobs):
            rows += r
            print("evaluated", r[0]["method"], r[0]["seed"], flush=True)
    import csv
    with open(os.path.join(a.out, "eval.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print("done", len(rows), "rows")

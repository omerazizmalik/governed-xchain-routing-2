"""Router policies: governed Lagrangian Double DQN with the shield, and the baselines of the plan."""
import numpy as np
try:
    import torch
    import torch.nn as nn
except ImportError:      # baselines run without torch
    torch = nn = None
from . import params as P
from .env import XEnv, Batch, BR, ROUTE_HOPS, BR_RISK, BR_FEE, V, VW


def mlp(i, o, h=128):
    return nn.Sequential(nn.Linear(i, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, o))


def run_episode(env, tr, policy, mu_dl=0.0, learner=None):
    """Roll one episode. The policy sees each batch with the env's mask; learner (if given) stores transitions."""
    env.reset(tr)
    prev = None
    while not env.done():
        if hasattr(policy, "plan") and env.t % P.SLOTS_PER_EPOCH == 0:
            policy.plan(env)                       # clairvoyant baseline: plan the epoch ahead
        for bt in env.begin_slot():
            m = env.mask(bt)
            s = env.obs(bt) if (learner is not None or policy.needs_obs) else None
            a = policy.act(env, bt, m, s)
            if not m[a]:
                a = P.STAY if m[P.STAY] else P.DEFER   # executor substitution [M] Sec. 5.1
            r, _ = env.apply(bt, a, mu_dl)
            if learner is not None:
                if prev is not None:
                    learner.store(prev[0], prev[1], prev[2], s, m, 0.0)
                prev = (s, a, r)
        env.end_slot()
    if learner is not None and prev is not None:
        learner.store(prev[0], prev[1], prev[2], prev[0], np.ones(P.NA, bool), 1.0)
    return env.summary()


# ------------------------------------------------------------------ baselines
class Policy:
    needs_obs = False
    name = "base"


class OriginOnly(Policy):
    """Never offloads: stay for flexible requests; fixed-destination requests take the safest allowed route."""
    name = "Origin-only"
    def act(self, env, bt, m, s):
        if m[P.STAY]:
            return P.STAY
        return _safest(env, bt, m)


def _safest(env, bt, m):
    best, bv = P.DEFER, np.inf
    for a in np.flatnonzero(m[2:]) + 2:
        rr = 1 - np.prod([1 - BR_RISK[b] for b in ROUTE_HOPS[a - 2]])
        if rr < bv:
            best, bv = a, rr
    return best


class CheapestFee(Policy):
    """Lowest fee among rule-compliant actions; ignores risk and the exposure budget."""
    name = "Cheapest-fee"
    def act(self, env, bt, m, s):
        mm = m                      # the executor's mask: shield, plus the budget when the env enforces it
        best, bv = P.DEFER, np.inf
        for a in np.flatnonzero(mm):
            if a == P.DEFER: continue
            f = env.action_outcome(bt, a)["F"]
            if f < bv: best, bv = a, f
        return best


class StaticPolicy(Policy):
    """xRoute-style hand-written policies per class; rule-compliant, budget-unaware."""
    name = "Static-policy"
    def act(self, env, bt, m, s):
        mm = m                      # the executor's mask: shield, plus the budget when the env enforces it
        name = P.CLASSES[bt.q]["name"]
        pref = []
        if name == "loan_transfer":
            pref = ["light", "relay"]
        elif name.startswith("provenance"):
            pref = ["relay", "light"]
        elif name == "visitor_reward" and env.util[bt.o] > 0.9:
            pref = ["relay"]
        if not pref and mm[P.STAY]:
            return P.STAY
        for kind in pref:
            for a in np.flatnonzero(mm[2:]) + 2:
                hops = ROUTE_HOPS[a - 2]
                if len(hops) == 1 and BR[hops[0]][2] == kind:
                    return a
        return P.STAY if mm[P.STAY] else _safest(env, bt, mm)


class Greedy(Policy):
    """Minimizes the immediate weighted cost plus the deadline penalty under the full shield."""
    name = "Greedy"
    def __init__(self, mu_dl=10.0):
        self.mu_dl = mu_dl
    def act(self, env, bt, m, s):
        best, bv = P.DEFER, np.inf
        for a in np.flatnonzero(m):
            if a == P.DEFER: continue
            c, miss, _ = env.req_cost(bt, env.action_outcome(bt, a))
            v = c + self.mu_dl * miss * VW[bt.q]
            if v < bv: best, bv = a, v
        return best


class PricedGreedy(Greedy):
    """Greedy with a fixed shadow price lam on exposure (a dual-price heuristic): cost + mu*miss + lam*X."""
    def __init__(self, lam=100.0, mu_dl=10.0):
        super().__init__(mu_dl); self.lam = lam; self.name = "Greedy+price"
    def act(self, env, bt, m, s):
        best, bv = P.DEFER, np.inf
        for a in np.flatnonzero(m):
            if a == P.DEFER: continue
            out = env.action_outcome(bt, a)
            c, miss, _ = env.req_cost(bt, out)
            v = c + self.mu_dl * miss * VW[bt.q] + self.lam * out["X"]
            if v < bv: best, bv = a, v
        return best


class HindsightKnapsack(Policy):
    """Clairvoyant reference: at each epoch boundary it sees the epoch's arrivals and network state ahead
    of time (by simulating a copy of the environment with the budget lifted), and solves the epoch's
    exposure knapsack [M] Sec. Algorithms. Each batch is an item: its best action a* versus its best
    lowest-exposure action; gain = drop in cost plus value-weighted deadline penalty, weight = extra
    exposure. Items are taken by gain per unit of exposure until B^X is spent (near-optimal when items are
    small relative to the budget). It then executes a* for the chosen batches and the low-exposure action
    for the rest, behind the live shield. Congestion feedback of the plan is only approximate, so this is
    a strong reference, not a proven lower bound."""
    name = "Hindsight-knapsack"

    def __init__(self, mu_dl=10.0):
        self.mu_dl = mu_dl
        self.chosen = set()

    def _score(self, env, bt, m):
        """(best action, its score, its exposure, safe action, safe score, safe exposure)."""
        opts = []
        for a in np.flatnonzero(m):
            if a == P.DEFER:
                continue
            out = env.action_outcome(bt, a)
            c, miss, _ = env.req_cost(bt, out)
            opts.append((c + self.mu_dl * miss * VW[bt.q], out["X"], a))
        if not opts:
            return None
        best = min(opts)
        xmin = min(o[1] for o in opts)
        safe = min(o for o in opts if o[1] <= xmin + 1e-15)
        return best[2], best[0], best[1], safe[2], safe[0], safe[1]

    def plan(self, env):
        import copy
        sim = copy.copy(env)
        for k in ("qc", "qb", "util", "util_ema", "inbound", "local", "rate_ema"):
            setattr(sim, k, getattr(env, k).copy())
        sim.gov = env.gov.copy(); sim.pending_gov = list(env.pending_gov)
        sim.deferred = [Batch(b.q, b.o, b.sens, b.n, b.age) for b in env.deferred]
        sim.log = copy.deepcopy(env.log)
        sim.order_rng = np.random.default_rng(env.t + 7)
        sim.use_budget = False
        items, base_x = [], 0.0
        t0 = env.t
        for _ in range(P.SLOTS_PER_EPOCH):
            if sim.done():
                break
            for bt in sim.begin_slot():
                m = sim.mask(bt)
                sc = self._score(sim, bt, m)
                if sc is None:
                    sim.apply(bt, P.DEFER); continue
                a, sa, xa, a0, s0, x0 = sc
                key = (sim.t - t0, bt.q, bt.o, bt.sens)
                base_x += bt.n * x0
                if a != a0 and xa > x0:
                    items.append(((s0 - sa) * bt.n / max((xa - x0) * bt.n, 1e-15), (xa - x0) * bt.n, key))
                sim.apply(bt, a)
            sim.end_slot()
        cap = env.gov.budget - base_x
        self.chosen, self.t0 = set(), t0
        for ratio, w, key in sorted(items, reverse=True):
            if ratio <= 0:
                break
            if w <= cap:
                self.chosen.add(key); cap -= w

    def act(self, env, bt, m, s):
        sc = self._score(env, bt, m)
        if sc is None:
            return P.DEFER
        a, _, _, a0, _, _ = sc
        return a if (env.t - self.t0, bt.q, bt.o, bt.sens) in self.chosen else a0


# ------------------------------------------------------------------ learner
class DQNRouter(Policy):
    needs_obs = True
    def __init__(self, net, name="Governed-RL"):
        self.net, self.name = net, name
    def act(self, env, bt, m, s):
        with torch.no_grad():
                q = self.net(torch.from_numpy(s)).numpy()
        return int(np.argmax(np.where(m, q, -np.inf)))


class Learner(Policy):
    needs_obs = True
    def __init__(self, seed, hp):
        self.hp = hp
        self.rng = np.random.default_rng(seed); torch.manual_seed(seed)
        D = XEnv.OBS_DIM
        self.q, self.qt = mlp(D, P.NA), mlp(D, P.NA)
        self.qt.load_state_dict(self.q.state_dict())
        self.opt = torch.optim.Adam(self.q.parameters(), lr=hp["lr"])
        N = hp["buffer"]
        self.S = np.zeros((N, D), np.float32); self.S2 = np.zeros((N, D), np.float32)
        self.A = np.zeros(N, np.int64); self.R = np.zeros(N, np.float32); self.Dn = np.zeros(N, np.float32)
        self.M2 = np.zeros((N, P.NA), bool)
        self.i = self.size = self.steps = 0
        self.eps = 1.0

    def act(self, env, bt, m, s):
        if self.rng.random() < self.eps:
            return int(self.rng.choice(np.flatnonzero(m)))
        with torch.no_grad():
            q = self.q(torch.from_numpy(s)).numpy()
        return int(np.argmax(np.where(m, q, -np.inf)))

    def store(self, s, a, r, s2, m2, done):
        i = self.i
        self.S[i], self.A[i], self.R[i], self.S2[i], self.M2[i], self.Dn[i] = s, a, r, s2, m2, done
        self.i = (i + 1) % len(self.A); self.size = min(self.size + 1, len(self.A))
        self.steps += 1
        if self.size >= self.hp["warmup"] and self.steps % self.hp["train_every"] == 0:
            self._update()
        if self.steps % self.hp["target_every"] == 0:
            self.qt.load_state_dict(self.q.state_dict())

    def _update(self):
        idx = self.rng.integers(0, self.size, self.hp["batch"])
        s, s2 = torch.from_numpy(self.S[idx]), torch.from_numpy(self.S2[idx])
        a, r = torch.from_numpy(self.A[idx]), torch.from_numpy(self.R[idx])
        d, m2 = torch.from_numpy(self.Dn[idx]), torch.from_numpy(self.M2[idx])
        with torch.no_grad():
            qn = self.q(s2).masked_fill(~m2, -1e9)
            a2 = qn.argmax(1, keepdim=True)
            y = r + self.hp["gamma"] * (1 - d) * self.qt(s2).gather(1, a2).squeeze(1)
        qv = self.q(s).gather(1, a.unsqueeze(1)).squeeze(1)
        loss = nn.functional.smooth_l1_loss(qv, y)
        self.opt.zero_grad(); loss.backward()
        nn.utils.clip_grad_norm_(self.q.parameters(), 10.0); self.opt.step()


HP = dict(gamma=0.99, lr=3e-4, buffer=200_000, batch=64, warmup=2000, train_every=2, target_every=2000,
          episodes=40, eps_end=0.05, eps_frac=0.6, eta_mu=2.0, train_hours=12.0)


def train(seed, shield=True, budget=True, hp=HP, log=print):
    """Lagrangian Double DQN with the shielded mask (or none, for the unconstrained ablation)."""
    from .workload import make_trace
    rng = np.random.default_rng(seed)
    L = Learner(seed, hp)
    env = XEnv(shield=shield, budget=budget)
    mu_dl = 1.0
    hist = []
    for ep in range(hp["episodes"]):
        L.eps = max(hp["eps_end"], 1.0 - ep / (hp["episodes"] * hp["eps_frac"]))
        fam = rng.choice(["X1", "X2", "X2", "X3", "X4"])
        kw = dict(attack=rng.choice(["bridge", "relayer", "chainA"])) if fam == "X4" else {}
        tr = make_trace(fam, rng, hours=hp["train_hours"], **kw)
        summ = run_episode(env, tr, L, mu_dl, learner=L)
        mu_dl = max(0.0, mu_dl + hp["eta_mu"] * (summ["miss_value_rate"] - P.EPS_DEADLINE))
        hist.append(dict(ep=ep, fam=str(fam), mu=mu_dl, **summ))
        if log and ep % 5 == 0:
            log(f"ep {ep} {fam} cost {summ['cost_per_req']:.4f} miss {summ['miss_rate']:.3f} missV {summ['miss_value_rate']:.3f} mu {mu_dl:.2f} eps {L.eps:.2f}")
    return L.q, mu_dl, hist

"""Slot-level multi-chain environment with bridges, governance and the shield (formal_model.tex)."""
import numpy as np
from . import params as P

ROUTE_SRC = np.array([r[0] for r in P.ROUTES])
ROUTE_DST = np.array([r[1] for r in P.ROUTES])
ROUTE_HOPS = [r[2] for r in P.ROUTES]
BR = P.BRIDGES
BR_DELAY = np.array([b[3] for b in BR]); BR_FEE = np.array([b[4] for b in BR])
BR_RISK = np.array([b[5] for b in BR]); BR_CAP = np.array([b[6] for b in BR])
V = np.array([c["v"] for c in P.CLASSES]); VW = V / P.V_BAR; DL = np.array([c["dl"] for c in P.CLASSES])
DEST = [c["dest"] for c in P.CLASSES]
NR = len(P.ROUTES)
ROUTE_BR = np.zeros((NR, P.NB), bool)
for _r, _h in enumerate(ROUTE_HOPS):
    ROUTE_BR[_r, list(_h)] = True
ROUTE_RISK = np.array([1 - np.prod([1 - BR_RISK[b] for b in h]) for h in ROUTE_HOPS])
ROUTE_PERM = np.array([all(P.PERMISSIONED[c] for c in [r[0], r[1]] + [BR[b][1] for b in r[2]]) for r in P.ROUTES])


import math


def lognorm(x, lo, hi):
    v = (math.log(max(x, lo)) - math.log(lo)) / (math.log(hi) - math.log(lo))
    return 0.0 if v < 0 else (1.0 if v > 1 else v)


class Gov:
    """Rule set G = (w, B^X, allowed bridges, allowed chains, F^min) [M] Eq. (rule-set)."""
    def __init__(self):
        self.w = P.W_BALANCED.copy()
        self.budget = P.BUDGET_X
        self.bridges = P.DEFAULT_ALLOWED.copy()
        self.chains = np.ones(P.NC, bool)
        self.fmin = P.FMIN.copy()

    def copy(self):
        g = Gov(); g.w = self.w.copy(); g.budget = self.budget; g.bridges = self.bridges.copy()
        g.chains = self.chains.copy(); g.fmin = self.fmin.copy(); return g


class Batch:
    __slots__ = ("q", "o", "sens", "n", "age")
    def __init__(self, q, o, sens, n, age=0.0):
        self.q, self.o, self.sens, self.n, self.age = q, o, sens, n, age


class XEnv:
    OBS_DIM = P.NQ + 3 + 1 + 1 + 1 + 3 + 4 * P.NC + 4 * P.NB + 2 + 2 + P.NQ

    def __init__(self, shield=True, budget=True, budget_x=None, t_lock=None):
        self.use_shield, self.use_budget = shield, budget
        self.budget_x = budget_x                          # override of the voted budget B^X
        self.t_lock = P.T_LOCK_EPOCHS if t_lock is None else t_lock

    # ------------------------------------------------------------ episode control
    def reset(self, tr, gov=None):
        self.tr, self.n = tr, tr["n"]
        self.order_rng = np.random.default_rng(tr.get("order_seed", 0))
        self.gov = gov.copy() if gov is not None else Gov()
        if self.budget_x is not None:
            self.gov.budget = self.budget_x
        for b in tr.get("init_removed", []):
            self.gov.bridges[b] = False
        self.pending_gov = []            # (effective_slot, Gov)
        self.t = 0
        self.qc = np.zeros(P.NC)         # chain backlog (tx)
        self.qb = np.zeros(P.NB)         # bridge backlog (msg)
        self.util = np.full(P.NC, 0.5)
        self.util_ema = np.full(P.NC, 0.5)
        self.inbound = np.zeros((P.NC, self.n + 400))   # deliveries scheduled per slot
        self.local = np.zeros(P.NC)      # executions submitted this slot
        self.X = 0.0
        self.deferred = []
        self.rate_ema = np.zeros(P.NQ)
        self.log = dict(cost=0.0, n=0, miss=0, lat=0.0, fee=0.0, energy=0.0, loss=0.0, rule_viol=0,
                        x_epochs=[], cross=0, defer=0, miss_value=0.0, value=0.0,
                        cls_n=np.zeros(P.NQ), cls_miss=np.zeros(P.NQ))
        return self

    def done(self):
        return self.t >= self.n

    def _epoch_boundary(self):
        if self.t % P.SLOTS_PER_EPOCH:
            return
        if self.t > 0:
            self.log["x_epochs"].append(self.X)
        self.X = 0.0
        # governance: an event finalized during the last epoch is read at this boundary [M] Thm. 3;
        # a tightening applies now, a loosening only after the timelock
        for (slot, kind, payload) in self.tr["gov_events"]:
            if self.t - P.SLOTS_PER_EPOCH < slot <= self.t:
                delay = self.t_lock * P.SLOTS_PER_EPOCH if kind == "loosen" else 0
                if kind == "veto":                       # guardian veto cancels pending loosenings
                    self.pending_gov = [e for e in self.pending_gov if e[1] != "loosen"]
                self.pending_gov.append((self.t + delay, kind, payload))
        keep = []
        for (eff, kind, payload) in self.pending_gov:
            if eff > self.t:
                keep.append((eff, kind, payload)); continue
            if kind in ("remove_bridge", "veto"):
                self.gov.bridges[payload] = False
            elif kind == "loosen":
                self.gov.bridges[:] = True
                self.gov.budget = 2 * self.gov.budget
        self.pending_gov = keep

    def begin_slot(self):
        """Return the batches to decide in this slot."""
        self._epoch_boundary()
        t, tr = self.t, self.tr
        arr, sens = tr["arrivals"][:, :, t], tr["sens"][:, :, t]
        self.rate_ema = 0.9 * self.rate_ema + 0.1 * arr.sum(1) / P.SLOT_S
        merged = {}
        for b in self.deferred:                       # deferred requests of one kind wait as one batch
            k = (b.q, b.o, b.sens)
            if k in merged:
                m = merged[k]; m.age = (m.age * m.n + b.age * b.n) / (m.n + b.n); m.n += b.n
            else:
                merged[k] = b
        out = list(merged.values())
        self.deferred = []
        for q in range(P.NQ):
            for o in range(P.NC):
                ns, nn = int(sens[q, o]), int(arr[q, o] - sens[q, o])
                if ns: out.append(Batch(q, o, 1, ns))
                if nn: out.append(Batch(q, o, 0, nn))
        self.local[:] = 0.0
        if self.order_rng is not None:                  # batches of a slot reach the router in random order
            self.order_rng.shuffle(out)
        return out

    # ------------------------------------------------------------ chain and bridge state
    def chain_mu(self, j):
        return P.PROTO[self.tr["proto"][j, self.t]][1]

    def chain_dfin(self, j):
        return P.PROTO[self.tr["proto"][j, self.t]][0]

    def chain_wait(self, j):
        mu = self.chain_mu(j)
        u = min(self.util[j], 0.98)
        return self.qc[j] / mu + u / (2 * mu * (1 - u))

    def chain_fee(self, j):
        return P.FEE_BASE[j] * np.exp(P.FEE_CONGESTION_K[j] * min(1.0, max(0.0, self.util_ema[j] - 0.5)))

    def bridge_delay(self, b):
        return BR_DELAY[b] * self.tr["bridge_delay_mult"][b, self.t] + self.qb[b] / BR_CAP[b]

    # ------------------------------------------------------------ actions
    def action_outcome(self, bt, a):
        """Per-request latency, fee, energy, scored exposure and realized loss of action a.

        Flexible requests are submitted by the platform gateway to any chain. A route action for a
        flexible request means: execute on the route's source chain j and sync the result to the home
        chain o over the route (one Merkle-root message per batch); the user-facing latency is the
        execution on j. Fixed-destination requests hold state on o that must move to the destination:
        a route action emits a message on o and delivers it over the route.
        """
        q, o = bt.q, bt.o
        if a == P.DEFER:
            return dict(L=P.SLOT_S, F=0.0, E=0.0, X=0.0, loss=0.0, exe=o, hops=(), dst=o)
        if a == P.STAY:
            L = self.chain_dfin(o) + self.chain_wait(o)
            return dict(L=L, F=self.chain_fee(o), E=P.ENERGY_J[o], X=0.0, loss=0.0, exe=o, hops=(), dst=o)
        r = a - 2
        hops, src, dst = ROUTE_HOPS[r], ROUTE_SRC[r], ROUTE_DST[r]
        bridge_L = sum(self.bridge_delay(b) for b in hops) + (self.chain_dfin(BR[hops[0]][1]) if len(hops) == 2 else 0.0)
        sync_fee = sum(BR_FEE[b] for b in hops) / max(bt.n, 1)          # one message per batch
        rr = ROUTE_RISK[r]
        comp = any(self.tr["compromised"][b, self.t] for b in hops)
        if DEST[q] is None:                                              # execute on src, sync to home o
            L = self.chain_dfin(src) + self.chain_wait(src)
            F = self.chain_fee(src) + sync_fee + self.chain_fee(dst) / max(bt.n, 1)
            E = P.ENERGY_J[src] + P.RELAYER_J * len(hops) / max(bt.n, 1)
            exe = src
        else:                                                            # move state from o to dst
            L = self.chain_dfin(o) + self.chain_wait(o) + bridge_L + self.chain_dfin(dst) + self.chain_wait(dst)
            F = self.chain_fee(o) + BR_FEE[list(hops)].sum() + self.chain_fee(dst)
            E = P.ENERGY_J[o] + P.ENERGY_J[dst] + P.RELAYER_J * len(hops)
            exe = dst
        return dict(L=L, F=F, E=E, X=V[q] * rr, loss=V[q] if comp else 0.0, exe=exe, hops=hops, dst=dst,
                    bridge_L=bridge_L)

    def applicable(self, bt):
        m = np.zeros(P.NA, bool)
        m[P.DEFER] = True
        d = DEST[bt.q]
        if d is None:
            m[P.STAY] = True
            m[2:] = (ROUTE_DST == bt.o) & (ROUTE_SRC != bt.o)
        else:
            m[P.STAY] = d == bt.o
            m[2:] = (ROUTE_SRC == bt.o) & (ROUTE_DST == d)
        return m

    def rule_ok(self, bt, a):
        """Hard rules (H1)-(H4) of the rule set in force [M] Sec. 4."""
        if a in (P.STAY, P.DEFER):
            return True
        r = a - 2
        hops, dst = ROUTE_HOPS[r], ROUTE_DST[r]
        exe = ROUTE_SRC[r] if DEST[bt.q] is None else dst
        if not (self.gov.chains[exe] or exe == bt.o):
            return False
        if not all(self.gov.bridges[b] for b in hops):
            return False
        if bt.sens:
            chains = [bt.o, dst] + [BR[b][1] for b in hops]
            if not all(P.PERMISSIONED[c] for c in chains):
                return False
        if P.WORST_FIN[exe] < self.gov.fmin[bt.q]:
            return False
        return True

    def mask(self, bt, shield=None, budget=None):
        shield = self.use_shield if shield is None else shield
        budget = self.use_budget if budget is None else budget
        m = self.applicable(bt)
        r = m[2:]
        if shield:
            g = self.gov
            exe = ROUTE_SRC if DEST[bt.q] is None else ROUTE_DST
            ok = (g.chains[exe] | (exe == bt.o)) & ~(ROUTE_BR & ~g.bridges[None, :]).any(1)
            ok &= P.WORST_FIN[exe] >= g.fmin[bt.q]
            if bt.sens:
                ok &= ROUTE_PERM
            r &= ok
        if budget:
            r &= self.X + bt.n * V[bt.q] * ROUTE_RISK <= self.gov.budget + 1e-12
        m[2:] = r
        if m[[P.STAY] + list(range(2, P.NA))].any():
            m[P.DEFER] = False            # deferral is the executor's fallback only [M] Sec. 5.1
        return m

    def req_cost(self, bt, out, mu_dl=0.0):
        w = self.gov.w
        L = min(out["L"] + bt.age, P.LAT_CAP)
        c = (w[0] * lognorm(L, *P.L_BOUNDS) + w[1] * lognorm(out["F"], *P.F_BOUNDS)
             + w[2] * lognorm(out["E"], *P.E_BOUNDS) + w[3] * (lognorm(out["X"], *P.X_BOUNDS) if out["X"] > 0 else 0.0))
        miss = float(L > DL[bt.q])
        return c, miss, L

    def apply(self, bt, a, mu_dl=0.0):
        """Execute action a for batch bt; return (reward, info)."""
        out = self.action_outcome(bt, a)
        lg = self.log
        if a == P.DEFER:
            self.deferred.append(Batch(bt.q, bt.o, bt.sens, bt.n, bt.age + P.SLOT_S))
            lg["defer"] += bt.n
            c, miss, L = self.req_cost(bt, out)
            return -(bt.n * (self.gov.w[0] * 0.02)) / 100.0, dict(out, defer=True)
        if not self.rule_ok(bt, a):
            lg["rule_viol"] += bt.n
        c, miss, L = self.req_cost(bt, out)
        self.X += bt.n * out["X"]
        if a == P.STAY:
            self.local[bt.o] += bt.n
        elif DEST[bt.q] is None:
            lg["cross"] += bt.n
            self.local[out["exe"]] += bt.n                      # execution load on the chosen chain
            for b in out["hops"]:
                self.qb[b] += 1                                 # one sync message per batch
            arrive = self.t + int(np.ceil(out["bridge_L"] / P.SLOT_S))
            self.inbound[bt.o, min(arrive, self.inbound.shape[1] - 1)] += 1
        else:
            lg["cross"] += bt.n
            self.local[bt.o] += bt.n                            # emission on the origin chain
            arrive = self.t + int(np.ceil((out["L"] - self.chain_wait(out["dst"])) / P.SLOT_S))
            self.inbound[out["dst"], min(arrive, self.inbound.shape[1] - 1)] += bt.n
            for b in out["hops"]:
                self.qb[b] += bt.n
        lg["cost"] += bt.n * c; lg["n"] += bt.n; lg["miss"] += bt.n * miss; lg["lat"] += bt.n * L
        lg["fee"] += bt.n * out["F"]; lg["energy"] += bt.n * out["E"]; lg["loss"] += bt.n * out["loss"]
        lg["value"] += bt.n * V[bt.q]; lg["miss_value"] += bt.n * V[bt.q] * miss
        lg["cls_n"][bt.q] += bt.n; lg["cls_miss"][bt.q] += bt.n * miss
        reward = -(bt.n * (c + mu_dl * miss * VW[bt.q])) / 100.0
        return reward, dict(out, c=c, miss=miss, L=L)

    def end_slot(self):
        t = self.t
        for j in range(P.NC):
            mu = self.chain_mu(j)
            bg = self.tr["bg"][t] if j == P.A else 0.0
            arrivals = self.local[j] + self.inbound[j, t] + bg * P.SLOT_S
            cap = mu * P.SLOT_S
            demand = self.qc[j] + arrivals
            self.qc[j] = max(0.0, demand - cap)
            self.util[j] = arrivals / cap
            self.util_ema[j] = (1 - P.FEE_EMA) * self.util_ema[j] + P.FEE_EMA * min(self.util[j], 2.0)
        cap_b = BR_CAP * P.SLOT_S / self.tr["bridge_delay_mult"][:, t]
        self.qb = np.maximum(0.0, self.qb - cap_b)
        self.t += 1
        if self.t == self.n:
            self.log["x_epochs"].append(self.X)
            lg = self.log
            for b in self.deferred:
                lg["n"] += b.n; lg["miss"] += b.n; lg["lat"] += b.n * P.LAT_CAP
                lg["cost"] += b.n * self.gov.w[0]
                lg["value"] += b.n * V[b.q]; lg["miss_value"] += b.n * V[b.q]
                lg["cls_n"][b.q] += b.n; lg["cls_miss"][b.q] += b.n
            lg["unserved"] = sum(b.n for b in self.deferred)

    # ------------------------------------------------------------ observation
    def obs(self, bt):
        q1 = np.zeros(P.NQ); q1[bt.q] = 1
        o1 = np.zeros(P.NC); o1[bt.o] = 1
        d1 = np.zeros(P.NC)
        if DEST[bt.q] is not None: d1[DEST[bt.q]] = 1
        chains = []
        for j in range(P.NC):
            chains += [min(self.util[j], 2.0) / 2.0, lognorm(self.chain_wait(j) + self.chain_dfin(j), *P.L_BOUNDS),
                       lognorm(self.chain_fee(j), *P.F_BOUNDS), P.FIN_STRENGTH[self.tr["proto"][j, self.t]] / 2.0]
        br = []
        for b in range(P.NB):
            br += [lognorm(self.bridge_delay(b), *P.L_BOUNDS), min(self.qb[b] / (BR_CAP[b] * 60), 1.0),
                   float(self.gov.bridges[b]), lognorm(BR_RISK[b], 1e-7, 1e-1)]
        hour = (self.t * P.SLOT_S / 3600.0) % 24
        x = np.concatenate([q1, o1, [bt.sens, np.log1p(bt.n) / 6.0, min(bt.age / DL[bt.q], 2.0)], d1, chains, br,
                            [max(0.0, 1 - self.X / max(self.gov.budget, 1e-9)),
                             1 - (self.t % P.SLOTS_PER_EPOCH) / P.SLOTS_PER_EPOCH,
                             np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)],
                            np.log1p(self.rate_ema) / 5.0])
        return x.astype(np.float32)

    def summary(self):
        lg = self.log; n = max(lg["n"], 1)
        xe = np.array(lg["x_epochs"]) if lg["x_epochs"] else np.zeros(1)
        return dict(cost_per_req=lg["cost"] / n, miss_rate=lg["miss"] / n, miss_value_rate=lg["miss_value"] / max(lg["value"], 1e-9),
                    mean_latency=lg["lat"] / n, fee_usd=lg["fee"] / 100.0, energy_kj=lg["energy"] / 1000.0,
                    loss_value=lg["loss"], rule_viol=lg["rule_viol"], cross_frac=lg["cross"] / n,
                    max_epoch_X=float(xe.max()), budget_viol_epochs=int((xe > self.gov.budget * 1.0001).sum()),
                    requests=lg["n"], unserved=lg.get("unserved", 0),
                    **{f"miss_{c['name']}": float(lg["cls_miss"][q] / max(lg["cls_n"][q], 1)) for q, c in enumerate(P.CLASSES)})

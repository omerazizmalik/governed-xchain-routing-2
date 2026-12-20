"""Exogenous traces: arrivals per slot, public-chain background load, chain protocol schedule,
bridge events and the governance timeline (Paper 2, Sections 2-3 of formal_model.tex)."""
import numpy as np
from . import params as P


def _ar1(rng, n, sigma=0.15, phi=0.9):
    z = np.zeros(n)
    e = rng.normal(0, sigma * np.sqrt(1 - phi ** 2), n)
    for t in range(1, n):
        z[t] = phi * z[t - 1] + e[t]
    return np.exp(z - sigma ** 2 / 2)


def _diurnal(n, amp, peak_hour=15.0):
    t = np.arange(n) * P.SLOT_S / 3600.0
    return 1 + amp * np.cos(2 * np.pi * (t - peak_hour) / 24.0)


def _burst(rng, n, start, peak):
    """Linear ramp, plateau, exponential decay (as AURORA's exhibition burst), in slots."""
    ramp = int(rng.integers(60, 180) * 60 / P.SLOT_S / 2)      # 30-90 min
    plateau = int(rng.integers(120, 240) * 60 / P.SLOT_S)      # 2-4 h
    tau = 3600.0 / P.SLOT_S
    x = np.zeros(n)
    for t in range(start, n):
        d = t - start
        x[t] = peak * (d + 1) / ramp if d < ramp else (peak if d < ramp + plateau else peak * np.exp(-(d - ramp - plateau) / tau))
    return x


def make_trace(family, rng, hours=24.0, **kw):
    """family:
    X1 benign diurnal; X2 cross-institution exhibition (visitor burst on A plus loan and provenance
    bursts); X3 sensitive-heavy mix; X4 adversarial (kw attack in {bridge, relayer, chainA, capture}).
    """
    n = int(hours * 3600 / P.SLOT_S)
    rate = P.BASE_RATE[:, :, None] * _diurnal(n, 0.5)[None, None, :]
    info = {"family": family, "n": n}
    sens_scale = 1.0
    if family in ("X2", "X4"):
        s = int(rng.integers(int(0.25 * n), int(0.45 * n)))
        info["burst_start"] = s
        rate[1, P.A] += _burst(rng, n, s, rng.uniform(60.0, 80.0))          # 6,000-8,000 visitors
        rate[2, P.A] += _burst(rng, n, s, rng.uniform(2.0, 4.0))            # visitors check objects in the gallery
        rate[3, P.A] += _burst(rng, n, s, rng.uniform(3.0, 6.0))            # partners audit the loaned objects
        rate[4, P.B] += _burst(rng, n, s + int(rng.integers(0, 40)), rng.uniform(0.6, 1.0))
    if family == "X3":
        sens_scale = 2.0
    rate = rate * _ar1(rng, n)[None, None, :]
    arrivals = rng.poisson(rate * P.SLOT_S)                                 # (NQ, NC, n)
    sens = rng.binomial(arrivals, np.clip(np.array([c["sens"] for c in P.CLASSES])[:, None, None] * sens_scale, 0, 1))
    bg = P.A_BACKGROUND * _diurnal(n, P.A_BACKGROUND_AMP) * _ar1(rng, n, 0.1)

    # chain protocol schedule (decoupled design: each chain's own controller, exogenous to the router)
    proto = np.array([[P.CHAIN_PROTO[j]] * n for j in range(P.NC)], dtype=object)
    bridge_delay_mult = np.ones((P.NB, n))
    compromised = np.zeros((P.NB, n), bool)
    gov_events = []          # (slot, kind, payload)
    init_removed = []        # bridges off the allow-list at the start
    if family == "X4":
        attack = kw.get("attack", "bridge")
        info["attack"] = attack
        s = info["burst_start"] + int(rng.integers(0, 120))
        if attack == "bridge":
            # committee relay A->B compromised; detected and removed by the guardian after a delay
            b = 0
            compromised[b, s:] = True
            detect = None if kw.get("detect_s", 900) is None else int(kw.get("detect_s", 900) / P.SLOT_S)
            if detect is not None:
                gov_events.append((s + detect, "remove_bridge", b))
            info.update(compromise_start=s, guardian_slot=None if detect is None else s + detect, bridge=b)
        elif attack == "relayer":
            dur = int(3 * 3600 / P.SLOT_S)
            bridge_delay_mult[4, s:s + dur] = 10.0         # B->C relay censors/delays
            info.update(delay_start=s, delay_end=s + dur)
        elif attack == "chainA":
            dur = int(4 * 3600 / P.SLOT_S)
            proto[P.A, s:s + dur] = "PoS"                  # AURORA on A exits PBFT under a seat attack
            info.update(attack_start=s, attack_end=s + dur)
        elif attack == "capture":
            # a minority proposes adding a cheap, risky bridge and doubling the budget; the quorum fails.
            # if it passes, the attacker compromises the newly allowed fast relay (bridge 10); an honest
            # guardian vetoes once it detects the proposal's intent (kw detect_s), which cancels any
            # pending loosening and removes the bridge
            # target "relay": the committee relay A->B is known to be compromised and was removed earlier;
            # the captured vote re-allows every bridge, including it.
            info.update(proposal_slot=s, passed=bool(kw.get("passed", False)))
            target = 0 if kw.get("target") == "relay" else 10
            if target == 0:
                init_removed.append(0)
                compromised[0, :] = True
            if kw.get("passed", False):
                gov_events.append((s, "loosen", None))
                compromised[target, s:] = True
                if kw.get("detect_s") is not None:
                    gov_events.append((s + int(kw["detect_s"] / P.SLOT_S), "veto", target))
    return dict(order_seed=int(rng.integers(1 << 31)), arrivals=arrivals, sens=sens, bg=bg, proto=proto, bridge_delay_mult=bridge_delay_mult,
                compromised=compromised, gov_events=gov_events, init_removed=init_removed, info=info, n=n)

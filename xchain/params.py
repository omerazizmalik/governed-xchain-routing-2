"""Simulator constants for Paper 2, each with its source.

Tags:
  [T]  AURORA testbed measurement (AURORA/testbed/results, 2026-12-19)
  [M]  Paper 2 formal model (paper2/formal_model.tex)
  [AU] AURORA simulator / manuscript
  [A]  modelling assumption for this simulator; to be checked on the multi-chain testbed
"""
import numpy as np

# ---------------------------------------------------------------- time
SLOT_S = 30.0                    # [A] router decision slot delta
EPOCH_S = 300.0                  # [AU] epoch length Delta (same as AURORA)
SLOTS_PER_EPOCH = int(EPOCH_S / SLOT_S)
SLOTS_PER_DAY = int(24 * 3600 / SLOT_S)

# ---------------------------------------------------------------- chains
CHAINS = ["A_public_L2", "B_museum", "C_partner"]
NC = len(CHAINS)
A, B, C = range(NC)
PERMISSIONED = np.array([False, True, True])     # [M] K^perm
# finality delay d (s) and capacity mu (tx/s) per protocol, testbed fit L(N) = d + N/(2 mu) [T]
PROTO = {"PBFT": (1.44, 222.0), "PoS": (8.51, 40.2), "DPoS": (2.69, 249.0), "CometBFT": (1.0, 640.0)}
# finality strength used by the floor rule (H4): 2 = deterministic BFT finality, 1 = probabilistic/FFG
FIN_STRENGTH = {"PBFT": 2, "DPoS": 2, "CometBFT": 2, "PoS": 1}
CHAIN_PROTO = ["PBFT", "PBFT", "CometBFT"]       # [AU] AURORA picks PBFT on benign load (recal results);
                                                 # B = Besu QBFT [T]; C = CometBFT n=16 [T]
# background load from other users of the public chain (tx/s), diurnal [A]
A_BACKGROUND = 120.0
A_BACKGROUND_AMP = 0.3
# fees per tx in US cents [A]; public chain fee rises with utilization (EIP-1559-like)
FEE_BASE = np.array([2.0, 0.1, 0.2])
FEE_CONGESTION_K = np.array([3.0, 0.0, 1.0])     # fee = base * exp(k * min(1, max(0, util_ema - 0.5))), at most e^k x base
FEE_EMA = 0.3
ENERGY_J = np.array([5.0, 3.0, 3.0])             # [A] J per tx (AURORA PoS-class order of magnitude)

# ---------------------------------------------------------------- bridges
# (src, dst, type, delay s, fee cents, risk per message, capacity msg/s)  [A]
# committee relay: fast, cheap, t-of-n signers (the class behind most bridge losses);
# light client: slow, dearer, inherits source-chain security.
BRIDGES = [
    (A, B, "relay", 30.0, 1.0, 2e-4, 20.0),
    (A, B, "light", 180.0, 3.0, 1e-6, 5.0),
    (B, A, "relay", 30.0, 1.0, 2e-4, 20.0),
    (B, A, "light", 180.0, 3.0, 1e-6, 5.0),
    (B, C, "relay", 15.0, 0.3, 1e-4, 30.0),
    (B, C, "light", 60.0, 1.0, 1e-6, 10.0),
    (C, B, "relay", 15.0, 0.3, 1e-4, 30.0),
    (C, B, "light", 60.0, 1.0, 1e-6, 10.0),
    (A, C, "relay", 30.0, 1.0, 2e-4, 20.0),
    (C, A, "relay", 30.0, 1.0, 2e-4, 20.0),
    (A, C, "fastrelay", 10.0, 0.2, 5e-3, 50.0),  # small-committee bridge; NOT on the default allow-list
]
DEFAULT_ALLOWED = np.array([b[2] != "fastrelay" for b in BRIDGES])
NB = len(BRIDGES)
RELAYER_J = 0.5                                  # [A] relayer energy per message-hop


def routes():
    """All routes of at most two hops: list of (src, dst, tuple of bridge ids). Index 0/1 are reserved."""
    out = []
    for i, b in enumerate(BRIDGES):
        out.append((b[0], b[1], (i,)))
    for i, b1 in enumerate(BRIDGES):
        for j, b2 in enumerate(BRIDGES):
            if b1[1] == b2[0] and b2[1] != b1[0]:
                out.append((b1[0], b2[1], (i, j)))
    return out


ROUTES = routes()
# actions: 0 = stay, 1 = defer, 2.. = route index + 2
NA = 2 + len(ROUTES)
STAY, DEFER = 0, 1

# ---------------------------------------------------------------- request classes
# name, value v, deadline s, sensitive fraction, flexible (any chain) or fixed destination  [A]
CLASSES = [
    dict(name="registration", v=1.0, dl=120.0, sens=0.3, dest=None),
    dict(name="visitor_reward", v=0.2, dl=600.0, sens=0.0, dest=None),
    dict(name="provenance_urgent", v=10.0, dl=90.0, sens=0.0, dest=B),     # in-gallery check by a visitor
    dict(name="provenance_routine", v=10.0, dl=1800.0, sens=0.0, dest=B),  # curator or partner audit
    dict(name="loan_transfer", v=100.0, dl=300.0, sens=0.5, dest=C),
]
NQ = len(CLASSES)
# base arrival rate tx/s per (class, origin chain) [A]
BASE_RATE = np.array([
    [0.0, 1.4, 0.6],     # registrations at the museums
    [10.0, 0.0, 0.0],    # visitor rewards and annotations on the public chain
    [0.5, 0.0, 0.1],     # urgent provenance checks from the public chain and the partner
    [0.5, 0.0, 0.1],     # routine provenance checks
    [0.0, 0.05, 0.0],    # loans from museum B to partner C
])

# ---------------------------------------------------------------- normalization and objective
L_BOUNDS = (1.0, 3600.0)
F_BOUNDS = (0.01, 100.0)
E_BOUNDS = (0.1, 100.0)
X_BOUNDS = (1e-7, 1e-1)
LAT_CAP = 3600.0
W_BALANCED = np.array([0.3, 0.3, 0.1, 0.3])      # (w_L, w_F, w_E, w_X), governed
EPS_DEADLINE = 0.05                              # [M] epsilon in Eq. (obj): bound on the missed-value rate
# value-weighted deadline penalty: a missed request costs v_q / V_BAR, V_BAR = mean value per request
# under BASE_RATE, so the per-request penalty averages to the missed-value rate [M]
V_BAR = float((BASE_RATE.sum(1) * np.array([c["v"] for c in CLASSES])).sum() / BASE_RATE.sum())
BUDGET_X = 1.0                                   # [A] exposure budget per epoch, value units; sized to the benign
                                                 # diurnal-peak demand of the fixed-destination classes on their
                                                 # fast routes (about 0.9 per epoch), so it binds in bursts
FMIN = np.array([1, 1, 1, 1, 2])                  # [A] finality floor per class (loans need BFT finality)
# worst finality strength each chain's own shield may admit next epoch (chain A's AURORA catalog
# includes PoS, so A may drop to FFG-style finality); used by rule (H4)
WORST_FIN = np.array([1, 2, 2])
T_LOCK_EPOCHS = 12                               # [A] timelock of a loosening vote (1 h)

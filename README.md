# Governance-bounded cross-chain routing (simulator and experiments)

Code and raw results for the article *Governance-Bounded Cross-Chain Routing for Multi-Chain Layer-2
Networks: Voted Rules, Shields and Exposure Budgets* (Aziz, Farooq and Shaheen; in preparation for ACM
Transactions on Internet Technology). It follows AURORA ([code](https://doi.org/10.5281/zenodo.25181539)),
which adapts the consensus protocol of one Layer-2 chain, and VERAONET
([article](https://doi.org/10.1038/s40494-026-02366-1)).

A consortium votes the rules for cross-chain routing: allowed bridges and chains, finality floors per request
class, cost weights and a per-epoch budget on the value exposed to bridge failure. A shield enforces the rules
on every routing decision, a guardian may only tighten them, and loosening waits for a timelock during which
the guardian may veto. The router under the shield is pluggable.

## Layout

| Path | Contents |
|---|---|
| `xchain/params.py` | Every constant, tagged by source: [T] testbed measurement, [AU] AURORA, [M] formal model, [A] modelling assumption |
| `xchain/workload.py` | Traces: X1 benign, X2 exhibition burst, X3 sensitive-heavy, X4 attacks (bridge compromise, relayer delay, chain-A protocol drop, captured vote) |
| `xchain/env.py` | Chains, bridges, governance events, shield (`mask`), costs, metrics |
| `xchain/agents.py` | Routers: Origin-only, Cheapest-fee, Static policy, Greedy, Greedy+price, Hindsight knapsack, Lagrangian Double DQN (governed and unconstrained) |
| `run_experiments.py` | Trains the learned routers and evaluates all routers |
| `eval_only.py` | Re-evaluates saved policies and all baselines |
| `gov_experiments.py` | G1 budget sweep, G2 guardian detection delay against the Theorem 3 bound, G3 captured vote against timelock |
| `analyze.py` | Writes `summary.md` for a run |
| `figures/make_governance_figure.py` | Draws the two-panel governance figure from `results/gov/gov.csv` |
| `results/run3/` | Router comparison: `eval.csv`, `summary.md`, trained policies (`policy_*.pt`, 3 seeds) and training logs |
| `results/gov/` | Governance experiments: `gov.csv`, `gov_summary.md` |

## Running

Python 3.10 or later. `pip install -r requirements.txt` (the versions used; torch is needed only for the learned
routers).

```
python run_experiments.py --seeds 0 1 2 --episodes 50 --eval-per 3 --out results/run2   # train + evaluate (about 40 min on 4 cores)
python eval_only.py --policies results/run2 --out results/run3                          # re-evaluate with the hindsight baseline
python analyze.py results/run3
python gov_experiments.py --out results/gov                                             # about 3 min on 4 cores
python figures/make_governance_figure.py
```

## Headline results (from `results/`)

- Every router behind the shield had 0 rule violations and 0 over-budget epochs; the unshielded learned router
  broke the rules on about 74,000 requests a day and overspent the budget in about 199 of 288 epochs.
- With the guardian acting after 15 minutes, a compromised relay cost the shielded routers 8,000 to 14,000 value
  units, against 1.19 million without the shield; the loss stayed under the Theorem 3 bound in all 24 bounded settings.
- A timelock at least as long as the guardian's detection time removed the loss from a captured vote.
- Once the budget binds, the router matters little: Greedy+price missed 16.6% of value, the clairvoyant
  hindsight knapsack 16.8% (with 22% lower fees), the governed learned router 25.8%.

## Assumptions and limitations

- Simulation only. Chain finality delay and capacity come from testbed fits (PBFT, PoS, CometBFT); bridge delays,
  fees, per-message risks and capacities, fee curves and the workload are modelling assumptions.
- The workload is synthetic: the VERAONET and ArchaeoMeta logs are no longer available.
- Bridge risk scores are static. The guarantees hold for any scores; only the meaning of the budget depends on them.
- The hindsight knapsack ignores the congestion feedback of its own plan, so it is a strong reference, not a proven bound.
- No WAN delay beyond the configured bridge delays.

## License

MIT, see `LICENSE`. Please cite the software with `CITATION.cff`, and the article once it is published.

## Multi-chain testbed (v1.1)
`testbed/` runs the governance contract, a 2-of-3 committee bridge relayer and the shielded router on three real
chains (Geth dev sequencer + two Besu QBFT networks) in Docker. See `testbed/README.md`. Keys in the scripts are
deterministic throwaway test keys for a local network only.

`delay_sensitivity.py` re-evaluates the routers with the relay delay measured on the testbed (results in
`results/delay4/`).

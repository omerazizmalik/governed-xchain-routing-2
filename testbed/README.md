# Multi-chain testbed check (Paper 2)

Runs the governance layer on three real chains on one host (Docker), with a committee bridge relayer, to check
that the voted rules, the shield, the guardian and the timelock behave on chain as in the simulator, and to
measure the relay delay.

## Chains
| Chain | Client | Role | Block time |
|---|---|---|---|
| A (id 1337) | geth 1.14 `--dev --dev.period 2` | public L2 sequencer (proxy) | 2 s |
| B (id 7312) | Besu 24.12, QBFT, 4 validators | museum permissioned chain, holds the governance contract | 2 s |
| C (id 7313) | Besu 24.12, QBFT, 4 validators | partner chain (loans) | 2 s |

Not used, unlike the AURORA testbed: Prysm (chain A is a single-sealer dev chain) and CometBFT (chain C is Besu).
One host, LAN only (no netem in the kernel), so WAN delay between relayers and chains is not modelled.

## Contracts (`contracts/`, solc 0.8.28, `--via-ir --evm-version london`)
- `Governance.sol` on B: rules = (version, allowed-bridge mask, exposure budget). Members propose and vote
  (quorum 3 of 5); a passed loosening waits for a timelock and then anyone may execute it, unless the guardian
  vetoed it. The guardian may tighten at any time (remove a bridge, lower the budget) with no timelock.
- `Bridge.sol`: `Outbox.send` emits a message; `Inbox.deliver` accepts it only with 2-of-3 committee signatures,
  no replay, and (on B) only while `Governance.allowed(bridge)` is true.

## Bridges (committee relays, 2-of-3)
0: A->B (risk 2e-4), 1: B->C (1e-4), 2: A->C (2e-4). Risk scores and the exposure rule X = value x risk are the
simulator's.

## Scripts
- `scripts/net2.py up|down` - start or stop the 9 containers and fund the roles.
- `scripts/xc.py latency|guardian|capture` - deploy fresh contracts and run one scenario: Poisson requests
  (A->B 1/s value 10, B->C 0.2/s value 100, A->C 0.5/s value 10), a shielded router that reads the rules from
  chain B at each 30 s epoch boundary and defers what does not fit, one relayer per bridge, and a monitor of
  deliveries. `guardian` steals bridge 0's committee keys (the attacker forges one message a second) and the
  guardian removes the bridge after `--detect` s. `capture` starts with bridge 0 revoked and compromised; three
  captured members vote to re-allow it and double the budget; the guardian vetoes `--veto-after` s after the
  vote passes, or removes the bridge if the proposal already executed.
- `scripts/analyze_tb.py` - writes `results/summary.md` and `results/summary.json`.

Runs used for the paper: `latency --minutes 6`; `guardian --minutes 5 --detect 60`; `guardian --minutes 4 --detect 15`;
`capture --minutes 4 --timelock 90 --veto-after 45 --tag _veto`; `capture --minutes 4 --timelock 30 --veto-after 60 --tag _late`.

## Results (results/summary.md)
- Relay latency (send on source to delivery event on destination): median 2.0-3.4 s, p95 at most 4.1 s, max 4.9 s
  on all bridges and runs. The relayer waits only for inclusion, which is final on QBFT and on the dev chain;
  the simulator's 30 s / 15 s also stand for finality waits on production chains, so they are conservative.
- Exposure budget: 0 of 54 epochs over budget in all runs (mean use 96% under normal load).
- Guardian, stolen keys: the tightening transaction was included 0.8-2.1 s after it was sent; the inbox refused
  every forged message from the next block on (0 accepted after removal); the router stopped sending on the
  bridge at the next epoch boundary, as Theorem 3 assumes, and its honest messages sent on the revoked bridge in
  between were refused on chain. Honest value exposed on the compromised bridge: 250 (detect 15 s) and 880
  (detect 60 s), against Theorem 3 bounds of 1,500 and 3,000. Forged value accepted before removal: 140 and 570.
- Captured vote, timelock 90 s, veto at 45 s: the veto was included, the attacker's execute reverted, the rules
  never changed and 0 of 257 forged messages were accepted.
- Captured vote, timelock 30 s, veto at 60 s: the proposal executed, the late veto reverted, the guardian removed
  the bridge 64 s after the vote; 28 forged messages (value 280) were accepted in that window, and the doubled
  budget stayed in force because the guardian only removed the bridge.

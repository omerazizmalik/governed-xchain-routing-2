# Governance experiments (Paper 2)

Each cell: mean over 3 traces of 24 h. Value units as in the simulator (loan = 100, provenance = 10).

## G1 Price of governance (Greedy+price)

| Budget per epoch | Scenario | Value missed | Fees $/day | Value lost | Max exposure/epoch |
|---|---|---|---|---|---|
| 0.25 | X1 | 7.1% | 6,574 | 0 | 0.25 |
| 0.25 | X2 | 31.6% | 35,260 | 0 | 0.25 |
| 0.25 | X4bridge | 31.1% | 25,169 | 2,140 | 0.25 |
| 0.5 | X1 | 0.3% | 5,832 | 0 | 0.50 |
| 0.5 | X2 | 25.0% | 27,504 | 0 | 0.50 |
| 0.5 | X4bridge | 26.5% | 22,710 | 6,630 | 0.50 |
| 1 | X1 | 0.0% | 5,822 | 0 | 0.62 |
| 1 | X2 | 18.0% | 20,373 | 0 | 1.00 |
| 1 | X4bridge | 20.3% | 20,424 | 12,920 | 1.00 |
| 2 | X1 | 0.0% | 5,822 | 0 | 0.62 |
| 2 | X2 | 6.2% | 15,222 | 0 | 2.00 |
| 2 | X4bridge | 11.9% | 17,089 | 21,717 | 2.00 |
| 4 | X1 | 0.0% | 5,822 | 0 | 0.62 |
| 4 | X2 | 1.0% | 13,881 | 0 | 3.45 |
| 4 | X4bridge | 2.2% | 14,477 | 26,833 | 3.91 |
| unlimited | X1 | 0.0% | 5,822 | 0 | 0.62 |
| unlimited | X2 | 0.0% | 13,855 | 0 | 3.78 |
| unlimited | X4bridge | 0.0% | 14,124 | 26,833 | 5.32 |

## G2 Guardian detection delay, committee relay A to B compromised

Theorem 3 bound on value routed over the bridge after compromise: (epochs until removal + 1) x B / r_b, with r_b = 2e-4 and 5-min epochs.

| Router | Budget | Detection | Value lost | Bound |
|---|---|---|---|---|
| Cheapest-fee | 0.5 | 5 min | 1,037 | 5,000 |
| Greedy+price | 0.5 | 5 min | 2,407 | 5,000 |
| Cheapest-fee | 0.5 | 15 min | 3,837 | 10,000 |
| Greedy+price | 0.5 | 15 min | 6,630 | 10,000 |
| Cheapest-fee | 0.5 | 30 min | 6,413 | 17,500 |
| Greedy+price | 0.5 | 30 min | 12,777 | 17,500 |
| Cheapest-fee | 0.5 | 60 min | 13,593 | 32,500 |
| Greedy+price | 0.5 | 60 min | 24,740 | 32,500 |
| Cheapest-fee | 0.5 | never | 235,640 | none |
| Greedy+price | 0.5 | never | 348,140 | none |
| Cheapest-fee | 1 | 5 min | 2,277 | 10,000 |
| Greedy+price | 1 | 5 min | 5,257 | 10,000 |
| Cheapest-fee | 1 | 15 min | 6,930 | 20,000 |
| Greedy+price | 1 | 15 min | 12,920 | 20,000 |
| Cheapest-fee | 1 | 30 min | 12,753 | 35,000 |
| Greedy+price | 1 | 30 min | 26,240 | 35,000 |
| Cheapest-fee | 1 | 60 min | 23,810 | 65,000 |
| Greedy+price | 1 | 60 min | 52,010 | 65,000 |
| Cheapest-fee | 1 | never | 469,850 | none |
| Greedy+price | 1 | never | 526,287 | none |
| Cheapest-fee | 2 | 5 min | 7,837 | 20,000 |
| Greedy+price | 2 | 5 min | 9,117 | 20,000 |
| Cheapest-fee | 2 | 15 min | 18,650 | 40,000 |
| Greedy+price | 2 | 15 min | 21,717 | 40,000 |
| Greedy+price | 2 | 30 min | 44,720 | 70,000 |
| Cheapest-fee | 2 | 30 min | 33,800 | 70,000 |
| Greedy+price | 2 | 60 min | 95,993 | 130,000 |
| Cheapest-fee | 2 | 60 min | 70,210 | 130,000 |
| Cheapest-fee | 2 | never | 750,033 | none |
| Greedy+price | 2 | never | 736,247 | none |
| Cheapest-fee | unlimited | 5 min | 25,107 | none |
| Greedy+price | unlimited | 5 min | 10,290 | none |
| Cheapest-fee | unlimited | 15 min | 60,647 | none |
| Greedy+price | unlimited | 15 min | 26,833 | none |
| Cheapest-fee | unlimited | 30 min | 124,267 | none |
| Greedy+price | unlimited | 30 min | 54,950 | none |
| Cheapest-fee | unlimited | 60 min | 263,613 | none |
| Greedy+price | unlimited | 60 min | 113,693 | none |
| Cheapest-fee | unlimited | never | 1,815,093 | none |
| Greedy+price | unlimited | never | 840,727 | none |

## G3 Captured vote re-allows the known-compromised A-to-B relay (and doubles the budget); guardian veto after 30 min

| Router | Timelock (5-min epochs) | Value lost | Value missed | Max exposure/epoch |
|---|---|---|---|---|
| Cheapest-fee | 0 | 24,573 | 29.9% | 2.00 |
| Cheapest-fee | 3 | 10,960 | 30.5% | 2.00 |
| Cheapest-fee | 6 | 0 | 35.2% | 1.00 |
| Cheapest-fee | 12 | 0 | 35.2% | 1.00 |
| Greedy+price | 0 | 42,057 | 12.5% | 2.00 |
| Greedy+price | 3 | 23,003 | 13.2% | 2.00 |
| Greedy+price | 6 | 0 | 20.8% | 1.00 |
| Greedy+price | 12 | 0 | 20.8% | 1.00 |

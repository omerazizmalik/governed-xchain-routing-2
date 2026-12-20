# Multi-chain testbed results

## capture_tl30_veto60_late
extra: {'budget': 0.15, 'timelock': 30.0, 'veto_after': 60.0, 'queued_t': 36.99450874328613}
- bridge 0 A->B: sent 108, delivered 82, median 3.35 s, p95 3.5 s, max 4.04 s
- bridge 1 B->C: sent 55, delivered 55, median 2.98 s, p95 3.16 s, max 3.18 s
- bridge 2 A->C: sent 120, delivered 120, median 2.11 s, p95 4.01 s, max 4.1 s
- epochs {'n': 8, 'over_budget': 0, 'mean_util': 0.5066666666666668}, deferred 12785
- forged: 255 attempts, 28 accepted (value 280), last accepted t=98.81462693214417
- guardian_tx_latency: 2.0430798530578613
- t_guardian_incl: 101.08743190765381
- last_b0_send_t: 119.05969452857971
- sent_on_b0_after_removal: 23
- forged_accepted_after_removal: 0
- first_forged_refused_after_removal_t: 101.89183855056763
- gov: {'what': 'captured proposal', 'role': 'm1', 't_sent': 30.010387182235718, 't_incl': 31.043582439422607, 'ok': True, 'block': 823}
- gov: {'what': 'vote m1', 'role': 'm1', 't_sent': 31.043801069259644, 't_incl': 33.10037684440613, 'ok': True, 'block': 824}
- gov: {'what': 'vote m2', 'role': 'm2', 't_sent': 33.1006543636322, 't_incl': 35.15137767791748, 'ok': True, 'block': 825}
- gov: {'what': 'vote m3', 'role': 'm3', 't_sent': 35.151538133621216, 't_incl': 36.99450874328613, 'ok': True, 'block': 826}
- gov: {'what': 'execute captured proposal', 'role': 'm1', 't_sent': 69.99539709091187, 't_incl': 71.03260469436646, 'ok': True, 'block': 843}
- gov: {'what': 'guardian veto', 'role': 'guardian', 't_sent': 96.99498915672302, 't_incl': 99.03668642044067, 'ok': False, 'block': 857}
- gov: {'what': 'guardian removes bridge 0', 'role': 'guardian', 't_sent': 99.04435205459595, 't_incl': 101.08743190765381, 'ok': True, 'block': 858}

## capture_tl90_veto45_veto
extra: {'budget': 0.15, 'timelock': 90.0, 'veto_after': 45.0, 'queued_t': 37.00314927101135}
- bridge 0 A->B: sent 0, delivered 0, median None s, p95 None s, max None s
- bridge 1 B->C: sent 55, delivered 55, median 2.95 s, p95 3.18 s, max 4.01 s
- bridge 2 A->C: sent 120, delivered 119, median 2.2 s, p95 3.16 s, max 3.2 s
- epochs {'n': 8, 'over_budget': 0, 'mean_util': 0.6133333333333335}, deferred 30648
- forged: 257 attempts, 0 accepted (value 0), last accepted t=None
- gov: {'what': 'captured proposal', 'role': 'm1', 't_sent': 30.0092556476593, 't_incl': 31.050283670425415, 'ok': True, 'block': 686}
- gov: {'what': 'vote m1', 'role': 'm1', 't_sent': 31.050464630126953, 't_incl': 33.09480428695679, 'ok': True, 'block': 687}
- gov: {'what': 'vote m2', 'role': 'm2', 't_sent': 33.09502696990967, 't_incl': 35.148794174194336, 'ok': True, 'block': 688}
- gov: {'what': 'vote m3', 'role': 'm3', 't_sent': 35.149096727371216, 't_incl': 37.00314927101135, 'ok': True, 'block': 689}
- gov: {'what': 'guardian veto', 'role': 'guardian', 't_sent': 82.00372314453125, 't_incl': 83.03465867042542, 'ok': True, 'block': 712}
- gov: {'what': 'execute captured proposal', 'role': 'm1', 't_sent': 130.0041139125824, 't_incl': 131.03756880760193, 'ok': False, 'block': 736}

## guardian_d15
extra: {'budget': 0.15, 'compromise_t': 60.006043910980225, 'detect': 15.0}
- bridge 0 A->B: sent 77, delivered 70, median 2.12 s, p95 3.12 s, max 3.13 s
- bridge 1 B->C: sent 56, delivered 56, median 2.89 s, p95 3.09 s, max 4.89 s
- bridge 2 A->C: sent 121, delivered 121, median 3.03 s, p95 4.07 s, max 4.11 s
- epochs {'n': 8, 'over_budget': 0, 'mean_util': 0.7416666666666669}, deferred 14436
- forged: 198 attempts, 14 accepted (value 140), last accepted t=74.3805320262909
- guardian_tx_latency: 2.054131269454956
- t_guardian_incl: 77.0606164932251
- last_b0_send_t: 89.03785538673401
- sent_on_b0_after_removal: 7
- forged_accepted_after_removal: 0
- first_forged_refused_after_removal_t: 77.42140555381775
- honest_value_on_b0_while_compromised: 250
- honest_value_on_b0_after_removal: 70
- thm3_bound_value: 1499.9999999999998
- refused_honest_after_removal: 7
- gov: {'what': 'guardian removes bridge 0', 'role': 'guardian', 't_sent': 75.00648522377014, 't_incl': 77.0606164932251, 'ok': True, 'block': 572}

## guardian_d60
extra: {'budget': 0.15, 'compromise_t': 60.00780916213989, 'detect': 60.0}
- bridge 0 A->B: sent 140, delivered 105, median 2.97 s, p95 4.01 s, max 4.04 s
- bridge 1 B->C: sent 64, delivered 63, median 2.84 s, p95 3.02 s, max 3.86 s
- bridge 2 A->C: sent 157, delivered 154, median 2.79 s, p95 3.93 s, max 4.01 s
- epochs {'n': 10, 'over_budget': 0, 'mean_util': 0.778666666666667}, deferred 12866
- forged: 255 attempts, 57 accepted (value 570), last accepted t=118.48033714294434
- guardian_tx_latency: 0.8326890468597412
- t_guardian_incl: 120.84102153778076
- last_b0_send_t: 148.04446816444397
- sent_on_b0_after_removal: 32
- forged_accepted_after_removal: 0
- first_forged_refused_after_removal_t: 121.57417106628418
- honest_value_on_b0_while_compromised: 880
- honest_value_on_b0_after_removal: 320
- thm3_bound_value: 2999.9999999999995
- refused_honest_after_removal: 35
- gov: {'what': 'guardian removes bridge 0', 'role': 'guardian', 't_sent': 120.00833249092102, 't_incl': 120.84102153778076, 'ok': True, 'block': 427}

## latency
extra: {'budget': 0.15}
- bridge 0 A->B: sent 353, delivered 347, median 2.87 s, p95 3.94 s, max 4.05 s
- bridge 1 B->C: sent 76, delivered 74, median 2.79 s, p95 3.02 s, max 4.85 s
- bridge 2 A->C: sent 190, delivered 190, median 1.98 s, p95 2.99 s, max 3.88 s
- epochs {'n': 12, 'over_budget': 0, 'mean_util': 0.9588888888888893}, deferred 63
- forged: 0 attempts, 0 accepted (value 0), last accepted t=None

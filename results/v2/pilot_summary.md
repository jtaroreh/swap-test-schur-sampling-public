# Benchmark v2 Summary (pilot)

- Wall-clock runtime: 1862.34s
- Total jobs: 280
- Router exceptions: 0
- Validator failures: 0
- Bootstrap CI: 10,000 resamples over independent traces, RNG seed 12345 (95% percentile CI)
- Grouping rule: every `(spectrum, eps, n)` slice is reported separately; `n in {4, 6, 8, 10}` is never pooled.
- Diagnostic separation: `ls_offline_cm` (non-causal full-trace lookahead) is isolated in its own section per slice.

## Runtime Breakdown (sum of per-job durations across workers)

| Variant | Sum job seconds |
|---|---:|
| `ls_online_cm` | 56.27 |
| `ours_cm_norelabel` | 638.11 |
| `ours_cm_relabel` | 1069.26 |
| `ours_mbu_norelabel` | 429.58 |
| `ours_mbu_relabel` | 800.28 |
| `ours_mbu_teleport` | 688.14 |
| `ls_offline_cm` | 28.74 |

| n | Sum job seconds |
|---:|---:|
| 4 | 139.17 |
| 6 | 554.89 |
| 8 | 1155.21 |
| 10 | 1861.12 |

## Slice Results

### spectrum=mixed, eps=0.1, n=4

Traces: 10, cutoffs: 0, mean tests requested: 647.5, mean tests executed N(n): 129.2, grid qubits: 12.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 10 | 0 | 129.2 | 3,225.4 | 2,196.4 | 1,029.0 | 7.96 | 2,309.0 | 4,953.4 | 1,808.8 | 258.4 | 258.4 | 0.0 | 3,225.4 | 3,742.2 | 5,809.4 | 8,393.4 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 10 | 0 | 129.2 | 3,321.7 | 2,196.4 | 1,125.3 | 8.71 | 2,288.1 | 4,872.1 | 1,808.8 | 258.4 | 258.4 | 0.0 | 3,321.7 | 3,838.5 | 5,905.7 | 8,489.7 |
| `ours_cm_relabel` | `cruz_murta_bell` | 10 | 0 | 129.2 | 3,026.8 | 2,196.4 | 830.4 | 6.43 | 1,993.2 | 4,577.2 | 1,808.8 | 258.4 | 258.4 | 0.0 | 3,026.8 | 3,543.6 | 5,610.8 | 8,194.8 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 10 | 0 | 129.2 | 3,112.0 | 2,067.2 | 1,044.8 | 8.09 | 2,466.0 | 4,920.8 | 1,033.6 | 646.0 | 646.0 | 516.8 | 3,112.0 | 4,920.8 | 12,156.0 | 21,200.0 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 10 | 0 | 129.2 | 2,860.7 | 2,067.2 | 793.5 | 6.14 | 2,214.7 | 4,669.5 | 1,033.6 | 646.0 | 646.0 | 516.8 | 2,860.7 | 4,669.5 | 11,904.7 | 20,948.7 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 10 | 0 | 129.2 | 2,659.7 | 2,067.2 | 592.5 | 4.59 | 2,013.7 | 4,971.0 | 1,033.6 | 847.0 | 847.0 | 717.8 | 2,659.7 | 5,071.5 | 14,718.7 | 26,777.7 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 10 | -96.3 | -227.3 | 14.0 | +3.0% | 5 | 0 | 5 | 50.0% |
| `ours_cm_relabel` | 10 | 198.6 | 33.8 | 359.9 | -6.2% | 6 | 0 | 4 | 60.0% |
| `ours_mbu_norelabel` | 10 | 113.4 | 14.9 | 218.1 | -3.5% | 7 | 1 | 2 | 70.0% |
| `ours_mbu_relabel` | 10 | 364.7 | 206.1 | 521.2 | -11.3% | 9 | 0 | 1 | 90.0% |
| `ours_mbu_teleport` | 10 | 565.7 | 357.6 | 772.5 | -17.5% | 10 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 10 | 294.9 | 124.2 | 463.8 | 7 | 0 | 3 | 70.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 10 | 251.3 | 142.3 | 370.2 | 10 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 10 | 201.0 | 135.6 | 261.0 | 10 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 10 | -402.0 | -522.0 | -271.2 | 0 | 0 | 10 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 10 | -2,814.0 | -3,654.0 | -1,898.4 | 0 | 0 | 10 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 10 | -5,829.0 | -7,569.0 | -3,932.4 | 0 | 0 | 10 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 10 | 0 | 129.2 | 3,128.8 | 2,196.4 | 932.4 | 7.22 | 2,168.5 | 4,184.6 | 1,808.8 | 258.4 | 258.4 | 0.0 | 3,128.8 | 3,645.6 | 5,712.8 | 8,296.8 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 10 | 96.6 | -16.5 | 186.6 | 9 | 0 | 1 | 90.0% |
| `ls_offline_cm - ours_cm_relabel` | 10 | 102.0 | -27.4 | 226.2 | 7 | 0 | 3 | 70.0% |

### spectrum=mixed, eps=0.1, n=6

Traces: 10, cutoffs: 0, mean tests requested: 1,359.2, mean tests executed N(n): 278.2, grid qubits: 20.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 10 | 0 | 278.2 | 7,302.2 | 4,729.4 | 2,572.8 | 9.25 | 4,957.8 | 10,486.6 | 3,894.8 | 556.4 | 556.4 | 0.0 | 7,302.2 | 8,415.0 | 12,866.2 | 18,430.2 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 10 | 0 | 278.2 | 7,454.0 | 4,729.4 | 2,724.6 | 9.79 | 5,228.4 | 10,792.4 | 3,894.8 | 556.4 | 556.4 | 0.0 | 7,454.0 | 8,566.8 | 13,018.0 | 18,582.0 |
| `ours_cm_relabel` | `cruz_murta_bell` | 10 | 0 | 278.2 | 6,352.6 | 4,729.4 | 1,623.2 | 5.83 | 4,127.0 | 9,691.0 | 3,894.8 | 556.4 | 556.4 | 0.0 | 6,352.6 | 7,465.4 | 11,916.6 | 17,480.6 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 10 | 0 | 278.2 | 7,119.9 | 4,451.2 | 2,668.7 | 9.59 | 5,728.9 | 11,014.7 | 2,225.6 | 1,391.0 | 1,391.0 | 1,112.8 | 7,119.9 | 11,014.7 | 26,593.9 | 46,067.9 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 10 | 0 | 278.2 | 6,026.8 | 4,451.2 | 1,575.6 | 5.66 | 4,635.8 | 9,921.6 | 2,225.6 | 1,391.0 | 1,391.0 | 1,112.8 | 6,026.8 | 9,921.6 | 25,500.8 | 44,974.8 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 10 | 0 | 278.2 | 5,700.2 | 4,451.2 | 1,249.0 | 4.49 | 4,308.6 | 10,409.4 | 2,225.6 | 1,717.6 | 1,717.6 | 1,438.8 | 5,700.2 | 10,574.2 | 30,070.2 | 54,440.2 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 10 | -151.8 | -480.6 | 131.8 | +2.1% | 4 | 0 | 6 | 40.0% |
| `ours_cm_relabel` | 10 | 949.6 | 621.0 | 1,259.7 | -13.0% | 9 | 0 | 1 | 90.0% |
| `ours_mbu_norelabel` | 10 | 182.3 | -39.3 | 423.4 | -2.5% | 7 | 0 | 3 | 70.0% |
| `ours_mbu_relabel` | 10 | 1,275.4 | 943.7 | 1,591.6 | -17.5% | 10 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 10 | 1,602.0 | 1,207.2 | 1,952.2 | -21.9% | 10 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 10 | 1,101.4 | 679.0 | 1,637.9 | 9 | 0 | 1 | 90.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 10 | 1,093.1 | 842.0 | 1,317.9 | 10 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 10 | 326.6 | 237.0 | 404.0 | 9 | 1 | 0 | 90.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 10 | -652.6 | -807.2 | -473.6 | 0 | 1 | 9 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 10 | -4,569.4 | -5,652.0 | -3,315.2 | 0 | 1 | 9 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 10 | -9,465.4 | -11,708.0 | -6,867.2 | 0 | 1 | 9 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 10 | 0 | 278.2 | 6,933.2 | 4,729.4 | 2,203.8 | 7.92 | 4,742.6 | 9,012.0 | 3,894.8 | 556.4 | 556.4 | 0.0 | 6,933.2 | 8,046.0 | 12,497.2 | 18,061.2 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 10 | 369.0 | 171.0 | 581.7 | 9 | 0 | 1 | 90.0% |
| `ls_offline_cm - ours_cm_relabel` | 10 | 580.6 | 339.1 | 878.9 | 10 | 0 | 0 | 100.0% |

### spectrum=mixed, eps=0.1, n=8

Traces: 10, cutoffs: 0, mean tests requested: 1,862.6, mean tests executed N(n): 380.6, grid qubits: 30.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 10 | 0 | 380.6 | 10,632.7 | 6,470.2 | 4,162.5 | 10.94 | 7,461.6 | 15,127.9 | 5,328.4 | 761.2 | 761.2 | 0.0 | 10,632.7 | 12,155.1 | 18,244.7 | 25,856.7 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 10 | 0 | 380.6 | 10,440.2 | 6,470.2 | 3,970.0 | 10.43 | 7,395.4 | 15,007.4 | 5,328.4 | 761.2 | 761.2 | 0.0 | 10,440.2 | 11,962.6 | 18,052.2 | 25,664.2 |
| `ours_cm_relabel` | `cruz_murta_bell` | 10 | 0 | 380.6 | 9,373.9 | 6,470.2 | 2,903.7 | 7.63 | 6,329.1 | 13,941.1 | 5,328.4 | 761.2 | 761.2 | 0.0 | 9,373.9 | 10,896.3 | 16,985.9 | 24,597.9 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 10 | 0 | 380.6 | 10,344.1 | 6,089.6 | 4,254.5 | 11.18 | 8,441.1 | 15,672.5 | 3,044.8 | 1,903.0 | 1,903.0 | 1,522.4 | 10,344.1 | 15,672.5 | 36,986.1 | 63,628.1 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 10 | 0 | 380.6 | 8,687.3 | 6,089.6 | 2,597.7 | 6.83 | 6,784.3 | 14,015.7 | 3,044.8 | 1,903.0 | 1,903.0 | 1,522.4 | 8,687.3 | 14,015.7 | 35,329.3 | 61,971.3 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 10 | 0 | 380.6 | 8,290.5 | 6,089.6 | 2,200.9 | 5.78 | 6,381.9 | 14,591.3 | 3,044.8 | 2,299.8 | 2,299.8 | 1,913.6 | 8,290.5 | 14,803.7 | 40,856.5 | 73,422.5 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 10 | 192.5 | -89.8 | 505.6 | -1.8% | 6 | 0 | 4 | 60.0% |
| `ours_cm_relabel` | 10 | 1,258.8 | 813.8 | 1,665.7 | -11.8% | 10 | 0 | 0 | 100.0% |
| `ours_mbu_norelabel` | 10 | 288.6 | 91.4 | 475.9 | -2.7% | 8 | 0 | 2 | 80.0% |
| `ours_mbu_relabel` | 10 | 1,945.4 | 1,372.8 | 2,441.8 | -18.3% | 10 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 10 | 2,342.2 | 1,663.9 | 2,928.4 | -22.0% | 10 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 10 | 1,066.3 | 628.3 | 1,452.6 | 9 | 0 | 1 | 90.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 10 | 1,656.8 | 1,083.3 | 2,144.4 | 9 | 0 | 1 | 90.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 10 | 396.8 | 287.5 | 490.9 | 10 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 10 | -788.0 | -974.6 | -571.0 | 0 | 0 | 10 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 10 | -5,527.2 | -6,837.1 | -4,004.6 | 0 | 0 | 10 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 10 | -11,451.2 | -14,165.1 | -8,296.6 | 0 | 0 | 10 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 10 | 0 | 380.6 | 9,619.3 | 6,470.2 | 3,149.1 | 8.27 | 6,511.0 | 12,213.7 | 5,328.4 | 761.2 | 761.2 | 0.0 | 9,619.3 | 11,141.7 | 17,231.3 | 24,843.3 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 10 | 1,013.4 | 793.8 | 1,236.0 | 10 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 10 | 245.4 | -27.5 | 527.5 | 8 | 0 | 2 | 80.0% |

### spectrum=mixed, eps=0.1, n=10

Traces: 10, cutoffs: 0, mean tests requested: 2,669.1, mean tests executed N(n): 515.1, grid qubits: 40.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 10 | 0 | 515.1 | 14,413.8 | 8,756.7 | 5,657.1 | 10.98 | 10,039.1 | 20,298.0 | 7,211.4 | 1,030.2 | 1,030.2 | 0.0 | 14,413.8 | 16,474.2 | 24,715.8 | 35,017.8 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 10 | 0 | 515.1 | 14,545.5 | 8,756.7 | 5,788.8 | 11.24 | 10,424.7 | 20,726.7 | 7,211.4 | 1,030.2 | 1,030.2 | 0.0 | 14,545.5 | 16,605.9 | 24,847.5 | 35,149.5 |
| `ours_cm_relabel` | `cruz_murta_bell` | 10 | 0 | 515.1 | 12,860.6 | 8,756.7 | 4,103.9 | 7.97 | 8,739.8 | 19,041.8 | 7,211.4 | 1,030.2 | 1,030.2 | 0.0 | 12,860.6 | 14,921.0 | 23,162.6 | 33,464.6 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 10 | 0 | 515.1 | 14,633.4 | 8,241.6 | 6,391.8 | 12.41 | 12,057.9 | 21,844.8 | 4,120.8 | 2,575.5 | 2,575.5 | 2,060.4 | 14,633.4 | 21,844.8 | 50,690.4 | 86,747.4 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 10 | 0 | 515.1 | 11,846.2 | 8,241.6 | 3,604.6 | 7.00 | 9,270.7 | 19,057.6 | 4,120.8 | 2,575.5 | 2,575.5 | 2,060.4 | 11,846.2 | 19,057.6 | 47,903.2 | 83,960.2 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 10 | 0 | 515.1 | 11,380.2 | 8,241.6 | 3,138.6 | 6.09 | 8,798.7 | 19,735.6 | 4,120.8 | 3,041.5 | 3,041.5 | 2,520.4 | 11,380.2 | 19,983.6 | 54,397.2 | 97,414.2 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 10 | -131.7 | -410.0 | 131.0 | +0.9% | 4 | 0 | 6 | 40.0% |
| `ours_cm_relabel` | 10 | 1,553.2 | 1,119.4 | 1,866.5 | -10.8% | 9 | 0 | 1 | 90.0% |
| `ours_mbu_norelabel` | 10 | -219.6 | -488.5 | 37.9 | +1.5% | 4 | 0 | 6 | 40.0% |
| `ours_mbu_relabel` | 10 | 2,567.6 | 1,885.9 | 3,099.8 | -17.8% | 10 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 10 | 3,033.6 | 2,274.6 | 3,610.9 | -21.0% | 10 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 10 | 1,684.9 | 1,206.0 | 2,085.3 | 9 | 0 | 1 | 90.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 10 | 2,787.2 | 2,048.8 | 3,362.9 | 10 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 10 | 466.0 | 375.8 | 543.0 | 10 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 10 | -926.0 | -1,080.6 | -743.2 | 0 | 0 | 10 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 10 | -6,494.0 | -7,575.0 | -5,219.9 | 0 | 0 | 10 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 10 | -13,454.0 | -15,693.0 | -10,815.9 | 0 | 0 | 10 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 10 | 0 | 515.1 | 13,347.9 | 8,756.7 | 4,591.2 | 8.91 | 8,979.3 | 16,657.4 | 7,211.4 | 1,030.2 | 1,030.2 | 0.0 | 13,347.9 | 15,408.3 | 23,649.9 | 33,951.9 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 10 | 1,065.9 | 751.5 | 1,314.0 | 9 | 0 | 1 | 90.0% |
| `ls_offline_cm - ours_cm_relabel` | 10 | 487.3 | 141.9 | 809.1 | 9 | 0 | 1 | 90.0% |

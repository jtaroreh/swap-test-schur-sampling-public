# Benchmark v2 Summary (principal)

- Wall-clock runtime: 2590.83s
- Total jobs: 4200
- Router exceptions: 0
- Validator failures: 0
- Bootstrap CI: 10,000 resamples over independent traces, RNG seed 12345 (95% percentile CI)
- Grouping rule: every `(spectrum, eps, n)` slice is reported separately; `n in {4, 6, 8, 10}` is never pooled.
- Diagnostic separation: `ls_offline_cm` (non-causal full-trace lookahead) is isolated in its own section per slice.

## Runtime Breakdown (sum of per-job durations across workers)

| Variant | Sum job seconds |
|---|---:|
| `ls_online_cm` | 710.69 |
| `ours_cm_norelabel` | 1483.41 |
| `ours_cm_relabel` | 2437.37 |
| `ours_mbu_norelabel` | 1254.73 |
| `ours_mbu_relabel` | 2127.14 |
| `ours_mbu_teleport` | 2031.86 |
| `ls_offline_cm` | 281.99 |

| n | Sum job seconds |
|---:|---:|
| 4 | 630.12 |
| 6 | 1673.87 |
| 8 | 3189.95 |
| 10 | 4833.24 |

## Slice Results

### spectrum=mixed, eps=0.1, n=4

Traces: 30, cutoffs: 0, mean tests requested: 620.6, mean tests executed N(n): 120.3, grid qubits: 12.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 120.3 | 3,031.2 | 2,045.1 | 986.1 | 8.20 | 2,157.1 | 4,607.0 | 1,684.2 | 240.6 | 240.6 | 0.0 | 3,031.2 | 3,512.4 | 5,437.2 | 7,843.2 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 120.3 | 3,074.2 | 2,045.1 | 1,029.1 | 8.55 | 2,111.8 | 4,517.8 | 1,684.2 | 240.6 | 240.6 | 0.0 | 3,074.2 | 3,555.4 | 5,480.2 | 7,886.2 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 120.3 | 2,816.8 | 2,045.1 | 771.7 | 6.41 | 1,854.4 | 4,260.4 | 1,684.2 | 240.6 | 240.6 | 0.0 | 2,816.8 | 3,298.0 | 5,222.8 | 7,628.8 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 120.3 | 2,937.6 | 1,924.8 | 1,012.8 | 8.42 | 2,336.1 | 4,621.8 | 962.4 | 601.5 | 601.5 | 481.2 | 2,937.6 | 4,621.8 | 11,358.6 | 19,779.6 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 120.3 | 2,657.7 | 1,924.8 | 732.9 | 6.09 | 2,056.2 | 4,341.9 | 962.4 | 601.5 | 601.5 | 481.2 | 2,657.7 | 4,341.9 | 11,078.7 | 19,499.7 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 120.3 | 2,470.6 | 1,924.8 | 545.8 | 4.54 | 1,869.1 | 4,622.6 | 962.4 | 788.6 | 788.6 | 668.3 | 2,470.6 | 4,716.2 | 13,698.6 | 24,926.6 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -43.0 | -105.7 | 14.0 | +1.4% | 13 | 0 | 17 | 43.3% |
| `ours_cm_relabel` | 30 | 214.4 | 93.4 | 318.3 | -7.1% | 22 | 0 | 8 | 73.3% |
| `ours_mbu_norelabel` | 30 | 93.6 | 37.5 | 147.6 | -3.1% | 23 | 1 | 6 | 76.7% |
| `ours_mbu_relabel` | 30 | 373.5 | 279.3 | 464.1 | -12.3% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_teleport` | 30 | 560.6 | 432.0 | 685.6 | -18.5% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 257.4 | 159.8 | 349.1 | 24 | 0 | 6 | 80.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 279.9 | 208.6 | 350.7 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 187.1 | 148.1 | 224.2 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -374.3 | -448.4 | -296.1 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -2,619.9 | -3,138.8 | -2,072.9 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -5,426.9 | -6,501.8 | -4,293.9 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 120.3 | 2,912.6 | 2,045.1 | 867.5 | 7.21 | 2,017.1 | 3,914.4 | 1,684.2 | 240.6 | 240.6 | 0.0 | 2,912.6 | 3,393.8 | 5,318.6 | 7,724.6 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 118.6 | 67.1 | 163.0 | 27 | 0 | 3 | 90.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 95.8 | 1.1 | 179.0 | 18 | 0 | 12 | 60.0% |

### spectrum=mixed, eps=0.1, n=6

Traces: 30, cutoffs: 0, mean tests requested: 1,167.5, mean tests executed N(n): 244.9, grid qubits: 20.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 244.9 | 6,495.1 | 4,162.7 | 2,332.4 | 9.53 | 4,511.9 | 9,459.1 | 3,428.1 | 489.7 | 489.7 | 0.0 | 6,495.1 | 7,474.6 | 11,392.5 | 16,289.8 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 244.9 | 6,503.3 | 4,162.7 | 2,340.6 | 9.56 | 4,544.4 | 9,441.7 | 3,428.1 | 489.7 | 489.7 | 0.0 | 6,503.3 | 7,482.8 | 11,400.6 | 16,298.0 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 244.9 | 5,679.7 | 4,162.7 | 1,517.0 | 6.20 | 3,720.8 | 8,618.1 | 3,428.1 | 489.7 | 489.7 | 0.0 | 5,679.7 | 6,659.2 | 10,577.1 | 15,474.4 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 244.9 | 6,256.9 | 3,917.9 | 2,339.1 | 9.55 | 5,032.6 | 9,685.1 | 1,958.9 | 1,224.3 | 1,224.3 | 979.5 | 6,256.9 | 9,685.1 | 23,397.6 | 40,538.3 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 244.9 | 5,288.4 | 3,917.9 | 1,370.6 | 5.60 | 4,064.1 | 8,716.6 | 1,958.9 | 1,224.3 | 1,224.3 | 979.5 | 5,288.4 | 8,716.6 | 22,429.1 | 39,569.8 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 244.9 | 5,026.2 | 3,917.9 | 1,108.4 | 4.53 | 3,801.1 | 9,107.1 | 1,958.9 | 1,486.5 | 1,486.5 | 1,240.9 | 5,026.2 | 9,240.2 | 26,095.9 | 47,165.6 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -8.2 | -155.9 | 132.3 | +0.1% | 14 | 0 | 16 | 46.7% |
| `ours_cm_relabel` | 30 | 815.4 | 627.1 | 1,003.5 | -12.6% | 28 | 0 | 2 | 93.3% |
| `ours_mbu_norelabel` | 30 | 238.2 | 115.3 | 360.6 | -3.7% | 23 | 0 | 7 | 76.7% |
| `ours_mbu_relabel` | 30 | 1,206.7 | 965.4 | 1,439.7 | -18.6% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 1,468.9 | 1,192.9 | 1,734.3 | -22.6% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 823.6 | 605.8 | 1,066.8 | 28 | 0 | 2 | 93.3% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 968.5 | 778.8 | 1,152.0 | 28 | 0 | 2 | 93.3% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 262.2 | 211.9 | 312.0 | 29 | 1 | 0 | 96.7% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -523.6 | -623.1 | -423.0 | 0 | 1 | 29 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -3,666.8 | -4,363.7 | -2,962.7 | 0 | 1 | 29 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -7,595.8 | -9,039.4 | -6,137.3 | 0 | 1 | 29 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 244.9 | 6,099.8 | 4,162.7 | 1,937.1 | 7.91 | 4,159.9 | 7,928.1 | 3,428.1 | 489.7 | 489.7 | 0.0 | 6,099.8 | 7,079.3 | 10,997.2 | 15,894.5 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 395.3 | 266.2 | 532.5 | 26 | 0 | 4 | 86.7% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 420.1 | 265.9 | 582.8 | 21 | 1 | 8 | 70.0% |

### spectrum=mixed, eps=0.1, n=8

Traces: 30, cutoffs: 0, mean tests requested: 1,905.1, mean tests executed N(n): 377.2, grid qubits: 30.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 377.2 | 10,483.1 | 6,412.4 | 4,070.7 | 10.79 | 7,337.1 | 14,919.3 | 5,280.8 | 754.4 | 754.4 | 0.0 | 10,483.1 | 11,991.9 | 18,027.1 | 25,571.1 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 377.2 | 10,430.9 | 6,412.4 | 4,018.5 | 10.65 | 7,413.3 | 14,957.3 | 5,280.8 | 754.4 | 754.4 | 0.0 | 10,430.9 | 11,939.7 | 17,974.9 | 25,518.9 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 377.2 | 9,225.9 | 6,412.4 | 2,813.5 | 7.46 | 6,208.3 | 13,752.3 | 5,280.8 | 754.4 | 754.4 | 0.0 | 9,225.9 | 10,734.7 | 16,769.9 | 24,313.9 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 377.2 | 10,300.9 | 6,035.2 | 4,265.7 | 11.31 | 8,414.9 | 15,581.7 | 3,017.6 | 1,886.0 | 1,886.0 | 1,508.8 | 10,300.9 | 15,581.7 | 36,704.9 | 63,108.9 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 377.2 | 8,603.9 | 6,035.2 | 2,568.7 | 6.81 | 6,717.9 | 13,884.7 | 3,017.6 | 1,886.0 | 1,886.0 | 1,508.8 | 8,603.9 | 13,884.7 | 35,007.9 | 61,411.9 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 377.2 | 8,228.7 | 6,035.2 | 2,193.5 | 5.82 | 6,338.5 | 14,433.0 | 3,017.6 | 2,261.2 | 2,261.2 | 1,879.9 | 8,228.7 | 14,631.0 | 40,240.3 | 72,252.0 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | 52.2 | -110.5 | 216.5 | -0.5% | 16 | 0 | 14 | 53.3% |
| `ours_cm_relabel` | 30 | 1,257.2 | 1,004.1 | 1,501.9 | -12.0% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_norelabel` | 30 | 182.2 | 44.9 | 310.9 | -1.7% | 22 | 0 | 8 | 73.3% |
| `ours_mbu_relabel` | 30 | 1,879.2 | 1,585.5 | 2,153.9 | -17.9% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 2,254.4 | 1,913.7 | 2,569.7 | -21.5% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 1,205.1 | 982.5 | 1,418.5 | 28 | 0 | 2 | 93.3% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 1,697.0 | 1,396.6 | 1,965.5 | 28 | 0 | 2 | 93.3% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 375.2 | 325.8 | 421.1 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -746.3 | -837.3 | -647.9 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -5,232.4 | -5,870.6 | -4,543.0 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -10,840.1 | -12,162.0 | -9,411.7 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 377.2 | 9,673.7 | 6,412.4 | 3,261.3 | 8.65 | 6,572.7 | 12,257.1 | 5,280.8 | 754.4 | 754.4 | 0.0 | 9,673.7 | 11,182.5 | 17,217.7 | 24,761.7 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 809.4 | 669.7 | 951.1 | 29 | 0 | 1 | 96.7% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 447.8 | 269.4 | 621.9 | 24 | 0 | 6 | 80.0% |

### spectrum=mixed, eps=0.1, n=10

Traces: 30, cutoffs: 0, mean tests requested: 2,562.1, mean tests executed N(n): 508.9, grid qubits: 40.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 508.9 | 14,243.4 | 8,651.3 | 5,592.1 | 10.99 | 9,842.6 | 19,939.8 | 7,124.6 | 1,017.8 | 1,017.8 | 0.0 | 14,243.4 | 16,279.0 | 24,421.4 | 34,599.4 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 508.9 | 14,476.0 | 8,651.3 | 5,824.7 | 11.45 | 10,404.8 | 20,582.8 | 7,124.6 | 1,017.8 | 1,017.8 | 0.0 | 14,476.0 | 16,511.6 | 24,654.0 | 34,832.0 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 508.9 | 12,830.2 | 8,651.3 | 4,178.9 | 8.21 | 8,759.0 | 18,937.0 | 7,124.6 | 1,017.8 | 1,017.8 | 0.0 | 12,830.2 | 14,865.8 | 23,008.2 | 33,186.2 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 508.9 | 14,503.5 | 8,142.4 | 6,361.1 | 12.50 | 11,959.0 | 21,628.1 | 4,071.2 | 2,544.5 | 2,544.5 | 2,035.6 | 14,503.5 | 21,628.1 | 50,126.5 | 85,749.5 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 508.9 | 11,996.8 | 8,142.4 | 3,854.4 | 7.57 | 9,452.3 | 19,121.4 | 4,071.2 | 2,544.5 | 2,544.5 | 2,035.6 | 11,996.8 | 19,121.4 | 47,619.8 | 83,242.8 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 508.9 | 11,541.3 | 8,142.4 | 3,398.9 | 6.68 | 8,990.6 | 19,783.2 | 4,071.2 | 3,000.1 | 3,000.1 | 2,485.0 | 11,541.3 | 20,026.4 | 53,966.9 | 96,392.6 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -232.6 | -410.0 | -72.2 | +1.6% | 10 | 0 | 20 | 33.3% |
| `ours_cm_relabel` | 30 | 1,413.2 | 1,164.9 | 1,651.6 | -9.9% | 28 | 0 | 2 | 93.3% |
| `ours_mbu_norelabel` | 30 | -260.1 | -446.0 | -79.3 | +1.8% | 9 | 0 | 21 | 30.0% |
| `ours_mbu_relabel` | 30 | 2,246.6 | 1,891.0 | 2,566.7 | -15.8% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 2,702.1 | 2,297.8 | 3,059.6 | -19.0% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 1,645.8 | 1,359.8 | 1,913.9 | 27 | 0 | 3 | 90.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 2,506.6 | 2,101.2 | 2,876.2 | 29 | 0 | 1 | 96.7% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 455.6 | 399.9 | 506.0 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -905.0 | -1,005.8 | -793.7 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -6,347.1 | -7,052.5 | -5,568.5 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -13,149.8 | -14,610.9 | -11,537.2 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 508.9 | 13,227.1 | 8,651.3 | 4,575.8 | 8.99 | 8,923.2 | 16,547.8 | 7,124.6 | 1,017.8 | 1,017.8 | 0.0 | 13,227.1 | 15,262.7 | 23,405.1 | 33,583.1 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 1,016.3 | 845.4 | 1,188.4 | 29 | 0 | 1 | 96.7% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 396.9 | 193.1 | 596.3 | 23 | 0 | 7 | 76.7% |

### spectrum=uniform, eps=0.1, n=4

Traces: 30, cutoffs: 0, mean tests requested: 685.8, mean tests executed N(n): 129.3, grid qubits: 12.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 129.3 | 3,260.4 | 2,198.7 | 1,061.7 | 8.21 | 2,322.7 | 4,981.2 | 1,810.7 | 258.7 | 258.7 | 0.0 | 3,260.4 | 3,777.7 | 5,847.0 | 8,433.7 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 129.3 | 3,266.7 | 2,198.7 | 1,068.0 | 8.26 | 2,232.0 | 4,818.7 | 1,810.7 | 258.7 | 258.7 | 0.0 | 3,266.7 | 3,784.0 | 5,853.3 | 8,440.0 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 129.3 | 3,017.8 | 2,198.7 | 819.1 | 6.33 | 1,983.1 | 4,569.8 | 1,810.7 | 258.7 | 258.7 | 0.0 | 3,017.8 | 3,535.1 | 5,604.4 | 8,191.1 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 129.3 | 3,193.3 | 2,069.3 | 1,124.0 | 8.69 | 2,546.6 | 5,004.0 | 1,034.7 | 646.7 | 646.7 | 517.3 | 3,193.3 | 5,004.0 | 12,246.6 | 21,300.0 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 129.3 | 2,845.3 | 2,069.3 | 775.9 | 6.00 | 2,198.6 | 4,655.9 | 1,034.7 | 646.7 | 646.7 | 517.3 | 2,845.3 | 4,655.9 | 11,898.6 | 20,951.9 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 129.3 | 2,641.4 | 2,069.3 | 572.1 | 4.42 | 1,994.7 | 4,961.7 | 1,034.7 | 850.5 | 850.5 | 721.2 | 2,641.4 | 5,063.7 | 14,752.7 | 26,864.1 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -6.3 | -75.2 | 57.7 | +0.2% | 14 | 1 | 15 | 46.7% |
| `ours_cm_relabel` | 30 | 242.6 | 127.5 | 340.3 | -7.4% | 26 | 0 | 4 | 86.7% |
| `ours_mbu_norelabel` | 30 | 67.1 | 9.4 | 123.1 | -2.1% | 21 | 0 | 9 | 70.0% |
| `ours_mbu_relabel` | 30 | 415.1 | 317.4 | 510.3 | -12.7% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_teleport` | 30 | 619.0 | 487.3 | 746.1 | -19.0% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 248.9 | 166.7 | 320.6 | 27 | 0 | 3 | 90.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 348.0 | 272.9 | 421.5 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 203.9 | 165.2 | 239.9 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -407.7 | -479.7 | -330.4 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -2,854.1 | -3,358.1 | -2,312.8 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -5,912.1 | -6,956.1 | -4,790.8 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 129.3 | 3,154.4 | 2,198.7 | 955.7 | 7.39 | 2,181.5 | 4,229.7 | 1,810.7 | 258.7 | 258.7 | 0.0 | 3,154.4 | 3,671.7 | 5,741.0 | 8,327.7 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 106.0 | 49.7 | 155.0 | 26 | 0 | 4 | 86.7% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 136.6 | 53.9 | 203.3 | 25 | 0 | 5 | 83.3% |

### spectrum=uniform, eps=0.1, n=6

Traces: 30, cutoffs: 0, mean tests requested: 1,264.3, mean tests executed N(n): 251.8, grid qubits: 20.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 251.8 | 6,713.9 | 4,280.6 | 2,433.3 | 9.66 | 4,676.9 | 9,782.6 | 3,525.2 | 503.6 | 503.6 | 0.0 | 6,713.9 | 7,721.1 | 11,749.9 | 16,785.9 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 251.8 | 6,632.0 | 4,280.6 | 2,351.4 | 9.34 | 4,617.6 | 9,653.6 | 3,525.2 | 503.6 | 503.6 | 0.0 | 6,632.0 | 7,639.2 | 11,668.0 | 16,704.0 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 251.8 | 5,815.1 | 4,280.6 | 1,534.5 | 6.09 | 3,800.7 | 8,836.7 | 3,525.2 | 503.6 | 503.6 | 0.0 | 5,815.1 | 6,822.3 | 10,851.1 | 15,887.1 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 251.8 | 6,484.0 | 4,028.8 | 2,455.2 | 9.75 | 5,225.0 | 10,009.2 | 2,014.4 | 1,259.0 | 1,259.0 | 1,007.2 | 6,484.0 | 10,009.2 | 24,110.0 | 41,736.0 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 251.8 | 5,426.8 | 4,028.8 | 1,398.0 | 5.55 | 4,167.8 | 8,952.0 | 2,014.4 | 1,259.0 | 1,259.0 | 1,007.2 | 5,426.8 | 8,952.0 | 23,052.8 | 40,678.8 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 251.8 | 5,176.1 | 4,028.8 | 1,147.3 | 4.56 | 3,916.5 | 9,325.7 | 2,014.4 | 1,509.6 | 1,509.6 | 1,257.2 | 5,176.1 | 9,452.6 | 26,558.5 | 47,940.8 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | 81.9 | -83.3 | 255.7 | -1.2% | 18 | 0 | 12 | 60.0% |
| `ours_cm_relabel` | 30 | 898.8 | 703.9 | 1,103.0 | -13.4% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_norelabel` | 30 | 229.9 | 118.2 | 358.2 | -3.4% | 23 | 0 | 7 | 76.7% |
| `ours_mbu_relabel` | 30 | 1,287.1 | 988.0 | 1,550.9 | -19.2% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_teleport` | 30 | 1,537.8 | 1,205.5 | 1,820.7 | -22.9% | 29 | 0 | 1 | 96.7% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 816.8 | 632.6 | 1,025.4 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 1,057.3 | 819.9 | 1,263.5 | 28 | 0 | 2 | 93.3% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 250.6 | 201.0 | 297.4 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -500.6 | -594.2 | -401.5 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -3,505.7 | -4,160.7 | -2,811.4 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -7,262.0 | -8,618.7 | -5,823.7 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 251.8 | 6,285.5 | 4,280.6 | 2,004.9 | 7.96 | 4,285.6 | 8,163.2 | 3,525.2 | 503.6 | 503.6 | 0.0 | 6,285.5 | 7,292.7 | 11,321.5 | 16,357.5 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 428.4 | 332.4 | 525.9 | 28 | 0 | 2 | 93.3% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 470.4 | 306.8 | 644.0 | 24 | 0 | 6 | 80.0% |

### spectrum=uniform, eps=0.1, n=8

Traces: 30, cutoffs: 0, mean tests requested: 1,951.3, mean tests executed N(n): 375.1, grid qubits: 30.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 375.1 | 10,200.3 | 6,376.7 | 3,823.6 | 10.19 | 7,150.9 | 14,674.0 | 5,251.4 | 750.2 | 750.2 | 0.0 | 10,200.3 | 11,700.7 | 17,702.3 | 25,204.3 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 375.1 | 10,082.1 | 6,376.7 | 3,705.4 | 9.88 | 7,081.3 | 14,583.3 | 5,251.4 | 750.2 | 750.2 | 0.0 | 10,082.1 | 11,582.5 | 17,584.1 | 25,086.1 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 375.1 | 8,991.6 | 6,376.7 | 2,614.9 | 6.97 | 5,990.8 | 13,492.8 | 5,251.4 | 750.2 | 750.2 | 0.0 | 8,991.6 | 10,492.0 | 16,493.6 | 23,995.6 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 375.1 | 10,054.0 | 6,001.6 | 4,052.4 | 10.80 | 8,178.5 | 15,305.4 | 3,000.8 | 1,875.5 | 1,875.5 | 1,500.4 | 10,054.0 | 15,305.4 | 36,311.0 | 62,568.0 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 375.1 | 8,376.6 | 6,001.6 | 2,375.0 | 6.33 | 6,501.1 | 13,628.0 | 3,000.8 | 1,875.5 | 1,875.5 | 1,500.4 | 8,376.6 | 13,628.0 | 34,633.6 | 60,890.6 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 375.1 | 8,019.7 | 6,001.6 | 2,018.1 | 5.38 | 6,140.3 | 14,149.7 | 3,000.8 | 2,232.4 | 2,232.4 | 1,853.4 | 8,019.7 | 14,337.9 | 39,610.7 | 71,201.7 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | 118.2 | -54.1 | 282.6 | -1.2% | 19 | 0 | 11 | 63.3% |
| `ours_cm_relabel` | 30 | 1,208.7 | 964.0 | 1,459.7 | -11.8% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_norelabel` | 30 | 146.3 | 4.0 | 287.5 | -1.4% | 22 | 0 | 8 | 73.3% |
| `ours_mbu_relabel` | 30 | 1,823.7 | 1,515.7 | 2,113.6 | -17.9% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 2,180.6 | 1,826.6 | 2,504.5 | -21.4% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 1,090.5 | 861.9 | 1,303.5 | 29 | 0 | 1 | 96.7% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 1,677.4 | 1,378.9 | 1,950.1 | 29 | 0 | 1 | 96.7% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 356.9 | 303.3 | 405.2 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -709.9 | -806.4 | -603.1 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -4,977.1 | -5,653.9 | -4,227.0 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -10,311.1 | -11,713.2 | -8,757.2 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 375.1 | 9,461.1 | 6,376.7 | 3,084.4 | 8.22 | 6,417.2 | 12,061.7 | 5,251.4 | 750.2 | 750.2 | 0.0 | 9,461.1 | 10,961.5 | 16,963.1 | 24,465.1 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 739.2 | 604.0 | 877.5 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 469.5 | 293.4 | 644.6 | 26 | 0 | 4 | 86.7% |

### spectrum=uniform, eps=0.1, n=10

Traces: 30, cutoffs: 0, mean tests requested: 2,535.6, mean tests executed N(n): 493.4, grid qubits: 40.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 493.4 | 13,666.3 | 8,388.4 | 5,277.9 | 10.70 | 9,457.8 | 19,182.9 | 6,908.1 | 986.9 | 986.9 | 0.0 | 13,666.3 | 15,640.0 | 23,534.9 | 33,403.6 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 493.4 | 13,690.8 | 8,388.4 | 5,302.4 | 10.75 | 9,743.3 | 19,612.0 | 6,908.1 | 986.9 | 986.9 | 0.0 | 13,690.8 | 15,664.5 | 23,559.4 | 33,428.1 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 493.4 | 12,224.8 | 8,388.4 | 3,836.5 | 7.78 | 8,277.4 | 18,146.0 | 6,908.1 | 986.9 | 986.9 | 0.0 | 12,224.8 | 14,198.6 | 22,093.5 | 31,962.2 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 493.4 | 13,823.0 | 7,894.9 | 5,928.0 | 12.01 | 11,355.8 | 20,731.0 | 3,947.5 | 2,467.2 | 2,467.2 | 1,973.7 | 13,823.0 | 20,731.0 | 48,363.3 | 82,903.6 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 493.4 | 11,407.5 | 7,894.9 | 3,512.5 | 7.12 | 8,940.3 | 18,315.5 | 3,947.5 | 2,467.2 | 2,467.2 | 1,973.7 | 11,407.5 | 18,315.5 | 45,947.8 | 80,488.1 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 493.4 | 10,916.8 | 7,894.9 | 3,021.9 | 6.12 | 8,444.6 | 19,034.0 | 3,947.5 | 2,957.8 | 2,957.8 | 2,459.4 | 10,916.8 | 19,291.9 | 52,792.1 | 94,667.5 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -24.5 | -186.2 | 136.3 | +0.2% | 13 | 0 | 17 | 43.3% |
| `ours_cm_relabel` | 30 | 1,441.4 | 1,233.0 | 1,642.6 | -10.5% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_norelabel` | 30 | -156.7 | -342.0 | 18.5 | +1.1% | 12 | 0 | 18 | 40.0% |
| `ours_mbu_relabel` | 30 | 2,258.8 | 1,902.0 | 2,591.6 | -16.5% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_teleport` | 30 | 2,749.5 | 2,333.5 | 3,139.5 | -20.1% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 1,465.9 | 1,213.3 | 1,716.0 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 2,415.5 | 1,979.5 | 2,825.6 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 490.7 | 417.4 | 557.2 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -976.3 | -1,109.0 | -830.5 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -6,844.3 | -7,773.8 | -5,822.2 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -14,179.3 | -16,104.8 | -12,061.9 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 493.4 | 12,674.6 | 8,388.4 | 4,286.2 | 8.69 | 8,568.0 | 15,939.6 | 6,908.1 | 986.9 | 986.9 | 0.0 | 12,674.6 | 14,648.3 | 22,543.2 | 32,411.9 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 991.7 | 816.5 | 1,170.7 | 29 | 0 | 1 | 96.7% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 449.7 | 277.8 | 619.1 | 22 | 0 | 8 | 73.3% |

### spectrum=near_pure, eps=0.1, n=4

Traces: 30, cutoffs: 0, mean tests requested: 70.7, mean tests executed N(n): 31.7, grid qubits: 12.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 31.7 | 800.6 | 538.9 | 261.7 | 8.26 | 568.8 | 1,236.1 | 443.8 | 63.4 | 63.4 | 0.0 | 800.6 | 927.4 | 1,434.6 | 2,068.6 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 31.7 | 825.4 | 538.9 | 286.5 | 9.04 | 571.8 | 1,205.8 | 443.8 | 63.4 | 63.4 | 0.0 | 825.4 | 952.2 | 1,459.4 | 2,093.4 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 31.7 | 812.4 | 538.9 | 273.5 | 8.63 | 558.8 | 1,192.8 | 443.8 | 63.4 | 63.4 | 0.0 | 812.4 | 939.2 | 1,446.4 | 2,080.4 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 31.7 | 783.1 | 507.2 | 275.9 | 8.70 | 624.6 | 1,226.9 | 253.6 | 158.5 | 158.5 | 126.8 | 783.1 | 1,226.9 | 3,002.1 | 5,221.1 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 31.7 | 715.5 | 507.2 | 208.3 | 6.57 | 557.0 | 1,159.3 | 253.6 | 158.5 | 158.5 | 126.8 | 715.5 | 1,159.3 | 2,934.5 | 5,153.5 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 31.7 | 671.5 | 507.2 | 164.3 | 5.18 | 513.0 | 1,225.2 | 253.6 | 202.4 | 202.4 | 170.7 | 671.5 | 1,247.1 | 3,549.5 | 6,427.5 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -24.8 | -42.0 | -7.2 | +3.1% | 11 | 0 | 19 | 36.7% |
| `ours_cm_relabel` | 30 | -11.8 | -45.7 | 31.0 | +1.5% | 13 | 0 | 17 | 43.3% |
| `ours_mbu_norelabel` | 30 | 17.5 | 1.6 | 34.5 | -2.2% | 18 | 1 | 11 | 60.0% |
| `ours_mbu_relabel` | 30 | 85.1 | 52.2 | 136.2 | -10.6% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_teleport` | 30 | 129.1 | 84.3 | 199.1 | -16.1% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 13.0 | -18.4 | 53.9 | 12 | 0 | 18 | 40.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 67.7 | 41.9 | 107.9 | 29 | 0 | 1 | 96.7% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 43.9 | 31.5 | 63.6 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -87.9 | -127.2 | -63.1 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -615.1 | -890.4 | -441.5 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -1,274.1 | -1,844.4 | -914.5 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 31.7 | 698.3 | 538.9 | 159.4 | 5.03 | 443.0 | 936.6 | 443.8 | 63.4 | 63.4 | 0.0 | 698.3 | 825.1 | 1,332.3 | 1,966.3 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 102.3 | 85.8 | 119.2 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | -114.1 | -142.7 | -78.1 | 1 | 0 | 29 | 3.3% |

### spectrum=near_pure, eps=0.1, n=6

Traces: 30, cutoffs: 0, mean tests requested: 255.2, mean tests executed N(n): 86.4, grid qubits: 20.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 86.4 | 2,380.9 | 1,468.2 | 912.7 | 10.57 | 1,692.0 | 3,500.6 | 1,209.1 | 172.7 | 172.7 | 0.0 | 2,380.9 | 2,726.4 | 4,108.3 | 5,835.6 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 86.4 | 2,302.9 | 1,468.2 | 834.7 | 9.66 | 1,612.0 | 3,339.3 | 1,209.1 | 172.7 | 172.7 | 0.0 | 2,302.9 | 2,648.4 | 4,030.3 | 5,757.6 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 86.4 | 2,143.1 | 1,468.2 | 674.8 | 7.81 | 1,452.1 | 3,179.5 | 1,209.1 | 172.7 | 172.7 | 0.0 | 2,143.1 | 2,488.5 | 3,870.4 | 5,597.7 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 86.4 | 2,172.1 | 1,381.9 | 790.2 | 9.15 | 1,740.2 | 3,381.2 | 690.9 | 431.8 | 431.8 | 345.5 | 2,172.1 | 3,381.2 | 8,217.7 | 14,263.4 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 86.4 | 1,973.6 | 1,381.9 | 591.7 | 6.85 | 1,541.8 | 3,182.7 | 690.9 | 431.8 | 431.8 | 345.5 | 1,973.6 | 3,182.7 | 8,019.3 | 14,064.9 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 86.4 | 1,888.8 | 1,381.9 | 506.9 | 5.87 | 1,456.2 | 3,307.5 | 690.9 | 516.7 | 516.7 | 429.6 | 1,888.8 | 3,351.7 | 9,203.4 | 16,518.1 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | 78.0 | 30.5 | 131.5 | -3.3% | 22 | 0 | 8 | 73.3% |
| `ours_cm_relabel` | 30 | 237.9 | 107.5 | 396.2 | -10.0% | 28 | 0 | 2 | 93.3% |
| `ours_mbu_norelabel` | 30 | 208.9 | 158.8 | 263.8 | -8.8% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel` | 30 | 407.3 | 237.7 | 621.9 | -17.1% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 492.2 | 296.6 | 738.1 | -20.7% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 159.9 | 59.0 | 282.7 | 23 | 0 | 7 | 76.7% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 198.5 | 68.4 | 362.3 | 24 | 0 | 6 | 80.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 84.8 | 57.1 | 118.9 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -169.0 | -236.7 | -113.7 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -1,184.2 | -1,659.4 | -796.9 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -2,453.2 | -3,437.7 | -1,650.9 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 86.4 | 2,090.8 | 1,468.2 | 622.6 | 7.21 | 1,385.7 | 2,696.4 | 1,209.1 | 172.7 | 172.7 | 0.0 | 2,090.8 | 2,436.3 | 3,818.2 | 5,545.5 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 290.1 | 219.7 | 375.7 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | -52.2 | -132.7 | 44.2 | 5 | 0 | 25 | 16.7% |

### spectrum=near_pure, eps=0.1, n=8

Traces: 30, cutoffs: 0, mean tests requested: 519.8, mean tests executed N(n): 153.0, grid qubits: 30.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 153.0 | 4,355.5 | 2,600.4 | 1,755.1 | 11.47 | 3,018.1 | 6,082.5 | 2,141.5 | 305.9 | 305.9 | 0.0 | 4,355.5 | 4,967.4 | 7,414.9 | 10,474.2 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 153.0 | 4,403.1 | 2,600.4 | 1,802.7 | 11.78 | 3,179.4 | 6,238.7 | 2,141.5 | 305.9 | 305.9 | 0.0 | 4,403.1 | 5,015.0 | 7,462.5 | 10,521.8 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 153.0 | 4,086.8 | 2,600.4 | 1,486.4 | 9.72 | 2,863.1 | 5,922.4 | 2,141.5 | 305.9 | 305.9 | 0.0 | 4,086.8 | 4,698.7 | 7,146.1 | 10,205.5 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 153.0 | 4,197.9 | 2,447.5 | 1,750.5 | 11.44 | 3,433.1 | 6,339.5 | 1,223.7 | 764.8 | 764.8 | 611.9 | 4,197.9 | 6,339.5 | 14,905.6 | 25,613.3 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 153.0 | 3,724.4 | 2,447.5 | 1,277.0 | 8.35 | 2,959.6 | 5,866.0 | 1,223.7 | 764.8 | 764.8 | 611.9 | 3,724.4 | 5,866.0 | 14,432.1 | 25,139.8 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 153.0 | 3,566.9 | 2,447.5 | 1,119.4 | 7.32 | 2,798.5 | 6,089.8 | 1,223.7 | 922.4 | 922.4 | 765.9 | 3,566.9 | 6,177.5 | 16,620.2 | 29,673.5 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -47.6 | -123.6 | 35.8 | +1.1% | 11 | 0 | 19 | 36.7% |
| `ours_cm_relabel` | 30 | 268.7 | 97.7 | 458.6 | -6.2% | 18 | 0 | 12 | 60.0% |
| `ours_mbu_norelabel` | 30 | 157.6 | 106.6 | 211.9 | -3.6% | 26 | 0 | 4 | 86.7% |
| `ours_mbu_relabel` | 30 | 631.1 | 378.8 | 914.3 | -14.5% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 788.7 | 483.6 | 1,129.6 | -18.1% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 316.3 | 154.5 | 498.3 | 27 | 0 | 3 | 90.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 473.5 | 223.3 | 751.5 | 25 | 0 | 5 | 83.3% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 157.6 | 103.7 | 216.8 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -311.6 | -429.9 | -204.2 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -2,188.1 | -3,016.5 | -1,435.8 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -4,533.8 | -6,249.9 | -2,975.1 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 153.0 | 3,911.2 | 2,600.4 | 1,310.8 | 8.57 | 2,560.3 | 4,828.6 | 2,141.5 | 305.9 | 305.9 | 0.0 | 3,911.2 | 4,523.1 | 6,970.6 | 10,029.9 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 444.3 | 344.4 | 564.5 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | -175.6 | -271.6 | -63.2 | 5 | 0 | 25 | 16.7% |

### spectrum=near_pure, eps=0.1, n=10

Traces: 30, cutoffs: 0, mean tests requested: 859.7, mean tests executed N(n): 235.9, grid qubits: 40.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 235.9 | 6,920.8 | 4,010.9 | 2,909.9 | 12.33 | 4,759.4 | 9,428.3 | 3,303.1 | 471.9 | 471.9 | 0.0 | 6,920.8 | 7,864.5 | 11,639.4 | 16,358.1 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 235.9 | 7,222.5 | 4,010.9 | 3,211.7 | 13.61 | 5,335.1 | 10,053.7 | 3,303.1 | 471.9 | 471.9 | 0.0 | 7,222.5 | 8,166.3 | 11,941.2 | 16,659.9 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 235.9 | 6,592.5 | 4,010.9 | 2,581.7 | 10.94 | 4,705.1 | 9,423.7 | 3,303.1 | 471.9 | 471.9 | 0.0 | 6,592.5 | 7,536.3 | 11,311.2 | 16,029.9 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 235.9 | 6,941.6 | 3,774.9 | 3,166.7 | 13.42 | 5,762.0 | 10,244.7 | 1,887.5 | 1,179.7 | 1,179.7 | 943.7 | 6,941.6 | 10,244.7 | 23,457.0 | 39,972.3 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 235.9 | 6,077.6 | 3,774.9 | 2,302.6 | 9.76 | 4,897.9 | 9,380.6 | 1,887.5 | 1,179.7 | 1,179.7 | 943.7 | 6,077.6 | 9,380.6 | 22,592.9 | 39,108.2 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 235.9 | 5,856.6 | 3,774.9 | 2,081.7 | 8.82 | 4,672.0 | 9,694.5 | 1,887.5 | 1,400.6 | 1,400.6 | 1,159.7 | 5,856.6 | 9,817.5 | 25,661.0 | 45,465.3 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -301.8 | -429.7 | -180.7 | +4.4% | 6 | 0 | 24 | 20.0% |
| `ours_cm_relabel` | 30 | 328.2 | 98.1 | 592.3 | -4.7% | 17 | 0 | 13 | 56.7% |
| `ours_mbu_norelabel` | 30 | -20.9 | -167.5 | 114.9 | +0.3% | 18 | 0 | 12 | 60.0% |
| `ours_mbu_relabel` | 30 | 843.2 | 489.9 | 1,232.7 | -12.2% | 27 | 0 | 3 | 90.0% |
| `ours_mbu_teleport` | 30 | 1,064.1 | 651.6 | 1,520.7 | -15.4% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 630.0 | 332.9 | 956.8 | 27 | 0 | 3 | 90.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 864.1 | 436.7 | 1,325.5 | 24 | 0 | 6 | 80.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 220.9 | 157.3 | 289.9 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -436.9 | -575.0 | -309.4 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -3,068.1 | -4,034.5 | -2,176.9 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -6,357.1 | -8,359.2 | -4,510.9 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 235.9 | 6,283.7 | 4,010.9 | 2,272.8 | 9.63 | 4,118.5 | 7,626.3 | 3,303.1 | 471.9 | 471.9 | 0.0 | 6,283.7 | 7,227.4 | 11,002.3 | 15,721.0 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 637.1 | 494.0 | 797.2 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | -308.9 | -462.3 | -140.1 | 6 | 0 | 24 | 20.0% |

### spectrum=pure, eps=0.1, n=4

Traces: 30, cutoffs: 0, mean tests requested: 41.0, mean tests executed N(n): 26.9, grid qubits: 12.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 26.9 | 677.6 | 457.9 | 219.7 | 8.16 | 482.8 | 1,052.5 | 377.1 | 53.9 | 53.9 | 0.0 | 677.6 | 785.3 | 1,216.2 | 1,754.9 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 26.9 | 700.8 | 457.9 | 242.9 | 9.02 | 485.3 | 1,024.0 | 377.1 | 53.9 | 53.9 | 0.0 | 700.8 | 808.5 | 1,239.4 | 1,778.1 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 26.9 | 705.7 | 457.9 | 247.9 | 9.20 | 490.3 | 1,028.9 | 377.1 | 53.9 | 53.9 | 0.0 | 705.7 | 813.5 | 1,244.4 | 1,783.1 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 26.9 | 662.6 | 430.9 | 231.7 | 8.60 | 527.9 | 1,039.7 | 215.5 | 134.7 | 134.7 | 107.7 | 662.6 | 1,039.7 | 2,547.9 | 4,433.3 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 26.9 | 613.1 | 430.9 | 182.1 | 6.76 | 478.4 | 990.1 | 215.5 | 134.7 | 134.7 | 107.7 | 613.1 | 990.1 | 2,498.4 | 4,383.7 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 26.9 | 578.0 | 430.9 | 147.1 | 5.46 | 443.3 | 1,042.7 | 215.5 | 169.7 | 169.7 | 142.8 | 578.0 | 1,060.3 | 2,989.3 | 5,400.7 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -23.2 | -40.6 | -5.3 | +3.4% | 12 | 0 | 18 | 40.0% |
| `ours_cm_relabel` | 30 | -28.2 | -50.7 | -5.9 | +4.2% | 12 | 0 | 18 | 40.0% |
| `ours_mbu_norelabel` | 30 | 15.0 | 0.8 | 29.6 | -2.2% | 18 | 1 | 11 | 60.0% |
| `ours_mbu_relabel` | 30 | 64.5 | 49.9 | 80.3 | -9.5% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_teleport` | 30 | 99.6 | 81.5 | 119.1 | -14.7% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | -5.0 | -24.8 | 15.0 | 11 | 0 | 19 | 36.7% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 49.5 | 37.7 | 62.4 | 29 | 0 | 1 | 96.7% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 35.1 | 30.3 | 40.2 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -70.1 | -80.4 | -60.5 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -490.9 | -562.8 | -423.7 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -1,016.9 | -1,165.8 | -877.7 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 26.9 | 575.7 | 457.9 | 117.8 | 4.37 | 353.2 | 767.8 | 377.1 | 53.9 | 53.9 | 0.0 | 575.7 | 683.4 | 1,114.3 | 1,653.0 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 101.9 | 85.6 | 118.5 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | -130.1 | -150.2 | -109.8 | 0 | 0 | 30 | 0.0% |

### spectrum=pure, eps=0.1, n=6

Traces: 30, cutoffs: 0, mean tests requested: 66.0, mean tests executed N(n): 52.2, grid qubits: 20.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 52.2 | 1,446.5 | 886.8 | 559.7 | 10.73 | 1,024.5 | 2,131.8 | 730.3 | 104.3 | 104.3 | 0.0 | 1,446.5 | 1,655.2 | 2,489.9 | 3,533.2 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 52.2 | 1,415.0 | 886.8 | 528.2 | 10.12 | 997.7 | 2,041.0 | 730.3 | 104.3 | 104.3 | 0.0 | 1,415.0 | 1,623.7 | 2,458.3 | 3,501.7 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 52.2 | 1,366.2 | 886.8 | 479.4 | 9.19 | 948.9 | 1,992.2 | 730.3 | 104.3 | 104.3 | 0.0 | 1,366.2 | 1,574.9 | 2,409.5 | 3,452.9 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 52.2 | 1,281.7 | 834.7 | 447.1 | 8.57 | 1,020.9 | 2,012.1 | 417.3 | 260.8 | 260.8 | 208.7 | 1,281.7 | 2,012.1 | 4,933.4 | 8,585.1 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 52.2 | 1,244.6 | 834.7 | 409.9 | 7.86 | 983.8 | 1,974.9 | 417.3 | 260.8 | 260.8 | 208.7 | 1,244.6 | 1,974.9 | 4,896.3 | 8,547.9 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 52.2 | 1,194.4 | 834.7 | 359.7 | 6.90 | 933.3 | 2,049.3 | 417.3 | 311.0 | 311.0 | 258.6 | 1,194.4 | 2,075.1 | 5,597.7 | 10,001.1 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | 31.5 | 0.3 | 62.7 | -2.2% | 20 | 0 | 10 | 66.7% |
| `ours_cm_relabel` | 30 | 80.3 | 55.4 | 106.5 | -5.6% | 28 | 0 | 2 | 93.3% |
| `ours_mbu_norelabel` | 30 | 164.8 | 135.9 | 194.3 | -11.4% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel` | 30 | 201.9 | 177.3 | 227.5 | -14.0% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 252.1 | 227.1 | 278.1 | -17.4% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 48.8 | 26.0 | 71.9 | 23 | 0 | 7 | 76.7% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 37.1 | 21.1 | 54.3 | 23 | 0 | 7 | 76.7% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 50.2 | 45.1 | 55.7 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -100.1 | -111.1 | -90.0 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -701.5 | -778.0 | -630.5 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -1,453.1 | -1,611.7 | -1,306.2 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 52.2 | 1,229.0 | 886.8 | 342.2 | 6.56 | 777.5 | 1,552.4 | 730.3 | 104.3 | 104.3 | 0.0 | 1,229.0 | 1,437.7 | 2,272.4 | 3,315.7 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 217.5 | 186.8 | 247.5 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | -137.2 | -164.3 | -105.5 | 1 | 0 | 29 | 3.3% |

### spectrum=pure, eps=0.1, n=8

Traces: 30, cutoffs: 0, mean tests requested: 93.0, mean tests executed N(n): 78.6, grid qubits: 30.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 78.6 | 2,298.8 | 1,336.8 | 962.0 | 12.23 | 1,590.4 | 3,169.2 | 1,100.9 | 157.3 | 157.3 | 0.0 | 2,298.8 | 2,613.3 | 3,871.4 | 5,444.1 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 78.6 | 2,359.0 | 1,336.8 | 1,022.3 | 13.00 | 1,730.0 | 3,302.6 | 1,100.9 | 157.3 | 157.3 | 0.0 | 2,359.0 | 2,673.6 | 3,931.7 | 5,504.4 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 78.6 | 2,279.8 | 1,336.8 | 943.1 | 11.99 | 1,650.8 | 3,223.4 | 1,100.9 | 157.3 | 157.3 | 0.0 | 2,279.8 | 2,594.4 | 3,852.5 | 5,425.2 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 78.6 | 2,159.6 | 1,258.1 | 901.4 | 11.46 | 1,766.4 | 3,260.4 | 629.1 | 393.2 | 393.2 | 314.5 | 2,159.6 | 3,260.4 | 7,663.9 | 13,168.2 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 78.6 | 2,041.2 | 1,258.1 | 783.1 | 9.96 | 1,648.1 | 3,142.1 | 629.1 | 393.2 | 393.2 | 314.5 | 2,041.2 | 3,142.1 | 7,545.6 | 13,049.9 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 78.6 | 1,964.8 | 1,258.1 | 706.7 | 8.99 | 1,568.7 | 3,246.4 | 629.1 | 469.6 | 469.6 | 388.0 | 1,964.8 | 3,292.0 | 8,600.8 | 15,236.8 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -60.3 | -109.4 | -11.2 | +2.6% | 10 | 0 | 20 | 33.3% |
| `ours_cm_relabel` | 30 | 18.9 | -26.2 | 64.6 | -0.8% | 15 | 0 | 15 | 50.0% |
| `ours_mbu_norelabel` | 30 | 139.2 | 94.2 | 185.9 | -6.1% | 26 | 0 | 4 | 86.7% |
| `ours_mbu_relabel` | 30 | 257.5 | 208.4 | 305.6 | -11.2% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_teleport` | 30 | 334.0 | 283.1 | 383.6 | -14.5% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 79.2 | 36.2 | 120.8 | 25 | 0 | 5 | 83.3% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 118.3 | 78.2 | 160.1 | 24 | 0 | 6 | 80.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 76.4 | 70.4 | 82.5 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -149.9 | -161.7 | -138.3 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -1,055.2 | -1,138.4 | -973.0 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -2,186.9 | -2,359.4 | -2,016.3 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 78.6 | 1,976.3 | 1,336.8 | 639.5 | 8.13 | 1,232.0 | 2,378.3 | 1,100.9 | 157.3 | 157.3 | 0.0 | 1,976.3 | 2,290.8 | 3,548.9 | 5,121.6 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 322.5 | 275.8 | 368.3 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | -303.6 | -333.6 | -273.7 | 0 | 0 | 30 | 0.0% |

### spectrum=pure, eps=0.1, n=10

Traces: 30, cutoffs: 0, mean tests requested: 120.0, mean tests executed N(n): 106.8, grid qubits: 40.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 106.8 | 3,324.0 | 1,816.2 | 1,507.8 | 14.11 | 2,270.1 | 4,395.0 | 1,495.7 | 213.7 | 213.7 | 0.0 | 3,324.0 | 3,751.3 | 5,460.6 | 7,597.3 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 106.8 | 3,477.3 | 1,816.2 | 1,661.1 | 15.55 | 2,622.6 | 4,759.3 | 1,495.7 | 213.7 | 213.7 | 0.0 | 3,477.3 | 3,904.6 | 5,614.0 | 7,750.6 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 106.8 | 3,334.5 | 1,816.2 | 1,518.3 | 14.21 | 2,479.8 | 4,616.5 | 1,495.7 | 213.7 | 213.7 | 0.0 | 3,334.5 | 3,761.8 | 5,471.1 | 7,607.8 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 106.8 | 3,197.2 | 1,709.3 | 1,487.8 | 13.93 | 2,663.0 | 4,692.8 | 854.7 | 534.2 | 534.2 | 427.3 | 3,197.2 | 4,692.8 | 10,675.5 | 18,153.8 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 106.8 | 3,053.1 | 1,709.3 | 1,343.8 | 12.58 | 2,519.0 | 4,548.8 | 854.7 | 534.2 | 534.2 | 427.3 | 3,053.1 | 4,548.8 | 10,531.5 | 18,009.8 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 106.8 | 2,945.2 | 1,709.3 | 1,235.8 | 11.57 | 2,406.1 | 4,693.6 | 854.7 | 642.1 | 642.1 | 530.4 | 2,945.2 | 4,759.8 | 12,018.5 | 21,091.8 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -153.3 | -228.1 | -78.0 | +4.6% | 9 | 0 | 21 | 30.0% |
| `ours_cm_relabel` | 30 | -10.5 | -64.9 | 45.8 | +0.3% | 12 | 0 | 18 | 40.0% |
| `ours_mbu_norelabel` | 30 | 126.8 | 57.3 | 194.5 | -3.8% | 23 | 0 | 7 | 76.7% |
| `ours_mbu_relabel` | 30 | 270.8 | 210.4 | 330.7 | -8.1% | 27 | 0 | 3 | 90.0% |
| `ours_mbu_teleport` | 30 | 378.8 | 320.0 | 437.4 | -11.4% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 142.8 | 94.8 | 189.5 | 26 | 0 | 4 | 86.7% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 144.0 | 87.4 | 202.4 | 22 | 0 | 8 | 73.3% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 108.0 | 102.6 | 113.6 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -211.0 | -221.3 | -201.3 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -1,487.0 | -1,560.5 | -1,416.6 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -3,082.0 | -3,234.7 | -2,935.6 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 106.8 | 2,825.2 | 1,816.2 | 1,009.0 | 9.44 | 1,734.8 | 3,266.7 | 1,495.7 | 213.7 | 213.7 | 0.0 | 2,825.2 | 3,252.5 | 4,961.8 | 7,098.5 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 498.8 | 420.2 | 580.0 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | -509.3 | -556.4 | -462.8 | 0 | 0 | 30 | 0.0% |

### spectrum=mixed, eps=0.01, n=4

Traces: 30, cutoffs: 0, mean tests requested: 1,026.6, mean tests executed N(n): 174.4, grid qubits: 12.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 174.4 | 4,339.2 | 2,964.8 | 1,374.4 | 7.88 | 3,090.7 | 6,677.0 | 2,441.6 | 348.8 | 348.8 | 0.0 | 4,339.2 | 5,036.8 | 7,827.2 | 11,315.2 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 174.4 | 4,425.9 | 2,964.8 | 1,461.1 | 8.38 | 3,030.7 | 6,518.7 | 2,441.6 | 348.8 | 348.8 | 0.0 | 4,425.9 | 5,123.5 | 7,913.9 | 11,401.9 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 174.4 | 4,080.3 | 2,964.8 | 1,115.5 | 6.40 | 2,685.1 | 6,173.1 | 2,441.6 | 348.8 | 348.8 | 0.0 | 4,080.3 | 4,777.9 | 7,568.3 | 11,056.3 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 174.4 | 4,319.5 | 2,790.4 | 1,529.1 | 8.77 | 3,447.5 | 6,761.1 | 1,395.2 | 872.0 | 872.0 | 697.6 | 4,319.5 | 6,761.1 | 16,527.5 | 28,735.5 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 174.4 | 3,844.5 | 2,790.4 | 1,054.1 | 6.04 | 2,972.5 | 6,286.1 | 1,395.2 | 872.0 | 872.0 | 697.6 | 3,844.5 | 6,286.1 | 16,052.5 | 28,260.5 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 174.4 | 3,572.6 | 2,790.4 | 782.2 | 4.49 | 2,700.6 | 6,693.9 | 1,395.2 | 1,143.9 | 1,143.9 | 969.5 | 3,572.6 | 6,829.8 | 19,858.6 | 36,144.6 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -86.7 | -158.8 | -20.2 | +2.0% | 9 | 0 | 21 | 30.0% |
| `ours_cm_relabel` | 30 | 258.9 | 119.4 | 389.1 | -6.0% | 22 | 0 | 8 | 73.3% |
| `ours_mbu_norelabel` | 30 | 19.7 | -75.2 | 108.8 | -0.5% | 20 | 0 | 10 | 66.7% |
| `ours_mbu_relabel` | 30 | 494.7 | 364.0 | 627.8 | -11.4% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 766.6 | 584.0 | 948.9 | -17.7% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 345.6 | 196.6 | 479.5 | 23 | 0 | 7 | 76.7% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 475.1 | 350.8 | 598.0 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 271.9 | 214.1 | 326.0 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -543.7 | -652.0 | -428.3 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -3,806.1 | -4,564.0 | -2,997.8 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -7,884.1 | -9,454.0 | -6,209.7 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 174.4 | 4,229.3 | 2,964.8 | 1,264.5 | 7.25 | 2,932.1 | 5,699.0 | 2,441.6 | 348.8 | 348.8 | 0.0 | 4,229.3 | 4,926.9 | 7,717.3 | 11,205.3 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 109.9 | 39.3 | 174.2 | 23 | 0 | 7 | 76.7% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 149.0 | 9.3 | 275.7 | 19 | 0 | 11 | 63.3% |

### spectrum=mixed, eps=0.01, n=6

Traces: 30, cutoffs: 0, mean tests requested: 2,059.0, mean tests executed N(n): 347.9, grid qubits: 20.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 347.9 | 9,204.7 | 5,913.7 | 3,291.0 | 9.46 | 6,417.7 | 13,371.2 | 4,870.1 | 695.7 | 695.7 | 0.0 | 9,204.7 | 10,596.2 | 16,162.1 | 23,119.4 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 347.9 | 9,317.7 | 5,913.7 | 3,403.9 | 9.79 | 6,534.7 | 13,492.1 | 4,870.1 | 695.7 | 695.7 | 0.0 | 9,317.7 | 10,709.1 | 16,275.0 | 23,232.3 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 347.9 | 8,175.4 | 5,913.7 | 2,261.6 | 6.50 | 5,392.4 | 12,349.8 | 4,870.1 | 695.7 | 695.7 | 0.0 | 8,175.4 | 9,566.8 | 15,132.7 | 22,090.0 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 347.9 | 9,040.3 | 5,565.9 | 3,474.5 | 9.99 | 7,301.0 | 13,910.5 | 2,782.9 | 1,739.3 | 1,739.3 | 1,391.5 | 9,040.3 | 13,910.5 | 33,391.0 | 57,741.7 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 347.9 | 7,643.9 | 5,565.9 | 2,078.0 | 5.97 | 5,904.6 | 12,514.0 | 2,782.9 | 1,739.3 | 1,739.3 | 1,391.5 | 7,643.9 | 12,514.0 | 31,994.6 | 56,345.2 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 347.9 | 7,271.5 | 5,565.9 | 1,705.6 | 4.90 | 5,531.3 | 13,069.8 | 2,782.9 | 2,111.8 | 2,111.8 | 1,763.1 | 7,271.5 | 13,258.1 | 37,204.5 | 67,137.5 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -112.9 | -254.3 | 21.1 | +1.2% | 14 | 0 | 16 | 46.7% |
| `ours_cm_relabel` | 30 | 1,029.4 | 827.7 | 1,226.6 | -11.2% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_norelabel` | 30 | 164.4 | 23.5 | 300.0 | -1.8% | 19 | 0 | 11 | 63.3% |
| `ours_mbu_relabel` | 30 | 1,560.8 | 1,100.0 | 1,940.7 | -17.0% | 29 | 0 | 1 | 96.7% |
| `ours_mbu_teleport` | 30 | 1,933.3 | 1,468.1 | 2,333.2 | -21.0% | 29 | 0 | 1 | 96.7% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 1,142.3 | 925.6 | 1,354.9 | 29 | 0 | 1 | 96.7% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 1,396.4 | 964.9 | 1,771.2 | 28 | 0 | 2 | 93.3% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 372.4 | 303.1 | 440.6 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -744.0 | -880.3 | -605.7 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -5,209.9 | -6,163.8 | -4,241.1 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -10,792.2 | -12,768.1 | -8,785.5 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 347.9 | 8,664.4 | 5,913.7 | 2,750.7 | 7.91 | 5,908.8 | 11,224.6 | 4,870.1 | 695.7 | 695.7 | 0.0 | 8,664.4 | 10,055.9 | 15,621.8 | 22,579.1 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 540.3 | 411.2 | 669.5 | 28 | 0 | 2 | 93.3% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 489.1 | 323.5 | 650.8 | 23 | 0 | 7 | 76.7% |

### spectrum=mixed, eps=0.01, n=8

Traces: 30, cutoffs: 0, mean tests requested: 3,220.7, mean tests executed N(n): 559.5, grid qubits: 30.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 559.5 | 15,182.1 | 9,510.9 | 5,671.2 | 10.14 | 10,525.0 | 21,668.5 | 7,832.5 | 1,118.9 | 1,118.9 | 0.0 | 15,182.1 | 17,420.0 | 26,371.5 | 37,560.8 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 559.5 | 15,360.0 | 9,510.9 | 5,849.1 | 10.45 | 10,884.3 | 22,073.6 | 7,832.5 | 1,118.9 | 1,118.9 | 0.0 | 15,360.0 | 17,597.9 | 26,549.4 | 37,738.7 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 559.5 | 13,649.3 | 9,510.9 | 4,138.4 | 7.40 | 9,173.6 | 20,362.9 | 7,832.5 | 1,118.9 | 1,118.9 | 0.0 | 13,649.3 | 15,887.2 | 24,838.7 | 36,028.0 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 559.5 | 15,300.4 | 8,951.5 | 6,348.9 | 11.35 | 12,503.0 | 23,132.9 | 4,475.7 | 2,797.3 | 2,797.3 | 2,237.9 | 15,300.4 | 23,132.9 | 54,463.0 | 93,625.7 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 559.5 | 12,607.3 | 8,951.5 | 3,655.8 | 6.53 | 9,810.0 | 20,439.8 | 4,475.7 | 2,797.3 | 2,797.3 | 2,237.9 | 12,607.3 | 20,439.8 | 51,770.0 | 90,932.6 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 559.5 | 12,063.8 | 8,951.5 | 3,112.3 | 5.56 | 9,261.9 | 21,239.1 | 4,475.7 | 3,340.8 | 3,340.8 | 2,776.8 | 12,063.8 | 21,522.3 | 59,356.1 | 106,648.5 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -177.9 | -363.2 | 31.6 | +1.2% | 9 | 0 | 21 | 30.0% |
| `ours_cm_relabel` | 30 | 1,532.8 | 1,234.2 | 1,828.1 | -10.1% | 28 | 0 | 2 | 93.3% |
| `ours_mbu_norelabel` | 30 | -118.2 | -313.2 | 64.4 | +0.8% | 13 | 0 | 17 | 43.3% |
| `ours_mbu_relabel` | 30 | 2,574.8 | 2,225.7 | 2,883.6 | -17.0% | 30 | 0 | 0 | 100.0% |
| `ours_mbu_teleport` | 30 | 3,118.3 | 2,718.1 | 3,472.7 | -20.5% | 30 | 0 | 0 | 100.0% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 1,710.7 | 1,463.1 | 1,948.6 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 2,693.1 | 2,346.3 | 2,979.3 | 29 | 0 | 1 | 96.7% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 543.5 | 477.2 | 604.7 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -1,082.4 | -1,204.5 | -950.2 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -7,586.2 | -8,441.5 | -6,660.1 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -15,715.8 | -17,487.4 | -13,797.8 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 559.5 | 14,339.2 | 9,510.9 | 4,828.3 | 8.63 | 9,784.5 | 18,303.9 | 7,832.5 | 1,118.9 | 1,118.9 | 0.0 | 14,339.2 | 16,577.1 | 25,528.6 | 36,717.9 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 842.9 | 698.5 | 989.5 | 30 | 0 | 0 | 100.0% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 689.9 | 479.0 | 901.3 | 26 | 0 | 4 | 86.7% |

### spectrum=mixed, eps=0.01, n=10

Traces: 30, cutoffs: 0, mean tests requested: 4,030.8, mean tests executed N(n): 723.8, grid qubits: 40.

#### Online Routers

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_online_cm` | `cruz_murta_bell` | 30 | 0 | 723.8 | 19,982.0 | 12,304.0 | 7,678.0 | 10.61 | 13,896.1 | 28,304.2 | 10,132.7 | 1,447.5 | 1,447.5 | 0.0 | 19,982.0 | 22,877.1 | 34,457.4 | 48,932.7 |
| `ours_cm_norelabel` | `cruz_murta_bell` | 30 | 0 | 723.8 | 20,443.8 | 12,304.0 | 8,139.8 | 11.25 | 14,653.7 | 29,129.0 | 10,132.7 | 1,447.5 | 1,447.5 | 0.0 | 20,443.8 | 23,338.9 | 34,919.2 | 49,394.5 |
| `ours_cm_relabel` | `cruz_murta_bell` | 30 | 0 | 723.8 | 18,170.4 | 12,304.0 | 5,866.4 | 8.11 | 12,380.3 | 26,855.6 | 10,132.7 | 1,447.5 | 1,447.5 | 0.0 | 18,170.4 | 21,065.5 | 32,645.8 | 47,121.1 |
| `ours_mbu_norelabel` | `parity_mbu_aligned` | 30 | 0 | 723.8 | 20,221.3 | 11,580.3 | 8,641.0 | 11.94 | 16,602.5 | 30,354.0 | 5,790.1 | 3,618.8 | 3,618.8 | 2,895.1 | 20,221.3 | 30,354.0 | 70,885.0 | 121,548.6 |
| `ours_mbu_relabel` | `parity_mbu_aligned` | 30 | 0 | 723.8 | 16,902.9 | 11,580.3 | 5,322.6 | 7.35 | 13,284.0 | 27,035.6 | 5,790.1 | 3,618.8 | 3,618.8 | 2,895.1 | 16,902.9 | 27,035.6 | 67,566.5 | 118,230.2 |
| `ours_mbu_teleport` | `parity_mbu_aligned` | 30 | 0 | 723.8 | 16,239.5 | 11,580.3 | 4,659.2 | 6.44 | 12,611.4 | 27,998.3 | 5,790.1 | 4,282.2 | 4,282.2 | 3,549.2 | 16,239.5 | 28,353.1 | 76,807.5 | 137,375.5 |

#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)

| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel` | 30 | -461.8 | -660.6 | -268.1 | +2.3% | 7 | 0 | 23 | 23.3% |
| `ours_cm_relabel` | 30 | 1,811.6 | 1,383.9 | 2,201.0 | -9.1% | 27 | 0 | 3 | 90.0% |
| `ours_mbu_norelabel` | 30 | -239.3 | -471.9 | -14.0 | +1.2% | 12 | 0 | 18 | 40.0% |
| `ours_mbu_relabel` | 30 | 3,079.2 | 2,538.8 | 3,555.6 | -15.4% | 28 | 0 | 2 | 93.3% |
| `ours_mbu_teleport` | 30 | 3,742.5 | 3,124.7 | 4,275.6 | -18.7% | 28 | 0 | 2 | 93.3% |

#### Paired Relabeling Gain and Teleport Trade-Off

| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ours_cm_norelabel - ours_cm_relabel` | `cnot_total` | 30 | 2,273.4 | 1,815.0 | 2,675.9 | 27 | 0 | 3 | 90.0% |
| `ours_mbu_norelabel - ours_mbu_relabel` | `cnot_total` | 30 | 3,318.4 | 2,724.8 | 3,848.6 | 29 | 0 | 1 | 96.7% |
| `ours_mbu_relabel - ours_mbu_teleport` | `cnot_total` | 30 | 663.4 | 570.7 | 745.2 | 30 | 0 | 0 | 100.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_1` | 30 | -1,317.5 | -1,480.7 | -1,132.5 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_5` | 30 | -9,241.0 | -10,384.3 | -7,944.3 | 0 | 0 | 30 | 0.0% |
| `ours_mbu_relabel - ours_mbu_teleport` | `weighted_alpha_10` | 30 | -19,145.3 | -21,514.6 | -16,459.6 | 0 | 0 | 30 | 0.0% |

#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)

| variant | template | runs | failures | tests | cnot_total | cnot_encoding | cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `ls_offline_cm` | `cruz_murta_bell` | 30 | 0 | 723.8 | 18,792.4 | 12,304.0 | 6,488.4 | 8.96 | 12,727.3 | 23,664.5 | 10,132.7 | 1,447.5 | 1,447.5 | 0.0 | 18,792.4 | 21,687.5 | 33,267.8 | 47,743.1 |

| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ls_online_cm - ls_offline_cm` | 30 | 1,189.6 | 992.9 | 1,386.1 | 29 | 0 | 1 | 96.7% |
| `ls_offline_cm - ours_cm_relabel` | 30 | 622.0 | 292.5 | 926.1 | 26 | 0 | 4 | 86.7% |

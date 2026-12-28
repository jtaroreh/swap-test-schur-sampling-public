# Faithful-Mode Trace Model Validation

Compares `schur.trace_model.model_trace(..., mode="faithful")` against exact
`schur.protocol.generate_trace(..., mode="faithful")` (reusing cached traces from
`results/v2/traces/` strictly read-only).

## Setup

- `eps`: `0.1`
- `spectra`: `mixed, uniform, pure`
- `ns` (Criterion 1): `4, 6, 8, 10`
- `n_traces` per `(spectrum, n)` slice: `100` (1200 exact + 1200 model traces total)
- Cached exact traces reused (read-only): `360` / `1200`
- `route_ns` (Criterion 2, `mixed`, `eps=0.1`): `6, 8, 10`, `n_route=20`
- Bootstrap resamples: `10000` (seed `12345`, percentile 95% CI)
- RNG stream independence: exact uses `default_rng(seed)` (`[seed, 0]`); model uses `default_rng([seed, 2])` and `default_rng([seed, 1])`.
- Total cutoff hits: exact = `0`, model = `0`
- Wall time: `105.42s` (`workers=6`)

## Criterion 1: Post-`SkipDetermined` `swap_test_count`

Pass rule per slice: `rel_err <= 0.05` OR `|mean_model - mean_exact| <= 2.0 * combined_se`.

| spectrum | n | N | mean_exact | mean_model | diff | rel_err | combined_se | z | cutoffs (E/M) | status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| mixed | 4 | 100 | 123.68 | 128.01 | +4.33 | 3.50% | 9.10 | 0.48 | 0/0 | PASS |
| mixed | 6 | 100 | 243.69 | 257.17 | +13.48 | 5.53% | 12.87 | 1.05 | 0/0 | PASS |
| mixed | 8 | 100 | 374.97 | 396.01 | +21.04 | 5.61% | 16.42 | 1.28 | 0/0 | PASS |
| mixed | 10 | 100 | 511.20 | 535.83 | +24.63 | 4.82% | 19.97 | 1.23 | 0/0 | PASS |
| uniform | 4 | 100 | 134.70 | 127.27 | -7.43 | 5.52% | 8.79 | 0.84 | 0/0 | PASS |
| uniform | 6 | 100 | 259.58 | 252.11 | -7.47 | 2.88% | 11.51 | 0.65 | 0/0 | PASS |
| uniform | 8 | 100 | 372.97 | 386.28 | +13.31 | 3.57% | 17.79 | 0.75 | 0/0 | PASS |
| uniform | 10 | 100 | 530.90 | 517.17 | -13.73 | 2.59% | 18.79 | 0.73 | 0/0 | PASS |
| pure | 4 | 100 | 27.24 | 27.50 | +0.26 | 0.95% | 0.43 | 0.60 | 0/0 | PASS |
| pure | 6 | 100 | 53.35 | 52.89 | -0.46 | 0.86% | 0.48 | 0.96 | 0/0 | PASS |
| pure | 8 | 100 | 79.70 | 80.24 | +0.54 | 0.68% | 0.50 | 1.08 | 0/0 | PASS |
| pure | 10 | 100 | 106.92 | 107.28 | +0.36 | 0.34% | 0.51 | 0.71 | 0/0 | PASS |

Criterion 1 summary: **12/12 slices PASS** (`PASS`)

## Criterion 2: Downstream Routing (`mixed`, `eps=0.1`)

Routers:
- `SkipDetermined(LeaveInPlace(n, "cruz_murta_bell", "grid", relabel=True, moves=True, line_up=True, telemetry=tel))`
- `SkipDetermined(LightSabreOnline(n, "grid", seed=0, trials=8))`

Pass rule per metric: `rel_err <= 0.06` OR 95% bootstrap CIs overlap (`lo_m <= hi_e and lo_e <= hi_m`).

| n | N | router | metric | mean_exact | exact 95% CI | mean_model | model 95% CI | rel_err | CI overlap | cutoffs (E/M) | status |
| ---: | ---: | --- | --- | ---: | --- | ---: | --- | ---: | :---: | :---: | :---: |
| 6 | 20 | LeaveInPlace | cnot_routing | 1678.40 | [1378.40, 1941.25] | 1612.30 | [1329.59, 1857.35] | 3.94% | yes | 0/0 | PASS |
| 6 | 20 | LeaveInPlace | relabel_accepted | 118.00 | [98.40, 133.45] | 105.95 | [86.15, 122.90] | 10.21% | yes | 0/0 | PASS |
| 6 | 20 | LightSabreOnline | cnot_routing | 2646.90 | [2235.00, 2988.15] | 2439.75 | [2040.29, 2779.37] | 7.83% | yes | 0/0 | PASS |
| 8 | 20 | LeaveInPlace | cnot_routing | 2876.45 | [2442.24, 3269.00] | 2944.95 | [2798.35, 3092.90] | 2.38% | yes | 0/0 | PASS |
| 8 | 20 | LeaveInPlace | relabel_accepted | 163.05 | [135.80, 185.90] | 182.45 | [174.15, 190.95] | 11.90% | yes | 0/0 | PASS |
| 8 | 20 | LightSabreOnline | cnot_routing | 4039.35 | [3402.89, 4585.07] | 4217.70 | [3971.69, 4453.06] | 4.42% | yes | 0/0 | PASS |
| 10 | 20 | LeaveInPlace | cnot_routing | 4438.05 | [4025.69, 4795.65] | 4189.25 | [3594.74, 4657.23] | 5.61% | yes | 0/0 | PASS |
| 10 | 20 | LeaveInPlace | relabel_accepted | 233.80 | [208.35, 250.40] | 232.60 | [208.55, 248.95] | 0.51% | yes | 0/0 | PASS |
| 10 | 20 | LightSabreOnline | cnot_routing | 5903.40 | [5368.04, 6281.56] | 5954.55 | [5273.09, 6489.45] | 0.87% | yes | 0/0 | PASS |

Criterion 2 summary: **9/9 metrics PASS** (`PASS`)

## Informational Routing Totals (not gated)

| n | N | swap_tests (E/M) | LeaveInPlace cnot_total (E/M) | LightSabreOnline cnot_total (E/M) |
| ---: | ---: | :---: | :---: | :---: |
| 6 | 20 | 281.45 / 249.05 | 6463.05 / 5846.15 | 7431.55 / 6673.60 |
| 8 | 20 | 391.45 / 414.60 | 9531.10 / 9993.15 | 10694.00 / 11265.90 |
| 10 | 20 | 541.35 / 535.25 | 13641.00 / 13288.50 | 15106.35 / 15053.80 |

OVERALL: PASS

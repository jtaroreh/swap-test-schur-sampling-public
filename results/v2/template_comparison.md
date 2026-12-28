# SWAP-test template comparison

Written by `.venv/bin/python experiments/compare_templates.py` from `schur.swap_test.TEMPLATES`.

| Template | CNOTs | CNOT depth | Total depth | 1Q gates | T-count | Measurements | Resets | Conditioned | Ancillas | Tile | In-place | Outcome cbits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---:|
| `fredkin_naive` | 34 | 30 | 36 | 20 | 14 | 1 | 1 | 0 | 1 | 2x3 | yes | 1 |
| `parity_margolus` | 17 | 15 | 25 | 26 | 12 | 3 | 3 | 2 | 2 | 2x3 | yes | 1 |
| `parity_mbu` | 16 | 14 | 26 | 25 | 8 | 5 | 5 | 4 | 2 | 2x3 | yes | 1 |
| `parity_mbu_aligned` | 16 | 11 | 30 | 25 | 8 | 5 | 5 | 4 | 2 | 2x3 | yes | 1 |
| `parity_square` | 16 | 9 | 25 | 23 | 8 | 6 | 6 | 7 | 2 | 2x3 | yes | 1 |
| `cruz_murta_bell` | 17 | 9 | 29 | 81 | 14 | 2 | 2 | 0 | 2 | 2x3 | yes | 2 |

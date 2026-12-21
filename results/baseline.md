Settings chosen on dev: `{'seeds': 20, 'damping': 0.5, 'weight': 0.1}`

## dev (278 fixes from click, jinja)

**Query as written**

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword only | 73.0% | 97.8% | 72.7% | 83.8% | 0.551 |
| Keyword + call graph | 74.5% | 97.8% | 73.7% | 84.2% | 0.564 |

- func@5: graph +0.011 (95% interval -0.004 to +0.029); better on 4, worse on 1
- func@10: graph +0.004 (95% interval -0.007 to +0.018); better on 2, worse on 1
- mrr: graph +0.013 (95% interval +0.002 to +0.025); better on 42, worse on 22

**Query plain**

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword only | 53.6% | 88.5% | 46.0% | 57.9% | 0.326 |
| Keyword + call graph | 54.7% | 88.5% | 46.4% | 57.9% | 0.328 |

- func@5: graph +0.004 (95% interval +0.000 to +0.011); better on 1, worse on 0
- func@10: graph +0.000 (95% interval -0.011 to +0.011); better on 1, worse on 1
- mrr: graph +0.002 (95% interval -0.004 to +0.008); better on 64, worse on 36

## test (449 fixes from flask, werkzeug)

**Query as written**

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword only | 74.2% | 95.3% | 74.6% | 81.3% | 0.600 |
| Keyword + call graph | 74.4% | 95.3% | 74.8% | 81.3% | 0.609 |

- func@5: graph +0.002 (95% interval -0.007 to +0.011); better on 3, worse on 2
- func@10: graph +0.000 (95% interval -0.007 to +0.007); better on 1, worse on 1
- mrr: graph +0.009 (95% interval +0.003 to +0.016); better on 53, worse on 38

**Query plain**

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword only | 44.3% | 76.8% | 40.1% | 50.3% | 0.308 |
| Keyword + call graph | 44.5% | 77.1% | 40.8% | 50.8% | 0.313 |

- func@5: graph +0.007 (95% interval -0.004 to +0.018); better on 5, worse on 2
- func@10: graph +0.004 (95% interval -0.004 to +0.013); better on 3, worse on 1
- mrr: graph +0.005 (95% interval -0.000 to +0.010); better on 97, worse on 71

Per test snapshot (median): 42 files, 1217 symbols, 1303 edges, 0.23 s to index, 4 ms per graph query.

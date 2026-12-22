300 issues; 290 of them changed an existing function or class, which is what the func and mrr columns use.

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword | 48.3% | 74.3% | 44.8% | 54.8% | 0.344 |
| Keyword + call graph | 48.3% | 75.0% | 46.2% | 55.5% | 0.346 |
| Meaning (embeddings) | 54.0% | 84.3% | 51.7% | 62.4% | 0.372 |
| Keyword + meaning | 58.7% | 84.0% | 58.3% | 65.5% | 0.420 |
| Keyword + meaning + call graph | 59.0% | 83.7% | 58.3% | 65.9% | 0.422 |

Keyword + call graph against Keyword:

- file@1: +0.000 (95% interval -0.013 to +0.013); better on 2, worse on 2
- file@5: +0.007 (95% interval +0.000 to +0.017); better on 2, worse on 0
- func@5: +0.014 (95% interval -0.003 to +0.034); better on 6, worse on 2
- mrr: +0.003 (95% interval -0.003 to +0.008); better on 46, worse on 68

Keyword + meaning against Keyword:

- file@1: +0.103 (95% interval +0.060 to +0.147); better on 39, worse on 8
- file@5: +0.097 (95% interval +0.063 to +0.133); better on 30, worse on 1
- func@5: +0.134 (95% interval +0.090 to +0.179); better on 44, worse on 5
- mrr: +0.077 (95% interval +0.048 to +0.107); better on 120, worse on 27

Keyword + meaning against Meaning (embeddings):

- file@1: +0.047 (95% interval +0.000 to +0.093); better on 32, worse on 18
- file@5: -0.003 (95% interval -0.030 to +0.020); better on 7, worse on 8
- func@5: +0.066 (95% interval +0.028 to +0.103); better on 26, worse on 7
- mrr: +0.048 (95% interval +0.018 to +0.079); better on 81, worse on 65

Keyword + meaning + call graph against Keyword + meaning:

- file@1: +0.003 (95% interval -0.017 to +0.027); better on 6, worse on 5
- file@5: -0.003 (95% interval -0.010 to +0.000); better on 0, worse on 1
- func@5: +0.000 (95% interval -0.017 to +0.017); better on 3, worse on 3
- mrr: +0.001 (95% interval -0.012 to +0.015); better on 64, worse on 75

## By project

| Project | Issues | file@5 keyword | file@5 all three | func@5 keyword | func@5 all three |
|---|---|---|---|---|---|
| django/django | 114 | 89/114 | 100/114 | 57/108 | 67/108 |
| sympy/sympy | 77 | 50/77 | 58/77 | 21/74 | 35/74 |
| matplotlib/matplotlib | 23 | 17/23 | 19/23 | 13/23 | 12/23 |
| scikit-learn/scikit-learn | 23 | 18/23 | 21/23 | 10/23 | 16/23 |
| pytest-dev/pytest | 17 | 13/17 | 12/17 | 8/16 | 9/16 |
| sphinx-doc/sphinx | 16 | 11/16 | 15/16 | 6/16 | 10/16 |
| pylint-dev/pylint | 6 | 4/6 | 4/6 | 3/6 | 3/6 |
| astropy/astropy | 6 | 6/6 | 6/6 | 5/6 | 5/6 |
| psf/requests | 6 | 6/6 | 6/6 | 3/6 | 6/6 |
| pydata/xarray | 5 | 3/5 | 4/5 | 0/5 | 2/5 |
| mwaskom/seaborn | 4 | 3/4 | 3/4 | 2/4 | 2/4 |
| pallets/flask | 3 | 3/3 | 3/3 | 2/3 | 2/3 |

The right function was in the keyword top 100 for 230 of 290 issues. Meaning can't rescue the rest.

Per snapshot (median): 702 files, 9198 symbols, 1.9 s to index, 23 ms per keyword query. Largest: 30518 symbols, 43.6 s.

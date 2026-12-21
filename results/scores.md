Settings chosen on dev:

- Keyword + call graph: `{'seeds': 20, 'damping': 0.5, 'weight': 0.1}`
- Keyword + meaning: `{'how': 'sum', 'weight': 0.5}`
- Keyword + meaning + call graph: `{'seeds': 40, 'damping': 0.3, 'weight': 0.3}`

## dev (278 changes from click, jinja)

### Query as written

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword | 73.0% | 97.8% | 72.7% | 83.8% | 0.551 |
| Keyword + call graph | 74.5% | 97.8% | 73.7% | 84.2% | 0.564 |
| Meaning (embeddings) | 73.7% | 97.5% | 67.6% | 80.2% | 0.545 |
| Keyword + meaning | 74.8% | 98.2% | 81.7% | 87.1% | 0.599 |
| Keyword + meaning + call graph | 75.5% | 97.8% | 80.9% | 87.1% | 0.609 |

Keyword + call graph against Keyword:

- file@5: +0.000 (95% interval +0.000 to +0.000); better on 0, worse on 0
- func@5: +0.011 (95% interval -0.004 to +0.029); better on 4, worse on 1
- mrr: +0.013 (95% interval +0.002 to +0.025); better on 42, worse on 22

Keyword + meaning against Keyword:

- file@5: +0.004 (95% interval -0.011 to +0.018); better on 3, worse on 2
- func@5: +0.090 (95% interval +0.054 to +0.129); better on 28, worse on 3
- mrr: +0.048 (95% interval +0.019 to +0.077); better on 108, worse on 45

Keyword + meaning against Meaning (embeddings):

- file@5: +0.007 (95% interval -0.011 to +0.029); better on 5, worse on 3
- func@5: +0.140 (95% interval +0.094 to +0.187); better on 45, worse on 6
- mrr: +0.053 (95% interval +0.016 to +0.092); better on 103, worse on 64

Keyword + meaning + call graph against Keyword + meaning:

- file@5: -0.004 (95% interval -0.011 to +0.000); better on 0, worse on 1
- func@5: -0.007 (95% interval -0.029 to +0.014); better on 4, worse on 6
- mrr: +0.011 (95% interval -0.009 to +0.030); better on 49, worse on 48

### Query plain

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword | 53.6% | 88.5% | 46.0% | 57.9% | 0.326 |
| Keyword + call graph | 54.7% | 88.5% | 46.4% | 57.9% | 0.328 |
| Meaning (embeddings) | 50.4% | 88.5% | 42.4% | 53.6% | 0.301 |
| Keyword + meaning | 56.8% | 88.1% | 55.0% | 63.3% | 0.380 |
| Keyword + meaning + call graph | 57.6% | 88.8% | 54.0% | 64.7% | 0.385 |

Keyword + call graph against Keyword:

- file@5: +0.000 (95% interval +0.000 to +0.000); better on 0, worse on 0
- func@5: +0.004 (95% interval +0.000 to +0.011); better on 1, worse on 0
- mrr: +0.002 (95% interval -0.004 to +0.008); better on 64, worse on 36

Keyword + meaning against Keyword:

- file@5: -0.004 (95% interval -0.032 to +0.025); better on 7, worse on 8
- func@5: +0.090 (95% interval +0.050 to +0.133); better on 30, worse on 5
- mrr: +0.054 (95% interval +0.028 to +0.081); better on 141, worse on 65

Keyword + meaning against Meaning (embeddings):

- file@5: -0.004 (95% interval -0.040 to +0.029); better on 11, worse on 12
- func@5: +0.126 (95% interval +0.072 to +0.180); better on 49, worse on 14
- mrr: +0.079 (95% interval +0.044 to +0.115); better on 142, worse on 78

Keyword + meaning + call graph against Keyword + meaning:

- file@5: +0.007 (95% interval +0.000 to +0.018); better on 2, worse on 0
- func@5: -0.011 (95% interval -0.040 to +0.018); better on 6, worse on 9
- mrr: +0.005 (95% interval -0.012 to +0.022); better on 67, worse on 85

## test (449 changes from flask, werkzeug)

### Query as written

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword | 74.2% | 95.3% | 74.6% | 81.3% | 0.600 |
| Keyword + call graph | 74.4% | 95.3% | 74.8% | 81.3% | 0.609 |
| Meaning (embeddings) | 75.3% | 94.9% | 71.7% | 78.0% | 0.592 |
| Keyword + meaning | 79.3% | 97.3% | 78.4% | 84.4% | 0.660 |
| Keyword + meaning + call graph | 80.6% | 97.8% | 79.1% | 85.5% | 0.677 |

Keyword + call graph against Keyword:

- file@5: +0.000 (95% interval +0.000 to +0.000); better on 0, worse on 0
- func@5: +0.002 (95% interval -0.007 to +0.011); better on 3, worse on 2
- mrr: +0.009 (95% interval +0.003 to +0.016); better on 53, worse on 38

Keyword + meaning against Keyword:

- file@5: +0.020 (95% interval +0.004 to +0.038); better on 12, worse on 3
- func@5: +0.038 (95% interval +0.013 to +0.065); better on 26, worse on 9
- mrr: +0.059 (95% interval +0.040 to +0.080); better on 154, worse on 54

Keyword + meaning against Meaning (embeddings):

- file@5: +0.024 (95% interval +0.004 to +0.045); better on 16, worse on 5
- func@5: +0.067 (95% interval +0.036 to +0.098); better on 43, worse on 13
- mrr: +0.068 (95% interval +0.039 to +0.097); better on 157, worse on 84

Keyword + meaning + call graph against Keyword + meaning:

- file@5: +0.004 (95% interval +0.000 to +0.011); better on 2, worse on 0
- func@5: +0.007 (95% interval -0.011 to +0.024); better on 11, worse on 8
- mrr: +0.018 (95% interval +0.003 to +0.032); better on 74, worse on 67

### Query plain

| Search | file@1 | file@5 | func@5 | func@10 | mrr |
|---|---|---|---|---|---|
| Keyword | 44.3% | 76.8% | 40.1% | 50.3% | 0.308 |
| Keyword + call graph | 44.5% | 77.1% | 40.8% | 50.8% | 0.313 |
| Meaning (embeddings) | 43.2% | 71.3% | 35.6% | 42.3% | 0.269 |
| Keyword + meaning | 50.6% | 77.1% | 44.3% | 54.8% | 0.337 |
| Keyword + meaning + call graph | 50.1% | 77.3% | 45.7% | 55.9% | 0.355 |

Keyword + call graph against Keyword:

- file@5: +0.002 (95% interval -0.004 to +0.009); better on 2, worse on 1
- func@5: +0.007 (95% interval -0.004 to +0.018); better on 5, worse on 2
- mrr: +0.005 (95% interval -0.000 to +0.010); better on 97, worse on 71

Keyword + meaning against Keyword:

- file@5: +0.002 (95% interval -0.022 to +0.027); better on 17, worse on 16
- func@5: +0.042 (95% interval +0.011 to +0.076); better on 36, worse on 17
- mrr: +0.029 (95% interval +0.009 to +0.049); better on 218, worse on 132

Keyword + meaning against Meaning (embeddings):

- file@5: +0.058 (95% interval +0.020 to +0.094); better on 49, worse on 23
- func@5: +0.087 (95% interval +0.045 to +0.129); better on 66, worse on 27
- mrr: +0.068 (95% interval +0.042 to +0.095); better on 240, worse on 131

Keyword + meaning + call graph against Keyword + meaning:

- file@5: +0.002 (95% interval -0.011 to +0.016); better on 5, worse on 4
- func@5: +0.013 (95% interval -0.007 to +0.033); better on 14, worse on 8
- mrr: +0.018 (95% interval +0.003 to +0.033); better on 118, worse on 156

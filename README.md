# Git trail

Paste an issue, find the code that needs changing.

Git trail is an early-stage project to help people fix bugs in codebases they have never seen. The plan is a website and an MCP server, running entirely on free, open-source models. **There is no website yet.** This repo currently holds the engine's first two parts and a benchmark for them.

- `gittrail/indexer.py` parses Python with tree-sitter into functions, methods and classes, then links them into a call graph. Each link has a confidence, because some Python calls can't be resolved without running the code.
- `gittrail/search.py` ranks code for a query with BM25 keyword search, optionally adding a Personalized PageRank walk over the call graph.

## First experiment: does a call graph beat keyword search?

**No, not when added this way.** Results on 449 past changes from Flask and Werkzeug:

| Query | Search | Right file in top 5 | Right function in top 5 | MRR |
|---|---|---|---|---|
| As written | Keyword only | 95.3% | 74.6% | 0.600 |
| As written | Keyword + call graph | 95.3% | 74.8% | 0.609 |
| Code names removed | Keyword only | 76.8% | 40.1% | 0.308 |
| Code names removed | Keyword + call graph | 77.1% | 40.8% | 0.313 |

The gain in top-5 accuracy is within noise. The only gain clearly above noise is a small one in MRR on as-written queries. Full tables with intervals: [results/baseline.md](results/baseline.md).

**What it means.** When keyword search misses, the answer is usually described in different words, not one call away from a good hit ([results/diagnosis.md](results/diagnosis.md)). So the next step is matching by meaning, with code embeddings, scored on this same benchmark.

### How it was measured

Each case is a real commit that adds one changelog entry and edits library code. The changelog entry is the query. The functions the commit changed are the answers. The search only sees the code as it was *before* the commit. Settings were chosen on Click and Jinja (278 cases), then frozen and scored on Flask and Werkzeug.

### Limits

- Changelog entries are not issues. They are written by people who already know the fix, so the as-written scores are likely higher than real issues would give. The "code names removed" rows are a harder approximation.
- Cases include features and deprecations as well as bugs, and changes touching more than 5 symbols are left out.
- All four projects come from one organisation, are pure Python and are small (about 42 files in the test snapshots), so top-5 *file* accuracy is an easy target here.
- A case counts as found if any one of its changed functions is found.

## Run it

```bash
pip install -r requirements.txt
pytest

mkdir -p ../data
for r in flask werkzeug jinja click; do git clone https://github.com/pallets/$r ../data/$r; done
python eval/run.py ../data            # scores, about 2 minutes on 2 cores
python eval/diagnose.py ../data
python eval/build_dataset.py ../data eval/cases.jsonl   # optional: re-mine the cases
```

## Next

- [x] Python indexer and call graph
- [x] Benchmark and keyword baseline
- [ ] Code embeddings, fused with keyword search
- [ ] Real GitHub issues (SWE-bench Lite) as a second benchmark
- [ ] Function summaries, agent, MCP server, website

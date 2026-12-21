"""Compare keyword, call-graph and embedding search on mined changes.

  python eval/embed_all.py DATA_DIR      once, about 20 minutes on 2 CPU cores
  python eval/run.py DATA_DIR            tune on dev, then score test with those settings
"""
import json
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from itertools import product
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from build_dataset import load_files  # noqa: E402
from gittrail.indexer import build_index  # noqa: E402
from gittrail.embed import Embedder  # noqa: E402
from gittrail.search import Searcher, fuse, ranked  # noqa: E402

WALKS = [dict(seeds=n, damping=d, weight=w)
         for n, d, w in product((10, 20, 40), (0.3, 0.5, 0.85), (0.1, 0.2, 0.3, 0.5, 0.7))]
FUSIONS = [dict(how="rrf", k=k, weight=w) for k, w in product((5, 20, 60), (0.3, 0.5, 0.7))] + [
    dict(how="sum", weight=w) for w in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)]
METHODS = {"keyword": "Keyword", "graph": "Keyword + call graph", "meaning": "Meaning (embeddings)",
           "hybrid": "Keyword + meaning", "all": "Keyword + meaning + call graph"}
CACHE = ROOT / ".cache/coderankembed.npz"
METRICS = ["file@1", "file@5", "func@5", "func@10", "mrr"]


def variants(q):
    """as written, and 'plain': code names in backticks removed, closer to a vague bug report."""
    return {"as written": q, "plain": " ".join(re.sub(r"``[^`]*``|(?::\w+)*:?`[^`]*`", " ", q).split())}


def score(order, answers):
    gold, gold_files = set(answers), {a.split("::")[0] for a in answers}
    files = list(dict.fromkeys(i.split("::")[0] for i in order))
    rank = next((n for n, i in enumerate(order, 1) if i in gold), None)
    return {"file@1": float(bool(gold_files & set(files[:1]))),
            "file@5": float(bool(gold_files & set(files[:5]))),
            "func@5": float(rank is not None and rank <= 5),
            "func@10": float(rank is not None and rank <= 10),
            "mrr": 1 / rank if rank else 0.0}


@cache
def embedder():
    return Embedder(CACHE)


def run_case(args):
    """Score one case. `chosen` maps a method to its settings; without it, try the whole grid."""
    data, case, stage, chosen = args
    s = Searcher(build_index(load_files(Path(data) / case["repo"], case["commit"] + "^", case["package"])))
    out = {"repo": case["repo"], "commit": case["commit"], "scores": {}}
    for v, q in variants(case["query"]).items():
        kw, mean_ = s.keyword(q), embedder().similarity(q, s.index.symbols)
        r = {}
        if stage == "first":
            r |= {("graph", n): s.walk(kw, **c) for n, c in enumerate(WALKS)}
            r |= {("hybrid", n): fuse(kw, mean_, **c) for n, c in enumerate(FUSIONS)}
        elif stage == "second":
            hybrid = fuse(kw, mean_, **chosen["hybrid"])
            r |= {("all", n): s.walk(hybrid, **c) for n, c in enumerate(WALKS)}
        else:
            hybrid = fuse(kw, mean_, **chosen["hybrid"])
            r = {"keyword": kw, "graph": s.walk(kw, **chosen["graph"]), "meaning": mean_,
                 "hybrid": hybrid, "all": s.walk(hybrid, **chosen["all"])}
        out["scores"][v] = {m: score(ranked(x), case["answers"]) for m, x in r.items()}
    return out


def avg(rows, v, method, metric):
    return mean(r["scores"][v][method][metric] for r in rows)


def interval(diffs, n=10000):
    rng = random.Random(0)
    m = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(n))
    return m[int(n * .025)], m[int(n * .975)]


def table(rows, v):
    lines = ["| Search | " + " | ".join(METRICS) + " |", "|---|" + "---|" * len(METRICS)]
    for m, name in METHODS.items():
        lines.append(f"| {name} | " + " | ".join(
            f"{avg(rows, v, m, k):.3f}" if k == "mrr" else f"{avg(rows, v, m, k):.1%}" for k in METRICS) + " |")
    return "\n".join(lines)


def compare(rows, v, new, old):
    lines = [f"\n{METHODS[new]} against {METHODS[old]}:\n"]
    for k in ("file@5", "func@5", "mrr"):
        d = [r["scores"][v][new][k] - r["scores"][v][old][k] for r in rows]
        lo, hi = interval(d)
        lines.append(f"- {k}: {mean(d):+.3f} (95% interval {lo:+.3f} to {hi:+.3f}); "
                     f"better on {sum(x > 0 for x in d)}, worse on {sum(x < 0 for x in d)}")
    return lines


def main(data):
    cases = [json.loads(l) for l in (ROOT / "eval/cases.jsonl").read_text().splitlines()]
    with ProcessPoolExecutor(2) as ex:
        def go(split, stage, chosen=None):
            return list(ex.map(run_case, [(data, c, stage, chosen) for c in cases if c["split"] == split],
                               chunksize=4))

        def best(rows, method, grid):  # highest MRR on dev, averaged over both query styles
            return grid[max(range(len(grid)), key=lambda n: mean(
                avg(rows, v, (method, n), "mrr") for v in ("as written", "plain")))]

        first = go("dev", "first")
        chosen = {"graph": best(first, "graph", WALKS), "hybrid": best(first, "hybrid", FUSIONS)}
        chosen["all"] = best(go("dev", "second", chosen), "all", WALKS)
        dev, test = go("dev", "final", chosen), go("test", "final", chosen)
    out = ["Settings chosen on dev:\n"] + [f"- {METHODS[m]}: `{c}`" for m, c in chosen.items()] + [""]
    for split, rows in (("dev", dev), ("test", test)):
        out.append(f"## {split} ({len(rows)} changes from {', '.join(sorted({r['repo'] for r in rows}))})\n")
        for v in ("as written", "plain"):
            out += [f"### Query {v}\n", table(rows, v)]
            for new, old in (("graph", "keyword"), ("hybrid", "keyword"), ("hybrid", "meaning"), ("all", "hybrid")):
                out += compare(rows, v, new, old)
            out.append("")
    (ROOT / "results/scores.md").write_text("\n".join(out))
    (ROOT / "results/test_cases.json").write_text(json.dumps(test, indent=1))
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])

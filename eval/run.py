"""Compare keyword search with keyword + call graph on mined fixes.

  python eval/run.py DATA_DIR            tune on dev, then score test once
"""
import json
import random
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from build_dataset import load_files  # noqa: E402
from gittrail.indexer import build_index  # noqa: E402
from gittrail.search import Searcher, ranked  # noqa: E402

GRID = [dict(seeds=s, damping=d, weight=w)
        for s, d, w in product((10, 20, 40), (0.3, 0.5, 0.85), (0.1, 0.2, 0.3, 0.5, 0.7))]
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


def run_case(args):
    data, case, configs = args
    files = load_files(Path(data) / case["repo"], case["commit"] + "^", case["package"])
    t = time.perf_counter()
    index = build_index(files)
    s = Searcher(index)
    index_s = time.perf_counter() - t
    out = {"repo": case["repo"], "commit": case["commit"], "symbols": len(index.symbols),
           "files": len(files), "edges": len(index.edges), "index_s": index_s, "scores": {}}
    for v, q in variants(case["query"]).items():
        out["scores"][v] = {"keyword": score(ranked(s.keyword(q)), case["answers"])}
        t = time.perf_counter()
        for n, c in enumerate(configs):
            out["scores"][v][n] = score(ranked(s.with_graph(q, **c)), case["answers"])
        out["query_s"] = (time.perf_counter() - t) / len(configs)
    return out


def avg(rows, v, method, metric):
    return mean(r["scores"][v][method][metric] for r in rows)


def interval(diffs, n=10000):
    rng = random.Random(0)
    m = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(n))
    return m[int(n * .025)], m[int(n * .975)]


def table(rows, v, method):
    lines = ["| Search | " + " | ".join(METRICS) + " |", "|---|" + "---|" * len(METRICS)]
    for name, m in (("Keyword only", "keyword"), ("Keyword + call graph", method)):
        lines.append(f"| {name} | " + " | ".join(
            f"{avg(rows, v, m, k):.3f}" if k == "mrr" else f"{avg(rows, v, m, k):.1%}" for k in METRICS) + " |")
    return "\n".join(lines)


def main(data):
    cases = [json.loads(l) for l in (ROOT / "eval/cases.jsonl").read_text().splitlines()]
    with ProcessPoolExecutor() as ex:
        go = lambda split, cfg: list(ex.map(run_case, [(data, c, cfg) for c in cases if c["split"] == split]))
        dev = go("dev", GRID)
        best = max(range(len(GRID)), key=lambda n: mean(avg(dev, v, n, "mrr") for v in ("as written", "plain")))
        test = go("test", [GRID[best]])
    out = [f"Settings chosen on dev: `{GRID[best]}`\n"]
    for split, rows, m in (("dev", dev, best), ("test", test, 0)):
        repos = ", ".join(sorted({r["repo"] for r in rows}))
        out.append(f"## {split} ({len(rows)} fixes from {repos})\n")
        for v in ("as written", "plain"):
            out += [f"**Query {v}**\n", table(rows, v, m), ""]
            for k in ("func@5", "func@10", "mrr"):
                d = [r["scores"][v][m][k] - r["scores"][v]["keyword"][k] for r in rows]
                lo, hi = interval(d)
                out.append(f"- {k}: graph {mean(d):+.3f} (95% interval {lo:+.3f} to {hi:+.3f}); "
                           f"better on {sum(x > 0 for x in d)}, worse on {sum(x < 0 for x in d)}")
            out.append("")
    out.append(f"Per test snapshot (median): {median(r['files'] for r in test):.0f} files, "
               f"{median(r['symbols'] for r in test):.0f} symbols, {median(r['edges'] for r in test):.0f} edges, "
               f"{median(r['index_s'] for r in test):.2f} s to index, "
               f"{median(r['query_s'] for r in test) * 1000:.0f} ms per graph query.")
    (ROOT / "results/baseline.md").write_text("\n".join(out) + "\n")
    (ROOT / "results/test_cases.json").write_text(json.dumps(
        [{k: r[k] for k in ("repo", "commit")} | {"scores": r["scores"]} for r in test], indent=1))
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])

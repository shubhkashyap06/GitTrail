"""Score the searches on real GitHub issues: SWE-bench Lite, 300 issues from 12 Python projects.

  python eval/swebench.py prepare LITE.parquet REPOS_DIR   index each snapshot, keyword search
  python eval/swebench.py embed                            embed the keyword shortlist
  python eval/swebench.py score

Settings are the ones chosen on Click and Jinja by run.py. Nothing is tuned here.
Embedding a whole Django snapshot on a CPU is slow, so meaning only re-orders keyword's top SHORTLIST.
REPOS_DIR holds one clone per project, named as on GitHub (django, sympy, ...).
"""
import json
import pickle
import re
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from build_dataset import HUNK  # noqa: E402
from run import METHODS, interval, score  # noqa: E402
from gittrail.embed import QUERY_PREFIX, Embedder, digest, symbol_text  # noqa: E402
from gittrail.indexer import build_index  # noqa: E402
from gittrail.search import Searcher, fuse, ranked, walk  # noqa: E402

SHORTLIST = 100
CHOSEN = {"graph": dict(seeds=20, damping=0.5, weight=0.1), "hybrid": dict(how="sum", weight=0.5),
          "all": dict(seeds=40, damping=0.3, weight=0.3)}
WORK = ROOT / ".cache/swebench"
CACHE = ROOT / ".cache/swebench.npz"
# The fixes in this dataset never touch tests, so tests, docs and examples are not searched.
SKIP = re.compile(r"(^|/)(tests?|testing|docs?|examples?|galleries|benchmarks?|asv_bench|build|extern|_vendor|packages)/"
                  r"|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")


def load(repo, commit):
    rows = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", commit], capture_output=True, text=True,
                          check=True).stdout.splitlines()
    want = [(l.split()[2], l.split("\t")[1]) for l in rows
            if l.endswith(".py") and l.split()[1] == "blob"]
    want = [(o, p) for o, p in want if not SKIP.search(p)]
    raw = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"], capture_output=True, check=True,
                         input="".join(o + "\n" for o, _ in want).encode()).stdout
    files, at = {}, 0
    for _, path in want:
        nl = raw.index(b"\n", at)
        size = int(raw[at:nl].split()[2])
        files[path] = raw[nl + 1 : nl + 1 + size]
        at = nl + 2 + size
    return files


def answers(patch, index):
    path, old, files, found = None, 0, set(), set()
    for l in patch.splitlines():
        if l.startswith("--- a/"):
            path = l[6:]
            files.add(path)
        elif m := HUNK.match(l):
            old = int(m[1])
        elif l.startswith("-") and not l.startswith("---"):
            if s := index.symbol_at(path, old):
                found.add(s.id)
            old += 1
        elif l.startswith("+") and not l.startswith("+++"):
            s = index.symbol_at(path, old - 1)  # inserted after this line
            if s and s.end != old - 1:
                found.add(s.id)
        elif l.startswith(" ") or not l:
            old += 1
    return files, found


def prepare(args):
    row, repos = args
    out = WORK / f"{row['instance_id']}.pkl"
    if out.exists():
        return
    files = load(Path(repos) / row["repo"].split("/")[1], row["base_commit"])
    t = time.perf_counter()
    index = build_index(files)
    s = Searcher(index)
    index_s = time.perf_counter() - t
    t = time.perf_counter()
    kw = s.keyword(row["problem_statement"])
    query_s = time.perf_counter() - t
    gold_files, gold = answers(row["patch"], index)
    out.write_bytes(pickle.dumps({
        "id": row["instance_id"], "repo": row["repo"], "query": row["problem_statement"], "kw": kw,
        "graph": s.graph, "gold": gold, "gold_files": gold_files, "files": len(files),
        "symbols": len(index.symbols), "index_s": index_s, "query_s": query_s,
        "shortlist": {i: symbol_text(index.symbols[i]) for i in ranked(kw)[:SHORTLIST]}}))


def score_one(path):
    r = pickle.loads(Path(path).read_bytes())
    vec = _vectors()
    q = vec[digest(QUERY_PREFIX + r["query"])].astype("float32")
    short = {i: r["kw"][i] for i in r["shortlist"]}
    meaning = {i: float(vec[digest(t)].astype("float32") @ q) for i, t in r["shortlist"].items()}
    # Everything below the shortlist keeps its keyword order, underneath the re-ordered part.
    def under(top):
        return {i: 1e-6 * v for i, v in r["kw"].items() if i not in top} | {i: 1 + v for i, v in top.items()}
    hybrid = fuse(short, meaning, **CHOSEN["hybrid"])
    orders = {"keyword": r["kw"], "graph": walk(r["graph"], r["kw"], **CHOSEN["graph"]),
              "meaning": under(meaning), "hybrid": under(hybrid),
              "all": walk(r["graph"], hybrid, **CHOSEN["all"])}
    # File scores use the changed files; function scores use the changed functions, when there are any.
    out = {}
    for m, x in orders.items():
        f = score(ranked(x), {g + "::" for g in r["gold_files"]})
        g = score(ranked(x), r["gold"]) if r["gold"] else {}
        out[m] = {k: (f if k.startswith("file") else g).get(k) for k in f}
    return {k: r[k] for k in ("id", "repo", "files", "symbols", "index_s", "query_s")} | {
        "in_shortlist": bool(r["gold"] & set(r["shortlist"])) if r["gold"] else None, "scores": out}


_VEC = None


def _vectors():
    global _VEC
    _VEC = _VEC or Embedder(CACHE).vectors
    return _VEC


def report(rows):
    fn = [r for r in rows if r["in_shortlist"] is not None]
    metrics = list(rows[0]["scores"]["keyword"])
    pick = lambda k: rows if k.startswith("file") else fn
    out = [f"{len(rows)} issues; {len(fn)} of them changed an existing function or class, "
           "which is what the func and mrr columns use.\n",
           "| Search | " + " | ".join(metrics) + " |", "|---|" + "---|" * len(metrics)]
    for m, name in METHODS.items():
        cells = [mean(r["scores"][m][k] for r in pick(k)) for k in metrics]
        out.append(f"| {name} | " + " | ".join(f"{c:.3f}" if k == "mrr" else f"{c:.1%}"
                                               for k, c in zip(metrics, cells)) + " |")
    for new, old in (("graph", "keyword"), ("hybrid", "keyword"), ("hybrid", "meaning"), ("all", "hybrid")):
        out.append(f"\n{METHODS[new]} against {METHODS[old]}:\n")
        for k in ("file@1", "file@5", "func@5", "mrr"):
            d = [r["scores"][new][k] - r["scores"][old][k] for r in pick(k)]
            lo, hi = interval(d)
            out.append(f"- {k}: {mean(d):+.3f} (95% interval {lo:+.3f} to {hi:+.3f}); "
                       f"better on {sum(x > 0 for x in d)}, worse on {sum(x < 0 for x in d)}")
    out += ["\n## By project\n", "| Project | Issues | file@5 keyword | file@5 all three | func@5 keyword | func@5 all three |",
            "|---|---|---|---|---|---|"]
    for repo in sorted({r["repo"] for r in rows}, key=lambda x: -sum(r["repo"] == x for r in rows)):
        a, b = [r for r in rows if r["repo"] == repo], [r for r in fn if r["repo"] == repo]
        out.append(f"| {repo} | {len(a)} | " + " | ".join(
            f"{sum(r['scores'][m][k] for r in x):.0f}/{len(x)}" for k, x in (("file@5", a), ("func@5", b))
            for m in ("keyword", "all")) + " |")
    out.append(f"\nThe right function was in the keyword top {SHORTLIST} for "
               f"{sum(r['in_shortlist'] for r in fn)} of {len(fn)} issues. Meaning can't rescue the rest.")
    out.append(f"\nPer snapshot (median): {median(r['files'] for r in rows):.0f} files, "
               f"{median(r['symbols'] for r in rows):.0f} symbols, {median(r['index_s'] for r in rows):.1f} s to index, "
               f"{median(r['query_s'] for r in rows) * 1000:.0f} ms per keyword query. "
               f"Largest: {max(r['symbols'] for r in rows)} symbols, {max(r['index_s'] for r in rows):.1f} s.")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    step = sys.argv[1]
    WORK.mkdir(parents=True, exist_ok=True)
    if step == "prepare":
        import pyarrow.parquet as pq
        todo = [(r, sys.argv[3]) for r in pq.read_table(sys.argv[2]).to_pylist()]
        with ProcessPoolExecutor(2) as ex:
            for n, _ in enumerate(ex.map(prepare, todo), 1):
                if n % 10 == 0:
                    print(n, "of", len(todo), flush=True)
    elif step == "embed":
        texts = []
        for p in sorted(WORK.glob("*.pkl")):
            r = pickle.loads(p.read_bytes())
            texts += [QUERY_PREFIX + r["query"], *r["shortlist"].values()]
        print(len(texts), "texts,", len(set(texts)), "distinct", flush=True)
        Embedder(CACHE).add(texts, lambda n, of: n % 1000 or print(n, "of", of, flush=True))
    else:
        with ProcessPoolExecutor(2) as ex:
            rows = list(ex.map(score_one, sorted(map(str, WORK.glob("*.pkl")))))
        (ROOT / "results/swebench_lite.json").write_text(json.dumps(rows, indent=1))
        text = report(rows)
        (ROOT / "results/swebench_lite.md").write_text(text)
        print(text)

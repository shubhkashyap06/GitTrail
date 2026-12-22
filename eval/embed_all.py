"""Embed every query and every distinct piece of code the benchmark touches.

  python eval/embed_all.py DATA_DIR
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from build_dataset import load_files  # noqa: E402
from run import CACHE, variants  # noqa: E402
from gittrail.embed import QUERY_PREFIX, Embedder, symbol_text  # noqa: E402
from gittrail.indexer import build_index  # noqa: E402


def texts(args):
    data, c = args
    ix = build_index(load_files(Path(data) / c["repo"], c["commit"] + "^", c["package"]))
    return {symbol_text(s) for s in ix.symbols.values()} | {
        QUERY_PREFIX + q for q in variants(c["query"]).values()}


if __name__ == "__main__":
    cases = [json.loads(l) for l in (ROOT / "eval/cases.jsonl").read_text().splitlines()]
    every = set()
    with ProcessPoolExecutor() as ex:
        for t in ex.map(texts, [(sys.argv[1], c) for c in cases], chunksize=8):
            every |= t
    Embedder(CACHE).add(sorted(every), lambda n, of: n % 1000 or print(n, "of", of, flush=True))
    print("done", len(every))

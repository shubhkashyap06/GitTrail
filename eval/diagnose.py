"""When keyword search misses (dev repos only), is the answer near its top hits on the map?

  python eval/diagnose.py DATA_DIR
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

import networkx as nx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from build_dataset import load_files  # noqa: E402
from run import variants  # noqa: E402
from gittrail.indexer import build_index  # noqa: E402
from gittrail.search import Searcher, ranked  # noqa: E402


def check(args):
    data, c = args
    s = Searcher(build_index(load_files(Path(data) / c["repo"], c["commit"] + "^", c["package"])))
    order = ranked(s.keyword(variants(c["query"])["plain"]))
    gold = set(c["answers"])
    if gold & set(order[:10]):
        return None
    g = nx.Graph([(s.graph.ids[a], s.graph.ids[z]) for a, z in zip(s.graph.src, s.graph.dst)])
    g.add_nodes_from(s.graph.ids)
    near = {h: set(nx.multi_source_dijkstra_path_length(g, set(order[:5]), cutoff=h, weight=None))
            if order else set() for h in (1, 2)}
    # keyword search allowed to return as many symbols as the map walk did
    return {h: (bool(gold & n), len(n), bool(gold & set(order[:len(n)]))) for h, n in near.items()} | {
        "isolated": all(g.degree(x) == 0 for x in gold)}


if __name__ == "__main__":
    cases = [c for c in map(json.loads, (ROOT / "eval/cases.jsonl").read_text().splitlines()) if c["split"] == "dev"]
    with ProcessPoolExecutor() as ex:
        miss = [r for r in ex.map(check, [(sys.argv[1], c) for c in cases]) if r]
    out = [f"Plain queries, dev repos: keyword search misses the top 10 on {len(miss)} of {len(cases)} fixes.\n"]
    for h in (1, 2):
        out.append(f"- Within {h} step(s) of the top 5 hits on the map: {sum(r[h][0] for r in miss)} of {len(miss)} "
                   f"(median {median(r[h][1] for r in miss):.0f} symbols to look through). "
                   f"Reading that many keyword results instead: {sum(r[h][2] for r in miss)} of {len(miss)}.")
    out.append(f"- Answer has no edges on the map at all: {sum(r['isolated'] for r in miss)} of {len(miss)}.")
    (ROOT / "results/diagnosis.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))

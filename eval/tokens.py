"""How much text an AI assistant reads through Git trail, on the SWE-bench Lite issues.

  python eval/tokens.py LITE.parquet REPOS_DIR      after `swebench.py prepare` and `embed`

Counts characters / 4, a common estimate of tokens. It measures the size of answers, not what an agent
really spends: that needs an agent fixing the same bugs with and without the tools.
"""
import json
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, median

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
import swebench as S  # noqa: E402
from gittrail import assistant as A  # noqa: E402
from gittrail.embed import QUERY_PREFIX, digest  # noqa: E402
from gittrail.find import Codebase  # noqa: E402
from gittrail.search import fuse, ranked, walk  # noqa: E402

tokens = lambda text: len(text) / 4


def one(args):
    row, repos = args
    r, vec = pickle.loads((S.WORK / f"{row['instance_id']}.pkl").read_bytes()), S._vectors()
    q = vec[digest(QUERY_PREFIX + r["query"])].astype("float32")
    meaning = {i: float(vec[digest(t)].astype("float32") @ q) for i, t in r["shortlist"].items()}
    scores = walk(r["graph"], fuse({i: r["kw"][i] for i in meaning}, meaning, **S.CHOSEN["hybrid"]), **S.CHOSEN["all"])
    order = ranked(scores)
    code = Codebase.read(S.load(Path(repos) / row["repo"].split("/")[1], row["base_commit"]))
    helper = A.Assistant(".", None)
    helper._codebase = lambda repo: code
    A.rank = lambda *_: scores
    text = {p: b.decode("utf8", "replace") for p, b in code.files.items()}
    symbols = code.index.symbols
    reads = [tokens(helper.read(f"{symbols[i].path}:{symbols[i].qualname}")) for i in order[:5]]
    find = tokens(helper.find(row["problem_statement"]))
    paths = list(dict.fromkeys(symbols[i].path for i in order[:5]))
    return {"id": row["instance_id"], "repo": sum(map(tokens, text.values())),
            "whole files of the top 5": sum(tokens(text[p]) for p in paths),
            "whole file of the top 1": tokens(text[paths[0]]),
            "find_code": find, "find_code + read 3": find + sum(reads[:3]), "find_code + read 5": find + sum(reads),
            "hit": {str(k): bool(r["gold"] & set(order[:k])) for k in (3, 5, 8)} if r["gold"] else None}


if __name__ == "__main__":
    rows = pq.read_table(sys.argv[1]).to_pylist()
    with ProcessPoolExecutor(2) as ex:
        out = list(ex.map(one, [(r, sys.argv[2]) for r in rows]))
    lines = ["Text an assistant reads per issue, in estimated tokens (characters / 4), over "
             f"{len(out)} real issues.\n", "| What it reads | Median | 90th percentile |", "|---|---|---|"]
    for k in [k for k in out[0] if k not in ("id", "hit")]:
        v = sorted(o[k] for o in out)
        lines.append(f"| {'every Python file' if k == 'repo' else k} | {median(v):,.0f} | {v[int(len(v) * .9)]:,.0f} |")
    hits = [o["hit"] for o in out if o["hit"]]
    lines.append("\nThe right function is among the first 3, 5 and 8 results for "
                 + ", ".join(f"{mean(h[k] for h in hits):.0%}" for k in ("3", "5", "8")) + f" of {len(hits)} issues.")
    lines.append("\nThis is the size of the answers, not a measured saving for an agent. Agents already search and "
                 "read parts of files, and must keep looking when the right function isn't found.")
    (ROOT / "results/tokens.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

"""Save the solved issues shown on the website's front page.

  python eval/build_examples.py LITE.parquet REPOS_DIR
"""
import json
import sys
from pathlib import Path
from statistics import mean

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
from swebench import answers, load  # noqa: E402
from gittrail.embed import Embedder  # noqa: E402
from gittrail.find import Codebase, rank, report  # noqa: E402
from gittrail.search import ranked  # noqa: E402

PICKS = ["django__django-14017", "psf__requests-2674", "scikit-learn__scikit-learn-13779",
         "matplotlib__matplotlib-25332"]  # the last one is a miss, kept on purpose
OUT = ROOT / "public/examples"


def main(lite, repos):
    rows = {r["instance_id"]: r for r in pq.read_table(lite).to_pylist()}
    embedder, index = Embedder(ROOT / ".cache/examples.npz"), []
    for pick in PICKS:
        r = rows[pick]
        code = Codebase.read(load(Path(repos) / r["repo"].split("/")[1], r["base_commit"]))
        title, _, body = r["problem_statement"].partition("\n")
        scores = rank(code, r["problem_statement"], embedder)
        _, fixed = answers(r["patch"], code.index)
        place = next((n for n, i in enumerate(ranked(scores), 1) if i in fixed), None)
        found = place is not None and place <= 10
        id_ = pick.split("__")[1]
        names = " and ".join(code.index.symbols[i].qualname for i in sorted(fixed))
        d = report(code, r["problem_statement"], scores) | {
            "title": title.strip(), "issue": body.replace("\r", "").strip(), "repo": f"https://github.com/{r['repo']}",
            "commit": r["base_commit"], "fix": f"https://github.com/{r['repo']}/pull/{id_.rsplit('-', 1)[1]}",
            "fixed": sorted(fixed),
            "note": None if found else f"Git trail missed this one. The real fix changed {names}, "
                                       "which isn't in the first 10 results."}
        (OUT / f"{id_}.json").write_text(json.dumps(d, separators=(",", ":")))
        index.append({"id": id_, "title": d["title"], "repo": r["repo"], "symbols": d["symbols"],
                      "rank": place if found else None})
        print(id_, "ranked", place, names, len(json.dumps(d)) // 1000, "KB", len(d["nodes"]), "nodes", len(d["edges"]), "edges")
    results = json.loads((ROOT / "results/swebench_lite.json").read_text())
    share = lambda k: round(100 * mean(v for r in results if (v := r["scores"]["all"][k]) is not None))
    (OUT / "index.json").write_text(json.dumps({"examples": index, "accuracy": {
        "issues": len(results), "functions": sum(r["in_shortlist"] is not None for r in results),
        "func5": share("func@5"), "file5": share("file@5")}}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])

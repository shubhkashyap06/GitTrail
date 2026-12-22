"""python -m gittrail ISSUE_LINK   or   python -m gittrail REPO "what the issue says" """
import argparse
import sys
from pathlib import Path

from .embed import Embedder
from .find import Codebase, rank, report
from .source import SourceError, fetch_issue, fetch_repo, parse_link, read_folder


def main() -> None:
    p = argparse.ArgumentParser(prog="gittrail", description="Find the Python code behind an issue.")
    p.add_argument("where", help="issue link, repo link, or a local folder")
    p.add_argument("issue", nargs="?", help="what the issue says, or - to read it from stdin")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--fast", action="store_true", help="keywords and call graph only, no model download")
    a = p.parse_args()
    try:
        repo, number = (None, None) if Path(a.where).is_dir() else parse_link(a.where)
        issue = sys.stdin.read() if a.issue == "-" else a.issue
        if not issue:
            if not number:
                p.error("say what the issue is, or give a link to one")
            issue = fetch_issue(repo, number)
        code = Codebase.read((fetch_repo(repo) if repo else read_folder(a.where)).files)
    except SourceError as e:
        p.error(str(e))
    embedder = None if a.fast else Embedder(Path.home() / ".cache/gittrail/vectors-int8.npz")
    r = report(code, issue, rank(code, issue, embedder), a.top)
    if not r["hits"]:
        sys.exit("Nothing matched. Try adding an error message or a function name.")
    name = lambda i: r["nodes"][i]["name"]
    for n, i in enumerate(r["hits"], 1):
        d = r["nodes"][i]
        print(f"{n:2}. {d['name']}  ({d['kind']})\n    {d['path']}:{d['start']}-{d['end']}")
        if d["words"]:
            print(f"    matches: {', '.join(d['words'])}")
        for label, links, total in (
                ("calls", [name(e["to"]) for e in r["edges"] if e["from"] == i], d["calls"]),
                ("called by", [name(e["from"]) for e in r["edges"] if e["to"] == i], d["called_by"])):
            if links:
                shown = links[:4]
                more = f" and {total - len(shown)} more" if total > len(shown) else ""
                print(f"    {label}: {', '.join(shown)}{more}")


if __name__ == "__main__":
    main()

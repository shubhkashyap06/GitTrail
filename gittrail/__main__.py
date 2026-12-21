"""python -m gittrail REPO "what the issue says" """
import argparse
import sys
from pathlib import Path

from .embed import Embedder
from .find import find, get_repo, python_files


def main() -> None:
    p = argparse.ArgumentParser(prog="gittrail", description="Find the Python code behind an issue.")
    p.add_argument("repo", help="GitHub/GitLab link, or a local folder")
    p.add_argument("issue", help="issue text, or - to read it from stdin")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--fast", action="store_true", help="keywords and call graph only, no model download")
    a = p.parse_args()
    cache = Path.home() / ".cache/gittrail"
    issue = sys.stdin.read() if a.issue == "-" else a.issue
    try:
        files = python_files(get_repo(a.repo, cache))
    except ValueError as e:
        p.error(str(e))
    hits = find(files, issue, None if a.fast else Embedder(cache / "vectors.npz"), a.top)
    if not hits:
        sys.exit("Nothing matched. Try adding an error message or a function name.")
    for n, h in enumerate(hits, 1):
        s = h.symbol
        print(f"{n:2}. {s.qualname}  ({s.kind})\n    {s.path}:{s.start}-{s.end}")
        for label, names in (("calls", h.calls), ("called by", h.called_by)):
            if names:
                more = f" and {len(names) - 4} more" if len(names) > 4 else ""
                print(f"    {label}: {', '.join(names[:4])}{more}")


if __name__ == "__main__":
    main()

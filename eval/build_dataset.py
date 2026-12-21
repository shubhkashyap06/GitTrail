"""Mine solved fixes from git history.

A case is one commit that adds a changelog entry AND edits library code.
  query  = the changelog entry
  answer = the functions/classes the commit changed, located in the PARENT commit
The search only ever sees the parent commit, so the fix itself is never visible.
"""
import io
import json
import re
import subprocess
import sys
import tarfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gittrail.indexer import build_index  # noqa: E402

# Settings are chosen on "dev" only. "test" is scored once, with those settings frozen.
REPOS = {"click": ("dev", "src/click"), "jinja": ("dev", "src/jinja2"),
         "flask": ("test", "src/flask"), "werkzeug": ("test", "src/werkzeug")}
REF = re.compile(r":(?:issue|pr|ghsa):`[^`]*`|#\d+")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+")
MAX_ANSWERS = 5  # bigger commits are refactors, not fixes


def git(repo, *args, text=True):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True,
                          text=text, errors="replace" if text else None).stdout


def load_files(repo, rev, pkg):
    tar = tarfile.open(fileobj=io.BytesIO(git(repo, "archive", rev, pkg, text=False)))
    return {m.name: tar.extractfile(m).read() for m in tar if m.isfile() and m.name.endswith(".py")}


def new_entries(repo, sha):
    """Changelog bullets that are wholly new in this commit."""
    lines = [l[1:] for l in git(repo, "show", "-U0", "--format=", sha, "--", "CHANGES.rst").splitlines()
             if l.startswith("+") and not l.startswith("+++")]
    entries = []
    for l in lines:
        if re.match(r"\s*-\s+\S", l):
            entries.append(l.strip()[1:].strip())
        elif entries and l.startswith("  ") and l.strip():
            entries[-1] += " " + l.strip()
        elif l.strip():
            return []
    return entries


def changed_lines(repo, sha, pkg):
    path = None
    for l in git(repo, "diff", "-U0", "--no-renames", f"{sha}^", sha, "--", pkg).splitlines():
        if l.startswith("--- "):
            path = l[6:] if l.startswith("--- a/") else None
        elif path and path.endswith(".py") and (m := HUNK.match(l)):
            start, n = int(m[1]), int(m[2] if m[2] is not None else 1)
            yield path, range(start, start + max(n, 1)), n == 0


def mine(data, name):
    split, pkg = REPOS[name]
    repo, cases = Path(data) / name, []
    for sha in git(repo, "log", "--no-merges", "--format=%H", "--", "CHANGES.rst").split():
        try:
            git(repo, "cat-file", "-e", f"{sha}^:{pkg}")
        except subprocess.CalledProcessError:
            continue
        entries = new_entries(repo, sha)
        hunks = list(changed_lines(repo, sha, pkg))
        if len(entries) != 1 or not hunks:
            continue
        index = build_index(load_files(repo, f"{sha}^", pkg))
        answers = set()
        for path, lines, insertion in hunks:
            for line in lines:
                s = index.symbol_at(path, line)
                if s and not (insertion and line == s.end):
                    answers.add(s.id)
        query = " ".join(REF.sub("", entries[0]).split())
        if 1 <= len(answers) <= MAX_ANSWERS:
            cases.append({"repo": name, "package": pkg, "split": split, "commit": sha,
                          "query": query, "answers": sorted(answers)})
    return cases


def main(data, out):
    with ProcessPoolExecutor() as ex:
        found = list(ex.map(mine, [data] * len(REPOS), REPOS))
    for name, cases in zip(REPOS, found):
        print(name, REPOS[name][0], len(cases))
    Path(out).write_text("".join(json.dumps(c) + "\n" for cases in found for c in cases))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

"""The whole search in one call: keyword shortlist, re-ordered by meaning, then the call graph."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .embed import Embedder
from .indexer import Symbol, build_index
from .search import Searcher, fuse, ranked

# Chosen on Click and Jinja by eval/run.py.
FUSION = dict(how="sum", weight=0.5)
WALK = dict(seeds=40, damping=0.3, weight=0.3)
KEYWORD_WALK = dict(seeds=20, damping=0.5, weight=0.1)
SHORTLIST = 100

REPO_URL = re.compile(r"https://(github|gitlab)\.com/[\w.-]+(/[\w.-]+)+")
SKIP = re.compile(r"(^|/)(tests?|testing|docs?|examples?|\.[^/]+|venv|node_modules|build|dist)/"
                  r"|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")


@dataclass
class Hit:
    symbol: Symbol
    score: float
    calls: list[str]
    called_by: list[str]


def get_repo(where: str, cache: Path) -> Path:
    """A local folder as is, or a shallow clone of a GitHub or GitLab URL."""
    if not where.startswith("https://"):
        path = Path(where)
        if not path.is_dir():
            raise ValueError(f"No such folder: {where}")
        return path
    url = where.rstrip("/").removesuffix(".git")
    if not REPO_URL.fullmatch(url) or ".." in url:
        raise ValueError("Give a https://github.com/owner/repo or https://gitlab.com/group/repo link")
    path = cache / "repos" / url.removeprefix("https://")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--", url, str(path)], check=True)
    return path


def python_files(root: Path) -> dict[str, bytes]:
    paths = ((p, p.relative_to(root).as_posix()) for p in root.rglob("*.py"))
    return {rel: p.read_bytes() for p, rel in paths if not SKIP.search(rel) and p.is_file() and not p.is_symlink()}


def find(files: dict[str, bytes], issue: str, embedder: Embedder | None = None, top: int = 10) -> list[Hit]:
    index = build_index(files)
    s = Searcher(index)
    keyword = s.keyword(issue)
    if embedder and keyword:
        short = {i: keyword[i] for i in ranked(keyword)[:SHORTLIST]}
        meaning = embedder.similarity(issue, {i: index.symbols[i] for i in short})
        scores = s.walk(fuse(short, meaning, **FUSION), **WALK)
    else:
        scores = s.walk(keyword, **KEYWORD_WALK)
    calls = [e for e in index.edges if e.kind == "calls"]
    return [Hit(index.symbols[i], scores[i],
                [index.symbols[e.dst].qualname for e in calls if e.src == i],
                [index.symbols[e.src].qualname for e in calls if e.dst == i])
            for i in ranked(scores)[:top]]

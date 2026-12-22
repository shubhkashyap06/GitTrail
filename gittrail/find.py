"""The whole search in one call: keyword shortlist, re-ordered by meaning, then the call graph."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from .embed import Embedder
from .indexer import Edge, Index, build_index
from .search import Searcher, fuse, ranked
from .source import SourceError

# Chosen on Click and Jinja by eval/run.py.
FUSION = dict(how="sum", weight=0.5)
WALK = dict(seeds=40, damping=0.3, weight=0.3)
KEYWORD_WALK = dict(seeds=20, damping=0.5, weight=0.1)
SHORTLIST = 100

MAX_CODE_LINES = 160
Progress = Callable[[str, int, int], None]


@dataclass
class Codebase:
    """A repo that has been read once and can be searched many times."""

    files: dict[str, bytes]
    index: Index
    searcher: Searcher

    @classmethod
    def read(cls, files: dict[str, bytes]) -> Codebase:
        index = build_index(files)
        if not index.symbols:
            raise SourceError("No Python functions found here. Git trail only reads Python for now.")
        return cls(files, index, Searcher(index))


def rank(code: Codebase, issue: str, embedder: Embedder | None = None,
         progress: Progress = lambda *_: None) -> dict[str, float]:
    """Score every symbol that could be behind the issue."""
    s = code.searcher
    keyword = s.keyword(issue)
    if not (embedder and keyword):
        return s.walk(keyword, **KEYWORD_WALK)
    short = {i: keyword[i] for i in ranked(keyword)[:SHORTLIST]}
    meaning = embedder.similarity(issue, {i: code.index.symbols[i] for i in short},
                                  lambda n, of: progress("compare", n, of))
    return s.walk(fuse(short, meaning, **FUSION), **WALK)


def report(code: Codebase, issue: str, scores: dict[str, float], top: int = 10, around: int = 14) -> dict:
    """The best matches, plus the part of the call graph around them, ready for JSON."""
    symbols, hits = code.index.symbols, ranked(scores)[:top]
    calls = [e for e in code.index.edges if e.kind == "calls"]
    by_symbol: dict[str, list[Edge]] = defaultdict(list)
    for e in calls:
        by_symbol[e.src].append(e)
        by_symbol[e.dst].append(e)

    # Neighbours earn a place by touching several matches, or a high one, through links we trust.
    pull: dict[str, float] = defaultdict(float)
    for n, i in enumerate(hits):
        for e in by_symbol[i]:
            other = e.dst if e.src == i else e.src
            if other not in hits:
                pull[other] += e.confidence / (n + 2)
    shown = set(hits) | set(ranked(pull)[:around])

    def describe(i: str) -> dict:
        s = symbols[i]
        lines = code.files[s.path].decode("utf8", "replace").splitlines()[s.start - 1 : s.end]
        links = by_symbol[i]
        return {"id": i, "name": s.qualname, "kind": s.kind, "path": s.path, "about": s.about[:200], "start": s.start, "end": s.end,
                "code": "\n".join(l[:400] for l in lines[:MAX_CODE_LINES]),
                "cut": max(0, len(lines) - MAX_CODE_LINES),
                "words": code.searcher.matched_words(issue, i),
                "calls": sum(e.src == i for e in links), "called_by": sum(e.dst == i for e in links)}

    return {"hits": hits, "nodes": {i: describe(i) for i in hits + sorted(shown - set(hits))},
            "edges": [{"from": e.src, "to": e.dst, "sure": e.confidence >= 0.9}
                      for e in calls if e.src in shown and e.dst in shown],
            "files": len(code.files), "symbols": len(symbols)}

"""Rank symbols for an issue: BM25 keyword search, fusion with embeddings, and a call-graph walk."""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

import networkx as nx

from .indexer import Index

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d{3,}")
_PART = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
STOP = set("a an and are as at be been by can does for from has have if in into is it its no not of on "
           "only or that the their them then there this to was were when which will with now "
           "self def return none true false".split())


def tokenize(text: str) -> list[str]:
    """Keep whole identifiers and their parts: parseHttpHeader -> parsehttpheader parse http header."""
    out = []
    for w in _WORD.findall(text):
        parts = [p.lower() for p in _PART.findall(w)]
        out += [_stem(p) for p in parts if p not in STOP and len(p) > 1]
        if len(parts) > 1:
            out.append(w.lower())
    return out


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


class Searcher:
    def __init__(self, index: Index, k1: float = 1.2, b: float = 0.75, name_boost: int = 3):
        self.index, self.k1, self.b = index, k1, b
        self.tf = {i: Counter(tokenize(f"{s.qualname} " * name_boost + s.path + " " + s.text))
                   for i, s in index.symbols.items()}
        self.len = {i: sum(c.values()) for i, c in self.tf.items()}
        self.avg = sum(self.len.values()) / max(1, len(self.len))
        self.postings = defaultdict(list)
        for i, c in self.tf.items():
            for t in c:
                self.postings[t].append(i)
        g = nx.DiGraph()
        g.add_nodes_from(index.symbols)
        for e in index.edges:  # walk both ways: a bug can sit in a caller or a callee
            for a, z in ((e.src, e.dst), (e.dst, e.src)):
                w = g.edges[a, z]["weight"] if g.has_edge(a, z) else 0
                g.add_edge(a, z, weight=max(w, e.confidence))
        self.graph = g

    def keyword(self, query: str) -> dict[str, float]:
        n, scores = len(self.tf), defaultdict(float)
        for t in set(tokenize(query)):
            docs = self.postings.get(t, ())
            idf = math.log(1 + (n - len(docs) + 0.5) / (len(docs) + 0.5))
            for i in docs:
                f = self.tf[i][t]
                scores[i] += idf * f * (self.k1 + 1) / (
                    f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        return dict(scores)

    def with_graph(self, query: str, **settings) -> dict[str, float]:
        return self.walk(self.keyword(query), **settings)

    def walk(self, scores: dict[str, float], **settings) -> dict[str, float]:
        return walk(self.graph, scores, **settings)


def walk(graph: nx.DiGraph, scores: dict[str, float], seeds: int = 20, damping: float = 0.5,
         weight: float = 0.1) -> dict[str, float]:
    """Any scores plus Personalized PageRank over the call graph from the best of them."""
    start = {i: v for i, v in sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:seeds] if v > 0}
    if not start:
        return scores
    pr = nx.pagerank(graph, alpha=damping, personalization=start, weight="weight")
    top, top_pr = max(scores.values()), max(pr.values())
    return {i: (1 - weight) * scores.get(i, 0) / top + weight * p / top_pr
            for i, p in pr.items() if p > 0 or i in scores}


def fuse(keyword: dict[str, float], meaning: dict[str, float], how: str = "rrf", weight: float = 0.5,
         k: int = 60) -> dict[str, float]:
    """Combine keyword and embedding scores. `weight` is the share given to meaning.

    rrf: reciprocal rank fusion, uses positions only.  sum: adds the scores after scaling each to 0-1.
    """
    if how == "rrf":
        out = defaultdict(float)
        for share, scores in ((1 - weight, keyword), (weight, meaning)):
            for n, i in enumerate(ranked(scores), 1):
                out[i] += share / (k + n)
        return dict(out)
    top = max(keyword.values(), default=0) or 1
    lo, hi = min(meaning.values()), max(meaning.values())
    return {i: (1 - weight) * keyword.get(i, 0) / top + weight * (m - lo) / ((hi - lo) or 1)
            for i, m in meaning.items()}


def ranked(scores: dict[str, float]) -> list[str]:
    return [i for i, _ in sorted(scores.items(), key=lambda x: (-x[1], x[0]))]

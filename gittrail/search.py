"""Rank symbols for an issue: BM25 keyword search, fusion with embeddings, and a call-graph walk."""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

import numpy as np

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
        self.graph = Graph(index)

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

    def matched_words(self, query: str, symbol: str, top: int = 5) -> list[str]:
        """The query's own words that count most towards this symbol, best first."""
        n, found = len(self.tf), {}
        for m in _WORD.finditer(query):
            w = m[0]
            if len(w) < 3:
                continue
            if query[m.end() : m.end() + 1] in ("'", "’") and query[m.end() + 1 : m.end() + 2].isalpha():
                continue  # the "don" of "don't"
            for t in tokenize(w):
                f = self.tf[symbol][t]
                if f:
                    docs = len(self.postings[t])
                    worth = math.log(1 + (n - docs + 0.5) / (docs + 0.5)) * f / (f + self.k1)
                    found[w.lower()] = max(found.get(w.lower(), (0, w)), (worth, w))
        return [w for _, w in sorted(found.values(), key=lambda x: (-x[0], x[1]))[:top]]

    def with_graph(self, query: str, **settings) -> dict[str, float]:
        return self.walk(self.keyword(query), **settings)

    def walk(self, scores: dict[str, float], **settings) -> dict[str, float]:
        return walk(self.graph, scores, **settings)


class Graph:
    """The call graph as arrays, walkable both ways: a bug can sit in a caller or a callee."""

    def __init__(self, index: Index):
        self.ids = list(index.symbols)
        self.at = {i: n for n, i in enumerate(self.ids)}
        best: dict[tuple[int, int], float] = {}
        for e in index.edges:
            a, z = self.at[e.src], self.at[e.dst]
            for pair in ((a, z), (z, a)):
                best[pair] = max(best.get(pair, 0), e.confidence)
        pairs = np.array(list(best), dtype=np.int64).reshape(-1, 2)
        self.src, self.dst = pairs[:, 0], pairs[:, 1]
        weight = np.array(list(best.values()))
        out = np.bincount(self.src, weight, len(self.ids))
        self.dangling = out == 0
        self.share = weight / out[self.src]  # each node splits its rank over its links

    def pagerank(self, start: dict[str, float], damping: float, tol: float = 1e-6) -> np.ndarray:
        """Personalized PageRank: a random walk that keeps jumping back to `start`."""
        n = len(self.ids)
        home = np.zeros(n)
        for i, v in start.items():
            home[self.at[i]] = v
        home /= home.sum()
        rank = np.full(n, 1 / n)
        for _ in range(100):
            last = rank
            rank = damping * (np.bincount(self.dst, last[self.src] * self.share, n)
                              + last[self.dangling].sum() * home) + (1 - damping) * home
            if np.abs(rank - last).sum() < n * tol:
                break
        return rank


def walk(graph: Graph, scores: dict[str, float], seeds: int = 20, damping: float = 0.5,
         weight: float = 0.1) -> dict[str, float]:
    """Any scores plus Personalized PageRank over the call graph from the best of them."""
    start = {i: v for i, v in sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:seeds] if v > 0}
    if not start:
        return scores
    pr = graph.pagerank(start, damping).tolist()
    top, top_pr = max(scores.values()), max(pr)
    return {i: (1 - weight) * scores.get(i, 0) / top + weight * p / top_pr
            for i, p in zip(graph.ids, pr) if p > 0 or i in scores}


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

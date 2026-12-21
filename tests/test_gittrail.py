import numpy as np
import pytest

from gittrail.embed import Embedder
from gittrail.find import find, get_repo
from gittrail.indexer import build_index
from gittrail.search import Searcher, fuse, ranked, tokenize

FILES = {
    "a.py": b"""from b import helper as h

class Base:
    def save(self):
        pass

class Child(Base):
    x = 1

    def run(self):
        self.save()
        h()

    def save(self):
        super().save()
""",
    "b.py": b"""def helper():
    return cookie_parser()

@decorated
def cookie_parser():
    return 1
""",
}


def edges():
    return {(e.src, e.dst, e.kind) for e in build_index(FILES).edges}


def test_resolves_self_super_and_aliased_imports():
    assert ("a.py::Child.run", "a.py::Child.save", "calls") in edges()
    assert ("a.py::Child.save", "a.py::Base.save", "calls") in edges()
    assert ("a.py::Child.run", "b.py::helper", "calls") in edges()
    assert ("a.py::Child.save", "a.py::Base.save", "overrides") in edges()


def test_symbol_at_picks_the_method_and_includes_decorators():
    ix = build_index(FILES)
    assert ix.symbol_at("a.py", 11).id == "a.py::Child.run"
    assert ix.symbol_at("a.py", 8).id == "a.py::Child"
    assert ix.symbol_at("b.py", 4).id == "b.py::cookie_parser"
    assert ix.symbol_at("a.py", 1) is None


def test_class_text_excludes_methods():
    text = build_index(FILES).symbols["a.py::Child"].text
    assert "x = 1" in text and "def run" not in text


def test_tokenize_splits_identifiers():
    assert tokenize("parseHttpHeader") == ["parse", "http", "header", "parsehttpheader"]


def test_graph_reaches_a_function_the_query_never_mentions():
    s = Searcher(build_index(FILES))
    q = "Child run"
    assert "b.py::helper" not in s.keyword(q)
    assert "b.py::helper" in ranked(s.with_graph(q))


def test_fusion_lets_meaning_rescue_a_keyword_miss():
    keyword, meaning = {"a": 5.0, "b": 4.0}, {"a": 0.1, "b": 0.2, "c": 0.9}
    for how in ("rrf", "sum"):
        assert ranked(fuse(keyword, meaning, how=how, weight=0.0))[0] == "a"
        assert ranked(fuse(keyword, meaning, how=how, weight=1.0))[0] == "c"


def test_vectors_are_cached_and_not_recomputed(tmp_path, monkeypatch):
    calls = []

    def fake(self, texts):
        calls.append(len(texts))
        return np.eye(3, dtype=np.float32)[: len(texts)]

    monkeypatch.setattr(Embedder, "_encode", fake)
    Embedder(tmp_path / "v.npz").add(["one", "two"])
    again = Embedder(tmp_path / "v.npz")
    again.add(["one", "two"])
    assert calls == [2] and len(again.vectors) == 2


def test_find_reports_location_and_neighbours():
    hit = find(FILES, "helper is broken")[0]
    assert (hit.symbol.path, hit.symbol.start) == ("b.py", 1)
    assert hit.calls == ["cookie_parser"] and hit.called_by == ["Child.run"]


@pytest.mark.parametrize("bad", ["https://evil.com/a/b", "https://github.com/a", "https://github.com/a/../b",
                                 "https://github.com/a/b --upload-pack=x", "no/such/folder"])
def test_only_real_repo_links_are_cloned(bad, tmp_path):
    with pytest.raises(ValueError):
        get_repo(bad, tmp_path)

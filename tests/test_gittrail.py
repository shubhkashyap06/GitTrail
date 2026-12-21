from gittrail.indexer import build_index
from gittrail.search import Searcher, ranked, tokenize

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

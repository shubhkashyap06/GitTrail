import io
import tarfile

import numpy as np
import pytest

from gittrail.embed import Embedder
from gittrail.find import Codebase, rank, report
from gittrail.indexer import build_index
from gittrail.search import Searcher, fuse, ranked, tokenize
from gittrail.source import SourceError, parse_link, read_archive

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

    def fake(self, text):
        calls.append(text)
        return np.ones(3, dtype=np.float32)

    monkeypatch.setattr(Embedder, "_encode", fake)
    Embedder(tmp_path / "v.npz").add(["one", "two"])
    again = Embedder(tmp_path / "v.npz")
    again.add(["one", "two"])
    assert calls == ["one", "two"] and len(again.vectors) == 2


def test_report_has_location_words_and_links():
    code = Codebase.read(FILES)
    r = report(code, "helper is broken", rank(code, "helper is broken"))
    top = r["nodes"][r["hits"][0]]
    assert (top["path"], top["start"], top["end"]) == ("b.py", 1, 2)
    assert top["code"] == "def helper():\n    return cookie_parser()"
    assert top["words"] == ["helper"] and (top["calls"], top["called_by"]) == (1, 1)
    assert {"from": "b.py::helper", "to": "b.py::cookie_parser", "sure": True} in r["edges"]


def test_pagerank_sums_to_one_and_stays_near_the_start():
    g = Searcher(build_index(FILES)).graph
    pr = dict(zip(g.ids, g.pagerank({"b.py::helper": 1.0}, 0.5)))
    assert abs(sum(pr.values()) - 1) < 1e-4
    assert max(pr, key=pr.get) == "b.py::helper"
    assert pr["b.py::cookie_parser"] > pr["a.py::Base"]


@pytest.mark.parametrize("link, repo, number", [
    ("https://github.com/pallets/flask/issues/5004", "pallets/flask", 5004),
    ("github.com/pallets/flask/pull/12/files", "pallets/flask", 12),
    ("https://www.github.com/pallets/flask.git", "pallets/flask", None),
    ("https://github.com/pallets/flask/tree/main/src", "pallets/flask", None),
    ("https://gitlab.com/group/sub/project/-/issues/7", "group/sub/project", 7),
    ("https://gitlab.com/gitlab-org/cli", "gitlab-org/cli", None),
])
def test_links(link, repo, number):
    r, n = parse_link(link)
    assert (r.path, n) == (repo, number)


@pytest.mark.parametrize("bad", [
    "", "https://evil.com/a/b", "https://github.com/a", "https://github.com/a/../b", "file:///etc/passwd",
    "https://github.com/a/b --upload-pack=x", "https://github.com/-x/b", "https://github.com@evil.com/a/b",
    "https://gitlab.com/a/b/-/issues/1/../../../x"])
def test_other_links_are_refused(bad):
    with pytest.raises(SourceError):
        parse_link(bad)


def archive(files, comment="a" * 40):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers={"comment": comment}) as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo("r/link.py")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        t.addfile(link)
    return io.BytesIO(out.getvalue())


def test_archive_keeps_only_library_python():
    src = read_archive(archive({"r/pkg/a.py": b"x", "r/tests/test_a.py": b"x", "r/README.md": b"x"}))
    assert src.files == {"pkg/a.py": b"x"} and src.commit == "a" * 40


def test_archive_size_limit(monkeypatch):
    monkeypatch.setattr("gittrail.source.MAX_SOURCE", 5)
    with pytest.raises(SourceError, match="too big"):
        read_archive(archive({"r/a.py": b"123", "r/b.py": b"456"}))


@pytest.mark.parametrize("doc, about", [
    ("Send it. Then wait.", "Send it."),
    ("Build a :class:`Response <requests.Response>` object\n    from it.\n\n    More.", "Build a Response object from it."),
    ("Remove an `~.axes.Axes` from ``self``, e.g. now.", "Remove an Axes from self, e.g. now."),
])
def test_first_docstring_sentence(doc, about):
    source = f'def f():\n    """{doc}"""\n    return 1\n'.encode()
    assert build_index({"a.py": source}).symbols["a.py::f"].about == about


def test_matched_words_skip_halves_of_contractions():
    s = Searcher(build_index({"a.py": b"def don():\n    proxy = 1\n"}))
    assert s.matched_words("proxies don't work, proxy", "a.py::don") == ["proxy"]

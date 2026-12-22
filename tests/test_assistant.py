import subprocess

import pytest

from gittrail.assistant import Assistant
from gittrail.source import Source, SourceError, read_folder

CODE = '''class Jar:
    """Keeps cookies."""

    size = 3

    def bake(self):
        """Make a cookie."""
        return mix()

    def eat(self):
        return self.bake()


def mix():
    return 1
'''


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg/jar.py").write_text(CODE)
    (root / "pkg/other.py").write_text("def mix():\n    return 2\n")
    return root


@pytest.fixture
def ask(project):
    return Assistant(project, None)


def test_find_lists_places_not_code(ask):
    first = ask.find("cookie bake fails").splitlines()[0]
    assert first == "1. pkg/jar.py:6-8 Jar.bake - Make a cookie."


def test_read_one_function(ask):
    assert ask.read("bake").splitlines() == [
        "pkg/jar.py:6-8 Jar.bake", "    def bake(self):", '        """Make a cookie."""', "        return mix()"]


def test_read_a_class_lists_its_methods(ask):
    text = ask.read("Jar")
    assert "size = 3" in text and "# 6-8 bake" in text and "return" not in text


def test_same_name_in_two_files(ask):
    assert "pkg/jar.py:14-15 mix" in ask.read("mix") and "pkg/other.py:1-2 mix" in ask.read("mix")
    assert ask.read("other.py:mix").endswith("return 2")
    assert ask.read("pkg/jar.py::mix").endswith("return 1")


def test_connections(ask):
    assert ask.connections("Jar.bake").splitlines() == [
        "pkg/jar.py:6-8 Jar.bake", "called by:", "  pkg/jar.py:10-11 Jar.eat",
        "calls:", "  pkg/jar.py:14-15 mix"]


def test_sees_edits(ask, project):
    ask.find("cookie")
    (project / "pkg/new.py").write_text("def crumble():\n    pass\n")
    assert "crumble" in ask.read("crumble")


def test_stays_inside_the_project(ask, tmp_path):
    (tmp_path / "secret").mkdir()
    for outside in ("..", "../secret", str(tmp_path), "/etc"):
        with pytest.raises(SourceError, match="Only folders inside"):
            ask.find("anything", outside)


def test_unknown_name(ask):
    with pytest.raises(SourceError, match="No function"):
        ask.read("nope")


def test_repo_links_work(ask, monkeypatch):
    monkeypatch.setattr("gittrail.assistant.fetch_repo", lambda repo: Source({"a.py": b"def far(): pass\n"}, ""))
    assert "a.py:1-1 far" in ask.read("far", "https://github.com/a/b")


def test_ignored_files_are_not_read(project):
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    (project / ".gitignore").write_text("generated.py\n")
    (project / "generated.py").write_text("x = 1\n")
    (project / ".venv").mkdir()
    (project / ".venv/lib.py").write_text("x = 1\n")
    assert set(read_folder(project).files) == {"pkg/jar.py", "pkg/other.py"}

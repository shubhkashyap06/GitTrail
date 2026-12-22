import json

import pytest
from fastapi.testclient import TestClient

from gittrail import web
from gittrail.source import Source, SourceError

FILES = {"pkg/cookies.py": b"def read_cookie():\n    return parse()\n\n\ndef parse():\n    return 1\n"}


@pytest.fixture
def client(monkeypatch):
    web.recent.clear()
    web.visits.clear()
    monkeypatch.setattr(web, "fetch_repo", lambda repo: Source(FILES, "c" * 40))
    monkeypatch.setattr(web.embedder, "load", lambda: None)
    monkeypatch.setattr(web.embedder, "similarity", lambda q, symbols, progress: {i: 0.5 for i in symbols})
    return TestClient(web.app)


def ask(client, **body):
    r = client.post("/api/search", json={"repo": "https://github.com/a/b", "issue": "cookie is broken"} | body)
    return r, [json.loads(line) for line in r.text.splitlines()]


def test_search_streams_steps_then_the_result(client):
    r, lines = ask(client)
    assert [x["step"] for x in lines] == ["download", "read", "done"]
    d = lines[-1]["result"]
    assert d["nodes"][d["hits"][0]]["name"] == "read_cookie"
    assert (d["repo"], d["commit"], d["note"]) == ("https://github.com/a/b", "c" * 40, None)


def test_a_repo_is_downloaded_once(client):
    ask(client)
    assert [x["step"] for x in ask(client)[1]] == ["done"]


def test_falls_back_to_keywords_when_the_model_is_missing(client, monkeypatch):
    def broken():
        raise OSError("no network")
    monkeypatch.setattr(web.embedder, "load", broken)
    d = ask(client)[1][-1]["result"]
    assert "keywords only" in d["note"] and d["hits"]


def test_problems_are_explained(client, monkeypatch):
    assert ask(client, repo="http://localhost/a/b")[0].status_code == 400

    def missing(repo):
        raise SourceError("Couldn't find it")
    monkeypatch.setattr(web, "fetch_repo", missing)
    assert ask(client)[1][-1] == {"step": "error", "error": "Couldn't find it"}
    assert ask(client)[1][-1]["step"] == "error"  # the lock was released


def test_searches_are_limited_per_visitor(client, monkeypatch):
    monkeypatch.setattr(web, "SEARCHES_PER_HOUR", 1)
    assert [ask(client)[0].status_code for _ in range(2)] == [200, 429]


def test_pages(client):
    home = client.get("/").text
    assert "<title>Git trail" in home
    assert client.get("/pallets/flask/issues/1").text == home
    assert client.get("/%2e%2e/requirements.txt").text == home
    assert client.get("/api/nothing").status_code == 404

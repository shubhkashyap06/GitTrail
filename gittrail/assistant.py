"""Search made for AI coding assistants: short text answers that cost few tokens to read."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from .embed import Embedder
from .find import Codebase, rank
from .indexer import Symbol
from .search import ranked
from .source import SourceError, fetch_issue, fetch_repo, parse_link, python_paths, read_folder

MAX_LINES = 250  # of code in one answer
MAX_LINKS = 15
KEEP_SECONDS = 600


def _where(s: Symbol) -> str:
    return f"{s.path}:{s.start}-{s.end} {s.qualname}"


class Assistant:
    """Answers about the folder it was started in, and about public GitHub and GitLab repos."""

    def __init__(self, root: str | Path, embedder: Embedder | None):
        self.root = Path(root).resolve()
        self.embedder = embedder
        self._open: dict[str, tuple[object, Codebase]] = {}
        self._lock = threading.Lock()

    def _codebase(self, repo: str) -> Codebase:
        """The repo as it is now. A local one is read again whenever a file changes."""
        if "://" in repo or repo.startswith(("github.com/", "gitlab.com/")):
            link, _ = parse_link(repo)
            key, state = link.url, int(time.time() // KEEP_SECONDS)
            read = lambda: fetch_repo(link)
        else:
            folder = (self.root / repo).resolve()
            if not folder.is_relative_to(self.root):
                raise SourceError(f"Only folders inside {self.root} can be searched.")
            if not folder.is_dir():
                raise SourceError(f"No such folder: {repo}")
            key = str(folder)
            state = [(str(p), (t := p.stat()).st_mtime_ns, t.st_size) for p in python_paths(folder)]
            read = lambda: read_folder(folder)
        with self._lock:
            known = self._open.get(key)
            if not known or known[0] != state:
                known = (state, Codebase.read(read().files))
                self._open.pop(key, None)
                while len(self._open) >= 3:
                    self._open.pop(next(iter(self._open)))
                self._open[key] = known
            return known[1]

    def find(self, issue: str, repo: str = ".", top: int = 8) -> str:
        issue = issue.strip()
        if issue.startswith(("https://github.com/", "https://gitlab.com/")) and len(issue.split()) == 1:
            link, number = parse_link(issue)
            if not number:
                raise SourceError("That link is a repo, not an issue. Describe the problem in words.")
            issue = fetch_issue(link, number)
        code, note = self._codebase(repo), ""
        try:
            scores = rank(code, issue, self.embedder)
        except (OSError, RuntimeError):  # no network for the model, or a broken download
            scores, note = rank(code, issue), "\n(Matched on words only: the model couldn't be loaded.)"
        hits = ranked(scores)[: max(1, min(top, 20))]
        if not hits:
            return "Nothing matched. Add an error message or a function name."
        rows = []
        for n, i in enumerate(hits, 1):
            s = code.index.symbols[i]
            rows.append(f"{n}. {_where(s)}" + (f" - {s.about[:110]}" if s.about else ""))
        return "\n".join(rows) + note

    def _named(self, code: Codebase, name: str) -> list[Symbol]:
        """Match `path::Class.method`, `path:Class.method`, `Class.method` or just `method`."""
        path, _, short = name.strip().removesuffix("()").rpartition(":")
        path = path.rstrip(":")
        found = [s for s in code.index.symbols.values()
                 if (s.qualname == short or s.qualname.endswith(f".{short}"))
                 and (not path or s.path == path or s.path.endswith(f"/{path}"))]
        exact = [s for s in found if s.qualname == short]
        if not found:
            raise SourceError(f"No function or class called {name}.")
        return exact or found

    def _one(self, code: Codebase, name: str) -> Symbol | str:
        found = self._named(code, name)
        if len(found) == 1:
            return found[0]
        more = f"\n...and {len(found) - 10} more" if len(found) > 10 else ""
        return "Several match. Ask again as path:name.\n" + "\n".join(_where(s) for s in found[:10]) + more

    def read(self, name: str, repo: str = ".") -> str:
        code = self._codebase(repo)
        s = self._one(code, name)
        if isinstance(s, str):
            return s
        lines = code.files[s.path].decode("utf8", "replace").splitlines()[s.start - 1 : s.end]
        if s.kind == "class":
            # A class is its own code plus a list of its methods. Whole classes are often huge.
            methods = [m for m in code.index.symbols.values() if m.path == s.path and m.cls == s.qualname]
            if methods:
                inside = {n for m in methods for n in range(m.start, m.end + 1)}
                lines = [l for n, l in enumerate(lines, s.start) if n not in inside]
                while lines and not lines[-1].strip():
                    lines.pop()
                lines = _squeeze(lines)
                lines += ["    # methods:"] + [f"    # {m.start}-{m.end} {m.name}" for m in methods]
        cut = len(lines) - MAX_LINES
        body = "\n".join(lines[:MAX_LINES])
        return f"{_where(s)}\n{body}" + (f"\n({cut} more lines, from {s.path}:{s.start + MAX_LINES})" if cut > 0 else "")

    def connections(self, name: str, repo: str = ".") -> str:
        code = self._codebase(repo)
        s = self._one(code, name)
        if isinstance(s, str):
            return s
        out = [_where(s)]
        for title, links in (("called by", [(e.src, e) for e in code.index.edges if e.dst == s.id]),
                             ("calls", [(e.dst, e) for e in code.index.edges if e.src == s.id])):
            links = sorted((x for x in links if x[1].kind == "calls"), key=lambda x: (-x[1].confidence, x[0]))
            out.append(f"{title}:" if links else f"{title}: nothing found")
            out += [f"  {_where(code.index.symbols[i])}{'' if e.confidence >= 0.9 else ' (probably)'}"
                    for i, e in links[:MAX_LINKS]]
            if len(links) > MAX_LINKS:
                out.append(f"  ...and {len(links) - MAX_LINKS} more")
        return "\n".join(out)


def _squeeze(lines: list[str]) -> list[str]:
    """Drop repeated blank lines left where methods were."""
    return [l for n, l in enumerate(lines) if l.strip() or (n and lines[n - 1].strip())]

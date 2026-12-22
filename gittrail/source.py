"""Get a repo's Python files, and read issue links."""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

SKIP = re.compile(r"(^|/)(tests?|testing|docs?|examples?|\.[^/]+|venv|node_modules|build|dist)/"
                  r"|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")
MAX_FILE = 2_000_000  # bytes; bigger Python files are generated data
MAX_SOURCE = 40_000_000  # bytes of Python in one repo
MAX_SECONDS = 90
_NAME = r"[A-Za-z0-9_][A-Za-z0-9_.-]*"
_GITHUB = re.compile(rf"/({_NAME})/({_NAME})(?:/(?:issues|pull)/(\d+))?(?:/.*)?")
_GITLAB = re.compile(rf"/({_NAME}(?:/{_NAME})+?)(?:/-/(?:issues|work_items|merge_requests)/(\d+))?(?:/-/.*)?")


class SourceError(ValueError):
    """Something the person can act on. The message is shown to them."""


@dataclass(frozen=True)
class Repo:
    host: str  # github.com | gitlab.com
    path: str  # owner/name, or group/subgroup/name

    @property
    def url(self) -> str:
        return f"https://{self.host}/{self.path}"


@dataclass
class Source:
    files: dict[str, bytes]
    commit: str  # "" when unknown


def parse_link(link: str) -> tuple[Repo, int | None]:
    """Split a GitHub or GitLab link into its repo and, if there is one, its issue number."""
    link = link.strip()
    if "://" not in link:
        link = "https://" + link
    u = urllib.parse.urlsplit(link)
    host, path = (u.hostname or "").removeprefix("www."), u.path.rstrip("/")
    m = {"github.com": _GITHUB, "gitlab.com": _GITLAB}.get(host, re.compile("(?!)")).fullmatch(path)
    if u.scheme not in ("http", "https") or not m or ".." in path:
        raise SourceError("That isn't a GitHub or GitLab repo link. It should look like "
                          "https://github.com/owner/repo/issues/123")
    if host == "github.com":
        return Repo(host, f"{m[1]}/{m[2].removesuffix('.git')}"), int(m[3]) if m[3] else None
    return Repo(host, m[1].removesuffix(".git")), int(m[2]) if m[2] else None


def _open(url: str, timeout: float = 30):
    headers = {"User-Agent": "gittrail", "Accept": "*/*"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)


def fetch_issue(repo: Repo, number: int) -> str:
    """An issue's title and description."""
    if repo.host == "github.com":
        url = f"https://api.github.com/repos/{repo.path}/issues/{number}"
    else:
        url = f"https://gitlab.com/api/v4/projects/{urllib.parse.quote(repo.path, safe='')}/issues/{number}"
    try:
        with _open(url) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        raise SourceError(f"Couldn't read issue {number} (error {e.code}). "
                          "Paste its text instead.") from e
    return f"{d['title']}\n\n{d.get('body') or d.get('description') or ''}".strip()


def wanted(path: str) -> bool:
    return path.endswith(".py") and not SKIP.search(path)


def _check(total: int) -> None:
    if total > MAX_SOURCE:
        raise SourceError(f"This repo has more than {MAX_SOURCE // 10**6} MB of Python, "
                          "which is too big to search here.")


def read_archive(stream) -> Source:
    """Pick the Python files out of a .tar.gz as it downloads. Nothing is written to disk."""
    files, total, commit, deadline = {}, 0, "", time.monotonic() + MAX_SECONDS
    with tarfile.open(fileobj=stream, mode="r|gz") as tar:
        for m in tar:
            commit = commit or tar.pax_headers.get("comment", "")
            if time.monotonic() > deadline:
                raise SourceError("This repo took too long to download.")
            path = m.name.partition("/")[2]  # drop the "repo-commit/" folder
            if m.isreg() and m.size <= MAX_FILE and wanted(path):
                total += m.size
                _check(total)
                files[path] = tar.extractfile(m).read()
    return Source(files, commit if re.fullmatch(r"[0-9a-f]{40}", commit) else "")


def fetch_repo(repo: Repo) -> Source:
    """Download the default branch as it is now."""
    if repo.host == "github.com":
        url = f"https://codeload.github.com/{repo.path}/tar.gz/HEAD"
    else:
        url = f"{repo.url}/-/archive/HEAD/repo.tar.gz"
    try:
        with _open(url) as r:
            return read_archive(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise SourceError(f"Couldn't find {repo.url}. Check the link. Private repos don't work.") from e
        return _clone(repo, e)
    except (urllib.error.URLError, tarfile.TarError, TimeoutError) as e:
        return _clone(repo, e)


def _clone(repo: Repo, why: Exception) -> Source:
    """For networks that block archive downloads but allow git."""
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    with tempfile.TemporaryDirectory() as tmp:
        try:
            subprocess.run(["git", "clone", "-q", "--depth", "1", "--", repo.url, tmp], check=True, env=env,
                           timeout=MAX_SECONDS, capture_output=True)
            tar = subprocess.run(["git", "-C", tmp, "archive", "--format=tar.gz", "--prefix=r/", "HEAD"],
                                 check=True, capture_output=True).stdout
        except (OSError, subprocess.SubprocessError):
            raise SourceError(f"Couldn't download {repo.url}. Check the link and try again.") from why
    return read_archive(io.BytesIO(tar))


def python_paths(root: Path) -> list[Path]:
    """Python files worth searching. In a git repo, only what git doesn't ignore."""
    try:  # fsmonitor is off because a repo's own settings could make it run a program
        out = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(root), "ls-files", "-coz",
                              "--exclude-standard", "--", "*.py"], capture_output=True, check=True, timeout=30).stdout
        paths = [root / os.fsdecode(p) for p in out.split(b"\0") if p]
    except (OSError, subprocess.SubprocessError):
        paths = []
        for folder, subfolders, names in os.walk(root):
            here = Path(folder)
            subfolders[:] = [d for d in subfolders if not SKIP.search(f"{d}/")]
            paths += [here / n for n in names if n.endswith(".py")]
    return sorted(p for p in paths if wanted(p.relative_to(root).as_posix())
                  and p.is_file() and not p.is_symlink() and p.stat().st_size <= MAX_FILE)


def read_folder(root: str | Path) -> Source:
    root = Path(root)
    if not root.is_dir():
        raise SourceError(f"No such folder: {root}")
    files, total = {}, 0
    for p in python_paths(root):
        rel = p.relative_to(root).as_posix()
        files[rel] = p.read_bytes()
        total += len(files[rel])
        _check(total)
    return Source(files, "")

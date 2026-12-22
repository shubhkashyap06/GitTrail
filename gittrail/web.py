"""The website's one endpoint: POST /api/search streams progress, then the result, as JSON lines."""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
from collections import OrderedDict, defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from .embed import Embedder
from .find import Codebase, rank, report
from .source import Repo, Source, SourceError, fetch_repo, parse_link

PUBLIC = Path(__file__).resolve().parents[1] / "public"
MAX_ISSUE = 20_000
KEEP_SECONDS = 600  # how long a downloaded repo is reused before checking for newer code
SEARCHES_PER_HOUR = int(os.environ.get("GITTRAIL_SEARCHES_PER_HOUR", 30))  # per visitor
log = logging.getLogger("gittrail")

app = FastAPI(title="Git trail", docs_url=None, redoc_url=None, openapi_url=None)
embedder = Embedder(max_vectors=20_000)
one_at_a_time = threading.Lock()  # a search uses the whole CPU, so others wait their turn
recent: OrderedDict[Repo, tuple[float, Source, Codebase]] = OrderedDict()
visits: dict[str, deque] = defaultdict(deque)


class Search(BaseModel):
    repo: str = Field(max_length=500)
    issue: str = Field(min_length=3, max_length=MAX_ISSUE)


def allowed(who: str) -> bool:
    now, seen = time.time(), visits[who]
    while seen and seen[0] < now - 3600:
        seen.popleft()
    if len(seen) >= SEARCHES_PER_HOUR:
        return False
    seen.append(now)
    if len(visits) > 5000:
        for k in [k for k, v in visits.items() if not v or v[-1] < now - 3600]:
            del visits[k]
    return True


def codebase(repo: Repo, say) -> tuple[Source, Codebase]:
    hit = recent.get(repo)
    if hit and hit[0] > time.time() - KEEP_SECONDS:
        return hit[1], hit[2]
    say(step="download")
    source = fetch_repo(repo)
    say(step="read", files=len(source.files))
    recent.pop(repo, None)
    while len(recent) >= 2:  # memory on the free plan is 2 GB
        recent.popitem(last=False)
    code = Codebase.read(source.files)
    recent[repo] = (time.time(), source, code)
    return source, code


def run(repo: Repo, issue: str, say) -> None:
    if not one_at_a_time.acquire(blocking=False):
        say(step="wait")
        one_at_a_time.acquire()
    try:
        source, code = codebase(repo, say)
        note = None
        try:
            embedder.load()
            scores = rank(code, issue, embedder, lambda _, n, of: say(step="compare", done=n, of=of))
        except Exception:
            log.exception("searching without the model")
            note = "Search by meaning isn't available right now, so these results use keywords only."
            scores = rank(code, issue)
        say(step="done", result=report(code, issue, scores)
            | {"repo": repo.url, "commit": source.commit, "note": note})
    finally:
        one_at_a_time.release()


@app.post("/api/search")
def search(body: Search, request: Request):
    try:
        repo, _ = parse_link(body.repo)
    except SourceError as e:
        return JSONResponse({"error": str(e)}, 400)
    # Vercel sets this header itself, so visitors can't fake it there.
    who = request.headers.get("x-real-ip") or (request.client.host if request.client else "?")
    if not allowed(who):
        return JSONResponse({"error": f"That's {SEARCHES_PER_HOUR} searches in an hour. "
                                      "Try again later, or run Git trail on your own computer."}, 429)
    lines: queue.Queue = queue.Queue()

    def work():
        try:
            run(repo, body.issue, lambda **kw: lines.put(kw))
        except SourceError as e:
            lines.put({"step": "error", "error": str(e)})
        except Exception:
            log.exception("search failed")
            lines.put({"step": "error", "error": "Something broke while searching this repo. Try another one."})
        lines.put(None)

    def stream():
        threading.Thread(target=work, daemon=True).start()
        while (line := lines.get()) is not None:
            yield json.dumps(line) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.api_route("/api/{rest:path}", methods=["GET", "POST"])
def no_such_api(rest: str):
    return JSONResponse({"error": "Not found"}, 404)


@app.get("/{path:path}")
def page(path: str):
    """Static files when running locally (Vercel's CDN serves them there), else the page itself.

    Any other path is the page, because /owner/repo/issues/1 is a link people can share.
    """
    file = (PUBLIC / path).resolve()
    if path and file.is_relative_to(PUBLIC) and file.is_file():
        return FileResponse(file)
    return FileResponse(PUBLIC / "index.html")

# Git trail

Describe a bug, find the code behind it.

Git trail helps people fix issues in codebases they have never seen. It is an early-stage project: today it is a command-line search for Python repos, with a benchmark behind it. A website, an AI agent and an MCP server are planned, not built. It runs on your own machine with free, open-source models.

```console
$ python -m gittrail https://github.com/pallets/flask \
    "The session cookie is not refreshed on each request, so my login keeps expiring" --top 2
 1. SecureCookieSessionInterface.save_session  (method)
    src/flask/sessions.py:337-385
    calls: JSONProvider.dumps, DefaultJSONProvider.dumps, ... and 9 more
    called by: Flask.process_response, FlaskClient.session_transaction
 2. SessionInterface.should_set_cookie  (method)
    src/flask/sessions.py:233-247
    called by: SecureCookieSessionInterface.save_session
```

## How well does it work?

On **300 real GitHub issues** from 12 projects including Django, SymPy and scikit-learn ([SWE-bench Lite](https://www.swebench.com/lite)):

| Search | Right file 1st | Right file in top 5 | Right function in top 5 |
|---|---|---|---|
| Keyword | 48.3% | 74.3% | 44.8% |
| Keyword + call graph | 48.3% | 75.0% | 46.2% |
| Keyword, re-ordered by meaning only | 54.0% | 84.3% | 53.1% |
| Keyword + meaning | 57.7% | 84.0% | 58.3% |
| **Keyword + meaning + call graph** (default) | **59.3%** | **84.0%** | **58.3%** |

The median project snapshot has about 9,200 functions, methods and classes.

- **Searching by meaning helps a lot.** Added to keyword search, it puts the right function in the top 5 on 44 more issues and loses it on 5 (+13.4 points, 95% interval +9.0 to +17.9).
- **The call graph does not clearly help ranking.** Its gains here are within noise. It is still used to show how a result connects to the rest of the code.
- **What limits it now:** for 60 of 290 issues, the right function never makes the first 100 keyword results, so nothing later can recover it.

Full results: [real issues](results/swebench_lite.md), [727 changes mined from git history](results/scores.md), [why keyword search misses](results/diagnosis.md).

### How it was measured

Settings were chosen only on changes mined from Click and Jinja, neither of which is in SWE-bench Lite. They were then frozen and scored once on the real issues. The search sees the code as it was before the fix. Function scores cover the 290 issues whose fix changed an existing function or class, and count a hit if any changed function is found.

### Limits

- SWE-bench Lite only has fixes that touch a single file, so it is easier than an average issue. All projects are Python.
- Tests, docs and examples are not searched.
- The embedding model was trained on public code, which may include these projects.
- Python picks some call targets only at runtime, so the call graph has gaps and some wrong links.

## How it works

1. `indexer.py` parses Python with tree-sitter into functions, methods and classes, and links who calls whom, with a confidence for each link.
2. `search.py` finds the 100 best keyword matches (BM25, with names like `parseHttpHeader` split into words).
3. `embed.py` compares them to the issue by meaning, using [CodeRankEmbed](https://huggingface.co/nomic-ai/CodeRankEmbed) on the CPU. Vectors are cached by content, so unchanged code is never processed twice.
4. The scores are combined, with a small boost for code connected to the best matches.

## Run it

Needs Python 3.10 or newer and git. The first run downloads a model of about 550 MB.

```bash
pip install -r requirements.txt
python -m gittrail REPO_LINK_OR_FOLDER "what the issue says"
python -m gittrail REPO_LINK_OR_FOLDER "what the issue says" --fast   # no model
pytest
```

<details><summary>Reproduce the benchmarks</summary>

```bash
mkdir -p ../data
for r in flask werkzeug jinja click; do git clone https://github.com/pallets/$r ../data/$r; done
python eval/embed_all.py ../data      # about 20 minutes on 2 CPU cores
python eval/run.py ../data

# Real issues: download the SWE-bench Lite test parquet file from Hugging Face and
# clone its 12 projects into ../swe, then (about an hour on 2 CPU cores):
python eval/swebench.py prepare lite.parquet ../swe
python eval/swebench.py embed
python eval/swebench.py score
```
</details>

## Next

- [x] Python indexer and call graph
- [x] Keyword search, search by meaning, benchmark on real issues
- [x] Command-line tool
- [ ] Get more right answers into the first 100 results
- [ ] Take an issue link instead of pasted text
- [ ] Website, MCP server, AI agent, TypeScript

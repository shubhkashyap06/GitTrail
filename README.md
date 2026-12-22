# Git trail

Paste an issue, find the code behind it.

Git trail helps people fix bugs in codebases they have never seen. Give it a GitHub or GitLab issue and it reads the repo, ranks the functions most likely behind the problem, and draws how they call each other. It works on Python projects and uses only free, open-source models. It finds code; it doesn't write the fix.

## Use it

**As a website, on your computer** (Python 3.12 or newer):

```bash
pip install -r requirements-dev.txt
uvicorn app:app
```

Then open http://localhost:8000. Results have links you can share: put `/owner/repo/issues/123` after the site's address.

**In a terminal:**

```console
$ python -m gittrail https://github.com/pallets/flask \
    "my login keeps expiring because the session cookie is not refreshed" --top 1
 1. SecureCookieSessionInterface.save_session  (method)
    src/flask/sessions.py:337-385
```

You can also give it an issue link on its own, or a folder. Add `--fast` to skip the model. The first run downloads the model (139 MB).

**Inside an AI coding assistant**, so it reads the right functions and not whole files. Set it up once:

```bash
git clone https://github.com/shubhkashyap06/GitTrail
cd GitTrail
python -m venv .venv
.venv/bin/pip install -r requirements-mcp.txt        # Windows: .venv\Scripts\pip
```

Then, in the Python project you want to work on, with the full path to where you cloned it:

```bash
claude mcp add gittrail -- /path/to/GitTrail/.venv/bin/python /path/to/GitTrail/mcp_server.py
```

Cursor and other MCP clients take the same command and argument in their settings. It adds three read-only tools: `find_code` ranks functions for an issue, `read_code` shows one function, and `connections` lists what calls it and what it calls. It only reads Python files inside the folder it is started in, plus public repos you name by link.

## How well does it work?

On **300 real GitHub issues** from 12 projects including Django, SymPy and scikit-learn ([SWE-bench Lite](https://www.swebench.com/lite)):

| Search | Right file 1st | Right file in top 5 | Right function in top 5 |
|---|---|---|---|
| Keyword | 48.3% | 74.3% | 44.8% |
| Keyword + call graph | 48.3% | 75.0% | 46.2% |
| Keyword, re-ordered by meaning only | 54.0% | 84.3% | 51.7% |
| Keyword + meaning | 58.7% | 84.0% | 58.3% |
| **Keyword + meaning + call graph** (what the site uses) | **59.0%** | **83.7%** | **58.3%** |

- **Searching by meaning helps a lot.** Added to keyword search, it puts the right function in the top 5 on 44 more issues and loses it on 5 (+13.4 points, 95% interval +9.0 to +17.9).
- **The call graph does not clearly help ranking.** Its gains are within noise. It earns its place by showing how a result connects to the rest of the code.
- **The model is a quarter of its original size and just as accurate here.** The 8-bit version scores 58.3% on functions, the same as the full one.
- **What limits it now:** for 60 of 290 issues, the right function never makes the first 100 keyword results, so nothing later can recover it.

Full results: [real issues](results/swebench_lite.md), [727 changes mined from git history](results/scores.md) (measured with the full-size model), [why keyword search misses](results/diagnosis.md).

### What an assistant has to read

Median over the same 300 issues, in estimated tokens (characters / 4):

| | Tokens |
|---|---|
| Whole files holding the top 5 results | 23,900 |
| `find_code`, then `read_code` on the top 5 | 2,400 |
| `find_code`, then `read_code` on the top 3 | 1,500 |

This is the size of the answers, **not a measured saving**. Assistants already read parts of files, and they have to keep looking when the right function isn't found. Measuring real savings needs an agent fixing the same bugs with and without these tools, which hasn't been done yet. [Details](results/tokens.md).

### How it was measured

Settings were chosen only on changes mined from Click and Jinja, neither of which is in SWE-bench Lite, and then frozen. The issues were scored twice, once for each size of the model, with the same settings. The search sees the code as it was before the fix. Function scores cover the 290 issues whose fix changed an existing function or class, and count a hit if any changed function is found.

### Limits

- SWE-bench Lite only has fixes that touch a single file, so it is easier than an average issue. All projects are Python.
- Tests, docs and examples are not searched.
- The embedding model was trained on public code, which may include these projects.
- Python picks some call targets only at runtime, so the call graph has gaps and some wrong links. The map draws uncertain links as dashed lines.
- For an open issue the site searches the newest code, not the version the issue was written about.

## How it works

1. `source.py` downloads the repo as an archive and keeps only its Python files, in memory.
2. `indexer.py` parses them with tree-sitter into functions, methods and classes, and links who calls whom, with a confidence for each link.
3. `search.py` finds the 100 best keyword matches (BM25, with names like `parseHttpHeader` split into words).
4. `embed.py` compares them to the issue by meaning, using [CodeRankEmbed](https://huggingface.co/nomic-ai/CodeRankEmbed) on the CPU.
5. `find.py` combines the scores, gives a small boost to code connected to the best matches, and picks what the map can show. The map starts at the issue, groups functions by file, and describes each one with the first sentence of its docstring. No AI writes or guesses any of it.
6. `web.py` streams progress and the result to the page in `public/`, which is plain JavaScript with no build step.

The visitor's browser reads the issue itself, so GitHub's limit of 60 requests an hour applies per visitor and no API token is needed.

## Put it online for free

The repo is set up for Vercel's free Hobby plan. Import it at [vercel.com/new](https://vercel.com/new) and press Deploy; the settings are in `vercel.json`. The model is downloaded during the build and shipped with the function, about 310 MB in total against a limit of 500 MB.

On one CPU, a first search of a 7,000-function repo took 50 seconds and used about 420 MB of memory. Repeating it is almost instant while the server still has the repo in memory. The free plan includes 4 hours of CPU time a month, which is roughly 290 searches of that size. Each visitor can do 30 an hour; set `GITTRAIL_SEARCHES_PER_HOUR` to change that.

## Develop

```bash
pytest
```

<details><summary>Reproduce the benchmark</summary>

Download the SWE-bench Lite test parquet file from Hugging Face and clone its 12 projects into `../swe`. Embedding takes about 90 minutes on one CPU core.

```bash
python eval/swebench.py prepare lite.parquet ../swe
python eval/swebench.py embed
python eval/swebench.py score
python eval/build_examples.py lite.parquet ../swe   # the solved bugs on the front page
python eval/tokens.py lite.parquet ../swe
```

For the changes mined from git history:

```bash
mkdir -p ../data
for r in flask werkzeug jinja click; do git clone https://github.com/pallets/$r ../data/$r; done
python eval/embed_all.py ../data
python eval/run.py ../data
```
</details>

## Next

- [x] Search by keyword and meaning, tested on real issues
- [x] Website with a call map, GitHub and GitLab issue links
- [ ] Get more right answers into the first 100 results
- [x] MCP server, so coding assistants can use the search
- [ ] Measure an agent's real token use and fix rate with and without it
- [ ] An AI agent that checks the results, kept only if it beats the scores above
- [ ] TypeScript

## Licences

Git trail is MIT licensed. The site ships [Overpass](public/fonts/OFL.txt) (SIL Open Font License) and [elkjs](public/vendor/elk-LICENSE.txt) (EPL 2.0). The model is CodeRankEmbed by Nomic AI (MIT), in an [8-bit ONNX version](https://huggingface.co/mrsladoje/CodeRankEmbed-onnx-int8).

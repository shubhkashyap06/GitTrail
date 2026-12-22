import { CallMap } from "./map.js";

const $ = (id) => document.getElementById(id);
const demo = document.documentElement.dataset.mode === "preview"; // saved examples only, no server
const saved = demo ? "examples/" : "/examples/";
const narrow = matchMedia("(max-width: 960px)");
let map, data, picked, running;

function make(tag, props = {}, ...kids) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
}

/* ---------- links ---------- */

// "https://github.com/o/r/issues/5" -> {host, repo, number}. The server checks links again.
function readLink(text) {
  let u;
  try { u = new URL(/^https?:\/\//.test(text.trim()) ? text.trim() : `https://${text.trim()}`); } catch { return null; }
  const host = u.hostname.replace(/^www\./, ""), path = u.pathname.replace(/\/+$/, "");
  const m = host === "github.com" ? path.match(/^\/([\w.-]+\/[\w.-]+?)(?:\.git)?(?:\/(?:issues|pull)\/(\d+))?(?:\/.*)?$/)
    : host === "gitlab.com" ? path.match(/^\/((?:\w[\w.-]*\/)+\w[\w.-]*?)(?:\.git)?(?:\/-\/(?:issues|work_items)\/(\d+))?(?:\/-\/.*)?$/) : null;
  return m && { host, repo: m[1], number: m[2] };
}

const repoUrl = (l) => `https://${l.host}/${l.repo}`;
const pagePath = (l) => (l.host === "gitlab.com" ? `/gitlab/${l.repo}/-/issues/${l.number}` : `/${l.repo}/issues/${l.number}`);

async function readIssue(l) {
  // The visitor's browser asks, so the limit is per visitor and not shared by the whole site.
  const url = l.host === "github.com" ? `https://api.github.com/repos/${l.repo}/issues/${l.number}`
    : `https://gitlab.com/api/v4/projects/${encodeURIComponent(l.repo)}/issues/${l.number}`;
  let r;
  try { r = await fetch(url, { signal: AbortSignal.timeout(20000) }); } catch { throw new Error("Couldn't reach the issue. Check your connection and try again."); }
  if (r.status === 404 || r.status === 410) throw new Error("That issue doesn't exist, or its repo is private.");
  if (r.status === 403 || r.status === 429) throw new Error("GitHub is limiting how many issues you can open from here. Wait an hour, or use the repo link and paste the issue's text.");
  if (!r.ok) throw new Error(`Couldn't read the issue (error ${r.status}). Use the repo link and paste the issue's text.`);
  const d = await r.json();
  return { title: d.title, body: d.body || d.description || "" };
}

/* ---------- pages ---------- */

function show(page) {
  $("home").hidden = page !== "home";
  $("result").hidden = page !== "result";
  scrollTo(0, 0);
}

function go(path, push = true) {
  running?.abort();
  if (demo && push) { location.hash = path.split("/example/")[1] || ""; return; }
  if (push) history.pushState(null, "", path);
  route(path);
}

const here = () => (demo ? (location.hash.length > 1 ? `/example/${location.hash.slice(1)}` : "/") : location.pathname);

async function route(path) {
  const ex = path.match(/^\/example\/([\w-]+)$/);
  if (ex) return showExample(ex[1]);
  if (path !== "/") {
    const l = readLink(path.startsWith("/gitlab/") ? `gitlab.com/${path.slice(8)}` : `github.com${path}`);
    if (l?.number) return search(l);
    showHome();
    if (l) { $("link").value = repoUrl(l); askForText(); $("text").focus(); }
    return;
  }
  showHome();
}

const PLACE = ["", "1st", "2nd", "3rd"];
const place = (n) => PLACE[n] || `${n}th`;

async function examples() {
  examples.index ??= fetch(`${saved}index.json`).then((r) => r.json());
  return examples.index;
}

async function example(id) {
  return (await fetch(`${saved}${id}.json`)).json();
}

async function showHome() {
  document.title = "Git trail: find the code behind an issue";
  show("home");
  const index = await examples();
  if (!$("examples").children.length) {
    for (const e of index.examples) {
      const a = make("a", { href: `/example/${e.id}` },
        make("span", {}, make("b", { textContent: e.title }), make("small", { textContent: `${e.repo}, ${e.symbols.toLocaleString("en")} functions, methods and classes` })),
        make("span", { className: `way${e.rank ? "" : " missed"}`, textContent: e.rank ? `Right function ranked ${place(e.rank)}` : "Missed: not in the first 10" }));
      a.dataset.go = `/example/${e.id}`;
      $("examples").append(make("li", {}, a));
    }
    $("accuracy").replaceChildren(
      `On ${index.accuracy.issues} real GitHub issues from 12 Python projects, the right file was in the first five results ${index.accuracy.file5}% of the time. ${index.accuracy.functions} of those fixes changed an existing function or class, and it was in the first five ${index.accuracy.func5}% of the time. `,
      make("a", { href: "https://github.com/shubhkashyap06/GitTrail/blob/main/results/swebench_lite.md", textContent: "See the full results" }));
    const lead = index.examples[0], d = await example(lead.id);
    const m = new CallMap($("preview-map"), () => go(`/example/${lead.id}`));
    m.draw(d, null, { matches: 3, around: 2 }).then(() => m.pick(d.hits[0], false));
    $("preview-caption").textContent = `“${lead.title}” in ${lead.repo}. Numbers show the ranking.`;
  }
}

async function showExample(id) {
  let d;
  try { d = await example(id); } catch { return go("/"); }
  heading(d.title, d.issue);
  $("where").replaceChildren(
    make("a", { href: d.repo, textContent: d.repo.replace("https://", "") }), `, just before the fix. `,
    make("a", { href: d.fix, textContent: "See the real fix" }));
  finish(d);
}

function heading(title, issue) {
  document.title = `${title} | Git trail`;
  show("result");
  $("title").textContent = title;
  $("issue-text").textContent = issue;
  $("said").hidden = !issue;
  $("said").open = false;
  for (const i of ["found", "failed", "steps", "note"]) $(i).hidden = true;
}

function fail(message) {
  $("steps").hidden = true;
  $("failed").hidden = false;
  $("failed-text").textContent = message;
}

/* ---------- searching ---------- */

const STEPS = { issue: "Reading the issue", wait: "Waiting for another search to finish", download: "Downloading the code", read: "Mapping every function", compare: "Comparing the best matches with the issue" };

function step(name, info = {}) {
  const ol = $("steps");
  ol.hidden = false;
  let li = ol.querySelector(`[data-step=${name}]`);
  if (!li) {
    ol.querySelector(".now")?.classList.remove("now");
    li = make("li", { className: "now" }, STEPS[name], make("small"));
    li.dataset.step = name;
    ol.append(li);
  }
  if (info.files) li.querySelector("small").textContent = `${info.files.toLocaleString("en")} Python files`;
  if (info.of) {
    const bar = li.querySelector("progress") || li.appendChild(make("progress"));
    bar.max = info.of;
    bar.value = info.done;
    li.querySelector("small").textContent = `${info.done} of ${info.of}`;
  }
}

async function search(link, text) {
  running = new AbortController();
  const { signal } = running;
  $("steps").replaceChildren();
  heading(text ? text.split("\n")[0].slice(0, 140) : `Issue ${link.number}`, text || "");
  $("where").replaceChildren(make("a", { href: repoUrl(link) + (link.number ? `${link.host === "gitlab.com" ? "/-" : ""}/issues/${link.number}` : ""), textContent: `${link.host}/${link.repo}${link.number ? ` #${link.number}` : ""}` }));
  try {
    if (!text) {
      step("issue");
      const issue = await readIssue(link);
      if (signal.aborted) return;
      text = `${issue.title}\n\n${issue.body}`.trim().slice(0, 20000);
      $("title").textContent = issue.title;
      document.title = `${issue.title} | Git trail`;
      $("issue-text").textContent = issue.body;
      $("said").hidden = !issue.body;
    }
    const r = await fetch("/api/search", { method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ repo: repoUrl(link), issue: text }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "The search couldn't start. Try again in a minute.");
    const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
    let rest = "", result;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      const lines = (rest + value).split("\n");
      rest = lines.pop();
      for (const line of lines) {
        const m = JSON.parse(line);
        if (m.step === "error") throw new Error(m.error);
        if (m.step === "done") result = m.result;
        else step(m.step, m);
      }
    }
    if (!result) throw new Error("The search stopped before it finished. Very large repos can run out of time.");
    if (!result.hits.length) throw new Error("Nothing in this repo matched. Add an error message or a function name to the description.");
    $("steps").hidden = true;
    finish(result);
  } catch (e) {
    if (!signal.aborted) fail(e.message);
  }
}

/* ---------- results ---------- */

function finish(d) {
  data = d;
  $("found").hidden = false;
  $("note").hidden = !d.note;
  $("note").textContent = d.note || "";
  $("hits").replaceChildren(...d.hits.map((i, n) => {
    const s = d.nodes[i];
    const text = make("span", {}, make("b", { textContent: s.name }), make("small", { textContent: `${s.path}, line ${s.start}` }));
    if (s.words.length) text.append(make("small", { textContent: `Matches ${s.words.join(", ")}` }));
    if (d.fixed?.includes(i)) text.append(make("span", { className: "flag", textContent: "The real fix changed this" }));
    const b = make("button", { type: "button", className: "hit" }, make("span", { className: "n", textContent: n + 1 }), text);
    b.addEventListener("click", () => pick(i));
    const li = make("li", {}, b);
    li.dataset.id = i;
    return li;
  }));
  map ??= new CallMap($("map"), pick);
  map.shrink = true;
  map.onZoom = (z) => { $("level").textContent = `${Math.round(z * 100)}%`; };
  pick(d.hits[0], false, map.draw(d, null, narrow.matches ? { matches: 3, around: 3 } : {}));
}

function links(title, ids, total) {
  if (!total) return "";
  const p = make("p", { className: "links" }, `${title} `);
  ids.forEach((i, n) => {
    const b = make("button", { type: "button", textContent: data.nodes[i].name });
    b.addEventListener("click", () => pick(i));
    p.append(n ? ", " : "", b);
  });
  const more = total - ids.length;
  if (more > 0) p.append(ids.length ? ` and ${more} more` : `${more} function${more > 1 ? "s" : ""} not on this map`);
  return p;
}

function codeLines(s) {
  const words = s.words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const find = words.length ? new RegExp(`(?<![a-z0-9])(${words.join("|")})(?![a-z0-9])`, "gi") : null;
  const code = make("code");
  s.code.split("\n").forEach((line, n) => {
    const row = make("span");
    row.dataset.n = s.start + n;
    if (find) line.split(find).forEach((part, k) => row.append(k % 2 ? make("mark", { textContent: part }) : part));
    else row.append(line);
    if (!line) row.append(" ");
    code.append(row);
  });
  return make("pre", { tabIndex: 0 }, code);
}

async function pick(id, scroll = true, ready) {
  picked = id;
  const s = data.nodes[id], panel = $("code");
  document.querySelectorAll("#hits > li").forEach((li) => li.firstChild.setAttribute("aria-pressed", li.dataset.id === id));
  const from = data.edges.filter((e) => e.to === id).map((e) => e.from), to = data.edges.filter((e) => e.from === id).map((e) => e.to);
  const at = `${s.path}, lines ${s.start} to ${s.end}`;
  const blob = data.commit && `${data.repo}${data.repo.includes("gitlab.com") ? "/-" : ""}/blob/${data.commit}/${s.path.split("/").map(encodeURIComponent).join("/")}#L${s.start}-${data.repo.includes("gitlab.com") ? "" : "L"}${s.end}`;
  const path = make("p", { className: "path open" }, blob ? make("a", { href: blob, textContent: at, target: "_blank", rel: "noopener" }) : at);
  panel.replaceChildren(make("h3", { textContent: s.name }), path, links("Called by", from, s.called_by), links("Calls", to, s.calls), codeLines(s));
  if (s.cut) panel.append(make("p", { className: "path open", textContent: `${s.cut} more lines not shown.` }));
  dock();
  await ready;
  if (picked === id && data.nodes[id] === s) map.pick(id, scroll);
  if (scroll && narrow.matches) panel.parentElement.scrollIntoView({ block: "nearest" });
}

// On a phone the code opens under the result you tapped. On a wide screen it sits beside the list.
function dock() {
  const li = narrow.matches && [...document.querySelectorAll("#hits > li")].find((x) => x.dataset.id === picked);
  (li || $("found")).append($("code"));
}

/* ---------- form and navigation ---------- */

function askForText() {
  const l = readLink($("link").value);
  $("more").hidden = !l || Boolean(l.number);
  return l;
}

$("link").addEventListener("input", () => { $("problem").textContent = ""; askForText(); });
$("form").addEventListener("submit", (e) => {
  e.preventDefault();
  const l = askForText(), text = $("text").value.trim();
  if (!l) { $("problem").textContent = "Enter a GitHub or GitLab link, like https://github.com/owner/repo/issues/123."; $("link").focus(); return; }
  if (demo) { $("problem").textContent = "This preview only has the saved examples below. Live search works once the site is deployed."; return; }
  if (l.number) return go(pagePath(l));
  if (text.length < 10) { $("problem").textContent = "Describe the problem in a sentence or two."; $("text").focus(); return; }
  running?.abort();
  search(l, text);
  history.pushState(null, "", l.host === "gitlab.com" ? `/gitlab/${l.repo}` : `/${l.repo}`);
});
document.addEventListener("click", (e) => {
  const a = e.target.closest("[data-go]");
  if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) { e.preventDefault(); go(a.dataset.go); }
});
$("in").addEventListener("click", () => map.scale(map.zoom * 1.25));
$("out").addEventListener("click", () => map.scale(map.zoom / 1.25));
$("fit").addEventListener("click", () => map.fit());
$("full").addEventListener("click", () => (document.fullscreenElement ? document.exitFullscreen() : $("mapped").requestFullscreen()).catch(() => {}));
$("full").hidden = !document.fullscreenEnabled;
document.addEventListener("fullscreenchange", () => { $("full").textContent = document.fullscreenElement ? "Exit full screen" : "Full screen"; map?.fit(); });
narrow.addEventListener("change", () => { if (data && picked) dock(); });
addEventListener(demo ? "hashchange" : "popstate", () => go(here(), false));
route(here());

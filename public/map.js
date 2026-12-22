// Draws the map: from the issue, to the functions it points at, to the code around them.
// Functions sit inside their file. Layout by ELK, drawing by hand as SVG.
const NS = "http://www.w3.org/2000/svg";
const MATCHES = 6; // how many results the map starts with
const AROUND = 6; // and how many connected functions around them
const READABLE = 0.62; // never start smaller than this, even if the map doesn't fit
const WIDE = 212; // widest text on a card
const FONT = { name: '600 14px "Overpass Mono"', owner: '400 11.5px "Overpass Mono"', about: "400 13px Overpass", file: '500 12px "Overpass Mono"', link: "600 12.5px Overpass" };

const pen = document.createElement("canvas").getContext("2d");
const width = (text, font) => { pen.font = font; return pen.measureText(text).width; };
const elk = new ELK();

function el(name, attrs = {}, text) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

function clip(text, font, max) {
  if (width(text, font) <= max) return text;
  while (text && width(`${text}…`, font) > max) text = text.slice(0, -1);
  return `${text.trimEnd()}…`;
}

function wrap(text, font, max, rows) {
  const out = [];
  let line = "";
  for (const word of text.split(" ").filter(Boolean)) {
    const next = line ? `${line} ${word}` : word;
    if (!line || width(next, font) <= max) { line = next; continue; }
    out.push(line);
    line = word;
    if (out.length === rows) break;
  }
  if (out.length < rows && line) out.push(line);
  else if (out.length === rows && line) out[rows - 1] = `${out[rows - 1]} ${line}`;
  return out.map((l) => clip(l, font, max));
}

// Right-angled route with softened corners.
function road(points, r = 8) {
  let d = `M${points[0].x} ${points[0].y}`;
  for (let i = 1; i < points.length - 1; i++) {
    const [a, b, c] = [points[i - 1], points[i], points[i + 1]];
    const near = (p) => {
      const len = Math.hypot(p.x - b.x, p.y - b.y) || 1, k = Math.min(r, len / 2) / len;
      return `${b.x + (p.x - b.x) * k} ${b.y + (p.y - b.y) * k}`;
    };
    d += `L${near(a)}Q${b.x} ${b.y} ${near(c)}`;
  }
  const end = points.at(-1);
  return `${d}L${end.x} ${end.y}`;
}

export class CallMap {
  constructor(box, onPick) {
    this.box = box;
    this.onPick = onPick;
    this.zoom = 1;
    this.turn = 0;
    this.shrink = false;
    this.drag();
  }

  // The first results, the picked one, and the functions that tie them together.
  choose(data, picked) {
    const hits = data.hits.slice(0, this.matches);
    if (picked && !hits.includes(picked)) hits.push(picked);
    const pull = new Map();
    for (const e of data.edges) {
      for (const [me, other] of [[e.from, e.to], [e.to, e.from]]) {
        const n = hits.indexOf(me);
        if (n >= 0 && !hits.includes(other)) pull.set(other, (pull.get(other) || 0) + (e.sure ? 1 : 0.5) / (me === picked ? 1 : n + 2));
      }
    }
    return [...hits, ...[...pull].sort((a, b) => b[1] - a[1]).slice(0, this.around).map(([i]) => i)];
  }

  async draw(data, picked, { matches = MATCHES, around = AROUND } = {}) {
    const turn = ++this.turn;
    Object.assign(this, { data, matches, around });
    await Promise.all(Object.values(FONT).map((f) => document.fonts.load(f))).catch(() => {});
    const ids = this.choose(data, picked), inside = new Set(ids);
    const rank = new Map(data.hits.map((i, n) => [i, n + 1]));
    this.cards = Object.fromEntries(ids.map((i) => [i, this.measure(data.nodes[i], rank.get(i), data.fixed?.includes(i))]));

    // The issue leads to every result that no other result on the map already leads to.
    const calls = data.edges.filter((e) => inside.has(e.from) && inside.has(e.to) && e.from !== e.to);
    const led = new Set(calls.filter((e) => rank.has(e.from) && rank.has(e.to) && rank.get(e.from) < rank.get(e.to)).map((e) => e.to));
    const starts = ids.filter((i) => rank.has(i) && !led.has(i));
    this.edges = [
      ...starts.map((i) => ({ from: "issue", to: i, kind: "leads", label: this.reason(data.nodes[i].words) })),
      ...calls.map((e) => ({ ...e, kind: e.sure ? "sure" : "unsure" })),
    ];

    const files = [...new Set(ids.map((i) => data.nodes[i].path))];
    const plan = (row) => ({
      id: "root",
      layoutOptions: {
        "elk.algorithm": "layered", "elk.direction": "DOWN", "elk.edgeRouting": "ORTHOGONAL", "elk.hierarchyHandling": "INCLUDE_CHILDREN",
        "elk.padding": "[top=20,left=20,bottom=20,right=20]", "elk.spacing.nodeNode": "18", "elk.spacing.edgeNode": "14", "elk.spacing.edgeEdge": "10",
        "elk.layered.spacing.nodeNodeBetweenLayers": "34", "elk.layered.spacing.edgeNodeBetweenLayers": "14",
        "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX", "elk.layered.thoroughness": "12",
      },
      children: [
        { id: "issue", width: 132, height: 44, layoutOptions: { "elk.layered.layering.layerConstraint": "FIRST" } },
        ...files.map((f, n) => ({
          id: `file:${n}`,
          layoutOptions: { "elk.padding": "[top=36,left=14,bottom=14,right=14]", "elk.nodeSize.constraints": "MINIMUM_SIZE", "elk.nodeSize.minimum": `(${this.fileWidth(f) + 28},60)` },
          children: ids.filter((i) => data.nodes[i].path === f).map((i) => ({ id: i, width: this.cards[i].w, height: this.cards[i].h })),
        })),
      ],
      edges: [...this.stack(ids, files, row), ...this.edges.map((e, n) => ({
        id: `e${n}`, sources: [e.from], targets: [e.to],
        labels: e.label ? [{ text: e.label, width: width(e.label, FONT.link) + 8, height: 18, layoutOptions: { "elk.edgeLabels.inline": "true" } }] : [],
      }))],
    });
    // A function that calls many others makes one very wide row. Also try stacking rows of at most
    // 2 to 5 cards, and keep whichever layout can be shown largest.
    const limit = this.limit(), room = this.box.clientWidth;
    const size = (g) => Math.min(1, room / g.width, limit / g.height);
    let graph;
    for (const row of [0, 5, 4, 3, 2]) {
      const g = await elk.layout(plan(row)).catch(() => null);
      if (turn !== this.turn) return;
      if (g && (!graph || size(g) > size(graph) * 1.08)) graph = g;
    }
    if (turn !== this.turn) return; // a newer map was asked for meanwhile

    this.at = {};
    const groups = [];
    const place = (n, x, y) => {
      const p = { x: x + (n.x || 0), y: y + (n.y || 0), w: n.width, h: n.height };
      this.at[n.id] = p;
      if (n.id.startsWith("file:")) groups.push({ ...p, file: files[Number(n.id.slice(5))], tint: Number(n.id.slice(5)) % 5 });
      n.children?.forEach((c) => place(c, n.id === "root" ? 0 : p.x, n.id === "root" ? 0 : p.y));
    };
    place(graph, 0, 0);
    // ELK pads files to whole rows. Trim the empty space below the last card.
    for (const g of groups) {
      g.h = Math.max(...ids.filter((i) => data.nodes[i].path === g.file).map((i) => this.at[i].y + this.at[i].h)) + 14 - g.y;
    }
    this.size = { w: graph.width, h: graph.height };
    this.paint(data, ids, groups, graph.edges);
    this.fit(READABLE);
  }

  // Invisible links that push a file's end points (functions that call nothing here) into rows of `row`.
  stack(ids, files, row) {
    if (!row) return [];
    const callers = new Set(this.edges.map((e) => e.from)), out = [];
    for (const f of files) {
      const ends = ids.filter((i) => this.data.nodes[i].path === f && !callers.has(i));
      for (let n = row; n < ends.length; n++) out.push({ id: `row:${ends[n]}`, sources: [ends[n - row]], targets: [ends[n]] });
    }
    return out;
  }

  // Two of the matching words if they fit, else one.
  reason([a = "", b]) {
    const both = b ? `${a}, ${b}` : a;
    return width(both, FONT.link) <= 150 ? both : clip(a, FONT.link, 150);
  }

  fileWidth(path) { return Math.min(260, width(path, FONT.file)); }

  measure(s, rank, fixed) {
    const parts = s.name.split("."), name = clip(parts.pop(), FONT.name, WIDE), lead = rank ? 30 : 0;
    const owner = parts.length ? clip(parts.join("."), FONT.owner, WIDE) : "";
    const about = wrap(s.about || "", FONT.about, WIDE, 2);
    const w = Math.max(96, lead + Math.max(width(name, FONT.name), width(owner, FONT.owner)), ...about.map((l) => width(l, FONT.about)), fixed ? 124 : 0) + 24;
    const h = 14 + (owner ? 15 : 0) + 19 + (about.length ? 4 + about.length * 17 : 0) + (fixed ? 26 : 0) + 8;
    return { name, owner, about, lead, rank, fixed, w: Math.ceil(w), h: Math.ceil(h) };
  }

  paint(data, ids, groups, routes) {
    const svg = el("svg", { role: "group" }), defs = el("defs");
    for (const id of ["tip", "tip-leads", "tip-lit"]) {
      const m = el("marker", { id, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, markerUnits: "userSpaceOnUse", orient: "auto" });
      m.append(el("path", { d: "M0 0.5L10 5L0 9.5z", class: id }));
      defs.append(m);
    }
    const land = el("g"), roads = el("g"), signs = el("g"), places = el("g");
    for (const g of groups) {
      const name = this.shortPath(g.file, g.w - 28);
      land.append(el("rect", { class: `file tint${g.tint}`, x: g.x, y: g.y, width: g.w, height: g.h, rx: 6 }));
      // Names go above the lines, on a patch of the file's colour, so no line runs through them.
      signs.append(el("rect", { class: `patch tint${g.tint}`, x: g.x + 10, y: g.y + 9, width: width(name, FONT.file) + 8, height: 18 }),
        el("text", { class: "file-name", x: g.x + 14, y: g.y + 22 }, name));
    }
    const byId = Object.fromEntries(routes.map((r) => [r.id, r]));
    this.edges.forEach((e, n) => {
      const r = byId[`e${n}`], s = r.sections?.[0];
      if (!s) return;
      const c = r.container && this.at[r.container] && r.container !== "root" ? this.at[r.container] : { x: 0, y: 0 };
      const pts = [s.startPoint, ...(s.bendPoints || []), s.endPoint].map((p) => ({ x: p.x + c.x, y: p.y + c.y }));
      e.path = el("path", { d: road(pts), class: `edge ${e.kind}`, "marker-end": this.tip(e) });
      roads.append(e.path);
      const l = r.labels?.[0];
      if (l) {
        signs.append(el("rect", { class: "plate", x: l.x + c.x, y: l.y + c.y, width: l.width, height: l.height, rx: 3 }),
          el("text", { class: "link-name", x: l.x + c.x + l.width / 2, y: l.y + c.y + 13.5 }, l.text));
      }
    });
    const start = this.at.issue, from = el("g", { class: "issue", transform: `translate(${start.x} ${start.y})` });
    from.append(el("rect", { width: start.w, height: start.h, rx: 22 }), el("text", { x: start.w / 2, y: 28 }, "The issue"));
    places.append(from);
    this.nodes = {};
    for (const i of ids) this.nodes[i] = places.appendChild(this.card(i, data.nodes[i]));
    svg.append(defs, land, roads, signs, places);
    this.svg = svg;
    this.box.replaceChildren(svg);
  }

  card(id, s) {
    const c = this.cards[id], { x, y } = this.at[id];
    const g = el("g", { class: `node${c.rank ? " match" : ""}${c.rank === 1 ? " first" : ""}`, transform: `translate(${x} ${y})`, tabindex: 0, role: "button",
      "aria-label": `${s.name}${c.rank ? `, result ${c.rank}` : ""}${c.fixed ? ", changed by the real fix" : ""}${s.about ? `. ${s.about}` : ""}` });
    g.append(el("title", {}, `${s.name}\n${s.path}, line ${s.start}`), el("rect", { class: "box", width: c.w, height: c.h, rx: 5 }));
    let line = 14;
    if (c.owner) g.append(el("text", { class: "owner", x: 12 + c.lead, y: (line += 11) }, c.owner));
    g.append(el("text", { class: "name", x: 12 + c.lead, y: (line += c.owner ? 17 : 13) }, c.name));
    if (c.rank) g.append(el("circle", { class: "badge", cx: 23, cy: c.owner ? 27 : 22, r: 11 }), el("text", { class: "rank", x: 23, y: c.owner ? 31.5 : 26.5 }, c.rank));
    line += 5;
    for (const l of c.about) g.append(el("text", { class: "about", x: 12, y: (line += 17) }, l));
    if (c.fixed) g.append(el("rect", { class: "fix", x: 12, y: c.h - 29, width: 124, height: 20, rx: 3 }), el("text", { class: "fix-name", x: 74, y: c.h - 14.5 }, "Real fix was here"));
    g.addEventListener("click", () => { if (!this.moved) this.onPick(id); });
    g.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); this.onPick(id); }
    });
    return g;
  }

  tip(e, lit) { return `url(#tip${lit ? "-lit" : e.kind === "leads" ? "-leads" : ""})`; }

  // Keep the end of a long path: the file name matters most.
  shortPath(path, max) {
    let parts = path.split("/");
    while (parts.length > 1 && width(`…/${parts.join("/")}`, FONT.file) > max) parts = parts.slice(1);
    const text = parts.join("/");
    return clip(text === path ? path : `…/${text}`, FONT.file, max);
  }

  /* ---------- moving around ---------- */

  // The tallest the box may be. It shrinks to its map, except in the hero and full screen.
  limit() {
    this.box.style.height = "";
    return this.box.clientHeight;
  }

  fit(least = 0) {
    const free = this.shrink && !document.fullscreenElement, most = this.limit();
    if (free) {
      const z = Math.max(least, Math.min(1, (this.box.clientWidth - 2) / this.size.w, most / this.size.h));
      this.box.style.height = `${Math.max(300, Math.min(most, Math.ceil(this.size.h * z) + 20))}px`;
    }
    const { clientWidth: w, clientHeight: h } = this.box;
    this.whole = Math.min(1, (w - 2) / this.size.w, (h - 2) / this.size.h);
    this.scale(Math.max(least, this.whole), null);
  }

  // Zoom, keeping one point of the box still. Without a point, start at the top middle.
  scale(z, still = [this.box.clientWidth / 2, this.box.clientHeight / 2]) {
    const b = this.box, old = this.zoom, shift = this.shift || { x: 0, y: 0 };
    const spot = still && [(b.scrollLeft + still[0]) / old - shift.x, (b.scrollTop + still[1]) / old - shift.y];
    this.zoom = Math.min(2, Math.max(0.15, z));
    const w = Math.max(this.size.w, b.clientWidth / this.zoom), h = Math.max(this.size.h, b.clientHeight / this.zoom);
    this.shift = { x: (w - this.size.w) / 2, y: Math.min(24, (h - this.size.h) / 2) };
    this.svg.setAttribute("viewBox", `${-this.shift.x} ${-this.shift.y} ${w} ${h}`);
    this.svg.setAttribute("width", Math.floor(w * this.zoom));
    this.svg.setAttribute("height", Math.floor(h * this.zoom));
    if (spot) b.scrollTo((spot[0] + this.shift.x) * this.zoom - still[0], (spot[1] + this.shift.y) * this.zoom - still[1]);
    else b.scrollTo((w * this.zoom - b.clientWidth) / 2, 0);
    this.onZoom?.(this.zoom);
  }

  // Drag with a mouse; fingers scroll the box natively. Ctrl or Cmd + scroll zooms.
  drag() {
    const b = this.box;
    let from;
    b.addEventListener("pointerdown", (e) => {
      this.moved = false;
      if (e.pointerType === "mouse" && e.button === 0) from = { x: e.clientX, y: e.clientY, l: b.scrollLeft, t: b.scrollTop };
    });
    addEventListener("pointermove", (e) => {
      if (!from) return;
      if (Math.hypot(e.clientX - from.x, e.clientY - from.y) > 4) { this.moved = true; b.classList.add("moving"); }
      if (this.moved) b.scrollTo(from.l - e.clientX + from.x, from.t - e.clientY + from.y);
    });
    addEventListener("pointerup", () => { from = null; b.classList.remove("moving"); });
    b.addEventListener("wheel", (e) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const r = b.getBoundingClientRect();
      this.scale(this.zoom * Math.exp(-e.deltaY / 300), [e.clientX - r.left, e.clientY - r.top]);
    }, { passive: false });
  }

  async pick(id, follow = true) {
    if (!this.nodes?.[id]) await this.draw(this.data, id, this);
    if (!this.nodes?.[id]) return;
    for (const [i, n] of Object.entries(this.nodes)) n.classList.toggle("lit", i === id);
    for (const e of this.edges) {
      const lit = e.from === id || e.to === id;
      e.path?.classList.toggle("lit", lit);
      e.path?.setAttribute("marker-end", this.tip(e, lit));
      if (lit) e.path?.parentNode.append(e.path);
    }
    const p = this.at[id], b = this.box;
    if (follow || this.zoom > this.whole + 0.01) b.scrollTo({ left: (p.x + p.w / 2 + this.shift.x) * this.zoom - b.clientWidth / 2, top: (p.y + p.h / 2 + this.shift.y) * this.zoom - b.clientHeight / 2,
      behavior: !follow || matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }
}

// Draws the call map: who calls whom, left to right. Layout by dagre, drawing by hand as SVG.
const NS = "http://www.w3.org/2000/svg";
const CHAR = 7.85, SMALL = 6.65;

function el(name, attrs = {}, text) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

const short = (s, n) => (s.length <= n ? s : s.slice(0, n - 1) + "…");

function curve(points) {
  let d = `M${points[0].x} ${points[0].y}`;
  for (let i = 1; i < points.length - 1; i++) {
    const p = points[i], q = points[i + 1], last = i === points.length - 2;
    d += `Q${p.x} ${p.y} ${last ? q.x : (p.x + q.x) / 2} ${last ? q.y : (p.y + q.y) / 2}`;
  }
  return d;
}

export class CallMap {
  constructor(box, onPick) {
    this.box = box;
    this.onPick = onPick;
    this.zoom = 1;
  }

  draw(data, { only } = {}) {
    const ids = Object.keys(data.nodes).filter((i) => !only || only.includes(i));
    const inside = new Set(ids);
    const g = new dagre.graphlib.Graph();
    g.setGraph({ rankdir: "LR", nodesep: 16, ranksep: 54, edgesep: 10, marginx: 28, marginy: 28 });
    g.setDefaultEdgeLabel(() => ({}));
    const rank = new Map(data.hits.map((i, n) => [i, n + 1]));
    const label = {};
    for (const i of ids) {
      const parts = data.nodes[i].name.split(".");
      const name = short(parts.pop(), 30), owner = short(parts.join("."), 34);
      const lead = rank.has(i) ? 26 : 0;
      label[i] = { name, owner, lead };
      g.setNode(i, { width: Math.max(name.length * CHAR, owner.length * SMALL) + 24 + lead, height: owner ? 46 : 34 });
    }
    this.edges = data.edges.filter((e) => inside.has(e.from) && inside.has(e.to));
    for (const e of this.edges) g.setEdge(e.from, e.to);
    dagre.layout(g);
    this.size = { w: g.graph().width, h: g.graph().height };
    this.at = Object.fromEntries(ids.map((i) => [i, g.node(i)]));

    const svg = el("svg", { viewBox: `0 0 ${this.size.w} ${this.size.h}`, role: "group" });
    const defs = el("defs");
    for (const [id, fill] of [["tip", "#5d7f72"], ["tip-lit", "#c2186b"]]) {
      const m = el("marker", { id, viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, markerUnits: "userSpaceOnUse", orient: "auto" });
      m.append(el("path", { d: "M0 0L10 5L0 10z", fill }));
      defs.append(m);
    }
    svg.append(defs, this.contours());
    const roads = el("g"), places = el("g");
    this.edges.forEach((e) => {
      const p = el("path", { d: curve(g.edge(e.from, e.to).points), class: `edge${e.sure ? "" : " unsure"}`, "marker-end": "url(#tip)" });
      e.path = p;
      roads.append(p);
    });
    this.nodes = {};
    for (const i of ids) {
      const { x, y, width: w, height: h } = this.at[i], l = label[i], fixed = data.fixed?.includes(i);
      const n = el("g", { class: `node${rank.has(i) ? " top" : ""}${fixed ? " fixed" : ""}`, transform: `translate(${x - w / 2} ${y - h / 2})`, tabindex: 0, role: "button",
        "aria-label": `${data.nodes[i].name}${rank.has(i) ? `, result ${rank.get(i)}` : ""}${fixed ? ", changed by the real fix" : ""}` });
      n.append(el("rect", { class: "box", width: w, height: h, rx: 3 }));
      if (fixed) n.append(el("rect", { class: "band", width: w, height: 6, y: h - 6 }));
      if (rank.has(i)) n.append(el("text", { x: 12, y: h / 2 + 5 }, rank.get(i)));
      if (l.owner) n.append(el("text", { x: 12 + l.lead, y: 17, class: "in" }, l.owner));
      n.append(el("text", { x: 12 + l.lead, y: l.owner ? 33 : 22 }, l.name));
      n.append(el("title", {}, data.nodes[i].name));
      n.addEventListener("click", () => this.onPick(i));
      n.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); this.onPick(i); }
      });
      this.nodes[i] = n;
      places.append(n);
    }
    svg.append(roads, places);
    this.svg = svg;
    this.box.replaceChildren(svg);
    this.fit();
  }

  // Contour lines, so the backdrop reads as a walking map. Decoration only.
  contours() {
    const g = el("g", { "aria-hidden": "true" }), { w, h } = this.size;
    for (const [cx, cy, n] of [[w * 0.12, h * 0.8, 16], [w * 0.95, h * 0.25, 18]]) {
      for (let k = 1; k <= n; k++) {
        const r = k * 34, pts = [];
        for (let a = 0; a < 14; a++) {
          const t = (a / 14) * 2 * Math.PI, q = r * (1 + 0.16 * Math.sin(3 * t + k / 3) + 0.08 * Math.cos(5 * t));
          pts.push([cx + 1.7 * q * Math.cos(t), cy + q * Math.sin(t)]);
        }
        let d = "";
        pts.forEach((p, j) => {
          const q = pts[(j + 1) % 14], m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], z = pts[(j + 13) % 14];
          d += j ? `Q${p[0]} ${p[1]} ${m[0]} ${m[1]}` : `M${(z[0] + p[0]) / 2} ${(z[1] + p[1]) / 2}Q${p[0]} ${p[1]} ${m[0]} ${m[1]}`;
        });
        g.append(el("path", { d: d + "Z", class: "contour" }));
      }
    }
    return g;
  }

  fit(least = 0.72) {
    const { clientWidth: w, clientHeight: h } = this.box;
    this.scale(Math.min(1.15, Math.max(least, Math.min((w - 2) / this.size.w, (h - 2) / this.size.h))));
  }

  scale(z) {
    const b = this.box, mid = [(b.scrollLeft + b.clientWidth / 2) / this.zoom, (b.scrollTop + b.clientHeight / 2) / this.zoom];
    this.zoom = Math.min(2, Math.max(0.3, z));
    // The drawing always fills its box, so the backdrop has no visible edge.
    const w = Math.max(this.size.w, b.clientWidth / this.zoom), h = Math.max(this.size.h, b.clientHeight / this.zoom);
    this.shift = { x: (w - this.size.w) / 2, y: (h - this.size.h) / 2 };
    this.svg.setAttribute("viewBox", `${-this.shift.x} ${-this.shift.y} ${w} ${h}`);
    this.svg.setAttribute("width", w * this.zoom);
    this.svg.setAttribute("height", h * this.zoom);
    b.scrollTo(mid[0] * this.zoom - b.clientWidth / 2, mid[1] * this.zoom - b.clientHeight / 2);
  }

  pick(id) {
    for (const [i, n] of Object.entries(this.nodes)) n.classList.toggle("lit", i === id);
    for (const e of this.edges) {
      const lit = e.from === id || e.to === id;
      e.path.classList.toggle("lit", lit);
      e.path.setAttribute("marker-end", lit ? "url(#tip-lit)" : "url(#tip)");
      if (lit) e.path.parentNode.append(e.path);
    }
    const p = this.at[id], b = this.box;
    if (p) b.scrollTo({ left: (p.x + this.shift.x) * this.zoom - b.clientWidth / 2, top: (p.y + this.shift.y) * this.zoom - b.clientHeight / 2,
      behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }
}

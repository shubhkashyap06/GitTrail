"""Parse Python source into symbols (functions, methods, classes) and a call graph."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

import tree_sitter_python
from tree_sitter import Language, Node, Parser

_PARSER = Parser(Language(tree_sitter_python.language()))
# obj.method() with an unknown obj is ambiguous. Past this many candidates it is noise.
MAX_AMBIGUOUS = 3


@dataclass
class Symbol:
    id: str  # "path::Class.method"
    path: str
    name: str
    qualname: str
    kind: str  # function | method | class
    start: int  # 1-based, inclusive
    end: int
    text: str
    cls: str | None = None
    about: str = ""  # first sentence of the docstring
    bases: list[str] = field(default_factory=list)
    calls: list[tuple[str, str]] = field(default_factory=list)  # (how, name)


@dataclass
class Edge:
    src: str
    dst: str
    kind: str  # calls | overrides
    confidence: float


@dataclass
class Index:
    symbols: dict[str, Symbol]
    edges: list[Edge]

    def symbol_at(self, path: str, line: int) -> Symbol | None:
        """Smallest symbol covering a line."""
        hits = [s for s in self.symbols.values() if s.path == path and s.start <= line <= s.end]
        return min(hits, key=lambda s: s.end - s.start, default=None)


def _txt(n: Node | None) -> str:
    return n.text.decode("utf8", "replace") if n else ""


def _about(definition: Node) -> str:
    """The first sentence of a docstring, or nothing."""
    body = definition.child_by_field_name("body")
    first = body.named_children[0] if body and body.named_children else None
    if first and first.type == "expression_statement" and first.named_children:
        first = first.named_children[0]
    if not first or first.type != "string":
        return ""
    text = "".join(_txt(c) for c in first.children if c.type == "string_content")
    paragraph = " ".join(text.strip().split("\n\n")[0].split())
    # Sphinx markup: :class:`~a.b.Name` and :class:`Name <a.b.Name>` both read as Name.
    paragraph = re.sub(r"(?::[\w:]+:)?`~?([^`<]+?)(?:\s*<[^`]*>)?`+", lambda m: m[1].strip(".").split(".")[-1]
                       if m[0].startswith((":", "`~")) else m[1], paragraph).replace("`", "")
    return re.split(r"(?<=[a-z)'\"][.!?])\s(?=[A-Z])", paragraph)[0]


def _calls(node: Node) -> list[tuple[str, str]]:
    """Every call under a node: ("name", f), ("self", m), ("super", m) or ("attr", m)."""
    out, stack = [], [node]
    while stack:
        n = stack.pop()
        if n.type == "call":
            f = n.child_by_field_name("function")
            if f and f.type == "identifier":
                out.append(("name", _txt(f)))
            elif f and f.type == "attribute":
                obj = _txt(f.child_by_field_name("object"))
                how = "self" if obj in ("self", "cls") else "super" if obj.startswith("super(") else "attr"
                out.append((how, _txt(f.child_by_field_name("attribute"))))
        stack.extend(n.children)
    return out


def parse_file(path: str, source: bytes) -> tuple[list[Symbol], dict[str, str]]:
    """Return the file's symbols and its imports as {local name: original name}."""
    symbols: list[Symbol] = []
    imports: dict[str, str] = {}

    def add(outer: Node, d: Node, kind: str, cls: str | None) -> Symbol:
        name = _txt(d.child_by_field_name("name"))
        qual = f"{cls}.{name}" if cls else name
        s = Symbol(f"{path}::{qual}", path, name, qual, kind,
                   outer.start_point[0] + 1, outer.end_point[0] + 1, _txt(outer), cls, _about(d))
        symbols.append(s)
        return s

    def walk(node: Node, cls: str | None) -> None:
        for child in node.children:
            d = child.child_by_field_name("definition") if child.type == "decorated_definition" else child
            if d.type == "function_definition":
                add(child, d, "method" if cls else "function", cls).calls = _calls(child)
            elif d.type == "class_definition":
                s = add(child, d, "class", cls)
                sup = d.child_by_field_name("superclasses")
                if sup:
                    s.bases = [_txt(b).split(".")[-1].split("[")[0] for b in sup.named_children
                               if b.type != "keyword_argument"]
                body = d.child_by_field_name("body")
                first = len(symbols)
                walk(body, s.qualname)
                # A class's own text excludes its methods, so it doesn't swallow their matches.
                for m in symbols[first:]:
                    s.text = s.text.replace(m.text, "")
            elif d.type == "import_from_statement":
                for n in d.children_by_field_name("name"):
                    if n.type == "aliased_import":
                        orig = _txt(n.child_by_field_name("name"))
                        imports[_txt(n.child_by_field_name("alias"))] = orig
                    else:
                        imports[_txt(n)] = _txt(n)
            elif d.type in ("if_statement", "try_statement", "else_clause", "elif_clause",
                            "except_clause", "finally_clause", "block"):
                walk(d, cls)

    walk(_PARSER.parse(source).root_node, None)
    return symbols, imports


def build_index(files: dict[str, bytes]) -> Index:
    symbols: dict[str, Symbol] = {}
    imports: dict[str, dict[str, str]] = {}
    for path, src in sorted(files.items()):
        syms, imports[path] = parse_file(path, src)
        for s in syms:
            if s.id in symbols:  # @overload, property setters, if/else definitions
                s.id = f"{s.id}@{s.start}"
            symbols[s.id] = s

    top: dict[str, list[Symbol]] = defaultdict(list)  # module-level functions and classes
    methods: dict[str, list[Symbol]] = defaultdict(list)
    members: dict[tuple[str, str], list[Symbol]] = defaultdict(list)
    classes: dict[str, list[Symbol]] = defaultdict(list)
    for s in symbols.values():
        if s.kind == "method":
            methods[s.name].append(s)
            members[(s.cls, s.name)].append(s)
        else:
            top[s.name].append(s)
            if s.kind == "class":
                classes[s.qualname].append(s)

    def in_bases(cls: str, name: str, seen: set[str]) -> list[Symbol]:
        for c in classes.get(cls, []):
            for b in c.bases:
                if b in seen:
                    continue
                seen.add(b)
                found = members.get((b, name)) or in_bases(b, name, seen)
                if found:
                    return found
        return []

    best: dict[tuple[str, str, str], float] = {}

    def link(src: Symbol, targets: list[Symbol], kind: str, conf: float) -> None:
        for t in targets:
            if t.id != src.id:
                key = (src.id, t.id, kind)
                best[key] = max(best.get(key, 0), conf / len(targets))

    for s in symbols.values():
        for how, name in s.calls:
            if how == "name":
                local = [t for t in top[name] if t.path == s.path]
                if local:
                    link(s, local, "calls", 1.0)
                elif name in imports[s.path]:
                    link(s, top[imports[s.path][name]], "calls", 0.9)
            elif how in ("self", "super"):
                own = members.get((s.cls, name), []) if how == "self" else []
                link(s, own or in_bases(s.cls or "", name, set()), "calls", 1.0)
            elif 0 < len(methods[name]) <= MAX_AMBIGUOUS:
                link(s, methods[name], "calls", 0.5)
        if s.kind == "method":
            link(s, in_bases(s.cls, s.name, set()), "overrides", 0.8)
    return Index(symbols, [Edge(a, b, k, c) for (a, b, k), c in best.items()])

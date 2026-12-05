"""Read and write DAGitty model code, e.g.

    pdag {
    Smoking [exposure,pos="0.2,0.4"]
    Preterm [outcome,pos="0.8,0.4"]
    Smoking -> Preterm
    Age -- Smoking
    }

Supports dag and pdag graphs: directed (->, <-) and undirected (--) edges,
chains (A -> B -> C), groups (A -> {B C}), the exposure / outcome / latent /
adjusted roles and node positions. Variables without a role get OTHER.
No UI code.

pgmpy has a DAGitty parser, but it can't read pdag graphs and drops
undirected edges, positions and the adjusted role, so this one is our own."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import re
from dataclasses import dataclass

from CPDAG.dataset import ProjectFileError
from models.project_info import (
    DAGITTY_LAYOUT_SIZE,
    DAGITTY_MAX_SPREAD,
    IMPORT_GRID_ORIGIN,
    IMPORT_GRID_SPACING,
    IMPORTED_VAR_TYPE,
)
from models.var_types import VarTypes

GRAPH_TYPES = {"dag", "pdag", "graph"}
UNSUPPORTED_GRAPH_TYPES = {"mag", "pag"}  # ancestral graphs: not CPDAGs

# DAGitty node attribute <-> variable role
ROLE_ATTRIBUTES: dict[str, VarTypes] = {
    "exposure": VarTypes.EXPOSURE,
    "outcome": VarTypes.OUTCOME,
    "latent": VarTypes.UNOBSERVED,
    "adjusted": VarTypes.ADJUSTED,
}

DIRECTED, UNDIRECTED = "->", "--"
# Longest first, so "<->" isn't read as "<-" followed by ">"
EDGE_OPERATORS = ["<->", "@->", "<-@", "@--", "--@", "@-@", "->", "<-", "--"]
SYMBOLS = "{}[]=,;"
PLAIN_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")


class DagittyError(ProjectFileError):
    """DAGitty code that can't be read."""


@dataclass
class DagittyGraph:
    """What the model code describes, before it becomes a CPDAG."""

    names: list[str]  # in order of first appearance
    roles: dict[str, VarTypes]
    positions: dict[str, tuple[float, float]]  # as written in the code
    edges: list[tuple[str, str, str]]  # (u, v, DIRECTED or UNDIRECTED)


@dataclass
class Token:
    kind: str  # "name", "edge" or "symbol"
    text: str
    line: int


def tokenize(code: str) -> list[Token]:
    tokens, i, line = [], 0, 1
    while i < len(code):
        c = code[i]
        if c == "\n":
            line += 1
        if c.isspace():
            i += 1
        elif code.startswith("//", i):
            i = code.find("\n", i) if "\n" in code[i:] else len(code)
        elif code.startswith("/*", i):
            end = code.find("*/", i + 2)
            end = len(code) if end < 0 else end + 2
            line += code.count("\n", i, end)
            i = end
        elif operator := next((op for op in EDGE_OPERATORS if code.startswith(op, i)), None):
            tokens.append(Token("edge", operator, line))
            i += len(operator)
        elif c in SYMBOLS:
            tokens.append(Token("symbol", c, line))
            i += 1
        elif c == '"':
            end = i + 1
            while end < len(code) and code[end] != '"':
                end += 2 if code[end] == "\\" else 1
            if end >= len(code):
                raise DagittyError(f"Line {line}: a quote is never closed.")
            text = code[i + 1 : end].replace('\\"', '"').replace("\\\\", "\\")
            tokens.append(Token("name", text, line))
            i = end + 1
        else:
            end = i
            while (
                end < len(code)
                and not code[end].isspace()
                and code[end] not in SYMBOLS + '"'
                and not any(code.startswith(op, end) for op in EDGE_OPERATORS)
            ):
                end += 1
            if end == i:
                raise DagittyError(f"Line {line}: unexpected '{c}'.")
            tokens.append(Token("name", code[i:end], line))
            i = end
    return tokens


class Parser:
    def __init__(self, code: str):
        self.tokens = tokenize(code)
        self.pos = 0
        self.graph = DagittyGraph([], {}, {}, [])

    def peek(self, offset=0) -> Token | None:
        index = self.pos + offset
        return self.tokens[index] if index < len(self.tokens) else None

    def take(self) -> Token:
        token = self.peek()
        if token is None:
            raise DagittyError("The code ends too early.")
        self.pos += 1
        return token

    def expect(self, text: str):
        token = self.take()
        if token.text != text or token.kind == "name":
            raise DagittyError(f"Line {token.line}: expected '{text}', got '{token.text}'.")

    def is_symbol(self, text: str) -> bool:
        token = self.peek()
        return token is not None and token.kind == "symbol" and token.text == text

    def parse(self) -> DagittyGraph:
        first = self.peek()
        if first is None:
            raise DagittyError("The code is empty.")
        kind = first.text.lower() if first.kind == "name" else None
        if kind in UNSUPPORTED_GRAPH_TYPES:
            raise DagittyError(
                f"'{first.text}' graphs (ancestral graphs) are not supported, "
                "only dag and pdag."
            )
        if kind in GRAPH_TYPES and self.peek(1) is not None and self.peek(1).text == "{":
            self.pos += 1
        braced = self.is_symbol("{")
        if braced:
            self.pos += 1
        while self.peek() is not None and not (braced and self.is_symbol("}")):
            self.statement()
        if braced:
            self.expect("}")
            if self.peek() is not None:
                raise DagittyError(f"Line {self.peek().line}: text after the closing '}}'.")
        if not self.graph.names:
            raise DagittyError("The code has no variables.")
        return self.graph

    def statement(self):
        token = self.peek()
        if token.kind == "symbol" and token.text in ";,":
            self.pos += 1
            return
        nxt = self.peek(1)
        if token.kind == "name" and token.text == "bb" and nxt is not None and nxt.text == "=":
            self.pos += 2
            self.take()  # the bounding box: positions are rescaled anyway
            return

        names = self.operand()
        if self.is_symbol("["):
            for name, value in self.attributes():
                for node in names:
                    self.apply_attribute(node, name, value, token.line)
        while self.peek() is not None and self.peek().kind == "edge":
            operator = self.take()
            targets = self.operand()
            for u in names:
                for v in targets:
                    self.add_edge(u, operator, v)
            names = targets
            if self.is_symbol("["):
                self.attributes()  # edge attributes (e.g. beta): not used

    def operand(self) -> list[str]:
        token = self.take()
        if token.kind == "symbol" and token.text == "{":
            names = []
            while not self.is_symbol("}"):
                inner = self.take()
                if inner.kind == "symbol" and inner.text in ",;":
                    continue
                if inner.kind != "name":
                    raise DagittyError(f"Line {inner.line}: expected a variable, got '{inner.text}'.")
                names.append(self.variable(inner.text))
            self.pos += 1
            return names
        if token.kind != "name":
            raise DagittyError(f"Line {token.line}: expected a variable, got '{token.text}'.")
        return [self.variable(token.text)]

    def attributes(self) -> list[tuple[str, str | None]]:
        self.expect("[")
        result = []
        while not self.is_symbol("]"):
            token = self.take()
            if token.kind == "symbol" and token.text == ",":
                continue
            if token.kind != "name":
                raise DagittyError(f"Line {token.line}: unexpected '{token.text}' in [ ].")
            value = None
            if self.is_symbol("="):
                self.pos += 1
                value = self.take().text
            result.append((token.text.lower(), value))
        self.pos += 1
        return result

    def variable(self, name: str) -> str:
        if name not in self.graph.roles:
            self.graph.names.append(name)
            self.graph.roles[name] = IMPORTED_VAR_TYPE
        return name

    def apply_attribute(self, node: str, name: str, value: str | None, line: int):
        if name in ROLE_ATTRIBUTES:
            self.graph.roles[node] = ROLE_ATTRIBUTES[name]
        elif name == "pos" and value is not None:
            try:
                x, y = (float(part) for part in value.split(","))
            except ValueError:
                raise DagittyError(f"Line {line}: bad position '{value}' for {node}.")
            self.graph.positions[node] = (x, y)
        # Other attributes (e.g. selected) have no equivalent here

    def add_edge(self, u: str, operator: Token, v: str):
        if operator.text == "<->":
            raise DagittyError(
                f"Line {operator.line}: bidirected edges ({u} <-> {v}) can't be "
                "part of a CPDAG. Add a latent variable pointing to both instead."
            )
        if "@" in operator.text:
            raise DagittyError(
                f"Line {operator.line}: '{operator.text}' edges belong to "
                "ancestral graphs, which are not supported."
            )
        if u == v:
            raise DagittyError(f"Line {operator.line}: {u} has an edge to itself.")
        if operator.text == "<-":
            u, v = v, u
        kind = UNDIRECTED if operator.text == "--" else DIRECTED
        self.graph.edges.append((u, v, kind))


def parse_dagitty(code: str) -> DagittyGraph:
    return Parser(code).parse()


def layout_positions(graph: DagittyGraph) -> dict[str, tuple[float, float]]:
    """Canvas positions for DAGitty's (any units, y pointing down): stretched
    to DAGITTY_LAYOUT_SIZE, then spread out so our larger nodes don't overlap."""
    if not graph.positions:
        return {}
    xs = [x for x, _ in graph.positions.values()]
    ys = [y for _, y in graph.positions.values()]
    width, height = DAGITTY_LAYOUT_SIZE
    spanX, spanY = max(xs) - min(xs), max(ys) - min(ys)
    scaleX = width / spanX if spanX else 1.0
    scaleY = height / spanY if spanY else 1.0
    points = {
        name: ((x - min(xs)) * scaleX, (y - min(ys)) * scaleY)
        for name, (x, y) in graph.positions.items()
    }
    spread = min(spread_needed(list(points.values())), DAGITTY_MAX_SPREAD)
    x0, y0 = IMPORT_GRID_ORIGIN
    return {name: (x0 + x * spread, y0 + y * spread) for name, (x, y) in points.items()}


def spread_needed(points: list[tuple[float, float]]) -> float:
    """How much to scale the points by so every pair is at least
    IMPORT_GRID_SPACING apart horizontally or vertically (at least 1)."""
    gapX, gapY = IMPORT_GRID_SPACING
    spread = 1.0
    for i, (x1, y1) in enumerate(points):
        for x2, y2 in points[i + 1 :]:
            dx, dy = abs(x1 - x2), abs(y1 - y2)
            if dx or dy:  # nodes on the same spot can't be spread apart
                spread = max(spread, min(
                    gapX / dx if dx else float("inf"),
                    gapY / dy if dy else float("inf"),
                ))
    return spread


def format_name(name: str) -> str:
    if PLAIN_NAME.fullmatch(name):
        return name
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def format_number(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".")


def to_dagitty(cpdag) -> str:
    """DAGitty model code for a CPDAG, with roles and positions."""
    undirected = cpdag.undirected_edges()
    lines = ["pdag {" if undirected else "dag {"]
    # No bb: DAGitty maps a given bb exactly onto its canvas, which cuts off
    # the outer nodes; without one it fits the nodes itself, with a margin
    nodes = sorted(cpdag.nodes, key=lambda node: node.name.casefold())
    roles = {role: attribute for attribute, role in ROLE_ATTRIBUTES.items()}
    for node in nodes:
        x, y = node.position
        attributes = [f'pos="{format_number(x)},{format_number(y)}"']
        if node.varType in roles:  # OTHER has no attribute
            attributes.insert(0, roles[node.varType])
        lines.append(f"{format_name(node.name)} [{','.join(attributes)}]")
    edges = [(u, v, DIRECTED) for u, v in cpdag.directed_edges()]
    edges += [(u, v, UNDIRECTED) for u, v in undirected]
    for u, v, kind in sorted(edges, key=lambda e: (e[0].name.casefold(), e[1].name.casefold())):
        lines.append(f"{format_name(u.name)} {kind} {format_name(v.name)}")
    lines.append("}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    code = """
    pdag {
    bb="-2,-2,2,2"
    Smoking [exposure,pos="-1.5,0.3"]
    "Preterm birth" [outcome,pos="1.2,0.3"]
    U [latent,pos="0,-1"]
    Smoking -> "Preterm birth"   // a comment
    U -> {Smoking "Preterm birth"}
    Age -- Smoking -> BMI
    }
    """
    graph = parse_dagitty(code)
    print(graph.names, graph.edges)
    print(layout_positions(graph))

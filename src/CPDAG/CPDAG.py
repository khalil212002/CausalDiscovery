import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import math
import os
from itertools import combinations

import networkx as nx
from pgmpy.base import DAG, PDAG
from pgmpy.independencies import IndependenceAssertion

from CPDAG.node import Node
from CPDAG.arrow import Arrow
from CPDAG.dagitty import (
    DIRECTED,
    DagittyError,
    layout_positions,
    parse_dagitty,
    to_dagitty,
)
from CPDAG.dataset import (
    Dataset,
    DatasetColumn,
    ProjectFileError,
    dataset_problem,
)
from models.arrow_types import ArrowTypes
from models.data_types import DataTypes
from models.project_info import (
    IMPORT_GRID_ORIGIN,
    IMPORT_GRID_SPACING,
    PROJECT_EXTENSION,
    PROJECT_FORMAT_VERSION,
    UNTITLED_PROJECT_NAME,
)
from models.var_types import VarTypes


class CPDAG(nx.DiGraph):
    """The causal graph, and the project file it is saved in.

    Project info lives in networkx's graph attributes (`self.graph`), so
    copies keep it: `path` is the project file (None until first saved) and
    `dataset` how to read the linked dataset (a Dataset), if any.
    """

    def __init__(self, incoming_graph_data=None, **attr):
        attr.setdefault("path", None)
        attr.setdefault("dataset", None)
        super().__init__(incoming_graph_data, **attr)

    @property
    def path(self) -> str | None:
        return self.graph["path"]

    @property
    def dataset(self) -> Dataset | None:
        return self.graph["dataset"]

    @property
    def dataset_path(self) -> str | None:
        return None if self.dataset is None else self.dataset.path

    @property
    def project_name(self) -> str:
        return Path(self.path).stem if self.path else UNTITLED_PROJECT_NAME

    def dataset_exists(self) -> bool:
        return self.dataset is not None and self.dataset.exists()

    def has_variable(self, name: str, exclude: Node | None = None) -> bool:
        return any(node.name == name and node != exclude for node in self.nodes)

    def is_undirected(self, u: Node, v: Node) -> bool:
        return self.has_edge(u, v) and self.has_edge(v, u)

    def directed_edges(self) -> list[tuple[Node, Node]]:
        return [(u, v) for u, v in self.edges if not self.has_edge(v, u)]

    def undirected_edges(self) -> list[tuple[Node, Node]]:
        seen = set()
        result = []
        for u, v in self.edges:
            if self.has_edge(v, u) and (v, u) not in seen:
                seen.add((u, v))
                result.append((u, v))
        return result

    def toCPDAG(self, makeNode=None, makeArrow=Arrow) -> "CPDAG":
        """Copy of the graph, with its project info (file, dataset).

        makeNode(node) and makeArrow(arrowType) build the copy's nodes and
        arrows: plain Node / Arrow by default, or subclasses such as the
        graph editor's items."""
        if makeNode is None:

            def makeNode(node):
                return Node(node.name, node.varType, node.id, node.position)

        graph = CPDAG(**self.graph)
        nodes = {}
        for node in self.nodes:
            copy = makeNode(node)
            copy.setDataType(node.dataType)
            copy.column = node.column
            nodes[node] = graph.add_variable(copy)
        for u, v, arrow in self.edges(data="arrow"):
            graph.add_arrow(nodes[u], nodes[v], makeArrow(arrow.arrowType))
        return graph

    def arrows(self) -> list[Arrow]:
        return [arrow for _, _, arrow in self.edges(data="arrow")]

    def to_pgmpy_dag(self) -> DAG:
        directed = [(u.name, v.name) for u, v in self.directed_edges()]
        undirected = [(u.name, v.name) for u, v in self.undirected_edges()]
        if not nx.is_directed_acyclic_graph(nx.DiGraph(directed)):
            raise ValueError("The graph contains a directed cycle")

        pdag = PDAG(directed_ebunch=directed, undirected_ebunch=undirected)
        pdag.add_nodes_from(node.name for node in self.nodes)
        dag = pdag.to_dag()
        if not nx.is_directed_acyclic_graph(dag) or self._has_new_collider(dag):
            raise ValueError(
                "The undirected edges can't be oriented without creating "
                "a cycle or a new collider"
            )

        def names(varType):
            return {node.name for node in self.nodes if node.varType == varType}

        dag.latents = names(VarTypes.UNOBSERVED)
        dag.exposures = names(VarTypes.EXPOSURE)
        dag.outcomes = names(VarTypes.OUTCOME)
        return dag

    def _has_new_collider(self, dag: DAG) -> bool:
        undirected = {frozenset((u.name, v.name)) for u, v in self.undirected_edges()}
        for child in dag.nodes():
            for a, b in combinations(dag.predecessors(child), 2):
                if dag.has_edge(a, b) or dag.has_edge(b, a):
                    continue
                if (
                    frozenset((a, child)) in undirected
                    or frozenset((b, child)) in undirected
                ):
                    return True
        return False

    def get_CIs(self) -> list[IndependenceAssertion]:
        dag = self.to_pgmpy_dag()
        observed = sorted(node for node in dag.nodes() if node not in dag.latents)
        CIs = []
        for x, y in combinations(observed, 2):
            if dag.has_edge(x, y) or dag.has_edge(y, x):
                continue
            separator = dag.minimal_dseparator(x, y)
            if separator is not None:
                CIs.append(IndependenceAssertion(x, y, sorted(separator)))
        return CIs

    def add_variable(self, node: Node) -> Node:
        if not node.name.strip():
            raise ValueError("Variable name can't be empty")
        if node in self:
            raise ValueError("This variable is already in the graph")
        if self.has_variable(node.name):
            raise ValueError(f"Variable '{node.name}' already exists")
        self.add_node(node)
        return node

    def rename_variable(self, node: Node, name: str) -> Node:
        name = name.strip()
        if not name:
            raise ValueError("Variable name can't be empty")
        if self.has_variable(name, exclude=node):
            raise ValueError(f"Variable '{name}' already exists")
        node.rename(name)
        return node

    def set_variable_type(self, node: Node, varType: VarTypes) -> Node:
        node.setVarType(varType)
        return node

    def set_data_type(self, node: Node, dataType: DataTypes | None) -> Node:
        node.setDataType(dataType)
        return node

    def add_arrow(
        self, fromNode: Node, toNode: Node, arrow: Arrow | None = None
    ) -> Arrow:
        if fromNode not in self or toNode not in self:
            raise ValueError("Both nodes must be added to the graph first")
        if self.has_edge(fromNode, toNode):
            raise ValueError("Arrow already exists")
        arrow = arrow if arrow is not None else Arrow()
        arrow.attach(fromNode, toNode)
        self.add_edge(fromNode, toNode, arrow=arrow)
        return arrow

    def remove_variable(self, node: Node) -> set[Arrow]:
        arrows = node.arrows()
        for arrow in arrows:
            arrow.detach()
        self.remove_node(node)
        return arrows

    def remove_arrow(self, fromNode: Node, toNode: Node) -> Arrow:
        arrow = self.edges[fromNode, toNode]["arrow"]
        arrow.detach()
        self.remove_edge(fromNode, toNode)
        return arrow

    # --- Project files ---

    @classmethod
    def from_dataset(cls, dataset: Dataset, columns: list[DatasetColumn]) -> "CPDAG":
        """New project whose variables are the dataset's included columns,
        as set up in the import dialog."""
        graph = cls()
        graph.link_dataset(dataset, columns)
        return graph

    @classmethod
    def from_dagitty(cls, code: str) -> "CPDAG":
        """New project from DAGitty model code. Positions are scaled to the
        canvas; variables without one go in a grid below."""
        parsed = parse_dagitty(code)
        positions = layout_positions(parsed)
        unplaced = [name for name in parsed.names if name not in positions]
        graph = cls()
        nodes = {}
        try:
            for name in parsed.names:
                if name in positions:
                    nodes[name] = graph.add_variable(
                        Node(name, parsed.roles[name], position=positions[name])
                    )
            for name, position in zip(unplaced, graph._grid_below(len(unplaced))):
                nodes[name] = graph.add_variable(
                    Node(name, parsed.roles[name], position=position)
                )
        except ValueError as e:  # e.g. an empty quoted name
            raise DagittyError(str(e)) from e

        for u, v, kind in parsed.edges:
            pairs = [(u, v)] if kind == DIRECTED else [(u, v), (v, u)]
            for a, b in pairs:
                if not graph.has_edge(nodes[a], nodes[b]):
                    graph.add_arrow(nodes[a], nodes[b])
        return graph

    def to_dagitty(self) -> str:
        return to_dagitty(self)

    def link_dataset(
        self, dataset: Dataset, columns: list[DatasetColumn], makeNode=None
    ) -> list[Node]:
        """Use a (new or other) dataset: each included column is linked to
        its existing variable, or becomes a new variable laid out in a grid
        below the graph. Variables left without a column are unlinked.
        makeNode(node) turns the new variables into another Node class (see
        toCPDAG). Returns the new variables."""
        self.graph["dataset"] = dataset
        for node in self.nodes:
            node.column = None
        byId = {node.id: node for node in self.nodes}

        created = [column for column in columns if column.include and column.nodeId is None]
        positions = self._grid_below(len(created))
        newNodes = []
        for column in columns:
            if not column.include:
                continue
            if column.nodeId is not None:
                node = byId[column.nodeId]
                node.setVarType(column.varType)
            else:
                node = Node(column.name.strip(), column.varType, position=positions.pop(0))
                if makeNode is not None:
                    node = makeNode(node)
                self.add_variable(node)
                newNodes.append(node)
            node.setDataType(column.dataType)
            node.column = column.index
        return newNodes

    def relocate_dataset(self, path: str) -> str | None:
        """Point the linked dataset to a moved or renamed file, keeping its
        settings and column links. Returns why the new file doesn't fit, if
        it doesn't (see dataset_problem)."""
        self.dataset.path = str(Path(path).resolve())
        return dataset_problem(self.dataset)

    def unlink_dataset(self):
        """Forget the dataset; the variables keep their data types."""
        self.graph["dataset"] = None
        for node in self.nodes:
            node.column = None

    def set_column(self, node: Node, column: int | None) -> Node | None:
        """Link a variable to a dataset column (None: to none). A column holds
        one variable, so the variable using it before is unlinked and
        returned."""
        previous = None
        if column is not None:
            previous = next(
                (other for other in self.nodes if other.column == column and other != node),
                None,
            )
            if previous is not None:
                previous.column = None
        node.column = column
        return previous

    def column_name(self, column: int | None) -> str | None:
        if column is None or self.dataset is None:
            return None
        names = self.dataset.columnNames
        return names[column] if column < len(names) else None

    def _grid_below(self, count: int) -> list[tuple[float, float]]:
        """Grid positions for `count` new nodes, under the existing ones."""
        (dx, dy), (x0, y0) = IMPORT_GRID_SPACING, IMPORT_GRID_ORIGIN
        if len(self):
            y0 = max(node.position[1] for node in self.nodes) + dy
        perRow = max(1, math.ceil(math.sqrt(count)))
        return [
            (float(x0 + (i % perRow) * dx), float(y0 + (i // perRow) * dy))
            for i in range(count)
        ]

    def to_dict(self) -> dict:
        dataset = None
        if self.dataset is not None:
            dataset = {
                "path": self._stored_dataset_path(),
                "separator": self.dataset.separator,
                "hasHeader": self.dataset.hasHeader,
                "columns": self.dataset.columnNames,
            }
        return {
            "version": PROJECT_FORMAT_VERSION,
            "dataset": dataset,
            "nodes": [
                {
                    "id": node.id,
                    "name": node.name,
                    "varType": str(node.varType),
                    "dataType": None if node.dataType is None else str(node.dataType),
                    "column": node.column,
                    "x": node.position[0],
                    "y": node.position[1],
                }
                for node in self.nodes
            ],
            "arrows": [
                {"fromId": u.id, "toId": v.id, "arrowType": str(arrow.arrowType)}
                for u, v, arrow in self.edges(data="arrow")
            ],
        }

    @classmethod
    def from_dict(cls, data: dict, path: str | None = None) -> "CPDAG":
        """Inverse of to_dict(). `path` is the file the data was read from,
        used to resolve the dataset's relative path."""
        if data.get("version", 0) > PROJECT_FORMAT_VERSION:
            raise ProjectFileError(
                "This project was saved by a newer version of the app."
            )
        dataset = data.get("dataset")
        if dataset is not None:
            datasetPath = Path(dataset["path"])
            if path is not None:
                datasetPath = Path(path).parent / datasetPath
            dataset = Dataset(
                str(datasetPath.resolve()),
                dataset["separator"],
                bool(dataset["hasHeader"]),
                [str(name) for name in dataset.get("columns", [])],
            )

        graph = cls(path=path, dataset=dataset)
        nodes = {}
        for item in data["nodes"]:
            dataType = item.get("dataType")
            column = item.get("column")
            node = Node(
                item["name"],
                VarTypes(item["varType"]),
                item["id"],
                (float(item["x"]), float(item["y"])),
                None if dataType is None else DataTypes(dataType),
                None if column is None else int(column),
            )
            nodes[node.id] = graph.add_variable(node)
        for item in data["arrows"]:
            graph.add_arrow(
                nodes[item["fromId"]],
                nodes[item["toId"]],
                Arrow(ArrowTypes(item["arrowType"])),
            )
        return graph

    def save(self, path: str | None = None):
        path = path or self.path
        if path is None:
            raise ValueError("The project has no file to save to yet")
        if not path.endswith(PROJECT_EXTENSION):
            path += PROJECT_EXTENSION
        previous, self.graph["path"] = self.path, str(Path(path).resolve())
        try:
            # Serialized first, so a bad graph never truncates the file
            text = json.dumps(self.to_dict(), indent=2)
            with open(self.path, "w", encoding="utf-8") as file:
                file.write(text)
        except Exception:
            self.graph["path"] = previous
            raise

    @classmethod
    def load(cls, path: str) -> "CPDAG":
        path = str(Path(path).resolve())
        try:
            with open(path, encoding="utf-8") as file:
                return cls.from_dict(json.load(file), path)
        except ProjectFileError:
            raise
        except OSError as e:
            raise ProjectFileError(f"Can't open the project: {e.strerror}.") from e
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            # Bad JSON, missing keys, unknown types, duplicate names...
            raise ProjectFileError("The file is not a valid project.") from e

    def _stored_dataset_path(self) -> str:
        # Relative to the project file when possible, so a project folder
        # can be moved together with its dataset
        if self.path is None:
            return self.dataset.path
        try:
            return os.path.relpath(self.dataset.path, Path(self.path).parent)
        except ValueError:  # on another drive
            return self.dataset.path


if __name__ == "__main__":
    import tempfile

    from CPDAG.dataset import read_preview

    folder = Path(tempfile.mkdtemp())
    csv = folder / "data.csv"
    csv.write_text("age;smoking;cancer\n40;1;0\n55;0;1\n")
    preview = read_preview(str(csv))
    columns = preview.defaultColumns(hasHeader=True)
    columns[0].name = "Age"  # renamed in the import dialog
    names = [column.name for column in columns]
    graph = CPDAG.from_dataset(preview.dataset(True, names), columns)
    age, smoking, cancer = graph.nodes
    graph.add_arrow(smoking, cancer)
    graph.add_arrow(age, cancer)
    graph.save(str(folder / "test"))
    print(open(graph.path).read())
    loaded = CPDAG.load(graph.path)
    assert loaded.to_dict() == graph.to_dict()
    assert loaded.dataset == graph.dataset
    assert loaded.toCPDAG().to_dict() == graph.to_dict()
    print("Round trip OK:", loaded.project_name, loaded.get_CIs())

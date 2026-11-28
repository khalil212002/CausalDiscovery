from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from models.data_types import DataTypes
from models.var_types import VarTypes

if TYPE_CHECKING:
    from CPDAG.arrow import Arrow


class Node:
    # A node is identified by its id, not its name, so the name can change
    # while the node is a key in the graph. Pass `id` when loading a project.
    # `position` is where the node's center is drawn in the editor.
    # `column` is the node's column in the dataset file (from 0), so the
    # node can be renamed freely; None for a variable not in the dataset.
    # `dataType` picks its CI test; None when not set.
    def __init__(
        self,
        name: str,
        varType: VarTypes,
        id: str | None = None,
        position: tuple[float, float] = (0.0, 0.0),
        dataType: DataTypes | None = None,
        column: int | None = None,
    ):
        self.id = id if id is not None else uuid.uuid4().hex
        self.name = name
        self.varType = varType
        self.position = position
        self.dataType = dataType
        self.column = column
        self.inArrows: set[Arrow] = set()
        self.outArrows: set[Arrow] = set()

    def __eq__(self, value):
        if not isinstance(value, Node):
            return NotImplemented
        return value.id == self.id

    def __hash__(self):
        return hash(self.id)

    def rename(self, name: str):
        self.name = name

    def setVarType(self, varType: VarTypes):
        self.varType = varType

    def setDataType(self, dataType: DataTypes | None):
        self.dataType = dataType

    def setPosition(self, position: tuple[float, float]):
        self.position = position

    def toNodes(self) -> set[Node]:
        return {arrow.toNode for arrow in self.outArrows}

    def fromNodes(self) -> set[Node]:
        return {arrow.fromNode for arrow in self.inArrows}

    def arrows(self) -> set[Arrow]:
        return self.inArrows | self.outArrows

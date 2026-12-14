"""Interaction modes of the graph editor."""

from enum import Enum, auto


class EditorMode(Enum):
    NODES = auto()  # add nodes and drag them around
    ARROWS = auto()  # connect nodes with arrows
    SELECT = auto()  # pick nodes for Domain Search, or an arrow to inspect


DEFAULT_EDITOR_MODE: EditorMode = EditorMode.NODES

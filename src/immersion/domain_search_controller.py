"""Runs Domain Search from the toolbar on the nodes selected in Select mode,
and adds the suggested edges to the graph as "Domain Search (suggested)"
arrows that carry their result (decision, summary, abstracts)."""

import logging
import threading

import shiboken6
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox

from decision_process.edge_suggestion import EdgeSuggestion, EdgeType
from decision_process.errors import DecisionProcessError
from decision_process.pair_result import get_relationship, get_summary
from models.activity_log import SUCCESS
from models.arrow_types import ArrowTypes
from models.editor_modes import EditorMode

logger = logging.getLogger(__name__)


class _SearchSignals(QObject):
    # Emitted from the search thread; Qt delivers them on the UI thread
    succeeded = Signal(list)
    failed = Signal(str)


class DomainSearchController(QObject):
    MIN_NODES = 2
    STATUS_TIMEOUT_MS = 10000
    IDLE_TOOLTIP = "Select two or more nodes in Select mode, then run Domain Search"
    RUNNING_TOOLTIP = "Domain Search is running"

    def __init__(self, scene, action, window):
        super().__init__(window)
        self.scene = scene
        self.action = action
        self.window = window
        self.running = False
        self.nodesByName = {}  # selected nodes, as they were named at the start

        self.signals = _SearchSignals(self)
        self.signals.succeeded.connect(self.applyResults)
        self.signals.failed.connect(self.showError)

        self.action.triggered.connect(self.start)
        self.scene.selectionChanged.connect(self.updateAction)
        self.scene.modeChanged.connect(self.updateAction)
        self.updateAction()

    def selectedNodes(self):
        if self.scene.mode is not EditorMode.SELECT:
            return []
        return sorted(self.scene.getSelectedNodes(), key=lambda node: node.name)

    def updateAction(self):
        # The scene emits selectionChanged while it is being destroyed at exit
        if not shiboken6.isValid(self.scene):
            return
        ready = not self.running and len(self.selectedNodes()) >= self.MIN_NODES
        self.action.setEnabled(ready)
        self.action.setToolTip(
            self.RUNNING_TOOLTIP if self.running else self.IDLE_TOOLTIP
        )

    def start(self):
        nodes = self.selectedNodes()
        if self.running or len(nodes) < self.MIN_NODES:
            return
        self.nodesByName = {node.name: node for node in nodes}
        pairs = len(nodes) * (len(nodes) - 1) // 2
        self.running = True
        self.updateAction()
        self.window.statusBar().showMessage(
            f"Domain Search: searching PubMed and asking the LLM about "
            f"{pairs} pair{'s' if pairs != 1 else ''}..."
        )
        # A daemon thread, so closing the app never waits on a slow search
        threading.Thread(
            target=self._search, args=(list(self.nodesByName),), daemon=True
        ).start()

    def _search(self, variables):
        """Runs on the search thread: never touch the UI here."""
        try:
            # Imported here so the LLM library loads only when first needed
            from decision_process.domain_search import domain_search
            from decision_process.gemini_provider import GeminiProvider

            self.signals.succeeded.emit(domain_search(variables, GeminiProvider()))
        except DecisionProcessError as error:
            logger.error("Domain Search couldn't run. %s", error.message)
            self.signals.failed.emit(error.message)
        except Exception:
            logger.exception("Domain Search failed")
            self.signals.failed.emit("An unexpected error occurred.")

    def applyResults(self, suggestions: list[EdgeSuggestion]):
        self.running = False
        added = 0
        noEdge = []
        for suggestion in suggestions:
            if self.addSuggestedEdge(suggestion):
                added += 1
            else:
                noEdge.append(suggestion)
        self.updateAction()
        logger.info(
            "%d suggested edge%s added to the graph.",
            added, "" if added == 1 else "s", extra=SUCCESS,
        )
        self.window.statusBar().showMessage(
            f"Domain Search: {added} edge{'s' if added != 1 else ''} suggested.",
            self.STATUS_TIMEOUT_MS,
        )
        if noEdge:
            self.reportNoEdge(added, noEdge)

    def addSuggestedEdge(self, suggestion: EdgeSuggestion) -> bool:
        """Add the suggested edge, replacing any arrow already between the
        pair. Returns False when the result is not an edge."""
        u = self.nodesByName.get(suggestion.var_a)
        v = self.nodesByName.get(suggestion.var_b)
        if u not in self.scene.cpdag or v not in self.scene.cpdag:
            logger.warning(
                "%s ↔ %s: not added, a variable was deleted during the search.",
                suggestion.var_a, suggestion.var_b,
            )
            return False
        if suggestion.edge_type == EdgeType.DIRECTED:
            source = self.nodesByName[suggestion.source]
            target = self.nodesByName[suggestion.target]
            pairs = [(source, target)]
        elif suggestion.edge_type == EdgeType.UNDIRECTED:
            pairs = [(u, v), (v, u)]
        else:
            return False

        arrow = self.scene.setEdgeArrows(u, v, pairs)
        for edgeArrow in arrow.edgeArrows():
            edgeArrow.suggestion = suggestion
        # Last, so its graphChanged refreshes the panels with the suggestion set
        self.scene.setArrowType(arrow, ArrowTypes.DOMAIN_SEARCH_SUGGESTED)
        return True

    def reportNoEdge(self, added, suggestions):
        lines = []
        for suggestion in suggestions:
            line = f"• {get_relationship(suggestion)}"
            if suggestion.edge_type == EdgeType.CONFLICT:
                line += f"\n   {get_summary(suggestion)}"
            lines.append(line)
        QMessageBox.information(
            self.window,
            "Domain Search",
            f"{added} edge{'s' if added != 1 else ''} suggested.\n\n"
            "No edge was added for these pairs:\n" + "\n".join(lines),
        )

    def showError(self, message):
        self.running = False
        self.updateAction()
        self.window.statusBar().clearMessage()
        QMessageBox.warning(self.window, "Domain Search", message)

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dataclasses import replace

from PySide6.QtCore import QEvent, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import qtawesome as qta

from CPDAG.ci_tests import (
    CICancelled,
    CIResult,
    CITest,
    adjusted_p_values,
    ci_tests,
    dataset_key,
    run_tests,
)
from models import ui_colors
from models.ci_info import (
    ADJUSTMENT_LABEL,
    CI_METHOD_LABELS,
    CI_RESULT_DECIMALS,
    CI_ESTIMATE_LABELS,
    DEFAULT_ADJUST_P_VALUES,
    DEFAULT_SIGNIFICANCE,
    SIGNIFICANCE_DECIMALS,
    SIGNIFICANCE_RANGE,
    SIGNIFICANCE_STEP,
)


class CIRunner(QThread):
    """Runs CI tests on the dataset away from the UI thread."""

    progress = Signal(int)  # tests done so far
    done = Signal(object, list)  # dataset key, list[CIResult]
    failed = Signal(str)

    def __init__(self, dataset, tests, parent=None):
        super().__init__(parent)
        self.dataset = replace(dataset)  # the project may change meanwhile
        self.key = dataset_key(self.dataset)
        self.tests = tests
        self.stopRequested = False

    def run(self):
        try:
            results = run_tests(
                self.dataset,
                self.tests,
                progress=self.progress.emit,
                cancelled=lambda: self.stopRequested,
            )
        except CICancelled:
            return
        except Exception as e:  # never let the thread die silently
            self.failed.emit(f"The tests failed: {e}")
            return
        self.done.emit(self.key, results)


class IndependenciesScreen(QWidget):
    """The CI panel: the conditional independencies the graph implies, and
    whether the dataset agrees with each of them."""

    REFRESH_DELAY_MS = 200

    COLUMN_CI = 0
    COLUMN_P = 1
    COLUMN_ESTIMATE = 2
    COLUMN_RESULT = 3
    COLUMN_RUN = 4
    HEADERS = ["Independence", "p-value", "Estimate", "", ""]
    ADJUSTED_P_HEADER = "p (adj.)"

    RUN_ICON = "mdi6.play"
    RUN_ALL_ICON = "mdi6.fast-forward"
    STOP_ICON = "mdi6.stop"
    PASS_ICON = "mdi6.check-circle"
    FAIL_ICON = "mdi6.close-circle"
    ERROR_ICON = "mdi6.alert-circle-outline"

    RUN_COLUMN_WIDTH = 32
    RESULT_COLUMN_WIDTH = 28
    RUN_ALL_ICON_SIZE = 18

    NOT_TESTED_TEXT = "—"

    def __init__(self, scene, parent=None):
        super().__init__(parent)
        self.scene = scene
        self.tests: list[CITest] = []
        # Results of every test run, by (dataset key, test), so they survive
        # graph edits that don't change the test or the data
        self.results: dict[tuple, CIResult] = {}
        self.runner: CIRunner | None = None
        self.message = ""  # status shown when no run is going on

        layout = QVBoxLayout(self)

        header = QHBoxLayout()
        self.status = QLabel(self)
        self.status.setWordWrap(True)
        header.addWidget(self.status, 1)

        self.significance = QDoubleSpinBox(self)
        self.significance.setPrefix("α = ")
        self.significance.setRange(*SIGNIFICANCE_RANGE)
        self.significance.setSingleStep(SIGNIFICANCE_STEP)
        self.significance.setDecimals(SIGNIFICANCE_DECIMALS)
        self.significance.setValue(DEFAULT_SIGNIFICANCE)
        self.significance.setToolTip(
            "Significance level: a test fails when its p-value is below it"
        )
        self.significance.valueChanged.connect(self.showResults)
        header.addWidget(self.significance, 0, Qt.AlignmentFlag.AlignTop)

        self.adjust = QCheckBox("Adjust (BH)", self)
        self.adjust.setChecked(DEFAULT_ADJUST_P_VALUES)
        self.adjust.setToolTip(
            f"Adjust the p-values for running many tests at once "
            f"({ADJUSTMENT_LABEL}), so a few false failures don't show up by "
            "chance"
        )
        self.adjust.toggled.connect(self.showResults)
        header.addWidget(self.adjust, 0, Qt.AlignmentFlag.AlignTop)

        self.runAllButton = QToolButton(self)
        self.runAllButton.setIconSize(
            QSize(self.RUN_ALL_ICON_SIZE, self.RUN_ALL_ICON_SIZE)
        )
        self.runAllButton.setAutoRaise(True)
        self.runAllButton.clicked.connect(self.runAllOrStop)
        header.addWidget(self.runAllButton, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.table = QTableWidget(0, len(self.HEADERS), self)
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        headerView = self.table.horizontalHeader()
        headerView.setSectionResizeMode(self.COLUMN_CI, QHeaderView.ResizeMode.Stretch)
        for column in (self.COLUMN_P, self.COLUMN_ESTIMATE):
            headerView.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        for column, width in (
            (self.COLUMN_RESULT, self.RESULT_COLUMN_WIDTH),
            (self.COLUMN_RUN, self.RUN_COLUMN_WIDTH),
        ):
            headerView.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(column, width)
        layout.addWidget(self.table)

        self.debouncer = QTimer(self)
        self.debouncer.setSingleShot(True)
        self.debouncer.setInterval(self.REFRESH_DELAY_MS)
        self.debouncer.timeout.connect(self.refresh)
        self.scene.graphChanged.connect(self.debouncer.start)

        self.updateRunAllButton()
        self.refresh()

    # --- The list of independencies ---

    @property
    def dataset(self):
        return self.scene.cpdag.dataset

    def refresh(self):
        self.table.setRowCount(0)
        self.tests = []
        if len(self.scene.cpdag) == 0:
            self.setMessage("Add variables to see their conditional independencies.")
            return
        try:
            self.tests = ci_tests(self.scene.cpdag.toCPDAG())
        except ValueError as e:
            self.setMessage(str(e))
            return

        if not self.tests:
            self.setMessage("The graph implies no conditional independencies.")
        elif self.dataset is None:
            self.setMessage(
                f"{len(self.tests)} implied conditional independencies. "
                "Link a dataset (File menu) to test them."
            )
        else:
            self.setMessage(f"{len(self.tests)} implied conditional independencies:")

        for test in self.tests:
            self._addRow(test)
        self.showResults()

    def _addRow(self, test: CITest):
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, self.COLUMN_CI, QTableWidgetItem(test.label))
        for column in (self.COLUMN_P, self.COLUMN_ESTIMATE, self.COLUMN_RESULT):
            item = QTableWidgetItem()
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, column, item)

        runButton = QToolButton(self.table)
        runButton.setIcon(qta.icon(self.RUN_ICON))
        runButton.setAutoRaise(True)
        runButton.setToolTip(f"Run the test for {test.label}")
        runButton.clicked.connect(lambda _=False, t=test: self.runTests([t]))
        self.table.setCellWidget(row, self.COLUMN_RUN, runButton)

    def resultOf(self, test: CITest) -> CIResult | None:
        if self.dataset is None:
            return None
        return self.results.get((dataset_key(self.dataset), test))

    def showResults(self):
        """Fill every row from the results known for the current dataset."""
        significance = self.significance.value()
        adjust = self.adjust.isChecked()
        self.table.horizontalHeaderItem(self.COLUMN_P).setText(
            self.ADJUSTED_P_HEADER if adjust else self.HEADERS[self.COLUMN_P]
        )
        results = [self.resultOf(test) for test in self.tests]
        # One family: every listed independence tested on this dataset
        adjusted = adjusted_p_values([r for r in results if r is not None])
        failed = 0
        for row, (test, result) in enumerate(zip(self.tests, results)):
            p = self.table.item(row, self.COLUMN_P)
            estimate = self.table.item(row, self.COLUMN_ESTIMATE)
            icon = self.table.item(row, self.COLUMN_RESULT)
            shownP = None if result is None or result.pValue is None else (
                adjusted.get(test, result.pValue) if adjust else result.pValue
            )
            passed = None if shownP is None else shownP >= significance

            p.setText(self.NOT_TESTED_TEXT if passed is None else self.formatP(shownP))
            estimate.setText(
                self.NOT_TESTED_TEXT
                if result is None or result.estimate is None
                else f"{result.estimate:.{CI_RESULT_DECIMALS}f}"
            )
            if result is None:
                icon.setIcon(QIcon())
            elif result.error:
                icon.setIcon(qta.icon(self.ERROR_ICON, color=ui_colors.CI_ERROR))
            elif passed:
                icon.setIcon(qta.icon(self.PASS_ICON, color=ui_colors.CI_PASS))
            else:
                icon.setIcon(qta.icon(self.FAIL_ICON, color=ui_colors.CI_FAIL))
                failed += 1

            tip = self.describe(result, passed, adjusted.get(test))
            for column in range(self.COLUMN_RUN):
                self.table.item(row, column).setToolTip(tip)

        tested = sum(1 for result in results if result is not None)
        if tested and self.runner is None:
            how = f"{ADJUSTMENT_LABEL} adjusted" if adjust else "not adjusted"
            self.status.setText(
                f"{self.message} {tested} tested, {failed} failed at α = "
                f"{significance:g} ({how})."
            )
        self.updateRunAllButton()

    def formatP(self, p: float) -> str:
        smallest = 10 ** -CI_RESULT_DECIMALS
        return f"< {smallest:g}" if p < smallest else f"{p:.{CI_RESULT_DECIMALS}f}"

    @staticmethod
    def describe(
        result: CIResult | None, passed: bool | None, adjustedP: float | None
    ) -> str:
        if result is None:
            return "Not tested yet"
        if result.error:
            return f"Couldn't run the test: {result.error}"
        verdict = (
            "The data agrees with this independence"
            if passed
            else "The data rejects this independence (significant dependence)"
        )
        lines = [
            verdict,
            f"Test: {CI_METHOD_LABELS[result.method]}",
            f"p-value: {result.pValue:.3g}",
            f"Adjusted p-value ({ADJUSTMENT_LABEL}): {adjustedP:.3g}"
            if adjustedP is not None
            else "",
            f"Statistic: {result.statistic:.4g}"
            + ("" if result.dof is None else f" (df = {result.dof})")
            if result.statistic is not None
            else "",
            f"Estimate ({CI_ESTIMATE_LABELS[result.method]}): {result.estimate:.4g}"
            if result.estimate is not None
            else "",
            f"Complete rows used: {result.rows:,}",
        ]
        return "\n".join(line for line in lines if line)

    def setMessage(self, text: str):
        self.message = text
        if self.runner is None:
            self.status.setText(text)
        self.updateRunAllButton()

    # --- Running tests ---

    def runAllOrStop(self):
        if self.runner is not None:
            self.stop()
        else:
            self.runAll()

    def runAll(self):
        self.runTests(self.tests)

    def runTests(self, tests: list[CITest]):
        if self.runner is not None or not tests or self.dataset is None:
            return
        self.runner = CIRunner(self.dataset, list(tests), self)
        self.runner.progress.connect(self.onProgress)
        self.runner.done.connect(self.onDone)
        self.runner.failed.connect(self.onFailed)
        self.runner.finished.connect(self.onFinished)
        self.status.setText(f"Loading the dataset to test {len(tests)} independencies…")
        self.updateRunAllButton()
        self.runner.start()

    def stop(self, wait: bool = False):
        """Stop the running tests; wait=True blocks until they have."""
        if self.runner is None:
            return
        self.runner.stopRequested = True
        if wait:
            self.runner.wait()

    def onProgress(self, done: int):
        total = len(self.runner.tests)
        self.status.setText(f"Testing… {done} of {total} done")

    def onDone(self, key, results: list[CIResult]):
        for result in results:
            self.results[(key, result.test)] = result

    def onFailed(self, message: str):
        self.message = message

    def onFinished(self):
        self.runner.deleteLater()
        self.runner = None
        self.status.setText(self.message)
        self.showResults()

    def updateRunAllButton(self):
        running = self.runner is not None
        canRun = bool(self.tests) and self.dataset is not None
        self.runAllButton.setIcon(qta.icon(self.STOP_ICON if running else self.RUN_ALL_ICON))
        self.runAllButton.setToolTip(
            "Stop the tests"
            if running
            else "Run the test for every conditional independence in the list"
        )
        self.runAllButton.setEnabled(running or canRun)
        for row in range(self.table.rowCount()):
            self.table.cellWidget(row, self.COLUMN_RUN).setEnabled(canRun and not running)

    def changeEvent(self, event):
        # qtawesome caches icons in the old text color, so rebuild on light/dark change
        if event.type() == QEvent.Type.PaletteChange:
            qta.reset_cache()
            icon = qta.icon(self.RUN_ICON)
            for row in range(self.table.rowCount()):
                self.table.cellWidget(row, self.COLUMN_RUN).setIcon(icon)
            self.showResults()
        super().changeEvent(event)


if __name__ == "__main__":
    import tempfile

    import numpy as np
    import pandas as pd
    from PySide6.QtWidgets import QApplication

    from CPDAG.CPDAG import CPDAG
    from CPDAG.dataset import read_preview
    from graph_editor.CPDAG_editor_scene import CPDAGEditorScene

    # smoking -> tar -> cancer, but the graph wrongly claims age ⟂ cancer
    rng = np.random.default_rng(0)
    n = 20000
    age = rng.normal(50, 10, n)
    smoking = rng.normal(size=n)
    tar = smoking + rng.normal(size=n)
    cancer = tar + 0.05 * age + rng.normal(size=n)
    path = Path(tempfile.mkdtemp()) / "data.csv"
    pd.DataFrame({"age": age, "smoking": smoking, "tar": tar, "cancer": cancer}).to_csv(
        path, index=False
    )
    preview = read_preview(str(path))
    columns = preview.defaultColumns(True)
    cpdag = CPDAG.from_dataset(preview.dataset(True, [c.name for c in columns]), columns)
    nodes = {node.name: node for node in cpdag.nodes}
    cpdag.add_arrow(nodes["smoking"], nodes["tar"])
    cpdag.add_arrow(nodes["tar"], nodes["cancer"])

    app = QApplication(sys.argv)
    scene = CPDAGEditorScene()
    scene.setCPDAG(cpdag)
    window = IndependenciesScreen(scene)
    window.resize(520, 360)
    window.show()
    sys.exit(app.exec())

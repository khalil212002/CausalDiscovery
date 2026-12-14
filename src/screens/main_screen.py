import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QLabel,
    QMainWindow,
    QMessageBox,
    QToolBar,
)
from graph_editor.graph_editor import GraphEditor
from immersion.domain_search_controller import DomainSearchController
from models.app_info import APP_NAME, MAIN_WINDOW_SIZE
from CPDAG.CPDAG import CPDAG
from screens.activity_log_screen import ActivityLogScreen
from screens.independencies_screen import IndependenciesScreen
from project.recent_projects import clear_recent_projects, recent_projects
from screens.dagitty_dialogs import DagittyExportDialog
from screens.project_dialogs import (
    check_dataset,
    new_project_from_dagitty,
    choose_dataset,
    new_project_from_dataset,
    open_project,
    save_project,
)
from screens.properties_screen import PropertiesScreen


class MainScreen(QMainWindow):
    projectClosed = Signal()  # File > Close Project: go back to the start screen

    # Starting size of the right dock column: its width, and the heights of
    # the Properties and CI docks (which share it)
    RIGHT_DOCKS_WIDTH = 380
    PROPERTIES_CI_HEIGHTS = (340, 400)
    TITLE_REFRESH_DELAY_MS = 200
    ACTIVITY_LOG_HEIGHT = 160

    def __init__(self, cpdag: CPDAG | None = None):
        super().__init__()

        self.resize(*MAIN_WINDOW_SIZE)
        self.savedState = None  # project.toDict() when last loaded / saved
        self.closingToStart = False

        self.graphEditor = GraphEditor()
        self.setCentralWidget(self.graphEditor)

        self.propertiesScreen = PropertiesScreen(self.graphEditor.editorScene)
        self.propertiesDock = QDockWidget("Properties", self)
        self.propertiesDock.setObjectName("propertiesDock")
        self.propertiesDock.setWidget(self.propertiesScreen)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.propertiesDock)

        self.independenciesScreen = IndependenciesScreen(self.graphEditor.editorScene)
        self.independenciesDock = QDockWidget("Conditional Independencies", self)
        self.independenciesDock.setWidget(self.independenciesScreen)
        self.addDockWidget(
            Qt.DockWidgetArea.RightDockWidgetArea, self.independenciesDock
        )
        # Properties on top, CI panel below it
        self.splitDockWidget(
            self.propertiesDock, self.independenciesDock, Qt.Orientation.Vertical
        )
        self.resizeDocks(
            [self.propertiesDock, self.independenciesDock],
            list(self.PROPERTIES_CI_HEIGHTS),
            Qt.Orientation.Vertical,
        )
        self.resizeDocks(
            [self.propertiesDock], [self.RIGHT_DOCKS_WIDTH], Qt.Orientation.Horizontal
        )

        # Under the canvas only, so the right dock column keeps its full height
        self.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)
        self.activityLogScreen = ActivityLogScreen(self)
        self.activityLogDock = QDockWidget("Activity Log", self)
        self.activityLogDock.setObjectName("activityLogDock")
        self.activityLogDock.setWidget(self.activityLogScreen)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.activityLogDock)
        self.resizeDocks(
            [self.activityLogDock], [self.ACTIVITY_LOG_HEIGHT], Qt.Orientation.Vertical
        )

        self.toolBar = QToolBar("Tools", self)
        self.toolBar.setObjectName("mainToolBar")
        self.toolBar.setMovable(False)
        self.toolBar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolBar)

        self.domainSearchAction = QAction("Domain Search", self)
        self.domainSearch = DomainSearchController(
            self.graphEditor.editorScene, self.domainSearchAction, self
        )
        self.domainSearchAction.triggered.connect(self.showActivityLog)
        # Not connected yet — the GES fix will be wired up later.
        self.gesFixAction = QAction("GES Fix", self)
        self.gesFixAction.setToolTip("Run GES fix")
        self.ciTestsAction = QAction("CI Tests", self)
        self.ciTestsAction.setToolTip(
            "Test every conditional independence the graph implies on the dataset"
        )
        self.ciTestsAction.triggered.connect(self.runCITests)

        self.toolBar.addAction(self.domainSearchAction)
        self.toolBar.addAction(self.ciTestsAction)
        self.toolBar.addAction(self.gesFixAction)

        self.buildFileMenu()

        viewMenu = self.menuBar().addMenu("View")
        viewMenu.addAction(self.propertiesDock.toggleViewAction())
        viewMenu.addAction(self.independenciesDock.toggleViewAction())
        viewMenu.addAction(self.activityLogDock.toggleViewAction())
        viewMenu.addAction(self.toolBar.toggleViewAction())

        self.datasetLabel = QLabel(self)
        self.statusBar().addPermanentWidget(self.datasetLabel)

        scene = self.graphEditor.editorScene
        scene.graphChanged.connect(self.updateTitle)
        # Moving nodes changes the project too. The scene repaints on every
        # frame of a drag, so the title is checked once the scene settles.
        self.titleTimer = QTimer(self)
        self.titleTimer.setSingleShot(True)
        self.titleTimer.setInterval(self.TITLE_REFRESH_DELAY_MS)
        self.titleTimer.timeout.connect(self.updateTitle)
        scene.changed.connect(self.titleTimer.start)

        self.setProject(cpdag if cpdag is not None else CPDAG())

    def buildFileMenu(self):
        fileMenu = self.menuBar().addMenu("File")
        # (label, shortcut, handler); None adds a separator
        entries = [
            ("New Empty Project", QKeySequence.StandardKey.New, self.newEmpty),
            ("New Project from Dataset…", None, self.newFromDataset),
            ("New Project from DAGitty…", None, self.newFromDagitty),
            ("Open Project…", QKeySequence.StandardKey.Open, self.openProject),
            "recent",
            None,
            ("Link Dataset…", None, self.linkDataset),
            ("Unlink Dataset", None, self.unlinkDataset),
            None,
            ("Save", QKeySequence.StandardKey.Save, self.save),
            ("Save As…", QKeySequence.StandardKey.SaveAs, self.saveAs),
            ("Export to DAGitty…", None, self.exportToDagitty),
            None,
            ("Close Project", QKeySequence.StandardKey.Close, self.closeProject),
            ("Exit", QKeySequence.StandardKey.Quit, self.close),
        ]
        for entry in entries:
            if entry is None:
                fileMenu.addSeparator()
                continue
            if entry == "recent":
                self.recentMenu = fileMenu.addMenu("Open Recent")
                self.recentMenu.aboutToShow.connect(self.fillRecentMenu)
                continue
            label, shortcut, handler = entry
            action = fileMenu.addAction(label)
            if shortcut is not None:
                action.setShortcut(shortcut)
            action.triggered.connect(handler)
            if handler == self.unlinkDataset:
                self.unlinkDatasetAction = action

    # --- Project state ---

    @property
    def cpdag(self) -> CPDAG:
        """The open project: the editor's graph, which knows its own file."""
        return self.graphEditor.editorScene.cpdag

    def setProject(self, cpdag: CPDAG):
        self.graphEditor.editorScene.setCPDAG(cpdag)
        self.markSaved()
        self.updateDatasetLabel()
        # After markSaved(), so locating a moved dataset counts as a change.
        # Deferred so the window is shown before any warning about it.
        QTimer.singleShot(0, self.checkDataset)

    def checkDataset(self):
        if check_dataset(self, self.cpdag):
            self.updateDatasetLabel()
            self.updateTitle()

    def updateDatasetLabel(self):
        self.unlinkDatasetAction.setEnabled(self.cpdag.dataset is not None)
        if self.cpdag.dataset_path is None:
            self.datasetLabel.setText("No dataset")
            self.datasetLabel.setToolTip("")
        else:
            missing = "" if self.cpdag.dataset_exists() else " (missing)"
            self.datasetLabel.setText(
                f"Dataset: {Path(self.cpdag.dataset_path).name}{missing}"
            )
            self.datasetLabel.setToolTip(self.cpdag.dataset_path)

    def markSaved(self):
        self.savedState = self.cpdag.to_dict()
        self.updateTitle()

    def isModified(self):
        if self.cpdag.path is None:
            # Never saved: anything worth keeping counts as a change
            return len(self.cpdag) > 0
        return self.cpdag.to_dict() != self.savedState

    def updateTitle(self):
        modified = "*" if self.isModified() else ""
        self.setWindowTitle(f"{self.cpdag.project_name}{modified} — {APP_NAME}")

    def confirmDiscard(self) -> bool:
        """Offer to save unsaved changes; False if the user cancels."""
        if not self.isModified():
            return True
        answer = QMessageBox.question(
            self,
            APP_NAME,
            f"Save the changes to '{self.cpdag.project_name}'?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QMessageBox.StandardButton.Discard

    # --- File menu ---

    def newEmpty(self):
        if self.confirmDiscard():
            self.setProject(CPDAG())

    def newFromDataset(self):
        if self.confirmDiscard():
            cpdag = new_project_from_dataset(self)
            if cpdag is not None:
                self.setProject(cpdag)

    def newFromDagitty(self):
        if self.confirmDiscard():
            cpdag = new_project_from_dagitty(self)
            if cpdag is not None:
                self.setProject(cpdag)

    def exportToDagitty(self):
        DagittyExportDialog(self.cpdag, self).exec()

    def fillRecentMenu(self):
        self.recentMenu.clear()
        paths = recent_projects()
        for path in paths:
            action = self.recentMenu.addAction(Path(path).stem)
            action.setToolTip(path)
            action.setStatusTip(path)
            action.triggered.connect(lambda _, p=path: self.openRecent(p))
        if not paths:
            self.recentMenu.addAction("No recent projects").setEnabled(False)
            return
        self.recentMenu.addSeparator()
        self.recentMenu.addAction("Clear Recent Projects", clear_recent_projects)

    def openRecent(self, path):
        if self.confirmDiscard():
            cpdag = open_project(self, path)
            if cpdag is not None:
                self.setProject(cpdag)

    def openProject(self):
        if self.confirmDiscard():
            cpdag = open_project(self)
            if cpdag is not None:
                self.setProject(cpdag)

    def linkDataset(self):
        choice = choose_dataset(self, list(self.cpdag.nodes))
        if choice is not None:
            self.graphEditor.editorScene.linkDataset(*choice)
            self.updateDatasetLabel()

    def unlinkDataset(self):
        self.graphEditor.editorScene.unlinkDataset()
        self.updateDatasetLabel()

    def save(self, saveAs=False) -> bool:
        if not save_project(self, self.cpdag, saveAs):
            return False
        self.markSaved()
        return True

    def saveAs(self):
        return self.save(saveAs=True)

    def runCITests(self):
        if self.cpdag.dataset is None:
            QMessageBox.information(
                self, APP_NAME, "Link a dataset (File menu) to run the CI tests."
            )
            return
        self.independenciesDock.show()
        self.independenciesDock.raise_()
        self.independenciesScreen.runAll()

    def showActivityLog(self):
        self.activityLogDock.show()
        self.activityLogDock.raise_()

    def closeProject(self):
        if self.confirmDiscard():
            self.closingToStart = True
            self.close()

    def closeEvent(self, event):
        if not self.closingToStart and not self.confirmDiscard():
            event.ignore()
            return
        self.independenciesScreen.stop(wait=True)
        super().closeEvent(event)
        if self.closingToStart:
            self.projectClosed.emit()


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    window = MainScreen()
    window.show()
    sys.exit(app.exec())

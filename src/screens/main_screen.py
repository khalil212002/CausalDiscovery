from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDockWidget, QMainWindow, QToolBar
from graph_editor.graph_editor import GraphEditor
from immersion.domain_search_controller import DomainSearchController
from models.app_info import APP_NAME, MAIN_WINDOW_SIZE
from screens.activity_log_screen import ActivityLogScreen
from screens.independencies_screen import IndependenciesScreen
from screens.properties_screen import PropertiesScreen


class MainScreen(QMainWindow):
    # Starting size of the right dock column: its width, and the heights of
    # the Properties and CI docks (which share it)
    RIGHT_DOCKS_WIDTH = 380
    PROPERTIES_CI_HEIGHTS = (340, 400)
    ACTIVITY_LOG_HEIGHT = 160

    def __init__(self):
        super().__init__()

        self.setWindowTitle(APP_NAME)
        self.resize(*MAIN_WINDOW_SIZE)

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

        self.toolBar.addAction(self.domainSearchAction)
        self.toolBar.addAction(self.gesFixAction)

        viewMenu = self.menuBar().addMenu("View")
        viewMenu.addAction(self.propertiesDock.toggleViewAction())
        viewMenu.addAction(self.independenciesDock.toggleViewAction())
        viewMenu.addAction(self.activityLogDock.toggleViewAction())
        viewMenu.addAction(self.toolBar.toggleViewAction())

    def showActivityLog(self):
        self.activityLogDock.show()
        self.activityLogDock.raise_()

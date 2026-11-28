from PySide6.QtWidgets import QApplication
from models.app_info import SPLASH_STEPS
from screens.splash_screen import SplashScreen
import sys


class App:
    """Switches between the start screen and a project's main window."""

    def __init__(self):
        from screens.start_screen import StartScreen

        self.mainScreen = None
        self.startScreen = StartScreen()
        self.startScreen.projectChosen.connect(self.openProject)

    def openProject(self, cpdag):
        from screens.main_screen import MainScreen

        self.mainScreen = MainScreen(cpdag)
        self.mainScreen.projectClosed.connect(self.showStart)
        self.mainScreen.show()
        self.startScreen.hide()

    def showStart(self):
        self.startScreen.show()
        self.mainScreen.deleteLater()
        self.mainScreen = None


if __name__ == "__main__":
    app = QApplication(sys.argv)
    splashScreen = SplashScreen()
    splashScreen.show()
    splashScreen.load(SPLASH_STEPS)

    causalitty = App()
    causalitty.startScreen.show()
    splashScreen.finish(causalitty.startScreen)
    sys.exit(app.exec())

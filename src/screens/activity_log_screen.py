"""A terminal-like panel showing what background work (Domain Search, ...) is
doing right now, and why a step failed.

Background code only writes to its logger (see models/activity_log.py). A
logging handler forwards each record through a Qt signal, so lines logged on
worker threads are added on the UI thread.
"""

import logging
import sys
import time
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import qtawesome as qta
from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPlainTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from models.activity_log import ACTIVITY_LOGGERS, SUCCESS
from models.ui_colors import LOG_ERROR, LOG_SUCCESS, LOG_TIMESTAMP, LOG_WARNING


class _LogBridge(QObject):
    # level, text, success; emitted on any thread, received on the UI thread
    record = Signal(int, str, bool)


class _QtLogHandler(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.bridge = _LogBridge()

    def emit(self, record):
        try:
            # The default format is the message, plus the traceback if any
            text = self.format(record)
            success = bool(getattr(record, "success", False))
            self.bridge.record.emit(record.levelno, text, success)
        except RuntimeError:
            pass  # the panel was deleted while the app was closing
        except Exception:
            self.handleError(record)


class ActivityLogScreen(QWidget):
    MAX_LINES = 5000
    CLEAR_ICON = "mdi6.delete-sweep-outline"
    CLEAR_ICON_SIZE = 18
    TIME_FORMAT = "%H:%M:%S"

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.text = QPlainTextEdit(self)
        self.text.setReadOnly(True)
        self.text.setFrameShape(QFrame.Shape.NoFrame)
        self.text.setMaximumBlockCount(self.MAX_LINES)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.text.setPlaceholderText(
            "Progress and errors from Domain Search appear here."
        )
        layout.addWidget(self.text, 1)

        buttons = QVBoxLayout()
        self.clearButton = QToolButton(self)
        self.clearButton.setAutoRaise(True)
        self.clearButton.setIconSize(QSize(self.CLEAR_ICON_SIZE, self.CLEAR_ICON_SIZE))
        self.clearButton.setToolTip("Clear the log")
        self.clearButton.clicked.connect(self.text.clear)
        buttons.addWidget(self.clearButton)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.setIcons()

        self.handler = _QtLogHandler()
        # Always queued, so lines keep their order whichever thread logs them
        self.handler.bridge.record.connect(
            self.addLine, Qt.ConnectionType.QueuedConnection
        )
        for name in ACTIVITY_LOGGERS:
            logger = logging.getLogger(name)
            logger.setLevel(logging.INFO)
            logger.addHandler(self.handler)
        self.destroyed.connect(lambda: _detach(self.handler))

    def setIcons(self):
        self.clearButton.setIcon(qta.icon(self.CLEAR_ICON))

    def addLine(self, level, text, success):
        if level >= logging.ERROR:
            color = LOG_ERROR
        elif level >= logging.WARNING:
            color = LOG_WARNING
        elif success:
            color = LOG_SUCCESS
        else:
            color = None
        body = escape(text)
        if color:
            body = f'<span style="color:{color}">{body}</span>'
        stamp = time.strftime(self.TIME_FORMAT)
        # pre-wrap keeps the line breaks and indentation of tracebacks
        self.text.appendHtml(
            f'<span style="white-space:pre-wrap">'
            f'<span style="color:{LOG_TIMESTAMP}">{stamp}</span>  {body}</span>'
        )
        scrollBar = self.text.verticalScrollBar()
        scrollBar.setValue(scrollBar.maximum())

    def changeEvent(self, event):
        # qtawesome caches icons in the old text color, so rebuild on light/dark change
        if event.type() == QEvent.Type.PaletteChange:
            qta.reset_cache()
            self.setIcons()
        super().changeEvent(event)


def _detach(handler):
    for name in ACTIVITY_LOGGERS:
        logging.getLogger(name).removeHandler(handler)


if __name__ == "__main__":
    import threading

    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    screen = ActivityLogScreen()
    screen.resize(700, 220)
    screen.show()

    def demo():
        log = logging.getLogger("decision_process.demo")
        log.info("smoking ↔ stress: searching PubMed for meta-analyses with both in the title...")
        time.sleep(0.5)
        log.warning("PubMed: HTTP 429, retrying in 1 s (retry 1 of 3).")
        time.sleep(0.5)
        log.info("smoking ↔ stress: done. smoking -> stress", extra=SUCCESS)
        try:
            1 / 0
        except ZeroDivisionError:
            log.exception("Unexpected error while analyzing 'a' and 'b'")
        log.error("a ↔ b: failed. The Gemini daily quota is used up.")

    threading.Thread(target=demo, daemon=True).start()
    sys.exit(app.exec())

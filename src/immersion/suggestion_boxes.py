"""Boxes shown in the Properties panel under the description box when the
selected arrow came from Domain Search: the decision and summary, and the
abstracts it was based on, one at a time."""

import sys
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import qtawesome as qta
from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from decision_process.edge_suggestion import EdgeSuggestion
from decision_process.pair_result import get_abstracts, get_relationship, get_summary
from models.domain_search import PUBMED_ARTICLE_URL


class TitledBox(QFrame):
    """Framed box with a bold title over scrollable rich text, styled like
    the Properties panel's description box."""

    def __init__(self, title, height, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFixedHeight(height)

        layout = QVBoxLayout(self)
        self.title = QLabel(title, self)
        font = QFont(self.title.font())
        font.setBold(True)
        self.title.setFont(font)
        layout.addWidget(self.title)

        self.text = QTextBrowser(self)
        self.text.setFrameShape(QFrame.Shape.NoFrame)
        self.text.viewport().setAutoFillBackground(False)  # blend into the box
        self.text.setOpenExternalLinks(True)  # PMIDs open in the browser
        self.text.document().setDocumentMargin(0)
        layout.addWidget(self.text, 1)

    def setHtml(self, html):
        self.text.setHtml(html)


class SummaryBox(TitledBox):
    """The Domain Search decision for the pair, then its summary."""

    def __init__(self, height, parent=None):
        super().__init__("Domain Search Summary", height, parent)

    def setSuggestion(self, suggestion: EdgeSuggestion):
        self.setHtml(
            f"<b>Decision:</b> {escape(get_relationship(suggestion))}"
            f"<p>{escape(get_summary(suggestion))}</p>"
        )


class AbstractsBox(QWidget):
    """The abstracts the decision was based on, one at a time, with
    previous / next buttons and an "n/total" counter under them."""

    PREVIOUS_ICON = "mdi6.chevron-left"
    NEXT_ICON = "mdi6.chevron-right"
    NAV_ICON_SIZE = 18

    def __init__(self, height, parent=None):
        super().__init__(parent)
        self.suggestion = None
        self.abstracts = []
        self.index = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.box = TitledBox("Abstracts", height, self)
        layout.addWidget(self.box)

        nav = QHBoxLayout()
        self.previousButton = self._navButton("Previous abstract", -1)
        self.nextButton = self._navButton("Next abstract", 1)
        self.counter = QLabel(self)
        self.counter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nav.addStretch(1)
        nav.addWidget(self.previousButton)
        nav.addWidget(self.counter)
        nav.addWidget(self.nextButton)
        nav.addStretch(1)
        layout.addLayout(nav)
        self.setIcons()

    def _navButton(self, tooltip, step):
        button = QToolButton(self)
        button.setAutoRaise(True)
        button.setIconSize(QSize(self.NAV_ICON_SIZE, self.NAV_ICON_SIZE))
        button.setToolTip(tooltip)
        button.clicked.connect(lambda: self.showAbstract(self.index + step))
        return button

    def setIcons(self):
        self.previousButton.setIcon(qta.icon(self.PREVIOUS_ICON))
        self.nextButton.setIcon(qta.icon(self.NEXT_ICON))

    def setSuggestion(self, suggestion: EdgeSuggestion):
        # The panel refreshes on every graph change; stay on the same
        # abstract while the same suggestion is shown
        if suggestion is self.suggestion:
            return
        self.suggestion = suggestion
        self.abstracts = get_abstracts(suggestion)
        self.showAbstract(0)

    def showAbstract(self, index):
        total = len(self.abstracts)
        self.index = max(0, min(index, total - 1))
        if total == 0:
            self.box.setHtml("<i>No abstracts.</i>")
            self.counter.setText("0/0")
        else:
            paper = self.abstracts[self.index]
            abstract = escape(paper.abstract).replace("\n", "<br>")
            self.box.setHtml(
                f"<b>{escape(paper.title)}</b><br>"
                f'PMID: <a href="{PUBMED_ARTICLE_URL.format(pmid=paper.pmid)}">'
                f"{escape(paper.pmid)}</a>"
                f"<p><i>{escape(paper.claim)}</i></p>"
                f"<p>{abstract}</p>"
            )
            self.counter.setText(f"{self.index + 1}/{total}")
        self.previousButton.setEnabled(self.index > 0)
        self.nextButton.setEnabled(self.index < total - 1)

    def changeEvent(self, event):
        # qtawesome caches icons in the old text color, so rebuild on light/dark change
        if event.type() == QEvent.Type.PaletteChange:
            qta.reset_cache()
            self.setIcons()
        super().changeEvent(event)


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication

    from decision_process.edge_suggestion import EdgeType, Evidence

    BOX_HEIGHT = 96

    app = QApplication(sys.argv)
    sample = EdgeSuggestion(
        "smoking",
        "lung cancer",
        EdgeType.DIRECTED,
        "smoking",
        "lung cancer",
        "Both meta-analyses find that smoking raises the risk of lung cancer.",
        [
            Evidence(str(n), f"Paper {n}", f"Claim {n}.", f"Abstract {n}.\n" * 8)
            for n in range(1, 4)
        ],
    )
    window = QWidget()
    layout = QVBoxLayout(window)
    summary = SummaryBox(BOX_HEIGHT)
    summary.setSuggestion(sample)
    abstracts = AbstractsBox(BOX_HEIGHT)
    abstracts.setSuggestion(sample)
    layout.addWidget(summary)
    layout.addWidget(abstracts)
    window.resize(380, 300)
    window.show()
    sys.exit(app.exec())

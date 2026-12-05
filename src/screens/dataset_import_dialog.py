import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from CPDAG.dataset import (
    Dataset,
    DatasetColumn,
    DatasetPreview,
    ProjectFileError,
    read_preview,
    validate_columns,
)
from models import ui_colors
from models.data_types import DATA_TYPE_LABELS, DataTypes
from models.project_info import DATASET_SEPARATOR_LABELS
from models.var_types import VarTypes


class DatasetImportDialog(QDialog):
    """Set up a dataset before it is used: its separator, whether the first
    row holds the column names, and for each column its name, data type,
    role, and the variable it holds (skipped, a new variable, or one of the
    graph's existing `nodes`, matched by name when possible)."""

    SIZE = (900, 520)
    SAMPLE_VALUES = 5  # preview values shown for each column

    COLUMN_VARIABLE = 0
    COLUMN_NAME = 1
    COLUMN_DATA_TYPE = 2
    COLUMN_ROLE = 3
    COLUMN_SAMPLE = 4
    HEADERS = ["Variable", "Column name", "Data type", "Role", "First values"]
    # Starting widths; every column can be resized by dragging its header
    COLUMN_WIDTHS = [170, 200, 140, 130]
    MIN_COLUMN_WIDTH = 60

    # Variable choices other than an existing node's id
    SKIP = "__skip__"
    NEW = "__new__"

    def __init__(self, preview: DatasetPreview, nodes=(), parent=None):
        super().__init__(parent)
        self.preview = preview
        self.nodes = sorted(nodes, key=lambda node: node.name.casefold())
        action = "Link Dataset" if self.nodes else "Import Dataset"
        self.setWindowTitle(f"{action}: {Path(preview.path).name}")
        self.resize(*self.SIZE)

        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.separatorCombo = QComboBox(self)
        for separator, label in DATASET_SEPARATOR_LABELS.items():
            self.separatorCombo.addItem(label, separator)
        form.addRow("Column separator:", self.separatorCombo)
        self.headerCheck = QCheckBox("The first row holds the column names", self)
        form.addRow("Header:", self.headerCheck)
        layout.addLayout(form)

        hint = QLabel(
            "Data types and the header were guessed from the first rows. "
            "Without a header, name the columns yourself. "
            + (
                "Columns named like a variable are linked to it; pick another "
                "variable, a new one, or Skip."
                if self.nodes
                else "Pick Skip for columns you don't need as variables."
            ),
            self,
        )
        hint.setWordWrap(True)
        hint.setEnabled(False)  # muted text
        layout.addWidget(hint)

        self.table = QTableWidget(0, len(self.HEADERS), self)
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(self.MIN_COLUMN_WIDTH)
        header.setStretchLastSection(True)
        for column, width in enumerate(self.COLUMN_WIDTHS):
            self.table.setColumnWidth(column, width)
        layout.addWidget(self.table, 1)

        self.errorLabel = QLabel(self)
        self.errorLabel.setWordWrap(True)
        self.errorLabel.setStyleSheet(f"color: {ui_colors.ERROR_TEXT};")
        layout.addWidget(self.errorLabel)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.okButton = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.okButton.setText("Link" if self.nodes else "Import")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.setPreview(preview, preview.guessHasHeader())
        self.separatorCombo.activated.connect(self.changeSeparator)
        self.headerCheck.toggled.connect(self.fillTable)
        self.table.itemChanged.connect(self.validate)

    def setPreview(self, preview, hasHeader):
        self.preview = preview
        self.separatorCombo.setCurrentIndex(
            max(0, self.separatorCombo.findData(preview.separator))
        )
        self.headerCheck.blockSignals(True)
        self.headerCheck.setChecked(hasHeader)
        self.headerCheck.blockSignals(False)
        self.fillTable()

    def changeSeparator(self):
        try:
            preview = read_preview(self.preview.path, self.separatorCombo.currentData())
        except ProjectFileError as e:
            self.errorLabel.setText(str(e))
            return
        self.setPreview(preview, preview.guessHasHeader())

    def fillTable(self):
        hasHeader = self.headerCheck.isChecked()
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for column in self.preview.defaultColumns(hasHeader, self.nodes):
            self._addRow(column, hasHeader)
        self.table.blockSignals(False)
        self.validate()

    def _addRow(self, column: DatasetColumn, hasHeader: bool):
        row = self.table.rowCount()
        self.table.insertRow(row)

        variable = QComboBox(self.table)
        variable.addItem("Skip", self.SKIP)
        variable.addItem("New variable", self.NEW)
        if self.nodes:
            variable.insertSeparator(variable.count())
        for node in self.nodes:
            variable.addItem(node.name, node.id)
        variable.setCurrentIndex(variable.findData(column.nodeId or self.NEW))
        self.table.setCellWidget(row, self.COLUMN_VARIABLE, variable)

        self.table.setItem(row, self.COLUMN_NAME, QTableWidgetItem(column.name))

        dataType = QComboBox(self.table)
        for value, label in DATA_TYPE_LABELS.items():
            dataType.addItem(label, value)
        dataType.setCurrentIndex(dataType.findData(column.dataType))
        self.table.setCellWidget(row, self.COLUMN_DATA_TYPE, dataType)

        role = QComboBox(self.table)
        for varType in VarTypes:
            role.addItem(str(varType).capitalize(), varType)
        role.setCurrentIndex(role.findData(column.varType))
        self.table.setCellWidget(row, self.COLUMN_ROLE, role)

        values = self.preview.values(column.index, hasHeader)[: self.SAMPLE_VALUES]
        sample = QTableWidgetItem(", ".join(values))
        sample.setFlags(Qt.ItemFlag.ItemIsEnabled)
        sample.setToolTip(sample.text())
        self.table.setItem(row, self.COLUMN_SAMPLE, sample)

        variable.currentIndexChanged.connect(
            lambda _, row=row: self.variableChanged(row)
        )

    def variableChanged(self, row):
        # Linking a column to a variable shows that variable's role and type
        choice = self.table.cellWidget(row, self.COLUMN_VARIABLE).currentData()
        node = next((node for node in self.nodes if node.id == choice), None)
        if node is not None:
            role = self.table.cellWidget(row, self.COLUMN_ROLE)
            role.setCurrentIndex(role.findData(node.varType))
            if node.dataType is not None:
                dataType = self.table.cellWidget(row, self.COLUMN_DATA_TYPE)
                dataType.setCurrentIndex(dataType.findData(node.dataType))
        self.validate()

    def columns(self) -> list[DatasetColumn]:
        columns = []
        for row in range(self.table.rowCount()):
            choice = self.table.cellWidget(row, self.COLUMN_VARIABLE).currentData()
            columns.append(
                DatasetColumn(
                    index=row,
                    name=self.table.item(row, self.COLUMN_NAME).text().strip(),
                    dataType=DataTypes(
                        self.table.cellWidget(row, self.COLUMN_DATA_TYPE).currentData()
                    ),
                    varType=VarTypes(
                        self.table.cellWidget(row, self.COLUMN_ROLE).currentData()
                    ),
                    include=choice != self.SKIP,
                    nodeId=None if choice in (self.SKIP, self.NEW) else choice,
                )
            )
        return columns

    def dataset(self) -> Dataset:
        names = [column.name for column in self.columns()]
        return self.preview.dataset(self.headerCheck.isChecked(), names)

    def validate(self):
        error = validate_columns(self.columns(), self.nodes)
        self.errorLabel.setText(error or "")
        self.okButton.setEnabled(error is None)


if __name__ == "__main__":
    import tempfile

    from PySide6.QtWidgets import QApplication

    from CPDAG.node import Node

    app = QApplication(sys.argv)
    path = Path(tempfile.mkdtemp()) / "data.csv"
    path.write_text("Age;smoking;bmi;group\n40;1;22.5;a\n55;0;31.2;b\n61;1;27.0;a\n")
    existing = [Node("age", VarTypes.EXPOSURE), Node("cancer", VarTypes.OUTCOME)]
    dialog = DatasetImportDialog(read_preview(str(path)), existing)
    if dialog.exec():
        print(dialog.dataset())
        for column in dialog.columns():
            print(column)

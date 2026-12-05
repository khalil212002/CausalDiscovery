"""The dataset linked to a project, and the preview used to import it.

Only the first rows of a file are ever read here, so datasets larger than
RAM can be imported. No UI code."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import csv
from dataclasses import dataclass, field

from models.data_types import CATEGORICAL_MAX_LEVELS, DataTypes
from models.project_info import (
    DATASET_PREVIEW_BYTES,
    DATASET_PREVIEW_ROWS,
    DATASET_SEPARATOR_LABELS,
    DEFAULT_COLUMN_PREFIX,
    IMPORTED_VAR_TYPE,
)
from models.var_types import VarTypes


class ProjectFileError(Exception):
    """A project or dataset file that can't be read."""


@dataclass
class Dataset:
    """How to read the dataset file: where it is, its column separator,
    whether its first row holds the column names, and the name of every
    column (from the header, or typed in by the user)."""

    path: str  # absolute
    separator: str = ","
    hasHeader: bool = True
    columnNames: list[str] = field(default_factory=list)

    def exists(self) -> bool:
        return Path(self.path).is_file()


@dataclass
class DatasetColumn:
    """One column of the dataset, as set up in the import dialog: skipped,
    linked to an existing variable (`nodeId`), or a new variable."""

    index: int  # position of the column in the file, from 0
    name: str
    dataType: DataTypes
    varType: VarTypes = IMPORTED_VAR_TYPE
    include: bool = True  # False: skipped, linked to no variable
    nodeId: str | None = None  # existing variable it is linked to


@dataclass
class DatasetPreview:
    """The first rows of a dataset file, as raw text."""

    path: str
    separator: str
    rows: list[list[str]]  # may start with the header row

    @property
    def columnCount(self) -> int:
        return len(self.rows[0])

    def guessHasHeader(self) -> bool:
        # A header row holds names, so a number in the first row means data
        return not any(is_number(value) for value in self.rows[0])

    def dataRows(self, hasHeader: bool) -> list[list[str]]:
        return self.rows[1:] if hasHeader else self.rows

    def columnNames(self, hasHeader: bool) -> list[str]:
        if hasHeader:
            return [value.strip() for value in self.rows[0]]
        return [f"{DEFAULT_COLUMN_PREFIX}{i + 1}" for i in range(self.columnCount)]

    def values(self, index: int, hasHeader: bool) -> list[str]:
        """Non-empty preview values of a column."""
        return [
            row[index].strip()
            for row in self.dataRows(hasHeader)
            if row[index].strip()
        ]

    def guessDataType(self, index: int, hasHeader: bool) -> DataTypes:
        values = self.values(index, hasHeader)
        if not values or not all(is_number(value) for value in values):
            return DataTypes.CATEGORICAL
        numbers = [float(value) for value in values]
        levels = len(set(numbers))
        # Whole numbers taking a few values that keep repeating, e.g. 0/1 or
        # a 1-5 scale. Repeats are required so a short preview of a count
        # (e.g. ages 40, 55) isn't taken for categories.
        repeated = levels <= 2 or len(numbers) >= 2 * levels
        if (
            all(number.is_integer() for number in numbers)
            and levels <= CATEGORICAL_MAX_LEVELS
            and repeated
        ):
            return DataTypes.CATEGORICAL
        return DataTypes.CONTINUOUS

    def defaultColumns(self, hasHeader: bool, nodes=()) -> list[DatasetColumn]:
        """Every column imported, guessing its data type. A column named like
        one of `nodes` (ignoring case) is linked to that existing variable
        and keeps its role and data type."""
        byName = {node.name.casefold(): node for node in nodes}
        columns = []
        for index, name in enumerate(self.columnNames(hasHeader)):
            column = DatasetColumn(index, name, self.guessDataType(index, hasHeader))
            node = byName.pop(name.casefold(), None)  # each variable once
            if node is not None:
                column.nodeId = node.id
                column.varType = node.varType
                column.dataType = node.dataType or column.dataType
            columns.append(column)
        return columns

    def dataset(self, hasHeader: bool, columnNames: list[str]) -> Dataset:
        return Dataset(
            str(Path(self.path).resolve()), self.separator, hasHeader, columnNames
        )


def is_number(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


def read_preview(path: str, separator: str | None = None) -> DatasetPreview:
    """Read the first rows of a CSV / TSV file, guessing its separator unless
    one is given."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as file:
            sample = file.read(DATASET_PREVIEW_BYTES)
            truncated = bool(file.read(1))
    except OSError as e:
        raise ProjectFileError(f"Can't open the dataset: {e.strerror}.") from e
    except UnicodeDecodeError as e:
        raise ProjectFileError("The dataset is not a UTF-8 text file.") from e

    lines = sample.splitlines()
    if truncated and lines:
        lines.pop()  # cut in the middle of a row
    lines = [line for line in lines if line.strip()][: DATASET_PREVIEW_ROWS + 1]
    if not lines:
        raise ProjectFileError("The dataset is empty.")

    if separator is None:
        try:
            separator = csv.Sniffer().sniff(
                "\n".join(lines), delimiters="".join(DATASET_SEPARATOR_LABELS)
            ).delimiter
        except csv.Error:
            separator = ","  # a single column, or nothing the sniffer knows

    rows = list(csv.reader(lines, delimiter=separator))
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]  # ragged rows
    return DatasetPreview(path, separator, rows)


def dataset_problem(dataset: Dataset) -> str | None:
    """Why a linked dataset no longer fits the project (e.g. the file was
    replaced and its columns moved), or None. Reads only its first rows."""
    if not dataset.exists():
        return f"The dataset was not found:\n{dataset.path}"
    try:
        preview = read_preview(dataset.path, dataset.separator)
    except ProjectFileError as e:
        return str(e)
    expected = len(dataset.columnNames)
    if expected and preview.columnCount != expected:
        return (
            f"The dataset now has {preview.columnCount} columns, but the "
            f"project expects {expected}."
        )
    if dataset.hasHeader and not preview.guessHasHeader():
        return "The dataset's first row no longer looks like column names."
    return None


def validate_columns(columns: list[DatasetColumn], nodes=()) -> str | None:
    """Why these columns can't be imported into a graph holding `nodes`, or
    None if they can."""
    included = [column for column in columns if column.include]
    if not included:
        return "Use at least one column."
    names = [column.name.strip() for column in columns]
    if any(not name for name in names):
        return "Every column needs a name."
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        return f"Column names must be unique: {', '.join(duplicates)}."

    linked = [column.nodeId for column in included if column.nodeId is not None]
    nodeNames = {node.id: node.name for node in nodes}
    twice = sorted({nodeNames[id] for id in linked if linked.count(id) > 1})
    if twice:
        return f"A variable can use only one column: {', '.join(twice)}."
    existing = set(nodeNames.values())
    clashes = sorted(
        column.name.strip()
        for column in included
        if column.nodeId is None and column.name.strip() in existing
    )
    if clashes:
        return (
            f"Already a variable: {', '.join(clashes)}. Link the column to it "
            "instead of making a new one."
        )
    return None


if __name__ == "__main__":
    import tempfile

    folder = Path(tempfile.mkdtemp())
    for text in ("age;smoking;bmi\n40;1;22.5\n55;0;31.2\n", "40\t1\t22.5\n55\t0\t31.2\n"):
        csv_path = folder / "data.csv"
        csv_path.write_text(text)
        preview = read_preview(str(csv_path))
        header = preview.guessHasHeader()
        print(repr(preview.separator), "header:", header)
        for column in preview.defaultColumns(header):
            print("  ", column)

"""Project files: their format, file dialogs filters and new-project defaults."""

from models.var_types import VarTypes

PROJECT_EXTENSION: str = ".causalitty"
PROJECT_FORMAT_VERSION: int = 1
PROJECT_FILE_FILTER: str = f"Causalitty projects (*{PROJECT_EXTENSION})"

# Name shown for a project that has never been saved
UNTITLED_PROJECT_NAME: str = "Untitled"

# Datasets that can be imported. Only a preview of their first rows is read,
# to guess the separator, the header and each column's data type.
DATASET_FILE_FILTER: str = "Datasets (*.csv *.tsv *.txt);;All files (*)"
DATASET_PREVIEW_ROWS: int = 100
DATASET_PREVIEW_BYTES: int = 256 * 1024  # never read more than this
# Column separators the preview can detect, with their names in the UI
DATASET_SEPARATOR_LABELS: dict[str, str] = {
    ",": "Comma (,)",
    ";": "Semicolon (;)",
    "\t": "Tab",
    "|": "Pipe (|)",
}

# Names given to the columns of a dataset without a header row: X1, X2...
DEFAULT_COLUMN_PREFIX: str = "X"

# Type given to every variable imported from a dataset
IMPORTED_VAR_TYPE: VarTypes = VarTypes.ADJUSTED

# Grid used to lay out imported variables: spacing between node centers and
# the position of the first one.
IMPORT_GRID_SPACING: tuple[int, int] = (180, 110)
IMPORT_GRID_ORIGIN: tuple[int, int] = (100, 60)

# Recent projects, kept in QSettings
SETTINGS_ORGANIZATION: str = "Causalitty"
RECENT_PROJECTS_KEY: str = "recentProjects"
MAX_RECENT_PROJECTS: int = 8

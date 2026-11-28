"""Data types of a dataset column: they choose the CI test used on it
(partial correlation for continuous data, Chi-squared for categorical)."""

from enum import StrEnum, auto


class DataTypes(StrEnum):
    CONTINUOUS = auto()
    CATEGORICAL = auto()


# Names shown in the UI for each data type.
DATA_TYPE_LABELS: dict[DataTypes, str] = {
    DataTypes.CONTINUOUS: "Continuous",
    DataTypes.CATEGORICAL: "Categorical",
}

# Shown for a variable with no data type (not in the dataset)
NO_DATA_TYPE_LABEL: str = "Not set"

# A numeric column with at most this many distinct values in the preview is
# guessed to be categorical (e.g. 0/1, Likert scales)
CATEGORICAL_MAX_LEVELS: int = 10

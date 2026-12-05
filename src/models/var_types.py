from enum import StrEnum, auto


class VarTypes(StrEnum):
    EXPOSURE = auto()
    OUTCOME = auto()
    ADJUSTED = auto()
    UNOBSERVED = auto()
    OTHER = auto()  # no role in the analysis (DAGitty: no attribute)

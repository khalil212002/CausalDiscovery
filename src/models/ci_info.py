"""Conditional independence tests: their settings and the names shown for them."""

from enum import StrEnum, auto


class CIMethods(StrEnum):
    PARTIAL_CORRELATION = auto()  # every variable continuous
    CHI_SQUARED = auto()  # every variable categorical
    PILLAI_TRACE = auto()  # continuous and categorical variables mixed


CI_METHOD_LABELS: dict[CIMethods, str] = {
    CIMethods.PARTIAL_CORRELATION: "Partial correlation",
    CIMethods.CHI_SQUARED: "Chi-squared",
    CIMethods.PILLAI_TRACE: "Pillai's trace (mixed data)",
}

# What the estimate shown for each test measures
CI_ESTIMATE_LABELS: dict[CIMethods, str] = {
    CIMethods.PARTIAL_CORRELATION: "partial correlation",
    CIMethods.CHI_SQUARED: "Cramér's V",
    CIMethods.PILLAI_TRACE: "partial eta-squared",
}

# A test passes (the data agrees with the independence) when its p-value is
# at least the significance level. The user can change it in the CI panel.
DEFAULT_SIGNIFICANCE: float = 0.05
SIGNIFICANCE_RANGE: tuple[float, float] = (0.001, 0.5)
SIGNIFICANCE_STEP: float = 0.01
SIGNIFICANCE_DECIMALS: int = 3

# Benjamini–Hochberg adjustment of the p-values for running many tests at
# once. On by default; the user can turn it off in the CI panel.
DEFAULT_ADJUST_P_VALUES: bool = True
ADJUSTMENT_LABEL: str = "Benjamini–Hochberg"

# Decimals shown for p-values and estimates in the CI panel
CI_RESULT_DECIMALS: int = 3

"""Test the conditional independencies a graph implies against its dataset,
with pgmpy's CI tests. No UI code.

The columns the tests need are loaded into memory at once (pgmpy works on a
DataFrame), so datasets larger than RAM aren't supported yet."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dataclasses import dataclass
from typing import Callable

import pandas as pd
from pgmpy.ci_tests import ChiSquare, Pearsonr, PillaiTrace
from scipy.stats import false_discovery_control
from sklearn.base import BaseEstimator
from sklearn.linear_model import LinearRegression, LogisticRegression

from CPDAG.dataset import Dataset, dataset_problem
from models.ci_info import CIMethods
from models.data_types import DataTypes

# The pgmpy test run for each method
PGMPY_TESTS = {
    CIMethods.PARTIAL_CORRELATION: Pearsonr,
    CIMethods.CHI_SQUARED: ChiSquare,
    CIMethods.PILLAI_TRACE: PillaiTrace,
}


class LinearResiduals(BaseEstimator):
    """Estimator given to pgmpy's Pillai's trace test. pgmpy uses one
    estimator for every variable: it calls predict() for continuous targets
    and predict_proba() for categorical ones, so this fits a linear or a
    logistic regression on demand. Linear models keep mixed tests in line
    with partial correlation; pgmpy's default random forests overfit and
    reject true independencies."""

    def fit(self, X, y):
        self.X_, self.y_ = X, y
        return self

    def predict(self, X):
        return LinearRegression().fit(self.X_, self.y_).predict(X)

    def predict_proba(self, X):
        return LogisticRegression().fit(self.X_, self.y_).predict_proba(X)


class CICancelled(Exception):
    """The user stopped the tests before they finished."""


@dataclass(frozen=True)
class CIVariable:
    """A variable as a test sees it: its dataset column and data type."""

    name: str
    column: int | None
    dataType: DataTypes | None


@dataclass(frozen=True)
class CITest:
    """x ⟂ y | z, as implied by the graph. Hashable: everything that
    decides the test's result is in it (except the dataset itself)."""

    x: CIVariable
    y: CIVariable
    z: tuple[CIVariable, ...] = ()

    @property
    def variables(self) -> tuple[CIVariable, ...]:
        return (self.x, self.y, *self.z)

    @property
    def label(self) -> str:
        given = f" | {', '.join(v.name for v in self.z)}" if self.z else ""
        return f"{self.x.name} ⟂ {self.y.name}{given}"

    @property
    def method(self) -> CIMethods:
        types = {v.dataType for v in self.variables}
        if types == {DataTypes.CONTINUOUS}:
            return CIMethods.PARTIAL_CORRELATION
        if types == {DataTypes.CATEGORICAL}:
            return CIMethods.CHI_SQUARED
        return CIMethods.PILLAI_TRACE

    def problem(self) -> str | None:
        """Why the test can't run, whatever the data."""
        unlinked = [v.name for v in self.variables if v.column is None]
        if unlinked:
            return f"Not linked to a dataset column: {', '.join(unlinked)}"
        untyped = [v.name for v in self.variables if v.dataType is None]
        if untyped:
            return f"No data type set: {', '.join(untyped)}"
        return None


@dataclass
class CIResult:
    """The outcome of one test. `error` is set when it couldn't run.
    `estimate` is pgmpy's effect size (see CI_ESTIMATE_LABELS)."""

    test: CITest
    method: CIMethods | None = None
    pValue: float | None = None
    statistic: float | None = None
    dof: int | None = None
    estimate: float | None = None
    rows: int = 0  # complete rows the test used
    error: str | None = None

    def passed(self, significance: float) -> bool | None:
        """True when the data agrees with the independence (the dependence
        isn't significant), None when the test couldn't run."""
        if self.pValue is None:
            return None
        return self.pValue >= significance


def adjusted_p_values(results: list[CIResult]) -> dict[CITest, float]:
    """Benjamini–Hochberg adjusted p-values of the results that have one, so
    running many tests doesn't make false failures likely. Results that
    couldn't run are left out of the family."""
    tested = [result for result in results if result.pValue is not None]
    if not tested:
        return {}
    adjusted = false_discovery_control([r.pValue for r in tested], method="bh")
    return {result.test: float(p) for result, p in zip(tested, adjusted)}


def ci_tests(cpdag) -> list[CITest]:
    """Every conditional independence the graph implies, as tests. Raises
    ValueError for a graph that can't be read as a CPDAG (see get_CIs)."""
    byName = {node.name: node for node in cpdag.nodes}

    def variable(name):
        node = byName[name]
        return CIVariable(name, node.column, node.dataType)

    # get_CIs() gives one variable on each side of an assertion
    return [
        CITest(
            variable(next(iter(assertion.event1))),
            variable(next(iter(assertion.event2))),
            tuple(variable(name) for name in sorted(assertion.event3)),
        )
        for assertion in cpdag.get_CIs()
    ]


def dataset_key(dataset: Dataset) -> tuple:
    """Identifies the dataset's current content, so cached results can be
    dropped when the file or how it's read changes."""
    try:
        info = Path(dataset.path).stat()
        version = (info.st_size, info.st_mtime_ns)
    except OSError:
        version = None
    return (dataset.path, dataset.separator, dataset.hasHeader, version)


def load_columns(dataset: Dataset, types: dict[int, DataTypes]) -> pd.DataFrame:
    """The given dataset columns, named by their index as text: numbers for
    continuous ones (other values become missing), categories otherwise."""
    frame = pd.read_csv(
        dataset.path,
        sep=dataset.separator,
        header=0 if dataset.hasHeader else None,
        names=list(range(len(dataset.columnNames))) if dataset.columnNames else None,
        usecols=sorted(types),
        dtype=str,
        encoding="utf-8-sig",
        skipinitialspace=True,
    )
    columns = {}
    for column, dataType in types.items():
        values = frame[column].str.strip().replace("", None)
        if dataType == DataTypes.CONTINUOUS:
            columns[str(column)] = pd.to_numeric(values, errors="coerce")
        else:
            columns[str(column)] = values.astype("category")
    return pd.DataFrame(columns)


def run_test(test: CITest, data: pd.DataFrame) -> CIResult:
    """Run one test with pgmpy on the loaded columns (see load_columns),
    using the rows where none of its variables is missing."""
    result = CIResult(test, test.method)
    names = [str(v.column) for v in test.variables]
    rows = data[names].dropna()
    for name in names:  # drop categories absent from these rows
        if isinstance(rows[name].dtype, pd.CategoricalDtype):
            rows[name] = rows[name].cat.remove_unused_categories()
    result.rows = len(rows)
    if len(rows) < len(names) + 3:
        result.error = f"Not enough complete rows ({len(rows)})"
        return result
    constant = [v.name for v, name in zip(test.variables, names) if rows[name].nunique() < 2]
    if constant:
        result.error = f"Takes a single value: {', '.join(constant)}"
        return result

    if test.method == CIMethods.PILLAI_TRACE:
        pgmpyTest = PillaiTrace(rows, estimator=LinearResiduals())
    else:
        pgmpyTest = PGMPY_TESTS[test.method](rows)
    try:
        pgmpyTest.run_test(names[0], names[1], names[2:])
    except Exception as e:  # pgmpy raises various errors on degenerate data
        result.error = f"pgmpy couldn't run the test: {e}"
        return result
    result.pValue = float(pgmpyTest.p_value_)
    result.statistic = float(pgmpyTest.statistic_)
    dof = getattr(pgmpyTest, "dof_", None)
    result.dof = None if dof is None else int(dof)
    # Pearsonr's statistic is the signed partial correlation
    estimate = (
        pgmpyTest.statistic_
        if test.method == CIMethods.PARTIAL_CORRELATION
        else getattr(pgmpyTest, "effect_size_", None)
    )
    result.estimate = None if estimate is None else float(estimate)
    return result


def run_tests(
    dataset: Dataset,
    tests: list[CITest],
    progress: Callable[[int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> list[CIResult]:
    """Load the columns the tests need and run each test. progress(done) is
    called after each test; when cancelled() returns True the run stops with
    CICancelled. Tests that can't run get a result with an error instead of
    raising."""
    results: dict[CITest, CIResult] = {}
    runnable = []
    for test in tests:
        problem = test.problem()
        if problem:
            results[test] = CIResult(test, test.method, error=problem)
        else:
            runnable.append(test)

    def ordered():
        return [results[test] for test in tests]

    if not runnable:
        return ordered()
    problem = dataset_problem(dataset)
    if problem is None:
        types = {v.column: v.dataType for test in runnable for v in test.variables}
        try:
            data = load_columns(dataset, types)
        except (OSError, ValueError, pd.errors.ParserError) as e:
            problem = f"Can't read the dataset: {e}"
    if problem:
        for test in runnable:
            results[test] = CIResult(test, test.method, error=problem)
        return ordered()

    for done, test in enumerate(runnable, 1):
        if cancelled is not None and cancelled():
            raise CICancelled()
        results[test] = run_test(test, data)
        if progress is not None:
            progress(done)
    return ordered()


if __name__ == "__main__":
    import tempfile

    import numpy as np

    # smoking -> tar -> cancer, a categorical chain a -> b -> c, and
    # a -> cancer to mix both kinds
    rng = np.random.default_rng(0)
    n = 2000
    a = rng.integers(0, 2, n)
    b = (a ^ (rng.random(n) < 0.2)).astype(int)
    c = (b ^ (rng.random(n) < 0.2)).astype(int)
    smoking = rng.normal(size=n)
    tar = smoking + rng.normal(size=n)
    cancer = tar + a + rng.normal(size=n)
    frame = pd.DataFrame(
        {"smoking": smoking, "tar": tar, "cancer": cancer,
         "a": np.where(a, "yes", "no"), "b": b, "c": c}
    )
    path = Path(tempfile.mkdtemp()) / "data.csv"
    frame.to_csv(path, index=False)
    dataset = Dataset(str(path), ",", True, list(frame.columns))

    def var(name, dataType):
        return CIVariable(name, list(frame.columns).index(name), dataType)

    C, D = DataTypes.CONTINUOUS, DataTypes.CATEGORICAL
    tests = [
        CITest(var("smoking", C), var("cancer", C), (var("tar", C), var("a", D))),  # holds
        CITest(var("smoking", C), var("cancer", C)),  # fails
        CITest(var("a", D), var("c", D), (var("b", D),)),  # holds
        CITest(var("a", D), var("c", D)),  # fails
        CITest(var("a", D), var("smoking", C)),  # holds
        CITest(var("a", D), var("cancer", C), (var("tar", C),)),  # fails
        CITest(CIVariable("u", None, C), var("tar", C)),  # unlinked: error
    ]
    results = run_tests(dataset, tests)
    adjusted = adjusted_p_values(results)
    for result in results:
        print(
            f"{result.test.label:30} {str(result.method):20} p={result.pValue} "
            f"p_bh={adjusted.get(result.test)} "
            f"est={result.estimate} n={result.rows} ok={result.passed(0.05)} "
            f"{result.error or ''}"
        )

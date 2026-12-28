"""Run reproducible assistant evaluations and calculate simple metrics."""

import json
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class EvaluationCase:
    """Hold one input and its expected result."""

    id: str
    category: str
    input: dict[str, object]
    expected: dict[str, object]


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    """Hold the comparison for one evaluation case."""

    id: str
    category: str
    passed: bool
    expected: dict[str, object]
    actual: dict[str, object]
    error: str | None = None


@dataclass(frozen=True, slots=True)
class CategoryMetric:
    """Summarize results for one dataset category."""

    total: int
    passed: int
    accuracy: float


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    """Return total and category metrics with case details."""

    total: int
    passed: int
    failed: int
    accuracy: float
    categories: dict[str, CategoryMetric]
    results: tuple[EvaluationResult, ...]

    def to_dict(self) -> dict[str, object]:
        """Convert the report into JSON-compatible data."""

        return asdict(self)

    def write_json(self, path: Path) -> None:
        """Write a report when a local evaluation needs an artifact."""

        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


EvaluationExecutor = Callable[[EvaluationCase], Mapping[str, object]]


def load_evaluation_cases(path: Path) -> tuple[EvaluationCase, ...]:
    """Load typed cases from one versioned JSON dataset."""

    raw_data: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, list):
        raise ValueError("The evaluation dataset must contain a list")
    cases: list[EvaluationCase] = []
    known_ids: set[str] = set()
    for raw_case in raw_data:
        if not isinstance(raw_case, dict):
            raise ValueError("Every evaluation case must be an object")
        case_id = raw_case.get("id")
        category = raw_case.get("category")
        case_input = raw_case.get("input")
        expected = raw_case.get("expected")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("Every evaluation case needs an ID")
        if case_id in known_ids:
            raise ValueError(f"Duplicate evaluation case ID: {case_id}")
        if not isinstance(category, str) or not category.strip():
            raise ValueError(f"Evaluation case {case_id} needs a category")
        if not isinstance(case_input, dict) or not isinstance(expected, dict):
            raise ValueError(
                f"Evaluation case {case_id} needs input and expected objects"
            )
        known_ids.add(case_id)
        cases.append(
            EvaluationCase(
                id=case_id,
                category=category,
                input=case_input,
                expected=expected,
            )
        )
    return tuple(cases)


def run_evaluations(
    cases: Sequence[EvaluationCase], executor: EvaluationExecutor
) -> EvaluationReport:
    """Execute cases and compare expected fields with actual fields."""

    results: list[EvaluationResult] = []
    category_totals: dict[str, list[bool]] = defaultdict(list)
    for case in cases:
        try:
            actual = dict(executor(case))
            passed = _contains_expected(actual, case.expected)
            error = None
        except Exception as caught:
            actual = {}
            passed = False
            error = type(caught).__name__
        category_totals[case.category].append(passed)
        results.append(
            EvaluationResult(
                id=case.id,
                category=case.category,
                passed=passed,
                expected=case.expected,
                actual=actual,
                error=error,
            )
        )

    total = len(results)
    passed_total = sum(result.passed for result in results)
    categories = {
        category: CategoryMetric(
            total=len(values),
            passed=sum(values),
            accuracy=_accuracy(sum(values), len(values)),
        )
        for category, values in sorted(category_totals.items())
    }
    return EvaluationReport(
        total=total,
        passed=passed_total,
        failed=total - passed_total,
        accuracy=_accuracy(passed_total, total),
        categories=categories,
        results=tuple(results),
    )


def _contains_expected(actual: object, expected: object) -> bool:
    """Check expected values while allowing extra safe result fields."""

    if isinstance(expected, dict):
        if not isinstance(actual, Mapping):
            return False
        return all(
            key in actual and _contains_expected(actual[key], value)
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return False
        return all(
            _contains_expected(item, wanted) for item, wanted in zip(actual, expected)
        )
    return actual == expected


def _accuracy(passed: int, total: int) -> float:
    """Return a stable four-decimal accuracy value."""

    return 0.0 if total == 0 else round(passed / total, 4)

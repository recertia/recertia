"""Practice curriculum `predicted_success` estimator (ADR-0015 improvement plane).

Counts episodic *index* rows of one task class (never case blobs) and returns the
Laplace-smoothed solve rate `predicted_success`. The definition is recorded in every
curriculum file through `estimator_version`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from contracts.failure import CLASSES_EXCLUDED_FROM_TRUST, FAILURE_CLASSES
from recertia.rsi.models import HYGIENE_REASON_FAILURE_CLASSES, HYGIENE_REASONS_UNMAPPED

ESTIMATOR_VERSION = (
    "practice-predicted-success-v1"
    "(laplace=(solved+1)/(attempts+2);min_attempts=5;band=[0.2,0.8] inclusive;"
    "count=task-attempt rows of the task_class over all history;"
    "failed counts only when its class, legacy hygiene reasons mapped at read time,"
    " counts toward trust;skip excluded classes,failed rows with no class,abandoned,"
    "duplicate/ok,approach rsi-hygiene,approach external:*)"
)
MIN_COUNTED_ATTEMPTS = 5
UNCALIBRATED_PREDICTED_SUCCESS = 0.5

_TRUST_COUNTING_CLASSES = frozenset(FAILURE_CLASSES) - CLASSES_EXCLUDED_FROM_TRUST
_HYGIENE_APPROACH = "rsi-hygiene"
_IMPORTED_APPROACH_PREFIX = "external:"


class IndexReader(Protocol):
    """The only episodic access the estimator needs."""

    def list_index(self) -> list[dict]: ...


@dataclass(frozen=True)
class PredictedSuccessEstimate:
    predicted_success: float
    attempts: int
    solved: int
    uncalibrated: bool
    estimator_version: str = ESTIMATOR_VERSION

    def as_fields(self) -> dict[str, Any]:
        return asdict(self)


UNCALIBRATED_ESTIMATE = PredictedSuccessEstimate(
    predicted_success=UNCALIBRATED_PREDICTED_SUCCESS,
    attempts=0,
    solved=0,
    uncalibrated=True,
)


def _is_task_attempt(row: Mapping[str, Any], task_class: str) -> bool:
    if row.get("task_class") != task_class:
        return False
    approach = row.get("approach")
    if isinstance(approach, str) and (
        approach == _HYGIENE_APPROACH or approach.startswith(_IMPORTED_APPROACH_PREFIX)
    ):
        return False
    return row.get("outcome") in ("solved", "failed")


def _failed_row_counts(row: Mapping[str, Any]) -> bool:
    failure_class = row.get("failure_class")
    if failure_class is None or failure_class in HYGIENE_REASONS_UNMAPPED:
        return False
    effective = HYGIENE_REASON_FAILURE_CLASSES.get(failure_class, failure_class)
    return effective in _TRUST_COUNTING_CLASSES


def estimate_predicted_success(
    rows: Iterable[Mapping[str, Any]], task_class: str
) -> PredictedSuccessEstimate:
    """Estimate `predicted_success` for `task_class` from episodic index rows."""

    attempts = 0
    solved = 0
    for row in rows:
        if not _is_task_attempt(row, task_class):
            continue
        if row.get("outcome") == "solved":
            attempts += 1
            solved += 1
        elif _failed_row_counts(row):
            attempts += 1
    if attempts < MIN_COUNTED_ATTEMPTS:
        return PredictedSuccessEstimate(
            predicted_success=UNCALIBRATED_PREDICTED_SUCCESS,
            attempts=attempts,
            solved=solved,
            uncalibrated=True,
        )
    return PredictedSuccessEstimate(
        predicted_success=round((solved + 1) / (attempts + 2), 4),
        attempts=attempts,
        solved=solved,
        uncalibrated=False,
    )


def estimate_from_index(episodic: IndexReader | None, task_class: str) -> PredictedSuccessEstimate:
    """Estimate from `episodic.list_index()`; with no index, the uncalibrated 0.5."""

    if episodic is None:
        return UNCALIBRATED_ESTIMATE
    return estimate_predicted_success(episodic.list_index(), task_class)

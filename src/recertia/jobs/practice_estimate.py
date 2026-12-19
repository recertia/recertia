"""Practice curriculum `predicted_success` estimator and band filter (ADR-0015).

Counts episodic *index* rows of one task class (never case blobs), returns the
Laplace-smoothed solve rate `predicted_success`, and enforces the inclusive
`[0.2, 0.8]` practice band on calibrated cluster items.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path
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
BAND_LOW = 0.2
BAND_HIGH = 0.8
SELECTION_FILENAME = "_selection.json"
ORDERING_NEAREST_HALF = (
    "nearest_to_0.5_first"
    "(|p-0.5| ascending on unrounded p; n_runs descending; signature ascending;"
    " task_class ascending)"
)
ORDERING_INPUT = "input_order"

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


@dataclass(frozen=True)
class PracticeSelection:
    selection_reason: str
    dropped_count: int
    estimator_version: str = ESTIMATOR_VERSION
    ordering: str = ORDERING_INPUT
    files: tuple[str, ...] = ()
    items: tuple[dict[str, Any], ...] = ()

    def as_fields(self) -> dict[str, Any]:
        fields = asdict(self)
        fields["files"] = list(self.files)
        fields["items"] = [dict(item) for item in self.items]
        return fields

    def with_emitted(self, proposals: Sequence[Any]) -> PracticeSelection:
        """Return a copy listing the emitted proposals, in emitted order, with estimates."""

        files: list[str] = []
        items: list[dict[str, Any]] = []
        for proposal in proposals:
            name = f"{proposal.skill_id}.json"
            body = json.loads(
                Path(proposal.payload["curriculum_path"]).read_text(encoding="utf-8")
            )
            item: dict[str, Any] = {"file": name}
            for key in ("task_class", "signature", "reason"):
                if key in body:
                    item[key] = body[key]
            for key in ("predicted_success", "attempts", "solved", "uncalibrated"):
                item[key] = body[key]
            files.append(name)
            items.append(item)
        return PracticeSelection(
            selection_reason=self.selection_reason,
            dropped_count=self.dropped_count,
            estimator_version=self.estimator_version,
            ordering=self.ordering,
            files=tuple(files),
            items=tuple(items),
        )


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


def distance_to_half(estimate: PredictedSuccessEstimate) -> Fraction:
    """Exact Q10 ordering distance `|p - 0.5|` on the unrounded p (Q8: compare unrounded).

    Returned as an exact `Fraction` so items that are exactly equidistant from 0.5
    (for example 0.3 and 0.7) tie and fall through to the tie-breaks, instead of
    being split by binary-float rounding.
    """

    if estimate.uncalibrated:
        return Fraction(0)
    denominator = estimate.attempts + 2
    return Fraction(abs(2 * (estimate.solved + 1) - denominator), 2 * denominator)


def in_practice_band(estimate: PredictedSuccessEstimate) -> bool:
    """Keep uncalibrated items and calibrated items with unrounded p in [0.2, 0.8]."""

    if estimate.uncalibrated:
        return True
    raw = (estimate.solved + 1) / (estimate.attempts + 2)
    return BAND_LOW <= raw <= BAND_HIGH


def filter_clusters_by_band(
    eligible_rows: Iterable[Any],
    episodic: IndexReader | None = None,
) -> tuple[list[tuple[Any, PredictedSuccessEstimate]], int]:
    """Estimate each cluster and drop calibrated items outside [0.2, 0.8] inclusive.

    Reads `episodic.list_index()` at most once. Returns `(kept_pairs, dropped_count)`.
    """

    rows = list(eligible_rows)
    if not rows:
        return [], 0
    index_rows = episodic.list_index() if episodic is not None else None
    cache: dict[str, PredictedSuccessEstimate] = {}
    kept: list[tuple[Any, PredictedSuccessEstimate]] = []
    dropped = 0
    for row in rows:
        task_class = getattr(row, "task_class", "unknown")
        if task_class not in cache:
            cache[task_class] = (
                UNCALIBRATED_ESTIMATE
                if index_rows is None
                else estimate_predicted_success(index_rows, task_class)
            )
        estimate = cache[task_class]
        if in_practice_band(estimate):
            kept.append((row, estimate))
        else:
            dropped += 1
    return kept, dropped


def write_selection_record(curriculum_dir: Path, selection: PracticeSelection) -> Path:
    """Write `_selection.json` in `curriculum_dir` with selection metadata.

    Writes a temp file in the same directory and replaces the record atomically.
    """

    curriculum_dir.mkdir(parents=True, exist_ok=True)
    path = curriculum_dir / SELECTION_FILENAME
    text = json.dumps(selection.as_fields(), indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        dir=curriculum_dir, prefix=f".{SELECTION_FILENAME}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return path

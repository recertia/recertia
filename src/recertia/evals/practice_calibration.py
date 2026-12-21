"""Offline calibration eval hook for practice curricula (fixtures only).

Scores the `predicted_success` written in practice curriculum files against per-item
practice outcomes supplied as a fixture, and reports the share of emitted items inside
the practice band and the stability of the emitted order across curriculum snapshots.

Nothing in the runtime produces per-item practice outcomes today, so this module only
reads files and fixture data: it never writes, and it changes no curriculum output.
Outcomes are joined to items strictly by per-item identity (the curriculum file name or
the item's `skill_id`), never by `task_class`: task-class outcomes are the estimator's
own inputs, so a task-class join would make the score circular.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from recertia.evals.statistics import brier_score

SELECTION_FILENAME = "_selection.json"
CALIBRATION_OK = "ok"
CALIBRATION_UNAVAILABLE = "unavailable"
BAND_LOW = Fraction(1, 5)
BAND_HIGH = Fraction(4, 5)
BIN_COUNT = 5

@dataclass(frozen=True)
class CurriculumItem:
    """One curriculum item emitted in a run, in emitted order."""

    file: str
    skill_id: str
    predicted_success: float
    task_class: str | None
    attempts: int | None
    solved: int | None
    uncalibrated: bool | None

    def unrounded_success(self) -> Fraction:
        """Unrounded estimate: the Laplace ratio from the recorded counts when present."""

        if self.uncalibrated:
            return Fraction(1, 2)
        if self.attempts is not None and self.solved is not None:
            return Fraction(self.solved + 1, self.attempts + 2)
        return Fraction(str(self.predicted_success))


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _optional_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def load_emitted_items(curriculum_dir: str | Path) -> list[CurriculumItem]:
    """Load the items listed in `_selection.json` `files`, in emitted order.

    Files on disk that are not listed (stale files from earlier runs) are ignored.
    """

    root = Path(curriculum_dir)
    selection = _read_json(root / SELECTION_FILENAME)
    items: list[CurriculumItem] = []
    for name in selection.get("files", []):
        body = _read_json(root / name)
        predicted = body.get("predicted_success")
        if not isinstance(predicted, (int, float)) or isinstance(predicted, bool):
            raise ValueError(f"{name}: predicted_success missing or not a number")
        task_class = body.get("task_class")
        uncalibrated = body.get("uncalibrated")
        items.append(
            CurriculumItem(
                file=str(name),
                skill_id=str(body.get("skill_id") or Path(name).stem),
                predicted_success=float(predicted),
                task_class=task_class if isinstance(task_class, str) else None,
                attempts=_optional_int(body.get("attempts")),
                solved=_optional_int(body.get("solved")),
                uncalibrated=uncalibrated if isinstance(uncalibrated, bool) else None,
            )
        )
    return items


def _outcome_index(
    outcomes: Any,
) -> dict[str, bool]:
    """Normalise a fixture to `{per-item id: solved}`. Only `file`/`skill_id` keys are read."""

    index: dict[str, bool] = {}
    if outcomes is None:
        return index
    pairs: list[tuple[Any, Any]] = []
    if isinstance(outcomes, Mapping):
        pairs = list(outcomes.items())
    elif isinstance(outcomes, Sequence) and not isinstance(outcomes, (str, bytes)):
        for record in outcomes:
            if not isinstance(record, Mapping):
                continue
            # Records without a per-item id (for example keyed only by task_class) are ignored.
            key = record.get("file", record.get("skill_id"))
            if key is not None:
                pairs.append((key, record.get("outcome")))
    for key, value in pairs:
        if not isinstance(key, str) or value not in (True, False, 0, 1):
            continue
        ident = key[:-5] if key.endswith(".json") else key
        index[ident] = bool(value)
    return index


def _match(item: CurriculumItem, index: Mapping[str, bool]) -> bool | None:
    for ident in (item.file[:-5] if item.file.endswith(".json") else item.file, item.skill_id):
        if ident in index:
            return index[ident]
    return None


def bin_index(predicted: float) -> int:
    """Index of the equal-width bin holding `predicted`.

    Bins are `[0, 0.2), [0.2, 0.4), [0.4, 0.6), [0.6, 0.8), [0.8, 1.0]`: lower edge
    inclusive, upper edge exclusive, and the last bin also includes 1.0. The value is
    compared exactly (via `Fraction(str(p))`), so a stored 0.2 lands in the second bin.
    """

    value = Fraction(str(predicted))
    if not 0 <= value <= 1:
        raise ValueError(f"predicted_success out of [0, 1]: {predicted}")
    return min(int(value * BIN_COUNT), BIN_COUNT - 1)


def _bins(pairs: Sequence[tuple[float, bool]]) -> list[dict[str, Any]]:
    bins: list[dict[str, Any]] = []
    for i in range(BIN_COUNT):
        low = Fraction(i, BIN_COUNT)
        high = Fraction(i + 1, BIN_COUNT)
        members = [(p, y) for p, y in pairs if bin_index(p) == i]
        bins.append(
            {
                "lower": float(low),
                "upper": float(high),
                "upper_inclusive": i == BIN_COUNT - 1,
                "count": len(members),
                "mean_predicted": (sum(p for p, _ in members) / len(members)) if members else None,
                "observed_rate": (sum(1 for _, y in members if y) / len(members)) if members else None,
            }
        )
    return bins


def _score(pairs: Sequence[tuple[float, bool]]) -> dict[str, Any]:
    return {
        "n": len(pairs),
        "brier": brier_score([p for p, _ in pairs], [y for _, y in pairs]) if pairs else None,
        "bins": _bins(pairs),
    }


def band_share(items: Sequence[CurriculumItem]) -> float | None:
    """Fraction of emitted items whose unrounded estimate is in [0.2, 0.8] inclusive."""

    if not items:
        return None
    inside = sum(1 for item in items if BAND_LOW <= item.unrounded_success() <= BAND_HIGH)
    return inside / len(items)


def order_stability(orders: Sequence[Sequence[str]]) -> dict[str, Any]:
    """Compare emitted file orders across snapshots of the same input.

    `status` is `"unavailable"` with fewer than two snapshots, `"stable"` when every
    snapshot lists the same files in the same order, and `"unstable"` otherwise.
    """

    lists = [list(order) for order in orders]
    if len(lists) < 2:
        status = CALIBRATION_UNAVAILABLE
    elif all(order == lists[0] for order in lists[1:]):
        status = "stable"
    else:
        status = "unstable"
    return {"status": status, "snapshots": len(lists), "orders": lists}


def practice_calibration_report(
    curriculum_dir: str | Path,
    outcomes: Any = None,
    *,
    rerun_dirs: Sequence[str | Path] = (),
) -> dict[str, Any]:
    """Report calibration, band share and order stability for a planted curriculum.

    `outcomes` is a fixture keyed by curriculum file name or `skill_id` (a mapping, or
    records with `file`/`skill_id` and a boolean `outcome`). Calibration `status` is
    `"unavailable"` when no outcome joins to an emitted item by per-item identity.
    `rerun_dirs` are further curriculum directories produced from the same input; order
    stability compares their emitted order with `curriculum_dir`'s.
    """

    items = load_emitted_items(curriculum_dir)
    index = _outcome_index(outcomes)
    pairs: list[tuple[float, bool]] = []
    by_class: dict[str | None, list[tuple[float, bool]]] = {}
    unmatched: list[str] = []
    for item in items:
        outcome = _match(item, index)
        if outcome is None:
            unmatched.append(item.file)
            continue
        pairs.append((item.predicted_success, outcome))
        by_class.setdefault(item.task_class, []).append((item.predicted_success, outcome))

    scored = _score(pairs)
    calibration = {
        "status": CALIBRATION_OK if pairs else CALIBRATION_UNAVAILABLE,
        "n_scored": scored["n"],
        "brier": scored["brier"],
        "bins": scored["bins"],
        "by_task_class": {
            (task_class if task_class is not None else ""): _score(group)
            for task_class, group in sorted(by_class.items(), key=lambda kv: kv[0] or "")
        },
        "unmatched_items": unmatched,
    }
    inside = sum(1 for item in items if BAND_LOW <= item.unrounded_success() <= BAND_HIGH)
    orders = [[item.file for item in items]]
    orders.extend([item.file for item in load_emitted_items(d)] for d in rerun_dirs)
    return {
        "calibration": calibration,
        "emitted_count": len(items),
        "in_band_count": inside,
        "band_share": band_share(items),
        "order_stability": order_stability(orders),
    }


__all__ = [
    "CurriculumItem",
    "band_share",
    "bin_index",
    "load_emitted_items",
    "order_stability",
    "practice_calibration_report",
]

"""Promote a skill to ``approved`` only after its golden regression gate passes (specs §8).

The regression runner's log is the evidence — recorded on ``SkillStatus.certification`` —
not a note in a PR description. M4: the gate may run the full task-class harness.

A golden-gate refusal (golden gate, predecessor non-regression, or gate error) MUST record
every failing fixture id, with path and detail, in an operator/T3-only audit sink that
proposers cannot read. With no usable sink the gate MUST NOT run and promotion is refused.
The proposer-visible error MUST be decision-only: the decision, the refusal kind, a count
of failing fixtures, the caller-supplied skill id and version, and an opaque random audit
reference. It MUST NOT carry fixture ids or names, paths, inputs, criteria or expected
outputs.

Successor versions additionally run every golden fixture the predecessor passed. A candidate
that still "solves" its own fixture but fails a predecessor fixture is a non-regression
refusal — competence compounds; it does not replace. Predecessor fixtures are judged by the
predecessor's recorded certification criteria (specs §15.3). The baseline is the latest
prior version of the same skill that was ever approved, whatever its lifecycle now is; a
declared ``supersedes`` is checked as well and must name an existing lower version. When the
candidate's criteria differ from a predecessor's, its own fixtures must also pass that
predecessor's criteria. A predecessor whose criteria cannot be loaded, or a self or forward
``supersedes``, refuses promotion.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from contracts.skill import SkillVersion
from contracts.status import Certification, SkillStatus
from recertia.memory.procedural.active_set import assign_active_on_approval
from recertia.memory.procedural.lint import lint_skill
from recertia.memory.procedural.store import SkillStore
from recertia.ports.orchestration import GateRunner
from recertia.review.gate import discover_golden, discover_version_golden


class PromotionWriter:
    """The only promotion path that persists ``lifecycle=approved``."""

    def __init__(self, store: SkillStore) -> None:
        self._store = store

    def write(self, status: SkillStatus) -> Path:
        if status.lifecycle != "approved":
            raise PromotionError(f"PromotionWriter refuses lifecycle={status.lifecycle!r}")
        return self._store._write_status_unchecked(status)


REFUSAL_GOLDEN_GATE = "golden_gate"
REFUSAL_PREDECESSOR = "predecessor_non_regression"
REFUSAL_GATE_ERROR = "gate_error"
REFUSAL_AUDIT_UNAVAILABLE = "audit_unavailable"
REFUSAL_PREDECESSOR_CRITERIA_MISSING = "predecessor_criteria_missing"
REFUSAL_SUPERSEDES_SELF = "supersedes_self_reference"
REFUSAL_SUPERSEDES_FORWARD = "supersedes_forward_reference"


class PredecessorError(Exception):
    """The predecessor cannot be established; promotion is refused."""

    refusal_kind: str


class PredecessorCriteriaMissing(PredecessorError):
    """A predecessor exists but its certification criteria cannot be loaded."""

    refusal_kind = REFUSAL_PREDECESSOR_CRITERIA_MISSING


class SupersedesSelfReference(PredecessorError):
    """The declared ``supersedes`` is the candidate's own version."""

    refusal_kind = REFUSAL_SUPERSEDES_SELF


class SupersedesForwardReference(PredecessorError):
    """The declared ``supersedes`` is a higher version than the candidate."""

    refusal_kind = REFUSAL_SUPERSEDES_FORWARD


def criteria_weakened(predecessor: SkillVersion, candidate: SkillVersion) -> bool:
    """Specs §15.3: a required predecessor criterion is removed, lowered or changed."""

    kept = {
        c.id: c.model_dump(exclude={"sensitivity_proof"})
        for c in candidate.certification_criteria
        if c.is_required
    }
    return any(
        kept.get(c.id) != c.model_dump(exclude={"sensitivity_proof"})
        for c in predecessor.certification_criteria
        if c.is_required
    )


class PromotionAuditSink(Protocol):
    """Operator-only store for refusal detail (``recertia.review.promotion_audit``)."""

    def record(self, entry: Mapping[str, Any]) -> str: ...


class PromotionError(Exception):
    """Golden gate failed, or the skill is not yet eligible for approval.

    Proposer-facing and decision-only (REC-009): a gate refusal carries the refusal kind,
    the number of failing fixtures and an opaque ``audit_ref``. Fixture ids, golden paths,
    log paths, inputs and criteria go only to the operator audit sink. With no usable sink
    the refusal kind is ``audit_unavailable`` and the gate does not run.
    """

    def __init__(
        self,
        message: str,
        *,
        refusal_kind: str | None = None,
        failing_count: int = 0,
        audit_ref: str | None = None,
    ) -> None:
        super().__init__(message)
        self.refusal_kind = refusal_kind
        self.failing_count = failing_count
        self.audit_ref = audit_ref

    def decision(self) -> dict[str, Any]:
        """The proposer-visible decision, for job records and HTTP bodies."""

        return {
            "decision": "refused",
            "refusal_kind": self.refusal_kind,
            "failing_count": self.failing_count,
            "audit_ref": self.audit_ref,
        }


def promote_to_approved(
    store: SkillStore,
    skill_id: str,
    version: int,
    *,
    golden_dir: Path | None = None,
    golden_root: Path | None = None,
    runs_root: Path,
    log_dir: Path,
    audit: PromotionAuditSink | None,
    model_validated_on: str = "m1-seed",
    tool_fingerprint: dict[str, str] | None = None,
    repo_root: Path | None = None,
    require_task_class_gate: bool = False,
    factory: object | None = None,
    executor: object | None = None,
    gate: GateRunner | None = None,
) -> SkillStatus:
    """Run golden regression; on pass, write ``lifecycle=approved`` and the log ref.

    Prefer ``golden_root`` + task-class harness when ``require_task_class_gate`` is set (M4).
    Otherwise a single ``golden_dir`` preserves the M1 seed-promotion path.

    ``self_distilled`` versions are approved but stay inactive until live-mix admission
    (contribution evidence); human-authored and mined versions go active on approval.

    A gate refusal raises a decision-only :class:`PromotionError`. Its full detail goes to
    ``audit`` (operator-only); the log in ``log_dir`` holds the decision only. ``audit`` is
    required and fails closed: ``None`` refuses before anything runs, and a sink that
    cannot record the refusal turns it into an ``audit_unavailable`` refusal.
    """

    if audit is None:
        raise _audit_unavailable(skill_id, version, "the golden gate did not run")
    ver = store.get_version(skill_id, version)
    status = store.get_status(skill_id, version)
    stats = store.get_stats(skill_id, version)

    candidate_status = status.model_copy(update={"lifecycle": "candidate"})
    violations = lint_skill(ver, candidate_status, stats, store=store)
    if violations:
        raise PromotionError(f"skill not eligible for approval: {violations}")

    from recertia.memory.procedural.applicability import refuse_if_inapplicable

    applicability = refuse_if_inapplicable(ver, store=store)
    if not applicability.ok:
        reasons = [r.message for r in applicability.reasons]
        raise PromotionError(f"applicability gate refused {skill_id}@v{version}: {reasons}")

    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{skill_id}-v{version}.json"

    try:
        preds = predecessor_versions(store, ver)
    except PredecessorError as exc:
        audit_ref = _record_refusal(
            audit,
            {
                "skill_id": skill_id,
                "version": version,
                "refusal_kind": exc.refusal_kind,
                "detail": str(exc),
            },
        )
        _write_refusal_log(log_path, exc.refusal_kind, 0, audit_ref)
        raise PromotionError(
            _refusal_message("predecessor lookup", skill_id, version, None, audit_ref),
            refusal_kind=exc.refusal_kind,
            audit_ref=audit_ref,
        ) from None

    extra_dirs: list[Path] = []
    for pred in preds:
        for path in _predecessor_golden_dirs(
            store,
            ver,
            pred,
            golden_root=golden_root,
            golden_dir=golden_dir,
            log_dir=log_dir,
            repo_root=repo_root,
        ):
            if path not in extra_dirs:
                extra_dirs.append(path)
    judges = _distinct_criteria_judges(ver, preds)

    gate_error: str | None = None
    try:
        report = _run_regression(
            ver,
            golden_dir=golden_dir,
            golden_root=golden_root,
            runs_root=runs_root,
            require_task_class_gate=require_task_class_gate,
            extra_golden_dirs=extra_dirs if not judges else [],
            factory=factory,
            executor=executor,
            gate=gate,
        )
        judged = [report]
        for judge in judges:
            judged.append(
                _run_regression(
                    judge,
                    golden_dir=golden_dir,
                    golden_root=golden_root,
                    runs_root=runs_root,
                    require_task_class_gate=require_task_class_gate,
                    extra_golden_dirs=extra_dirs,
                    factory=factory,
                    executor=executor,
                    gate=gate,
                )
            )
    except (ValueError, OSError) as exc:
        # The message can name fixture paths or echo fixture contents (JSON and model
        # validation errors); it goes to the operator sink only.
        gate_error = f"{type(exc).__name__}: {exc}"
    if gate_error is not None:
        audit_ref = _record_refusal(
            audit,
            {
                "skill_id": skill_id,
                "version": version,
                "refusal_kind": REFUSAL_GATE_ERROR,
                "detail": gate_error,
            },
        )
        _write_refusal_log(log_path, REFUSAL_GATE_ERROR, 0, audit_ref)
        raise PromotionError(
            _refusal_message("golden gate error", skill_id, version, None, audit_ref),
            refusal_kind=REFUSAL_GATE_ERROR,
            audit_ref=audit_ref,
        )

    regressions = _predecessor_regressions(extra_dirs, judged[-1])
    for later in judged[1:]:
        for r in later.results:
            name = Path(r.golden_path).name or r.skill_id
            if not r.passed and name not in regressions:
                regressions.append(name)
    if not report.all_passed or regressions:
        failing = [
            Path(r.golden_path).name or r.skill_id for r in report.results if not r.passed
        ]
        for name in regressions:
            if name not in failing:
                failing.append(name)
        kind = REFUSAL_PREDECESSOR if regressions else REFUSAL_GOLDEN_GATE
        label = "predecessor non-regression" if regressions else "golden gate"
        audit_ref = _record_refusal(
            audit,
            {
                "skill_id": skill_id,
                "version": version,
                "refusal_kind": kind,
                "failing_fixtures": failing,
                "results": [row for each in judged for row in _report_rows(each)],
                "detail": f"predecessor regressions={regressions}" if regressions else "",
            },
        )
        _write_refusal_log(log_path, kind, len(failing), audit_ref)
        raise PromotionError(
            _refusal_message(label, skill_id, version, len(failing), audit_ref),
            refusal_kind=kind,
            failing_count=len(failing),
            audit_ref=audit_ref,
        )

    log_path.write_text(_report_json(report), encoding="utf-8")

    golden_ref = _portable_ref(log_path, repo_root)

    approved = SkillStatus(
        skill_id=skill_id,
        version=version,
        lifecycle="approved",
        active=False,
        certification=Certification(
            model_validated_on=model_validated_on,
            tool_fingerprint=tool_fingerprint or {},
            golden_set_ref=golden_ref,
            last_recertified_at=datetime.now(timezone.utc),
            recert_status="fresh",
        ),
    )
    approved = assign_active_on_approval(approved, version=ver, stats=stats)
    violations = lint_skill(ver, approved, stats, store=store)
    if violations:
        raise PromotionError(f"approved profile violations: {violations}")
    # Refuse promotion if a concurrent quarantine/bench landed during the golden gate.
    current = store.get_status(skill_id, version)
    if current.lifecycle in ("quarantined", "retired", "benched", "needs_recert"):
        raise PromotionError(
            f"promotion aborted: lifecycle moved to {current.lifecycle!r} during golden gate"
        )
    PromotionWriter(store).write(approved)
    return approved


def predecessor_versions(store: SkillStore, version: SkillVersion) -> list[SkillVersion]:
    """Versions a candidate is held to: the latest ever-approved prior, then any declared one.

    The declared ``supersedes`` is never the sole baseline. It must name an existing lower
    version of the same skill (self and forward references raise), and when it differs from
    the latest ever-approved prior version both are returned, so the candidate must satisfy both.
    Raises :class:`PredecessorError` when a version cannot be established or loaded.
    """

    declared = version.supersedes
    if declared is not None and declared == version.version:
        raise SupersedesSelfReference(f"{version.skill_id}@v{version.version}")
    if declared is not None and declared > version.version:
        raise SupersedesForwardReference(f"{version.skill_id}@v{version.version}->v{declared}")
    prior: list[int] = []
    for skill_id, ver_n in store.list_versions():
        if skill_id != version.skill_id or ver_n >= version.version:
            continue
        try:
            status = store.get_status(skill_id, ver_n)
        except FileNotFoundError:
            continue
        if _was_approved(status):
            prior.append(ver_n)
    wanted = [max(prior)] if prior else []
    if declared is not None and declared not in wanted:
        wanted.append(declared)
    return [_load_predecessor(store, version.skill_id, n) for n in wanted]


def _was_approved(status: SkillStatus) -> bool:
    """Approved now, or approved before and since moved to another lifecycle.

    Promotion is the only writer of ``certification.last_recertified_at`` through the store
    API: ``write_status`` refuses to add, change or clear it, and ``write_candidate`` keeps the
    existing certification. The later transitions (bench, quarantine, needs_recert, deprecate,
    restore) keep it. Lifecycle alone cannot tell these apart from a never-approved version
    swept into ``needs_recert``.

    Trust assumption: direct edits to ``status.json`` on disk bypass the store API and are out
    of scope; whoever can write the store files directly is already trusted.
    """

    return status.lifecycle == "approved" or status.certification.last_recertified_at is not None


def _distinct_criteria_judges(version: SkillVersion, preds: list[SkillVersion]) -> list[SkillVersion]:
    """Candidate copies carrying each predecessor's criteria, when they differ from its own."""

    return [
        version.model_copy(update={"certification_criteria": pred.certification_criteria})
        for pred in preds
        if pred.certification_criteria != version.certification_criteria
    ]


def _load_predecessor(store: SkillStore, skill_id: str, version: int) -> SkillVersion:
    try:
        pred = store.get_version(skill_id, version)
    except (OSError, ValueError) as exc:
        raise PredecessorCriteriaMissing(f"{skill_id}@v{version}: {type(exc).__name__}") from None
    if not any(c.is_required for c in pred.certification_criteria):
        raise PredecessorCriteriaMissing(f"{skill_id}@v{version}: no required criterion")
    return pred


def _predecessor_golden_dirs(
    store: SkillStore,
    version: SkillVersion,
    pred: SkillVersion,
    *,
    golden_root: Path | None,
    golden_dir: Path | None,
    log_dir: Path,
    repo_root: Path | None,
) -> list[Path]:
    try:
        pred_status = store.get_status(pred.skill_id, pred.version)
    except FileNotFoundError:
        pred_status = None

    dirs: list[Path] = []
    seen: set[str] = set()

    def _add(path: Path) -> None:
        try:
            key = str(path.resolve()) if path.exists() else str(path)
        except OSError:
            key = str(path)
        if key in seen:
            return
        seen.add(key)
        dirs.append(path)

    if pred_status is not None:
        for path in _passed_dirs_from_log(
            pred_status.certification.golden_set_ref,
            log_dir=log_dir,
            repo_root=repo_root,
            skill_id=pred.skill_id,
            version=pred.version,
        ):
            _add(path)

    inferred_root = golden_root
    if inferred_root is None and golden_dir is not None:
        if golden_dir.parent.name == version.task_class:
            inferred_root = golden_dir.parent.parent
        elif golden_dir.parent.parent.name == version.task_class:
            inferred_root = golden_dir.parent.parent.parent
    if inferred_root is not None:
        versioned = discover_version_golden(
            inferred_root, pred.skill_id, pred.version, pred.task_class
        )
        if versioned is not None:
            _add(versioned)
        shared = discover_golden(inferred_root, pred.skill_id, pred.task_class)
        if shared is not None:
            _add(shared)
    return dirs


def _passed_dirs_from_log(
    golden_set_ref: str | None,
    *,
    log_dir: Path,
    repo_root: Path | None,
    skill_id: str,
    version: int,
) -> list[Path]:
    candidates: list[Path] = [log_dir / f"{skill_id}-v{version}.json"]
    if golden_set_ref:
        ref = Path(golden_set_ref)
        candidates.append(ref)
        if repo_root is not None:
            candidates.append(repo_root / golden_set_ref)
    for path in candidates:
        if not path.is_file():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        dirs: list[Path] = []
        for row in payload.get("results", []):
            if not row.get("passed"):
                continue
            raw = row.get("golden_path")
            if not raw:
                continue
            dirs.append(Path(raw))
        return dirs
    return []


def _predecessor_regressions(predecessor_dirs: list[Path], report: Any) -> list[str]:
    """Fixture names the predecessor passed that the candidate did not."""

    by_path: dict[str, Any] = {}
    for result in report.results:
        if not result.golden_path:
            continue
        try:
            by_path[str(Path(result.golden_path).resolve())] = result
        except OSError:
            by_path[result.golden_path] = result
    failing: list[str] = []
    for pred_dir in predecessor_dirs:
        try:
            key = str(pred_dir.resolve()) if pred_dir.exists() else str(pred_dir)
        except OSError:
            key = str(pred_dir)
        matched = by_path.get(key)
        if matched is None or not matched.passed:
            failing.append(pred_dir.name or str(pred_dir))
    return failing


def _run_regression(
    ver: SkillVersion,
    *,
    golden_dir: Path | None,
    golden_root: Path | None,
    runs_root: Path,
    require_task_class_gate: bool,
    extra_golden_dirs: list[Path],
    factory: object | None = None,
    executor: object | None = None,
    gate: GateRunner | None = None,
) -> Any:
    from recertia.review.gate import GoldenGateRunner, GraphOrchestratorFactory

    if gate is not None:
        runner = gate
    elif factory is not None:
        runner = GoldenGateRunner(factory)  # type: ignore[arg-type]
    elif executor is not None:
        runner = GoldenGateRunner(GraphOrchestratorFactory(executor))  # type: ignore[arg-type]
    else:
        runner = GoldenGateRunner()
    return runner.run(
        ver,
        runs_root=runs_root,
        golden_root=golden_root,
        golden_dir=golden_dir,
        require_task_class_gate=require_task_class_gate,
        require_fixture=True,
        extra_golden_dirs=extra_golden_dirs,
    )


def _audit_unavailable(skill_id: str, version: int, what: str) -> PromotionError:
    return PromotionError(
        f"promotion refused for {skill_id}@v{version}: operator audit store unavailable; {what}",
        refusal_kind=REFUSAL_AUDIT_UNAVAILABLE,
    )


def _record_refusal(audit: PromotionAuditSink, entry: dict[str, Any]) -> str:
    """Record the refusal or refuse as ``audit_unavailable``; the sink error never travels."""

    audit_ref: str | None = None
    try:
        audit_ref = audit.record(entry)
    except Exception:  # noqa: BLE001 - any sink failure fails closed
        audit_ref = None
    if not audit_ref:
        raise _audit_unavailable(
            str(entry["skill_id"]), int(entry["version"]), "the refusal detail was not recorded"
        )
    return audit_ref


def _refusal_message(
    label: str, skill_id: str, version: int, failing_count: int | None, audit_ref: str
) -> str:
    message = f"promotion refused: {label} failed for {skill_id}@v{version}"
    if failing_count is not None:
        message += f": {failing_count} failing fixture(s)"
    return f"{message}; operator detail: audit_ref={audit_ref}"


def _write_refusal_log(log_path: Path, refusal_kind: str, failing_count: int, audit_ref: str) -> None:
    """Decision-only log: no results, fixture ids, golden paths or run ids."""

    payload = {
        "all_passed": False,
        "decision": "refused",
        "refusal_kind": refusal_kind,
        "failing_count": failing_count,
        "audit_ref": audit_ref,
    }
    log_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _report_rows(report: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for result in report.results:
        row = asdict(result)
        row["at"] = result.at.isoformat()
        rows.append(row)
    return rows


def _portable_ref(log_path: Path, repo_root: Path | None) -> str:
    resolved = log_path.resolve()
    if repo_root is not None:
        try:
            return resolved.relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            pass
    parts = resolved.parts
    if "evals" in parts:
        idx = parts.index("evals")
        return "/".join(parts[idx:])
    return str(resolved)


def _report_json(report: Any) -> str:
    payload = {"all_passed": report.all_passed, "results": _report_rows(report)}
    return json.dumps(payload, indent=2) + "\n"

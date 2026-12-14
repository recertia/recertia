# ADR-0025: Sealed promotion certificates, external policy seal, and deferred multi-run keep gate

- **Status:** proposed (document only)
- **Date:** 2026-12-14
- **Related:** [ADR-0005](0005-self-modification-boundary.md), [ADR-0006](0006-bounded-library-and-retirement.md), [ADR-0016](0016-interval-bounded-retirement.md), [ADR-0003](0003-criteria-preregistration.md), SealedKeep (`recertia/sealedkeep`)
- **Labels:** Document-only. Certificate + policy-seal implementation is a later flag-gated slice. Strict multi-run entry gate is deferred until Dream-46 soak resolves or a1/a2 has stable real-traffic intervals.

## Context

Recertia already applies the rule that durable memory is kept only when it improves a protected evaluation (control-arm lift, golden gate, locked criteria). SealedKeep applies the parallel rule to code and experiment changes: a change is kept only when a real evaluation metric improves under a protected evaluator, multi-seed keep gate, sealed certificate, and external control file that the agent cannot rewrite.

The useful transfers are the enforcement mechanisms, not the code-modification loop:

1. Multi-run / multi-seed keep gate (a single lucky lift is recorded but not enough for the active library).
2. Explicit sealed certificate on promotion (immutable record of criteria hash, treatment vs control, confirming runs, lineage).
3. Stronger protected evaluation zone (offline jobs cannot modify locked criteria, control-arm machinery, or judge isolation during measurement).
4. First-class reject history (durable, queryable rejected candidates with failing numbers).
5. Externally sealed promotion policy (thresholds, required confirming runs, evidence floors, and retirement rules live in a versioned policy object the improvement plane can read but not mutate during operation).

Dream-46 soak is open (2026-11-09, 0 decisions, control unmeasured, not a pass). a1 and a2 remain under evaluation with no stable intervals. Changing the promotion eligibility bar now would confound the open measurement window. Certificates and a policy seal do not alter which candidates can be promoted under the current rules and can proceed as a small, flag-gated change.

## Decision

### 1. Document the five transfers as design constraints (this ADR)

The five SealedKeep enforcement mechanisms are accepted as deliberate next constraints on the existing promotion path. They do not change the three-plane architecture, plural memory, retrieve-before-invent, causal-lift measurement, T0–T3 boundary, or propose ≠ promote.

### 2. Certificate + policy-seal implementation (next, flag-gated)

Implement sealed promotion certificates and an externally sealed promotion policy as a small, flag-gated change.

- On successful promotion, write an immutable certificate that records: locked criteria hash, treatment vs. control results, number of confirming runs (or the current variance floor status), lineage, policy version, and the decision timestamp.
- Later runs, the curator, and the review surface verify the certificate rather than re-trusting a promotion flag.
- Promotion thresholds, required confirming runs, evidence floors, and retirement rules move into (or are marked as) a versioned policy object that improvement-plane jobs can read but cannot mutate during operation.
- The change is behind a feature flag (default off until explicitly enabled). It does **not** alter promotion eligibility, the golden gate, or the control-arm computation. Existing single-run or low-run-count candidates remain promotable under current rules.
- Reuse existing run manifests, operator audit store, and policy plane. No new graph nodes.

### 3. Strict multi-run keep gate deferred

A skill or fact enters the active library only after positive (or non-negative) control-arm lift across a policy-defined number of independent runs/seeds. A single lucky lift is recorded but is not sufficient for active entry.

This gate is **not** implemented now. It is deferred until the Dream-46 soak resolves or a1/a2 has stable real-traffic intervals. Enforcement earlier would change the promotion rules under which the open soak and a1/a2 evaluation are being measured.

### 4. Remaining transfers (later)

Stronger protected evaluation zone and first-class reject history are accepted as design constraints and may be implemented in subsequent slices after the certificate + policy-seal work. They are not in the immediate flag-gated change.

### Non-goals

- Do not import SealedKeep’s code-editing or experiment-loop machinery.
- Do not add weight-update or model-training behavior.
- Do not treat implementation of certificates or the policy seal as evidence that a1 or a2 are established.
- Do not change promotion eligibility in the certificate + policy-seal slice.

## Rationale

These are evolutionary tightenings of rules Recertia already states. The multi-run keep gate and sealed certificates give the largest immediate gain in falsifiability and non-repudiation. Certificates and a sealed policy can land without confounding the open soak or a1/a2 measurement window. The strict multi-run entry gate is valuable but must wait so that the current measurement remains interpretable.

## Consequences

- This ADR is document-only. No code changes, no claim changes, no promotion-path changes.
- Certificate + policy-seal work may proceed as a small, flag-gated slice that does not touch promotion eligibility.
- Strict multi-run entry gate remains deferred until soak resolution or stable a1/a2 intervals.
- Paper may mention the multi-run gate and sealed certificates as deliberate next constraints. Claims stay statused under evaluation / untested.
- Rollback for the future implementation is the feature flag (default off) plus the existing promotion path.

## Next actions

1. Merge this ADR (document only).
2. Schedule the certificate + policy-seal implementation as a flag-gated change (no promotion eligibility touch).
3. Defer the strict multi-run entry gate until the soak resolves or a1/a2 has stable intervals.

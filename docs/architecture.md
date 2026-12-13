# Recertia Architecture

> This index replaces the former monolithic architecture document. Existing links remain valid; use the topic files below for direct references.
>
> All-in-one download (architecture + specifications + ADRs): [`architecture2.md`](architecture2.md).

- [Overview: purpose, graph rationale, planes, and memory](architecture/overview.md)
- [Task plane](architecture/task-plane.md)
- [Skill composition](architecture/skill-composition.md)
- [Library lifecycle](architecture/library-lifecycle.md)
- [Portfolio measurement (Phase-2 / RW-PC)](architecture/portfolio-measurement.md)
- [Improvement plane](architecture/improvement-plane.md)
- [arXiv paper ingestion (Miner)](architecture/arxiv-ingest.md)
- [Operations: storage, budgets, and attempt isolation](architecture/operations.md)
- [Container sandbox: Docker/Podman setup and hardening](architecture/container-sandbox.md)
- [Packaged API and worker containers](architecture/app-containers.md)
- [Single-user go-live: models, tools, jobs, retention](architecture/go-live.md)
- [OpenAI-compatible gateways (OpenRouter)](architecture/openai-compat-gateways.md)
- [Measurement integrity](architecture/measurement-integrity.md)
- [Risk and governance](architecture/risk-and-governance.md)
- [Measurement and domain scope](architecture/measurement-and-scope.md)
- [Remaining work: implementation plan](architecture/remaining-work.md)
- [Store receipts remaining work (RW-SR / ADR-0020)](architecture/remaining-work-sr.md)
- [Recuris remaining work (RW-RC, deferred)](architecture/remaining-work-rc.md)
- [Incident tabletop (operator GA)](architecture/incident-tabletop.md)
- [Threat-model deltas (principal review §5, single-operator)](architecture/threat-model-deltas.md)
- [Product console architecture](architecture/product-console.md)
- [Goal packs (migration programs)](architecture/goal-packs.md)

**Shipped (engineering on `main`):**

- [High-confidence measurement items (Ye/Zhao)](plans/2026-08-high-confidence-items-implementation.md)
- MEA Audited Task-State (Phases 0–3 scaffolding + graph wiring + lift golden; default off)
- ADR-0018 systems residency (hop gauges, read-only caches, idle offload default-off, prefix-tree view, `recertia systems`). Fixture RSS is not a 4.6× claim.
- ADR-0019 rewrite: `recertia trajectory distill` / `POST /v1/trajectories/distill` (candidate only), `POST /v1/trajectories/import`, pending proposal, gated `external_computer`. Names bind to `contracts.policy.COMPUTER_USE_TASK_CLASSES` (`bug_reproduction`, `playtest_operator`, `docs_auditor`) and `TrajectoryImport`. Snake on Goals/goldens; kebab only on `SkillVersion.task_class` via `skill_task_class`. Promotion-with-lift and a live computer backend remain open.
- 2026-08-24 landing extract — single owner per ingest/distill/cache/systems/hop-gauge seam; prefix tree stays a view; no 16th node.
- Factory floor view-only UI (`src/recertia/console/factory-floor/`) — ADR-0012 client; sample metrics; not a `/console` route
- Dream-46 Tier 1 measurement fixtures (`evals/dream46-tier1/`) — observations only; not promotion evidence

**Plans (partial engineering):**

- [External trajectories & computer-use goldens (2026-08-22)](plans/2026-08-22-external-trajectories-and-computer-use-goldens.md) — Phase 0 import + skill-free goldens and Phase 1 candidate distill landed; promotion-with-lift and a live computer backend remain open
- [2026-08-24 landing extract](plans/2026-08-24-todays-work-refactor.md) — dual-path extract after today's stack; landed, not a GA gate
- [Recuris record (2026-08-26)](plans/2026-08-26-recuris.md) — Yu et al. arXiv:2608.24876; closest published sibling; cite, do not reshape T3
- [Store receipts (2026-09-23)](plans/2026-09-23-store-receipts.md) — ADR-0020 Proposed; P1 index+CLI landed; `backup --receipts` still off until P4 after one counted soak week compares tar vs receipt restore
- [Multi-tenant remediation](plans/remediation/README.md) — [ADR-0021](adr/0021-deployment-model.md) accepted. Phase 0–2 shipped. Phases 3–5 remain (queue, control plane, guardrails).

Normative requirements are in the [specifications index](specifications.md).
Forward work is in the
[remaining-work implementation plan](architecture/remaining-work.md).
Literature grounding is in [references.md](references.md).

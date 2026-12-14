"""Normative structural contracts for Recertia (ADR-0009: contracts as code).

These Pydantic models are the single source of truth for the data model described in
``docs/specifications.md``. ``schema/*.schema.json`` is generated from them
(``scripts/generate_schemas.py``); never hand-edit the schema files.

This package holds structure only, not the graph engine, solver, or any node implementation.
It began as specification tooling for the refactor plan's structural blockers (B1, B2, B3, B4,
B5). ``src/recertia/`` imports these types from here rather than redefining them.
"""

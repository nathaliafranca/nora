# ADR 0005 — SQLite and embedded Qdrant for local runs; Postgres and Qdrant server in Docker

**Status:** accepted · 2026-12-11

## Context
The project must run on a machine without Docker and move to another machine later.

## Decision
The same code runs against SQLite + embedded Qdrant (default) or Postgres + Qdrant server (docker-compose), selected by environment variables. Types are portable (enums stored as strings, timezone-aware timestamps). Alembic migrations are the schema source, and a test fails if models and migrations drift.

## Consequences
- Zero-setup local runs and fast in-memory tests.
- Postgres-specific features are avoided for now. The Docker setup must be smoke-tested on a machine with Docker before claiming it works.

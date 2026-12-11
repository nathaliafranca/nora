# ADR 0002 — Postgres is the source of truth; Qdrant is only an index

**Status:** accepted · 2026-12-11

## Context
Documents get new versions, can be unpublished or archived, and can be restricted by department. Answers must never use outdated, unpublished or unauthorized content, and a failed upload must not break the current version.

## Decision
- `documents.active_version_id` (Postgres) is the only pointer to the version in use.
- A version is activated in the same transaction that marks it `indexed`, only after all its vectors are stored.
- Every search first asks Postgres for the allowed active version ids for the user, then queries Qdrant filtered by that list, then re-checks each hit.

## Consequences
- Version switch is atomic; failure leaves the previous version active (tested).
- Unpublish/archive takes effect immediately, without touching Qdrant.
- The version-id list grows with the number of documents; fine for thousands. For much larger bases, move the permission filter into Qdrant payloads with a consistency job.

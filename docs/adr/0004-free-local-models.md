# ADR 0004 — Free, local models by default

**Status:** accepted · 2026-12-11

## Context
Priorities: security first, then free tools. The development machine has 16 GB RAM and no GPU.

## Decision
- Embeddings: FastEmbed with `paraphrase-multilingual-MiniLM-L12-v2` (local, CPU, Portuguese support, 384 dimensions).
- Generation: provider chosen by configuration — Ollama (local) or any OpenAI-compatible API.
- A free hosted API may only be used with the synthetic demo data, after checking its data-usage terms.

## Consequences
- No data leaves the machine in the default setup; no cost.
- Small local models are slower and less accurate on CPU; the evaluation compares options with real numbers before choosing.
- Retrieval quality is measured (Recall@5 = 92% on the demo set); a larger embedding model is the first experiment to try.

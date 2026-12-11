# ADR 0001 — RAG written by hand, without LangChain

**Status:** accepted · 2026-12-11

## Context
The original spec listed LangChain. The project's goals are learning and being able to explain every part of the pipeline in interviews.

## Decision
Implement retrieval, prompt building, output parsing and citation validation directly (`backend/app/rag/`), using only the Qdrant client and plain HTTP calls to the model.

## Consequences
- The whole RAG path is ~300 readable lines with unit tests for each piece.
- No framework abstractions to learn or debug; behavior is explicit.
- We give up ready-made integrations (rerankers, loaders). If one is needed, it can be added behind the existing interfaces (`Embedder`, `LLMProvider`, `VectorStore`).

## Revisit when
Hybrid search, reranking or agentic flows are added and a framework would remove real code.

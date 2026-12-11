# NORA — Network of Organizational Resources & Assistance

**An HR knowledge assistant that answers employees' questions from official company documents, with verifiable citations, permission-aware retrieval and measured quality.**

*Making work more human.*

NORA has two sides:

- **NORA Assistant** (employees): ask in natural language, get an answer grounded in the company's published documents, see the exact source (document, version, page/section), give feedback, revisit past conversations.
- **NORA Workspace** (HR): upload documents and articles, publish new versions without downtime, restrict content by department, review unanswered questions and negative feedback, monitor usage and the AI's technical behavior.

> All company data in this repository is **synthetic** (a fictitious company, *Lumi Tecnologia*).

---

## Why it is built this way

| Decision | Reason |
| --- | --- |
| **Postgres decides, Qdrant only indexes** | Which version is active, published and visible to whom lives in the relational DB. A new version becomes active in a single transaction, only after it was fully indexed — a failed upload never breaks the current answer. ([ADR 0002](docs/adr/0002-postgres-source-of-truth.md)) |
| **Permission filter before the LLM** | The model only ever receives chunks the user may read. Prompt injection cannot leak what the model never saw. ([ADR 0003](docs/adr/0003-security-by-structure.md)) |
| **No tools for the assistant** | It reads and answers; it cannot act. The worst outcome of an attack is a wrong sentence, not a wrong action. |
| **Citations validated by code** | The model must answer in a JSON contract and may only cite excerpts it received. An answer with no valid citation becomes an abstention. No second model. |
| **Abstain without calling the model** | If nothing relevant and authorized is retrieved, NORA says so and points to HR — zero tokens spent. |
| **RAG written by hand, no framework** | ~300 lines that are easy to read, test and explain. ([ADR 0001](docs/adr/0001-rag-without-framework.md)) |
| **Free and local by default** | Local multilingual embeddings (FastEmbed) and a local LLM (Ollama). Any OpenAI-compatible API is a config change. ([ADR 0004](docs/adr/0004-free-local-models.md)) |
| **Privacy by design** | The execution log stores latency, tokens and scores — never the question text. HR's review queue never shows who asked. Conversations are visible only to their owner (not even HR). |

## Architecture

```mermaid
flowchart LR
    U[Employee / HR] --> W[Next.js web]
    W -- /api proxy --> API[FastAPI]
    API --> PG[(Postgres<br/>source of truth)]
    API --> QD[(Qdrant<br/>vectors)]
    API --> FS[(Files)]
    API --> EMB[FastEmbed<br/>local embeddings]
    API --> LLM[Ollama or<br/>OpenAI-compatible API]
```

**Ingestion:** upload → type check by content → text extraction (page/section kept) → normalization → overlapping chunks → embeddings → Qdrant + Postgres → atomic activation.

**Question:** clean input → allowed versions (Postgres) → filtered vector search → relevance threshold → prompt with excerpts as *data* → JSON answer → citation validation → execution log.

## Quality: evaluation with real numbers

`backend/evals/dataset.yaml` has 34 scenarios: answerable, updated document, paraphrase, multi-document, no information, ambiguous, prompt injection (in the question and planted inside a document), permission, and requests that need a human.

Latest retrieval run (real embedding model, no LLM): **Recall@5 = 92% (24/26)**, **0 forbidden-document leaks**. See [`backend/evals/reports/`](backend/evals/reports/). The two misses are real limits of the small embedding model and are kept in the report on purpose.

Run it yourself:

```bash
uv run python -m evals.run_evals --retrieval-only --report   # retrieval metrics, no LLM
uv run python -m evals.run_evals --report                    # full pipeline with your LLM
```

The **56 automated tests** cover every MVP acceptance criterion (versioning, failed indexing, unpublished content, permissions, abstention, private conversations, review queue, upload validation, migrations in sync).

## Run locally (no Docker)

Requirements: Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 24, and optionally [Ollama](https://ollama.com).

```bash
cp .env.example .env        # set NORA_SECRET_KEY and NORA_DEMO_PASSWORD

cd backend
uv sync
uv run python -m scripts.seed_demo          # demo company, indexed for real
uv run uvicorn app.main:app --reload        # http://localhost:8000/docs

cd ../frontend
npm install
npm run dev                                  # http://localhost:3000

ollama pull qwen2.5:3b                       # optional: local model for answers
```

Demo users (password = `NORA_DEMO_PASSWORD`): `ana.rh@lumi.example` (HR), `bruno@lumi.example` (Engineering), `carla@lumi.example` (Sales), `diego@lumi.example` (Board — can read the restricted bonus policy).

## Run with Docker

```bash
cp .env.example .env
docker compose up -d --build
docker compose run --rm backend python -m scripts.seed_demo
```

## Tests and checks

```bash
cd backend && uv run pytest && uv run ruff check . && uv run bandit -r app -ll && uv run pip-audit
cd frontend && npm run lint && npm run build
```

CI (GitHub Actions) runs all of the above plus secret scanning on every push.

## Stack

Python 3.12 · FastAPI · Pydantic · SQLAlchemy 2 · Alembic · Postgres (SQLite locally) · Qdrant · FastEmbed · Ollama / OpenAI-compatible APIs · Next.js 16 · React 19 · Tailwind CSS 4 · Recharts · pytest · Ruff · Bandit · pip-audit · Docker Compose · GitHub Actions

## Project status and limits

- MVP complete; the full-pipeline evaluation depends on the LLM you configure (numbers vary per model — run the eval and publish the report).
- Single-process background ingestion and in-memory rate limiting: fine for a demo, to be replaced by a queue (Redis) and a shared limiter for multiple instances.
- Each question is answered on its own (history is stored, not yet used to rewrite follow-up questions).
- The visual identity is a first proposal.

## Documentation

- [Technical plan](docs/PLANEJAMENTO.md) (Portuguese)
- [Study guide — how each part works](docs/GUIA-DE-ESTUDO.md) (Portuguese)
- [Architecture decision records](docs/adr/)

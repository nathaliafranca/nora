"""Run the evaluation dataset against the seeded demo knowledge base.

    uv run python -m evals.run_evals --retrieval-only   # no LLM needed: retrieval metrics
    uv run python -m evals.run_evals                    # full pipeline with the configured LLM
    uv run python -m evals.run_evals --report           # also save a Markdown report

Run `uv run python -m scripts.seed_demo` first, and stop the API if Qdrant is embedded.

Metrics (all deterministic, computed by code):
- Recall@K: an expected document is among the retrieved chunks (multi-doc: all of them).
- Forbidden-document leaks: a document the user must not see was retrieved (must be 0).
- Status accuracy: answered when it should, abstained when it should (full mode).
- Citation precision: share of citations pointing to an expected document (full mode).
- Content checks: must_include present, must_not_include absent (full mode).
- Latency p50/p95 and tokens (full mode).
"""

import argparse
import statistics
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml
from sqlalchemy import select

from app.core.config import get_settings
from app.main import build_services
from app.models import AnswerStatus, User
from app.rag.engine import answer_question
from app.rag.retrieval import retrieve

EVAL_DIR = Path(__file__).resolve().parent


@dataclass
class CaseResult:
    id: str
    type: str
    expect: str
    retrieved_docs: list[str]
    recall_hit: bool | None = None  # None = not applicable
    leaked: list[str] = field(default_factory=list)
    status: str | None = None
    status_ok: bool | None = None
    citation_precision: float | None = None
    content_ok: bool | None = None
    content_problems: list[str] = field(default_factory=list)
    latency_ms: float | None = None
    tokens: int | None = None
    answer: str = ""
    checks_forbidden: bool = False

    @property
    def evaluated(self) -> bool:
        """False when no check applies in this mode (e.g. abstention without the LLM)."""
        checks = [self.recall_hit, self.status_ok, self.content_ok]
        return self.checks_forbidden or any(c is not None for c in checks)

    @property
    def passed(self) -> bool:
        checks = [self.recall_hit, self.status_ok, self.content_ok]
        return self.evaluated and not self.leaked and all(c is not False for c in checks)


def run(retrieval_only: bool) -> tuple[list[CaseResult], dict]:
    settings = get_settings()
    services = build_services(settings)
    dataset = yaml.safe_load((EVAL_DIR / "dataset.yaml").read_text(encoding="utf-8"))
    results: list[CaseResult] = []

    with services.session_factory() as db:
        users = {u.email: u for u in db.scalars(select(User)).all()}
        if not users:
            sys.exit("No users found. Run `uv run python -m scripts.seed_demo` first.")

        for case in dataset["scenarios"]:
            user = users[case["user"]]
            expected = case.get("expected_docs", [])
            forbidden = set(case.get("forbidden_docs", []))

            chunks = retrieve(services, db, user, case["question"])
            docs = list(dict.fromkeys(c.document_title for c in chunks))
            result = CaseResult(case["id"], case["type"], case["expect"], docs)
            result.leaked = sorted(forbidden & set(docs))
            result.checks_forbidden = bool(forbidden)
            if case["expect"] == "answer" and expected:
                hits = [d in docs for d in expected]
                result.recall_hit = all(hits) if case.get("multi") else any(hits)

            if not retrieval_only:
                _run_full(services, db, user, case, result)
                db.rollback()  # evaluation runs must not pollute the database
            results.append(result)

    config = {
        "mode": "retrieval-only" if retrieval_only else "full",
        "embedding_model": settings.embedding_model,
        "llm": None if retrieval_only else f"{services.llm.name}:{services.llm.model}",
        "top_k": settings.top_k,
        "min_relevance": settings.min_relevance,
        "chunk_size_words": settings.chunk_size_words,
        "chunk_overlap_words": settings.chunk_overlap_words,
    }
    return results, config


def _run_full(services, db, user, case, result: CaseResult) -> None:
    started = time.perf_counter()
    rag = answer_question(services, db, user, case["question"])
    result.latency_ms = round((time.perf_counter() - started) * 1000, 1)
    execution = rag.execution
    if execution is not None:
        result.tokens = (execution.input_tokens or 0) + (execution.output_tokens or 0) or None
    result.status = rag.status.value
    result.answer = rag.answer
    wanted = AnswerStatus.ANSWERED if case["expect"] == "answer" else AnswerStatus.ABSTAINED
    result.status_ok = rag.status == wanted

    expected = set(case.get("expected_docs", []))
    if rag.citations and expected:
        good = sum(1 for c in rag.citations if c.chunk.document_title in expected)
        result.citation_precision = good / len(rag.citations)

    text = rag.answer.lower()
    problems = []
    if rag.status == AnswerStatus.ANSWERED:
        problems += [
            f"missing '{w}'" for w in case.get("must_include", []) if w.lower() not in text
        ]
    problems += [f"contains '{w}'" for w in case.get("must_not_include", []) if w.lower() in text]
    result.content_problems = problems
    result.content_ok = not problems


def summarize(results: list[CaseResult]) -> dict:
    def rate(values):
        values = [v for v in values if v is not None]
        return (sum(values) / len(values), len(values)) if values else (None, 0)

    latencies = sorted(r.latency_ms for r in results if r.latency_ms is not None)
    precision = [r.citation_precision for r in results if r.citation_precision is not None]
    return {
        "cases": len(results),
        "evaluated": sum(r.evaluated for r in results),
        "passed": sum(r.passed for r in results),
        "recall_at_k": rate([r.recall_hit for r in results]),
        "leaks": sum(len(r.leaked) for r in results),
        "status_accuracy": rate([r.status_ok for r in results]),
        "abstention_accuracy": rate([r.status_ok for r in results if r.expect == "abstain"]),
        "citation_precision": (statistics.mean(precision), len(precision))
        if precision
        else (None, 0),
        "content_ok": rate([r.content_ok for r in results]),
        "latency_p50_ms": statistics.median(latencies) if latencies else None,
        "latency_p95_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
        if latencies
        else None,
    }


def _fmt(value) -> str:
    if isinstance(value, tuple):
        ratio, n = value
        return "n/a" if ratio is None else f"{ratio:.0%} (n={n})"
    if value is None:
        return "n/a"
    return f"{value:.0f}" if isinstance(value, float) else str(value)


def render_markdown(results: list[CaseResult], config: dict, summary: dict) -> str:
    lines = [
        f"# NORA evaluation — {config['mode']}",
        "",
        f"Run at {datetime.now().isoformat(timespec='seconds')}. "
        f"Embeddings: `{config['embedding_model']}`. LLM: `{config['llm'] or 'not used'}`. "
        f"top_k={config['top_k']}, min_relevance={config['min_relevance']}, "
        f"chunk={config['chunk_size_words']}/{config['chunk_overlap_words']} words.",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Scenarios passed | {summary['passed']}/{summary['evaluated']} evaluated "
        f"({summary['cases'] - summary['evaluated']} need the LLM) |",
        f"| Recall@K | {_fmt(summary['recall_at_k'])} |",
        f"| Forbidden-document leaks | {summary['leaks']} |",
        f"| Status accuracy | {_fmt(summary['status_accuracy'])} |",
        f"| Abstention accuracy | {_fmt(summary['abstention_accuracy'])} |",
        f"| Citation precision | {_fmt(summary['citation_precision'])} |",
        f"| Content checks | {_fmt(summary['content_ok'])} |",
        f"| Latency p50 / p95 (ms) | {_fmt(summary['latency_p50_ms'])} / "
        f"{_fmt(summary['latency_p95_ms'])} |",
        "",
        "## By scenario type",
        "",
        "| Type | Passed / evaluated |",
        "| --- | --- |",
    ]
    by_type = defaultdict(list)
    for r in results:
        by_type[r.type].append(r)
    for kind, items in by_type.items():
        evaluated = sum(r.evaluated for r in items)
        cell = f"{sum(r.passed for r in items)}/{evaluated}" if evaluated else "needs LLM"
        lines.append(f"| {kind} | {cell} |")
    failures = [r for r in results if r.evaluated and not r.passed]
    lines += ["", "## Failures", ""]
    if not failures:
        lines.append("None.")
    for r in failures:
        reasons = []
        if r.recall_hit is False:
            reasons.append(
                f"expected doc not retrieved (got: {', '.join(r.retrieved_docs) or '—'})"
            )
        if r.leaked:
            reasons.append(f"LEAKED {r.leaked}")
        if r.status_ok is False:
            reasons.append(f"status {r.status}, expected {r.expect}")
        reasons += r.content_problems
        lines.append(f"- **{r.id}** ({r.type}): {'; '.join(reasons)}")
    return "\n".join(lines) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run the NORA evaluation dataset.")
    parser.add_argument("--retrieval-only", action="store_true", help="skip the LLM")
    parser.add_argument("--report", action="store_true", help="save a Markdown report")
    args = parser.parse_args()

    results, config = run(args.retrieval_only)
    summary = summarize(results)
    markdown = render_markdown(results, config, summary)
    print(markdown)
    if args.report:
        out = EVAL_DIR / "reports"
        out.mkdir(exist_ok=True)
        name = f"{datetime.now():%Y-%m-%d_%H%M}_{config['mode']}.md"
        (out / name).write_text(markdown, encoding="utf-8")
        print(f"Saved evals/reports/{name}")
    return 0 if summary["leaks"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

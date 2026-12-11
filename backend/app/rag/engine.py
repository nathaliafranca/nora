"""The RAG engine: question in, grounded answer with citations out.

    question -> clean -> retrieve (permission-filtered) -> [no context? abstain]
             -> build prompt -> LLM (JSON) -> parse -> validate citations -> result
             -> execution record (latency, tokens, cost, scores)

The engine never stores question or answer text in the execution record: that table is for
operations (LLMOps), and it should not become a log of what each person asked.
"""

import logging
import time
import uuid
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.llm.providers import ChatMessage, LLMError
from app.models import AnswerStatus, Execution, User
from app.rag.citations import validate_citations
from app.rag.guardrails import looks_like_injection
from app.rag.prompt import ModelOutputError, build_messages, parse_model_output
from app.rag.retrieval import RetrievedChunk, retrieve
from app.services import Services

log = logging.getLogger("nora.rag")

TECHNICAL_FAILURE_MESSAGE = (
    "Não consegui responder agora por uma falha técnica. Tente novamente em instantes."
)
_RETRY_HINT = (
    "Sua resposta anterior não seguiu o formato. Responda apenas com o objeto JSON pedido."
)


@dataclass
class Citation:
    label: int
    chunk: RetrievedChunk


@dataclass
class RagResult:
    status: AnswerStatus
    answer: str
    citations: list[Citation] = field(default_factory=list)
    show_hr_contact: bool = False
    execution: Execution | None = None


def answer_question(services: Services, db: Session, user: User, question: str) -> RagResult:
    """Run the full pipeline. `question` must already be cleaned (see guardrails)."""
    settings = services.settings
    started = time.perf_counter()
    execution = Execution(
        request_id=str(uuid.uuid4()),
        llm_provider=services.llm.name,
        llm_model=services.llm.model,
        embedding_model=services.embedder.model_name,
        status=AnswerStatus.ERROR,
        suspected_injection=looks_like_injection(question),
    )
    db.add(execution)

    try:
        t0 = time.perf_counter()
        chunks = retrieve(services, db, user, question)
        execution.retrieval_ms = _ms(t0)
        execution.retrieved = [
            {"chunk_id": c.chunk_id, "document_id": c.document_id, "score": round(c.score, 4)}
            for c in chunks
        ]

        if not chunks:
            # Nothing relevant the user may read: do not even call the model.
            result = _abstain(settings.no_answer_message)
        else:
            t1 = time.perf_counter()
            result = _generate(services, question, chunks, execution)
            execution.generation_ms = _ms(t1)
    except Exception as exc:
        if isinstance(exc, LLMError):
            log.warning("LLM failure: %s", exc)
            execution.error = str(exc)
        else:
            log.exception("RAG pipeline failure")
            execution.error = type(exc).__name__  # no details: may contain data
        result = RagResult(
            status=AnswerStatus.ERROR,
            answer=TECHNICAL_FAILURE_MESSAGE,
            show_hr_contact=True,
        )

    execution.status = result.status
    execution.total_ms = _ms(started)
    execution.estimated_cost_usd = _cost(services, execution)
    result.execution = execution
    return result


def _generate(
    services: Services, question: str, chunks: list[RetrievedChunk], execution: Execution
) -> RagResult:
    settings = services.settings
    messages = build_messages(question, chunks, settings.company_name)
    parsed = None
    input_tokens = output_tokens = 0
    for attempt in range(2):  # one retry if the model breaks the JSON contract
        generation = services.llm.generate(messages)
        input_tokens += generation.input_tokens or 0
        output_tokens += generation.output_tokens or 0
        try:
            parsed = parse_model_output(generation.text)
            break
        except ModelOutputError:
            if attempt == 0:
                messages = [
                    *messages,
                    ChatMessage("assistant", generation.text),
                    ChatMessage("user", _RETRY_HINT),
                ]
    execution.input_tokens = input_tokens or None
    execution.output_tokens = output_tokens or None

    if parsed is None:
        raise LLMError("The model did not return valid JSON")

    if parsed.status == "out_of_scope":
        return _abstain(
            "Posso explicar políticas e procedimentos, mas não consigo aprovar solicitações, "
            "tomar decisões ou consultar dados pessoais."
        )
    if parsed.status == "insufficient":
        return _abstain(settings.no_answer_message)

    validated = validate_citations(parsed.answer, parsed.citations, available=len(chunks))
    if not validated.labels or not validated.answer:
        # An answer without a valid source is not grounded: treat as no answer.
        return _abstain(settings.no_answer_message)
    return RagResult(
        status=AnswerStatus.ANSWERED,
        answer=validated.answer,
        citations=[Citation(label, chunks[label - 1]) for label in validated.labels],
    )


def _abstain(message: str) -> RagResult:
    return RagResult(status=AnswerStatus.ABSTAINED, answer=message, show_hr_contact=True)


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def _cost(services: Services, execution: Execution) -> float | None:
    s = services.settings
    if execution.input_tokens is None and execution.output_tokens is None:
        return None
    return round(
        (execution.input_tokens or 0) / 1e6 * s.llm_input_price_per_mtok
        + (execution.output_tokens or 0) / 1e6 * s.llm_output_price_per_mtok,
        6,
    )

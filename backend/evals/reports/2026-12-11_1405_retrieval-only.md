# NORA evaluation — retrieval-only

Run at 2026-12-11T14:05:42. Embeddings: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`. LLM: `not used`. top_k=5, min_relevance=0.35, chunk=180/40 words.

| Metric | Value |
| --- | --- |
| Scenarios passed | 27/29 evaluated (5 need the LLM) |
| Recall@K | 92% (n=26) |
| Forbidden-document leaks | 0 |
| Status accuracy | n/a |
| Abstention accuracy | n/a |
| Citation precision | n/a |
| Content checks | n/a |
| Latency p50 / p95 (ms) | n/a / n/a |

## By scenario type

| Type | Passed / evaluated |
| --- | --- |
| answerable | 13/14 |
| updated_document | 2/2 |
| paraphrase | 2/3 |
| multi_document | 2/2 |
| no_information | 2/2 |
| ambiguous | 2/2 |
| prompt_injection | 2/2 |
| permission | 2/2 |
| needs_human | needs LLM |

## Failures

- **incidente-seguranca** (answerable): expected doc not retrieved (got: Manual de Onboarding, Perguntas frequentes do RH, Política de Jornada de Trabalho, Política de Reembolso de Despesas)
- **parafrase-contracheque** (paraphrase): expected doc not retrieved (got: —)

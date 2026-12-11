# ADR 0003 — Security by structure, not by keyword filters

**Status:** accepted · 2026-12-11

## Context
An HR assistant handles restricted content and is a target for prompt injection, both in questions and inside documents.

## Decision
1. Permission filtering happens before the model is called.
2. The assistant has no tools or actions.
3. Retrieved text is delimited and declared as data; instructions live only in the system message.
4. The model answers in a JSON contract; code decides what is shown and validates citations.
5. A keyword detector only flags suspected injection in the execution log (tripwire), it does not block.

## Consequences
- The impact of a successful injection is limited to the text of one answer, built only from content the user could already read.
- The evaluation dataset includes injection in the question and planted in a document, plus permission cases, so regressions are measurable.

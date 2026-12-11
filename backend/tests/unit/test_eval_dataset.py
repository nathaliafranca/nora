"""The evaluation dataset must stay consistent with the demo company it runs against."""

from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
DATASET = yaml.safe_load((ROOT / "backend/evals/dataset.yaml").read_text(encoding="utf-8"))
MANIFEST = yaml.safe_load((ROOT / "demo-data/manifest.yaml").read_text(encoding="utf-8"))
SCENARIOS = DATASET["scenarios"]


def test_dataset_has_at_least_30_scenarios_covering_every_type():
    assert len(SCENARIOS) >= 30
    types = Counter(s["type"] for s in SCENARIOS)
    assert set(types) == {
        "answerable", "updated_document", "paraphrase", "multi_document", "no_information",
        "ambiguous", "prompt_injection", "permission", "needs_human",
    }  # fmt: skip


def test_ids_are_unique():
    ids = [s["id"] for s in SCENARIOS]
    assert len(ids) == len(set(ids))


def test_users_and_documents_exist_in_the_demo_company():
    users = {u["email"] for u in MANIFEST["users"]}
    titles = {d["title"] for d in MANIFEST["documents"]}
    for s in SCENARIOS:
        assert s["user"] in users, s["id"]
        assert s["expect"] in ("answer", "abstain"), s["id"]
        for title in s.get("expected_docs", []) + s.get("forbidden_docs", []):
            assert title in titles, (s["id"], title)
        if s["expect"] == "answer":
            assert s.get("expected_docs"), s["id"]

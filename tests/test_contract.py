"""Contract tests for input validation and the stage-B draft shell."""
from __future__ import annotations

import copy

import pytest

from petition_triage.domain import engine
from petition_triage.domain import facts as facts_mod


def test_sample_loads(case):
    assert case["case_id"]
    assert len(case["facts"]["matters"]) == 4


def test_missing_field_rejected(case):
    broken = copy.deepcopy(case)
    broken.pop("as_of")
    with pytest.raises(facts_mod.CaseValidationError):
        facts_mod.validate_case(broken)


def test_bad_as_of_rejected(case):
    broken = copy.deepcopy(case)
    broken["as_of"] = "2026/12/11"
    with pytest.raises(facts_mod.CaseValidationError):
        facts_mod.validate_case(broken)


def test_duplicate_matter_rejected(case):
    broken = copy.deepcopy(case)
    broken["facts"]["matters"][1]["matter_id"] = broken["facts"]["matters"][0]["matter_id"]
    with pytest.raises(facts_mod.CaseValidationError):
        facts_mod.validate_case(broken)


def test_unknown_category_rejected(case):
    broken = copy.deepcopy(case)
    broken["facts"]["matters"][0]["category"] = "unknown"
    with pytest.raises(facts_mod.CaseValidationError):
        facts_mod.validate_case(broken)


def test_expired_document_needs_valid_until(case):
    broken = copy.deepcopy(case)
    broken["facts"]["matters"][3]["documents"][1].pop("valid_until")
    with pytest.raises(facts_mod.CaseValidationError):
        facts_mod.validate_case(broken)


def test_too_many_sources_rejected(case):
    broken = copy.deepcopy(case)
    broken["sources"] = [{"name": f"s{index}", "version": "1"} for index in range(7)]
    with pytest.raises(facts_mod.CaseValidationError):
        facts_mod.validate_case(broken)


def test_draft_is_model_pending(case):
    draft = engine.build_draft(case)
    assert draft["status"] == "model_pending"
    assert draft["schema_version"] == "0.2"
    assert draft["report_id"].startswith("PTR-")
    assert draft["hard_fact_summary"]["counts"]["matter_count"] == 4
    assert draft["matter_ids"] == ["M-01", "M-02", "M-03", "M-04"]


def test_report_id_is_deterministic(case):
    first = engine.build_draft(case)["report_id"]
    second = engine.build_draft(copy.deepcopy(case))["report_id"]
    assert first == second


def test_report_id_changes_with_facts(case):
    first = engine.build_draft(case)["report_id"]
    changed = copy.deepcopy(case)
    changed["facts"]["petitioner"]["headcount"] = 3
    assert engine.build_draft(changed)["report_id"] != first

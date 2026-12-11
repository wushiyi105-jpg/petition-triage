"""Program-first determination tests."""
from __future__ import annotations

import copy

from petition_triage.domain import facts as facts_mod


def test_counts(facts):
    assert facts["counts"] == {
        "matter_count": 4,
        "accepted_count": 2,
        "rejected_count": 1,
        "transferred_count": 1,
        "closed_count": 0,
        "gap_total": 2,
    }


def test_urgent_first_ordering(facts):
    assert [item["matter_id"] for item in facts["items"]] == ["M-01", "M-02", "M-03", "M-04"]
    assert facts["items"][0]["priority"] == "urgent"


def test_urgent_deadline_is_thirty_days(facts):
    item = facts["items"][0]
    assert item["accept_deadline"] == "2026-12-20"
    assert item["reply_deadline"] == "2027-01-04"


def test_normal_deadline_is_sixty_days(facts):
    item = facts["items"][1]
    assert item["accept_deadline"] == "2026-12-16"
    assert item["reply_deadline"] == "2027-01-30"


def test_legal_matter_rejected_without_deadline(facts):
    item = facts["items"][2]
    assert item["decision"] == "rejected"
    assert item["basis_refs"] == ["R-SCOPE-01"]
    assert item["accept_deadline"] is None and item["reply_deadline"] is None
    assert item["responsible_unit"] == "县司法局公共法律服务中心"


def test_escalated_matter_transferred_to_city(facts):
    item = facts["items"][3]
    assert item["decision"] == "transferred"
    assert item["responsible_unit"] == "市教育局"
    assert item["reply_deadline"] == "2026-12-13"


def test_gap_rows(facts):
    assert [(gap["matter_id"], gap["material"], gap["state"]) for gap in facts["gaps"]] == [
        ("M-02", "劳动合同或工资凭证", "absent"),
        ("M-04", "学籍或就读证明", "expired"),
    ]


def test_material_total(facts):
    assert facts["material_total"] == 7


def test_nearest_deadline(facts):
    assert facts["nearest_deadline"] == "2026-12-13"


def test_anchors(facts):
    assert facts["anchors"] == [
        "事项 4 项",
        "受理 2 项",
        "急件 1 项",
        "材料缺口 2 份",
        "最近截止 2026-12-13",
    ]


def test_repeated_petition_closed(case):
    changed = copy.deepcopy(case)
    changed["facts"]["petitioner"]["first_time"] = False
    changed["facts"]["petitioner"]["prior_reply"] = "answered"
    facts = facts_mod.compute_facts(changed)
    decisions = {item["matter_id"]: item["decision"] for item in facts["items"]}
    assert decisions["M-01"] == "closed"
    assert facts["counts"]["closed_count"] == 3
    assert facts["counts"]["accepted_count"] == 0


def test_headcount_trigger_makes_normal_matter_urgent(case):
    changed = copy.deepcopy(case)
    changed["facts"]["matters"][1]["headcount"] = 6
    facts = facts_mod.compute_facts(changed)
    item = next(entry for entry in facts["items"] if entry["matter_id"] == "M-02")
    assert item["priority"] == "urgent"
    assert item["reply_deadline"] == "2026-12-31"


def test_overdue_flag(case):
    changed = copy.deepcopy(case)
    changed["as_of"] = "2027-02-01"
    facts = facts_mod.compute_facts(changed)
    assert facts["overdue_count"] >= 2


def test_numbers_whitelist_covers_counts_and_dates(facts):
    numbers = set(facts["numbers"])
    assert {"4", "2", "1", "0", "2026", "2027"} <= numbers


def test_draft_text_is_stable(case, facts):
    first = facts_mod.draft_text(case, facts)
    second = facts_mod.draft_text(copy.deepcopy(case), facts_mod.compute_facts(case))
    assert first == second

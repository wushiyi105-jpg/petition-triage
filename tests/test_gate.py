"""Gate-by-gate determinism tests."""
from __future__ import annotations

import copy

import pytest

from petition_triage.domain import gate as gate_mod
from petition_triage.domain import render, spec


def _gates(case, facts, output, report: str | None = None) -> list[dict]:
    probe = render.render_report(case, facts, output, [])
    return gate_mod.run_gates(case, facts, output, report if report is not None else probe)


def _failed(case, facts, output, report: str | None = None) -> list[str]:
    return [gate["check_id"] for gate in _gates(case, facts, output, report) if not gate["passed"]]


def test_all_gates_pass(case, facts, output, gates):
    assert len(gates) == 28
    assert len(gates) == len(spec.CHECK_LABELS)
    assert [gate["check_id"] for gate in gates] == [item[0] for item in spec.CHECK_LABELS]
    assert all(gate["passed"] for gate in gates)


def test_gate_summary(case, facts, output, gates):
    summary = gate_mod.gate_summary(gates)
    assert summary == {"passed": 28, "total": 28, "failed": []}


def test_g1_fact_echo(case, facts, output):
    broken = copy.deepcopy(output)
    broken["source_facts"]["matter_count"] = 5
    assert "G1-1" in _failed(case, facts, broken)


def test_g1_decision_count(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"].pop()
    failed = _failed(case, facts, broken)
    assert "G1-2" in failed and "G2-1" in failed


def test_g1_accepted_count(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][1]["decision"] = "rejected"
    assert "G1-3" in _failed(case, facts, broken)


def test_g1_transfer_count(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][3]["decision"] = "accepted"
    assert "G1-5" in _failed(case, facts, broken)


def test_g2_order(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][0], broken["decisions"][1] = broken["decisions"][1], broken["decisions"][0]
    assert "G2-2" in _failed(case, facts, broken)


def test_g2_unit(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][0]["responsible_unit"] = "县信访局"
    assert "G2-4" in _failed(case, facts, broken)


def test_g2_basis(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][2]["basis_refs"] = ["R-DUP-01"]
    assert "G2-5" in _failed(case, facts, broken)


def test_g3_reason_length(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][0]["reason"] = "承办单位已办。"
    assert "G3-1" in _failed(case, facts, broken)


def test_g3_reason_needs_unit_or_rule(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][0]["reason"] = "本事项按属地原则统筹安排相关工作并按时反馈处理结果。"
    assert "G3-2" in _failed(case, facts, broken)


def test_g3_reason_banned(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][0]["reason"] += "并保证解决历史遗留问题。"
    assert "G3-3" in _failed(case, facts, broken)


def test_g3_reason_stray_number(case, facts, output):
    broken = copy.deepcopy(output)
    broken["decisions"][0]["reason"] += "涉及金额 999 元。"
    assert "G3-4" in _failed(case, facts, broken)


def test_g4_point_count(case, facts, output):
    broken = copy.deepcopy(output)
    broken["reply_points"] = broken["reply_points"][:2]
    assert "G4-1" in _failed(case, facts, broken)


def test_g4_accepted_coverage(case, facts, output):
    broken = copy.deepcopy(output)
    broken["reply_points"] = [
        point for point in broken["reply_points"] if point["matter_id"] == "M-01"
    ]
    assert "G4-2" in _failed(case, facts, broken)


def test_g4_point_sequence(case, facts, output):
    broken = copy.deepcopy(output)
    for point in broken["reply_points"]:
        point["point_no"] += 1
    assert "G4-3" in _failed(case, facts, broken)


def test_g4_point_action_word(case, facts, output):
    broken = copy.deepcopy(output)
    broken["reply_points"][0]["text"] = "本事项已于当日转交相关单位知悉，后续再看情况处理并留档。"
    assert "G4-4" in _failed(case, facts, broken)


def test_g4_point_length(case, facts, output):
    broken = copy.deepcopy(output)
    broken["reply_points"][0]["text"] = "核实并答复。"
    assert "G4-5" in _failed(case, facts, broken)


def test_g5_risk_count(case, facts, output):
    broken = copy.deepcopy(output)
    broken["risks"] = broken["risks"][:1]
    assert "G5-1" in _failed(case, facts, broken)


def test_g5_risk_level(case, facts, output):
    broken = copy.deepcopy(output)
    broken["risks"][0]["level"] = "紧急"
    assert "G5-2" in _failed(case, facts, broken)


def test_g5_risk_length(case, facts, output):
    broken = copy.deepcopy(output)
    broken["risks"][1]["text"] = "材料缺口。"
    assert "G5-3" in _failed(case, facts, broken)


def test_g5_urgent_hint(case, facts, output):
    broken = copy.deepcopy(output)
    for risk in broken["risks"]:
        risk["text"] = risk["text"].replace("急件", "本批").replace("时限", "进度")
    assert "G5-4" in _failed(case, facts, broken)


def test_g6_summary_length(case, facts, output):
    broken = copy.deepcopy(output)
    broken["summary"] = "本批事项已分办。"
    assert "G6-1" in _failed(case, facts, broken)


def test_g6_summary_anchor(case, facts, output):
    broken = copy.deepcopy(output)
    broken["summary"] = broken["summary"].replace(facts["anchors"][2], "急件若干项")
    assert "G6-2" in _failed(case, facts, broken)


def test_g6_summary_banned(case, facts, output):
    broken = copy.deepcopy(output)
    broken["summary"] += "本批一定满足全部诉求。"
    assert "G6-3" in _failed(case, facts, broken)


def test_g7_sections(case, facts, output, report):
    broken = report.replace(f"## {spec.REPORT_SECTIONS[4]}", "## 附件")
    assert "G7-1" in _failed(case, facts, output, broken)


def test_g7_row_counts(case, facts, output, report):
    lines = [line for line in report.splitlines() if not line.startswith("| G-01")]
    assert "G7-2" in _failed(case, facts, output, "\n".join(lines))


@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_every_decision_is_gated(case, facts, output, index):
    broken = copy.deepcopy(output)
    broken["decisions"][index]["responsible_unit"] = "县信访局"
    assert "G2-4" in _failed(case, facts, broken)


def test_gate_failure_carries_failed_list(case, facts, output):
    broken = copy.deepcopy(output)
    broken["source_facts"]["gap_total"] = 0
    gates = _gates(case, facts, broken)
    failure = gate_mod.GateFailure(gates)
    assert failure.failed
    assert "G1-1" in [gate["check_id"] for gate in failure.failed]

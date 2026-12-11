"""Twenty-eight deterministic gates over the model narrative."""
from __future__ import annotations

from typing import Any

from . import facts as facts_mod
from . import spec


class GateFailure(RuntimeError):
    """Raised when one or more gates reject the narrative."""

    def __init__(self, gates: list[dict]) -> None:
        self.gates = gates
        self.failed = [gate for gate in gates if not gate["passed"]]
        names = ", ".join(gate["check_id"] for gate in self.failed)
        super().__init__(f"gates failed: {names}")


def _gate(check_id: str, label: str, passed: bool, detail: str) -> dict:
    return {
        "check_id": check_id,
        "label": label,
        "passed": bool(passed),
        "detail": detail,
    }


def _bad_terms(text: str) -> list[str]:
    lowered = text.lower()
    hits = [term for term in spec.BANNED_TERMS + spec.FABRICATION_TERMS if term in lowered]
    return hits


def _rule_names(refs: list[str]) -> list[str]:
    return [spec.RULE_INDEX[ref]["name"] for ref in refs if ref in spec.RULE_INDEX]


def run_gates(
    case: dict,
    facts: dict,
    output: dict[str, Any],
    report: str,
) -> list[dict]:
    items = {item["matter_id"]: item for item in facts["items"]}
    decisions = output["decisions"]
    counts = facts["counts"]
    source = output["source_facts"]
    gates: list[dict] = []

    # G1 事实回显
    mismatch = [key for key in spec.SOURCE_FACT_KEYS if source[key] != counts[key]]
    gates.append(_gate("G1-1", "事项计数与程序判定一致", not mismatch, f"mismatch={mismatch}"))
    gates.append(
        _gate(
            "G1-2",
            "分办结论文数与事项数一致",
            len(decisions) == counts["matter_count"],
            f"decisions={len(decisions)} matters={counts['matter_count']}",
        )
    )
    accepted = sum(1 for item in decisions if item["decision"] == "accepted")
    rejected = sum(1 for item in decisions if item["decision"] == "rejected")
    gates.append(
        _gate(
            "G1-3",
            "受理与不予受理计数一致",
            accepted == counts["accepted_count"] and rejected == counts["rejected_count"],
            f"accepted={accepted}/{counts['accepted_count']} "
            f"rejected={rejected}/{counts['rejected_count']}",
        )
    )
    gates.append(
        _gate(
            "G1-4",
            "缺口计数一致",
            source["gap_total"] == counts["gap_total"],
            f"gap_total={source['gap_total']}/{counts['gap_total']}",
        )
    )
    transferred = sum(1 for item in decisions if item["decision"] in ("transferred", "closed"))
    expected = counts["transferred_count"] + counts["closed_count"]
    gates.append(
        _gate(
            "G1-5",
            "转送与不再受理计数一致",
            transferred == expected,
            f"transferred+closed={transferred}/{expected}",
        )
    )

    # G2 分办结论
    ids = [item["matter_id"] for item in decisions]
    gates.append(
        _gate(
            "G2-1",
            "分办覆盖全部事项且无重复",
            sorted(ids) == sorted(items) and len(set(ids)) == len(ids),
            f"ids={ids}",
        )
    )
    gates.append(
        _gate(
            "G2-2",
            "分办顺序与程序排序一致",
            ids == [item["matter_id"] for item in facts["items"]],
            f"ids={ids}",
        )
    )
    invalid = [item["matter_id"] for item in decisions if item["decision"] not in spec.STATUSES]
    gates.append(_gate("G2-3", "结论取值合法", not invalid, f"invalid={invalid}"))
    unit_bad = [
        item["matter_id"]
        for item in decisions
        if items.get(item["matter_id"], {}).get("responsible_unit") != item["responsible_unit"]
    ]
    gates.append(_gate("G2-4", "承办单位与程序一致", not unit_bad, f"bad={unit_bad}"))
    basis_bad = [
        item["matter_id"]
        for item in decisions
        if set(item["basis_refs"]) != set(items[item["matter_id"]]["basis_refs"])
    ]
    gates.append(_gate("G2-5", "依据条款可回溯", not basis_bad, f"bad={basis_bad}"))

    # G3 理由
    reason_bad = [
        item["matter_id"]
        for item in decisions
        if not spec.REASON_MIN <= len(item["reason"]) <= spec.REASON_MAX
    ]
    gates.append(_gate("G3-1", "理由长度合规", not reason_bad, f"bad={reason_bad}"))
    vague: list[str] = []
    for item in decisions:
        names = _rule_names(item["basis_refs"])
        hit = item["responsible_unit"] in item["reason"] or any(
            name in item["reason"] for name in names
        )
        if not hit:
            vague.append(item["matter_id"])
    gates.append(_gate("G3-2", "理由点明承办单位或依据", not vague, f"vague={vague}"))
    banned = {item["matter_id"]: _bad_terms(item["reason"]) for item in decisions}
    banned = {key: value for key, value in banned.items() if value}
    gates.append(_gate("G3-3", "理由不含承诺性用语", not banned, f"hits={banned}"))
    allowed = set(facts["numbers"])
    stray = {
        item["matter_id"]: sorted(facts_mod.numbers_in(item["reason"]) - allowed)
        for item in decisions
        if facts_mod.numbers_in(item["reason"]) - allowed
    }
    gates.append(_gate("G3-4", "理由数字在事实白名单内", not stray, f"stray={stray}"))

    # G4 答复要点
    points = output["reply_points"]
    gates.append(
        _gate(
            "G4-1",
            "答复要点条数合规",
            spec.POINTS_MIN <= len(points) <= spec.POINTS_MAX,
            f"points={len(points)}",
        )
    )
    covered = {point["matter_id"] for point in points}
    missing = [
        mid
        for mid, item in items.items()
        if item["decision"] == "accepted" and mid not in covered
    ]
    gates.append(_gate("G4-2", "每个受理事项至少一条要点", not missing, f"missing={missing}"))
    seq_bad: list[str] = []
    for matter_id in covered:
        numbers = sorted(point["point_no"] for point in points if point["matter_id"] == matter_id)
        if numbers != list(range(1, len(numbers) + 1)):
            seq_bad.append(matter_id)
    gates.append(_gate("G4-3", "要点编号连续", not seq_bad, f"bad={seq_bad}"))
    point_bad: list[int] = []
    for index, point in enumerate(points):
        matter = items.get(point["matter_id"])
        if matter is None:
            point_bad.append(index)
            continue
        allowed_refs = set(matter["basis_refs"]) | {"R-REPLY-01", "R-MAT-01"}
        action = any(word in point["text"] for word in spec.POINT_WORDS)
        if point["basis_ref"] not in allowed_refs or not action:
            point_bad.append(index)
    gates.append(_gate("G4-4", "要点含动作词且引用条款", not point_bad, f"bad={point_bad}"))
    text_bad = [
        index
        for index, point in enumerate(points)
        if not spec.POINT_TEXT_MIN <= len(point["text"]) <= spec.POINT_TEXT_MAX
    ]
    gates.append(_gate("G4-5", "要点长度合规", not text_bad, f"bad={text_bad}"))

    # G5 风险
    risks = output["risks"]
    gates.append(
        _gate(
            "G5-1",
            "风险条数合规",
            spec.RISK_MIN <= len(risks) <= spec.RISK_MAX,
            f"risks={len(risks)}",
        )
    )
    level_bad = [risk["level"] for risk in risks if risk["level"] not in spec.RISK_LEVELS]
    gates.append(_gate("G5-2", "风险等级合法", not level_bad, f"bad={level_bad}"))
    risk_len = [
        index
        for index, risk in enumerate(risks)
        if not spec.RISK_TEXT_MIN <= len(risk["text"]) <= spec.RISK_TEXT_MAX
    ]
    gates.append(_gate("G5-3", "风险文本长度合规", not risk_len, f"bad={risk_len}"))
    urgent_items = [item["matter_id"] for item in facts["items"] if item["priority"] == "urgent"]
    urgent_hint = any("急件" in risk["text"] or "时限" in risk["text"] for risk in risks)
    gates.append(
        _gate(
            "G5-4",
            "急件必须提示时限压缩风险",
            (not urgent_items) or urgent_hint,
            f"urgent={urgent_items} hinted={urgent_hint}",
        )
    )

    # G6 摘要
    summary = output["summary"]
    gates.append(
        _gate(
            "G6-1",
            "摘要长度合规",
            spec.SUMMARY_MIN <= len(summary) <= spec.SUMMARY_MAX,
            f"len={len(summary)}",
        )
    )
    missing_anchors = [anchor for anchor in facts["anchors"] if anchor not in summary]
    gates.append(
        _gate("G6-2", "摘要含五项锚点", not missing_anchors, f"missing={missing_anchors}")
    )
    text_all = summary + " ".join(point["text"] for point in points)
    hits = _bad_terms(text_all)
    stray_summary = sorted(facts_mod.numbers_in(summary) - allowed)
    gates.append(
        _gate(
            "G6-3",
            "摘要与要点无禁用词",
            not hits and not stray_summary,
            f"hits={hits} stray={stray_summary}",
        )
    )

    # G7 结构
    positions = [report.find(section) for section in spec.REPORT_SECTIONS]
    ordered = all(position >= 0 for position in positions) and positions == sorted(positions)
    gates.append(_gate("G7-1", "报告八节齐全有序", ordered, f"positions={positions}"))
    matter_rows = sum(1 for line in report.splitlines() if line.startswith("| P-"))
    gap_rows = sum(1 for line in report.splitlines() if line.startswith("| G-"))
    gates.append(
        _gate(
            "G7-2",
            "分办表与缺口表行数匹配",
            matter_rows == counts["matter_count"] and gap_rows == counts["gap_total"],
            f"matter_rows={matter_rows} gap_rows={gap_rows}",
        )
    )

    if len(gates) != len(spec.CHECK_LABELS):
        raise AssertionError(f"gate count {len(gates)} != {len(spec.CHECK_LABELS)}")
    return gates


def gate_summary(gates: list[dict]) -> dict:
    passed = sum(1 for gate in gates if gate["passed"])
    failed = [gate["check_id"] for gate in gates if not gate["passed"]]
    return {"passed": passed, "total": len(gates), "failed": failed}

"""Markdown report and machine package rendering."""
from __future__ import annotations

from typing import Any

from . import spec


def _cell(text: Any) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


def _counts_table(facts: dict) -> list[str]:
    counts = facts["counts"]
    rows = [
        ("事项总数", counts["matter_count"]),
        ("受理转办", counts["accepted_count"]),
        ("不予受理", counts["rejected_count"]),
        ("越级转送", counts["transferred_count"]),
        ("重复访不再受理", counts["closed_count"]),
        ("急件", facts["urgent_count"]),
        ("材料缺口", counts["gap_total"]),
        ("已超期", facts["overdue_count"]),
    ]
    lines = ["| 指标 | 数值 |", "| --- | --- |"]
    lines.extend(f"| {name} | {value} |" for name, value in rows)
    return lines


def render_report(case: dict, facts: dict, output: dict, gates: list[dict]) -> str:
    region = case["facts"]["region"]
    petitioner = case["facts"]["petitioner"]
    lines: list[str] = [
        f"# 信访分诊报告 {case['case_id']}",
        "",
        f"- 标题：{case['title']}",
        f"- 基准日：{case['as_of']}",
        f"- 规则版本：{spec.RULE_VERSION}",
        f"- 属地：{region['province']}{region['city']}{region['county']}",
        "",
    ]

    lines += [f"## {spec.REPORT_SECTIONS[0]}", "", output["summary"], ""]
    lines += _counts_table(facts)
    lines.append("")
    lines.append("锚点：" + "；".join(facts["anchors"]))
    lines.append("")

    lines += [
        f"## {spec.REPORT_SECTIONS[1]}",
        "",
        f"- 信访人：{petitioner.get('name', '未填写')}，人数 {petitioner['headcount']} 人，"
        f"渠道 {petitioner['channel']}",
        f"- 首次提出：{'是' if petitioner['first_time'] else '否'}；"
        f"此前答复状态：{petitioner['prior_reply']}",
        f"- 必需材料条目：{facts['material_total']} 项",
        "",
        "| 序号 | 事项 | 类别 | 优先级 | 收到日 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in facts["items"]:
        lines.append(
            f"| {item['seq']} | {_cell(item['matter_id'])} | {item['category_label']} | "
            f"{item['priority_label']} | {item['received_date']} |"
        )
    lines.append("")
    lines.append("| 材料编号 | 材料 | 所属事项 | 状态 |")
    lines.append("| --- | --- | --- | --- |")
    for document in facts["documents"]:
        lines.append(
            f"| {_cell(document['doc_id'])} | {_cell(document['name'])} | "
            f"{_cell(document['matter_id'])} | {spec.DOCUMENT_LABELS[document['state']]} |"
        )
    lines.append("")

    lines += [
        f"## {spec.REPORT_SECTIONS[2]}",
        "",
        "| 事项编号 | 事项 | 承办单位 | 结论 | 依据 | 受理截止 | 办理截止 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in facts["items"]:
        lines.append(
            f"| P-{item['seq']:02d} | {_cell(item['matter_id'])} | "
            f"{_cell(item['responsible_unit'])} | {item['status_label']} | "
            f"{'、'.join(item['basis_refs'])} | {item['accept_deadline'] or '不适用'} | "
            f"{item['reply_deadline'] or '不适用'} |"
        )
    lines.append("")

    lines += [f"## {spec.REPORT_SECTIONS[3]}", ""]
    decisions = {item["matter_id"]: item for item in output["decisions"]}
    for item in facts["items"]:
        decision = decisions.get(item["matter_id"], {})
        lines.append(f"### {item['matter_id']} {item['category_label']}")
        lines.append("")
        lines.append(f"- 事项：{item['summary']}")
        lines.append(f"- 决定：{item['status_label']}；承办：{item['responsible_unit']}")
        reason = decision.get("reason", "（模型未提供该事项理由）")
        lines.append(f"- 理由：{reason}")
        lines.append(f"- 启用规则：{'、'.join(_rule_text(ref) for ref in item['basis_refs'])}")
        lines.append("")

    lines += [
        f"## {spec.REPORT_SECTIONS[4]}",
        "",
        "| 缺口编号 | 事项 | 材料 | 状态 | 处理口径 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for gap in facts["gaps"]:
        lines.append(
            f"| G-{gap['gap_id'].split('-')[1]} | {_cell(gap['matter_id'])} | "
            f"{_cell(gap['material'])} | {gap['state_label']} | 一次性书面告知补正（R-MAT-01） |"
        )
    if not facts["gaps"]:
        lines.append("| 无 | 无 | 无 | 无 | 无需补正 |")
    lines.append("")

    lines += [
        f"## {spec.REPORT_SECTIONS[5]}",
        "",
        "| 要点编号 | 事项 | 要点 | 依据 |",
        "| --- | --- | --- | --- |",
    ]
    for index, point in enumerate(output["reply_points"], start=1):
        lines.append(
            f"| A-{index:02d} | {_cell(point['matter_id'])} | {_cell(point['text'])} | "
            f"{point['basis_ref']} |"
        )
    lines.append("")

    lines += [
        f"## {spec.REPORT_SECTIONS[6]}",
        "",
        "| 风险编号 | 等级 | 说明 |",
        "| --- | --- | --- |",
    ]
    for index, risk in enumerate(output["risks"], start=1):
        lines.append(f"| R-{index:02d} | {risk['level']} | {_cell(risk['text'])} |")
    lines.append("")

    lines += [f"## {spec.REPORT_SECTIONS[7]}", "", "| 规则 | 名称 | 口径 |", "| --- | --- | --- |"]
    for rule in spec.RULES:
        lines.append(
            f"| {rule['rule_id']} | {_cell(rule['name'])} | {_cell(rule['text'])} |"
        )
    lines.append("")
    lines.append("| 门禁 | 校验项 | 结果 |")
    lines.append("| --- | --- | --- |")
    for gate in gates:
        lines.append(
            f"| {gate['check_id']} | {_cell(gate['label'])} | "
            f"{'通过' if gate['passed'] else '未通过'} |"
        )
    lines.append("")
    lines.append("来源：")
    for source in facts["sources"]:
        lines.append(f"- {source['name']}（{source['version']}）")
    lines.append("")
    return "\n".join(lines)


def _rule_text(rule_id: str) -> str:
    rule = spec.RULE_INDEX.get(rule_id)
    return f"{rule_id} {rule['name']}" if rule else rule_id


def render_package(case: dict, facts: dict, output: dict) -> str:
    counts = facts["counts"]
    lines = [
        f"package: {case['title']}",
        f"case_id: {case['case_id']}",
        f"rule_version: {spec.RULE_VERSION}",
        f"as_of: {case['as_of']}",
        f"anchors: {' | '.join(facts['anchors'])}",
        "",
    ]
    decisions = {item["matter_id"]: item for item in output["decisions"]}
    for item in facts["items"]:
        decision = decisions.get(item["matter_id"], {})
        lines.append(f"## P-{item['seq']:02d} {item['matter_id']} {item['category_label']}")
        lines.append(f"status: {item['decision']}")
        lines.append(f"unit: {item['responsible_unit']}")
        lines.append(f"basis: {', '.join(item['basis_refs'])}")
        lines.append(f"accept_deadline: {item['accept_deadline'] or 'n/a'}")
        lines.append(f"reply_deadline: {item['reply_deadline'] or 'n/a'}")
        lines.append(f"gaps: {', '.join(gap['material'] for gap in item['gaps']) or 'none'}")
        lines.append(f"reason: {decision.get('reason', '（模型未提供该事项理由）')}")
        lines.append("")
    lines.append("reply_points:")
    for point in output["reply_points"]:
        lines.append(
            f"- {point['matter_id']}#{point['point_no']} [{point['basis_ref']}] {point['text']}"
        )
    lines.append("")
    lines.append("risks:")
    for risk in output["risks"]:
        lines.append(f"- [{risk['level']}] {risk['text']}")
    lines.append("")
    lines.append(
        "counts: "
        f"matters={counts['matter_count']} accepted={counts['accepted_count']} "
        f"rejected={counts['rejected_count']} transferred={counts['transferred_count']} "
        f"closed={counts['closed_count']} gaps={counts['gap_total']} "
        f"urgent={facts['urgent_count']} materials={facts['material_total']}"
    )
    lines.append(f"summary: {output['summary']}")
    lines.append("")
    return "\n".join(lines)

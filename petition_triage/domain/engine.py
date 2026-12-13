"""Triage orchestration: program facts -> model narrative -> gates -> record."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from . import facts as facts_mod
from . import gate as gate_mod
from . import model as model_mod
from . import render, spec, store

ARTIFACT_KIND = "分办建议与答复草稿"
MODEL_TASK = "结合事项语义选择分办去向并生成有依据答复要点"
EDITABLE_KEYS = ("reasons", "summary")


class ReportMissingError(LookupError):
    """Raised when a report id is unknown."""


class AlreadyConfirmedError(RuntimeError):
    """Raised when a confirmed report is changed again."""


class EditRejectedError(ValueError):
    """Raised when an edit breaks the gates."""


class TamperError(RuntimeError):
    """Raised when stored content no longer matches its proof."""


def make_report_id(case: dict, draft: str) -> str:
    seed = f"{facts_mod.canonical_digest(case)}:{hashlib.sha256(draft.encode()).hexdigest()}"
    return spec.REPORT_PREFIX + hashlib.sha256(seed.encode()).hexdigest()[:12].upper()


def _proof(case_digest: str, report: str, package: str) -> str:
    return hashlib.sha256(f"{case_digest}:{report}:{package}".encode()).hexdigest()


def build_draft(case: dict) -> dict[str, Any]:
    facts_mod.validate_case(case)
    items = [facts_mod.evaluate_matter(case, matter) for matter in case["facts"]["matters"]]
    facts = facts_mod.compute_facts(case, items)
    draft = facts_mod.draft_text(case, facts)
    return {
        "schema_version": spec.SCHEMA_VERSION,
        "case_id": case["case_id"].strip(),
        "status": "model_pending",
        "artifact_kind": ARTIFACT_KIND,
        "model_task": MODEL_TASK,
        "input_sha256": facts_mod.canonical_digest(case),
        "report_id": make_report_id(case, draft),
        "hard_fact_summary": {
            "counts": facts["counts"],
            "urgent_count": facts["urgent_count"],
            "nearest_deadline": facts["nearest_deadline"],
            "anchors": facts["anchors"],
        },
        "matter_ids": [item["matter_id"] for item in facts["items"]],
        "notice": (
            "阶段 B：分办结论、承办单位、依据与时限均由程序计算，模型只写理由与答复要点，"
            "须通过 28 项门禁并人工确认后落库。"
        ),
    }


def _write_evidence(record: dict, root: Path) -> None:
    """Write evidence with LF so local Windows bytes equal CI bytes."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "report.md").write_text(record["report"], encoding="utf-8", newline="\n")
    (root / "package.txt").write_text(record["package"], encoding="utf-8", newline="\n")
    (root / "summary.json").write_text(
        json.dumps(
            {
                "report_id": record["report_id"],
                "case_id": record["case_id"],
                "counts": record["counts"],
                "gates": {"passed": record["gates_passed"], "total": record["gates_total"]},
                "anchors": record["facts"]["anchors"],
                "proof": record["proof"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
        newline="\n",
    )


def _record_from(
    case: dict,
    facts: dict,
    output: dict,
    report_id: str,
    gates: list[dict],
    edits: dict | None = None,
) -> dict[str, Any]:
    report = render.render_report(case, facts, output, gates)
    package = render.render_package(case, facts, output)
    digest = facts_mod.canonical_digest(case)
    return {
        "report_id": report_id,
        "case_id": case["case_id"].strip(),
        "title": case["title"].strip(),
        "input_sha256": digest,
        "version": spec.SCHEMA_VERSION,
        "status": "draft",
        "counts": facts["counts"],
        "gates_passed": sum(1 for gate in gates if gate["passed"]),
        "gates_total": len(gates),
        "payload": output,
        "facts": facts,
        "gates": gates,
        "report": report,
        "package": package,
        "proof": _proof(digest, report, package),
        "edits": edits or {},
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def _render(facts: dict[str, Any], output: dict[str, Any]) -> tuple[str, str, list[dict]]:
    """Render and gate an output against facts that already carry the case."""
    case = facts["case"]
    probe = _record_from(case, facts, output, "PTR-PROBE", [])
    gates = gate_mod.run_gates(case, facts, output, probe["report"])
    rendered = _record_from(case, facts, output, "PTR-PROBE", gates)
    return rendered["report"], rendered["package"], gates


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def run_report(case: dict, transport: Any | None = None) -> dict[str, Any]:
    facts_mod.validate_case(case)
    items = [facts_mod.evaluate_matter(case, matter) for matter in case["facts"]["matters"]]
    base = facts_mod.compute_facts(case, items)
    payload = model_mod.build_payload(case, base)
    output, _ = model_mod.call_model(payload, transport)
    report_id = make_report_id(case, facts_mod.draft_text(case, base))
    facts = {**base, "case": case}
    probe = _record_from(case, base, output, report_id, [])
    gates = gate_mod.run_gates(case, base, output, probe["report"])
    if any(not gate["passed"] for gate in gates):
        raise gate_mod.GateFailure(gates)
    record = _record_from(case, facts, output, report_id, gates)
    store.save(record, "draft")
    evidence_root = os.environ.get("PETITION_TRIAGE_SYNTHETIC_EVIDENCE", "").strip()
    if evidence_root:
        _write_evidence(record, Path(evidence_root))
    return record


def _apply(case: dict, facts: dict, output: dict, edits: dict) -> dict:
    merged = json.loads(json.dumps(output))
    reasons = edits.get("reasons") or {}
    if reasons:
        decisions = {item["matter_id"]: item for item in merged["decisions"]}
        for matter_id, text in reasons.items():
            if matter_id not in decisions:
                raise EditRejectedError(f"unknown matter_id: {matter_id}")
            if not isinstance(text, str) or not text.strip():
                raise EditRejectedError(f"reason for {matter_id} must be non-empty text")
            decisions[matter_id]["reason"] = text.strip()
    summary = edits.get("summary")
    if summary is not None:
        if not isinstance(summary, str) or not summary.strip():
            raise EditRejectedError("summary must be non-empty text")
        merged["summary"] = summary.strip()
    return merged


def apply_edits(report_id: str, edits: dict) -> dict[str, Any]:
    unknown = set(edits) - set(EDITABLE_KEYS)
    if unknown:
        raise EditRejectedError(f"unsupported edit keys: {sorted(unknown)}")
    record = store.get(report_id)
    if record is None:
        raise ReportMissingError(f"unknown report: {report_id}")
    if record["status"] == "confirmed":
        raise AlreadyConfirmedError(f"report {report_id} is already confirmed")

    case = record["facts"]["case"]
    facts = facts_mod.compute_facts(case)
    merged = _apply(case, facts, record["payload"], edits)
    probe = _record_from(case, facts, merged, report_id, [])
    gates = gate_mod.run_gates(case, facts, merged, probe["report"])
    if any(not gate["passed"] for gate in gates):
        raise gate_mod.GateFailure(gates)
    updated = _record_from(case, facts, merged, report_id, gates, edits)
    if record.get("agent_plan"):
        updated["agent_plan"] = record["agent_plan"]
        updated["plan_sha256"] = record.get("plan_sha256", "")
        updated["final_sha256"] = record.get("final_sha256", "")
        updated["agent_summary"] = record.get("agent_summary")
    store.save(updated, "edit")
    return updated


def confirm_report(report_id: str) -> dict[str, Any]:
    record = store.get(report_id)
    if record is None:
        raise ReportMissingError(f"unknown report: {report_id}")
    if record["status"] == "confirmed":
        raise AlreadyConfirmedError(f"report {report_id} is already confirmed")
    expected = _proof(record["input_sha256"], record["report"], record["package"])
    if expected != record["proof"]:
        raise TamperError(f"report {report_id} content no longer matches its proof")
    if record["gates_passed"] != record["gates_total"]:
        raise gate_mod.GateFailure(record["gates"])
    record["status"] = "confirmed"
    store.save(record, "confirm")
    return record

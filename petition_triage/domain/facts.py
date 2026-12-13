"""Input validation and program-first triage computation."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import spec

REQUIRED_FIELDS = ("case_id", "title", "context", "as_of", "facts", "sources")
MATTER_FIELDS = ("matter_id", "category", "summary", "received_date")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")


class CaseValidationError(ValueError):
    """Raised when an input case misses required facts or sources."""


def load_case(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CaseValidationError("case root must be a JSON object")
    return data


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CaseValidationError(f"{field} must be a non-empty string")
    return value.strip()


def _date(value: Any, field: str) -> date:
    text = _text(value, field)
    if not DATE_RE.match(text):
        raise CaseValidationError(f"{field} must be YYYY-MM-DD")
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise CaseValidationError(f"{field} is not a valid date: {text}") from error


def validate_case(case: dict[str, Any]) -> None:
    for field in REQUIRED_FIELDS:
        if field not in case:
            raise CaseValidationError(f"missing field: {field}")
    for field in ("case_id", "title", "context"):
        _text(case[field], field)
    _date(case["as_of"], "as_of")

    facts = case["facts"]
    if not isinstance(facts, dict):
        raise CaseValidationError("facts must be an object")
    region = facts.get("region")
    if not isinstance(region, dict):
        raise CaseValidationError("facts.region must be an object")
    for field in ("province", "city", "county", "level"):
        _text(region.get(field), f"facts.region.{field}")
    if region["level"] != "county":
        raise CaseValidationError("facts.region.level must be 'county'")

    petitioner = facts.get("petitioner")
    if not isinstance(petitioner, dict):
        raise CaseValidationError("facts.petitioner must be an object")
    headcount = petitioner.get("headcount")
    if not isinstance(headcount, int) or headcount < 1:
        raise CaseValidationError("facts.petitioner.headcount must be a positive integer")
    if petitioner.get("channel") not in spec.CHANNELS:
        raise CaseValidationError("facts.petitioner.channel is not supported")
    if petitioner.get("prior_reply") not in spec.PRIOR_REPLIES:
        raise CaseValidationError("facts.petitioner.prior_reply is not supported")
    if not isinstance(petitioner.get("first_time"), bool):
        raise CaseValidationError("facts.petitioner.first_time must be a boolean")

    matters = facts.get("matters")
    if not isinstance(matters, list) or not matters:
        raise CaseValidationError("facts.matters must be a non-empty array")
    seen: set[str] = set()
    for index, matter in enumerate(matters):
        if not isinstance(matter, dict):
            raise CaseValidationError(f"facts.matters[{index}] must be an object")
        for field in MATTER_FIELDS:
            if field not in matter:
                raise CaseValidationError(f"facts.matters[{index}].{field} is required")
        matter_id = _text(matter["matter_id"], f"facts.matters[{index}].matter_id")
        if matter_id in seen:
            raise CaseValidationError(f"duplicate matter_id: {matter_id}")
        seen.add(matter_id)
        if matter["category"] not in spec.CATEGORIES:
            raise CaseValidationError(f"facts.matters[{index}].category is not supported")
        _text(matter["summary"], f"facts.matters[{index}].summary")
        _date(matter["received_date"], f"facts.matters[{index}].received_date")
        for flag in ("urgent_flag", "escalated", "legal_dispute"):
            if not isinstance(matter.get(flag, False), bool):
                raise CaseValidationError(f"facts.matters[{index}].{flag} must be a boolean")
        headcount = matter.get("headcount", 1)
        if not isinstance(headcount, int) or headcount < 1:
            raise CaseValidationError(f"facts.matters[{index}].headcount must be positive")
        documents = matter.get("documents", [])
        if not isinstance(documents, list):
            raise CaseValidationError(f"facts.matters[{index}].documents must be an array")
        for d_index, document in enumerate(documents):
            if not isinstance(document, dict):
                raise CaseValidationError(f"facts.matters[{index}].documents[{d_index}] bad")
            _text(document.get("doc_id"), f"matters[{index}].documents[{d_index}].doc_id")
            _text(document.get("name"), f"matters[{index}].documents[{d_index}].name")
            if document.get("state") not in spec.DOCUMENT_STATES:
                raise CaseValidationError(f"matters[{index}].documents[{d_index}].state bad")
            if document.get("state") == "expired":
                _date(document.get("valid_until"), f"matters[{index}].documents[{d_index}].valid")

    sources = case["sources"]
    if not isinstance(sources, list) or not sources:
        raise CaseValidationError("sources must be a non-empty array")
    if len(sources) > spec.MAX_SOURCES:
        raise CaseValidationError(f"sources must not exceed {spec.MAX_SOURCES}")
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise CaseValidationError(f"sources[{index}] must be an object")
        _text(source.get("name"), f"sources[{index}].name")
        _text(source.get("version"), f"sources[{index}].version")


def canonical_digest(case: dict[str, Any]) -> str:
    payload = json.dumps(case, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def numbers_in(text: str) -> set[str]:
    return set(NUMBER_RE.findall(text or ""))


def format_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def _is_urgent(matter: dict, petitioner: dict) -> bool:
    if matter.get("urgent_flag"):
        return True
    headcount = matter.get("headcount", petitioner["headcount"])
    return headcount >= spec.URGENT_HEADCOUNT


def _document_index(matter: dict) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for document in matter.get("documents", []):
        index[document["name"]] = document
        index.setdefault(document["doc_id"], document)
    return index


def evaluate_matter(case: dict, matter: dict) -> dict:
    facts = case["facts"]
    petitioner = facts["petitioner"]
    received = date.fromisoformat(matter["received_date"])
    as_of = date.fromisoformat(case["as_of"])
    urgent = _is_urgent(matter, petitioner)
    legal = bool(matter.get("legal_dispute")) or matter["category"] == "legal"
    escalated = bool(matter.get("escalated"))
    repeated = not petitioner["first_time"] and petitioner["prior_reply"] == "answered"
    unit_map = spec.CITY_UNITS if escalated else spec.CATEGORY_UNITS
    unit = unit_map[matter["category"]]

    if legal:
        decision, basis = "rejected", ["R-SCOPE-01"]
        accept_deadline = reply_deadline = None
    elif repeated:
        decision, basis = "closed", ["R-DUP-01"]
        accept_deadline = reply_deadline = None
    elif escalated:
        decision, basis = "transferred", ["R-JUR-01"]
        accept_deadline = None
        reply_deadline = received + timedelta(days=spec.TRANSFER_DAYS)
    else:
        decision, basis = "accepted", ["R-JUR-01", "R-TIME-01"]
        accept_deadline = received + timedelta(days=spec.ACCEPT_DAYS)
        reply_deadline = received + timedelta(
            days=spec.URGENT_REPLY_DAYS if urgent else spec.REPLY_DAYS
        )
        if urgent:
            basis.append("R-TIME-02")

    documents = _document_index(matter)
    gaps = []
    for name in spec.REQUIRED_DOCS[matter["category"]]:
        document = documents.get(name)
        if document is None:
            gaps.append({"material": name, "state": "absent"})
            continue
        if document["state"] == "absent":
            gaps.append({"material": name, "state": "absent"})
        elif document["state"] == "expired":
            gaps.append({"material": name, "state": "expired"})

    return {
        "matter_id": matter["matter_id"],
        "category": matter["category"],
        "category_label": spec.CATEGORY_LABELS[matter["category"]],
        "summary": matter["summary"].strip(),
        "received_date": matter["received_date"],
        "priority": "urgent" if urgent else "normal",
        "priority_label": spec.PRIORITY_LABELS["urgent" if urgent else "normal"],
        "decision": decision,
        "status_label": spec.STATUS_LABELS[decision],
        "responsible_unit": unit,
        "basis_refs": basis,
        "accept_deadline": accept_deadline.isoformat() if accept_deadline else None,
        "reply_deadline": reply_deadline.isoformat() if reply_deadline else None,
        "gaps": gaps,
        "overdue": bool(reply_deadline and reply_deadline < as_of),
    }


def compute_facts(case: dict, items: list[dict] | None = None) -> dict:
    items = items or [evaluate_matter(case, matter) for matter in case["facts"]["matters"]]
    ordered = spec.sort_matters(items)
    for index, item in enumerate(ordered, start=1):
        item["seq"] = index

    gap_rows: list[dict] = []
    for item in ordered:
        for gap in item["gaps"]:
            gap_rows.append(
                {
                    "gap_id": f"G-{len(gap_rows) + 1:02d}",
                    "matter_id": item["matter_id"],
                    "material": gap["material"],
                    "state": gap["state"],
                    "state_label": spec.DOCUMENT_LABELS[gap["state"]],
                }
            )

    minutes = [item["reply_deadline"] for item in ordered if item["reply_deadline"]]
    nearest_deadline = min(minutes) if minutes else None
    top = ordered[0] if ordered else None
    counts = {
        "matter_count": len(ordered),
        "accepted_count": sum(1 for item in ordered if item["decision"] == "accepted"),
        "rejected_count": sum(1 for item in ordered if item["decision"] == "rejected"),
        "transferred_count": sum(1 for item in ordered if item["decision"] == "transferred"),
        "closed_count": sum(1 for item in ordered if item["decision"] == "closed"),
        "gap_total": len(gap_rows),
    }
    urgent_count = sum(1 for item in ordered if item["priority"] == "urgent")
    material_total = sum(len(spec.REQUIRED_DOCS[item["category"]]) for item in ordered)

    anchors = [
        f"事项 {counts['matter_count']} 项",
        f"受理 {counts['accepted_count']} 项",
        f"急件 {urgent_count} 项",
        f"材料缺口 {counts['gap_total']} 份",
        f"最近截止 {nearest_deadline}" if nearest_deadline else "最近截止 无",
    ]

    numbers: set[str] = {str(value) for value in counts.values()}
    numbers.update({"15", "60", "30", "5", str(case["facts"]["petitioner"]["headcount"])})
    numbers.add(str(urgent_count))
    for item in ordered:
        for key in ("received_date", "accept_deadline", "reply_deadline"):
            if item[key]:
                numbers.update(item[key].split("-"))
    for index in range(1, spec.POINTS_MAX + 1):
        numbers.add(str(index))

    sources = [
        {"name": item["name"].strip(), "version": item["version"].strip()}
        for item in case["sources"]
    ]
    return {
        "counts": counts,
        "urgent_count": urgent_count,
        "material_total": material_total,
        "items": ordered,
        "gaps": gap_rows,
        "nearest_deadline": nearest_deadline,
        "top_matter": {
            "matter_id": top["matter_id"],
            "summary": top["summary"],
            "responsible_unit": top["responsible_unit"],
        }
        if top
        else None,
        "overdue_count": sum(1 for item in ordered if item["overdue"]),
        "anchors": anchors,
        "numbers": sorted(numbers),
        "documents": [
            {
                "doc_id": document["doc_id"],
                "name": document["name"],
                "state": document["state"],
                "state_label": spec.DOCUMENT_LABELS[document["state"]],
                "valid_until": document.get("valid_until"),
                "issued_by": document.get("issued_by", ""),
                "matter_id": matter["matter_id"],
            }
            for matter in case["facts"]["matters"]
            for document in matter.get("documents", [])
        ],
        "sources": sources,
        "rule_version": spec.RULE_VERSION,
    }


def full_facts(case: dict[str, Any]) -> dict[str, Any]:
    """Program facts plus the case context needed by the read-only tools."""
    items = [evaluate_matter(case, matter) for matter in case["facts"]["matters"]]
    facts = compute_facts(case, items)
    return {
        **facts,
        "case": case,
        "case_id": case["case_id"].strip(),
        "title": case["title"].strip(),
        "as_of": case["as_of"],
        "region": case["facts"]["region"],
        "petitioner": case["facts"]["petitioner"],
    }


def draft_text(case: dict, facts: dict) -> str:
    payload = {
        "case_id": case["case_id"],
        "counts": facts["counts"],
        "items": [
            {
                "matter_id": item["matter_id"],
                "decision": item["decision"],
                "responsible_unit": item["responsible_unit"],
                "reply_deadline": item["reply_deadline"],
                "basis_refs": item["basis_refs"],
            }
            for item in facts["items"]
        ],
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def trace_text(facts: dict) -> str:
    return " | ".join(facts["anchors"])

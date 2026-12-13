"""Seven read-only tools for the petition-triage agent."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import date
from typing import Any

from . import spec

TOOL_STEP_LIMIT = 5
TOOL_VERSION = "stage-c-v1"


class ToolError(Exception):
    """Base class for evidence tool failures."""


class ToolNotFoundError(ToolError):
    pass


class ToolArgumentError(ToolError):
    pass


class ToolRegistry:
    """Read-only deterministic facts over immutable program facts."""

    def __init__(self, facts: dict[str, Any]) -> None:
        self.facts = facts
        self._tools: dict[str, tuple[str, set[str], Callable[[dict[str, Any]], Any]]] = {
            "triage_overview": (
                "查看批次数、四类结论计数、急件数、材料总数、缺口总数与五项锚点。",
                set(),
                self._triage_overview,
            ),
            "matter_detail": (
                "按事项 ID 查看类别、诉求、优先级、结论、承办单位、依据与时限。",
                {"matter_id"},
                self._matter_detail,
            ),
            "document_detail": (
                "按材料 ID 查看状态、有效期、出具方与所属事项。",
                {"doc_id"},
                self._document_detail,
            ),
            "deadline_detail": (
                "按事项 ID 查看受理日、受理截止、答复截止、是否逾期与剩余天数。",
                {"matter_id"},
                self._deadline_detail,
            ),
            "gap_detail": (
                "按缺口 ID 查看材料、成因、所属事项与补正口径。",
                {"gap_id"},
                self._gap_detail,
            ),
            "rule_detail": (
                "按规则编号查看规则名称与原文，供模型引用依据前核对。",
                {"rule_id"},
                self._rule_detail,
            ),
            "triage_candidates": (
                "列出全部事项的程序结论、承办单位、时限与缺口，供模型写逐条分办说明前核对。",
                set(),
                self._triage_candidates,
            ),
        }

    def describe(self) -> list[dict[str, Any]]:
        return [
            {"name": name, "description": item[0], "parameters": sorted(item[1])}
            for name, item in self._tools.items()
        ]

    def call(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        if name not in self._tools:
            raise ToolNotFoundError(f"unknown tool: {name}")
        _description, expected, handler = self._tools[name]
        given = set((args or {}).keys())
        if given != expected:
            raise ToolArgumentError(
                f"{name} takes parameters {sorted(expected)}; got {sorted(given)}"
            )
        observation = handler(args or {})
        clean = json.loads(json.dumps(observation, ensure_ascii=False))
        return {
            "tool": name,
            "args": dict(sorted((args or {}).items())),
            "observation": clean,
            "observation_sha256": hashlib.sha256(
                json.dumps(clean, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest(),
        }

    def _matter(self, matter_id: str) -> dict[str, Any]:
        for item in self.facts["items"]:
            if item["matter_id"] == matter_id:
                return item
        raise ToolArgumentError(f"unknown matter_id: {matter_id}")

    def _triage_overview(self, _args: dict[str, Any]) -> dict[str, Any]:
        facts = self.facts
        return {
            "case_id": facts["case_id"],
            "title": facts["title"],
            "as_of": facts["as_of"],
            "region": facts["region"],
            "petitioner": facts["petitioner"],
            "counts": facts["counts"],
            "urgent_count": facts["urgent_count"],
            "material_total": facts["material_total"],
            "gap_total": facts["counts"]["gap_total"],
            "overdue_count": facts["overdue_count"],
            "nearest_deadline": facts["nearest_deadline"],
            "anchors": list(facts["anchors"]),
            "items": [
                {
                    "matter_id": item["matter_id"],
                    "category": item["category"],
                    "category_label": item["category_label"],
                    "decision": item["decision"],
                    "status_label": item["status_label"],
                    "priority": item["priority"],
                    "reply_deadline": item["reply_deadline"],
                    "gap_count": len(item["gaps"]),
                }
                for item in facts["items"]
            ],
            "sources": list(facts["sources"]),
        }

    def _matter_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        item = self._matter(str(args["matter_id"]))
        return {
            "matter": item,
            "rules": [
                {"rule_id": ref, "name": spec.RULE_INDEX.get(ref, {}).get("name", "")}
                for ref in item["basis_refs"]
            ],
        }

    def _document_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        doc_id = str(args["doc_id"])
        document = next(
            (item for item in self.facts["documents"] if item["doc_id"] == doc_id), None
        )
        if document is None:
            raise ToolArgumentError(f"unknown doc_id: {doc_id}")
        matter = next(
            (item for item in self.facts["items"] if item["matter_id"] == document["matter_id"]),
            None,
        )
        gaps = [gap for gap in self.facts["gaps"] if gap["matter_id"] == document["matter_id"]]
        return {"document": document, "matter": matter, "gaps": gaps}

    def _deadline_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        item = self._matter(str(args["matter_id"]))
        as_of = date.fromisoformat(self.facts["as_of"])
        remaining = (
            date.fromisoformat(item["reply_deadline"]) - as_of
        ).days if item["reply_deadline"] else None
        return {
            "matter_id": item["matter_id"],
            "received_date": item["received_date"],
            "accept_deadline": item["accept_deadline"],
            "reply_deadline": item["reply_deadline"],
            "priority": item["priority"],
            "priority_label": item["priority_label"],
            "overdue": item["overdue"],
            "remaining_days": remaining,
            "basis_refs": list(item["basis_refs"]),
        }

    def _gap_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        gap_id = str(args["gap_id"])
        gap = next((item for item in self.facts["gaps"] if item["gap_id"] == gap_id), None)
        if gap is None:
            raise ToolArgumentError(f"unknown gap_id: {gap_id}")
        matter = self._matter(gap["matter_id"])
        document = next(
            (
                item
                for item in self.facts["documents"]
                if item["matter_id"] == gap["matter_id"] and item["name"] == gap["material"]
            ),
            None,
        )
        return {
            "gap": gap,
            "matter": {
                "matter_id": matter["matter_id"],
                "category_label": matter["category_label"],
                "decision": matter["decision"],
                "responsible_unit": matter["responsible_unit"],
                "reply_deadline": matter["reply_deadline"],
            },
            "document": document,
        }

    def _rule_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        rule_id = str(args["rule_id"])
        rule = spec.RULE_INDEX.get(rule_id)
        if rule is None:
            raise ToolArgumentError(f"unknown rule_id: {rule_id}")
        return {"rule": rule}

    def _triage_candidates(self, _args: dict[str, Any]) -> dict[str, Any]:
        return {
            "as_of": self.facts["as_of"],
            "counts": dict(self.facts["counts"]),
            "items": [
                {
                    "matter_id": item["matter_id"],
                    "category_label": item["category_label"],
                    "summary": item["summary"],
                    "decision": item["decision"],
                    "status_label": item["status_label"],
                    "priority": item["priority"],
                    "responsible_unit": item["responsible_unit"],
                    "basis_refs": list(item["basis_refs"]),
                    "accept_deadline": item["accept_deadline"],
                    "reply_deadline": item["reply_deadline"],
                    "gaps": list(item["gaps"]),
                }
                for item in self.facts["items"]
            ],
        }


__all__ = [
    "TOOL_STEP_LIMIT",
    "TOOL_VERSION",
    "ToolArgumentError",
    "ToolError",
    "ToolNotFoundError",
    "ToolRegistry",
]

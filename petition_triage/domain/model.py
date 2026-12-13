"""Runtime model client with a strict output contract."""
from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request
from typing import Any

from . import spec

ENV_BASE_URL = "PETITION_TRIAGE_MODEL_BASE_URL"
ENV_API_KEY = "PETITION_TRIAGE_MODEL_API_KEY"
ENV_MODEL = "PETITION_TRIAGE_MODEL_NAME"
ENV_TIMEOUT = "PETITION_TRIAGE_MODEL_TIMEOUT"


class ModelConfigError(RuntimeError):
    """Raised when the runtime model endpoint is not configured."""


class ModelTimeoutError(RuntimeError):
    """Raised when the model call exceeds the configured timeout."""


class ModelHTTPError(RuntimeError):
    """Raised when the model endpoint returns a non-200 response."""


class ModelOutputError(RuntimeError):
    """Raised when the model output breaks the schema."""


SYSTEM_PROMPT = (
    "你是政务信访分诊助手。程序已经按信访工作规则算出每个事项的受理结论、承办单位、依据条款与办理时限，"
    "这些结论不可更改。你的任务只有两件：一是为每个事项写一句分办理由，二是为受理类事项写逐项答复要点，"
    "并给出风险预警与总摘要。要求：1) 结论、承办单位、依据条款编号必须与输入完全一致，"
    "不得改写、不得新增事项；2) 理由必须点明承办单位或依据条款，说明为什么这样分办；"
    "3) 答复要点必须使用可执行动作词，引用依据条款编号；"
    "4) 所有数字只能来自输入白名单，不得新造数量、期限或日期；5) 不得出现承诺性表述或内部渠道暗示；"
    "6) 只输出 JSON，不要解释。"
)

OUTPUT_SCHEMA = {
    "source_facts": {key: "int" for key in spec.SOURCE_FACT_KEYS},
    "decisions": [
        {
            "matter_id": "str",
            "decision": "accepted|rejected|transferred|closed",
            "responsible_unit": "str",
            "reason": "str",
            "basis_refs": ["R-..."],
        }
    ],
    "reply_points": [
        {"matter_id": "str", "point_no": "int", "text": "str", "basis_ref": "R-..."}
    ],
    "risks": [{"level": "高|中|低", "text": "str"}],
    "summary": "str",
}


def build_payload(case: dict, facts: dict) -> dict:
    return {
        "task": "petition_triage",
        "rule_version": spec.RULE_VERSION,
        "region": case["facts"]["region"],
        "petitioner": case["facts"]["petitioner"],
        "as_of": case["as_of"],
        "counts": facts["counts"],
        "urgent_count": facts["urgent_count"],
        "material_total": facts["material_total"],
        "nearest_deadline": facts["nearest_deadline"],
        "anchors": facts["anchors"],
        "numbers": facts["numbers"],
        "rules": list(spec.RULES),
        "items": [
            {
                "matter_id": item["matter_id"],
                "category": item["category"],
                "summary": item["summary"],
                "priority": item["priority"],
                "given_decision": item["decision"],
                "given_status_label": item["status_label"],
                "responsible_unit": item["responsible_unit"],
                "basis_refs": item["basis_refs"],
                "accept_deadline": item["accept_deadline"],
                "reply_deadline": item["reply_deadline"],
                "gaps": [gap["material"] for gap in item["gaps"]],
            }
            for item in facts["items"]
        ],
        "limits": {
            "reason": [spec.REASON_MIN, spec.REASON_MAX],
            "reply_points": [spec.POINTS_MIN, spec.POINTS_MAX],
            "point_text": [spec.POINT_TEXT_MIN, spec.POINT_TEXT_MAX],
            "risks": [spec.RISK_MIN, spec.RISK_MAX],
            "risk_text": [spec.RISK_TEXT_MIN, spec.RISK_TEXT_MAX],
            "summary": [spec.SUMMARY_MIN, spec.SUMMARY_MAX],
        },
        "required_actions": list(spec.POINT_WORDS),
        "banned_terms": list(spec.BANNED_TERMS) + list(spec.FABRICATION_TERMS),
        "output_schema": OUTPUT_SCHEMA,
    }


def build_messages(payload: dict) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": json.dumps(payload, ensure_ascii=False, sort_keys=True),
        },
    ]


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ModelOutputError(message)


def parse_output(content: str) -> dict[str, Any]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as error:
        raise ModelOutputError(f"output is not JSON: {error}") from error
    _require(isinstance(data, dict), "output must be a JSON object")
    keys = set(data)
    missing = set(spec.OUTPUT_KEYS) - keys
    extra = keys - set(spec.OUTPUT_KEYS)
    _require(not missing, f"output missing keys: {sorted(missing)}")
    _require(not extra, f"output has extra keys: {sorted(extra)}")

    facts = data["source_facts"]
    _require(isinstance(facts, dict), "source_facts must be an object")
    _require(set(facts) == set(spec.SOURCE_FACT_KEYS), "source_facts keys mismatch")
    for key in spec.SOURCE_FACT_KEYS:
        _require(isinstance(facts[key], int), f"source_facts.{key} must be int")

    decisions = data["decisions"]
    _require(isinstance(decisions, list) and decisions, "decisions must be non-empty")
    for index, item in enumerate(decisions):
        _require(isinstance(item, dict), f"decisions[{index}] must be an object")
        _require(set(item) == set(spec.DECISION_KEYS), f"decisions[{index}] keys mismatch")
        _require(isinstance(item["matter_id"], str) and item["matter_id"].strip(), "bad matter_id")
        _require(item["decision"] in spec.STATUSES, f"decisions[{index}].decision invalid")
        for field in ("responsible_unit", "reason"):
            _require(
                isinstance(item[field], str) and item[field].strip(),
                f"decisions[{index}].{field} must be text",
            )
        refs = item["basis_refs"]
        _require(isinstance(refs, list) and refs, f"decisions[{index}].basis_refs needs 1+")
        for ref in refs:
            _require(isinstance(ref, str) and ref in spec.RULE_INDEX, "basis ref unknown")

    points = data["reply_points"]
    _require(isinstance(points, list) and points, "reply_points must be non-empty")
    for index, point in enumerate(points):
        _require(isinstance(point, dict), f"reply_points[{index}] must be an object")
        _require(set(point) == set(spec.POINT_KEYS), f"reply_points[{index}] keys mismatch")
        _require(isinstance(point["matter_id"], str) and point["matter_id"].strip(), "bad matter")
        _require(isinstance(point["point_no"], int), f"reply_points[{index}].point_no must be int")
        _require(
            isinstance(point["text"], str) and point["text"].strip(),
            f"reply_points[{index}].text must be text",
        )
        _require(point["basis_ref"] in spec.RULE_INDEX, f"reply_points[{index}].basis_ref bad")

    risks = data["risks"]
    _require(isinstance(risks, list), "risks must be an array")
    for index, risk in enumerate(risks):
        _require(isinstance(risk, dict), f"risks[{index}] must be an object")
        _require(set(risk) == set(spec.RISK_KEYS), f"risks[{index}] keys mismatch")
        _require(risk["level"] in spec.RISK_LEVELS, f"risks[{index}].level invalid")
        _require(
            isinstance(risk["text"], str) and risk["text"].strip(),
            f"risks[{index}].text must be text",
        )

    _require(isinstance(data["summary"], str) and data["summary"].strip(), "summary required")
    return data


class HttpTransport:
    """Single-shot OpenAI-compatible chat completion transport."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        name: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.base_url = (base_url or os.environ.get(ENV_BASE_URL, "")).strip()
        self.api_key = (api_key or os.environ.get(ENV_API_KEY, "")).strip()
        self.name = (name or os.environ.get(ENV_MODEL, "")).strip()
        raw_timeout = timeout or os.environ.get(ENV_TIMEOUT, "").strip()
        self.timeout = float(raw_timeout) if raw_timeout else 45.0
        if not self.base_url or not self.api_key or not self.name:
            raise ModelConfigError(
                f"configure {ENV_BASE_URL}, {ENV_API_KEY} and {ENV_MODEL}"
            )
        if self.timeout <= 0:
            raise ModelConfigError(f"{ENV_TIMEOUT} must be positive")
        self.requests = 0

    @property
    def requests_made(self) -> int:
        return self.requests

    def complete(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self.name,
            "messages": messages,
            "temperature": 0.3,
            "response_format": {"type": "json_object"},
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        url = self.base_url.rstrip("/") + "/chat/completions"
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        self.requests += 1
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:300]
            raise ModelHTTPError(f"HTTP {error.code}: {detail}") from error
        except TimeoutError as error:
            raise ModelTimeoutError(f"model call timed out after {self.timeout}s") from error
        except urllib.error.URLError as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise ModelTimeoutError(str(reason)) from error
            raise ModelHTTPError(f"connection failed: {reason}") from error
        try:
            envelope = json.loads(raw)
            content = envelope["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as error:
            raise ModelOutputError("response envelope is not a chat completion") from error
        if not isinstance(content, str):
            raise ModelOutputError("message content must be a string")
        return content


def call_model(payload: dict, transport: Any | None = None) -> tuple[dict, Any]:
    transport = transport or HttpTransport()
    content = transport.complete(build_messages(payload))
    return parse_output(content), transport


def probe_model(transport: Any | None = None) -> dict[str, Any]:
    """One minimal request used by the BYOK connectivity check."""
    transport = transport or HttpTransport()
    messages = [
        {"role": "system", "content": "只回复 OK"},
        {"role": "user", "content": "OK"},
    ]
    content = transport.complete(messages)
    requests = getattr(transport, "requests_made", getattr(transport, "requests", 1))
    return {"status": "ok", "detail": content[:80], "requests": requests}

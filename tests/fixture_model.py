"""Synthetic model stub used by tests and the evidence script."""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from petition_triage.domain import spec


def _reason(item: dict) -> str:
    rule = spec.RULE_INDEX[item["basis_refs"][0]]
    return (
        f"{item['responsible_unit']}按《{rule['name']}》归口承办，"
        f"程序认定本事项为{item['given_status_label']}，由承办单位在办理期限内书面答复信访人。"
    )


def _points_for(item: dict) -> list[dict]:
    texts = (
        f"核实{item['summary'][:18]}所述情况，调取台账与凭证并形成书面核查记录。",
        "依据办理结论向信访人书面答复，告知救济途径与复查复核期限。",
    )
    return [
        {
            "matter_id": item["matter_id"],
            "point_no": index,
            "text": text,
            "basis_ref": "R-REPLY-01",
        }
        for index, text in enumerate(texts, start=1)
    ]


def build_output(payload: dict) -> dict:
    items = payload["items"]
    counts = payload["counts"]
    decisions = []
    points: list[dict] = []
    for item in items:
        decisions.append(
            {
                "matter_id": item["matter_id"],
                "decision": item["given_decision"],
                "responsible_unit": item["responsible_unit"],
                "reason": _reason(item),
                "basis_refs": list(item["basis_refs"]),
            }
        )
        if item["given_decision"] == "accepted":
            points.extend(_points_for(item))
    if not points:
        first = items[0]
        points.append(
            {
                "matter_id": first["matter_id"],
                "point_no": 1,
                "text": "告知信访人办理结论与复查复核途径，并留存书面送达凭证。",
                "basis_ref": "R-REPLY-01",
            }
        )

    if payload["urgent_count"]:
        first = {"level": "高", "text": "急件时限压缩，逾期易引发群体性重复访。"}
    else:
        first = {"level": "中", "text": "办理时限较长，需按节点回访避免超期。"}
    risks = [first, {"level": "中", "text": "缺口材料未补正前不得作出实体结论，须留痕告知。"}]
    summary = (
        "本批" + "，".join(payload["anchors"]) + "。"
        "程序按信访工作规则完成分办、时限与材料缺口计算，模型只补充分办理由与答复要点；"
        "涉法涉诉事项引导司法途径，越级事项转送市级对应部门，缺件一次性书面告知补正。"
    )
    return {
        "source_facts": {key: counts[key] for key in spec.SOURCE_FACT_KEYS},
        "decisions": decisions,
        "reply_points": points,
        "risks": risks,
        "summary": summary,
    }


def _agent_decision(messages: list[dict]) -> str:
    """Answer a tool-or-final instruction using the original payload in messages."""
    instruction = messages[-1]["content"]
    marker = "当前进度："
    context = json.loads(instruction.split(marker, 1)[1].strip())
    base = next(
        json.loads(message["content"])
        for message in messages
        if message.get("content", "").startswith("{") and '"items"' in message["content"]
    )
    trace = context.get("trace", [])
    tool_calls = [item for item in trace if item.get("action") == "tool"]
    if not tool_calls:
        action = {
            "action": "tool",
            "tool": "triage_overview",
            "args": {},
            "reason": "先看批次数、结论计数与最近时限。",
        }
    elif len(tool_calls) < 2:
        first = context["statuses"][0]["matter_id"]
        action = {
            "action": "tool",
            "tool": "matter_detail",
            "args": {"matter_id": first},
            "reason": "核对首条事项的类别、依据与时限。",
        }
    else:
        action = {
            "action": "final",
            "output": build_output(base),
            "reason": "两次取证完成，交六字段终稿。",
        }
    return json.dumps(action, ensure_ascii=False)


class StubModel:
    """Threaded OpenAI-compatible stub with failure injection."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.fail_status: int | None = None
        self.raw_content: str | None = None
        self.contents: list[str] | None = None
        self.delay: float = 0.0
        model = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
                model.requests.append(body)
                if model.delay:
                    time.sleep(model.delay)
                if model.fail_status:
                    self.send_response(model.fail_status)
                    self.end_headers()
                    self.wfile.write(b"upstream error")
                    return
                messages = body.get("messages", [])
                last = messages[-1]["content"] if messages else "{}"
                if "当前进度：" in last:
                    content = _agent_decision(messages)
                else:
                    try:
                        payload = json.loads(last)
                    except json.JSONDecodeError:
                        content = "OK"
                    else:
                        content = json.dumps(build_output(payload), ensure_ascii=False)
                if model.raw_content:
                    content = model.raw_content
                elif model.contents:
                    content = model.contents.pop(0)
                envelope = {"choices": [{"message": {"content": content}}]}
                data = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}/v1"

    def __enter__(self) -> StubModel:
        self.thread.start()
        return self

    def start(self) -> StubModel:
        self.thread.start()
        return self

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def __exit__(self, *exc) -> None:
        self.close()

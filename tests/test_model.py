"""Model contract and transport tests."""
from __future__ import annotations

import json

import pytest

from petition_triage.domain import model as model_mod


def test_payload_carries_program_decisions(case, facts):
    payload = model_mod.build_payload(case, facts)
    given = {item["matter_id"]: item["given_decision"] for item in payload["items"]}
    assert given["M-03"] == "rejected"
    assert payload["counts"]["matter_count"] == 4
    assert payload["numbers"]


def test_messages_have_system_and_payload(case, facts):
    messages = model_mod.build_messages(model_mod.build_payload(case, facts))
    assert messages[0]["role"] == "system"
    assert "不可更改" in messages[0]["content"]
    assert json.loads(messages[1]["content"])["task"] == "petition_triage"


def test_parse_accepts_stub_output(output):
    parsed = model_mod.parse_output(json.dumps(output, ensure_ascii=False))
    assert parsed["source_facts"]["matter_count"] == 4


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data.pop("summary"),
        lambda data: data.update(extra=1),
        lambda data: data["source_facts"].update(matter_count="4"),
        lambda data: data["decisions"][0].update(decision="maybe"),
        lambda data: data["decisions"][0]["basis_refs"].append("R-UNKNOWN"),
        lambda data: data["reply_points"][0].update(point_no="1"),
        lambda data: data["risks"][0].update(level="紧急"),
    ],
)
def test_parse_rejects_bad_shape(output, mutate):
    broken = json.loads(json.dumps(output))
    mutate(broken)
    with pytest.raises(model_mod.ModelOutputError):
        model_mod.parse_output(json.dumps(broken, ensure_ascii=False))


def test_parse_rejects_non_json():
    with pytest.raises(model_mod.ModelOutputError):
        model_mod.parse_output("not-json")


def test_missing_config_raises(monkeypatch):
    for name in (
        "PETITION_TRIAGE_MODEL_BASE_URL",
        "PETITION_TRIAGE_MODEL_API_KEY",
        "PETITION_TRIAGE_MODEL_NAME",
    ):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(model_mod.ModelConfigError):
        model_mod.HttpTransport()


def test_stub_transport_returns_output(case, facts, stub):
    transport = model_mod.HttpTransport(
        base_url=stub.base_url, api_key="k", name="m", timeout=5
    )
    result, used = model_mod.call_model(model_mod.build_payload(case, facts), transport)
    assert result["summary"]
    assert used.requests == 1


def test_http_error_mapped(case, facts, stub):
    stub.fail_status = 500
    transport = model_mod.HttpTransport(
        base_url=stub.base_url, api_key="k", name="m", timeout=5
    )
    with pytest.raises(model_mod.ModelHTTPError):
        model_mod.call_model(model_mod.build_payload(case, facts), transport)


def test_bad_content_mapped(case, facts, stub):
    stub.raw_content = "{not json"
    transport = model_mod.HttpTransport(
        base_url=stub.base_url, api_key="k", name="m", timeout=5
    )
    with pytest.raises(model_mod.ModelOutputError):
        model_mod.call_model(model_mod.build_payload(case, facts), transport)


def test_timeout_mapped(case, facts, stub):
    stub.delay = 0.6
    transport = model_mod.HttpTransport(
        base_url=stub.base_url, api_key="k", name="m", timeout=0.1
    )
    with pytest.raises(model_mod.ModelTimeoutError):
        model_mod.call_model(model_mod.build_payload(case, facts), transport)

"""End-to-end flows: engine, storage, CLI and web."""
from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from petition_triage.domain import engine, store
from petition_triage.domain import gate as gate_mod
from petition_triage.iface.cli import app as cli_app
from petition_triage.iface.web import app as web_app
from tests.conftest import SAMPLE

runner = CliRunner()
client = TestClient(web_app)


def _run(case, model_env, store_db) -> dict:
    return engine.run_report(case)


def test_run_report_persists(case, model_env, store_db):
    record = _run(case, model_env, store_db)
    assert record["report_id"].startswith("PTR-")
    assert record["gates_passed"] == record["gates_total"] == 28
    assert record["status"] == "draft"
    assert store.get(record["report_id"])["counts"]["matter_count"] == 4


def test_run_is_deterministic(case, model_env, store_db):
    first = _run(case, model_env, store_db)
    second = _run(case, model_env, store_db)
    assert first["report_id"] == second["report_id"]
    assert first["report"] == second["report"]
    assert first["proof"] == second["proof"]


def test_evidence_files_written(case, model_env, store_db, evidence_dir):
    record = _run(case, model_env, store_db)
    assert (evidence_dir / "report.md").read_text(encoding="utf-8") == record["report"]
    assert (evidence_dir / "package.txt").exists()
    summary = json.loads((evidence_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["gates"] == {"passed": 28, "total": 28}


def test_confirm_locks_record(case, model_env, store_db):
    record = _run(case, model_env, store_db)
    confirmed = engine.confirm_report(record["report_id"])
    assert confirmed["status"] == "confirmed"
    with pytest.raises(engine.AlreadyConfirmedError):
        engine.confirm_report(record["report_id"])


def test_edit_reason_reruns_gates(case, model_env, store_db):
    record = _run(case, model_env, store_db)
    new_reason = (
        "县住房和城乡建设局按《属地管理、分级负责》归口承办，程序认定本事项为受理转办，"
        "由承办单位按期书面答复。"
    )
    updated = engine.apply_edits(record["report_id"], {"reasons": {"M-01": new_reason}})
    assert new_reason in updated["report"]
    assert updated["gates_passed"] == 28
    assert updated["edits"]["reasons"]["M-01"] == new_reason


def test_unknown_edit_key_rejected(case, model_env, store_db):
    record = _run(case, model_env, store_db)
    with pytest.raises(engine.EditRejectedError):
        engine.apply_edits(record["report_id"], {"decisions": []})


def test_gate_breaking_edit_rejected(case, model_env, store_db):
    record = _run(case, model_env, store_db)
    with pytest.raises(gate_mod.GateFailure):
        engine.apply_edits(record["report_id"], {"reasons": {"M-01": "已办。"}})
    assert store.get(record["report_id"])["edits"] == {}


def test_missing_report(case, store_db):
    with pytest.raises(engine.ReportMissingError):
        engine.apply_edits("PTR-UNKNOWN", {"summary": "x" * 200})


def test_tampered_report_detected(case, model_env, store_db):
    record = _run(case, model_env, store_db)
    with sqlite3.connect(store_db) as connection:
        connection.execute(
            "UPDATE petition_triages SET report = report || '篡改' WHERE report_id = ?",
            (record["report_id"],),
        )
    with pytest.raises(engine.TamperError):
        engine.confirm_report(record["report_id"])


def test_history_actions(case, model_env, store_db):
    record = _run(case, model_env, store_db)
    engine.apply_edits(record["report_id"], {"summary": record["payload"]["summary"]})
    engine.confirm_report(record["report_id"])
    actions = [row["action"] for row in store.history(record["report_id"])]
    assert actions == ["draft", "edit", "confirm"]


def test_store_counts(case, model_env, store_db):
    record = _run(case, model_env, store_db)
    engine.confirm_report(record["report_id"])
    counts = store.counts()
    assert counts["reports"] == 1
    assert counts["confirmed"] == 1
    assert counts["gates_passed"] == 28


def test_web_health_and_intake(case):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/").status_code == 200
    response = client.post("/intake", json=case)
    assert response.status_code == 200
    assert response.json()["status"] == "model_pending"


def test_web_intake_rejects_bad_case(case):
    broken = json.loads(json.dumps(case))
    broken["sources"] = []
    assert client.post("/intake", json=broken).status_code == 422


def test_web_report_flow(case, model_env, store_db):
    response = client.post("/reports", json=case)
    assert response.status_code == 200, response.text
    report_id = response.json()["report_id"]
    payload = client.get(f"/reports/{report_id}").json()
    assert len(payload["gates"]) == 28
    assert payload["counts"]["matter_count"] == 4
    assert client.get("/page", params={"report_id": report_id}).status_code == 200
    assert client.get(f"/package/{report_id}").text.startswith("package:")
    assert client.get(f"/matters/{report_id}").json()[0]["matter_id"] == "M-01"
    assert client.get("/reports/PTR-NOPE").status_code == 404


def test_web_edits_and_confirm(case, model_env, store_db):
    report_id = client.post("/reports", json=case).json()["report_id"]
    bad = client.post("/edits", json={"report_id": report_id, "edits": {"nope": 1}})
    assert bad.status_code == 422
    short = client.post(
        "/edits",
        json={"report_id": report_id, "edits": {"summary": "补充说明：本批已完成分办。"}},
    )
    assert short.status_code == 409
    assert client.post("/confirm", json={"report_id": report_id}).status_code == 200
    assert client.post("/confirm", json={"report_id": report_id}).status_code == 409


def test_web_sample(case):
    payload = client.get("/sample").json()
    assert payload["case_id"] == case["case_id"]


def test_cli_run_without_model_config(case, store_db, monkeypatch):
    for name in (
        "PETITION_TRIAGE_MODEL_BASE_URL",
        "PETITION_TRIAGE_MODEL_API_KEY",
        "PETITION_TRIAGE_MODEL_NAME",
    ):
        monkeypatch.delenv(name, raising=False)
    result = runner.invoke(cli_app, ["run", str(SAMPLE)])
    assert result.exit_code == 3


def test_cli_run_and_show(case, model_env, store_db):
    result = runner.invoke(cli_app, ["run", str(SAMPLE)])
    assert result.exit_code == 0, result.output
    assert "门禁 28/28" in result.output
    report_id = store.recent()[0]["report_id"]
    shown = runner.invoke(cli_app, ["show", report_id])
    assert shown.exit_code == 0
    assert "信访分诊报告" in shown.output
    assert runner.invoke(cli_app, ["show", "PTR-NOPE"]).exit_code == 7


def test_cli_confirm_missing(case, store_db):
    assert runner.invoke(cli_app, ["confirm", "PTR-NOPE"]).exit_code == 7


def test_cli_intake_and_doctor(case, store_db, tmp_path):
    out = tmp_path / "draft.json"
    result = runner.invoke(cli_app, ["intake", str(SAMPLE), "--out", str(out)])
    assert result.exit_code == 0
    assert json.loads(out.read_text(encoding="utf-8"))["status"] == "model_pending"
    doctor = runner.invoke(cli_app, ["doctor"])
    assert doctor.exit_code == 0

"""Synthetic evidence generator: two deterministic runs, one gate failure, one config miss."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
os.chdir(REPO)

from petition_triage.domain import engine  # noqa: E402
from petition_triage.domain import facts as facts_mod  # noqa: E402
from petition_triage.domain import gate as gate_mod  # noqa: E402
from petition_triage.domain import model as model_mod  # noqa: E402
from tests.fixture_model import StubModel  # noqa: E402

CASE_PATH = REPO / "examples" / "petition-triage-case.json"
BUILD = REPO / "build"


class BrokenTransport:
    """Returns a narrative whose decision set contradicts the program facts."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url

    def complete(self, messages: list[dict[str, str]]) -> str:
        payload = json.loads(messages[-1]["content"])
        from tests.fixture_model import build_output

        output = build_output(payload)
        output["decisions"][0]["decision"] = "rejected"
        output["source_facts"]["accepted_count"] = payload["counts"]["accepted_count"] + 1
        return json.dumps(output, ensure_ascii=False)


def main() -> int:
    BUILD.mkdir(parents=True, exist_ok=True)
    evidence = BUILD / "evidence"
    os.environ["PETITION_TRIAGE_DB"] = str(BUILD / "ci.sqlite3")
    os.environ["PETITION_TRIAGE_SYNTHETIC_EVIDENCE"] = str(evidence)
    case = facts_mod.load_case(CASE_PATH)

    with StubModel() as stub:
        os.environ["PETITION_TRIAGE_MODEL_BASE_URL"] = stub.base_url
        os.environ["PETITION_TRIAGE_MODEL_API_KEY"] = "synthetic-key"
        os.environ["PETITION_TRIAGE_MODEL_NAME"] = "synthetic-model"
        os.environ["PETITION_TRIAGE_MODEL_TIMEOUT"] = "10"
        first = engine.run_report(case)
        second = engine.run_report(case)
        requests = len(stub.requests)
        gate_failure = []
        try:
            engine.run_report(case, BrokenTransport(stub.base_url))
        except gate_mod.GateFailure as error:
            gate_failure = [gate["check_id"] for gate in error.failed]

    (BUILD / "sheet.md").write_text(first["report"], encoding="utf-8", newline="\n")
    (BUILD / "package.txt").write_text(first["package"], encoding="utf-8", newline="\n")
    (BUILD / "draft.json").write_text(
        json.dumps(engine.build_draft(case), ensure_ascii=False, indent=2),
        encoding="utf-8",
        newline="\n",
    )

    for name in (
        "PETITION_TRIAGE_MODEL_BASE_URL",
        "PETITION_TRIAGE_MODEL_API_KEY",
        "PETITION_TRIAGE_MODEL_NAME",
    ):
        os.environ.pop(name, None)
    missing_config = ""
    try:
        engine.run_report(case)
    except model_mod.ModelConfigError as error:
        missing_config = type(error).__name__

    summary = {
        "report_id": first["report_id"],
        "counts": first["counts"],
        "urgent_count": first["facts"]["urgent_count"],
        "material_total": first["facts"]["material_total"],
        "nearest_deadline": first["facts"]["nearest_deadline"],
        "anchors": first["facts"]["anchors"],
        "gates": {"passed": first["gates_passed"], "total": first["gates_total"]},
        "report_bytes": len(first["report"].encode("utf-8")),
        "package_bytes": len(first["package"].encode("utf-8")),
        "deterministic": first["report"] == second["report"] and first["proof"] == second["proof"],
        "gate_failure": gate_failure,
        "missing_config": missing_config,
        "http_requests": requests,
    }
    (BUILD / "ci-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

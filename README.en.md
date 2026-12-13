# 信访分诊

政务工单分流. This repository is an independent task tool for the "政务/民生" domain, not a generic chat wrapper.

## Stage

Stage A: original repository skeleton. The runtime model path is not implemented yet. The CLI and Web entry points currently validate input, summarize deterministic facts, and emit a `model_pending` draft only. Stage B will add the real model call, confirmation, persistence, and export.

## Core model task

> 结合事项语义选择分办去向并生成有依据答复要点

Formal artifact: 分办建议与答复草稿

The model performs semantic judgement, evidence selection, attribution, routing, or generation. Amounts, ratios, thresholds, and eligibility are computed by code first and cannot be rewritten by the model. Missing model configuration, timeouts, invalid output, and unknown references keep an explicit failure state; they never fabricate success.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
python -m petition_triage intake --input examples/petition-triage-case.json --out draft.json
uvicorn petition_triage.iface.web:app --reload
```

## Author

Anastasia Wells · GitHub @wushiyi105-jpg · VictoriaParrett@outlook.com

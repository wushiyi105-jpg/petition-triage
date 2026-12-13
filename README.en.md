# 信访分诊

政务工单分流. This repository is an independent task tool for the "政务/民生" domain, not a generic chat wrapper.

## Stage

Stage C: program computes every hard decision; the runtime model writes reasons and reply points. The Agent queries seven read-only tools first (overview, matter, document, deadline, gap, rule, candidates), allows at most five steps, and requires two distinct tools before a final answer. Confirmation replays every observation hash plus the plan and final digests; any mismatch is rejected. Stage B baseline was 0.2.0; this release is 0.3.0.

## Core model task

> 结合事项语义选择分办去向并生成有依据答复要点

Formal artifact: 分办建议与答复草稿

The model performs semantic judgement and drafting. Amounts, ratios, thresholds, deadlines, routing outcomes and eligibility are computed by code first and cannot be rewritten by the model. Missing model configuration, timeouts, invalid output, and unknown references keep an explicit failure state; they never fabricate success.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
python -m petition_triage intake examples/petition-triage-case.json --out draft.json
uvicorn petition_triage.iface.web:app --reload
```

## Author

Anastasia Wells · GitHub @wushiyi105-jpg · VictoriaParrett@outlook.com

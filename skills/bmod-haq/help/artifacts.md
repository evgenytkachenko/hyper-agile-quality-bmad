---
title: "HAQ artifacts and the release gate"
when: "Artifact format, acceptance, gate policy, evidence and commits"
tags: [artifacts, schema, gate, policy, release, evidence, freshness]
related: [haq/tea-integration]
---

# Artifacts and the release gate

Each run writes `{modules.haq.artifacts}/<artifact_id>/artifact.json` and `report.md`. A person accepts an
artifact by setting `validation_status` to `accepted` with `reviewed_by` and `reviewed_at`. Skills write drafts only.
`haq.py freshness` reports STALE when a source file or HEAD changed.

The gate policy is a JSON file in the repository (`modules.haq.gate_policy`, default `haq-policy.json`), read
from the candidate commit:

```json
{
  "mandatory_checks": [{"id": "unit", "format": "junit", "path": "reports/unit.xml"}],
  "advisory_checks": [{"id": "perf", "format": "status-json", "path": "reports/perf.json", "stages": ["general-availability"]}],
  "critical_workflows": [{"id": "checkout", "tests": ["classname::name"]}],
  "risk_assessment_required_from": "early-access"
}
```

Formats: `junit`, `tea-trace-summary`, `status-json` (`{"status": "passed", "commit": "<full id>"}`).

Evidence must carry the full commit it was produced on: a JUnit property named `commit`, TEA `source_sha`, the
`commit` field, or a sidecar `<file>.provenance.json` with `commit` and the file's `sha256`. Otherwise it is
unverifiable. The gate does not authenticate who wrote a file: produce evidence in CI.

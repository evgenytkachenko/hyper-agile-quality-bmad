---
title: "Using HAQ with TEA"
when: "Feeding accepted expectations or impact into TEA, or TEA results into a release"
tags: [tea, integration, persistent_facts, trace]
related: [haq/artifacts]
---

# Using HAQ with TEA

TEA is optional. Connect it through TEA's own customization: add to `_bmad/custom/bmad-tea-test-design.toml`

```toml
[workflow]
persistent_facts = [
  "file:{project-root}/_bmad-output/haq/accepted/*.md",
  "Treat only expectations marked confirmed as requirements. Assumed ones are questions.",
]
```

Copy a report into `accepted/` after a person accepts it. For the release gate, add a policy check with format
`tea-trace-summary` pointing at `trace/e2e-trace-summary-<run_key>.json`. CONCERNS, WAIVED or a missing `source_sha` do not count as passed.

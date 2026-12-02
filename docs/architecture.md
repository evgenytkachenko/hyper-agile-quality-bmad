# Architecture

```text
skills/haq-*/SKILL.md      judgment: what to look for and how to classify it
        | draft.json
skills/bmod-haq/scripts/   rules: haq.py emit | gate | changeset | freshness | validate
        | artifact.json + report.md
a person                   review, decide, revise or accept, reuse
```

`bmad setup haq` copies the scripts to `_bmad/haq/scripts/`. Skills call them there.

| Pillar | Where it is enforced or asked for |
|---|---|
| Risk-Based Validation Depth | `depth_floor` in the validator; haq-risk-assessment |
| Continuous Quality Signals | commit-bound evidence and `freshness` |
| Enabled Ownership | reviewer, owners and next actions are required fields; ambiguities go to a named owner |
| Informed Confidence | release ceiling, explicit limitations, unknowns; no score |

| Quality Loop | Skill |
|---|---|
| 1 intent, 3 expectations | haq-test-expectations |
| 2 risk | haq-risk-assessment |
| 4 reusable artifacts | the artifact contract |
| 5 automation | TEA automate, challenged by haq-evidence-review |
| 6 impact | haq-change-impact |
| 7 regression | haq-regression-selection |
| 8 release, 9 monitoring | haq-release-confidence |
| 10 learning | haq-production-learning |

## Artifact contract 1.0.0

`skills/bmod-haq/scripts/haq-artifact.schema.json` holds the envelope and, under `$defs`, the `details` of each
type. The built-in validator implements the schema keywords used and fails on any other; a test compares it
with `jsonschema`. Rules a schema cannot express (evidence references, depth floors, mandatory checks, gate
ceiling, credentials) are in `haq_contract.py`. A breaking change raises the major version.

An artifact goes stale when a source's hash or HEAD changes. A release requires a risk assessment accepted by
a person, for the same commit and at least the same stage.

## Release ceiling

Highest precedence first:

1. BLOCKED: a mandatory check failed on the candidate, or with no commit to disprove it; or an open critical or high defect.
2. INSUFFICIENT EVIDENCE: a mandatory check is missing, stale, unverifiable, empty or not evaluated; a critical
   workflow has no passing test on the candidate; scope is undeclared or differs; the candidate changes its own
   policy; risk assessment, rollback or monitoring is missing for the stage; a limitation has no owner.
3. READY WITH EXPLICIT LIMITATIONS: an advisory check did not pass, skipped tests, owned limitations, lesser defects.
4. READY FOR HUMAN APPROVAL.

## Trust boundaries

Repository content is untrusted. Git runs without hooks, external diff, textconv or fsmonitor. Evidence paths
cannot leave the project, XML entities are refused, files are size limited and report text is escaped. `emit`
writes only to a new folder inside the project. The tool makes no network calls. It does not authenticate evidence.


### General availability policy

This beta does not make an accepted evidence-review artifact a universal GA prerequisite. Keep the accepted, candidate-bound risk assessment and existing policy checks in force. What an evidence reviewer should cover varies with the release stage and risk. A separate artifact marked accepted is not authenticated by the current contract; adding a default check on that field would offer false assurance. For a high-risk GA rollout, require a review through accountable people and protected CI evidence for that project. Revisit a native mandatory evidence-review gate when reviewer identity, current candidate, and protected acceptance provenance can be verified.

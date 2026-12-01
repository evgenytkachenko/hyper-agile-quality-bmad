# Validation depth

The validator computes a floor per risk and rejects a depth below it. Go higher whenever the context warrants it.

| Field | Values |
|---|---|
| consequence | low: cosmetic or easily retried. moderate: a workflow is blocked or wrong, with a workaround. high: significant loss, or many users affected. severe: data exposure or loss, safety, legal or financial harm |
| credible | false only with evidence that the path cannot happen |
| detectability | easy: noticed at once. moderate: noticed by routine monitoring. hard: noticed by a customer or never |
| reversibility | reversible, costly, irreversible (exposed data is irreversible) |
| exposure | none (made-up data, no real users), internal, limited-customers, all-customers |

| Depth | Typical work |
|---|---|
| light | Developer check, existing regression |
| standard | Confirmed expectations, negative and boundary tests at the lowest useful layer |
| deep | Independent evidence review, integration and failure-path tests, monitoring in place |
| intensive | All of deep, plus mutation or an alternative oracle, staged rollout, tested rollback, named approver |

Floors for a credible path:

- severe: intensive at Early Access, General Availability or unspecified stage. Earlier stages: intensive if exposed and hard to detect or undo; deep if exposed but easy to detect and undo; standard if nothing real is exposed.
- high: deep at late stages or when irreversible, otherwise standard.
- moderate: standard at late stages, otherwise light.

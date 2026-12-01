# Failure patterns

For each test, name the change to the code that would turn it red. If there is none, it proves nothing.

| Pattern | How to recognize it |
|---|---|
| Correlated assumption | Code and test agree with each other and not with the requirement: boundary, default, unit, rounding, inclusive or exclusive end |
| Mirrored implementation | The expected value is computed the way the code computes it, or copied from its output |
| Act without outcome | Asserts a call returned, a message showed or nothing was raised |
| Persistence not verified | Reads the same object, cache or mock instead of storage through a new instance |
| Already true | The asserted state existed before the action |
| Wrong rejection | Accepts any error, so a crash passes as a permission denial |
| Same identity | A permission test where both users are the same or both are privileged |
| Mock replaces the risk | The rule under test lives in what was mocked |
| Weak data | One record, one tenant, round numbers, no boundary values |
| Missing negative path | No test that the forbidden thing does not happen, or that nothing was written when it was refused |
| Test changed with code | Deleted, renamed, skipped or loosened beside the code it guarded |
| Hollow run | Zero tests, all skipped, ignored exit code, or a report from another commit |
| Claim without result | A summary says it passed and no result file shows it |
| Missing business outcome | Technical steps pass; what the customer needed is never observed |

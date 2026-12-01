# Implementation plan

1. Inspect upstream (done; see `compatibility-analysis.md` for versions and the matrix).
2. Deterministic core in `skills/bmod-haq/scripts/`: artifact schema and semantic rules, read-only
   git facts, release gate. Rules a model must not be able to argue with live here, not in prose.
3. Evaluation fixtures and cases, written before the skills: development and held-out sets.
4. Skills, in order: evidence-review, risk-assessment, change-impact, regression-selection,
   release-confidence, test-expectations, production-learning.
5. Module record, routing, help, TEA integration through `persistent_facts` only.
6. Synthetic scheduling example and end-to-end demonstration.
7. Verify: unit tests, BMAD manifest validator, Toolsmith scans, disposable install, live evals.
8. Record actual results in `evaluation-results.md`, including what was not run.

## Design decisions

| Decision | Reason |
|---|---|
| Flat `skills/` with a `bmod-haq` record | Documented layout for a one-module repository |
| Standard-library Python for module scripts | No package download or paid service for basic use |
| The release ceiling is computed by a script from evidence files | A model may lower the outcome, never raise it |
| Gate policy is a project file read from the candidate commit | A run cannot omit a mandatory check or use an uncommitted weaker policy |
| Evidence must carry its own commit | A commit asserted in a manifest by the model proves nothing |
| Agents always write `draft` artifacts | Acceptance belongs to a person |
| TEA is recommended, not required | Every skill can work from plain requirements, Git and JUnit |

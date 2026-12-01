# Compatibility analysis

Inspected 2026-12-01.

## Versions

| Source | Version | Commit |
|---|---|---|
| bmad-code-org/BMAD-METHOD (`main`) | 7.1.0 records; no tag on the inspected clone's HEAD | `6f79ae327c59d65be3ee502c0fd0fd625caa7978` |
| bmad-code-org/bmad-method-test-architecture-enterprise | 4.7.1 (`v4.7.1`) | `f8b824a2ba15db0cda8d6bf3b7d6d7a499cf1b73` |
| bmad-code-org/bmad-plugins | core-tools, method, toolsmith 7.1.0; tea 4.7.0 | `f83b4c99a5d3f9aae9bd75c23ab410083a8f9ed5` |
| evgenytkachenko/hyper-agile-quality-skill (local, read only) | – | `f672da9ac6335134a78b676c30ac026170014127` |

Documentation read: the modules, module files, distribution and eval runner pages on
docs.bmad-method.org (retrieved as a summary; field-level facts below were checked against the
source at the commits above), the Eval Format and Ticket Tree pages in the repository, and the
home and Quality Loop pages of hyperagiletesting.com.

## Module specification used

| Fact | Source inspected |
|---|---|
| Multi-skill record folder is `bmod-<code>`; members carry `[skill] bmod, source` | Toolsmith `shapes/multi-skill-module/shape.md` |
| `version` is SemVer; prerelease allowed except `-dev`; no build metadata. `0.1.0-beta` is valid | `validate_manifests.py` `version_problem` |
| `update_source` prefixes `github:`, `https://`, `file:`, `plugin:` | `bmod_utils.py` |
| `scripts` paths start with `scripts/`; setup copies them to `_bmad/<code>/scripts/` | `bmod_utils.py` `parse_scripts`, `setup.py` |
| Settings are read as `modules.<code>.<key>`; `[bmod.config_defaults]` seeds without prompting | `resolve_config.py`, `config_utils.py` |
| Routing: `help/routing.toml` with `[module]`, `[[routes]]`, `[[slots]]` | Toolsmith routing template |
| Customization: `customize.toml` `[workflow]`; overrides in `_bmad/custom/<skill>.toml` | Toolsmith plain-skill shape |
| Single-line skill description, at most 1024 characters | Toolsmith `canon.md` |
| `bmad-` is reserved for official modules | `packaging-and-registration.md` |
| Evals: `evals/<path below skills/>/cases.json`, `triggers.json`; fixtures are listed as single files | `bmad-eval` `references/eval-format.md`, `run_evals.py` |

No hook API is used; none is documented for modules.

## Integration with TEA

Every TEA workflow skill ships `persistent_facts` in `customize.toml`, and accepts `file:` globs
from `_bmad/custom/<skill>.toml`. That is the only integration mechanism used. Optional overrides are
in `examples/tea-integration/`; nothing installs them automatically.

TEA outputs read (under `modules.tea.test_artifacts`, default `_bmad-output/test-artifacts`):

| Output | Schema | Carries a commit? | Use |
|---|---|---|---|
| `trace/e2e-trace-summary-{run_key}.json` | 0.3.0 | `source_sha` | Machine input to the release gate |
| `trace/gate-decision-{run_key}.json` | 0.1.0 | no | Context only: cannot be bound to a candidate |
| `trace/traceability-matrix-{run_key}.md` | Markdown | – | Context |
| `test-design/…`, `test-review/test-review-{run_key}.md`, `nfr/nfr-assessment-{run_key}.md` | Markdown | – | Context |

## Overlap and differentiation

| HAQ skill | Nearest existing capability | What HAQ adds | What HAQ leaves alone |
|---|---|---|---|
| haq-risk-assessment | TEA test-design, `risk-governance` (probability × impact 1–9) | Validation depth by release stage; severe path cannot be averaged; stage promotion invalidates evidence | Existing TEA scores are cited, not recomputed |
| haq-test-expectations | TEA test-design, PM/PO acceptance criteria | Confirmed rules vs. assumptions, without resolving ambiguity | Test design and cases stay with TEA |
| haq-change-impact | bmad-code-review, TEA selective-testing knowledge | Impact graded confirmed, suspected, unknown with evidence | Code defects stay with review |
| haq-regression-selection | TEA selective-testing knowledge, automate | Must/should/defer decision with reasons | Writing tests stays with TEA automate |
| haq-evidence-review | TEA test-review, `evidence-integrity` | Correlated errors between implementation and tests; external oracles | Test style scoring stays with test-review |
| haq-release-confidence | TEA trace gate (coverage per scope), nfr | Whole release candidate, commit-bound evidence, change-set scope, fail-closed ceiling | The TEA gate is one input and is never overridden |
| haq-production-learning | bmad-retrospective, hyper-agile-quality skill | Proposed updates to the other artifacts | Deep incident investigation stays with hyper-agile-quality |

TEA already has an independent-oracle idea (its coverage oracle) and an evidence-integrity rule set.
HAQ does not claim these are missing. It covers the step after them: whether the evidence that exists
supports releasing this commit at this stage.

## Known constraints

- `bmad-eval` stages fixtures as single files and has no three-arm mode, so a Git-backed comparison
  of base / BMAD+TEA / BMAD+TEA+HAQ uses `evals/run_arms.py`.
- `bmad-eval`'s documented macOS harness links `Library/Keychains` into each clean room. The harness in
  this repository does not; it forwards what the CLI needs or the run is recorded as not executed.
- TEA outputs are written by a model following a template; their fields can be absent. The gate treats
  an absent `source_sha` as unverifiable.

## Reuse from hyper-agile-quality

Reused as principles, reworded: check / hypothesis / decision separation, read-only analysis, hindsight
rule, quality-loop "not applicable" and "unknown" answers, correlated-error audit. No code or book text
was copied and that repository was not modified.

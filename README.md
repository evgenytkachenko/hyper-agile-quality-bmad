# Hyper-Agile Quality for BMAD

Seven quality engineering skills for the [BMad Method](https://github.com/bmad-code-org/BMAD-METHOD), based on
the Hyper-Agile Quality Engineering operating model by Evgeny Tkachenko, author of *Hyper-Agile Testing*
([hyperagiletesting.com](https://hyperagiletesting.com)).

This is an independent community extension. It is not an official BMad product and is not affiliated with,
endorsed by or in partnership with BMad Code or the BMad Test Architect (TEA) project. It complements TEA and
changes no BMad or TEA file. It does not reproduce text from the book.

Status: `0.1.1-beta`. Read [the evaluation results](docs/evaluation-results.md) before relying on it.

| Skill | Question it answers |
|---|---|
| `haq-risk-assessment` | How deeply must this be validated at this release stage? |
| `haq-test-expectations` | What should it do, and what has nobody decided yet? |
| `haq-change-impact` | What does this change reach, and where can we not tell? |
| `haq-regression-selection` | What must run, should run, or may wait? |
| `haq-evidence-review` | Would these tests notice if the requirement were broken? |
| `haq-release-confidence` | Does the evidence for this exact commit support a release decision? |
| `haq-production-learning` | What should change after this failure? |

## How it works

Skills use judgment; a small standard-library Python tool enforces what must not depend on judgment:

- Every result is a draft `artifact.json` validated against a schema, and a `report.md` rendered from it.
- The release outcome has a ceiling computed from result files bound to the candidate commit. A skill can go
  lower, never higher. A failed mandatory check means BLOCKED whatever a reviewer says.
- A severe credible risk sets the validation depth; low risks cannot average it away.
- Nothing approves a release. `READY FOR HUMAN APPROVAL` is the strongest outcome.

## Install

Needs [uv](https://docs.astral.sh/uv/) and Git, and Node.js for the installer.

```bash
npx skills add bmad-code-org/BMAD-METHOD --skill bmad        # once per project
npx skills add ./path/to/hyper-agile-quality-bmad --skill '*' # local checkout
```

Then ask your agent to run `bmad setup haq`. Optional companion:
`npx skills add bmad-code-org/bmad-method-test-architecture-enterprise --skill '*'`.

To assess releases, commit a gate policy ([format](skills/bmod-haq/help/artifacts.md),
[example](examples/scheduling-app/haq-policy.json)). Without one the outcome is INSUFFICIENT EVIDENCE.

Remove with `bmad remove haq`, or delete `bmod-haq` and `haq-*` from your skills folder and `_bmad/haq`. Your
reports in `_bmad-output/haq` stay.

## Use

Ask in plain language: "what does this change affect?", "can we trust these tests?", "is this release ready?".
Use only what the risk calls for; no request needs all seven.

See the whole flow on a synthetic app: `uv run examples/demo.py`. To connect TEA, see
[examples/tea-integration](examples/tea-integration).

## Limits

- The gate checks that a file names the commit. It cannot check who wrote the file. Produce evidence in CI and
  protect the policy with code review.
- The gate sees only what the policy names. The demo includes three defects it lets through, which need evidence review.
- The rules a skill follows in prose are instructions to a model, not host-enforced permissions.
- Credential detection is pattern based and incomplete. Review reports before sharing them.
- No accuracy or zero-failure claim is made for production use.

## Documents

[Architecture](docs/architecture.md) · [Compatibility analysis](docs/compatibility-analysis.md) ·
[Evaluation results](docs/evaluation-results.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) ·
[Changelog](CHANGELOG.md)

MIT. "Hyper-Agile Quality Engineering" is a framework and operating model developed by Evgeny Tkachenko. BMad and
BMad Method are names of their owners and are used only to describe compatibility.

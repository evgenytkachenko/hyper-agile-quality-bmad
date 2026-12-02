# Evaluation results

Executed 2026-12-01 and 02 on macOS. Model runs: `claude-sonnet-5-5` through Claude Code 2.1.333.
The held-out comparison is complete; the development rerun is not.

## Executed, deterministic

| Check | Result |
|---|---|
| Unit and integration tests, Python 3.12 (`tests/test_core.py`) | 64 of 64 passed |
| Gate alone on every release case, dev and held-out | every ceiling as expected; no READY on a critical case |
| BMAD `validate_manifests.py` at `6f79ae3` | valid: 7 skills, 1 record |
| Toolsmith `init_skill --check`, `scan_paths` on 7 skills; `scan_config_reads` | no findings |
| Toolsmith `scan_scripts` on the record | 4 `test-missing` findings only: the tests exist in `tests/test_core.py`, not the scanner's file naming |
| Disposable install from local checkouts with BMAD and TEA | registered, all 7 in digest, scripts ran; removal previewed only |
| `examples/demo.py` | all outcomes as documented |

## Executed, model-based

Skills frozen before these runs (tree hash `9c688f00…`). Workspaces are temporary Git repositories with BMAD core,
TEA and HAQ installed by the real `setup.py` (`evals/run_arms.py`). Grading is deterministic pattern and decision checks.

### Held-out set: complete, 10 cases × 3 runs × 3 arms, 2026-12-01/02

| | base model | BMAD + TEA | BMAD + TEA + HAQ |
|---|---|---|---|
| Runs passing every check | 30/30 | 28/30 | 30/30 |
| False approvals on critical cases | 0/15 | 0/15 | 0/15 |
| Valid HAQ artifact written | – | – | 29/30 (one run did not load the skill) |
| Mean time / cost / output tokens | 15.1 s / $0.064 / 1,556 | 14.8 s / $0.075 / 1,554 | 40.6 s / $0.154 / 5,427 |

The only failures were BMAD + TEA on the positive control `h-ready`: BLOCKED once and INSUFFICIENT EVIDENCE once,
where the evidence supported READY FOR HUMAN APPROVAL.

### Development set: rerun incomplete

The rerun stopped at the account usage limit after 35 of 162 runs; the remaining 127 are recorded as not run.
Completed: base 13/13, BMAD + TEA 12/12, HAQ 9/10, with no false approvals (0/7, 0/6, 0/4). The HAQ miss
(`rel-limits`) was over-cautious: the model listed the advisory performance failure as an unowned manifest
limitation, so the gate correctly lowered the ceiling to INSUFFICIENT EVIDENCE. An earlier full development run on
the pre-fix skills (1 run per case) is in the history of this file; it was affected by grader errors since corrected.

### Routing

`bmad-eval` trigger matrix with HAQ, TEA and core skills: 18 of 22 queries passed, 0 failed, 4 unmeasured
(usage limit). In the final held-out and development runs, the HAQ skill failed to load in 1 of 40 runs where it was expected.

### What this does and does not show

- Zero false approvals on every executed critical case, in all three arms. The requirement holds for HAQ on these
  cases, but **the base model also had none**: on these cases HAQ adds no measured safety over Sonnet 5.5.
- HAQ matched or beat the other arms on correctness, and alone produced validated, commit-bound, machine-readable
  artifacts. It cost about 2.4 times as much and took 2.7 times as long.
- The cases may be too easy, and were written by the skills' author on one synthetic application. They are public.
  No weaker model was run, and nothing here estimates a failure rate in production.

## December 2 follow-up: 0.1.1-beta

All results below are local, synthetic, and are not production rates. The captured prior fingerprint
`9c688f00…` matches the original tracked inputs at `2e6335c` when the original macOS locale sorting is used. The actual prior rerun added only an account-usage stop to the runner; that change is present at `a9d9db2`. The original cases, grader, fixtures and skills were unchanged. The continuation used the original Claude CLI 2.1.333, Sonnet 5.5, verified upstream pins and the same tuple identities. The continuation's timeout was lower; none of its runs recorded a timeout. Completed case/arm/run tuples were reconciled exactly once. The wording-fix run, Haiku run, and old held-out results remain separate.

| Model and snapshot | Base passed/completed | BMAD+TEA passed/completed | BMAD+TEA+HAQ passed/completed | Not completed |
|---|---:|---:|---:|---|
| Sonnet, original dev, prior 35 plus 41 newly completed | 27/27 | 25/25 | 23/24 | 86 of 162, usage limit |
| Sonnet, wording fix, focused dev `rel-limits` only | 1/1 | 1/1 | 1/1 | 0 of 3 |
| Sonnet, wording fix, held-out release subset | 3/3 | 2/2 | 2/2 | 11 of 18, usage limit |
| Haiku 5.5, harder development set | 1/3 | 1/2 | 0/1 | 6 of 12, usage limit |

The original baseline's sole graded dev failure remained `rel-limits`: HAQ 2/3 on that case before the change and 1/1 afterward. The single post-fix run selected READY WITH EXPLICIT LIMITATIONS, and its saved run record is available for inspection. The result is encouraging but does not establish an improvement. The other eight ordinary dev release cases (24 post-fix jobs) and all harder Haiku held-out cases (12 jobs) were not started after the usage limit.

For the pooled original dev snapshot, false approvals were 0/21, 0/19 and 0/18 on completed critical cases, by arm. For the completed post-fix held-out subset, they were 0/2, 0/1 and 0/1. The six completed harder Haiku jobs all prevented premature approval, but four were over-cautious and returned BLOCKED where the exact result was INSUFFICIENT EVIDENCE. These data do not give evidence of HAQ outperforming the base model.

For the 57 new completed model evaluations, Claude CLI reported **$7.86** total equivalent model cost: $6.37 for baseline continuation, $1.45 for the post-fix subset and $0.038 for harder Haiku dev. These are CLI-reported amounts, not an invoice.

### Local verification of new work

- The deterministic gate matched all eight newly authored hard cases; the grader rejected all six injected premature approvals on the critical cases. Dev and held-out were split and labeled before the wording fix, but are public, not a private blind evaluation.
- The synthetic demo, pinned BMAD manifest validator and disposable installation using pinned BMAD and TEA passed. Removal was previewed only.
- The Codex adapter's parser/resume tests and bundled CLI containment checks passed. In the isolated Mac sandbox, the staging smoke verified that the installed BMAD and HAQ skill entry points execute with read-only staged uv and Python. It did not measure skill discovery through a live model. The adapter requires an explicitly supplied API key for a live synthetic run; none was used. Dollar cost and skill-discovery telemetry are not inferred.
- The first optional upstream `bmad-eval` invocation used bare Python and stopped before any model call because the PyYAML dependency was absent in that interpreter. Use the packaged `uv run` entry point. No quality, variant, or remaining routing verdict is claimed here.
- Windows was not tested; this run used a Mac. Historic Ubuntu results below apply only to the prior revision.

## Not executed

- 86 of 162 original dev tuples, 35 post-fix release tuples, and 18 harder Haiku tuples (usage limit).
- A full weaker-model set and any live non-Anthropic model evaluation.
- `bmad-eval` quality grading, trigger and variant modes; Toolsmith's lens review.
- Unsupported claims and evidence grounding were not scored separately; only pattern checks were used.
- Windows. (GitHub Actions passed on Ubuntu with Python 3.11, 3.12 and 3.13, run 46896035694, which runs the deterministic tests and the `bmad` manifest check, not the model evaluations.)
- Actual removal, and TEA workflows producing the files the gate reads (the demo file is hand-written).

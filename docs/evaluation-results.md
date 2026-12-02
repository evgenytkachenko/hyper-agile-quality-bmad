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

## Not executed

- 127 of 162 development runs on the final skills (usage limit).
- Any weaker or non-Anthropic model.
- `bmad-eval` quality grading, trigger and variant modes; Toolsmith's lens review.
- Unsupported claims and evidence grounding were not scored separately; only pattern checks were used.
- Windows. (GitHub Actions passed on Ubuntu with Python 3.11, 3.12 and 3.13, run 46896035694, which runs the deterministic tests and the `bmad` manifest check, not the model evaluations.)
- Actual removal, and TEA workflows producing the files the gate reads (the demo file is hand-written).

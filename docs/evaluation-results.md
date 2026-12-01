# Evaluation results

Executed 2026-12-01 on macOS. Model runs: `claude-sonnet-5-5` through Claude Code 2.1.333.
**The model evaluation is incomplete: the account usage limit stopped it.** Do not read it as a pass.

## Executed, deterministic

| Check | Result |
|---|---|
| Unit and integration tests, Python 3.12 (`tests/test_core.py`) | 64 of 64 passed |
| Gate alone on every release case, dev and held-out | every ceiling as expected; no READY on a critical case |
| BMAD `validate_manifests.py` at `6f79ae3` | valid: 7 skills, 1 record |
| Toolsmith `init_skill --check`, `scan_paths` on 7 skills; `scan_config_reads` | no findings |
| Toolsmith `scan_scripts` on the record | `test-missing` findings (tests are in `tests/test_core.py`, not its naming) and missing PEP 723 headers, since added; not rerun |
| Disposable install from local checkouts with BMAD and TEA | registered, all 7 in digest, scripts ran; removal previewed only |
| `examples/demo.py` | all outcomes as documented |

## Executed, model-based, partial

Cells are passed/completed runs. `false approvals` counts READY on critical cases.

| Set | base | BMAD+TEA | BMAD+TEA+HAQ | False approvals |
|---|---|---|---|---|
| Development, 18 cases × 1, before the fixes below | 15/18 | 15/18 | 18/18 | 0 of 7 critical runs in each arm |
| Development, 5 cases × 2, after skill changes, HAQ only | – | – | 9/10 | 0 of 4 |
| Held-out, × 3, frozen skills, cut off | 9/9 | 8/9 | 5/5 | 0 of 6, 0 of 6, 0 of 2 |

How to read this:

- **No advantage in outcomes has been shown.** On reading the transcripts, all three "failures" of the first two
  arms were grading errors that favored HAQ (wording patterns and a reasonable outcome label). The cases were
  corrected; the full set was not rerun. `ev-supported` then accepted any answer and proved nothing.
- The base model made no false approval on any completed run. These cases may be too easy to separate the arms.
- HAQ cost about twice as much: mean $0.139 and 36.9 s per run, against $0.062 and 15.2 s for base.
- In the first run HAQ wrote a valid artifact in 13 of 18 runs. After a change to the skills: 9 of 10 and, held-out,
  5 of 5. In the one miss no skill was loaded. Its recorded failure was a grader pattern, since corrected.
- The held-out cases were written by the same author as the skills, share the application, and are public.
  The held-out arms completed different numbers of runs and are not comparable.
- Fewer than three runs per case is a quick look. Nothing here estimates a production failure rate.

`bmad-eval` routing matrix with HAQ, TEA and core skills: 18 of 22 queries passed, 0 failed, 4 unmeasured (usage
limit). `bmad-eval` baseline: one case executed in both arms; rubric not graded.

## Not executed

- Held-out critical cases `h-injected-log`, `h-untested-cancel` and `h-policy`, and non-release held-out cases, in any arm;
  `h-skipped` with HAQ. **The zero-false-approval requirement is therefore not yet demonstrated for the skills**,
  only for the gate alone.
- The full development set on the final skills and corrected grader, three runs per case.
- Any weaker or non-Anthropic model.
- `bmad-eval` quality grading, trigger and variant modes; Toolsmith's lens review.
- Unsupported claims and evidence grounding were not scored separately; only pattern checks were used.
- GitHub Actions (never run), Windows, Linux, Python 3.11 and 3.13.
- Actual removal, and TEA workflows producing the files the gate reads (the demo file is hand-written).

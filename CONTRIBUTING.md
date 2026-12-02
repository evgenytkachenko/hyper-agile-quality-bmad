# Contributing

1. Write the failing evaluation case or test first.
2. Put a rule that must always hold in `skills/bmod-haq/scripts/` with a test. Put judgment in a skill, as briefly as it works.
3. Keep "On activation" and "Operating rules" identical across skills; a test checks it.
4. Use synthetic data only: no employer code, customer data or book text.
5. Do not tune skills on `evals/arms/heldout.json`. If you looked at a failure there, move the case to `dev.json` and write a new one.

```bash
uv run --no-project --python 3.12 --with jsonschema python -m unittest discover -s tests
uv run examples/demo.py
./tests/install_check.sh
uv run evals/run_arms.py --set dev --model <model> --upstream <folder> --out <folder>   # calls a model
```

`--upstream` holds checkouts of BMAD-METHOD and of TEA (as `tea`). Report evaluation numbers only from runs you made.


### Keep model runs comparable

Use a fresh gitignored `.eval-results/` directory for every provider, model, skill/case snapshot, and set. The runner records a provenance manifest for new runs; `--resume` only skips completed case/arm/run tuples with matching provenance. A grade failure is a completed run, not a reason to rerun until it passes. Record errors and provider limits separately from graded evaluations.

The harder cases are `--set dev-hard` and `--set heldout-hard`. They were split before the release-confidence wording edit. Holdout cases are public, not blind; keep them out of tuning and author new cases for independent evidence when needed.

The Codex adapter is separate from Claude. Run its no-model sandbox check first:

```bash
python3 evals/run_arms.py --cli codex --check-containment
```

On macOS this prefers the desktop-bundled Codex binary when present. Use `--cli-bin /path/to/codex` to explicitly test another binary; it must independently prove containment.

For live runs, use a disposable synthetic workspace and supply `OPENAI_API_KEY` through the shell's secure environment. Do not put it in a prompt, source file or evaluation artifact. The adapter does not copy the desktop login. A failing preflight is a blocker, not permission to relax containment. Codex-reported tools and tokens are separate evidence; unavailable dollar cost and skill-loading telemetry remain unreported.

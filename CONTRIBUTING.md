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

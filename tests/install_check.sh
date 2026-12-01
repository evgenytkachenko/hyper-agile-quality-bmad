#!/usr/bin/env bash
# Install this repository into a disposable BMAD project and check registration. Needs npx, uv, git and network.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
export DISABLE_TELEMETRY=1
bmad="${BMAD_SOURCE:-bmad-code-org/BMAD-METHOD}"; tea="${TEA_SOURCE:-}"
cd "$work"; git init -q project; cd project
npx -y skills add "$bmad" --skill bmad -a claude-code -y --copy </dev/null >/dev/null
[ -z "$tea" ] || npx -y skills add "$tea" --skill '*' -a claude-code -y --copy </dev/null >/dev/null
npx -y skills add "$repo" --skill '*' -a claude-code -y --copy </dev/null >/dev/null
S=.claude/skills; root="$PWD/$S"
setup() { uv run --no-cache "$S/bmad/scripts/setup.py" --project-root "$PWD" --skill "$S/bmad" --root "$root" "$@"; }
setup --list-config-questions > questions.json; echo "questions: $(tr -d '\n' < questions.json)"
printf '[modules."core-tools"]\n"design_system" = ""\n' > answers.toml
if grep -q design_system questions.json; then setup --module-answers answers.toml >setup.json; else setup >setup.json; fi
test -f _bmad/haq/scripts/haq.py
test -f _bmad/haq/scripts/haq-artifact.schema.json
setup --status > status.json || true
python3 - <<'P'
import json
s = json.load(open("status.json"))
m = [x for x in s["modules"] if "haq" in (x.get("module"), x.get("code"))]
assert m, "haq not registered"
print("status:", json.dumps(m[0])[:300])
P
uv run -q --no-cache _bmad/scripts/resolve_config.py --project-root "$PWD" --key modules.haq.artifacts --key modules.haq.gate_policy
uv run -q --no-cache "$S/bmad/scripts/knowledge.py" --digest --root "$root" --project-root "$PWD" > digest.md
for s in "$repo"/skills/haq-*; do grep -q "$(basename "$s")" digest.md || { echo "not in digest: $s"; exit 1; }; done
echo "digest: all 7 skills listed"
uv run -q --no-cache "$S/bmad/scripts/knowledge.py" --topic haq/artifacts --root "$root" | head -3
uv run -q _bmad/haq/scripts/haq.py --project-root "$PWD" template change-impact >/dev/null && echo "installed script: runs"
uv run -q --no-cache "$S/bmad/scripts/modules.py" remove haq --project-root "$PWD" --skill "$S/bmad" --root "$root" --dry-run | head -30

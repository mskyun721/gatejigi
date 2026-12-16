#!/bin/sh
# Builds the wheel, installs it into a fresh venv, and runs the P0 acceptance flow.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$repo" && uv build --wheel --out-dir "$work/dist" >/dev/null 2>&1
uv venv "$work/venv" >/dev/null 2>&1
uv pip install --python "$work/venv/bin/python" "$work"/dist/*.whl >/dev/null 2>&1
gatejigi="$work/venv/bin/gatejigi"

listing() {
  (cd "$1" && find . -type f -not -path './.git/objects/*' -exec cksum {} + | sort)
}

for kind in empty sample; do
  p="$work/$kind"
  mkdir -p "$p"
  git init -q "$p"
  if [ "$kind" = sample ]; then
    mkdir -p "$p/src/main/kotlin"
    : > "$p/build.gradle.kts"
  fi
  "$gatejigi" setup --root "$p" --host claude --yes >/dev/null
  "$gatejigi" doctor --root "$p" >/dev/null
  before=$(listing "$p")
  "$gatejigi" setup --root "$p" --host claude --yes | grep -q "변경 없음"
  [ "$before" = "$(listing "$p")" ]
  cp "$p/gatejigi.toml" "$work/$kind.toml"
  "$gatejigi" uninstall --root "$p" --yes >/dev/null
  left=$(cd "$p" && find . -type f -not -path './.git/*' | sort | tr '\n' ' ')
  case "$kind" in
    empty) [ "$left" = "./gatejigi.toml " ] ;;
    sample) [ "$left" = "./build.gradle.kts ./gatejigi.toml " ] ;;
  esac
  echo "smoke: $kind ok"
done
# verify and gate on a project whose check slots were filled in.
g="$work/gated"
mkdir -p "$g"
git init -q "$g"
"$gatejigi" setup --root "$g" --host claude --yes >/dev/null
printf '\n[checks.static]\nargv = ["true"]\n\n[checks.unit]\nargv = ["true"]\n' >> "$g/gatejigi.toml"
"$gatejigi" gate --root "$g" | grep -q "gate: 실패"
"$gatejigi" verify --root "$g" >/dev/null
"$gatejigi" gate --root "$g" | grep -q "gate: 통과"
echo "x" > "$g/new.txt"
"$gatejigi" gate --root "$g" | grep -q "증거 없음"
echo "smoke: gate ok"
# guard hook: the registered settings exist and the entry point refuses a secret read.
[ -f "$g/.claude/settings.json" ]
payload=$(printf '{"tool_input": {"command": "cat .env"}, "cwd": "%s"}' "$g")
printf '%s' "$payload" | "$gatejigi" hook guard --host claude | grep -q '"permissionDecision": "deny"'
payload=$(printf '{"tool_input": {"command": "ls"}, "cwd": "%s"}' "$g")
[ -z "$(printf '%s' "$payload" | "$gatejigi" hook guard --host claude)" ]
echo "smoke: guard ok"
grep -q 'profile = "generic"' "$work/empty.toml"
grep -q 'profile = "kotlin-gradle"' "$work/sample.toml"
echo "smoke ok"

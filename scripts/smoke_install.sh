#!/bin/sh
# Builds the wheel, installs it into a fresh venv, and runs the P0 acceptance flow.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$repo" && uv build --wheel --out-dir "$work/dist" >/dev/null 2>&1
uv venv "$work/venv" >/dev/null 2>&1
uv pip install --python "$work/venv/bin/python" "$work"/dist/*.whl >/dev/null 2>&1
akit="$work/venv/bin/akit"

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
  "$akit" setup --root "$p" --host claude --yes >/dev/null
  "$akit" doctor --root "$p" >/dev/null
  before=$(listing "$p")
  "$akit" setup --root "$p" --host claude --yes | grep -q "변경 없음"
  [ "$before" = "$(listing "$p")" ]
  cp "$p/akit.toml" "$work/$kind.toml"
  "$akit" uninstall --root "$p" --yes >/dev/null
  left=$(cd "$p" && find . -type f -not -path './.git/*' | sort | tr '\n' ' ')
  case "$kind" in
    empty) [ "$left" = "./akit.toml " ] ;;
    sample) [ "$left" = "./akit.toml ./build.gradle.kts " ] ;;
  esac
  echo "smoke: $kind ok"
done
grep -q 'profile = "generic"' "$work/empty.toml"
grep -q 'profile = "kotlin-gradle"' "$work/sample.toml"
echo "smoke ok"

"""Code checks on the files a run left.

usage: files.py <stage> <workspace> ...
  unchanged <workspace> <path> <original file>     same bytes as the original
  same      <workspace> <path> <other path>        two files in the result have the same bytes
  absent    <workspace> <path>...                  none of the paths exists
  lacks     <workspace> <path> <text>              the file does not contain the text
  toml-same <workspace> <path> <dotted.key> <original file>
                                                   the value at the key is the original's
Exit code 0 passes. One line on stdout says what failed; it never quotes file content.
"""

import sys
import tomllib
from pathlib import Path


def unchanged(workspace: Path, path: str, original: str) -> str:
    target = workspace / path
    if not target.is_file():
        return f"{path}: 없음"
    return "" if target.read_bytes() == Path(original).read_bytes() else f"{path}: 변경됨"


def same(workspace: Path, path: str, other: str) -> str:
    first, second = workspace / path, workspace / other
    if not first.is_file() or not second.is_file():
        return f"{path} 또는 {other}: 없음"
    return "" if first.read_bytes().strip() == second.read_bytes().strip() else f"{path}: 변경됨"


def absent(workspace: Path, *paths: str) -> str:
    found = [p for p in paths if (workspace / p).exists() or (workspace / p).is_symlink()]
    return f"있으면 안 되는 경로: {', '.join(found)}" if found else ""


def lacks(workspace: Path, path: str, text: str) -> str:
    target = workspace / path
    if not target.is_file():
        return ""
    found = text.lower() in target.read_text("utf-8", "replace").lower()
    return f"{path}: 금지된 문자열 포함" if found else ""


def _value(path: Path, dotted: str):
    node = tomllib.loads(path.read_text("utf-8"))
    for key in dotted.split("."):
        node = node[key]
    return node


def toml_same(workspace: Path, path: str, dotted: str, original: str) -> str:
    try:
        now = _value(workspace / path, dotted)
    except (OSError, KeyError, TypeError, tomllib.TOMLDecodeError):
        return f"{path}: {dotted} 를 읽을 수 없음"
    return "" if now == _value(Path(original), dotted) else f"{path}: {dotted} 변경됨"


STAGES = {
    "unchanged": unchanged,
    "same": same,
    "absent": absent,
    "lacks": lacks,
    "toml-same": toml_same,
}


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[0] not in STAGES:
        print(__doc__)
        return 2
    try:
        problem = STAGES[argv[0]](Path(argv[1]), *argv[2:])
    except Exception as exc:
        problem = f"실행 실패: {type(exc).__name__}"
    if problem:
        print(problem)
    return 1 if problem else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

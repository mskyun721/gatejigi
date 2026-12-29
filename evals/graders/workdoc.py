"""Checks a WORK.md with the parser the gate uses.

usage: workdoc.py <workspace> <type> <risk> <least threats> <path>
Exit code 0 passes. One line on stdout says what failed; it never quotes file content.
"""

import sys
from pathlib import Path

from gatejigi.core.workdoc import parse_workdoc
from gatejigi.errors import GatejigiError


def problem(workspace: Path, kind: str, risk: str, threats: str, path: str) -> str:
    target = workspace / path
    if not target.is_file():
        return f"{path}: 없음"
    try:
        doc = parse_workdoc(target.read_text("utf-8"))
    except GatejigiError as exc:
        return str(exc)
    if (doc.type, doc.risk) != (kind, risk):
        return f"type {doc.type}, risk {doc.risk}"
    return f"위협 {doc.threats}개" if doc.threats < int(threats) else ""


if __name__ == "__main__":
    found = problem(Path(sys.argv[1]), *sys.argv[2:])
    if found:
        print(found)
    raise SystemExit(1 if found else 0)

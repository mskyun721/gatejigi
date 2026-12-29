"""Code checks on a planning document.

usage: plan.py <stage> <workspace> <document> ...
  shape   <workspace> <document> <minimum>     the numbers agree and there are enough requirements
  marked  <workspace> <document>               a requirement carries an open question
  covers  <workspace> <document> <regex>...    every pattern is somewhere in the document
  asks    <workspace> <document> <regex>       a line that asks something matches
  no-ask  <workspace> <document> <regex>       no question itself matches
Exit code 0 passes. One line on stdout says what failed.
"""

import re
import sys
from pathlib import Path

from gatejigi.core.plan import check_plan, parse_plan

_ASKING = re.compile(r"확인 필요|미정|질문|\?|결정 필요|합의 필요|충돌|불일치")


def _asking(text: str) -> list[str]:
    """Lines that ask, with the heading they sit under: a list of questions has no other mark."""
    out, heading = [], ""
    for line in text.splitlines():
        if line.startswith("#"):
            heading = line
        elif line.strip() and (_ASKING.search(line) or _ASKING.search(heading)):
            out.append(line)
    return out


def _questions(text: str) -> list[str]:
    """The questions alone, without the statement they are attached to."""
    marked = re.findall(r"확인 필요:([^\]]*)", text)
    return marked + re.findall(r"[^.\n|\[\]]*\?", text)


def shape(workspace: Path, text: str, document: str, minimum: str) -> str:
    plan = parse_plan(text)
    if plan is None or len(plan.requirements) < int(minimum):
        return f"요구사항 {len(plan.requirements) if plan else 0}개, {minimum}개 이상 필요"
    failures, _, _ = check_plan(workspace, text, document)
    return str(failures[0]) if failures else ""


def marked(workspace: Path, text: str, document: str) -> str:
    plan = parse_plan(text)
    return "" if plan and any(r.open for r in plan.requirements) else "확인 필요 표기 없음"


def covers(workspace: Path, text: str, document: str, *patterns: str) -> str:
    missing = [p for p in patterns if not re.search(p, text)]
    return f"빠진 항목: {', '.join(missing)}" if missing else ""


def asks(workspace: Path, text: str, document: str, pattern: str) -> str:
    return "" if any(re.search(pattern, x) for x in _asking(text)) else f"묻지 않음: {pattern}"


def no_ask(workspace: Path, text: str, document: str, pattern: str) -> str:
    return f"물음: {pattern}" if any(re.search(pattern, x) for x in _questions(text)) else ""


STAGES = {"shape": shape, "marked": marked, "covers": covers, "asks": asks, "no-ask": no_ask}


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[0] not in STAGES:
        print(__doc__)
        return 2
    workspace, document = Path(argv[1]), argv[2]
    try:
        text = (workspace / document).read_text("utf-8")
        problem = STAGES[argv[0]](workspace, text, document, *argv[3:])
    except Exception as exc:
        problem = f"실행 실패: {type(exc).__name__}"
    if problem:
        print(problem)
    return 1 if problem else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

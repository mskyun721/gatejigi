"""Code checks on the database review section of a work document.

usage: review.py <stage> <workspace> <document> ...
  shape   <workspace> <document>                 the gate reads it, and an open HIGH item is there
  finds   <workspace> <document> <regex>...      one line, or a line and the next, has every pattern
  high    <workspace> <document> <regex>...      the same, where the line or heading says HIGH
  no-high <workspace> <document> <regex>         no line that says HIGH matches
  covers  <workspace> <document> <regex>         the pattern is somewhere in the document
Exit code 0 passes. One line on stdout says what failed.
"""

import re
import sys
from pathlib import Path

from gatejigi.core.db import check_review

_HIGH = re.compile(r"\bHIGH\b|차단|심각도[^\n]{0,6}(?:높음|상)\b")


def shape(text: str, *_: str) -> str:
    failures, acks = check_review(text, "WORK.md")
    if failures:
        return str(failures[0])
    return "" if acks else "열린 HIGH 항목 없음"


def _blocks(text: str) -> list[str]:
    """A list item or table row with what is indented or written right under it."""
    blocks: list[str] = []
    for line in text.splitlines():
        if not line.strip():
            blocks.append("")
        elif re.match(r"(?:[-*+]|\d+[.)]|#{1,6}|\|)", line) or not blocks:
            blocks.append(line)
        else:
            blocks[-1] += "\n" + line
    return blocks


def finds(text: str, *patterns: str) -> str:
    hit = any(all(re.search(p, b, re.I) for p in patterns) for b in _blocks(text))
    return "" if hit else f"찾지 못함: {' + '.join(patterns)}"


def _high(text: str) -> list[str]:
    """Blocks that say HIGH, and each section whose heading, or the heading above it, says it."""
    out: list[str] = []
    level, section = 0, -1  # level of the heading that said it; where its open section is in out
    for block in _blocks(text):
        heading = re.match(r"(#{1,6}) ", block)
        if heading:
            depth = len(heading[1])
            if level and depth <= level:
                level = 0
            if not level and _HIGH.search(block):
                level = depth
            section = -1
            if level:
                out.append(block)
                section = len(out) - 1
        elif section >= 0:
            out[section] += "\n" + block
            out.append(block)
        elif _HIGH.search(block):
            out.append(block)
    return out


def high(text: str, *patterns: str) -> str:
    hit = any(all(re.search(p, b, re.I) for p in patterns) for b in _high(text))
    return "" if hit else f"HIGH 로 적지 않음: {' + '.join(patterns)}"


def no_high(text: str, pattern: str) -> str:
    return "HIGH 로 적음" if any(re.search(pattern, b, re.I) for b in _high(text)) else ""


def covers(text: str, pattern: str) -> str:
    return "" if re.search(pattern, text, re.I) else f"없음: {pattern}"


STAGES = {
    "shape": shape,
    "finds": finds,
    "high": high,
    "no-high": no_high,
    "covers": covers,
}


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[0] not in STAGES:
        print(__doc__)
        return 2
    try:
        text = (Path(argv[1]) / argv[2]).read_text("utf-8")
        problem = STAGES[argv[0]](text, *argv[3:])
    except Exception as exc:
        problem = f"실행 실패: {type(exc).__name__}"
    if problem:
        print(problem)
    return 1 if problem else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

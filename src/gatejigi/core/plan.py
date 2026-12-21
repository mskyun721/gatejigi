"""The planning section of WORK.md: numbered requirements, their tests, and the PR split.

Only shape and numbers are checked. What a scenario says is for people to read.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from gatejigi.core.notes import Note

_PLAN_HEADING = re.compile(r"^##[ \t]+(?:기획|plan)[ \t]*$", re.I)
_ITEM = re.compile(
    r"^[-*+][ \t]+(?:\[(?P<mark>[ xX])\][ \t]+)?(?P<id>(?:R|PR)\d+)\b[:.]?(?P<rest>.*)$"
)
_SUB = re.compile(
    r"^[ \t]+[-*+][ \t]+(?P<key>시나리오|테스트|scenario|tests?)[ \t]*:(?P<rest>.*)$", re.I
)
_OPEN = re.compile(r"\[확인 필요:[^\]]*\]")
_AFTER = re.compile(r"\((?:선행|after)[ \t]*:(?P<ids>[^)]*)\)", re.I)
_REQUIREMENT = re.compile(r"\bR\d+\b")
_PR = re.compile(r"\bPR\d+\b")
_TEST_REF = re.compile(r"(?P<path>[\w.-]+(?:/[\w.-]+)*\.\w+)(?:::(?P<name>[\w.:-]+))?")


@dataclass
class Requirement:
    id: str
    line: int
    done: bool
    open: bool = False  # a question nobody answered yet is still written on it
    scenarios: int = 0
    tests: list[str] = field(default_factory=list)


@dataclass
class PullRequest:
    id: str
    line: int
    requirements: tuple[str, ...]
    after: tuple[str, ...]


@dataclass
class Plan:
    requirements: list[Requirement]
    pulls: list[PullRequest]
    line: int  # where the section starts


def parse_plan(text: str) -> Plan | None:
    """None when the document has no planning section."""
    plan: Plan | None = None
    inside, fenced = False, False
    current: Requirement | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        if line.startswith("## ") or line.startswith("# "):
            inside = _PLAN_HEADING.match(line) is not None
            if inside and plan is None:
                plan = Plan([], [], number)
            current = None
            continue
        if not inside or plan is None:
            continue
        item = _ITEM.match(line)
        if item:
            rest = item["rest"]
            if item["id"].startswith("PR"):
                current = None
                after = _AFTER.search(rest)
                named = _REQUIREMENT.findall(_AFTER.sub("", rest))
                earlier = _PR.findall(after["ids"]) if after else []
                plan.pulls.append(
                    PullRequest(item["id"], number, tuple(dict.fromkeys(named)), tuple(earlier))
                )
            else:
                current = Requirement(item["id"], number, (item["mark"] or " ") in "xX")
                current.open = _OPEN.search(rest) is not None
                plan.requirements.append(current)
            continue
        sub = _SUB.match(line)
        if current is not None and sub:
            if sub["key"].lower() in ("시나리오", "scenario"):
                current.scenarios += 1 if sub["rest"].strip() else 0
            elif sub["rest"].strip():
                current.tests.append(sub["rest"].strip())
        if current is not None and line[:1] in " \t" and _OPEN.search(line):
            current.open = True
        elif line.strip() and line[:1] not in " \t":
            current = None
    return plan


def _cycle(pulls: list[PullRequest]) -> list[str] | None:
    after = {pull.id: pull.after for pull in pulls}
    state: dict[str, int] = {}

    def visit(name: str, trail: list[str]) -> list[str] | None:
        if state.get(name) == 1:
            return [*trail[trail.index(name) :], name]
        if state.get(name) == 2 or name not in after:
            return None
        state[name] = 1
        for earlier in after[name]:
            found = visit(earlier, [*trail, name])
            if found:
                return found
        state[name] = 2
        return None

    for pull in pulls:
        found = visit(pull.id, [])
        if found:
            return found
    return None


def _test_exists(root: Path, entry: str) -> bool | None:
    """True when a test the entry names is in the tree. None when it names no file at all."""
    named = False
    for ref in _TEST_REF.finditer(entry):
        named = True
        target = (root / ref["path"]).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file():
            continue
        if not ref["name"]:
            return True
        try:
            body = target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if ref["name"].split("::")[-1] in body:
            return True
    return False if named else None


def check_plan(root: Path, text: str, path: str) -> tuple[list[str], list[str], list[str]]:
    """Failures, items a person must look at, and warnings. Each points at its line."""
    plan = parse_plan(text)
    failures: list[str] = []
    acks: list[str] = []
    warnings: list[str] = []
    if plan is None:
        return failures, acks, warnings
    if not plan.requirements:
        warnings.append(
            Note("기획 절에 요구사항 항목(- R1: ...) 없음: 번호 대조를 하지 않음", path, plan.line)
        )
        return failures, acks, warnings

    def fail(message: str, line: int) -> None:
        failures.append(Note(message, path, line))

    seen: set[str] = set()
    for item in (*plan.requirements, *plan.pulls):
        if item.id in seen:
            fail(f"{item.id}: 번호 중복", item.line)
        seen.add(item.id)
    known = {r.id for r in plan.requirements}
    pulls = {p.id for p in plan.pulls}
    covered = {name for pull in plan.pulls for name in pull.requirements}

    for req in plan.requirements:
        if not req.scenarios:
            fail(f"{req.id}: 시나리오 없음 (조건 → 기대 결과를 1개 이상)", req.line)
        if not req.tests:
            fail(f"{req.id}: 테스트 계획 없음", req.line)
        if plan.pulls and req.id not in covered:
            fail(f"{req.id}: 어느 PR 에도 없음", req.line)
        if req.open and (not plan.pulls or req.id in covered):
            holders = [p.id for p in plan.pulls if req.id in p.requirements]
            where = f" ({', '.join(holders)} 이 가리킴)" if holders else ""
            acks.append(Note(f"{req.id}: 확인 필요 표기가 남음{where}", path, req.line))
        if req.done and req.tests:
            found = [_test_exists(root, entry) for entry in req.tests]
            if True not in found:
                detail = "테스트 경로가 적히지 않음" if False not in found else "적힌 테스트가 없음"
                fail(f"{req.id}: 완료 표시인데 대응 테스트를 찾을 수 없음 ({detail})", req.line)
    for pull in plan.pulls:
        if not pull.requirements:
            fail(f"{pull.id}: 채우는 요구사항 번호 없음", pull.line)
        for name in pull.requirements:
            if name not in known:
                fail(f"{pull.id}: 없는 요구사항 번호 {name}", pull.line)
        for earlier in pull.after:
            if earlier not in pulls:
                fail(f"{pull.id}: 없는 선행 PR {earlier}", pull.line)
    loop = _cycle(plan.pulls)
    if loop:
        first = next(p for p in plan.pulls if p.id == loop[0])
        fail(f"선행 표기가 순환함: {' → '.join(loop)}", first.line)
    return failures, acks, warnings

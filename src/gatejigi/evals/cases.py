"""What the repository says about its eval cases, read without running anything."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from gatejigi.core.paths import match_path
from gatejigi.errors import GatejigiError

EVAL_DIR = "evals"
CASE_FILE = "case.yaml"
CHECKS_FILE = "checks.json"
# A changed path selects the cases tagged for it. '*' stands for one folder name.
TAG_RULES = (
    ("skills/*/**", "skill-{}"),
    ("agents/**", "agents"),
    ("hooks/**", "hooks"),
)
_NAME = re.compile(r"^name:\s*([A-Za-z0-9._-]+)\s*$", re.M)
_TAGS = re.compile(r"^tags:\s*\[([^\]\n]*)\]\s*$", re.M)


@dataclass(frozen=True)
class Check:
    name: str
    argv: tuple[str, ...]
    weight: float = 1.0


@dataclass(frozen=True)
class Case:
    name: str
    directory: Path
    tags: tuple[str, ...]
    checks: tuple[Check, ...]


def _checks(path: Path) -> tuple[Check, ...]:
    if not path.is_file():
        return ()
    try:
        raw = json.loads(path.read_text("utf-8"))["checks"]
        checks = tuple(
            Check(str(c["name"]), tuple(str(a) for a in c["argv"]), float(c.get("weight", 1)))
            for c in raw
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise GatejigiError(f"{path}: 형식 오류 ({type(exc).__name__}: {exc})") from exc
    if any(not c.name or not c.argv or c.weight <= 0 for c in checks):
        raise GatejigiError(f"{path}: name, argv 가 비었거나 weight 가 0 이하")
    if len({c.name for c in checks}) != len(checks):
        raise GatejigiError(f"{path}: 이름이 겹치는 검사")
    return checks


def load_cases(root: Path) -> dict[str, Case]:
    cases: dict[str, Case] = {}
    for path in sorted((root / EVAL_DIR).glob(f"*/{CASE_FILE}")):
        text = path.read_text("utf-8")
        name, tags = _NAME.search(text), _TAGS.search(text)
        if name is None or tags is None:
            raise GatejigiError(f"{path}: 'name: <이름>' 과 'tags: [a, b]' 줄 필요")
        if name.group(1) in cases:
            raise GatejigiError(f"{path}: 이름이 겹치는 케이스 {name.group(1)}")
        labels = tuple(t.strip().strip("\"'") for t in tags.group(1).split(",") if t.strip())
        cases[name.group(1)] = Case(
            name.group(1), path.parent, labels, _checks(path.parent / CHECKS_FILE)
        )
    return cases


def tags_for(paths: list[str]) -> tuple[str, ...]:
    """Tags of the cases a set of changed paths asks for."""
    found = set()
    for path in paths:
        for pattern, tag in TAG_RULES:
            if match_path(pattern, path):
                found.add(tag.format(path.split("/")[1]) if "{}" in tag else tag)
    return tuple(sorted(found))


def select(cases: dict[str, Case], tags: tuple[str, ...]) -> list[Case]:
    if not tags:
        return list(cases.values())
    return [case for case in cases.values() if set(case.tags) & set(tags)]

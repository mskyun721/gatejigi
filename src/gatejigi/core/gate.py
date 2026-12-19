import json
import re
from dataclasses import dataclass
from pathlib import Path

from gatejigi.core.config import (
    BUILTIN_CHECKS,
    CONFIG_NAME,
    LOCK_NAME,
    REGRESSION,
    REQUIRED_SLOTS,
    Criteria,
    read_worktree_config,
    regression_hash,
)
from gatejigi.core.evidence import Evidence, read_evidence
from gatejigi.core.git import changed_lines, changed_paths, head_tree, merge_base, tree_hash
from gatejigi.core.paths import match_path, matching
from gatejigi.core.weakening import find_config_weakening, find_test_weakening
from gatejigi.core.workdoc import WorkDoc, parse_workdoc, work_key, workdoc_path
from gatejigi.errors import GatejigiError
from gatejigi.resources import data_root

OMIT_WORKDOC_MAX_LINES = 50
LARGE_CHANGE_LINES = 500
BUILTIN_HASHES = {"conflicts": "builtin:conflicts:1"}


__all__ = ["GateResult", "evaluate", "match_path"]


@dataclass(frozen=True)
class GateResult:
    failures: tuple[str, ...]
    acks: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.failures


def _is_logic(path: str) -> bool:
    return not (path.endswith(".md") or path.startswith("docs/"))


_PLACEHOLDER = re.compile(r"\\\{\\\{[a-z_]+\\\}\\\}")


def _is_shipped(target: Path, source: str) -> bool:
    """True when target is byte-for-byte a file this package ships, placeholders aside."""
    base = data_root().resolve()
    shipped = (base / source).resolve()
    if base not in shipped.parents or not shipped.is_file():
        return False
    try:
        template = shipped.read_text(encoding="utf-8")
        actual = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    pattern = _PLACEHOLDER.sub("[^\\n]*", re.escape(template))
    return re.fullmatch(pattern, actual) is not None


def _managed_files(root: Path) -> set[str]:
    """Files setup installed and nobody edited since; they are tool output, not logic.

    The lock only names candidates. Each one must equal the shipped file, so a hand-written
    lock cannot hide other code from the line count.
    """
    managed = {CONFIG_NAME, LOCK_NAME}
    try:
        files = json.loads((root / LOCK_NAME).read_text(encoding="utf-8"))["files"]
        for dest, entry in files.items():
            target = root / dest
            if (
                target.is_file()
                and not target.is_symlink()
                and _is_shipped(target, entry["source"])
            ):
                managed.add(dest)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return managed


def _check_failures(
    criteria: Criteria, evidence: Evidence, ci: bool, work_type: str | None, since: str | None
) -> tuple[list[str], list[str], list[str]]:
    failures, acks, warnings = [], [], []
    checks = criteria.config.checks
    quarantined = {q.check: q for q in criteria.config.quarantine}
    required = [
        name
        for name in dict.fromkeys((*REQUIRED_SLOTS, *BUILTIN_CHECKS, *checks))
        if name != REGRESSION
    ]
    if work_type == "fix":
        required.append(REGRESSION)
    for name in required:
        if name not in checks and name not in BUILTIN_CHECKS:
            failures.append(f"{name}: 검사 자리가 비어 있음 ({CONFIG_NAME} 의 [checks.{name}])")
            continue
        if name in BUILTIN_CHECKS:
            expected = BUILTIN_HASHES[name]
        elif name == REGRESSION:
            expected = regression_hash(checks[name], since)
        else:
            expected = checks[name].command_hash
        result = evidence.results.get(name)
        option = "--prove-regression" if name == REGRESSION else f"--only {name}"
        rerun = f"gatejigi verify {option}"
        if result is None or result.status == "not_run":
            failures.append(f"{name}: 실행되지 않음 ({rerun})")
        elif result.command_hash != expected:
            failures.append(f"{name}: 검사 정의 또는 base 가 증거와 다름 ({rerun})")
        elif result.status == "passed":
            continue
        elif result.status == "blocked":
            security = name in checks and checks[name].security
            message = f"{name}: 실행하지 못함 ({result.note or '사유 없음'})"
            if name == REGRESSION:
                acks.append(message + " — 지정 검토자 확인 필요")
            elif security and not ci:
                warnings.append(message + " — 도구 설치 후 다시 실행. CI 에서는 실패")
            else:
                failures.append(message)
        elif result.status == "flaky" and name in quarantined:
            entry = quarantined[name]
            warnings.append(f"{name}: flaky, 격리됨 ({entry.reason}, {entry.date})")
        else:
            detail = f", 로그 {result.log}" if result.log else ""
            note = f" {result.note}" if result.note else ""
            failures.append(f"{name}: {result.status}{note} ({rerun}{detail})")
    return failures, acks, warnings


def _read_workdoc(root: Path, key: tuple[str, str] | None) -> tuple[WorkDoc | None, list[str]]:
    if key is None or key[0] == "chore":
        return None, []
    path = root / workdoc_path(key)
    if not path.is_file():
        return None, []
    try:
        doc = parse_workdoc(path.read_text(encoding="utf-8"))
    except (GatejigiError, UnicodeDecodeError) as exc:
        return None, [f"{workdoc_path(key)}: {exc}"]
    if doc.type != key[0]:
        return doc, [f"{workdoc_path(key)}: type {doc.type} 이 브랜치 유형 {key[0]} 과 다름"]
    return doc, []


def evaluate(
    root: Path,
    criteria: Criteria,
    *,
    branch: str | None,
    ci: bool,
    pushing: bool = False,
) -> GateResult:
    failures: list[str] = []
    warnings: list[str] = []
    acks: list[str] = list(criteria.acks)

    if criteria.base_missing and ci:
        failures.append("base 를 찾을 수 없음: checkout 의 fetch-depth 확인")

    tree = tree_hash(root)
    if pushing and head_tree(root) != tree:
        # A push sends HEAD; evidence for uncommitted content says nothing about it.
        failures.append(
            "push 대상(HEAD)과 작업 트리가 다름: 커밋하거나 변경을 치운 뒤 gatejigi verify"
        )
    since = merge_base(root, criteria.base_rev) if criteria.base_rev else None
    if criteria.base_rev and since is None:
        # Without a common ancestor there is nothing to compare the change against.
        message = "base 와 공통 조상이 없음: 변경 범위와 테스트 약화를 판정할 수 없음"
        if ci:
            failures.append(message + " (checkout 의 fetch-depth 확인)")
        else:
            acks.append(message)
    evidence = read_evidence(root, tree)
    if evidence is None:
        failures.append("현재 작업 트리의 증거 없음: gatejigi verify 실행")
    else:
        work = work_key(branch)
        check_failures, check_acks, check_warnings = _check_failures(
            criteria, evidence, ci, work[0] if work else None, since
        )
        failures += check_failures
        acks += check_acks
        warnings += check_warnings

    paths = changed_paths(root, since, tree)
    lines = changed_lines(root, since, tree)
    managed = _managed_files(root)
    logic_lines = sum(
        count for path, count in lines.items() if _is_logic(path) and path not in managed
    )
    risky = matching(criteria.config.risk_paths, paths)

    for path in matching(criteria.config.criteria_paths, paths):
        acks.append(f"판정 기준·CI 파일 변경: {path}")
    if since:
        acks += find_test_weakening(root, since, tree, paths, criteria.config.patterns)
    if criteria.source == "base":
        current = read_worktree_config(root)
        if current is not None:
            acks += find_config_weakening(criteria.config, current[0])

    key = work_key(branch)
    doc, doc_failures = _read_workdoc(root, key)
    failures += doc_failures
    if doc is None and not doc_failures:
        if risky or logic_lines > OMIT_WORKDOC_MAX_LINES:
            reason = "위험 경로 변경" if risky else f"로직 변경 {logic_lines}줄"
            if key is None:
                failures.append(f"WORK.md 없음 ({reason}): 브랜치 이름을 <type>/<name> 으로")
            elif key[0] == "chore":
                failures.append(f"chore 에 맞지 않는 변경: {reason}")
            else:
                failures.append(f"WORK.md 없음 ({reason}): {workdoc_path(key)}")
    if risky and (doc is None or doc.risk != "high"):
        shown = ", ".join(risky[:5])
        failures.append(f"위험 경로 변경인데 risk: high 가 아님: {shown}")
    if doc is not None and doc.risk == "high":
        acks.append("risk: high: 지정 검토자 확인 필요")
    if logic_lines > LARGE_CHANGE_LINES:
        warnings.append(
            f"로직 변경 {logic_lines}줄: {LARGE_CHANGE_LINES}줄을 넘음, 나누는 것을 권장"
        )

    return GateResult(tuple(failures), tuple(dict.fromkeys(acks)), tuple(warnings))

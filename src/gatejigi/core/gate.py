import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from gatejigi.core.baseline import BASELINE_NAME, Baseline, load_baseline
from gatejigi.core.config import (
    BEHAVIOR,
    BUILTIN_CHECKS,
    CONFIG_NAME,
    LOCK_NAME,
    PACKAGES,
    REGRESSION,
    REQUIRED_SLOTS,
    Criteria,
    read_worktree_config,
    regression_hash,
    scan_hash,
)
from gatejigi.core.db import (
    check_review,
    empty_slot,
    find_duplicate_versions,
    touched,
    unblocked_findings,
)
from gatejigi.core.deps import find_dependency_issues, needs_lookup
from gatejigi.core.evidence import Evidence, read_evidence
from gatejigi.core.git import (
    changed_lines,
    changed_paths,
    head_tree,
    merge_base,
    show_file,
    tree_hash,
)
from gatejigi.core.notes import Note
from gatejigi.core.paths import match_path, matching
from gatejigi.core.plan import check_plan
from gatejigi.core.weakening import (
    find_config_weakening,
    find_security_weakening,
    find_silent_failures,
    find_test_weakening,
)
from gatejigi.core.workdoc import WorkDoc, parse_workdoc, work_key, workdoc_path
from gatejigi.errors import GatejigiError
from gatejigi.resources import data_root

OMIT_WORKDOC_MAX_LINES = 50
LARGE_CHANGE_LINES = 500
BUILTIN_HASHES = {
    "conflicts": "builtin:conflicts:1",
    "skills": "builtin:skills:1",
    PACKAGES: "builtin:packages:1",
}
SKILLS = "skills"
THREAT_MODEL = "THREAT-MODEL.md"
THREAT_MODEL_SOURCE = "templates/defaults/THREAT-MODEL.md"
THREAT_MODEL_MAX_LINES = 250
MIN_THREATS = 3
MAX_FINDINGS_SHOWN = 20


__all__ = ["GateResult", "evaluate", "match_path"]


@dataclass(frozen=True)
class GateResult:
    failures: tuple[str, ...]
    acks: tuple[str, ...]
    warnings: tuple[str, ...]
    incomplete: tuple[str, ...] = ()  # required checks that could not run: nothing to judge by
    signals: int = 0  # how many of the acks say a test, control or setting got weaker

    @property
    def passed(self) -> bool:
        """Nothing failed. An incomplete result also counts: it does not stop a local push."""
        return not self.failures

    @property
    def verdict(self) -> Literal["passed", "failed", "incomplete"]:
        if self.failures:
            return "failed"
        return "incomplete" if self.incomplete else "passed"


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
    criteria: Criteria,
    evidence: Evidence,
    ci: bool,
    work_type: str | None,
    since: str | None,
    baseline: Baseline,
    db_changed: bool,
    lookup: bool,
) -> tuple[list[str], list[str], list[str], list[str]]:
    failures, acks, warnings, incomplete = [], [], [], []
    checks = criteria.config.checks
    quarantined = {q.check: q for q in criteria.config.quarantine}
    required = [
        name
        for name in dict.fromkeys((*REQUIRED_SLOTS, *BUILTIN_CHECKS, *checks))
        if name != REGRESSION
        and (db_changed or name not in criteria.config.db.checks)
        and (lookup or name != PACKAGES)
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
        elif checks[name].sarif:
            expected = scan_hash(checks[name], baseline.digest(name))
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
            if name == SKILLS and result.summary.get("review"):
                acks.append(f"스킬 점검: {result.note} (gatejigi verify --only {SKILLS})")
            if name == PACKAGES and result.summary.get("review"):
                acks.append(f"{result.note} — 이름이 맞는지, 믿을 수 있는지 확인")
            for finding in [f for f in result.findings if f.state == "accepted"]:
                acks.append(
                    Note(
                        f"{name}: 기준선에 새로 넣은 지적 {finding.rule} ({finding.severity})"
                        " — 지정 검토자 확인 필요",
                        finding.path or None,
                        finding.line,
                    )
                )
        elif result.status == "blocked":
            security = name == PACKAGES or (name in checks and checks[name].security)
            message = f"{name}: 실행하지 못함 ({result.note or '사유 없음'})"
            if name == REGRESSION:
                acks.append(message + " — 지정 검토자 확인 필요")
            elif security and not ci:
                fix = "네트워크 확인" if name == PACKAGES else "도구 설치"
                incomplete.append(f"{message} — {fix} 후 다시 실행. CI 에서는 실패")
            else:
                failures.append(message)
        elif result.status == "flaky" and name in quarantined:
            entry = quarantined[name]
            warnings.append(f"{name}: flaky, 격리됨 ({entry.reason}, {entry.date})")
        else:
            detail = f", 로그 {result.log}" if result.log else ""
            note = f" {result.note}" if result.note else ""
            failures.append(f"{name}: {result.status}{note} ({rerun}{detail})")
            # One item per finding, so each shows at its own line on the pull request.
            new = [
                f
                for f in result.findings
                if f.state == "new" and f.path and checks[name].blocks(f.severity)
            ]
            for finding in new[:MAX_FINDINGS_SHOWN]:
                failures.append(
                    Note(
                        f"{name}: 새 지적 {finding.rule} ({finding.severity})",
                        finding.path,
                        finding.line,
                    )
                )
    return failures, acks, warnings, incomplete


def _behavior_ack(criteria: Criteria, evidence: Evidence | None, since: str) -> list[str]:
    """Refactor work with changed tests: say so unless those tests also passed on the old code."""
    message = "동작 보존을 확인하지 못함: "
    check = criteria.config.checks.get(REGRESSION)
    if check is None:
        return [f"{message}테스트 명령이 없음 ({CONFIG_NAME} 의 [checks.{REGRESSION}])"]
    result = evidence.results.get(BEHAVIOR) if evidence else None
    if result is None or result.command_hash != regression_hash(check, since):
        return [
            f"{message}바뀐 테스트를 변경 전 코드에서 실행할 것 (gatejigi verify --prove-behavior)"
        ]
    return [] if result.status == "passed" else [message + result.note]


def threat_model_filled(text: str) -> bool:
    """True once the file holds something the shipped frame does not."""
    frame = (data_root() / THREAT_MODEL_SOURCE).read_text(encoding="utf-8")
    known = {line.strip() for line in frame.splitlines()}
    return any(line.strip() and line.strip() not in known for line in text.splitlines())


def _threat_model(
    root: Path, criteria: Criteria, doc: WorkDoc
) -> tuple[list[str], list[str], list[str]]:
    """What risk: high work needs: the project threat model and the misuse cases of this change."""
    failures, acks, warnings = [], [], []
    text = show_file(root, criteria.base_rev, THREAT_MODEL) if criteria.base_rev else None
    if text is None or not threat_model_filled(text):
        # Nothing to judge by on the base yet (absent, or the empty frame setup placed).
        path = root / THREAT_MODEL
        try:
            text = path.read_text(encoding="utf-8") if path.is_file() else None
        except (OSError, UnicodeDecodeError):
            text = None
        if text is not None and threat_model_filled(text):
            acks.append(f"{THREAT_MODEL} 첫 도입: 현재 파일로 판정함")
    if text is None:
        failures.append(
            f"{THREAT_MODEL} 없음: risk: high 작업에 필요 (gatejigi setup 이 틀을 놓음)"
        )
    elif not threat_model_filled(text):
        failures.append(
            f"{THREAT_MODEL} 가 빈 틀 그대로임: 자산·진입점·신뢰 경계·범위 밖을 채울 것"
        )
    elif len(text.splitlines()) > THREAT_MODEL_MAX_LINES:
        warnings.append(f"{THREAT_MODEL} 가 {THREAT_MODEL_MAX_LINES}줄을 넘음")
    if doc.threats < MIN_THREATS:
        failures.append(
            f"WORK.md 의 '## 위협 모델' 절에 오용 사례 {MIN_THREATS}개 이상 필요 "
            f"(현재 {doc.threats}개): 사례마다 막는 검사 또는 테스트를 적을 것"
        )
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
    incomplete: list[str] = []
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
    baseline = load_baseline(root, criteria.base_rev)
    if baseline.first:
        acks.append(f"기준선 첫 도입: 현재 파일로 판정함 ({BASELINE_NAME})")
    paths = changed_paths(root, since, tree)
    database = criteria.config.db
    db_changed = bool(touched(database, paths))
    evidence = read_evidence(root, tree)
    if evidence is None:
        failures.append("현재 작업 트리의 증거 없음: gatejigi verify 실행")
    else:
        work = work_key(branch)
        check_failures, check_acks, check_warnings, incomplete = _check_failures(
            criteria,
            evidence,
            ci,
            work[0] if work else None,
            since,
            baseline,
            db_changed,
            needs_lookup(criteria.config.dependencies, since, paths),
        )
        failures += check_failures
        acks += check_acks
        warnings += check_warnings
        if db_changed:
            acks += unblocked_findings(database, evidence)
    if db_changed:
        failures += empty_slot(database)
        failures += find_duplicate_versions(root, database, tree, criteria.base_rev, since)

    lines = changed_lines(root, since, tree)
    managed = _managed_files(root)
    logic_lines = sum(
        count for path, count in lines.items() if _is_logic(path) and path not in managed
    )
    risky = matching(criteria.config.risk_paths, paths)
    tests = set(matching(criteria.config.patterns.paths, paths))
    untested = sum(
        count
        for path, count in lines.items()
        if _is_logic(path) and path not in managed and path not in tests
    )

    for path in matching(criteria.config.criteria_paths, paths):
        acks.append(f"판정 기준·CI 파일 변경: {path}")
    signals: list[str] = []
    if since:
        signals += find_test_weakening(root, since, tree, paths, criteria.config.patterns)
        # Prose is not code: a pattern quoted in a document is not a control. Skills are prose
        # that an agent runs, so they stay in.
        code = [
            path
            for path in paths
            if _is_logic(path) or any(match_path(g, path) for g in criteria.config.vet_paths)
        ]
        signals += find_security_weakening(
            root, since, tree, code, criteria.config.patterns, criteria.config.security
        )
        signals += find_silent_failures(root, since, tree, code, criteria.config.patterns)
        dep_failures, dep_acks = find_dependency_issues(
            root, since, tree, paths, criteria.config.dependencies
        )
        failures += dep_failures
        acks += dep_acks
    if criteria.source == "base":
        current = read_worktree_config(root)
        if current is not None:
            signals += find_config_weakening(criteria.config, current[0])
    acks += signals

    key = work_key(branch)
    if key and key[0] == "chore":
        # Each of these files is already listed for a person to confirm.
        confirmed = set(matching(criteria.config.criteria_paths, paths))
        logic_lines -= sum(
            count
            for path, count in lines.items()
            if path in confirmed and _is_logic(path) and path not in managed
        )
    if since and untested and not tests and not (key and key[0] == "chore"):
        acks.append(f"테스트 변경 없는 로직 변경: {untested}줄")
    if since and untested and tests and key and key[0] == "refactor":
        acks += _behavior_ack(criteria, evidence, since)
    doc, doc_failures = _read_workdoc(root, key)
    failures += doc_failures
    if doc is None and not doc_failures:
        if risky or db_changed or logic_lines > OMIT_WORKDOC_MAX_LINES:
            reason = (
                "위험 경로 변경"
                if risky
                else "DB 경로 변경"
                if db_changed
                else f"로직 변경 {logic_lines}줄"
            )
            if key is None:
                failures.append(f"WORK.md 없음 ({reason}): 브랜치 이름을 <type>/<name> 으로")
            elif key[0] == "chore":
                failures.append(f"chore 에 맞지 않는 변경: {reason}")
            else:
                failures.append(f"WORK.md 없음 ({reason}): {workdoc_path(key)}")
    if doc is not None and key is not None:
        text = (root / workdoc_path(key)).read_text(encoding="utf-8")
        plan_failures, plan_acks, plan_warnings = check_plan(root, text, workdoc_path(key))
        failures += plan_failures
        acks += plan_acks
        warnings += plan_warnings
        if db_changed:
            review_failures, review_acks = check_review(text, workdoc_path(key))
            failures += review_failures
            acks += review_acks
    if risky and (doc is None or doc.risk != "high"):
        shown = ", ".join(risky[:5])
        failures.append(f"위험 경로 변경인데 risk: high 가 아님: {shown}")
    if doc is not None and doc.risk == "high":
        acks.append("risk: high: 지정 검토자 확인 필요")
        threat_failures, threat_acks, threat_warnings = _threat_model(root, criteria, doc)
        failures += threat_failures
        acks += threat_acks
        warnings += threat_warnings
    if logic_lines > LARGE_CHANGE_LINES:
        warnings.append(
            f"로직 변경 {logic_lines}줄: {LARGE_CHANGE_LINES}줄을 넘음, 나누는 것을 권장"
        )

    return GateResult(
        tuple(failures),
        tuple(dict.fromkeys(acks)),
        tuple(warnings),
        tuple(incomplete),
        len(set(signals)),
    )

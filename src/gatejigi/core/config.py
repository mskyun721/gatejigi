import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from gatejigi.core.git import is_remote_ref, resolve_rev, show_file
from gatejigi.core.packages import package_data
from gatejigi.errors import GatejigiError
from gatejigi.resources import data_root

CONFIG_NAME = "gatejigi.toml"
LOCK_NAME = "gatejigi.lock"
DEFAULT_BASE = "origin/main"
DEFAULT_TIMEOUT_SEC = 300
REQUIRED_SLOTS = ("static", "unit")
SECURITY_CHECKS = ("secrets",)
PACKAGES = "packages"
BUILTIN_CHECKS = ("conflicts", "skills", PACKAGES)
REGRESSION = "regression"  # required only for fix work, run on request
BEHAVIOR = "behavior"  # refactor work: the regression command, expecting a pass on the base too
FALLBACK_PROFILE = "generic"
SARIF_PLACEHOLDER = "{sarif}"  # in argv: where the scanner must write its SARIF result
SEVERITIES = ("low", "medium", "high", "critical")
DEFAULT_FAIL_ON = "high"
PATTERN_KEYS = ("function", "assertion", "skip", "suppress", "swallow")
_CHECK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


@dataclass(frozen=True)
class CheckDef:
    id: str
    argv: tuple[str, ...]
    timeout_sec: int = DEFAULT_TIMEOUT_SEC
    security: bool = False
    retries: int = 0  # a failure that passes on a retry is recorded as flaky
    build_argv: tuple[str, ...] = ()  # regression only: must succeed on base before the tests run
    fail_on: str = DEFAULT_FAIL_ON  # scanner only: new findings at or above this severity fail

    @property
    def sarif(self) -> bool:
        """A scanner: its verdict comes from the SARIF file it writes, not from its exit code."""
        return any(SARIF_PLACEHOLDER in arg for arg in self.argv)

    def blocks(self, severity: str) -> bool:
        """Whether a new finding of this severity fails the check. An unknown one does."""
        if severity not in SEVERITIES:
            return True
        return SEVERITIES.index(severity) >= SEVERITIES.index(self.fail_on)

    @property
    def command_hash(self) -> str:
        parts: list[object] = [list(self.argv), self.timeout_sec]
        if self.retries or self.build_argv:
            parts.append({"retries": self.retries, "build_argv": list(self.build_argv)})
        if self.sarif:
            parts.append({"fail_on": self.fail_on})
        payload = json.dumps(parts, ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def regression_hash(check: CheckDef, since: str | None) -> str:
    """A proof holds for one base only, so the base is part of what is hashed."""
    payload = f"{check.command_hash}:{since or ''}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def scan_hash(check: CheckDef, baseline_digest: str) -> str:
    """A scanner result holds for one baseline only, so the baseline is part of what is hashed."""
    payload = f"{check.command_hash}:{baseline_digest}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Patterns:
    """How to recognise tests and their weakening in this project's language."""

    paths: tuple[str, ...]
    function: re.Pattern[str]
    assertion: re.Pattern[str]
    skip: re.Pattern[str]
    suppress: re.Pattern[str]
    swallow: re.Pattern[str]  # an error taken and dropped, outside tests


@dataclass(frozen=True)
class SecurityPatterns:
    """What a security control looks like in code, and what switching one off looks like."""

    controls: re.Pattern[str]
    disables: re.Pattern[str]


@dataclass(frozen=True)
class Dependencies:
    """Which files declare dependencies, which pin them, and what an unpinned version looks like."""

    manifests: tuple[str, ...]
    locks: tuple[str, ...]
    floating: re.Pattern[str]
    registry_check: bool  # look up newly declared packages in the registries
    private: tuple[str, ...]  # package names that are never sent
    registries: dict[str, tuple[str, ...]]  # registry addresses by kind, tried in order


@dataclass(frozen=True)
class Database:
    """Where database code lives and which checks run only when it changes."""

    paths: tuple[str, ...]
    checks: tuple[str, ...]
    version: re.Pattern[str]  # matches a migration file name; the group 'version' is its number


@dataclass(frozen=True)
class VetAllow:
    """A skill-vet finding a reviewer accepted, until the day it expires."""

    path: str
    rule: str
    reason: str
    expires: str


@dataclass(frozen=True)
class GuardRule:
    """A guard rule the project adds. target 'command' takes a regex, 'path' a glob."""

    id: str
    target: Literal["command", "path"]
    pattern: str
    action: Literal["ask", "deny", "observe"]
    reason: str


@dataclass(frozen=True)
class Quarantine:
    check: str
    reason: str
    date: str


@dataclass(frozen=True)
class Config:
    base: str
    checks: dict[str, CheckDef]
    risk_paths: tuple[str, ...]
    staged_secrets_argv: tuple[str, ...]
    patterns: Patterns
    quarantine: tuple[Quarantine, ...]
    criteria_paths: tuple[str, ...]
    dependencies: Dependencies
    security: SecurityPatterns
    db: Database
    guard: tuple[GuardRule, ...]
    vet_paths: tuple[str, ...]
    vet_allow: tuple[VetAllow, ...]


@dataclass(frozen=True)
class Criteria:
    config: Config
    source: Literal["base", "worktree"]
    base_rev: str | None
    acks: tuple[str, ...]
    base_missing: bool


def _table(raw: dict, key: str) -> dict:
    value = raw.get(key, {})
    if not isinstance(value, dict):
        raise GatejigiError(f"{CONFIG_NAME} 의 [{key}] 형식이 잘못됨")
    return value


def _argv(value: object, where: str) -> tuple[str, ...]:
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item for item in value)
    ):
        raise GatejigiError(f"{CONFIG_NAME} 의 {where} 는 비어 있지 않은 문자열 배열이어야 함")
    return tuple(value)


def _timeout(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise GatejigiError(f"{CONFIG_NAME} 의 {where} 는 양의 정수여야 함")
    return value


def _load_defaults() -> dict:
    path = data_root() / "templates" / "defaults" / "checks.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _defaults() -> dict:
    return _load_defaults()["checks"]


def criteria_paths() -> tuple[str, ...]:
    """Files whose change needs a human to look, besides the config file itself."""
    return tuple(_load_defaults()["criteria"]["paths"])


def _profile(raw: dict) -> dict:
    """Profile data named by the config, or the fallback profile when the name is unknown."""
    base = data_root() / "templates" / "profiles"
    name = _table(raw, "gatejigi").get("profile")
    chosen: dict = {}
    if isinstance(name, str) and _CHECK_NAME.fullmatch(name):
        path = base / name / "profile.toml"
        if path.is_file():
            chosen = tomllib.loads(path.read_text(encoding="utf-8"))
    fallback = tomllib.loads((base / FALLBACK_PROFILE / "profile.toml").read_text("utf-8"))
    return {
        "tests": {**fallback.get("tests", {}), **chosen.get("tests", {})},
        "criteria": chosen.get("criteria", {}).get("paths", []),
        "dependencies": {**fallback.get("dependencies", {}), **chosen.get("dependencies", {})},
        "security": {**fallback.get("security", {}), **chosen.get("security", {})},
        "db": {**fallback.get("db", {}), **chosen.get("db", {})},
    }


def _globs(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(p, str) and p for p in value):
        raise GatejigiError(f"{CONFIG_NAME} 의 {where} 는 문자열 배열이어야 함")
    return tuple(value)


def _dependencies(raw: dict, profile: dict) -> Dependencies:
    merged = {**profile["dependencies"], **_table(raw, "dependencies")}
    floating = merged.get("floating", "")
    if not isinstance(floating, str) or not floating:
        raise GatejigiError(
            f"{CONFIG_NAME} 의 dependencies.floating 은 비어 있지 않은 정규식이어야 함"
        )
    try:
        compiled = re.compile(floating)
    except re.error as exc:
        raise GatejigiError(f"{CONFIG_NAME} 의 dependencies.floating 정규식 오류: {exc}") from exc
    registry_check = merged.get("registry_check", False)
    if not isinstance(registry_check, bool):
        raise GatejigiError(f"{CONFIG_NAME} 의 dependencies.registry_check 는 true 또는 false")
    return Dependencies(
        _globs(merged.get("manifests", []), "dependencies.manifests"),
        _globs(merged.get("locks", []), "dependencies.locks"),
        compiled,
        registry_check,
        _globs(merged.get("private", []), "dependencies.private"),
        _registries(merged),
    )


def _registries(merged: dict) -> dict[str, tuple[str, ...]]:
    chosen = _table(merged, "registries")
    defaults = package_data()["registries"]
    unknown = sorted(set(chosen) - set(defaults))
    if unknown:
        raise GatejigiError(
            f"{CONFIG_NAME} 의 dependencies.registries 에 쓸 수 없는 이름: {', '.join(unknown)} "
            f"(가능: {', '.join(defaults)})"
        )
    result = {}
    for name, default in defaults.items():
        urls = _globs(chosen.get(name, default["urls"]), f"dependencies.registries.{name}")
        if not urls or not all(url.startswith("https://") for url in urls):
            raise GatejigiError(
                f"{CONFIG_NAME} 의 dependencies.registries.{name} 는 https:// 주소의 배열이어야 함"
            )
        result[name] = urls
    return result


def _security(raw: dict, profile: dict) -> SecurityPatterns:
    merged = {**profile["security"], **_table(raw, "security")}
    compiled = {}
    for key in ("controls", "disables"):
        value = merged.get(key, "")
        if not isinstance(value, str) or not value:
            raise GatejigiError(
                f"{CONFIG_NAME} 의 security.{key} 는 비어 있지 않은 정규식이어야 함"
            )
        try:
            compiled[key] = re.compile(value)
        except re.error as exc:
            raise GatejigiError(f"{CONFIG_NAME} 의 security.{key} 정규식 오류: {exc}") from exc
    return SecurityPatterns(**compiled)


def _database(raw: dict, profile: dict, checks: dict[str, CheckDef]) -> Database:
    merged = {**profile["db"], **_table(raw, "db")}
    names = _globs(merged.get("checks", []), "db.checks")
    for name in names:
        if name not in checks:
            raise GatejigiError(f"{CONFIG_NAME} 의 db.checks 가 가리키는 [checks.{name}] 없음")
        if name in (*REQUIRED_SLOTS, *SECURITY_CHECKS, REGRESSION):
            # Listing one here would make it run only when the database changed.
            raise GatejigiError(f"{CONFIG_NAME} 의 db.checks 에 넣을 수 없는 검사: {name}")
    paths = _globs(merged.get("paths", []), "db.paths")
    if names and not paths:
        raise GatejigiError(f"{CONFIG_NAME} 의 db.checks 에는 db.paths 필요")
    version = merged.get("version", "")
    try:
        compiled = re.compile(version if isinstance(version, str) else "")
    except re.error as exc:
        raise GatejigiError(f"{CONFIG_NAME} 의 db.version 정규식 오류: {exc}") from exc
    if "version" not in compiled.groupindex:
        raise GatejigiError(f"{CONFIG_NAME} 의 db.version 에는 (?P<version>...) 그룹 필요")
    return Database(paths, names, compiled)


def _day(value: object, where: str) -> str:
    if isinstance(value, date):
        value = value.isoformat()
    try:
        date.fromisoformat(value if isinstance(value, str) else "")
    except ValueError as exc:
        raise GatejigiError(f"{CONFIG_NAME} 의 {where} 날짜 형식 오류: {value}") from exc
    return value


def _vet(raw: dict) -> tuple[tuple[str, ...], tuple[VetAllow, ...]]:
    """Paths the skill vet covers (the project can only add) and the findings it lets through."""
    table = _table(raw, "vet")
    defaults = _globs(_load_defaults()["vet"]["paths"], "vet.paths")
    paths = tuple(dict.fromkeys((*defaults, *_globs(table.get("paths", []), "vet.paths"))))
    entries = table.get("allow", [])
    if not isinstance(entries, list):
        raise GatejigiError(f"{CONFIG_NAME} 의 vet.allow 는 [[vet.allow]] 배열이어야 함")
    allow = []
    for entry in entries:
        fields = entry if isinstance(entry, dict) else {}
        path, rule, reason = (fields.get(k) for k in ("path", "rule", "reason"))
        if not all(isinstance(v, str) and v.strip() for v in (path, rule, reason)):
            raise GatejigiError(
                f"{CONFIG_NAME} 의 vet.allow 항목에는 path, rule, reason, expires 필요"
            )
        expires = _day(fields.get("expires"), "vet.allow.expires")
        allow.append(VetAllow(path, rule, reason.strip(), expires))
    return paths, tuple(allow)


def parse_guard(raw: dict) -> tuple[GuardRule, ...]:
    """Project guard rules. There is no value here that switches a default rule off."""
    section = _table(raw, "guard")
    rules: list[GuardRule] = []
    for key, action in (("deny", "deny"), ("confirm", "ask")):
        patterns = section.get(key, [])
        if not isinstance(patterns, list) or not all(isinstance(p, str) and p for p in patterns):
            raise GatejigiError(f"{CONFIG_NAME} 의 guard.{key} 는 정규식 배열이어야 함")
        for index, pattern in enumerate(patterns):
            rules.append(
                GuardRule(f"project-{key}-{index}", "command", pattern, action, "프로젝트 규칙")
            )
    entries = section.get("rule", [])
    if not isinstance(entries, list):
        raise GatejigiError(f"{CONFIG_NAME} 의 guard.rule 은 [[guard.rule]] 배열이어야 함")
    for entry in entries:
        fields = entry if isinstance(entry, dict) else {}
        name, target, pattern, action, reason = (
            fields.get(k) for k in ("id", "target", "pattern", "action", "reason")
        )
        if not all(isinstance(v, str) and v.strip() for v in (name, pattern, reason)):
            raise GatejigiError(
                f"{CONFIG_NAME} 의 guard.rule 항목에는 id, target, pattern, action, reason 필요"
            )
        if not _CHECK_NAME.fullmatch(name):
            raise GatejigiError(
                f"{CONFIG_NAME} 의 guard.rule id 는 영문·숫자·-·_ 만 가능: {name!r}"
            )
        if target not in ("command", "path"):
            raise GatejigiError(f"{CONFIG_NAME} 의 guard.rule {name}: target 은 command 또는 path")
        if action not in ("ask", "deny", "observe"):
            raise GatejigiError(
                f"{CONFIG_NAME} 의 guard.rule {name}: action 은 ask, deny, observe 중 하나"
            )
        if any(rule.id == name for rule in rules):
            raise GatejigiError(f"{CONFIG_NAME} 의 guard.rule id 중복: {name}")
        rules.append(GuardRule(name, target, pattern, action, " ".join(reason.split())))
    for rule in rules:
        if rule.target == "command":
            try:
                re.compile(rule.pattern)
            except re.error as exc:
                raise GatejigiError(
                    f"{CONFIG_NAME} 의 guard 규칙 {rule.id} 정규식 오류: {exc}"
                ) from exc
    return tuple(rules)


def _patterns(raw: dict, profile: dict) -> Patterns:
    merged = {**profile["tests"], **_table(raw, "tests")}
    paths = merged.get("paths", [])
    if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
        raise GatejigiError(f"{CONFIG_NAME} 의 tests.paths 는 문자열 배열이어야 함")
    compiled = {}
    for key in PATTERN_KEYS:
        value = merged.get(key, "")
        if not isinstance(value, str) or not value:
            raise GatejigiError(f"{CONFIG_NAME} 의 tests.{key} 는 비어 있지 않은 정규식이어야 함")
        try:
            compiled[key] = re.compile(value)
        except re.error as exc:
            raise GatejigiError(f"{CONFIG_NAME} 의 tests.{key} 정규식 오류: {exc}") from exc
    return Patterns(tuple(paths), **compiled)


def _quarantine(raw: dict) -> tuple[Quarantine, ...]:
    entries = raw.get("quarantine", [])
    if not isinstance(entries, list):
        raise GatejigiError(f"{CONFIG_NAME} 의 quarantine 은 [[quarantine]] 배열이어야 함")
    result = []
    for entry in entries:
        fields = entry if isinstance(entry, dict) else {}
        check, reason, day = (fields.get(k) for k in ("check", "reason", "date"))
        if isinstance(day, date):
            day = day.isoformat()
        if not all(isinstance(v, str) and v.strip() for v in (check, reason, day)):
            raise GatejigiError(f"{CONFIG_NAME} 의 quarantine 항목에는 check, reason, date 필요")
        try:
            date.fromisoformat(day)
        except ValueError as exc:
            raise GatejigiError(f"{CONFIG_NAME} 의 quarantine.date 형식 오류: {day}") from exc
        result.append(Quarantine(check, reason.strip(), day))
    return tuple(result)


def _retries(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 3:
        raise GatejigiError(f"{CONFIG_NAME} 의 {where} 는 0~3 의 정수여야 함")
    return value


def parse_config(text: str) -> Config:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise GatejigiError(f"{CONFIG_NAME} 을 읽을 수 없음: {exc}") from exc
    defaults = _defaults()
    profile = _profile(raw)
    project = _table(raw, "project")
    base = project.get("base", DEFAULT_BASE)
    if not isinstance(base, str) or not base:
        raise GatejigiError(f"{CONFIG_NAME} 의 project.base 는 문자열이어야 함")

    checks: dict[str, CheckDef] = {}
    for name, body in _table(raw, "checks").items():
        if name in (*BUILTIN_CHECKS, BEHAVIOR):
            raise GatejigiError(f"{CONFIG_NAME} 의 [checks.{name}] 는 예약된 이름")
        if not _CHECK_NAME.fullmatch(name):
            raise GatejigiError(f"{CONFIG_NAME} 의 검사 이름은 영문·숫자·-·_ 만 가능: {name!r}")
        if not isinstance(body, dict):
            raise GatejigiError(f"{CONFIG_NAME} 의 [checks.{name}] 형식이 잘못됨")
        fallback = defaults.get(name, {})
        argv_value = body.get("argv", fallback.get("argv"))
        timeout_value = body.get("timeout_sec", fallback.get("timeout_sec", DEFAULT_TIMEOUT_SEC))
        argv = _argv(argv_value, f"checks.{name}.argv")
        scanner = any(SARIF_PLACEHOLDER in arg for arg in argv)
        fail_on = body.get("fail_on", DEFAULT_FAIL_ON)
        if fail_on not in SEVERITIES:
            raise GatejigiError(
                f"{CONFIG_NAME} 의 checks.{name}.fail_on 은 {', '.join(SEVERITIES)} 중 하나"
            )
        if "fail_on" in body and not scanner:
            raise GatejigiError(
                f"{CONFIG_NAME} 의 fail_on 은 argv 에 {SARIF_PLACEHOLDER} 가 있는 검사에만 가능"
            )
        if scanner and name in (REGRESSION, *SECURITY_CHECKS):
            raise GatejigiError(
                f"{CONFIG_NAME} 의 [checks.{name}] 에는 {SARIF_PLACEHOLDER} 를 쓸 수 없음"
            )
        checks[name] = CheckDef(
            id=name,
            argv=argv,
            timeout_sec=_timeout(timeout_value, f"checks.{name}.timeout_sec"),
            # A scanner that is not installed leaves the verdict open, like the secret scan.
            security=name in SECURITY_CHECKS or scanner,
            fail_on=fail_on,
            retries=_retries(body.get("retries", 0), f"checks.{name}.retries"),
            build_argv=(
                _argv(body["build_argv"], f"checks.{name}.build_argv")
                if "build_argv" in body
                else ()
            ),
        )
        if name != REGRESSION and checks[name].build_argv:
            raise GatejigiError(f"{CONFIG_NAME} 의 build_argv 는 [checks.{REGRESSION}] 에만 가능")
    # Security checks exist whether or not the project mentions them.
    for name in SECURITY_CHECKS:
        if name not in checks:
            body = defaults[name]
            checks[name] = CheckDef(
                id=name,
                argv=tuple(body["argv"]),
                timeout_sec=int(body.get("timeout_sec", DEFAULT_TIMEOUT_SEC)),
                security=True,
            )

    risk = _table(raw, "risk")
    paths = _globs(risk.get("paths", []), "risk.paths")
    vet_paths, vet_allow = _vet(raw)
    return Config(
        base=base,
        checks=dict(sorted(checks.items())),
        risk_paths=tuple(paths),
        staged_secrets_argv=tuple(defaults["secrets"]["staged_argv"]),
        patterns=_patterns(raw, profile),
        quarantine=_quarantine(raw),
        criteria_paths=tuple(dict.fromkeys((*criteria_paths(), *profile["criteria"]))),
        dependencies=_dependencies(raw, profile),
        security=_security(raw, profile),
        db=_database(raw, profile, checks),
        guard=parse_guard(raw),
        vet_paths=vet_paths,
        vet_allow=vet_allow,
    )


def read_worktree_config(root: Path) -> tuple[Config, str] | None:
    path = root / CONFIG_NAME
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise GatejigiError(f"{CONFIG_NAME} 을 읽을 수 없음: UTF-8 이 아님") from exc
    return parse_config(text), text


def load_criteria(root: Path, base: str | None = None) -> Criteria:
    """Judging criteria come from the base revision so a change cannot lower its own bar."""
    current = read_worktree_config(root)
    base_name = base or (current[0].base if current else DEFAULT_BASE)
    base_rev = resolve_rev(root, base_name)
    base_text = show_file(root, base_rev, CONFIG_NAME) if base_rev else None

    acks: list[str] = []
    if base is None and base_rev and not is_remote_ref(root, base_name):
        # The base name itself comes from the working tree; only a remote branch is outside
        # the reach of the change being judged.
        acks.append(f"base {base_name} 가 원격 브랜치가 아님: 기준을 스스로 고를 수 있음")

    if base_text is not None:
        judged = parse_config(base_text)
        if current is None or current[1] != base_text:
            acks.append(f"판정 기준 파일 변경: 이전 기준으로 판정함 ({CONFIG_NAME})")
        if base is None and current is not None and current[0].base != judged.base:
            acks.append(f"project.base 변경: {judged.base} → {current[0].base}")
        return Criteria(judged, "base", base_rev, tuple(acks), False)
    if current is None:
        raise GatejigiError(f"{CONFIG_NAME} 없음: gatejigi setup 을 먼저 실행")
    if base_rev is None:
        acks.append(f"base {base_name} 를 찾을 수 없음: 현재 파일로 판정함")
        return Criteria(current[0], "worktree", None, tuple(acks), True)
    acks.append(f"기준 파일 첫 도입: 현재 파일로 판정함 ({CONFIG_NAME})")
    return Criteria(current[0], "worktree", base_rev, tuple(acks), False)

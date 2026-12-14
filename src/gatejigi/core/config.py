import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from gatejigi.core.git import is_remote_ref, resolve_rev, show_file
from gatejigi.errors import GatejigiError
from gatejigi.resources import data_root

CONFIG_NAME = "gatejigi.toml"
LOCK_NAME = "gatejigi.lock"
DEFAULT_BASE = "origin/main"
DEFAULT_TIMEOUT_SEC = 300
REQUIRED_SLOTS = ("static", "unit")
SECURITY_CHECKS = ("secrets",)
BUILTIN_CHECKS = ("conflicts",)
_CHECK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


@dataclass(frozen=True)
class CheckDef:
    id: str
    argv: tuple[str, ...]
    timeout_sec: int = DEFAULT_TIMEOUT_SEC
    security: bool = False

    @property
    def command_hash(self) -> str:
        payload = json.dumps([list(self.argv), self.timeout_sec], ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Config:
    base: str
    checks: dict[str, CheckDef]
    risk_paths: tuple[str, ...]
    staged_secrets_argv: tuple[str, ...]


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


def parse_config(text: str) -> Config:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise GatejigiError(f"{CONFIG_NAME} 을 읽을 수 없음: {exc}") from exc
    defaults = _defaults()
    project = _table(raw, "project")
    base = project.get("base", DEFAULT_BASE)
    if not isinstance(base, str) or not base:
        raise GatejigiError(f"{CONFIG_NAME} 의 project.base 는 문자열이어야 함")

    checks: dict[str, CheckDef] = {}
    for name, body in _table(raw, "checks").items():
        if name in BUILTIN_CHECKS:
            raise GatejigiError(f"{CONFIG_NAME} 의 [checks.{name}] 는 예약된 이름")
        if not _CHECK_NAME.fullmatch(name):
            raise GatejigiError(f"{CONFIG_NAME} 의 검사 이름은 영문·숫자·-·_ 만 가능: {name!r}")
        if not isinstance(body, dict):
            raise GatejigiError(f"{CONFIG_NAME} 의 [checks.{name}] 형식이 잘못됨")
        fallback = defaults.get(name, {})
        argv_value = body.get("argv", fallback.get("argv"))
        timeout_value = body.get("timeout_sec", fallback.get("timeout_sec", DEFAULT_TIMEOUT_SEC))
        checks[name] = CheckDef(
            id=name,
            argv=_argv(argv_value, f"checks.{name}.argv"),
            timeout_sec=_timeout(timeout_value, f"checks.{name}.timeout_sec"),
            security=name in SECURITY_CHECKS,
        )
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
    paths = risk.get("paths", [])
    if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
        raise GatejigiError(f"{CONFIG_NAME} 의 risk.paths 는 문자열 배열이어야 함")
    return Config(
        base=base,
        checks=dict(sorted(checks.items())),
        risk_paths=tuple(paths),
        staged_secrets_argv=tuple(defaults["secrets"]["staged_argv"]),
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

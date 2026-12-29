import shutil
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from gatejigi import __version__
from gatejigi.core.config import parse_config
from gatejigi.core.gate import THREAT_MODEL, threat_model_filled
from gatejigi.core.git import git
from gatejigi.hosts import HOSTS, detect_hosts
from gatejigi.security.skills_lock import LOCK_PATH, check_lock
from gatejigi.setup.apply import check
from gatejigi.setup.detect import custom_hooks_path, load_profiles
from gatejigi.setup.lock import LOCK_NAME, read_lock
from gatejigi.setup.permissions import read_permissions
from gatejigi.setup.plan import CONFIG_NAME, HOOK_STAGES

Level = Literal["ok", "warn", "error"]
ARCHITECTURE_DOC = "ARCHITECTURE.md"
FALLBACK_PROFILE = "generic"


@dataclass(frozen=True)
class Finding:
    level: Level
    check: str
    message: str


def _config(root: Path) -> tuple[list[Finding], dict]:
    path = root / CONFIG_NAME
    if not path.is_file():
        return [Finding("error", "config", f"{CONFIG_NAME} 없음: gatejigi setup 을 실행")], {}
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        return [Finding("error", "config", f"{CONFIG_NAME} 을 읽을 수 없음: {exc}")], {}
    section = config.get("gatejigi")
    pinned = section.get("version") if isinstance(section, dict) else None
    if not pinned:
        return [Finding("error", "config", f"{CONFIG_NAME} 에 [gatejigi].version 없음")], config
    findings = [Finding("ok", "config", f"{CONFIG_NAME} 읽힘")]
    if str(pinned) == __version__:
        findings.append(Finding("ok", "version", f"gatejigi {__version__}"))
    else:
        message = (
            f"프로젝트는 {pinned} 로 고정, 설치된 것은 {__version__}"
            " (프로젝트를 올리려면 gatejigi update)"
        )
        findings.append(Finding("warn", "version", message))
    return findings, config


def _managed_files(root: Path) -> Finding:
    lock = read_lock(root)
    if lock is None:
        return Finding("error", "managed-files", f"{LOCK_NAME} 없음: gatejigi setup 을 실행")
    drifted = check(root, lock)
    if drifted:
        return Finding("warn", "managed-files", "원본과 다름: " + ", ".join(drifted))
    return Finding("ok", "managed-files", f"{len(lock.files)}개 일치")


def _git_ignored(root: Path) -> list[Finding]:
    """Managed files that never reach a commit, so teammates and CI do not get them."""
    lock = read_lock(root)
    if lock is None or not (root / ".git").exists():
        return []
    ignored = git(root, "check-ignore", "--", LOCK_NAME, *lock.files, check=False).splitlines()
    if not ignored:
        return []
    hint = " (.gitignore 에서 예외로 지정)"
    message = "git 이 무시해 커밋되지 않음: " + ", ".join(ignored) + hint
    return [Finding("warn", "git-ignored", message)]


def _git_hooks(root: Path) -> Finding:
    git_entry = root / ".git"
    if not git_entry.exists():
        return Finding("warn", "git-hooks", "git 저장소 아님: 로컬 hook 없이 CI 만 적용")
    if not git_entry.is_dir():
        return Finding("warn", "git-hooks", "worktree 또는 submodule: hook 은 원 저장소에서 확인")
    hooks_dir = root / (custom_hooks_path(root) or ".git/hooks")
    missing = []
    for stage in HOOK_STAGES:
        hook = hooks_dir / stage
        text = hook.read_text(encoding="utf-8", errors="replace") if hook.is_file() else ""
        if f"gatejigi hook {stage}" not in text:
            missing.append(stage)
    if missing:
        where = hooks_dir.relative_to(root) if hooks_dir.is_relative_to(root) else hooks_dir
        message = f"{where} 에서 gatejigi hook 을 부르지 않음: " + ", ".join(missing)
        return Finding("warn", "git-hooks", message)
    return Finding("ok", "git-hooks", ", ".join(HOOK_STAGES))


def _hosts(which: Callable[[str], str | None]) -> Finding:
    found = detect_hosts(which)
    if not found:
        return Finding("warn", "hosts", "설치된 호스트 CLI 없음")
    labels = [name if HOSTS[name].verified else f"{name} (설치 경로 미확인)" for name in found]
    level: Level = "ok" if all(HOSTS[name].verified for name in found) else "warn"
    return Finding(level, "hosts", ", ".join(labels))


def _guard(root: Path, which: Callable[[str], str | None]) -> Finding:
    found = detect_hosts(which)
    supported = [name for name in found if HOSTS[name].guard]
    if not supported:
        message = "guard hook 을 쓰는 호스트 없음: 호스트의 승인 모드·sandbox 설정에 의존"
        return Finding("warn", "guard", message)
    missing = []
    for name in supported:
        codec = HOSTS[name].guard
        paths = [root / rel for rel in (codec.settings, *codec.also)]
        texts = [p.read_text("utf-8", "replace") for p in paths if p.is_file()]
        if not any(codec.registered(text) for text in texts) and codec.settings not in missing:
            missing.append(codec.settings)
    if missing:
        message = "guard hook 등록 안 됨: " + ", ".join(missing) + " (플러그인으로 쓰면 무시)"
        return Finding("warn", "guard", message)
    return Finding("ok", "guard", ", ".join(supported))


def _usage(root: Path, which: Callable[[str], str | None]) -> list[Finding]:
    """Whether token usage gets recorded. An older settings file has the guard hook alone."""
    found = []
    for name in detect_hosts(which):
        spec = HOSTS[name]
        if not (spec.usage and spec.guard):
            continue
        paths = [root / rel for rel in (spec.guard.settings, *spec.guard.also)]
        texts = [p.read_text("utf-8", "replace") for p in paths if p.is_file()]
        if any(spec.usage.registered(text) for text in texts):
            found.append(Finding("ok", "usage", name))
        else:
            message = (
                f"usage hook 등록 안 됨: {spec.guard.source} 의 항목을 "
                f"{spec.guard.settings} 에 추가"
                " (플러그인으로 쓰면 무시)"
            )
            found.append(Finding("warn", "usage", message))
    return found


def _permissions(
    root: Path, which: Callable[[str], str | None], home: Path | None
) -> list[Finding]:
    found = read_permissions(root, detect_hosts(which), home)
    if not found:
        return []
    skipping = [f"{item.host} ({', '.join(item.skipping)})" for item in found if item.skipping]
    if skipping:
        message = (
            "승인 생략 모드 켜짐: "
            + ", ".join(skipping)
            + " (guard hook 의 사용자 확인이 생략될 수 있음)"
        )
        findings = [Finding("warn", "approval", message)]
    else:
        names = ", ".join(item.host for item in found)
        findings = [Finding("ok", "approval", f"승인 생략 모드 아님: {names}")]
    missing = [f"{item.host} {len(item.missing)}개" for item in found if item.missing]
    if missing:
        hint = " (gatejigi setup --dry-run 이 목록을 출력)"
        message = "권장 deny 규칙 없음: " + ", ".join(missing) + hint
        findings.append(Finding("warn", "deny-rules", message))
    elif any(item.advised for item in found):
        findings.append(Finding("ok", "deny-rules", "권장 deny 규칙 적용됨"))
    return findings


def _tools(config: dict, which: Callable[[str], str | None]) -> Finding:
    profiles = load_profiles()
    gatejigi_section = config.get("gatejigi")
    name = gatejigi_section.get("profile") if isinstance(gatejigi_section, dict) else None
    profile = profiles.get(name) or profiles[FALLBACK_PROFILE]
    missing = [tool for tool in profile.tools if not which(tool)]
    if missing:
        message = "없음: " + ", ".join(missing) + " (설치 후 다시 실행)"
        return Finding("warn", "tools", message)
    return Finding("ok", "tools", ", ".join(profile.tools) or "필요한 도구 없음")


def _scanner(which: Callable[[str], str | None]) -> Finding:
    tool = parse_config("").checks["secrets"].argv[0]
    if which(tool):
        return Finding("ok", "scanner", tool)
    message = f"{tool} 없음: 비밀 스캔이 실행되지 않음 (설치 후 다시 실행, CI 에서는 실패)"
    return Finding("warn", "scanner", message)


def _architecture(root: Path, config: dict) -> Finding:
    section = config.get("architecture")
    doc = section.get("doc") if isinstance(section, dict) else None
    name = str(doc) if doc else ARCHITECTURE_DOC
    if (root / name).is_file():
        return Finding("ok", "architecture", name)
    return Finding("warn", "architecture", f"{name} 없음: 에이전트에게 구조 문서 초안을 요청할 것")


def _threat_model(root: Path) -> Finding:
    path = root / THREAT_MODEL
    hint = "risk: high 작업의 gate 가 실패함"
    if not path.is_file():
        return Finding("warn", "threat-model", f"{THREAT_MODEL} 없음: {hint}")
    try:
        filled = threat_model_filled(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        filled = False
    if not filled:
        return Finding("warn", "threat-model", f"{THREAT_MODEL} 가 빈 틀 그대로임: {hint}")
    return Finding("ok", "threat-model", THREAT_MODEL)


def _vendored_skills(root: Path) -> list[Finding]:
    problems = check_lock(root)
    if problems:
        return [Finding("warn", "skills-lock", "; ".join(problems[:3]))]
    if (root / LOCK_PATH).is_file():
        return [Finding("ok", "skills-lock", LOCK_PATH)]
    return []


def run_doctor(
    root: Path,
    *,
    which: Callable[[str], str | None] = shutil.which,
    home: Path | None = None,
) -> list[Finding]:
    findings, config = _config(root)
    findings.append(_managed_files(root))
    findings.extend(_git_ignored(root))
    findings.append(_git_hooks(root))
    findings.append(_hosts(which))
    findings.append(_guard(root, which))
    findings.extend(_usage(root, which))
    findings.extend(_permissions(root, which, home))
    findings.append(_tools(config, which))
    findings.append(_scanner(which))
    findings.append(_architecture(root, config))
    findings.append(_threat_model(root))
    findings.extend(_vendored_skills(root))
    return findings


def render_findings(findings: list[Finding]) -> str:
    return "\n".join(f"[{f.level}] {f.check}: {f.message}" for f in findings)

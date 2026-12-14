import shutil
import subprocess
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from gatejigi.errors import GatejigiError
from gatejigi.hosts import detect_hosts
from gatejigi.resources import data_root

DEFAULT_CI = "github-actions"
_OTHER_CI_MARKERS = (".gitlab-ci.yml", "Jenkinsfile", ".circleci", "azure-pipelines.yml")


@dataclass(frozen=True)
class Profile:
    name: str
    priority: int
    files_any: tuple[str, ...]
    dirs_any: tuple[str, ...]
    tools: tuple[str, ...]

    def matches(self, root: Path) -> bool:
        if self.files_any and not any((root / f).is_file() for f in self.files_any):
            return False
        if self.dirs_any and not any((root / d).is_dir() for d in self.dirs_any):
            return False
        return True


@dataclass(frozen=True)
class Detection:
    root: Path
    is_git: bool
    profile: str
    hosts: tuple[str, ...]
    ci: str | None
    hooks_dir: str | None = None  # where setup may install git hooks, relative to root
    hooks_note: str = ""  # why hooks_dir is None


def load_profiles() -> dict[str, Profile]:
    """Profiles are data: every templates/profiles/<name>/profile.toml."""
    profiles = {}
    for path in sorted((data_root() / "templates" / "profiles").glob("*/profile.toml")):
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        detect_rules = raw.get("detect", {})
        profiles[path.parent.name] = Profile(
            name=path.parent.name,
            priority=int(raw.get("priority", 0)),
            files_any=tuple(detect_rules.get("files_any", ())),
            dirs_any=tuple(detect_rules.get("dirs_any", ())),
            tools=tuple(raw.get("tools", {}).get("required", ())),
        )
    return profiles


def _detect_ci(root: Path) -> str | None:
    if (root / ".github").is_dir():
        return DEFAULT_CI
    if any((root / marker).exists() for marker in _OTHER_CI_MARKERS):
        return None
    return DEFAULT_CI


def custom_hooks_path(root: Path) -> str | None:
    """The value of core.hooksPath for this repository, if one is set."""
    try:
        done = subprocess.run(  # noqa: S603
            ["git", "-C", str(root), "config", "--get", "core.hooksPath"],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    value = done.stdout.strip()
    return value or None


def _detect_hooks(root: Path) -> tuple[str | None, str]:
    git_entry = root / ".git"
    if not git_entry.exists():
        return None, "git 저장소 아님"
    if not git_entry.is_dir():
        return None, "worktree 또는 submodule: hook 은 원 저장소에서 설치"
    custom = custom_hooks_path(root)
    if custom:
        return (
            None,
            f"core.hooksPath={custom} 사용 중: "
            "그 위치의 hook 에 'gatejigi hook <단계>' 를 직접 추가",
        )
    return ".git/hooks", ""


def detect(
    root: Path,
    *,
    profile: str | None = None,
    which: Callable[[str], str | None] = shutil.which,
) -> Detection:
    if not root.is_dir():
        raise GatejigiError(f"디렉터리가 아님: {root}")
    profiles = load_profiles()
    if profile is not None:
        if profile not in profiles:
            raise GatejigiError(f"알 수 없는 프로필: {profile}")
        chosen = profile
    else:
        matching = [p for p in profiles.values() if p.matches(root)]
        chosen = max(matching, key=lambda p: p.priority).name
    hooks_dir, hooks_note = _detect_hooks(root)
    return Detection(
        root=root,
        is_git=(root / ".git").exists(),
        profile=chosen,
        hosts=detect_hosts(which),
        ci=_detect_ci(root),
        hooks_dir=hooks_dir,
        hooks_note=hooks_note,
    )

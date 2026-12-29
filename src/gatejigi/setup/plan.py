from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from gatejigi import __version__
from gatejigi.hosts import HOSTS
from gatejigi.resources import data_root, iter_files
from gatejigi.setup.detect import Detection

Status = Literal["create", "unchanged", "conflict", "append", "skip"]

CONFIG_NAME = "gatejigi.toml"
IGNORE_FILE = ".gitignore"
IGNORE_LINE = ".gatejigi/"
THREAT_MODEL = "THREAT-MODEL.md"
THREAT_MODEL_SOURCE = "templates/defaults/THREAT-MODEL.md"
PR_TEMPLATE = ".github/pull_request_template.md"
PR_TEMPLATE_SOURCE = "templates/defaults/pull_request_template.md"
_PR_TEMPLATE_DIRS = (".github", ".", "docs")
VERSION_MARK = "{{gatejigi_version}}"
HOOK_STAGES = ("pre-commit", "pre-push")
UNSET_SOURCE = b"<owner>/<repo>"
_CI_DEST = {"github-actions": ".github/workflows/gatejigi.yml"}


@dataclass(frozen=True)
class Action:
    dest: str  # posix path relative to the project root
    status: Status
    content: bytes = b""
    source: str | None = None  # path relative to data_root()
    managed: bool = False  # recorded in gatejigi.lock
    mode: int = 0o644
    reason: str = ""


def render(source: str, *, profile: str = "", version: str = __version__) -> bytes:
    data = (data_root() / source).read_bytes()
    data = data.replace(VERSION_MARK.encode(), version.encode())
    return data.replace(b"{{profile}}", profile.encode())


def _file_action(
    root: Path, dest: str, content: bytes, source: str, *, managed: bool, mode: int = 0o644
) -> Action:
    target = root / dest
    if not target.exists():
        status, reason = "create", ""
    elif target.is_file() and target.read_bytes() == content:
        status, reason = "unchanged", ""
    else:
        status, reason = "conflict", "내용이 다른 파일이 이미 있음"
    return Action(dest, status, content, source, managed, mode, reason)


def _guard_action(root: Path, name: str, no_guard: bool) -> Action:
    """The host settings file that registers the guard hook. An existing file is left alone."""
    spec = HOSTS[name]
    if spec.guard is None:
        return Action(f"guard hook ({name})", "skip", reason=spec.guard_note)
    dest, source = spec.guard.settings, spec.guard.source
    if no_guard:
        return Action(dest, "skip", source=source, reason="--no-guard")
    target = root / dest
    content = (data_root() / source).read_bytes()
    if not target.exists():
        return Action(dest, "create", content, source)
    if target.is_file() and spec.guard.registered(target.read_text("utf-8", "replace")):
        return Action(dest, "unchanged", content, source)
    hint = f"기존 설정 있음: {source} 의 hook 항목을 직접 추가"
    return Action(dest, "conflict", content, source, reason=hint)


def _has_pr_template(root: Path) -> bool:
    """Whether the project has a PR template where the forge looks, in any letter case."""
    stem = Path(PR_TEMPLATE).stem
    for folder in _PR_TEMPLATE_DIRS:
        parent = root / folder
        if parent.is_dir() and any(p.stem.lower() == stem for p in parent.iterdir()):
            return True
    return False


def build_plan(
    det: Detection,
    *,
    hosts: Sequence[str],
    no_ci: bool = False,
    no_hooks: bool = False,
    no_guard: bool = False,
) -> tuple[Action, ...]:
    """Decide what setup would do. Reads the project, writes nothing."""
    root = det.root
    actions: list[Action] = []

    config_source = f"templates/profiles/{det.profile}/{CONFIG_NAME}"
    if (root / CONFIG_NAME).exists():
        actions.append(Action(CONFIG_NAME, "unchanged", source=config_source))
    else:
        actions.append(
            Action(CONFIG_NAME, "create", render(config_source, profile=det.profile), config_source)
        )

    # An empty frame for the project owner to fill in. An existing file is theirs.
    if (root / THREAT_MODEL).exists():
        actions.append(Action(THREAT_MODEL, "unchanged", source=THREAT_MODEL_SOURCE))
    else:
        frame = (data_root() / THREAT_MODEL_SOURCE).read_bytes()
        actions.append(Action(THREAT_MODEL, "create", frame, THREAT_MODEL_SOURCE))

    if not hosts:
        actions.append(Action("skills", "skip", reason="설치된 호스트 CLI 없음: --host 로 지정"))
    for name in hosts:
        for source, path in iter_files("skills"):
            dest = f"{HOSTS[name].skills_dir}/{source.removeprefix('skills/')}"
            actions.append(_file_action(root, dest, path.read_bytes(), source, managed=True))

    for stage in HOOK_STAGES:
        source = f"templates/githooks/{stage}"
        dest = f"{det.hooks_dir or '.git/hooks'}/{stage}"
        if no_hooks:
            actions.append(Action(dest, "skip", source=source, reason="--no-hooks"))
        elif det.hooks_dir is None:
            actions.append(Action(dest, "skip", source=source, reason=det.hooks_note))
        else:
            action = _file_action(
                root, dest, (data_root() / source).read_bytes(), source, managed=False, mode=0o755
            )
            if action.status == "conflict":
                hint = f"기존 hook 있음: 끝에 'gatejigi hook {stage}' 를 직접 추가"
                action = Action(dest, "conflict", action.content, source, False, 0o755, hint)
            actions.append(action)

    planned = set()
    for name in hosts:
        action = _guard_action(root, name, no_guard)
        if action.dest not in planned:  # hosts can share one settings file
            planned.add(action.dest)
            actions.append(action)

    ci_dest = _CI_DEST.get(det.ci or "", ".github/workflows/gatejigi.yml")
    if no_ci:
        actions.append(Action(ci_dest, "skip", reason="--no-ci"))
    elif det.ci not in _CI_DEST:
        actions.append(Action(ci_dest, "skip", reason="지원하는 CI 없음"))
    else:
        source = f"templates/ci/{det.ci}.yml"
        content = render(source, profile=det.profile)
        if UNSET_SOURCE in content:
            # A workflow that cannot install gatejigi would fail every run in the target project.
            reason = "gatejigi 설치 주소가 정해지지 않음: 저장소 공개 후 제공"
            actions.append(Action(ci_dest, "skip", source=source, reason=reason))
        else:
            actions.append(_file_action(root, ci_dest, content, source, managed=True))

    # A frame for the project to edit, like the threat model. Their own template is left alone.
    if no_ci:
        actions.append(Action(PR_TEMPLATE, "skip", reason="--no-ci"))
    elif det.ci not in _CI_DEST:
        actions.append(Action(PR_TEMPLATE, "skip", reason="지원하는 CI 없음"))
    elif _has_pr_template(root):
        actions.append(Action(PR_TEMPLATE, "unchanged", source=PR_TEMPLATE_SOURCE))
    else:
        frame = (data_root() / PR_TEMPLATE_SOURCE).read_bytes()
        actions.append(Action(PR_TEMPLATE, "create", frame, PR_TEMPLATE_SOURCE))

    ignore = root / IGNORE_FILE
    lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    if IGNORE_LINE in lines:
        actions.append(Action(IGNORE_FILE, "unchanged"))
    else:
        actions.append(Action(IGNORE_FILE, "append", f"{IGNORE_LINE}\n".encode()))

    return tuple(actions)


def has_changes(actions: Sequence[Action]) -> bool:
    return any(a.status in ("create", "append") for a in actions)


def render_plan(actions: Sequence[Action]) -> str:
    width = max(len(a.status) for a in actions)
    rows = []
    for a in actions:
        row = f"  {a.status:<{width}}  {a.dest}"
        rows.append(f"{row}  ({a.reason})" if a.reason else row)
    return "\n".join(rows)

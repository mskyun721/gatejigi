from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from gatejigi.hosts import HOSTS
from gatejigi.hosts.base import Permissions


@dataclass(frozen=True)
class HostPermissions:
    host: str
    skipping: tuple[str, ...]  # settings files that turn approval prompts off
    advised: bool  # the host has recommended deny rules
    missing: tuple[str, ...]  # recommended deny rules found in no settings file
    target: str  # project file the missing rules belong in
    snippet: str  # the missing rules in the form that file takes


def _settings(root: Path, home: Path, spec: Permissions) -> list[tuple[str, str]]:
    places = [(rel, root / rel) for rel in spec.project_files]
    places += [(f"~/{rel}", home / rel) for rel in spec.user_files]
    found = []
    for label, path in places:
        try:
            found.append((label, path.read_text("utf-8", "replace")))
        except OSError:
            continue
    return found


def read_permissions(
    root: Path, hosts: Sequence[str], home: Path | None = None
) -> tuple[HostPermissions, ...]:
    """Approval settings of each host that has any. Reads settings files, writes nothing."""
    home = home or Path.home()
    result = []
    for name in hosts:
        spec = HOSTS[name].permissions
        if spec is None:
            continue
        settings = _settings(root, home, spec)
        skipping = tuple(label for label, text in settings if spec.skips_approval(text))
        present: set[str] = set()
        for _, text in settings:
            present |= spec.denied(text)
        missing = tuple(rule for rule in spec.recommended if rule not in present)
        snippet = spec.snippet(missing) if missing else ""
        result.append(
            HostPermissions(
                name, skipping, bool(spec.recommended), missing, spec.project_files[0], snippet
            )
        )
    return tuple(result)


def render_suggestions(found: Sequence[HostPermissions]) -> str:
    blocks = []
    for item in found:
        if item.missing:
            head = f"권장 deny 규칙 ({item.host}): {item.target} 에 직접 추가"
            blocks.append(f"{head}\n{item.snippet}")
    return "\n".join(blocks)

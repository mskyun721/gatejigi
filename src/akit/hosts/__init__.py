import shutil
from collections.abc import Callable, Sequence

from akit.errors import AkitError
from akit.hosts import claude, codex, copilot, gemini
from akit.hosts.base import HostSpec

HOSTS: dict[str, HostSpec] = {
    module.SPEC.name: module.SPEC for module in (claude, codex, gemini, copilot)
}


def detect_hosts(which: Callable[[str], str | None] = shutil.which) -> tuple[str, ...]:
    return tuple(name for name, spec in HOSTS.items() if which(spec.executable))


def resolve_hosts(requested: Sequence[str], detected: Sequence[str]) -> tuple[str, ...]:
    if not requested:
        return tuple(detected)
    for name in requested:
        if name not in HOSTS:
            raise AkitError(f"알 수 없는 호스트: {name}")
    return tuple(name for name in HOSTS if name in requested)

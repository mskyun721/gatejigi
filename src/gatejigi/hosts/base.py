from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

GUARD_MARKER = "gatejigi hook guard"


@dataclass(frozen=True)
class GuardRequest:
    """What the host is about to do, in terms the guard rules understand."""

    kind: Literal["command", "read", "write", "other"]
    cwd: str = ""
    command: str = ""
    path: str = ""


@dataclass(frozen=True)
class GuardCodec:
    settings: str  # project file that registers the hook, posix path relative to the root
    also: tuple[str, ...]  # other project files where the user may have registered it
    source: str  # shipped file written there, relative to data_root()
    parse: Callable[[object], GuardRequest]
    render: Callable[[str, str], str]  # (decision, reason) -> text for the host
    registered: Callable[[str], bool]  # does this settings text call the guard?


@dataclass(frozen=True)
class HostSpec:
    name: str
    executable: str
    skills_dir: str  # project-scope skills location, posix path relative to the project root
    verified: bool  # True once the location was confirmed against the real CLI
    guard: GuardCodec | None = None
    guard_note: str = ""  # why there is no guard hook for this host

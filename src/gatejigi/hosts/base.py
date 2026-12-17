from collections.abc import Callable, Sequence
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
class Permissions:
    """Where the host keeps its approval settings and how to read them."""

    project_files: tuple[str, ...]  # posix paths relative to the project root
    user_files: tuple[str, ...]  # posix paths relative to the home directory
    skips_approval: Callable[[str], bool]  # does this settings text turn approval prompts off?
    recommended: tuple[str, ...] = ()  # deny rules the user is advised to add
    denied: Callable[[str], frozenset[str]] = lambda text: frozenset()
    snippet: Callable[[Sequence[str]], str] = "\n".join  # rules -> text to paste


@dataclass(frozen=True)
class HostSpec:
    name: str
    executable: str
    skills_dir: str  # project-scope skills location, posix path relative to the project root
    verified: bool  # True once the location was confirmed against the real CLI
    guard: GuardCodec | None = None
    guard_note: str = ""  # why there is no guard hook for this host
    permissions: Permissions | None = None

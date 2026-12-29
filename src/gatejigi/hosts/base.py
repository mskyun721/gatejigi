from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

GUARD_MARKER = "gatejigi hook guard"


@dataclass(frozen=True)
class GuardRequest:
    """What the host is about to do, in terms the guard rules understand."""

    kind: Literal["command", "read", "write", "other"]
    cwd: str = ""
    command: str = ""
    path: str = ""
    glob: str = ""  # file names a content search is narrowed to
    session: str = ""
    call: str = ""  # the host's id of this tool call, to look its answer up later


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
class EvalRequest:
    """One invocation of the host's own eval command."""

    root: Path  # the plugin under test
    out_dir: Path  # where the host writes its result and report
    tags: tuple[str, ...] = ()
    case: str = ""  # name glob
    runs: int | None = None
    model: str = ""
    max_cost_usd: float | None = None


@dataclass(frozen=True)
class EvalRun:
    graders: tuple[tuple[str, float, bool], ...]  # (name, weight, passed), as the host scored it
    error: str = ""
    trace: str = ""  # path of the run's trace file, empty when the host kept none


@dataclass(frozen=True)
class EvalCase:
    name: str
    directory: str  # posix path of the case folder relative to the plugin root
    runs: tuple[EvalRun, ...]


@dataclass(frozen=True)
class EvalReport:
    cases: tuple[EvalCase, ...]
    host_version: str = ""
    model: str = ""
    cost_usd: float = 0.0
    partial: str = ""  # why the host stopped early, empty for a complete run


@dataclass(frozen=True)
class EvalCodec:
    argv: Callable[[EvalRequest], list[str]]  # arguments after the executable
    result_name: str  # file under out_dir that holds the host's result
    parse: Callable[[object], EvalReport]
    workspace: Callable[[str], Path | None]  # trace path -> folder of files the run left
    discard: Callable[[str], None]  # trace path -> remove what the host kept for that run


@dataclass(frozen=True)
class Transcript:
    path: Path
    agent: str  # who answered: the main session or a subagent's name
    run: str  # tells the transcripts of one session apart, empty for the main one


@dataclass(frozen=True)
class UsageEvent:
    session: str
    cwd: str
    transcripts: tuple[Transcript, ...]
    answered: bool  # the model must have answered by now, so finding no usage is a problem


@dataclass(frozen=True)
class Response:
    """One answer of a model. A counter the host did not report is None, not 0."""

    id: str
    at: str
    model: str
    branch: str
    input: int | None
    output: int | None
    cache_read: int | None
    cache_write: int | None  # every cache write, the one-hour part included
    cache_write_1h: int | None


@dataclass(frozen=True)
class UsageCodec:
    parse: Callable[[object], UsageEvent | None]
    read: Callable[[Path], Iterable[Response]]
    # (session file, call ids) -> what became of each call: ran, refused by the person, or blocked
    answers: Callable[[Path, frozenset[str]], dict[str, str]]
    warn: Callable[[str], str]  # message -> text the host shows to the user
    registered: Callable[[str], bool]  # does this settings text call the usage hook?


@dataclass(frozen=True)
class HostSpec:
    name: str
    executable: str
    skills_dir: str  # project-scope skills location, posix path relative to the project root
    verified: bool  # True once the location was confirmed against the real CLI
    guard: GuardCodec | None = None
    guard_note: str = ""  # why there is no guard hook for this host
    permissions: Permissions | None = None
    evals: EvalCodec | None = None
    usage: UsageCodec | None = None

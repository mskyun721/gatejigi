import json

from gatejigi.errors import GatejigiError
from gatejigi.hosts.base import GUARD_MARKER, GuardCodec, GuardRequest, HostSpec

_PATH_KEYS = ("file_path", "path", "notebook_path")
_WRITE_KEYS = (
    "content",
    "new_string",
    "old_string",
    "edits",
    "new_source",
    "file_text",
    "old_str",
    "new_str",
)
_WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def parse_guard(payload: object) -> GuardRequest:
    """Read a pre-tool-use event. Tools are told apart by their input, not by their name."""
    if not isinstance(payload, dict):
        raise GatejigiError("hook 입력이 객체가 아님")
    cwd = payload.get("cwd")
    cwd = cwd if isinstance(cwd, str) else ""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return GuardRequest("other", cwd)
    if "command" in tool_input:
        command = tool_input["command"]
        if not isinstance(command, str):
            raise GatejigiError("hook 입력의 command 가 문자열이 아님")
        return GuardRequest("command", cwd, command=command)
    for key in _PATH_KEYS:
        value = tool_input.get(key)
        if isinstance(value, str) and value:
            writes = payload.get("tool_name") in _WRITE_TOOLS
            kind = "write" if writes or any(k in tool_input for k in _WRITE_KEYS) else "read"
            return GuardRequest(kind, cwd, path=value)
    return GuardRequest("other", cwd)


def render_guard(decision: str, reason: str) -> str:
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": reason,
            }
        },
        ensure_ascii=False,
    )


def guard_registered(text: str) -> bool:
    """True when the settings text has a pre-tool-use command hook that calls the guard."""
    try:
        entries = json.loads(text)["hooks"]["PreToolUse"]
        commands = [hook["command"] for entry in entries for hook in entry["hooks"]]
    except (ValueError, KeyError, TypeError):
        return False
    return any(isinstance(c, str) and GUARD_MARKER in c for c in commands)


GUARD = GuardCodec(
    settings=".claude/settings.json",
    also=(".claude/settings.local.json",),
    source="hooks/hooks.json",
    parse=parse_guard,
    render=render_guard,
    registered=guard_registered,
)

SPEC = HostSpec(
    name="claude",
    executable="claude",
    skills_dir=".claude/skills",
    verified=True,
    guard=GUARD,
)

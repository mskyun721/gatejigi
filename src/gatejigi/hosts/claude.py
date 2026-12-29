import json
from collections.abc import Sequence
from dataclasses import replace

from gatejigi.errors import GatejigiError
from gatejigi.hosts import claude_eval, claude_usage
from gatejigi.hosts.base import GUARD_MARKER, GuardCodec, GuardRequest, HostSpec, Permissions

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
    request = _parse_call(payload)
    session, call = (payload.get(k) for k in ("session_id", "tool_use_id"))
    return replace(
        request,
        session=session if isinstance(session, str) else "",
        call=call if isinstance(call, str) else "",
    )


def _parse_call(payload: object) -> GuardRequest:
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
    glob = tool_input.get("glob")
    if isinstance(glob, str) and glob:
        path = tool_input.get("path")
        return GuardRequest("read", cwd, path=path if isinstance(path, str) else "", glob=glob)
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

RECOMMENDED_DENY = (
    "Read(**/.env)",
    "Read(**/*.pem)",
    "Read(**/*.key)",
    "Edit(**/.env)",
    "Edit(**/*.pem)",
    "Edit(**/*.key)",
    "Edit(.claude/settings.json)",
    "Edit(.claude/settings.local.json)",
    "Edit(.claude/hooks/**)",
    "Edit(.git/hooks/**)",
    "Edit(~/.claude/plugins/**)",
)


def _permission_section(text: str) -> dict:
    try:
        section = json.loads(text)["permissions"]
    except (ValueError, KeyError, TypeError):
        return {}
    return section if isinstance(section, dict) else {}


def skips_approval(text: str) -> bool:
    return _permission_section(text).get("defaultMode") == "bypassPermissions"


def denied(text: str) -> frozenset[str]:
    rules = _permission_section(text).get("deny")
    if not isinstance(rules, list):
        return frozenset()
    return frozenset(rule for rule in rules if isinstance(rule, str))


def deny_snippet(rules: Sequence[str]) -> str:
    return json.dumps({"permissions": {"deny": list(rules)}}, indent=2)


PERMISSIONS = Permissions(
    project_files=(".claude/settings.json", ".claude/settings.local.json"),
    user_files=(".claude/settings.json",),
    skips_approval=skips_approval,
    recommended=RECOMMENDED_DENY,
    denied=denied,
    snippet=deny_snippet,
)

SPEC = HostSpec(
    name="claude",
    executable="claude",
    skills_dir=".claude/skills",
    verified=True,
    guard=GUARD,
    permissions=PERMISSIONS,
    evals=claude_eval.EVALS,
    usage=claude_usage.USAGE,
)

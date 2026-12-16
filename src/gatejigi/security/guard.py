"""Decide whether a tool call an agent is about to make needs to be refused or confirmed.

The rules are data (templates/defaults/guard.toml). This is a guard against mistakes: a
determined command can get around it, and the final enforcement is the git hook and CI.
"""

import os
import re
import shlex
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from gatejigi.core.config import CONFIG_NAME, criteria_paths
from gatejigi.core.gate import match_path
from gatejigi.errors import GatejigiError
from gatejigi.resources import data_root

Action = Literal["deny", "ask", "gate"]
MAX_DEPTH = 4
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_OPERATOR = re.compile(r"[();<>|&]+")
_HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
_SEPARATOR = re.compile(r"[;|&(]")
_GLOB = re.compile(r"[*?\[]")
MAX_COMMAND = 50_000
_BACKTICKS = re.compile(r"`([^`]*)`")
_LOCAL = (".", "/", "~")
_WORD_BREAK = re.compile(r"[\s'\"(),;=\[\]{}]+")


@dataclass(frozen=True)
class Finding:
    action: Action
    reason: str


@dataclass(frozen=True)
class Rule:
    id: str
    action: Action
    reason: str
    programs: frozenset[str] = frozenset()
    args: tuple[tuple[str, ...], ...] = ()
    tokens: tuple[re.Pattern[str], ...] = ()
    text: re.Pattern[str] | None = None
    unpinned: re.Pattern[str] | None = None


@dataclass(frozen=True)
class Rules:
    secret: tuple[str, ...]
    secret_except: tuple[str, ...]
    protected: tuple[str, ...]
    wrappers: frozenset[str]
    shells: frozenset[str]
    interpreters: frozenset[str]
    downloaders: frozenset[str]
    module_runners: frozenset[str]
    name_only: frozenset[str]
    readers: frozenset[str]
    pattern_first: frozenset[str]
    wrapper_skip: dict[str, int]
    wrapper_subcommands: dict[str, frozenset[str]]
    value_flags: dict[str, frozenset[str]]
    rules: tuple[Rule, ...]
    protected_dirs: tuple[Path, ...] = ()  # absolute directories, e.g. the real git hooks dir


def _regex(value: object, where: str) -> re.Pattern[str]:
    if not isinstance(value, str) or not value:
        raise GatejigiError(f"{where} 는 정규식 문자열이어야 함")
    try:
        return re.compile(value)
    except re.error as exc:
        raise GatejigiError(f"{where} 정규식 오류: {exc}") from exc


def _rule(raw: dict, where: str) -> Rule:
    action = raw.get("action")
    if action not in ("deny", "ask", "gate"):
        raise GatejigiError(f"{where}.action 은 deny, ask, gate 중 하나여야 함")
    return Rule(
        id=str(raw.get("id", where)),
        action=action,
        reason=str(raw.get("reason") or raw.get("id") or where),
        programs=frozenset(raw.get("program", ())),
        args=tuple(tuple(alt) for alt in raw.get("args", ())),
        tokens=tuple(_regex(t, f"{where}.tokens") for t in raw.get("tokens", ())),
        text=_regex(raw["text"], f"{where}.text") if "text" in raw else None,
        unpinned=_regex(raw["unpinned"], f"{where}.unpinned") if "unpinned" in raw else None,
    )


def _project_rules(root: Path | None) -> list[Rule]:
    """Patterns a project adds in its config. They can only add rules, never remove one."""
    path = root / CONFIG_NAME if root else None
    if path is None or not path.is_file():
        return []
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise GatejigiError(f"{CONFIG_NAME} 을 읽을 수 없음: {exc}") from exc
    section = raw.get("guard", {})
    if not isinstance(section, dict):
        raise GatejigiError(f"{CONFIG_NAME} 의 [guard] 형식이 잘못됨")
    rules = []
    for key, action in (("deny", "deny"), ("confirm", "ask")):
        patterns = section.get(key, [])
        if not isinstance(patterns, list):
            raise GatejigiError(f"{CONFIG_NAME} 의 guard.{key} 는 정규식 배열이어야 함")
        for index, pattern in enumerate(patterns):
            where = f"{CONFIG_NAME} 의 guard.{key}[{index}]"
            rules.append(
                Rule(f"project-{key}-{index}", action, "프로젝트 규칙", text=_regex(pattern, where))
            )
    return rules


def load_rules(root: Path | None = None) -> Rules:
    path = data_root() / "templates" / "defaults" / "guard.toml"
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    files, commands = raw["files"], raw["commands"]
    shells = frozenset(commands["shells"])
    return Rules(
        secret=tuple(p.lower() for p in files["secret"]),
        secret_except=tuple(p.lower() for p in files["secret_except"]),
        protected=tuple(p.lower() for p in (*files["protected"], *criteria_paths())),
        wrappers=frozenset(commands["wrappers"]),
        shells=shells,
        interpreters=shells | frozenset(commands["interpreters"]),
        downloaders=frozenset(commands["downloaders"]),
        module_runners=frozenset(commands["module_runners"]),
        name_only=frozenset(commands["name_only"]),
        readers=frozenset(commands["readers"]),
        pattern_first=frozenset(commands["pattern_first"]),
        wrapper_skip=dict(commands["wrapper_skip"]),
        wrapper_subcommands={k: frozenset(v) for k, v in commands["wrapper_subcommands"].items()},
        value_flags={k: frozenset(v) for k, v in commands["value_flags"].items()},
        rules=tuple(_rule(r, f"rule[{i}]") for i, r in enumerate(raw["rule"]))
        + tuple(_project_rules(root)),
    )


def _forms(raw: str, cwd: Path) -> list[Path]:
    """The path as written and, when it exists, where it really points."""
    path = Path(os.path.expanduser(raw))
    if not path.is_absolute():
        path = cwd / path
    lexical = Path(os.path.normpath(path))
    forms = [lexical]
    try:
        real = Path(os.path.realpath(lexical))
        if real != lexical and real.exists():
            forms.append(real)
    except OSError:
        pass
    return forms


def _is_secret(rules: Rules, path: Path) -> bool:
    name = path.name.lower()
    if any(match_path(p, name) for p in rules.secret_except):
        return False
    full = path.as_posix().lower().lstrip("/")
    for pattern in rules.secret:
        if "/" in pattern:
            if match_path(f"**/{pattern}", full):
                return True
        elif match_path(pattern, name):
            return True
    return False


def _is_protected(rules: Rules, root: Path, path: Path) -> bool:
    if any(path == d or d in path.parents for d in rules.protected_dirs):
        return True
    try:
        rel = path.relative_to(Path(os.path.realpath(root))).as_posix()
    except ValueError:
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            return False
    # The file system may ignore case, so the comparison does too.
    rel = rel.lower()
    return any(
        match_path(pattern, rel) or (pattern.endswith("/**") and rel == pattern[:-3])
        for pattern in rules.protected
    )


def classify_path(rules: Rules, root: Path, cwd: Path, raw: str) -> str | None:
    """'secret', 'protected' or None for a path an agent named."""
    raw = raw.replace("\x00", "")
    if not raw:
        return None
    forms = _forms(raw, cwd)
    if any(_is_secret(rules, form) for form in forms):
        return "secret"
    if any(_is_protected(rules, root, form) for form in forms):
        return "protected"
    return None


def check_path(rules: Rules, root: Path, cwd: Path, raw: str, *, write: bool) -> list[Finding]:
    kind = classify_path(rules, root, cwd, raw)
    if kind == "secret":
        return [Finding("deny", f"비밀 파일 접근: {Path(raw).name}")]
    if kind == "protected" and write:
        return [Finding("ask", f"판정 기준·hook 파일 수정: {Path(raw).name}")]
    return []


def _strip_heredocs(rules: Rules, command: str) -> str:
    """Drop here-document bodies, which are data, unless a shell is going to run them."""
    lines, out, index = command.split("\n"), [], 0
    while index < len(lines):
        line = lines[index]
        out.append(line)
        index += 1
        found = _HEREDOC.search(line)
        if not found:
            continue
        head = _strip_prefix(rules, _SEPARATOR.split(line[: found.start()])[-1].split())
        keep = bool(head) and os.path.basename(head[0]) in rules.shells
        while index < len(lines) and lines[index].strip() != found.group(2):
            if keep:
                out.append(lines[index])
            index += 1
        index += 1
    return "\n".join(out)


def _tokens(command: str) -> list[str]:
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        # Unbalanced quotes (an apostrophe in a here-document, say): fall back to a plain split
        # so that the command is still looked at instead of waved through.
        rough = _OPERATOR.sub(lambda m: f" {m.group(0)} ", command.replace("\n", " ; "))
        return [token.strip("'\"") for token in rough.split()]


def _segments(command: str) -> list[tuple[str, list[str]]]:
    """Split into simple commands, each with the operator that came before it."""
    out: list[tuple[str, list[str]]] = []
    op, current = "", []
    for token in _tokens(command):
        if _OPERATOR.fullmatch(token):
            if current:
                out.append((op, current))
            op, current = token, []
        else:
            current.append(token)
    if current:
        out.append((op, current))
    return out


def _drop_options(rules: Rules, wrapper: str, rest: list[str]) -> list[str]:
    values = rules.value_flags.get(wrapper, frozenset())
    while rest and (rest[0].startswith("-") or _ASSIGNMENT.match(rest[0])):
        flag, rest = rest[0], rest[1:]
        if flag in values:
            rest = rest[1:]
    return rest


def _strip_prefix(rules: Rules, tokens: list[str]) -> list[str]:
    """Drop variable assignments and wrappers such as 'sudo' in front of the real command."""
    rest = list(tokens)
    while rest:
        head = os.path.basename(rest[0])
        if _ASSIGNMENT.match(rest[0]):
            rest = rest[1:]
        elif head in rules.wrappers:
            rest = _drop_options(rules, head, rest[1:])[rules.wrapper_skip.get(head, 0) :]
        elif len(rest) > 1 and rest[1] in rules.wrapper_subcommands.get(head, ()):
            rest = _drop_options(rules, head, rest[2:])
        else:
            break
    if len(rest) > 2 and os.path.basename(rest[0]) in rules.module_runners and rest[1] == "-m":
        rest = rest[2:]
    return rest


def _positionals(rules: Rules, program: str, args: list[str]) -> list[str]:
    value_flags = rules.value_flags.get(program, frozenset())
    out, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in value_flags:
            skip = True
        elif not arg.startswith("-"):
            out.append(arg)
    return out


def _rule_matches(
    rule: Rule, program: str, args: list[str], positionals: list[str], text: str
) -> bool:
    if rule.programs and program not in rule.programs:
        return False
    rest = positionals
    if rule.args:
        matched = [alt for alt in rule.args if tuple(positionals[: len(alt)]) == alt]
        if not matched:
            return False
        rest = positionals[max(len(alt) for alt in matched) :]
    if any(not any(pattern.search(arg) for arg in args) for pattern in rule.tokens):
        return False
    if rule.text and not rule.text.search(text):
        return False
    if rule.unpinned:
        packages = [p for p in rest if not p.startswith(_LOCAL)]
        if not any(not rule.unpinned.search(p) for p in packages):
            return False
    return True


def _path_candidates(rules: Rules, program: str, args: list[str]) -> list[str]:
    """The arguments that may name a file. Search patterns, sentences and globs are not paths."""
    out: list[str] = []
    skip_pattern = program in rules.pattern_first
    for arg in args:
        if skip_pattern and not arg.startswith("-"):
            skip_pattern = False
            continue
        if program in rules.interpreters:
            # Inline code handed to an interpreter: look at each word for a secret file name.
            out += [word for word in _WORD_BREAK.split(arg) if word]
        elif not (_GLOB.search(arg) or any(ch.isspace() for ch in arg)):
            out.append(arg)
            if "=" in arg:
                out.append(arg.rsplit("=", 1)[1])
    return out


def _inline_script(rules: Rules, program: str, args: list[str]) -> str | None:
    """The command text a shell or eval is asked to run, if any."""
    if program == "eval":
        return " ".join(args)
    if program in rules.shells:
        for index, arg in enumerate(args[:-1]):
            if re.fullmatch(r"-[A-Za-z]*c", arg):
                return args[index + 1]
    return None


def _check(rules: Rules, root: Path, cwd: Path, command: str, depth: int) -> list[Finding]:
    if depth > MAX_DEPTH:
        return [Finding("ask", "명령이 너무 깊게 중첩됨")]
    command = _strip_heredocs(rules, command.replace("\\\n", " "))
    findings: list[Finding] = []
    for inner in _BACKTICKS.findall(command):
        findings += _check(rules, root, cwd, inner, depth + 1)
    parsed = []
    for op, raw_tokens in _segments(command):
        tokens = _strip_prefix(rules, raw_tokens)
        redirect = bool(op) and op[-1] in "<>" or op in (">&", "<&", "&>", "&>>")
        program = os.path.basename(tokens[0]) if tokens and not redirect else ""
        if not redirect:
            parsed.append((op, program))
        args = raw_tokens if redirect else tokens[1:]

        kinds = {
            classify_path(rules, root, cwd, candidate)
            for candidate in _path_candidates(rules, program, args)
        }
        if redirect or program in (".", "source"):
            kinds |= {classify_path(rules, root, cwd, t) for t in raw_tokens[:1]}
        if "secret" in kinds and (redirect or program not in rules.name_only):
            findings.append(Finding("deny", "비밀 파일 접근"))
        if "protected" in kinds and (
            (redirect and ">" in op) or (program and program not in rules.readers)
        ):
            findings.append(Finding("ask", "판정 기준·hook 파일 수정"))

        for arg in [*raw_tokens] if redirect else args:
            if "$(" in arg:
                findings += _check(rules, root, cwd, arg, depth + 1)
        if not program:
            continue

        script = _inline_script(rules, program, args)
        if script is not None:
            downloads = "|".join(re.escape(name) for name in sorted(rules.downloaders))
            if re.search(rf"(\$\(|`)\s*({downloads})\b", script):
                findings.append(Finding("deny", "내려받은 스크립트를 바로 실행"))
            findings += _check(rules, root, cwd, script, depth + 1)

        positionals = _positionals(rules, program, args)
        for rule in rules.rules:
            if _rule_matches(rule, program, args, positionals, " ".join(tokens)):
                findings.append(Finding(rule.action, rule.reason))

    for (_, program), (next_op, next_program) in zip(parsed, parsed[1:], strict=False):
        piped = next_op.startswith("|") and not next_op.startswith("||")
        if program in rules.downloaders and piped and next_program in rules.interpreters:
            findings.append(Finding("deny", "내려받은 스크립트를 바로 실행"))
        runs = program in rules.interpreters or program in (".", "source")
        if runs and next_op == "<(" and next_program in rules.downloaders:
            findings.append(Finding("deny", "내려받은 스크립트를 바로 실행"))
    return findings


def check_command(rules: Rules, root: Path, cwd: Path, command: str) -> list[Finding]:
    if len(command) > MAX_COMMAND:
        return [Finding("ask", "명령이 너무 길어 판별하지 못함")]
    seen, out = set(), []
    for finding in _check(rules, root, cwd, command, 0):
        if finding not in seen:
            seen.add(finding)
            out.append(finding)
    return out

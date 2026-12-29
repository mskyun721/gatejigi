"""Decide whether a tool call an agent is about to make needs to be refused or confirmed.

The rules are data (templates/defaults/guard.toml). This is a guard against mistakes: a
determined command can get around it, and the final enforcement is the git hook and CI.
"""

import os
import re
import shlex
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from gatejigi.core.config import (
    CONFIG_NAME,
    DEFAULT_BASE,
    GuardRule,
    criteria_paths,
    parse_guard,
)
from gatejigi.core.gate import match_path
from gatejigi.core.git import resolve_rev, show_file
from gatejigi.errors import GatejigiError
from gatejigi.resources import data_root

Action = Literal["deny", "ask", "gate", "observe"]
MAX_DEPTH = 4
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_OPERATOR = re.compile(r"[();<>|&]+")
_HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
_SEPARATOR = re.compile(r"[;|&(]")
_GLOB = re.compile(r"[*?\[]")
MAX_COMMAND = 50_000
MAX_ALTERNATIVES = 200
_BRACES = re.compile(r"\{([^{}]*)\}")
_WILDCARD = re.compile(r"\*+|\?|\[[^\]]*\]")
_BACKTICKS = re.compile(r"`([^`]*)`")
_LOCAL = (".", "/", "~")
# An address on this machine. The port ends at a slash, so user:password@host does not pass.
_LOCAL_URL = re.compile(
    r"(?:https?://)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])(?::(?:\d+|\$\{?\w+\}?))?(?:[/?#].*)?",
    re.IGNORECASE,
)
_WORD_BREAK = re.compile(r"[\s'\"(),;=\[\]{}]+")


@dataclass(frozen=True)
class Finding:
    action: Action
    reason: str
    rule: str = field(default="", compare=False)  # id the decision is counted under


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
    outside: bool = False  # only when an address other than this machine is named


@dataclass(frozen=True)
class PathRule:
    """A project rule on file paths: deny refuses any access, ask confirms a write, observe
    records any access."""

    id: str
    action: Literal["deny", "ask", "observe"]
    reason: str
    pattern: str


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
    paths: tuple[PathRule, ...] = ()  # project rules, matched against project-relative paths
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
        outside=raw.get("outside", False) is True,
    )


def _parsed(text: str) -> dict:
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise GatejigiError(f"{CONFIG_NAME} 을 읽을 수 없음: {exc}") from exc
    return raw


def _project_rules(root: Path | None) -> list[GuardRule]:
    """Rules the project adds, from its working copy and from its base revision.

    A rule can only add a restriction, so one that the working copy adds applies at once, and
    one that the working copy drops keeps applying until the base drops it too.
    """
    path = root / CONFIG_NAME if root else None
    if root is None or path is None or not path.is_file():
        return []
    try:
        raw = _parsed(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise GatejigiError(f"{CONFIG_NAME} 을 읽을 수 없음: {exc}") from exc
    rules = list(parse_guard(raw))
    project = raw.get("project", {})
    base_name = project.get("base", DEFAULT_BASE) if isinstance(project, dict) else DEFAULT_BASE
    try:
        base_rev = resolve_rev(root, base_name) if isinstance(base_name, str) else None
        base_text = show_file(root, base_rev, CONFIG_NAME) if base_rev else None
    except GatejigiError:
        base_text = None  # not a repository: the working copy is all there is
    if base_text:
        try:
            merged = parse_guard(_parsed(base_text))
        except GatejigiError:
            merged = ()  # a base that no longer parses cannot be fixed from here
        for rule in merged:
            if rule not in rules:
                rules.append(rule)
    return rules


def _split(project: list[GuardRule]) -> tuple[list[Rule], list[PathRule]]:
    commands, paths = [], []
    for rule in project:
        reason = rule.reason if rule.id.startswith("project-") else f"{rule.id}: {rule.reason}"
        if rule.target == "command":
            commands.append(Rule(rule.id, rule.action, reason, text=re.compile(rule.pattern)))
        else:
            paths.append(PathRule(rule.id, rule.action, reason, rule.pattern.lower()))
    return commands, paths


def load_rules(root: Path | None = None) -> Rules:
    path = data_root() / "templates" / "defaults" / "guard.toml"
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    files, commands = raw["files"], raw["commands"]
    shells = frozenset(commands["shells"])
    project_commands, project_paths = _split(_project_rules(root))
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
        + tuple(project_commands),
        paths=tuple(project_paths),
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


def is_secret(rules: Rules, path: Path) -> bool:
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


def _relative(root: Path, path: Path) -> str | None:
    """Project-relative path in lower case: the file system may ignore case."""
    try:
        rel = path.relative_to(Path(os.path.realpath(root))).as_posix()
    except ValueError:
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            return None
    return rel.lower()


def _glob_names(glob: str) -> list[str]:
    """The last part of a glob, once for each {a,b} alternative."""
    names = [glob.lower()]
    while any(_BRACES.search(name) for name in names):
        if len(names) > MAX_ALTERNATIVES:
            break
        expanded = []
        for name in names:
            found = _BRACES.search(name)
            parts = found.group(1).split(",") if found else [""]
            head, tail = (name[: found.start()], name[found.end() :]) if found else (name, "")
            expanded += [head + part + tail for part in parts]
        names = expanded
    return [name.rsplit("/", 1)[-1] for name in names]


def _names_secret(rules: Rules, glob: str) -> bool:
    """Whether a glob is aimed at secret files. One that only sweeps them up (*, *.*) is not."""
    if glob.startswith("!"):
        return False
    for name in _glob_names(glob):
        bare = _WILDCARD.sub("", name)
        if any(match_path(p, form) for p in rules.secret_except for form in (name, bare)):
            continue
        samples = {bare, _WILDCARD.sub("x", name)}
        if any(sample and is_secret(rules, Path(sample)) for sample in samples):
            return True
        plain = (p for p in rules.secret if "/" not in p and not _GLOB.search(p))
        if name[:1] not in ("", "*", "?", "[") and any(match_path(name, p) for p in plain):
            return True
    return False


def _secret(reason: str) -> Finding:
    return Finding("deny", reason, "secret-file")


def _download() -> Finding:
    return Finding("deny", "내려받은 스크립트를 바로 실행", "download-and-run")


def check_glob(rules: Rules, glob: str) -> list[Finding]:
    """A content search narrowed to these file names."""
    return [_secret(f"비밀 파일 접근: {glob}")] if _names_secret(rules, glob) else []


def _is_protected(rules: Rules, root: Path, cwd: Path, path: Path) -> bool:
    if any(path == d or d in path.parents for d in rules.protected_dirs):
        return True
    # A project may sit below the repository top: its own folder counts as a top too.
    tops = [root, cwd]
    tops += [d for d in path.parents if d != root and (d / CONFIG_NAME).is_file()]
    for top in tops:
        rel = _relative(top, path)
        if rel is not None and any(
            match_path(pattern, rel) or (pattern.endswith("/**") and rel == pattern[:-3])
            for pattern in rules.protected
        ):
            return True
    return False


def _project_path(rules: Rules, root: Path, forms: list[Path], action: str) -> PathRule | None:
    for form in forms:
        rel = _relative(root, form)
        if rel is None:
            continue
        for rule in rules.paths:
            if rule.action == action and match_path(rule.pattern, rel):
                return rule
    return None


def _classify(rules: Rules, root: Path, cwd: Path, raw: str) -> tuple[str | None, PathRule | None]:
    """(kind, rule). The rule is None when a default list matched, not a project rule."""
    raw = raw.replace("\x00", "")
    if not raw:
        return None, None
    forms = _forms(raw, cwd)
    if any(is_secret(rules, form) for form in forms):
        return "secret", None
    denied = _project_path(rules, root, forms, "deny")
    if denied:
        return "secret", denied
    if any(_is_protected(rules, root, cwd, form) for form in forms):
        return "protected", None
    asked = _project_path(rules, root, forms, "ask")
    if asked:
        return "protected", asked
    return None, None


def classify_path(rules: Rules, root: Path, cwd: Path, raw: str) -> str | None:
    """'secret', 'protected' or None for a path an agent named."""
    return _classify(rules, root, cwd, raw)[0]


def _observed(rules: Rules, root: Path, cwd: Path, raw: str) -> list[Finding]:
    """Rules on trial that this path matches. They are recorded and stop nothing."""
    rels = (
        {_relative(root, form) for form in _forms(raw.replace("\x00", ""), cwd)} if raw else set()
    )
    return [
        Finding("observe", rule.reason, rule.id)
        for rule in rules.paths
        if rule.action == "observe" and any(rel and match_path(rule.pattern, rel) for rel in rels)
    ]


def _refusal(rule: PathRule | None, reason: str) -> Finding:
    return Finding("deny", rule.reason, rule.id) if rule else _secret(reason)


def _question(rule: PathRule | None, reason: str) -> Finding:
    return Finding("ask", rule.reason if rule else reason, rule.id if rule else "protected-file")


def check_path(rules: Rules, root: Path, cwd: Path, raw: str, *, write: bool) -> list[Finding]:
    kind, rule = _classify(rules, root, cwd, raw)
    findings = _observed(rules, root, cwd, raw)
    if kind == "secret":
        findings.append(_refusal(rule, f"비밀 파일 접근: {Path(raw).name}"))
    elif kind == "protected" and write:
        findings.append(_question(rule, f"판정 기준·hook 파일 수정: {Path(raw).name}"))
    return findings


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


def _only_local(rules: Rules, program: str, args: list[str]) -> bool:
    """Whether every address in the command is on this machine. In doubt, it is not."""
    value_flags = rules.value_flags.get(program, frozenset())
    found, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in value_flags or (
            re.fullmatch(r"-[A-Za-z]{2,}", arg) and f"-{arg[-1]}" in value_flags
        ):
            skip = True
        elif not arg.startswith("-"):
            found.append(arg)
        elif "=" in arg and "://" in arg:
            found.append(arg.split("=", 1)[1])
    return bool(found) and all(_LOCAL_URL.fullmatch(arg) for arg in found)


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


def _glob_candidates(rules: Rules, program: str, args: list[str]) -> list[str]:
    """The arguments that pick files by wildcard. Patterns, sentences and exclusions do not."""
    out: list[str] = []
    skip_pattern, excluded = program in rules.pattern_first, False
    for arg in args:
        if arg.startswith("--exclude"):
            excluded = "=" not in arg
        elif excluded:
            excluded = False
        elif skip_pattern and not arg.startswith("-"):
            skip_pattern = False
        elif _GLOB.search(arg) and not any(ch.isspace() for ch in arg):
            out.append(arg.rsplit("=", 1)[1] if arg.startswith("-") and "=" in arg else arg)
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
        return [Finding("ask", "명령이 너무 깊게 중첩됨", "unreadable-command")]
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

        named = _path_candidates(rules, program, args)
        if redirect or program in (".", "source"):
            named = [*named, *raw_tokens[:1]]
        found = {_classify(rules, root, cwd, candidate) for candidate in named}
        if redirect or program not in rules.name_only:
            refused = {_refusal(rule, "비밀 파일 접근") for k, rule in found if k == "secret"}
            findings += sorted(refused, key=lambda f: f.reason)
            for candidate in named:
                findings += _observed(rules, root, cwd, candidate)
            if any(_names_secret(rules, g) for g in _glob_candidates(rules, program, args)):
                findings.append(_secret("비밀 파일 접근"))
        if (redirect and ">" in op) or (program and program not in rules.readers):
            asked = {
                _question(rule, "판정 기준·hook 파일 수정") for k, rule in found if k == "protected"
            }
            findings += sorted(asked, key=lambda f: f.reason)

        for arg in [*raw_tokens] if redirect else args:
            if "$(" in arg:
                findings += _check(rules, root, cwd, arg, depth + 1)
        if not program:
            continue

        script = _inline_script(rules, program, args)
        if script is not None:
            downloads = "|".join(re.escape(name) for name in sorted(rules.downloaders))
            if re.search(rf"(\$\(|`)\s*({downloads})\b", script):
                findings.append(_download())
            findings += _check(rules, root, cwd, script, depth + 1)

        positionals = _positionals(rules, program, args)
        for rule in rules.rules:
            if _rule_matches(rule, program, args, positionals, " ".join(tokens)):
                if rule.outside and _only_local(rules, program, args):
                    continue
                findings.append(Finding(rule.action, rule.reason, rule.id))

    for (_, program), (next_op, next_program) in zip(parsed, parsed[1:], strict=False):
        piped = next_op.startswith("|") and not next_op.startswith("||")
        if program in rules.downloaders and piped and next_program in rules.interpreters:
            findings.append(_download())
        runs = program in rules.interpreters or program in (".", "source")
        if runs and next_op == "<(" and next_program in rules.downloaders:
            findings.append(_download())
    return findings


def check_command(rules: Rules, root: Path, cwd: Path, command: str) -> list[Finding]:
    if len(command) > MAX_COMMAND:
        return [Finding("ask", "명령이 너무 길어 판별하지 못함", "unreadable-command")]
    seen, out = set(), []
    for finding in _check(rules, root, cwd, command, 0):
        if finding not in seen:
            seen.add(finding)
            out.append(finding)
    return out

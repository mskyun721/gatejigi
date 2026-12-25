"""Read a scanner's SARIF 2.1.0 result into findings with a fingerprint that survives line moves."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from gatejigi.core.evidence import Finding

MAX_BYTES = 64 * 1024 * 1024
_LEVELS = {"error": "high", "warning": "medium", "note": "low", "none": "low"}
_NOT_FINDINGS = ("pass", "notApplicable", "informational")


@dataclass(frozen=True)
class Scan:
    findings: tuple[Finding, ...]
    suppressed: int
    succeeded: bool  # False when the tool itself reports that a run did not complete


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _score(value: object) -> str | None:
    """The GitHub convention: a 0-10 score in properties.security-severity."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        score = float(value)
    except ValueError:
        return None
    if score >= 9:
        return "critical"
    if score >= 7:
        return "high"
    return "medium" if score >= 4 else "low"


def _severity(result: dict, rule: dict) -> str:
    for source in (result, rule):
        scored = _score(_dict(source.get("properties")).get("security-severity"))
        if scored:
            return scored
    level = result.get("level") or _dict(rule.get("defaultConfiguration")).get("level")
    return _LEVELS.get(level, "medium") if isinstance(level, str) else "medium"


def _with_base(artifact: dict, run: dict) -> str | None:
    """The location's uri, joined to the base directories the run declares for it.

    An undeclared base (commonly %SRCROOT%) or a circular one is taken as the repository root.
    """
    uri = artifact.get("uri")
    if not isinstance(uri, str) or not uri:
        return None
    declared = _dict(run.get("originalUriBaseIds"))
    base_id, visited = artifact.get("uriBaseId"), set()
    while isinstance(base_id, str) and base_id not in visited:
        if urlparse(uri).scheme or uri.startswith("/"):
            break
        visited.add(base_id)
        base = _dict(declared.get(base_id))
        prefix = base.get("uri")
        if isinstance(prefix, str) and prefix:
            uri = f"{prefix.rstrip('/')}/{uri}"
        base_id = base.get("uriBaseId")
    return uri


def _relative(uri: str, bases: tuple[Path, ...]) -> str:
    """The path as the repository names it, whether the tool wrote it absolute or relative."""
    parsed = urlparse(uri)
    text = unquote(parsed.path if parsed.scheme == "file" else uri)
    path = Path(text)
    if path.is_absolute():
        resolved = Path(str(path.resolve()))
        for base in bases:
            if resolved.is_relative_to(base):
                return resolved.relative_to(base).as_posix()
        return path.as_posix()
    return Path(text).as_posix().removeprefix("./")


def _line_text(root: Path, path: str, line: int | None) -> str | None:
    if line is None or line < 1:
        return None
    target = (root / path).resolve()
    if not target.is_relative_to(root.resolve()) or not target.is_file():
        return None
    try:
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    return " ".join(lines[line - 1].split()) if line <= len(lines) else None


def _rules(run: dict) -> tuple[dict[str, dict], list[dict]]:
    tool = _dict(run.get("tool"))
    listed = [_dict(r) for r in _list(_dict(tool.get("driver")).get("rules"))]
    by_id = {r["id"]: r for r in listed if isinstance(r.get("id"), str)}
    for extension in _list(tool.get("extensions")):
        for rule in _list(_dict(extension).get("rules")):
            if isinstance(_dict(rule).get("id"), str):
                by_id.setdefault(rule["id"], rule)
    return by_id, listed


def _rule_of(result: dict, by_id: dict[str, dict], listed: list[dict]) -> tuple[str, dict]:
    rule_id = result.get("ruleId") or _dict(result.get("rule")).get("id")
    index = result.get("ruleIndex", _dict(result.get("rule")).get("index"))
    if not isinstance(rule_id, str) and isinstance(index, int) and 0 <= index < len(listed):
        rule_id = listed[index].get("id")
    if not isinstance(rule_id, str) or not rule_id:
        return "unknown", {}
    return rule_id, by_id.get(rule_id, {})


def parse_sarif(text: str, root: Path, tree_dir: Path | None = None) -> Scan:
    """Findings of every run in the file. Raises ValueError when it is not SARIF 2.1.0."""
    data = json.loads(text)
    if not isinstance(data, dict) or not str(data.get("version", "")).startswith("2.1"):
        raise ValueError("not SARIF 2.1.0")
    if not isinstance(data.get("runs"), list):
        raise ValueError("no runs")
    bases = tuple(Path(str(p.resolve())) for p in (tree_dir, root) if p is not None)
    findings: list[Finding] = []
    seen: dict[tuple[str, str, str], int] = {}
    suppressed, succeeded = 0, True
    for run in data["runs"]:
        run = _dict(run)
        if any(_dict(i).get("executionSuccessful") is False for i in _list(run.get("invocations"))):
            succeeded = False
        by_id, listed = _rules(run)
        for result in _list(run.get("results")):
            result = _dict(result)
            if result.get("kind") in _NOT_FINDINGS:
                continue
            if _list(result.get("suppressions")):
                suppressed += 1
                continue
            rule_id, rule = _rule_of(result, by_id, listed)
            locations = _list(result.get("locations"))
            physical = _dict(_dict(locations[0]).get("physicalLocation")) if locations else {}
            uri = _with_base(_dict(physical.get("artifactLocation")), run)
            path = _relative(uri, bases) if uri else ""
            start = _dict(physical.get("region")).get("startLine")
            line = start if isinstance(start, int) and not isinstance(start, bool) else None
            # The line's own text, so the finding keeps its identity when lines above it move.
            content = _line_text(root, path, line) if path else None
            if content is None:
                message = _dict(result.get("message")).get("text")
                content = " ".join(message.split()) if isinstance(message, str) else ""
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            key = (rule_id, path, digest)
            seen[key] = seen.get(key, 0) + 1
            payload = "\0".join((*key, str(seen[key])))
            fingerprint = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]
            findings.append(Finding(rule_id, path, line, _severity(result, rule), fingerprint))
    return Scan(tuple(findings), suppressed, succeeded)

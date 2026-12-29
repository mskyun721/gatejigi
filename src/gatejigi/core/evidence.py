import json
from dataclasses import dataclass, field
from pathlib import Path

from gatejigi.core.git import STATE_DIR
from gatejigi.core.history import append_history
from gatejigi.core.paths import safe_dest
from gatejigi.errors import GatejigiError

SCHEMA = 2
READABLE = (1, 2)  # 1 has no findings; nothing else differs
STATUSES = ("passed", "failed", "flaky", "not_run", "blocked")
RUNS_NAME = "runs.jsonl"


@dataclass(frozen=True)
class Finding:
    """One scanner finding. No message is kept: a scanner may quote what it found."""

    rule: str
    path: str
    line: int | None
    severity: str
    fingerprint: str
    state: str = "new"  # new | known (in the base baseline) | accepted (added by this change)


@dataclass(frozen=True)
class CheckResult:
    id: str
    status: str
    command_hash: str
    duration_ms: int
    summary: dict[str, int] = field(default_factory=dict)
    log: str | None = None
    note: str = ""
    # Scanner findings the base baseline does not hold. Known ones are only counted in summary.
    findings: tuple[Finding, ...] = ()


@dataclass(frozen=True)
class Evidence:
    tree: str
    gatejigi_version: str
    results: dict[str, CheckResult]


def evidence_path(root: Path, tree: str) -> Path:
    return safe_dest(root, f"{STATE_DIR}/evidence/{tree}.json")


def write_evidence(root: Path, evidence: Evidence) -> Path:
    for result in evidence.results.values():
        if result.status not in STATUSES:
            raise GatejigiError(f"알 수 없는 검사 상태: {result.status}")
    data = {
        "schema": SCHEMA,
        "tree": evidence.tree,
        "gatejigi_version": evidence.gatejigi_version,
        "checks": {
            name: {
                "status": r.status,
                "command_hash": r.command_hash,
                "duration_ms": r.duration_ms,
                "summary": r.summary,
                "log": r.log,
                "note": r.note,
                "findings": [
                    {
                        "rule": f.rule,
                        "path": f.path,
                        "line": f.line,
                        "severity": f.severity,
                        "fingerprint": f.fingerprint,
                        "state": f.state,
                    }
                    for f in r.findings
                    if f.state != "known"
                ],
            }
            for name, r in sorted(evidence.results.items())
        },
    }
    path = evidence_path(root, evidence.tree)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def read_evidence(root: Path, tree: str) -> Evidence | None:
    path = evidence_path(root, tree)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw["schema"] not in READABLE or raw["tree"] != tree:
            raise ValueError("schema or tree mismatch")
        results = {
            str(name): CheckResult(
                id=str(name),
                status=str(body["status"]),
                command_hash=str(body["command_hash"]),
                duration_ms=int(body["duration_ms"]),
                summary={str(k): int(v) for k, v in body.get("summary", {}).items()},
                log=body.get("log"),
                note=str(body.get("note", "")),
                findings=tuple(
                    Finding(
                        rule=str(f["rule"]),
                        path=str(f["path"]),
                        line=int(f["line"]) if f.get("line") is not None else None,
                        severity=str(f["severity"]),
                        fingerprint=str(f["fingerprint"]),
                        state=str(f["state"]),
                    )
                    for f in body.get("findings", [])
                ),
            )
            for name, body in raw["checks"].items()
        }
        if any(r.status not in STATUSES for r in results.values()):
            raise ValueError("unknown status")
        return Evidence(tree=tree, gatejigi_version=str(raw["gatejigi_version"]), results=results)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise GatejigiError(
            f"증거 파일을 읽을 수 없음: {path.name} (gatejigi verify 재실행)"
        ) from exc


def _append(root: Path, line: dict) -> None:
    append_history(root, RUNS_NAME, json.dumps(line, ensure_ascii=False) + "\n")


def append_run(
    root: Path, evidence: Evidence, work_key: str | None, at: str, partial: bool = False
) -> None:
    """One line per verify run; the source for the report's figures."""
    rules: dict[str, int] = {}
    for result in evidence.results.values():
        for finding in result.findings:
            if finding.state == "new":
                rules[finding.rule] = rules.get(finding.rule, 0) + 1
    _append(
        root,
        {
            "at": at,
            "work": work_key,
            "tree": evidence.tree,
            "partial": partial,
            "checks": {name: r.status for name, r in sorted(evidence.results.items())},
            "rules": dict(sorted(rules.items())),
        },
    )


def append_gate(root: Path, verdict: str, signals: int, work_key: str | None, at: str) -> None:
    """One line per gate run."""
    _append(root, {"at": at, "work": work_key, "gate": verdict, "signals": signals})

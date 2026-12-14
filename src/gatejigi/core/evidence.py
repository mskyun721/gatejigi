import json
from dataclasses import dataclass, field
from pathlib import Path

from gatejigi.core.git import STATE_DIR
from gatejigi.core.paths import safe_dest
from gatejigi.errors import GatejigiError

SCHEMA = 1
STATUSES = ("passed", "failed", "flaky", "not_run", "blocked")
RUNS_NAME = "runs.jsonl"


@dataclass(frozen=True)
class CheckResult:
    id: str
    status: str
    command_hash: str
    duration_ms: int
    summary: dict[str, int] = field(default_factory=dict)
    log: str | None = None
    note: str = ""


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
        if raw["schema"] != SCHEMA or raw["tree"] != tree:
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


def append_run(root: Path, evidence: Evidence, work_key: str | None, at: str) -> None:
    """One line per verify run; the source for usage metrics."""
    path = safe_dest(root, f"{STATE_DIR}/{RUNS_NAME}")
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {
        "at": at,
        "work": work_key,
        "tree": evidence.tree,
        "checks": {name: r.status for name, r in sorted(evidence.results.items())},
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")

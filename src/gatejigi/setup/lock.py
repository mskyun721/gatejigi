import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from gatejigi.core.config import LOCK_NAME
from gatejigi.errors import GatejigiError
from gatejigi.setup.paths import safe_dest


@dataclass(frozen=True)
class LockEntry:
    sha256: str
    source: str


@dataclass
class Lock:
    gatejigi_version: str
    files: dict[str, LockEntry] = field(default_factory=dict)
    gitignore_lines: list[str] = field(default_factory=list)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_lock(root: Path) -> Lock | None:
    path = safe_dest(root, LOCK_NAME)
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return Lock(
            gatejigi_version=str(raw["gatejigi_version"]),
            files={
                str(dest): LockEntry(str(entry["sha256"]), str(entry["source"]))
                for dest, entry in raw["files"].items()
            },
            gitignore_lines=[str(line) for line in raw.get("gitignore_lines", [])],
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise GatejigiError(f"{LOCK_NAME} 을 읽을 수 없음: {type(exc).__name__}") from exc


def _serialize(lock: Lock) -> str:
    data = {
        "gatejigi_version": lock.gatejigi_version,
        "files": {
            dest: {"sha256": entry.sha256, "source": entry.source}
            for dest, entry in sorted(lock.files.items())
        },
        "gitignore_lines": lock.gitignore_lines,
    }
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def write_lock(root: Path, lock: Lock) -> None:
    path = safe_dest(root, LOCK_NAME)
    text = _serialize(lock)
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    path.write_text(text, encoding="utf-8")

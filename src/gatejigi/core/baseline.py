"""The baseline file: scanner findings that were there before, so only new ones block."""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from gatejigi.core.git import show_file
from gatejigi.errors import GatejigiError

BASELINE_NAME = "gatejigi.baseline.json"
SCHEMA = 1


@dataclass(frozen=True)
class Baseline:
    """known comes from the base revision. accepted is what the change itself adds on top."""

    known: dict[str, frozenset[str]] = field(default_factory=dict)
    accepted: dict[str, frozenset[str]] = field(default_factory=dict)
    first: bool = False  # no baseline on the base yet: the working tree file is the baseline

    def state(self, check: str, fingerprint: str) -> str:
        if fingerprint in self.known.get(check, ()):
            return "known"
        return "accepted" if fingerprint in self.accepted.get(check, ()) else "new"

    def digest(self, check: str) -> str:
        """What the evidence of one check depends on. An expired entry changes it."""
        parts = [sorted(self.known.get(check, ())), sorted(self.accepted.get(check, ()))]
        return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()


def _entries(text: str) -> dict[str, list[dict]]:
    try:
        raw = json.loads(text)
        if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
            raise ValueError("schema")
        checks = raw["checks"]
        if not isinstance(checks, dict):
            raise ValueError("checks")
        result: dict[str, list[dict]] = {}
        for name, entries in checks.items():
            if not isinstance(entries, list):
                raise ValueError("entries")
            for entry in entries:
                if not isinstance(entry, dict) or not isinstance(entry.get("fingerprint"), str):
                    raise ValueError("entry")
                if "expires" in entry:
                    date.fromisoformat(entry["expires"])
            result[str(name)] = entries
        return result
    except (ValueError, KeyError, TypeError) as exc:
        raise GatejigiError(f"{BASELINE_NAME} 을 읽을 수 없음: 형식 오류") from exc


def parse_baseline(text: str, today: date) -> dict[str, frozenset[str]]:
    """Fingerprints per check. An entry past its expires date no longer counts."""
    return {
        name: frozenset(
            e["fingerprint"]
            for e in entries
            if "expires" not in e or date.fromisoformat(e["expires"]) >= today
        )
        for name, entries in _entries(text).items()
    }


def _worktree_text(root: Path) -> str | None:
    path = root / BASELINE_NAME
    if not path.is_file() or path.is_symlink():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise GatejigiError(f"{BASELINE_NAME} 을 읽을 수 없음") from exc


def load_baseline(root: Path, base_rev: str | None, today: date | None = None) -> Baseline:
    """The baseline is read from the base, so a change cannot wave its own findings through."""
    today = today or date.today()
    base_text = show_file(root, base_rev, BASELINE_NAME) if base_rev else None
    current_text = _worktree_text(root)
    current = parse_baseline(current_text, today) if current_text is not None else {}
    if base_text is None:
        return Baseline(known=current, first=current_text is not None)
    known = parse_baseline(base_text, today)
    accepted = {
        name: fingerprints - known.get(name, frozenset())
        for name, fingerprints in current.items()
        if fingerprints - known.get(name, frozenset())
    }
    return Baseline(known=known, accepted=accepted)


def write_baseline(root: Path, findings: dict[str, list[dict]]) -> int:
    """Replace the entries of the given checks, keeping reason and expires of entries that stay."""
    text = _worktree_text(root)
    existing = _entries(text) if text is not None else {}
    for name, items in findings.items():
        kept = {e["fingerprint"]: e for e in existing.get(name, [])}
        merged = {}
        for item in items:
            extra = {
                k: v
                for k, v in kept.get(item["fingerprint"], {}).items()
                if k in ("reason", "expires")
            }
            merged[item["fingerprint"]] = {**item, **extra}
        existing[name] = sorted(
            merged.values(), key=lambda e: (e.get("path", ""), e.get("rule", ""), e["fingerprint"])
        )
    data = {"schema": SCHEMA, "checks": dict(sorted(existing.items()))}
    path = root / BASELINE_NAME
    if path.is_symlink():
        raise GatejigiError(f"{BASELINE_NAME} 이 심볼릭 링크임")
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return sum(len(items) for items in findings.values())

import re
from dataclasses import dataclass

from gatejigi.errors import GatejigiError

WORK_TYPES = ("fix", "feat", "refactor", "chore")
WORK_FIELDS = ("type", "risk", "risk_reason", "base", "escaped_from")
RISK_LEVELS = ("low", "high")
_BRANCH = re.compile(r"^(?P<type>[a-z]+)/(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)$")


@dataclass(frozen=True)
class WorkDoc:
    type: str
    risk: str
    risk_reason: str
    base: str
    escaped_from: str = ""  # the work whose checks let this defect through
    threats: int = 0  # misuse cases listed in the threat model section


def work_key(branch: str | None) -> tuple[str, str] | None:
    """A branch named <type>/<name> points at docs/work/<type>/<name>/WORK.md."""
    match = _BRANCH.match(branch or "")
    if not match or match["type"] not in WORK_TYPES:
        return None
    return match["type"], match["name"]


def workdoc_path(key: tuple[str, str]) -> str:
    return f"docs/work/{key[0]}/{key[1]}/WORK.md"


def _front_matter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise GatejigiError("WORK.md 에 front-matter 없음")
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        key, sep, value = body.partition(":")
        if not sep:
            raise GatejigiError(f"WORK.md front-matter 형식 오류: {line.strip()}")
        fields[key.strip()] = value.strip().strip("\"'")
    raise GatejigiError("WORK.md front-matter 가 닫히지 않음")


_THREAT_HEADING = re.compile(r"^##[ \t]+(?:위협 모델|threat model)[ \t]*$", re.I)
_LIST_ITEM = re.compile(r"^(?:[-*+]|\d+[.)])[ \t]+\S")


def _count_threats(text: str) -> int:
    """Top-level list items under the threat model heading, up to the next heading."""
    count, inside = 0, False
    for line in text.splitlines():
        if line.startswith("## ") or line.startswith("# "):
            inside = _THREAT_HEADING.match(line) is not None
        elif inside and _LIST_ITEM.match(line):
            count += 1
    return count


def parse_workdoc(text: str) -> WorkDoc:
    fields = _front_matter(text)
    extra = sorted(set(fields) - set(WORK_FIELDS))
    if extra:
        raise GatejigiError(f"WORK.md front-matter 에 허용되지 않는 필드: {', '.join(extra)}")
    if fields.get("type") not in WORK_TYPES:
        raise GatejigiError(f"WORK.md 의 type 은 {', '.join(WORK_TYPES)} 중 하나")
    risk = fields.get("risk", "")
    if risk not in RISK_LEVELS:
        raise GatejigiError("WORK.md 의 risk 는 low 또는 high")
    reason = fields.get("risk_reason", "")
    if risk == "high" and not reason:
        raise GatejigiError("WORK.md 의 risk: high 에는 risk_reason 필요")
    escaped = fields.get("escaped_from", "")
    if escaped and (fields["type"] != "fix" or work_key(escaped) is None):
        raise GatejigiError("WORK.md 의 escaped_from 은 fix 에서만, <유형>/<이름> 형식으로 지정")
    return WorkDoc(
        type=fields["type"],
        risk=risk,
        risk_reason=reason,
        base=fields.get("base", ""),
        escaped_from=escaped,
        threats=_count_threats(text),
    )

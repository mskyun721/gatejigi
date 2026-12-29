"""The built-in packages check: newly declared packages must exist in their public registry.

A name an agent made up either does not exist or was registered recently by someone who expected
it to be made up. Only the package name is sent, and only when the project turned the check on.
"""

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from http.client import HTTPException
from pathlib import Path
from urllib.parse import quote

from gatejigi.core.config import PACKAGES, Criteria, Dependencies
from gatejigi.core.evidence import CheckResult
from gatejigi.core.git import read_text
from gatejigi.core.packages import Package, declared_packages, package_data, pick, readable
from gatejigi.core.paths import match_path, matching

PACKAGES_HASH = "builtin:packages:1"
RECENT = timedelta(days=30)
MAX_SHOWN = 5
_TIMEOUT_SEC = 15
_MAX_BYTES = 64 * 1024 * 1024

Fetch = Callable[[str], bytes | None]  # None: the registry says there is no such package


class Unreachable(Exception):
    pass


def fetch(url: str) -> bytes | None:
    request = urllib.request.Request(url, headers={"User-Agent": "gatejigi"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT_SEC) as response:  # noqa: S310
            body = response.read(_MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            return None
        raise Unreachable(f"HTTP {exc.code}") from exc
    except (OSError, HTTPException) as exc:
        reason = getattr(exc, "reason", None) or exc
        raise Unreachable(type(reason).__name__) from exc
    if len(body) > _MAX_BYTES:
        raise Unreachable("응답이 너무 큼")
    return body


def _url(address: str, package: Package) -> str:
    group, _, artifact = package.name.rpartition(":")
    path = f"{group.replace('.', '/')}/{artifact}" if group else artifact
    lookup = package_data()["registries"][package.registry]["lookup"]
    name = quote(package.name, safe="@")
    return address.rstrip("/") + lookup.format(name=name, path=quote(path))


def _first_published(package: Package, body: bytes) -> datetime | None:
    """When the package first appeared, for a registry that says."""
    where = package_data()["registries"][package.registry].get("created")
    if not where:
        return None
    try:
        return min(datetime.fromisoformat(str(value)) for value in pick(json.loads(body), where))
    except (ValueError, TypeError):
        return None


def new_packages(
    root: Path, since: str, tree: str, paths: list[str], deps: Dependencies
) -> tuple[list[Package], list[str]]:
    """(packages declared now but not at since, files that cannot be parsed)."""
    added: set[Package] = set()
    broken = []
    for path in matching(deps.manifests, paths):
        text = read_text(root, tree, path) if readable(path) else None
        if text is None:
            continue
        try:
            now = declared_packages(path, text)
        except ValueError:
            broken.append(path)
            continue
        try:
            before = declared_packages(path, read_text(root, since, path) or "")
        except ValueError:
            before = set()
        added |= now - before
    private = deps.private
    return sorted(p for p in added if not any(match_path(g, p.name) for g in private)), broken


def _brief(items: list[str]) -> str:
    more = f" 외 {len(items) - MAX_SHOWN}개" if len(items) > MAX_SHOWN else ""
    return ", ".join(items[:MAX_SHOWN]) + more


def run_packages(
    root: Path,
    criteria: Criteria,
    since: str,
    tree: str,
    paths: list[str],
    *,
    get: Fetch | None = None,
    now: datetime | None = None,
) -> CheckResult:
    started = time.monotonic()
    get, now = get or fetch, now or datetime.now(UTC)
    deps = criteria.config.dependencies
    packages, broken = new_packages(root, since, tree, paths, deps)
    missing, unreachable, recent = [], [], []
    for package in packages:
        reason = ""
        for address in deps.registries[package.registry]:
            try:
                body = get(_url(address, package))
            except Unreachable as exc:
                reason = str(exc)
                continue
            if body is not None:
                created = _first_published(package, body)
                if created and now - created < RECENT:
                    recent.append(f"{package.name} ({created.date()})")
                break
        else:
            # One silent registry is enough to leave the question open.
            target = unreachable if reason else missing
            target.append(f"{package.name} ({reason})" if reason else package.name)

    if missing or broken:
        status = "failed"
        parts = [f"레지스트리에 없는 패키지: {_brief(missing)}"] if missing else []
        parts += [f"읽을 수 없는 의존성 파일: {_brief(broken)}"] if broken else []
        note = "; ".join(parts)
    elif unreachable:
        status, note = "blocked", f"레지스트리에 조회하지 못함: {_brief(unreachable)}"
    else:
        status = "passed"
        note = f"최근 처음 공개된 패키지: {_brief(recent)}" if recent else ""
    summary = {"packages": len(packages), "missing": len(missing), "review": len(recent)}
    duration_ms = int((time.monotonic() - started) * 1000)
    return CheckResult(PACKAGES, status, PACKAGES_HASH, duration_ms, summary, None, note)

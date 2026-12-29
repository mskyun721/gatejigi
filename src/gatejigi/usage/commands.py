import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from gatejigi.agent.prices import load_prices
from gatejigi.core.git import git
from gatejigi.errors import GatejigiError
from gatejigi.hosts import HOSTS
from gatejigi.usage import guard_log
from gatejigi.usage.log import append, collect, load, repository
from gatejigi.usage.report import build_report, load_runs
from gatejigi.usage.summary import GROUPS, total_by

DEFAULT_DAYS = 7
GROUP_NAMES = tuple(GROUPS)


def cmd_usage_hook(args: argparse.Namespace) -> int:
    """Record the session's usage. A failure is shown and never stops the host."""
    spec = HOSTS.get(args.host or "")
    if spec is None or spec.usage is None:
        raise GatejigiError("usage hook 을 지원하는 호스트를 --host 로 지정")
    try:
        event = spec.usage.parse(json.loads(sys.stdin.read()))
        root = repository(event) if event else None
        if event and root:
            append(root, collect(event, spec.usage.read))
            guard_log.settle(root, event, spec.usage)
    except Exception as exc:
        text = f"gatejigi usage: 사용량을 기록하지 못함 ({type(exc).__name__}: {exc})"
        print(spec.usage.warn(text.encode("utf-8", "replace").decode("utf-8")))
    return 0


def parse_since(value: str | None) -> datetime:
    """Start of the given local day. Without one, a week back."""
    if value is None:
        today = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        return today - timedelta(days=DEFAULT_DAYS)
    try:
        return datetime.strptime(value, "%Y-%m-%d").astimezone()
    except ValueError as exc:
        raise GatejigiError(f"--since 는 YYYY-MM-DD 형식: {value}") from exc


def _root(args: argparse.Namespace) -> Path:
    return Path(git(Path(args.root), "rev-parse", "--show-toplevel"))


def _table(rows: list[tuple[str, ...]]) -> str:
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return "\n".join(
        "  ".join(
            cell.ljust(width) if i == 0 else cell.rjust(width)
            for i, (cell, width) in enumerate(zip(row, widths, strict=True))
        ).rstrip()
        for row in rows
    )


def _broken(count: int) -> None:
    if count:
        print(f"경고: 읽을 수 없는 기록 {count}줄을 건너뜀", file=sys.stderr)


def cmd_usage(args: argparse.Namespace) -> int:
    since = parse_since(args.since)
    rows, broken = load(_root(args))
    _broken(broken)
    rows = [row for row in rows if row.at >= since]
    print(f"{since:%Y-%m-%d} 부터, {args.by} 별")
    if not rows:
        print("기록 없음 (usage hook 등록 여부: gatejigi doctor)")
        return 0
    totals = total_by(rows, args.by, load_prices())
    table = [(args.by, "responses", "input", "output", "cache-read", "cache-write", "min", "usd")]
    for name, total in totals.items():
        counts = [total.tokens.get(k, 0) for k in ("input", "output", "cache_read", "cache_write")]
        priced = total.responses > total.unpriced
        cost = f"{total.cost:.2f}" + ("+" if total.unpriced else "") if priced else "?"
        cells = [f"{n:,}" if total.responses else "?" for n in counts]
        table.append((name, f"{total.responses:,}", *cells, f"{total.seconds / 60:,.0f}", cost))
    print(_table(table))
    unread = sum(total.unread for total in totals.values())
    unpriced = sum(total.unpriced for total in totals.values())
    if unread:
        print(f"사용량을 읽지 못한 실행 {unread}건은 합계에 없음")
    if unpriced:
        print(f"비용에서 빠진 응답 {unpriced}건: 단가를 모르는 모델이거나 토큰 수가 없음")
    print("usd: 공개 API 단가로 환산한 추정값이며 구독 청구액이 아님")
    print("min: 첫 응답부터 마지막 응답까지의 시간. 사람을 기다린 시간 포함")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    since = parse_since(args.since)
    root = _root(args)
    runs, broken_runs = load_runs(root)
    rows, broken_rows = load(root)
    decisions, broken_guard = guard_log.load(root)
    _broken(broken_runs + broken_rows + broken_guard)
    print(f"{since:%Y-%m-%d} 부터")
    print("\n".join(build_report(root, runs, rows, since, load_prices())))
    rules = guard_log.rule_lines([d for d in decisions if d.at >= since])
    print("\n".join(["guard 규칙별 걸린 횟수:", *rules]) if rules else "guard 규칙별: 기록 없음")
    print("표본이 적은 수치로 모델이나 스킬의 우열을 정하지 않음")
    return 0

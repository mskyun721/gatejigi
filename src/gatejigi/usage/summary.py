"""Totals over the usage log."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from gatejigi.agent.prices import request_cost
from gatejigi.usage.log import Row

GROUPS: dict[str, Callable[[Row], str]] = {
    "work": lambda row: row.work or f"({row.branch or '브랜치 없음'})",
    "model": lambda row: row.model or "(모름)",
    "agent": lambda row: row.agent or "(모름)",
}


@dataclass
class Total:
    responses: int = 0
    unread: int = 0  # transcripts whose usage could not be read
    tokens: dict[str, int] = field(default_factory=dict)
    cost: float = 0.0
    unpriced: int = 0  # answers left out of cost
    spans: dict[tuple[str, str], tuple[datetime, datetime]] = field(default_factory=dict)

    @property
    def seconds(self) -> float:
        """First to last answer of each transcript, added up. Includes waiting for a person."""
        return sum((end - start).total_seconds() for start, end in self.spans.values())

    @property
    def all_tokens(self) -> int:
        return sum(self.tokens.get(k, 0) for k in ("input", "output", "cache_read", "cache_write"))


def row_cost(row: Row, prices: dict[str, dict]) -> float | None:
    if row.cost_usd is not None:
        return row.cost_usd
    price = prices.get(row.model)
    counts = [row.tokens[k] for k in ("input", "output", "cache_read", "cache_write")]
    if price is None or None in counts:
        return None
    fresh, output, read, write = counts
    hour = min(row.tokens["cache_write_1h"] or 0, write)
    return request_cost(
        price,
        {
            "input_tokens": fresh,
            "output_tokens": output,
            "cache_read_input_tokens": read,
            "cache_creation_input_tokens": write - hour,
            "cache_creation_1h_input_tokens": hour,
        },
    )


def total_by(rows: list[Row], by: str, prices: dict[str, dict]) -> dict[str, Total]:
    totals: dict[str, Total] = {}
    for row in rows:
        total = totals.setdefault(GROUPS[by](row), Total())
        if row.note:
            total.unread += 1
            continue
        total.responses += 1
        for name, count in row.tokens.items():
            total.tokens[name] = total.tokens.get(name, 0) + (count or 0)
        cost = row_cost(row, prices)
        if cost is None:
            total.unpriced += 1
        else:
            total.cost += cost
        key = (row.session, row.run)
        start, end = total.spans.get(key, (row.at, row.at))
        total.spans[key] = (min(start, row.at), max(end, row.at))
    return dict(sorted(totals.items(), key=lambda item: (-item[1].cost, item[0])))

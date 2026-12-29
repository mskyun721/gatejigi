"""What a request to a model costs, estimated from the price list shipped with gatejigi."""

import tomllib

from gatejigi.resources import data_root

# Usage counter -> its price in the list.
_KINDS = {
    "input_tokens": "input",
    "cache_creation_input_tokens": "cache_write",
    "cache_creation_1h_input_tokens": "cache_write_1h",
    "cache_read_input_tokens": "cache_read",
    "output_tokens": "output",
}


def load_prices() -> dict[str, dict]:
    path = data_root() / "templates" / "defaults" / "prices.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))["models"]


def request_cost(price: dict, usage: dict[str, int]) -> float:
    """Dollars for one request. The long-prompt price depends on that request alone."""
    prompt = sum(count for key, count in usage.items() if key != "output_tokens")
    long = price.get("long")
    if long and prompt > long["above"]:
        price = long
    price = {"cache_write_1h": 2 * price["input"], **price}
    return sum(usage.get(key, 0) * price[kind] for key, kind in _KINDS.items()) / 1_000_000

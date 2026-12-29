"""Which packages a dependency declaration names. Reads text only; nothing is resolved or run.

File formats and registries are data: templates/defaults/packages.toml.
"""

import json
import re
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from gatejigi.core.paths import match_path
from gatejigi.resources import data_root

_SAFE_NAME = re.compile(r"[\w.~@/:-]+")


@dataclass(frozen=True, order=True)
class Package:
    registry: str
    name: str


@lru_cache(maxsize=1)
def package_data() -> dict:
    path = data_root() / "templates" / "defaults" / "packages.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def pick(value: object, path: list[str]) -> Iterator[object]:
    """Every value at path; '*' stands for all entries of a table or list."""
    if not path:
        yield value
        return
    head, rest = path[0], path[1:]
    if head == "*":
        entries = value.values() if isinstance(value, dict) else value
        for entry in entries if isinstance(value, dict | list) else ():
            yield from pick(entry, rest)
    elif isinstance(value, dict) and head in value:
        yield from pick(value[head], rest)


def _structured(raw: object, rule: dict) -> Iterator[str]:
    local = {key for path in rule.get("local", []) for t in pick(raw, path) for key in t}
    for path in rule.get("values", []):
        for value in pick(raw, path):
            found = re.search(rule["name"], value) if isinstance(value, str) else None
            if found and found["name"] not in local:
                yield found["name"]
    for path in rule.get("joined", []):
        for value in pick(raw, path):
            fields = rule["joined_fields"]
            if isinstance(value, dict) and all(isinstance(value.get(f), str) for f in fields):
                yield ":".join(value[f] for f in fields)
    for path in rule.get("tables", []):
        for table in pick(raw, path):
            for name, value in table.items() if isinstance(table, dict) else ():
                if isinstance(value, dict):
                    if set(rule.get("local_fields", [])) & set(value):
                        continue
                elif "alias" in rule and (alias := re.search(rule["alias"], str(value))):
                    name = alias["name"]
                elif "local_value" in rule and re.search(rule["local_value"], str(value)):
                    continue
                if name not in local:
                    yield name


def _rule(path: str) -> dict | None:
    name = path.rsplit("/", 1)[-1]
    for rule in package_data()["manifests"]:
        if any(match_path(pattern, name) for pattern in rule["files"]):
            return rule
    return None


def readable(path: str) -> bool:
    return _rule(path) is not None


def declared_packages(path: str, text: str) -> set[Package]:
    """Packages from public registries that path declares. ValueError when it cannot be parsed."""
    rule = _rule(path)
    if rule is None:
        return set()
    if rule["format"] == "text":
        names = (found["name"] for found in re.finditer(rule["name"], text))
    else:
        names = _structured((tomllib if rule["format"] == "toml" else json).loads(text), rule)
    registry = rule["registry"]
    normalize = package_data()["registries"][registry].get("normalize", False)
    return {
        Package(registry, re.sub(r"[-_.]+", "-", name).lower() if normalize else name)
        for name in names
        if name not in rule.get("ignore", []) and _SAFE_NAME.fullmatch(name)
    }

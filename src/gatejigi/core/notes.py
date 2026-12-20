"""A gate item: the sentence people read, plus where it points when it points somewhere."""

import re


class Note(str):
    """A message that also knows its file and line. It compares and prints as the message."""

    __slots__ = ("file", "line")
    file: str | None
    line: int | None

    def __new__(cls, message: str, file: str | None = None, line: int | None = None) -> "Note":
        note = super().__new__(cls, message)
        note.file = file
        note.line = line
        return note


def location(item: str) -> tuple[str | None, int | None]:
    return getattr(item, "file", None), getattr(item, "line", None)


def first_new_match(pattern: re.Pattern[str], old: str | None, new: str | None) -> int | None:
    """Line number of the first match that sits on a line the old text does not have."""
    if not new:
        return None
    known = set(old.splitlines()) if old else set()
    lines = new.splitlines()
    for match in pattern.finditer(new):
        number = new.count("\n", 0, match.start()) + 1
        if number <= len(lines) and lines[number - 1] not in known:
            return number
    return None

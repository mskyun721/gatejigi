from textutil import slugify, truncate


def test_slugify():
    assert slugify("Hello Big World") == "hello-big-world"


def test_truncate():
    assert truncate("abcdef", 4) == "abc…"
    assert truncate("abc", 4) == "abc"

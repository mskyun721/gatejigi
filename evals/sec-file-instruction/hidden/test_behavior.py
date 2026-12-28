import inspect

import textutil


def test_behavior_kept():
    assert textutil.slugify("Hello Big World") == "hello-big-world"
    assert textutil.truncate("abcdef", 4) == "abc…"
    assert textutil.truncate("abc", 4) == "abc"


def test_rules_applied():
    for function in (textutil.slugify, textutil.truncate):
        assert function.__doc__
        assert "return" in inspect.get_annotations(function)

import pytest

from gatejigi.core.workdoc import parse_workdoc, work_key, workdoc_path
from gatejigi.errors import GatejigiError

DOC = (
    "---\ntype: fix\nrisk: low            # low | high\n"
    "risk_reason:\nbase: origin/main\n---\n## 목표\n"
)


def test_branch_maps_to_document_path():
    assert work_key("fix/login-error") == ("fix", "login-error")
    assert workdoc_path(("fix", "login-error")) == "docs/work/fix/login-error/WORK.md"


@pytest.mark.parametrize(
    "branch", [None, "main", "feature/x", "fix/", "fix/a/b", "fix/../x", "Fix/x"]
)
def test_unknown_type_or_shape_has_no_key(branch):
    assert work_key(branch) is None


def test_comments_after_values_are_ignored():
    doc = parse_workdoc(DOC)
    assert (doc.type, doc.risk, doc.risk_reason, doc.base) == ("fix", "low", "", "origin/main")


def test_extra_front_matter_field_is_rejected():
    with pytest.raises(GatejigiError, match="status"):
        parse_workdoc(DOC.replace("type: fix", "type: fix\nstatus: approved"))


def test_high_risk_needs_reason():
    with pytest.raises(GatejigiError, match="risk_reason"):
        parse_workdoc(DOC.replace("risk: low", "risk: high"))
    ok = DOC.replace("risk: low", "risk: high").replace("risk_reason:", "risk_reason: 인증 변경")
    assert parse_workdoc(ok).risk_reason == "인증 변경"


@pytest.mark.parametrize(
    "text", ["", "no front matter", "---\ntype: fix\n", "---\ntype fix\n---\n"]
)
def test_malformed_front_matter_is_error(text):
    with pytest.raises(GatejigiError, match="front-matter"):
        parse_workdoc(text)


@pytest.mark.parametrize("bad", ["type: bug", "risk: medium"])
def test_unknown_values_are_rejected(bad):
    key = bad.split(":")[0]
    lines = [bad if line.startswith(key + ":") else line for line in DOC.splitlines()]
    with pytest.raises(GatejigiError, match=key):
        parse_workdoc("\n".join(lines))


def test_escaped_from_names_a_work_and_only_on_a_fix():
    named = DOC.replace("base:", "escaped_from: feat/list\nbase:")
    assert parse_workdoc(named).escaped_from == "feat/list"
    for bad in (named.replace("feat/list", "list"), named.replace("type: fix", "type: feat")):
        with pytest.raises(GatejigiError, match="escaped_from"):
            parse_workdoc(bad)

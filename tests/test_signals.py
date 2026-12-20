"""Silent failures, logic changed without tests, name-only tests, and where an item points."""

import pytest
from helpers import publish, py, run

from gatejigi.checks.commands import _annotation, gate_items
from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria, parse_config
from gatejigi.core.gate import evaluate

OK = py("pass")
SERVICE = """class OrderService(private val client: Client) {
    fun find(id: Long): Order = client.get(id)
}
"""
SWALLOWED = """class OrderService(private val client: Client) {
    fun find(id: Long): Order? = runCatching { client.get(id) }.getOrNull()
}
"""
SPEC = """class OrderSpec : StringSpec({
    "finds an order" {
        service.find(1) shouldBe order
    }
    "totals are commutative" {
        checkAll<Int, Int> { a, b -> total(a, b) shouldBe total(b, a) }
    }
})
"""


def config(profile="kotlin-gradle"):
    return (
        f'[gatejigi]\nprofile = "{profile}"\n'
        '[project]\nbase = "origin/main"\n'
        f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n[checks.secrets]\nargv = {OK}\n"
    )


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n")
    main = project / "src/main/kotlin"
    main.mkdir(parents=True)
    (main / "OrderService.kt").write_text(SERVICE)
    test = project / "src/test/kotlin"
    test.mkdir(parents=True)
    (test / "OrderSpec.kt").write_text(SPEC)
    publish(project)
    return project


def gate(root, branch="feat/x"):
    criteria = load_criteria(root)
    run_verify(root, criteria)
    result = evaluate(root, criteria, branch=branch, ci=False)
    assert result.passed, result.failures
    return result


def has(found, text):
    return any(text in item for item in found)


def test_a_swallowed_error_needs_a_human_and_points_at_its_line(repo):
    (repo / "src/main/kotlin/OrderService.kt").write_text(SWALLOWED)
    result = gate(repo)
    assert has(result.acks, "조용한 실패 표현 추가: src/main/kotlin/OrderService.kt (0 → 1)")
    item = next(i for i in gate_items(result) if "조용한 실패" in i["message"])
    assert (item["kind"], item["file"], item["line"]) == (
        "ack",
        "src/main/kotlin/OrderService.kt",
        2,
    )
    assert _annotation(item).startswith(
        "::warning file=src/main/kotlin/OrderService.kt,line=2,title=gatejigi gate::"
    )


def test_a_swallowed_error_in_a_test_or_a_document_is_not_reported(repo):
    (repo / "src/test/kotlin/OrderSpec.kt").write_text(SPEC + "// x.getOrNull()\n")
    (repo / "README.md").write_text("예: `runCatching { }.getOrNull()` 와 `.permitAll()`\n")
    found = gate(repo).acks
    assert not has(found, "조용한 실패") and not has(found, "보안 해제")


def test_a_python_except_pass_is_a_silent_failure():
    swallow = parse_config(config("generic")).patterns.swallow
    assert swallow.search("try:\n    load()\nexcept OSError:\n    pass\n")
    assert not swallow.search("try:\n    load()\nexcept OSError as exc:\n    raise Bad()\n")


def test_logic_changed_without_a_test_needs_a_human(repo):
    (repo / "src/main/kotlin/OrderService.kt").write_text(SERVICE + "// changed\n")
    assert has(gate(repo).acks, "테스트 변경 없는 로직 변경: 1줄")
    assert not has(gate(repo, branch="chore/x").acks, "테스트 변경 없는")


def test_logic_changed_with_a_test_or_documents_alone_is_not_reported(repo):
    (repo / "README.md").write_text("문서\n")
    assert not has(gate(repo).acks, "테스트 변경 없는")
    (repo / "src/main/kotlin/OrderService.kt").write_text(SERVICE + "// changed\n")
    (repo / "src/test/kotlin/OrderSpec.kt").write_text(SPEC + "// more\n")
    assert not has(gate(repo).acks, "테스트 변경 없는")


def test_name_only_tests_and_property_checks_are_counted(repo):
    patterns = parse_config(config()).patterns
    names = {next(g for g in m.groups() if g) for m in patterns.function.finditer(SPEC)}
    assert names == {"finds an order", "totals are commutative"}
    without = SPEC.replace(
        '    "totals are commutative" {\n'
        "        checkAll<Int, Int> { a, b -> total(a, b) shouldBe total(b, a) }\n    }\n",
        "",
    )
    (repo / "src/test/kotlin/OrderSpec.kt").write_text(without)
    found = gate(repo).acks
    assert has(found, "테스트 함수 삭제: src/test/kotlin/OrderSpec.kt (totals are commutative)")
    assert has(found, "단언 감소: src/test/kotlin/OrderSpec.kt (3 → 1)")


def test_items_without_a_place_carry_none_and_warnings_are_not_annotated():
    assert _annotation({"kind": "failure", "message": "a: b\nc", "file": None, "line": None}) == (
        "::error title=gatejigi gate::a: b%0Ac"
    )
    assert _annotation({"kind": "ack", "message": "m", "file": None, "line": None}) is None
    assert _annotation({"kind": "warning", "message": "m", "file": "a.py", "line": 1}) is None
    assert _annotation({"kind": "ack", "message": "m", "file": "a,b:c.py", "line": None}) == (
        "::warning file=a%2Cb%3Ac.py,title=gatejigi gate::m"
    )

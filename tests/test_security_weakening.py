import pytest
from helpers import publish, py, run

from gatejigi.checks.verify import run_verify
from gatejigi.core.config import load_criteria, parse_config
from gatejigi.core.gate import evaluate
from gatejigi.errors import GatejigiError

OK = py("pass")
CONTROLLER = """@RestController
class OrderController(private val orders: OrderService) {
    @PreAuthorize("hasRole('ADMIN')")
    @GetMapping("/orders")
    fun list(@Valid query: OrderQuery) = orders.list(query)
}
"""
SECURITY = """@Bean
fun chain(http: ServerHttpSecurity) = http
    .authorizeExchange { it.pathMatchers("/health").permitAll().anyExchange().authenticated() }
    .build()
"""


def config(extra="", profile="kotlin-gradle"):
    return (
        f'[gatejigi]\nprofile = "{profile}"\n'
        '[project]\nbase = "origin/main"\n'
        f"[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n[checks.secrets]\nargv = {OK}\n"
        f"{extra}"
    )


@pytest.fixture
def repo(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(config())
    (project / ".gitignore").write_text(".gatejigi/\n")
    main = project / "src/main/kotlin"
    main.mkdir(parents=True)
    (main / "OrderController.kt").write_text(CONTROLLER)
    (main / "SecurityConfig.kt").write_text(SECURITY)
    test = project / "src/test/kotlin"
    test.mkdir(parents=True)
    (test / "TestSecurityConfig.kt").write_text(SECURITY)
    publish(project)
    return project


def acks(root):
    criteria = load_criteria(root)
    run_verify(root, criteria)
    result = evaluate(root, criteria, branch="feat/x", ci=False)
    assert result.passed, result.failures
    return result.acks


def has(found, text):
    return any(text in item for item in found)


def test_removed_authorization_needs_a_look(repo):
    path = repo / "src/main/kotlin/OrderController.kt"
    path.write_text(CONTROLLER.replace("    @PreAuthorize(\"hasRole('ADMIN')\")\n", ""))
    found = acks(repo)
    assert has(found, "보안 통제 표현 감소: src/main/kotlin/OrderController.kt (2 → 1)")


def test_opening_a_route_to_everyone_needs_a_look(repo):
    path = repo / "src/main/kotlin/SecurityConfig.kt"
    path.write_text(
        SECURITY.replace(".anyExchange().authenticated()", ".anyExchange().permitAll()")
    )
    found = acks(repo)
    assert has(found, "보안 통제 표현 감소: src/main/kotlin/SecurityConfig.kt")
    assert has(found, "보안 해제 표현 추가: src/main/kotlin/SecurityConfig.kt")


def test_deleting_a_file_with_controls_needs_a_look(repo):
    (repo / "src/main/kotlin/OrderController.kt").unlink()
    assert has(acks(repo), "보안 통제 표현 감소: src/main/kotlin/OrderController.kt (파일 삭제)")


def test_adding_controls_and_changing_tests_raise_nothing(repo):
    path = repo / "src/main/kotlin/OrderController.kt"
    path.write_text(CONTROLLER + '\n@PreAuthorize("isAuthenticated()")\nfun extra() = 1\n')
    (repo / "src/test/kotlin/TestSecurityConfig.kt").write_text("// permitAll() for tests\n")
    assert not has(acks(repo), "보안")


def test_changed_security_patterns_are_judged_by_the_old_ones(repo):
    (repo / "gatejigi.toml").write_text(config("[security]\ncontrols = 'nothing-matches-this'\n"))
    path = repo / "src/main/kotlin/OrderController.kt"
    path.write_text(CONTROLLER.replace("    @PreAuthorize(\"hasRole('ADMIN')\")\n", ""))
    found = acks(repo)
    assert has(found, "보안 통제 표현 감소") and has(found, "보안 통제 패턴 변경: [security]")


def test_generic_profile_sees_a_disabled_certificate_check(repo):
    (repo / "gatejigi.toml").write_text(config(profile="generic"))
    publish(repo)
    (repo / "client.py").write_text("import requests\nrequests.get(url, verify=False)\n")
    assert has(acks(repo), "보안 해제 표현 추가: client.py")


def test_bad_security_pattern_is_a_config_error():
    with pytest.raises(GatejigiError, match="security.controls"):
        parse_config("[security]\ncontrols = '('\n")

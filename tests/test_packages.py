import json
from datetime import UTC, datetime

import pytest
from helpers import commit, publish, py, run

from gatejigi.checks import packages as check
from gatejigi.checks.packages import Unreachable, run_packages
from gatejigi.cli import main
from gatejigi.core.config import load_criteria, parse_config
from gatejigi.core.git import changed_paths, merge_base, tree_hash
from gatejigi.core.packages import declared_packages
from gatejigi.errors import GatejigiError

NOW = datetime(2026, 12, 29, tzinfo=UTC)
OLD, NEW = "2015-01-01T00:00:00Z", "2026-12-20T00:00:00Z"


def names(path, text):
    return {p.name for p in declared_packages(path, text)}


def test_pyproject_names_from_every_table():
    text = """
[build-system]
requires = ["hatchling"]
[project]
dependencies = ["Pandas>=3", "ruamel_yaml[jinja2]; python_version<'4'", "here @ file:///x", "mine"]
[project.optional-dependencies]
api = ["anthropic==1"]
[dependency-groups]
dev = ["pytest", {include-group = "lint"}]
[tool.uv.sources]
mine = { workspace = true }
[tool.poetry.dependencies]
python = "^3.11"
httpx = "^1"
inside = { path = "../inside" }
"""
    expected = {"hatchling", "pandas", "ruamel-yaml", "anthropic", "pytest", "httpx"}
    assert names("sub/pyproject.toml", text) == expected


def test_requirements_names():
    text = "# note\n-r base.txt\nrequests==2.0  # why\ngit+https://x.invalid/y\nz @ https://x\n"
    assert names("requirements-dev.txt", text) == {"requests"}


def test_package_json_names():
    text = json.dumps(
        {
            "dependencies": {"react": "^19", "@scope/a": "1", "alias": "npm:@real/pkg@2"},
            "devDependencies": {"local": "file:../x", "ws": "workspace:*", "gh": "owner/repo"},
        }
    )
    assert names("package.json", text) == {"react", "@scope/a", "@real/pkg"}


def test_gradle_and_catalog_names():
    kts = """
dependencies {
    implementation("org.springframework.boot:spring-boot-starter-webflux")
    testImplementation(platform("org.testcontainers:testcontainers-bom:2.0.1"))
    kapt 'com.a:b:1'
    // implementation("com.commented:out:1")
    implementation(project(":core"))
    implementation("com.x:$name:1")
    runtimeOnly("com.last:one") // "com.trailing:x"
    exclude("**/*.sql")
    codegen("com.custom:tool:1")
    dependsOn("core:build")
}
val url = "localhost:8080"
"""
    assert names("build.gradle.kts", kts) == {
        "org.springframework.boot:spring-boot-starter-webflux",
        "org.testcontainers:testcontainers-bom",
        "com.a:b",
        "com.last:one",
        "com.custom:tool",
    }
    catalog = """
[libraries]
a = "g.a:one:1"
b = { module = "g.b:two", version.ref = "x" }
c = { group = "g.c", name = "three" }
"""
    assert names("gradle/libs.versions.toml", catalog) == {"g.a:one", "g.b:two", "g.c:three"}


CONFIG = f"""
[project]
base = "origin/main"
[checks.static]
argv = {py("pass")}
[checks.unit]
argv = {py("pass")}
[checks.secrets]
argv = {py("pass")}
[dependencies]
registry_check = true
private = ["acme-*", "com.acme.*"]
"""


@pytest.fixture
def repo(project):
    (project / "gatejigi.toml").write_text(CONFIG)
    (project / ".gitignore").write_text(".gatejigi/\n")
    (project / "uv.lock").write_text("")
    (project / "pyproject.toml").write_text('[project]\ndependencies = ["kept"]\n')
    publish(project)
    run(project, "switch", "-q", "-c", "chore/deps")
    return project


def declare(repo, *added):
    listed = json.dumps(["kept", *added])
    (repo / "pyproject.toml").write_text(f"[project]\ndependencies = {listed}\n")


def look(repo, answers):
    asked = []

    def get(url):
        asked.append(url)
        answer = answers.get(url.split("/")[-2])
        if isinstance(answer, Exception):
            raise answer
        if answer is None:
            return None
        return json.dumps({"releases": {"1": [{"upload_time_iso_8601": answer}]}}).encode()

    criteria, since, tree = load_criteria(repo), merge_base(repo, "origin/main"), tree_hash(repo)
    paths = changed_paths(repo, since, tree)
    return run_packages(repo, criteria, since, tree, paths, get=get, now=NOW), asked


def test_only_new_public_names_are_sent(repo):
    declare(repo, "added", "acme-internal")
    result, asked = look(repo, {"added": OLD})
    assert (result.status, result.note) == ("passed", "")
    assert asked == ["https://pypi.org/pypi/added/json"]


def test_a_name_that_does_not_exist_fails(repo):
    declare(repo, "made-up")
    result, _ = look(repo, {})
    assert result.status == "failed" and "made-up" in result.note


def test_a_recently_registered_name_needs_a_person(repo):
    declare(repo, "squatted")
    result, _ = look(repo, {"squatted": NEW})
    assert result.status == "passed" and result.summary["review"] == 1
    assert "squatted (2026-12-20)" in result.note


def test_no_answer_is_not_a_pass(repo):
    declare(repo, "added")
    result, _ = look(repo, {"added": Unreachable("timeout")})
    assert result.status == "blocked"


def test_an_unreadable_manifest_fails(repo):
    (repo / "pyproject.toml").write_text("[project\n")
    assert look(repo, {})[0].status == "failed"


def gate(repo, monkeypatch, capsys, get, verify=True):
    monkeypatch.setattr(check, "fetch", get)
    commit(repo)
    if verify:
        main(["verify", "--root", str(repo)])
    capsys.readouterr()
    code = main(["gate", "--root", str(repo)])
    return code, capsys.readouterr().out


def test_gate_reports_each_outcome(repo, monkeypatch, capsys):
    monkeypatch.delenv("CI", raising=False)

    def down(_):
        raise Unreachable("URLError")

    declare(repo, "added")
    code, out = gate(repo, monkeypatch, capsys, lambda _: None)
    assert code == 1 and "레지스트리에 없는 패키지: added" in out
    declare(repo, "added", "more")
    code, out = gate(repo, monkeypatch, capsys, down)
    assert code == 2 and "조회하지 못함" in out


def test_gate_shows_recent_packages(repo, monkeypatch, capsys):
    created = datetime.now(UTC).isoformat()
    body = json.dumps({"releases": {"1": [{"upload_time_iso_8601": created}]}}).encode()
    declare(repo, "added")
    code, out = gate(repo, monkeypatch, capsys, lambda _: body)
    assert code == 0 and "최근 처음 공개된 패키지: added" in out


def test_gate_requires_the_check_when_dependencies_change(repo, monkeypatch, capsys):
    (repo / "a.md").write_text("x")
    code, _ = gate(repo, monkeypatch, capsys, pytest.fail)
    assert code == 0  # nothing declared, nothing asked


def test_off_by_default(project, monkeypatch, capsys):
    (project / "gatejigi.toml").write_text(CONFIG.split("[dependencies]")[0])
    (project / ".gitignore").write_text(".gatejigi/\n")
    (project / "uv.lock").write_text("")
    publish(project)
    run(project, "switch", "-q", "-c", "chore/deps")
    declare(project, "added")
    code, _ = gate(project, monkeypatch, capsys, pytest.fail)
    assert code == 0


@pytest.mark.parametrize(
    "line",
    [
        'registry_check = "yes"',
        '[dependencies.registries]\nmaven = ["http://plain.invalid"]',
        '[dependencies.registries]\ngems = ["https://x.invalid"]',
        "[dependencies.registries]\nnpm = []",
    ],
)
def test_bad_settings_are_refused(line):
    with pytest.raises(GatejigiError):
        parse_config(f"[dependencies]\n{line}\n")


def test_registries_are_tried_in_order():
    text = '[dependencies.registries]\nmaven = ["https://a.invalid/m2/", "https://b.invalid"]\n'
    registries = parse_config(text).dependencies.registries
    assert registries["maven"] == ("https://a.invalid/m2/", "https://b.invalid")
    assert registries["pypi"] == ("https://pypi.org",)

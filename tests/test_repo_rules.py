"""Rules from the design docs that every later phase must keep."""

import json
import pathlib
import re
import subprocess

from gatejigi import __version__
from gatejigi.cli import COMMANDS
from gatejigi.hosts import HOSTS

ROOT = pathlib.Path(__file__).parents[1]


def tracked():
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [ROOT / p for p in out if (ROOT / p).is_file()]


def text_of(path):
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ""


def rel(paths):
    return [str(p.relative_to(ROOT)) for p in paths]


def test_no_absolute_home_paths():
    pat = re.compile(r"/(Users|home)/[A-Za-z0-9_.-]+/")
    bad = [p for p in tracked() if p.suffix != ".lock" and pat.search(text_of(p))]
    assert rel(bad) == []


def test_host_names_only_inside_hosts_package():
    names = re.compile(r"\b(" + "|".join(HOSTS) + r")\b", re.I)
    files = [p for p in (ROOT / "src/gatejigi").rglob("*.py") if "hosts" not in p.parts]
    assert rel(p for p in files if names.search(text_of(p))) == []


STACK_WORDS = (
    r"\b(gradle|gradlew|kotlin|maven|ktlint|detekt|junit|pytest|npm|yarn|eslint|cargo|golang)\b"
)


def test_core_and_skills_are_stack_neutral():
    pat = re.compile(STACK_WORDS, re.I)
    files = list((ROOT / "src/gatejigi").rglob("*.py")) + list((ROOT / "skills").rglob("*.md"))
    assert rel(p for p in files if pat.search(text_of(p))) == []


def test_no_scanner_names_in_source():
    # External tool commands are data under templates/, never code.
    pat = re.compile(r"\b(gitleaks|semgrep|trivy|osv-scanner|zizmor)\b", re.I)
    files = (ROOT / "src/gatejigi").rglob("*.py")
    assert rel(p for p in files if pat.search(text_of(p))) == []


HOST_TERMS = r"\b(TodoWrite|AskUserQuestion|ExitPlanMode|PreToolUse|composer|Bugbot)\b|/compact\b"


def test_skills_have_no_host_specific_terms():
    pat = re.compile(HOST_TERMS)
    files = (ROOT / "skills").rglob("*.md")
    assert rel(p for p in files if pat.search(text_of(p))) == []


def test_every_skill_has_name_and_description():
    skills = list((ROOT / "skills").glob("*/SKILL.md"))
    assert skills
    for skill in skills:
        head = text_of(skill).split("---")[1]
        assert f"name: {skill.parent.name}" in head and "description:" in head


# Lines of the body, front matter excluded. The most specific pattern comes first.
LINE_LIMITS = (
    ("skills/work/SKILL.md", 80),
    ("skills/work/playbooks/*.md", 30),
    ("skills/*/SKILL.md", 60),
    ("agents/*.md", 15),
)


def body_lines(path):
    text = text_of(path)
    if text.startswith("---\n"):
        text = text.split("---\n", 2)[2]
    return len(text.strip().splitlines())


def test_instructions_stay_within_their_line_limits():
    seen, over = set(), []
    for pattern, limit in LINE_LIMITS:
        for path in sorted(set(ROOT.glob(pattern)) - seen):
            seen.add(path)
            if body_lines(path) > limit:
                over.append(f"{path.relative_to(ROOT)}: {body_lines(path)} > {limit}")
    assert seen and over == []


def test_plugin_version_matches_package():
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    assert plugin["version"] == __version__


def test_readme_command_table_matches_cli():
    rows = re.findall(r"^\| `gatejigi ([a-z-]+)", (ROOT / "README.md").read_text(), re.M)
    assert sorted(rows) == sorted(COMMANDS)


def test_readme_host_table_matches_registry():
    readme = (ROOT / "README.md").read_text()
    for spec in HOSTS.values():
        assert f"`{spec.skills_dir}`" in readme


def workflows():
    own = list((ROOT / ".github/workflows").glob("*.yml"))
    return own + list((ROOT / "templates/ci").glob("*.yml"))


def test_actions_are_pinned_to_full_sha():
    assert workflows()
    for wf in workflows():
        refs = re.findall(r"uses:\s*\S+@(\S+)", text_of(wf))
        assert refs, wf.name
        for ref in refs:
            assert re.fullmatch(r"[0-9a-f]{40}", ref) and set(ref) != {"0"}, f"{wf.name}: {ref}"


def test_workflows_declare_permissions_and_avoid_risky_triggers():
    for wf in workflows():
        body = text_of(wf)
        assert re.search(r"^permissions:", body, re.M), wf.name
        assert "pull_request_target" not in body
        assert "github.event.pull_request.title" not in body
        assert "github.event.pull_request.body" not in body
        assert "persist-credentials: false" in body


def test_core_does_not_import_outer_packages():
    pat = re.compile(r"^\s*(from|import)\s+gatejigi\.(checks|security|setup)\b", re.M)
    files = (ROOT / "src/gatejigi/core").rglob("*.py")
    assert rel(p for p in files if pat.search(text_of(p))) == []


def test_no_runtime_dependencies():
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert project["dependencies"] == []

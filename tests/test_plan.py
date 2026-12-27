import pytest

from gatejigi.setup.detect import detect
from gatejigi.setup.plan import build_plan, has_changes, render_plan


def none(exe):
    return None


def by_dest(actions):
    return {a.dest: a for a in actions}


def test_fresh_git_project_plan(project):
    acts = by_dest(build_plan(detect(project, which=none), hosts=["claude", "codex"]))
    assert acts["gatejigi.toml"].status == "create" and not acts["gatejigi.toml"].managed
    assert b'version = "0.13.0"' in acts["gatejigi.toml"].content
    assert b'profile = "generic"' in acts["gatejigi.toml"].content
    assert acts[".claude/skills/work/SKILL.md"].managed
    assert (
        acts[".agents/skills/work/SKILL.md"].content == acts[".claude/skills/work/SKILL.md"].content
    )
    assert acts[".git/hooks/pre-push"].mode == 0o755 and not acts[".git/hooks/pre-push"].managed
    assert acts[".github/workflows/gatejigi.yml"].status == "create"
    assert acts[".github/workflows/gatejigi.yml"].managed
    assert acts[".gitignore"].status == "append" and acts[".gitignore"].content == b".gatejigi/\n"


def test_order_is_deterministic(project):
    det = detect(project, which=none)
    assert build_plan(det, hosts=["claude"]) == build_plan(det, hosts=["claude"])


def test_plan_does_not_write(project):
    before = sorted(project.rglob("*"))
    build_plan(detect(project, which=none), hosts=["claude"])
    assert sorted(project.rglob("*")) == before


def test_non_git_dir_skips_hooks(tmp_path):
    acts = by_dest(build_plan(detect(tmp_path, which=none), hosts=["claude"]))
    assert acts[".git/hooks/pre-push"].status == "skip"
    assert "git 저장소 아님" in acts[".git/hooks/pre-push"].reason


def test_existing_different_files_are_conflicts(project):
    (project / ".git/hooks/pre-push").write_text("#!/bin/sh\necho mine\n")
    (project / ".claude/skills/work").mkdir(parents=True)
    (project / ".claude/skills/work/SKILL.md").write_text("mine")
    acts = by_dest(build_plan(detect(project, which=none), hosts=["claude"]))
    assert acts[".git/hooks/pre-push"].status == "conflict"
    assert "gatejigi hook pre-push" in acts[".git/hooks/pre-push"].reason
    assert acts[".claude/skills/work/SKILL.md"].status == "conflict"


def test_existing_gatejigi_toml_is_never_touched(project):
    (project / "gatejigi.toml").write_text("anything")
    plan = by_dest(build_plan(detect(project, which=none), hosts=[]))
    assert plan["gatejigi.toml"].status == "unchanged"


def test_gitignore_already_has_entry(project):
    (project / ".gitignore").write_text("build/\n.gatejigi/\n")
    plan = by_dest(build_plan(detect(project, which=none), hosts=[]))
    assert plan[".gitignore"].status == "unchanged"


def test_flags_and_no_hosts(project):
    acts = by_dest(build_plan(detect(project, which=none), hosts=[], no_ci=True, no_hooks=True))
    assert acts[".github/workflows/gatejigi.yml"].reason == "--no-ci"
    assert acts[".git/hooks/pre-commit"].reason == "--no-hooks"
    assert "설치된 호스트 CLI 없음" in acts["skills"].reason


def test_render_lists_every_dest_and_status(project):
    actions = build_plan(detect(project, which=none), hosts=["claude"])
    text = render_plan(actions)
    assert all(a.dest in text for a in actions) and "create" in text
    assert has_changes(actions)


PR_TEMPLATE = ".github/pull_request_template.md"


def test_fresh_project_gets_a_pr_template_frame(project):
    acts = by_dest(build_plan(detect(project, which=none), hosts=[]))
    frame = acts[PR_TEMPLATE]
    assert frame.status == "create" and not frame.managed
    text = frame.content.decode()
    assert "## Test Plan" in text and "gatejigi gate" in text
    assert "## 사람 확인 필요" in text


@pytest.mark.parametrize(
    "existing",
    [
        ".github/pull_request_template.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
        "pull_request_template.md",
        "docs/PULL_REQUEST_TEMPLATE.md",
        ".github/PULL_REQUEST_TEMPLATE/feature.md",
    ],
)
def test_a_project_with_its_own_pr_template_keeps_it(project, existing):
    path = project / existing
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("mine")
    actions = build_plan(detect(project, which=none), hosts=[])
    (frame,) = [a for a in actions if a.dest.lower() == PR_TEMPLATE]
    assert frame.status == "unchanged" and not frame.content
    assert path.read_text() == "mine"


def test_pr_template_follows_the_ci_decision(project):
    acts = by_dest(build_plan(detect(project, which=none), hosts=[], no_ci=True))
    assert acts[PR_TEMPLATE].status == "skip" and acts[PR_TEMPLATE].reason == "--no-ci"
    (project / "Jenkinsfile").write_text("")
    acts = by_dest(build_plan(detect(project, which=none), hosts=[]))
    assert acts[PR_TEMPLATE].status == "skip"

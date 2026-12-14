import pytest

from gatejigi.errors import GatejigiError
from gatejigi.setup.detect import detect, load_profiles


def none(exe):
    return None


def test_profiles_loaded_from_templates():
    p = load_profiles()
    assert set(p) >= {"generic", "kotlin-gradle"}
    assert p["kotlin-gradle"].priority > p["generic"].priority


def test_empty_dir_is_generic_and_not_git(tmp_path):
    d = detect(tmp_path, which=none)
    assert (d.profile, d.is_git, d.hosts, d.ci) == ("generic", False, (), "github-actions")


def test_build_file_plus_source_dir_selects_stack_profile(project):
    (project / "build.gradle.kts").write_text("")
    (project / "src/main/kotlin").mkdir(parents=True)
    assert detect(project, which=none).profile == "kotlin-gradle"


def test_build_file_alone_stays_generic(project):
    (project / "build.gradle.kts").write_text("")
    assert detect(project, which=none).profile == "generic"


def test_explicit_profile_and_unknown(project):
    assert detect(project, profile="kotlin-gradle", which=none).profile == "kotlin-gradle"
    with pytest.raises(GatejigiError, match="알 수 없는 프로필: rust"):
        detect(project, profile="rust", which=none)


def test_other_ci_only_means_no_template(project):
    (project / ".gitlab-ci.yml").write_text("")
    assert detect(project, which=none).ci is None


def test_missing_root(tmp_path):
    with pytest.raises(GatejigiError, match="디렉터리가 아님"):
        detect(tmp_path / "nope", which=none)

import pytest
from helpers import commit, run

from gatejigi.core import git as g
from gatejigi.errors import GatejigiError


def test_tree_hash_changes_with_untracked_file(project):
    before = g.tree_hash(project)
    (project / "a.txt").write_text("a\n")
    assert g.tree_hash(project) != before


def test_tree_hash_ignores_gatejigi_dir_even_when_not_gitignored(project):
    (project / "a.txt").write_text("a\n")
    before = g.tree_hash(project)
    (project / ".gatejigi/evidence").mkdir(parents=True)
    (project / ".gatejigi/evidence/x.json").write_text("{}")
    assert g.tree_hash(project) == before


def test_tree_hash_works_when_state_dir_exists_and_is_gitignored(project):
    (project / ".gitignore").write_text(".gatejigi/\n")
    before = g.tree_hash(project)
    (project / ".gatejigi").mkdir()
    (project / ".gatejigi/runs.jsonl").write_text("{}\n")
    assert g.tree_hash(project) == before


def test_tree_hash_does_not_touch_the_real_index(project):
    (project / "a.txt").write_text("a\n")
    before = run(project, "status", "--porcelain").stdout
    g.tree_hash(project)
    assert run(project, "status", "--porcelain").stdout == before


def test_tree_hash_same_content_same_hash_across_commits(project):
    (project / "a.txt").write_text("a\n")
    before = g.tree_hash(project)
    commit(project)
    assert g.tree_hash(project) == before


def test_works_in_repo_without_commits(project):
    (project / "a.txt").write_text("a\n")
    assert len(g.tree_hash(project)) == 40
    assert g.changed_paths(project, None) == ["a.txt"]
    assert g.merge_base(project, "origin/main") is None
    assert g.current_branch(project) is not None


def test_not_a_repository_is_one_line_error(tmp_path):
    with pytest.raises(GatejigiError, match="git 저장소 아님"):
        g.tree_hash(tmp_path)


def test_changed_paths_and_lines_since_commit(project):
    (project / "a.txt").write_text("1\n")
    commit(project)
    base = g.resolve_rev(project, "HEAD")
    (project / "a.txt").write_text("1\n2\n3\n")
    (project / "new.txt").write_text("x\ny\nz\n")
    assert g.changed_paths(project, base) == ["a.txt", "new.txt"]
    assert g.changed_lines(project, base) == {"a.txt": 2, "new.txt": 3}


def test_rename_shows_both_old_and_new_path(project):
    (project / "old.txt").write_text("1\n2\n3\n")
    commit(project)
    run(project, "mv", "old.txt", "new.txt")
    assert g.changed_paths(project, "HEAD") == ["new.txt", "old.txt"]
    assert g.changed_lines(project, "HEAD") == {"new.txt": 3, "old.txt": 3}


def test_show_file_returns_none_when_absent(project):
    (project / "a.txt").write_text("1\n")
    commit(project)
    assert g.show_file(project, "HEAD", "a.txt") == "1\n"
    assert g.show_file(project, "HEAD", "missing.txt") is None


def test_resolve_rev_and_detached_branch(project):
    (project / "a.txt").write_text("1\n")
    commit(project)
    assert g.resolve_rev(project, "no-such-ref") is None
    run(project, "checkout", "-q", "--detach")
    assert g.current_branch(project) is None


def test_export_tree_contains_untracked_but_not_ignored_files(project, tmp_path_factory):
    (project / ".gitignore").write_text("ignored.txt\n")
    (project / "kept.txt").write_text("k\n")
    (project / "ignored.txt").write_text("i\n")
    dest = tmp_path_factory.mktemp("snap")
    g.export_tree(project, dest)
    assert sorted(p.name for p in dest.iterdir()) == [".gitignore", "kept.txt"]


def test_tree_hash_sees_same_size_rewrite_right_after_commit(project):
    (project / "a.txt").write_text("x = 1\n")
    commit(project)
    hashes = set()
    for value in range(2, 8):
        (project / "a.txt").write_text(f"x = {value}\n")
        hashes.add(g.tree_hash(project))
    assert len(hashes) == 6


def test_tracked_file_that_became_ignored_still_counts(project):
    (project / "a.txt").write_text("1\n")
    commit(project)
    (project / ".gitignore").write_text("a.txt\n")
    before = g.tree_hash(project)
    (project / "a.txt").write_text("2\n")
    assert g.tree_hash(project) != before


def test_real_binary_counts_zero_lines_but_attribute_marked_text_counts(project):
    (project / "seed.txt").write_text("s\n")
    commit(project)
    (project / "blob.bin").write_bytes(b"\x00\x01\n\x02\x00\n")
    (project / "text.py").write_text("a\nb\nc\n")
    (project / ".gitattributes").write_text("*.py -diff\n")
    lines = g.changed_lines(project, "HEAD")
    assert lines["blob.bin"] == 0 and lines["text.py"] == 3

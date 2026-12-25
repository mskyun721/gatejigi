from gatejigi import __version__
from gatejigi.resources import data_root, iter_files


def test_version():
    assert __version__ == "0.11.0"


def test_data_root_has_all_sources():
    root = data_root()
    for name in ("skills", "agents", "hooks", "templates"):
        assert (root / name).is_dir()


def test_iter_files_is_sorted_relative_and_skips_gitkeep():
    files = iter_files("skills")
    rels = [rel for rel, _ in files]
    assert "skills/work/SKILL.md" in rels
    assert rels == sorted(rels)
    assert all(path.is_file() for _, path in files)
    assert iter_files("agents") == []

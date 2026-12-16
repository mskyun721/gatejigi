import pytest

from gatejigi.errors import GatejigiError
from gatejigi.hosts import HOSTS, detect_hosts, resolve_hosts


def test_four_hosts_in_fixed_order():
    assert list(HOSTS) == ["claude", "codex", "gemini", "copilot"]


def test_skills_dirs_are_relative_and_distinct():
    dirs = [h.skills_dir for h in HOSTS.values()]
    assert len(set(dirs)) == 4
    assert all(not d.startswith("/") and ".." not in d for d in dirs)


def test_detect_uses_injected_which():
    def which(exe):
        return "/bin/x" if exe in ("codex", "gemini") else None

    assert detect_hosts(which) == ("codex", "gemini")


def test_resolve_prefers_request_and_rejects_unknown():
    assert resolve_hosts([], ["claude"]) == ("claude",)
    assert resolve_hosts(["gemini"], ["claude"]) == ("gemini",)
    with pytest.raises(GatejigiError, match="알 수 없는 호스트: cursor"):
        resolve_hosts(["cursor"], [])


def test_guard_hosts_share_one_settings_file():
    from gatejigi.hosts import guard_hosts

    assert guard_hosts() == ("claude", "copilot")
    assert HOSTS["claude"].guard is HOSTS["copilot"].guard
    assert all(HOSTS[name].guard_note for name in ("codex", "gemini"))


def test_verified_hosts_have_confirmed_paths():
    confirmed = {name: spec.skills_dir for name, spec in HOSTS.items() if spec.verified}
    assert confirmed == {
        "claude": ".claude/skills",
        "codex": ".agents/skills",
        "copilot": ".github/skills",
    }

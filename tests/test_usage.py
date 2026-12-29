import io
import json
import shutil
import stat
import subprocess
from datetime import UTC, datetime, timedelta

import pytest
from helpers import commit, run

from gatejigi.agent.prices import load_prices, request_cost
from gatejigi.cli import main
from gatejigi.core.evidence import append_gate
from gatejigi.core.history import append_history
from gatejigi.hosts import HOSTS
from gatejigi.resources import data_root
from gatejigi.setup.doctor import run_doctor
from gatejigi.usage.log import load
from gatejigi.usage.summary import row_cost

MODEL = "claude-sonnet-5-5"
NOW = datetime.now(UTC)
SECRET = "do-not-store-this-text"  # noqa: S105


def answer(ident, *, output=10, minutes=0, branch="feat/a", model=MODEL, **usage):
    at = (NOW - timedelta(hours=1) + timedelta(minutes=minutes)).isoformat()
    return {
        "type": "assistant",
        "timestamp": at,
        "gitBranch": branch,
        "message": {
            "id": ident,
            "model": model,
            "content": [{"type": "text", "text": SECRET}],
            "usage": {
                "input_tokens": 100,
                "output_tokens": output,
                "cache_read_input_tokens": 1000,
                "cache_creation_input_tokens": 50,
                "cache_creation": {"ephemeral_1h_input_tokens": 50},
                **usage,
            },
        },
    }


def write(path, *entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries))


@pytest.fixture
def repo(project):
    (project / ".gitignore").write_text(".gatejigi/\n")
    commit(project)
    return project


@pytest.fixture
def session(tmp_path_factory):
    return tmp_path_factory.mktemp("sessions") / "s1.jsonl"


def fire(monkeypatch, cwd, session, event="Stop", **extra):
    payload = {
        "session_id": session.stem,
        "transcript_path": str(session),
        "cwd": str(cwd),
        "hook_event_name": event,
        **extra,
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    return main(["hook", "usage", "--host", "claude"])


def log_of(root):
    path = root / ".gatejigi/usage.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_an_answer_written_over_several_lines_counts_once(repo, session, monkeypatch):
    write(session, answer("m1"), answer("m1"), answer("m2", output=20))
    assert fire(monkeypatch, repo, session) == 0
    assert [(r["id"], r["output"]) for r in log_of(repo)] == [("m1", 10), ("m2", 20)]


def test_firing_again_adds_only_what_is_new(repo, session, monkeypatch):
    write(session, answer("m1"))
    fire(monkeypatch, repo, session)
    fire(monkeypatch, repo, session)
    write(session, answer("m1"), answer("m2"))
    fire(monkeypatch, repo, session, "SessionEnd")
    assert [r["id"] for r in log_of(repo)] == ["m1", "m2"]


def test_a_forked_session_does_not_count_the_copied_answers_again(repo, session, monkeypatch):
    write(session, answer("m1"))
    fire(monkeypatch, repo, session)
    fork = session.with_name("s2.jsonl")
    write(fork, answer("m1"), answer("m2"))
    fire(monkeypatch, repo, fork)
    assert [r["id"] for r in log_of(repo)] == ["m1", "m2"]


def test_subagents_are_recorded_under_their_own_name(repo, session, monkeypatch):
    write(session, answer("m1"))
    agent = session.with_suffix("") / "subagents/agent-x1.jsonl"
    write(agent, answer("m2", model="claude-haiku-5-5"))
    agent.with_suffix(".meta.json").write_text('{"agentType": "verifier"}')
    fire(monkeypatch, repo, session, "SubagentStop")
    assert [(r["agent"], r["model"]) for r in log_of(repo)] == [
        ("main", MODEL),
        ("verifier", "claude-haiku-5-5"),
    ]


def test_an_answer_a_subagent_file_repeats_is_written_once(repo, session, monkeypatch):
    write(session, answer("m1"))
    write(session.with_suffix("") / "subagents/agent-x1.jsonl", answer("m1"), answer("m2"))
    fire(monkeypatch, repo, session)
    assert [(r["id"], r["agent"]) for r in log_of(repo)] == [("m1", "main"), ("m2", "subagent")]


def test_no_text_of_the_session_is_stored(repo, session, monkeypatch):
    write(session, {"type": "user", "message": {"content": SECRET, "usage": 1}}, answer("m1"))
    fire(monkeypatch, repo, session)
    assert log_of(repo) and SECRET not in (repo / ".gatejigi/usage.jsonl").read_text()


def test_unreadable_usage_is_null_with_a_reason_until_it_can_be_read(repo, session, monkeypatch):
    fire(monkeypatch, repo, session)
    (line,) = log_of(repo)
    assert line["output"] is None and "읽지 못함" in line["note"]
    assert [r.note != "" for r in load(repo)[0]] == [True]
    write(session, answer("m1"))
    fire(monkeypatch, repo, session)
    assert [r.id for r in load(repo)[0]] == ["m1"]


def test_a_missing_counter_stays_null(repo, session, monkeypatch, capsys):
    write(session, answer("m1", cache_read_input_tokens=None))
    fire(monkeypatch, repo, session)
    assert log_of(repo)[0]["cache_read"] is None
    main(["usage", "--root", str(repo)])
    assert "비용에서 빠진 응답 1건" in capsys.readouterr().out


def test_a_session_closed_before_any_answer_leaves_nothing(repo, session, monkeypatch):
    fire(monkeypatch, repo, session, "SessionEnd")
    assert log_of(repo) == []


def test_a_project_that_does_not_ignore_the_state_folder_gets_no_file(
    project, session, monkeypatch, tmp_path_factory
):
    write(session, answer("m1"))
    assert fire(monkeypatch, project, session) == 0
    assert not (project / ".gatejigi").exists()
    outside = tmp_path_factory.mktemp("plain")
    assert fire(monkeypatch, outside, session) == 0
    assert list(outside.iterdir()) == []


@pytest.mark.parametrize("text", ["", "not json", "[]"])
def test_a_failure_is_shown_and_does_not_stop_the_host(text, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))
    assert main(["hook", "usage", "--host", "claude"]) == 0
    assert "기록하지 못함" in json.loads(capsys.readouterr().out)["systemMessage"]


def test_history_outlives_a_linked_worktree(repo, session, monkeypatch, tmp_path):
    linked = tmp_path / "linked"
    run(repo, "worktree", "add", "-q", "-b", "feat/a", str(linked))
    write(session, answer("m1"))
    fire(monkeypatch, linked, session)
    append_gate(linked, "passed", 0, "feat/a", NOW.isoformat())
    run(repo, "worktree", "remove", str(linked))
    assert len(log_of(repo)) == 1 and (repo / ".gatejigi/runs.jsonl").is_file()


def test_history_stays_in_the_worktree_when_the_main_one_is_read_only(repo, tmp_path):
    linked = tmp_path / "linked"
    run(repo, "worktree", "add", "-q", "-b", "feat/a", str(linked))
    mode = repo.stat().st_mode
    repo.chmod(mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    try:
        append_history(linked, "runs.jsonl", "{}\n")
    finally:
        repo.chmod(mode)
    assert (linked / ".gatejigi/runs.jsonl").read_text() == "{}\n"


def test_usage_groups_by_work_and_shows_the_estimate(repo, session, monkeypatch, capsys):
    write(session, answer("m1"), answer("m2", minutes=30), answer("m3", branch="main"))
    fire(monkeypatch, repo, session)
    assert main(["usage", "--root", str(repo)]) == 0
    lines = capsys.readouterr().out.splitlines()
    (work,) = [line.split() for line in lines if line.startswith("feat/a")]
    assert work[1:7] == ["2", "200", "20", "2,000", "100", "30"]
    assert any(line.startswith("(main)") for line in lines)


def test_usage_leaves_out_what_is_older_than_since(repo, session, monkeypatch, capsys):
    write(session, answer("m1"))
    fire(monkeypatch, repo, session)
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    main(["usage", "--root", str(repo), "--since", tomorrow])
    assert "기록 없음" in capsys.readouterr().out
    assert main(["usage", "--root", str(repo), "--since", "어제"]) == 1


def test_a_model_without_a_price_is_said_to_be_left_out(repo, session, monkeypatch, capsys):
    write(session, answer("m1"), answer("m2", model="unknown-1"))
    fire(monkeypatch, repo, session)
    main(["usage", "--root", str(repo), "--by", "model"])
    out = capsys.readouterr().out
    (row,) = [line for line in out.splitlines() if line.startswith("unknown-1")]
    assert row.endswith("?") and "비용에서 빠진 응답 1건" in out


def test_one_hour_cache_writes_cost_twice_the_input_price(repo, session, monkeypatch):
    write(session, answer("m1"))
    fire(monkeypatch, repo, session)
    prices = load_prices()
    (row,), _ = load(repo)
    price = prices[MODEL]
    expected = 100 * price["input"] + 10 * price["output"] + 1000 * price["cache_read"]
    expected += 50 * 2 * price["input"]
    assert row_cost(row, prices) == pytest.approx(expected / 1_000_000)
    assert request_cost(price, {"cache_creation_input_tokens": 1_000_000}) == price["cache_write"]


def test_broken_lines_are_skipped_and_counted(repo, session, monkeypatch, capsys):
    write(session, answer("m1"))
    fire(monkeypatch, repo, session)
    with (repo / ".gatejigi/usage.jsonl").open("a") as handle:
        handle.write('{"id": "x"\n[]\n')
    main(["usage", "--root", str(repo)])
    assert "2줄을 건너뜀" in capsys.readouterr().err


# --- report


def history(repo, *lines):
    text = "".join(
        json.dumps({"at": (NOW - timedelta(minutes=60 - i)).isoformat(), **line}) + "\n"
        for i, line in enumerate(lines)
    )
    append_history(repo, "runs.jsonl", text)


def verified(work, status="passed", **extra):
    return {"work": work, "checks": {"static": "passed", "unit": status}, **extra}


def report(repo, capsys, *extra):
    assert main(["report", "--root", str(repo), *extra]) == 0
    return capsys.readouterr().out


def test_first_try_rate_uses_the_first_full_verify_of_each_work(repo, capsys):
    history(
        repo,
        verified("feat/a", "failed"),
        verified("feat/a"),
        verified("fix/b", "failed", partial=True),
        verified("fix/b"),
        verified(None, "failed"),
    )
    out = report(repo, capsys)
    assert "첫 시도 통과율: 50% (작업 2개 중 1개, 표본 적음)" in out
    assert "검사별 실패 횟수: unit 2" in out


def test_a_run_with_a_missing_tool_is_not_a_first_try(repo, capsys):
    history(repo, verified("feat/a", "blocked"), verified("feat/a"), verified("fix/b", "blocked"))
    assert "첫 시도 통과율: 100% (작업 1개 중 1개" in report(repo, capsys)


def test_retries_count_gate_runs_after_a_failed_one(repo, capsys):
    gate = lambda verdict, signals=0: {"work": "feat/a", "gate": verdict, "signals": signals}  # noqa: E731
    history(repo, gate("failed", 2), gate("failed", 2), gate("passed", 1), gate("passed"))
    out = report(repo, capsys)
    assert "(gate 를 실행한 작업 1개): feat/a 2" in out and "약화 신호: feat/a 2" in out


def test_without_gate_records_the_report_does_not_claim_zero(repo, capsys):
    out = report(repo, capsys)
    assert "gate 실행 기록 없음" in out and "첫 시도 통과율: 기록 없음" in out
    assert "작업당 토큰: 기록 없음" in out and "측정하지 않음:" in out


def test_tokens_per_work_are_the_median_of_each_type(repo, session, monkeypatch, capsys):
    write(
        session,
        answer("m1", output=10, branch="fix/a"),
        answer("m2", output=30, branch="fix/b"),
        answer("m3", output=90, branch="fix/c"),
    )
    fire(monkeypatch, repo, session)
    assert "작업당 토큰 중앙값 (fix, 3개): 전체 1,180, 출력 30" in report(repo, capsys)


def test_escaped_defects_are_read_from_fix_works(repo, capsys):
    doc = repo / "docs/work/fix/b/WORK.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("---\ntype: fix\nrisk: low\nescaped_from: feat/a\n---\n")
    assert "놓친 결함: 1건 (fix/b ← feat/a)" in report(repo, capsys)
    commit(repo)
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    assert "놓친 결함: 0건" in report(repo, capsys, "--since", tomorrow)


# --- registration


def test_shipped_hooks_register_usage_and_never_fail_the_host(tmp_path):
    text = (data_root() / "hooks/hooks.json").read_text()
    assert HOSTS["claude"].usage.registered(text)
    for event in ("Stop", "SubagentStop", "SessionEnd"):
        (entry,) = json.loads(text)["hooks"][event]
        command = entry["hooks"][0]["command"]
        done = subprocess.run(
            [shutil.which("sh"), "-c", command], input="{}", text=True, env={"PATH": str(tmp_path)}
        )
        assert done.returncode == 0


def test_doctor_reports_settings_that_have_the_guard_alone(project):
    hooks = json.loads((data_root() / "hooks/hooks.json").read_text())["hooks"]
    settings = project / ".claude/settings.json"
    settings.parent.mkdir()

    def level(kept):
        settings.write_text(json.dumps({"hooks": kept}))
        found = run_doctor(project, which=lambda name: name if name == "claude" else None)
        return next(f.level for f in found if f.check == "usage")

    assert level({"PreToolUse": hooks["PreToolUse"]}) == "warn"
    assert level(hooks) == "ok"

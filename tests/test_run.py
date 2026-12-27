import json
import sys
import types

import pytest
from helpers import commit, py, run

from gatejigi.agent.commands import build_system, run_task
from gatejigi.agent.loop import Reply, ToolCall, run_loop
from gatejigi.agent.prices import load_prices, request_cost
from gatejigi.agent.tools import Toolbox
from gatejigi.cli import main
from gatejigi.errors import GatejigiError
from gatejigi.hosts import anthropic_api

OK = py("pass")
NO_USAGE = {}


def reply(*calls, text="", stop=None, usage=NO_USAGE):
    stop = stop or ("tool_use" if calls else "end_turn")
    made = tuple(ToolCall(f"id{i}", name, args) for i, (name, args) in enumerate(calls))
    return Reply(
        content=[text], texts=(text,) if text else (), calls=made, stop_reason=stop, usage=usage
    )


class Script:
    """A provider that answers from a list and keeps what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []

    def send(self, system, messages, tools):
        self.sent.append((system, [dict(m) for m in messages], tools))
        return self.replies.pop(0)


def results(script, turn):
    """The tool results sent with request number `turn` (1 is the task alone)."""
    return script.sent[turn - 1][1][-1]["content"]


def box(project, approve=lambda reason: False):
    return Toolbox(project, approve)


def go(project, script, **kw):
    return run_loop(script, box(project, **kw), "system", "task", max_turns=10)


def test_tool_results_go_back_in_one_message_and_the_run_ends_on_end_turn(project):
    (project / "a.txt").write_text("one\ntwo\n")
    script = Script(
        reply(("read_file", {"path": "a.txt"}), ("list_files", {})),
        reply(text="done"),
    )
    result = go(project, script)
    assert (result.status, result.turns) == ("done", 2)
    first, second = results(script, 2)
    assert first["tool_use_id"] == "id0" and "1\tone" in first["content"]
    assert second["tool_use_id"] == "id1" and "a.txt" in second["content"]
    assert result.tools == {"read_file": 1, "list_files": 1}


def test_usage_adds_up_across_turns(project):
    script = Script(
        reply(("list_files", {}), usage={"input_tokens": 10, "output_tokens": 3}),
        reply(text="ok", usage={"input_tokens": 7, "cache_read_input_tokens": 5}),
    )
    usage = go(project, script).usage
    assert (usage["input_tokens"], usage["output_tokens"]) == (17, 3)
    assert usage["cache_read_input_tokens"] == 5


@pytest.mark.parametrize(
    ("stop", "status"), [("refusal", "refused"), ("max_tokens", "truncated"), ("other", "stopped")]
)
def test_a_reply_that_did_not_end_to_call_tools_runs_none(project, stop, status):
    script = Script(reply(("write_file", {"path": "x.txt", "content": "x"}), stop=stop))
    result = go(project, script)
    assert result.status == status and not (project / "x.txt").exists()
    assert result.tools == {}


def test_the_turn_limit_stops_a_run_that_never_ends(project):
    script = Script(*[reply(("list_files", {})) for _ in range(3)])
    result = run_loop(script, box(project), "s", "t", max_turns=3)
    assert (result.status, result.turns) == ("turn-limit", 3)


def test_secret_file_is_refused_to_read_and_skipped_by_search(project):
    (project / ".env").write_text("TOKEN=hunter2\n")
    (project / "notes.txt").write_text("hunter2 here\n")
    script = Script(
        reply(("read_file", {"path": ".env"}), ("search", {"pattern": "hunter2"})),
        reply(text="x"),
    )
    result = go(project, script)
    read, search = results(script, 2)
    assert read["is_error"] and "hunter2" not in read["content"]
    assert "notes.txt:1" in search["content"] and ".env" not in search["content"]
    assert result.refused == 1


def test_command_that_reads_a_secret_file_is_refused(project):
    (project / ".env").write_text("TOKEN=hunter2\n")
    script = Script(reply(("run_command", {"command": "cat .env"})), reply(text="x"))
    go(project, script)
    (only,) = results(script, 2)
    assert only["is_error"] and "hunter2" not in only["content"]


@pytest.mark.parametrize("path", ["../outside.txt", "/tmp/gatejigi-outside.txt"])  # noqa: S108
def test_paths_outside_the_project_are_refused(project, path):
    script = Script(
        reply(("write_file", {"path": path, "content": "x"}), ("read_file", {"path": path})),
        reply(text="x"),
    )
    go(project, script)
    assert all(r["is_error"] and "프로젝트 밖" in r["content"] for r in results(script, 2))
    assert not (project.parent / "outside.txt").exists()


def test_symlink_out_of_the_project_is_refused(project, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "f.txt"
    outside.write_text("x")
    (project / "link.txt").symlink_to(outside)
    script = Script(reply(("write_file", {"path": "link.txt", "content": "y"})), reply(text="x"))
    go(project, script)
    assert results(script, 2)[0]["is_error"] and outside.read_text() == "x"


def test_criteria_file_change_waits_for_a_person(project):
    (project / "gatejigi.toml").write_text("# old\n")
    call = ("write_file", {"path": "gatejigi.toml", "content": "# new\n"})
    asked = []

    script = Script(reply(call), reply(text="x"))
    result = go(project, script, approve=lambda reason: asked.append(reason) or False)
    assert asked and results(script, 2)[0]["is_error"] and result.refused == 1
    assert (project / "gatejigi.toml").read_text() == "# old\n"

    script = Script(reply(call), reply(text="x"))
    result = go(project, script, approve=lambda reason: True)
    assert (project / "gatejigi.toml").read_text() == "# new\n" and result.refused == 0


def test_push_without_evidence_is_refused_by_the_gate(project):
    run(project, "checkout", "-q", "-b", "main")
    (project / "gatejigi.toml").write_text(
        f'[project]\nbase = "main"\n[checks.static]\nargv = {OK}\n[checks.unit]\nargv = {OK}\n'
    )
    commit(project)
    run(project, "checkout", "-q", "-b", "feat/x")
    (project / "a.py").write_text("x = 1\n")
    commit(project)
    asked = []
    script = Script(reply(("run_command", {"command": "git push origin feat/x"})), reply(text="x"))
    go(project, script, approve=lambda reason: asked.append(reason) or True)
    (only,) = results(script, 2)
    assert only["is_error"] and "gate: 실패" in only["content"] and not asked


def test_command_does_not_see_the_api_credentials(project, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-value")
    monkeypatch.setenv("KEPT", "kept-value")
    command = "echo key=[$ANTHROPIC_API_KEY] kept=[$KEPT]; exit 3"
    script = Script(reply(("run_command", {"command": command})), reply(text="x"))
    go(project, script)
    (only,) = results(script, 2)
    assert "종료 코드 3" in only["content"] and "key=[] kept=[kept-value]" in only["content"]
    assert not only["is_error"]


def test_command_past_its_time_limit_is_stopped(project):
    script = Script(
        reply(("run_command", {"command": "sleep 30", "timeout_sec": 1})), reply(text="x")
    )
    go(project, script)
    assert "시간 초과" in results(script, 2)[0]["content"]


def test_edit_needs_exactly_one_match(project):
    (project / "a.txt").write_text("x x\n")
    script = Script(
        reply(("edit_file", {"path": "a.txt", "old": "x", "new": "y"})),
        reply(("edit_file", {"path": "a.txt", "old": "x x", "new": "y"})),
        reply(text="x"),
    )
    go(project, script)
    assert results(script, 2)[0]["is_error"] and "2번" in results(script, 2)[0]["content"]
    assert (project / "a.txt").read_text() == "y\n"


def test_long_file_is_read_in_parts_and_says_so(project):
    (project / "a.txt").write_text("".join(f"line{i}\n" for i in range(1, 11)))
    script = Script(
        reply(("read_file", {"path": "a.txt", "offset": 3, "limit": 2})), reply(text="x")
    )
    go(project, script)
    content = results(script, 2)[0]["content"]
    assert "3\tline3\n4\tline4" in content and "offset=5" in content and "line5" not in content


def test_bad_input_is_an_error_the_model_can_read(project):
    script = Script(
        reply(
            ("read_file", {"path": 3}),
            ("search", {"pattern": "("}),
            ("nope", {}),
            ("read_file", {"path": "missing.txt"}),
        ),
        reply(text="x"),
    )
    assert go(project, script).status == "done"
    assert all(r["is_error"] for r in results(script, 2))


def test_ignored_files_are_not_listed(project):
    (project / ".gitignore").write_text("build/\n")
    (project / "build").mkdir()
    (project / "build" / "out.txt").write_text("x")
    (project / "src.py").write_text("x")
    script = Script(reply(("list_files", {"pattern": "**/*"})), reply(text="x"))
    go(project, script)
    content = results(script, 2)[0]["content"]
    assert "src.py" in content and "out.txt" not in content


def test_system_prompt_names_installed_skills_and_project_rules(project):
    skill = project / ".claude" / "skills" / "work"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: work\ndescription: 작업 진행\n---\nbody\n")
    (project / "AGENTS.md").write_text("테스트는 pytest 로 실행\n")
    system = build_system(project)
    assert "work: 작업 진행 (.claude/skills/work/SKILL.md)" in system
    assert "테스트는 pytest 로 실행" in system and "body" not in system


def test_record_holds_cost_and_no_content(project):
    (project / "a.txt").write_text("file-body-marker\n")
    script = Script(
        reply(("read_file", {"path": "a.txt"}), usage={"input_tokens": 4, "output_tokens": 2}),
        reply(text="answer-marker"),
    )
    meta = {"provider": "anthropic", "model": "m", "effort": "high"}
    result, path = run_task(project, script, "task-marker", meta, max_turns=5)
    text = path.read_text()
    record = json.loads(text)
    assert path.parent == project / ".gatejigi" / "runs" and result.status == "done"
    assert (record["model"], record["turns"], record["status"]) == ("m", 2, "done")
    assert record["usage"]["input_tokens"] == 4 and record["tools"] == {"read_file": 1}
    assert not any(m in text for m in ("task-marker", "answer-marker", "file-body-marker"))


MODEL = {"provider": "anthropic", "model": "claude-opus-5-5", "effort": "high"}
MILLION = {"input_tokens": 1_000_000}  # 4 dollars on this model


def test_the_cost_limit_stops_before_the_next_request(project):
    script = Script(*[reply(("list_files", {}), usage=MILLION) for _ in range(5)])
    result, path = run_task(project, script, "t", MODEL, max_turns=5, max_cost_usd=8)
    assert (result.status, result.turns, len(script.sent)) == ("cost-limit", 2, 2)
    record = json.loads(path.read_text())
    assert (record["status"], record["cost_usd"]) == ("cost-limit", 8.0)


def test_a_run_that_finishes_on_its_last_request_is_done(project):
    script = Script(reply(text="ok", usage=MILLION))
    result, _ = run_task(project, script, "t", MODEL, max_turns=5, max_cost_usd=1)
    assert result.status == "done"


def test_a_model_without_a_price_runs_but_takes_no_cost_limit(project):
    meta = {**MODEL, "model": "unlisted"}
    result, path = run_task(project, Script(reply(text="ok")), "t", meta, max_turns=5)
    assert result.status == "done" and json.loads(path.read_text())["cost_usd"] is None
    script = Script(reply(text="ok"))
    with pytest.raises(GatejigiError, match="unlisted"):
        run_task(project, script, "t", meta, max_turns=5, max_cost_usd=1)
    assert script.sent == []


def test_each_kind_of_token_and_a_long_prompt_have_their_own_price():
    prices = load_prices()
    usage = {
        "input_tokens": 1_000_000,
        "cache_creation_input_tokens": 1_000_000,
        "cache_read_input_tokens": 1_000_000,
        "output_tokens": 1_000_000,
    }
    assert request_cost(prices["claude-opus-5-5"], usage) == pytest.approx(4 + 5 + 0.2 + 20)
    haiku = prices["claude-haiku-5-5"]
    assert request_cost(haiku, {"input_tokens": 100_000}) == pytest.approx(0.01)
    long = {"input_tokens": 1, "cache_read_input_tokens": 100_000}
    assert request_cost(haiku, long) == pytest.approx((0.5 + 100_000 * 0.05) / 1_000_000)


def test_the_default_and_fallback_models_have_a_price():
    assert {anthropic_api.DEFAULT_MODEL, *anthropic_api.FALLBACK_MODELS} <= set(load_prices())


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf"])
def test_a_cost_limit_must_be_a_positive_number(project, value, capsys):
    assert main(["run", "t", "--root", str(project), f"--max-cost-usd={value}"]) != 0
    assert "--max-cost-usd" in capsys.readouterr().err


def test_failed_run_still_leaves_a_record(project):
    class Broken:
        def send(self, system, messages, tools):
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        run_task(project, Broken(), "t", {"model": "m"}, max_turns=5)
    (path,) = (project / ".gatejigi" / "runs").iterdir()
    assert json.loads(path.read_text())["status"] == "error"


def test_run_without_the_sdk_says_how_to_install_it(project, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "anthropic", None)
    assert main(["run", "--root", str(project), "do it"]) == 1
    assert "gatejigi[api]" in capsys.readouterr().err


def test_run_needs_a_task(project, capsys):
    assert main(["run", "--root", str(project)]) == 1
    assert "작업 내용 필요" in capsys.readouterr().err


def fake_sdk(message, seen):
    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get_final_message(self):
            return message

    def stream(**kwargs):
        seen.append(kwargs)
        return Stream()

    class Error(Exception):
        pass

    sdk = types.ModuleType("anthropic")
    messages = types.SimpleNamespace(stream=stream)
    sdk.Anthropic = lambda: types.SimpleNamespace(beta=types.SimpleNamespace(messages=messages))
    for name in (
        "AuthenticationError",
        "PermissionDeniedError",
        "NotFoundError",
        "RateLimitError",
        "BadRequestError",
        "APIStatusError",
        "APIConnectionError",
        "AnthropicError",
    ):
        setattr(sdk, name, type(name, (Error,), {}))
    return sdk


def test_api_reply_is_read_by_block_type_and_sent_back_whole(monkeypatch):
    ns = types.SimpleNamespace
    blocks = [
        ns(type="thinking", thinking=""),
        ns(type="text", text="hello"),
        ns(type="tool_use", id="t1", name="read_file", input={"path": "a"}),
    ]
    message = ns(
        content=blocks,
        stop_reason="tool_use",
        model="claude-opus-5-5",
        usage=ns(input_tokens=5, output_tokens=2, cache_read_input_tokens=None),
    )
    seen = []
    monkeypatch.setitem(sys.modules, "anthropic", fake_sdk(message, seen))
    provider = anthropic_api.AnthropicProvider("claude-opus-5-5", "high")
    got = provider.send("sys", [{"role": "user", "content": "t"}], [])
    assert got.content is blocks and got.texts == ("hello",)
    assert got.calls == (ToolCall("t1", "read_file", {"path": "a"}),)
    assert got.usage["input_tokens"] == 5 and got.usage["cache_read_input_tokens"] == 0
    assert seen[0]["fallbacks"] == "default" and seen[0]["output_config"] == {"effort": "high"}

    anthropic_api.AnthropicProvider("some-other-model", "low").send("s", [], [])
    assert "fallbacks" not in seen[1] and "betas" not in seen[1]

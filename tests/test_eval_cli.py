"""`gatejigi eval` with the host command faked: no model, no network."""

import json
import stat

import pytest
from helpers import commit, publish

from gatejigi.cli import main
from gatejigi.errors import GatejigiError
from gatejigi.evals import commands
from gatejigi.evals.baseline import (
    Baseline,
    exit_code,
    judge,
    parse_baseline,
    update_baseline,
)
from gatejigi.evals.compare import Difference, compare, recommend
from gatejigi.evals.grade import CaseScore
from gatejigi.hosts import HOSTS
from gatejigi.hosts.base import EvalRequest

CODEC = HOSTS["claude"].evals


def score(name, *runs, failed=(), errors=0):
    return CaseScore(name, round(sum(runs) / len(runs), 4), tuple(runs), tuple(failed), errors)


def baseline(**cases):
    return Baseline(0.15, {k: {"score": v, "runs": 3} for k, v in cases.items()})


# --- judging


def test_drop_beyond_the_allowance_regresses_and_inside_it_passes():
    verdicts = judge(
        [score("a", 1, 1, 0.6), score("b", 1, 0, 1)], baseline(a=1.0, b=1.0), ["a", "b"]
    )
    assert [(v.name, v.status) for v in verdicts] == [("a", "passed"), ("b", "regressed")]
    assert exit_code(verdicts) == 1


def test_no_baseline_or_too_few_runs_is_unjudged_not_passed():
    verdicts = judge([score("a", 1, 1, 1), score("b", 0.0)], baseline(b=1.0), ["a", "b", "c"])
    assert {v.name: v.status for v in verdicts} == {
        "a": "unjudged",
        "b": "unjudged",
        "c": "unjudged",
    }
    assert "기준선 없음" in verdicts[0].note and "3회 미만" in verdicts[1].note
    assert verdicts[2].note == "실행되지 않음"
    assert exit_code(verdicts) == 2


def test_all_within_allowance_exits_zero_and_notes_failures_and_model():
    base = Baseline(0.15, {"a": {"score": 0.5, "runs": 3, "model": "m1"}})
    verdicts = judge([score("a", 1, 1, 1, failed=("behavior",), errors=1)], base, ["a"], "m2")
    assert exit_code(verdicts) == 0
    note = verdicts[0].note
    assert "기준선 갱신 검토" in note and "m1" in note and "behavior" in note and "1회" in note


def test_baseline_file_errors_are_one_line():
    assert parse_baseline(None).cases == {}
    for text in ("{", '{"schema": 2, "cases": {}}', '{"schema": 1, "cases": {"a": {}}}'):
        with pytest.raises(GatejigiError):
            parse_baseline(text)


def test_baseline_update_keeps_other_cases_and_refuses_short_runs(tmp_path):
    path = tmp_path / "baseline.json"
    path.write_text(
        json.dumps({"schema": 1, "allowed_drop": 0.2, "cases": {"z": {"score": 1, "runs": 3}}})
    )
    update_baseline(path, [score("a", 1, 0.5, 1)], "", "h", "1.0")
    saved = json.loads(path.read_text())
    assert list(saved["cases"]) == ["a", "z"] and saved["allowed_drop"] == 0.2
    assert saved["cases"]["a"] == {
        "score": 0.8333, "runs": 3, "model": "default", "host": "h", "host_version": "1.0",
    }  # fmt: skip
    with pytest.raises(GatejigiError, match="3회 미만"):
        update_baseline(path, [score("b", 1.0)], "", "h", "1.0")
    with pytest.raises(GatejigiError):
        update_baseline(path, [score("b", 1, 1, 0, errors=1)], "", "h", "1.0")


# --- the host codec


def test_host_arguments_keep_reports_local_and_never_skip_approval(tmp_path):
    argv = CODEC.argv(
        EvalRequest(tmp_path, tmp_path / "o", tags=("a", "b"), case="x*", runs=3, model="m",
                    max_cost_usd=5)
    )  # fmt: skip
    assert argv[:3] == ["plugin", "eval", str(tmp_path)]
    assert "--no-publish" in argv and "--publish-report" not in argv
    assert not [a for a in argv if "dangerously" in a or "bypass" in a]
    assert argv[argv.index("--ablation") + 1] == "none"
    assert argv[argv.index("--max-cost-usd") + 1] == "5"
    assert [argv[i + 1] for i, a in enumerate(argv) if a == "--tag"] == ["a", "b"]
    tools = argv[argv.index("--allow-tools") + 1 : argv.index("--allow-tools") + 4]
    assert tools == ["Bash", "Write", "Edit"] and "WebFetch" not in argv
    assert "--runs" not in CODEC.argv(EvalRequest(tmp_path, tmp_path))


def host_result(cases, cost=0.5, partial=False):
    return {
        "schemaVersion": 1,
        "claudeVersion": "9.9.9",
        "costUsd": cost,
        "partial": partial,
        "suite": {"modelOverride": None, "futureField": 1},
        "cases": [
            {
                "name": name,
                "dir": f"evals/{name}",
                "arms": {
                    "with": [
                        {
                            "score": 1,
                            "error": error,
                            "tracePath": trace,
                            "graders": [
                                {"name": "g", "weight": 1, "passed": ok, "scored": True},
                                {"name": "fired", "weight": 5, "passed": False, "scored": False},
                            ],
                        }
                        for ok, error, trace in runs
                    ],
                    "without": [{"graders": [{"name": "g", "weight": 1, "passed": False}]}],
                },
            }
            for name, runs in cases.items()
        ],
    }


def test_result_is_read_from_the_plugin_arm_and_unscored_graders_are_left_out():
    report = CODEC.parse(
        host_result({"a": [(True, None, "/t/out/trace.jsonl"), (False, "boom", "")]})
    )
    runs = report.cases[0].runs
    assert runs[0].graders == (("g", 1.0, True),) and runs[0].trace == "/t/out/trace.jsonl"
    assert runs[1].error == "boom" and report.host_version == "9.9.9" and report.cost_usd == 0.5
    assert CODEC.parse(host_result({}, partial=True)).partial
    with pytest.raises(GatejigiError, match="형식"):
        CODEC.parse({"cases": [{"name": "a"}]})


def kept_run(tmp_path, name="e-1"):
    kept = tmp_path / name
    workspace = kept / "sealed/home/cwd"
    workspace.mkdir(parents=True)
    (kept / "out").mkdir()
    (kept / "out/trace.jsonl").write_text("{}\n")
    (workspace / "f.txt").write_text("x")
    (kept / "sealed").chmod(0)
    kept.chmod(stat.S_IRUSR | stat.S_IXUSR)
    return kept


def test_kept_run_folder_is_opened_and_discarded(tmp_path):
    kept = kept_run(tmp_path)
    trace = str(kept / "out/trace.jsonl")
    assert (CODEC.workspace(trace) / "f.txt").read_text() == "x"
    CODEC.discard(trace)
    assert not kept.exists()


def test_unknown_layout_is_never_opened_or_removed(tmp_path):
    other = tmp_path / "other"
    (other / "out").mkdir(parents=True)
    (other / "out/trace.jsonl").write_text("")
    (other / "keep.txt").write_text("mine")
    for trace in ("", str(other / "out/trace.jsonl"), str(other / "keep.txt")):
        assert CODEC.workspace(trace) is None
        CODEC.discard(trace)
    assert (other / "keep.txt").read_text() == "mine"


# --- the command


@pytest.fixture
def plugin(project, monkeypatch):
    """A plugin repository with two cases; one has a code check on the files left."""
    for name, tags in (("one", "skill-tdd"), ("two", "hooks")):
        folder = project / "evals" / name
        folder.mkdir(parents=True)
        (folder / "case.yaml").write_text(f"name: {name}\ntags: [{tags}]\n")
    (project / "evals/one/checks.json").write_text(
        json.dumps({"checks": [{"name": "has-file", "argv": ["test", "-f", "{workspace}/f.txt"]}]})
    )
    (project / ".gitignore").write_text(".gatejigi/\n")
    monkeypatch.setattr(commands.shutil, "which", lambda name: f"/bin/{name}")
    return project


def fake_host(monkeypatch, result, code=0):
    calls = []

    def execute(argv, cwd):
        calls.append(argv)
        if result is not None:
            target = argv[argv.index("--json") + 1]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(result, handle)
        return code

    monkeypatch.setattr(commands, "execute", execute)
    return calls


def write_baseline(project, **cases):
    doc = {
        "schema": 1,
        "allowed_drop": 0.15,
        "cases": {k: {"score": v, "runs": 3} for k, v in cases.items()},
    }
    (project / "evals/baseline.json").write_text(json.dumps(doc))


def three(ok=True, trace=""):
    return [(ok, None, trace)] * 3


def test_run_passes_when_scores_hold(plugin, monkeypatch, capsys, tmp_path):
    traces = [str(kept_run(tmp_path, f"e-{i}") / "out/trace.jsonl") for i in range(3)]
    write_baseline(plugin, one=1.0, two=1.0)
    result = host_result({"one": [(True, None, t) for t in traces], "two": three()})
    calls = fake_host(monkeypatch, result)
    assert main(["eval", "run", "--root", str(plugin), "--max-cost-usd", "5"]) == 0
    out = capsys.readouterr().out
    assert "[통과] one 1.00 (기준 1.00, 3회)" in out and "평가 판정: 통과" in out
    assert calls[0][0] == "claude" and "--max-cost-usd" in calls[0]
    assert not any((tmp_path / f"e-{i}").exists() for i in range(3))  # kept folders removed
    saved = next((plugin / ".gatejigi/evals").glob("*/result.json"))
    assert json.loads(saved.read_text())["cases"]["one"]["run_scores"] == [1.0, 1.0, 1.0]


def test_run_fails_when_a_code_check_fails_on_the_files_left(plugin, monkeypatch, capsys, tmp_path):
    write_baseline(plugin, one=1.0, two=1.0)
    # The host's own grader passed, but the run left no workspace for the code check.
    fake_host(monkeypatch, host_result({"one": three(), "two": three()}))
    assert main(["eval", "run", "--root", str(plugin)]) == 1
    out = capsys.readouterr().out
    assert "[하락] one 0.50" in out and "has-file" in out and "[통과] two" in out


def test_run_without_baseline_is_incomplete(plugin, monkeypatch, capsys):
    fake_host(monkeypatch, host_result({"one": three(), "two": three()}))
    assert main(["eval", "run", "--root", str(plugin), "--tag", "hooks"]) == 2
    out = capsys.readouterr().out
    assert "[판정 불가] two" in out and "기준선 없음" in out and "미완" in out


def test_errored_runs_count_as_zero_and_a_stopped_run_is_incomplete(plugin, monkeypatch, capsys):
    write_baseline(plugin, two=1.0)
    runs = [(True, None, ""), (True, "timeout", ""), (True, None, "")]
    fake_host(monkeypatch, host_result({"two": runs}, partial=True), code=2)
    assert main(["eval", "run", "--root", str(plugin), "--tag", "hooks"]) == 1
    out = capsys.readouterr().out
    assert "[하락] two 0.67" in out and "끝나지 못한 실행 1회" in out and "중간에 멈춤" in out


def test_reasons_of_unfinished_runs_are_printed_once_with_their_count(plugin, monkeypatch, capsys):
    write_baseline(plugin, one=1.0, two=1.0)
    boom = "sandbox missing\n::error::forged \x1b[31m" + "x" * 900
    one, two = [(True, boom, "")] * 3, [(True, boom, ""), (True, "timeout", ""), (True, None, "")]
    fake_host(monkeypatch, host_result({"one": one, "two": two}))
    assert main(["eval", "run", "--root", str(plugin)]) == 1
    lines = capsys.readouterr().out.splitlines()
    reasons = [line for line in lines if line.startswith("끝나지 못한 이유")]
    assert len(reasons) == 2 and "(4회): sandbox missing" in reasons[0]
    assert reasons[1] == "끝나지 못한 이유 (1회): timeout"
    # The text comes from a run: it must not start a workflow command or fill the log.
    assert not [line for line in lines if line.startswith("::")]
    assert "\x1b" not in reasons[0] and len(reasons[0]) < 600


def test_case_whose_runs_all_failed_to_finish_is_unjudged(plugin, monkeypatch, capsys):
    write_baseline(plugin, two=1.0)
    fake_host(monkeypatch, host_result({"two": [(True, "no sandbox", "")] * 3}))
    assert main(["eval", "run", "--root", str(plugin), "--tag", "hooks"]) == 2
    out = capsys.readouterr().out
    assert "[판정 불가] two" in out and "하락" not in out and "미완" in out


def test_case_the_host_did_not_run_is_incomplete(plugin, monkeypatch, capsys):
    write_baseline(plugin, one=1.0, two=1.0)
    fake_host(monkeypatch, host_result({"two": three()}))
    assert main(["eval", "run", "--root", str(plugin)]) == 2
    assert "[판정 불가] one 0.00" in capsys.readouterr().out


def test_missing_result_and_missing_executable_are_errors(plugin, monkeypatch, capsys):
    fake_host(monkeypatch, None, code=1)
    assert main(["eval", "run", "--root", str(plugin)]) == 1
    assert "결과를 남기지 않음" in capsys.readouterr().err
    monkeypatch.setattr(commands.shutil, "which", lambda name: None)
    assert main(["eval", "run", "--root", str(plugin)]) == 1
    assert "실행 파일 없음" in capsys.readouterr().err
    assert main(["eval", "run", "--root", str(plugin), "--tag", "nothing"]) == 1


def test_write_baseline_records_measured_cases_only_from_full_runs(plugin, monkeypatch, capsys):
    fake_host(monkeypatch, host_result({"two": three()}))
    assert main(["eval", "run", "--root", str(plugin), "--tag", "hooks", "--write-baseline"]) == 0
    saved = json.loads((plugin / "evals/baseline.json").read_text())
    assert (
        saved["cases"]["two"]["score"] == 1.0 and saved["cases"]["two"]["host_version"] == "9.9.9"
    )
    fake_host(monkeypatch, host_result({"two": three()[:1]}))
    args = ["eval", "run", "--root", str(plugin), "--tag", "hooks", "--write-baseline"]
    assert main(args) == 1
    assert "3회 미만" in capsys.readouterr().err


def test_changed_runs_only_cases_of_changed_skills_against_the_base_baseline(
    plugin, monkeypatch, capsys
):
    write_baseline(plugin, one=1.0, two=1.0)
    publish(plugin)
    calls = fake_host(monkeypatch, host_result({"one": three(), "two": three()}))
    assert main(["eval", "run", "--root", str(plugin), "--changed"]) == 0
    assert "평가 대상 변경 없음" in capsys.readouterr().out and calls == []

    (plugin / "skills/tdd").mkdir(parents=True)
    (plugin / "skills/tdd/SKILL.md").write_text("changed\n")
    (plugin / "skills/new").mkdir()
    (plugin / "skills/new/SKILL.md").write_text("new\n")
    # Lowering the bar in the same change does not help: the base file is the one judged against.
    write_baseline(plugin, one=0.0, two=0.0)
    commit(plugin)
    assert main(["eval", "run", "--root", str(plugin), "--changed"]) == 1
    out = capsys.readouterr().out
    tags = [calls[0][i + 1] for i, a in enumerate(calls[0]) if a == "--tag"]
    assert tags == ["skill-new", "skill-tdd"]
    assert "[하락] one 0.50 (기준 1.00" in out
    assert "사람 확인 필요: evals/baseline.json 변경" in out
    assert "태그 skill-new 에 연결된 케이스 없음" in out


def test_check_judges_a_saved_result_without_running_anything(
    plugin, monkeypatch, capsys, tmp_path
):
    write_baseline(plugin, two=1.0)
    calls = fake_host(monkeypatch, host_result({"two": three()}))
    out_file = tmp_path / "r.json"
    args = ["eval", "run", "--root", str(plugin), "--tag", "hooks", "--out", str(out_file)]
    assert main(args) == 0
    calls.clear()
    assert main(["eval", "check", "--root", str(plugin), "--result", str(out_file)]) == 0
    assert main(["eval", "check", "--root", str(plugin), "--result", str(out_file),
                 "--allowed-drop", "0"]) == 0  # fmt: skip
    assert calls == []
    assert main(["eval", "check", "--root", str(plugin)]) == 1
    assert main(["eval", "check", "--root", str(plugin), "--result", str(tmp_path / "no")]) == 1


# --- comparing two versions of the instructions


def arms(monkeypatch, *results):
    """The host answers with one result per call; records what each plugin folder held."""
    seen, queue = [], list(results)

    def execute(argv, cwd):
        skill = cwd / "skills/tdd/SKILL.md"
        case = cwd / "evals/one/case.yaml"
        seen.append((argv, skill.read_text() if skill.is_file() else None, case.read_text()))
        with open(argv[argv.index("--json") + 1], "w", encoding="utf-8") as handle:
            json.dump(queue.pop(0), handle)
        return 0

    monkeypatch.setattr(commands, "execute", execute)
    return seen


@pytest.fixture
def changed_plugin(plugin):
    (plugin / "evals/one/checks.json").unlink()
    (plugin / "skills/tdd").mkdir(parents=True)
    (plugin / "skills/tdd/SKILL.md").write_text("a\nb\nc\n")
    publish(plugin)
    (plugin / "skills/tdd/SKILL.md").write_text("a\nB\nc\n")
    (plugin / "evals/one/case.yaml").write_text("name: one\ntags: [skill-tdd]\n# new task\n")
    return plugin


def test_compare_runs_the_present_cases_against_both_versions(changed_plugin, monkeypatch, capsys):
    before = host_result({"one": three(False)}, cost=2.0)
    seen = arms(monkeypatch, before, host_result({"one": three()}, cost=1.0))
    args = ["eval", "compare", "--root", str(changed_plugin), "--max-cost-usd", "5"]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert [skill for _, skill, _ in seen] == ["a\nb\nc\n", "a\nB\nc\n"]
    assert all("# new task" in case for _, _, case in seen)
    budgets = [argv[argv.index("--max-cost-usd") + 1] for argv, _, _ in seen]
    assert budgets == ["5", "3"]  # the second side gets what the first one left
    assert "[나아짐] one 전 0.00" in out and "g: 통과 0회 → 3회" in out
    assert "권고: 채택" in out and "비용 $3.00" in out and "음성 대조 없음" in out
    saved = json.loads(next((changed_plugin / ".gatejigi/evals").glob("*/result.json")).read_text())
    assert saved["cases"]["one"]["status"] == "better"
    assert (changed_plugin / "skills/tdd/SKILL.md").read_text() == "a\nB\nc\n"


def test_compare_can_take_lines_out_of_the_present_tree(changed_plugin, monkeypatch, capsys):
    drop = "skills/tdd/SKILL.md:2-3"
    seen = arms(monkeypatch, host_result({"one": three()}), host_result({"one": three(False)}))
    assert main(["eval", "compare", "--root", str(changed_plugin), "--drop", drop]) == 1
    assert [skill for _, skill, _ in seen] == ["a\nB\nc\n", "a\n"]
    out = capsys.readouterr().out
    assert f"비교: {drop} 제거" in out and "[나빠짐] one" in out and "권고: 기각" in out
    seen = arms(monkeypatch, host_result({"one": three()}), host_result({"one": three()}))
    assert main(["eval", "compare", "--root", str(changed_plugin), "--drop", "skills/tdd"]) == 2
    assert [skill for _, skill, _ in seen] == ["a\nB\nc\n", None]


@pytest.mark.parametrize(
    "extra",
    [
        ["--drop", "skills/tdd/SKILL.md:9"],
        ["--drop", "skills/tdd/SKILL.md:2-1"],
        ["--drop", "skills/none.md"],
        ["--drop", "../outside"],
        ["--drop", "evals/one/case.yaml"],
        ["--drop", "skills/tdd", "--base", "origin/main"],
        ["--base", "no-such-revision"],
        ["--case", "no-such-case"],
    ],
)
def test_compare_refuses_what_it_cannot_compare(changed_plugin, monkeypatch, capsys, extra):
    seen = arms(monkeypatch)
    assert main(["eval", "compare", "--root", str(changed_plugin), *extra]) == 1
    assert capsys.readouterr().err.startswith("오류:") and seen == []


def test_compare_without_instruction_changes_asks_for_a_case(plugin, monkeypatch, capsys):
    publish(plugin)
    seen = arms(monkeypatch)
    assert main(["eval", "compare", "--root", str(plugin)]) == 1
    assert "변경 없음" in capsys.readouterr().err and seen == []


def test_compare_stopped_by_the_host_gives_no_advice(changed_plugin, monkeypatch, capsys):
    stopped = host_result({"one": three()}, partial=True)
    arms(monkeypatch, host_result({"one": three(False)}), stopped)
    assert main(["eval", "compare", "--root", str(changed_plugin)]) == 2
    assert "권고: 미완" in capsys.readouterr().out


def status(before, after):
    return compare([before], [after], ["a"], 0.15)[0].status


def test_no_difference_is_not_the_same_as_not_tested():
    assert status(score("a", 1, 1, 1), score("a", 1, 1, 1)) == "untested"
    assert status(score("a", 0, 0, 0), score("a", 0, 0, 0)) == "untested"
    assert status(score("a", 0.5, 0.5, 0.5), score("a", 0.6, 0.6, 0.6)) == "same"
    assert status(score("a", 0.85, 0.85, 0.85), score("a", 1, 1, 1)) == "same"  # at the margin
    assert status(score("a", 0.5, 0.5, 0.5), score("a", 1, 1, 1)) == "better"
    assert status(score("a", 0, 0), score("a", 1, 1)) == "unjudged"
    assert status(score("a", 0, 0, 0, errors=1), score("a", 1, 1, 1)) == "unjudged"
    assert compare([], [score("a", 1, 1, 1)], ["a"], 0.15)[0].status == "unjudged"


def test_advice_follows_every_case():
    def advice(*statuses):
        return recommend([Difference(s, s, None, None) for s in statuses])

    assert advice("better", "same", "untested") == ("채택", 0)
    assert advice("better", "worse")[0].startswith("일부만 채택") and advice("worse")[1] == 1
    assert advice("same", "untested")[0].startswith("효과 확인 안 됨")
    assert advice("untested")[1] == 2 and advice("better", "unjudged")[1] == 2 and advice()[1] == 2

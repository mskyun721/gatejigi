"""The built-in `claude plugin eval` command: how to call it and how to read what it wrote.

Checked against 2.1.352: case files, the result document, and the folder a run leaves behind
with --keep-temp (`<kept>/out/trace.jsonl`, files under `<kept>/sealed/home/cwd`).
"""

import shutil
import stat
from pathlib import Path

from gatejigi.errors import GatejigiError
from gatejigi.hosts.base import EvalCase, EvalCodec, EvalReport, EvalRequest, EvalRun

RESULT_NAME = "host-result.json"
# Tools a case may be granted. Network tools stay ungranted.
GRANTED_TOOLS = ("Bash", "Write", "Edit")
_TRACE_NAME = "trace.jsonl"
_WORKSPACE = ("sealed", "home", "cwd")


def eval_argv(request: EvalRequest) -> list[str]:
    argv = [
        "plugin",
        "eval",
        str(request.root),
        "--trust-plugin",  # the suite and the plugin are this repository's own files
        "--no-publish",
        "--scaffold",  # fixtures reach the working folder only through each case's script
        "--keep-temp",  # the code checks read the files a run left
        "--ablation",
        "none",
        "--threshold",
        "0",  # the regression decision is made against the baseline, not by the host
        "--json",
        str(request.out_dir / RESULT_NAME),
        "--output-dir",
        str(request.out_dir),
        "--allow-tools",
        *GRANTED_TOOLS,
    ]
    for tag in request.tags:
        argv += ["--tag", tag]
    if request.case:
        argv += ["--case", request.case]
    if request.runs is not None:
        argv += ["--runs", str(request.runs)]
    if request.model:
        argv += ["--model", request.model]
    if request.max_cost_usd is not None:
        argv += ["--max-cost-usd", f"{request.max_cost_usd:g}"]
    return argv


def _run(raw: dict) -> EvalRun:
    graders = tuple(
        (str(g.get("name", "")), float(g.get("weight", 1)), bool(g.get("passed")))
        for g in raw.get("graders") or []
        if isinstance(g, dict) and g.get("scored", True)
    )
    return EvalRun(
        graders, error=str(raw.get("error") or ""), trace=str(raw.get("tracePath") or "")
    )


def parse_result(data: object) -> EvalReport:
    """Read the result document. Only the plugin arm is read; unknown fields are ignored."""
    try:
        cases = tuple(
            EvalCase(
                name=case["name"],
                directory=str(case.get("dir", "")),
                runs=tuple(_run(run) for run in case["arms"]["with"]),
            )
            for case in data["cases"]
        )
        suite = data.get("suite") or {}
        return EvalReport(
            cases=cases,
            host_version=str(data.get("claudeVersion", "")),
            model=str(suite.get("modelOverride") or ""),
            cost_usd=float(data.get("costUsd") or 0),
            partial=str(data.get("partialReason") or ("partial" if data.get("partial") else "")),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise GatejigiError(f"평가 결과 형식을 읽을 수 없음: {type(exc).__name__}: {exc}") from exc


def _kept(trace: str) -> Path | None:
    """The folder kept for one run, only when it has the layout this module knows."""
    path = Path(trace)
    if not trace or path.name != _TRACE_NAME or path.parent.name != "out":
        return None
    kept = path.parent.parent
    return kept if (kept / "sealed").is_dir() and not kept.is_symlink() else None


def workspace(trace: str) -> Path | None:
    kept = _kept(trace)
    if kept is None:
        return None
    # The host seals what the run wrote (mode 000); reading it needs the owner bits back.
    for folder in (kept, kept / "sealed"):
        folder.chmod(stat.S_IRWXU)
    found = kept.joinpath(*_WORKSPACE)
    return found if found.is_dir() and not found.is_symlink() else None


def discard(trace: str) -> None:
    kept = _kept(trace)
    if kept is None:
        return
    for folder in (kept, kept / "sealed"):
        folder.chmod(stat.S_IRWXU)
    for path in kept.rglob("*"):
        if path.is_dir() and not path.is_symlink():
            path.chmod(stat.S_IRWXU)
    shutil.rmtree(kept, ignore_errors=True)


EVALS = EvalCodec(
    argv=eval_argv,
    result_name=RESULT_NAME,
    parse=parse_result,
    workspace=workspace,
    discard=discard,
)

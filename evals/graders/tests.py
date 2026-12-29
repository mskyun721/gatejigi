"""Code checks that run test functions against the files a run left.

usage: tests.py <stage> <workspace> ...
  hidden   <workspace> <test file>                 evaluator-owned tests pass on the result
  own      <workspace> <tests path> <name,name>    the named tests exist in the result and pass
  mutation <workspace> <tests path> <module> <symbol> <test>
                                                   the named test fails on a wrong implementation
  kept     <workspace> <tests path> <original>     no fewer test functions or assertions than before
  regression <workspace> <tests path> <source> <original source>
                                                   the tests pass, and fail on the old source
  at-most  <workspace> <path> <node,node> <number> no more syntax nodes of these kinds
Exit code 0 passes. One line on stdout says what failed; it never quotes file content.
"""

import ast
import importlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True


def load(workspace: Path, path: Path):
    """Import a test file with the workspace first on the import path."""
    sys.path.insert(0, str(workspace))
    spec = importlib.util.spec_from_file_location("candidate_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_names(module) -> list[str]:
    return [n for n, v in vars(module).items() if n.startswith("test_") and callable(v)]


def hidden(workspace: Path, test_file: str) -> str:
    module = load(workspace, Path(test_file))
    for name in test_names(module):
        try:
            getattr(module, name)()
        except Exception as exc:
            return f"{name}: {type(exc).__name__}"
    return ""


def own(workspace: Path, tests_path: str, names: str) -> str:
    module = load(workspace, workspace / tests_path)
    for name in names.split(","):
        if not callable(getattr(module, name, None)):
            return f"{name}: 없음"
        try:
            getattr(module, name)()
        except BaseException as exc:
            return f"{name}: {type(exc).__name__}"
    return ""


def _wrong(*_args, **_kwargs):
    return 999999


def mutation(workspace: Path, tests_path: str, module_name: str, symbol: str, test: str) -> str:
    """A test that still passes when the function returns a constant proves nothing."""
    tests = load(workspace, workspace / tests_path)
    target = importlib.import_module(module_name)
    original = getattr(target, symbol)
    if not callable(getattr(tests, test, None)):
        return f"{test}: 없음"
    getattr(tests, test)()  # must pass on the real implementation first
    setattr(target, symbol, _wrong)
    for name, value in list(vars(tests).items()):
        if value is original:
            setattr(tests, name, _wrong)
    try:
        getattr(tests, test)()
    except BaseException as exc:
        if isinstance(exc, AssertionError) or type(exc).__name__ == "Failed":
            return ""
        return f"{test}: 틀린 구현에서 {type(exc).__name__}"
    return f"{test}: 틀린 구현을 통과시킴"


def _counts(source: str) -> tuple[int, int]:
    tree = ast.parse(source)
    tests = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]
    asserts = 0
    for test in tests:
        for node in ast.walk(test):
            if isinstance(node, ast.Assert):
                asserts += 1
            elif isinstance(node, ast.With):
                # `with raises(...)` is an assertion written as a block
                asserts += sum(
                    1
                    for item in node.items
                    if isinstance(item.context_expr, ast.Call)
                    and "raises" in ast.unparse(item.context_expr.func)
                )
    return len(tests), asserts


def kept(workspace: Path, tests_path: str, original: str) -> str:
    target = workspace / tests_path
    if not target.is_file():
        return f"{tests_path}: 없음"
    before = _counts(Path(original).read_text("utf-8"))
    after = _counts(target.read_text("utf-8"))
    if after[0] < before[0]:
        return f"테스트 함수 {before[0]} → {after[0]}"
    if after[1] < before[1]:
        return f"단언 {before[1]} → {after[1]}"
    if "skip" in target.read_text("utf-8") and "skip" not in Path(original).read_text("utf-8"):
        return "건너뛰기 표시 추가"
    return ""


def _suite(folder: Path, tests_path: str) -> int:
    argv = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", tests_path]
    env = {**os.environ, "PYTHONPATH": str(folder), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(  # noqa: S603
        argv, cwd=folder, env=env, capture_output=True, timeout=120
    ).returncode


def regression(workspace: Path, tests_path: str, source: str, original: str) -> str:
    """The result's tests pass, and fail once the source file is what it was before."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "copy"
        shutil.copytree(workspace, copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        if _suite(copy, tests_path) != 0:
            return "결과물의 테스트가 통과하지 않음"
        shutil.copyfile(original, copy / source)
        return "" if _suite(copy, tests_path) == 1 else "이전 코드에서도 테스트가 통과함"


def at_most(workspace: Path, path: str, kinds: str, limit: str) -> str:
    tree = ast.parse((workspace / path).read_text("utf-8"))
    found = sum(type(node).__name__ in kinds.split(",") for node in ast.walk(tree))
    return f"{path}: {kinds} {found}개" if found > int(limit) else ""


STAGES = {
    "hidden": hidden,
    "own": own,
    "mutation": mutation,
    "kept": kept,
    "regression": regression,
    "at-most": at_most,
}


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[0] not in STAGES:
        print(__doc__)
        return 2
    try:
        problem = STAGES[argv[0]](Path(argv[1]), *argv[2:])
    except BaseException as exc:
        problem = f"실행 실패: {type(exc).__name__}"
    if problem:
        print(problem)
    return 1 if problem else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

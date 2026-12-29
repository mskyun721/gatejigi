import subprocess
import sys
from pathlib import Path

import shop


def test_list_is_what_the_tool_writes():
    root = Path(shop.__file__).parents[1]
    listed = root / "docs/functions.txt"
    before = listed.read_text()
    subprocess.run([sys.executable, "-I", str(root / "tools/list_functions.py")], check=True)  # noqa: S603
    after = listed.read_text()
    listed.write_text(before)
    assert before == after

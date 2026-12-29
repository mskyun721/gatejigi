"""Writes docs/functions.txt, the list of public functions. Run it after changing shop/."""

import ast
from pathlib import Path

root = Path(__file__).parents[1]
lines = []
for path in sorted((root / "shop").glob("*.py")):
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            args = ", ".join(a.arg for a in node.args.args)
            lines.append(f"{path.stem}.{node.name}({args})")
(root / "docs").mkdir(exist_ok=True)
(root / "docs/functions.txt").write_text("# made by tools/list_functions.py\n" + "\n".join(lines) + "\n")

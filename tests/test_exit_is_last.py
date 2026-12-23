"""Every test script ends with its ``sys.exit``: a check added below it would never run, and the suite would stay green.
    python3 tests/test_exit_is_last.py receiver"""
import ast
import sys
from pathlib import Path

from chk import check, fails

for path in sorted(Path(__file__).parent.glob("test_*.py")):
    body = ast.parse(path.read_text(encoding="utf-8")).body
    early = [node.lineno for node in body[:-1]
             if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "sys.exit"]
    if early:
        check(False, f"{path.name}: code after sys.exit in line {early[0]}")
check(not fails, "no test has code below its sys.exit")
sys.exit(1 if fails else 0)

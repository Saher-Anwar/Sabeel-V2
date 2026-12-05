"""Every Test ID a test names exists in 07 §4, so a typo cannot pass as coverage."""

import ast
import re
from pathlib import Path

from tests.oracles.catalogue import REPO_ROOT, known_test_ids

NAME_ID = re.compile(r"^test_(t_[a-z]+_\d{2})_")


def named_ids(tests_dir: Path) -> set[str]:
    ids: set[str] = set()
    for path in tests_dir.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.FunctionDef):
                if match := NAME_ID.match(node.name):
                    ids.add(match.group(1).upper().replace("_", "-"))
                for decorator in node.decorator_list:
                    if (
                        isinstance(decorator, ast.Call)
                        and isinstance(decorator.func, ast.Attribute)
                        and decorator.func.attr == "tid"
                    ):
                        ids.update(
                            arg.value
                            for arg in decorator.args
                            if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                        )
    return ids


def test_catalogue_is_parsed() -> None:
    known = known_test_ids()
    assert {"T-ARC-01", "T-ARC-03", "T-ARC-04", "T-MIG-01", "T-STR-39"} <= known
    assert len(known) > 150  # 07 §4 lists 178 after CR-3


def test_every_named_test_id_exists_in_the_catalogue() -> None:
    unknown = named_ids(REPO_ROOT / "tests") - known_test_ids()
    assert unknown == set()

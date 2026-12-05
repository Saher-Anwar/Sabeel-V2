"""Markdown summary of a `terraform show -json` plan for the PR comment (pr.yml, M1.7).

Only resource addresses and actions, never attribute values: the repository and its PR comments are
public.

    uv run python -m scripts.tf_plan_summary plan.json <env>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_SYMBOLS = {
    ("create",): "+",
    ("delete",): "-",
    ("update",): "~",
    ("delete", "create"): "-/+",
    ("create", "delete"): "+/-",
}


def summarize(plan: dict[str, Any], env: str) -> str:
    """Counts like `terraform plan` (a replace adds and destroys one) and one line per change."""
    lines: list[str] = []
    added = changed = destroyed = 0
    for rc in plan.get("resource_changes", []):
        actions = tuple(rc["change"]["actions"])
        if actions in (("no-op",), ("read",)):
            continue
        symbol = _SYMBOLS.get(actions, "!" + "/".join(actions))  # e.g. forget (a removed block)
        added += "create" in actions
        destroyed += "delete" in actions
        changed += actions == ("update",)
        lines.append(f"{symbol} {rc['address']}")
    if not lines:
        return f"### `{env}`: no changes\n"
    body = "\n".join(sorted(lines, key=lambda line: line.split(" ", 1)[1]))
    return (
        f"### `{env}`: {added} to add, {changed} to change, {destroyed} to destroy\n\n"
        f"<details><summary>Resources</summary>\n\n```\n{body}\n```\n</details>\n"
    )


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        sys.stderr.write("usage: python -m scripts.tf_plan_summary <plan.json> <env>\n")
        return 2
    sys.stdout.write(summarize(json.loads(Path(argv[1]).read_text()), argv[2]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

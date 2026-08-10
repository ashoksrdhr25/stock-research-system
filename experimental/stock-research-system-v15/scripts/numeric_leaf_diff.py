#!/usr/bin/env python3
"""Compare numeric leaves in two canonical research packets.

The release manifest records only the compact ``numericDiff`` summary.  This
utility also emits the ordered change ledger so the summary hash is
reproducible and reviewers can see exactly which numeric paths changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _pointer_token(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def numeric_leaves(value: Any, pointer: str = "") -> dict[str, int | float]:
    """Return every finite numeric leaf keyed by RFC 6901-style pointer."""

    if _is_number(value):
        if not math.isfinite(float(value)):
            raise ValueError(f"non-finite numeric leaf at {pointer or '/'}")
        return {pointer or "/": value}
    if isinstance(value, dict):
        out: dict[str, int | float] = {}
        for key in sorted(value):
            child = f"{pointer}/{_pointer_token(str(key))}"
            out.update(numeric_leaves(value[key], child))
        return out
    if isinstance(value, list):
        out: dict[str, int | float] = {}
        for index, item in enumerate(value):
            out.update(numeric_leaves(item, f"{pointer}/{index}"))
        return out
    return {}


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def compare_numeric_leaves(parent: Any, current: Any) -> dict[str, Any]:
    parent_leaves = numeric_leaves(parent)
    current_leaves = numeric_leaves(current)
    paths = sorted(set(parent_leaves) | set(current_leaves))
    changes: list[dict[str, Any]] = []
    for pointer in paths:
        parent_present = pointer in parent_leaves
        current_present = pointer in current_leaves
        parent_value = parent_leaves.get(pointer)
        current_value = current_leaves.get(pointer)
        if parent_present and current_present and parent_value == current_value:
            continue
        changes.append(
            {
                "path": pointer,
                "parentPresent": parent_present,
                "currentPresent": current_present,
                "parentValue": parent_value,
                "currentValue": current_value,
            }
        )
    digest = hashlib.sha256(_canonical_bytes(changes)).hexdigest()
    return {
        "numericDiff": {
            "comparedLeafCount": len(paths),
            "differenceCount": len(changes),
            "sha256": digest,
        },
        "changes": changes,
    }


def _load(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent")
    parser.add_argument("current")
    parser.add_argument("--output")
    args = parser.parse_args()
    result = compare_numeric_leaves(_load(Path(args.parent)), _load(Path(args.current)))
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

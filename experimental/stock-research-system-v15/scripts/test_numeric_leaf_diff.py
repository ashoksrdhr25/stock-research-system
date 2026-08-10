#!/usr/bin/env python3

import sys
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from numeric_leaf_diff import compare_numeric_leaves, numeric_leaves


class NumericLeafDiffTests(unittest.TestCase):
    def test_finds_changed_added_and_removed_numeric_leaves(self) -> None:
        parent = {"a": 1, "b": [2, {"c": 3}], "ignored": True}
        current = {"a": 1.0, "b": [4, {"d": 5}], "ignored": False}
        result = compare_numeric_leaves(parent, current)
        self.assertEqual(result["numericDiff"]["comparedLeafCount"], 4)
        self.assertEqual(result["numericDiff"]["differenceCount"], 3)
        self.assertEqual(
            [row["path"] for row in result["changes"]],
            ["/b/0", "/b/1/c", "/b/1/d"],
        )

    def test_hash_and_order_are_deterministic(self) -> None:
        left = compare_numeric_leaves({"z": 1, "a": 2}, {"a": 3, "z": 1})
        right = compare_numeric_leaves({"a": 2, "z": 1}, {"z": 1, "a": 3})
        self.assertEqual(left, right)
        self.assertEqual(len(left["numericDiff"]["sha256"]), 64)

    def test_escapes_json_pointer_tokens_and_excludes_booleans(self) -> None:
        self.assertEqual(numeric_leaves({"a/b~c": 7, "flag": True}), {"/a~1b~0c": 7})


if __name__ == "__main__":
    unittest.main()

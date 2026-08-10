#!/usr/bin/env python3
"""Public regression tests for deterministic technical-entry construction."""

from __future__ import annotations

import copy
import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from technical_entry import (  # noqa: E402
    METHOD_VERSION,
    TechnicalEntryError,
    build_technical_entry,
    derive_technical_posture,
    derive_technical_sha256,
    extract_ohlcv_rows,
    normalize_ohlcv_rows,
    validate_technical_entry,
)


FROZEN_PUBLIC_ROWS_WRAPPER = {
    "rows": [
        {
            "date": "2026-07-08",
            "open": 100.0,
            "high": 102.0,
            "low": 99.0,
            "close": 101.0,
            "adjustedClose": 101.0,
            "volume": 1_000_000,
        },
        {
            "date": "2026-07-09",
            "open": 101.0,
            "high": 103.0,
            "low": 100.0,
            "close": 102.0,
            "adjustedClose": 102.0,
            "volume": 1_100_000,
        },
        {
            "date": "2026-07-10",
            "open": 102.0,
            "high": 104.0,
            "low": 101.0,
            "close": 103.0,
            "adjustedClose": 103.0,
            "volume": 1_200_000,
        },
    ]
}


def synthetic_rows(count: int = 240, current_price: float = 123.45678901234567) -> list[dict]:
    final_date = date(2026, 7, 10)
    first_date = final_date - timedelta(days=count - 1)
    rows: list[dict] = []
    for index in range(count):
        close = 82.0 + 0.16 * index + 3.25 * math.sin(index / 8.0)
        if index == count - 1:
            close = current_price
        open_price = close + 0.35 * math.sin(index / 5.0)
        rows.append(
            {
                "date": (first_date + timedelta(days=index)).isoformat(),
                "open": open_price,
                "high": max(open_price, close) + 1.25,
                "low": min(open_price, close) - 1.1,
                "close": close,
                "adjustedClose": close,
                "volume": 2_000_000 + 101 * index,
            }
        )
    return rows


class TechnicalEntryTests(unittest.TestCase):
    def test_synthetic_series_is_deterministic_and_full_precision(self) -> None:
        rows = synthetic_rows()
        first = build_technical_entry(rows, as_of_date="2026-07-10", source_ids=["MD-01"])
        second = build_technical_entry(copy.deepcopy(rows), as_of_date="2026-07-10", source_ids=["MD-01"])
        self.assertEqual(first, second)
        self.assertEqual(123.45678901234567, first["currentPrice"])
        self.assertEqual(METHOD_VERSION, first["methodVersion"])
        self.assertEqual([], validate_technical_entry(first))
        self.assertEqual(first["technicalSha256"], derive_technical_sha256(first))
        self.assertEqual([20, 50, 200], first["indicatorInputs"]["movingAveragePeriods"])
        self.assertEqual(first["supportAnchor"]["price"], first["nearestSupport"])

    def test_public_rows_and_series_wrappers_normalize_identically(self) -> None:
        rows = synthetic_rows()
        direct = build_technical_entry(rows, as_of_date="2026-07-10", source_ids=["MD-01"])
        wrapped_rows = extract_ohlcv_rows({"rows": copy.deepcopy(rows)})
        wrapped = build_technical_entry(wrapped_rows, as_of_date="2026-07-10", source_ids=["MD-01"])
        series_rows = extract_ohlcv_rows(
            {
                "series": [
                    {"symbol": "BENCH", "role": "primary_benchmark", "rows": copy.deepcopy(rows)},
                    {"symbol": "TEST", "role": "security", "rows": copy.deepcopy(rows)},
                ]
            },
            symbol="TEST",
        )
        series = build_technical_entry(series_rows, as_of_date="2026-07-10", source_ids=["MD-01"])
        self.assertEqual(direct["inputSha256"], wrapped["inputSha256"])
        self.assertEqual(direct["inputSha256"], series["inputSha256"])
        self.assertEqual(direct["technicalSha256"], wrapped["technicalSha256"])
        self.assertEqual(direct["technicalSha256"], series["technicalSha256"])

    def test_frozen_public_required_field_shape_is_accepted(self) -> None:
        extracted = extract_ohlcv_rows(FROZEN_PUBLIC_ROWS_WRAPPER)
        normalized = normalize_ohlcv_rows(extracted, as_of_date="2026-07-10")
        self.assertEqual(3, len(normalized))
        self.assertEqual(
            {"date", "open", "high", "low", "close", "adjustedClose", "volume"},
            set(normalized[0]),
        )

    def test_hash_excludes_itself_but_binds_source_identity(self) -> None:
        technical = build_technical_entry(
            synthetic_rows(), as_of_date="2026-07-10", source_ids=["MD-01"]
        )
        original = derive_technical_sha256(technical)
        technical["technicalSha256"] = "f" * 64
        self.assertEqual(original, derive_technical_sha256(technical))
        technical["sourceIds"] = ["MD-02"]
        self.assertNotEqual(original, derive_technical_sha256(technical))

    def test_posture_and_buy_range_mutations_fail_validation(self) -> None:
        technical = build_technical_entry(
            synthetic_rows(), as_of_date="2026-07-10", source_ids=["MD-01"]
        )
        technical["posture"] = "buy_the_dip"
        errors = validate_technical_entry(technical)
        self.assertTrue(any("posture" in error for error in errors))
        technical = build_technical_entry(
            synthetic_rows(), as_of_date="2026-07-10", source_ids=["MD-01"]
        )
        technical["buyRange"][1] += 0.01
        errors = validate_technical_entry(technical)
        self.assertTrue(any("buyRange" in error for error in errors))
        self.assertTrue(any("technicalSha256" in error for error in errors))

    def test_controlled_posture_branches_are_recomputed(self) -> None:
        template = {
            "currentPrice": 100.0,
            "buyRange": [95.0, 105.0],
            "indicators": {"rsi14": 55.0, "sma50": 90.0, "sma200": 80.0},
        }
        self.assertEqual("entry_supported", derive_technical_posture(template))
        template["currentPrice"] = 110.0
        self.assertEqual("wait_for_retest", derive_technical_posture(template))
        template["currentPrice"] = 85.0
        template["indicators"].update({"sma50": 90.0, "sma200": 80.0})
        self.assertEqual("wait_for_reclaim", derive_technical_posture(template))
        template["indicators"].update({"rsi14": 35.0, "sma50": 80.0, "sma200": 90.0})
        self.assertEqual("no_technical_entry", derive_technical_posture(template))

    def test_post_as_of_rows_fail_closed(self) -> None:
        rows = synthetic_rows()
        with self.assertRaisesRegex(TechnicalEntryError, "post-as-of"):
            normalize_ohlcv_rows(rows, as_of_date="2026-07-09")


if __name__ == "__main__":
    unittest.main()


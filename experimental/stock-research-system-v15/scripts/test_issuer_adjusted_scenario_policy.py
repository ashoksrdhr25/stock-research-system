#!/usr/bin/env python3
"""Regression tests for the issuer-adjusted scenario-policy V3 builder."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from issuer_adjusted_scenario_policy import (  # noqa: E402
    ADJUSTMENT_DEFINITION,
    IssuerAdjustedScenarioPolicyError,
    _sha256,
    build_issuer_adjusted_scenario_policy,
)


class IssuerAdjustedScenarioPolicyTests(unittest.TestCase):
    def period(
        self,
        period_id: str,
        kind: str,
        start: str,
        end: str,
        revenue: float,
        gaap: float,
        sbc: float,
        amortization: float,
        restructuring: float,
        source_id: str,
    ) -> dict:
        return {
            "periodId": period_id,
            "periodKind": kind,
            "periodStartDate": start,
            "periodEndDate": end,
            "unit": "reporting_currency_millions",
            "revenue": revenue,
            "gaapOperatingIncome": gaap,
            "adjustments": {
                "stock_based_compensation": {"value": sbc},
                "acquired_intangible_amortization": {"value": amortization},
                "restructuring": {
                    "value": restructuring,
                    "separatelyQuantified": restructuring > 0,
                },
            },
            "issuerAdjustedOperatingIncome": gaap + sbc + amortization + restructuring,
            "sourceIds": [source_id],
            "primarySourceIds": [source_id],
        }

    def input(self) -> dict:
        periods = [
            self.period("9M-FY2024", "year_to_date", "2023-07-01", "2024-03-31", 900, -10, 100, 10, 0, "S1"),
            self.period("FY2024", "fiscal_year", "2023-07-01", "2024-06-30", 1200, -20, 140, 15, 0, "S1"),
            self.period("9M-FY2025", "year_to_date", "2024-07-01", "2025-03-31", 1050, -5, 130, 12, 0, "S2"),
            self.period("FY2025", "fiscal_year", "2024-07-01", "2025-06-30", 1500, -10, 180, 20, 0, "S2"),
            self.period("9M-FY2026", "year_to_date", "2025-07-01", "2026-03-31", 1350, 0, 160, 18, 10, "S3"),
        ]
        return {
            "schemaVersion": "scenario-policy-input-v3",
            "ticker": "TEST",
            "asOfDate": "2026-08-05",
            "horizonMonths": 18,
            "forecastMode": "issuer_adjusted_reported_trend",
            "currentPrice": {
                "value": 100,
                "basis": "frozen_market_close",
                "unit": "trading_currency_per_listed_security",
                "sourceIds": ["SM"],
                "primarySourceIds": ["SM"],
            },
            "anchors": {
                "ltmRevenue": {
                    "value": 1800,
                    "basis": "latest_twelve_months_reported",
                    "unit": "reporting_currency_millions",
                    "periodStartDate": "2025-04-01",
                    "periodEndDate": "2026-03-31",
                    "sourceIds": ["S2", "S3"],
                    "primarySourceIds": ["S2", "S3"],
                },
                "ltmOperatingIncome": {
                    "value": 241,
                    "basis": "latest_twelve_months_issuer_adjusted_constructed",
                    "unit": "reporting_currency_millions",
                    "periodStartDate": "2025-04-01",
                    "periodEndDate": "2026-03-31",
                    "sourceIds": ["S2", "S3"],
                    "primarySourceIds": ["S2", "S3"],
                },
                "priorLtmRevenue": {
                    "value": 1350,
                    "basis": "prior_twelve_months_reported",
                    "unit": "reporting_currency_millions",
                    "periodStartDate": "2024-04-01",
                    "periodEndDate": "2025-03-31",
                    "sourceIds": ["S1", "S2"],
                    "primarySourceIds": ["S1", "S2"],
                },
                "priorLtmOperatingIncome": {
                    "value": 172,
                    "basis": "prior_twelve_months_issuer_adjusted_constructed",
                    "unit": "reporting_currency_millions",
                    "periodStartDate": "2024-04-01",
                    "periodEndDate": "2025-03-31",
                    "sourceIds": ["S1", "S2"],
                    "primarySourceIds": ["S1", "S2"],
                },
                "dilutedShares": {
                    "value": 100,
                    "basis": "latest_reported_diluted_weighted_average",
                    "unit": "listed_security_equivalent_millions",
                    "sourceIds": ["S3"],
                    "primarySourceIds": ["S3"],
                },
            },
            "contingentDilutionEffects": [],
            "issuerAdjustedPeriods": periods,
            "issuerAdjustedBridges": {
                "priorLtm": {
                    "basis": "fiscal_year_plus_current_ytd_minus_prior_ytd",
                    "fiscalYearPeriodId": "FY2024",
                    "currentYtdPeriodId": "9M-FY2025",
                    "priorYtdPeriodId": "9M-FY2024",
                },
                "currentLtm": {
                    "basis": "fiscal_year_plus_current_ytd_minus_prior_ytd",
                    "fiscalYearPeriodId": "FY2025",
                    "currentYtdPeriodId": "9M-FY2026",
                    "priorYtdPeriodId": "9M-FY2025",
                },
            },
            "adjustmentDefinitionSha256": _sha256(ADJUSTMENT_DEFINITION),
        }

    def test_builds_and_hashes_deterministically(self) -> None:
        policy = build_issuer_adjusted_scenario_policy(self.input())
        self.assertEqual(policy["schemaVersion"], "scenario-policy-v3")
        self.assertAlmostEqual(policy["inputs"]["anchors"]["forwardRevenue"]["value"], 2100)
        self.assertAlmostEqual(
            policy["diagnostics"]["bridges"]["currentLtm"]["issuerAdjustedOperatingIncome"],
            241,
        )
        unsigned = copy.deepcopy(policy)
        supplied_hash = unsigned.pop("scenarioPolicySha256")
        self.assertEqual(supplied_hash, _sha256(unsigned))
        self.assertEqual(policy, build_issuer_adjusted_scenario_policy(self.input()))

    def test_rejects_anchor_that_does_not_match_bridge(self) -> None:
        value = self.input()
        value["anchors"]["ltmOperatingIncome"]["value"] = 250
        with self.assertRaisesRegex(
            IssuerAdjustedScenarioPolicyError, "differs from the currentLtm reconstruction"
        ):
            build_issuer_adjusted_scenario_policy(value)

    def test_rejects_unquantified_restructuring(self) -> None:
        value = self.input()
        value["issuerAdjustedPeriods"][-1]["adjustments"]["restructuring"]["separatelyQuantified"] = False
        with self.assertRaisesRegex(
            IssuerAdjustedScenarioPolicyError, "restructuring must be separately quantified"
        ):
            build_issuer_adjusted_scenario_policy(value)


if __name__ == "__main__":
    unittest.main()

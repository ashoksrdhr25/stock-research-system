#!/usr/bin/env python3
"""Deterministic convergence and fail-closed tests for scenario_policy.py."""

from __future__ import annotations

import copy
import math
import sys
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from scenario_policy import (  # noqa: E402
    INPUT_SCHEMA_VERSION,
    METHOD_VERSION,
    OUTPUT_SCHEMA_VERSION,
    PROBABILITIES,
    REPORTED_TREND_RETENTION,
    SENSITIVITIES,
    ScenarioPolicyError,
    build_scenario_policy,
    validate_scenario_policy,
)


class ScenarioPolicyTests(unittest.TestCase):
    def sources(self) -> list[dict]:
        return [
            {
                "id": "MD-1",
                "publishedAt": "2026-07-10",
                "authority": "market_data",
                "primary": True,
            },
            {
                "id": "FILING-1",
                "publishedAt": "2026-05-01",
                "authority": "company_primary",
                "primary": True,
            },
            {
                "id": "EST-1",
                "publishedAt": "2026-07-09",
                "authority": "independent_research",
                "primary": False,
            },
        ]

    def input(self) -> dict:
        def reported(value, basis, unit="reporting_currency_millions"):
            anchor = {
                "value": value,
                "basis": basis,
                "unit": unit,
                "sourceIds": ["FILING-1"],
                "primarySourceIds": ["FILING-1"],
            }
            if basis == "latest_twelve_months_reported":
                anchor.update(
                    {"periodStartDate": "2025-01-01", "periodEndDate": "2025-12-31"}
                )
            elif basis == "prior_twelve_months_reported":
                anchor.update(
                    {"periodStartDate": "2024-01-01", "periodEndDate": "2024-12-31"}
                )
            return anchor
        forward = lambda value, unit: {
            "value": value,
            "basis": "consensus_median",
            "unit": unit,
            "horizonEndDate": "2027-12-31",
            "observedAt": "2026-07-09",
            "sourceIds": ["EST-1"],
            "primarySourceIds": [],
        }
        return {
            "schemaVersion": INPUT_SCHEMA_VERSION,
            "ticker": "AMD",
            "asOfDate": "2026-07-10",
            "horizonMonths": 18,
            "forecastMode": "source_forward",
            "currentPrice": {
                "value": 100.0,
                "basis": "frozen_market_close",
                "unit": "trading_currency_per_listed_security",
                "sourceIds": ["MD-1"],
                "primarySourceIds": ["MD-1"],
            },
            "anchors": {
                "ltmRevenue": reported(10_000.0, "latest_twelve_months_reported"),
                "ltmOperatingIncome": reported(2_000.0, "latest_twelve_months_reported"),
                "priorLtmRevenue": reported(9_000.0, "prior_twelve_months_reported"),
                "priorLtmOperatingIncome": reported(1_650.0, "prior_twelve_months_reported"),
                "forwardRevenue": forward(12_000.0, "reporting_currency_millions"),
                "forwardOperatingMargin": forward(0.24, "ratio"),
                "dilutedShares": reported(
                    100.0,
                    "latest_reported_diluted_weighted_average",
                    "listed_security_equivalent_millions",
                ),
            },
            "contingentDilutionEffects": [],
        }

    def test_paired_producers_same_evidence_converge_byte_for_byte(self) -> None:
        first = build_scenario_policy(copy.deepcopy(self.input()), sources=self.sources())
        second = build_scenario_policy(copy.deepcopy(self.input()), sources=self.sources())
        self.assertEqual(first, second)
        self.assertEqual(first["scenarioPolicySha256"], second["scenarioPolicySha256"])
        self.assertEqual(OUTPUT_SCHEMA_VERSION, first["schemaVersion"])
        self.assertEqual(METHOD_VERSION, first["methodVersion"])
        self.assertEqual(PROBABILITIES, first["probabilityPolicy"])
        self.assertEqual(
            "target/current = operating-income-index × relative-valuation-factor × dilution-factor",
            first["derived"]["relativeModelIdentity"],
        )
        self.assertEqual([0.25, 0.5, 0.25], [row["probability"] for row in first["scenarios"]])

    def test_target_construction_uses_only_fixed_policy_math(self) -> None:
        policy = build_scenario_policy(self.input(), sources=self.sources())
        for row in policy["scenarios"]:
            sensitivity = SENSITIVITIES[row["id"]]
            revenue = 12_000.0 * sensitivity["revenueMultiplier"]
            margin = 0.24 + sensitivity["marginDelta"]
            operating_income = revenue * margin
            operating_income_index = operating_income / 2_000.0
            factor = sensitivity["relativeValuationFactor"]
            target = 100.0 * operating_income_index * factor
            self.assertTrue(math.isclose(revenue, row["revenue"]))
            self.assertTrue(
                math.isclose(revenue / 10_000.0 - 1, row["revenueGrowth"])
            )
            self.assertTrue(math.isclose(margin, row["operatingMargin"]))
            self.assertTrue(math.isclose(operating_income, row["operatingIncome"]))
            self.assertTrue(math.isclose(operating_income_index, row["operatingIncomeIndex"]))
            self.assertTrue(math.isclose(factor, row["relativeValuationFactor"]))
            self.assertTrue(math.isclose(operating_income_index * factor, row["equityValueIndex"]))
            self.assertTrue(math.isclose(target, row["targetPrice"]))
            self.assertTrue(math.isclose(target, row["preDilutionTargetPrice"]))
            self.assertEqual(100.0, row["reportedDilutedShares"])
            self.assertEqual(0.0, row["incrementalContingentShares"])
            self.assertEqual([], row["applicableContingentDilutionEffectIds"])
            self.assertEqual([], row["applicableContingentDilutionEffects"])
            self.assertEqual(1.0, row["dilutionFactor"])

    def test_contingent_dilution_is_applied_once_only_in_named_scenarios(self) -> None:
        value = self.input()
        effect = {
            "effectId": "WARRANT-1-MAX-VESTING",
            "linkedEconomicEffectId": "CUSTOMER-6GW-FULL-EFFECT",
            "scenarioIds": ["bull"],
            "incrementalShares": 20.0,
            "milestoneDescription": "Maximum vesting only if the full customer purchase milestone is achieved.",
            "sourceIds": ["FILING-1"],
            "primarySourceIds": ["FILING-1"],
        }
        value["contingentDilutionEffects"] = [effect]
        policy = build_scenario_policy(value, sources=self.sources())
        for scenario_id in ("bear", "base"):
            row = next(item for item in policy["scenarios"] if item["id"] == scenario_id)
            self.assertEqual([], row["applicableContingentDilutionEffectIds"])
            self.assertEqual(100.0, row["dilutedShares"])
            self.assertEqual(row["preDilutionTargetPrice"], row["targetPrice"])
        bull = next(item for item in policy["scenarios"] if item["id"] == "bull")
        self.assertEqual([effect["effectId"]], bull["applicableContingentDilutionEffectIds"])
        self.assertEqual([effect], bull["applicableContingentDilutionEffects"])
        self.assertEqual(20.0, bull["incrementalContingentShares"])
        self.assertEqual(120.0, bull["dilutedShares"])
        self.assertTrue(math.isclose(100.0 / 120.0, bull["dilutionFactor"]))
        self.assertTrue(
            math.isclose(
                bull["preDilutionTargetPrice"] * 100.0 / 120.0,
                bull["targetPrice"],
            )
        )

    def test_contingent_dilution_identity_overlap_and_shape_fail_closed(self) -> None:
        base_effect = {
            "effectId": "WARRANT-1",
            "linkedEconomicEffectId": "ECONOMIC-1",
            "scenarioIds": ["bull"],
            "incrementalShares": 20.0,
            "milestoneDescription": "Full customer milestone is achieved.",
            "sourceIds": ["FILING-1"],
            "primarySourceIds": ["FILING-1"],
        }
        mutations = [
            (
                "duplicate contingent dilution effectId",
                lambda effects: effects.append({**copy.deepcopy(base_effect), "linkedEconomicEffectId": "ECONOMIC-2"}),
            ),
            (
                "duplicate linkedEconomicEffectId",
                lambda effects: effects.append({**copy.deepcopy(base_effect), "effectId": "WARRANT-2"}),
            ),
            (
                "duplicate application",
                lambda effects: effects[0].__setitem__("scenarioIds", ["bull", "bull"]),
            ),
            (
                "unsupported scenario",
                lambda effects: effects[0].__setitem__("scenarioIds", ["upside"]),
            ),
            (
                "incrementalShares must be positive",
                lambda effects: effects[0].__setitem__("incrementalShares", 0),
            ),
            (
                "milestoneDescription must be non-empty",
                lambda effects: effects[0].__setitem__("milestoneDescription", ""),
            ),
        ]
        for expected, mutate in mutations:
            value = self.input()
            value["contingentDilutionEffects"] = [copy.deepcopy(base_effect)]
            mutate(value["contingentDilutionEffects"])
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(ScenarioPolicyError, expected):
                    build_scenario_policy(value, sources=self.sources())

    def test_contingent_dilution_sources_are_resolved_primary_and_as_of(self) -> None:
        effect = {
            "effectId": "WARRANT-1",
            "linkedEconomicEffectId": "ECONOMIC-1",
            "scenarioIds": ["bull"],
            "incrementalShares": 20.0,
            "milestoneDescription": "Full customer milestone is achieved.",
            "sourceIds": ["FILING-1"],
            "primarySourceIds": ["FILING-1"],
        }
        missing = self.input()
        missing["contingentDilutionEffects"] = [copy.deepcopy(effect)]
        missing["contingentDilutionEffects"][0]["sourceIds"] = ["MISSING"]
        missing["contingentDilutionEffects"][0]["primarySourceIds"] = ["MISSING"]
        with self.assertRaisesRegex(ScenarioPolicyError, "unresolved scenario source"):
            build_scenario_policy(missing, sources=self.sources())

        nonprimary = self.input()
        nonprimary["contingentDilutionEffects"] = [copy.deepcopy(effect)]
        nonprimary["contingentDilutionEffects"][0]["sourceIds"] = ["EST-1"]
        nonprimary["contingentDilutionEffects"][0]["primarySourceIds"] = ["EST-1"]
        with self.assertRaisesRegex(ScenarioPolicyError, "is not primary"):
            build_scenario_policy(nonprimary, sources=self.sources())

        future_sources = copy.deepcopy(self.sources())
        next(row for row in future_sources if row["id"] == "FILING-1")["publishedAt"] = "2026-07-11"
        future = self.input()
        future["contingentDilutionEffects"] = [effect]
        with self.assertRaisesRegex(ScenarioPolicyError, "post-as-of"):
            build_scenario_policy(future, sources=future_sources)

    def test_contingent_dilution_output_tampering_is_rejected(self) -> None:
        value = self.input()
        value["contingentDilutionEffects"] = [
            {
                "effectId": "WARRANT-1",
                "linkedEconomicEffectId": "ECONOMIC-1",
                "scenarioIds": ["bull"],
                "incrementalShares": 20.0,
                "milestoneDescription": "Full customer milestone is achieved.",
                "sourceIds": ["FILING-1"],
                "primarySourceIds": ["FILING-1"],
            }
        ]
        policy = build_scenario_policy(value, sources=self.sources())
        bull = next(row for row in policy["scenarios"] if row["id"] == "bull")
        bull["dilutedShares"] += 20.0
        bull["targetPrice"] *= 1.1
        self.assertIn(
            "scenarioPolicy.scenarios conflicts",
            "; ".join(validate_scenario_policy(policy, sources=self.sources())),
        )

    def test_manual_probability_or_target_mutation_is_rejected(self) -> None:
        policy = build_scenario_policy(self.input(), sources=self.sources())
        policy["scenarios"][2]["probability"] = 0.30
        policy["scenarios"][2]["targetPrice"] *= 1.25
        errors = validate_scenario_policy(policy, sources=self.sources())
        self.assertIn("scenarioPolicy.scenarios conflicts", "; ".join(errors))

    def test_missing_forward_estimate_blocks_instead_of_inviting_judgment(self) -> None:
        value = self.input()
        value["anchors"].pop("forwardRevenue")
        with self.assertRaisesRegex(ScenarioPolicyError, "SCENARIO_POLICY_BLOCKED"):
            build_scenario_policy(value, sources=self.sources())

    def test_primary_reported_trend_fallback_is_deterministic(self) -> None:
        value = self.input()
        value["forecastMode"] = "reported_trend"
        value["anchors"].pop("forwardRevenue")
        value["anchors"].pop("forwardOperatingMargin")
        first = build_scenario_policy(value, sources=self.sources())
        second = build_scenario_policy(copy.deepcopy(value), sources=self.sources())
        self.assertEqual(first, second)
        self.assertEqual("reported_trend_extrapolation", first["inputs"]["anchors"]["forwardRevenue"]["basis"])
        expected_growth = (10_000.0 / 9_000.0 - 1) * REPORTED_TREND_RETENTION
        self.assertTrue(
            math.isclose(
                10_000.0 * (1 + expected_growth),
                first["inputs"]["anchors"]["forwardRevenue"]["value"],
            )
        )
        current_margin = 2_000.0 / 10_000.0
        prior_margin = 1_650.0 / 9_000.0
        expected_forward_margin = current_margin + (
            current_margin - prior_margin
        ) * REPORTED_TREND_RETENTION
        self.assertTrue(
            math.isclose(
                expected_forward_margin,
                first["inputs"]["anchors"]["forwardOperatingMargin"]["value"],
            )
        )
        base = next(row for row in first["scenarios"] if row["id"] == "base")
        expected_base_target = (
            100.0
            * (
                first["inputs"]["anchors"]["forwardRevenue"]["value"]
                * expected_forward_margin
                / 2_000.0
            )
        )
        self.assertTrue(math.isclose(expected_base_target, base["targetPrice"]))

    def test_reported_ltm_period_dates_are_required_and_pairwise_identical(self) -> None:
        missing = self.input()
        missing["anchors"]["ltmRevenue"].pop("periodStartDate")
        with self.assertRaisesRegex(ScenarioPolicyError, "periodStartDate"):
            build_scenario_policy(missing, sources=self.sources())

        mismatched = self.input()
        mismatched["anchors"]["ltmOperatingIncome"]["periodEndDate"] = "2025-12-30"
        with self.assertRaisesRegex(ScenarioPolicyError, "must cover the same reported period"):
            build_scenario_policy(mismatched, sources=self.sources())

    def test_reported_ltm_periods_must_be_annual_comparable_and_consecutive(self) -> None:
        short_period = self.input()
        short_period["anchors"]["priorLtmRevenue"]["periodStartDate"] = "2024-04-01"
        short_period["anchors"]["priorLtmOperatingIncome"]["periodStartDate"] = "2024-04-01"
        with self.assertRaisesRegex(ScenarioPolicyError, "approximately 12 months"):
            build_scenario_policy(short_period, sources=self.sources())

        duration_mismatch = self.input()
        duration_mismatch["anchors"]["priorLtmRevenue"]["periodStartDate"] = "2024-01-11"
        duration_mismatch["anchors"]["priorLtmOperatingIncome"]["periodStartDate"] = "2024-01-11"
        with self.assertRaisesRegex(ScenarioPolicyError, "comparable duration"):
            build_scenario_policy(duration_mismatch, sources=self.sources())

        nonconsecutive = self.input()
        for name in ("priorLtmRevenue", "priorLtmOperatingIncome"):
            nonconsecutive["anchors"][name]["periodStartDate"] = "2023-01-01"
            nonconsecutive["anchors"][name]["periodEndDate"] = "2023-12-31"
        with self.assertRaisesRegex(ScenarioPolicyError, "approximately one year apart"):
            build_scenario_policy(nonconsecutive, sources=self.sources())

    def test_reported_ltm_period_end_cannot_be_post_as_of(self) -> None:
        value = self.input()
        for name in ("ltmRevenue", "ltmOperatingIncome"):
            value["anchors"][name]["periodStartDate"] = "2026-01-01"
            value["anchors"][name]["periodEndDate"] = "2026-12-31"
        with self.assertRaisesRegex(ScenarioPolicyError, "period end is post-as-of"):
            build_scenario_policy(value, sources=self.sources())

    def test_company_adjusted_current_ltm_requires_a_matched_issuer_reported_pair(self) -> None:
        value = self.input()
        for name in ("ltmRevenue", "ltmOperatingIncome"):
            value["anchors"][name]["basis"] = "latest_twelve_months_company_adjusted"
        policy = build_scenario_policy(value, sources=self.sources())
        self.assertEqual(
            "latest_twelve_months_company_adjusted",
            policy["inputs"]["anchors"]["ltmRevenue"]["basis"],
        )
        self.assertEqual(
            policy["inputs"]["anchors"]["ltmRevenue"]["periodEndDate"],
            policy["inputs"]["anchors"]["ltmOperatingIncome"]["periodEndDate"],
        )

        mixed = copy.deepcopy(value)
        mixed["anchors"]["ltmOperatingIncome"]["basis"] = "latest_twelve_months_reported"
        with self.assertRaisesRegex(ScenarioPolicyError, "same current LTM basis"):
            build_scenario_policy(mixed, sources=self.sources())

        nonissuer_sources = copy.deepcopy(self.sources())
        filing = next(row for row in nonissuer_sources if row["id"] == "FILING-1")
        filing["authority"] = "regulator_primary"
        with self.assertRaisesRegex(ScenarioPolicyError, "issuer-reported primary support"):
            build_scenario_policy(value, sources=nonissuer_sources)

        missing_authority_sources = copy.deepcopy(self.sources())
        filing = next(
            row for row in missing_authority_sources if row["id"] == "FILING-1"
        )
        filing.pop("authority")
        with self.assertRaisesRegex(ScenarioPolicyError, "issuer-reported primary support"):
            build_scenario_policy(value, sources=missing_authority_sources)

    def test_company_adjusted_basis_is_forbidden_for_prior_ltm(self) -> None:
        value = self.input()
        value["anchors"]["priorLtmRevenue"]["basis"] = (
            "latest_twelve_months_company_adjusted"
        )
        with self.assertRaisesRegex(ScenarioPolicyError, "prior_twelve_months_reported"):
            build_scenario_policy(value, sources=self.sources())

    def test_public_source_ledger_date_and_authority_vocabulary_is_accepted(self) -> None:
        ledger_sources = [
            {
                "id": row["id"],
                "date": row["publishedAt"],
                "authority": row["authority"],
            }
            for row in self.sources()
        ]
        policy = build_scenario_policy(self.input(), sources=ledger_sources)
        self.assertEqual("AMD", policy["ticker"])

    def test_pm_judgment_forward_anchor_is_forbidden(self) -> None:
        value = self.input()
        value["anchors"]["forwardRevenue"]["basis"] = "pm_judgment"
        value["anchors"]["forwardOperatingMargin"]["basis"] = "pm_judgment"
        with self.assertRaisesRegex(ScenarioPolicyError, "forward anchors require"):
            build_scenario_policy(value, sources=self.sources())

    def test_mixed_forward_horizons_block(self) -> None:
        value = self.input()
        value["anchors"]["forwardOperatingMargin"]["horizonEndDate"] = "2028-12-31"
        with self.assertRaisesRegex(ScenarioPolicyError, "same horizon end date"):
            build_scenario_policy(value, sources=self.sources())

    def test_contingent_fully_diluted_share_guess_is_forbidden(self) -> None:
        value = self.input()
        value["anchors"]["dilutedShares"]["basis"] = "all_contingent_warrants"
        with self.assertRaisesRegex(ScenarioPolicyError, "latest_reported_diluted_weighted_average"):
            build_scenario_policy(value, sources=self.sources())

    def test_cross_currency_model_rejects_net_cash_and_never_mixes_dkk_with_usd(self) -> None:
        value = self.input()
        value["ticker"] = "NVO"
        value["currentPrice"]["value"] = 63.0  # USD-listed ADR
        value["anchors"]["ltmRevenue"]["value"] = 300_000.0  # DKK millions
        value["anchors"]["ltmOperatingIncome"]["value"] = 120_000.0
        value["anchors"]["priorLtmRevenue"]["value"] = 270_000.0
        value["anchors"]["priorLtmOperatingIncome"]["value"] = 100_000.0
        value["anchors"]["forwardRevenue"]["value"] = 330_000.0
        value["anchors"]["forwardOperatingMargin"]["value"] = 0.40
        policy = build_scenario_policy(value, sources=self.sources())
        base = next(row for row in policy["scenarios"] if row["id"] == "base")
        expected = 63.0 * ((330_000.0 * 0.40) / 120_000.0)
        self.assertTrue(math.isclose(expected, base["targetPrice"]))
        self.assertNotIn("netCash", policy["inputs"]["anchors"])
        self.assertNotIn("enterpriseValue", base)
        value["anchors"]["netCash"] = {
            "value": 50_000.0,
            "basis": "latest_reported_cash_minus_total_debt",
            "unit": "reporting_currency_millions",
            "sourceIds": ["FILING-1"],
            "primarySourceIds": ["FILING-1"],
        }
        with self.assertRaisesRegex(ScenarioPolicyError, r"extras=\['netCash'\]"):
            build_scenario_policy(value, sources=self.sources())

    def test_unresolved_or_post_as_of_source_blocks(self) -> None:
        value = self.input()
        value["anchors"]["forwardRevenue"]["sourceIds"] = ["MISSING"]
        with self.assertRaisesRegex(ScenarioPolicyError, "unresolved scenario source"):
            build_scenario_policy(value, sources=self.sources())
        future_sources = self.sources()
        future_sources[-1]["publishedAt"] = "2026-07-11"
        with self.assertRaisesRegex(ScenarioPolicyError, "post-as-of"):
            build_scenario_policy(self.input(), sources=future_sources)

    def test_extreme_unsupported_economics_block(self) -> None:
        value = self.input()
        value["anchors"]["ltmOperatingIncome"]["value"] = 100.0
        with self.assertRaisesRegex(ScenarioPolicyError, "LTM operating margin"):
            build_scenario_policy(value, sources=self.sources())


if __name__ == "__main__":
    unittest.main()

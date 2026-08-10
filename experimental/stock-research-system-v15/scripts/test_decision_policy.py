#!/usr/bin/env python3
"""Boundary tests for the public deterministic decision policy."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from decision_policy import (  # noqa: E402
    DecisionPolicyError,
    decision_hurdles_for_scenario_policy,
    derive_actionable_entry_policy,
    derive_recommendation_class,
    derive_two_x_verdict,
    derive_valuation_entry_policy,
)


def scenarios(base: float, bull: float) -> list[dict]:
    return [
        {"scenarioId": "bear", "probability": 0.25, "targetPrice": 70.0},
        {"scenarioId": "BaSe", "probability": 0.5, "targetPrice": base},
        {"scenarioId": "BULL", "probability": 0.25, "targetPrice": bull},
    ]


class DecisionPolicyTests(unittest.TestCase):
    def test_two_x_verdict_boundaries(self) -> None:
        self.assertEqual("credible", derive_two_x_verdict(100.0, scenarios(200.0, 250.0)))
        self.assertEqual("bull_case_only", derive_two_x_verdict(100.0, scenarios(199.99, 200.0)))
        self.assertEqual("not_credible", derive_two_x_verdict(100.0, scenarios(150.0, 199.99)))

    def test_recommendation_boundaries(self) -> None:
        common = {
            "current_price": 100.0,
            "loss_probability": 0.35,
            "scenarios": scenarios(100.0, 180.0),
        }
        self.assertEqual(
            "buy",
            derive_recommendation_class(data_quality="complete", expected_return=0.15, **common),
        )
        self.assertEqual(
            "watch",
            derive_recommendation_class(data_quality="partial", expected_return=0.15, **common),
        )
        self.assertEqual(
            "watch",
            derive_recommendation_class(data_quality="complete", expected_return=0.149999, **common),
        )
        self.assertEqual(
            "avoid",
            derive_recommendation_class(
                data_quality="complete",
                current_price=100.0,
                expected_return=0.2,
                loss_probability=0.2,
                scenarios=scenarios(99.99, 180.0),
            ),
        )

    def test_preprofit_lane_uses_higher_return_hurdle_without_changing_legacy(self) -> None:
        legacy = decision_hurdles_for_scenario_policy(
            {
                "schemaVersion": "scenario-policy-v2",
                "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
            }
        )
        preprofit = decision_hurdles_for_scenario_policy(
            {
                "schemaVersion": "scenario-policy-v4",
                "policyId": "preprofit_capital_intensive_peer_forward_gp",
                "methodVersion": "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1",
            }
        )
        controlled_claims = decision_hurdles_for_scenario_policy(
            {
                "schemaVersion": "scenario-policy-v5",
                "policyId": "preprofit_capital_intensive_peer_forward_gp",
                "methodVersion": "qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2",
            }
        )
        mismatched_v5 = decision_hurdles_for_scenario_policy(
            {
                "schemaVersion": "scenario-policy-v5",
                "policyId": "preprofit_capital_intensive_peer_forward_gp",
                "methodVersion": "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1",
            }
        )
        self.assertEqual((0.15, 0.35), legacy)
        self.assertEqual((0.25, 0.35), preprofit)
        self.assertEqual((0.25, 0.35), controlled_claims)
        self.assertEqual((0.15, 0.35), mismatched_v5)
        common = {
            "data_quality": "complete",
            "current_price": 100.0,
            "expected_return": 0.20,
            "loss_probability": 0.25,
            "scenarios": scenarios(120.0, 180.0),
        }
        self.assertEqual("buy", derive_recommendation_class(**common))
        self.assertEqual(
            "watch",
            derive_recommendation_class(
                **common,
                required_expected_return=preprofit[0],
                maximum_loss_probability=preprofit[1],
            ),
        )
        entry = derive_valuation_entry_policy(
            data_quality="complete",
            scenarios=scenarios(130.0, 200.0),
            required_expected_return=preprofit[0],
            maximum_loss_probability=preprofit[1],
        )
        self.assertEqual(0.25, entry["requiredExpectedReturn"])
        self.assertAlmostEqual(entry["expectedTarget"] / 1.25, entry["expectedReturnCeiling"])

    def test_duplicate_case_insensitive_scenario_ids_fail(self) -> None:
        duplicated = scenarios(150.0, 220.0)
        duplicated[2]["scenarioId"] = "BASE"
        with self.assertRaisesRegex(DecisionPolicyError, "duplicate base"):
            derive_two_x_verdict(100.0, duplicated)

    def test_valuation_ceiling_uses_existing_buy_hurdles(self) -> None:
        rows = scenarios(130.0, 200.0)
        policy = derive_valuation_entry_policy(
            data_quality="complete", scenarios=rows
        )
        expected_target = 0.25 * 70.0 + 0.5 * 130.0 + 0.25 * 200.0
        self.assertAlmostEqual(expected_target, policy["expectedTarget"])
        self.assertAlmostEqual(
            expected_target / 1.15, policy["valuationEntryCeiling"]
        )
        self.assertEqual(["expected_return"], policy["bindingConstraints"])
        self.assertAlmostEqual(0.15, policy["expectedReturnAtCeiling"])
        self.assertEqual(0.25, policy["lossProbabilityAtCeiling"])

    def test_actionable_range_is_an_auditable_intersection(self) -> None:
        valuation = derive_valuation_entry_policy(
            data_quality="complete", scenarios=scenarios(130.0, 200.0)
        )
        capped = derive_actionable_entry_policy(
            valuation_entry_policy=valuation,
            technical_buy_range=[90.0, 120.0],
        )
        self.assertEqual("valuation", capped["bindingConstraint"])
        self.assertEqual(90.0, capped["actionableBuyRange"][0])
        self.assertAlmostEqual(
            valuation["valuationEntryCeiling"], capped["actionableBuyRange"][1]
        )

        nonbinding = derive_actionable_entry_policy(
            valuation_entry_policy=valuation,
            technical_buy_range=[90.0, 100.0],
        )
        self.assertEqual("technical", nonbinding["bindingConstraint"])
        self.assertEqual([90.0, 100.0], nonbinding["actionableBuyRange"])
        self.assertGreater(nonbinding["valuationEntryCeiling"], 100.0)

        no_overlap = derive_actionable_entry_policy(
            valuation_entry_policy=valuation,
            technical_buy_range=[120.0, 130.0],
        )
        self.assertEqual("no_overlap", no_overlap["bindingConstraint"])
        self.assertIsNone(no_overlap["actionableBuyRange"])

    def test_entry_policy_fails_closed_on_bad_inputs(self) -> None:
        with self.assertRaisesRegex(DecisionPolicyError, "valuationDataQuality"):
            derive_valuation_entry_policy(
                data_quality="partial", scenarios=scenarios(130.0, 200.0)
            )
        with self.assertRaisesRegex(DecisionPolicyError, "bounds are reversed"):
            derive_actionable_entry_policy(
                valuation_entry_policy=derive_valuation_entry_policy(
                    data_quality="complete", scenarios=scenarios(130.0, 200.0)
                ),
                technical_buy_range=[100.0, 90.0],
            )


if __name__ == "__main__":
    unittest.main()

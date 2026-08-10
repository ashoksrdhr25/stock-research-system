#!/usr/bin/env python3
"""Focused routing tests for the version-exact valuation dispatcher."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import valuation_policy_dispatch as dispatch
from test_controlled_capital_claims_scenario_policy import (
    valid_input as valid_v5_input,
    valid_sources as valid_v5_sources,
)
from test_preprofit_capital_intensive_scenario_policy import (
    AS_OF,
    valid_input,
    valid_sources,
)
from test_scenario_policy import ScenarioPolicyTests
from test_issuer_adjusted_scenario_policy import IssuerAdjustedScenarioPolicyTests
from issuer_adjusted_scenario_policy import build_issuer_adjusted_scenario_policy


class ValuationPolicyDispatchTest(unittest.TestCase):
    def selection_fixture(self) -> tuple[dict, list[dict]]:
        ordinary_source = ScenarioPolicyTests().input()
        ordinary_source["ticker"] = "NBIS"
        ordinary_source["asOfDate"] = AS_OF
        ordinary_source["currentPrice"]["value"] = 20.0
        ordinary_source["currentPrice"]["sourceIds"] = ["MARKET"]
        ordinary_source["currentPrice"]["primarySourceIds"] = ["MARKET"]
        ordinary_source["anchors"]["ltmOperatingIncome"]["value"] = -100.0
        ordinary_source["anchors"]["priorLtmOperatingIncome"]["value"] = -80.0
        ordinary_reported = copy.deepcopy(ordinary_source)
        ordinary_reported["forecastMode"] = "reported_trend"
        ordinary_reported["anchors"].pop("forwardRevenue")
        ordinary_reported["anchors"].pop("forwardOperatingMargin")

        issuer_adjusted = IssuerAdjustedScenarioPolicyTests().input()
        issuer_adjusted["ticker"] = "NBIS"
        issuer_adjusted["asOfDate"] = AS_OF
        issuer_adjusted["currentPrice"]["value"] = 20.0
        issuer_adjusted["currentPrice"]["sourceIds"] = ["MARKET"]
        issuer_adjusted["currentPrice"]["primarySourceIds"] = ["MARKET"]
        # Deterministically make the controlled issuer-adjusted bridge ineligible.
        issuer_adjusted["issuerAdjustedBridges"]["priorLtm"]["periodIds"] = [
            "MISSING-PERIOD"
        ]

        preprofit = valid_input()
        preprofit["targetInputs"].pop("predecessorPolicyAttempts")
        sources = {
            row["id"]: copy.deepcopy(row)
            for row in [
                *ScenarioPolicyTests().sources(),
                *valid_sources(),
                {
                    "id": "S1",
                    "publishedAt": "2024-08-01",
                    "authority": "company_primary",
                    "primary": True,
                },
                {
                    "id": "S2",
                    "publishedAt": "2025-08-01",
                    "authority": "company_primary",
                    "primary": True,
                },
                {
                    "id": "S3",
                    "publishedAt": "2026-05-01",
                    "authority": "company_primary",
                    "primary": True,
                },
            ]
        }
        selection_input = {
            "schemaVersion": dispatch.SELECTION_INPUT_SCHEMA_VERSION,
            "policySetVersion": dispatch.POLICY_SET_VERSION,
            "ticker": "NBIS",
            "asOfDate": AS_OF,
            "marketDataAsOf": "2026-08-07",
            "candidates": [
                {
                    "policyId": "ordinary_source_forward",
                    "input": ordinary_source,
                    "sourceIds": ["EST-1", "FILING-1", "MARKET"],
                },
                {
                    "policyId": "ordinary_reported_trend",
                    "input": ordinary_reported,
                    "sourceIds": ["FILING-1", "MARKET"],
                },
                {
                    "policyId": "issuer_adjusted_reported_trend",
                    "input": issuer_adjusted,
                    "sourceIds": ["MARKET", "S1", "S2", "S3"],
                },
                {
                    "policyId": "preprofit_capital_intensive_peer_forward_gp",
                    "input": preprofit,
                    "sourceIds": ["CONSENSUS", "MARKET", "PEERSET", "PRIMARY"],
                },
            ],
        }
        return selection_input, list(sources.values())

    def selection_fixture_v3(self) -> tuple[dict, list[dict]]:
        selection_input, sources = self.selection_fixture()
        preprofit = valid_v5_input()
        preprofit["targetInputs"].pop("predecessorPolicyAttempts")
        selection_input["schemaVersion"] = (
            dispatch.SELECTION_INPUT_SCHEMA_VERSION_V3
        )
        selection_input["policySetVersion"] = dispatch.POLICY_SET_VERSION_V3
        selection_input["candidates"][3] = {
            "policyId": "preprofit_capital_intensive_peer_forward_gp",
            "input": preprofit,
            "sourceIds": ["CONSENSUS", "MARKET", "PEERSET", "PRIMARY"],
        }
        by_id = {row["id"]: row for row in [*sources, *valid_v5_sources()]}
        return selection_input, list(by_id.values())

    def test_supported_versions_are_explicit_and_ordered(self) -> None:
        self.assertEqual(
            dispatch.SUPPORTED_INPUT_SCHEMA_VERSIONS,
            (
                "scenario-policy-input-v2",
                "scenario-policy-input-v3",
                "scenario-policy-input-v4",
                "scenario-policy-input-v5",
            ),
        )
        self.assertEqual(
            dispatch.SUPPORTED_OUTPUT_SCHEMA_VERSIONS,
            (
                "scenario-policy-v2",
                "scenario-policy-v3",
                "scenario-policy-v4",
                "scenario-policy-v5",
            ),
        )

    def test_v2_and_v3_builders_are_dispatched_without_wrapping(self) -> None:
        v2_input = {"schemaVersion": "scenario-policy-input-v2"}
        v2_result = {"schemaVersion": "scenario-policy-v2", "sentinel": "ordinary"}
        with patch.object(dispatch, "build_scenario_policy", return_value=v2_result) as builder:
            self.assertIs(
                dispatch.build_valuation_policy(v2_input, sources=[]), v2_result
            )
            builder.assert_called_once_with(v2_input, sources=[])

        v3_input = {"schemaVersion": "scenario-policy-input-v3"}
        v3_result = {
            "schemaVersion": "scenario-policy-v3",
            "sentinel": "issuer-adjusted",
        }
        with patch.object(
            dispatch,
            "build_issuer_adjusted_scenario_policy",
            return_value=v3_result,
        ) as builder:
            self.assertIs(
                dispatch.build_valuation_policy(v3_input, sources=[]), v3_result
            )
            builder.assert_called_once_with(v3_input, sources=[])

    def test_v4_dispatch_builds_and_validates_real_policy(self) -> None:
        policy = dispatch.build_valuation_policy(
            valid_input(), sources=valid_sources()
        )
        self.assertEqual(policy["schemaVersion"], "scenario-policy-v4")
        self.assertEqual(
            policy["policyId"], "preprofit_capital_intensive_peer_forward_gp"
        )
        self.assertEqual(
            dispatch.validate_valuation_policy(policy, sources=valid_sources()), []
        )
        tampered = copy.deepcopy(policy)
        tampered["targetBlock"]["scenarios"][1]["targetPrice"] += 1.0
        errors = dispatch.validate_valuation_policy(
            tampered, sources=valid_sources()
        )
        self.assertTrue(any("targetBlock" in error for error in errors))

    def test_v5_dispatch_builds_and_validates_real_policy(self) -> None:
        policy = dispatch.build_valuation_policy(
            valid_v5_input(), sources=valid_v5_sources()
        )
        self.assertEqual(policy["schemaVersion"], "scenario-policy-v5")
        self.assertEqual(
            policy["methodVersion"],
            "qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2",
        )
        self.assertEqual(
            dispatch.validate_valuation_policy(policy, sources=valid_v5_sources()),
            [],
        )

    def test_policy_set_selector_proves_precedence_and_selects_v4(self) -> None:
        selection_input, sources = self.selection_fixture()
        selection = dispatch.select_valuation_policy_set(
            selection_input, sources=sources
        )
        self.assertEqual(
            [row["policyId"] for row in selection["attempts"]],
            list(dispatch.POLICY_ORDER),
        )
        self.assertEqual(
            [row["status"] for row in selection["attempts"]],
            ["ineligible", "ineligible", "ineligible", "selected"],
        )
        self.assertEqual(
            selection["selectedPolicyId"],
            "preprofit_capital_intensive_peer_forward_gp",
        )
        self.assertEqual(
            selection["selectedPolicy"]["inputs"]["targetInputs"][
                "predecessorPolicyAttempts"
            ],
            sorted([
                {
                    key: attempt[key]
                    for key in (
                        "policyId",
                        "methodVersion",
                        "status",
                        "reasonCodes",
                        "sourceIds",
                    )
                }
                for attempt in selection["attempts"][:3]
            ], key=lambda row: row["policyId"]),
        )
        self.assertEqual(
            dispatch.validate_valuation_policy_selection(selection, sources=sources),
            [],
        )
        self.assertEqual(
            selection["selectionSha256"],
            dispatch.canonical_sha256(
                {key: value for key, value in selection.items() if key != "selectionSha256"}
            ),
        )

    def test_frozen_v2_selector_bytes_remain_unchanged(self) -> None:
        selection_input, sources = self.selection_fixture()
        selection = dispatch.select_valuation_policy_set(
            selection_input, sources=sources
        )
        self.assertEqual(
            selection["selectionSha256"],
            "d94bbdbb2665da292283f2a638c25d0666e9bb1a74114697c82a67b5c2775999",
        )

    def test_policy_set_v3_selects_v5_and_projects_eligibility_v3(self) -> None:
        selection_input, sources = self.selection_fixture_v3()
        selection = dispatch.select_valuation_policy_set_v3(
            selection_input, sources=sources
        )
        self.assertEqual(
            selection["schemaVersion"], dispatch.SELECTION_OUTPUT_SCHEMA_VERSION_V3
        )
        self.assertEqual(selection["policySetVersion"], dispatch.POLICY_SET_VERSION_V3)
        self.assertEqual(selection["selectedPolicy"]["schemaVersion"], "scenario-policy-v5")
        self.assertEqual(
            dispatch.validate_valuation_policy_selection(selection, sources=sources),
            [],
        )

        ineligible_input = copy.deepcopy(selection_input)
        ineligible_input["candidates"][3]["input"]["targetInputs"][
            "capitalClaimBasis"
        ]["coverage"]["status"] = "partial"
        ineligible = dispatch.select_valuation_policy_set_v3(
            ineligible_input, sources=sources
        )
        self.assertIsNone(ineligible["selectedPolicyId"])
        self.assertEqual(
            ineligible["attempts"][3]["reasonCodes"],
            ["missing_or_invalid_controlled_capital_claim_ledger"],
        )
        eligibility = dispatch.build_valuation_eligibility_v3_from_selection(
            ineligible,
            research_date=AS_OF,
            reason="Controlled capital-claim coverage is incomplete.",
            unlock_condition="Freeze complete issuer and peer claim ledgers.",
        )
        self.assertEqual(eligibility["schemaVersion"], "valuation-eligibility-v3")
        self.assertEqual(eligibility["policySetVersion"], "valuation-policy-set-v3")
        self.assertEqual(
            eligibility["policyAttempts"][3]["reasonCodes"],
            ["missing_or_invalid_controlled_capital_claim_ledger"],
        )

    def test_v5_failures_cannot_emit_the_v4_convertible_reason_code(self) -> None:
        selection_input, sources = self.selection_fixture_v3()
        candidate = selection_input["candidates"][3]["input"]
        candidate["targetInputs"]["anchors"]["convertibleDebt"]["value"] = 2000.0
        candidate["targetInputs"]["capitalClaimBasis"]["claims"][0][
            "anchorValue"
        ] = 2000.0
        selection = dispatch.select_valuation_policy_set_v3(
            selection_input, sources=sources
        )
        reasons = selection["attempts"][3]["reasonCodes"]
        self.assertEqual(
            reasons, ["missing_or_invalid_controlled_capital_claim_ledger"]
        )
        self.assertNotIn("unsupported_convertible_claim_interaction", reasons)

    def test_selector_stops_at_first_eligible_policy(self) -> None:
        selection_input, sources = self.selection_fixture()
        first = ScenarioPolicyTests().input()
        first["ticker"] = "NBIS"
        first["asOfDate"] = AS_OF
        first["currentPrice"]["value"] = 20.0
        first["currentPrice"]["sourceIds"] = ["MARKET"]
        first["currentPrice"]["primarySourceIds"] = ["MARKET"]
        selection_input["candidates"][0]["input"] = first
        selection = dispatch.select_valuation_policy_set(
            selection_input, sources=sources
        )
        self.assertEqual(selection["selectedPolicyId"], "ordinary_source_forward")
        self.assertEqual(len(selection["attempts"]), 1)
        self.assertEqual(selection["attempts"][0]["status"], "selected")

    def test_selector_rejects_reordering_self_asserted_predecessors_and_tamper(self) -> None:
        selection_input, sources = self.selection_fixture()
        reordered = copy.deepcopy(selection_input)
        reordered["candidates"][0], reordered["candidates"][1] = (
            reordered["candidates"][1],
            reordered["candidates"][0],
        )
        with self.assertRaises(dispatch.ValuationPolicyDispatchError):
            dispatch.select_valuation_policy_set(reordered, sources=sources)

        asserted = copy.deepcopy(selection_input)
        asserted["candidates"][3]["input"]["targetInputs"][
            "predecessorPolicyAttempts"
        ] = [{"status": "ineligible"}]
        with self.assertRaises(dispatch.ValuationPolicyDispatchError):
            dispatch.select_valuation_policy_set(asserted, sources=sources)

        selection = dispatch.select_valuation_policy_set(
            selection_input, sources=sources
        )
        tampered = copy.deepcopy(selection)
        tampered["attempts"][2]["failureMessage"] = "producer assertion"
        self.assertTrue(
            dispatch.validate_valuation_policy_selection(tampered, sources=sources)
        )

    def test_selector_requires_one_complete_frozen_quote_identity(self) -> None:
        selection_input, sources = self.selection_fixture()

        different_source = copy.deepcopy(selection_input)
        quote = different_source["candidates"][0]["input"]["currentPrice"]
        quote["sourceIds"] = ["ALT-MARKET"]
        quote["primarySourceIds"] = ["ALT-MARKET"]
        different_source["candidates"][0]["sourceIds"] = [
            "ALT-MARKET",
            "EST-1",
            "FILING-1",
        ]
        different_sources = copy.deepcopy(sources)
        different_sources.append(
            {
                "id": "ALT-MARKET",
                "publishedAt": "2026-08-07",
                "authority": "market_data",
                "primary": True,
            }
        )
        with self.assertRaisesRegex(
            dispatch.ValuationPolicyDispatchError, "same frozen quote evidence"
        ):
            dispatch.select_valuation_policy_set(
                different_source, sources=different_sources
            )

        for field, value in (
            ("basis", "intraday_last"),
            ("unit", "usd_per_ordinary_share"),
        ):
            with self.subTest(field=field):
                changed = copy.deepcopy(selection_input)
                changed["candidates"][1]["input"]["currentPrice"][field] = value
                with self.assertRaisesRegex(
                    dispatch.ValuationPolicyDispatchError,
                    "same frozen quote evidence",
                ):
                    dispatch.select_valuation_policy_set(changed, sources=sources)

        different_date = copy.deepcopy(selection_input)
        different_date["candidates"][3]["input"]["marketComparison"][
            "currentPrice"
        ]["observedAt"] = AS_OF
        with self.assertRaisesRegex(
            dispatch.ValuationPolicyDispatchError, "observation date"
        ):
            dispatch.select_valuation_policy_set(different_date, sources=sources)

    def test_selection_cli_writes_and_revalidates_exact_artifact(self) -> None:
        selection_input, sources = self.selection_fixture()
        root = Path(tempfile.mkdtemp(prefix="valuation-selection-cli-"))
        self.addCleanup(
            lambda: __import__("shutil").rmtree(root, ignore_errors=True)
        )
        input_path = root / "input.json"
        sources_path = root / "sources.json"
        output_path = root / "selection.json"
        input_path.write_text(json.dumps(selection_input), encoding="utf-8")
        sources_path.write_text(json.dumps({"sources": sources}), encoding="utf-8")
        self.assertEqual(
            dispatch.main(
                [
                    "select",
                    "--input",
                    str(input_path),
                    "--sources",
                    str(sources_path),
                    "--output",
                    str(output_path),
                ]
            ),
            0,
        )
        artifact = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(
            artifact,
            dispatch.select_valuation_policy_set(selection_input, sources=sources),
        )
        self.assertEqual(
            dispatch.main(
                [
                    "validate-selection",
                    str(output_path),
                    "--sources",
                    str(sources_path),
                ]
            ),
            0,
        )

    def test_output_validation_routes_v2_and_rebuilds_v3(self) -> None:
        v2_policy = {"schemaVersion": "scenario-policy-v2"}
        with patch.object(
            dispatch, "validate_scenario_policy", return_value=["v2 sentinel"]
        ) as validator:
            self.assertEqual(
                dispatch.validate_valuation_policy(v2_policy, sources=[]),
                ["v2 sentinel"],
            )
            validator.assert_called_once_with(v2_policy, sources=[])

        v3_policy = {
            "schemaVersion": "scenario-policy-v3",
            "inputs": {"schemaVersion": "scenario-policy-input-v3"},
        }
        with patch.object(
            dispatch,
            "build_issuer_adjusted_scenario_policy",
            return_value=v3_policy,
        ) as builder:
            self.assertEqual(
                dispatch.validate_valuation_policy(v3_policy, sources=[]), []
            )
            builder.assert_called_once_with(v3_policy["inputs"], sources=[])

    def test_emitted_v3_inputs_reconstruct_without_weakening_tamper_detection(self) -> None:
        fixture = IssuerAdjustedScenarioPolicyTests().input()
        policy = build_issuer_adjusted_scenario_policy(fixture)
        self.assertEqual(dispatch.validate_valuation_policy(policy), [])
        self.assertEqual(
            dispatch.build_valuation_policy(policy["inputs"]), policy
        )
        tampered = copy.deepcopy(policy)
        tampered["inputs"]["anchors"]["forwardRevenue"]["value"] += 1
        self.assertTrue(dispatch.validate_valuation_policy(tampered))

    def test_unknown_or_missing_versions_fail_closed(self) -> None:
        with self.assertRaises(dispatch.ValuationPolicyDispatchError):
            dispatch.build_valuation_policy({"schemaVersion": "scenario-policy-input-v99"})
        with self.assertRaises(dispatch.ValuationPolicyDispatchError):
            dispatch.build_valuation_policy({})
        self.assertTrue(
            dispatch.validate_valuation_policy(
                {"schemaVersion": "scenario-policy-v99"}
            )[0].startswith("unsupported")
        )
        self.assertEqual(
            dispatch.validate_valuation_policy(None),
            ["scenarioPolicy must be an object"],
        )

    def test_alias_api_is_exact(self) -> None:
        self.assertIs(
            dispatch.build_scenario_policy_by_version,
            dispatch.build_valuation_policy,
        )
        self.assertIs(
            dispatch.validate_scenario_policy_by_version,
            dispatch.validate_valuation_policy,
        )


def valid_selection_fixture() -> tuple[dict, list[dict]]:
    """Reusable exact selector fixture without exporting a second TestCase class."""

    return ValuationPolicyDispatchTest().selection_fixture()


if __name__ == "__main__":
    unittest.main()

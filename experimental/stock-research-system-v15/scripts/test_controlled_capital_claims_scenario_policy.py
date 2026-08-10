#!/usr/bin/env python3
"""Focused mechanics and anti-double-count tests for the V5 policy.

The NBIS-labelled values below are synthetic mechanics fixtures only. They are
not source-backed NBIS research, a qualified real-issuer canary, or promotion
evidence; the release rubric explicitly forbids using them as any of those.
"""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

import test_preprofit_capital_intensive_scenario_policy as v4_fixture
from controlled_capital_claims_scenario_policy import (
    CAPITAL_CLAIM_SCHEMA_VERSION,
    INPUT_SCHEMA_VERSION,
    METHOD_VERSION,
    OUTPUT_SCHEMA_VERSION,
    PEER_SET_SCHEMA_VERSION,
    POLICY_ID,
    TARGET_BLOCK_SCHEMA_VERSION,
    ControlledCapitalClaimsScenarioPolicyError,
    build_controlled_capital_claims_scenario_policy,
    build_target_block,
    canonical_sha256,
    validate_controlled_capital_claims_scenario_policy,
)


AS_OF = v4_fixture.AS_OF
BALANCE_DATE = v4_fixture.BALANCE_DATE


def empty_capital_claim_basis(currency: str = "USD") -> dict:
    return {
        "schemaVersion": CAPITAL_CLAIM_SCHEMA_VERSION,
        "claimDate": BALANCE_DATE,
        "currency": currency,
        "coverage": {
            "status": "complete",
            "basis": "issuer_disclosed_convertible_and_preferred_claim_universe",
            "sourceIds": ["PRIMARY"],
            "primarySourceIds": ["PRIMARY"],
        },
        "claims": [],
    }


def convertible_claim(
    *,
    claim_id: str = "NOTE-2031",
    claim_type: str = "convertible_debt",
    anchor_value: float = 1000.0,
    senior_value: float = 1000.0,
    maximum_shares: float = 20.0,
) -> dict:
    return {
        "claimId": claim_id,
        "claimType": claim_type,
        "includedInAnchor": (
            "totalDebt" if claim_type == "convertible_debt" else "preferredEquity"
        ),
        "anchorValue": anchor_value,
        "seniorClaimValue": senior_value,
        "maximumConversionShares": maximum_shares,
        "payoffModel": "holder_max_senior_or_conversion",
        "conversionShareBasis": (
            "maximum_contractual_listed_security_equivalent_shares"
        ),
        "offsetDisposition": "none",
        "horizonCashDistributions": 0.0,
        "distributionTreatment": "none",
        "sourceIds": ["PRIMARY"],
        "primarySourceIds": ["PRIMARY"],
    }


def nonconvertible_preferred_claim(
    *, claim_id: str = "PREF-A", value: float = 500.0
) -> dict:
    return {
        "claimId": claim_id,
        "claimType": "nonconvertible_preferred",
        "includedInAnchor": "preferredEquity",
        "anchorValue": value,
        "seniorClaimValue": value,
        "maximumConversionShares": 0.0,
        "payoffModel": "fixed_senior_claim",
        "conversionShareBasis": "not_applicable",
        "offsetDisposition": "not_applicable",
        "horizonCashDistributions": 0.0,
        "distributionTreatment": "none",
        "sourceIds": ["PRIMARY"],
        "primarySourceIds": ["PRIMARY"],
    }


def peer_share_count_basis() -> dict:
    return {
        "schemaVersion": "point-in-time-share-count-v1",
        "shareCountDate": BALANCE_DATE,
        "unit": "listed_security_equivalent_millions",
        "ordinaryDilutionDisposition": "complete_no_claims",
        "basicSharesOutstanding": {
            "value": 100.0,
            "basis": "point_in_time_basic_shares_outstanding",
            "sourceIds": ["PRIMARY"],
            "primarySourceIds": ["PRIMARY"],
        },
        "ordinaryDilutiveClaims": [],
        "coverage": {
            "status": "complete",
            "basis": "issuer_disclosed_equity_claim_universe",
            "sourceIds": ["PRIMARY"],
            "primarySourceIds": ["PRIMARY"],
        },
    }


def peer(peer_number: int, forward_revenue: float) -> dict:
    row = v4_fixture.peer(peer_number, forward_revenue)
    row["convertibleDebt"] = v4_fixture.balance(
        0.0,
        unit="peer_currency_millions",
        basis="latest_reported_convertible_debt",
    )
    row["shareCountBasis"] = peer_share_count_basis()
    row["capitalClaimBasis"] = empty_capital_claim_basis(row["currency"])
    return row


def subject_anchors() -> dict:
    anchors = v4_fixture.subject_anchors()
    anchors["totalDebt"]["value"] = 1000.0
    anchors["convertibleDebt"]["value"] = 1000.0
    return anchors


def subject_capital_claim_basis() -> dict:
    basis = empty_capital_claim_basis()
    basis["claims"] = [convertible_claim()]
    return basis


def valid_input() -> dict:
    selected_ids = [f"PEER-{index}" for index in range(1, 6)]
    selection = {
        "peerSetId": "AI-INFRA-PEERS-2026-08-08-V2",
        "archetypeCode": "AI-INFRA-CAPITAL-INTENSIVE",
        "selectionRuleVersion": "capital-intensive-pure-play-peer-selection-v1",
        "frozenAt": "2026-07-31",
        "selectedPeerIds": selected_ids,
        "sourceIds": ["PEERSET"],
    }
    target_inputs = {
        "ticker": "NBIS",
        "instrumentId": "NASDAQ:NBIS",
        "issuerIdentity": {
            "ultimateParentId": "NEBIUS-GROUP-NV",
            "sourceIds": ["PRIMARY"],
            "primarySourceIds": ["PRIMARY"],
        },
        "asOfDate": AS_OF,
        "horizonMonths": 18,
        "valuationCurrency": "USD",
        "predecessorPolicyAttempts": v4_fixture.predecessor_attempts(),
        "anchors": subject_anchors(),
        "shareCountBasis": v4_fixture.share_count_basis(),
        "capitalClaimBasis": subject_capital_claim_basis(),
        "peerSet": {
            "schemaVersion": PEER_SET_SCHEMA_VERSION,
            "selection": selection,
            "selectionSha256": canonical_sha256(selection),
            "observationsFrozenAt": AS_OF,
            "observations": [
                peer(1, 400.0),
                peer(2, 480.0),
                peer(3, 560.0),
                peer(4, 640.0),
                peer(5, 720.0),
            ],
        },
        "contingentDilutionEffects": [],
    }
    return {
        "schemaVersion": INPUT_SCHEMA_VERSION,
        "policyId": POLICY_ID,
        "forecastMode": POLICY_ID,
        "targetInputs": target_inputs,
        "marketComparison": {
            "currentPrice": v4_fixture.market_price(
                20.0, unit="usd_per_listed_security"
            )
        },
    }


def valid_sources() -> list[dict]:
    return v4_fixture.valid_sources()


class ControlledCapitalClaimsScenarioPolicyTest(unittest.TestCase):
    def build(self, raw: dict | None = None) -> dict:
        return build_controlled_capital_claims_scenario_policy(
            raw or valid_input(), sources=valid_sources()
        )

    def test_builds_exact_v5_identity_and_four_hashes(self) -> None:
        policy = self.build()
        self.assertEqual(policy["schemaVersion"], OUTPUT_SCHEMA_VERSION)
        self.assertEqual(policy["methodVersion"], METHOD_VERSION)
        self.assertEqual(policy["targetBlock"]["schemaVersion"], TARGET_BLOCK_SCHEMA_VERSION)
        self.assertEqual(
            policy["targetBlock"]["targetInputSha256"],
            policy["targetInputSha256"],
        )
        self.assertEqual(
            policy["targetBlockSha256"], canonical_sha256(policy["targetBlock"])
        )
        unsigned = {key: value for key, value in policy.items() if key != "scenarioPolicySha256"}
        self.assertEqual(policy["scenarioPolicySha256"], canonical_sha256(unsigned))
        self.assertEqual(
            validate_controlled_capital_claims_scenario_policy(
                policy, sources=valid_sources()
            ),
            [],
        )

    def test_piecewise_solver_changes_optional_claim_settlement_by_scenario(self) -> None:
        policy = self.build()
        scenarios = {row["id"]: row for row in policy["scenarios"]}
        self.assertEqual(
            scenarios["bear"]["capitalClaimSettlements"][0]["settlement"],
            "senior_claim",
        )
        self.assertEqual(
            scenarios["base"]["capitalClaimSettlements"][0]["settlement"],
            "senior_claim",
        )
        self.assertEqual(
            scenarios["bull"]["capitalClaimSettlements"][0]["settlement"],
            "as_converted",
        )
        self.assertAlmostEqual(
            scenarios["bear"]["preContingentTargetPrice"],
            (3687.5 - 1000.0) / 120.0,
        )
        self.assertAlmostEqual(
            scenarios["bull"]["preContingentTargetPrice"],
            (880.0 / 0.12 - 250.0) / 140.0,
        )
        self.assertEqual(scenarios["bull"]["incrementalConvertibleShares"], 20.0)
        self.assertEqual(scenarios["bull"]["postConversionShares"], 140.0)

    def test_equal_threshold_convertible_claims_move_as_one_group(self) -> None:
        raw = valid_input()
        raw["targetInputs"]["anchors"]["totalDebt"]["value"] = 1500.0
        raw["targetInputs"]["anchors"]["convertibleDebt"]["value"] = 1500.0
        raw["targetInputs"]["capitalClaimBasis"]["claims"] = [
            convertible_claim(
                claim_id="NOTE-A",
                anchor_value=900.0,
                senior_value=900.0,
                maximum_shares=30.0,
            ),
            convertible_claim(
                claim_id="NOTE-B",
                anchor_value=600.0,
                senior_value=600.0,
                maximum_shares=20.0,
            ),
        ]
        policy = self.build(raw)
        scenarios = {row["id"]: row for row in policy["scenarios"]}
        self.assertEqual(
            [row["settlement"] for row in scenarios["bear"]["capitalClaimSettlements"]],
            ["senior_claim", "senior_claim"],
        )
        self.assertEqual(
            [row["settlement"] for row in scenarios["base"]["capitalClaimSettlements"]],
            ["as_converted", "as_converted"],
        )
        self.assertEqual(scenarios["base"]["incrementalConvertibleShares"], 50.0)

    def test_subject_current_price_is_isolated_from_every_target_value(self) -> None:
        original = self.build()
        changed_input = valid_input()
        changed_input["marketComparison"]["currentPrice"]["value"] = 40.0
        changed = self.build(changed_input)
        self.assertEqual(original["targetInputSha256"], changed["targetInputSha256"])
        self.assertEqual(original["targetBlockSha256"], changed["targetBlockSha256"])
        self.assertEqual(original["targetBlock"], changed["targetBlock"])
        self.assertEqual(
            [row["capitalClaimSettlements"] for row in original["scenarios"]],
            [row["capitalClaimSettlements"] for row in changed["scenarios"]],
        )
        self.assertEqual(
            [row["targetPrice"] for row in original["scenarios"]],
            [row["targetPrice"] for row in changed["scenarios"]],
        )
        self.assertNotEqual(
            [row["return"] for row in original["scenarios"]],
            [row["return"] for row in changed["scenarios"]],
        )

    def test_anchor_reconciliation_and_missing_coverage_fail_closed(self) -> None:
        mismatched = valid_input()
        mismatched["targetInputs"]["capitalClaimBasis"]["claims"][0][
            "anchorValue"
        ] = 999.0
        with self.assertRaisesRegex(
            ControlledCapitalClaimsScenarioPolicyError, "do not reconcile"
        ):
            self.build(mismatched)

        incomplete = valid_input()
        incomplete["targetInputs"]["capitalClaimBasis"]["coverage"][
            "status"
        ] = "partial"
        with self.assertRaisesRegex(
            ControlledCapitalClaimsScenarioPolicyError, "must be complete"
        ):
            self.build(incomplete)

    def test_claim_ids_cannot_overlap_ordinary_or_contingent_ledgers(self) -> None:
        overlap = valid_input()
        overlap["targetInputs"]["capitalClaimBasis"]["claims"][0][
            "claimId"
        ] = "ORDINARY-RSU"
        with self.assertRaisesRegex(
            ControlledCapitalClaimsScenarioPolicyError, "reuses claim IDs"
        ):
            self.build(overlap)

        contingent = valid_input()
        contingent["targetInputs"]["contingentDilutionEffects"] = [
            {
                "effectId": "EFFECT-1",
                "claimId": "NOTE-2031",
                "linkedEconomicEffectId": "ECON-1",
                "scenarioIds": ["bull"],
                "incrementalShares": 5.0,
                "milestoneDescription": "Milestone shares",
                "sourceIds": ["PRIMARY"],
                "primarySourceIds": ["PRIMARY"],
            }
        ]
        with self.assertRaisesRegex(
            ControlledCapitalClaimsScenarioPolicyError, "reuses claim IDs"
        ):
            self.build(contingent)

    def test_peer_share_and_claim_coverage_is_symmetric(self) -> None:
        incomplete = valid_input()
        incomplete["targetInputs"]["peerSet"]["observations"][0][
            "capitalClaimBasis"
        ]["coverage"]["status"] = "partial"
        with self.assertRaisesRegex(
            ControlledCapitalClaimsScenarioPolicyError, "must be complete"
        ):
            self.build(incomplete)

        converted_peer = valid_input()
        first = converted_peer["targetInputs"]["peerSet"]["observations"][0]
        first["totalDebt"]["value"] = 500.0
        first["convertibleDebt"]["value"] = 300.0
        first["capitalClaimBasis"]["claims"] = [
            convertible_claim(
                claim_id="PEER-NOTE",
                anchor_value=300.0,
                senior_value=300.0,
                maximum_shares=20.0,
            )
        ]
        policy = self.build(converted_peer)
        peer_row = policy["targetBlock"]["peerYieldDistribution"]["observations"][0]
        self.assertEqual(peer_row["straightDebtLocalCurrencyMillions"], 200.0)
        self.assertEqual(
            peer_row["convertibleCapitalClaimValueLocalCurrencyMillions"], 300.0
        )
        self.assertEqual(peer_row["enterpriseValueLocalCurrencyMillions"], 1300.0)

    def test_same_value_peer_share_source_drift_is_rejected(self) -> None:
        drift = valid_input()
        anchor = drift["targetInputs"]["peerSet"]["observations"][0][
            "basicSharesOutstanding"
        ]
        anchor["sourceIds"] = ["MARKET"]
        anchor["primarySourceIds"] = ["MARKET"]
        with self.assertRaisesRegex(
            ControlledCapitalClaimsScenarioPolicyError, "evidence drifts"
        ):
            self.build(drift)

        capital_drift = valid_input()
        coverage = capital_drift["targetInputs"]["capitalClaimBasis"]["coverage"]
        coverage["sourceIds"] = ["MARKET"]
        coverage["primarySourceIds"] = ["MARKET"]
        with self.assertRaisesRegex(
            ControlledCapitalClaimsScenarioPolicyError,
            "primary evidence for both reported anchors",
        ):
            self.build(capital_drift)

    def test_nonconvertible_preferred_is_fixed_and_deducted_once(self) -> None:
        baseline = self.build()
        with_preferred = valid_input()
        with_preferred["targetInputs"]["anchors"]["preferredEquity"]["value"] = 500.0
        with_preferred["targetInputs"]["capitalClaimBasis"]["claims"].append(
            nonconvertible_preferred_claim()
        )
        policy = self.build(with_preferred)
        funding = policy["targetBlock"]["fundingBridge"]
        self.assertEqual(funding["preferredEquityAnchorUsdMillions"], 500.0)
        self.assertEqual(funding["fixedPreferredClaimsUsdMillions"], 500.0)
        self.assertEqual(
            funding["claimsBeforeConvertibleSettlementUsdMillions"], 550.0
        )
        base_before = {row["id"]: row for row in baseline["scenarios"]}["base"]
        base_after = {row["id"]: row for row in policy["scenarios"]}["base"]
        self.assertAlmostEqual(
            base_before["commonValuePoolBeforeConvertibleClaims"]
            - base_after["commonValuePoolBeforeConvertibleClaims"],
            500.0,
        )

    def test_peer_preferred_anchor_is_not_double_counted_in_enterprise_value(self) -> None:
        raw = valid_input()
        first = raw["targetInputs"]["peerSet"]["observations"][0]
        first["preferredEquity"]["value"] = 100.0
        first["capitalClaimBasis"]["claims"] = [
            nonconvertible_preferred_claim(claim_id="PEER-PREF", value=100.0)
        ]
        policy = self.build(raw)
        peer_row = policy["targetBlock"]["peerYieldDistribution"]["observations"][0]
        self.assertEqual(peer_row["fixedPreferredClaimsLocalCurrencyMillions"], 100.0)
        self.assertEqual(peer_row["enterpriseValueLocalCurrencyMillions"], 1100.0)

    def test_target_block_and_validator_reject_tamper(self) -> None:
        policy = self.build()
        target = build_target_block(
            valid_input()["targetInputs"], sources=valid_sources()
        )
        self.assertEqual(target, policy["targetBlock"])
        tampered = copy.deepcopy(policy)
        tampered["scenarios"][2]["capitalClaimSettlements"][0][
            "economicClaimValue"
        ] += 1.0
        self.assertTrue(
            validate_controlled_capital_claims_scenario_policy(
                tampered, sources=valid_sources()
            )
        )

    def test_v15_schema_files_are_exact_versioned_json(self) -> None:
        schema_root = Path(__file__).resolve().parent.parent / "schemas"
        controlled = json.loads(
            (schema_root / "controlled-capital-claims-v1.schema.json").read_text(
                encoding="utf-8"
            )
        )
        peers = json.loads(
            (schema_root / "predeclared-peer-set-v2.schema.json").read_text(
                encoding="utf-8"
            )
        )
        selection = json.loads(
            (schema_root / "valuation-policy-selection-v3.schema.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            controlled["properties"]["schemaVersion"]["const"],
            CAPITAL_CLAIM_SCHEMA_VERSION,
        )
        self.assertEqual(
            peers["properties"]["schemaVersion"]["const"], PEER_SET_SCHEMA_VERSION
        )
        self.assertEqual(
            selection["properties"]["schemaVersion"]["const"],
            "valuation-policy-selection-v3",
        )


if __name__ == "__main__":
    unittest.main()

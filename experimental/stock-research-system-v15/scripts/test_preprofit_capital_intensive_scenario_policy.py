#!/usr/bin/env python3
"""Focused tests for the price-independent V4 target policy."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from preprofit_capital_intensive_scenario_policy import (
    INPUT_SCHEMA_VERSION,
    METHOD_VERSION,
    OUTPUT_SCHEMA_VERSION,
    POLICY_ID,
    PreprofitCapitalIntensiveScenarioPolicyError,
    build_preprofit_capital_intensive_scenario_policy,
    build_target_block,
    canonical_sha256,
    validate_preprofit_capital_intensive_scenario_policy,
)


AS_OF = "2026-08-08"
LTM_START = "2025-07-01"
LTM_END = "2026-06-30"
BALANCE_DATE = "2026-06-30"
HORIZON_END = "2028-02-08"
CONSENSUS_DATE = "2026-08-01"
MARKET_DATE = "2026-08-07"


def reported(
    value: float,
    *,
    unit: str,
    basis: str = "latest_twelve_months_reported",
) -> dict:
    return {
        "value": value,
        "basis": basis,
        "unit": unit,
        "sourceIds": ["PRIMARY"],
        "primarySourceIds": ["PRIMARY"],
        "periodStartDate": LTM_START,
        "periodEndDate": LTM_END,
    }


def balance(value: float, *, unit: str, basis: str = "latest_reported") -> dict:
    return {
        "value": value,
        "basis": basis,
        "unit": unit,
        "sourceIds": ["PRIMARY"],
        "primarySourceIds": ["PRIMARY"],
        "balanceSheetDate": BALANCE_DATE,
    }


def forward(value: float, *, unit: str, cumulative: bool = False) -> dict:
    return {
        "value": value,
        "basis": "consensus_median_cumulative" if cumulative else "consensus_median",
        "unit": unit,
        "sourceIds": ["CONSENSUS"],
        "primarySourceIds": [],
        "horizonEndDate": HORIZON_END,
        "observedAt": CONSENSUS_DATE,
        "consensusSnapshotId": "CONSENSUS-SNAPSHOT-2026-08-01",
    }


def market_price(value: float, *, unit: str) -> dict:
    return {
        "value": value,
        "basis": "frozen_market_close",
        "unit": unit,
        "sourceIds": ["MARKET"],
        "primarySourceIds": ["MARKET"],
        "observedAt": MARKET_DATE,
    }


def peer(peer_number: int, forward_revenue: float) -> dict:
    currency_unit = "peer_currency_millions"
    return {
        "peerId": f"PEER-{peer_number}",
        "ultimateParentId": f"PARENT-{peer_number}",
        "ticker": f"P{peer_number}",
        "currency": "USD",
        "purePlay": True,
        "archetypeCode": "AI-INFRA-CAPITAL-INTENSIVE",
        "currentPrice": market_price(
            10.0, unit="peer_currency_per_listed_security"
        ),
        "basicSharesOutstanding": balance(
            100.0,
            unit="listed_security_equivalent_millions",
            basis="latest_reported_basic_shares_outstanding",
        ),
        "cashAndEquivalents": balance(200.0, unit=currency_unit),
        "totalDebt": balance(200.0, unit=currency_unit),
        "leaseLiabilities": balance(0.0, unit=currency_unit),
        "preferredEquity": balance(0.0, unit=currency_unit),
        "nonControllingInterests": balance(0.0, unit=currency_unit),
        "ltmRevenue": reported(500.0, unit=currency_unit),
        "ltmCashCapex": reported(
            125.0,
            unit=currency_unit,
            basis="latest_twelve_months_reported_cash_capex",
        ),
        "forwardRevenue": forward(forward_revenue, unit=currency_unit),
        "forwardGrossMargin": forward(0.25, unit="ratio"),
        "sourceIds": ["PRIMARY"],
    }


def subject_anchors() -> dict:
    return {
        "ltmRevenue": reported(1000.0, unit="usd_millions"),
        "ltmGrossProfit": reported(300.0, unit="usd_millions"),
        "ltmOperatingIncome": reported(-100.0, unit="usd_millions"),
        "ltmOperatingCashFlow": reported(-150.0, unit="usd_millions"),
        "ltmCashCapex": reported(
            300.0,
            unit="usd_millions",
            basis="latest_twelve_months_reported_cash_capex",
        ),
        "cashAndEquivalents": balance(1000.0, unit="usd_millions"),
        "totalDebt": balance(200.0, unit="usd_millions"),
        "convertibleDebt": balance(
            0.0,
            unit="usd_millions",
            basis="latest_reported_convertible_debt",
        ),
        "leaseLiabilities": balance(50.0, unit="usd_millions"),
        "preferredEquity": balance(0.0, unit="usd_millions"),
        "nonControllingInterests": balance(0.0, unit="usd_millions"),
        "forwardRevenue": forward(2500.0, unit="usd_millions"),
        "forwardGrossMargin": forward(0.30, unit="ratio"),
        "forwardCumulativeOperatingCashFlow": forward(
            -300.0, unit="usd_millions", cumulative=True
        ),
        "forwardCumulativeCashCapex": forward(
            900.0, unit="usd_millions", cumulative=True
        ),
    }


def share_count_basis() -> dict:
    return {
        "schemaVersion": "point-in-time-share-count-v1",
        "shareCountDate": BALANCE_DATE,
        "unit": "listed_security_equivalent_millions",
        "ordinaryDilutionDisposition": "complete_with_claims",
        "basicSharesOutstanding": {
            "value": 100.0,
            "basis": "point_in_time_basic_shares_outstanding",
            "sourceIds": ["PRIMARY"],
            "primarySourceIds": ["PRIMARY"],
        },
        "ordinaryDilutiveClaims": [
            {
                "claimId": "ORDINARY-RSU",
                "claimType": "restricted_stock_units",
                "incrementalShares": 20.0,
                "basis": "gross_point_in_time_listed_security_equivalent_claim",
                "sourceIds": ["PRIMARY"],
                "primarySourceIds": ["PRIMARY"],
            }
        ],
        "coverage": {
            "status": "complete",
            "basis": "issuer_disclosed_equity_claim_universe",
            "sourceIds": ["PRIMARY"],
            "primarySourceIds": ["PRIMARY"],
        },
    }


def predecessor_attempts() -> list[dict]:
    return [
        {
            "policyId": "ordinary_source_forward",
            "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
            "status": "ineligible",
            "reasonCodes": ["nonpositive_reported_operating_income"],
            "sourceIds": ["PRIMARY"],
        },
        {
            "policyId": "ordinary_reported_trend",
            "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
            "status": "ineligible",
            "reasonCodes": ["nonpositive_reported_operating_income"],
            "sourceIds": ["PRIMARY"],
        },
        {
            "policyId": "issuer_adjusted_reported_trend",
            "methodVersion": "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
            "status": "ineligible",
            "reasonCodes": ["incomplete_issuer_adjusted_reconciliation"],
            "sourceIds": ["PRIMARY"],
        },
    ]


def valid_input() -> dict:
    selected_ids = [f"PEER-{index}" for index in range(1, 6)]
    selection = {
        "peerSetId": "AI-INFRA-PEERS-2026-08-08",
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
        "predecessorPolicyAttempts": predecessor_attempts(),
        "anchors": subject_anchors(),
        "shareCountBasis": share_count_basis(),
        "peerSet": {
            "schemaVersion": "predeclared-peer-set-v1",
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
            "currentPrice": market_price(20.0, unit="usd_per_listed_security")
        },
    }


def valid_sources() -> list[dict]:
    return [
        {
            "id": "PRIMARY",
            "publishedAt": "2026-07-31",
            "primary": True,
            "authority": "company_primary",
        },
        {
            "id": "CONSENSUS",
            "publishedAt": CONSENSUS_DATE,
            "authority": "authoritative_consensus",
        },
        {
            "id": "MARKET",
            "publishedAt": MARKET_DATE,
            "primary": True,
            "authority": "market_data",
        },
        {
            "id": "PEERSET",
            "publishedAt": "2026-07-31",
            "authority": "primary_research",
        },
    ]


class PreprofitCapitalIntensivePolicyTest(unittest.TestCase):
    def build(self, raw: dict | None = None) -> dict:
        return build_preprofit_capital_intensive_scenario_policy(
            raw or valid_input(), sources=valid_sources()
        )

    def test_builds_exact_v4_policy_and_nearest_rank_targets(self) -> None:
        policy = self.build()
        self.assertEqual(policy["schemaVersion"], OUTPUT_SCHEMA_VERSION)
        self.assertEqual(policy["policyId"], POLICY_ID)
        self.assertEqual(policy["methodVersion"], METHOD_VERSION)
        self.assertEqual(policy["valuationDataQuality"], "complete")
        distribution = policy["targetBlock"]["peerYieldDistribution"]
        self.assertEqual(distribution["quantileMethod"], "nearest-rank")
        self.assertEqual(distribution["peerCount"], 5)
        self.assertAlmostEqual(distribution["q25"], 0.12)
        self.assertAlmostEqual(distribution["q50"], 0.14)
        self.assertAlmostEqual(distribution["q75"], 0.16)
        scenarios = {row["id"]: row for row in policy["scenarios"]}
        self.assertAlmostEqual(scenarios["bear"]["targetPrice"], 3487.5 / 120.0)
        self.assertAlmostEqual(
            scenarios["base"]["targetPrice"], (750.0 / 0.14 - 450.0) / 120.0
        )
        self.assertAlmostEqual(
            scenarios["bull"]["targetPrice"], (880.0 / 0.12 - 450.0) / 120.0
        )
        self.assertEqual(
            policy["targetInputSha256"],
            canonical_sha256(policy["inputs"]["targetInputs"]),
        )
        self.assertEqual(
            policy["targetBlockSha256"], canonical_sha256(policy["targetBlock"])
        )
        without_hash = dict(policy)
        digest = without_hash.pop("scenarioPolicySha256")
        self.assertEqual(digest, canonical_sha256(without_hash))
        self.assertEqual(
            build_target_block(valid_input()["targetInputs"], sources=valid_sources()),
            policy["targetBlock"],
        )

    def test_funding_bridge_uses_min_ocf_and_max_capex(self) -> None:
        funding = self.build()["targetBlock"]["fundingBridge"]
        self.assertEqual(funding["annualizedLtmOperatingCashFlowUsdMillions"], -225.0)
        self.assertEqual(funding["selectedOperatingCashFlowUsdMillions"], -300.0)
        self.assertEqual(funding["annualizedLtmCashCapexUsdMillions"], 450.0)
        self.assertEqual(funding["selectedCashCapexUsdMillions"], 900.0)
        self.assertEqual(funding["debtLikeClaimsUsdMillions"], 250.0)
        self.assertEqual(
            funding["convertibleDebtIncludedInTotalDebtUsdMillions"], 0.0
        )
        self.assertEqual(funding["netFundingAdjustmentUsdMillions"], -450.0)

    def test_point_in_time_share_ledger_defines_the_base_denominator(self) -> None:
        policy = self.build()
        derived = policy["derived"]
        self.assertEqual(derived["basicSharesOutstanding"], 100.0)
        self.assertEqual(derived["ordinaryDilutiveShares"], 20.0)
        self.assertEqual(derived["baseDilutedShares"], 120.0)
        for scenario in policy["scenarios"]:
            self.assertEqual(scenario["baseDilutedShares"], 120.0)
            self.assertNotIn("reportedDilutedShares", scenario)
            self.assertNotIn("preDilutionTargetPrice", scenario)
            self.assertAlmostEqual(
                scenario["preContingentTargetPrice"],
                scenario["equityValue"] / 120.0,
            )
            self.assertAlmostEqual(
                scenario["targetPrice"],
                scenario["equityValue"] / scenario["dilutedShares"],
            )

    def test_old_weighted_average_share_anchor_cannot_substitute_for_ledger(self) -> None:
        old_anchor = valid_input()
        old_anchor["targetInputs"].pop("shareCountBasis")
        old_anchor["targetInputs"]["anchors"]["basicSharesOutstanding"] = balance(
            100.0,
            unit="listed_security_equivalent_millions",
            basis="latest_reported_basic_shares_outstanding",
        )
        old_anchor["targetInputs"]["anchors"]["dilutedShares"] = balance(
            100.0,
            unit="listed_security_equivalent_millions",
            basis="latest_reported_diluted_weighted_average",
        )
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "shareCountBasis",
        ):
            self.build(old_anchor)

    def test_share_count_contract_rejects_incomplete_or_ambiguous_ledgers(self) -> None:
        mutations: list[tuple[str, dict]] = []

        bad_schema = valid_input()
        bad_schema["targetInputs"]["shareCountBasis"]["schemaVersion"] = "draft"
        mutations.append(("schemaVersion", bad_schema))

        future_date = valid_input()
        future_date["targetInputs"]["shareCountBasis"]["shareCountDate"] = "2026-08-09"
        mutations.append(("post-as-of or stale", future_date))

        stale_date = valid_input()
        stale_date["targetInputs"]["shareCountBasis"]["shareCountDate"] = "2026-03-31"
        mutations.append(("post-as-of or stale", stale_date))

        bad_unit = valid_input()
        bad_unit["targetInputs"]["shareCountBasis"]["unit"] = "shares"
        mutations.append(("unit", bad_unit))

        bad_basic_basis = valid_input()
        bad_basic_basis["targetInputs"]["shareCountBasis"][
            "basicSharesOutstanding"
        ]["basis"] = "latest_reported_diluted_weighted_average"
        mutations.append(("basicSharesOutstanding.basis", bad_basic_basis))

        zero_basic = valid_input()
        zero_basic["targetInputs"]["shareCountBasis"][
            "basicSharesOutstanding"
        ]["value"] = 0.0
        mutations.append(("must be positive", zero_basic))

        incomplete_coverage = valid_input()
        incomplete_coverage["targetInputs"]["shareCountBasis"]["coverage"][
            "status"
        ] = "partial"
        mutations.append(("coverage.status must be complete", incomplete_coverage))

        wrong_coverage_basis = valid_input()
        wrong_coverage_basis["targetInputs"]["shareCountBasis"]["coverage"][
            "basis"
        ] = "management_estimate"
        mutations.append(("coverage.basis", wrong_coverage_basis))

        no_claim_disposition = valid_input()
        no_claim_disposition["targetInputs"]["shareCountBasis"][
            "ordinaryDilutionDisposition"
        ] = "complete_no_claims"
        mutations.append(("conflicts with ordinaryDilutiveClaims", no_claim_disposition))

        missing_claims = valid_input()
        missing_claims["targetInputs"]["shareCountBasis"][
            "ordinaryDilutiveClaims"
        ] = []
        mutations.append(("requires ordinaryDilutiveClaims", missing_claims))

        unsupported_claim = valid_input()
        unsupported_claim["targetInputs"]["shareCountBasis"][
            "ordinaryDilutiveClaims"
        ][0]["claimType"] = "convertible_debt"
        mutations.append(("claimType is unsupported", unsupported_claim))

        net_claim = valid_input()
        net_claim["targetInputs"]["shareCountBasis"]["ordinaryDilutiveClaims"][
            0
        ]["basis"] = "treasury_stock_method_incremental_claim"
        mutations.append((r"ordinaryDilutiveClaims\[0\].basis", net_claim))

        nonpositive_claim = valid_input()
        nonpositive_claim["targetInputs"]["shareCountBasis"][
            "ordinaryDilutiveClaims"
        ][0]["incrementalShares"] = 0.0
        mutations.append(("incrementalShares must be positive", nonpositive_claim))

        duplicate_claim = valid_input()
        duplicate_claim["targetInputs"]["shareCountBasis"][
            "ordinaryDilutiveClaims"
        ].append(
            copy.deepcopy(
                duplicate_claim["targetInputs"]["shareCountBasis"][
                    "ordinaryDilutiveClaims"
                ][0]
            )
        )
        mutations.append(("claimId duplicates", duplicate_claim))

        mixed_primary = valid_input()
        mixed_primary["targetInputs"]["shareCountBasis"][
            "ordinaryDilutiveClaims"
        ][0]["primarySourceIds"] = ["MISSING"]
        mutations.append(("must be a subset", mixed_primary))

        for expected_error, raw in mutations:
            with self.subTest(expected_error=expected_error):
                with self.assertRaisesRegex(
                    PreprofitCapitalIntensiveScenarioPolicyError,
                    expected_error,
                ):
                    self.build(raw)

    def test_share_count_sources_resolve_and_do_not_predate_the_count(self) -> None:
        unresolved = valid_sources()
        unresolved[0]["id"] = "RENAMED"
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError, "unresolved source PRIMARY"
        ):
            build_preprofit_capital_intensive_scenario_policy(
                valid_input(), sources=unresolved
            )

        predated = valid_sources()
        predated[0]["publishedAt"] = "2026-06-29"
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "predates shareCountDate",
        ):
            build_preprofit_capital_intensive_scenario_policy(
                valid_input(), sources=predated
            )

        independent_date = valid_input()
        independent_date["targetInputs"]["shareCountBasis"][
            "shareCountDate"
        ] = "2026-07-15"
        self.build(independent_date)

    def test_convertible_or_preferred_claim_interactions_block_v4(self) -> None:
        convertible = valid_input()
        convertible["targetInputs"]["anchors"]["convertibleDebt"]["value"] = 1.0
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "unsupported_convertible_claim_interaction",
        ):
            self.build(convertible)

        preferred = valid_input()
        preferred["targetInputs"]["anchors"]["preferredEquity"]["value"] = 1.0
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "unsupported_convertible_claim_interaction",
        ):
            self.build(preferred)

    def test_subject_price_mutation_cannot_move_targets_or_target_hashes(self) -> None:
        original = self.build()
        mutated_input = valid_input()
        mutated_input["marketComparison"]["currentPrice"]["value"] = 40.0
        mutated = self.build(mutated_input)
        self.assertEqual(original["targetInputSha256"], mutated["targetInputSha256"])
        self.assertEqual(original["targetBlockSha256"], mutated["targetBlockSha256"])
        self.assertEqual(original["targetBlock"], mutated["targetBlock"])
        self.assertEqual(original["derived"], mutated["derived"])
        self.assertEqual(
            [row["targetPrice"] for row in original["scenarios"]],
            [row["targetPrice"] for row in mutated["scenarios"]],
        )
        self.assertNotEqual(original["inputSha256"], mutated["inputSha256"])
        self.assertNotEqual(
            [row["return"] for row in original["scenarios"]],
            [row["return"] for row in mutated["scenarios"]],
        )
        self.assertNotEqual(
            original["scenarioPolicySha256"], mutated["scenarioPolicySha256"]
        )

    def test_contingent_dilution_is_applied_exactly_once(self) -> None:
        raw = valid_input()
        raw["targetInputs"]["contingentDilutionEffects"] = [
            {
                "effectId": "MILESTONE-SHARES",
                "claimId": "CONTINGENT-MILESTONE-SHARES",
                "linkedEconomicEffectId": "MILESTONE-1",
                "scenarioIds": ["bull"],
                "incrementalShares": 10.0,
                "milestoneDescription": "Contract milestone consideration",
                "sourceIds": ["PRIMARY"],
                "primarySourceIds": ["PRIMARY"],
            }
        ]
        policy = self.build(raw)
        bull = next(row for row in policy["scenarios"] if row["id"] == "bull")
        self.assertEqual(bull["incrementalContingentShares"], 10.0)
        self.assertEqual(bull["dilutedShares"], 130.0)
        self.assertEqual(bull["baseDilutedShares"], 120.0)
        self.assertAlmostEqual(bull["dilutionFactor"], 120.0 / 130.0)
        self.assertAlmostEqual(
            bull["preContingentTargetPrice"], bull["equityValue"] / 120.0
        )
        self.assertAlmostEqual(bull["targetPrice"], bull["equityValue"] / 130.0)
        scenario_by_id = {row["id"]: row for row in policy["scenarios"]}
        self.assertEqual(scenario_by_id["bear"]["dilutedShares"], 120.0)
        self.assertEqual(scenario_by_id["base"]["dilutedShares"], 120.0)

    def test_ordinary_and_contingent_claim_ids_must_be_disjoint(self) -> None:
        raw = valid_input()
        raw["targetInputs"]["contingentDilutionEffects"] = [
            {
                "effectId": "MILESTONE-SHARES",
                "claimId": "ORDINARY-RSU",
                "linkedEconomicEffectId": "MILESTONE-1",
                "scenarioIds": ["bull"],
                "incrementalShares": 10.0,
                "milestoneDescription": "Contract milestone consideration",
                "sourceIds": ["PRIMARY"],
                "primarySourceIds": ["PRIMARY"],
            }
        ]
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "reuse claim IDs",
        ):
            self.build(raw)

    def test_strict_eligibility_gates_fail_closed(self) -> None:
        mutations = []

        positive_income = valid_input()
        positive_income["targetInputs"]["anchors"]["ltmOperatingIncome"]["value"] = 1.0
        mutations.append(positive_income)

        low_capital_intensity = valid_input()
        low_capital_intensity["targetInputs"]["anchors"]["ltmCashCapex"]["value"] = 199.0
        mutations.append(low_capital_intensity)

        non_usd = valid_input()
        non_usd["targetInputs"]["valuationCurrency"] = "EUR"
        mutations.append(non_usd)

        predecessor_eligible = valid_input()
        predecessor_eligible["targetInputs"]["predecessorPolicyAttempts"][0]["status"] = "eligible"
        mutations.append(predecessor_eligible)

        non_pure_play = valid_input()
        non_pure_play["targetInputs"]["peerSet"]["observations"][0]["purePlay"] = False
        mutations.append(non_pure_play)

        bad_selection_hash = valid_input()
        bad_selection_hash["targetInputs"]["peerSet"]["selectionSha256"] = "0" * 64
        mutations.append(bad_selection_hash)

        bad_horizon = valid_input()
        for name in ("forwardRevenue", "forwardGrossMargin"):
            bad_horizon["targetInputs"]["peerSet"]["observations"][0][name][
                "horizonEndDate"
            ] = "2029-02-08"
        mutations.append(bad_horizon)

        subject_price_leak = valid_input()
        subject_price_leak["targetInputs"]["currentPrice"] = subject_price_leak[
            "marketComparison"
        ]["currentPrice"]
        mutations.append(subject_price_leak)

        impossible_funding = valid_input()
        impossible_funding["targetInputs"]["anchors"]["cashAndEquivalents"]["value"] = 0.0
        impossible_funding["targetInputs"]["anchors"]["totalDebt"]["value"] = 10000.0
        mutations.append(impossible_funding)

        for raw in mutations:
            with self.subTest(mutation=mutations.index(raw)):
                with self.assertRaises(PreprofitCapitalIntensiveScenarioPolicyError):
                    self.build(raw)

    def test_any_nonpositive_scenario_equity_value_blocks_instead_of_flooring(self) -> None:
        raw = valid_input()
        # Produces a negative bear equity value while base remains positive.
        raw["targetInputs"]["anchors"]["totalDebt"]["value"] = 3750.0
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "bear equity value is non-positive",
        ):
            self.build(raw)

    def test_cross_listing_of_issuer_parent_is_rejected(self) -> None:
        raw = valid_input()
        raw["targetInputs"]["peerSet"]["observations"][0][
            "ultimateParentId"
        ] = raw["targetInputs"]["issuerIdentity"]["ultimateParentId"].lower()
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "ultimate parent or another listing",
        ):
            self.build(raw)

    def test_selection_is_evidenced_before_observations_are_frozen(self) -> None:
        same_day = valid_input()
        same_day["targetInputs"]["peerSet"]["selection"]["frozenAt"] = AS_OF
        selection = same_day["targetInputs"]["peerSet"]["selection"]
        same_day["targetInputs"]["peerSet"]["selectionSha256"] = canonical_sha256(
            selection
        )
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "selection and observation freeze dates are invalid",
        ):
            self.build(same_day)

        late_selection_source = valid_sources()
        late_selection_source[-1]["publishedAt"] = "2026-08-01"
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "published after selection.frozenAt",
        ):
            build_preprofit_capital_intensive_scenario_policy(
                valid_input(), sources=late_selection_source
            )

        preselection_market_source = valid_sources()
        preselection_market_source[2]["publishedAt"] = "2026-07-30"
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError,
            "must postdate selection",
        ):
            build_preprofit_capital_intensive_scenario_policy(
                valid_input(), sources=preselection_market_source
            )

    def test_peer_count_and_exact_observation_membership_are_enforced(self) -> None:
        raw = valid_input()
        selection = raw["targetInputs"]["peerSet"]["selection"]
        selection["selectedPeerIds"].pop()
        raw["targetInputs"]["peerSet"]["observations"].pop()
        raw["targetInputs"]["peerSet"]["selectionSha256"] = canonical_sha256(selection)
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError, "5-12 peers"
        ):
            self.build(raw)

    def test_source_ledger_is_resolved_primary_and_as_of_safe(self) -> None:
        future_sources = valid_sources()
        future_sources[0]["publishedAt"] = "2026-08-09"
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError, "post-as-of"
        ):
            build_preprofit_capital_intensive_scenario_policy(
                valid_input(), sources=future_sources
            )
        nonprimary = valid_sources()
        nonprimary[0].pop("primary")
        nonprimary[0]["authority"] = "secondary"
        with self.assertRaisesRegex(
            PreprofitCapitalIntensiveScenarioPolicyError, "not primary"
        ):
            build_preprofit_capital_intensive_scenario_policy(
                valid_input(), sources=nonprimary
            )

    def test_validator_detects_target_tampering(self) -> None:
        policy = self.build()
        self.assertEqual(
            validate_preprofit_capital_intensive_scenario_policy(
                policy, sources=valid_sources()
            ),
            [],
        )
        tampered = copy.deepcopy(policy)
        tampered["scenarios"][1]["targetPrice"] += 1.0
        errors = validate_preprofit_capital_intensive_scenario_policy(
            tampered, sources=valid_sources()
        )
        self.assertTrue(any("scenarios" in error for error in errors))

    def test_peer_schema_is_valid_json_and_names_the_exact_version(self) -> None:
        schema_path = (
            Path(__file__).resolve().parent.parent
            / "schemas"
            / "predeclared-peer-set-v1.schema.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(
            schema["properties"]["schemaVersion"]["const"],
            "predeclared-peer-set-v1",
        )
        self.assertEqual(schema["properties"]["observations"]["minItems"], 5)
        self.assertEqual(schema["properties"]["observations"]["maxItems"], 12)

    def test_canonical_schema_names_the_exact_v4_share_contract(self) -> None:
        schema_path = (
            Path(__file__).resolve().parent.parent
            / "schemas"
            / "canonical-research-packet-v1.schema.json"
        )
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        definitions = schema["$defs"]
        share_basis = definitions["preprofitShareCountBasis"]
        self.assertEqual(
            share_basis["properties"]["schemaVersion"]["const"],
            "point-in-time-share-count-v1",
        )
        self.assertIn("ordinaryDilutiveClaims", share_basis["required"])
        self.assertIn("coverage", share_basis["required"])
        scenario_required = set(definitions["scenarioPolicyV4Scenario"]["required"])
        self.assertIn("baseDilutedShares", scenario_required)
        self.assertIn("preContingentTargetPrice", scenario_required)
        self.assertNotIn("reportedDilutedShares", scenario_required)
        self.assertNotIn("preDilutionTargetPrice", scenario_required)
        target_inputs = definitions["scenarioPolicyV4"]["properties"]["inputs"][
            "properties"
        ]["targetInputs"]
        self.assertIn("shareCountBasis", target_inputs["required"])
        self.assertEqual(
            target_inputs["properties"]["shareCountBasis"]["$ref"],
            "#/$defs/preprofitShareCountBasis",
        )


if __name__ == "__main__":
    unittest.main()

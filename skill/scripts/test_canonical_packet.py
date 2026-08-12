#!/usr/bin/env python3
"""Regression tests for canonical packet normalization and release invariants."""

from __future__ import annotations

import copy
import json
import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from canonical_packet import (  # noqa: E402
    CanonicalPacketError,
    _normalize_valuation,
    canonical_publication_mode,
    canonical_json_bytes,
    canonical_sha256,
    decision_prose_errors,
    normalize_canonical_packet,
    validate_canonical_packet,
)
from integrated_views import RESEARCH_ONLY_DECISION_POINTERS  # noqa: E402
from test_integrated_views import IntegratedViewsTests  # noqa: E402
from scenario_policy import build_scenario_policy  # noqa: E402
from decision_policy import (  # noqa: E402
    derive_recommendation_class,
    derive_two_x_verdict,
)
from technical_entry import build_technical_entry  # noqa: E402


class CanonicalPacketTests(unittest.TestCase):
    def test_schema_declares_packet_v19_sparse_executive_summary_arrays(self) -> None:
        schema_path = SCRIPT_DIR.parent / "schemas" / "canonical-research-packet-v1.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        for name in ("executiveSummaryV1Sparse", "executiveSummaryV2Sparse"):
            definition = schema["$defs"][name]
            self.assertEqual(0, definition["properties"]["gtmTakeawayIds"]["minItems"])
            self.assertEqual(0, definition["properties"]["leadershipChallengeIds"]["minItems"])
            self.assertEqual(0, definition["properties"]["watchReferences"]["minItems"])
        serialized_conditions = json.dumps(schema["allOf"], sort_keys=True)
        self.assertIn("partial_with_explicit_gaps", serialized_conditions)
        self.assertIn("not_applicable", serialized_conditions)
        self.assertIn("gtmMarket", serialized_conditions)
        self.assertIn("leadershipExecution", serialized_conditions)

    def test_v3_scenario_policy_is_not_rebuilt_by_v2_builder(self) -> None:
        scenarios = [
            {
                "id": identifier,
                "probability": probability,
                "targetPrice": target,
                "return": target / 10.0 - 1,
            }
            for identifier, probability, target in (
                ("bear", 0.25, 8.0),
                ("base", 0.50, 12.0),
                ("bull", 0.25, 16.0),
            )
        ]
        policy = {
            "schemaVersion": "scenario-policy-v3",
            "methodVersion": "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
            "valuationDataQuality": "complete",
            "horizonMonths": 18,
            "inputs": {
                "currentPrice": {"value": 10.0},
                "anchors": {"ltmRevenue": {"value": 100.0}},
            },
            "scenarios": scenarios,
        }
        valuation = {
            "scenarioPolicy": policy,
            "currentPrice": 10.0,
            "scenarios": copy.deepcopy(scenarios),
        }
        decision = {
            "currentPrice": 10.0,
            "twoXVerdict": derive_two_x_verdict(10.0, scenarios),
        }
        with (
            patch("canonical_packet.validate_scenario_policy_v3", return_value=[]),
            patch(
                "canonical_packet.build_scenario_policy",
                side_effect=AssertionError("V3 must not enter the V2 builder"),
            ),
        ):
            normalized = _normalize_valuation(valuation, decision, sources=[])
        self.assertEqual(normalized["scenarioPolicy"], policy)
        self.assertEqual(normalized["expectedTarget"], 12.0)

    def synthetic_ohlcv(self, current_price: float, count: int = 220) -> list[dict]:
        final_date = date(2026, 7, 10)
        first_date = final_date - timedelta(days=count - 1)
        rows: list[dict] = []
        for index in range(count):
            close = 80.0 + 0.09 * index + 1.75 * math.sin(index / 7.0)
            if index == count - 1:
                close = current_price
            open_price = close - 0.25
            rows.append(
                {
                    "date": (first_date + timedelta(days=index)).isoformat(),
                    "open": open_price,
                    "high": max(open_price, close) + 1.0,
                    "low": min(open_price, close) - 1.0,
                    "close": close,
                    "adjustedClose": close,
                    "volume": 1_000_000 + index,
                }
            )
        return rows

    def legacy_components(self) -> tuple[dict, dict, dict]:
        current_price = 101.12500000000001
        technical = build_technical_entry(
            self.synthetic_ohlcv(current_price),
            as_of_date="2026-07-10",
            source_ids=["SRC-MARKET"],
        )
        technical["instrumentId"] = "AMD-XNAS-COMMON"
        def reported(value, basis, unit="reporting_currency_millions"):
            anchor = {
                "value": value,
                "basis": basis,
                "unit": unit,
                "sourceIds": ["SRC-PRIMARY"],
                "primarySourceIds": ["SRC-PRIMARY"],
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
            "basis": "management_guidance_midpoint",
            "unit": unit,
            "horizonEndDate": "2027-12-31",
            "observedAt": "2026-07-01",
            "sourceIds": ["SRC-PRIMARY"],
            "primarySourceIds": ["SRC-PRIMARY"],
        }
        scenario_policy = build_scenario_policy(
            {
                "schemaVersion": "scenario-policy-input-v2",
                "ticker": "AMD",
                "asOfDate": "2026-07-10",
                "horizonMonths": 18,
                "forecastMode": "source_forward",
                "currentPrice": {
                    "value": current_price,
                    "basis": "frozen_market_close",
                    "unit": "trading_currency_per_listed_security",
                    "sourceIds": ["SRC-MARKET"],
                    "primarySourceIds": ["SRC-MARKET"],
                },
                "anchors": {
                    "ltmRevenue": reported(2_000.0, "latest_twelve_months_reported"),
                    "ltmOperatingIncome": reported(300.0, "latest_twelve_months_reported"),
                    "priorLtmRevenue": reported(1_850.0, "prior_twelve_months_reported"),
                    "priorLtmOperatingIncome": reported(260.0, "prior_twelve_months_reported"),
                    "forwardRevenue": forward(2_300.0, "reporting_currency_millions"),
                    "forwardOperatingMargin": forward(0.15, "ratio"),
                    "dilutedShares": reported(
                        105.0,
                        "latest_reported_diluted_weighted_average",
                        "listed_security_equivalent_millions",
                    ),
                },
                "contingentDilutionEffects": [],
            }
        )
        valuation_scenarios = copy.deepcopy(scenario_policy["scenarios"])
        expected_return = (
            sum(row["probability"] * row["targetPrice"] for row in valuation_scenarios)
            / current_price
            - 1
        )
        loss_probability = sum(
            row["probability"]
            for row in valuation_scenarios
            if row["targetPrice"] < current_price
        )
        decision = {
            "instrumentId": "AMD-XNAS-COMMON",
            "recommendationClass": derive_recommendation_class(
                data_quality=scenario_policy["valuationDataQuality"],
                current_price=current_price,
                expected_return=expected_return,
                loss_probability=loss_probability,
                scenarios=valuation_scenarios,
            ),
            "vehicle": "Buy through unlevered common shares; do not use derivatives without separate instrument research.",
            "primaryDownside": "Over 12–18 months, slower customer adoption could compress revenue growth and valuation, reducing owner returns.",
            "falsifier": "At the next quarterly review, two reported revenue misses would downgrade the recommendation to watch.",
            "technicalPosture": technical["posture"],
            "twoXVerdict": derive_two_x_verdict(current_price, valuation_scenarios),
            "currentPrice": current_price,
            "expectedReturn": expected_return,
            "lossProbability": loss_probability,
            "twoXRequiredPrice": 2 * current_price,
            "buyRange": copy.deepcopy(technical["buyRange"]),
            "scenarios": [
                {
                    "scenarioId": row["id"].upper(),
                    "probability": row["probability"],
                    "targetPrice": row["targetPrice"],
                }
                for row in valuation_scenarios
            ],
            "dilution": {"basicShares": 100.0, "dilutedShares": 105.0, "dilutionPct": 0.05},
            "sourceIds": ["SRC-PRIMARY", "SRC-MARKET"],
            "claimIds": ["CLM-1"],
            "bridgeIds": ["BRG-1", "BRG-2", "BRG-3"],
        }
        packet = {
            "packetVersion": "1.3",
            "runId": "AMD-20260710-normalizer",
            "ticker": "AMD",
            "company": "Advanced Micro Devices, Inc.",
            "researchDate": "2026-07-10",
            "marketDataDate": "2026-07-10",
            "dataQuality": "partial",
            "sources": [
                {
                    "id": "SRC-PRIMARY",
                    "date": "2026-07-01",
                    "type": "filing",
                    "title": "Primary filing",
                    "url": "https://example.com/filing",
                    "authority": "regulator_primary",
                    "primary": True,
                },
                {
                    "id": "SRC-MARKET",
                    "publishedAt": "2026-07-10",
                    "type": "market_data",
                    "title": "Frozen OHLCV",
                    "url": "https://example.com/market",
                    "authority": "primary_research",
                    "primary": True,
                },
            ],
            "listedInstrument": {
                "instrumentId": "AMD-XNAS-COMMON",
                "ticker": "AMD",
                "exchange": "NASDAQ",
                "listing": "NASDAQ Global Select Market",
                "instrumentType": "common_stock",
                "tradingCurrency": "USD",
                "underlyingSecurity": "Advanced Micro Devices, Inc. common stock",
                "sourceIds": ["SRC-PRIMARY", "SRC-MARKET"],
                "primarySourceIds": ["SRC-PRIMARY", "SRC-MARKET"],
            },
            "financialHistory": {
                "headers": ["FY2021", "FY2022", "FY2023", "FY2024", "FY2025", "LTM"],
                "valuesByMetric": {
                    "Revenue ($mm)": [None, None, None, 1850.0, 2000.0, 2000.0],
                    "Operating Income ($mm)": [None, None, None, 260.0, 300.0, 300.0],
                    "Diluted Shares (mm)": [None, None, None, None, 105.0, 105.0],
                },
                "sourceIds": {
                    "Revenue ($mm)": ["SRC-PRIMARY"],
                    "Operating Income ($mm)": ["SRC-PRIMARY"],
                    "Diluted Shares (mm)": ["SRC-PRIMARY"],
                },
                "notes": {
                    "Operating Income ($mm)": "Reported operating income; not an EBITDA proxy."
                },
            },
            "priorSetupBacktest": {
                "required": True,
                "applicabilityReason": "A prior setup is empirically scoreable from frozen price history.",
                "sourceId": "SRC-MARKET",
                "securityInstrumentId": "AMD-XNAS-COMMON",
                "securityTicker": "AMD",
                "benchmarkTicker": "SOXX",
                "asOfDate": "2026-04-10",
                "landingDate": "2026-07-10",
                "asOfPrice": 80.0,
                "landingPrice": 100.0,
                "benchmarkStartPrice": 200.0,
                "benchmarkEndPrice": 220.0,
                "actualReturn": 0.25,
                "benchmarkReturn": 0.1,
                "relativeReturn": 0.15,
                "knownFactsAtAsOfDate": "Only filings and market evidence available by the reconstruction date were used.",
                "reconstructedRecommendation": "Watch pending operating evidence.",
                "reconstructedSizing": "No position while the setup remained unconfirmed.",
                "reconstructed2xGate": "The 2x gate did not pass.",
                "reconstructedEventSetup": "No event trade was active.",
                "reconstructedTechnicalSetup": "The historical setup was watch-only.",
                "scorecard": {
                    "thesisDirection": "mixed",
                    "magnitude": "miss",
                    "timing": "miss",
                    "vehicle": "hit",
                    "benchmark": "hit",
                },
            },
            "contextMemo": {"title": "AMD Context"},
            "contextClaims": [
                {
                    "claimId": "CLM-1",
                    "claim": "A demonstrated capability changes the proof standard.",
                    "epistemicStatus": "inferred",
                    "sourceIds": ["SRC-PRIMARY"],
                    "primarySourceIds": ["SRC-PRIMARY"],
                    "counterEvidence": "Transfer is not automatic.",
                    "falsifier": "Two milestones fail.",
                }
            ],
            "contextBridges": [
                {
                    "bridgeId": "BRG-1",
                    "claimId": "CLM-1",
                    "destination": "memo",
                    "target": "thesis",
                    "status": "proposed",
                    "counterEvidence": "Transfer is not automatic.",
                    "falsifier": "Two milestones fail.",
                    "doubleCountGroup": "CAPABILITY-1",
                    "rationale": "Changes the proof standard only.",
                }
            ],
            "bridgeReview": [
                {
                    "bridgeId": "BRG-1",
                    "claimId": "CLM-1",
                    "status": "applied",
                    "destination": "memo",
                    "target": "thesis",
                    "changeType": "memo_only",
                    "sourceIds": ["SRC-PRIMARY"],
                    "primarySourceIds": ["SRC-PRIMARY"],
                    "independentValidation": "passed",
                    "counterEvidence": "Independent review still finds transfer risk.",
                    "falsifier": "Two milestones fail.",
                    "doubleCountGroup": "CAPABILITY-1",
                    "rationale": "Applied to framing without changing model inputs.",
                }
            ],
            "modelChanges": [],
            "valuationModel": {
                "currentPrice": decision["currentPrice"],
                "scenarioPolicy": scenario_policy,
                "scenarios": valuation_scenarios,
                "twoXRequiredPrice": decision["twoXRequiredPrice"],
            },
            "technicalSetup": copy.deepcopy(technical),
            "decision": decision,
        }
        for suffix, target in (("2", "risk"), ("3", "invalidation")):
            bridge_id = f"BRG-{suffix}"
            packet["contextBridges"].append(
                {
                    "bridgeId": bridge_id,
                    "claimId": "CLM-1",
                    "destination": "memo",
                    "target": target,
                    "status": "proposed",
                    "counterEvidence": "Transfer is not automatic.",
                    "falsifier": "Two milestones fail.",
                    "doubleCountGroup": f"MEMO-{target.upper()}",
                    "rationale": f"Changes {target} framing only.",
                }
            )
            packet["bridgeReview"].append(
                {
                    "bridgeId": bridge_id,
                    "claimId": "CLM-1",
                    "status": "applied",
                    "destination": "memo",
                    "target": target,
                    "changeType": "memo_only",
                    "sourceIds": ["SRC-PRIMARY"],
                    "primarySourceIds": ["SRC-PRIMARY"],
                    "independentValidation": "passed",
                    "counterEvidence": "Independent review still finds transfer risk.",
                    "falsifier": "Two milestones fail.",
                    "doubleCountGroup": f"MEMO-{target.upper()}",
                    "rationale": f"Applied to {target} framing without changing model inputs.",
                }
            )
        packet["technicalSetup"]["sourceId"] = packet["technicalSetup"]["sourceIds"][0]
        packet["technicalSetup"].pop("sourceIds")
        packet["technicalSetup"]["asOf"] = packet["technicalSetup"].pop("asOfDate")
        packet["technicalSetup"]["price"] = packet["technicalSetup"].pop("currentPrice")
        packet["technicalSetup"]["technicalHash"] = packet["technicalSetup"].pop("technicalSha256")
        packet["technicalSetup"]["levels"] = {
            "supportZone": [technical["nearestSupport"]],
            "nearResistance": technical["nearestResistance"],
        }
        packet["technicalSetup"].pop("nearestSupport")
        packet["technicalSetup"].pop("nearestResistance")
        manifest = {
            "schemaVersion": "research-run-v1",
            "runId": packet["runId"],
            "ticker": "AMD",
            "company": packet["company"],
            "dates": {"researchAsOf": "2026-07-10", "marketDataAsOf": "2026-07-10"},
            "dataQuality": "partial",
            "artifacts": {
                "canonicalPacket": {
                    "schemaVersion": "canonical-research-packet-v1",
                    "packetVersion": "1.3",
                },
                "contextPacket": {"schemaVersion": "context-packet-v1"},
            },
            "sources": {"items": copy.deepcopy(packet["sources"])},
            "claims": copy.deepcopy(packet["contextClaims"]),
            "bridgeDecisions": copy.deepcopy(packet["bridgeReview"]),
            "modelChanges": [],
            "technicalIndependence": {
                "preContextSha256": technical["technicalSha256"],
                "postContextSha256": technical["technicalSha256"],
            },
            "decision": copy.deepcopy(decision),
        }
        context = {
            "schemaVersion": "context-packet-v1",
            "metadata": {"ticker": "AMD"},
            "claims": copy.deepcopy(packet["contextClaims"]),
            "proposedBridges": copy.deepcopy(packet["contextBridges"]),
        }
        return packet, manifest, context

    def research_only_components(self) -> tuple[dict, dict, dict]:
        packet, manifest, context = self.legacy_components()
        packet["packetVersion"] = "1.6"
        packet["publication"] = {"mode": "research_only"}
        manifest["publication"] = {"mode": "research_only"}
        manifest["artifacts"]["canonicalPacket"]["packetVersion"] = "1.6"

        scenario_anchors = packet["valuationModel"]["scenarioPolicy"]["inputs"][
            "anchors"
        ]
        reported_anchors = {
            name: copy.deepcopy(scenario_anchors[name])
            for name in (
                "ltmRevenue",
                "ltmOperatingIncome",
                "priorLtmRevenue",
                "priorLtmOperatingIncome",
                "dilutedShares",
            )
        }
        reported_anchors["ltmOperatingIncome"]["value"] = -50.0
        reported_anchors["priorLtmOperatingIncome"]["value"] = -40.0
        packet["financialHistory"]["valuesByMetric"]["Operating Income ($mm)"][
            5
        ] = -50.0
        eligibility = {
            "schemaVersion": "valuation-eligibility-v1",
            "policySetVersion": "valuation-policy-set-v1",
            "ticker": "AMD",
            "asOfDate": "2026-07-10",
            "marketDataAsOf": "2026-07-10",
            "status": "ineligible",
            "reasonCode": "no_supported_valuation_policy",
            "reason": "Every installed valuation policy is ineligible on the frozen evidence.",
            "policyAttempts": [
                {
                    "policyId": "ordinary_reported_trend",
                    "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
                    "status": "ineligible",
                    "reasonCodes": ["nonpositive_reported_operating_income"],
                    "sourceIds": ["SRC-PRIMARY"],
                },
                {
                    "policyId": "ordinary_source_forward",
                    "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
                    "status": "ineligible",
                    "reasonCodes": [
                        "missing_same_horizon_forward_evidence",
                        "nonpositive_reported_operating_income",
                    ],
                    "sourceIds": ["SRC-PRIMARY"],
                },
                {
                    "policyId": "issuer_adjusted_reported_trend",
                    "methodVersion": "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
                    "status": "ineligible",
                    "reasonCodes": ["incomplete_issuer_adjusted_reconciliation"],
                    "sourceIds": ["SRC-PRIMARY"],
                },
            ],
            "sourceIds": ["SRC-PRIMARY"],
            "unlockCondition": "Publish a valued update only after one installed policy has complete source-backed inputs.",
        }
        current_price = packet["decision"]["currentPrice"]
        decision = {
            "investmentDecisionStatus": "not_issued",
            "instrumentId": packet["decision"]["instrumentId"],
            "evidenceConfidence": "medium",
            "currentPrice": current_price,
            "technicalPosture": packet["decision"]["technicalPosture"],
            "technicalBuyRange": copy.deepcopy(packet["technicalSetup"]["buyRange"]),
            "valuationStatusExplanation": eligibility["reason"],
            "valuationUnlockCondition": eligibility["unlockCondition"],
            "falsifier": "A sustained failure to convert operating milestones into reported profitable growth would end the monitoring thesis.",
            "technicalMonitoringCaveat": "The technical range is monitoring-only and is not an actionable buy range.",
            "sourceIds": ["SRC-PRIMARY", "SRC-MARKET"],
            "claimIds": ["CLM-1"],
            "bridgeIds": ["BRG-1", "BRG-2", "BRG-3"],
        }
        packet["valuationModel"] = {
            "status": "valuation_ineligible",
            "currentPrice": current_price,
            "reportedAnchors": reported_anchors,
            "eligibility": eligibility,
        }
        packet["decision"] = decision
        manifest["decision"] = copy.deepcopy(decision)

        views = IntegratedViewsTests().packet()
        mapping = {
            "S1": "SRC-PRIMARY",
            "S2": "SRC-MARKET",
            "C1": "CLM-1",
            "B1": "BRG-1",
        }

        def adapt(value):
            if isinstance(value, dict):
                result = {}
                for key, child in value.items():
                    if key == "businessDriverIds":
                        result[key] = []
                    elif key == "asOfDate":
                        result[key] = "2026-07-10"
                    else:
                        result[key] = adapt(child)
                return result
            if isinstance(value, list):
                return [adapt(child) for child in value]
            if isinstance(value, str):
                return mapping.get(value, value)
            return value

        for field in ("gtmMarket", "leadershipExecution", "executiveSummary"):
            packet[field] = adapt(views[field])
        packet["gtmMarket"]["sentiment"]["asOfDate"] = "2026-07-10"
        packet["executiveSummary"]["businessTakeawayIds"] = []
        packet["executiveSummary"]["watchReferences"] = [
            row
            for row in packet["executiveSummary"]["watchReferences"]
            if row["kind"] != "business_monitoring"
        ]
        packet["executiveSummary"]["decisionFieldPaths"] = sorted(
            RESEARCH_ONLY_DECISION_POINTERS
        )
        packet["executiveSummary"]["version"] = "executive-summary-v2"
        return packet, manifest, context

    def add_v19_analysis_coverage(self, packet: dict) -> dict:
        packet["packetVersion"] = "1.9"
        present = {
            "financials": True,
            "earnings_catalysts": False,
            "balance_sheet": False,
            "market_landscape": False,
            "competition": True,
            "game_theory": False,
            "social_customer_evidence": True,
            "business_drivers": "businessDrivers" in packet,
            "gtm": True,
            "leadership": True,
        }
        packet["analysisCoverage"] = {}
        for family, has_payload in present.items():
            packet["analysisCoverage"][family] = {
                "status": "complete" if has_payload else "insufficient_disclosure",
                "materiality": "material" if has_payload else "supporting",
                "rationale": (
                    "The canonical evidence family is populated."
                    if has_payload
                    else "The reviewed public source set does not disclose a complete family."
                ),
                "sourceIds": ["SRC-PRIMARY"],
                "knownOmissions": [] if has_payload else [f"No complete {family} schedule."],
                "readerImplication": (
                    "This evidence can be used directly."
                    if has_payload
                    else "Treat conclusions in this family as unresolved."
                ),
            }
        return packet["analysisCoverage"]

    def test_legacy_aliases_normalize_without_rounding(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        self.assertEqual([], validate_canonical_packet(normalized))
        self.assertEqual("2026-07-01", normalized["sources"][0]["publishedAt"])
        self.assertNotIn("date", normalized["sources"][0])
        self.assertEqual("inferred", normalized["contextClaims"][0]["status"])
        self.assertEqual("applied", normalized["contextBridges"][0]["status"])
        self.assertEqual("memo_only", normalized["contextBridges"][0]["changeType"])
        self.assertEqual(
            packet["technicalSetup"]["levels"]["supportZone"][0],
            normalized["technicalSetup"]["nearestSupport"],
        )
        self.assertEqual(packet["decision"]["currentPrice"], normalized["valuationModel"]["currentPrice"])
        self.assertEqual(
            packet["decision"]["expectedReturn"],
            normalized["valuationModel"]["expectedReturn"],
        )

    def test_research_only_packet_normalizes_and_validates_without_decision_leakage(self) -> None:
        packet, manifest, context = self.research_only_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        self.assertEqual("research_only", canonical_publication_mode(normalized))
        self.assertEqual("valuation_ineligible", normalized["valuationModel"]["status"])
        self.assertEqual("not_issued", normalized["decision"]["investmentDecisionStatus"])
        self.assertNotIn("recommendationClass", normalized["decision"])
        self.assertNotIn("scenarios", normalized["valuationModel"])
        self.assertEqual([], validate_canonical_packet(normalized))

    def test_v19_requires_and_normalizes_complete_analysis_coverage(self) -> None:
        packet, manifest, context = self.research_only_components()
        packet["packetVersion"] = "1.9"
        manifest["artifacts"]["canonicalPacket"]["packetVersion"] = "1.9"
        with self.assertRaisesRegex(CanonicalPacketError, "analysisCoverage is required"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

        self.add_v19_analysis_coverage(packet)
        packet["analysisCoverage"]["financials"]["rationale"] = "  Audited   history is populated.  "
        packet["analysisCoverage"]["financials"]["sourceIds"] = ["SRC-MARKET", "SRC-PRIMARY"]
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        self.assertEqual("Audited history is populated.", normalized["analysisCoverage"]["financials"]["rationale"])
        self.assertEqual(["SRC-MARKET", "SRC-PRIMARY"], normalized["analysisCoverage"]["financials"]["sourceIds"])
        self.assertEqual([], validate_canonical_packet(normalized))

    def test_v19_normalizes_sparse_gtm_and_leadership_as_explicit_gaps(self) -> None:
        packet, manifest, context = self.research_only_components()
        packet["packetVersion"] = "1.9"
        manifest["artifacts"]["canonicalPacket"]["packetVersion"] = "1.9"
        self.add_v19_analysis_coverage(packet)
        del packet["gtmMarket"]
        del packet["leadershipExecution"]
        packet["executiveSummary"]["gtmTakeawayIds"] = []
        packet["executiveSummary"]["leadershipChallengeIds"] = []
        packet["executiveSummary"]["watchReferences"] = [
            row
            for row in packet["executiveSummary"]["watchReferences"]
            if row["kind"] == "business_monitoring"
        ]
        for family in ("competition", "social_customer_evidence", "gtm", "leadership"):
            packet["analysisCoverage"][family].update(
                {
                    "status": "insufficient_disclosure",
                    "materiality": "material",
                    "knownOmissions": [f"No fully validated {family} surface."],
                    "readerImplication": "Treat the missing surface as an explicit diligence gap.",
                }
            )
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        self.assertNotIn("gtmMarket", normalized)
        self.assertNotIn("leadershipExecution", normalized)
        self.assertEqual([], normalized["executiveSummary"]["gtmTakeawayIds"])
        self.assertEqual([], validate_canonical_packet(normalized))

    def test_v19_analysis_coverage_mutations_fail_closed(self) -> None:
        packet, manifest, context = self.research_only_components()
        packet["packetVersion"] = "1.9"
        manifest["artifacts"]["canonicalPacket"]["packetVersion"] = "1.9"
        self.add_v19_analysis_coverage(packet)
        cases = [
            (
                "unresolved source",
                lambda value: value["financials"].__setitem__("sourceIds", ["SRC-MISSING"]),
                "unresolved",
            ),
            (
                "silent partial gap",
                lambda value: value["financials"].update(
                    {"status": "partial_with_explicit_gaps", "knownOmissions": []}
                ),
                "requires sourceIds and knownOmissions",
            ),
            (
                "not material material family",
                lambda value: value["financials"].__setitem__("materiality", "not_material"),
                "not_material",
            ),
            (
                "missing family",
                lambda value: value.pop("game_theory"),
                "required families",
            ),
        ]
        for label, mutate, expected in cases:
            broken = copy.deepcopy(packet)
            mutate(broken["analysisCoverage"])
            with self.subTest(label=label):
                with self.assertRaisesRegex(CanonicalPacketError, expected):
                    normalize_canonical_packet(
                        broken, manifest=manifest, context_packet=context
                    )

    def test_v19_analysis_coverage_reconciles_dispositions_to_surfaces(self) -> None:
        packet, manifest, context = self.research_only_components()
        packet["packetVersion"] = "1.9"
        manifest["artifacts"]["canonicalPacket"]["packetVersion"] = "1.9"
        self.add_v19_analysis_coverage(packet)

        not_applicable = copy.deepcopy(packet)
        not_applicable["analysisCoverage"]["financials"].update(
            {
                "status": "not_applicable",
                "materiality": "not_material",
                "knownOmissions": [],
            }
        )
        with self.assertRaisesRegex(CanonicalPacketError, "is populated"):
            normalize_canonical_packet(
                not_applicable, manifest=manifest, context_packet=context
            )

        complete_without_surface = copy.deepcopy(packet)
        complete_without_surface["analysisCoverage"]["earnings_catalysts"].update(
            {
                "status": "complete",
                "materiality": "supporting",
                "knownOmissions": [],
            }
        )
        complete_without_surface["earningsTracker"] = {
            "status": "complete",
            "headline": "Metadata is not substantive evidence.",
        }
        with self.assertRaisesRegex(CanonicalPacketError, "absent or empty"):
            normalize_canonical_packet(
                complete_without_surface, manifest=manifest, context_packet=context
            )

    def test_v15_v16_and_experimental_v17_v18_remain_coverage_compatible(self) -> None:
        for version in ("1.5", "1.6", "1.7", "1.8"):
            packet, manifest, context = self.research_only_components()
            packet["packetVersion"] = version
            manifest["artifacts"]["canonicalPacket"]["packetVersion"] = version
            if version == "1.5":
                with self.assertRaisesRegex(CanonicalPacketError, "research_only requires packetVersion 1.6"):
                    normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
                continue
            normalized = normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )
            self.assertNotIn("analysisCoverage", normalized)
            self.assertEqual([], validate_canonical_packet(normalized))

    def test_high_margin_reason_code_is_controlled(self) -> None:
        packet, manifest, context = self.research_only_components()
        attempt = packet["valuationModel"]["eligibility"]["policyAttempts"][0]
        attempt["reasonCodes"] = ["reported_operating_margin_above_policy_maximum"]
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        self.assertEqual([], validate_canonical_packet(normalized))

    def test_research_only_requires_packet_v16(self) -> None:
        packet, manifest, context = self.research_only_components()
        packet["packetVersion"] = "1.5"
        manifest["artifacts"]["canonicalPacket"]["packetVersion"] = "1.5"
        with self.assertRaisesRegex(
            CanonicalPacketError, "research_only requires packetVersion 1.6"
        ):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

    def test_research_only_rejects_valuation_and_recommendation_leakage(self) -> None:
        packet, manifest, context = self.research_only_components()
        packet["decision"]["recommendationClass"] = "watch"
        manifest["decision"] = copy.deepcopy(packet["decision"])
        with self.assertRaisesRegex(
            CanonicalPacketError, "forbidden investment outputs"
        ):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

        packet, manifest, context = self.research_only_components()
        packet["valuationModel"]["expectedReturn"] = 0.25
        with self.assertRaisesRegex(
            CanonicalPacketError, "forbidden valuation outputs"
        ):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

    def test_research_only_eligibility_attempt_set_and_sources_fail_closed(self) -> None:
        packet, manifest, context = self.research_only_components()
        packet["valuationModel"]["eligibility"]["policyAttempts"].pop()
        with self.assertRaisesRegex(CanonicalPacketError, "installed policy set"):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

        packet, manifest, context = self.research_only_components()
        packet["valuationModel"]["eligibility"]["policyAttempts"][0][
            "sourceIds"
        ] = ["SRC-MISSING"]
        packet["valuationModel"]["eligibility"]["sourceIds"] = ["SRC-MISSING"]
        with self.assertRaisesRegex(CanonicalPacketError, "unresolved source"):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

    def test_research_only_financial_history_and_technical_identity_fail_closed(self) -> None:
        packet, manifest, context = self.research_only_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        broken = copy.deepcopy(normalized)
        broken["financialHistory"]["valuesByMetric"]["Operating Income ($mm)"][5] = -49.0
        errors = validate_canonical_packet(broken)
        self.assertTrue(
            any("differs from reportedAnchors" in error for error in errors), errors
        )
        broken = copy.deepcopy(normalized)
        broken["decision"]["technicalBuyRange"] = [1.0, 2.0]
        errors = validate_canonical_packet(broken)
        self.assertTrue(any("technicalBuyRange differs" in error for error in errors), errors)

    def test_research_only_business_drivers_must_remain_supplemental(self) -> None:
        packet, manifest, context = self.research_only_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        normalized["businessDrivers"] = {
            "modelVersion": "business-drivers-v1",
            "decisionIntegration": {"status": "reconciled_input"},
        }
        errors = validate_canonical_packet(normalized)
        self.assertTrue(
            any("must be supplemental_not_incorporated" in error for error in errors),
            errors,
        )

    def test_historical_packet_without_publication_remains_valued(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        self.assertEqual("valued", canonical_publication_mode(normalized))
        self.assertNotIn("publication", normalized)

    def test_business_drivers_v1_extension_remains_compatible(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["businessDrivers"] = {
            "modelVersion": "business-drivers-v1",
            "modelSha256": "b" * 64,
            "driverKpiSections": [
                {"metrics": [{"evidenceClass": "analyst backsolve"}]}
            ],
            "decisionIntegration": {
                "status": "supplemental_not_incorporated"
            },
        }
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        self.assertEqual(packet["businessDrivers"], normalized["businessDrivers"])
        self.assertEqual([], validate_canonical_packet(normalized))

    def test_invalid_business_drivers_v2_fails_during_canonical_normalization(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["businessDrivers"] = {"modelVersion": "business-drivers-v2"}
        with self.assertRaisesRegex(CanonicalPacketError, "businessDrivers"):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

    def test_normalization_is_idempotent_and_serialization_is_stable(self) -> None:
        packet, manifest, context = self.legacy_components()
        first = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        second = normalize_canonical_packet(first, manifest=manifest, context_packet=context)
        self.assertEqual(first, second)
        self.assertEqual(canonical_json_bytes(first), canonical_json_bytes(second))
        self.assertEqual(canonical_sha256(first), canonical_sha256(second))

    def test_v11_entry_fields_are_derived_and_exposed_separately(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        valuation_policy = normalized["valuationModel"]["entryPolicy"]
        decision = normalized["decision"]
        technical_range = normalized["technicalSetup"]["buyRange"]
        self.assertEqual(
            valuation_policy["valuationEntryCeiling"],
            decision["valuationEntryCeiling"],
        )
        self.assertEqual(technical_range, decision["technicalBuyRange"])
        self.assertEqual(
            decision["entryPolicy"]["actionableBuyRange"],
            decision["actionableBuyRange"],
        )
        self.assertEqual(decision["actionableBuyRange"], decision["buyRange"])
        self.assertEqual("technical", decision["entryPolicy"]["bindingConstraint"])
        self.assertGreater(decision["valuationEntryCeiling"], technical_range[1])

    def test_v11_entry_policy_mutations_fail_closed(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        mutations = [
            (
                "valuation ceiling",
                lambda value: value["valuationModel"]["entryPolicy"].__setitem__(
                    "valuationEntryCeiling",
                    value["valuationModel"]["entryPolicy"]["valuationEntryCeiling"]
                    + 1.0,
                ),
                "valuationModel.entryPolicy does not recalculate",
            ),
            (
                "technical range alias",
                lambda value: value["decision"].__setitem__(
                    "technicalBuyRange", [1.0, 2.0]
                ),
                "technicalBuyRange differs",
            ),
            (
                "actionable range alias",
                lambda value: value["decision"].__setitem__(
                    "actionableBuyRange", [1.0, 2.0]
                ),
                "actionableBuyRange does not match",
            ),
            (
                "binding constraint",
                lambda value: value["decision"]["entryPolicy"].__setitem__(
                    "bindingConstraint", "valuation"
                ),
                "decision.entryPolicy does not recalculate",
            ),
        ]
        for label, mutate, expected in mutations:
            broken = copy.deepcopy(normalized)
            mutate(broken)
            with self.subTest(label=label):
                errors = validate_canonical_packet(broken)
                self.assertTrue(
                    any(expected.lower() in error.lower() for error in errors),
                    errors,
                )

    def test_manifest_packet_data_quality_conflict_is_not_normalized_away(self) -> None:
        packet, manifest, context = self.legacy_components()
        manifest["dataQuality"] = "complete"
        with self.assertRaisesRegex(CanonicalPacketError, "dataQuality has conflicting aliases"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_source_alias_conflict_is_not_normalized_away(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["sources"][0]["publishedAt"] = "2026-07-02"
        with self.assertRaisesRegex(CanonicalPacketError, "publishedAt has conflicting aliases"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_conflicting_derived_finance_value_is_not_overwritten(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["valuationModel"]["expectedReturn"] = 0.99
        with self.assertRaisesRegex(CanonicalPacketError, "expectedReturn conflicts"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_technical_bridge_remains_a_hard_failure(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["bridgeReview"][0]["target"] = "technical_support"
        manifest["bridgeDecisions"][0]["target"] = "technical_support"
        packet["contextBridges"][0]["target"] = "technical_support"
        with self.assertRaisesRegex(CanonicalPacketError, "bridge target is invalid"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_decision_synonym_cannot_pass_as_recommendation(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["decision"]["recommendationClass"] = "watchlist"
        manifest["decision"]["recommendationClass"] = "watchlist"
        with self.assertRaisesRegex(CanonicalPacketError, "recommendationClass is not controlled"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_v12_decision_prose_is_required_and_normalized(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["decision"]["vehicle"] = "  Buy through unlevered common shares.  "
        manifest["decision"] = copy.deepcopy(packet["decision"])
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        self.assertEqual(
            "Buy through unlevered common shares.",
            normalized["decision"]["vehicle"],
        )
        self.assertEqual("1.3", normalized["packetVersion"])
        self.assertEqual([], validate_canonical_packet(normalized))
        for field in ("vehicle", "primaryDownside", "falsifier"):
            broken, broken_manifest, broken_context = self.legacy_components()
            broken["decision"][field] = "   "
            broken_manifest["decision"][field] = "   "
            with self.subTest(field=field):
                with self.assertRaisesRegex(
                    CanonicalPacketError,
                    rf"decision\.{field} must be a nonblank string",
                ):
                    normalize_canonical_packet(
                        broken,
                        manifest=broken_manifest,
                        context_packet=broken_context,
                    )

    def test_packet_version_before_1_3_is_rejected(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["packetVersion"] = "1.2"
        manifest["artifacts"]["canonicalPacket"]["packetVersion"] = "1.2"
        with self.assertRaisesRegex(CanonicalPacketError, r"packetVersion must be 1.3\+"):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

    def test_v12_decision_prose_semantics_fail_closed(self) -> None:
        cases = [
            (
                "vehicle",
                "Watchlist only; no new position.",
                "vehicle.*conflicts|vehicle.*not recommendation-aware",
            ),
            (
                "primaryDownside",
                "Customer adoption could slow revenue growth and owner returns.",
                "12–18 month horizon",
            ),
            (
                "primaryDownside",
                "Over 12–18 months, resistance could compress valuation and owner returns.",
                "technical-analysis logic",
            ),
            (
                "primaryDownside",
                "Over 12–18 months, slower adoption could compress revenue and owner returns; refinancing could also reduce cash flow.",
                "one downside, not a list",
            ),
            (
                "falsifier",
                "Reported revenue misses would downgrade the recommendation to watch.",
                "observable review window",
            ),
            (
                "falsifier",
                "At the next quarterly review, two reported revenue misses would confirm the thesis.",
                "recommendationClass buy changes",
            ),
        ]
        for field, value, expected in cases:
            packet, manifest, context = self.legacy_components()
            packet["decision"][field] = value
            manifest["decision"][field] = value
            with self.subTest(field=field, value=value):
                with self.assertRaisesRegex(CanonicalPacketError, expected):
                    normalize_canonical_packet(
                        packet, manifest=manifest, context_packet=context
                    )

    def test_v12_vehicle_and_falsifier_cover_all_recommendation_classes(self) -> None:
        shared = {
            "primaryDownside": "Over 12–18 months, weaker demand could compress revenue and valuation, reducing owner returns.",
        }
        cases = {
            "buy": {
                "vehicle": "Buy through unlevered common shares.",
                "falsifier": "At the next quarterly review, two reported revenue misses would downgrade the recommendation to watch.",
            },
            "watch": {
                "vehicle": "Watchlist only; no new position.",
                "falsifier": "At the next quarterly review, two reported revenue beats would upgrade the recommendation to buy.",
            },
            "avoid": {
                "vehicle": "Avoid the security; no position.",
                "falsifier": "At the next quarterly review, two reported revenue beats would upgrade the recommendation to watch.",
            },
        }
        for recommendation, fields in cases.items():
            decision = {
                "recommendationClass": recommendation,
                **shared,
                **fields,
            }
            with self.subTest(recommendation=recommendation):
                self.assertEqual([], decision_prose_errors(decision, []))

    def test_v12_decision_prose_cannot_copy_context_bridge(self) -> None:
        packet, manifest, context = self.legacy_components()
        copied = packet["bridgeReview"][0]["falsifier"]
        packet["decision"]["falsifier"] = copied
        manifest["decision"]["falsifier"] = copied
        with self.assertRaisesRegex(
            CanonicalPacketError, "mechanically copies Context-bridge prose"
        ):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

    def test_recommendation_must_equal_deterministic_math(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["dataQuality"] = "complete"
        manifest["dataQuality"] = "complete"
        packet["decision"]["recommendationClass"] = "buy"
        manifest["decision"]["recommendationClass"] = "buy"
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        self.assertEqual("buy", normalized["decision"]["recommendationClass"])
        self.assertEqual([], validate_canonical_packet(normalized))
        packet["decision"]["recommendationClass"] = "watch"
        manifest["decision"]["recommendationClass"] = "watch"
        with self.assertRaisesRegex(CanonicalPacketError, "deterministic recommendation buy"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_narrative_partial_data_quality_cannot_mask_a_buy(self) -> None:
        packet, manifest, context = self.legacy_components()
        self.assertEqual("partial", packet["dataQuality"])
        packet["decision"]["recommendationClass"] = "watch"
        manifest["decision"]["recommendationClass"] = "watch"
        with self.assertRaisesRegex(CanonicalPacketError, "deterministic recommendation buy"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_missing_scenario_policy_is_a_hard_block(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["valuationModel"].pop("scenarioPolicy")
        with self.assertRaisesRegex(CanonicalPacketError, "scenarioPolicy"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_scenario_target_tampering_cannot_change_two_x_verdict(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["valuationModel"]["scenarios"][2]["targetPrice"] *= 1.5
        with self.assertRaisesRegex(CanonicalPacketError, "conflicts"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_case_only_scenario_alias_differences_are_accepted(self) -> None:
        packet, manifest, context = self.legacy_components()
        for valuation_row, decision_row in zip(
            packet["valuationModel"]["scenarios"], packet["decision"]["scenarios"]
        ):
            valuation_row["scenarioId"] = valuation_row["id"].upper()
            decision_row["id"] = decision_row["scenarioId"].lower()
        manifest["decision"] = copy.deepcopy(packet["decision"])
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        self.assertEqual([], validate_canonical_packet(normalized))

    def test_manifest_may_carry_all_derived_entry_fields(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        manifest["decision"] = copy.deepcopy(normalized["decision"])
        renormalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        self.assertEqual(renormalized["decision"], normalized["decision"])

    def test_two_x_synonym_conflict_is_rejected(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["decision"]["twoXVerdict"] = "not_credible_in_base_case"
        manifest["decision"]["twoXVerdict"] = "not_credible_in_base_case"
        with self.assertRaisesRegex(CanonicalPacketError, "deterministic 2x verdict"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_bridge_stability_key_is_derived_and_conflicts_fail(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        self.assertEqual("memo:thesis:memo_only", normalized["contextBridges"][0]["stabilityKey"])
        packet["bridgeReview"][0]["stabilityKey"] = "memo:risk:memo_only"
        manifest["bridgeDecisions"][0]["stabilityKey"] = "memo:risk:memo_only"
        with self.assertRaisesRegex(CanonicalPacketError, "stabilityKey conflicts"):
            normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_way_to_be_wrong_alias_converges_to_invalidation(self) -> None:
        packet, manifest, context = self.legacy_components()
        for rows in (
            packet["contextBridges"],
            packet["bridgeReview"],
            manifest["bridgeDecisions"],
            context["proposedBridges"],
        ):
            row = next(item for item in rows if item["bridgeId"] == "BRG-3")
            row["target"] = "way_to_be_wrong"
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        bridge = next(item for item in normalized["contextBridges"] if item["bridgeId"] == "BRG-3")
        proposal = next(item for item in normalized["proposedBridges"] if item["bridgeId"] == "BRG-3")
        self.assertEqual("invalidation", bridge["target"])
        self.assertEqual("invalidation", proposal["target"])
        self.assertEqual("memo:invalidation:memo_only", bridge["stabilityKey"])
        self.assertEqual([], validate_canonical_packet(normalized))

    def test_duplicate_applied_stability_key_is_rejected(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        duplicate = copy.deepcopy(normalized["contextBridges"][0])
        duplicate["bridgeId"] = "BRG-DUPLICATE"
        normalized["contextBridges"].append(duplicate)
        normalized["proposedBridges"].append(
            {
                "bridgeId": "BRG-DUPLICATE",
                "claimId": duplicate["claimId"],
                "status": "proposed",
                "destination": "memo",
                "target": "thesis",
            }
        )
        errors = validate_canonical_packet(normalized)
        self.assertTrue(any("stabilitykey" in error.lower() and "duplicated" in error.lower() for error in errors), errors)

    def test_required_memo_bridge_coverage_is_fail_closed(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        normalized["contextBridges"] = [
            row for row in normalized["contextBridges"] if row["target"] != "risk"
        ]
        errors = validate_canonical_packet(normalized)
        self.assertTrue(any("cover thesis, risk, and invalidation" in error for error in errors), errors)

    def test_applied_numeric_model_bridge_is_rejected(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        bridge = normalized["contextBridges"][0]
        bridge.update(
            {
                "destination": "model",
                "target": "revenue_growth",
                "changeType": "numeric",
                "stabilityKey": "model:revenue_growth:numeric",
                "beforeValue": 0.1,
                "afterValue": 0.2,
                "scenarioRecalculated": True,
            }
        )
        errors = validate_canonical_packet(normalized)
        self.assertTrue(any("forbidden in automated full mode" in error for error in errors), errors)

    def test_context_claim_and_bridge_decision_data_are_rejected(self) -> None:
        mutations = [
            ("claim", lambda packet: packet["contextClaims"][0].__setitem__("claim", "The current price is attractive.")),
            ("claim field", lambda packet: packet["contextClaims"][0].__setitem__("buyRange", [90, 95])),
            ("claim field", lambda packet: packet["contextClaims"][0].__setitem__("valuationEntryCeiling", 95.0)),
            ("bridge", lambda packet: packet["bridgeReview"][0].__setitem__("rationale", "Wait for the support level.")),
            ("proposal", lambda packet: packet["contextBridges"][0].__setitem__("technicalPosture", "wait_for_retest")),
        ]
        for label, mutate in mutations:
            packet, manifest, context = self.legacy_components()
            mutate(packet)
            if label.startswith("claim"):
                manifest["claims"] = copy.deepcopy(packet["contextClaims"])
                context["claims"] = copy.deepcopy(packet["contextClaims"])
            elif label == "bridge":
                manifest["bridgeDecisions"] = copy.deepcopy(packet["bridgeReview"])
            else:
                context["proposedBridges"] = copy.deepcopy(packet["contextBridges"])
            with self.subTest(label=label):
                with self.assertRaisesRegex(CanonicalPacketError, "forbidden Context decision/technical"):
                    normalize_canonical_packet(packet, manifest=manifest, context_packet=context)

    def test_optional_catalyst_is_the_only_fourth_applied_key(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(packet, manifest=manifest, context_packet=context)
        catalyst = copy.deepcopy(normalized["contextBridges"][0])
        catalyst.update(
            {
                "bridgeId": "BRG-4",
                "target": "catalyst",
                "stabilityKey": "memo:catalyst:memo_only",
                "doubleCountGroup": "MEMO-CATALYST",
            }
        )
        normalized["contextBridges"].append(catalyst)
        normalized["proposedBridges"].append(
            {
                "bridgeId": "BRG-4",
                "claimId": catalyst["claimId"],
                "status": "proposed",
                "destination": "memo",
                "target": "catalyst",
            }
        )
        normalized["decision"]["bridgeIds"].append("BRG-4")
        self.assertEqual([], validate_canonical_packet(normalized))
        required_keys = {
            row["stabilityKey"]
            for row in normalized["contextBridges"]
            if row["status"] == "applied" and row["target"] != "catalyst"
        }
        all_keys = {
            row["stabilityKey"]
            for row in normalized["contextBridges"]
            if row["status"] == "applied"
        }
        self.assertEqual(0.75, len(required_keys & all_keys) / len(required_keys | all_keys))

    def test_v13_listed_instrument_identity_and_sources_fail_closed(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        mutations = [
            (
                "decision identity",
                lambda value: value["decision"].__setitem__(
                    "instrumentId", "AMD-OTHER"
                ),
                "decision.instrumentId differs from listedInstrument",
            ),
            (
                "technical identity",
                lambda value: value["technicalSetup"].__setitem__(
                    "instrumentId", "AMD-OTHER"
                ),
                "technicalSetup.instrumentId differs from listedInstrument",
            ),
            (
                "primary subset",
                lambda value: value["listedInstrument"].__setitem__(
                    "primarySourceIds", ["SRC-MISSING"]
                ),
                "primarySourceIds must be a subset",
            ),
        ]
        for label, mutate, expected in mutations:
            broken = copy.deepcopy(normalized)
            mutate(broken)
            with self.subTest(label=label):
                errors = validate_canonical_packet(broken)
                self.assertTrue(
                    any(expected.lower() in error.lower() for error in errors),
                    errors,
                )

    def test_v13_adr_vehicle_must_name_ticker_and_adr(self) -> None:
        packet, manifest, context = self.legacy_components()
        packet["listedInstrument"]["instrumentType"] = "adr"
        packet["listedInstrument"]["underlyingSecurity"] = (
            "Advanced Micro Devices, Inc. underlying common stock"
        )
        with self.assertRaisesRegex(
            CanonicalPacketError, "vehicle must identify the listed ADR ticker"
        ):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )
        packet["decision"]["vehicle"] = (
            "Buy the AMD listed security through unlevered shares."
        )
        manifest["decision"] = copy.deepcopy(packet["decision"])
        with self.assertRaisesRegex(
            CanonicalPacketError, "vehicle must identify the security as an ADR"
        ):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )
        packet["decision"]["vehicle"] = (
            "Buy the NVO ADR through unlevered shares."
        )
        manifest["decision"] = copy.deepcopy(packet["decision"])
        with self.assertRaisesRegex(
            CanonicalPacketError, "vehicle must identify the listed ADR ticker"
        ):
            normalize_canonical_packet(
                packet, manifest=manifest, context_packet=context
            )

    def test_v13_financial_history_sources_metrics_and_ltm_fail_closed(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        mutations = [
            (
                "producer FCF",
                lambda value: (
                    value["financialHistory"]["valuesByMetric"].__setitem__(
                        "FCF ($mm)", [None, None, None, None, None, 10.0]
                    ),
                    value["financialHistory"]["sourceIds"].__setitem__(
                        "FCF ($mm)", ["SRC-PRIMARY"]
                    ),
                ),
                "producer-supplied FCF is forbidden",
            ),
            (
                "missing metric source",
                lambda value: value["financialHistory"]["sourceIds"].pop(
                    "Operating Income ($mm)"
                ),
                "exactly the same metric keys",
            ),
            (
                "unresolved source",
                lambda value: value["financialHistory"]["sourceIds"].__setitem__(
                    "Revenue ($mm)", ["SRC-MISSING"]
                ),
                "unresolved source",
            ),
            (
                "LTM mismatch",
                lambda value: value["financialHistory"]["valuesByMetric"][
                    "Revenue ($mm)"
                ].__setitem__(5, 2001.0),
                "LTM Revenue ($mm) differs",
            ),
        ]
        for label, mutate, expected in mutations:
            broken = copy.deepcopy(normalized)
            mutate(broken)
            with self.subTest(label=label):
                errors = validate_canonical_packet(broken)
                self.assertTrue(
                    any(expected.lower() in error.lower() for error in errors),
                    errors,
                )

    def test_v13_prior_setup_backtest_math_and_non_applicability_fail_closed(self) -> None:
        packet, manifest, context = self.legacy_components()
        normalized = normalize_canonical_packet(
            packet, manifest=manifest, context_packet=context
        )
        broken = copy.deepcopy(normalized)
        broken["priorSetupBacktest"]["actualReturn"] = 0.24
        errors = validate_canonical_packet(broken)
        self.assertTrue(
            any("actualReturn does not recalculate" in error for error in errors),
            errors,
        )
        broken = copy.deepcopy(normalized)
        broken["priorSetupBacktest"]["benchmarkStartPrice"] = None
        errors = validate_canonical_packet(broken)
        self.assertTrue(
            any("benchmarkStartPrice must be a positive number" in error for error in errors),
            errors,
        )

        not_required, not_required_manifest, not_required_context = (
            self.legacy_components()
        )
        not_required["priorSetupBacktest"] = {
            "required": False,
            "applicabilityReason": "Frozen evidence contains no earlier scoreable setup.",
            "sourceId": "SRC-PRIMARY",
        }
        normalized_not_required = normalize_canonical_packet(
            not_required,
            manifest=not_required_manifest,
            context_packet=not_required_context,
        )
        self.assertEqual([], validate_canonical_packet(normalized_not_required))
        not_required["priorSetupBacktest"]["applicabilityReason"] = ""
        with self.assertRaisesRegex(
            CanonicalPacketError, "applicabilityReason must be a nonblank string"
        ):
            normalize_canonical_packet(
                not_required,
                manifest=not_required_manifest,
                context_packet=not_required_context,
            )


if __name__ == "__main__":
    unittest.main()

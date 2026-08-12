#!/usr/bin/env python3
"""Regression tests for the connected investor-view V1 contract."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from integrated_views import (  # noqa: E402
    ALLOWED_DECISION_POINTERS,
    IntegratedViewsError,
    RESEARCH_ONLY_DECISION_POINTERS,
    normalize_integrated_views,
    validate_integrated_views,
)


class IntegratedViewsTests(unittest.TestCase):
    def packet(self) -> dict:
        return {
            "packetVersion": "1.5",
            "researchDate": "2026-08-05",
            "sources": [{"id": "S1"}, {"id": "S2"}],
            "contextClaims": [{"claimId": "C1"}],
            "contextBridges": [{"bridgeId": "B1"}],
            "businessDrivers": {
                "drivers": [{"driverId": "D1"}],
                "integratedTakeaways": [{"takeawayId": "BT1"}],
                "monitoring": [{"itemId": "BM1"}],
            },
            "gtmMarket": {
                "version": "gtm-market-v1",
                "asOfDate": "2026-08-05",
                "dataQuality": "partial",
                "headline": "A dual land-and-expand motion is the operating reality.",
                "summary": "Self-service supplies reach; assisted selling captures larger budgets.",
                "evidenceBoundary": "Revenue by motion and persona conversion are not disclosed.",
                "customerSegments": [
                    {
                        "segmentId": "SEG1",
                        "label": "Scaled enterprise",
                        "definition": "Large, multi-product account",
                        "needs": ["governance"],
                        "economicProfile": "High-value but higher-touch",
                        "buyingMotion": "Hybrid",
                        "sourceIds": ["S1"],
                        "contextClaimIds": ["C1"],
                        "businessDriverIds": ["D1"],
                    }
                ],
                "userSegments": [
                    {
                        "userSegmentId": "USR1",
                        "label": "Practitioner",
                        "jobToBeDone": "Coordinate work",
                        "adoptionTrigger": "Team pain",
                        "usagePattern": "Daily",
                        "influence": "champion",
                        "segmentIds": ["SEG1"],
                        "sourceIds": ["S1"],
                        "contextClaimIds": ["C1"],
                        "businessDriverIds": ["D1"],
                    }
                ],
                "buyerProfiles": [
                    {
                        "buyerId": "BUY1",
                        "label": "CIO",
                        "role": "Economic buyer",
                        "budgetOwnership": "owns",
                        "priorities": ["control"],
                        "objections": ["cost"],
                        "purchaseCriteria": ["security"],
                        "approvalPath": "Security and procurement",
                        "segmentIds": ["SEG1"],
                        "sourceIds": ["S1"],
                        "contextClaimIds": ["C1"],
                        "businessDriverIds": ["D1"],
                    }
                ],
                "motions": [
                    {
                        "motionId": "M1",
                        "label": "Self-serve to enterprise",
                        "entryPoint": "Free product",
                        "conversionPath": "Team to department to enterprise",
                        "salesAssistance": "Applied during expansion",
                        "pricingPackaging": "Tier and suite expansion",
                        "successMeasure": "Scaled cohort growth",
                        "segmentIds": ["SEG1"],
                        "userSegmentIds": ["USR1"],
                        "buyerIds": ["BUY1"],
                        "businessDriverIds": ["D1"],
                        "sourceIds": ["S1"],
                    }
                ],
                "marketResearch": {
                    "categoryDefinition": "Collaborative work and service management",
                    "sizingStatus": "not_estimated",
                    "sizing": [],
                    "categoryDynamics": [
                        {
                            "dynamicId": "DY1",
                            "observation": "Suite consolidation raises the bar.",
                            "implication": "Monitor enterprise win quality.",
                            "sourceIds": ["S1"],
                        }
                    ],
                    "sourceIds": ["S1"],
                },
                "competitiveAlternatives": [
                    {
                        "alternativeId": "ALT1",
                        "label": "Bundled suite",
                        "type": "suite",
                        "segmentIds": ["SEG1"],
                        "whyChosen": "Procurement simplicity",
                        "companyAdvantage": "Workflow depth",
                        "companyWeakness": "Narrower distribution",
                        "monitor": "Win rates",
                        "sourceIds": ["S1"],
                    }
                ],
                "sentiment": {
                    "asOfDate": "2026-08-05",
                    "methodology": "Issue discovery across independent review samples.",
                    "sampleDescription": "Voluntary reviewers; not representative.",
                    "limitations": ["Selection bias"],
                    "observations": [
                        {
                            "signalId": "SIG1",
                            "channel": "Peer reviews",
                            "cohort": "Administrators",
                            "signal": "Strong utility with governance friction.",
                            "direction": "mixed",
                            "weight": "low",
                            "sourceIds": ["S2"],
                        }
                    ],
                },
                "integratedTakeaways": [
                    {
                        "takeawayId": "GT1",
                        "headline": "Reach is not the same as value.",
                        "finding": "Scaled accounts drive most recurring value.",
                        "investmentImplication": "Track cohort graduation.",
                        "segmentIds": ["SEG1"],
                        "userSegmentIds": ["USR1"],
                        "buyerIds": ["BUY1"],
                        "motionIds": ["M1"],
                        "contextClaimIds": ["C1"],
                        "businessDriverIds": ["D1"],
                        "decisionBridgeIds": ["B1"],
                        "sourceIds": ["S1"],
                    }
                ],
                "monitoring": [
                    {
                        "itemId": "GM1",
                        "observable": "Scaled-customer growth",
                        "threshold": "Sustained double-digit growth",
                        "investmentImpact": "Supports enterprise conversion.",
                        "takeawayIds": ["GT1"],
                        "sourceIds": ["S1"],
                    }
                ],
                "checks": [
                    {
                        "check": "sentiment_boundary",
                        "status": "OK",
                        "detail": "Sentiment is used for issue discovery only.",
                    }
                ],
            },
            "leadershipExecution": {
                "version": "leadership-execution-v1",
                "asOfDate": "2026-08-05",
                "dataQuality": "partial",
                "headline": "The bench is capable but newly assembled.",
                "summary": "Past product execution is stronger evidence than current operating proof.",
                "evidenceBoundary": "Individual credentials do not prove team-level execution.",
                "executives": [
                    {
                        "executiveId": "E1",
                        "name": "Executive One",
                        "role": "Chief Executive Officer",
                        "roleStartDate": "2024-09-01",
                        "roleDateBasis": "effective",
                        "mandate": "Coordinate the transformation.",
                        "sourceIds": ["S1"],
                    }
                ],
                "challenges": [
                    {
                        "challengeId": "LCH1",
                        "label": "Enterprise execution",
                        "whyItMatters": "It determines conversion quality.",
                        "requiredCapabilities": ["sales discipline"],
                        "contextClaimIds": ["C1"],
                        "businessDriverIds": ["D1"],
                        "gtmTakeawayIds": ["GT1"],
                        "decisionBridgeIds": ["B1"],
                    }
                ],
                "proofPoints": [
                    {
                        "proofPointId": "LP1",
                        "executiveIds": ["E1"],
                        "challengeIds": ["LCH1"],
                        "period": "2026",
                        "action": "Rebuilt the operating bench.",
                        "outcome": "Relevant talent hired; outcome pending.",
                        "evidenceClass": "reported",
                        "counterEvidence": "No full planning cycle yet.",
                        "sourceIds": ["S1"],
                    }
                ],
                "assessments": [
                    {
                        "challengeId": "LCH1",
                        "read": "credible_but_unproven",
                        "confidence": "medium",
                        "reasoning": "Relevant talent, limited attributable results.",
                        "proofPointIds": ["LP1"],
                        "risk": "Coordination failure",
                        "monitoringId": "LM1",
                    }
                ],
                "teamDesign": {
                    "decisionRights": "Founder-led with functional executives.",
                    "successionDepth": "Operating bench is deep but new.",
                    "incentiveAlignment": "Growth incentives require per-share guardrails.",
                    "sourceIds": ["S1"],
                },
                "monitoring": [
                    {
                        "itemId": "LM1",
                        "observable": "Enterprise sales productivity",
                        "threshold": "Growth outpaces sales intensity.",
                        "executionReadThrough": "Would validate the new GTM system.",
                        "challengeIds": ["LCH1"],
                        "sourceIds": ["S1"],
                    }
                ],
                "checks": [
                    {
                        "check": "credential_boundary",
                        "status": "OK",
                        "detail": "Credentials are separated from attributable outcomes.",
                    }
                ],
            },
            "executiveSummary": {
                "version": "executive-summary-v1",
                "asOfDate": "2026-08-05",
                "decisionFieldPaths": sorted(ALLOWED_DECISION_POINTERS),
                "contextClaimIds": ["C1"],
                "businessTakeawayIds": ["BT1"],
                "gtmTakeawayIds": ["GT1"],
                "leadershipChallengeIds": ["LCH1"],
                "watchReferences": [
                    {"kind": "business_monitoring", "id": "BM1"},
                    {"kind": "gtm_monitoring", "id": "GM1"},
                    {"kind": "leadership_monitoring", "id": "LM1"},
                ],
            },
        }

    def sparse_packet(
        self,
        *,
        mode: str = "valued",
        gtm_status: str = "insufficient_disclosure",
        leadership_status: str = "insufficient_disclosure",
        include_gtm: bool = False,
        include_leadership: bool = False,
    ) -> dict:
        packet = self.packet()
        packet["packetVersion"] = "1.9"
        if mode == "research_only":
            packet["publication"] = {"mode": "research_only"}
            packet["executiveSummary"]["version"] = "executive-summary-v2"
            packet["executiveSummary"]["decisionFieldPaths"] = sorted(
                RESEARCH_ONLY_DECISION_POINTERS
            )
        packet["analysisCoverage"] = {
            "gtm": {"status": gtm_status},
            "leadership": {"status": leadership_status},
        }
        if not include_gtm:
            del packet["gtmMarket"]
            packet["executiveSummary"]["gtmTakeawayIds"] = []
            packet["executiveSummary"]["watchReferences"] = [
                row
                for row in packet["executiveSummary"]["watchReferences"]
                if row["kind"] != "gtm_monitoring"
            ]
            if include_leadership:
                for challenge in packet["leadershipExecution"]["challenges"]:
                    challenge["gtmTakeawayIds"] = []
        if not include_leadership:
            del packet["leadershipExecution"]
            packet["executiveSummary"]["leadershipChallengeIds"] = []
            packet["executiveSummary"]["watchReferences"] = [
                row
                for row in packet["executiveSummary"]["watchReferences"]
                if row["kind"] != "leadership_monitoring"
            ]
        return packet

    def test_valid_trio_normalizes(self) -> None:
        packet = self.packet()
        normalized = normalize_integrated_views(packet)
        self.assertEqual(set(normalized), {"gtmMarket", "leadershipExecution", "executiveSummary"})
        self.assertEqual(validate_integrated_views(packet), [])

    def test_version_15_requires_all_three_views(self) -> None:
        packet = self.packet()
        del packet["leadershipExecution"]
        with self.assertRaisesRegex(IntegratedViewsError, "all-or-none"):
            normalize_integrated_views(packet)

    def test_v19_sparse_view_matrix_for_valued_and_research_only(self) -> None:
        cases = (
            ("insufficient_disclosure", False),
            ("insufficient_disclosure", True),
            ("complete", True),
            ("partial_with_explicit_gaps", True),
            ("not_applicable", False),
        )
        for mode in ("valued", "research_only"):
            for gtm_status, include_gtm in cases:
                for leadership_status, include_leadership in cases:
                    with self.subTest(
                        mode=mode,
                        gtm=(gtm_status, include_gtm),
                        leadership=(leadership_status, include_leadership),
                    ):
                        packet = self.sparse_packet(
                            mode=mode,
                            gtm_status=gtm_status,
                            leadership_status=leadership_status,
                            include_gtm=include_gtm,
                            include_leadership=include_leadership,
                        )
                        self.assertEqual(validate_integrated_views(packet), [])
                        normalized = normalize_integrated_views(packet)
                        self.assertIn("executiveSummary", normalized)
                        self.assertEqual("gtmMarket" in normalized, include_gtm)
                        self.assertEqual(
                            "leadershipExecution" in normalized,
                            include_leadership,
                        )

    def test_v19_populated_and_not_applicable_dispositions_control_presence(self) -> None:
        missing_required = self.sparse_packet(
            gtm_status="complete",
            include_gtm=False,
        )
        self.assertTrue(
            any("requires gtmMarket" in error for error in validate_integrated_views(missing_required))
        )

        forbidden_surface = self.sparse_packet(
            gtm_status="not_applicable",
            include_gtm=True,
        )
        self.assertTrue(
            any("requires gtmMarket to be absent" in error for error in validate_integrated_views(forbidden_surface))
        )

    def test_v19_summary_surface_references_are_presence_exact(self) -> None:
        absent = self.sparse_packet(include_gtm=False, include_leadership=False)
        absent["executiveSummary"]["gtmTakeawayIds"] = ["GT1"]
        self.assertTrue(
            any("unresolved ID GT1" in error for error in validate_integrated_views(absent))
        )

        present = self.sparse_packet(
            gtm_status="complete",
            leadership_status="complete",
            include_gtm=True,
            include_leadership=True,
        )
        present["executiveSummary"]["leadershipChallengeIds"] = []
        self.assertTrue(
            any("leadershipChallengeIds must not be empty" in error for error in validate_integrated_views(present))
        )

    def test_v19_watch_references_may_be_empty_only_without_monitor_surfaces(self) -> None:
        packet = self.sparse_packet(include_gtm=False, include_leadership=False)
        del packet["businessDrivers"]
        packet["executiveSummary"]["businessTakeawayIds"] = []
        packet["executiveSummary"]["watchReferences"] = []
        self.assertEqual(validate_integrated_views(packet), [])

        with_monitor = self.sparse_packet(include_gtm=False, include_leadership=False)
        with_monitor["executiveSummary"]["watchReferences"] = []
        self.assertTrue(
            any("watchReferences must not be empty" in error for error in validate_integrated_views(with_monitor))
        )

    def test_v19_requires_summary_and_v18_keeps_legacy_trio_rejection(self) -> None:
        sparse = self.sparse_packet()
        del sparse["executiveSummary"]
        self.assertTrue(
            any("requires executiveSummary" in error for error in validate_integrated_views(sparse))
        )

        legacy = self.packet()
        legacy["packetVersion"] = "1.8"
        del legacy["leadershipExecution"]
        self.assertTrue(
            any("all-or-none" in error for error in validate_integrated_views(legacy))
        )

    def test_legacy_packet_without_new_views_remains_valid(self) -> None:
        packet = {"packetVersion": "1.4", "executiveSummary": {"setupRow": ["legacy"]}}
        self.assertEqual(normalize_integrated_views(packet), {})
        self.assertEqual(validate_integrated_views(packet), [])

    def test_summary_rejects_duplicate_prose_or_decision_values(self) -> None:
        packet = self.packet()
        packet["executiveSummary"]["headline"] = "Duplicate summary prose"
        errors = validate_integrated_views(packet)
        self.assertTrue(any("forbidden duplicate/prose fields" in error for error in errors))

    def test_unresolved_gtm_reference_fails(self) -> None:
        packet = self.packet()
        packet["gtmMarket"]["integratedTakeaways"][0]["buyerIds"] = ["MISSING"]
        errors = validate_integrated_views(packet)
        self.assertTrue(any("unresolved ID MISSING" in error for error in errors))

    def test_gtm_and_leadership_reject_duplicate_decision_fields(self) -> None:
        for view, field, value in (
            ("gtmMarket", "targetPrice", 999),
            ("leadershipExecution", "recommendationClass", "buy"),
        ):
            with self.subTest(view=view):
                packet = self.packet()
                packet[view][field] = value
                errors = validate_integrated_views(packet)
                self.assertTrue(any("duplicate decision ownership" in error for error in errors))

    def test_gtm_takeaway_requires_monitoring_coverage(self) -> None:
        packet = self.packet()
        packet["gtmMarket"]["monitoring"][0]["takeawayIds"] = []
        errors = validate_integrated_views(packet)
        self.assertTrue(any("cover every integrated takeaway" in error for error in errors))

    def test_each_leadership_challenge_requires_one_assessment(self) -> None:
        packet = self.packet()
        packet["leadershipExecution"]["assessments"] = []
        errors = validate_integrated_views(packet)
        self.assertTrue(any("assessments" in error for error in errors))

    def test_each_executive_requires_a_controlled_role_date_basis(self) -> None:
        for value in (None, "estimated"):
            with self.subTest(value=value):
                packet = self.packet()
                executive = packet["leadershipExecution"]["executives"][0]
                if value is None:
                    del executive["roleDateBasis"]
                else:
                    executive["roleDateBasis"] = value
                errors = validate_integrated_views(packet)
                self.assertTrue(any("roleDateBasis" in error for error in errors))

    def test_leadership_assessment_monitor_must_cover_challenge(self) -> None:
        packet = self.packet()
        packet["leadershipExecution"]["monitoring"][0]["challengeIds"] = []
        errors = validate_integrated_views(packet)
        self.assertTrue(any("does not cover the challenge" in error for error in errors))

    def test_optional_business_drivers_can_be_absent(self) -> None:
        packet = self.packet()
        del packet["businessDrivers"]
        packet["executiveSummary"]["businessTakeawayIds"] = []
        for row_name in ("customerSegments", "userSegments", "buyerProfiles", "motions", "integratedTakeaways"):
            for row in packet["gtmMarket"][row_name]:
                row["businessDriverIds"] = []
        for challenge in packet["leadershipExecution"]["challenges"]:
            challenge["businessDriverIds"] = []
        packet["executiveSummary"]["watchReferences"] = [
            row for row in packet["executiveSummary"]["watchReferences"]
            if row["kind"] != "business_monitoring"
        ]
        self.assertEqual(validate_integrated_views(packet), [])

    def test_summary_requires_the_full_decision_pointer_set(self) -> None:
        packet = self.packet()
        packet["executiveSummary"]["decisionFieldPaths"].remove("/decision/expectedReturn")
        errors = validate_integrated_views(packet)
        self.assertTrue(any("canonical pointer set" in error for error in errors))

    def test_research_only_summary_uses_withholding_pointer_set(self) -> None:
        packet = self.packet()
        packet["packetVersion"] = "1.6"
        packet["publication"] = {"mode": "research_only"}
        packet["executiveSummary"]["version"] = "executive-summary-v2"
        packet["executiveSummary"]["decisionFieldPaths"] = sorted(
            RESEARCH_ONLY_DECISION_POINTERS
        )
        self.assertEqual(validate_integrated_views(packet), [])

    def test_summary_pointer_sets_cannot_cross_publication_modes(self) -> None:
        research_only = self.packet()
        research_only["packetVersion"] = "1.6"
        research_only["publication"] = {"mode": "research_only"}
        research_only["executiveSummary"]["version"] = "executive-summary-v2"
        errors = validate_integrated_views(research_only)
        self.assertTrue(any("canonical pointer set" in error for error in errors))

        valued = self.packet()
        valued["executiveSummary"]["decisionFieldPaths"] = sorted(
            RESEARCH_ONLY_DECISION_POINTERS
        )
        errors = validate_integrated_views(valued)
        self.assertTrue(any("canonical pointer set" in error for error in errors))

    def test_normalizer_does_not_mutate_input(self) -> None:
        packet = self.packet()
        before = copy.deepcopy(packet)
        normalize_integrated_views(packet)
        self.assertEqual(packet, before)


if __name__ == "__main__":
    unittest.main()

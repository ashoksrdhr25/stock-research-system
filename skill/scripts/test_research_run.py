#!/usr/bin/env python3
"""Mutation and lifecycle tests for the ResearchRunV1 release validator."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from datetime import date, timedelta
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from canonical_packet import canonical_json_bytes  # noqa: E402
from research_run import (  # noqa: E402
    GATE_NAMES,
    REQUIRED_TABS,
    WORKBOOK_AUDIT_SCHEMA_VERSION,
    WORKBOOK_CHECK_ROWS,
    WORKBOOK_RESEARCH_ONLY_CHECK_ROWS,
    WORKBOOK_CHECK_TOLERANCE,
    expected_sheet_formula_cells,
    expected_sheet_sentinels,
    expected_analysis_coverage_cells,
    validate_driver_sheet_readback,
    validate_decision,
    validate_manifest,
    validate_market_anchors,
    validate_site_snapshot,
    validate_valuation_eligibility_binding,
    validate_workbook_audit,
    workbook_required_formula_contract,
)
from scenario_policy import build_scenario_policy  # noqa: E402
from business_drivers import derive_delivery_binding_sha256, normalize_business_drivers  # noqa: E402
from decision_policy import (  # noqa: E402
    derive_actionable_entry_policy,
    derive_valuation_entry_policy,
)
from technical_entry import build_technical_entry  # noqa: E402


def write(path: Path, content: str) -> str:
    path.write_text(content, encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_bytes(path: Path, content: bytes) -> str:
    path.write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def artifact_ref(path: Path, ticker: str, **extra: object) -> dict[str, object]:
    value: dict[str, object] = {
        "path": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "ticker": ticker,
    }
    value.update(extra)
    return value


def synthetic_technical(current_price: float = 100.0) -> dict[str, object]:
    count = 220
    final_date = date(2026, 7, 10)
    first_date = final_date - timedelta(days=count - 1)
    rows: list[dict[str, object]] = []
    for index in range(count):
        close = 72.0 + 0.13 * index + 1.5 * math.sin(index / 8.0)
        if index == count - 1:
            close = current_price
        open_price = close - 0.2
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
    return build_technical_entry(
        rows,
        as_of_date="2026-07-10",
        source_ids=["SRC-002"],
    )


def workbook_audit_fixture(
    workbook: Path,
    canonical: Path,
    decision: dict[str, object],
) -> dict[str, object]:
    required_cells = {
        f"{sheet}!{cell}": {
            "formula": formula,
            "cachedValue": decision["twoXVerdict"] if (sheet, cell) == ("Decision", "B26") else 0.0,
            "styleIndex": 0,
        }
        for (sheet, cell), formula in workbook_required_formula_contract().items()
    }
    checks = []
    for contract in WORKBOOK_CHECK_ROWS:
        expected = decision["twoXVerdict"] if contract["id"] == "CHK-005" else contract["expected"]
        checks.append(
            {
                "id": contract["id"],
                "semanticKey": contract["semanticKey"],
                "status": "OK",
                "statusCell": f"Checks!C{contract['row']}",
                "formulaEvidence": contract["evidence"],
                "actual": expected,
                "expected": expected,
                "tolerance": WORKBOOK_CHECK_TOLERANCE,
                "actualCell": f"Checks!E{contract['row']}",
            }
        )
    return {
        "schemaVersion": WORKBOOK_AUDIT_SCHEMA_VERSION,
        "workbookFileName": workbook.name,
        "workbookSha256": hashlib.sha256(workbook.read_bytes()).hexdigest(),
        "canonicalResearchSha256": hashlib.sha256(canonical.read_bytes()).hexdigest(),
        "pass": True,
        "formulaCount": len(required_cells),
        "formulaErrors": [],
        "requiredCells": required_cells,
        "checks": checks,
        "numberFormats": [],
        "failures": [],
    }


class ResearchRunValidationTests(unittest.TestCase):
    maxDiff = None

    @staticmethod
    def coverage_fixture() -> dict[str, object]:
        return {
            family: {
                "status": "insufficient_disclosure",
                "materiality": "material",
                "rationale": f"Checked {family} evidence.",
                "sourceIds": ["SRC-001"],
                "knownOmissions": [f"Missing {family} detail."],
                "readerImplication": f"Treat {family} as an explicit gap.",
            }
            for family in (
                "financials",
                "earnings_catalysts",
                "balance_sheet",
                "market_landscape",
                "competition",
                "game_theory",
                "social_customer_evidence",
                "business_drivers",
                "gtm",
                "leadership",
            )
        }

    def test_analysis_coverage_binds_workbook_audit_and_native_sheet(self) -> None:
        canonical = {
            "sources": [{"id": "SRC-001"}],
            "analysisCoverage": self.coverage_fixture(),
        }
        expected = expected_analysis_coverage_cells(canonical)
        audit = {"analysisCoverageCells": expected, "checks": []}
        manifest = {
            "ticker": "AMD",
            "runId": "AMD-coverage",
            "sheet": {
                "ticker": "AMD",
                "runId": "AMD-coverage",
                "nativeGoogleSheet": True,
                "url": "https://docs.google.com/spreadsheets/d/coverage-sheet",
                "spreadsheetId": "coverage-sheet",
                "verifiedAt": "2026-08-12T01:00:00Z",
                "tabs": REQUIRED_TABS,
                "canonicalResearchSha256": "a" * 64,
                "sourceCount": 1,
                "sentinels": None,
                "analysisCoverageCells": expected,
                "formulaErrors": [],
                "checks": [],
                "formulaCells": [],
            },
        }
        errors: list[str] = []
        # This focused binding test omits finance sentinels and formulas; those
        # errors are expected, while coverage itself must reconcile.
        from research_run import validate_sheet_v3
        validate_sheet_v3(
            manifest=manifest,
            artifacts={"canonicalPacket": {"sha256": "a" * 64}},
            canonical=canonical,
            audit=audit,
            errors=errors,
        )
        self.assertFalse(any("analysisCoverageCells" in error for error in errors), errors)
        manifest["sheet"]["analysisCoverageCells"] = dict(expected)
        first_cell = next(iter(expected))
        manifest["sheet"]["analysisCoverageCells"][first_cell] = "tampered"
        errors = []
        validate_sheet_v3(
            manifest=manifest,
            artifacts={"canonicalPacket": {"sha256": "a" * 64}},
            canonical=canonical,
            audit=audit,
            errors=errors,
        )
        self.assertTrue(any("analysisCoverageCells" in error for error in errors), errors)

    def test_analysis_coverage_binds_sites_snapshot(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="coverage-site-test-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        canonical = {"analysisCoverage": self.coverage_fixture()}
        snapshot = {
            "analysisCoverage": copy.deepcopy(canonical["analysisCoverage"]),
            "links": {"googleSheet": "https://docs.google.com/spreadsheets/d/coverage-sheet"},
            "audit": {
                "runId": "AMD-coverage",
                "canonicalResearchSha256": "a" * 64,
                "generatedAt": "2026-08-12T01:01:00Z",
                "sheet": {
                    "spreadsheetId": "coverage-sheet",
                    "url": "https://docs.google.com/spreadsheets/d/coverage-sheet",
                    "verifiedAt": "2026-08-12T01:00:00Z",
                },
            },
        }
        path = root / "AMD.site-snapshot.json"
        path.write_text(json.dumps(snapshot), encoding="utf-8")
        manifest = {
            "runId": "AMD-coverage",
            "publication": {"mode": "valued"},
            "sheet": {
                "spreadsheetId": "coverage-sheet",
                "url": "https://docs.google.com/spreadsheets/d/coverage-sheet",
                "verifiedAt": "2026-08-12T01:00:00Z",
            },
        }
        artifacts = {"canonicalPacket": {"sha256": "a" * 64}}
        errors: list[str] = []
        validate_site_snapshot(
            manifest=manifest,
            artifacts=artifacts,
            path=path,
            errors=errors,
            canonical=canonical,
        )
        self.assertEqual([], errors)
        snapshot["analysisCoverage"]["financials"]["status"] = "complete"
        path.write_text(json.dumps(snapshot), encoding="utf-8")
        errors = []
        validate_site_snapshot(
            manifest=manifest,
            artifacts=artifacts,
            path=path,
            errors=errors,
            canonical=canonical,
        )
        self.assertTrue(any("analysisCoverage" in error for error in errors), errors)

    def test_packet_1_9_sparse_site_views_bind_each_surface_independently(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="sparse-site-binding-test-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        canonical = {
            "packetVersion": "1.9",
            "analysisCoverage": self.coverage_fixture(),
            "executiveSummary": {"headline": "Canonical summary"},
            "gtmMarket": {"headline": "Canonical GTM"},
            # Leadership is intentionally absent under an insufficient-
            # disclosure coverage disposition.
        }
        snapshot = {
            "analysisCoverage": copy.deepcopy(canonical["analysisCoverage"]),
            "executiveSummary": copy.deepcopy(canonical["executiveSummary"]),
            "gtmMarket": copy.deepcopy(canonical["gtmMarket"]),
            "links": {
                "googleSheet": "https://docs.google.com/spreadsheets/d/coverage-sheet"
            },
            "audit": {
                "runId": "AMD-sparse",
                "canonicalResearchSha256": "a" * 64,
                "generatedAt": "2026-08-12T01:01:00Z",
                "sheet": {
                    "spreadsheetId": "coverage-sheet",
                    "url": "https://docs.google.com/spreadsheets/d/coverage-sheet",
                    "verifiedAt": "2026-08-12T01:00:00Z",
                },
            },
        }
        path = root / "AMD.site-snapshot.json"
        manifest = {
            "runId": "AMD-sparse",
            "publication": {"mode": "valued"},
            "sheet": {
                "spreadsheetId": "coverage-sheet",
                "url": "https://docs.google.com/spreadsheets/d/coverage-sheet",
                "verifiedAt": "2026-08-12T01:00:00Z",
            },
        }
        artifacts = {"canonicalPacket": {"sha256": "a" * 64}}

        def validate(value: dict[str, object]) -> list[str]:
            path.write_text(json.dumps(value), encoding="utf-8")
            issues: list[str] = []
            validate_site_snapshot(
                manifest=manifest,
                artifacts=artifacts,
                path=path,
                errors=issues,
                canonical=canonical,
            )
            return issues

        self.assertEqual([], validate(snapshot))

        summary_drift = copy.deepcopy(snapshot)
        summary_drift["executiveSummary"]["headline"] = "Altered summary"
        self.assertTrue(
            any("executiveSummary differs" in error for error in validate(summary_drift))
        )

        gtm_drift = copy.deepcopy(snapshot)
        gtm_drift["gtmMarket"]["headline"] = "Altered GTM"
        self.assertTrue(any("gtmMarket differs" in error for error in validate(gtm_drift)))

        extra_leadership = copy.deepcopy(snapshot)
        extra_leadership["leadershipExecution"] = {"headline": "Invented leadership"}
        self.assertTrue(
            any(
                "leadershipExecution presence differs" in error
                for error in validate(extra_leadership)
            )
        )

    @mock.patch("research_run.recompute_driver_workbook_audit")
    def test_packet_1_9_driver_readback_binds_core_and_site_without_self_hashing(
        self,
        recompute_audit: mock.Mock,
    ) -> None:
        root = Path(tempfile.mkdtemp(prefix="driver-v19-run-test-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        manifest_path = root / "run.json"
        manifest_path.write_text("{}\n", encoding="utf-8")
        economic_hash = "a" * 64
        provider_response_hash = "b" * 64
        driver_workbook_path = root / "AMD.driver-model.xlsx"
        driver_workbook_path.write_bytes(b"synthetic exported Driver XLSX bytes")
        workbook_hash = hashlib.sha256(driver_workbook_path.read_bytes()).hexdigest()
        captured_at = "2026-08-12T01:00:00Z"
        sheet_url = "https://docs.google.com/spreadsheets/d/DRIVER_SHEET/edit"
        delivery_binding = {
            "economicModelSha256": economic_hash,
            "spreadsheetId": "DRIVER_SHEET",
            "googleSheetUrl": sheet_url,
            "verifiedAt": captured_at,
            "readbackSha256": provider_response_hash,
            "sourceWorkbookSha256": workbook_hash,
        }
        drivers = {
            "modelVersion": "business-drivers-v2",
            "modelSha256": economic_hash,
            "economicModelSha256": economic_hash,
            "deliveryBinding": delivery_binding,
        }
        drivers["deliveryBindingSha256"] = derive_delivery_binding_sha256(drivers)
        contract_cells = []
        for coordinate in (
            "Cover!B5",
            "Cover!B6",
            "Cover!B7",
            "Cover!B8",
            "Cover!B16",
            "Checks!C5",
            "Checks!C6",
            "Checks!C7",
            "Checks!C8",
            "Checks!C9",
            "Driver Inputs!E5",
            "Operating Scenarios!E5",
        ):
            sheet, address = coordinate.split("!")
            formula = "=1" if sheet in {"Checks", "Operating Scenarios"} else None
            semantic_key = (
                "scenario_output:base:revenue:FY1"
                if sheet == "Operating Scenarios"
                else "workbook_node:revenue_input"
                if sheet == "Driver Inputs"
                else f"binding:{coordinate}"
            )
            contract_cells.append(
                {
                    "sheet": sheet,
                    "address": address,
                    "semanticKey": semantic_key,
                    "formulaPolicy": "exact" if formula else "absent",
                    "expectedFormula": formula,
                    "expectedValue": "OK" if sheet == "Checks" else 1,
                }
            )
        provider_contract = {
            "schemaVersion": "business-drivers-provider-readback-contract-v1",
            "artifactKind": "driver_sheet",
            "ticker": "AMD",
            "runId": "AMD-v19",
            "driverWorkbookSha256": workbook_hash,
            "sourceWorkbookSha256": workbook_hash,
            "modelSha256": economic_hash,
            "tabs": [
                "Cover",
                "Modules",
                "Driver Inputs",
                "KPI Schedule",
                "Forecast Model",
                "Operating Scenarios",
                "Monitoring",
                "Sources & Audit",
                "Checks",
            ],
            "cells": contract_cells,
        }
        provider_contract_hash = hashlib.sha256(
            json.dumps(
                provider_contract,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        driver_audit = {
            "schemaVersion": "business-drivers-workbook-audit-v2",
            "ticker": "AMD",
            "runId": "AMD-v19",
            "workbookFileName": driver_workbook_path.name,
            "workbookSha256": workbook_hash,
            "sourceWorkbookSha256": workbook_hash,
            "sourceWorkbookSha256Meaning": "exported_9_tab_driver_xlsx_byte_sha256",
            "modelVersion": "business-drivers-v2",
            "modelSha256": economic_hash,
            "economicModelSha256": economic_hash,
            "tabs": provider_contract["tabs"],
            "formulaCount": 6,
            "pass": True,
            "localOnly": True,
            "nativeGoogleSheetCreated": False,
            "providerReadbackVerified": False,
            "providerReadbackContract": provider_contract,
            "providerReadbackContractSha256": provider_contract_hash,
            "failures": [],
        }
        driver_audit_path = root / "AMD.driver-model.audit.json"
        driver_audit_path.write_text(json.dumps(driver_audit, sort_keys=True), encoding="utf-8")
        recompute_audit.return_value = copy.deepcopy(driver_audit)
        driver_audit_hash = hashlib.sha256(driver_audit_path.read_bytes()).hexdigest()
        readback = {
            "schemaVersion": "driver-sheet-readback-v2",
            "provider": "google_sheets",
            "ticker": "AMD",
            "runId": "AMD-v19",
            "nativeGoogleSheet": True,
            "spreadsheetId": "DRIVER_SHEET",
            "spreadsheetUrl": sheet_url,
            "capturedAt": captured_at,
            "modelSha256": economic_hash,
            "economicModelSha256": economic_hash,
            "deliveryBindingSha256": drivers["deliveryBindingSha256"],
            "responseSha256": provider_response_hash,
            "readbackSha256": provider_response_hash,
            "sourceWorkbookSha256": workbook_hash,
            "sourceWorkbookSha256Meaning": "exported_9_tab_driver_xlsx_byte_sha256",
            "driverWorkbookSha256": workbook_hash,
            "driverWorkbookAuditSha256": driver_audit_hash,
            "providerReadbackContractSha256": provider_contract_hash,
            "tabOrder": provider_contract["tabs"],
            "checkedCells": [f"{row['sheet']}!{row['address']}" for row in contract_cells],
            "requestSha256": "e" * 64,
            "trustBoundary": "external_capture_structural_integrity_only",
            "providerAuthenticityProvenByThisTool": False,
            "authorizesResearchRunTransitionByItself": False,
        }
        readback_path = root / "AMD.driver-sheet-readback.json"
        readback_path.write_text(json.dumps(readback, sort_keys=True), encoding="utf-8")
        artifacts = {
            "driverWorkbook": artifact_ref(driver_workbook_path, "AMD"),
            "driverWorkbookAudit": artifact_ref(
                driver_audit_path,
                "AMD",
                schemaVersion="business-drivers-workbook-audit-v2",
                providerReadbackContractSha256=provider_contract_hash,
            ),
            "driverSheetReadback": artifact_ref(readback_path, "AMD"),
        }
        manifest = {"ticker": "AMD", "runId": "AMD-v19"}

        errors: list[str] = []
        validate_driver_sheet_readback(
            manifest=manifest,
            manifest_path=manifest_path,
            artifacts=artifacts,
            canonical_drivers=drivers,
            packet_version="1.9",
            site_snapshot=None,
            sites={},
            require_site_binding=False,
            errors=errors,
        )
        self.assertEqual([], errors)

        site_snapshot = {
            "links": {"driverModel": sheet_url},
            "audit": {
                "generatedAt": "2026-08-12T01:01:00Z",
                "driverSheet": {
                    "spreadsheetId": "DRIVER_SHEET",
                    "url": sheet_url,
                    "verifiedAt": captured_at,
                    "modelSha256": economic_hash,
                    "economicModelSha256": economic_hash,
                    "deliveryBindingSha256": drivers["deliveryBindingSha256"],
                    "readbackSha256": provider_response_hash,
                    "sourceWorkbookSha256": workbook_hash,
                },
            },
        }
        sites = {
            "driversSpreadsheetId": "DRIVER_SHEET",
            "driversSheetUrl": sheet_url,
            "driversSheetVerifiedAt": captured_at,
            "driversEconomicModelSha256": economic_hash,
            "driversDeliveryBindingSha256": drivers["deliveryBindingSha256"],
            "driversReadbackSha256": provider_response_hash,
            "driversSourceWorkbookSha256": workbook_hash,
        }
        errors = []
        validate_driver_sheet_readback(
            manifest=manifest,
            manifest_path=manifest_path,
            artifacts=artifacts,
            canonical_drivers=drivers,
            packet_version="1.9",
            site_snapshot=site_snapshot,
            sites=sites,
            require_site_binding=True,
            errors=errors,
        )
        self.assertEqual([], errors)

        forged_recalculation = copy.deepcopy(driver_audit)
        forged_recalculation["formulaCount"] += 1
        recompute_audit.return_value = forged_recalculation
        errors = []
        validate_driver_sheet_readback(
            manifest=manifest,
            manifest_path=manifest_path,
            artifacts=artifacts,
            canonical_drivers=drivers,
            packet_version="1.9",
            site_snapshot=None,
            sites={},
            require_site_binding=False,
            errors=errors,
        )
        self.assertTrue(any("direct deterministic re-audit" in error for error in errors), errors)
        recompute_audit.return_value = copy.deepcopy(driver_audit)

        readback["readbackSha256"] = "d" * 64
        readback_path.write_text(json.dumps(readback, sort_keys=True), encoding="utf-8")
        artifacts["driverSheetReadback"] = artifact_ref(readback_path, "AMD")
        errors = []
        validate_driver_sheet_readback(
            manifest=manifest,
            manifest_path=manifest_path,
            artifacts=artifacts,
            canonical_drivers=drivers,
            packet_version="1.9",
            site_snapshot=None,
            sites={},
            require_site_binding=False,
            errors=errors,
        )
        self.assertTrue(any("wrapper hash differs" in error for error in errors), errors)

    def fixture(self) -> tuple[Path, dict[str, object]]:
        root = Path(tempfile.mkdtemp(prefix="research-run-test-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        ticker = "AMD"
        context_packet = root / "AMD_Context_2026-07-10.context-data.json"
        context_memo = root / "AMD_Context_2026-07-10.md"
        canonical = root / "AMD_Investment_Analysis_2026-07-10.research-data.json"
        workbook = root / "AMD_Investment_Analysis_2026-07-10.xlsx"
        workbook_audit = root / "AMD_Investment_Analysis_2026-07-10.workbook-audit.json"
        writeback = root / "AMD_Investment_Analysis_2026-07-10.writeback.json"
        site_snapshot = root / "AMD.site-snapshot.json"
        technical = synthetic_technical()
        technical["instrumentId"] = "AMD-XNAS-COMMON"
        def reported(value, basis, unit="reporting_currency_millions"):
            anchor = {
                "value": value,
                "basis": basis,
                "unit": unit,
                "sourceIds": ["SRC-001"],
                "primarySourceIds": ["SRC-001"],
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
            "observedAt": "2026-06-30",
            "sourceIds": ["SRC-001"],
            "primarySourceIds": ["SRC-001"],
        }
        scenario_policy = build_scenario_policy(
            {
                "schemaVersion": "scenario-policy-input-v2",
                "ticker": ticker,
                "asOfDate": "2026-07-10",
                "horizonMonths": 18,
                "forecastMode": "source_forward",
                "currentPrice": {
                    "value": 100.0,
                    "basis": "frozen_market_close",
                    "unit": "trading_currency_per_listed_security",
                    "sourceIds": ["SRC-002"],
                    "primarySourceIds": ["SRC-002"],
                },
                "anchors": {
                    "ltmRevenue": reported(2_000.0, "latest_twelve_months_reported"),
                    "ltmOperatingIncome": reported(300.0, "latest_twelve_months_reported"),
                    "priorLtmRevenue": reported(1_850.0, "prior_twelve_months_reported"),
                    "priorLtmOperatingIncome": reported(260.0, "prior_twelve_months_reported"),
                    "forwardRevenue": forward(2_200.0, "reporting_currency_millions"),
                    "forwardOperatingMargin": forward(0.14, "ratio"),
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
        expected_target = sum(
            row["probability"] * row["targetPrice"] for row in valuation_scenarios
        )
        expected_return = expected_target / 100.0 - 1
        loss_rows = [row for row in valuation_scenarios if row["targetPrice"] < 100.0]
        loss_probability = sum(row["probability"] for row in loss_rows)
        conditional_loss = (
            sum(row["probability"] * (1 - row["targetPrice"] / 100.0) for row in loss_rows)
            / loss_probability
            if loss_probability
            else 0.0
        )
        valuation_entry_policy = derive_valuation_entry_policy(
            data_quality=scenario_policy["valuationDataQuality"],
            scenarios=valuation_scenarios,
        )
        actionable_entry_policy = derive_actionable_entry_policy(
            valuation_entry_policy=valuation_entry_policy,
            technical_buy_range=technical["buyRange"],
        )
        decision = {
            "instrumentId": "AMD-XNAS-COMMON",
            "recommendationClass": "watch",
            "vehicle": "Watchlist only; no new position until the operating evidence improves.",
            "primaryDownside": "Over 12–18 months, slower customer adoption could compress revenue growth and valuation, reducing owner returns.",
            "falsifier": "At the next quarterly review, two reported revenue misses would downgrade the recommendation to avoid.",
            "technicalPosture": technical["posture"],
            "twoXVerdict": "not_credible",
            "currentPrice": 100.0,
            "expectedReturn": expected_return,
            "lossProbability": loss_probability,
            "twoXRequiredPrice": 200.0,
            "valuationEntryCeiling": actionable_entry_policy[
                "valuationEntryCeiling"
            ],
            "technicalBuyRange": copy.deepcopy(
                actionable_entry_policy["technicalBuyRange"]
            ),
            "actionableBuyRange": copy.deepcopy(
                actionable_entry_policy["actionableBuyRange"]
            ),
            "buyRange": copy.deepcopy(
                actionable_entry_policy["actionableBuyRange"]
            ),
            "entryPolicy": copy.deepcopy(actionable_entry_policy),
            "scenarios": [
                {
                    "scenarioId": row["id"].upper(),
                    "probability": row["probability"],
                    "targetPrice": row["targetPrice"],
                }
                for row in valuation_scenarios
            ],
            "dilution": {"basicShares": 100.0, "dilutedShares": 105.0, "dilutionPct": 0.05},
            "sourceIds": ["SRC-001", "SRC-002"],
            "claimIds": ["CLM-001"],
            "bridgeIds": ["BRG-001", "BRG-002", "BRG-003"],
        }
        canonical_packet = {
            "schemaVersion": "canonical-research-packet-v1",
            "packetVersion": "1.3",
            "runId": "AMD-20260710-test0001",
            "ticker": ticker,
            "company": "Advanced Micro Devices, Inc.",
            "researchDate": "2026-07-10",
            "marketDataDate": "2026-07-10",
            "dataQuality": "complete",
            "sourceCount": 2,
            "sources": [
                {"id": "SRC-001", "url": "https://example.com/filing", "type": "filing", "title": "Primary filing", "authority": "regulator_primary", "publishedAt": "2026-06-30", "primary": True},
                {"id": "SRC-002", "url": "https://example.com/market", "type": "market_data", "title": "Market data", "authority": "primary_research", "publishedAt": "2026-07-10", "primary": True},
            ],
            "listedInstrument": {
                "instrumentId": "AMD-XNAS-COMMON",
                "ticker": "AMD",
                "exchange": "NASDAQ",
                "listing": "NASDAQ Global Select Market",
                "instrumentType": "common_stock",
                "tradingCurrency": "USD",
                "underlyingSecurity": "Advanced Micro Devices, Inc. common stock",
                "sourceIds": ["SRC-001", "SRC-002"],
                "primarySourceIds": ["SRC-001", "SRC-002"],
            },
            "financialHistory": {
                "headers": ["FY2021", "FY2022", "FY2023", "FY2024", "FY2025", "LTM"],
                "valuesByMetric": {
                    "Revenue ($mm)": [None, None, None, 1850.0, 2000.0, 2000.0],
                    "Operating Income ($mm)": [None, None, None, 260.0, 300.0, 300.0],
                    "Diluted Shares (mm)": [None, None, None, None, 105.0, 105.0],
                },
                "sourceIds": {
                    "Revenue ($mm)": ["SRC-001"],
                    "Operating Income ($mm)": ["SRC-001"],
                    "Diluted Shares (mm)": ["SRC-001"],
                },
            },
            "priorSetupBacktest": {
                "required": True,
                "applicabilityReason": "A prior setup is empirically scoreable from frozen price history.",
                "sourceId": "SRC-002",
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
                "knownFactsAtAsOfDate": "Only evidence available by the historical date was used.",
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
            "contextMemo": {"schemaVersion": "context-packet-v1", "title": "AMD Context"},
            "contextClaims": [
                {
                    "claimId": "CLM-001",
                    "claim": "A durable capability changes the proof standard.",
                    "status": "inferred",
                    "material": True,
                    "sourceIds": ["SRC-001"],
                    "primarySourceIds": ["SRC-001"],
                    "counterEvidence": "Execution remains unproven.",
                    "falsifier": "Primary KPI deteriorates.",
                }
            ],
            "proposedBridges": [
                {
                    "bridgeId": "BRG-001",
                    "claimId": "CLM-001",
                    "status": "proposed",
                    "destination": "memo",
                    "target": "thesis",
                }
            ],
            "contextBridges": [
                {
                    "bridgeId": "BRG-001",
                    "claimId": "CLM-001",
                    "status": "applied",
                    "destination": "memo",
                    "target": "thesis",
                    "changeType": "memo_only",
                    "stabilityKey": "memo:thesis:memo_only",
                    "sourceIds": ["SRC-001"],
                    "primarySourceIds": ["SRC-001"],
                    "independentValidation": "passed",
                    "counterEvidence": "Execution remains unproven.",
                    "falsifier": "Primary KPI deteriorates.",
                    "doubleCountGroup": "CAPABILITY-1",
                    "rationale": "Changes thesis framing only.",
                }
            ],
            "modelChanges": [],
            "technicalIndependence": {
                "preContextSha256": technical["technicalSha256"],
                "postContextSha256": technical["technicalSha256"],
            },
            "valuationModel": {
                "currentPrice": 100.0,
                "latestRevenue": scenario_policy["inputs"]["anchors"]["ltmRevenue"]["value"],
                "netDebt": 0.0,
                "horizonMonths": scenario_policy["horizonMonths"],
                "method": scenario_policy["methodVersion"],
                "scenarioPolicy": scenario_policy,
                "expectedTarget": expected_target,
                "expectedReturn": expected_return,
                "probabilityOfLoss": loss_probability,
                "conditionalExpectedLoss": conditional_loss,
                "scenarios": valuation_scenarios,
                "twoX": {"verdict": "not_credible", "qualifyingProbability": 0.0, "requiredPrice": 200.0},
                "entryPolicy": valuation_entry_policy,
            },
            "technicalSetup": copy.deepcopy(technical),
            "decision": copy.deepcopy(decision),
        }
        for suffix, target in (("002", "risk"), ("003", "invalidation")):
            bridge_id = f"BRG-{suffix}"
            canonical_packet["proposedBridges"].append(
                {
                    "bridgeId": bridge_id,
                    "claimId": "CLM-001",
                    "status": "proposed",
                    "destination": "memo",
                    "target": target,
                }
            )
            canonical_packet["contextBridges"].append(
                {
                    "bridgeId": bridge_id,
                    "claimId": "CLM-001",
                    "status": "applied",
                    "destination": "memo",
                    "target": target,
                    "changeType": "memo_only",
                    "stabilityKey": f"memo:{target}:memo_only",
                    "sourceIds": ["SRC-001"],
                    "primarySourceIds": ["SRC-001"],
                    "independentValidation": "passed",
                    "counterEvidence": "Execution remains unproven.",
                    "falsifier": "Primary KPI deteriorates.",
                    "doubleCountGroup": f"MEMO-{target.upper()}",
                    "rationale": f"Changes {target} framing only.",
                }
            )
        write(context_packet, json.dumps({"schemaVersion": "context-packet-v1", "metadata": {"ticker": ticker}}))
        write(context_memo, "# AMD context\nOriginal causal history.\n")
        canonical_hash = write_bytes(canonical, canonical_json_bytes(canonical_packet))
        write(workbook, "AMD workbook audit fixture")
        audit = workbook_audit_fixture(workbook, canonical, decision)
        write(workbook_audit, json.dumps(audit, sort_keys=True))
        write(writeback, json.dumps({"ticker": ticker, "recommendation": "watch"}))
        run_id = "AMD-20260710-test0001"
        sheet_url = "https://docs.google.com/spreadsheets/d/TEST_SHEET/edit"
        sheet_verified_at = "2026-07-10T19:00:00Z"
        write(
            site_snapshot,
            json.dumps(
                {
                    "ticker": ticker,
                    "view": "context",
                    "links": {"googleSheet": sheet_url},
                    "audit": {
                        "generatedAt": "2026-07-10T19:05:00Z",
                        "runId": run_id,
                        "canonicalResearchSha256": canonical_hash,
                        "sheet": {
                            "spreadsheetId": "TEST_SHEET",
                            "url": sheet_url,
                            "verifiedAt": sheet_verified_at,
                        },
                    },
                },
                sort_keys=True,
            ),
        )

        site_hash = hashlib.sha256(site_snapshot.read_bytes()).hexdigest()
        manifest: dict[str, object] = {
            "schemaVersion": "research-run-v1",
            "runId": run_id,
            "ticker": ticker,
            "company": "Advanced Micro Devices, Inc.",
            "prompt": "Research AMD as a 12–18 month investment",
            "mode": "full",
            "releaseKind": "initial",
            "lineage": None,
            "skillRevisionSha256": "c" * 64,
            "model": {"name": "gpt-5.5", "reasoningEffort": "xhigh"},
            "dates": {
                "analysisDate": "2026-07-10",
                "researchAsOf": "2026-07-10",
                "marketDataAsOf": "2026-07-10",
                "createdAt": "2026-07-10T18:00:00Z",
                "updatedAt": "2026-07-10T20:00:00Z",
            },
            "status": "complete",
            "resumeStatus": None,
            "dataQuality": "complete",
            "externalBlock": None,
            "stageHistory": [],
            "artifacts": {
                "contextPacket": artifact_ref(
                    context_packet,
                    ticker,
                    schemaVersion="context-packet-v1",
                    validated=True,
                    validatorVersion="build-company-context-v1",
                ),
                "contextMemo": artifact_ref(context_memo, ticker),
                "canonicalPacket": artifact_ref(
                    canonical,
                    ticker,
                    schemaVersion="canonical-research-packet-v1",
                    packetVersion="1.3",
                ),
                "workbook": artifact_ref(workbook, ticker),
                "workbookAudit": artifact_ref(
                    workbook_audit,
                    ticker,
                    schemaVersion=WORKBOOK_AUDIT_SCHEMA_VERSION,
                ),
                "writeback": artifact_ref(writeback, ticker),
                "siteSnapshot": artifact_ref(site_snapshot, ticker),
                "offlineHtml": None,
            },
            "sources": {
                "declaredCount": 2,
                "items": [
                    {"id": "SRC-001", "url": "https://example.com/filing", "type": "filing", "publishedAt": "2026-06-30", "primary": True},
                    {"id": "SRC-002", "url": "https://example.com/market", "type": "market_data", "publishedAt": "2026-07-10", "primary": True},
                ],
            },
            "claims": [
                {"claimId": "CLM-001", "material": True, "sourceIds": ["SRC-001"], "primarySourceIds": ["SRC-001"]}
            ],
            "bridgeDecisions": copy.deepcopy(canonical_packet["contextBridges"]),
            "modelChanges": [],
            "technicalIndependence": {
                "preContextSha256": technical["technicalSha256"],
                "postContextSha256": technical["technicalSha256"],
            },
            "decision": decision,
            "crossArtifactFacts": {
                "canonical": copy.deepcopy(decision),
                "sheet": copy.deepcopy(decision),
                "sites": copy.deepcopy(decision),
            },
            "marketAnchors": {
                "latest": {"price": 100.0, "asOf": "2026-07-10"},
                "valuation": {"price": 100.0, "recalculatedAt": "2026-07-10"},
                "expectedReturn": {"price": 100.0, "recalculatedAt": "2026-07-10"},
                "technicalDecision": {"price": 100.0, "recalculatedAt": "2026-07-10"},
            },
            "sheet": {
                "ticker": ticker,
                "runId": run_id,
                "url": sheet_url,
                "spreadsheetId": "TEST_SHEET",
                "verifiedAt": sheet_verified_at,
                "nativeGoogleSheet": True,
                "canonicalResearchSha256": canonical_hash,
                "sourceCount": len(canonical_packet["sources"]),
                "tabs": REQUIRED_TABS.copy(),
                "checks": copy.deepcopy(audit["checks"]),
                "formulaErrors": [],
                "formulaCells": list(expected_sheet_formula_cells(audit).values()),
                "sentinels": expected_sheet_sentinels(canonical_packet),
            },
            "sites": {
                "baseUrl": "https://stock-research-brief.example.site",
                "ticker": ticker,
                "route": "/research/AMD",
                "investmentRoute": "/research/AMD?view=investment",
                "private": True,
                "ownerOnly": True,
                "contextDefault": True,
                "investmentView": True,
                "rootRegistryVerified": True,
                "localValidationPassed": True,
                "deploymentStatus": "succeeded",
                "deployedSnapshotSha256": site_hash,
                "appliedBridgeIds": ["BRG-001", "BRG-002", "BRG-003"],
            },
            "presentation": {
                "sourceWorkbookSha256": hashlib.sha256(workbook.read_bytes()).hexdigest(),
                "workbookRenderedTabs": REQUIRED_TABS.copy(),
                "workbookPreviews": [
                    {
                        "tab": tab,
                        "fileName": f"{index:02d}-{re.sub(r'[^a-z0-9]+', '-', tab.lower()).strip('-')}.png",
                        "sha256": hashlib.sha256(f"{index}:{tab}".encode()).hexdigest(),
                    }
                    for index, tab in enumerate(REQUIRED_TABS, start=1)
                ],
                "siteViewports": {
                    "desktop": {"overflow": False, "hydrationErrors": 0, "navigationPass": True},
                    "mobile": {"overflow": False, "hydrationErrors": 0, "navigationPass": True},
                },
            },
            "gates": {name: {"status": "passed", "checkedAt": "2026-07-10T20:00:00Z", "details": "verified"} for name in GATE_NAMES},
        }
        path = root / "run.json"
        return path, manifest

    def errors(self, manifest_path: Path, manifest: dict[str, object]) -> list[str]:
        return validate_manifest(manifest, manifest_path, require_complete=True)

    def assert_rejected(self, mutate, expected: str) -> None:
        path, manifest = self.fixture()
        mutate(manifest, path)
        errors = self.errors(path, manifest)
        self.assertTrue(errors, "mutation unexpectedly passed")
        self.assertTrue(any(expected.lower() in error.lower() for error in errors), f"missing {expected!r} in {errors}")

    def mutate_artifact_json(self, manifest: dict[str, object], path: Path, label: str, mutate) -> None:
        reference = manifest["artifacts"][label]
        artifact_path = path.parent / reference["path"]
        value = json.loads(artifact_path.read_text(encoding="utf-8"))
        mutate(value)
        artifact_path.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")

    def rewrite_site_snapshot(
        self,
        manifest: dict[str, object],
        path: Path,
        snapshot: dict[str, object],
    ) -> None:
        reference = manifest["artifacts"]["siteSnapshot"]
        site_path = path.parent / reference["path"]
        write(site_path, json.dumps(snapshot, sort_keys=True))
        digest = hashlib.sha256(site_path.read_bytes()).hexdigest()
        reference["sha256"] = digest
        manifest["sites"]["deployedSnapshotSha256"] = digest

    def rewrite_driver_sheet_readback(
        self,
        manifest: dict[str, object],
        path: Path,
        readback: dict[str, object],
    ) -> None:
        reference = manifest["artifacts"]["driverSheetReadback"]
        readback_path = path.parent / reference["path"]
        write(readback_path, json.dumps(readback, sort_keys=True))
        reference["sha256"] = hashlib.sha256(readback_path.read_bytes()).hexdigest()

    def v2_business_drivers_payload(
        self,
        packet: dict[str, object],
        *,
        status: str,
    ) -> dict[str, object]:
        driver_id = "DRV-DEMAND"
        def disposition(module_id: str, lens: str, label: str) -> dict[str, object]:
            return {
                "moduleId": module_id,
                "lens": lens,
                "label": label,
                "status": "insufficient_disclosure",
                "rationale": "Public disclosure is insufficient for a separate modeled schedule.",
                "driverIds": [],
                "kpiIds": [],
                "sourceIds": ["SRC-001"],
            }

        payload: dict[str, object] = {
            "modelVersion": "business-drivers-v2",
            "modelAsOfDate": "2026-07-10",
            "decisionAsOfDate": "2026-07-10",
            "modelStatus": "Research-grade / source-labeled",
            "dataQuality": "partial",
            "headline": "Subscription demand determines the operating path.",
            "summary": "The model connects disclosed demand evidence to a reconciled forecast.",
            "evidenceBoundary": "Reported revenue is the control; future demand is an explicit assumption.",
            "googleSheetUrl": "https://docs.google.com/spreadsheets/d/DRIVER_SHEET/edit",
            "archetype": {
                "primary": "subscription_saas",
                "secondary": [],
                "rationale": "Recurring subscription demand is the primary mechanism.",
            },
            "forecastPeriods": ["Q4-2026E", "FY2027E"],
            "decisionIntegration": {
                "status": status,
                "explanation": "The driver handoff is explicit.",
                "nextAction": "Refresh after the next reported period.",
                "informs": ["thesis", "monitoring"],
                "doesNotChange": (
                    ["valuation", "recommendation", "technical_setup"]
                    if status == "supplemental_not_incorporated"
                    else ["recommendation", "technical_setup"]
                ),
                "inputBindings": [],
            },
            "modules": [
                {
                    "moduleId": "MOD-DEMAND",
                    "lens": "demand",
                    "label": "Subscription demand",
                    "status": "modeled",
                    "rationale": "Demand is the primary disclosed operating mechanism.",
                    "driverIds": [driver_id],
                    "kpiIds": ["KPI-GROWTH"],
                    "sourceIds": ["SRC-001"],
                },
                disposition("MOD-CAPACITY", "capacity", "Selling capacity"),
                disposition("MOD-PRODUCT", "product", "Product monetization"),
                disposition("MOD-MARGIN", "deployment_margin", "Cost to serve"),
                disposition("MOD-UNIT", "unit_economics", "Unit economics"),
            ],
            "drivers": [{
                "driverId": driver_id,
                "moduleId": "MOD-DEMAND",
                "label": "Subscription demand",
                "mechanism": "Subscription demand compounds the installed base.",
                "evidenceClass": "assumption",
                "baseAssumption": "Demand supports the frozen forward revenue path.",
                "sensitivity": "A slower demand path reduces revenue proportionally.",
                "investmentImplication": "Reported growth tests the top-line thesis.",
                "sourceIds": ["SRC-001"],
                "contextClaimIds": ["CLM-001"],
                "decisionBridgeIds": ["BRG-001", "BRG-002", "BRG-003"],
            }],
            "kpis": [{
                "metricId": "KPI-GROWTH",
                "moduleId": "MOD-DEMAND",
                "label": "Revenue growth",
                "period": "FY2027E",
                "value": 0.10,
                "unit": "ratio",
                "evidenceClass": "assumption",
                "formula": "forward revenue / prior revenue - 1",
                "interpretation": "The primary demand sensitivity.",
                "sourceIds": ["SRC-001"],
            }],
            "forecastSeries": [
                {"metricId": "MET-REVENUE", "label": "Total revenue", "unit": "reporting_currency_millions", "values": [500.0, 2200.0], "evidenceClass": "scenario", "sourceIds": ["SRC-001"], "aggregationRole": "primary", "decisionRole": "top_line"},
                {"metricId": "MET-SUBSCRIPTION", "label": "Subscription revenue", "unit": "reporting_currency_millions", "values": [500.0, 2200.0], "evidenceClass": "assumption", "sourceIds": ["SRC-001"], "aggregationRole": "component", "reconciliationGroupId": "REC-REVENUE"},
                {"metricId": "MET-MARGIN", "label": "Operating margin", "unit": "ratio", "values": [0.14, 0.14], "evidenceClass": "scenario", "sourceIds": ["SRC-001"], "aggregationRole": "primary", "decisionRole": "profitability"},
            ],
            "reconciliations": [{
                "groupId": "REC-REVENUE",
                "parentMetricId": "MET-REVENUE",
                "componentMetricIds": ["MET-SUBSCRIPTION"],
                "relationship": "sum_to_parent",
                "tolerance": 1e-9,
            }],
            "scenarios": [
                {"id": "bear", "probability": 0.25, "outputs": [{"metricId": "MET-REVENUE", "period": "FY2027E", "value": 1800.0}], "interpretation": "Demand slows."},
                {"id": "base", "probability": 0.50, "outputs": [{"metricId": "MET-REVENUE", "period": "FY2027E", "value": 2200.0}], "interpretation": "Demand follows the frozen path."},
                {"id": "bull", "probability": 0.25, "outputs": [{"metricId": "MET-REVENUE", "period": "FY2027E", "value": 2600.0}], "interpretation": "Demand accelerates."},
            ],
            "sensitivities": [{"sensitivityId": "SENS-DEMAND", "label": "Demand growth", "change": "Five percentage points lower", "impact": "Revenue falls below the frozen path.", "driverIds": [driver_id], "sourceIds": ["SRC-001"]}],
            "monitoring": [{"itemId": "MON-DEMAND", "observable": "Reported revenue growth", "threshold": "Below 8%", "investmentImpact": "Revisit the demand assumption.", "driverIds": [driver_id], "sourceIds": ["SRC-001"]}],
            "holdout": {
                "disposition": "prospective_pending",
                "vintageId": "VINTAGE-2026-07-10",
                "cutoffDate": "2026-07-10",
                "frozenAt": "2026-07-10T00:00:00Z",
                "forecastArtifactSha256": "f" * 64,
                "validationClaim": "The frozen model awaits its first post-cutoff actual period.",
                "forecastSourceIds": ["SRC-001"],
                "actualSourceIds": [],
                "rows": [],
                "caveats": ["Actuals are not yet available."],
            },
            "integratedTakeaways": [{
                "takeawayId": "TAKE-DEMAND",
                "headline": "Demand is the cleanest operating test.",
                "finding": "Demand is the explicit operating sensitivity.",
                "investmentImplication": "Monitor growth before changing the recommendation.",
                "evidenceClass": "derived",
                "driverIds": [driver_id],
                "contextClaimIds": ["CLM-001"],
                "decisionBridgeIds": ["BRG-001", "BRG-002", "BRG-003"],
                "sourceIds": ["SRC-001"],
            }],
            "investmentHandoff": {
                "headlineMetrics": [{"metricId": "MET-REVENUE", "label": "Base revenue", "value": 2200.0, "unit": "reporting_currency_millions", "period": "FY2027E", "interpretation": "The declared operating output."}],
                "boundary": {
                    "headline": "The operating handoff is explicit.",
                    "detail": "Only frozen inputs may enter valuation.",
                    "investmentImplication": "Monitor demand before changing the recommendation.",
                    "sourceIds": ["SRC-001"],
                    "driverIds": [driver_id],
                    "contextClaimIds": ["CLM-001"],
                    "decisionBridgeIds": ["BRG-001", "BRG-002", "BRG-003"],
                },
            },
            "checks": [{"check": "Revenue reconciliation", "status": "OK", "detail": "The component equals total revenue."}],
        }
        if status == "reconciled_input":
            payload["decisionIntegration"]["inputBindings"] = [
                {"role": "top_line", "driverMetricId": "MET-REVENUE", "driverPeriod": "FY2027E", "driverValue": 2200.0, "valuationPath": "/valuationModel/scenarioPolicy/inputs/anchors/forwardRevenue/value", "valuationValue": 2200.0, "unit": "reporting_currency_millions"},
                {"role": "profitability", "driverMetricId": "MET-MARGIN", "driverPeriod": "FY2027E", "driverValue": 0.14, "valuationPath": "/valuationModel/scenarioPolicy/inputs/anchors/forwardOperatingMargin/value", "valuationValue": 0.14, "unit": "ratio"},
            ]
        return normalize_business_drivers(
            payload,
            sources=packet["sources"],
            context_claims=packet["contextClaims"],
            context_bridges=packet["contextBridges"],
            valuation_model=packet["valuationModel"],
            decision=packet["decision"],
            research_date=packet["researchDate"],
        )
    def attach_business_drivers(
        self,
        manifest: dict[str, object],
        path: Path,
        *,
        model_version: str,
        status: str,
        sites_integration: object | None = None,
    ) -> dict[str, object]:
        canonical_ref = manifest["artifacts"]["canonicalPacket"]
        canonical_path = path.parent / canonical_ref["path"]
        packet = json.loads(canonical_path.read_text(encoding="utf-8"))
        if model_version == "business-drivers-v2":
            payload = self.v2_business_drivers_payload(packet, status=status)
        else:
            payload = {
                "modelVersion": model_version,
                "modelSha256": hashlib.sha256(f"{model_version}:{status}".encode()).hexdigest(),
                "decisionIntegration": {
                    "status": status,
                    "explanation": "Frozen driver inputs are explicitly classified.",
                },
                "drivers": [],
            }
        model_sha = payload["modelSha256"]
        packet["businessDrivers"] = copy.deepcopy(payload)
        canonical_hash = write_bytes(canonical_path, canonical_json_bytes(packet))
        canonical_ref["sha256"] = canonical_hash

        audit_ref = manifest["artifacts"]["workbookAudit"]
        audit_path = path.parent / audit_ref["path"]
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        audit["canonicalResearchSha256"] = canonical_hash
        write(audit_path, json.dumps(audit, sort_keys=True))
        audit_ref["sha256"] = hashlib.sha256(audit_path.read_bytes()).hexdigest()
        manifest["sheet"]["canonicalResearchSha256"] = canonical_hash

        site_ref = manifest["artifacts"]["siteSnapshot"]
        site_path = path.parent / site_ref["path"]
        snapshot = json.loads(site_path.read_text(encoding="utf-8"))
        snapshot["businessDrivers"] = copy.deepcopy(payload)
        snapshot["audit"]["canonicalResearchSha256"] = canonical_hash
        if model_version == "business-drivers-v2":
            driver_url = payload["googleSheetUrl"]
            captured_at = "2026-07-10T19:03:00Z"
            source_workbook_sha = manifest["artifacts"]["workbook"]["sha256"]
            driver_readback_path = path.parent / "AMD_Driver_Model.sheet-readback.json"
            driver_readback = {
                "ticker": "AMD",
                "runId": manifest["runId"],
                "nativeGoogleSheet": True,
                "spreadsheetId": "DRIVER_SHEET",
                "spreadsheetUrl": driver_url,
                "capturedAt": captured_at,
                "modelSha256": model_sha,
                "sourceWorkbookSha256": source_workbook_sha,
            }
            write(driver_readback_path, json.dumps(driver_readback, sort_keys=True))
            manifest["artifacts"]["driverSheetReadback"] = artifact_ref(
                driver_readback_path,
                "AMD",
            )
            snapshot.setdefault("links", {})["driverModel"] = driver_url
            snapshot["audit"]["driverSheet"] = {
                "spreadsheetId": "DRIVER_SHEET",
                "url": driver_url,
                "verifiedAt": captured_at,
                "modelSha256": model_sha,
                "sourceWorkbookSha256": source_workbook_sha,
            }
        self.rewrite_site_snapshot(manifest, path, snapshot)

        manifest["sites"].update(
            {
                "driversRoute": "/research/AMD?view=drivers",
                "driversView": True,
                "driversModelVersion": model_version,
                "driversModelSha256": model_sha,
                "driversDecisionIntegration": (
                    sites_integration if sites_integration is not None else status
                ),
            }
        )
        if model_version == "business-drivers-v2":
            manifest["sites"].update(
                {
                    "driversSpreadsheetId": "DRIVER_SHEET",
                    "driversSheetUrl": payload["googleSheetUrl"],
                    "driversSheetVerifiedAt": "2026-07-10T19:03:00Z",
                    "driversSourceWorkbookSha256": manifest["artifacts"]["workbook"]["sha256"],
                }
            )
        return payload

    def set_revision_lineage(
        self,
        manifest: dict[str, object],
        *,
        release_kind: str,
        difference_count: int,
    ) -> None:
        parent_canonical_hash = "d" * 64
        prior_artifacts = {
            label: {
                "path": f"parent-run/{label}.artifact",
                "sha256": parent_canonical_hash if label == "canonicalPacket" else hashlib.sha256(label.encode()).hexdigest(),
                "ticker": "AMD",
            }
            for label in (
                "contextPacket",
                "contextMemo",
                "canonicalPacket",
                "workbook",
                "workbookAudit",
                "writeback",
                "siteSnapshot",
            )
        }
        manifest["releaseKind"] = release_kind
        manifest["lineage"] = {
            "parentRunId": "AMD-20260709-parent01",
            "parentSheetSpreadsheetId": "PARENT_SHEET",
            "parentCanonicalSha256": parent_canonical_hash,
            "priorArtifacts": prior_artifacts,
            "numericDiff": {
                "comparedLeafCount": 100,
                "differenceCount": difference_count,
                "sha256": "e" * 64,
            },
        }

    def test_valid_complete_fixture(self) -> None:
        path, manifest = self.fixture()
        self.assertEqual([], self.errors(path, manifest))

    def test_public_v2_run_contract_rejects_sparse_legacy_packet(self) -> None:
        path, manifest = self.fixture()
        manifest["releaseContractVersion"] = "public-stock-research-v2"
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("require canonical packetVersion 1.9" in error for error in errors),
            errors,
        )

    def test_packet_1_9_site_driver_presence_follows_canonical_packet(self) -> None:
        def upgrade(
            manifest: dict[str, object],
            path: Path,
            *,
            canonical_driver: bool,
            site_driver: bool,
        ) -> None:
            canonical_ref = manifest["artifacts"]["canonicalPacket"]
            canonical_path = path.parent / canonical_ref["path"]
            packet = json.loads(canonical_path.read_text(encoding="utf-8"))
            packet["packetVersion"] = "1.9"
            packet["analysisCoverage"] = self.coverage_fixture()
            packet["executiveSummary"] = {"headline": "Canonical summary"}
            if canonical_driver:
                packet["businessDrivers"] = {
                    "modelVersion": "business-drivers-v2",
                    "modelSha256": "a" * 64,
                    "decisionIntegration": {
                        "status": "supplemental_not_incorporated"
                    },
                }
            canonical_hash = write_bytes(canonical_path, canonical_json_bytes(packet))
            canonical_ref["sha256"] = canonical_hash
            canonical_ref["packetVersion"] = "1.9"

            workbook_audit_ref = manifest["artifacts"]["workbookAudit"]
            workbook_audit_path = path.parent / workbook_audit_ref["path"]
            workbook_audit = json.loads(
                workbook_audit_path.read_text(encoding="utf-8")
            )
            workbook_audit["canonicalResearchSha256"] = canonical_hash
            write(workbook_audit_path, json.dumps(workbook_audit, sort_keys=True))
            workbook_audit_ref["sha256"] = hashlib.sha256(
                workbook_audit_path.read_bytes()
            ).hexdigest()
            manifest["sheet"]["canonicalResearchSha256"] = canonical_hash

            snapshot_ref = manifest["artifacts"]["siteSnapshot"]
            snapshot_path = path.parent / snapshot_ref["path"]
            snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
            snapshot["analysisCoverage"] = copy.deepcopy(packet["analysisCoverage"])
            snapshot["executiveSummary"] = copy.deepcopy(packet["executiveSummary"])
            snapshot["audit"]["canonicalResearchSha256"] = canonical_hash
            if site_driver:
                snapshot["businessDrivers"] = {
                    "modelVersion": "business-drivers-v2",
                    "modelSha256": "b" * 64,
                }
            self.rewrite_site_snapshot(manifest, path, snapshot)

            sites = manifest["sites"]
            sites.pop("contextDefault", None)
            sites.update(
                {
                    "summaryDefault": True,
                    "summaryView": True,
                    "contextView": True,
                    "gtmView": True,
                    "leadershipView": True,
                    "summaryRoute": "/research/AMD",
                    "contextRoute": "/research/AMD?view=context",
                    "gtmRoute": "/research/AMD?view=gtm",
                    "leadershipRoute": "/research/AMD?view=leadership",
                }
            )
            if site_driver:
                sites.update(
                    {
                        "driversRoute": "/research/AMD?view=drivers",
                        "driversView": True,
                        "driversModelVersion": "business-drivers-v2",
                        "driversModelSha256": "b" * 64,
                        "driversDecisionIntegration":
                            "supplemental_not_incorporated",
                    }
                )

        for canonical_driver, site_driver in ((True, False), (False, True)):
            with self.subTest(
                canonical_driver=canonical_driver, site_driver=site_driver
            ):
                path, manifest = self.fixture()
                upgrade(
                    manifest,
                    path,
                    canonical_driver=canonical_driver,
                    site_driver=site_driver,
                )
                with mock.patch(
                    "research_run.validate_canonical_packet", return_value=[]
                ):
                    errors = self.errors(path, manifest)
                self.assertTrue(
                    any(
                        "Sites Business Drivers presence differs" in error
                        for error in errors
                    ),
                    errors,
                )

    def test_site_snapshot_is_not_required_until_site_validated(self) -> None:
        path, manifest = self.fixture()
        manifest["status"] = "local_built"
        manifest["artifacts"].pop("siteSnapshot")
        self.assertEqual([], validate_manifest(manifest, path, require_complete=False))

        manifest["status"] = "site_validated"
        errors = validate_manifest(manifest, path, require_complete=False)
        self.assertTrue(
            any("missing required artifact: siteSnapshot" in error for error in errors),
            errors,
        )

    def test_final_site_snapshot_rejects_stale_sheet_link_and_preverification_build(self) -> None:
        path, manifest = self.fixture()
        site_path = path.parent / manifest["artifacts"]["siteSnapshot"]["path"]
        snapshot = json.loads(site_path.read_text(encoding="utf-8"))
        snapshot["links"]["googleSheet"] = "https://docs.google.com/spreadsheets/d/STALE_SHEET/edit"
        snapshot["audit"]["generatedAt"] = "2026-07-10T18:59:59Z"
        self.rewrite_site_snapshot(manifest, path, snapshot)
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("stale spreadsheetid" in error.lower() for error in errors),
            errors,
        )
        self.assertTrue(
            any("generated before the sheet was verified" in error.lower() for error in errors),
            errors,
        )

    def test_sheet_url_must_encode_the_declared_spreadsheet_id(self) -> None:
        self.assert_rejected(
            lambda manifest, _: manifest["sheet"].__setitem__(
                "url", "https://docs.google.com/spreadsheets/d/OTHER_SHEET/edit"
            ),
            "Sheet URL spreadsheetId differs",
        )

    def test_historical_manifest_without_release_metadata_remains_valid(self) -> None:
        path, manifest = self.fixture()
        manifest.pop("releaseKind")
        manifest.pop("lineage")
        manifest["sheet"].pop("verifiedAt")
        site_path = path.parent / manifest["artifacts"]["siteSnapshot"]["path"]
        snapshot = json.loads(site_path.read_text(encoding="utf-8"))
        snapshot["audit"] = {"generatedAt": "2026-07-10T19:05:00Z"}
        self.rewrite_site_snapshot(manifest, path, snapshot)
        self.assertEqual([], self.errors(path, manifest))

        # Legacy runs sometimes pointed at the mutable live report path. Preserve
        # the completed manifest and its recorded deployment hash when that live
        # file later changes; modern release-aware runs are strict instead.
        site_path.write_text(json.dumps({"ticker": "AMD", "view": "newer-run"}), encoding="utf-8")
        self.assertEqual([], self.errors(path, manifest))

    def test_editorial_and_analytical_revision_lineage_contract(self) -> None:
        path, manifest = self.fixture()
        self.set_revision_lineage(
            manifest,
            release_kind="editorial_revision",
            difference_count=0,
        )
        self.assertEqual([], self.errors(path, manifest))

        path, manifest = self.fixture()
        self.set_revision_lineage(
            manifest,
            release_kind="analytical_revision",
            difference_count=7,
        )
        self.assertEqual([], self.errors(path, manifest))

    def test_revision_lineage_mutations_are_rejected(self) -> None:
        cases = [
            (
                lambda manifest: manifest["lineage"]["numericDiff"].__setitem__("differenceCount", 1),
                "zero numeric-leaf differences",
            ),
            (
                lambda manifest: manifest["lineage"].__setitem__("parentRunId", manifest["runId"]),
                "revision runId must differ",
            ),
            (
                lambda manifest: manifest["lineage"].__setitem__(
                    "parentSheetSpreadsheetId", manifest["sheet"]["spreadsheetId"]
                ),
                "new Google Sheet spreadsheetId",
            ),
            (
                lambda manifest: manifest["lineage"]["priorArtifacts"]["workbook"].__setitem__(
                    "path", manifest["artifacts"]["workbook"]["path"]
                ),
                "artifact workbook must use a new path",
            ),
        ]
        for mutate, expected in cases:
            path, manifest = self.fixture()
            self.set_revision_lineage(
                manifest,
                release_kind="editorial_revision",
                difference_count=0,
            )
            mutate(manifest)
            with self.subTest(expected=expected):
                errors = self.errors(path, manifest)
                self.assertTrue(
                    any(expected.lower() in error.lower() for error in errors),
                    errors,
                )

    def test_business_drivers_v1_and_v2_object_status_integrations_are_valid(self) -> None:
        cases = [
            ("business-drivers-v1", "supplemental_not_incorporated", "string"),
            ("business-drivers-v1", "reconciled_input", "object"),
            ("business-drivers-v2", "reconciled_input", "object"),
        ]
        for version, status, representation in cases:
            path, manifest = self.fixture()
            integration: object = status if representation == "string" else {"status": status}
            self.attach_business_drivers(
                manifest,
                path,
                model_version=version,
                status=status,
                sites_integration=integration,
            )
            with self.subTest(version=version, status=status, representation=representation):
                self.assertEqual([], self.errors(path, manifest))

    def test_v2_requires_hashed_driver_sheet_readback(self) -> None:
        path, manifest = self.fixture()
        self.attach_business_drivers(
            manifest,
            path,
            model_version="business-drivers-v2",
            status="reconciled_input",
        )
        manifest["artifacts"].pop("driverSheetReadback")
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("missing required artifact: driverSheetReadback" in error for error in errors),
            errors,
        )

    def test_v2_driver_sheet_readback_rejects_stale_identity_and_hash(self) -> None:
        cases = [
            (
                lambda readback: readback.update(
                    {
                        "spreadsheetId": "STALE_DRIVER_SHEET",
                        "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/STALE_DRIVER_SHEET/edit",
                    }
                ),
                "readback URL differs from canonical",
            ),
            (
                lambda readback: readback.__setitem__("modelSha256", "a" * 64),
                "readback model hash differs",
            ),
            (
                lambda readback: readback.__setitem__("sourceWorkbookSha256", "BAD"),
                "sourceWorkbookSha256 must be 64 lowercase",
            ),
        ]
        for mutate, expected in cases:
            path, manifest = self.fixture()
            self.attach_business_drivers(
                manifest,
                path,
                model_version="business-drivers-v2",
                status="reconciled_input",
            )
            reference = manifest["artifacts"]["driverSheetReadback"]
            readback_path = path.parent / reference["path"]
            readback = json.loads(readback_path.read_text(encoding="utf-8"))
            mutate(readback)
            self.rewrite_driver_sheet_readback(manifest, path, readback)
            with self.subTest(expected=expected):
                errors = self.errors(path, manifest)
                self.assertTrue(
                    any(expected.lower() in error.lower() for error in errors),
                    errors,
                )

    def test_v2_driver_sheet_readback_artifact_hash_is_enforced(self) -> None:
        path, manifest = self.fixture()
        self.attach_business_drivers(
            manifest,
            path,
            model_version="business-drivers-v2",
            status="reconciled_input",
        )
        reference = manifest["artifacts"]["driverSheetReadback"]
        readback_path = path.parent / reference["path"]
        readback_path.write_text("{}", encoding="utf-8")
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("driverSheetReadback.sha256 does not match" in error for error in errors),
            errors,
        )

    def test_v2_final_snapshot_rejects_stale_driver_link_and_binding(self) -> None:
        path, manifest = self.fixture()
        self.attach_business_drivers(
            manifest,
            path,
            model_version="business-drivers-v2",
            status="reconciled_input",
        )
        site_ref = manifest["artifacts"]["siteSnapshot"]
        site_path = path.parent / site_ref["path"]
        snapshot = json.loads(site_path.read_text(encoding="utf-8"))
        snapshot["links"]["driverModel"] = "https://docs.google.com/spreadsheets/d/STALE_DRIVER_SHEET/edit"
        snapshot["audit"]["driverSheet"]["modelSha256"] = "a" * 64
        self.rewrite_site_snapshot(manifest, path, snapshot)
        errors = self.errors(path, manifest)
        self.assertTrue(any("driverModel link differs" in error for error in errors), errors)
        self.assertTrue(any("Driver Sheet model hash differs" in error for error in errors), errors)

    def test_v2_final_snapshot_must_follow_driver_sheet_verification(self) -> None:
        path, manifest = self.fixture()
        self.attach_business_drivers(
            manifest,
            path,
            model_version="business-drivers-v2",
            status="reconciled_input",
        )
        readback_ref = manifest["artifacts"]["driverSheetReadback"]
        readback_path = path.parent / readback_ref["path"]
        readback = json.loads(readback_path.read_text(encoding="utf-8"))
        readback["capturedAt"] = "2026-07-10T19:06:00Z"
        self.rewrite_driver_sheet_readback(manifest, path, readback)
        site_ref = manifest["artifacts"]["siteSnapshot"]
        site_path = path.parent / site_ref["path"]
        snapshot = json.loads(site_path.read_text(encoding="utf-8"))
        snapshot["audit"]["driverSheet"]["verifiedAt"] = readback["capturedAt"]
        self.rewrite_site_snapshot(manifest, path, snapshot)
        manifest["sites"]["driversSheetVerifiedAt"] = readback["capturedAt"]
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("generated before the Driver Sheet was verified" in error for error in errors),
            errors,
        )

    def test_business_drivers_manifest_mutations_are_rejected(self) -> None:
        cases = [
            (
                lambda sites: sites.__setitem__("driversRoute", "/research/AMD?view=investment"),
                "Business Drivers route is incorrect",
            ),
            (
                lambda sites: sites.__setitem__("driversModelSha256", "ABC"),
                "64 lowercase hex characters",
            ),
            (
                lambda sites: sites.__setitem__("driversDecisionIntegration", "reconciled_input"),
                "decision integration differs from the canonical packet",
            ),
            (
                lambda sites: sites.pop("driversModelVersion"),
                "driversModelVersion is required",
            ),
        ]
        for mutate, expected in cases:
            path, manifest = self.fixture()
            self.attach_business_drivers(
                manifest,
                path,
                model_version="business-drivers-v1",
                status="supplemental_not_incorporated",
            )
            mutate(manifest["sites"])
            with self.subTest(expected=expected):
                errors = self.errors(path, manifest)
                self.assertTrue(
                    any(expected.lower() in error.lower() for error in errors),
                    errors,
                )

    def test_declared_business_drivers_require_canonical_embedded_payload(self) -> None:
        path, manifest = self.fixture()
        manifest["sites"].update(
            {
                "driversRoute": "/research/AMD?view=drivers",
                "driversView": True,
                "driversModelVersion": "business-drivers-v2",
                "driversModelSha256": "a" * 64,
                "driversDecisionIntegration": {"status": "reconciled_input"},
            }
        )
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("must be embedded in the canonical packet" in error.lower() for error in errors),
            errors,
        )

    def test_v12_decision_prose_mutations_are_rejected(self) -> None:
        cases = [
            (
                lambda m: m["decision"].__setitem__("vehicle", ""),
                "decision.vehicle must be a nonblank string",
            ),
            (
                lambda m: m["decision"].__setitem__(
                    "vehicle", "Buy now through common shares."
                ),
                "decision.vehicle is not recommendation-aware for watch",
            ),
            (
                lambda m: m["decision"].__setitem__(
                    "primaryDownside",
                    "Customer adoption could reduce revenue and owner returns.",
                ),
                "12–18 month horizon",
            ),
            (
                lambda m: m["decision"].__setitem__(
                    "primaryDownside",
                    "Over 12–18 months, a support level could erode valuation and owner returns.",
                ),
                "technical-analysis logic",
            ),
            (
                lambda m: m["decision"].__setitem__(
                    "falsifier",
                    "Two reported revenue misses would downgrade the recommendation to avoid.",
                ),
                "observable review window",
            ),
            (
                lambda m: m["decision"].__setitem__(
                    "falsifier",
                    "At the next quarterly review, two reported revenue misses would keep the recommendation at watch.",
                ),
                "recommendationClass watch changes",
            ),
        ]
        for mutate, expected in cases:
            path, manifest = self.fixture()
            mutate(manifest)
            with self.subTest(expected=expected):
                errors = self.errors(path, manifest)
                self.assertTrue(
                    any(expected.lower() in error.lower() for error in errors),
                    errors,
                )

    def test_v12_decision_prose_cannot_copy_context_bridge(self) -> None:
        path, manifest = self.fixture()
        manifest["decision"]["primaryDownside"] = manifest["bridgeDecisions"][0][
            "rationale"
        ]
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("mechanically copies context-bridge prose" in error.lower() for error in errors),
            errors,
        )

    def test_v11_entry_policy_mutations_are_rejected(self) -> None:
        cases = [
            (
                lambda m: m["decision"].__setitem__(
                    "valuationEntryCeiling",
                    m["decision"]["valuationEntryCeiling"] + 1.0,
                ),
                "valuationEntryCeiling does not recalculate",
            ),
            (
                lambda m: m["decision"].__setitem__(
                    "technicalBuyRange", [1.0, 2.0]
                ),
                "entryPolicy does not recalculate",
            ),
            (
                lambda m: m["decision"].__setitem__(
                    "actionableBuyRange", [1.0, 2.0]
                ),
                "actionableBuyRange does not recalculate",
            ),
            (
                lambda m: m["decision"]["entryPolicy"].__setitem__(
                    "bindingConstraint", "valuation"
                ),
                "entryPolicy does not recalculate",
            ),
        ]
        for mutate, expected in cases:
            path, manifest = self.fixture()
            mutate(manifest)
            with self.subTest(expected=expected):
                errors = self.errors(path, manifest)
                self.assertTrue(
                    any(expected.lower() in error.lower() for error in errors),
                    errors,
                )

    def test_sheet_entry_sentinel_mutation_is_rejected(self) -> None:
        path, manifest = self.fixture()
        manifest["sheet"]["sentinels"]["valuationEntryCeiling"] += 1.0
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("finance sentinels differ" in error.lower() for error in errors),
            errors,
        )

    def test_canonical_artifact_packet_version_before_1_3_is_rejected(self) -> None:
        path, manifest = self.fixture()
        manifest["artifacts"]["canonicalPacket"]["packetVersion"] = "1.2"
        errors = self.errors(path, manifest)
        self.assertTrue(
            any("packetversion must be 1.3 or newer" in error.lower() for error in errors),
            errors,
        )

    def test_v13_canonical_source_contract_mutations_are_rejected(self) -> None:
        cases = [
            (
                lambda m, p: self.mutate_artifact_json(
                    m,
                    p,
                    "canonicalPacket",
                    lambda packet: packet["technicalSetup"].__setitem__(
                        "instrumentId", "AMD-OTHER"
                    ),
                ),
                "technicalSetup.instrumentId differs from listedInstrument",
            ),
            (
                lambda m, p: self.mutate_artifact_json(
                    m,
                    p,
                    "canonicalPacket",
                    lambda packet: packet["financialHistory"]["sourceIds"].pop(
                        "Operating Income ($mm)"
                    ),
                ),
                "financialHistory.sourceIds must have exactly the same metric keys",
            ),
            (
                lambda m, p: self.mutate_artifact_json(
                    m,
                    p,
                    "canonicalPacket",
                    lambda packet: packet["priorSetupBacktest"].__setitem__(
                        "benchmarkReturn", 0.2
                    ),
                ),
                "priorSetupBacktest.benchmarkReturn does not recalculate",
            ),
        ]
        for mutate, expected in cases:
            with self.subTest(expected=expected):
                self.assert_rejected(mutate, expected)

    def test_narrow_research_modes_do_not_require_v3_release_fields(self) -> None:
        for mode in ("quick", "technical_only"):
            path, manifest = self.fixture()
            manifest["mode"] = mode
            manifest["status"] = "research"
            manifest["dataQuality"] = "partial"
            manifest.pop("skillRevisionSha256")
            with self.subTest(mode=mode):
                self.assertEqual([], validate_manifest(manifest, path, require_complete=False))

    def test_mutations_are_rejected(self) -> None:
        cases = [
            (lambda m, _: m["artifacts"].__setitem__("contextPacket", None), "missing required artifact: contextPacket"),
            (lambda m, _: m["sheet"].__setitem__("url", ""), "Sheet URL is blank"),
            (lambda m, p: self.mutate_artifact_json(m, p, "workbookAudit", lambda a: a["checks"][0].__setitem__("status", "FAIL")), "status is not OK"),
            (lambda m, p: self.mutate_artifact_json(m, p, "workbookAudit", lambda a: a.__setitem__("formulaErrors", ["#REF!"])), "formula failures"),
            (lambda m, _: m["marketAnchors"]["valuation"].__setitem__("price", 90.0), "diverges from latest"),
            (lambda m, _: m["dates"].__setitem__("analysisDate", "2026-07-14"), "more than one trading day stale"),
            (lambda m, _: m["claims"][0].__setitem__("sourceIds", ["SRC-MISSING"]), "unresolved source"),
            (lambda m, _: m["sources"]["items"][0].__setitem__("publishedAt", "2026-07-11"), "post-as-of"),
            (lambda m, _: m["bridgeDecisions"][0].__setitem__("target", "support_level"), "forbidden technical"),
            (
                lambda m, _: m["modelChanges"].append(
                    {"changeId": "CHG-X", "bridgeId": "BRG-MISSING", "target": "revenue_growth", "beforeValue": 0.1, "afterValue": 0.2, "scenarioRecalculated": True}
                ),
                "unsupported model change",
            ),
            (lambda m, _: m["sheet"].__setitem__("ticker", "NVO"), "wrong-ticker"),
            (lambda m, _: m["sites"].__setitem__("deployedSnapshotSha256", "b" * 64), "deployed snapshot hash"),
        ]
        for mutate, expected in cases:
            with self.subTest(expected=expected):
                self.assert_rejected(mutate, expected)

    def test_v3_workbook_sheet_presentation_and_revision_mutations_fail(self) -> None:
        cases = [
            (
                lambda m, p: self.mutate_artifact_json(
                    m, p, "workbookAudit", lambda audit: audit.__setitem__("formulaCount", 0)
                ),
                "formulaCount must be greater than zero",
            ),
            (
                lambda m, p: self.mutate_artifact_json(
                    m,
                    p,
                    "workbookAudit",
                    lambda audit: audit["checks"][0].__setitem__("semanticKey", "renamed_check"),
                ),
                "semantic key differs",
            ),
            (
                lambda m, p: self.mutate_artifact_json(
                    m, p, "workbookAudit", lambda audit: audit["checks"].pop()
                ),
                "exactly CHK-001 through CHK-006",
            ),
            (
                lambda m, _: m["sheet"]["formulaCells"][0].__setitem__("formula", "123.45"),
                "literal or lacks a formula",
            ),
            (
                lambda m, _: m["sheet"].__setitem__("formulaCells", []),
                "cover every audited formula cell",
            ),
            (
                lambda m, _: m["sheet"]["sentinels"].__setitem__("expectedTarget", -1.0),
                "finance sentinels differ",
            ),
            (
                lambda m, p: self.mutate_artifact_json(
                    m, p, "workbookAudit", lambda audit: audit.__setitem__("workbookSha256", "d" * 64)
                ),
                "audit hash does not match workbook artifact",
            ),
            (
                lambda m, p: self.mutate_artifact_json(
                    m,
                    p,
                    "workbookAudit",
                    lambda audit: audit.__setitem__("canonicalResearchSha256", "d" * 64),
                ),
                "audit canonical hash does not match canonical artifact",
            ),
            (
                lambda m, _: m["artifacts"]["workbookAudit"].__setitem__("sha256", "d" * 64),
                "workbookAudit.sha256 does not match file",
            ),
            (
                lambda m, _: m["presentation"].__setitem__("sourceWorkbookSha256", "d" * 64),
                "sourceWorkbookSha256 differs",
            ),
            (
                lambda m, _: m["presentation"]["workbookPreviews"].pop(),
                "exactly 14 workbook preview hashes",
            ),
            (
                lambda m, _: m["presentation"]["workbookPreviews"][0].__setitem__("sha256", ""),
                "sha256 is invalid",
            ),
            (
                lambda m, _: m.pop("skillRevisionSha256"),
                "skillRevisionSha256",
            ),
            (
                lambda m, _: m.__setitem__("skillRevisionSha256", "D" * 64),
                "skillRevisionSha256",
            ),
        ]
        for mutate, expected in cases:
            with self.subTest(expected=expected):
                self.assert_rejected(mutate, expected)

    def test_applied_numeric_bridges_are_rejected_before_double_counting(self) -> None:
        def mutate(manifest: dict[str, object], _: Path) -> None:
            for number in (2, 3):
                bridge_id = f"BRG-00{number}"
                manifest["bridgeDecisions"].append(
                    {
                        "bridgeId": bridge_id,
                        "claimId": "CLM-001",
                        "status": "applied",
                        "destination": "model",
                        "target": "revenue_growth",
                        "changeType": "numeric",
                        "sourceIds": ["SRC-001"],
                        "primarySourceIds": ["SRC-001"],
                        "independentValidation": "passed",
                        "counterEvidence": "Execution uncertainty.",
                        "falsifier": "Growth misses.",
                        "doubleCountGroup": "SAME-EFFECT",
                        "rationale": "Candidate model change.",
                        "beforeValue": 0.10,
                        "afterValue": 0.12 + number / 1000,
                        "scenarioRecalculated": True,
                    }
                )
                manifest["modelChanges"].append(
                    {
                        "changeId": f"CHG-00{number}",
                        "bridgeId": bridge_id,
                        "target": "revenue_growth",
                        "beforeValue": 0.10,
                        "afterValue": 0.12 + number / 1000,
                        "scenarioRecalculated": True,
                    }
                )

        self.assert_rejected(mutate, "forbidden in automated full mode")

    def test_duplicate_applied_stability_key_is_rejected(self) -> None:
        def mutate(manifest: dict[str, object], _: Path) -> None:
            duplicate = copy.deepcopy(manifest["bridgeDecisions"][0])
            duplicate["bridgeId"] = "BRG-DUPLICATE"
            manifest["bridgeDecisions"].append(duplicate)

        self.assert_rejected(mutate, "stabilityKey memo:thesis:memo_only is duplicated")

    def test_required_memo_bridge_coverage_is_rejected(self) -> None:
        def mutate(manifest: dict[str, object], _: Path) -> None:
            manifest["bridgeDecisions"] = [
                row for row in manifest["bridgeDecisions"] if row["target"] != "risk"
            ]

        self.assert_rejected(mutate, "cover thesis, risk, and invalidation")

    def test_way_to_be_wrong_alias_recalculates_as_invalidation(self) -> None:
        path, manifest = self.fixture()
        invalidation = next(
            row for row in manifest["bridgeDecisions"] if row["target"] == "invalidation"
        )
        invalidation["target"] = "way_to_be_wrong"
        self.assertEqual([], self.errors(path, manifest))

    def test_context_decision_and_technical_payloads_are_rejected(self) -> None:
        cases = [
            (
                lambda manifest: manifest["claims"][0].__setitem__(
                    "claim", "The current price is attractive."
                ),
                "forbidden Context decision/technical",
            ),
            (
                lambda manifest: manifest["bridgeDecisions"][0].__setitem__(
                    "rationale", "Use the support level as the buy range."
                ),
                "forbidden Context decision/technical",
            ),
            (
                lambda manifest: manifest["bridgeDecisions"][0].__setitem__(
                    "technicalPosture", "wait_for_retest"
                ),
                "forbidden Context decision/technical",
            ),
        ]
        for mutate, expected in cases:
            with self.subTest(expected=expected):
                self.assert_rejected(lambda manifest, _: mutate(manifest), expected)

    def test_privacy_leak_in_published_snapshot_is_rejected(self) -> None:
        def mutate(manifest: dict[str, object], path: Path) -> None:
            site = path.parent / manifest["artifacts"]["siteSnapshot"]["path"]
            write(site, json.dumps({"ticker": "AMD", "note": "file:///Users/example/private/research.json"}))
            new_hash = hashlib.sha256(site.read_bytes()).hexdigest()
            manifest["artifacts"]["siteSnapshot"]["sha256"] = new_hash
            manifest["sites"]["deployedSnapshotSha256"] = new_hash

        self.assert_rejected(mutate, "local path")

    def test_manifest_and_canonical_data_quality_must_match(self) -> None:
        def mutate(manifest: dict[str, object], path: Path) -> None:
            reference = manifest["artifacts"]["canonicalPacket"]
            canonical_path = path.parent / reference["path"]
            packet = json.loads(canonical_path.read_text(encoding="utf-8"))
            packet["dataQuality"] = "partial"
            write(canonical_path, json.dumps(packet))
            reference["sha256"] = hashlib.sha256(canonical_path.read_bytes()).hexdigest()

        self.assert_rejected(mutate, "manifest.dataQuality differs from canonicalPacket.dataQuality")

    def test_research_only_decision_market_and_sheet_contracts_withhold_outputs(self) -> None:
        decision = {
            "investmentDecisionStatus": "not_issued",
            "instrumentId": "AMD-XNAS-COMMON",
            "evidenceConfidence": "medium",
            "technicalPosture": "wait_for_retest",
            "currentPrice": 100.0,
            "technicalBuyRange": [92.0, 96.0],
            "valuationStatusExplanation": "No installed valuation policy is eligible.",
            "valuationUnlockCondition": "Wait for a supported positive operating-income basis.",
            "falsifier": "Reported demand and margins fail to improve at the next review.",
            "technicalMonitoringCaveat": "These levels are monitoring-only and are not an actionable entry.",
            "sourceIds": ["SRC-001"],
            "claimIds": ["CLM-001"],
            "bridgeIds": ["BRG-001"],
        }
        manifest = {
            "publication": {"mode": "research_only"},
            "dates": {
                "analysisDate": "2026-07-10",
                "marketDataAsOf": "2026-07-10",
            },
            "decision": copy.deepcopy(decision),
            "marketAnchors": {
                "latest": {"price": 100.0, "asOf": "2026-07-10"},
                "technicalDecision": {
                    "price": 100.0,
                    "recalculatedAt": "2026-07-10",
                },
            },
        }
        errors: list[str] = []
        validate_decision(
            manifest,
            {"SRC-001": {}},
            {"CLM-001": {}},
            {"BRG-001": {}},
            errors,
        )
        validate_market_anchors(manifest, errors)
        self.assertEqual([], errors)

        canonical = {
            "publication": {"mode": "research_only"},
            "valuationModel": {
                "status": "valuation_ineligible",
                "currentPrice": 100.0,
                "eligibility": {
                    "status": "ineligible",
                    "reasonCode": "no_supported_valuation_policy",
                },
            },
            "decision": decision,
            "technicalSetup": {
                "nearestSupport": 94.0,
                "nearestResistance": 108.0,
            },
        }
        sentinels = expected_sheet_sentinels(
            canonical,
            valuation_eligibility_sha256="e" * 64,
        )
        self.assertEqual("research_only", sentinels["publicationMode"])
        self.assertEqual("not_issued", sentinels["investmentDecisionStatus"])
        self.assertEqual("e" * 64, sentinels["valuationEligibilitySha256"])
        for field in (
            "recommendation",
            "bearTarget",
            "baseTarget",
            "bullTarget",
            "expectedReturn",
            "twoXRequiredPrice",
            "twoXVerdict",
            "dilutionPct",
            "valuationEntryCeiling",
            "actionableBuyRange",
            "entryBindingConstraint",
            "buyRange",
        ):
            self.assertIsNone(sentinels[field], field)

        manifest["decision"]["recommendationClass"] = "watch"
        leakage_errors: list[str] = []
        validate_decision(
            manifest,
            {"SRC-001": {}},
            {"CLM-001": {}},
            {"BRG-001": {}},
            leakage_errors,
        )
        self.assertTrue(any("forbidden investment outputs" in error for error in leakage_errors))

    def test_research_only_eligibility_binding_is_exact_semantic_equality(self) -> None:
        eligibility = {
            "schemaVersion": "valuation-eligibility-v1",
            "status": "ineligible",
            "reasonCode": "no_supported_valuation_policy",
        }
        canonical = {"valuationModel": {"eligibility": copy.deepcopy(eligibility)}}
        errors: list[str] = []
        validate_valuation_eligibility_binding(
            canonical=canonical,
            eligibility=copy.deepcopy(eligibility),
            errors=errors,
        )
        self.assertEqual([], errors)

        changed = copy.deepcopy(eligibility)
        changed["reasonCode"] = "different"
        validate_valuation_eligibility_binding(
            canonical=canonical,
            eligibility=changed,
            errors=errors,
        )
        self.assertTrue(any("differs from the bound" in error for error in errors))

    def test_research_only_workbook_audit_requires_withholding_profile(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="research-only-audit-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        workbook = root / "AMD.xlsx"
        canonical = root / "AMD.canonical.json"
        workbook.write_bytes(b"synthetic workbook")
        canonical.write_text(json.dumps({"ticker": "AMD"}), encoding="utf-8")
        formulas = workbook_required_formula_contract(research_only=True)
        required_cells = {
            f"{sheet}!{cell}": {
                "formula": formula,
                "cachedValue": None,
                "styleIndex": 0,
            }
            for (sheet, cell), formula in formulas.items()
        }
        checks = [
            {
                "id": contract["id"],
                "semanticKey": contract["semanticKey"],
                "status": "OK",
                "statusCell": f"Checks!C{contract['row']}",
                "formulaEvidence": contract["evidence"],
                "actual": contract["expected"],
                "expected": contract["expected"],
                "tolerance": WORKBOOK_CHECK_TOLERANCE,
                "actualCell": f"Checks!E{contract['row']}",
            }
            for contract in WORKBOOK_RESEARCH_ONLY_CHECK_ROWS
        ]
        audit = {
            "schemaVersion": WORKBOOK_AUDIT_SCHEMA_VERSION,
            "checkProfile": "research_only",
            "workbookFileName": workbook.name,
            "workbookSha256": hashlib.sha256(workbook.read_bytes()).hexdigest(),
            "canonicalResearchSha256": hashlib.sha256(
                canonical.read_bytes()
            ).hexdigest(),
            "pass": True,
            "formulaCount": len(required_cells),
            "formulaErrors": [],
            "requiredCells": required_cells,
            "checks": checks,
            "numberFormats": [],
            "failures": [],
        }
        audit_path = root / "AMD.workbook-audit.json"
        audit_path.write_text(json.dumps(audit), encoding="utf-8")
        artifacts = {
            "workbook": artifact_ref(workbook, "AMD"),
            "canonicalPacket": artifact_ref(canonical, "AMD"),
            "workbookAudit": artifact_ref(
                audit_path,
                "AMD",
                schemaVersion=WORKBOOK_AUDIT_SCHEMA_VERSION,
            ),
        }
        errors: list[str] = []
        validate_workbook_audit(
            artifacts=artifacts,
            artifact_paths={
                "workbook": workbook,
                "canonicalPacket": canonical,
                "workbookAudit": audit_path,
            },
            errors=errors,
            publication_mode="research_only",
        )
        self.assertEqual([], errors)

        audit["checkProfile"] = "full"
        audit_path.write_text(json.dumps(audit), encoding="utf-8")
        errors = []
        validate_workbook_audit(
            artifacts=artifacts,
            artifact_paths={
                "workbook": workbook,
                "canonicalPacket": canonical,
                "workbookAudit": audit_path,
            },
            errors=errors,
            publication_mode="research_only",
        )
        self.assertTrue(any("checkProfile" in error for error in errors))

    def test_publication_mode_freezes_at_bridges_reviewed_and_is_immutable(self) -> None:
        path, manifest = self.fixture()
        manifest["status"] = "bridges_reviewed"
        manifest["publication"] = {"mode": None}
        path.write_text(json.dumps(manifest), encoding="utf-8")
        patch = path.parent / "publication-patch.json"
        patch.write_text(
            json.dumps({"publication": {"mode": "research_only"}}),
            encoding="utf-8",
        )
        script = SCRIPT_DIR / "research_run.py"
        frozen = subprocess.run(
            [
                sys.executable,
                str(script),
                "update",
                str(path),
                "--patch",
                str(patch),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, frozen.returncode, frozen.stderr)
        self.assertEqual(
            "research_only",
            json.loads(path.read_text(encoding="utf-8"))["publication"]["mode"],
        )

        patch.write_text(
            json.dumps({"publication": {"mode": "valued"}}),
            encoding="utf-8",
        )
        changed = subprocess.run(
            [
                sys.executable,
                str(script),
                "update",
                str(path),
                "--patch",
                str(patch),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(2, changed.returncode)
        self.assertIn("immutable", changed.stderr.lower())

    def test_explicit_unresolved_publication_cannot_reach_local_built(self) -> None:
        self.assert_rejected(
            lambda manifest, _: manifest.__setitem__(
                "publication", {"mode": None}
            ),
            "must be frozen before local_built",
        )

    def test_cli_discovers_and_guards_duplicate_active_runs(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="research-run-discover-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        script = SCRIPT_DIR / "research_run.py"
        common = [
            sys.executable,
            str(script),
            "create",
            "--ticker",
            "AMD",
            "--company",
            "Advanced Micro Devices",
            "--prompt",
            "Research AMD",
            "--model",
            "gpt-5.5",
            "--reasoning-effort",
            "xhigh",
            "--analysis-date",
            "2026-07-10",
            "--research-as-of",
            "2026-07-10",
            "--market-data-as-of",
            "2026-07-10",
            "--created-at",
            "2026-07-10T18:00:00Z",
            "--root",
            str(root),
        ]
        first = root / "AMD_ResearchRun_1.json"
        created = subprocess.run(
            common + ["--output", str(first), "--run-id", "AMD-20260710-one"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, created.returncode, created.stderr)

        discovered = subprocess.run(
            [
                sys.executable,
                str(script),
                "discover",
                "--ticker",
                "AMD",
                "--root",
                str(root),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, discovered.returncode, discovered.stderr)
        discovery = json.loads(discovered.stdout)
        self.assertEqual(1, discovery["activeCount"])
        self.assertEqual("AMD-20260710-one", discovery["recommendedResume"]["runId"])

        second = root / "AMD_ResearchRun_2.json"
        duplicate = subprocess.run(
            common + ["--output", str(second), "--run-id", "AMD-20260710-two"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(2, duplicate.returncode)
        self.assertIn("active ResearchRun already exists", duplicate.stderr)

        override = subprocess.run(
            common
            + [
                "--output",
                str(second),
                "--run-id",
                "AMD-20260710-two",
                "--allow-duplicate-active",
                "--duplicate-reason",
                "Independent scenario audit",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, override.returncode, override.stderr)
        override_manifest = json.loads(second.read_text(encoding="utf-8"))
        self.assertEqual(
            ["AMD-20260710-one"],
            override_manifest["duplicateActiveOverride"]["activeRunIds"],
        )

    def test_cli_update_refuses_to_mutate_completed_manifest(self) -> None:
        path, manifest = self.fixture()
        original = json.dumps(manifest, sort_keys=True)
        path.write_text(original, encoding="utf-8")
        patch = path.parent / "patch.json"
        patch.write_text(json.dumps({"prompt": "Rewrite the completed report"}), encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_DIR / "research_run.py"),
                "update",
                str(path),
                "--patch",
                str(patch),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("immutable", result.stderr.lower())
        self.assertEqual(original, path.read_text(encoding="utf-8"))

    def test_cli_create_update_block_and_resume(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="research-run-cli-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        manifest = root / "run.json"
        script = SCRIPT_DIR / "research_run.py"
        common = [sys.executable, str(script)]
        created = subprocess.run(
            common
            + [
                "create", "--output", str(manifest), "--ticker", "AMD", "--company", "Advanced Micro Devices",
                "--prompt", "Research AMD", "--model", "gpt-5.5", "--reasoning-effort", "xhigh",
                "--analysis-date", "2026-07-10", "--research-as-of", "2026-07-10", "--market-data-as-of", "2026-07-10",
                "--created-at", "2026-07-10T18:00:00Z", "--run-id", "AMD-20260710-cli00001",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, created.returncode, created.stderr)
        created_manifest = json.loads(manifest.read_text(encoding="utf-8"))
        self.assertEqual("initial", created_manifest["releaseKind"])
        self.assertEqual("public-stock-research-v2", created_manifest["releaseContractVersion"])
        self.assertIsNone(created_manifest["lineage"])
        patch = root / "patch.json"
        patch.write_text(json.dumps({"dataQuality": "complete"}), encoding="utf-8")
        updated = subprocess.run(common + ["update", str(manifest), "--patch", str(patch), "--at", "2026-07-10T18:05:00Z"], capture_output=True, text=True)
        self.assertEqual(0, updated.returncode, updated.stderr)
        blocked = subprocess.run(
            common + ["transition", str(manifest), "--to", "blocked_external", "--reason", "Google authorization required", "--at", "2026-07-10T18:10:00Z"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, blocked.returncode, blocked.stderr)
        self.assertEqual("blocked_external", json.loads(manifest.read_text())["status"])
        resumed = subprocess.run(common + ["transition", str(manifest), "--to", "research", "--at", "2026-07-10T18:15:00Z"], capture_output=True, text=True)
        self.assertEqual(0, resumed.returncode, resumed.stderr)
        restored = json.loads(manifest.read_text())
        self.assertEqual("research", restored["status"])
        self.assertEqual("complete", restored["dataQuality"])
        validated = subprocess.run(common + ["validate", str(manifest)], capture_output=True, text=True)
        self.assertEqual(0, validated.returncode, validated.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)

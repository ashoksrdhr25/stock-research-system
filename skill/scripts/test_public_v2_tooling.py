from __future__ import annotations

import copy
import hashlib
import json
import tempfile
import unittest
import subprocess
import zipfile
from xml.etree import ElementTree as ET
from pathlib import Path
from unittest import mock

from analysis_coverage import COVERAGE_KEYS, coverage_inventory, validate_analysis_coverage
from assemble_research_packet import AssemblyError, assemble_fragments
from provider_readback import ReadbackEnvelopeError, verify_envelope
from research_workflow import _next_action, doctor
from record_driver_readback import DriverReadbackBindingError, bind_driver_readback
from workbook_model import validate_and_evaluate


HASH_A = "a" * 64
HASH_B = "b" * 64
SITE_PUBLISHER = Path(__file__).resolve().parents[2] / "site" / "scripts" / "publish-report.mjs"


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def coverage_packet() -> dict[str, object]:
    source = {"id": "SRC-1"}
    packet: dict[str, object] = {
        "packetVersion": "1.9",
        "sources": [source],
        "financialHistory": {"valuesByMetric": {"Revenue ($mm)": [1]}},
        "earningsTracker": {"rows": [{"period": "Q1"}]},
        "balanceSheetDebt": {"rows": [{"cash": 1}]},
        "marketLandscape": {"rows": [{"market": "core"}]},
        "gtmMarket": {
            "competitiveAlternatives": [{"name": "Alternative"}],
            "sentiment": {"observations": [{"finding": "Observed"}]},
        },
        "competitivePosition": {"rows": [{"dimension": "product"}]},
        "gameTheory": {"rows": [{"player": "issuer"}]},
        "businessDrivers": {"drivers": [{"driverId": "DRV-1"}]},
        "leadershipExecution": {"executives": [{"name": "Executive"}]},
    }
    packet["analysisCoverage"] = {
        family: {
            "status": "complete",
            "materiality": "material",
            "rationale": f"{family} is supported.",
            "sourceIds": ["SRC-1"],
            "knownOmissions": [],
            "readerImplication": f"Use {family} in the research view.",
        }
        for family in COVERAGE_KEYS
    }
    return packet


class AnalysisCoverageTests(unittest.TestCase):
    def test_complete_ledger_passes(self) -> None:
        self.assertEqual(validate_analysis_coverage(coverage_packet()), [])

    def test_packet_1_9_requires_coverage(self) -> None:
        packet = coverage_packet()
        packet.pop("analysisCoverage")
        self.assertEqual(
            validate_analysis_coverage(packet),
            ["analysisCoverage is required for packetVersion 1.9+"],
        )
        packet["packetVersion"] = "1.8"
        self.assertEqual(validate_analysis_coverage(packet), [])

    def test_complete_forbids_not_material_and_metadata_only(self) -> None:
        packet = coverage_packet()
        packet["analysisCoverage"]["financials"]["materiality"] = "not_material"  # type: ignore[index]
        packet["earningsTracker"] = {"version": "earnings-v1", "summary": "metadata only"}
        errors = validate_analysis_coverage(packet)
        self.assertTrue(any("financials.materiality" in error for error in errors))
        self.assertTrue(any("earnings_catalysts claims populated" in error for error in errors))

    def test_not_applicable_rejects_populated_family(self) -> None:
        packet = coverage_packet()
        packet["analysisCoverage"]["game_theory"] = {  # type: ignore[index]
            "status": "not_applicable",
            "materiality": "not_material",
            "rationale": "The family is not economically relevant.",
            "sourceIds": [],
            "knownOmissions": [],
            "readerImplication": "No inference should be drawn from this family.",
        }
        errors = validate_analysis_coverage(packet)
        self.assertTrue(any("game_theory is not_applicable" in error for error in errors))

    def test_inventory_does_not_assign_status(self) -> None:
        inventory = coverage_inventory(coverage_packet())
        self.assertNotIn("status", inventory["families"]["financials"])


class FragmentAssemblerTests(unittest.TestCase):
    def fragment(self, fragment_id: str, payload: dict[str, object]) -> dict[str, object]:
        return {
            "schemaVersion": "research-fragment-v1",
            "fragmentId": fragment_id,
            "identity": {
                "runId": "ACME-20260812-12345678",
                "ticker": "ACME",
                "company": "Acme Corp",
                "researchDate": "2026-08-12",
                "marketDataDate": "2026-08-12",
            },
            "payload": payload,
        }

    def test_deterministic_across_fragment_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first.json"
            second = root / "second.json"
            write_json(first, self.fragment("identity_evidence", {"sources": [{"id": "SRC-1"}]}))
            write_json(second, self.fragment("research", {"dataQuality": "partial"}))
            packet_a, record_a = assemble_fragments([first, second], packet_version="1.5")
            packet_b, record_b = assemble_fragments([second, first], packet_version="1.5")
            self.assertEqual(packet_a, packet_b)
            self.assertEqual(record_a["draftPacketSha256"], record_b["draftPacketSha256"])

    def test_collision_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first.json"
            second = root / "second.json"
            write_json(first, self.fragment("one", {"sources": [{"id": "SRC-1"}]}))
            write_json(second, self.fragment("two", {"sources": [{"id": "SRC-2"}]}))
            with self.assertRaisesRegex(AssemblyError, "owned by both"):
                assemble_fragments([first, second], packet_version="1.5")

    def test_packet_1_9_cannot_omit_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fragment.json"
            write_json(path, self.fragment("research", {"sources": [{"id": "SRC-1"}]}))
            with self.assertRaisesRegex(AssemblyError, "analysisCoverage is required"):
                assemble_fragments([path], packet_version="1.9")


class ProviderReadbackTests(unittest.TestCase):
    def make_envelope(self, root: Path, *, adapter_id: str = "google-sheets-oauth-v1") -> Path:
        request = {
            "schemaVersion": "google-sheets-provider-request-v1",
            "provider": "google_sheets",
            "providerRequestId": "provider-request-123",
            "requestedAt": "2026-08-12T12:00:00Z",
            "spreadsheetId": "sheet-id-123",
        }
        response = {
            "schemaVersion": "google-sheets-provider-capture-v1",
            "provider": "google_sheets",
            "providerRequestId": "provider-request-123",
            "capturedAt": "2026-08-12T12:00:02Z",
            "spreadsheetId": "sheet-id-123",
            "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/sheet-id-123/edit",
            "mimeType": "application/vnd.google-apps.spreadsheet",
            "sheets": [
                {"title": "Summary", "index": 0, "cells": {"A1": {"formula": "=1+1", "value": 2}}},
                {"title": "Checks", "index": 1, "cells": {"A1": {"value": "OK"}}},
            ],
        }
        request_path = root / "request.json"
        response_path = root / "response.json"
        write_json(request_path, request)
        write_json(response_path, response)
        envelope = {
            "schemaVersion": "provider-readback-envelope-v1",
            "provider": "google_sheets",
            "artifactKind": "main_sheet",
            "capturedAt": "2026-08-12T12:00:02Z",
            "capture": {
                "origin": "external_provider_adapter",
                "adapterId": adapter_id,
                "providerRequestId": "provider-request-123",
                "requestPath": "request.json",
                "requestSha256": sha256(request_path),
                "responsePath": "response.json",
                "responseSha256": sha256(response_path),
            },
            "binding": {
                "runId": "ACME-20260812-12345678",
                "ticker": "ACME",
                "spreadsheetId": "sheet-id-123",
                "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/sheet-id-123/edit",
                "canonicalResearchSha256": HASH_A,
                "sourceWorkbookSha256": HASH_B,
            },
            "requirements": {
                "tabs": ["Summary", "Checks"],
                "cells": [
                    {"sheet": "Summary", "address": "A1", "formulaRequired": True, "expectedFormula": "=1+1", "expectedValue": 2},
                    {"sheet": "Checks", "address": "A1", "expectedValue": "OK"},
                ],
            },
        }
        path = root / "envelope.json"
        write_json(path, envelope)
        return path

    def verify(self, envelope: Path) -> dict[str, object]:
        return verify_envelope(
            envelope,
            expected_run_id="ACME-20260812-12345678",
            expected_ticker="ACME",
            expected_canonical_sha256=HASH_A,
            expected_source_workbook_sha256=HASH_B,
        )

    def test_external_capture_envelope_passes_without_claiming_authenticity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self.verify(self.make_envelope(Path(directory)))
            self.assertTrue(result["ok"])
            self.assertFalse(result["providerAuthenticityProvenByThisTool"])
            self.assertFalse(result["authorizesResearchRunTransitionByItself"])
            self.assertEqual(result["canonicalResearchSha256"], HASH_A)
            self.assertEqual(result["sourceWorkbookSha256"], HASH_B)

    def test_response_tamper_fails_hash_binding(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            envelope = self.make_envelope(root)
            (root / "response.json").write_text("{}\n", encoding="utf-8")
            with self.assertRaisesRegex(ReadbackEnvelopeError, "response capture SHA-256"):
                self.verify(envelope)

    def test_synthetic_adapter_label_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            envelope = self.make_envelope(Path(directory), adapter_id="local-synthetic-fixture")
            with self.assertRaisesRegex(ReadbackEnvelopeError, "synthetic"):
                self.verify(envelope)

    def test_capture_path_cannot_escape_through_symlinked_parent(self) -> None:
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            root = Path(directory)
            envelope = self.make_envelope(root)
            value = json.loads(envelope.read_text(encoding="utf-8"))
            (root / "captures").symlink_to(Path(outside), target_is_directory=True)
            outside_request = Path(outside) / "request.json"
            outside_request.write_bytes((root / "request.json").read_bytes())
            value["capture"]["requestPath"] = "captures/request.json"
            write_json(envelope, value)
            with self.assertRaisesRegex(ReadbackEnvelopeError, "symlink|beneath"):
                self.verify(envelope)


class DriverProviderGateTests(unittest.TestCase):
    TABS = [
        "Cover", "Modules", "Driver Inputs", "KPI Schedule", "Forecast Model",
        "Operating Scenarios", "Monitoring", "Sources & Audit", "Checks",
    ]

    def make_fixture(self, root: Path) -> tuple[Path, Path, dict[str, object]]:
        model_hash = "c" * 64
        workbook_hash = "a" * 64
        cells = [
            {"sheet": "Cover", "address": "B5", "semanticKey": "cover_ticker", "formulaPolicy": "absent", "expectedFormula": None, "expectedValue": "ACME"},
            {"sheet": "Cover", "address": "B6", "semanticKey": "cover_run_id", "formulaPolicy": "absent", "expectedFormula": None, "expectedValue": "ACME-20260812-12345678"},
            {"sheet": "Cover", "address": "B7", "semanticKey": "cover_model_version", "formulaPolicy": "absent", "expectedFormula": None, "expectedValue": "business-drivers-v2"},
            {"sheet": "Cover", "address": "B8", "semanticKey": "cover_economic_model_sha256", "formulaPolicy": "absent", "expectedFormula": None, "expectedValue": model_hash},
            {"sheet": "Cover", "address": "B16", "semanticKey": "cover_external_delivery_boundary", "formulaPolicy": "absent", "expectedFormula": None, "expectedValue": "NOT_CREATED_BY_LOCAL_BUILDER"},
            {"sheet": "Forecast Model", "address": "E5", "semanticKey": "workbook_node:units", "formulaPolicy": "absent", "expectedFormula": None, "expectedValue": 12.0},
            {"sheet": "Forecast Model", "address": "E6", "semanticKey": "workbook_node:revenue", "formulaPolicy": "exact", "expectedFormula": "=E5*10", "expectedValue": 120.0},
            {"sheet": "Operating Scenarios", "address": "E5", "semanticKey": "scenario_output:base:revenue:FY2027E", "formulaPolicy": "exact", "expectedFormula": "='Forecast Model'!E6", "expectedValue": 120.0},
        ]
        for index in range(5, 10):
            cells.append({
                "sheet": "Checks", "address": f"C{index}",
                "semanticKey": f"visible_check:DRV-{index - 4:03d}",
                "formulaPolicy": "exact", "expectedFormula": f"=CHECK_{index}", "expectedValue": "OK",
            })
        contract = {
            "schemaVersion": "business-drivers-provider-readback-contract-v1",
            "artifactKind": "driver_sheet",
            "ticker": "ACME",
            "runId": "ACME-20260812-12345678",
            "driverWorkbookSha256": workbook_hash,
            "sourceWorkbookSha256": workbook_hash,
            "modelSha256": model_hash,
            "tabs": self.TABS,
            "cells": cells,
        }
        contract_hash = hashlib.sha256(json.dumps(
            contract, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
        ).encode()).hexdigest()
        audit = {
            "schemaVersion": "business-drivers-workbook-audit-v2",
            "pass": True,
            "ticker": "ACME",
            "runId": "ACME-20260812-12345678",
            "workbookSha256": workbook_hash,
            "sourceWorkbookSha256": workbook_hash,
            "modelSha256": model_hash,
            "economicModelSha256": model_hash,
            "providerReadbackContract": contract,
            "providerReadbackContractSha256": contract_hash,
        }
        audit_path = root / "drivers.audit.json"
        write_json(audit_path, audit)
        request = {
            "schemaVersion": "google-sheets-provider-request-v1", "provider": "google_sheets",
            "providerRequestId": "request-1", "requestedAt": "2026-08-12T12:00:00Z",
            "spreadsheetId": "driver-sheet-1",
        }
        by_sheet = {title: {} for title in self.TABS}
        for item in cells:
            captured = {"value": item["expectedValue"]}
            if item["formulaPolicy"] == "exact":
                captured["formula"] = item["expectedFormula"]
            by_sheet[item["sheet"]][item["address"]] = captured
        response = {
            "schemaVersion": "google-sheets-provider-capture-v1", "provider": "google_sheets",
            "providerRequestId": "request-1", "capturedAt": "2026-08-12T12:00:02Z",
            "spreadsheetId": "driver-sheet-1",
            "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/driver-sheet-1/edit",
            "mimeType": "application/vnd.google-apps.spreadsheet",
            "sheets": [
                {"title": title, "index": index, "cells": by_sheet[title]}
                for index, title in enumerate(self.TABS)
            ],
        }
        request_path = root / "request.json"
        response_path = root / "response.json"
        write_json(request_path, request)
        write_json(response_path, response)
        envelope = {
            "schemaVersion": "provider-readback-envelope-v1", "provider": "google_sheets",
            "artifactKind": "driver_sheet", "capturedAt": response["capturedAt"],
            "capture": {
                "origin": "external_provider_adapter", "adapterId": "google-sheets-oauth-v1",
                "providerRequestId": "request-1", "requestPath": "request.json",
                "requestSha256": sha256(request_path), "responsePath": "response.json",
                "responseSha256": sha256(response_path),
            },
            "binding": {
                "runId": contract["runId"], "ticker": "ACME", "spreadsheetId": "driver-sheet-1",
                "spreadsheetUrl": response["spreadsheetUrl"], "sourceWorkbookSha256": workbook_hash,
                "modelSha256": model_hash, "driverWorkbookSha256": workbook_hash,
                "driverWorkbookAuditSha256": sha256(audit_path),
                "providerReadbackContractSha256": contract_hash,
            },
            "requirements": {"tabs": self.TABS, "cells": cells},
        }
        envelope_path = root / "envelope.json"
        write_json(envelope_path, envelope)
        return envelope_path, audit_path, audit

    def verify(self, envelope: Path, audit_path: Path, audit: dict[str, object]) -> dict[str, object]:
        return verify_envelope(
            envelope,
            expected_run_id="ACME-20260812-12345678",
            expected_ticker="ACME",
            expected_source_workbook_sha256=str(audit["workbookSha256"]),
            expected_model_sha256=str(audit["modelSha256"]),
            expected_driver_workbook_audit=audit_path,
            expected_driver_workbook_audit_sha256=sha256(audit_path),
        )

    def rewrite_capture(self, root: Path, envelope: dict[str, object]) -> None:
        response_path = root / "response.json"
        envelope["capture"]["responseSha256"] = sha256(response_path)  # type: ignore[index]
        write_json(root / "envelope.json", envelope)

    def test_exact_audit_derived_driver_contract_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            envelope_path, audit_path, audit = self.make_fixture(root)
            result = self.verify(envelope_path, audit_path, audit)
            self.assertEqual(result["tabOrder"], self.TABS)
            self.assertEqual(result["sourceWorkbookSha256"], audit["workbookSha256"])
            self.assertEqual(result["driverWorkbookSha256"], audit["workbookSha256"])
            self.assertEqual(result["driverWorkbookAuditSha256"], sha256(audit_path))
            self.assertEqual(result["providerReadbackContractSha256"], audit["providerReadbackContractSha256"])
            self.assertEqual(result["checkedCells"], [f"{item['sheet']}!{item['address']}" for item in audit["providerReadbackContract"]["cells"]])  # type: ignore[index]

    def test_arbitrary_tab_cell_and_extra_cell_mutations_fail(self) -> None:
        mutations = (
            lambda response: response["sheets"].__setitem__(0, {**response["sheets"][0], "title": "Wrong"}),
            lambda response: response["sheets"][4]["cells"]["E6"].__setitem__("value", 999),
            lambda response: response["sheets"][8]["cells"]["C5"].__setitem__("formula", "=WRONG"),
            lambda response: response["sheets"][0]["cells"].__setitem__("A1", {"value": "unexpected"}),
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                envelope_path, audit_path, audit = self.make_fixture(root)
                response = json.loads((root / "response.json").read_text(encoding="utf-8"))
                mutation(response)
                write_json(root / "response.json", response)
                envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
                self.rewrite_capture(root, envelope)
                with self.assertRaises(ReadbackEnvelopeError):
                    self.verify(envelope_path, audit_path, audit)

    def test_envelope_contract_and_independent_audit_mutations_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            envelope_path, audit_path, audit = self.make_fixture(root)
            envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
            envelope["requirements"]["cells"].pop()
            write_json(envelope_path, envelope)
            with self.assertRaisesRegex(ReadbackEnvelopeError, "independently audited"):
                self.verify(envelope_path, audit_path, audit)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            envelope_path, audit_path, audit = self.make_fixture(root)
            changed_audit = json.loads(audit_path.read_text(encoding="utf-8"))
            changed_audit["providerReadbackContract"]["cells"][0]["expectedValue"] = "WRONG"
            write_json(audit_path, changed_audit)
            envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
            envelope["binding"]["driverWorkbookAuditSha256"] = sha256(audit_path)
            write_json(envelope_path, envelope)
            with self.assertRaisesRegex(ReadbackEnvelopeError, "contract hash"):
                verify_envelope(
                    envelope_path,
                    expected_run_id="ACME-20260812-12345678", expected_ticker="ACME",
                    expected_source_workbook_sha256=str(audit["workbookSha256"]),
                    expected_model_sha256=str(audit["modelSha256"]),
                    expected_driver_workbook_audit=audit_path,
                    expected_driver_workbook_audit_sha256=sha256(audit_path),
                )


class DriverReadbackBindingTests(unittest.TestCase):
    def fixture(self) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
        business_drivers = WorkbookModelTests().model()
        business_drivers["modelVersion"] = "business-drivers-v2"
        from business_drivers import derive_economic_model_sha256
        economic_hash = derive_economic_model_sha256(business_drivers)
        business_drivers["modelSha256"] = economic_hash
        business_drivers["economicModelSha256"] = economic_hash
        packet = {
            "packetVersion": "1.9",
            "runId": "ACME-20260812-12345678",
            "ticker": "ACME",
            "businessDrivers": business_drivers,
        }
        manifest = {
            "runId": packet["runId"],
            "ticker": "ACME",
            "status": "bridges_reviewed",
            "artifacts": {
                "driverWorkbook": {"sha256": HASH_A},
                "driverWorkbookAudit": {
                    "sha256": "d" * 64,
                    "providerReadbackContractSha256": "e" * 64,
                },
            },
        }
        verification = {
            "schemaVersion": "provider-readback-verification-v1",
            "ok": True,
            "artifactKind": "driver_sheet",
            "provider": "google_sheets",
            "runId": packet["runId"],
            "ticker": "ACME",
            "spreadsheetId": "driver-sheet-123",
            "spreadsheetUrl": "https://docs.google.com/spreadsheets/d/driver-sheet-123/edit",
            "capturedAt": "2026-08-12T12:00:02Z",
            "responseSha256": HASH_B,
            "sourceWorkbookSha256": HASH_A,
            "driverWorkbookSha256": HASH_A,
            "driverWorkbookAuditSha256": "d" * 64,
            "providerReadbackContractSha256": "e" * 64,
            "modelSha256": economic_hash,
            "tabOrder": [
                "Cover", "Modules", "Driver Inputs", "KPI Schedule", "Forecast Model",
                "Operating Scenarios", "Monitoring", "Sources & Audit", "Checks",
            ],
            "checkedCells": [
                "Cover!B5", "Cover!B6", "Cover!B7", "Cover!B8", "Cover!B16",
                "Forecast Model!E5", "Operating Scenarios!E5",
                "Checks!C5", "Checks!C6", "Checks!C7", "Checks!C8", "Checks!C9",
            ],
            "providerAuthenticityProvenByThisTool": False,
            "authorizesResearchRunTransitionByItself": False,
        }
        return packet, verification, manifest

    def test_binding_uses_provider_response_hash_and_preserves_no_transition(self) -> None:
        packet, verification, manifest = self.fixture()
        updated, readback = bind_driver_readback(packet, verification, manifest)
        binding = updated["businessDrivers"]["deliveryBinding"]  # type: ignore[index]
        self.assertEqual(binding["readbackSha256"], HASH_B)
        self.assertEqual(binding["sourceWorkbookSha256"], HASH_A)
        self.assertEqual(readback["schemaVersion"], "driver-sheet-readback-v2")
        self.assertTrue(readback["nativeGoogleSheet"])
        self.assertFalse(readback["authorizesResearchRunTransitionByItself"])

    def test_binding_rejects_wrong_economic_model(self) -> None:
        packet, verification, manifest = self.fixture()
        verification["modelSha256"] = "c" * 64
        with self.assertRaisesRegex(DriverReadbackBindingError, "modelSha256 differs"):
            bind_driver_readback(packet, verification, manifest)

    def test_binding_rejects_manifest_workbook_audit_and_contract_drift(self) -> None:
        mutations = (
            lambda verification, manifest: manifest["artifacts"]["driverWorkbook"].__setitem__("sha256", "f" * 64),
            lambda verification, manifest: manifest["artifacts"]["driverWorkbookAudit"].__setitem__("sha256", "f" * 64),
            lambda verification, manifest: manifest["artifacts"]["driverWorkbookAudit"].__setitem__("providerReadbackContractSha256", "f" * 64),
            lambda verification, manifest: verification.__setitem__("tabOrder", list(reversed(verification["tabOrder"]))),
            lambda verification, manifest: verification.__setitem__("checkedCells", []),
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                packet, verification, manifest = self.fixture()
                mutation(verification, manifest)
                with self.assertRaises(DriverReadbackBindingError):
                    bind_driver_readback(packet, verification, manifest)

    @unittest.skipUnless(SITE_PUBLISHER.exists(), "public package Site publisher is not present")
    def test_exact_emitted_readback_is_accepted_by_site_publisher(self) -> None:
        packet, verification, manifest = self.fixture()
        updated, readback = bind_driver_readback(packet, verification, manifest)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packet_path = root / "canonical.json"
            readback_path = root / "driver-sheet-readback.json"
            write_json(packet_path, updated)
            write_json(readback_path, readback)

            # Artifact provenance hashes the wrapper bytes. The economic
            # delivery binding intentionally hashes the raw provider response,
            # so these two hashes are non-circular and normally differ.
            self.assertNotEqual(sha256(readback_path), verification["responseSha256"])
            javascript = """
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
const publisher = await import(pathToFileURL(process.argv[2]).href);
const data = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const readback = JSON.parse(fs.readFileSync(process.argv[4], 'utf8'));
const result = publisher.validateDriverSheetReadbackBinding({
  data,
  ticker: data.ticker,
  driverModelUrl: readback.spreadsheetUrl,
  readback,
});
process.stdout.write(JSON.stringify(result));
"""
            result = subprocess.run(
                [
                    "node",
                    "--input-type=module",
                    "-e",
                    javascript,
                    "publisher-integration-test",
                    str(SITE_PUBLISHER),
                    str(packet_path),
                    str(readback_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            binding = json.loads(result.stdout)
            self.assertEqual(binding["readbackSha256"], verification["responseSha256"])
            self.assertEqual(
                binding["deliveryBindingSha256"],
                updated["businessDrivers"]["deliveryBindingSha256"],
            )


class WorkflowTests(unittest.TestCase):
    def test_local_built_points_to_external_sheet_action(self) -> None:
        action = _next_action({"status": "local_built", "ticker": "ACME", "publication": {"mode": "research_only"}})
        self.assertEqual(action["kind"], "external")
        self.assertIn("authenticated Google adapter", action["action"])

    def test_blocked_run_preserves_exact_resume_action(self) -> None:
        action = _next_action({
            "status": "blocked_external",
            "ticker": "ACME",
            "externalBlock": {"stage": "local_built", "reason": "Google authorization required", "resumeAction": "Reconnect Google and verify both Sheets."},
        })
        self.assertEqual(action["action"], "Reconnect Google and verify both Sheets.")
        self.assertEqual(action["stage"], "local_built")

    def test_doctor_reports_each_missing_external_capability(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / "config"
            config_dir.mkdir()
            config = config_dir / "stock-research-delivery.json"
            write_json(config, {
                "schemaVersion": "stock-research-delivery-v1",
                "outputs": {"stockResearchRoot": "outputs/stock-research"},
                "sites": {"setupStatus": "uninitialized"},
            })
            with mock.patch("research_workflow.PACKAGE_ROOT", root), mock.patch("research_workflow.SKILL_ROOT", root / "skills" / "stock-research-system"):
                result = doctor(config)
            codes = {item["code"] for item in result["blockers"]}
            self.assertIn("capability_declaration_missing", codes)
            self.assertIn("sites_not_initialized", codes)

    def test_doctor_accepts_explicit_capability_declaration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config_dir = root / "config"
            config_dir.mkdir()
            config = config_dir / "stock-research-delivery.json"
            write_json(config, {
                "schemaVersion": "stock-research-delivery-v1",
                "outputs": {"stockResearchRoot": "outputs/stock-research"},
                "sites": {"setupStatus": "ready", "projectId": "private-project", "baseUrl": "https://example.invalid", "privacy": "owner_only"},
            })
            write_json(config_dir / "stock-research-capabilities.json", {
                "schemaVersion": "stock-research-capabilities-v1",
                "publicEquityResearch": True,
                "googleNativeCreate": True,
                "googleProviderReadback": True,
                "sitesBuild": True,
                "sitesDeployVerify": True,
            })
            skill_root = root / "skills" / "stock-research-system"
            for name in ("build-company-context", "no-ai-slop"):
                companion = skill_root.parent / name
                companion.mkdir(parents=True)
                (companion / "SKILL.md").write_text("---\nname: example\n---\n", encoding="utf-8")
            (root / "site" / "data" / "reports").mkdir(parents=True)
            with mock.patch("research_workflow.PACKAGE_ROOT", root), mock.patch("research_workflow.SKILL_ROOT", skill_root):
                default = doctor(config)
                result = doctor(config, allow_release_candidate=True)
            self.assertFalse(default["ok"])
            self.assertIn(
                "public_v2_release_candidate_unqualified",
                {item["code"] for item in default["blockers"]},
            )
            self.assertTrue(result["ok"], result["blockers"])
            self.assertTrue(result["releaseCandidateCanaryAuthorized"])
            self.assertIn(
                "public_v2_release_candidate_unqualified",
                {item["code"] for item in result["warnings"]},
            )


class WorkbookModelTests(unittest.TestCase):
    def model(self) -> dict[str, object]:
        return {
            "modelVersion": "business-drivers-v2",
            "forecastPeriods": ["FY2027E"],
            "forecastSeries": [
                {"metricId": "revenue", "unit": "$mm", "values": [120.0]},
                {"metricId": "gross_profit", "unit": "$mm", "values": [60.0]},
            ],
            "scenarios": [
                {"id": "bear", "outputs": [
                    {"metricId": "revenue", "period": "FY2027E", "value": 100.0},
                    {"metricId": "gross_profit", "period": "FY2027E", "value": 50.0},
                ]},
                {"id": "base", "outputs": [
                    {"metricId": "revenue", "period": "FY2027E", "value": 120.0},
                    {"metricId": "gross_profit", "period": "FY2027E", "value": 60.0},
                ]},
                {"id": "bull", "outputs": [
                    {"metricId": "revenue", "period": "FY2027E", "value": 140.0},
                    {"metricId": "gross_profit", "period": "FY2027E", "value": 70.0},
                ]},
            ],
            "workbookModel": {
                "schemaVersion": "business-drivers-workbook-model-v1",
                "nodes": [
                    {"nodeId": "units", "label": "Units", "period": "FY2027E", "unit": "units", "kind": "input", "evidenceClass": "assumption", "sourceIds": ["SRC-1"], "value": 12.0},
                    {"nodeId": "price", "label": "Price", "period": "FY2027E", "unit": "$mm/unit", "kind": "input", "evidenceClass": "assumption", "sourceIds": ["SRC-1"], "value": 10.0},
                    {"nodeId": "revenue", "label": "Revenue", "period": "FY2027E", "unit": "$mm", "kind": "formula", "evidenceClass": "derived", "sourceIds": ["SRC-1"], "formula": "@{units} * @{price}"},
                    {"nodeId": "gross_margin", "label": "Gross margin", "period": "FY2027E", "unit": "ratio", "kind": "input", "evidenceClass": "assumption", "sourceIds": ["SRC-1"], "value": 0.5},
                    {"nodeId": "gross_profit", "label": "Gross profit", "period": "FY2027E", "unit": "$mm", "kind": "formula", "evidenceClass": "derived", "sourceIds": ["SRC-1"], "formula": "@{revenue} * @{gross_margin}"},
                    {"nodeId": "bear_revenue", "label": "Bear revenue", "period": "FY2027E", "unit": "$mm", "kind": "formula", "evidenceClass": "scenario", "sourceIds": ["SRC-1"], "formula": "@{revenue} - 20"},
                    {"nodeId": "bear_gross_profit", "label": "Bear gross profit", "period": "FY2027E", "unit": "$mm", "kind": "formula", "evidenceClass": "scenario", "sourceIds": ["SRC-1"], "formula": "@{bear_revenue} * @{gross_margin}"},
                    {"nodeId": "base_revenue", "label": "Base revenue", "period": "FY2027E", "unit": "$mm", "kind": "formula", "evidenceClass": "scenario", "sourceIds": ["SRC-1"], "formula": "@{revenue} * 1"},
                    {"nodeId": "base_gross_profit", "label": "Base gross profit", "period": "FY2027E", "unit": "$mm", "kind": "formula", "evidenceClass": "scenario", "sourceIds": ["SRC-1"], "formula": "@{base_revenue} * @{gross_margin}"},
                    {"nodeId": "bull_revenue", "label": "Bull revenue", "period": "FY2027E", "unit": "$mm", "kind": "formula", "evidenceClass": "scenario", "sourceIds": ["SRC-1"], "formula": "@{revenue} + 20"},
                    {"nodeId": "bull_gross_profit", "label": "Bull gross profit", "period": "FY2027E", "unit": "$mm", "kind": "formula", "evidenceClass": "scenario", "sourceIds": ["SRC-1"], "formula": "@{bull_revenue} * @{gross_margin}"},
                ],
                "outputBindings": [
                    {"metricId": "revenue", "period": "FY2027E", "nodeId": "revenue"},
                    {"metricId": "gross_profit", "period": "FY2027E", "nodeId": "gross_profit"},
                ],
                "scenarioOutputBindings": [
                    {"scenarioId": "bear", "metricId": "revenue", "period": "FY2027E", "nodeId": "bear_revenue"},
                    {"scenarioId": "bear", "metricId": "gross_profit", "period": "FY2027E", "nodeId": "bear_gross_profit"},
                    {"scenarioId": "base", "metricId": "revenue", "period": "FY2027E", "nodeId": "base_revenue"},
                    {"scenarioId": "base", "metricId": "gross_profit", "period": "FY2027E", "nodeId": "base_gross_profit"},
                    {"scenarioId": "bull", "metricId": "revenue", "period": "FY2027E", "nodeId": "bull_revenue"},
                    {"scenarioId": "bull", "metricId": "gross_profit", "period": "FY2027E", "nodeId": "bull_gross_profit"},
                ],
            },
        }

    def test_valid_dag_recalculates_base_and_scenarios(self) -> None:
        model = self.model()
        errors, values = validate_and_evaluate(model["workbookModel"], model)  # type: ignore[index]
        self.assertEqual(errors, [])
        self.assertEqual(values["revenue"], 120.0)
        self.assertEqual(values["bull_revenue"], 140.0)

    def test_cycle_fails(self) -> None:
        model = self.model()
        nodes = model["workbookModel"]["nodes"]  # type: ignore[index]
        nodes[2]["formula"] = "@{base_revenue} * 1"
        errors, _ = validate_and_evaluate(model["workbookModel"], model)  # type: ignore[index]
        self.assertTrue(any("cycle" in error for error in errors))

    def test_arbitrary_function_fails_grammar(self) -> None:
        model = self.model()
        nodes = model["workbookModel"]["nodes"]  # type: ignore[index]
        nodes[2]["formula"] = "SUM(@{units}, @{price})"
        errors, _ = validate_and_evaluate(model["workbookModel"], model)  # type: ignore[index]
        self.assertTrue(any("unsupported syntax" in error for error in errors))

    def test_missing_scenario_binding_fails(self) -> None:
        model = self.model()
        model["workbookModel"]["scenarioOutputBindings"].pop()  # type: ignore[index]
        errors, _ = validate_and_evaluate(model["workbookModel"], model)  # type: ignore[index]
        self.assertTrue(any("scenarioOutputBindings coverage differs" in error for error in errors))

    def test_input_change_recalculates_bound_outputs(self) -> None:
        model = self.model()
        nodes = model["workbookModel"]["nodes"]  # type: ignore[index]
        nodes[0]["value"] = 13.0
        model["forecastSeries"][0]["values"] = [130.0]  # type: ignore[index]
        model["forecastSeries"][1]["values"] = [65.0]  # type: ignore[index]
        for scenario, revenue, gross_profit in zip(  # type: ignore[index]
            model["scenarios"], [110.0, 130.0, 150.0], [55.0, 65.0, 75.0]
        ):
            scenario["outputs"][0]["value"] = revenue
            scenario["outputs"][1]["value"] = gross_profit
        errors, values = validate_and_evaluate(model["workbookModel"], model)  # type: ignore[index]
        self.assertEqual(errors, [])
        self.assertEqual(values["revenue"], 130.0)

    def test_output_binding_must_target_formula_node(self) -> None:
        model = self.model()
        model["workbookModel"]["outputBindings"][0]["nodeId"] = "units"  # type: ignore[index]
        errors, _ = validate_and_evaluate(model["workbookModel"], model)  # type: ignore[index]
        self.assertTrue(any("must resolve to a formula node" in error for error in errors))

    def test_builder_preflight_uses_python_economic_hash_boundary(self) -> None:
        model = self.model()
        model.update({
            "modelSha256": "legacy-placeholder",
            "economicModelSha256": "economic-placeholder",
            "googleSheetUrl": "https://docs.google.com/spreadsheets/d/example/edit",
            "deliveryBinding": {"spreadsheetId": "example"},
            "deliveryBindingSha256": "delivery-placeholder",
        })
        payload = dict(model)
        for key in ("modelSha256", "economicModelSha256", "googleSheetUrl", "deliveryBinding", "deliveryBindingSha256"):
            payload.pop(key, None)
        expected = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()
        # The exact expected hash is also the value canonical Python derivation uses.
        from business_drivers import derive_economic_model_sha256
        self.assertEqual(derive_economic_model_sha256(model), expected)
        from business_drivers_workbook_contract import main as _preflight_main
        self.assertTrue(callable(_preflight_main))
        node_source = Path(__file__).with_name("create_business_drivers_workbook.mjs").read_text(encoding="utf-8")
        self.assertIn("business_drivers_workbook_contract.py", node_source)
        self.assertNotIn("function modelHash", node_source)

    def test_real_driver_workbook_build_and_direct_audit(self) -> None:
        model = self.model()
        model.update({
            "modelAsOfDate": "2026-08-12",
            "decisionAsOfDate": "2026-08-12",
            "modelStatus": "complete",
            "dataQuality": "partial",
            "headline": "One formula-driven operating bridge.",
            "evidenceBoundary": "Synthetic mechanical fixture; no investment conclusion.",
            "modules": [
                {"moduleId": f"MOD-{lens}", "lens": lens, "label": lens, "status": "insufficient_disclosure", "rationale": "Fixture disposition", "driverIds": [], "kpiIds": [], "sourceIds": ["SRC-1"]}
                for lens in ("demand", "capacity", "product", "deployment_margin", "unit_economics")
            ],
            "drivers": [], "kpis": [], "reconciliations": [],
            "monitoring": [], "sensitivities": [],
            "decisionIntegration": {"status": "supplemental_not_incorporated", "inputBindings": []},
        })
        from business_drivers import derive_economic_model_sha256
        economic_hash = derive_economic_model_sha256(model)
        model["modelSha256"] = economic_hash
        model["economicModelSha256"] = economic_hash
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_path = root / "model.json"
            sources_path = root / "sources.json"
            workbook_path = root / "drivers.xlsx"
            audit_path = root / "drivers.audit.json"
            previews = root / "previews"
            write_json(model_path, model)
            write_json(sources_path, {"sources": [{"id": "SRC-1", "title": "Fixture", "publishedAt": "2026-08-12", "type": "fixture", "primary": True, "url": "https://example.invalid/source"}]})
            builder = Path(__file__).with_name("create_business_drivers_workbook.mjs")
            result = subprocess.run([
                "node", str(builder), "--ticker", "ACME", "--runId", "ACME-20260812-12345678",
                "--model", str(model_path), "--sources", str(sources_path),
                "--output", str(workbook_path),
                "--audit", str(audit_path), "--previewDir", str(previews), "--render", "false",
            ], cwd=builder.parents[2], capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            audit = json.loads(audit_path.read_text(encoding="utf-8"))
            self.assertTrue(audit["pass"], audit["failures"])
            self.assertGreater(audit["formulaCount"], 0)
            self.assertEqual(audit["sourceWorkbookSha256"], sha256(workbook_path))
            self.assertEqual(audit["workbookSha256"], sha256(workbook_path))
            self.assertEqual(audit["providerReadbackContract"]["tabs"], [
                "Cover", "Modules", "Driver Inputs", "KPI Schedule", "Forecast Model",
                "Operating Scenarios", "Monitoring", "Sources & Audit", "Checks",
            ])
            self.assertEqual(
                audit["providerReadbackContractSha256"],
                hashlib.sha256(json.dumps(
                    audit["providerReadbackContract"], sort_keys=True, separators=(",", ":"),
                    ensure_ascii=False, allow_nan=False,
                ).encode()).hexdigest(),
            )
            contract_cells = audit["providerReadbackContract"]["cells"]
            c8_contract = next(
                item for item in contract_cells
                if item["sheet"] == "Checks" and item["address"] == "C8"
            )
            self.assertIn('COUNTIF($D$13:$D$18,"OK")=6', c8_contract["expectedFormula"])
            self.assertEqual(
                6,
                len([
                    item for item in contract_cells
                    if item["semanticKey"].startswith("scenario_expected_coordinate_check:")
                ]),
            )
            self.assertFalse(audit["nativeGoogleSheetCreated"])

            # Mutate one cached formula value while preserving a valid XLSX
            # package; the direct auditor must reject the stale cache.
            stale = root / "drivers-stale.xlsx"
            with zipfile.ZipFile(workbook_path) as source, zipfile.ZipFile(stale, "w", zipfile.ZIP_DEFLATED) as target:
                for info in source.infolist():
                    payload = source.read(info.filename)
                    if info.filename == "xl/worksheets/sheet5.xml":
                        xml_root = ET.fromstring(payload)
                        namespace = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                        cell = xml_root.find(".//x:c[@r='E7']", namespace)
                        self.assertIsNotNone(cell)
                        value_node = cell.find("x:v", namespace)
                        self.assertIsNotNone(value_node)
                        value_node.text = "999"
                        payload = ET.tostring(xml_root, encoding="utf-8", xml_declaration=True)
                    target.writestr(info, payload)
            stale_audit = root / "drivers-stale.audit.json"
            audit_script = Path(__file__).with_name("audit_business_drivers_workbook.py")
            stale_result = subprocess.run([
                "python3", str(audit_script), str(stale), str(model_path), "--ticker", "ACME",
                "--run-id", "ACME-20260812-12345678", "--output", str(stale_audit),
            ], cwd=audit_script.parents[2], capture_output=True, text=True, check=False)
            self.assertNotEqual(stale_result.returncode, 0)
            stale_report = json.loads(stale_audit.read_text(encoding="utf-8"))
            self.assertTrue(any(failure["code"] == "formula_cache" for failure in stale_report["failures"]))

            def mutate_scenario_coordinate(target_path: Path, kind: str) -> None:
                with zipfile.ZipFile(workbook_path) as source, zipfile.ZipFile(target_path, "w", zipfile.ZIP_DEFLATED) as target:
                    for info in source.infolist():
                        payload = source.read(info.filename)
                        if info.filename == "xl/worksheets/sheet6.xml":
                            xml_root = ET.fromstring(payload)
                            namespace_uri = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
                            namespace = {"x": namespace_uri}
                            row = xml_root.find(".//x:row[@r='5']", namespace)
                            self.assertIsNotNone(row)
                            first = xml_root.find(".//x:c[@r='A5']", namespace)
                            self.assertIsNotNone(first)
                            if kind == "missing":
                                row.remove(first)
                            elif kind == "unknown":
                                for child in list(first):
                                    first.remove(child)
                                first.set("t", "inlineStr")
                                inline = ET.SubElement(first, f"{{{namespace_uri}}}is")
                                text_node = ET.SubElement(inline, f"{{{namespace_uri}}}t")
                                text_node.text = "unknown"
                            elif kind == "extra":
                                sheet_data = xml_root.find("x:sheetData", namespace)
                                self.assertIsNotNone(sheet_data)
                                extra_row = ET.SubElement(sheet_data, f"{{{namespace_uri}}}row", {"r": "100"})
                                for column in ("A", "C", "D"):
                                    source_cell = xml_root.find(f".//x:c[@r='{column}5']", namespace)
                                    self.assertIsNotNone(source_cell)
                                    cloned = copy.deepcopy(source_cell)
                                    cloned.set("r", f"{column}100")
                                    extra_row.append(cloned)
                            else:
                                self.fail(f"unknown mutation {kind}")
                            payload = ET.tostring(xml_root, encoding="utf-8", xml_declaration=True)
                        target.writestr(info, payload)

            for mutation in ("missing", "extra", "unknown"):
                mutated_workbook = root / f"drivers-scenario-{mutation}.xlsx"
                mutate_scenario_coordinate(mutated_workbook, mutation)
                mutated_audit = root / f"drivers-scenario-{mutation}.audit.json"
                mutated_result = subprocess.run([
                    "python3", str(audit_script), str(mutated_workbook), str(model_path),
                    "--ticker", "ACME", "--run-id", "ACME-20260812-12345678",
                    "--output", str(mutated_audit),
                ], cwd=audit_script.parents[2], capture_output=True, text=True, check=False)
                self.assertNotEqual(mutated_result.returncode, 0, mutation)
                mutated_report = json.loads(mutated_audit.read_text(encoding="utf-8"))
                self.assertTrue(
                    any(failure["code"].startswith("scenario_coordinate") for failure in mutated_report["failures"]),
                    (mutation, mutated_report["failures"]),
                )


if __name__ == "__main__":
    unittest.main()

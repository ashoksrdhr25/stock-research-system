#!/usr/bin/env python3
"""Verify an externally captured provider readback envelope.

This module intentionally has no capture or "create verified readback" command.
It verifies files produced by an external Google Sheets adapter; it cannot prove
provider authenticity, contact Google, or advance a ResearchRun on its own.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "provider-readback-envelope-v1"
CAPTURE_SCHEMA_VERSION = "google-sheets-provider-capture-v1"
REQUEST_SCHEMA_VERSION = "google-sheets-provider-request-v1"
ARTIFACT_KINDS = {"main_sheet", "driver_sheet"}
DRIVER_AUDIT_SCHEMA_VERSION = "business-drivers-workbook-audit-v2"
DRIVER_CONTRACT_SCHEMA_VERSION = "business-drivers-provider-readback-contract-v1"
DRIVER_WORKBOOK_TABS = [
    "Cover",
    "Modules",
    "Driver Inputs",
    "KPI Schedule",
    "Forecast Model",
    "Operating Scenarios",
    "Monitoring",
    "Sources & Audit",
    "Checks",
]
DRIVER_CORE_COORDINATES = {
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
}
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.-]{0,11}$")
GOOGLE_SHEET_URL_RE = re.compile(
    r"^https://docs\.google\.com/spreadsheets/d/([^/?#\s]+)(?:[/?#].*)?$"
)
FORBIDDEN_ADAPTER_RE = re.compile(
    r"(?:local|synthetic|fixture|mock|self[-_ ]?declared|manufactur)", re.I
)


class ReadbackEnvelopeError(ValueError):
    """Raised when an external-provider envelope fails closed."""


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReadbackEnvelopeError(f"{label} is not valid readable JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ReadbackEnvelopeError(f"{label} must be a JSON object")
    return value


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ReadbackEnvelopeError(f"{label} must be a timezone-aware ISO timestamp")
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ReadbackEnvelopeError(f"{label} must be a timezone-aware ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ReadbackEnvelopeError(f"{label} must be a timezone-aware ISO timestamp")
    return parsed


def _relative_capture_path(envelope_path: Path, raw: Any, label: str) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise ReadbackEnvelopeError(f"{label} must be a nonblank relative path")
    relative = Path(raw)
    if relative.is_absolute() or ".." in relative.parts:
        raise ReadbackEnvelopeError(f"{label} must stay beneath the envelope directory")
    parent = envelope_path.parent.resolve()
    unresolved = envelope_path.parent.joinpath(relative)
    # Reject every symlink component, not only a symlink at the final path.
    # Otherwise `captures/request.json` could escape through a symlinked
    # `captures` directory while still looking like a safe relative path.
    cursor = envelope_path.parent
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ReadbackEnvelopeError(f"{label} must not contain a symlink")
    resolved = unresolved.resolve()
    try:
        resolved.relative_to(parent)
    except ValueError as exc:
        raise ReadbackEnvelopeError(
            f"{label} must stay beneath the envelope directory"
        ) from exc
    return resolved


def _nonblank(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReadbackEnvelopeError(f"{label} must be a nonblank string")
    return value.strip()


def _hash(value: Any, label: str) -> str:
    text = _nonblank(value, label)
    if not HEX64_RE.fullmatch(text):
        raise ReadbackEnvelopeError(f"{label} must be a lowercase SHA-256")
    return text


def _sheet_map(capture: dict[str, Any]) -> dict[str, dict[str, Any]]:
    sheets = capture.get("sheets")
    if not isinstance(sheets, list) or not sheets:
        raise ReadbackEnvelopeError("provider capture sheets must be a nonempty array")
    result: dict[str, dict[str, Any]] = {}
    indexes: set[int] = set()
    for index, item in enumerate(sheets):
        if not isinstance(item, dict):
            raise ReadbackEnvelopeError(f"provider capture sheets[{index}] must be an object")
        title = _nonblank(item.get("title"), f"provider capture sheets[{index}].title")
        sheet_index = item.get("index")
        if not isinstance(sheet_index, int) or isinstance(sheet_index, bool) or sheet_index < 0:
            raise ReadbackEnvelopeError(f"provider capture sheets[{index}].index must be a nonnegative integer")
        if title in result or sheet_index in indexes:
            raise ReadbackEnvelopeError("provider capture sheet titles and indexes must be unique")
        cells = item.get("cells")
        if not isinstance(cells, dict):
            raise ReadbackEnvelopeError(f"provider capture sheets[{index}].cells must be an object")
        result[title] = item
        indexes.add(sheet_index)
    return result


def _same(left: Any, right: Any) -> bool:
    if (
        isinstance(left, (int, float))
        and not isinstance(left, bool)
        and isinstance(right, (int, float))
        and not isinstance(right, bool)
    ):
        return math.isfinite(float(left)) and math.isfinite(float(right)) and float(left) == float(right)
    return _canonical_bytes(left) == _canonical_bytes(right)


def _canonical_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _driver_audit_contract(
    audit_path: Path,
    *,
    expected_audit_sha256: str | None,
    expected_run_id: str,
    expected_ticker: str,
    expected_source_workbook_sha256: str | None,
    expected_model_sha256: str | None,
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    """Load the independently supplied local Driver-workbook audit.

    This is the trust anchor for native readback requirements. The provider
    envelope is deliberately forbidden from choosing its own cells or tabs.
    """

    if expected_audit_sha256 is None:
        raise ReadbackEnvelopeError(
            "driver_sheet verification requires an independently supplied Driver workbook audit SHA-256"
        )
    audit_hash = _hash(expected_audit_sha256, "expected Driver workbook audit SHA-256")
    audit_path = audit_path.absolute()
    if audit_path.is_symlink() or not audit_path.is_file():
        raise ReadbackEnvelopeError("expected Driver workbook audit must be a regular readable file")
    if _file_sha256(audit_path) != audit_hash:
        raise ReadbackEnvelopeError("Driver workbook audit SHA-256 does not match the independently supplied file")
    audit = _load_object(audit_path, "Driver workbook audit")
    if audit.get("schemaVersion") != DRIVER_AUDIT_SCHEMA_VERSION or audit.get("pass") is not True:
        raise ReadbackEnvelopeError("Driver workbook audit must be a passing business-drivers-workbook-audit-v2")
    if audit.get("runId") != expected_run_id or audit.get("ticker") != expected_ticker.upper():
        raise ReadbackEnvelopeError("Driver workbook audit identity differs from independently supplied identity")
    source_hash = _hash(audit.get("sourceWorkbookSha256"), "Driver workbook audit sourceWorkbookSha256")
    model_hash = _hash(audit.get("economicModelSha256"), "Driver workbook audit economicModelSha256")
    if audit.get("modelSha256") != model_hash:
        raise ReadbackEnvelopeError("Driver workbook audit model hashes differ")
    if expected_source_workbook_sha256 is None or expected_model_sha256 is None:
        raise ReadbackEnvelopeError(
            "driver_sheet verification requires independently supplied Driver-XLSX and model hashes"
        )
    if model_hash != _hash(expected_model_sha256, "expected modelSha256"):
        raise ReadbackEnvelopeError("Driver workbook audit model differs from independently supplied hash")
    driver_workbook_hash = _hash(audit.get("workbookSha256"), "Driver workbook audit workbookSha256")
    if source_hash != driver_workbook_hash:
        raise ReadbackEnvelopeError(
            "Driver workbook audit sourceWorkbookSha256 must alias the exported Driver XLSX hash"
        )
    if source_hash != _hash(expected_source_workbook_sha256, "expected sourceWorkbookSha256"):
        raise ReadbackEnvelopeError("Driver workbook audit Driver-XLSX hash differs from independently supplied hash")
    contract = audit.get("providerReadbackContract")
    if not isinstance(contract, dict) or contract.get("schemaVersion") != DRIVER_CONTRACT_SCHEMA_VERSION:
        raise ReadbackEnvelopeError("Driver workbook audit lacks its provider readback contract")
    expected_contract_hash = _hash(
        audit.get("providerReadbackContractSha256"),
        "Driver workbook audit providerReadbackContractSha256",
    )
    if _canonical_sha256(contract) != expected_contract_hash:
        raise ReadbackEnvelopeError("Driver workbook audit provider readback contract hash does not recalculate")
    exact_binding = {
        "artifactKind": "driver_sheet",
        "runId": expected_run_id,
        "ticker": expected_ticker.upper(),
        "driverWorkbookSha256": driver_workbook_hash,
        "sourceWorkbookSha256": source_hash,
        "modelSha256": model_hash,
    }
    for key, expected in exact_binding.items():
        if contract.get(key) != expected:
            raise ReadbackEnvelopeError(f"Driver workbook audit provider contract {key} differs")
    tabs = contract.get("tabs")
    cells = contract.get("cells")
    if tabs != DRIVER_WORKBOOK_TABS:
        raise ReadbackEnvelopeError("Driver workbook audit provider contract tab order is not the exact 9-tab contract")
    if not isinstance(cells, list) or not cells:
        raise ReadbackEnvelopeError("Driver workbook audit provider contract cells are empty or invalid")
    coordinates: list[str] = []
    semantic_keys: list[str] = []
    for index, item in enumerate(cells):
        if not isinstance(item, dict):
            raise ReadbackEnvelopeError(f"Driver workbook audit provider contract cells[{index}] is invalid")
        sheet = _nonblank(item.get("sheet"), f"Driver contract cells[{index}].sheet")
        address = _nonblank(item.get("address"), f"Driver contract cells[{index}].address").upper()
        if sheet not in tabs or not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*", address):
            raise ReadbackEnvelopeError(f"Driver workbook audit provider contract cells[{index}] coordinate is invalid")
        if item.get("formulaPolicy") not in {"absent", "exact"}:
            raise ReadbackEnvelopeError(f"Driver workbook audit provider contract cells[{index}].formulaPolicy is invalid")
        if "expectedFormula" not in item or "expectedValue" not in item:
            raise ReadbackEnvelopeError(f"Driver workbook audit provider contract cells[{index}] lacks exact expectations")
        if item.get("formulaPolicy") == "exact" and not (
            isinstance(item.get("expectedFormula"), str) and item["expectedFormula"].startswith("=")
        ):
            raise ReadbackEnvelopeError(f"Driver workbook audit provider contract cells[{index}] formula is invalid")
        if item.get("formulaPolicy") == "absent" and item.get("expectedFormula") is not None:
            raise ReadbackEnvelopeError(f"Driver workbook audit provider contract cells[{index}] must forbid formulas")
        coordinates.append(f"{sheet}!{address}")
        semantic_keys.append(_nonblank(item.get("semanticKey"), f"Driver contract cells[{index}].semanticKey"))
    if len(coordinates) != len(set(coordinates)):
        raise ReadbackEnvelopeError("Driver workbook audit provider contract cells must be unique")
    if len(semantic_keys) != len(set(semantic_keys)):
        raise ReadbackEnvelopeError("Driver workbook audit provider contract semantic keys must be unique")
    if not DRIVER_CORE_COORDINATES <= set(coordinates):
        raise ReadbackEnvelopeError("Driver workbook audit provider contract omits a Cover/hash or visible-check cell")
    if not any(key.startswith("workbook_node:") for key in semantic_keys):
        raise ReadbackEnvelopeError("Driver workbook audit provider contract has no workbook-model nodes")
    if not any(key.startswith("scenario_output:") for key in semantic_keys):
        raise ReadbackEnvelopeError("Driver workbook audit provider contract has no scenario outputs")
    return audit, audit_hash, contract


def verify_envelope(
    envelope_path: Path,
    *,
    expected_run_id: str,
    expected_ticker: str,
    expected_canonical_sha256: str | None = None,
    expected_source_workbook_sha256: str | None = None,
    expected_model_sha256: str | None = None,
    expected_driver_workbook_audit: Path | None = None,
    expected_driver_workbook_audit_sha256: str | None = None,
) -> dict[str, Any]:
    """Verify hashes, chronology, identity, and requested observations.

    Passing proves internal consistency of captured bytes. It does not prove
    that the named adapter actually contacted Google; that trust boundary stays
    with the authenticated external connector or API implementation.
    """

    envelope_path = envelope_path.resolve()
    envelope = _load_object(envelope_path, "envelope")
    if envelope.get("schemaVersion") != SCHEMA_VERSION:
        raise ReadbackEnvelopeError(f"envelope schemaVersion must be {SCHEMA_VERSION}")
    if envelope.get("provider") != "google_sheets":
        raise ReadbackEnvelopeError("envelope provider must be google_sheets")
    artifact_kind = envelope.get("artifactKind")
    if artifact_kind not in ARTIFACT_KINDS:
        raise ReadbackEnvelopeError(f"envelope artifactKind must be one of {sorted(ARTIFACT_KINDS)}")
    captured_at = _timestamp(envelope.get("capturedAt"), "envelope.capturedAt")
    driver_audit: dict[str, Any] | None = None
    driver_audit_hash: str | None = None
    driver_contract: dict[str, Any] | None = None
    if artifact_kind == "driver_sheet":
        if expected_driver_workbook_audit is None:
            raise ReadbackEnvelopeError(
                "driver_sheet verification requires --expected-driver-workbook-audit"
            )
        driver_audit, driver_audit_hash, driver_contract = _driver_audit_contract(
            expected_driver_workbook_audit,
            expected_audit_sha256=expected_driver_workbook_audit_sha256,
            expected_run_id=expected_run_id,
            expected_ticker=expected_ticker,
            expected_source_workbook_sha256=expected_source_workbook_sha256,
            expected_model_sha256=expected_model_sha256,
        )

    capture_meta = envelope.get("capture")
    if not isinstance(capture_meta, dict):
        raise ReadbackEnvelopeError("envelope.capture must be an object")
    if capture_meta.get("origin") != "external_provider_adapter":
        raise ReadbackEnvelopeError(
            "envelope.capture.origin must be external_provider_adapter; local attestations are forbidden"
        )
    adapter_id = _nonblank(capture_meta.get("adapterId"), "envelope.capture.adapterId")
    if FORBIDDEN_ADAPTER_RE.search(adapter_id):
        raise ReadbackEnvelopeError("envelope.capture.adapterId may not describe local, synthetic, or mock evidence")
    request_id = _nonblank(capture_meta.get("providerRequestId"), "envelope.capture.providerRequestId")

    request_path = _relative_capture_path(envelope_path, capture_meta.get("requestPath"), "envelope.capture.requestPath")
    response_path = _relative_capture_path(envelope_path, capture_meta.get("responsePath"), "envelope.capture.responsePath")
    if request_path == response_path:
        raise ReadbackEnvelopeError("request and response capture paths must be distinct")
    request_hash = _hash(capture_meta.get("requestSha256"), "envelope.capture.requestSha256")
    response_hash = _hash(capture_meta.get("responseSha256"), "envelope.capture.responseSha256")
    if _file_sha256(request_path) != request_hash:
        raise ReadbackEnvelopeError("request capture SHA-256 does not match the envelope")
    if _file_sha256(response_path) != response_hash:
        raise ReadbackEnvelopeError("response capture SHA-256 does not match the envelope")

    request = _load_object(request_path, "provider request capture")
    response = _load_object(response_path, "provider response capture")
    if request.get("schemaVersion") != REQUEST_SCHEMA_VERSION:
        raise ReadbackEnvelopeError(f"provider request schemaVersion must be {REQUEST_SCHEMA_VERSION}")
    if response.get("schemaVersion") != CAPTURE_SCHEMA_VERSION:
        raise ReadbackEnvelopeError(f"provider response schemaVersion must be {CAPTURE_SCHEMA_VERSION}")
    for label, value in (("request", request), ("response", response)):
        if value.get("provider") != "google_sheets":
            raise ReadbackEnvelopeError(f"provider {label} must identify google_sheets")
        if value.get("providerRequestId") != request_id:
            raise ReadbackEnvelopeError(f"provider {label} request ID differs from the envelope")
    requested_at = _timestamp(request.get("requestedAt"), "provider request requestedAt")
    response_at = _timestamp(response.get("capturedAt"), "provider response capturedAt")
    if requested_at > response_at or response_at != captured_at:
        raise ReadbackEnvelopeError("provider capture chronology does not match the envelope")

    binding = envelope.get("binding")
    if not isinstance(binding, dict):
        raise ReadbackEnvelopeError("envelope.binding must be an object")
    run_id = _nonblank(binding.get("runId"), "envelope.binding.runId")
    ticker = _nonblank(binding.get("ticker"), "envelope.binding.ticker").upper()
    if run_id != expected_run_id:
        raise ReadbackEnvelopeError("envelope run ID differs from the independently supplied expected run ID")
    if ticker != expected_ticker.upper() or not TICKER_RE.fullmatch(ticker):
        raise ReadbackEnvelopeError("envelope ticker differs from the independently supplied expected ticker")

    spreadsheet_id = _nonblank(response.get("spreadsheetId"), "provider response spreadsheetId")
    spreadsheet_url = _nonblank(response.get("spreadsheetUrl"), "provider response spreadsheetUrl")
    url_match = GOOGLE_SHEET_URL_RE.fullmatch(spreadsheet_url)
    if not url_match or url_match.group(1) != spreadsheet_id:
        raise ReadbackEnvelopeError("provider response URL and spreadsheet ID do not agree")
    if response.get("mimeType") != "application/vnd.google-apps.spreadsheet":
        raise ReadbackEnvelopeError("provider response must identify a native Google Sheet")
    if request.get("spreadsheetId") != spreadsheet_id:
        raise ReadbackEnvelopeError("provider request and response spreadsheet IDs differ")
    if binding.get("spreadsheetId") != spreadsheet_id or binding.get("spreadsheetUrl") != spreadsheet_url:
        raise ReadbackEnvelopeError("envelope spreadsheet binding differs from the provider response")

    expected_hashes = {
        "canonicalResearchSha256": expected_canonical_sha256,
        "sourceWorkbookSha256": expected_source_workbook_sha256,
        "modelSha256": expected_model_sha256,
    }
    for key, expected in expected_hashes.items():
        if expected is None:
            continue
        expected = _hash(expected, f"expected {key}")
        actual = _hash(binding.get(key), f"envelope.binding.{key}")
        if actual != expected:
            raise ReadbackEnvelopeError(f"envelope {key} differs from the independently supplied expected hash")
    if artifact_kind == "main_sheet" and (
        expected_canonical_sha256 is None or expected_source_workbook_sha256 is None
    ):
        raise ReadbackEnvelopeError("main_sheet verification requires expected canonical and source-workbook hashes")
    if artifact_kind == "driver_sheet" and expected_model_sha256 is None:
        raise ReadbackEnvelopeError("driver_sheet verification requires an expected model hash")
    if artifact_kind == "driver_sheet":
        assert driver_audit is not None
        if binding.get("sourceWorkbookSha256") != driver_audit.get("workbookSha256"):
            raise ReadbackEnvelopeError(
                "driver_sheet sourceWorkbookSha256 must alias the independently audited Driver XLSX hash"
            )
        if binding.get("modelSha256") != driver_audit.get("economicModelSha256"):
            raise ReadbackEnvelopeError(
                "driver_sheet modelSha256 differs from the independently audited economic model"
            )
        driver_binding_hashes = {
            "driverWorkbookSha256": driver_audit.get("workbookSha256"),
            "driverWorkbookAuditSha256": driver_audit_hash,
            "providerReadbackContractSha256": driver_audit.get("providerReadbackContractSha256"),
        }
        for key, expected in driver_binding_hashes.items():
            actual = _hash(binding.get(key), f"envelope.binding.{key}")
            if actual != expected:
                raise ReadbackEnvelopeError(
                    f"envelope {key} differs from the independently audited Driver workbook"
                )

    requirements = envelope.get("requirements")
    if not isinstance(requirements, dict):
        raise ReadbackEnvelopeError("envelope.requirements must be an object")
    expected_tabs = requirements.get("tabs")
    if not isinstance(expected_tabs, list) or not expected_tabs or any(
        not isinstance(item, str) or not item.strip() for item in expected_tabs
    ):
        raise ReadbackEnvelopeError("envelope.requirements.tabs must be a nonempty string array")
    if len(set(expected_tabs)) != len(expected_tabs):
        raise ReadbackEnvelopeError("envelope.requirements.tabs must be unique")
    if artifact_kind == "driver_sheet":
        assert driver_contract is not None
        if requirements != {"tabs": driver_contract.get("tabs"), "cells": driver_contract.get("cells")}:
            raise ReadbackEnvelopeError(
                "driver_sheet envelope requirements differ from the independently audited workbook contract"
            )
    sheets = _sheet_map(response)
    ordered_tabs = [title for title, _ in sorted(sheets.items(), key=lambda pair: pair[1]["index"])]
    if ordered_tabs != expected_tabs:
        raise ReadbackEnvelopeError("captured Google Sheet tab order differs from requirements")

    cell_requirements = requirements.get("cells", [])
    if not isinstance(cell_requirements, list):
        raise ReadbackEnvelopeError("envelope.requirements.cells must be an array")
    checked_cells: list[str] = []
    for index, item in enumerate(cell_requirements):
        if not isinstance(item, dict):
            raise ReadbackEnvelopeError(f"envelope.requirements.cells[{index}] must be an object")
        sheet_title = _nonblank(item.get("sheet"), f"requirements.cells[{index}].sheet")
        address = _nonblank(item.get("address"), f"requirements.cells[{index}].address").upper()
        if not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*", address):
            raise ReadbackEnvelopeError(f"requirements.cells[{index}].address must be one A1 cell")
        if sheet_title not in sheets:
            raise ReadbackEnvelopeError(f"required cell references missing sheet {sheet_title}")
        cell_value = sheets[sheet_title]["cells"].get(address)
        if not isinstance(cell_value, dict):
            raise ReadbackEnvelopeError(f"provider capture is missing {sheet_title}!{address}")
        formula_policy = item.get("formulaPolicy")
        if formula_policy == "exact" and not (
            isinstance(cell_value.get("formula"), str) and cell_value["formula"].startswith("=")
        ):
            raise ReadbackEnvelopeError(f"provider capture {sheet_title}!{address} lacks a formula")
        if formula_policy == "absent" and cell_value.get("formula") is not None:
            raise ReadbackEnvelopeError(f"provider capture {sheet_title}!{address} must remain a literal")
        if formula_policy not in {None, "exact", "absent"}:
            raise ReadbackEnvelopeError(f"requirements.cells[{index}].formulaPolicy is invalid")
        if item.get("formulaRequired") is True and not (
            isinstance(cell_value.get("formula"), str) and cell_value["formula"].startswith("=")
        ):
            raise ReadbackEnvelopeError(f"provider capture {sheet_title}!{address} lacks a formula")
        if "expectedFormula" in item and cell_value.get("formula") != item.get("expectedFormula"):
            raise ReadbackEnvelopeError(f"provider capture {sheet_title}!{address} formula differs")
        if "expectedValue" in item and not _same(cell_value.get("value"), item.get("expectedValue")):
            raise ReadbackEnvelopeError(f"provider capture {sheet_title}!{address} value differs")
        checked_cells.append(f"{sheet_title}!{address}")
    if artifact_kind == "driver_sheet":
        captured_cells = [
            f"{sheet_title}!{address.upper()}"
            for sheet_title, sheet in sorted(sheets.items(), key=lambda pair: pair[1]["index"])
            for address in sheet["cells"]
        ]
        if len(captured_cells) != len(checked_cells) or set(captured_cells) != set(checked_cells):
            raise ReadbackEnvelopeError(
                "driver_sheet provider capture cells differ from the exact audited requirement set"
            )

    return {
        "schemaVersion": "provider-readback-verification-v1",
        "ok": True,
        "artifactKind": artifact_kind,
        "provider": "google_sheets",
        "runId": run_id,
        "ticker": ticker,
        "spreadsheetId": spreadsheet_id,
        "spreadsheetUrl": spreadsheet_url,
        "capturedAt": response.get("capturedAt"),
        "requestSha256": request_hash,
        "responseSha256": response_hash,
        "canonicalResearchSha256": binding.get("canonicalResearchSha256"),
        "sourceWorkbookSha256": binding.get("sourceWorkbookSha256"),
        "sourceWorkbookSha256Meaning": (
            "exported_9_tab_driver_xlsx_byte_sha256" if artifact_kind == "driver_sheet" else None
        ),
        "modelSha256": binding.get("modelSha256"),
        "driverWorkbookSha256": driver_audit.get("workbookSha256") if driver_audit else None,
        "driverWorkbookAuditSha256": driver_audit_hash,
        "providerReadbackContractSha256": (
            driver_audit.get("providerReadbackContractSha256") if driver_audit else None
        ),
        "tabOrder": ordered_tabs,
        "checkedCells": checked_cells,
        "trustBoundary": "external_capture_structural_integrity_only",
        "providerAuthenticityProvenByThisTool": False,
        "authorizesResearchRunTransitionByItself": False,
    }


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("envelope", type=Path)
    parser.add_argument("--expected-run-id", required=True)
    parser.add_argument("--expected-ticker", required=True)
    parser.add_argument("--expected-canonical-sha256")
    parser.add_argument("--expected-source-workbook-sha256")
    parser.add_argument("--expected-model-sha256")
    parser.add_argument("--expected-driver-workbook-audit", type=Path)
    parser.add_argument("--expected-driver-workbook-audit-sha256")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = verify_envelope(
            args.envelope,
            expected_run_id=args.expected_run_id,
            expected_ticker=args.expected_ticker,
            expected_canonical_sha256=args.expected_canonical_sha256,
            expected_source_workbook_sha256=args.expected_source_workbook_sha256,
            expected_model_sha256=args.expected_model_sha256,
            expected_driver_workbook_audit=args.expected_driver_workbook_audit,
            expected_driver_workbook_audit_sha256=args.expected_driver_workbook_audit_sha256,
        )
    except (OSError, ReadbackEnvelopeError, json.JSONDecodeError) as exc:
        result = {
            "schemaVersion": "provider-readback-verification-v1",
            "ok": False,
            "errors": [str(exc)],
            "trustBoundary": "external_capture_structural_integrity_only",
            "providerAuthenticityProvenByThisTool": False,
            "authorizesResearchRunTransitionByItself": False,
        }
    if args.output:
        _write_json(args.output, result)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

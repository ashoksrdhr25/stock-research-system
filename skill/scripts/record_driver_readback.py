#!/usr/bin/env python3
"""Bind verified external Driver-Sheet evidence into packet and run artifacts.

This command consumes a successful ``provider_readback.py`` verification. It
does not capture provider evidence, prove adapter authenticity, or transition a
ResearchRun. Optional ``--apply-manifest`` uses ``research_run.py update`` for
the bounded artifact/metadata patch only.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from business_drivers import (
    derive_delivery_binding_sha256,
    derive_economic_model_sha256,
)
from canonical_packet import (
    normalize_canonical_packet,
    validate_canonical_packet,
    write_canonical_packet,
)


SCRIPT_DIR = Path(__file__).resolve().parent
RESEARCH_RUN_TOOL = SCRIPT_DIR / "research_run.py"
HEX64_RE = re.compile(r"^[a-f0-9]{64}$")
GOOGLE_SHEET_RE = re.compile(
    r"^https://docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]+)(?:/[^?#]*)?(?:\?[^#]*)?(?:#.*)?$"
)
DRIVER_TABS = [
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
DRIVER_CORE_CELLS = {
    "Cover!B5", "Cover!B6", "Cover!B7", "Cover!B8", "Cover!B16",
    "Checks!C5", "Checks!C6", "Checks!C7", "Checks!C8", "Checks!C9",
}


class DriverReadbackBindingError(ValueError):
    pass


def _load(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DriverReadbackBindingError(f"{label} is not valid readable JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise DriverReadbackBindingError(f"{label} must be a JSON object")
    return value


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_to_manifest(manifest_path: Path, artifact_path: Path) -> str:
    try:
        relative = artifact_path.resolve().relative_to(manifest_path.resolve().parent)
    except ValueError as exc:
        raise DriverReadbackBindingError(
            f"artifact {artifact_path} must stay beneath the manifest directory"
        ) from exc
    return relative.as_posix()


def bind_driver_readback(
    packet: dict[str, Any],
    verification: dict[str, Any],
    manifest: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    if verification.get("schemaVersion") != "provider-readback-verification-v1" or verification.get("ok") is not True:
        raise DriverReadbackBindingError("provider verification must be a successful provider-readback-verification-v1")
    if verification.get("artifactKind") != "driver_sheet" or verification.get("provider") != "google_sheets":
        raise DriverReadbackBindingError("provider verification must cover a Google driver_sheet")
    if verification.get("providerAuthenticityProvenByThisTool") is not False:
        raise DriverReadbackBindingError("provider verification trust-boundary flag is missing")
    if verification.get("authorizesResearchRunTransitionByItself") is not False:
        raise DriverReadbackBindingError("provider verification may not authorize a run transition")
    for key in ("runId", "ticker"):
        if verification.get(key) != manifest.get(key) or packet.get(key) != manifest.get(key):
            raise DriverReadbackBindingError(f"{key} differs across packet, manifest, and provider verification")
    if packet.get("packetVersion") != "1.9":
        raise DriverReadbackBindingError("Driver delivery binding requires canonical packetVersion 1.9")
    if manifest.get("status") == "complete":
        raise DriverReadbackBindingError("completed ResearchRun manifests are immutable")
    business_drivers = packet.get("businessDrivers")
    if not isinstance(business_drivers, dict) or business_drivers.get("modelVersion") != "business-drivers-v2":
        raise DriverReadbackBindingError("packet must contain business-drivers-v2")
    economic_hash = derive_economic_model_sha256(business_drivers)
    if business_drivers.get("modelSha256") != economic_hash or business_drivers.get("economicModelSha256") != economic_hash:
        raise DriverReadbackBindingError("canonical Business Drivers economic hash does not recalculate")
    if verification.get("modelSha256") != economic_hash:
        raise DriverReadbackBindingError("provider verification modelSha256 differs from the economic model")
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict):
        raise DriverReadbackBindingError("manifest.artifacts is required")
    driver_workbook_ref = artifacts.get("driverWorkbook")
    driver_audit_ref = artifacts.get("driverWorkbookAudit")
    for label, ref in (
        ("driverWorkbook", driver_workbook_ref),
        ("driverWorkbookAudit", driver_audit_ref),
    ):
        if not isinstance(ref, dict) or not isinstance(ref.get("sha256"), str) or not HEX64_RE.fullmatch(ref["sha256"]):
            raise DriverReadbackBindingError(f"manifest artifact {label} with a lowercase SHA-256 is required")
    if verification.get("sourceWorkbookSha256") != driver_workbook_ref["sha256"]:
        raise DriverReadbackBindingError("provider verification source workbook differs from manifest artifacts.driverWorkbook")
    if verification.get("driverWorkbookSha256") != driver_workbook_ref["sha256"]:
        raise DriverReadbackBindingError("provider verification Driver workbook differs from manifest artifacts.driverWorkbook")
    if verification.get("driverWorkbookAuditSha256") != driver_audit_ref["sha256"]:
        raise DriverReadbackBindingError("provider verification Driver audit differs from manifest artifacts.driverWorkbookAudit")
    contract_hash = verification.get("providerReadbackContractSha256")
    if not isinstance(contract_hash, str) or not HEX64_RE.fullmatch(contract_hash):
        raise DriverReadbackBindingError("provider verification providerReadbackContractSha256 is required")
    if driver_audit_ref.get("providerReadbackContractSha256") != contract_hash:
        raise DriverReadbackBindingError("provider verification contract differs from manifest artifacts.driverWorkbookAudit")
    tab_order = verification.get("tabOrder")
    if tab_order != DRIVER_TABS:
        raise DriverReadbackBindingError("provider verification tabOrder differs from the exact Driver workbook order")
    checked_cells = verification.get("checkedCells")
    if not isinstance(checked_cells, list) or not checked_cells or any(
        not isinstance(item, str) or not item for item in checked_cells
    ) or len(checked_cells) != len(set(checked_cells)):
        raise DriverReadbackBindingError("provider verification checkedCells must be a nonempty unique array")
    if not DRIVER_CORE_CELLS <= set(checked_cells):
        raise DriverReadbackBindingError("provider verification checkedCells omit a required Driver identity or check cell")
    if not any(item.startswith("Forecast Model!E") for item in checked_cells):
        raise DriverReadbackBindingError("provider verification checkedCells omit workbook-model cells")
    if not any(item.startswith("Operating Scenarios!E") for item in checked_cells):
        raise DriverReadbackBindingError("provider verification checkedCells omit scenario-output cells")
    source_workbook_sha = verification.get("sourceWorkbookSha256")
    if not isinstance(source_workbook_sha, str) or not HEX64_RE.fullmatch(source_workbook_sha):
        raise DriverReadbackBindingError("provider verification sourceWorkbookSha256 is required")
    readback_sha = verification.get("responseSha256")
    if not isinstance(readback_sha, str) or not HEX64_RE.fullmatch(readback_sha):
        raise DriverReadbackBindingError("provider verification responseSha256 is required")
    spreadsheet_id = verification.get("spreadsheetId")
    spreadsheet_url = verification.get("spreadsheetUrl")
    url_match = GOOGLE_SHEET_RE.fullmatch(spreadsheet_url) if isinstance(spreadsheet_url, str) else None
    if not isinstance(spreadsheet_id, str) or not spreadsheet_id or url_match is None or url_match.group(1) != spreadsheet_id:
        raise DriverReadbackBindingError("provider verification Google Sheet ID and URL do not agree")
    captured_at = verification.get("capturedAt")
    if not isinstance(captured_at, str) or not captured_at.endswith("Z"):
        raise DriverReadbackBindingError("provider verification capturedAt must be a UTC timestamp")
    try:
        datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DriverReadbackBindingError("provider verification capturedAt must be a UTC timestamp") from exc
    delivery_binding = {
        "economicModelSha256": economic_hash,
        "spreadsheetId": spreadsheet_id,
        "googleSheetUrl": spreadsheet_url,
        "verifiedAt": captured_at,
        "readbackSha256": readback_sha,
        "sourceWorkbookSha256": source_workbook_sha,
    }
    if any(not isinstance(delivery_binding.get(key), str) or not delivery_binding[key] for key in delivery_binding):
        raise DriverReadbackBindingError("provider verification lacks a required Driver delivery binding field")
    updated = copy.deepcopy(packet)
    updated_drivers = updated["businessDrivers"]
    updated_drivers.pop("googleSheetUrl", None)
    updated_drivers["deliveryBinding"] = delivery_binding
    updated_drivers["deliveryBindingSha256"] = derive_delivery_binding_sha256(updated_drivers)
    readback = {
        **copy.deepcopy(verification),
        "schemaVersion": "driver-sheet-readback-v2",
        "nativeGoogleSheet": True,
        "economicModelSha256": economic_hash,
        "sourceWorkbookSha256Meaning": "exported_9_tab_driver_xlsx_byte_sha256",
        "deliveryBindingSha256": updated_drivers["deliveryBindingSha256"],
        "readbackSha256": readback_sha,
    }
    return updated, readback


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--canonical", type=Path, required=True)
    parser.add_argument("--verification", type=Path, required=True)
    parser.add_argument("--canonical-output", type=Path, required=True)
    parser.add_argument("--readback-output", type=Path, required=True)
    parser.add_argument("--patch-output", type=Path, required=True)
    parser.add_argument("--apply-manifest", action="store_true")
    args = parser.parse_args()
    try:
        manifest_path = args.manifest.resolve()
        manifest = _load(manifest_path, "manifest")
        if manifest.get("status") == "complete":
            raise DriverReadbackBindingError("completed ResearchRun manifests are immutable")
        packet, readback = bind_driver_readback(
            _load(args.canonical.resolve(), "canonical packet"),
            _load(args.verification.resolve(), "provider verification"),
            manifest,
        )
        normalized = normalize_canonical_packet(packet)
        errors = validate_canonical_packet(normalized)
        if errors:
            raise DriverReadbackBindingError("updated canonical packet failed: " + "; ".join(errors))
        canonical_output = args.canonical_output.resolve()
        readback_output = args.readback_output.resolve()
        patch_output = args.patch_output.resolve()
        canonical_sha = write_canonical_packet(canonical_output, normalized)
        _write_json(readback_output, readback)
        readback_file_sha = _sha256_file(readback_output)
        drivers = normalized["businessDrivers"]
        patch = {
            "artifacts": {
                "canonicalPacket": {
                    "path": _relative_to_manifest(manifest_path, canonical_output),
                    "sha256": canonical_sha,
                    "ticker": manifest["ticker"],
                    "schemaVersion": "canonical-research-packet-v1",
                    "packetVersion": normalized["packetVersion"],
                },
                "driverSheetReadback": {
                    "path": _relative_to_manifest(manifest_path, readback_output),
                    "sha256": readback_file_sha,
                    "ticker": manifest["ticker"],
                    "schemaVersion": "driver-sheet-readback-v2",
                },
            },
            "sites": {
                "driversSpreadsheetId": readback["spreadsheetId"],
                "driversSheetUrl": readback["spreadsheetUrl"],
                "driversSheetVerifiedAt": readback["capturedAt"],
                "driversEconomicModelSha256": readback["economicModelSha256"],
                "driversDeliveryBindingSha256": readback["deliveryBindingSha256"],
                "driversReadbackSha256": readback["readbackSha256"],
                "driversSourceWorkbookSha256": readback["sourceWorkbookSha256"],
            },
        }
        _write_json(patch_output, patch)
        if args.apply_manifest:
            result = subprocess.run(
                [sys.executable, str(RESEARCH_RUN_TOOL), "update", str(manifest_path), "--patch", str(patch_output)],
                cwd=SCRIPT_DIR.parent.parent,
                check=False,
            )
            if result.returncode:
                return result.returncode
        print(json.dumps({
            "ok": True,
            "canonicalOutput": str(canonical_output),
            "canonicalSha256": canonical_sha,
            "driverSheetReadback": str(readback_output),
            "driverSheetReadbackSha256": readback_file_sha,
            "manifestPatch": str(patch_output),
            "manifestPatched": args.apply_manifest,
            "runTransitioned": False,
            "providerAuthenticityProvenByThisCommand": False,
            "nextAction": "Review adapter authenticity and the generated patch, finish local artifacts, then use the ResearchRun state machine; this command never advances a stage.",
        }, indent=2))
        return 0
    except (OSError, ValueError, DriverReadbackBindingError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate the packet-v1.9 analysis-coverage ledger without inventing gaps."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


COVERAGE_KEYS = (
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
DISPOSITION_KEYS = {
    "status",
    "materiality",
    "rationale",
    "sourceIds",
    "knownOmissions",
    "readerImplication",
}
STATUSES = {
    "complete",
    "partial_with_explicit_gaps",
    "insufficient_disclosure",
    "not_applicable",
}
MATERIALITIES = {"material", "supporting", "not_material"}


def _version_tuple(value: Any) -> tuple[int, ...]:
    if not isinstance(value, str) or not re.fullmatch(r"\d+(?:\.\d+){1,2}", value):
        return (0,)
    return tuple(int(part) for part in value.split("."))


def coverage_required(packet: dict[str, Any]) -> bool:
    return _version_tuple(packet.get("packetVersion")) >= (1, 9)


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _string_array(value: Any, *, nonempty: bool) -> bool:
    return (
        isinstance(value, list)
        and (bool(value) or not nonempty)
        and all(_nonblank(item) for item in value)
        and len(value) == len(set(value))
    )


METADATA_KEYS = {
    "schemaVersion", "version", "asOfDate", "dataQuality", "status", "headline",
    "summary", "evidenceBoundary", "methodology", "sampleDescription", "notes",
}


def _has_content(value: Any, key: str = "") -> bool:
    if isinstance(value, dict):
        return any(
            _has_content(item, child_key)
            for child_key, item in value.items()
            if child_key not in METADATA_KEYS
        )
    if isinstance(value, list):
        return any(_has_content(item) for item in value)
    if isinstance(value, str):
        return bool(value.strip()) and key not in METADATA_KEYS
    return value is not None


def _legacy_family_present(packet: dict[str, Any], family: str) -> bool:
    if family == "financials":
        return _has_content(packet.get("financialHistory"))
    if family == "earnings_catalysts":
        return _has_content(packet.get("earningsTracker"))
    if family == "balance_sheet":
        return _has_content(packet.get("balanceSheetDebt"))
    if family == "market_landscape":
        return _has_content(packet.get("marketLandscape"))
    if family == "competition":
        gtm = packet.get("gtmMarket") if isinstance(packet.get("gtmMarket"), dict) else {}
        return _has_content(packet.get("competitivePosition")) or _has_content(gtm.get("competitiveAlternatives"))
    if family == "game_theory":
        return _has_content(packet.get("gameTheory"))
    if family == "social_customer_evidence":
        gtm = packet.get("gtmMarket") if isinstance(packet.get("gtmMarket"), dict) else {}
        sentiment = gtm.get("sentiment") if isinstance(gtm.get("sentiment"), dict) else {}
        return _has_content(packet.get("socialSignals")) or _has_content(sentiment.get("observations"))
    if family == "business_drivers":
        return _has_content(packet.get("businessDrivers"))
    if family == "gtm":
        return _has_content(packet.get("gtmMarket"))
    if family == "leadership":
        return _has_content(packet.get("leadershipExecution"))
    return False


def validate_analysis_coverage(packet: dict[str, Any]) -> list[str]:
    """Return deterministic errors for a packet's analysisCoverage object."""

    errors: list[str] = []
    coverage = packet.get("analysisCoverage")
    if coverage is None:
        if coverage_required(packet):
            return ["analysisCoverage is required for packetVersion 1.9+"]
        return []
    if not isinstance(coverage, dict):
        return ["analysisCoverage must be an object"]
    keys = set(coverage)
    expected = set(COVERAGE_KEYS)
    if keys != expected:
        errors.append(
            "analysisCoverage must contain exactly the required families; "
            f"missing={sorted(expected - keys)}, extra={sorted(keys - expected)}"
        )

    source_rows = packet.get("sources")
    source_ids = {
        item.get("id")
        for item in source_rows
        if isinstance(item, dict) and _nonblank(item.get("id"))
    } if isinstance(source_rows, list) else set()

    for family in COVERAGE_KEYS:
        value = coverage.get(family)
        path = f"analysisCoverage.{family}"
        if not isinstance(value, dict):
            errors.append(f"{path} must be an object")
            continue
        if set(value) != DISPOSITION_KEYS:
            errors.append(
                f"{path} must contain exactly {sorted(DISPOSITION_KEYS)}; "
                f"missing={sorted(DISPOSITION_KEYS - set(value))}, extra={sorted(set(value) - DISPOSITION_KEYS)}"
            )
        status = value.get("status")
        materiality = value.get("materiality")
        if status not in STATUSES:
            errors.append(f"{path}.status must be one of {sorted(STATUSES)}")
        if materiality not in MATERIALITIES:
            errors.append(f"{path}.materiality must be one of {sorted(MATERIALITIES)}")
        for key in ("rationale", "readerImplication"):
            if not _nonblank(value.get(key)):
                errors.append(f"{path}.{key} must be a nonblank string")
        if not _string_array(value.get("sourceIds"), nonempty=False):
            errors.append(f"{path}.sourceIds must be a unique string array")
            disposition_source_ids: list[str] = []
        else:
            disposition_source_ids = value.get("sourceIds", [])
            unresolved = sorted(set(disposition_source_ids) - source_ids)
            if unresolved:
                errors.append(f"{path}.sourceIds contains unresolved IDs: {unresolved}")
        if not _string_array(value.get("knownOmissions"), nonempty=False):
            errors.append(f"{path}.knownOmissions must be a unique string array")
            omissions: list[str] = []
        else:
            omissions = value.get("knownOmissions", [])

        if status == "complete":
            if materiality == "not_material":
                errors.append(f"{path}.materiality may not be not_material when status is complete")
            if not disposition_source_ids:
                errors.append(f"{path}.sourceIds must be nonempty when status is complete")
            if omissions:
                errors.append(f"{path}.knownOmissions must be empty when status is complete")
        elif status == "partial_with_explicit_gaps":
            if materiality == "not_material":
                errors.append(f"{path}.materiality may not be not_material when status is partial_with_explicit_gaps")
            if not disposition_source_ids or not omissions:
                errors.append(f"{path} partial coverage requires sourceIds and knownOmissions")
        elif status == "insufficient_disclosure":
            if materiality == "not_material":
                errors.append(f"{path}.materiality may not be not_material when status is insufficient_disclosure")
            if not disposition_source_ids or not omissions:
                errors.append(f"{path} insufficient disclosure requires sourceIds and knownOmissions")
        elif status == "not_applicable":
            if materiality != "not_material":
                errors.append(f"{path}.materiality must be not_material when status is not_applicable")
            if omissions:
                errors.append(f"{path}.knownOmissions must be empty when status is not_applicable")
            if _legacy_family_present(packet, family):
                errors.append(f"{path} is not_applicable but its canonical research family is populated")

        if status in {"complete", "partial_with_explicit_gaps"} and not _legacy_family_present(packet, family):
            errors.append(f"{path} claims populated coverage but its canonical research family is absent or empty")

    return errors


def coverage_inventory(packet: dict[str, Any]) -> dict[str, Any]:
    """Report structural presence only; never assign analytical dispositions."""

    return {
        "schemaVersion": "analysis-coverage-inventory-v1",
        "packetVersion": packet.get("packetVersion"),
        "coverageRequired": coverage_required(packet),
        "families": {
            family: {"canonicalPayloadPresent": _legacy_family_present(packet, family)}
            for family in COVERAGE_KEYS
        },
        "note": (
            "Presence is not a completeness judgment. A reviewer must supply every "
            "status, rationale, omission, implication, and source binding."
        ),
    }


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("packet must be a JSON object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate")
    validate.add_argument("packet", type=Path)
    inventory = subparsers.add_parser("inventory")
    inventory.add_argument("packet", type=Path)
    args = parser.parse_args()
    try:
        packet = _load(args.packet)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, indent=2))
        return 2
    if args.command == "inventory":
        print(json.dumps(coverage_inventory(packet), indent=2, sort_keys=True))
        return 0
    errors = validate_analysis_coverage(packet)
    print(json.dumps({"ok": not errors, "errorCount": len(errors), "errors": errors}, indent=2, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

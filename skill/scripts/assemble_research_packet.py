#!/usr/bin/env python3
"""Deterministically assemble named research fragments into one draft packet.

Fragments are JSON objects with an explicit schema, packet identity, and
top-level payload. The assembler rejects overlapping payload keys instead of
silently choosing a winner. Canonical normalization and validation remain a
separate required step through ``canonical_packet.py``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from analysis_coverage import validate_analysis_coverage


FRAGMENT_SCHEMA_VERSION = "research-fragment-v1"
ASSEMBLY_SCHEMA_VERSION = "research-packet-assembly-v1"
IDENTITY_KEYS = ("runId", "ticker", "company", "researchDate", "marketDataDate")
RESERVED_PAYLOAD_KEYS = {"schemaVersion", "packetVersion", *IDENTITY_KEYS}
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.-]{0,11}$")


class AssemblyError(ValueError):
    """Raised when fragments cannot be safely assembled."""


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _load_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AssemblyError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise AssemblyError(f"{path}: fragment must be a JSON object")
    return value


def _nonblank(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AssemblyError(f"{path} must be a nonblank string")
    return value.strip()


def _fragment(path: Path) -> dict[str, Any]:
    value = _load_object(path)
    if set(value) != {"schemaVersion", "fragmentId", "identity", "payload"}:
        raise AssemblyError(
            f"{path}: fragment must contain exactly schemaVersion, fragmentId, identity, and payload"
        )
    if value.get("schemaVersion") != FRAGMENT_SCHEMA_VERSION:
        raise AssemblyError(f"{path}: schemaVersion must be {FRAGMENT_SCHEMA_VERSION}")
    fragment_id = _nonblank(value.get("fragmentId"), f"{path}.fragmentId")
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", fragment_id):
        raise AssemblyError(f"{path}.fragmentId must be a stable lowercase identifier")
    identity = value.get("identity")
    if not isinstance(identity, dict) or set(identity) != set(IDENTITY_KEYS):
        raise AssemblyError(f"{path}.identity must contain exactly {list(IDENTITY_KEYS)}")
    for key in IDENTITY_KEYS:
        identity[key] = _nonblank(identity.get(key), f"{path}.identity.{key}")
    identity["ticker"] = identity["ticker"].upper()
    if not TICKER_RE.fullmatch(identity["ticker"]):
        raise AssemblyError(f"{path}.identity.ticker is invalid")
    payload = value.get("payload")
    if not isinstance(payload, dict) or not payload:
        raise AssemblyError(f"{path}.payload must be a nonempty object")
    reserved = sorted(set(payload) & RESERVED_PAYLOAD_KEYS)
    if reserved:
        raise AssemblyError(f"{path}.payload contains reserved identity keys: {reserved}")
    return value


def assemble_fragments(paths: list[Path], *, packet_version: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if not paths:
        raise AssemblyError("at least one --fragment is required")
    fragments = [_fragment(path.resolve()) for path in paths]
    fragment_ids = [item["fragmentId"] for item in fragments]
    if len(fragment_ids) != len(set(fragment_ids)):
        raise AssemblyError("fragmentId values must be unique")
    identity = fragments[0]["identity"]
    for fragment in fragments[1:]:
        if _canonical_bytes(fragment["identity"]) != _canonical_bytes(identity):
            raise AssemblyError(
                f"fragment {fragment['fragmentId']} identity differs from the first fragment"
            )

    packet: dict[str, Any] = {
        "schemaVersion": "canonical-research-packet-v1",
        "packetVersion": packet_version,
        **identity,
    }
    owners: dict[str, str] = {}
    fragment_records: list[dict[str, Any]] = []
    for fragment in sorted(fragments, key=lambda item: item["fragmentId"]):
        fragment_hash = _sha256(fragment)
        fragment_records.append(
            {
                "fragmentId": fragment["fragmentId"],
                "sha256": fragment_hash,
                "payloadKeys": sorted(fragment["payload"]),
            }
        )
        for key in sorted(fragment["payload"]):
            if key in owners:
                raise AssemblyError(
                    f"top-level payload key {key!r} is owned by both {owners[key]!r} and {fragment['fragmentId']!r}"
                )
            owners[key] = fragment["fragmentId"]
            packet[key] = fragment["payload"][key]

    coverage_errors = validate_analysis_coverage(packet)
    if coverage_errors:
        raise AssemblyError("analysis coverage failed: " + "; ".join(coverage_errors))
    assembly = {
        "schemaVersion": ASSEMBLY_SCHEMA_VERSION,
        "packetVersion": packet_version,
        "identity": identity,
        "fragments": fragment_records,
        "payloadOwners": {key: owners[key] for key in sorted(owners)},
        "draftPacketSha256": _sha256(packet),
        "canonicalValidationRequired": True,
        "canonicalValidationCommand": "python3 skill/scripts/canonical_packet.py normalize --input DRAFT --output CANONICAL",
    }
    return packet, assembly


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = _canonical_bytes(value)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(payload)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fragment", type=Path, action="append", required=True)
    parser.add_argument("--packet-version", default="1.9")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--assembly-record", type=Path, required=True)
    args = parser.parse_args()
    try:
        packet, assembly = assemble_fragments(args.fragment, packet_version=args.packet_version)
        _write_json(args.output, packet)
        _write_json(args.assembly_record, assembly)
    except (OSError, AssemblyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, indent=2))
        return 1
    print(
        json.dumps(
            {
                "ok": True,
                "output": str(args.output),
                "assemblyRecord": str(args.assembly_record),
                "draftPacketSha256": assembly["draftPacketSha256"],
                "canonicalValidationRequired": True,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

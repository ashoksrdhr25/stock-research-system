#!/usr/bin/env python3
"""Create, update, transition, and validate fail-closed ResearchRunV1 manifests."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import sys
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from canonical_packet import (
    OPTIONAL_APPLIED_MEMO_KEYS,
    RESEARCH_ONLY_DECISION_FIELDS,
    REQUIRED_APPLIED_MEMO_KEYS,
    SCHEMA_VERSION as CANONICAL_PACKET_SCHEMA_VERSION,
    VALUATION_ELIGIBILITY_SCHEMA_VERSION,
    canonical_publication_mode,
    context_boundary_errors,
    decision_prose_errors,
    derive_bridge_stability_key,
    normalize_bridge_target,
    validate_canonical_packet,
    valuation_eligibility_errors,
)
from decision_policy import (
    DecisionPolicyError,
    PREPROFIT_METHOD_VERSION,
    PREPROFIT_POLICY_ID,
    PREPROFIT_REQUIRED_EXPECTED_RETURN,
    MAXIMUM_LOSS_PROBABILITY,
    REQUIRED_EXPECTED_RETURN,
    derive_actionable_entry_policy,
    derive_valuation_entry_policy,
)
from controlled_capital_claims_scenario_policy import (
    METHOD_VERSION as CONTROLLED_CLAIMS_METHOD_VERSION,
    OUTPUT_SCHEMA_VERSION as CONTROLLED_CLAIMS_POLICY_SCHEMA_VERSION,
)
from audit_stock_research_workbook import (
    CHECK_ROWS as WORKBOOK_CHECK_ROWS,
    CHECK_TOLERANCE as WORKBOOK_CHECK_TOLERANCE,
    RESEARCH_ONLY_CHECK_ROWS as WORKBOOK_RESEARCH_ONLY_CHECK_ROWS,
    SCHEMA_VERSION as WORKBOOK_AUDIT_SCHEMA_VERSION,
    V4_POLICY_IDENTITY_CELLS,
    V4_VALUATION_FORMULA_PROFILE,
    V5_POLICY_IDENTITY_CELLS,
    V5_VALUATION_FORMULA_PROFILE,
    expected_v4_share_count_cell_sentinels,
    expected_v5_capital_claim_cell_sentinels,
    expected_v5_capital_claim_cell_sentinel_counts,
    _v5_policy_contract as workbook_v5_policy_contract,
    _required_formula_contract as workbook_required_formula_contract,
)
from valuation_policy_dispatch import (
    POLICY_ORDER as VALUATION_POLICY_ORDER_V2,
    SELECTION_OUTPUT_SCHEMA_VERSION as VALUATION_POLICY_SELECTION_SCHEMA_VERSION,
    ValuationPolicyDispatchError,
    build_valuation_eligibility_from_selection,
    eligibility_attempts_from_selection,
    validate_valuation_policy_selection,
)

try:
    from valuation_policy_dispatch import (
        POLICY_SET_VERSION_V3 as DISPATCH_POLICY_SET_VERSION_V3,
        SELECTION_OUTPUT_SCHEMA_VERSION_V3 as VALUATION_POLICY_SELECTION_SCHEMA_VERSION_V3,
        VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3 as DISPATCH_ELIGIBILITY_SCHEMA_VERSION_V3,
    )
except ImportError:  # V14 compatibility while the additive V15 dispatcher lands.
    DISPATCH_POLICY_SET_VERSION_V3 = "valuation-policy-set-v3"
    VALUATION_POLICY_SELECTION_SCHEMA_VERSION_V3 = "valuation-policy-selection-v3"
    DISPATCH_ELIGIBILITY_SCHEMA_VERSION_V3 = "valuation-eligibility-v3"


SCHEMA_VERSION = "research-run-v1"
STAGES = [
    "research",
    "context_validated",
    "bridges_reviewed",
    "local_built",
    "sheet_verified",
    "site_validated",
    "deployed",
    "complete",
]
ALL_STATUSES = set(STAGES) | {"blocked_external"}
MODES = {"full", "quick", "technical_only"}
PUBLICATION_MODES = {"valued", "research_only"}
VALUATION_POLICY_SET_V1 = "valuation-policy-set-v1"
VALUATION_POLICY_SET_V2 = "valuation-policy-set-v2"
VALUATION_POLICY_SET_V3 = DISPATCH_POLICY_SET_VERSION_V3
VALUATION_POLICY_SET_VERSIONS = {
    VALUATION_POLICY_SET_V1,
    VALUATION_POLICY_SET_V2,
    VALUATION_POLICY_SET_V3,
}
# The public experimental distribution intentionally carries no private
# release identities. Downstream operators migrating their own legacy runs
# must maintain any exact run/revision grandfathering outside this package.
# Absence still fails closed for every newly created or unknown manifest.
LEGACY_POLICY_SET_V1_RUN_REVISIONS: dict[str, str] = {}
VALUATION_ELIGIBILITY_BY_POLICY_SET = {
    VALUATION_POLICY_SET_V1: "valuation-eligibility-v1",
    VALUATION_POLICY_SET_V2: "valuation-eligibility-v2",
    VALUATION_POLICY_SET_V3: DISPATCH_ELIGIBILITY_SCHEMA_VERSION_V3,
}
PREPROFIT_POLICY_SCHEMA_VERSION = "scenario-policy-v4"
PREPROFIT_FINANCE_PROFILE = "preprofit_capital_intensive_v1"
CONTROLLED_CLAIMS_FINANCE_PROFILE = "preprofit_capital_intensive_v2"
PREPROFIT_POLICY_FIELDS = {
    "policySetVersion",
    "policyId",
    "schemaVersion",
    "methodVersion",
    "inputSha256",
    "targetInputSha256",
    "targetBlockSha256",
    "scenarioPolicySha256",
    "status",
}
DATA_QUALITY = {"complete", "partial", "blocked"}
GATE_NAMES = [
    "structure",
    "sources",
    "finance",
    "crossArtifact",
    "sheet",
    "sites",
    "privacy",
    "presentation",
]
GATE_STATUSES = {"pending", "passed", "failed", "blocked"}
REQUIRED_TABS = [
    "Summary",
    "Market Landscape",
    "Context Bridge",
    "Financial History",
    "Earnings Tracker",
    "Balance Sheet & Debt",
    "Social Signals",
    "Technical Setup",
    "Competitive Position",
    "Game Theory",
    "Valuation Model",
    "Decision",
    "Sources & Audit",
    "Checks",
]
SENTINEL_TABS = [
    "Summary",
    "Context Bridge",
    "Valuation Model",
    "Decision",
    "Sources & Audit",
    "Checks",
]
LOCAL_ARTIFACTS = [
    "contextPacket",
    "contextMemo",
    "canonicalPacket",
    "workbook",
    "workbookAudit",
    "writeback",
]
SITE_ARTIFACT = "siteSnapshot"
DRIVER_SHEET_ARTIFACT = "driverSheetReadback"
VALUATION_ELIGIBILITY_ARTIFACT = "valuationEligibility"
VALUATION_POLICY_SELECTION_ARTIFACT = "valuationPolicySelection"
REVISION_ARTIFACTS = [*LOCAL_ARTIFACTS, SITE_ARTIFACT]
BUSINESS_DRIVER_MODEL_VERSIONS = {"business-drivers-v1", "business-drivers-v2"}
DRIVER_INTEGRATION_STATUSES = {"reconciled_input", "supplemental_not_incorporated"}
RELEASE_KINDS = {"initial", "editorial_revision", "analytical_revision"}
ALLOWED_BRIDGE_STATUS = {"applied", "rejected", "supporting_only"}
ALLOWED_CHANGE_TYPES = {"memo_only", "numeric"}
MODEL_TARGETS = {
    "scenario_probability",
    "revenue_growth",
    "operating_margin",
    "relative_valuation_factor",
    "diluted_shares",
    "scenario_note",
}
MEMO_TARGETS = {"thesis", "catalyst", "risk", "invalidation"}
TECHNICAL_RE = re.compile(
    r"support|resistance|trend|moving.?average|dma|rsi|volume|atr|volatility|wave|stop|chart|ohlcv|momentum",
    re.I,
)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.-]{0,11}$")
GOOGLE_SHEET_RE = re.compile(r"^https://docs\.google\.com/spreadsheets/d/[^/\s]+(?:/.*)?$")
GOOGLE_SHEET_ID_RE = re.compile(r"^https://docs\.google\.com/spreadsheets/d/([^/\s?#]+)(?:[/?#].*)?$")
PRIVACY_PATTERNS = [
    (
        "local path",
        re.compile(
            r"(?:file://|(?<![A-Z0-9:/])(?:/Users/|/home/)|[A-Z]:\\\\Users\\\\)",
            re.I,
        ),
    ),
    ("email address", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("serialized object", re.compile(r"\[object Object\]", re.I)),
    ("social-security number", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("account number", re.compile(r"account(?: number| id)?[^\n]{0,24}\b\d{6,18}\b", re.I)),
    (
        "credential",
        re.compile(r"(?:api[_ -]?key|access[_ -]?token|authorization|password)\s*[:=]\s*[\"']?[A-Za-z0-9_./+\-=]{8,}", re.I),
    ),
    (
        "transcript body",
        re.compile(r"[\"']?(?:full_?transcript|transcript_?body|transcript_?text|raw_?transcript)[\"']?\s*:", re.I),
    ),
    (
        "evaluation or internal process language",
        re.compile(r"(?:leakage canary|frontier evaluator|anonymous evaluator|producer workspace|gold answer|evaluation rubric)", re.I),
    ),
]
PROTECTED_PATCH_KEYS = {
    "schemaVersion",
    "runId",
    "ticker",
    "mode",
    "status",
    "resumeStatus",
    "externalBlock",
    "stageHistory",
    "valuationPolicySetVersion",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def add(errors: list[str], condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def parse_date(value: Any, path: str, errors: list[str]) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        errors.append(f"{path} must be an ISO date")
        return None


def parse_timestamp(value: Any, path: str, errors: list[str]) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{path} must be a timezone-aware ISO timestamp")
        return None
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        errors.append(f"{path} must be a timezone-aware ISO timestamp")
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        errors.append(f"{path} must be a timezone-aware ISO timestamp")
        return None
    return parsed


def google_sheet_id(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = GOOGLE_SHEET_ID_RE.fullmatch(value)
    return match.group(1) if match else None


def driver_integration_status(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        status = value.get("status")
        return status if isinstance(status, str) else None
    return None


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def close_enough(left: float, right: float, tolerance: float = 1e-9) -> bool:
    return abs(float(left) - float(right)) <= tolerance * max(1.0, abs(float(left)), abs(float(right)))


def packet_version_at_least_1_3(value: Any) -> bool:
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.\d+)?", str(value or ""))
    return bool(match and (int(match.group(1)), int(match.group(2))) >= (1, 3))


def packet_version_at_least_1_6(value: Any) -> bool:
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.\d+)?", str(value or ""))
    return bool(match and (int(match.group(1)), int(match.group(2))) >= (1, 6))


def packet_version_at_least_1_7(value: Any) -> bool:
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.\d+)?", str(value or ""))
    return bool(match and (int(match.group(1)), int(match.group(2))) >= (1, 7))


def packet_version_at_least_1_8(value: Any) -> bool:
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.\d+)?", str(value or ""))
    return bool(match and (int(match.group(1)), int(match.group(2))) >= (1, 8))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_path(manifest_path: Path, raw_path: Any) -> Path:
    path = Path(str(raw_path))
    return path if path.is_absolute() else manifest_path.parent / path


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=False, ensure_ascii=False)
        handle.write("\n")
    temporary.replace(path)


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def effective_status(manifest: dict[str, Any]) -> str | None:
    status = manifest.get("status")
    if status == "blocked_external":
        return manifest.get("resumeStatus")
    return status


def reached(manifest: dict[str, Any], stage: str) -> bool:
    status = effective_status(manifest)
    return status in STAGES and STAGES.index(status) >= STAGES.index(stage)


def manifest_publication_mode(manifest: dict[str, Any]) -> str | None:
    """Resolve publication mode without weakening historical compatibility.

    Manifests created before publication modes existed are valued releases.
    New manifests carry ``publication.mode = null`` until the mode is frozen at
    ``bridges_reviewed``; that explicit null remains unresolved rather than
    silently becoming valued.
    """

    if "publication" not in manifest:
        return "valued"
    publication = manifest.get("publication")
    if not isinstance(publication, dict):
        return None
    mode = publication.get("mode")
    return mode if mode in PUBLICATION_MODES else None


def is_grandfathered_policy_set_v1_manifest(manifest: dict[str, Any]) -> bool:
    return (
        "valuationPolicySetVersion" not in manifest
        and manifest.get("status") == "complete"
        and LEGACY_POLICY_SET_V1_RUN_REVISIONS.get(manifest.get("runId"))
        == manifest.get("skillRevisionSha256")
    )


def manifest_valuation_policy_set_version(manifest: dict[str, Any]) -> str:
    """Resolve the immutable installed policy set for a run.

    Manifests created before policy-set identity existed remain exact V1
    compatibility records. New manifests freeze V3 at creation.
    """

    value = manifest.get("valuationPolicySetVersion")
    if value in VALUATION_POLICY_SET_VERSIONS:
        return value
    if is_grandfathered_policy_set_v1_manifest(manifest):
        return VALUATION_POLICY_SET_V1
    # New-format or unknown manifests cannot obtain V1 semantics by omission.
    # Validation reports the missing/invalid field; V3 is the fail-closed
    # downstream interpretation in the meantime.
    return VALUATION_POLICY_SET_V3


def preprofit_policy_contract(value: Any) -> dict[str, str] | None:
    if not isinstance(value, dict) or value.get("policyId") != PREPROFIT_POLICY_ID:
        return None
    schema_version = value.get("schemaVersion")
    method_version = value.get("methodVersion")
    if (
        schema_version == PREPROFIT_POLICY_SCHEMA_VERSION
        and method_version == PREPROFIT_METHOD_VERSION
    ):
        return {
            "policySetVersion": VALUATION_POLICY_SET_V2,
            "schemaVersion": PREPROFIT_POLICY_SCHEMA_VERSION,
            "methodVersion": PREPROFIT_METHOD_VERSION,
            "financeProfile": PREPROFIT_FINANCE_PROFILE,
        }
    if (
        schema_version == CONTROLLED_CLAIMS_POLICY_SCHEMA_VERSION
        and method_version == CONTROLLED_CLAIMS_METHOD_VERSION
    ):
        return {
            "policySetVersion": VALUATION_POLICY_SET_V3,
            "schemaVersion": CONTROLLED_CLAIMS_POLICY_SCHEMA_VERSION,
            "methodVersion": CONTROLLED_CLAIMS_METHOD_VERSION,
            "financeProfile": CONTROLLED_CLAIMS_FINANCE_PROFILE,
        }
    return None


def preprofit_policy_identity_errors(value: Any, path: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{path} must be an object"]
    errors: list[str] = []
    extras = set(value) - PREPROFIT_POLICY_FIELDS
    missing = PREPROFIT_POLICY_FIELDS - set(value)
    if extras:
        errors.append(f"{path} has unsupported fields: {sorted(extras)}")
    if missing:
        errors.append(f"{path} is missing fields: {sorted(missing)}")
    contract = preprofit_policy_contract(value)
    if contract is None:
        errors.append(
            f"{path} must identify the exact scenario-policy-v4 or scenario-policy-v5 contract"
        )
        contract = {}
    expected = {
        "policySetVersion": contract.get("policySetVersion"),
        "policyId": PREPROFIT_POLICY_ID,
        "schemaVersion": contract.get("schemaVersion"),
        "methodVersion": contract.get("methodVersion"),
        "status": "selected",
    }
    for field, expected_value in expected.items():
        if value.get(field) != expected_value:
            errors.append(f"{path}.{field} must be {expected_value}")
    for field in (
        "inputSha256",
        "targetInputSha256",
        "targetBlockSha256",
        "scenarioPolicySha256",
    ):
        digest = value.get(field)
        if not isinstance(digest, str) or not HEX64_RE.fullmatch(digest):
            errors.append(f"{path}.{field} must be 64 lowercase hex characters")
    return errors


def workbook_v5_formula_contract_args(
    canonical_packet: dict[str, Any],
) -> dict[str, Any]:
    contract = workbook_v5_policy_contract(canonical_packet)
    layout = contract["layout"]
    return {
        "v5_peer_count": layout["peer_count"],
        "v5_ordinary_claim_count": layout["ordinary_claim_count"],
        "v5_subject_capital_claim_count": layout[
            "subject_capital_claim_count"
        ],
        "v5_peer_ordinary_claim_count": layout["peer_ordinary_claim_count"],
        "v5_peer_capital_claim_count": layout["peer_capital_claim_count"],
        "v5_threshold_group_count": layout["threshold_group_count"],
        "v5_convertible_claim_count": layout["convertible_claim_count"],
        "v5_group_representative_rows": [
            layout["subject_claim_first"]
            + next(
                index
                for index, claim in enumerate(contract["subjectClaims"])
                if claim["claimId"] == group["claims"][0]["claimId"]
            )
            for group in contract["thresholdGroups"]
        ],
    }


def business_days_between(start: date, end: date) -> int:
    if end <= start:
        return 0
    count = 0
    cursor = start
    while cursor < end:
        cursor = date.fromordinal(cursor.toordinal() + 1)
        if cursor.weekday() < 5:
            count += 1
    return count


def artifact_text(path: Path) -> str:
    if zipfile.is_zipfile(path):
        chunks: list[str] = []
        with zipfile.ZipFile(path) as archive:
            for name in sorted(archive.namelist()):
                if name.lower().endswith((".xml", ".rels", ".json", ".txt", ".csv", ".md", ".html")):
                    chunks.append(archive.read(name).decode("utf-8", errors="ignore"))
        return "\n".join(chunks)
    return path.read_bytes().decode("utf-8", errors="ignore")


def artifact_identity_errors(path: Path, ticker: str, label: str) -> list[str]:
    if path.suffix.lower() != ".json":
        return []
    try:
        value = load_json(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return []
    identities: list[tuple[str, Any]] = []
    if "ticker" in value:
        identities.append(("ticker", value["ticker"]))
    if isinstance(value.get("metadata"), dict) and "ticker" in value["metadata"]:
        identities.append(("metadata.ticker", value["metadata"]["ticker"]))
    if isinstance(value.get("identity"), dict) and "ticker" in value["identity"]:
        identities.append(("identity.ticker", value["identity"]["ticker"]))
    if isinstance(value.get("report"), dict) and "ticker" in value["report"]:
        identities.append(("report.ticker", value["report"]["ticker"]))
    return [f"wrong-ticker identity in {label}.{field}: {found}" for field, found in identities if found != ticker]


def validate_artifact_ref(
    manifest_path: Path,
    ticker: str,
    label: str,
    ref: Any,
    errors: list[str],
) -> Path | None:
    if not isinstance(ref, dict):
        errors.append(f"missing required artifact: {label}")
        return None
    add(errors, ref.get("ticker") == ticker, f"artifacts.{label}.ticker must match run ticker")
    raw_path = ref.get("path")
    expected_hash = ref.get("sha256")
    add(errors, bool(raw_path), f"artifacts.{label}.path is required")
    add(errors, isinstance(expected_hash, str) and bool(HEX64_RE.fullmatch(expected_hash)), f"artifacts.{label}.sha256 must be 64 lowercase hex characters")
    if not raw_path:
        return None
    path = resolve_path(manifest_path, raw_path)
    add(errors, path.is_file(), f"artifacts.{label}.path does not exist: {raw_path}")
    if not path.is_file():
        return None
    if isinstance(expected_hash, str) and HEX64_RE.fullmatch(expected_hash):
        add(errors, sha256_file(path) == expected_hash, f"artifacts.{label}.sha256 does not match file")
    errors.extend(artifact_identity_errors(path, ticker, label))
    return path


def validate_site_artifact_ref(
    manifest_path: Path,
    ticker: str,
    ref: Any,
    errors: list[str],
    *,
    strict: bool,
) -> Path | None:
    """Validate a final snapshot while grandfathering mutable legacy live paths.

    Historical manifests predate immutable per-run Sites snapshots and may point
    at a live report file that was subsequently replaced. Their recorded ref and
    deployed hash remain auditable, but the current bytes cannot represent the
    historical release. New release-aware manifests always use strict artifact
    validation.
    """

    if strict:
        return validate_artifact_ref(manifest_path, ticker, SITE_ARTIFACT, ref, errors)
    if not isinstance(ref, dict):
        errors.append(f"missing required artifact: {SITE_ARTIFACT}")
        return None
    add(errors, ref.get("ticker") == ticker, f"artifacts.{SITE_ARTIFACT}.ticker must match run ticker")
    raw_path = ref.get("path")
    expected_hash = ref.get("sha256")
    add(errors, bool(raw_path), f"artifacts.{SITE_ARTIFACT}.path is required")
    add(
        errors,
        isinstance(expected_hash, str) and bool(HEX64_RE.fullmatch(expected_hash)),
        f"artifacts.{SITE_ARTIFACT}.sha256 must be 64 lowercase hex characters",
    )
    if not raw_path or not isinstance(expected_hash, str) or not HEX64_RE.fullmatch(expected_hash):
        return None
    path = resolve_path(manifest_path, raw_path)
    if not path.is_file() or sha256_file(path) != expected_hash:
        return None
    errors.extend(artifact_identity_errors(path, ticker, SITE_ARTIFACT))
    return path


def validate_sources_and_claims(manifest: dict[str, Any], errors: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    research_as_of = parse_date(manifest.get("dates", {}).get("researchAsOf"), "dates.researchAsOf", errors)
    ledger = manifest.get("sources")
    add(errors, isinstance(ledger, dict), "sources must be an object")
    if not isinstance(ledger, dict):
        return {}, {}
    items = ledger.get("items")
    add(errors, isinstance(items, list), "sources.items must be an array")
    if not isinstance(items, list):
        items = []
    add(errors, bool(items), "sources.items must contain at least one source")
    add(errors, ledger.get("declaredCount") == len(items), "sources.declaredCount does not reconcile to sources.items")
    source_by_id: dict[str, Any] = {}
    for index, source in enumerate(items):
        add(errors, isinstance(source, dict), f"sources.items[{index}] must be an object")
        if not isinstance(source, dict):
            continue
        source_id = source.get("id")
        add(errors, bool(source_id), f"sources.items[{index}].id is required")
        if source_id:
            add(errors, source_id not in source_by_id, f"duplicate source id: {source_id}")
            source_by_id[source_id] = source
        add(errors, isinstance(source.get("url"), str) and source["url"].startswith("https://"), f"source {source_id or index} must use an HTTPS URL")
        published = parse_date(source.get("publishedAt"), f"source {source_id or index}.publishedAt", errors)
        if published and research_as_of:
            add(errors, published <= research_as_of, f"source {source_id or index} is post-as-of evidence")
        add(errors, isinstance(source.get("primary"), bool), f"source {source_id or index}.primary must be boolean")

    claims = manifest.get("claims")
    add(errors, isinstance(claims, list), "claims must be an array")
    if not isinstance(claims, list):
        claims = []
    add(errors, bool(claims), "claims must contain at least one claim")
    claim_by_id: dict[str, Any] = {}
    claim_text_keys: set[str] = set()
    for index, claim in enumerate(claims):
        add(errors, isinstance(claim, dict), f"claims[{index}] must be an object")
        if not isinstance(claim, dict):
            continue
        claim_id = claim.get("claimId")
        add(errors, bool(claim_id), f"claims[{index}].claimId is required")
        if claim_id:
            add(errors, claim_id not in claim_by_id, f"duplicate claim id: {claim_id}")
            claim_by_id[claim_id] = claim
        source_ids = claim.get("sourceIds")
        primary_ids = claim.get("primarySourceIds")
        add(errors, isinstance(source_ids, list), f"claim {claim_id or index}.sourceIds must be an array")
        add(errors, isinstance(primary_ids, list), f"claim {claim_id or index}.primarySourceIds must be an array")
        for source_id in source_ids if isinstance(source_ids, list) else []:
            add(errors, source_id in source_by_id, f"claim {claim_id or index} references unresolved source {source_id}")
        for source_id in primary_ids if isinstance(primary_ids, list) else []:
            add(errors, source_id in source_by_id, f"claim {claim_id or index} references unresolved primary source {source_id}")
            if source_id in source_by_id:
                add(errors, source_by_id[source_id].get("primary") is True, f"claim {claim_id or index} primary source {source_id} is not marked primary")
        if claim.get("material") is True:
            add(errors, bool(primary_ids), f"material claim {claim_id or index} lacks primary support")
        claim_text = re.sub(
            r"[^a-z0-9]+", " ", str(claim.get("claim") or "").lower()
        ).strip()
        if claim_text:
            add(
                errors,
                claim_text not in claim_text_keys,
                f"claim {claim_id or index} duplicates another normalized Context claim; consolidate related claims",
            )
            claim_text_keys.add(claim_text)
        errors.extend(context_boundary_errors(claim, f"claims[{index}]"))
    return source_by_id, claim_by_id


def validate_bridges(
    manifest: dict[str, Any],
    source_by_id: dict[str, Any],
    claim_by_id: dict[str, Any],
    errors: list[str],
) -> dict[str, Any]:
    bridges = manifest.get("bridgeDecisions")
    add(errors, isinstance(bridges, list), "bridgeDecisions must be an array")
    if not isinstance(bridges, list):
        bridges = []
    bridge_by_id: dict[str, Any] = {}
    applied_stability_keys: set[str] = set()
    for index, bridge in enumerate(bridges):
        add(errors, isinstance(bridge, dict), f"bridgeDecisions[{index}] must be an object")
        if not isinstance(bridge, dict):
            continue
        bridge_id = bridge.get("bridgeId")
        add(errors, bool(bridge_id), f"bridgeDecisions[{index}].bridgeId is required")
        if bridge_id:
            add(errors, bridge_id not in bridge_by_id, f"duplicate bridge id: {bridge_id}")
            bridge_by_id[bridge_id] = bridge
        status = bridge.get("status")
        add(errors, status in ALLOWED_BRIDGE_STATUS, f"bridge {bridge_id or index}.status is invalid")
        claim_id = bridge.get("claimId")
        add(errors, claim_id in claim_by_id, f"bridge {bridge_id or index} references unresolved claim {claim_id}")
        destination = bridge.get("destination")
        target = normalize_bridge_target(destination, bridge.get("target"))
        add(errors, destination in {"model", "memo"}, f"bridge {bridge_id or index}.destination is invalid")
        allowed_targets = MODEL_TARGETS if destination == "model" else MEMO_TARGETS
        add(errors, target in allowed_targets, f"bridge {bridge_id or index}.target is invalid for {destination}")
        add(errors, not TECHNICAL_RE.search(target), f"bridge {bridge_id or index} targets a forbidden technical field")
        change_type = bridge.get("changeType")
        add(errors, change_type in ALLOWED_CHANGE_TYPES, f"bridge {bridge_id or index}.changeType is invalid")
        expected_stability_key: str | None = None
        try:
            expected_stability_key = derive_bridge_stability_key(destination, target, change_type)
        except ValueError:
            pass
        if expected_stability_key is not None:
            add(
                errors,
                bridge.get("stabilityKey") == expected_stability_key,
                f"bridge {bridge_id or index}.stabilityKey does not recalculate",
            )
        errors.extend(context_boundary_errors(bridge, f"bridgeDecisions[{index}]"))
        source_ids = bridge.get("sourceIds")
        primary_ids = bridge.get("primarySourceIds")
        add(errors, isinstance(source_ids, list), f"bridge {bridge_id or index}.sourceIds must be an array")
        add(errors, isinstance(primary_ids, list), f"bridge {bridge_id or index}.primarySourceIds must be an array")
        for source_id in source_ids if isinstance(source_ids, list) else []:
            add(errors, source_id in source_by_id, f"bridge {bridge_id or index} references unresolved source {source_id}")
        for source_id in primary_ids if isinstance(primary_ids, list) else []:
            add(errors, source_id in source_by_id, f"bridge {bridge_id or index} references unresolved primary source {source_id}")
            if source_id in source_by_id:
                add(errors, source_by_id[source_id].get("primary") is True, f"bridge {bridge_id or index} source {source_id} is not primary")
        if status == "applied":
            if expected_stability_key is not None:
                add(
                    errors,
                    expected_stability_key not in applied_stability_keys,
                    f"applied stabilityKey {expected_stability_key} is duplicated; consolidate the claims/bridges",
                )
                applied_stability_keys.add(expected_stability_key)
            add(errors, bridge.get("independentValidation") == "passed", f"applied bridge {bridge_id or index} lacks independent validation")
            add(errors, bool(primary_ids), f"applied bridge {bridge_id or index} lacks primary support")
            for field in ["counterEvidence", "falsifier", "doubleCountGroup", "rationale"]:
                add(errors, bool(bridge.get(field)), f"applied bridge {bridge_id or index}.{field} is required")
            if change_type == "numeric":
                add(
                    errors,
                    False,
                    f"applied numeric/model bridge {bridge_id or index} is forbidden in automated full mode; use supporting_only or rejected",
                )
            elif change_type == "memo_only":
                add(errors, "beforeValue" not in bridge and "afterValue" not in bridge, f"memo-only bridge {bridge_id or index} cannot contain numeric model changes")

    add(
        errors,
        REQUIRED_APPLIED_MEMO_KEYS <= applied_stability_keys,
        "applied memo bridges must cover thesis, risk, and invalidation exactly once",
    )
    add(
        errors,
        applied_stability_keys <= REQUIRED_APPLIED_MEMO_KEYS | OPTIONAL_APPLIED_MEMO_KEYS,
        "only catalyst may be added to the required applied memo bridge keys",
    )

    changes = manifest.get("modelChanges")
    add(errors, isinstance(changes, list), "modelChanges must be an array")
    if not isinstance(changes, list):
        changes = []
    add(
        errors,
        not changes,
        "modelChanges must be empty because automated full mode cannot apply numeric/model Context bridges",
    )
    changes_by_bridge: dict[str, list[dict[str, Any]]] = {}
    for index, change in enumerate(changes):
        add(errors, isinstance(change, dict), f"modelChanges[{index}] must be an object")
        if not isinstance(change, dict):
            continue
        bridge_id = change.get("bridgeId")
        bridge = bridge_by_id.get(bridge_id)
        add(errors, bridge is not None, f"unsupported model change {change.get('changeId', index)} has no bridge")
        if bridge is not None:
            add(errors, bridge.get("status") == "applied" and bridge.get("changeType") == "numeric", f"unsupported model change for non-applied numeric bridge {bridge_id}")
            add(errors, change.get("target") == bridge.get("target"), f"model change target does not match bridge {bridge_id}")
            add(errors, change.get("beforeValue") == bridge.get("beforeValue"), f"model change beforeValue does not match bridge {bridge_id}")
            add(errors, change.get("afterValue") == bridge.get("afterValue"), f"model change afterValue does not match bridge {bridge_id}")
            add(errors, change.get("scenarioRecalculated") is True, f"model change {bridge_id} lacks scenario recalculation")
        changes_by_bridge.setdefault(str(bridge_id), []).append(change)
    for bridge_id, bridge in bridge_by_id.items():
        if bridge.get("status") == "applied" and bridge.get("changeType") == "numeric":
            add(errors, len(changes_by_bridge.get(bridge_id, [])) == 1, f"applied numeric bridge {bridge_id} must map to exactly one model change")
    return bridge_by_id


def validate_decision(
    manifest: dict[str, Any],
    source_by_id: dict[str, Any],
    claim_by_id: dict[str, Any],
    bridge_by_id: dict[str, Any],
    errors: list[str],
) -> None:
    decision = manifest.get("decision")
    add(errors, isinstance(decision, dict), "decision must be an object")
    if not isinstance(decision, dict):
        return
    if manifest_publication_mode(manifest) == "research_only":
        allowed = RESEARCH_ONLY_DECISION_FIELDS | {
            "thesis",
            "primaryDownside",
            "nextReview",
        }
        extras = set(decision) - allowed
        missing = RESEARCH_ONLY_DECISION_FIELDS - set(decision)
        add(
            errors,
            not extras,
            f"research-only decision has forbidden investment outputs: {sorted(extras)}",
        )
        add(
            errors,
            not missing,
            f"research-only decision is missing fields: {sorted(missing)}",
        )
        add(
            errors,
            decision.get("investmentDecisionStatus") == "not_issued",
            "decision.investmentDecisionStatus must be not_issued",
        )
        add(
            errors,
            decision.get("evidenceConfidence") in {"high", "medium", "low"},
            "decision.evidenceConfidence is not controlled",
        )
        add(
            errors,
            isinstance(decision.get("instrumentId"), str)
            and bool(decision.get("instrumentId", "").strip()),
            "decision.instrumentId must be a nonblank string",
        )
        current = decision.get("currentPrice")
        add(
            errors,
            is_number(current) and float(current) > 0,
            "decision.currentPrice must be positive",
        )
        add(
            errors,
            decision.get("technicalPosture")
            in {
                "entry_supported",
                "wait_for_retest",
                "wait_for_reclaim",
                "no_technical_entry",
            },
            "decision.technicalPosture is not controlled",
        )
        technical_range = decision.get("technicalBuyRange")
        add(
            errors,
            isinstance(technical_range, list)
            and len(technical_range) == 2
            and all(is_number(value) for value in technical_range)
            and 0 < float(technical_range[0]) <= float(technical_range[1]),
            "decision.technicalBuyRange must contain two positive ordered bounds",
        )
        for field in (
            "valuationStatusExplanation",
            "valuationUnlockCondition",
            "falsifier",
            "technicalMonitoringCaveat",
        ):
            add(
                errors,
                isinstance(decision.get(field), str)
                and bool(decision.get(field, "").strip()),
                f"decision.{field} must be nonblank",
            )
        for field in ("thesis", "primaryDownside", "nextReview"):
            if field in decision:
                add(
                    errors,
                    isinstance(decision.get(field), str)
                    and bool(decision.get(field, "").strip()),
                    f"decision.{field} must be nonblank when supplied",
                )
        add(
            errors,
            isinstance(decision.get("technicalMonitoringCaveat"), str)
            and bool(
                re.search(
                    r"\bmonitor(?:ing)?\b",
                    decision.get("technicalMonitoringCaveat", ""),
                    re.I,
                )
            ),
            "decision.technicalMonitoringCaveat must label technical levels as monitoring-only",
        )
        for field, lookup in (
            ("sourceIds", source_by_id),
            ("claimIds", claim_by_id),
            ("bridgeIds", bridge_by_id),
        ):
            values = decision.get(field)
            valid_values = (
                isinstance(values, list)
                and bool(values)
                and all(isinstance(value, str) and bool(value) for value in values)
            )
            add(
                errors,
                valid_values,
                f"decision.{field} must be a non-empty array",
            )
            if valid_values:
                add(
                    errors,
                    len(values) == len(set(values)),
                    f"decision.{field} contains duplicates",
                )
                for value in values:
                    add(
                        errors,
                        value in lookup,
                        f"decision.{field} contains unresolved id {value}",
                    )
        return
    errors.extend(
        decision_prose_errors(
            decision,
            bridge_by_id.values(),
            path="decision",
        )
    )
    for field in ["recommendationClass", "technicalPosture", "twoXVerdict"]:
        add(errors, bool(decision.get(field)), f"decision.{field} is required")
    add(
        errors,
        isinstance(decision.get("instrumentId"), str)
        and bool(decision.get("instrumentId", "").strip()),
        "decision.instrumentId must be a nonblank string",
    )
    current = decision.get("currentPrice")
    add(errors, is_number(current) and float(current) > 0, "decision.currentPrice must be positive")
    scenarios = decision.get("scenarios")
    add(errors, isinstance(scenarios, list) and bool(scenarios), "decision.scenarios must be a non-empty array")
    if not (is_number(current) and float(current) > 0 and isinstance(scenarios, list) and scenarios):
        return
    scenario_ids: set[str] = set()
    probability_sum = 0.0
    expected_return = 0.0
    loss_probability = 0.0
    for index, scenario in enumerate(scenarios):
        add(errors, isinstance(scenario, dict), f"decision.scenarios[{index}] must be an object")
        if not isinstance(scenario, dict):
            continue
        scenario_id = scenario.get("scenarioId")
        add(errors, bool(scenario_id), f"decision.scenarios[{index}].scenarioId is required")
        if scenario_id:
            add(errors, scenario_id not in scenario_ids, f"duplicate scenario id: {scenario_id}")
            scenario_ids.add(scenario_id)
        probability = scenario.get("probability")
        target = scenario.get("targetPrice")
        add(errors, is_number(probability) and 0 <= float(probability) <= 1, f"scenario {scenario_id or index}.probability is invalid")
        add(errors, is_number(target) and float(target) >= 0, f"scenario {scenario_id or index}.targetPrice is invalid")
        if is_number(probability) and is_number(target):
            probability_sum += float(probability)
            scenario_return = float(target) / float(current) - 1
            expected_return += float(probability) * scenario_return
            if float(target) < float(current):
                loss_probability += float(probability)
    add(errors, close_enough(probability_sum, 1.0), "scenario probabilities must sum to 1")
    add(errors, is_number(decision.get("expectedReturn")) and close_enough(float(decision["expectedReturn"]), expected_return), "decision.expectedReturn does not recalculate")
    add(errors, is_number(decision.get("lossProbability")) and close_enough(float(decision["lossProbability"]), loss_probability), "decision.lossProbability does not recalculate")
    add(errors, is_number(decision.get("twoXRequiredPrice")) and close_enough(float(decision["twoXRequiredPrice"]), 2 * float(current)), "decision.twoXRequiredPrice does not recalculate")
    technical_buy_range = decision.get("technicalBuyRange")
    add(
        errors,
        isinstance(technical_buy_range, list)
        and len(technical_buy_range) == 2
        and all(is_number(value) for value in technical_buy_range),
        "decision.technicalBuyRange must contain two numeric bounds",
    )
    if (
        isinstance(technical_buy_range, list)
        and len(technical_buy_range) == 2
        and all(is_number(value) for value in technical_buy_range)
    ):
        add(
            errors,
            0 < float(technical_buy_range[0]) <= float(technical_buy_range[1]),
            "decision.technicalBuyRange bounds are invalid",
        )
        try:
            required_return = (
                PREPROFIT_REQUIRED_EXPECTED_RETURN
                if manifest.get("valuationPolicy") is not None
                else REQUIRED_EXPECTED_RETURN
            )
            valuation_entry_policy = derive_valuation_entry_policy(
                data_quality="complete",
                scenarios=scenarios,
                required_expected_return=required_return,
                maximum_loss_probability=MAXIMUM_LOSS_PROBABILITY,
            )
            actionable_entry_policy = derive_actionable_entry_policy(
                valuation_entry_policy=valuation_entry_policy,
                technical_buy_range=technical_buy_range,
            )
            add(
                errors,
                decision.get("entryPolicy") == actionable_entry_policy,
                "decision.entryPolicy does not recalculate",
            )
            add(
                errors,
                is_number(decision.get("valuationEntryCeiling"))
                and close_enough(
                    float(decision["valuationEntryCeiling"]),
                    float(actionable_entry_policy["valuationEntryCeiling"]),
                ),
                "decision.valuationEntryCeiling does not recalculate",
            )
            add(
                errors,
                decision.get("actionableBuyRange")
                == actionable_entry_policy["actionableBuyRange"],
                "decision.actionableBuyRange does not recalculate",
            )
            add(
                errors,
                decision.get("buyRange")
                == actionable_entry_policy["actionableBuyRange"],
                "decision.buyRange must alias actionableBuyRange",
            )
        except DecisionPolicyError as exc:
            errors.append(str(exc))
    dilution = decision.get("dilution")
    add(errors, isinstance(dilution, dict), "decision.dilution must be an object")
    if isinstance(dilution, dict):
        basic = dilution.get("basicShares")
        diluted = dilution.get("dilutedShares")
        reported = dilution.get("dilutionPct")
        add(errors, is_number(basic) and float(basic) > 0, "decision.dilution.basicShares must be positive")
        add(errors, is_number(diluted) and float(diluted) >= float(basic or 0), "decision.dilution.dilutedShares is invalid")
        if is_number(basic) and float(basic) > 0 and is_number(diluted):
            calculated = float(diluted) / float(basic) - 1
            add(errors, is_number(reported) and close_enough(float(reported), calculated), "decision.dilutionPct does not recalculate")
    for field, lookup in [("sourceIds", source_by_id), ("claimIds", claim_by_id), ("bridgeIds", bridge_by_id)]:
        values = decision.get(field)
        add(errors, isinstance(values, list), f"decision.{field} must be an array")
        for value in values if isinstance(values, list) else []:
            add(errors, value in lookup, f"decision.{field} contains unresolved id {value}")


def validate_market_anchors(manifest: dict[str, Any], errors: list[str]) -> None:
    anchors = manifest.get("marketAnchors")
    add(errors, isinstance(anchors, dict), "marketAnchors must be an object")
    if not isinstance(anchors, dict):
        return
    latest = anchors.get("latest")
    add(errors, isinstance(latest, dict), "marketAnchors.latest must be an object")
    if not isinstance(latest, dict):
        return
    latest_price = latest.get("price")
    add(errors, is_number(latest_price) and float(latest_price) > 0, "marketAnchors.latest.price must be positive")
    market_date = parse_date(manifest.get("dates", {}).get("marketDataAsOf"), "dates.marketDataAsOf", errors)
    latest_date = parse_date(latest.get("asOf"), "marketAnchors.latest.asOf", errors)
    if market_date and latest_date:
        add(errors, latest_date == market_date, "latest market anchor date must equal marketDataAsOf")
    analysis_date = parse_date(manifest.get("dates", {}).get("analysisDate"), "dates.analysisDate", errors)
    if market_date and analysis_date:
        add(errors, analysis_date >= market_date, "analysisDate cannot precede marketDataAsOf")
        add(errors, business_days_between(market_date, analysis_date) <= 1, "market data is more than one trading day stale")
    research_only = manifest_publication_mode(manifest) == "research_only"
    if research_only:
        add(
            errors,
            set(anchors) == {"latest", "technicalDecision"},
            "research-only marketAnchors must contain exactly latest and technicalDecision",
        )
    names = ["technicalDecision"] if research_only else [
        "valuation",
        "expectedReturn",
        "technicalDecision",
    ]
    for name in names:
        anchor = anchors.get(name)
        add(errors, isinstance(anchor, dict), f"marketAnchors.{name} must be an object")
        if not isinstance(anchor, dict):
            continue
        price = anchor.get("price")
        recalculated = parse_date(anchor.get("recalculatedAt"), f"marketAnchors.{name}.recalculatedAt", errors)
        add(errors, is_number(price) and float(price) > 0, f"marketAnchors.{name}.price must be positive")
        if is_number(price) and is_number(latest_price) and float(latest_price) > 0:
            divergence = abs(float(price) - float(latest_price)) / float(latest_price)
            add(errors, divergence <= 0.02 + 1e-12, f"marketAnchors.{name} price diverges from latest by more than 2%")
        if market_date and recalculated:
            add(errors, recalculated >= market_date, f"marketAnchors.{name} was not recalculated after the latest market anchor")
    decision_price = manifest.get("decision", {}).get("currentPrice") if isinstance(manifest.get("decision"), dict) else None
    if is_number(decision_price) and is_number(latest_price) and float(latest_price) > 0:
        add(errors, abs(float(decision_price) - float(latest_price)) / float(latest_price) <= 0.02 + 1e-12, "decision.currentPrice diverges from latest market anchor by more than 2%")


def validate_privacy(paths: dict[str, Path], errors: list[str]) -> None:
    for label, path in paths.items():
        if label == "workbook":
            # XLSX is scanned through its XML parts by artifact_text.
            pass
        try:
            text = artifact_text(path)
        except (OSError, zipfile.BadZipFile) as exc:
            errors.append(f"privacy scan could not read {label}: {exc}")
            continue
        for pattern_name, pattern in PRIVACY_PATTERNS:
            add(errors, not pattern.search(text), f"privacy scan found {pattern_name} in {label}")


def validate_workbook_audit(
    *,
    artifacts: dict[str, Any],
    artifact_paths: dict[str, Path],
    errors: list[str],
    publication_mode: str = "valued",
    valuation_policy: dict[str, Any] | None = None,
    canonical_packet: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    research_only = publication_mode == "research_only"
    audit_ref = artifacts.get("workbookAudit")
    workbook_ref = artifacts.get("workbook")
    canonical_ref = artifacts.get("canonicalPacket")
    if not isinstance(audit_ref, dict):
        errors.append("missing required artifact: workbookAudit")
        return None
    add(
        errors,
        audit_ref.get("schemaVersion") == WORKBOOK_AUDIT_SCHEMA_VERSION,
        f"artifacts.workbookAudit.schemaVersion must be {WORKBOOK_AUDIT_SCHEMA_VERSION}",
    )
    audit_path = artifact_paths.get("workbookAudit")
    if audit_path is None:
        return None
    try:
        audit = load_json(audit_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"workbook audit is not valid JSON: {exc}")
        return None
    add(
        errors,
        audit.get("schemaVersion") == WORKBOOK_AUDIT_SCHEMA_VERSION,
        f"workbook audit schemaVersion must be {WORKBOOK_AUDIT_SCHEMA_VERSION}",
    )
    workbook_hash = workbook_ref.get("sha256") if isinstance(workbook_ref, dict) else None
    canonical_hash = canonical_ref.get("sha256") if isinstance(canonical_ref, dict) else None
    add(errors, audit.get("workbookSha256") == workbook_hash, "workbook audit hash does not match workbook artifact")
    add(errors, audit.get("canonicalResearchSha256") == canonical_hash, "workbook audit canonical hash does not match canonical artifact")
    workbook_path = artifact_paths.get("workbook")
    if workbook_path is not None:
        add(errors, audit.get("workbookFileName") == workbook_path.name, "workbook audit file name does not match workbook artifact")
    add(errors, audit.get("pass") is True, "workbook audit did not pass")
    formula_count = audit.get("formulaCount")
    add(errors, isinstance(formula_count, int) and not isinstance(formula_count, bool) and formula_count > 0, "workbook audit formulaCount must be greater than zero")
    formula_errors = audit.get("formulaErrors")
    add(errors, isinstance(formula_errors, list) and not formula_errors, "workbook audit contains formula failures")
    failures = audit.get("failures")
    add(errors, isinstance(failures, list) and not failures, "workbook audit contains failures")

    valuation_formula_profile: str | None = None
    v4_peer_count: int | None = None
    v4_ordinary_claim_count: int | None = None
    v5_formula_contract_args: dict[str, Any] = {}
    if valuation_policy is not None:
        policy_contract = preprofit_policy_contract(valuation_policy)
        if policy_contract is None:
            errors.append(
                "pre-profit workbook binding requires an installed valuationPolicy identity"
            )
        is_v5 = (
            isinstance(policy_contract, dict)
            and policy_contract.get("schemaVersion")
            == CONTROLLED_CLAIMS_POLICY_SCHEMA_VERSION
        )
        valuation_formula_profile = (
            V5_VALUATION_FORMULA_PROFILE
            if is_v5
            else V4_VALUATION_FORMULA_PROFILE
        )
        add(
            errors,
            audit.get("valuationFormulaProfile") == valuation_formula_profile,
            "pre-profit workbook audit valuationFormulaProfile is invalid",
        )
        add(
            errors,
            audit.get("valuationPolicy") == valuation_policy,
            "workbook audit valuationPolicy differs from the selected valuationPolicy",
        )
        audit_sentinels = audit.get("sentinelCells")
        add(
            errors,
            isinstance(audit_sentinels, dict),
            "pre-profit workbook audit sentinelCells must be an object",
        )
        if isinstance(audit_sentinels, dict):
            try:
                expected_policy_cells = expected_policy_cell_sentinels(
                    valuation_policy
                )
            except ValueError as exc:
                expected_policy_cells = None
                errors.append(
                    f"pre-profit policy cell contract is invalid: {exc}"
                )
            add(
                errors,
                audit_sentinels.get("valuationPolicyCells")
                == expected_policy_cells,
                "workbook audit valuationPolicyCells differ from the selected valuationPolicy",
            )
        scenario_policy = (
            canonical_packet.get("valuationModel", {}).get("scenarioPolicy")
            if isinstance(canonical_packet, dict)
            and isinstance(canonical_packet.get("valuationModel"), dict)
            else None
        )
        if is_v5:
            try:
                if not isinstance(canonical_packet, dict):
                    raise ValueError("canonical packet is unavailable")
                v5_formula_contract_args = workbook_v5_formula_contract_args(
                    canonical_packet
                )
                expected_capital_claim_counts = (
                    expected_v5_capital_claim_cell_sentinel_counts(
                        canonical_packet
                    )
                )
                expected_capital_claim_cells = (
                    expected_v5_capital_claim_cell_sentinels(canonical_packet)
                )
            except (KeyError, StopIteration, TypeError, ValueError) as exc:
                expected_capital_claim_counts = None
                expected_capital_claim_cells = None
                errors.append(
                    f"controlled-claims workbook contract is invalid: {exc}"
                )
            if isinstance(audit_sentinels, dict):
                add(
                    errors,
                    expected_capital_claim_counts is not None
                    and audit_sentinels.get("valuationCapitalClaimCounts")
                    == expected_capital_claim_counts,
                    "workbook audit valuationCapitalClaimCounts differ from the selected controlled-capital-claim ledger",
                )
                add(
                    errors,
                    expected_capital_claim_cells is not None
                    and audit_sentinels.get("valuationCapitalClaimCells")
                    == expected_capital_claim_cells,
                    "workbook audit valuationCapitalClaimCells differ from the selected controlled-capital-claim ledger",
                )
                add(
                    errors,
                    audit_sentinels.get("valuationShareCountCells") is None,
                    "V5 workbook audit cannot declare V4 valuationShareCountCells",
                )
        else:
            share_count_basis = (
                scenario_policy.get("inputs", {})
                .get("targetInputs", {})
                .get("shareCountBasis")
                if isinstance(scenario_policy, dict)
                else None
            )
            ordinary_claims = (
                share_count_basis.get("ordinaryDilutiveClaims")
                if isinstance(share_count_basis, dict)
                else None
            )
            add(
                errors,
                isinstance(ordinary_claims, list),
                "pre-profit canonical ordinary claim ledger must be an array",
            )
            if isinstance(ordinary_claims, list):
                v4_ordinary_claim_count = len(ordinary_claims)
            try:
                expected_share_cells = (
                    expected_v4_share_count_cell_sentinels(scenario_policy)
                    if isinstance(scenario_policy, dict)
                    else None
                )
            except ValueError as exc:
                expected_share_cells = None
                errors.append(
                    f"pre-profit share-count cell contract is invalid: {exc}"
                )
            if isinstance(audit_sentinels, dict):
                add(
                    errors,
                    expected_share_cells is not None
                    and audit_sentinels.get("valuationShareCountCells")
                    == expected_share_cells,
                    "workbook audit valuationShareCountCells differ from the selected point-in-time share ledger",
                )
                add(
                    errors,
                    audit_sentinels.get("valuationCapitalClaimCounts") is None,
                    "V4 workbook audit cannot declare V5 valuationCapitalClaimCounts",
                )
                add(
                    errors,
                    audit_sentinels.get("valuationCapitalClaimCells") is None,
                    "V4 workbook audit cannot declare V5 valuationCapitalClaimCells",
                )
            peer_distribution = (
                scenario_policy.get("targetBlock", {}).get(
                    "peerYieldDistribution"
                )
                if isinstance(scenario_policy, dict)
                and isinstance(scenario_policy.get("targetBlock"), dict)
                else None
            )
            peer_count = (
                peer_distribution.get("peerCount")
                if isinstance(peer_distribution, dict)
                else None
            )
            add(
                errors,
                isinstance(peer_count, int)
                and not isinstance(peer_count, bool)
                and 5 <= peer_count <= 12,
                "pre-profit canonical peer count must be 5 through 12",
            )
            if isinstance(peer_count, int) and not isinstance(peer_count, bool):
                v4_peer_count = peer_count
    else:
        add(
            errors,
            audit.get("valuationFormulaProfile") is None,
            "non-V4 workbook audit cannot declare valuationFormulaProfile",
        )
        add(
            errors,
            audit.get("valuationPolicy") is None,
            "non-V4 workbook audit cannot declare valuationPolicy",
        )
        audit_sentinels = audit.get("sentinelCells")
        if isinstance(audit_sentinels, dict):
            add(
                errors,
                audit_sentinels.get("valuationPolicyCells") is None,
                "non-V4 workbook audit cannot declare valuationPolicyCells",
            )
            add(
                errors,
                audit_sentinels.get("valuationShareCountCells") is None,
                "non-V4 workbook audit cannot declare valuationShareCountCells",
            )
            add(
                errors,
                audit_sentinels.get("valuationCapitalClaimCounts") is None,
                "non-pre-profit workbook audit cannot declare valuationCapitalClaimCounts",
            )
            add(
                errors,
                audit_sentinels.get("valuationCapitalClaimCells") is None,
                "non-pre-profit workbook audit cannot declare valuationCapitalClaimCells",
            )
    required_cells = audit.get("requiredCells")
    try:
        formula_contract = workbook_required_formula_contract(
            research_only=research_only,
            valuation_formula_profile=valuation_formula_profile,
            v4_peer_count=v4_peer_count,
            v4_ordinary_claim_count=v4_ordinary_claim_count,
            **v5_formula_contract_args,
        )
    except ValueError as exc:
        errors.append(f"workbook formula contract is invalid: {exc}")
        formula_contract = {}
    expected_formula_locations = {
        f"{sheet}!{cell}" for sheet, cell in formula_contract
    }
    add(errors, isinstance(required_cells, dict), "workbook audit requiredCells must be an object")
    if isinstance(required_cells, dict):
        add(errors, set(required_cells) == expected_formula_locations, "workbook audit requiredCells differ from the fixed formula contract")
        if isinstance(formula_count, int) and not isinstance(formula_count, bool):
            add(errors, formula_count >= len(required_cells), "workbook audit formulaCount is smaller than requiredCells")
        for location, evidence in required_cells.items():
            add(errors, isinstance(evidence, dict), f"workbook audit formula evidence is invalid for {location}")
            if isinstance(evidence, dict):
                add(errors, isinstance(evidence.get("formula"), str) and evidence["formula"].startswith("="), f"workbook audit formula is missing for {location}")
                add(
                    errors,
                    "cachedValue" in evidence
                    and (research_only or evidence.get("cachedValue") is not None),
                    f"workbook audit cached value is missing for {location}",
                )

    checks = audit.get("checks")
    check_contracts = (
        WORKBOOK_RESEARCH_ONLY_CHECK_ROWS if research_only else WORKBOOK_CHECK_ROWS
    )
    if research_only:
        add(
            errors,
            audit.get("checkProfile") == "research_only",
            "research-only workbook audit checkProfile must be research_only",
        )
    elif "checkProfile" in audit:
        add(
            errors,
            audit.get("checkProfile") == "full",
            "valued workbook audit checkProfile must be full",
        )
    check_range = "RO-001 through RO-006" if research_only else "CHK-001 through CHK-006"
    add(
        errors,
        isinstance(checks, list) and len(checks) == len(check_contracts),
        f"workbook audit must contain exactly {check_range}",
    )
    if isinstance(checks, list):
        for index, contract in enumerate(check_contracts):
            if index >= len(checks) or not isinstance(checks[index], dict):
                errors.append(f"workbook audit check {contract['id']} is missing")
                continue
            check = checks[index]
            row = contract["row"]
            add(errors, check.get("id") == contract["id"], f"workbook audit check {index + 1} ID differs from {contract['id']}")
            add(errors, check.get("semanticKey") == contract["semanticKey"], f"workbook audit {contract['id']} semantic key differs")
            add(errors, check.get("status") == "OK", f"workbook audit {contract['id']} status is not OK")
            add(errors, check.get("statusCell") == f"Checks!C{row}", f"workbook audit {contract['id']} status cell differs")
            add(errors, check.get("actualCell") == f"Checks!E{row}", f"workbook audit {contract['id']} actual cell differs")
            add(errors, check.get("formulaEvidence") == contract["evidence"], f"workbook audit {contract['id']} formula evidence differs")
            add(errors, "actual" in check and check.get("actual") is not None, f"workbook audit {contract['id']} actual value is missing")
            add(errors, "expected" in check and check.get("expected") is not None, f"workbook audit {contract['id']} expected value is missing")
            tolerance = check.get("tolerance")
            add(errors, is_number(tolerance) and close_enough(float(tolerance), WORKBOOK_CHECK_TOLERANCE), f"workbook audit {contract['id']} tolerance differs")

    number_formats = audit.get("numberFormats")
    add(errors, isinstance(number_formats, list), "workbook audit numberFormats must be an array")
    for entry in number_formats if isinstance(number_formats, list) else []:
        add(errors, isinstance(entry, dict) and entry.get("percent") is False, "workbook audit contains a percent-formatted price or target")
    return audit


def validate_valuation_eligibility_binding(
    *,
    canonical: dict[str, Any] | None,
    eligibility: dict[str, Any] | None,
    errors: list[str],
) -> None:
    canonical_eligibility = (
        canonical.get("valuationModel", {}).get("eligibility")
        if isinstance(canonical, dict)
        and isinstance(canonical.get("valuationModel"), dict)
        else None
    )
    add(
        errors,
        isinstance(eligibility, dict) and canonical_eligibility == eligibility,
        "canonical valuation eligibility differs from the bound eligibility artifact",
    )


def validate_valuation_policy_selection_binding(
    *,
    selection: dict[str, Any] | None,
    canonical: dict[str, Any] | None,
    eligibility: dict[str, Any] | None,
    publication_mode: str,
    valuation_policy: dict[str, Any] | None,
    policy_set_version: str | None = None,
    ticker: str,
    market_data_date: Any,
    sources: list[dict[str, Any]],
    errors: list[str],
) -> None:
    add(
        errors,
        isinstance(selection, dict),
        "valuation policy selection artifact must be valid JSON",
    )
    if not isinstance(selection, dict):
        return
    if policy_set_version is None:
        policy_set_version = selection.get("policySetVersion")
    add(
        errors,
        policy_set_version in {VALUATION_POLICY_SET_V2, VALUATION_POLICY_SET_V3},
        "valuation policy selection binding requires policy-set V2 or V3",
    )
    errors.extend(
        f"valuation policy selection artifact: {message}"
        for message in validate_valuation_policy_selection(selection, sources=sources)
    )
    expected_selection_schema = (
        VALUATION_POLICY_SELECTION_SCHEMA_VERSION_V3
        if policy_set_version == VALUATION_POLICY_SET_V3
        else VALUATION_POLICY_SELECTION_SCHEMA_VERSION
    )
    add(
        errors,
        selection.get("schemaVersion") == expected_selection_schema,
        "valuation policy selection artifact schemaVersion differs from the run policy set",
    )
    add(
        errors,
        selection.get("policySetVersion") == policy_set_version,
        "valuation policy selection artifact policySetVersion differs from the manifest",
    )
    add(errors, selection.get("ticker") == ticker, "valuation policy selection ticker differs from manifest")
    canonical_scenario = (
        canonical.get("valuationModel", {}).get("scenarioPolicy")
        if isinstance(canonical, dict)
        and isinstance(canonical.get("valuationModel"), dict)
        else None
    )
    expected_selection_as_of = (
        canonical_scenario.get("asOfDate")
        if isinstance(canonical_scenario, dict)
        else eligibility.get("asOfDate")
        if isinstance(eligibility, dict)
        else None
    )
    add(
        errors,
        selection.get("marketDataAsOf") == market_data_date,
        "valuation policy selection marketDataAsOf differs from the manifest",
    )
    add(
        errors,
        isinstance(expected_selection_as_of, str)
        and selection.get("asOfDate") == expected_selection_as_of,
        "valuation policy selection asOfDate differs from the canonical release",
    )
    if publication_mode == "research_only":
        add(
            errors,
            selection.get("selectedPolicyId") is None
            and selection.get("selectedPolicy") is None,
            "research-only publication requires every selected-policy attempt to be ineligible",
        )
        try:
            expected_attempts = eligibility_attempts_from_selection(selection)
        except ValuationPolicyDispatchError as exc:
            errors.append(f"valuation policy selection cannot derive eligibility: {exc}")
        else:
            actual_attempts = (
                eligibility.get("policyAttempts")
                if isinstance(eligibility, dict)
                else None
            )
            add(
                errors,
                actual_attempts == expected_attempts,
                "valuation eligibility attempts differ from deterministic policy selection",
            )
        try:
            expected_eligibility = (
                build_valuation_eligibility_from_selection(
                    selection,
                    research_date=eligibility.get("asOfDate"),
                    reason=eligibility.get("reason"),
                    unlock_condition=eligibility.get("unlockCondition"),
                )
                if isinstance(eligibility, dict)
                else None
            )
        except ValuationPolicyDispatchError as exc:
            errors.append(
                f"valuation policy selection cannot project eligibility: {exc}"
            )
        else:
            add(
                errors,
                expected_eligibility is not None
                and eligibility == expected_eligibility,
                "valuation eligibility differs from the packaged selector projection",
            )
        add(
            errors,
            canonical_scenario is None,
            "research-only canonical packet cannot contain a selected scenarioPolicy",
        )
        return

    selected_policy = selection.get("selectedPolicy")
    scenario_schema = (
        canonical_scenario.get("schemaVersion")
        if isinstance(canonical_scenario, dict)
        else None
    )
    scenario_mode = (
        canonical_scenario.get("inputs", {}).get("forecastMode")
        if isinstance(canonical_scenario, dict)
        and isinstance(canonical_scenario.get("inputs"), dict)
        else None
    )
    if scenario_schema == "scenario-policy-v2":
        expected_selected_id = (
            "ordinary_source_forward"
            if scenario_mode == "source_forward"
            else "ordinary_reported_trend"
        )
    elif scenario_schema == "scenario-policy-v3":
        expected_selected_id = "issuer_adjusted_reported_trend"
    elif scenario_schema in {
        PREPROFIT_POLICY_SCHEMA_VERSION,
        CONTROLLED_CLAIMS_POLICY_SCHEMA_VERSION,
    }:
        expected_selected_id = PREPROFIT_POLICY_ID
    else:
        expected_selected_id = None
    add(
        errors,
        isinstance(selected_policy, dict) and selected_policy == canonical_scenario,
        "canonical scenarioPolicy differs from deterministic policy selection",
    )
    add(
        errors,
        expected_selected_id is not None
        and selection.get("selectedPolicyId") == expected_selected_id,
        "selected policy ID differs from the canonical scenario policy",
    )
    attempts = selection.get("attempts")
    selected_index = (
        list(VALUATION_POLICY_ORDER_V2).index(expected_selected_id)
        if expected_selected_id in VALUATION_POLICY_ORDER_V2
        else -1
    )
    expected_ids = list(VALUATION_POLICY_ORDER_V2)[: selected_index + 1]
    expected_statuses = ["ineligible"] * selected_index + ["selected"]
    add(
        errors,
        isinstance(attempts, list)
        and [row.get("policyId") for row in attempts if isinstance(row, dict)]
        == expected_ids
        and [row.get("status") for row in attempts if isinstance(row, dict)]
        == expected_statuses,
        "valued publication lacks exact ordered predecessor proof",
    )
    if expected_selected_id == PREPROFIT_POLICY_ID:
        for field in (
            "policyId",
            "schemaVersion",
            "methodVersion",
            "inputSha256",
            "targetInputSha256",
            "targetBlockSha256",
            "scenarioPolicySha256",
        ):
            add(
                errors,
                isinstance(valuation_policy, dict)
                and isinstance(selected_policy, dict)
                and valuation_policy.get(field) == selected_policy.get(field),
                f"manifest valuationPolicy.{field} differs from the policy selected by the dispatcher",
            )
        add(
            errors,
            isinstance(valuation_policy, dict)
            and valuation_policy.get("policySetVersion") == policy_set_version,
            "manifest valuationPolicy policy set differs from the selector proof",
        )
    else:
        add(
            errors,
            valuation_policy is None,
            "ordinary scenario-policy selection cannot carry a pre-profit valuationPolicy identity",
        )


def expected_site_valuation_eligibility(
    eligibility: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Derive the only allowed user-facing eligibility summary.

    Sites may re-label the canonical policyAttempts for presentation, but it
    may not omit, reorder, or paraphrase them.  This keeps V1's three attempts
    and V2's four attempts exactly synchronized with the bound artifact.
    """

    if not isinstance(eligibility, dict):
        return None
    attempts = eligibility.get("policyAttempts")
    if not isinstance(attempts, list):
        return None
    attempted_modes: list[dict[str, Any]] = []
    for attempt in attempts:
        if not isinstance(attempt, dict):
            return None
        reason_codes = attempt.get("reasonCodes")
        if not isinstance(reason_codes, list):
            return None
        reason_parts = [attempt.get("methodVersion"), *reason_codes]
        attempted_modes.append(
            {
                "mode": attempt.get("policyId"),
                "result": attempt.get("status"),
                "reason": ": ".join(
                    str(part) for part in reason_parts if isinstance(part, str) and part
                ),
            }
        )
    return {
        "status": "policy_ineligible",
        "blockerClass": eligibility.get("reasonCode"),
        "externalBlock": False,
        "reason": eligibility.get("reason"),
        "attemptedModes": attempted_modes,
        "unlockCondition": eligibility.get("unlockCondition"),
        "sourceIds": copy.deepcopy(eligibility.get("sourceIds")),
    }


def expected_sheet_formula_cells(audit: dict[str, Any]) -> dict[str, dict[str, Any]]:
    required_cells = audit.get("requiredCells")
    if not isinstance(required_cells, dict):
        return {}
    result: dict[str, dict[str, Any]] = {}
    for cell, evidence in required_cells.items():
        if isinstance(evidence, dict):
            result[cell] = {
                "cell": cell,
                "formula": evidence.get("formula"),
                "value": evidence.get("cachedValue"),
            }
    return result


def expected_v4_policy_cell_sentinels(
    valuation_policy: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    return {
        field: {
            "labelCell": f"Valuation Model!{contract['labelCell']}",
            "label": contract["label"],
            "valueCell": f"Valuation Model!{contract['valueCell']}",
            "value": valuation_policy.get(field),
        }
        for field, contract in V4_POLICY_IDENTITY_CELLS.items()
    }


def expected_v5_policy_cell_sentinels(
    valuation_policy: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    return {
        field: {
            "labelCell": f"Valuation Model!{contract['labelCell']}",
            "label": contract["label"],
            "valueCell": f"Valuation Model!{contract['valueCell']}",
            "value": valuation_policy.get(field),
        }
        for field, contract in V5_POLICY_IDENTITY_CELLS.items()
    }


def expected_policy_cell_sentinels(
    valuation_policy: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    contract = preprofit_policy_contract(valuation_policy)
    if contract is None:
        raise ValueError("valuation policy does not identify an installed pre-profit lane")
    if contract["schemaVersion"] == CONTROLLED_CLAIMS_POLICY_SCHEMA_VERSION:
        return expected_v5_policy_cell_sentinels(valuation_policy)
    return expected_v4_policy_cell_sentinels(valuation_policy)


def expected_sheet_sentinels(
    canonical: dict[str, Any],
    *,
    valuation_eligibility_sha256: str | None = None,
) -> dict[str, Any] | None:
    valuation = canonical.get("valuationModel")
    decision = canonical.get("decision")
    technical = canonical.get("technicalSetup")
    if not all(isinstance(value, dict) for value in (valuation, decision, technical)):
        return None
    if canonical_publication_mode(canonical) == "research_only":
        eligibility = (
            valuation.get("eligibility")
            if isinstance(valuation.get("eligibility"), dict)
            else {}
        )
        return {
            "publicationMode": "research_only",
            "valuationStatus": valuation.get("status"),
            "eligibilityStatus": eligibility.get("status"),
            "eligibilityReasonCode": eligibility.get("reasonCode"),
            "valuationEligibilitySha256": valuation_eligibility_sha256,
            "investmentDecisionStatus": decision.get(
                "investmentDecisionStatus"
            ),
            "recommendation": None,
            "currentPrice": valuation.get("currentPrice"),
            "bearTarget": None,
            "baseTarget": None,
            "bullTarget": None,
            "scenarioProbabilities": {key: None for key in ("bear", "base", "bull")},
            "scenarioReturns": {key: None for key in ("bear", "base", "bull")},
            "probabilitySum": None,
            "expectedTarget": None,
            "expectedReturn": None,
            "probabilityOfLoss": None,
            "conditionalExpectedLoss": None,
            "twoXRequiredPrice": None,
            "twoXVerdict": None,
            "dilutionPct": None,
            "valuationEntryCeiling": None,
            "technicalBuyRange": decision.get("technicalBuyRange"),
            "actionableBuyRange": None,
            "entryBindingConstraint": None,
            "buyRange": None,
            "technicalPosture": decision.get("technicalPosture"),
            "nearestSupport": technical.get("nearestSupport"),
            "nearestResistance": technical.get("nearestResistance"),
            "sourceIds": decision.get("sourceIds"),
            "bridgeIds": decision.get("bridgeIds"),
        }
    scenarios = valuation.get("scenarios")
    if not isinstance(scenarios, list):
        return None
    by_id = {
        str(row.get("id", row.get("scenarioId", ""))).lower(): row
        for row in scenarios
        if isinstance(row, dict)
    }
    if set(by_id) != {"bear", "base", "bull"}:
        return None
    two_x = valuation.get("twoX") if isinstance(valuation.get("twoX"), dict) else {}
    dilution = decision.get("dilution") if isinstance(decision.get("dilution"), dict) else {}
    sentinels = {
        "recommendation": decision.get("recommendationClass"),
        "currentPrice": valuation.get("currentPrice"),
        "bearTarget": by_id["bear"].get("targetPrice"),
        "baseTarget": by_id["base"].get("targetPrice"),
        "bullTarget": by_id["bull"].get("targetPrice"),
        "scenarioProbabilities": {
            scenario_id: by_id[scenario_id].get("probability")
            for scenario_id in ("bear", "base", "bull")
        },
        "scenarioReturns": {
            scenario_id: by_id[scenario_id].get("return")
            for scenario_id in ("bear", "base", "bull")
        },
        "probabilitySum": math.fsum(float(by_id[scenario_id]["probability"]) for scenario_id in ("bear", "base", "bull")),
        "expectedTarget": valuation.get("expectedTarget"),
        "expectedReturn": valuation.get("expectedReturn"),
        "probabilityOfLoss": valuation.get("probabilityOfLoss"),
        "conditionalExpectedLoss": valuation.get("conditionalExpectedLoss"),
        "twoXRequiredPrice": two_x.get("requiredPrice"),
        "twoXVerdict": two_x.get("verdict"),
        "dilutionPct": dilution.get("dilutionPct"),
        "valuationEntryCeiling": decision.get("valuationEntryCeiling"),
        "technicalBuyRange": decision.get("technicalBuyRange"),
        "actionableBuyRange": decision.get("actionableBuyRange"),
        "entryBindingConstraint": (
            decision.get("entryPolicy", {}).get("bindingConstraint")
            if isinstance(decision.get("entryPolicy"), dict)
            else None
        ),
        "buyRange": decision.get("buyRange"),
        "technicalPosture": decision.get("technicalPosture"),
        "nearestSupport": technical.get("nearestSupport"),
        "nearestResistance": technical.get("nearestResistance"),
        "sourceIds": decision.get("sourceIds"),
        "bridgeIds": decision.get("bridgeIds"),
    }
    valuation_policy = valuation.get("policy")
    if isinstance(valuation_policy, dict):
        scenario_policy = valuation.get("scenarioPolicy")
        if not isinstance(scenario_policy, dict):
            return None
        policy_contract = preprofit_policy_contract(valuation_policy)
        if policy_contract is None:
            return None
        is_v5 = (
            policy_contract["schemaVersion"]
            == CONTROLLED_CLAIMS_POLICY_SCHEMA_VERSION
        )
        try:
            policy_cells = expected_policy_cell_sentinels(valuation_policy)
            profile_specific_sentinels = (
                {
                    "valuationCapitalClaimCounts": (
                        expected_v5_capital_claim_cell_sentinel_counts(canonical)
                    ),
                    "valuationCapitalClaimCells": (
                        expected_v5_capital_claim_cell_sentinels(canonical)
                    ),
                }
                if is_v5
                else {
                    "valuationShareCountCells": (
                        expected_v4_share_count_cell_sentinels(scenario_policy)
                    )
                }
            )
        except (KeyError, TypeError, ValueError):
            return None
        sentinels.update(
            {
                "valuationFormulaProfile": (
                    V5_VALUATION_FORMULA_PROFILE
                    if is_v5
                    else V4_VALUATION_FORMULA_PROFILE
                ),
                "valuationPolicy": copy.deepcopy(valuation_policy),
                "valuationPolicyCells": policy_cells,
                "targetInputSha256": valuation_policy.get("targetInputSha256"),
                "targetBlockSha256": valuation_policy.get("targetBlockSha256"),
                **profile_specific_sentinels,
            }
        )
    return sentinels


def validate_release_lineage(
    *,
    manifest: dict[str, Any],
    manifest_path: Path,
    artifacts: dict[str, Any],
    errors: list[str],
) -> None:
    has_release_kind = "releaseKind" in manifest
    has_lineage = "lineage" in manifest
    if not has_release_kind and not has_lineage:
        return

    add(errors, has_release_kind and has_lineage, "releaseKind and lineage must be declared together")
    release_kind = manifest.get("releaseKind")
    add(errors, release_kind in RELEASE_KINDS, f"releaseKind must be one of {sorted(RELEASE_KINDS)}")
    lineage = manifest.get("lineage")
    if release_kind == "initial":
        add(errors, lineage is None, "initial releases must have lineage null")
        return
    if release_kind not in {"editorial_revision", "analytical_revision"}:
        return

    add(errors, isinstance(lineage, dict), f"{release_kind} requires a lineage object")
    if not isinstance(lineage, dict):
        return
    parent_run_id = lineage.get("parentRunId")
    add(errors, isinstance(parent_run_id, str) and bool(parent_run_id.strip()), "lineage.parentRunId is required")
    add(errors, parent_run_id != manifest.get("runId"), "revision runId must differ from lineage.parentRunId")
    parent_sheet_id = lineage.get("parentSheetSpreadsheetId")
    add(
        errors,
        isinstance(parent_sheet_id, str) and bool(parent_sheet_id.strip()),
        "lineage.parentSheetSpreadsheetId is required",
    )

    prior_artifacts = lineage.get("priorArtifacts")
    add(errors, isinstance(prior_artifacts, dict), "lineage.priorArtifacts must be an object")
    if not isinstance(prior_artifacts, dict):
        prior_artifacts = {}
    revision_artifacts = REVISION_ARTIFACTS.copy()
    if manifest_publication_mode(manifest) == "research_only":
        revision_artifacts.insert(-1, VALUATION_ELIGIBILITY_ARTIFACT)
    for label in revision_artifacts:
        prior_ref = prior_artifacts.get(label)
        add(errors, isinstance(prior_ref, dict), f"lineage.priorArtifacts.{label} is required")
        if not isinstance(prior_ref, dict):
            continue
        prior_path = prior_ref.get("path")
        prior_hash = prior_ref.get("sha256")
        add(errors, isinstance(prior_path, str) and bool(prior_path.strip()), f"lineage.priorArtifacts.{label}.path is required")
        add(
            errors,
            isinstance(prior_hash, str) and bool(HEX64_RE.fullmatch(prior_hash)),
            f"lineage.priorArtifacts.{label}.sha256 must be 64 lowercase hex characters",
        )
        if "ticker" in prior_ref:
            add(errors, prior_ref.get("ticker") == manifest.get("ticker"), f"lineage.priorArtifacts.{label}.ticker must match run ticker")

    parent_canonical_hash = lineage.get("parentCanonicalSha256")
    add(
        errors,
        isinstance(parent_canonical_hash, str) and bool(HEX64_RE.fullmatch(parent_canonical_hash)),
        "lineage.parentCanonicalSha256 must be 64 lowercase hex characters",
    )
    prior_canonical = prior_artifacts.get("canonicalPacket")
    if isinstance(prior_canonical, dict):
        add(
            errors,
            parent_canonical_hash == prior_canonical.get("sha256"),
            "lineage.parentCanonicalSha256 differs from prior canonical artifact",
        )

    numeric_diff = lineage.get("numericDiff")
    add(errors, isinstance(numeric_diff, dict), "lineage.numericDiff must be an object")
    if isinstance(numeric_diff, dict):
        compared = numeric_diff.get("comparedLeafCount")
        differences = numeric_diff.get("differenceCount")
        compared_valid = isinstance(compared, int) and not isinstance(compared, bool) and compared > 0
        differences_valid = isinstance(differences, int) and not isinstance(differences, bool) and differences >= 0
        add(errors, compared_valid, "lineage.numericDiff.comparedLeafCount must be a positive integer")
        add(errors, differences_valid, "lineage.numericDiff.differenceCount must be a nonnegative integer")
        if compared_valid and differences_valid:
            add(errors, differences <= compared, "lineage.numericDiff.differenceCount cannot exceed comparedLeafCount")
        if "sha256" in numeric_diff:
            digest = numeric_diff.get("sha256")
            add(
                errors,
                isinstance(digest, str) and bool(HEX64_RE.fullmatch(digest)),
                "lineage.numericDiff.sha256 must be 64 lowercase hex characters",
            )
        if release_kind == "editorial_revision":
            add(errors, differences_valid and differences == 0, "editorial_revision requires zero numeric-leaf differences")

    labels_to_compare: list[str] = []
    if reached(manifest, "local_built"):
        labels_to_compare.extend(LOCAL_ARTIFACTS)
        if manifest_publication_mode(manifest) == "research_only":
            labels_to_compare.append(VALUATION_ELIGIBILITY_ARTIFACT)
    if reached(manifest, "site_validated"):
        labels_to_compare.append(SITE_ARTIFACT)
    for label in labels_to_compare:
        current_ref = artifacts.get(label)
        prior_ref = prior_artifacts.get(label)
        if not isinstance(current_ref, dict) or not isinstance(prior_ref, dict):
            continue
        current_path = current_ref.get("path")
        prior_path = prior_ref.get("path")
        if current_path and prior_path:
            add(
                errors,
                resolve_path(manifest_path, current_path) != resolve_path(manifest_path, prior_path),
                f"revision artifact {label} must use a new path instead of overwriting its parent",
            )
    if reached(manifest, "sheet_verified"):
        sheet = manifest.get("sheet") if isinstance(manifest.get("sheet"), dict) else {}
        add(
            errors,
            bool(sheet.get("spreadsheetId")) and sheet.get("spreadsheetId") != parent_sheet_id,
            "revision must use a new Google Sheet spreadsheetId",
        )


def validate_site_snapshot(
    *,
    manifest: dict[str, Any],
    artifacts: dict[str, Any],
    path: Path,
    errors: list[str],
    valuation_eligibility: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    try:
        snapshot = load_json(path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"Sites snapshot is not valid JSON: {exc}")
        return None

    audit = snapshot.get("audit") if isinstance(snapshot.get("audit"), dict) else {}
    snapshot_sheet = audit.get("sheet") if isinstance(audit.get("sheet"), dict) else None
    manifest_sheet = manifest.get("sheet") if isinstance(manifest.get("sheet"), dict) else {}
    binding_declared = (
        "releaseKind" in manifest
        or "verifiedAt" in manifest_sheet
        or "runId" in audit
        or "canonicalResearchSha256" in audit
        or "sheet" in audit
    )
    if not binding_declared:
        return snapshot

    add(errors, isinstance(snapshot.get("audit"), dict), "Sites snapshot audit binding is required")
    add(errors, audit.get("runId") == manifest.get("runId"), "Sites snapshot runId differs from manifest")
    canonical_ref = artifacts.get("canonicalPacket") if isinstance(artifacts, dict) else None
    canonical_hash = canonical_ref.get("sha256") if isinstance(canonical_ref, dict) else None
    add(
        errors,
        audit.get("canonicalResearchSha256") == canonical_hash,
        "Sites snapshot canonical hash differs from canonical artifact",
    )
    if manifest_publication_mode(manifest) == "research_only":
        eligibility_ref = artifacts.get(VALUATION_ELIGIBILITY_ARTIFACT)
        eligibility_hash = (
            eligibility_ref.get("sha256")
            if isinstance(eligibility_ref, dict)
            else None
        )
        add(
            errors,
            audit.get("publicationMode") == "research_only",
            "Sites snapshot publicationMode must be research_only",
        )
        add(
            errors,
            audit.get("valuationEligibilitySha256") == eligibility_hash,
            "Sites snapshot valuation eligibility hash differs from the bound artifact",
        )
        snapshot_valuation = (
            snapshot.get("valuation")
            if isinstance(snapshot.get("valuation"), dict)
            else {}
        )
        add(
            errors,
            snapshot_valuation.get("eligibility")
            == expected_site_valuation_eligibility(valuation_eligibility),
            "Sites snapshot valuation eligibility summary differs from the bound eligibility artifact",
        )
    add(errors, isinstance(snapshot_sheet, dict), "Sites snapshot audit.sheet binding is required")
    sheet_url = manifest_sheet.get("url")
    sheet_id = manifest_sheet.get("spreadsheetId")
    verified_at = manifest_sheet.get("verifiedAt")
    links = snapshot.get("links") if isinstance(snapshot.get("links"), dict) else {}
    linked_url = links.get("googleSheet")
    if isinstance(snapshot_sheet, dict):
        add(
            errors,
            snapshot_sheet.get("spreadsheetId") == sheet_id,
            "Sites snapshot Sheet spreadsheetId differs from verified Sheet",
        )
        add(errors, snapshot_sheet.get("url") == sheet_url, "Sites snapshot Sheet URL differs from verified Sheet")
        add(
            errors,
            snapshot_sheet.get("verifiedAt") == verified_at,
            "Sites snapshot Sheet verifiedAt differs from verified Sheet",
        )
        parse_timestamp(snapshot_sheet.get("verifiedAt"), "Sites snapshot audit.sheet.verifiedAt", errors)
    add(errors, linked_url == sheet_url, "Sites snapshot Google Sheet link differs from verified Sheet URL")
    add(
        errors,
        google_sheet_id(linked_url) == sheet_id,
        "Sites snapshot Google Sheet link points to a stale spreadsheetId",
    )
    verified_timestamp = parse_timestamp(verified_at, "sheet.verifiedAt", errors)
    generated_timestamp = parse_timestamp(audit.get("generatedAt"), "Sites snapshot audit.generatedAt", errors)
    if verified_timestamp is not None and generated_timestamp is not None:
        add(
            errors,
            generated_timestamp >= verified_timestamp,
            "Sites snapshot was generated before the Sheet was verified",
        )
    return snapshot


def validate_driver_sheet_readback(
    *,
    manifest: dict[str, Any],
    manifest_path: Path,
    artifacts: dict[str, Any],
    canonical_drivers: dict[str, Any],
    site_snapshot: dict[str, Any] | None,
    sites: dict[str, Any],
    errors: list[str],
) -> None:
    ticker = str(manifest.get("ticker") or "")
    readback_path = validate_artifact_ref(
        manifest_path,
        ticker,
        DRIVER_SHEET_ARTIFACT,
        artifacts.get(DRIVER_SHEET_ARTIFACT),
        errors,
    )
    if readback_path is None:
        return
    try:
        readback = load_json(readback_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors.append(f"Driver Sheet readback is not valid JSON: {exc}")
        return

    spreadsheet_id = readback.get("spreadsheetId")
    spreadsheet_url = readback.get("spreadsheetUrl")
    captured_at = readback.get("capturedAt")
    model_sha = canonical_drivers.get("modelSha256")
    canonical_url = canonical_drivers.get("googleSheetUrl")
    add(errors, readback.get("ticker") == ticker, "wrong-ticker identity in Driver Sheet readback")
    add(errors, readback.get("runId") == manifest.get("runId"), "Driver Sheet readback runId differs from manifest")
    add(errors, readback.get("nativeGoogleSheet") is True, "Driver Sheet readback must verify a native Google Sheet")
    add(errors, isinstance(spreadsheet_id, str) and bool(spreadsheet_id), "Driver Sheet readback spreadsheetId is required")
    add(
        errors,
        isinstance(spreadsheet_url, str) and bool(GOOGLE_SHEET_RE.fullmatch(spreadsheet_url)),
        "Driver Sheet readback spreadsheetUrl is not a native Google Sheets URL",
    )
    add(
        errors,
        bool(spreadsheet_id) and google_sheet_id(spreadsheet_url) == spreadsheet_id,
        "Driver Sheet readback URL spreadsheetId differs from spreadsheetId",
    )
    add(
        errors,
        isinstance(canonical_url, str) and bool(GOOGLE_SHEET_RE.fullmatch(canonical_url)),
        "canonical Business Drivers googleSheetUrl is required for V2",
    )
    add(errors, spreadsheet_url == canonical_url, "Driver Sheet readback URL differs from canonical Business Drivers googleSheetUrl")
    add(errors, readback.get("modelSha256") == model_sha, "Driver Sheet readback model hash differs from canonical Business Drivers")
    captured_timestamp = parse_timestamp(captured_at, "Driver Sheet readback capturedAt", errors)
    source_workbook_sha = readback.get("sourceWorkbookSha256")
    if source_workbook_sha is not None:
        add(
            errors,
            isinstance(source_workbook_sha, str) and bool(HEX64_RE.fullmatch(source_workbook_sha)),
            "Driver Sheet readback sourceWorkbookSha256 must be 64 lowercase hex characters",
        )

    links = site_snapshot.get("links") if isinstance(site_snapshot, dict) and isinstance(site_snapshot.get("links"), dict) else {}
    audit = site_snapshot.get("audit") if isinstance(site_snapshot, dict) and isinstance(site_snapshot.get("audit"), dict) else {}
    snapshot_binding = audit.get("driverSheet") if isinstance(audit.get("driverSheet"), dict) else None
    add(errors, isinstance(snapshot_binding, dict), "Sites snapshot audit.driverSheet binding is required for Business Drivers V2")
    add(errors, links.get("driverModel") == spreadsheet_url, "Sites snapshot driverModel link differs from verified Driver Sheet")
    add(errors, links.get("driverModel") == canonical_url, "Sites snapshot driverModel link differs from canonical Business Drivers googleSheetUrl")
    if isinstance(snapshot_binding, dict):
        add(
            errors,
            snapshot_binding.get("spreadsheetId") == spreadsheet_id,
            "Sites snapshot Driver Sheet spreadsheetId differs from readback",
        )
        add(errors, snapshot_binding.get("url") == spreadsheet_url, "Sites snapshot Driver Sheet URL differs from readback")
        add(errors, snapshot_binding.get("verifiedAt") == captured_at, "Sites snapshot Driver Sheet verifiedAt differs from readback")
        add(errors, snapshot_binding.get("modelSha256") == model_sha, "Sites snapshot Driver Sheet model hash differs from canonical Business Drivers")
        add(
            errors,
            snapshot_binding.get("sourceWorkbookSha256") == source_workbook_sha,
            "Sites snapshot Driver Sheet sourceWorkbookSha256 differs from readback",
        )
        parse_timestamp(snapshot_binding.get("verifiedAt"), "Sites snapshot audit.driverSheet.verifiedAt", errors)
    generated_timestamp = parse_timestamp(audit.get("generatedAt"), "Sites snapshot audit.generatedAt", errors)
    if captured_timestamp is not None and generated_timestamp is not None:
        add(
            errors,
            generated_timestamp >= captured_timestamp,
            "Sites snapshot was generated before the Driver Sheet was verified",
        )

    add(errors, sites.get("driversSpreadsheetId") == spreadsheet_id, "sites.driversSpreadsheetId differs from Driver Sheet readback")
    add(errors, sites.get("driversSheetUrl") == spreadsheet_url, "sites.driversSheetUrl differs from Driver Sheet readback")
    add(errors, sites.get("driversSheetVerifiedAt") == captured_at, "sites.driversSheetVerifiedAt differs from Driver Sheet readback")
    if "driversSourceWorkbookSha256" in sites or source_workbook_sha is not None:
        add(
            errors,
            sites.get("driversSourceWorkbookSha256") == source_workbook_sha,
            "sites.driversSourceWorkbookSha256 differs from Driver Sheet readback",
        )


def validate_sheet_v3(
    *,
    manifest: dict[str, Any],
    artifacts: dict[str, Any],
    canonical: dict[str, Any] | None,
    audit: dict[str, Any] | None,
    errors: list[str],
) -> None:
    sheet = manifest.get("sheet")
    add(errors, isinstance(sheet, dict), "sheet must be an object")
    if not isinstance(sheet, dict):
        return
    ticker = manifest.get("ticker")
    add(errors, sheet.get("ticker") == ticker, "wrong-ticker identity in Sheet")
    add(errors, sheet.get("runId") == manifest.get("runId"), "Sheet runId differs from manifest")
    add(errors, sheet.get("nativeGoogleSheet") is True, "Sheet must be a native Google Sheet")
    add(errors, isinstance(sheet.get("url"), str) and bool(GOOGLE_SHEET_RE.fullmatch(sheet["url"])), "Sheet URL is blank or not a native Google Sheets URL")
    add(errors, bool(sheet.get("spreadsheetId")), "sheet.spreadsheetId is required")
    add(
        errors,
        bool(sheet.get("spreadsheetId")) and google_sheet_id(sheet.get("url")) == sheet.get("spreadsheetId"),
        "Sheet URL spreadsheetId differs from sheet.spreadsheetId",
    )
    if "releaseKind" in manifest or "verifiedAt" in sheet:
        parse_timestamp(sheet.get("verifiedAt"), "sheet.verifiedAt", errors)
    add(errors, sheet.get("tabs") == REQUIRED_TABS, "Sheet must contain the exact 14-tab order")
    canonical_ref = artifacts.get("canonicalPacket") if isinstance(artifacts, dict) else None
    canonical_hash = canonical_ref.get("sha256") if isinstance(canonical_ref, dict) else None
    add(errors, sheet.get("canonicalResearchSha256") == canonical_hash, "Sheet canonical hash differs from canonical artifact")
    if isinstance(canonical, dict):
        sources = canonical.get("sources") if isinstance(canonical.get("sources"), list) else []
        add(errors, sheet.get("sourceCount") == len(sources), "Sheet sourceCount does not reconcile")
        eligibility_ref = (
            artifacts.get(VALUATION_ELIGIBILITY_ARTIFACT)
            if isinstance(artifacts, dict)
            else None
        )
        eligibility_sha256 = (
            eligibility_ref.get("sha256")
            if isinstance(eligibility_ref, dict)
            else None
        )
        expected_sentinels = expected_sheet_sentinels(
            canonical,
            valuation_eligibility_sha256=eligibility_sha256,
        )
        add(errors, expected_sentinels is not None and sheet.get("sentinels") == expected_sentinels, "Sheet finance sentinels differ from canonical packet")
        valuation = canonical.get("valuationModel")
        valuation_policy = (
            valuation.get("policy") if isinstance(valuation, dict) else None
        )
        if isinstance(valuation_policy, dict) and isinstance(audit, dict):
            audit_sentinels = audit.get("sentinelCells")
            audit_policy_cells = (
                audit_sentinels.get("valuationPolicyCells")
                if isinstance(audit_sentinels, dict)
                else None
            )
            audit_share_count_cells = (
                audit_sentinels.get("valuationShareCountCells")
                if isinstance(audit_sentinels, dict)
                else None
            )
            audit_capital_claim_counts = (
                audit_sentinels.get("valuationCapitalClaimCounts")
                if isinstance(audit_sentinels, dict)
                else None
            )
            audit_capital_claim_cells = (
                audit_sentinels.get("valuationCapitalClaimCells")
                if isinstance(audit_sentinels, dict)
                else None
            )
            sheet_sentinels = sheet.get("sentinels")
            sheet_policy_cells = (
                sheet_sentinels.get("valuationPolicyCells")
                if isinstance(sheet_sentinels, dict)
                else None
            )
            sheet_share_count_cells = (
                sheet_sentinels.get("valuationShareCountCells")
                if isinstance(sheet_sentinels, dict)
                else None
            )
            sheet_capital_claim_counts = (
                sheet_sentinels.get("valuationCapitalClaimCounts")
                if isinstance(sheet_sentinels, dict)
                else None
            )
            sheet_capital_claim_cells = (
                sheet_sentinels.get("valuationCapitalClaimCells")
                if isinstance(sheet_sentinels, dict)
                else None
            )
            add(
                errors,
                sheet_policy_cells == audit_policy_cells,
                "Sheet valuationPolicyCells differ from the audited workbook readback",
            )
            add(
                errors,
                sheet_share_count_cells == audit_share_count_cells,
                "Sheet valuationShareCountCells differ from the audited workbook readback",
            )
            add(
                errors,
                sheet_capital_claim_counts == audit_capital_claim_counts,
                "Sheet valuationCapitalClaimCounts differ from the audited workbook readback",
            )
            add(
                errors,
                sheet_capital_claim_cells == audit_capital_claim_cells,
                "Sheet valuationCapitalClaimCells differ from the audited workbook readback",
            )
    formula_errors = sheet.get("formulaErrors")
    add(errors, isinstance(formula_errors, list) and not formula_errors, "Sheet formula readback contains errors")
    if isinstance(audit, dict):
        add(errors, sheet.get("checks") == audit.get("checks"), "Sheet check readback differs from workbook audit")
        expected_cells = expected_sheet_formula_cells(audit)
        formula_cells = sheet.get("formulaCells")
        add(errors, isinstance(formula_cells, list) and len(formula_cells) == len(expected_cells), "Sheet formulaCells do not cover every audited formula cell")
        actual_cells: dict[str, dict[str, Any]] = {}
        for index, row in enumerate(formula_cells if isinstance(formula_cells, list) else []):
            add(errors, isinstance(row, dict), f"sheet.formulaCells[{index}] must be an object")
            if not isinstance(row, dict):
                continue
            cell = row.get("cell")
            add(errors, isinstance(cell, str) and bool(cell), f"sheet.formulaCells[{index}].cell is required")
            if isinstance(cell, str) and cell:
                add(errors, cell not in actual_cells, f"Sheet formulaCells contains duplicate cell {cell}")
                actual_cells[cell] = row
            add(errors, isinstance(row.get("formula"), str) and row["formula"].startswith("="), f"Sheet formula cell {cell or index} is literal or lacks a formula")
        add(errors, set(actual_cells) == set(expected_cells), "Sheet formulaCells differ from audited workbook cells")
        for cell, expected in expected_cells.items():
            if cell in actual_cells:
                add(errors, actual_cells[cell] == expected, f"Sheet formula cell {cell} differs from audited workbook")


def validate_presentation_v3(
    *,
    manifest: dict[str, Any],
    artifacts: dict[str, Any],
    errors: list[str],
) -> None:
    presentation = manifest.get("presentation")
    add(errors, isinstance(presentation, dict), "presentation must be an object")
    if not isinstance(presentation, dict):
        return
    workbook_ref = artifacts.get("workbook") if isinstance(artifacts, dict) else None
    workbook_hash = workbook_ref.get("sha256") if isinstance(workbook_ref, dict) else None
    add(errors, presentation.get("sourceWorkbookSha256") == workbook_hash, "presentation sourceWorkbookSha256 differs from workbook artifact")
    add(errors, presentation.get("workbookRenderedTabs") == REQUIRED_TABS, "presentation workbookRenderedTabs must equal the exact 14-tab order")
    previews = presentation.get("workbookPreviews")
    add(errors, isinstance(previews, list) and len(previews) == len(REQUIRED_TABS), "presentation must contain exactly 14 workbook preview hashes")
    if isinstance(previews, list):
        tabs: list[Any] = []
        file_names: set[str] = set()
        for index, preview in enumerate(previews):
            add(errors, isinstance(preview, dict), f"presentation.workbookPreviews[{index}] must be an object")
            if not isinstance(preview, dict):
                continue
            tab = preview.get("tab")
            file_name = preview.get("fileName")
            digest = preview.get("sha256")
            tabs.append(tab)
            add(
                errors,
                isinstance(file_name, str)
                and bool(file_name)
                and Path(file_name).name == file_name
                and "/" not in file_name
                and "\\" not in file_name
                and file_name not in {".", ".."},
                f"presentation preview {tab or index} fileName must be a basename",
            )
            if isinstance(file_name, str) and file_name:
                add(errors, file_name not in file_names, f"presentation preview fileName is duplicated: {file_name}")
                file_names.add(file_name)
            add(errors, isinstance(digest, str) and bool(HEX64_RE.fullmatch(digest)), f"presentation preview {tab or index} sha256 is invalid")
        add(errors, tabs == REQUIRED_TABS, "presentation preview tabs differ from exact 14-tab order")
    viewports = presentation.get("siteViewports")
    add(errors, isinstance(viewports, dict) and set(viewports) >= {"desktop", "mobile"}, "presentation.siteViewports must include desktop and mobile")
    if isinstance(viewports, dict):
        for name in ("desktop", "mobile"):
            viewport = viewports.get(name)
            add(errors, isinstance(viewport, dict), f"presentation.siteViewports.{name} must be an object")
            if isinstance(viewport, dict):
                add(errors, viewport.get("overflow") is False, f"presentation.siteViewports.{name} has overflow")
                hydration_errors = viewport.get("hydrationErrors")
                add(errors, isinstance(hydration_errors, int) and not isinstance(hydration_errors, bool) and hydration_errors == 0, f"presentation.siteViewports.{name} has hydration errors")
                add(errors, viewport.get("navigationPass") is True, f"presentation.siteViewports.{name}.navigationPass must be true")


def validate_manifest(manifest: dict[str, Any], manifest_path: Path, require_complete: bool = False) -> list[str]:
    errors: list[str] = []
    required_top = {
        "schemaVersion", "runId", "ticker", "company", "prompt", "mode", "model", "dates", "status",
        "resumeStatus", "dataQuality", "externalBlock", "stageHistory", "artifacts", "sources", "claims",
        "bridgeDecisions", "modelChanges", "technicalIndependence", "decision", "crossArtifactFacts",
        "marketAnchors", "sheet", "sites", "presentation", "gates",
    }
    add(errors, required_top <= set(manifest), f"missing top-level fields: {sorted(required_top - set(manifest))}")
    add(errors, manifest.get("schemaVersion") == SCHEMA_VERSION, f"schemaVersion must be {SCHEMA_VERSION}")
    ticker = manifest.get("ticker")
    add(errors, isinstance(ticker, str) and bool(TICKER_RE.fullmatch(ticker)), "ticker must be an uppercase public-security symbol")
    ticker = ticker if isinstance(ticker, str) else ""
    for field in ["runId", "company", "prompt"]:
        add(errors, bool(manifest.get(field)), f"{field} is required")
    add(errors, manifest.get("mode") in MODES, "mode must be full, quick, or technical_only")
    if "valuationPolicySetVersion" in manifest:
        add(
            errors,
            manifest.get("valuationPolicySetVersion") in VALUATION_POLICY_SET_VERSIONS,
            "valuationPolicySetVersion must be valuation-policy-set-v1, valuation-policy-set-v2, or valuation-policy-set-v3",
        )
    else:
        add(
            errors,
            is_grandfathered_policy_set_v1_manifest(manifest),
            "valuationPolicySetVersion is required unless this is a grandfathered complete V1 release",
        )
    publication_present = "publication" in manifest
    publication = manifest.get("publication")
    if publication_present:
        add(errors, isinstance(publication, dict), "publication must be an object")
        if isinstance(publication, dict):
            add(
                errors,
                set(publication) == {"mode"},
                "publication must contain exactly mode",
            )
            add(
                errors,
                publication.get("mode") is None
                or publication.get("mode") in PUBLICATION_MODES,
                f"publication.mode must be null or one of {sorted(PUBLICATION_MODES)}",
            )
    if reached(manifest, "local_built"):
        add(
            errors,
            not publication_present
            or manifest_publication_mode(manifest) in PUBLICATION_MODES,
            "publication.mode must be frozen before local_built",
        )
    valuation_policy = manifest.get("valuationPolicy")
    if valuation_policy is not None:
        errors.extend(
            preprofit_policy_identity_errors(valuation_policy, "valuationPolicy")
        )
        add(
            errors,
            manifest_valuation_policy_set_version(manifest)
            == valuation_policy.get("policySetVersion"),
            "pre-profit valuationPolicy policy set differs from valuationPolicySetVersion",
        )
        add(
            errors,
            manifest_publication_mode(manifest) != "research_only",
            "research-only runs cannot select a valuationPolicy",
        )
    model = manifest.get("model")
    add(errors, isinstance(model, dict) and bool(model.get("name")) and bool(model.get("reasoningEffort")), "model.name and model.reasoningEffort are required")
    dates = manifest.get("dates")
    add(errors, isinstance(dates, dict), "dates must be an object")
    if isinstance(dates, dict):
        for field in ["analysisDate", "researchAsOf", "marketDataAsOf"]:
            parse_date(dates.get(field), f"dates.{field}", errors)
        for field in ["createdAt", "updatedAt"]:
            add(errors, bool(dates.get(field)), f"dates.{field} is required")
    status = manifest.get("status")
    add(errors, status in ALL_STATUSES, "status is invalid")
    add(errors, manifest.get("dataQuality") in DATA_QUALITY, "dataQuality must be complete, partial, or blocked")
    gates = manifest.get("gates")
    add(errors, isinstance(gates, dict) and set(gates) == set(GATE_NAMES), "gates must contain exactly the eight release gates")
    if isinstance(gates, dict):
        for name in GATE_NAMES:
            gate = gates.get(name)
            add(errors, isinstance(gate, dict), f"gates.{name} must be an object")
            if isinstance(gate, dict):
                add(errors, gate.get("status") in GATE_STATUSES, f"gates.{name}.status is invalid")
        if (
            reached(manifest, "local_built")
            and manifest_publication_mode(manifest) == "research_only"
        ):
            finance = gates.get("finance")
            add(
                errors,
                isinstance(finance, dict)
                and finance.get("profile") == "research_only_withholding",
                "research-only finance gate profile must be research_only_withholding",
            )
        if reached(manifest, "local_built") and valuation_policy is not None:
            finance = gates.get("finance")
            policy_contract = preprofit_policy_contract(valuation_policy)
            expected_finance_profile = (
                policy_contract.get("financeProfile")
                if isinstance(policy_contract, dict)
                else None
            )
            add(
                errors,
                isinstance(finance, dict)
                and finance.get("profile") == expected_finance_profile,
                f"pre-profit finance gate profile must be {expected_finance_profile}",
            )
    history = manifest.get("stageHistory")
    add(errors, isinstance(history, list), "stageHistory must be an array")
    if isinstance(history, list):
        for index, item in enumerate(history):
            add(errors, isinstance(item, dict) and item.get("from") in ALL_STATUSES and item.get("to") in ALL_STATUSES and bool(item.get("at")), f"stageHistory[{index}] is invalid")

    if status == "blocked_external":
        block = manifest.get("externalBlock")
        add(errors, manifest.get("resumeStatus") in STAGES[:-1], "blocked_external requires a resumable prior stage")
        add(errors, isinstance(block, dict) and bool(block.get("reason")) and block.get("stage") == manifest.get("resumeStatus"), "blocked_external requires reason and matching stage")
        add(errors, manifest.get("dataQuality") == "blocked", "blocked_external requires dataQuality blocked")
    else:
        add(errors, manifest.get("resumeStatus") is None, "resumeStatus must be null outside blocked_external")
        add(errors, manifest.get("externalBlock") is None, "externalBlock must be null outside blocked_external")
        add(errors, manifest.get("dataQuality") != "blocked", "dataQuality blocked is reserved for blocked_external")

    if manifest.get("mode") != "full":
        add(
            errors,
            effective_status(manifest) == "research",
            "quick and technical_only runs cannot enter full-release states or claim completion",
        )
        if require_complete:
            errors.append("--require-complete is valid only for full mode")
        return errors

    artifact_paths: dict[str, Path] = {}
    artifacts = manifest.get("artifacts") if isinstance(manifest.get("artifacts"), dict) else {}
    add(errors, isinstance(manifest.get("artifacts"), dict), "artifacts must be an object")
    validate_release_lineage(
        manifest=manifest,
        manifest_path=manifest_path,
        artifacts=artifacts,
        errors=errors,
    )
    required_artifacts: list[str] = []
    if reached(manifest, "context_validated"):
        required_artifacts.append("contextPacket")
    if reached(manifest, "local_built"):
        required_artifacts = LOCAL_ARTIFACTS.copy()
        if manifest_publication_mode(manifest) == "research_only":
            required_artifacts.append(VALUATION_ELIGIBILITY_ARTIFACT)
        if manifest_valuation_policy_set_version(manifest) in {
            VALUATION_POLICY_SET_V2,
            VALUATION_POLICY_SET_V3,
        }:
            required_artifacts.append(VALUATION_POLICY_SELECTION_ARTIFACT)
    for label in required_artifacts:
        path = validate_artifact_ref(manifest_path, ticker, label, artifacts.get(label), errors)
        if path:
            artifact_paths[label] = path
    context_ref = artifacts.get("contextPacket") if isinstance(artifacts, dict) else None
    if reached(manifest, "context_validated") and isinstance(context_ref, dict):
        add(errors, context_ref.get("schemaVersion") == "context-packet-v1", "Context schema must be context-packet-v1")
        add(errors, context_ref.get("validated") is True and bool(context_ref.get("validatorVersion")), "Context packet must record successful validator output")

    source_by_id: dict[str, Any] = {}
    claim_by_id: dict[str, Any] = {}
    bridge_by_id: dict[str, Any] = {}
    canonical_packet: dict[str, Any] | None = None
    valuation_eligibility: dict[str, Any] | None = None
    valuation_policy_selection: dict[str, Any] | None = None
    workbook_audit: dict[str, Any] | None = None
    if reached(manifest, "context_validated"):
        source_by_id, claim_by_id = validate_sources_and_claims(manifest, errors)
    if reached(manifest, "bridges_reviewed"):
        bridge_by_id = validate_bridges(manifest, source_by_id, claim_by_id, errors)
    if reached(manifest, "local_built"):
        publication_mode = manifest_publication_mode(manifest) or "valued"
        skill_revision = manifest.get("skillRevisionSha256")
        add(
            errors,
            isinstance(skill_revision, str) and bool(HEX64_RE.fullmatch(skill_revision)),
            "skillRevisionSha256 must be a nonempty 64-character lowercase SHA-256",
        )
        technical = manifest.get("technicalIndependence")
        add(errors, isinstance(technical, dict), "technicalIndependence must be an object")
        if isinstance(technical, dict):
            before = technical.get("preContextSha256")
            after = technical.get("postContextSha256")
            add(errors, isinstance(before, str) and bool(HEX64_RE.fullmatch(before)), "technicalIndependence.preContextSha256 is invalid")
            add(errors, isinstance(after, str) and bool(HEX64_RE.fullmatch(after)), "technicalIndependence.postContextSha256 is invalid")
            add(errors, before == after, "context merge changed technical data")
        canonical_ref = artifacts.get("canonicalPacket") if isinstance(artifacts, dict) else None
        if isinstance(canonical_ref, dict):
            add(
                errors,
                canonical_ref.get("schemaVersion")
                == CANONICAL_PACKET_SCHEMA_VERSION,
                f"canonical artifact schemaVersion must be {CANONICAL_PACKET_SCHEMA_VERSION}",
            )
            if (
                manifest_valuation_policy_set_version(manifest)
                == VALUATION_POLICY_SET_V3
            ):
                add(
                    errors,
                    packet_version_at_least_1_8(canonical_ref.get("packetVersion")),
                    "policy-set-v3 canonical artifact packetVersion must be 1.8 or newer",
                )
            elif (
                publication_mode == "research_only"
                and manifest_valuation_policy_set_version(manifest)
                == VALUATION_POLICY_SET_V2
            ):
                add(
                    errors,
                    packet_version_at_least_1_7(canonical_ref.get("packetVersion")),
                    "policy-set-v2 research-only canonical artifact packetVersion must be 1.7 or newer",
                )
            elif publication_mode == "research_only":
                add(
                    errors,
                    packet_version_at_least_1_6(canonical_ref.get("packetVersion")),
                    "research-only canonical artifact packetVersion must be 1.6 or newer",
                )
            elif valuation_policy is not None:
                add(
                    errors,
                    packet_version_at_least_1_7(canonical_ref.get("packetVersion")),
                    "pre-profit valued canonical artifact packetVersion must be 1.7 or newer",
                )
            else:
                add(
                    errors,
                    packet_version_at_least_1_3(canonical_ref.get("packetVersion")),
                    "canonical artifact packetVersion must be 1.3 or newer",
                )
        eligibility_ref = artifacts.get(VALUATION_ELIGIBILITY_ARTIFACT)
        if publication_mode == "valued":
            add(
                errors,
                eligibility_ref is None,
                "valued publication cannot carry valuationEligibility",
            )
        if publication_mode == "research_only" and isinstance(eligibility_ref, dict):
            expected_eligibility_schema = VALUATION_ELIGIBILITY_BY_POLICY_SET[
                manifest_valuation_policy_set_version(manifest)
            ]
            add(
                errors,
                eligibility_ref.get("schemaVersion")
                == expected_eligibility_schema,
                "valuation eligibility artifact schemaVersion must be "
                f"{expected_eligibility_schema}",
            )
            eligibility_path = artifact_paths.get(VALUATION_ELIGIBILITY_ARTIFACT)
            if eligibility_path is not None:
                try:
                    valuation_eligibility = load_json(eligibility_path)
                except (OSError, ValueError, json.JSONDecodeError) as exc:
                    errors.append(f"valuation eligibility artifact is not valid JSON: {exc}")
                else:
                    errors.extend(
                        f"valuation eligibility artifact: {message}"
                        for message in valuation_eligibility_errors(
                            valuation_eligibility,
                            ticker=ticker,
                            research_date=manifest.get("dates", {}).get(
                                "researchAsOf"
                            ),
                            market_data_date=manifest.get("dates", {}).get(
                                "marketDataAsOf"
                            ),
                            source_by_id=source_by_id,
                        )
                    )
        canonical_path = artifact_paths.get("canonicalPacket")
        if canonical_path:
            try:
                canonical_packet = load_json(canonical_path)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                errors.append(f"canonical packet is not valid JSON: {exc}")
            else:
                add(
                    errors,
                    canonical_packet.get("schemaVersion") == CANONICAL_PACKET_SCHEMA_VERSION,
                    f"canonical packet schemaVersion must be {CANONICAL_PACKET_SCHEMA_VERSION}",
                )
                add(
                    errors,
                    canonical_packet.get("packetVersion")
                    == canonical_ref.get("packetVersion"),
                    "canonical packet packetVersion differs from artifact reference",
                )
                add(errors, canonical_packet.get("runId") == manifest.get("runId"), "canonical packet runId differs from manifest")
                add(errors, canonical_packet.get("ticker") == ticker, "canonical packet ticker differs from manifest")
                add(
                    errors,
                    canonical_publication_mode(canonical_packet) == publication_mode,
                    "canonical packet publication mode differs from manifest",
                )
                add(errors, canonical_packet.get("researchDate") == manifest.get("dates", {}).get("researchAsOf"), "canonical packet researchDate differs from manifest")
                add(errors, canonical_packet.get("marketDataDate") == manifest.get("dates", {}).get("marketDataAsOf"), "canonical packet marketDataDate differs from manifest")
                expected_canonical_data_quality = manifest.get("dataQuality")
                if manifest.get("status") == "blocked_external":
                    block = manifest.get("externalBlock") if isinstance(manifest.get("externalBlock"), dict) else {}
                    expected_canonical_data_quality = block.get("previousDataQuality")
                add(
                    errors,
                    canonical_packet.get("dataQuality") == expected_canonical_data_quality,
                    "manifest.dataQuality differs from canonicalPacket.dataQuality",
                )
                errors.extend(
                    f"canonical packet: {message}"
                    for message in validate_canonical_packet(canonical_packet)
                )
                add(
                    errors,
                    canonical_packet.get("decision") == manifest.get("decision"),
                    "manifest decision differs from canonical packet decision",
                )
                canonical_valuation = (
                    canonical_packet.get("valuationModel")
                    if isinstance(canonical_packet.get("valuationModel"), dict)
                    else {}
                )
                canonical_policy = canonical_valuation.get("policy")
                if valuation_policy is not None:
                    add(
                        errors,
                        canonical_policy == valuation_policy,
                        "manifest valuationPolicy differs from canonical valuationModel.policy",
                    )
                    scenario_policy = canonical_valuation.get("scenarioPolicy")
                    if isinstance(scenario_policy, dict):
                        for field in (
                            "policyId",
                            "schemaVersion",
                            "methodVersion",
                            "inputSha256",
                            "targetInputSha256",
                            "targetBlockSha256",
                            "scenarioPolicySha256",
                        ):
                            add(
                                errors,
                                valuation_policy.get(field)
                                == scenario_policy.get(field),
                                f"valuationPolicy.{field} differs from scenarioPolicy",
                            )
                else:
                    add(
                        errors,
                        canonical_policy is None,
                        "canonical valuationModel.policy requires manifest valuationPolicy",
                    )
                if publication_mode == "research_only":
                    validate_valuation_eligibility_binding(
                        canonical=canonical_packet,
                        eligibility=valuation_eligibility,
                        errors=errors,
                    )
        selection_ref = artifacts.get(VALUATION_POLICY_SELECTION_ARTIFACT)
        # Every release produced under policy-set V2 or V3 must carry the ordered
        # selector proof, including a first-lane source-forward selection.  The
        # proof is what establishes that all candidates used one frozen
        # evidence bundle; treating the first lane as self-authenticating would
        # leave a downgrade path around that release contract.
        run_policy_set = manifest_valuation_policy_set_version(manifest)
        selection_required = run_policy_set in {
            VALUATION_POLICY_SET_V2,
            VALUATION_POLICY_SET_V3,
        }
        add(
            errors,
            not selection_required or isinstance(selection_ref, dict),
            f"missing required artifact: {VALUATION_POLICY_SELECTION_ARTIFACT}",
        )
        if selection_ref is not None:
            expected_selection_schema = (
                VALUATION_POLICY_SELECTION_SCHEMA_VERSION_V3
                if run_policy_set == VALUATION_POLICY_SET_V3
                else VALUATION_POLICY_SELECTION_SCHEMA_VERSION
            )
            add(
                errors,
                isinstance(selection_ref, dict)
                and selection_ref.get("schemaVersion")
                == expected_selection_schema,
                "valuation policy selection artifact reference has the wrong schemaVersion",
            )
        selection_path = artifact_paths.get(VALUATION_POLICY_SELECTION_ARTIFACT)
        if isinstance(selection_ref, dict) and selection_path is None:
            selection_path = validate_artifact_ref(
                manifest_path,
                ticker,
                VALUATION_POLICY_SELECTION_ARTIFACT,
                selection_ref,
                errors,
            )
            if selection_path is not None:
                artifact_paths[VALUATION_POLICY_SELECTION_ARTIFACT] = selection_path
        if selection_path is not None:
            try:
                valuation_policy_selection = load_json(selection_path)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                errors.append(
                    f"valuation policy selection artifact is not valid JSON: {exc}"
                )
        if selection_required or selection_ref is not None:
            selection_sources = (
                canonical_packet.get("sources")
                if isinstance(canonical_packet, dict)
                and isinstance(canonical_packet.get("sources"), list)
                else list(source_by_id.values())
            )
            validate_valuation_policy_selection_binding(
                selection=valuation_policy_selection,
                canonical=canonical_packet,
                eligibility=valuation_eligibility,
                publication_mode=publication_mode,
                valuation_policy=valuation_policy,
                policy_set_version=run_policy_set,
                ticker=ticker,
                market_data_date=manifest.get("dates", {}).get("marketDataAsOf"),
                sources=selection_sources,
                errors=errors,
            )
        workbook_audit = validate_workbook_audit(
            artifacts=artifacts,
            artifact_paths=artifact_paths,
            errors=errors,
            publication_mode=publication_mode,
            valuation_policy=valuation_policy,
            canonical_packet=canonical_packet,
        )
        validate_decision(manifest, source_by_id, claim_by_id, bridge_by_id, errors)
        validate_market_anchors(manifest, errors)
        facts = manifest.get("crossArtifactFacts")
        add(errors, isinstance(facts, dict), "crossArtifactFacts must be an object")
        if isinstance(facts, dict):
            add(errors, facts.get("canonical") == manifest.get("decision"), "canonical cross-artifact facts differ from decision")
        validate_privacy(artifact_paths, errors)

    if reached(manifest, "sheet_verified"):
        validate_sheet_v3(
            manifest=manifest,
            artifacts=artifacts,
            canonical=canonical_packet,
            audit=workbook_audit,
            errors=errors,
        )
        sheet = manifest.get("sheet") if isinstance(manifest.get("sheet"), dict) else {}
        if valuation_policy is not None:
            add(
                errors,
                sheet.get("valuationPolicy") == valuation_policy,
                "sheet.valuationPolicy differs from the selected valuationPolicy",
            )
        else:
            add(
                errors,
                sheet.get("valuationPolicy") is None,
                "sheet.valuationPolicy is forbidden when no valuationPolicy is selected",
            )
        facts = manifest.get("crossArtifactFacts")
        if isinstance(facts, dict):
            add(errors, facts.get("sheet") == manifest.get("decision"), "Sheet decision facts differ from canonical decision")

    sites = manifest.get("sites")
    site_snapshot: dict[str, Any] | None = None
    if reached(manifest, "site_validated"):
        manifest_sheet = manifest.get("sheet") if isinstance(manifest.get("sheet"), dict) else {}
        strict_site_snapshot = "releaseKind" in manifest or "verifiedAt" in manifest_sheet
        site_path = validate_site_artifact_ref(
            manifest_path,
            ticker,
            artifacts.get(SITE_ARTIFACT),
            errors,
            strict=strict_site_snapshot,
        )
        if site_path:
            artifact_paths[SITE_ARTIFACT] = site_path
            validate_privacy({SITE_ARTIFACT: site_path}, errors)
            site_snapshot = validate_site_snapshot(
                manifest=manifest,
                artifacts=artifacts,
                path=site_path,
                errors=errors,
                valuation_eligibility=valuation_eligibility,
            )
        add(errors, isinstance(sites, dict), "sites must be an object")
        if isinstance(sites, dict):
            snapshot_audit = (
                site_snapshot.get("audit")
                if isinstance(site_snapshot, dict)
                and isinstance(site_snapshot.get("audit"), dict)
                else {}
            )
            if valuation_policy is not None:
                add(
                    errors,
                    sites.get("valuationPolicy") == valuation_policy,
                    "sites.valuationPolicy differs from the selected valuationPolicy",
                )
                add(
                    errors,
                    snapshot_audit.get("valuationPolicy") == valuation_policy,
                    "Sites snapshot audit.valuationPolicy differs from the selected valuationPolicy",
                )
            else:
                add(
                    errors,
                    sites.get("valuationPolicy") is None,
                    "sites.valuationPolicy is forbidden when no valuationPolicy is selected",
                )
                add(
                    errors,
                    snapshot_audit.get("valuationPolicy") is None,
                    "Sites snapshot audit.valuationPolicy is forbidden when no valuationPolicy is selected",
                )
            add(errors, sites.get("ticker") == ticker, "wrong-ticker identity in Sites")
            add(errors, sites.get("route") == f"/research/{ticker}", "Sites ticker route is incorrect")
            add(errors, sites.get("investmentRoute") == f"/research/{ticker}?view=investment", "Sites investment route is incorrect")
            if manifest_publication_mode(manifest) == "research_only":
                eligibility_ref = artifacts.get(VALUATION_ELIGIBILITY_ARTIFACT)
                eligibility_hash = (
                    eligibility_ref.get("sha256")
                    if isinstance(eligibility_ref, dict)
                    else None
                )
                add(
                    errors,
                    sites.get("publicationMode") == "research_only",
                    "sites.publicationMode must be research_only",
                )
                add(
                    errors,
                    sites.get("valuationEligibilitySha256") == eligibility_hash,
                    "sites.valuationEligibilitySha256 differs from the bound artifact",
                )
            for field in ["private", "ownerOnly", "investmentView", "rootRegistryVerified", "localValidationPassed"]:
                add(errors, sites.get(field) is True, f"sites.{field} must be true")
            integrated_views = (
                isinstance(canonical_packet, dict)
                and all(
                    isinstance(canonical_packet.get(field), dict)
                    for field in ["executiveSummary", "gtmMarket", "leadershipExecution"]
                )
            )
            if integrated_views:
                integrated_routes = {
                    "summaryRoute": f"/research/{ticker}",
                    "contextRoute": f"/research/{ticker}?view=context",
                    "gtmRoute": f"/research/{ticker}?view=gtm",
                    "leadershipRoute": f"/research/{ticker}?view=leadership",
                }
                for field in ["summaryDefault", "summaryView", "contextView", "gtmView", "leadershipView"]:
                    add(errors, sites.get(field) is True, f"sites.{field} must be true for an integrated-view release")
                for field, expected_route in integrated_routes.items():
                    add(errors, sites.get(field) == expected_route, f"sites.{field} is incorrect")
                if isinstance(site_snapshot, dict):
                    for field in ["executiveSummary", "gtmMarket", "leadershipExecution"]:
                        add(
                            errors,
                            site_snapshot.get(field) == canonical_packet.get(field),
                            f"Sites snapshot {field} differs from the canonical packet",
                        )
            else:
                add(errors, sites.get("contextDefault") is True, "sites.contextDefault must be true")
            drivers_fields = [
                "driversRoute",
                "driversView",
                "driversModelVersion",
                "driversModelSha256",
                "driversDecisionIntegration",
            ]
            snapshot_drivers = (
                site_snapshot.get("businessDrivers")
                if isinstance(site_snapshot, dict)
                else None
            )
            drivers_declared = any(field in sites for field in drivers_fields) or "businessDrivers" in (site_snapshot or {})
            if drivers_declared:
                for field in drivers_fields:
                    add(errors, field in sites, f"sites.{field} is required when the Business Drivers view is declared")
                add(
                    errors,
                    sites.get("driversRoute") == f"/research/{ticker}?view=drivers",
                    "Sites Business Drivers route is incorrect",
                )
                add(errors, sites.get("driversView") is True, "sites.driversView must be true")
                add(
                    errors,
                    sites.get("driversModelVersion") in BUSINESS_DRIVER_MODEL_VERSIONS,
                    f"sites.driversModelVersion must be one of {sorted(BUSINESS_DRIVER_MODEL_VERSIONS)}",
                )
                drivers_sha = sites.get("driversModelSha256")
                add(
                    errors,
                    isinstance(drivers_sha, str) and bool(HEX64_RE.fullmatch(drivers_sha)),
                    "sites.driversModelSha256 must be 64 lowercase hex characters",
                )
                drivers_integration = driver_integration_status(sites.get("driversDecisionIntegration"))
                add(
                    errors,
                    drivers_integration in DRIVER_INTEGRATION_STATUSES,
                    "sites.driversDecisionIntegration is invalid",
                )
                canonical_drivers = (
                    canonical_packet.get("businessDrivers")
                    if isinstance(canonical_packet, dict)
                    else None
                )
                add(
                    errors,
                    isinstance(canonical_drivers, dict),
                    "a declared Business Drivers model must be embedded in the canonical packet",
                )
                add(
                    errors,
                    isinstance(snapshot_drivers, dict)
                    or (not strict_site_snapshot and site_snapshot is None),
                    "a declared Business Drivers model must be embedded in the Sites snapshot",
                )
                if isinstance(canonical_drivers, dict):
                    add(
                        errors,
                        canonical_drivers.get("modelVersion") in BUSINESS_DRIVER_MODEL_VERSIONS,
                        "canonical Business Drivers model version is invalid",
                    )
                    add(
                        errors,
                        canonical_drivers.get("modelVersion") == sites.get("driversModelVersion"),
                        "Sites Business Drivers model version differs from the canonical packet",
                    )
                    add(
                        errors,
                        canonical_drivers.get("modelSha256") == drivers_sha,
                        "Sites Business Drivers model hash differs from the canonical packet",
                    )
                    add(
                        errors,
                        driver_integration_status(canonical_drivers.get("decisionIntegration")) == drivers_integration,
                        "Sites Business Drivers decision integration differs from the canonical packet",
                    )
                if isinstance(snapshot_drivers, dict):
                    add(
                        errors,
                        snapshot_drivers == canonical_drivers,
                        "Sites Business Drivers payload differs from the canonical packet",
                    )
                    add(
                        errors,
                        snapshot_drivers.get("modelVersion") == sites.get("driversModelVersion"),
                        "Sites snapshot Business Drivers model version differs from run metadata",
                    )
                    add(
                        errors,
                        snapshot_drivers.get("modelSha256") == drivers_sha,
                        "Sites snapshot Business Drivers model hash differs from run metadata",
                    )
                    add(
                        errors,
                        driver_integration_status(snapshot_drivers.get("decisionIntegration")) == drivers_integration,
                        "Sites snapshot Business Drivers decision integration differs from run metadata",
                    )
                driver_sheet_declared = (
                    "releaseKind" in manifest
                    or DRIVER_SHEET_ARTIFACT in artifacts
                    or "driversSheetVerifiedAt" in sites
                    or (
                        isinstance(site_snapshot, dict)
                        and isinstance(site_snapshot.get("audit"), dict)
                        and "driverSheet" in site_snapshot["audit"]
                    )
                )
                if (
                    isinstance(canonical_drivers, dict)
                    and canonical_drivers.get("modelVersion") == "business-drivers-v2"
                    and driver_sheet_declared
                ):
                    validate_driver_sheet_readback(
                        manifest=manifest,
                        manifest_path=manifest_path,
                        artifacts=artifacts,
                        canonical_drivers=canonical_drivers,
                        site_snapshot=site_snapshot,
                        sites=sites,
                        errors=errors,
                    )
            applied_ids = sorted(
                bridge.get("bridgeId")
                for bridge in manifest.get("bridgeDecisions", [])
                if isinstance(bridge, dict) and bridge.get("status") == "applied" and bridge.get("bridgeId")
            )
            reported_ids = sites.get("appliedBridgeIds")
            add(errors, isinstance(reported_ids, list), "sites.appliedBridgeIds must be an array")
            if isinstance(reported_ids, list):
                add(errors, sorted(reported_ids) == applied_ids, "Sites Investment Memo applied-bridge traceability is incomplete")
        facts = manifest.get("crossArtifactFacts")
        if isinstance(facts, dict):
            add(errors, facts.get("sites") == manifest.get("decision"), "Sites decision facts differ from canonical decision")
    if reached(manifest, "deployed") and isinstance(sites, dict):
        site_ref = artifacts.get("siteSnapshot") if isinstance(artifacts, dict) else None
        add(errors, sites.get("deploymentStatus") == "succeeded", "private Sites deployment did not succeed")
        add(errors, isinstance(site_ref, dict) and sites.get("deployedSnapshotSha256") == site_ref.get("sha256"), "deployed snapshot hash does not match validated local snapshot")

    if reached(manifest, "complete") or require_complete:
        add(errors, status == "complete", "run is not in complete state")
        add(errors, manifest.get("dataQuality") in {"complete", "partial"}, "complete run has invalid data quality")
        if isinstance(gates, dict):
            for name in GATE_NAMES:
                add(errors, isinstance(gates.get(name), dict) and gates[name].get("status") == "passed", f"release gate {name} is not passed")
        validate_presentation_v3(manifest=manifest, artifacts=artifacts, errors=errors)
    return errors


def new_manifest(args: argparse.Namespace) -> dict[str, Any]:
    ticker = args.ticker.upper()
    timestamp = args.created_at or utc_now()
    run_seed = "|".join([ticker, args.prompt, args.model, args.reasoning_effort, args.analysis_date, timestamp])
    run_id = args.run_id or f"{ticker}-{args.analysis_date.replace('-', '')}-{hashlib.sha256(run_seed.encode()).hexdigest()[:8]}"
    return {
        "schemaVersion": SCHEMA_VERSION,
        "runId": run_id,
        "ticker": ticker,
        "company": args.company,
        "prompt": args.prompt,
        "mode": args.mode,
        "valuationPolicySetVersion": VALUATION_POLICY_SET_V3,
        "publication": {"mode": None},
        "releaseKind": "initial",
        "lineage": None,
        "skillRevisionSha256": None,
        "model": {"name": args.model, "reasoningEffort": args.reasoning_effort},
        "dates": {
            "analysisDate": args.analysis_date,
            "researchAsOf": args.research_as_of,
            "marketDataAsOf": args.market_data_as_of,
            "createdAt": timestamp,
            "updatedAt": timestamp,
        },
        "status": "research",
        "resumeStatus": None,
        "dataQuality": "partial",
        "externalBlock": None,
        "stageHistory": [],
        "artifacts": {},
        "sources": {"declaredCount": 0, "items": []},
        "claims": [],
        "bridgeDecisions": [],
        "modelChanges": [],
        "technicalIndependence": {},
        "decision": {},
        "crossArtifactFacts": {},
        "marketAnchors": {},
        "sheet": {},
        "sites": {},
        "presentation": {},
        "gates": {name: {"status": "pending", "checkedAt": None, "details": ""} for name in GATE_NAMES},
    }


def discover_research_runs(
    root: Path,
    *,
    ticker: str | None = None,
) -> list[dict[str, Any]]:
    """Discover resumable ResearchRun manifests without trusting file names alone."""

    ticker_filter = ticker.upper() if isinstance(ticker, str) else None
    discovered: list[dict[str, Any]] = []
    if not root.is_dir():
        return discovered
    for path in root.rglob("*.json"):
        lowered = path.name.lower()
        if "researchrun" not in lowered and lowered != "run.json":
            continue
        try:
            manifest = load_json(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if manifest.get("schemaVersion") != SCHEMA_VERSION:
            continue
        manifest_ticker = manifest.get("ticker")
        if ticker_filter is not None and manifest_ticker != ticker_filter:
            continue
        status = manifest.get("status")
        block = (
            manifest.get("externalBlock")
            if isinstance(manifest.get("externalBlock"), dict)
            else {}
        )
        resume_status = effective_status(manifest)
        publication = manifest.get("publication")
        declared_mode = (
            publication.get("mode")
            if isinstance(publication, dict)
            else ("valued" if "publication" not in manifest else None)
        )
        resume_action = block.get("resumeAction")
        if (
            not resume_action
            and resume_status == "bridges_reviewed"
            and declared_mode is None
        ):
            resume_action = (
                "Freeze publication.mode as valued or research_only, then advance "
                "to local_built."
            )
        elif not resume_action and resume_status in STAGES[:-1]:
            next_stage = STAGES[STAGES.index(resume_status) + 1]
            resume_action = f"Continue from {resume_status} and advance to {next_stage}."
        discovered.append(
            {
                "manifest": str(path.resolve()),
                "runId": manifest.get("runId"),
                "ticker": manifest_ticker,
                "status": status,
                "active": status != "complete",
                "resumeStatus": resume_status if status != "complete" else None,
                "resumeAction": resume_action if status != "complete" else None,
                "publicationMode": declared_mode,
                "updatedAt": (
                    manifest.get("dates", {}).get("updatedAt")
                    if isinstance(manifest.get("dates"), dict)
                    else None
                ),
            }
        )
    return sorted(
        discovered,
        key=lambda item: (
            str(item.get("updatedAt") or ""),
            str(item.get("runId") or ""),
            str(item.get("manifest") or ""),
        ),
        reverse=True,
    )


def command_discover(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    runs = discover_research_runs(root, ticker=args.ticker)
    active = [run for run in runs if run["active"]]
    result = {
        "ok": True,
        "root": str(root),
        "ticker": args.ticker.upper(),
        "activeCount": len(active),
        "completeCount": len(runs) - len(active),
        "recommendedResume": active[0] if active else None,
        "runs": runs,
    }
    print(json.dumps(result, indent=2))
    return 0


def command_create(args: argparse.Namespace) -> int:
    output = Path(args.output).resolve()
    if output.exists() and not args.force:
        print(f"refusing to overwrite existing manifest: {output}", file=sys.stderr)
        return 2
    discovery_root = Path(args.root).resolve() if args.root else output.parent
    active_runs = [
        run
        for run in discover_research_runs(discovery_root, ticker=args.ticker)
        if run["active"] and Path(run["manifest"]) != output
    ]
    if active_runs and not args.allow_duplicate_active:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "active ResearchRun already exists; resume it or explicitly override the duplicate-active guard",
                    "recommendedResume": active_runs[0],
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2
    if args.allow_duplicate_active and (
        not isinstance(args.duplicate_reason, str) or not args.duplicate_reason.strip()
    ):
        print(
            "--allow-duplicate-active requires --duplicate-reason",
            file=sys.stderr,
        )
        return 2
    manifest = new_manifest(args)
    if active_runs:
        manifest["duplicateActiveOverride"] = {
            "reason": args.duplicate_reason.strip(),
            "activeRunIds": [run.get("runId") for run in active_runs],
            "recordedAt": manifest["dates"]["createdAt"],
        }
    errors = validate_manifest(manifest, output)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2), file=sys.stderr)
        return 1
    write_json(output, manifest)
    print(json.dumps({"ok": True, "manifest": str(output), "runId": manifest["runId"], "status": manifest["status"]}))
    return 0


def command_update(args: argparse.Namespace) -> int:
    path = Path(args.manifest).resolve()
    try:
        manifest = load_json(path)
        patch = load_json(Path(args.patch).resolve())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if manifest.get("status") == "complete":
        print(
            "completed ResearchRun manifests are immutable; create a new run with releaseKind and parent lineage",
            file=sys.stderr,
        )
        return 2
    protected = sorted(PROTECTED_PATCH_KEYS & set(patch))
    if protected:
        print(f"patch contains protected state/identity keys: {protected}", file=sys.stderr)
        return 2
    if "publication" in patch:
        requested_publication = patch.get("publication")
        if (
            not isinstance(requested_publication, dict)
            or set(requested_publication) != {"mode"}
            or requested_publication.get("mode") not in PUBLICATION_MODES
        ):
            print(
                "publication patch must contain exactly one concrete mode",
                file=sys.stderr,
            )
            return 2
        current_publication = manifest.get("publication")
        current_mode = (
            current_publication.get("mode")
            if isinstance(current_publication, dict)
            else None
        )
        if current_mode in PUBLICATION_MODES:
            print("publication mode is immutable once frozen", file=sys.stderr)
            return 2
        if effective_status(manifest) != "bridges_reviewed":
            print(
                "publication mode may be frozen only at bridges_reviewed",
                file=sys.stderr,
            )
            return 2
    if "valuationPolicy" in patch:
        requested_policy = patch.get("valuationPolicy")
        policy_errors = preprofit_policy_identity_errors(
            requested_policy, "valuationPolicy"
        )
        if policy_errors:
            print(
                json.dumps({"ok": False, "errors": policy_errors}, indent=2),
                file=sys.stderr,
            )
            return 2
        if manifest.get("valuationPolicy") is not None:
            print("valuationPolicy is immutable once selected", file=sys.stderr)
            return 2
        if effective_status(manifest) != "bridges_reviewed":
            print(
                "valuationPolicy may be selected only at bridges_reviewed",
                file=sys.stderr,
            )
            return 2
        if manifest_publication_mode(manifest) != "valued":
            print(
                "valuationPolicy requires a frozen valued publication mode",
                file=sys.stderr,
            )
            return 2
        if (
            manifest_valuation_policy_set_version(manifest)
            != requested_policy.get("policySetVersion")
        ):
            print(
                "valuationPolicy policySetVersion must equal valuationPolicySetVersion",
                file=sys.stderr,
            )
            return 2
    updated = deep_merge(manifest, patch)
    if isinstance(updated.get("dates"), dict):
        updated["dates"]["updatedAt"] = args.at or utc_now()
    errors = validate_manifest(updated, path)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2), file=sys.stderr)
        return 1
    write_json(path, updated)
    print(json.dumps({"ok": True, "manifest": str(path), "status": updated["status"]}))
    return 0


def command_transition(args: argparse.Namespace) -> int:
    path = Path(args.manifest).resolve()
    try:
        manifest = load_json(path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    current = manifest.get("status")
    target = args.to
    timestamp = args.at or utc_now()
    updated = copy.deepcopy(manifest)
    if target == "blocked_external":
        if current not in STAGES[:-1] or not args.reason:
            print("blocked_external requires an active non-complete stage and --reason", file=sys.stderr)
            return 2
        updated["resumeStatus"] = current
        updated["externalBlock"] = {
            "stage": current,
            "reason": args.reason,
            "blockedAt": timestamp,
            "previousDataQuality": manifest.get("dataQuality"),
            "resumeAction": args.resume_action or "Resolve the external block and transition back to the recorded stage.",
        }
        updated["status"] = target
        updated["dataQuality"] = "blocked"
    elif current == "blocked_external":
        if target != manifest.get("resumeStatus"):
            print(f"blocked run may resume only to {manifest.get('resumeStatus')}", file=sys.stderr)
            return 2
        block = manifest.get("externalBlock") if isinstance(manifest.get("externalBlock"), dict) else {}
        updated["status"] = target
        updated["dataQuality"] = block.get("previousDataQuality") if block.get("previousDataQuality") in {"complete", "partial"} else "partial"
        updated["resumeStatus"] = None
        updated["externalBlock"] = None
    else:
        if current not in STAGES or current == "complete":
            print("current status cannot advance", file=sys.stderr)
            return 2
        expected = STAGES[STAGES.index(current) + 1]
        if target != expected:
            print(f"invalid transition {current} -> {target}; expected {expected}", file=sys.stderr)
            return 2
        updated["status"] = target
    updated.setdefault("stageHistory", []).append({"from": current, "to": target, "at": timestamp, "reason": args.reason or ""})
    if isinstance(updated.get("dates"), dict):
        updated["dates"]["updatedAt"] = timestamp
    errors = validate_manifest(updated, path)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2), file=sys.stderr)
        return 1
    write_json(path, updated)
    print(json.dumps({"ok": True, "manifest": str(path), "status": updated["status"]}))
    return 0


def command_validate(args: argparse.Namespace) -> int:
    path = Path(args.manifest).resolve()
    try:
        manifest = load_json(path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, indent=2))
        return 2
    errors = validate_manifest(manifest, path, require_complete=args.require_complete)
    result = {
        "ok": not errors,
        "schemaVersion": manifest.get("schemaVersion"),
        "runId": manifest.get("runId"),
        "ticker": manifest.get("ticker"),
        "status": manifest.get("status"),
        "errorCount": len(errors),
        "errors": errors,
    }
    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    create = subparsers.add_parser("create", help="Create a ResearchRunV1 manifest")
    create.add_argument("--output", required=True)
    create.add_argument("--ticker", required=True)
    create.add_argument("--company", required=True)
    create.add_argument("--prompt", required=True)
    create.add_argument("--model", required=True)
    create.add_argument("--reasoning-effort", required=True)
    create.add_argument("--analysis-date", required=True)
    create.add_argument("--research-as-of", required=True)
    create.add_argument("--market-data-as-of", required=True)
    create.add_argument("--mode", choices=sorted(MODES), default="full")
    create.add_argument("--created-at")
    create.add_argument("--run-id")
    create.add_argument(
        "--root",
        help="ResearchRun discovery root; defaults to the output directory",
    )
    create.add_argument("--allow-duplicate-active", action="store_true")
    create.add_argument("--duplicate-reason")
    create.add_argument("--force", action="store_true")
    create.set_defaults(func=command_create)

    discover = subparsers.add_parser(
        "discover",
        help="Find the current or resumable ResearchRun for a ticker",
    )
    discover.add_argument("--ticker", required=True)
    discover.add_argument("--root", default="outputs/stock-research")
    discover.set_defaults(func=command_discover)

    update = subparsers.add_parser("update", help="Deep-merge a patch without changing identity or state")
    update.add_argument("manifest")
    update.add_argument("--patch", required=True)
    update.add_argument("--at")
    update.set_defaults(func=command_update)

    transition = subparsers.add_parser("transition", help="Advance one stage or record/resume an external block")
    transition.add_argument("manifest")
    transition.add_argument("--to", required=True, choices=sorted(ALL_STATUSES))
    transition.add_argument("--reason")
    transition.add_argument("--resume-action")
    transition.add_argument("--at")
    transition.set_defaults(func=command_transition)

    validate = subparsers.add_parser("validate", help="Validate a ResearchRunV1 manifest")
    validate.add_argument("manifest")
    validate.add_argument("--require-complete", action="store_true")
    validate.set_defaults(func=command_validate)
    return parser


def main() -> int:
    parser = build_parser()
    namespace = parser.parse_args()
    return int(namespace.func(namespace))


if __name__ == "__main__":
    raise SystemExit(main())

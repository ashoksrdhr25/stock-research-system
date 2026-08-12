#!/usr/bin/env python3
"""Normalize and validate the connected investor-view extensions.

Packet version 1.5 adds three synchronized reader views without creating a
second decision layer:

* ``gtmMarket`` maps users, customers, buyers, motions, competition and
  evidence-weighted sentiment.
* ``leadershipExecution`` evaluates the people and proof required to execute
  the operating plan.
* ``executiveSummary`` contains only pointers into canonical evidence and the
  deterministic ``decision`` object. It may not carry duplicate decision prose
  or values.

Older packets remain valid. Through packet version 1.8, a packet that opts into
the extension must provide all three views and packet version 1.5+ requires
them. Packet version 1.9 keeps Executive Summary mandatory while allowing a
GTM or Leadership surface to be omitted only when its explicit coverage
disposition permits that omission.
"""

from __future__ import annotations

import copy
import re
from datetime import date
from typing import Any, Iterable


GTM_VERSION = "gtm-market-v1"
LEADERSHIP_VERSION = "leadership-execution-v1"
EXECUTIVE_SUMMARY_VERSION = "executive-summary-v1"
RESEARCH_ONLY_EXECUTIVE_SUMMARY_VERSION = "executive-summary-v2"
SPARSE_VIEW_PACKET_VERSION = (1, 9, 0)
POPULATED_COVERAGE_STATUSES = {"complete", "partial_with_explicit_gaps"}
ALLOWED_DATA_QUALITY = {"complete", "partial", "blocked"}
ALLOWED_CHECK_STATUS = {"OK"}
ALLOWED_ROLE_DATE_BASES = {"effective", "announcement", "public_verification"}
ALLOWED_DECISION_POINTERS = {
    "/decision/recommendationClass",
    "/decision/technicalPosture",
    "/decision/twoXVerdict",
    "/decision/expectedReturn",
    "/decision/lossProbability",
    "/decision/valuationEntryCeiling",
    "/decision/falsifier",
}
RESEARCH_ONLY_DECISION_POINTERS = {
    "/decision/investmentDecisionStatus",
    "/decision/technicalPosture",
    "/decision/evidenceConfidence",
    "/decision/currentPrice",
    "/decision/valuationStatusExplanation",
    "/decision/valuationUnlockCondition",
    "/decision/falsifier",
}
EXECUTIVE_SUMMARY_KEYS = {
    "version",
    "asOfDate",
    "decisionFieldPaths",
    "contextClaimIds",
    "businessTakeawayIds",
    "gtmTakeawayIds",
    "leadershipChallengeIds",
    "watchReferences",
}
GTM_KEYS = {
    "version",
    "asOfDate",
    "dataQuality",
    "headline",
    "summary",
    "evidenceBoundary",
    "customerSegments",
    "userSegments",
    "buyerProfiles",
    "motions",
    "marketResearch",
    "competitiveAlternatives",
    "sentiment",
    "integratedTakeaways",
    "monitoring",
    "checks",
}
LEADERSHIP_KEYS = {
    "version",
    "asOfDate",
    "dataQuality",
    "headline",
    "summary",
    "evidenceBoundary",
    "executives",
    "challenges",
    "proofPoints",
    "assessments",
    "teamDesign",
    "monitoring",
    "checks",
}
LEADERSHIP_EXECUTIVE_KEYS = {
    "executiveId",
    "name",
    "role",
    "roleStartDate",
    "roleDateBasis",
    "mandate",
    "sourceIds",
}


class IntegratedViewsError(ValueError):
    """Raised when a connected view would require guessing or duplication."""


def _version_tuple(value: Any) -> tuple[int, int, int]:
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?", str(value or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(part or 0) for part in match.groups())  # type: ignore[return-value]


def _array(value: Any, path: str, *, allow_empty: bool = False) -> list[Any]:
    if not isinstance(value, list):
        raise IntegratedViewsError(f"{path} must be an array")
    if not allow_empty and not value:
        raise IntegratedViewsError(f"{path} must not be empty")
    return value


def _object(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise IntegratedViewsError(f"{path} must be an object")
    return value


def _nonblank(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IntegratedViewsError(f"{path} must be a nonblank string")
    return re.sub(r"\s+", " ", value).strip()


def _iso_date(value: Any, path: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError as exc:
        raise IntegratedViewsError(f"{path} must be an ISO date") from exc


def _unique_strings(value: Any, path: str, *, allow_empty: bool = False) -> list[str]:
    rows = _array(value, path, allow_empty=allow_empty)
    if any(not isinstance(item, str) or not item for item in rows):
        raise IntegratedViewsError(f"{path} must contain nonblank strings")
    if len(rows) != len(set(rows)):
        raise IntegratedViewsError(f"{path} must contain unique values")
    return list(rows)


def _rows_by_id(rows: Any, path: str, id_field: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(_array(rows, path)):
        item = _object(row, f"{path}[{index}]")
        row_id = _nonblank(item.get(id_field), f"{path}[{index}].{id_field}")
        if row_id in result:
            raise IntegratedViewsError(f"{path} has duplicate {id_field} {row_id}")
        result[row_id] = item
    return result


def _resolve(values: Iterable[str], allowed: set[str], path: str) -> None:
    for value in values:
        if value not in allowed:
            raise IntegratedViewsError(f"{path} has unresolved ID {value}")


def _walk_reference_arrays(value: Any, path: str = "") -> Iterable[tuple[str, list[str]]]:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            if key.endswith("Ids") and isinstance(child, list):
                yield child_path, _unique_strings(child, child_path, allow_empty=True)
            yield from _walk_reference_arrays(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk_reference_arrays(child, f"{path}[{index}]")


def _business_ids(business_drivers: Any, field: str) -> set[str]:
    if not isinstance(business_drivers, dict):
        return set()
    rows = business_drivers.get(field)
    if not isinstance(rows, list):
        return set()
    id_field = {
        "drivers": "driverId",
        "integratedTakeaways": "takeawayId",
        "monitoring": "itemId",
    }[field]
    return {
        row.get(id_field)
        for row in rows
        if isinstance(row, dict) and isinstance(row.get(id_field), str)
    }


def _validate_common_view(
    view: dict[str, Any],
    *,
    path: str,
    version: str,
    research_date: str,
) -> None:
    if view.get("version") != version:
        raise IntegratedViewsError(f"{path}.version must be {version}")
    if _iso_date(view.get("asOfDate"), f"{path}.asOfDate") != research_date:
        raise IntegratedViewsError(f"{path}.asOfDate must equal researchDate")
    if view.get("dataQuality") not in ALLOWED_DATA_QUALITY:
        raise IntegratedViewsError(f"{path}.dataQuality is invalid")
    for field in ("headline", "summary", "evidenceBoundary"):
        view[field] = _nonblank(view.get(field), f"{path}.{field}")
    checks = _rows_by_id(view.get("checks"), f"{path}.checks", "check")
    for check_id, check in checks.items():
        if check.get("status") not in ALLOWED_CHECK_STATUS:
            raise IntegratedViewsError(
                f"{path}.checks[{check_id}].status is invalid"
            )
        _nonblank(check.get("detail"), f"{path}.checks[{check_id}].detail")


def _require_exact_keys(value: dict[str, Any], allowed: set[str], path: str) -> None:
    extra = set(value) - allowed
    missing = allowed - set(value)
    if extra:
        raise IntegratedViewsError(
            f"{path} has unsupported fields that could duplicate decision ownership: {sorted(extra)}"
        )
    if missing:
        raise IntegratedViewsError(f"{path} is missing fields: {sorted(missing)}")


def _validate_gtm(
    view: dict[str, Any],
    *,
    research_date: str,
    source_ids: set[str],
    claim_ids: set[str],
    bridge_ids: set[str],
    driver_ids: set[str],
) -> dict[str, set[str]]:
    _require_exact_keys(view, GTM_KEYS, "gtmMarket")
    _validate_common_view(
        view, path="gtmMarket", version=GTM_VERSION, research_date=research_date
    )
    customer_segments = _rows_by_id(
        view.get("customerSegments"), "gtmMarket.customerSegments", "segmentId"
    )
    user_segments = _rows_by_id(
        view.get("userSegments"), "gtmMarket.userSegments", "userSegmentId"
    )
    buyers = _rows_by_id(view.get("buyerProfiles"), "gtmMarket.buyerProfiles", "buyerId")
    motions = _rows_by_id(view.get("motions"), "gtmMarket.motions", "motionId")
    alternatives = _rows_by_id(
        view.get("competitiveAlternatives"),
        "gtmMarket.competitiveAlternatives",
        "alternativeId",
    )
    takeaways = _rows_by_id(
        view.get("integratedTakeaways"),
        "gtmMarket.integratedTakeaways",
        "takeawayId",
    )
    monitoring = _rows_by_id(view.get("monitoring"), "gtmMarket.monitoring", "itemId")
    market = _object(view.get("marketResearch"), "gtmMarket.marketResearch")
    _nonblank(market.get("categoryDefinition"), "gtmMarket.marketResearch.categoryDefinition")
    if market.get("sizingStatus") not in {"reported", "triangulated", "not_estimated"}:
        raise IntegratedViewsError("gtmMarket.marketResearch.sizingStatus is invalid")
    sizing = _array(
        market.get("sizing"),
        "gtmMarket.marketResearch.sizing",
        allow_empty=market.get("sizingStatus") == "not_estimated",
    )
    if market.get("sizingStatus") == "not_estimated" and sizing:
        raise IntegratedViewsError(
            "gtmMarket.marketResearch.sizing must be empty when sizingStatus is not_estimated"
        )
    _rows_by_id(
        market.get("categoryDynamics"),
        "gtmMarket.marketResearch.categoryDynamics",
        "dynamicId",
    )
    sentiment = _object(view.get("sentiment"), "gtmMarket.sentiment")
    if _iso_date(sentiment.get("asOfDate"), "gtmMarket.sentiment.asOfDate") != research_date:
        raise IntegratedViewsError("gtmMarket.sentiment.asOfDate must equal researchDate")
    for field in ("methodology", "sampleDescription"):
        _nonblank(sentiment.get(field), f"gtmMarket.sentiment.{field}")
    _unique_strings(sentiment.get("limitations"), "gtmMarket.sentiment.limitations")
    observations = _rows_by_id(
        sentiment.get("observations"), "gtmMarket.sentiment.observations", "signalId"
    )
    for signal_id, observation in observations.items():
        if observation.get("direction") not in {"positive", "negative", "mixed", "neutral"}:
            raise IntegratedViewsError(
                f"gtmMarket.sentiment.observations[{signal_id}].direction is invalid"
            )
        if observation.get("weight") not in {"high", "medium", "low"}:
            raise IntegratedViewsError(
                f"gtmMarket.sentiment.observations[{signal_id}].weight is invalid"
            )
    segment_ids = set(customer_segments)
    user_segment_ids = set(user_segments)
    buyer_ids = set(buyers)
    motion_ids = set(motions)
    takeaway_ids = set(takeaways)
    for path, values in _walk_reference_arrays(view, "gtmMarket"):
        if path.endswith("sourceIds"):
            _resolve(values, source_ids, path)
        elif path.endswith("contextClaimIds"):
            _resolve(values, claim_ids, path)
        elif path.endswith("decisionBridgeIds"):
            _resolve(values, bridge_ids, path)
        elif path.endswith("businessDriverIds"):
            _resolve(values, driver_ids, path)
        elif path.endswith("segmentIds"):
            _resolve(values, segment_ids, path)
        elif path.endswith("userSegmentIds"):
            _resolve(values, user_segment_ids, path)
        elif path.endswith("buyerIds"):
            _resolve(values, buyer_ids, path)
        elif path.endswith("motionIds"):
            _resolve(values, motion_ids, path)
        elif path.endswith("takeawayIds"):
            _resolve(values, takeaway_ids, path)
    monitored_takeaway_ids = {
        takeaway_id
        for row in monitoring.values()
        for takeaway_id in row.get("takeawayIds", [])
        if isinstance(takeaway_id, str)
    }
    if monitored_takeaway_ids != takeaway_ids:
        raise IntegratedViewsError(
            "gtmMarket.monitoring must cover every integrated takeaway exactly by ID"
        )
    return {
        "segmentIds": segment_ids,
        "userSegmentIds": user_segment_ids,
        "buyerIds": buyer_ids,
        "motionIds": motion_ids,
        "takeawayIds": takeaway_ids,
        "monitoringIds": set(monitoring),
        "alternativeIds": set(alternatives),
    }


def _validate_leadership(
    view: dict[str, Any],
    *,
    research_date: str,
    source_ids: set[str],
    claim_ids: set[str],
    bridge_ids: set[str],
    driver_ids: set[str],
    gtm_takeaway_ids: set[str],
) -> dict[str, set[str]]:
    _require_exact_keys(view, LEADERSHIP_KEYS, "leadershipExecution")
    _validate_common_view(
        view,
        path="leadershipExecution",
        version=LEADERSHIP_VERSION,
        research_date=research_date,
    )
    executives = _rows_by_id(
        view.get("executives"), "leadershipExecution.executives", "executiveId"
    )
    challenges = _rows_by_id(
        view.get("challenges"), "leadershipExecution.challenges", "challengeId"
    )
    proof_points = _rows_by_id(
        view.get("proofPoints"), "leadershipExecution.proofPoints", "proofPointId"
    )
    assessments = _rows_by_id(
        view.get("assessments"), "leadershipExecution.assessments", "challengeId"
    )
    monitoring = _rows_by_id(
        view.get("monitoring"), "leadershipExecution.monitoring", "itemId"
    )
    for executive_id, executive in executives.items():
        path = f"leadershipExecution.executives[{executive_id}]"
        _require_exact_keys(executive, LEADERSHIP_EXECUTIVE_KEYS, path)
        for field in ("name", "role", "mandate"):
            _nonblank(executive.get(field), f"{path}.{field}")
        role_date = _iso_date(executive.get("roleStartDate"), f"{path}.roleStartDate")
        if role_date > research_date:
            raise IntegratedViewsError(
                f"{path}.roleStartDate must not follow researchDate"
            )
        if executive.get("roleDateBasis") not in ALLOWED_ROLE_DATE_BASES:
            raise IntegratedViewsError(
                f"{path}.roleDateBasis must be effective, announcement, or public_verification"
            )
        _unique_strings(executive.get("sourceIds"), f"{path}.sourceIds")
    if set(assessments) != set(challenges):
        raise IntegratedViewsError(
            "leadershipExecution.assessments must cover each challenge exactly once"
        )
    for challenge_id, assessment in assessments.items():
        if assessment.get("read") not in {
            "proven",
            "credible_but_unproven",
            "mixed",
            "unproven",
            "concern",
        }:
            raise IntegratedViewsError(
                f"leadershipExecution.assessments[{challenge_id}].read is invalid"
            )
        if assessment.get("confidence") not in {"high", "medium", "low"}:
            raise IntegratedViewsError(
                f"leadershipExecution.assessments[{challenge_id}].confidence is invalid"
            )
    for proof_id, proof in proof_points.items():
        if proof.get("evidenceClass") not in {"reported", "derived", "inferred"}:
            raise IntegratedViewsError(
                f"leadershipExecution.proofPoints[{proof_id}].evidenceClass is invalid"
            )
    team_design = _object(view.get("teamDesign"), "leadershipExecution.teamDesign")
    for field in ("decisionRights", "successionDepth", "incentiveAlignment"):
        _nonblank(team_design.get(field), f"leadershipExecution.teamDesign.{field}")
    executive_ids = set(executives)
    challenge_ids = set(challenges)
    proof_point_ids = set(proof_points)
    monitoring_ids = set(monitoring)
    for path, values in _walk_reference_arrays(view, "leadershipExecution"):
        if path.endswith("sourceIds"):
            _resolve(values, source_ids, path)
        elif path.endswith("contextClaimIds"):
            _resolve(values, claim_ids, path)
        elif path.endswith("decisionBridgeIds"):
            _resolve(values, bridge_ids, path)
        elif path.endswith("businessDriverIds"):
            _resolve(values, driver_ids, path)
        elif path.endswith("gtmTakeawayIds"):
            _resolve(values, gtm_takeaway_ids, path)
        elif path.endswith("executiveIds"):
            _resolve(values, executive_ids, path)
        elif path.endswith("challengeIds"):
            _resolve(values, challenge_ids, path)
        elif path.endswith("proofPointIds"):
            _resolve(values, proof_point_ids, path)
    for challenge_id, assessment in assessments.items():
        monitoring_id = assessment.get("monitoringId")
        if monitoring_id not in monitoring_ids:
            raise IntegratedViewsError(
                f"leadershipExecution.assessments[{challenge_id}].monitoringId has unresolved ID {monitoring_id}"
            )
        linked_challenges = monitoring[monitoring_id].get("challengeIds")
        if not isinstance(linked_challenges, list) or challenge_id not in linked_challenges:
            raise IntegratedViewsError(
                f"leadershipExecution.assessments[{challenge_id}].monitoringId points to a monitor that does not cover the challenge"
            )
    return {
        "executiveIds": executive_ids,
        "challengeIds": challenge_ids,
        "proofPointIds": proof_point_ids,
        "monitoringIds": monitoring_ids,
    }


def _validate_executive_summary(
    summary: dict[str, Any],
    *,
    publication_mode: str,
    research_date: str,
    claim_ids: set[str],
    business_takeaway_ids: set[str],
    business_monitoring_ids: set[str],
    gtm_takeaway_ids: set[str],
    gtm_monitoring_ids: set[str],
    leadership_challenge_ids: set[str],
    leadership_monitoring_ids: set[str],
) -> None:
    extra = set(summary) - EXECUTIVE_SUMMARY_KEYS
    missing = EXECUTIVE_SUMMARY_KEYS - set(summary)
    if extra:
        raise IntegratedViewsError(
            f"executiveSummary has forbidden duplicate/prose fields: {sorted(extra)}"
        )
    if missing:
        raise IntegratedViewsError(
            f"executiveSummary is missing fields: {sorted(missing)}"
        )
    expected_version = (
        RESEARCH_ONLY_EXECUTIVE_SUMMARY_VERSION
        if publication_mode == "research_only"
        else EXECUTIVE_SUMMARY_VERSION
    )
    if summary.get("version") != expected_version:
        raise IntegratedViewsError(
            f"executiveSummary.version must be {expected_version}"
        )
    if _iso_date(summary.get("asOfDate"), "executiveSummary.asOfDate") != research_date:
        raise IntegratedViewsError("executiveSummary.asOfDate must equal researchDate")
    pointers = set(
        _unique_strings(
            summary.get("decisionFieldPaths"), "executiveSummary.decisionFieldPaths"
        )
    )
    allowed_pointers = (
        RESEARCH_ONLY_DECISION_POINTERS
        if publication_mode == "research_only"
        else ALLOWED_DECISION_POINTERS
    )
    if pointers != allowed_pointers:
        missing_pointers = sorted(allowed_pointers - pointers)
        extra_pointers = sorted(pointers - allowed_pointers)
        raise IntegratedViewsError(
            "executiveSummary.decisionFieldPaths must contain the canonical pointer set; "
            f"missing={missing_pointers}, extra={extra_pointers}"
        )
    context_refs = _unique_strings(summary.get("contextClaimIds"), "executiveSummary.contextClaimIds")
    business_refs = _unique_strings(
        summary.get("businessTakeawayIds"),
        "executiveSummary.businessTakeawayIds",
        allow_empty=not business_takeaway_ids,
    )
    if business_takeaway_ids and not business_refs:
        raise IntegratedViewsError(
            "executiveSummary.businessTakeawayIds must not be empty when Business Drivers takeaways exist"
        )
    gtm_refs = _unique_strings(
        summary.get("gtmTakeawayIds"),
        "executiveSummary.gtmTakeawayIds",
        allow_empty=not gtm_takeaway_ids,
    )
    if gtm_takeaway_ids and not gtm_refs:
        raise IntegratedViewsError(
            "executiveSummary.gtmTakeawayIds must not be empty when the GTM surface exists"
        )
    leadership_refs = _unique_strings(
        summary.get("leadershipChallengeIds"),
        "executiveSummary.leadershipChallengeIds",
        allow_empty=not leadership_challenge_ids,
    )
    if leadership_challenge_ids and not leadership_refs:
        raise IntegratedViewsError(
            "executiveSummary.leadershipChallengeIds must not be empty when the Leadership surface exists"
        )
    for label, values in (
        ("contextClaimIds", context_refs),
        ("businessTakeawayIds", business_refs),
        ("gtmTakeawayIds", gtm_refs),
        ("leadershipChallengeIds", leadership_refs),
    ):
        if len(values) > 2:
            raise IntegratedViewsError(
                f"executiveSummary.{label} exceeds the two-item summary limit"
            )
    _resolve(
        context_refs,
        claim_ids,
        "executiveSummary.contextClaimIds",
    )
    _resolve(
        business_refs,
        business_takeaway_ids,
        "executiveSummary.businessTakeawayIds",
    )
    _resolve(
        gtm_refs,
        gtm_takeaway_ids,
        "executiveSummary.gtmTakeawayIds",
    )
    _resolve(
        leadership_refs,
        leadership_challenge_ids,
        "executiveSummary.leadershipChallengeIds",
    )
    monitoring_exists = bool(
        business_monitoring_ids
        or gtm_monitoring_ids
        or leadership_monitoring_ids
    )
    watches = _array(
        summary.get("watchReferences"),
        "executiveSummary.watchReferences",
        allow_empty=not monitoring_exists,
    )
    if len(watches) > 3:
        raise IntegratedViewsError(
            "executiveSummary.watchReferences exceeds the three-item summary limit"
        )
    seen: set[tuple[str, str]] = set()
    allowed_by_kind = {
        "business_monitoring": business_monitoring_ids,
        "gtm_monitoring": gtm_monitoring_ids,
        "leadership_monitoring": leadership_monitoring_ids,
    }
    for index, watch in enumerate(watches):
        row = _object(watch, f"executiveSummary.watchReferences[{index}]")
        if set(row) != {"kind", "id"}:
            raise IntegratedViewsError(
                f"executiveSummary.watchReferences[{index}] must contain only kind and id"
            )
        kind = row.get("kind")
        watch_id = row.get("id")
        if kind not in allowed_by_kind:
            raise IntegratedViewsError(
                f"executiveSummary.watchReferences[{index}].kind is invalid"
            )
        if watch_id not in allowed_by_kind[kind]:
            raise IntegratedViewsError(
                f"executiveSummary.watchReferences[{index}].id has unresolved ID {watch_id}"
            )
        key = (kind, str(watch_id))
        if key in seen:
            raise IntegratedViewsError(
                f"executiveSummary.watchReferences has duplicate {kind}:{watch_id}"
            )
        seen.add(key)


def _sparse_view_presence_errors(packet: dict[str, Any]) -> list[str]:
    """Reconcile packet-1.9 view presence to its explicit coverage ledger."""

    errors: list[str] = []
    coverage = packet.get("analysisCoverage")
    if not isinstance(coverage, dict):
        return ["packetVersion 1.9+ connected views require analysisCoverage"]
    if not isinstance(packet.get("executiveSummary"), dict):
        errors.append("packetVersion 1.9+ requires executiveSummary")
    for family, field in (("gtm", "gtmMarket"), ("leadership", "leadershipExecution")):
        disposition = coverage.get(family)
        status = disposition.get("status") if isinstance(disposition, dict) else None
        present = isinstance(packet.get(field), dict)
        if status in POPULATED_COVERAGE_STATUSES and not present:
            errors.append(
                f"analysisCoverage.{family}.status {status} requires {field}"
            )
        elif status == "not_applicable" and present:
            errors.append(
                f"analysisCoverage.{family}.status not_applicable requires {field} to be absent"
            )
    return errors


def normalize_integrated_views(packet: dict[str, Any]) -> dict[str, Any]:
    """Return normalized connected views or an empty dict for a legacy packet."""

    if not isinstance(packet, dict):
        raise IntegratedViewsError("packet must be an object")
    versioned_summary = isinstance(packet.get("executiveSummary"), dict) and (
        packet["executiveSummary"].get("version")
        in {EXECUTIVE_SUMMARY_VERSION, RESEARCH_ONLY_EXECUTIVE_SUMMARY_VERSION}
    )
    opted_in = bool(packet.get("gtmMarket") or packet.get("leadershipExecution") or versioned_summary)
    packet_version = _version_tuple(packet.get("packetVersion"))
    sparse = packet_version >= SPARSE_VIEW_PACKET_VERSION
    required = packet_version >= (1, 5, 0)
    if not opted_in and not required:
        return {}
    if sparse:
        presence_errors = _sparse_view_presence_errors(packet)
        if presence_errors:
            raise IntegratedViewsError("; ".join(presence_errors))
    else:
        missing = [
            field
            for field in ("gtmMarket", "leadershipExecution", "executiveSummary")
            if not isinstance(packet.get(field), dict)
        ]
        if missing:
            raise IntegratedViewsError(
                f"connected investor views are all-or-none; missing {missing}"
            )
    out = {
        field: copy.deepcopy(packet[field])
        for field in ("gtmMarket", "leadershipExecution", "executiveSummary")
        if isinstance(packet.get(field), dict)
    }
    validation_packet = copy.deepcopy(packet)
    validation_packet.update(out)
    errors = validate_integrated_views(validation_packet)
    if errors:
        raise IntegratedViewsError("; ".join(errors))
    return out


def validate_integrated_views(packet: dict[str, Any]) -> list[str]:
    """Return fail-closed validation errors for the connected view trio."""

    errors: list[str] = []
    try:
        if not isinstance(packet, dict):
            return ["packet must be an object"]
        summary = packet.get("executiveSummary")
        versioned_summary = isinstance(summary, dict) and (
            summary.get("version")
            in {EXECUTIVE_SUMMARY_VERSION, RESEARCH_ONLY_EXECUTIVE_SUMMARY_VERSION}
        )
        opted_in = bool(packet.get("gtmMarket") or packet.get("leadershipExecution") or versioned_summary)
        packet_version = _version_tuple(packet.get("packetVersion"))
        sparse = packet_version >= SPARSE_VIEW_PACKET_VERSION
        required = packet_version >= (1, 5, 0)
        if not opted_in and not required:
            return []
        if sparse:
            presence_errors = _sparse_view_presence_errors(packet)
            if presence_errors:
                raise IntegratedViewsError("; ".join(presence_errors))
        else:
            for field in ("gtmMarket", "leadershipExecution", "executiveSummary"):
                if not isinstance(packet.get(field), dict):
                    raise IntegratedViewsError(
                        f"connected investor views are all-or-none; {field} is missing"
                    )
        research_date = _iso_date(packet.get("researchDate"), "researchDate")
        source_ids = {
            row.get("id")
            for row in packet.get("sources", [])
            if isinstance(row, dict) and isinstance(row.get("id"), str)
        }
        claim_ids = {
            row.get("claimId")
            for row in packet.get("contextClaims", [])
            if isinstance(row, dict) and isinstance(row.get("claimId"), str)
        }
        bridge_ids = {
            row.get("bridgeId")
            for row in packet.get("contextBridges", [])
            if isinstance(row, dict) and isinstance(row.get("bridgeId"), str)
        }
        business_drivers = packet.get("businessDrivers")
        driver_ids = _business_ids(business_drivers, "drivers")
        business_takeaway_ids = _business_ids(business_drivers, "integratedTakeaways")
        business_monitoring_ids = _business_ids(business_drivers, "monitoring")
        gtm_ids = {
            "takeawayIds": set(),
            "monitoringIds": set(),
        }
        if isinstance(packet.get("gtmMarket"), dict):
            gtm_ids = _validate_gtm(
                packet["gtmMarket"],
                research_date=research_date,
                source_ids=source_ids,
                claim_ids=claim_ids,
                bridge_ids=bridge_ids,
                driver_ids=driver_ids,
            )
        leadership_ids = {
            "challengeIds": set(),
            "monitoringIds": set(),
        }
        if isinstance(packet.get("leadershipExecution"), dict):
            leadership_ids = _validate_leadership(
                packet["leadershipExecution"],
                research_date=research_date,
                source_ids=source_ids,
                claim_ids=claim_ids,
                bridge_ids=bridge_ids,
                driver_ids=driver_ids,
                gtm_takeaway_ids=gtm_ids["takeawayIds"],
            )
        _validate_executive_summary(
            packet["executiveSummary"],
            publication_mode=(
                "research_only"
                if isinstance(packet.get("publication"), dict)
                and packet["publication"].get("mode") == "research_only"
                else "valued"
            ),
            research_date=research_date,
            claim_ids=claim_ids,
            business_takeaway_ids=business_takeaway_ids,
            business_monitoring_ids=business_monitoring_ids,
            gtm_takeaway_ids=gtm_ids["takeawayIds"],
            gtm_monitoring_ids=gtm_ids["monitoringIds"],
            leadership_challenge_ids=leadership_ids["challengeIds"],
            leadership_monitoring_ids=leadership_ids["monitoringIds"],
        )
    except IntegratedViewsError as exc:
        errors.append(str(exc))
    return errors

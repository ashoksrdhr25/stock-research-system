#!/usr/bin/env python3
"""Normalize, validate, serialize, and hash the canonical research packet.

The normalizer is intentionally conservative. It translates documented legacy
aliases and derives only mathematical/readback facts. Conflicting aliases or a
manifest/packet disagreement raise ``CanonicalPacketError`` instead of silently
choosing a value. New releases must normalize and validate before any workbook
or Sites rendering so every downstream artifact binds to the same bytes.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
from datetime import date
from pathlib import Path
from typing import Any, Iterable

from decision_policy import (
    ACTIONABLE_ENTRY_POLICY_VERSION,
    DecisionPolicyError,
    RECOMMENDATION_CLASSES,
    TECHNICAL_POSTURES,
    TWO_X_VERDICTS,
    VALUATION_ENTRY_POLICY_VERSION,
    decision_hurdles_for_scenario_policy,
    derive_actionable_entry_policy,
    derive_recommendation_class,
    derive_two_x_verdict,
    derive_valuation_entry_policy,
    scenarios_by_id,
)
from technical_entry import (
    METHOD_VERSION as TECHNICAL_METHOD_VERSION,
    derive_technical_sha256,
    validate_technical_entry,
)
from scenario_policy import (
    ScenarioPolicyError,
    build_scenario_policy,
    validate_scenario_policy,
)
from preprofit_capital_intensive_scenario_policy import (
    METHOD_VERSION as PREPROFIT_METHOD_VERSION,
    OUTPUT_SCHEMA_VERSION as PREPROFIT_OUTPUT_SCHEMA_VERSION,
    POLICY_ID as PREPROFIT_POLICY_ID,
)
from controlled_capital_claims_scenario_policy import (
    METHOD_VERSION as CONTROLLED_CLAIMS_METHOD_VERSION,
    OUTPUT_SCHEMA_VERSION as CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION,
)
from valuation_policy_dispatch import (
    ValuationPolicyDispatchError,
    build_valuation_policy,
    validate_valuation_policy,
)
from business_drivers import (
    BusinessDriversError,
    normalize_business_drivers,
    validate_business_drivers,
)
from integrated_views import (
    IntegratedViewsError,
    normalize_integrated_views,
    validate_integrated_views,
)


SCHEMA_VERSION = "canonical-research-packet-v1"
CONTEXT_SCHEMA_VERSION = "context-packet-v1"
VALUATION_ELIGIBILITY_SCHEMA_VERSION = "valuation-eligibility-v1"
VALUATION_POLICY_SET_VERSION = "valuation-policy-set-v1"
VALUATION_ELIGIBILITY_SCHEMA_VERSION_V2 = "valuation-eligibility-v2"
VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3 = "valuation-eligibility-v3"
PUBLICATION_MODES = {"valued", "research_only"}
RESEARCH_ONLY_PACKET_VERSION = (1, 6, 0)
PREPROFIT_PACKET_VERSION = (1, 7, 0)
PREPROFIT_POLICY_SET_VERSION = "valuation-policy-set-v2"
CONTROLLED_CLAIMS_PACKET_VERSION = (1, 8, 0)
CONTROLLED_CLAIMS_POLICY_SET_VERSION = "valuation-policy-set-v3"
PREPROFIT_POLICY_STATUS = "selected"
PREPROFIT_POLICY_IDENTITY_FIELDS = {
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
VALUATION_POLICY_ATTEMPTS = {
    "ordinary_reported_trend": "source-anchored-relative-equity-operating-income-18m-v3",
    "ordinary_source_forward": "source-anchored-relative-equity-operating-income-18m-v3",
    "issuer_adjusted_reported_trend": "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
}
VALUATION_POLICY_ATTEMPTS_V2 = {
    "ordinary_source_forward": "source-anchored-relative-equity-operating-income-18m-v3",
    "ordinary_reported_trend": "source-anchored-relative-equity-operating-income-18m-v3",
    "issuer_adjusted_reported_trend": "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
    PREPROFIT_POLICY_ID: PREPROFIT_METHOD_VERSION,
}
VALUATION_POLICY_ATTEMPTS_V3 = {
    "ordinary_source_forward": "source-anchored-relative-equity-operating-income-18m-v3",
    "ordinary_reported_trend": "source-anchored-relative-equity-operating-income-18m-v3",
    "issuer_adjusted_reported_trend": "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
    PREPROFIT_POLICY_ID: CONTROLLED_CLAIMS_METHOD_VERSION,
}
VALUATION_INELIGIBILITY_REASON_CODES = {
    "nonpositive_reported_operating_income",
    "missing_same_horizon_forward_evidence",
    "forward_anchor_not_source_supported",
    "incomplete_issuer_adjusted_reconciliation",
    "nonpositive_issuer_adjusted_operating_income",
}
VALUATION_INELIGIBILITY_REASON_CODES_V2 = {
    *VALUATION_INELIGIBILITY_REASON_CODES,
    "ordinary_policy_input_ineligible",
    "nonpositive_or_missing_reported_gross_profit",
    "capital_intensity_below_policy_minimum",
    "missing_or_invalid_predeclared_peer_set",
    "peer_set_not_comparable",
    "missing_same_horizon_forward_gross_profit_evidence",
    "missing_conservative_net_funding_evidence",
    "incomplete_point_in_time_share_claims",
    "unsupported_convertible_claim_interaction",
    "preprofit_policy_input_ineligible",
}
VALUATION_INELIGIBILITY_REASON_CODES_V3 = {
    *VALUATION_INELIGIBILITY_REASON_CODES,
    "ordinary_policy_input_ineligible",
    "nonpositive_or_missing_reported_gross_profit",
    "capital_intensity_below_policy_minimum",
    "missing_or_invalid_predeclared_peer_set",
    "missing_same_horizon_forward_gross_profit_evidence",
    "missing_conservative_net_funding_evidence",
    "incomplete_point_in_time_share_claims",
    "missing_or_invalid_controlled_capital_claim_ledger",
    "nonpositive_or_unsolved_common_equity",
    "preprofit_policy_input_ineligible",
}
VALUATION_POLICY_REASON_CODES = {
    "ordinary_reported_trend": {
        "allowed": {"nonpositive_reported_operating_income"},
        "requiredAny": {"nonpositive_reported_operating_income"},
    },
    "ordinary_source_forward": {
        "allowed": {
            "nonpositive_reported_operating_income",
            "missing_same_horizon_forward_evidence",
            "forward_anchor_not_source_supported",
        },
        "requiredAny": {"nonpositive_reported_operating_income"},
    },
    "issuer_adjusted_reported_trend": {
        "allowed": {
            "incomplete_issuer_adjusted_reconciliation",
            "nonpositive_issuer_adjusted_operating_income",
        },
        "requiredAny": {
            "incomplete_issuer_adjusted_reconciliation",
            "nonpositive_issuer_adjusted_operating_income",
        },
    },
}
VALUATION_POLICY_REASON_CODES_V2 = {
    "ordinary_source_forward": {
        "allowed": {
            "nonpositive_reported_operating_income",
            "missing_same_horizon_forward_evidence",
            "forward_anchor_not_source_supported",
            "ordinary_policy_input_ineligible",
        },
        "requiredAny": {
            "nonpositive_reported_operating_income",
            "ordinary_policy_input_ineligible",
        },
    },
    "ordinary_reported_trend": {
        "allowed": {
            "nonpositive_reported_operating_income",
            "ordinary_policy_input_ineligible",
        },
        "requiredAny": {
            "nonpositive_reported_operating_income",
            "ordinary_policy_input_ineligible",
        },
    },
    "issuer_adjusted_reported_trend": VALUATION_POLICY_REASON_CODES[
        "issuer_adjusted_reported_trend"
    ],
    PREPROFIT_POLICY_ID: {
        "allowed": {
            "nonpositive_or_missing_reported_gross_profit",
            "capital_intensity_below_policy_minimum",
            "missing_or_invalid_predeclared_peer_set",
            "peer_set_not_comparable",
            "missing_same_horizon_forward_gross_profit_evidence",
            "missing_conservative_net_funding_evidence",
            "incomplete_point_in_time_share_claims",
            "unsupported_convertible_claim_interaction",
            "preprofit_policy_input_ineligible",
        },
        "requiredAny": {
            "nonpositive_or_missing_reported_gross_profit",
            "capital_intensity_below_policy_minimum",
            "missing_or_invalid_predeclared_peer_set",
            "peer_set_not_comparable",
            "missing_same_horizon_forward_gross_profit_evidence",
            "missing_conservative_net_funding_evidence",
            "incomplete_point_in_time_share_claims",
            "unsupported_convertible_claim_interaction",
            "preprofit_policy_input_ineligible",
        },
    },
}
VALUATION_POLICY_REASON_CODES_V3 = {
    "ordinary_source_forward": VALUATION_POLICY_REASON_CODES_V2[
        "ordinary_source_forward"
    ],
    "ordinary_reported_trend": VALUATION_POLICY_REASON_CODES_V2[
        "ordinary_reported_trend"
    ],
    "issuer_adjusted_reported_trend": VALUATION_POLICY_REASON_CODES[
        "issuer_adjusted_reported_trend"
    ],
    PREPROFIT_POLICY_ID: {
        "allowed": {
            "nonpositive_or_missing_reported_gross_profit",
            "capital_intensity_below_policy_minimum",
            "missing_or_invalid_predeclared_peer_set",
            "missing_same_horizon_forward_gross_profit_evidence",
            "missing_conservative_net_funding_evidence",
            "incomplete_point_in_time_share_claims",
            "missing_or_invalid_controlled_capital_claim_ledger",
            "nonpositive_or_unsolved_common_equity",
            "preprofit_policy_input_ineligible",
        },
        "requiredAny": {
            "nonpositive_or_missing_reported_gross_profit",
            "capital_intensity_below_policy_minimum",
            "missing_or_invalid_predeclared_peer_set",
            "missing_same_horizon_forward_gross_profit_evidence",
            "missing_conservative_net_funding_evidence",
            "incomplete_point_in_time_share_claims",
            "missing_or_invalid_controlled_capital_claim_ledger",
            "nonpositive_or_unsolved_common_equity",
            "preprofit_policy_input_ineligible",
        },
    },
}
RESEARCH_ONLY_VALUATION_FIELDS = {
    "status",
    "currentPrice",
    "reportedAnchors",
    "eligibility",
}
RESEARCH_ONLY_DECISION_FIELDS = {
    "investmentDecisionStatus",
    "instrumentId",
    "evidenceConfidence",
    "currentPrice",
    "technicalPosture",
    "technicalBuyRange",
    "valuationStatusExplanation",
    "valuationUnlockCondition",
    "falsifier",
    "technicalMonitoringCaveat",
    "sourceIds",
    "claimIds",
    "bridgeIds",
}
RESEARCH_ONLY_OPTIONAL_DECISION_FIELDS = {
    "thesis",
    "primaryDownside",
    "nextReview",
}
ALLOWED_DATA_QUALITY = {"complete", "partial", "blocked"}
ALLOWED_CLAIM_STATUS = {"observed", "inferred", "hypothesis"}
ALLOWED_BRIDGE_STATUS = {"applied", "rejected", "supporting_only"}
ALLOWED_CHANGE_TYPE = {"memo_only", "numeric"}
MODEL_TARGETS = {
    "scenario_probability",
    "revenue_growth",
    "operating_margin",
    "relative_valuation_factor",
    "diluted_shares",
    "scenario_note",
}
MEMO_TARGETS = {"thesis", "catalyst", "risk", "invalidation"}
MEMO_TARGET_ALIASES = {"way_to_be_wrong": "invalidation"}
REQUIRED_APPLIED_MEMO_KEYS = {
    "memo:thesis:memo_only",
    "memo:risk:memo_only",
    "memo:invalidation:memo_only",
}
OPTIONAL_APPLIED_MEMO_KEYS = {"memo:catalyst:memo_only"}
TECHNICAL_RE = re.compile(
    r"support|resistance|trend|moving.?average|dma|rsi|volume|atr|volatility|"
    r"wave|stop|chart|ohlcv|momentum|entry|buy.?range",
    re.I,
)
CONTEXT_DECISION_TEXT_RE = re.compile(
    r"\bcurrent[ _-]?price\b|\bprice[ _-]?target\b|\btarget[ _-]?price\b|"
    r"\b(?:2x|two[ _-]?x)(?:[ _-]?verdict)?\b|\btechnical[ _-]?posture\b|"
    r"\b(?:entry[ _-]?supported|wait[ _-]?for[ _-]?(?:retest|reclaim)|no[ _-]?technical[ _-]?entry)\b|"
    r"\bsupport(?:[ _-]?(?:level|zone|price))\b|"
    r"\bresistance(?:[ _-]?(?:level|zone|price))\b|"
    r"\bbuy[ _-]?(?:range|zone)\b|\bvaluation[ _-]?entry[ _-]?ceiling\b|"
    r"\b(?:technical|actionable)[ _-]?buy[ _-]?range\b|\bohlcv\b",
    re.I,
)
FORBIDDEN_CONTEXT_FIELD_KEYS = {
    "current_price",
    "currentprice",
    "target_price",
    "targetprice",
    "price_target",
    "pricetarget",
    "two_x_verdict",
    "twoxverdict",
    "2_x_verdict",
    "2xverdict",
    "technical_posture",
    "technicalposture",
    "nearest_support",
    "nearestsupport",
    "nearest_resistance",
    "nearestresistance",
    "support_level",
    "supportlevel",
    "support_zone",
    "supportzone",
    "resistance_level",
    "resistancelevel",
    "resistance_zone",
    "resistancezone",
    "buy_range",
    "buyrange",
    "buy_zone",
    "buyzone",
    "valuation_entry_ceiling",
    "valuationentryceiling",
    "technical_buy_range",
    "technicalbuyrange",
    "actionable_buy_range",
    "actionablebuyrange",
    "entry_policy",
    "entrypolicy",
    "ohlcv",
    "technical_setup",
    "technicalsetup",
}
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
CANONICAL_PACKET_VERSION_RE = re.compile(
    r"^1\.(?:[3-9]|[1-9][0-9]+)(?:\.[0-9]+)?$"
)
FINANCIAL_HISTORY_METRICS = (
    "Revenue ($mm)",
    "Gross Profit ($mm)",
    "Opex ($mm)",
    "Operating Income ($mm)",
    "EBITDA ($mm)",
    "Diluted EPS",
    "Operating Cash Flow ($mm)",
    "Capex ($mm)",
    "Cash & Equivalents ($mm)",
    "Total Debt ($mm)",
    "Diluted Shares (mm)",
)
REQUIRED_FINANCIAL_HISTORY_METRICS = {
    "Revenue ($mm)",
    "Operating Income ($mm)",
    "Diluted Shares (mm)",
}
BACKTEST_SCORE_VALUES = {"pending", "hit", "miss", "mixed", "blocked"}
BACKTEST_SCORE_FIELDS = (
    "thesisDirection",
    "magnitude",
    "timing",
    "vehicle",
    "benchmark",
)
DECISION_PROSE_FIELDS = ("vehicle", "primaryDownside", "falsifier")
DERIVED_ENTRY_DECISION_FIELDS = {
    "entryPolicy",
    "valuationEntryCeiling",
    "technicalBuyRange",
    "actionableBuyRange",
    "buyRange",
}
DECISION_HORIZON_RE = re.compile(
    r"\b12\s*(?:-|\u2013|\u2014|to)\s*18\s*(?:months?\b|(?:-|\u2013|\u2014)\s*month\b)",
    re.I,
)
DECISION_CAUSAL_RE = re.compile(
    r"\b(?:because|if|when|as|should|would|could|driven by|caus(?:e|es|ed|ing)|"
    r"lead(?:s|ing)? to|result(?:s|ing)? in|compress(?:es|ed|ion)?|erod(?:e|es|ed|ing))\b",
    re.I,
)
DECISION_OWNER_IMPACT_RE = re.compile(
    r"\b(?:revenue|sales|margin|earnings|cash flow|free cash|multiple|valuation|"
    r"equity value|per-share|shareholder|owner(?:'s)? returns?|capital loss|returns?)\b",
    re.I,
)
DECISION_REVIEW_WINDOW_RE = re.compile(
    r"(?:\b(?:at|by|before|within|during|over)\s+(?:the\s+)?(?:next|quarterly|annual|"
    r"scheduled|\d{4}|\d+\s+(?:quarters?|months?))\b|\bnext\s+(?:review|earnings|"
    r"filing|update|\d+\s+(?:quarters?|months?))\b)",
    re.I,
)
DECISION_OBSERVABLE_RE = re.compile(
    r"(?:\d|%|\b(?:reported|filing|earnings|revenue|sales|margin|cash flow|free cash|"
    r"guidance|shipments?|units?|customers?|backlog|orders?|capacity|utilization|"
    r"market share|retention|inventory|working capital|approval|milestones?|launch|"
    r"contracts?|warrants?|debt|eps)\b)",
    re.I,
)
DECISION_ACTION_RE = {
    "buy": re.compile(
        r"\b(?:downgrade(?:\s+the\s+recommendation)?\s+to\s+(?:watch|avoid)|"
        r"sell|exit|reduce|stop buying|no longer (?:buy|own)|invalidate\w*\s+(?:the\s+)?buy)",
        re.I,
    ),
    "watch": re.compile(
        r"\b(?:upgrade(?:\s+the\s+recommendation)?\s+to\s+buy|"
        r"downgrade(?:\s+the\s+recommendation)?\s+to\s+avoid|"
        r"move\w*\s+(?:the\s+)?recommendation\s+to\s+(?:buy|avoid)|"
        r"no longer watch|invalidate\w*\s+(?:the\s+)?watch)",
        re.I,
    ),
    "avoid": re.compile(
        r"\b(?:upgrade(?:\s+the\s+recommendation)?\s+to\s+(?:watch|buy)|"
        r"move\w*\s+(?:the\s+)?recommendation\s+to\s+(?:watch|buy)|"
        r"initiate|no longer avoid|invalidate\w*\s+(?:the\s+)?avoid)",
        re.I,
    ),
}
DECISION_VEHICLE_RE = {
    "buy": re.compile(r"\b(?:long|buy|own|initiate|add|accumulate|shares?|common stock|equity)\b", re.I),
    "watch": re.compile(r"\b(?:watch|watchlist|no (?:new )?position|do not initiate|stand aside|hold off)\b", re.I),
    "avoid": re.compile(r"\b(?:avoid|no position|exit|sell|do not own|do not initiate|stand aside)\b", re.I),
}
DECISION_VEHICLE_CONFLICT_RE = {
    "buy": re.compile(r"\b(?:avoid|watchlist only|no position|do not (?:buy|own|initiate)|stand aside)\b", re.I),
    "watch": re.compile(r"\b(?:buy now|initiate (?:a |the )?(?:long|position)|add now|accumulate now)\b", re.I),
    "avoid": re.compile(r"\b(?:buy now|initiate (?:a |the )?(?:long|position)|add now|accumulate now|long shares?)\b", re.I),
}
DECISION_TECHNICAL_RE = re.compile(
    r"\b(?:support(?:\s+(?:level|zone|price)|\s+at\s+\$?)|resistance|trendline|"
    r"moving\s+average|\d+\s*(?:day|week|month)?\s*(?:dma|sma|ema)|dma|sma|ema|rsi|"
    r"trading\s+volume|atr|price\s+volatility|wave\s+count|stop(?:[- ]loss)?|chart|"
    r"ohlcv|price\s+momentum|entry\s+(?:level|range|zone|setup)|buy\s+(?:range|zone)|"
    r"retest|reclaim)\b",
    re.I,
)


class CanonicalPacketError(ValueError):
    """Raised when normalization would require guessing or hiding a conflict."""


def _normalize_controlled_token(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").strip().lower()).strip("_")


def normalize_bridge_target(destination: Any, target: Any) -> str:
    """Return one canonical bridge target, including documented memo aliases."""

    normalized_destination = _normalize_controlled_token(destination)
    normalized_target = _normalize_controlled_token(target)
    if normalized_destination == "memo":
        normalized_target = MEMO_TARGET_ALIASES.get(normalized_target, normalized_target)
    return normalized_target


def derive_bridge_stability_key(destination: Any, target: Any, change_type: Any) -> str:
    """Return the cross-run semantic key for one reviewed Context bridge."""

    normalized_destination = _normalize_controlled_token(destination)
    normalized_target = normalize_bridge_target(normalized_destination, target)
    normalized_change_type = _normalize_controlled_token(change_type)
    if normalized_destination not in {"memo", "model"}:
        raise CanonicalPacketError("bridge destination is invalid")
    allowed_targets = MODEL_TARGETS if normalized_destination == "model" else MEMO_TARGETS
    if normalized_target not in allowed_targets:
        raise CanonicalPacketError("bridge target is invalid")
    if normalized_change_type not in ALLOWED_CHANGE_TYPE:
        raise CanonicalPacketError("bridge changeType is invalid")
    return f"{normalized_destination}:{normalized_target}:{normalized_change_type}"


def context_boundary_errors(value: Any, path: str) -> list[str]:
    """Reject investment-decision and technical payloads inside Context claims/bridges."""

    errors: list[str] = []

    def visit(item: Any, current_path: str) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                normalized_key = _normalize_controlled_token(key)
                if normalized_key in FORBIDDEN_CONTEXT_FIELD_KEYS:
                    errors.append(
                        f"{current_path}.{key} is forbidden Context decision/technical data"
                    )
                visit(child, f"{current_path}.{key}")
        elif isinstance(item, list):
            for index, child in enumerate(item):
                visit(child, f"{current_path}[{index}]")
        elif isinstance(item, str) and CONTEXT_DECISION_TEXT_RE.search(item):
            errors.append(
                f"{current_path} contains forbidden Context decision/technical language"
            )

    visit(value, path)
    return errors


def _semantic_text_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _bridge_prose_keys(context_bridges: Iterable[Any]) -> set[str]:
    """Return normalized prose values from reviewed Context bridges."""

    keys: set[str] = set()
    metadata_fields = {
        "bridge_id",
        "claim_id",
        "status",
        "destination",
        "target",
        "change_type",
        "stability_key",
        "source_ids",
        "primary_source_ids",
        "independent_validation",
        "double_count_group",
    }

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for field, child in value.items():
                if isinstance(child, str) and _normalize_controlled_token(field) not in metadata_fields:
                    key = _semantic_text_key(child)
                    if key:
                        keys.add(key)
                elif isinstance(child, (dict, list)):
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    for bridge in context_bridges:
        if isinstance(bridge, dict):
            visit(bridge)
    return keys


def decision_prose_errors(
    decision: Any,
    context_bridges: Iterable[Any],
    *,
    path: str = "decision",
) -> list[str]:
    """Validate the independent V1.3 investment-decision prose contract.

    The checks deliberately keep Context and OHLCV ownership separate. Exact
    normalized equality is the deterministic definition of a mechanically
    copied Context-bridge sentence; semantic synthesis remains a producer and
    evaluator responsibility.
    """

    if not isinstance(decision, dict):
        return [f"{path} must be an object"]
    errors: list[str] = []
    prose: dict[str, str] = {}
    for field in DECISION_PROSE_FIELDS:
        value = decision.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{path}.{field} must be a nonblank string")
            continue
        prose[field] = value.strip()

    recommendation = decision.get("recommendationClass")
    vehicle = prose.get("vehicle")
    if vehicle and recommendation in DECISION_VEHICLE_RE:
        if not DECISION_VEHICLE_RE[recommendation].search(vehicle):
            errors.append(
                f"{path}.vehicle is not recommendation-aware for {recommendation}"
            )
        if DECISION_VEHICLE_CONFLICT_RE[recommendation].search(vehicle):
            errors.append(
                f"{path}.vehicle conflicts with recommendationClass {recommendation}"
            )

    downside = prose.get("primaryDownside")
    if downside:
        if not DECISION_HORIZON_RE.search(downside):
            errors.append(
                f"{path}.primaryDownside must state the 12–18 month horizon"
            )
        if not DECISION_CAUSAL_RE.search(downside):
            errors.append(
                f"{path}.primaryDownside must state a causal transmission"
            )
        if not DECISION_OWNER_IMPACT_RE.search(downside):
            errors.append(
                f"{path}.primaryDownside must state the owner economic impact"
            )
        if ";" in downside or re.search(
            r"(?:^|\s)(?:[-*•]|\d+[.)])\s+", downside
        ):
            errors.append(
                f"{path}.primaryDownside must contain one downside, not a list"
            )
        sentence_starts = re.findall(r"[.!?]+\s+(?=[A-Z0-9])", downside)
        if sentence_starts:
            errors.append(
                f"{path}.primaryDownside must be one causal sentence"
            )

    falsifier = prose.get("falsifier")
    if falsifier:
        if not DECISION_REVIEW_WINDOW_RE.search(falsifier):
            errors.append(
                f"{path}.falsifier must name an observable review window"
            )
        if not DECISION_OBSERVABLE_RE.search(falsifier):
            errors.append(
                f"{path}.falsifier must name an observable company or financial signal"
            )
        action_re = DECISION_ACTION_RE.get(str(recommendation))
        if action_re is not None and not action_re.search(falsifier):
            errors.append(
                f"{path}.falsifier must state how recommendationClass {recommendation} changes"
            )

    bridge_keys = _bridge_prose_keys(context_bridges)
    for field, value in prose.items():
        if DECISION_TECHNICAL_RE.search(value):
            errors.append(f"{path}.{field} must not contain technical-analysis logic")
        if _semantic_text_key(value) in bridge_keys:
            errors.append(
                f"{path}.{field} mechanically copies Context-bridge prose"
            )
    return errors


def canonical_json_bytes(value: Any) -> bytes:
    """Return the one supported deterministic JSON serialization.

    Python's JSON encoder emits shortest round-trippable representations for
    finite binary floats. No numeric rounding is applied here or elsewhere in
    normalization.
    """

    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _close(left: Any, right: Any, tolerance: float = 1e-12) -> bool:
    if not (_number(left) and _number(right)):
        return False
    return math.isclose(float(left), float(right), rel_tol=tolerance, abs_tol=tolerance)


def _date(value: Any, path: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError) as exc:
        raise CanonicalPacketError(f"{path} must be an ISO date") from exc


def _object(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CanonicalPacketError(f"{path} must be an object")
    return value


def _array(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        raise CanonicalPacketError(f"{path} must be an array")
    return value


def _coalesce(path: str, *values: Any, required: bool = True) -> Any:
    present = [value for value in values if value is not None]
    if not present:
        if required:
            raise CanonicalPacketError(f"{path} is required")
        return None
    first = present[0]
    for value in present[1:]:
        same = _close(first, value) if _number(first) and _number(value) else first == value
        if not same:
            raise CanonicalPacketError(f"{path} has conflicting aliases: {first!r} != {value!r}")
    return copy.deepcopy(first)


def _coalesce_decision(
    raw_decision: Any, manifest_decision: Any
) -> dict[str, Any]:
    """Merge decision evidence while allowing deterministic V11 additions.

    The normalizer adds the four entry-policy fields above. A normalized packet
    therefore remains idempotent against a pre-V11 draft manifest that lacks
    only those derived fields. Any overlapping conflict, or any other one-sided
    field, remains a hard failure.
    """

    raw_value = _object(raw_decision, "decision")
    if manifest_decision is None:
        return copy.deepcopy(raw_value)
    manifest_value = _object(manifest_decision, "manifest.decision")
    for key in set(raw_value) & set(manifest_value):
        left, right = raw_value[key], manifest_value[key]
        matches = _close(left, right) if _number(left) and _number(right) else left == right
        if not matches:
            raise CanonicalPacketError(
                f"decision.{key} conflicts between packet and manifest"
            )
    raw_only = set(raw_value) - set(manifest_value)
    manifest_only = set(manifest_value) - set(raw_value)
    if raw_only - DERIVED_ENTRY_DECISION_FIELDS:
        raise CanonicalPacketError(
            f"decision has packet-only fields: {sorted(raw_only - DERIVED_ENTRY_DECISION_FIELDS)}"
        )
    if manifest_only - DERIVED_ENTRY_DECISION_FIELDS:
        raise CanonicalPacketError(
            f"decision has manifest-only fields: {sorted(manifest_only - DERIVED_ENTRY_DECISION_FIELDS)}"
        )
    merged = copy.deepcopy(raw_value)
    for key in manifest_only:
        merged[key] = copy.deepcopy(manifest_value[key])
    return merged


def _coalesce_scenario_id(path: str, *values: Any) -> str:
    present = [str(value).strip().lower() for value in values if value is not None]
    if not present:
        raise CanonicalPacketError(f"{path} is required")
    if any(value != present[0] for value in present[1:]):
        raise CanonicalPacketError(f"{path} has conflicting aliases")
    if present[0] not in {"bear", "base", "bull"}:
        raise CanonicalPacketError(f"{path} is invalid")
    return present[0]


def _manifest_value(manifest: dict[str, Any] | None, *path: str) -> Any:
    value: Any = manifest
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _version_tuple(value: Any) -> tuple[int, int, int]:
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?", str(value or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(part or 0) for part in match.groups())  # type: ignore[return-value]


def canonical_publication_mode(value: Any) -> str:
    """Return the release mode while preserving historical valued packets.

    Publication-aware packets carry ``publication.mode``.  Its absence is the
    compatibility spelling of ``valued`` for releases created before V1.6.
    Invalid explicit values are rejected by the normalizer/validator rather
    than interpreted here.
    """

    publication = value.get("publication") if isinstance(value, dict) else None
    if isinstance(publication, dict) and publication.get("mode") == "research_only":
        return "research_only"
    return "valued"


def _is_preprofit_policy(policy: Any) -> bool:
    return _preprofit_policy_contract(policy) is not None


def _preprofit_policy_contract(policy: Any) -> dict[str, Any] | None:
    if not isinstance(policy, dict) or policy.get("policyId") != PREPROFIT_POLICY_ID:
        return None
    schema_version = policy.get("schemaVersion")
    method_version = policy.get("methodVersion")
    if (
        schema_version == PREPROFIT_OUTPUT_SCHEMA_VERSION
        and method_version == PREPROFIT_METHOD_VERSION
    ):
        return {
            "policySetVersion": PREPROFIT_POLICY_SET_VERSION,
            "packetVersion": PREPROFIT_PACKET_VERSION,
            "schemaVersion": PREPROFIT_OUTPUT_SCHEMA_VERSION,
            "methodVersion": PREPROFIT_METHOD_VERSION,
        }
    if (
        schema_version == CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION
        and method_version == CONTROLLED_CLAIMS_METHOD_VERSION
    ):
        return {
            "policySetVersion": CONTROLLED_CLAIMS_POLICY_SET_VERSION,
            "packetVersion": CONTROLLED_CLAIMS_PACKET_VERSION,
            "schemaVersion": CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION,
            "methodVersion": CONTROLLED_CLAIMS_METHOD_VERSION,
        }
    return None


def _preprofit_decision_share_basis(policy: Any) -> tuple[Any, Any]:
    """Return the decision share denominator for the selected pre-profit lane.

    V4 has no piecewise capital-claim settlement, so its base denominator is
    point-in-time basic shares plus ordinary dilutive claims.  V5 can settle
    convertibles and apply contingent dilution in the BASE scenario; its
    decision denominator is therefore the final BASE ``dilutedShares`` emitted
    by the controlled-capital-claim solver.
    """

    share_count_basis = (
        policy.get("inputs", {}).get("targetInputs", {}).get("shareCountBasis", {})
        if isinstance(policy, dict)
        else {}
    )
    policy_basic = (
        share_count_basis.get("basicSharesOutstanding", {}).get("value")
        if isinstance(share_count_basis, dict)
        else None
    )
    if (
        isinstance(policy, dict)
        and policy.get("schemaVersion") == CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION
    ):
        policy_diluted = scenarios_by_id(policy.get("scenarios", []))["base"].get(
            "dilutedShares"
        )
    else:
        ordinary_claims = (
            share_count_basis.get("ordinaryDilutiveClaims", [])
            if isinstance(share_count_basis, dict)
            else []
        )
        policy_diluted = (
            float(policy_basic)
            + sum(
                float(claim["incrementalShares"])
                for claim in ordinary_claims
                if isinstance(claim, dict)
                and _number(claim.get("incrementalShares"))
            )
            if _number(policy_basic) and isinstance(ordinary_claims, list)
            else None
        )
    return policy_basic, policy_diluted


def _scenario_policy_anchors(policy: Any) -> dict[str, Any]:
    if not isinstance(policy, dict):
        return {}
    inputs = policy.get("inputs")
    if not isinstance(inputs, dict):
        return {}
    if _is_preprofit_policy(policy):
        target_inputs = inputs.get("targetInputs")
        return (
            target_inputs.get("anchors", {})
            if isinstance(target_inputs, dict)
            and isinstance(target_inputs.get("anchors"), dict)
            else {}
        )
    return inputs.get("anchors", {}) if isinstance(inputs.get("anchors"), dict) else {}


def _scenario_policy_current_price(policy: Any) -> Any:
    if not isinstance(policy, dict):
        return None
    inputs = policy.get("inputs")
    if not isinstance(inputs, dict):
        return None
    if _is_preprofit_policy(policy):
        comparison = inputs.get("marketComparison")
        current_price = (
            comparison.get("currentPrice")
            if isinstance(comparison, dict)
            else None
        )
    else:
        current_price = inputs.get("currentPrice")
    return current_price.get("value") if isinstance(current_price, dict) else None


def _preprofit_policy_identity(policy: Any) -> dict[str, Any]:
    contract = _preprofit_policy_contract(policy)
    if contract is None:
        raise CanonicalPacketError("scenarioPolicy is not a qualified V4/V5 policy")
    return {
        "policySetVersion": contract["policySetVersion"],
        "policyId": policy.get("policyId"),
        "schemaVersion": policy.get("schemaVersion"),
        "methodVersion": policy.get("methodVersion"),
        "inputSha256": policy.get("inputSha256"),
        "targetInputSha256": policy.get("targetInputSha256"),
        "targetBlockSha256": policy.get("targetBlockSha256"),
        "scenarioPolicySha256": policy.get("scenarioPolicySha256"),
        "status": PREPROFIT_POLICY_STATUS,
    }


def _normalize_sources(
    raw_sources: Any,
    manifest: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    raw_rows = _array(raw_sources, "sources")
    manifest_rows = _manifest_value(manifest, "sources", "items")
    manifest_rows = manifest_rows if isinstance(manifest_rows, list) else []
    manifest_by_id = {
        row.get("id"): row for row in manifest_rows if isinstance(row, dict) and row.get("id")
    }
    raw_ids = {row.get("id") for row in raw_rows if isinstance(row, dict)}
    manifest_ids = set(manifest_by_id)
    if manifest_ids and raw_ids != manifest_ids:
        raise CanonicalPacketError("sources and manifest.sources.items have different source IDs")
    result: list[dict[str, Any]] = []
    for index, value in enumerate(raw_rows):
        row = copy.deepcopy(_object(value, f"sources[{index}]"))
        source_id = row.get("id")
        if not isinstance(source_id, str) or not source_id:
            raise CanonicalPacketError(f"sources[{index}].id is required")
        manifest_row = manifest_by_id.get(source_id, {})
        published = _coalesce(
            f"sources[{index}].publishedAt",
            row.get("publishedAt"),
            row.get("date"),
            manifest_row.get("publishedAt"),
        )
        primary = _coalesce(
            f"sources[{index}].primary",
            row.get("primary"),
            manifest_row.get("primary"),
        )
        if not isinstance(primary, bool):
            raise CanonicalPacketError(f"sources[{index}].primary must be boolean")
        row.pop("date", None)
        row["publishedAt"] = _date(published, f"sources[{index}].publishedAt")
        row["primary"] = primary
        result.append(row)
    return result


def _source_id_errors(
    value: Any,
    path: str,
    source_by_id: dict[str, dict[str, Any]],
    *,
    require_primary: bool = False,
) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, list) or not value:
        return [f"{path} must be a non-empty array"]
    if len(value) != len(set(value)):
        errors.append(f"{path} contains duplicate source IDs")
    for source_id in value:
        if not isinstance(source_id, str) or not source_id:
            errors.append(f"{path} contains a blank or non-string source ID")
            continue
        source = source_by_id.get(source_id)
        if source is None:
            errors.append(f"{path} contains unresolved source {source_id}")
        elif require_primary and source.get("primary") is not True:
            errors.append(f"{path} source {source_id} is not primary")
    return errors


def valuation_eligibility_errors(
    value: Any,
    *,
    ticker: Any,
    research_date: Any,
    market_data_date: Any,
    source_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    """Validate the frozen proof that every installed valuation policy failed.

    The object is deliberately closed: an eligibility attempt may explain why
    a method failed, but it cannot carry a scenario, target, or other latent
    valuation output.
    """

    if not isinstance(value, dict):
        return ["valuation eligibility must be an object"]
    errors: list[str] = []
    allowed = {
        "schemaVersion",
        "policySetVersion",
        "ticker",
        "asOfDate",
        "marketDataAsOf",
        "status",
        "reasonCode",
        "reason",
        "policyAttempts",
        "sourceIds",
        "unlockCondition",
    }
    extras = set(value) - allowed
    missing = allowed - set(value)
    if extras:
        errors.append(
            f"valuation eligibility has unsupported fields: {sorted(extras)}"
        )
    if missing:
        errors.append(f"valuation eligibility is missing fields: {sorted(missing)}")
    schema_version = value.get("schemaVersion")
    if schema_version == VALUATION_ELIGIBILITY_SCHEMA_VERSION:
        expected_policy_set = VALUATION_POLICY_SET_VERSION
        expected_attempts = VALUATION_POLICY_ATTEMPTS
        policy_reason_contracts = VALUATION_POLICY_REASON_CODES
    elif schema_version == VALUATION_ELIGIBILITY_SCHEMA_VERSION_V2:
        expected_policy_set = PREPROFIT_POLICY_SET_VERSION
        expected_attempts = VALUATION_POLICY_ATTEMPTS_V2
        policy_reason_contracts = VALUATION_POLICY_REASON_CODES_V2
    elif schema_version == VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3:
        expected_policy_set = CONTROLLED_CLAIMS_POLICY_SET_VERSION
        expected_attempts = VALUATION_POLICY_ATTEMPTS_V3
        policy_reason_contracts = VALUATION_POLICY_REASON_CODES_V3
    else:
        expected_policy_set = None
        expected_attempts = {}
        policy_reason_contracts = {}
        errors.append(
            "valuation eligibility schemaVersion must be valuation-eligibility-v1, valuation-eligibility-v2, or valuation-eligibility-v3"
        )
    if expected_policy_set is not None and value.get("policySetVersion") != expected_policy_set:
        errors.append(
            f"valuation eligibility policySetVersion must be {expected_policy_set}"
        )
    if value.get("ticker") != ticker:
        errors.append("valuation eligibility ticker differs from canonical ticker")
    if value.get("asOfDate") != research_date:
        errors.append("valuation eligibility asOfDate differs from researchDate")
    if value.get("marketDataAsOf") != market_data_date:
        errors.append(
            "valuation eligibility marketDataAsOf differs from marketDataDate"
        )
    for field in ("asOfDate", "marketDataAsOf"):
        try:
            date.fromisoformat(str(value.get(field)))
        except (TypeError, ValueError):
            errors.append(f"valuation eligibility {field} must be an ISO date")
    if value.get("status") != "ineligible":
        errors.append("valuation eligibility status must be ineligible")
    if value.get("reasonCode") != "no_supported_valuation_policy":
        errors.append(
            "valuation eligibility reasonCode must be no_supported_valuation_policy"
        )
    reason = value.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        errors.append("valuation eligibility reason must be nonblank")
    unlock = value.get("unlockCondition")
    if not isinstance(unlock, str) or not unlock.strip():
        errors.append("valuation eligibility unlockCondition must be nonblank")

    top_sources = value.get("sourceIds")
    errors.extend(
        _source_id_errors(
            top_sources, "valuation eligibility sourceIds", source_by_id
        )
    )
    attempts = value.get("policyAttempts")
    if not isinstance(attempts, list):
        errors.append("valuation eligibility policyAttempts must be an array")
        attempts = []
    if len(attempts) != len(expected_attempts):
        errors.append(
            "valuation eligibility policyAttempts must cover exactly the installed policy set"
        )
    attempts_by_id: dict[str, dict[str, Any]] = {}
    attempt_sources: set[str] = set()
    attempt_allowed = {
        "policyId",
        "methodVersion",
        "status",
        "reasonCodes",
        "sourceIds",
    }
    for index, attempt in enumerate(attempts):
        path = f"valuation eligibility policyAttempts[{index}]"
        if not isinstance(attempt, dict):
            errors.append(f"{path} must be an object")
            continue
        extras = set(attempt) - attempt_allowed
        missing = attempt_allowed - set(attempt)
        if extras:
            errors.append(f"{path} has unsupported fields: {sorted(extras)}")
        if missing:
            errors.append(f"{path} is missing fields: {sorted(missing)}")
        policy_id = attempt.get("policyId")
        if not isinstance(policy_id, str) or not policy_id:
            errors.append(f"{path}.policyId must be nonblank")
            continue
        if policy_id in attempts_by_id:
            errors.append(
                f"valuation eligibility policyAttempts contains duplicate {policy_id}"
            )
        attempts_by_id[policy_id] = attempt
        expected_method = expected_attempts.get(policy_id)
        if expected_method is None:
            errors.append(f"{path}.policyId is not in the installed policy set")
        elif attempt.get("methodVersion") != expected_method:
            errors.append(f"{path}.methodVersion differs from installed policy")
        if attempt.get("status") != "ineligible":
            errors.append(f"{path}.status must be ineligible")
        reason_codes = attempt.get("reasonCodes")
        if not isinstance(reason_codes, list) or not reason_codes:
            errors.append(f"{path}.reasonCodes must be a non-empty array")
        else:
            if len(reason_codes) != len(set(reason_codes)):
                errors.append(f"{path}.reasonCodes contains duplicates")
            reason_contract = policy_reason_contracts.get(policy_id)
            allowed_for_policy = (
                reason_contract["allowed"]
                if isinstance(reason_contract, dict)
                else set()
            )
            required_for_policy = (
                reason_contract["requiredAny"]
                if isinstance(reason_contract, dict)
                else set()
            )
            for reason_code in reason_codes:
                if reason_code not in allowed_for_policy:
                    errors.append(
                        f"{path}.reasonCodes contains code {reason_code} invalid for {policy_id}"
                    )
            if required_for_policy and not set(reason_codes) & set(
                required_for_policy
            ):
                errors.append(
                    f"{path}.reasonCodes lacks a required {policy_id} reason"
                )
        source_ids = attempt.get("sourceIds")
        errors.extend(_source_id_errors(source_ids, f"{path}.sourceIds", source_by_id))
        if isinstance(source_ids, list):
            attempt_sources.update(
                source_id for source_id in source_ids if isinstance(source_id, str)
            )
    if set(attempts_by_id) != set(expected_attempts):
        errors.append(
            "valuation eligibility policyAttempts do not match the installed policy IDs"
        )
    if isinstance(top_sources, list) and set(top_sources) != attempt_sources:
        errors.append(
            "valuation eligibility sourceIds must equal the union of policy-attempt sourceIds"
        )
    return errors


def _normalize_valuation_eligibility(
    value: Any,
    *,
    ticker: str,
    research_date: str,
    market_data_date: str,
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    eligibility = copy.deepcopy(_object(value, "valuationModel.eligibility"))
    source_by_id = {
        row.get("id"): row
        for row in sources
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    errors = valuation_eligibility_errors(
        eligibility,
        ticker=ticker,
        research_date=research_date,
        market_data_date=market_data_date,
        source_by_id=source_by_id,
    )
    if errors:
        raise CanonicalPacketError("; ".join(errors))
    attempts = {
        VALUATION_ELIGIBILITY_SCHEMA_VERSION: VALUATION_POLICY_ATTEMPTS,
        VALUATION_ELIGIBILITY_SCHEMA_VERSION_V2: VALUATION_POLICY_ATTEMPTS_V2,
        VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3: VALUATION_POLICY_ATTEMPTS_V3,
    }.get(eligibility.get("schemaVersion"), VALUATION_POLICY_ATTEMPTS)
    order = {policy_id: index for index, policy_id in enumerate(attempts)}
    eligibility["policyAttempts"] = sorted(
        copy.deepcopy(eligibility["policyAttempts"]),
        key=lambda row: order[row["policyId"]],
    )
    for attempt in eligibility["policyAttempts"]:
        attempt["reasonCodes"] = sorted(attempt["reasonCodes"])
        attempt["sourceIds"] = sorted(attempt["sourceIds"])
    eligibility["sourceIds"] = sorted(eligibility["sourceIds"])
    eligibility["reason"] = re.sub(r"\s+", " ", eligibility["reason"]).strip()
    eligibility["unlockCondition"] = re.sub(
        r"\s+", " ", eligibility["unlockCondition"]
    ).strip()
    return eligibility


def reported_anchors_errors(
    value: Any,
    *,
    market_data_date: Any,
    source_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    """Validate the reported anchors retained by a research-only release."""

    if not isinstance(value, dict):
        return ["valuationModel.reportedAnchors must be an object"]
    expected = {
        "ltmRevenue",
        "ltmOperatingIncome",
        "priorLtmRevenue",
        "priorLtmOperatingIncome",
        "dilutedShares",
    }
    errors: list[str] = []
    if set(value) != expected:
        errors.append(
            "valuationModel.reportedAnchors must contain exactly "
            f"{sorted(expected)}"
        )
    for name in sorted(expected):
        anchor = value.get(name)
        path = f"valuationModel.reportedAnchors.{name}"
        if not isinstance(anchor, dict):
            errors.append(f"{path} must be an object")
            continue
        period_anchor = name != "dilutedShares"
        allowed = {
            "value",
            "basis",
            "unit",
            "sourceIds",
            "primarySourceIds",
        }
        if period_anchor:
            allowed |= {"periodStartDate", "periodEndDate"}
        extras = set(anchor) - allowed
        missing = allowed - set(anchor)
        if extras:
            errors.append(f"{path} has unsupported fields: {sorted(extras)}")
        if missing:
            errors.append(f"{path} is missing fields: {sorted(missing)}")
        number = anchor.get("value")
        if not _number(number):
            errors.append(f"{path}.value must be a finite number")
        elif name in {"ltmRevenue", "priorLtmRevenue", "dilutedShares"} and float(number) <= 0:
            errors.append(f"{path}.value must be positive")
        expected_basis = {
            "ltmRevenue": "latest_twelve_months_reported",
            "ltmOperatingIncome": "latest_twelve_months_reported",
            "priorLtmRevenue": "prior_twelve_months_reported",
            "priorLtmOperatingIncome": "prior_twelve_months_reported",
            "dilutedShares": "latest_reported_diluted_weighted_average",
        }[name]
        expected_unit = (
            "listed_security_equivalent_millions"
            if name == "dilutedShares"
            else "reporting_currency_millions"
        )
        if anchor.get("basis") != expected_basis:
            errors.append(f"{path}.basis must be {expected_basis}")
        if anchor.get("unit") != expected_unit:
            errors.append(f"{path}.unit must be {expected_unit}")
        errors.extend(
            _source_id_errors(anchor.get("sourceIds"), f"{path}.sourceIds", source_by_id)
        )
        errors.extend(
            _source_id_errors(
                anchor.get("primarySourceIds"),
                f"{path}.primarySourceIds",
                source_by_id,
                require_primary=True,
            )
        )
        if isinstance(anchor.get("sourceIds"), list) and isinstance(
            anchor.get("primarySourceIds"), list
        ):
            if not set(anchor["primarySourceIds"]) <= set(anchor["sourceIds"]):
                errors.append(f"{path}.primarySourceIds must be a subset of sourceIds")
        if period_anchor:
            try:
                start = date.fromisoformat(str(anchor.get("periodStartDate")))
                end = date.fromisoformat(str(anchor.get("periodEndDate")))
                if end <= start:
                    errors.append(f"{path}.periodEndDate must follow periodStartDate")
                if (end - start).days < 350 or (end - start).days > 380:
                    errors.append(f"{path} must cover a reported twelve-month period")
                try:
                    market_date = date.fromisoformat(str(market_data_date))
                except (TypeError, ValueError):
                    market_date = None
                if market_date is not None and end > market_date:
                    errors.append(f"{path}.periodEndDate follows marketDataDate")
            except (TypeError, ValueError):
                errors.append(f"{path} period dates must be ISO dates")
    return errors


def valuation_ineligible_errors(
    value: Any,
    *,
    ticker: Any,
    research_date: Any,
    market_data_date: Any,
    source_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    if not isinstance(value, dict):
        return ["valuationModel must be an object"]
    errors: list[str] = []
    extras = set(value) - RESEARCH_ONLY_VALUATION_FIELDS
    missing = RESEARCH_ONLY_VALUATION_FIELDS - set(value)
    if extras:
        errors.append(
            "research-only valuationModel has forbidden valuation outputs: "
            f"{sorted(extras)}"
        )
    if missing:
        errors.append(
            f"research-only valuationModel is missing fields: {sorted(missing)}"
        )
    if value.get("status") != "valuation_ineligible":
        errors.append("valuationModel.status must be valuation_ineligible")
    current = value.get("currentPrice")
    if not _number(current) or float(current) <= 0:
        errors.append("valuationModel.currentPrice must be positive")
    errors.extend(
        reported_anchors_errors(
            value.get("reportedAnchors"),
            market_data_date=market_data_date,
            source_by_id=source_by_id,
        )
    )
    errors.extend(
        valuation_eligibility_errors(
            value.get("eligibility"),
            ticker=ticker,
            research_date=research_date,
            market_data_date=market_data_date,
            source_by_id=source_by_id,
        )
    )
    return errors


def validate_scenario_policy_v3(
    value: Any,
    *,
    sources: list[dict[str, Any]],
) -> list[str]:
    """Validate the issuer-adjusted V3 policy without weakening V2.

    V3 is a frozen relative-operating-income policy.  The validator checks the
    deterministic hashes, source resolution, issuer-adjusted reconciliation,
    and every scenario output rather than attempting to reinterpret the input
    through the older V2 builder.
    """

    if not isinstance(value, dict):
        return ["scenarioPolicy must be an object"]
    errors: list[str] = []

    def add(condition: bool, message: str) -> None:
        if not condition:
            errors.append(message)

    add(value.get("schemaVersion") == "scenario-policy-v3", "scenarioPolicy schemaVersion is invalid")
    inputs = value.get("inputs") if isinstance(value.get("inputs"), dict) else {}
    add(inputs.get("schemaVersion") == "scenario-policy-input-v3", "scenarioPolicy inputs schemaVersion is invalid")
    add(value.get("ticker") == inputs.get("ticker"), "scenarioPolicy ticker differs from inputs")
    add(value.get("asOfDate") == inputs.get("asOfDate"), "scenarioPolicy asOfDate differs from inputs")
    add(value.get("horizonMonths") == inputs.get("horizonMonths"), "scenarioPolicy horizon differs from inputs")
    add(inputs.get("forecastMode") == "issuer_adjusted_reported_trend", "scenarioPolicy V3 forecastMode is invalid")
    add(value.get("valuationDataQuality") == "complete", "scenarioPolicy V3 valuationDataQuality must be complete")
    add(value.get("inputSha256") == canonical_sha256(inputs), "scenarioPolicy inputSha256 does not recalculate")
    unsigned = copy.deepcopy(value)
    unsigned.pop("scenarioPolicySha256", None)
    add(value.get("scenarioPolicySha256") == canonical_sha256(unsigned), "scenarioPolicySha256 does not recalculate")

    source_by_id = {
        row.get("id"): row for row in sources if isinstance(row, dict) and row.get("id")
    }
    current_price_row = inputs.get("currentPrice") if isinstance(inputs.get("currentPrice"), dict) else {}
    add(_number(current_price_row.get("value")) and float(current_price_row.get("value", 0)) > 0, "scenarioPolicy current price must be positive")
    errors.extend(_source_id_errors(current_price_row.get("sourceIds"), "scenarioPolicy.inputs.currentPrice.sourceIds", source_by_id))
    errors.extend(_source_id_errors(current_price_row.get("primarySourceIds"), "scenarioPolicy.inputs.currentPrice.primarySourceIds", source_by_id, require_primary=True))

    anchors = inputs.get("anchors") if isinstance(inputs.get("anchors"), dict) else {}
    required_anchors = {
        "ltmRevenue",
        "priorLtmRevenue",
        "ltmOperatingIncome",
        "priorLtmOperatingIncome",
        "forwardRevenue",
        "forwardOperatingMargin",
        "dilutedShares",
    }
    add(required_anchors <= set(anchors), f"scenarioPolicy V3 anchors are missing {sorted(required_anchors - set(anchors))}")
    for name in sorted(required_anchors & set(anchors)):
        row = anchors.get(name) if isinstance(anchors.get(name), dict) else {}
        add(_number(row.get("value")), f"scenarioPolicy.inputs.anchors.{name}.value must be numeric")
        errors.extend(_source_id_errors(row.get("sourceIds"), f"scenarioPolicy.inputs.anchors.{name}.sourceIds", source_by_id))
        errors.extend(_source_id_errors(row.get("primarySourceIds"), f"scenarioPolicy.inputs.anchors.{name}.primarySourceIds", source_by_id, require_primary=True))

    definition_hash = inputs.get("adjustmentDefinitionSha256")
    diagnostics = value.get("diagnostics") if isinstance(value.get("diagnostics"), dict) else {}
    definition = diagnostics.get("adjustmentDefinition") if isinstance(diagnostics.get("adjustmentDefinition"), dict) else {}
    add(isinstance(definition_hash, str) and bool(HEX64_RE.fullmatch(definition_hash)), "scenarioPolicy adjustment definition hash is invalid")
    add(definition_hash == canonical_sha256(definition), "scenarioPolicy adjustment definition hash does not recalculate")
    add(diagnostics.get("adjustmentDefinitionSha256") == definition_hash, "scenarioPolicy diagnostic adjustment hash differs from inputs")

    period_rows = inputs.get("issuerAdjustedPeriods") if isinstance(inputs.get("issuerAdjustedPeriods"), list) else []
    periods: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(period_rows):
        if not isinstance(row, dict):
            errors.append(f"scenarioPolicy issuerAdjustedPeriods[{index}] must be an object")
            continue
        period_id = row.get("periodId")
        add(isinstance(period_id, str) and bool(period_id), f"scenarioPolicy issuerAdjustedPeriods[{index}].periodId is required")
        if isinstance(period_id, str) and period_id:
            add(period_id not in periods, f"scenarioPolicy issuerAdjustedPeriods contains duplicate {period_id}")
            periods[period_id] = row
        adjustments = row.get("adjustments") if isinstance(row.get("adjustments"), dict) else {}
        adjustment_total = 0.0
        for component in ("stock_based_compensation", "acquired_intangible_amortization", "restructuring"):
            component_row = adjustments.get(component) if isinstance(adjustments.get(component), dict) else {}
            amount = component_row.get("value")
            add(_number(amount), f"scenarioPolicy period {period_id or index} adjustment {component} must be numeric")
            if _number(amount):
                adjustment_total += float(amount)
            if component == "restructuring" and _number(amount) and float(amount) != 0:
                add(component_row.get("separatelyQuantified") is True, f"scenarioPolicy period {period_id or index} restructuring must be separately quantified")
        add(_number(row.get("revenue")), f"scenarioPolicy period {period_id or index} revenue must be numeric")
        add(_number(row.get("gaapOperatingIncome")), f"scenarioPolicy period {period_id or index} GAAP operating income must be numeric")
        add(_number(row.get("issuerAdjustedOperatingIncome")), f"scenarioPolicy period {period_id or index} adjusted operating income must be numeric")
        if _number(row.get("gaapOperatingIncome")) and _number(row.get("issuerAdjustedOperatingIncome")):
            add(_close(float(row["gaapOperatingIncome"]) + adjustment_total, row["issuerAdjustedOperatingIncome"]), f"scenarioPolicy period {period_id or index} adjusted operating income does not reconcile")
        errors.extend(_source_id_errors(row.get("sourceIds"), f"scenarioPolicy period {period_id or index}.sourceIds", source_by_id))
        errors.extend(_source_id_errors(row.get("primarySourceIds"), f"scenarioPolicy period {period_id or index}.primarySourceIds", source_by_id, require_primary=True))

    bridge_specs = inputs.get("issuerAdjustedBridges") if isinstance(inputs.get("issuerAdjustedBridges"), dict) else {}
    diagnostic_bridges = diagnostics.get("bridges") if isinstance(diagnostics.get("bridges"), dict) else {}
    for name in ("priorLtm", "currentLtm"):
        spec = bridge_specs.get(name) if isinstance(bridge_specs.get(name), dict) else {}
        bridge = diagnostic_bridges.get(name) if isinstance(diagnostic_bridges.get(name), dict) else {}
        fy = periods.get(spec.get("fiscalYearPeriodId"))
        current_ytd = periods.get(spec.get("currentYtdPeriodId"))
        prior_ytd = periods.get(spec.get("priorYtdPeriodId"))
        add(all(isinstance(row, dict) for row in (fy, current_ytd, prior_ytd)), f"scenarioPolicy {name} bridge has unresolved periods")
        if all(isinstance(row, dict) for row in (fy, current_ytd, prior_ytd)):
            for source_field, bridge_field in (("revenue", "revenue"), ("gaapOperatingIncome", "gaapOperatingIncome"), ("issuerAdjustedOperatingIncome", "issuerAdjustedOperatingIncome")):
                expected = float(fy[source_field]) + float(current_ytd[source_field]) - float(prior_ytd[source_field])
                add(_close(bridge.get(bridge_field), expected), f"scenarioPolicy {name}.{bridge_field} does not reconcile")
            expected_adjustments = {}
            for component in ("stock_based_compensation", "acquired_intangible_amortization", "restructuring"):
                expected_adjustments[component] = (
                    float(fy["adjustments"][component]["value"])
                    + float(current_ytd["adjustments"][component]["value"])
                    - float(prior_ytd["adjustments"][component]["value"])
                )
                add(_close((bridge.get("adjustments") or {}).get(component), expected_adjustments[component]), f"scenarioPolicy {name} adjustment {component} does not reconcile")
            adjustment_load = sum(expected_adjustments.values())
            add(_close(bridge.get("adjustmentLoad"), adjustment_load), f"scenarioPolicy {name} adjustment load does not reconcile")
            add(_close(bridge.get("issuerAdjustedOperatingIncome"), float(bridge.get("gaapOperatingIncome", 0)) + adjustment_load), f"scenarioPolicy {name} adjusted bridge does not reconcile")
            add(_close(bridge.get("reconciliationDifference"), 0), f"scenarioPolicy {name} reconciliation difference is nonzero")

    probability_policy = value.get("probabilityPolicy") if isinstance(value.get("probabilityPolicy"), dict) else {}
    sensitivity = value.get("sensitivityPolicy") if isinstance(value.get("sensitivityPolicy"), dict) else {}
    scenarios = value.get("scenarios") if isinstance(value.get("scenarios"), list) else []
    add({row.get("id") for row in scenarios if isinstance(row, dict)} == {"bear", "base", "bull"}, "scenarioPolicy V3 scenarios must be bear/base/bull")
    current_price = current_price_row.get("value")
    forward_revenue = (anchors.get("forwardRevenue") or {}).get("value")
    forward_margin = (anchors.get("forwardOperatingMargin") or {}).get("value")
    ltm_revenue = (anchors.get("ltmRevenue") or {}).get("value")
    ltm_operating_income = (anchors.get("ltmOperatingIncome") or {}).get("value")
    reported_shares = (anchors.get("dilutedShares") or {}).get("value")
    if all(_number(item) for item in (current_price, forward_revenue, forward_margin, ltm_revenue, ltm_operating_income, reported_shares)):
        for row in scenarios:
            if not isinstance(row, dict):
                continue
            identifier = row.get("id")
            settings = sensitivity.get(identifier) if isinstance(sensitivity.get(identifier), dict) else {}
            if not all(_number(settings.get(field)) for field in ("revenueMultiplier", "marginDelta", "relativeValuationFactor")):
                errors.append(f"scenarioPolicy sensitivity {identifier} is incomplete")
                continue
            revenue = float(forward_revenue) * float(settings["revenueMultiplier"])
            margin = float(forward_margin) + float(settings["marginDelta"])
            operating_income = revenue * margin
            operating_index = operating_income / float(ltm_operating_income)
            incremental = float(row.get("incrementalContingentShares", 0)) if _number(row.get("incrementalContingentShares", 0)) else 0.0
            diluted_shares = float(reported_shares) + incremental
            dilution_factor = float(reported_shares) / diluted_shares
            pre_dilution_target = float(current_price) * operating_index * float(settings["relativeValuationFactor"])
            target = pre_dilution_target * dilution_factor
            expected = {
                "probability": probability_policy.get(identifier),
                "revenue": revenue,
                "revenueGrowth": revenue / float(ltm_revenue) - 1,
                "operatingMargin": margin,
                "operatingIncome": operating_income,
                "operatingIncomeIndex": operating_index,
                "relativeValuationFactor": settings["relativeValuationFactor"],
                "reportedDilutedShares": reported_shares,
                "dilutedShares": diluted_shares,
                "dilutionFactor": dilution_factor,
                "preDilutionTargetPrice": pre_dilution_target,
                "targetPrice": target,
                "return": target / float(current_price) - 1,
                "equityValueIndex": operating_index * float(settings["relativeValuationFactor"]) * dilution_factor,
            }
            for field, expected_value in expected.items():
                add(_close(row.get(field), expected_value), f"scenarioPolicy {identifier}.{field} does not recalculate")
    return errors


def listed_instrument_errors(
    value: Any,
    *,
    ticker: Any,
    source_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    """Validate listed-security identity and its source chain."""

    if not isinstance(value, dict):
        return ["listedInstrument must be an object"]
    errors: list[str] = []
    allowed = {
        "instrumentId",
        "ticker",
        "exchange",
        "listing",
        "instrumentType",
        "tradingCurrency",
        "underlyingSecurity",
        "depositaryRatio",
        "sourceIds",
        "primarySourceIds",
    }
    extras = set(value) - allowed
    if extras:
        errors.append(f"listedInstrument has unsupported fields: {sorted(extras)}")
    for field in (
        "instrumentId",
        "ticker",
        "exchange",
        "listing",
        "tradingCurrency",
        "underlyingSecurity",
    ):
        if not isinstance(value.get(field), str) or not value[field].strip():
            errors.append(f"listedInstrument.{field} must be a nonblank string")
    if value.get("ticker") != ticker:
        errors.append("listedInstrument.ticker differs from canonical ticker")
    if value.get("instrumentType") not in {"common_stock", "adr"}:
        errors.append("listedInstrument.instrumentType must be common_stock or adr")
    source_ids = value.get("sourceIds")
    primary_ids = value.get("primarySourceIds")
    errors.extend(
        _source_id_errors(source_ids, "listedInstrument.sourceIds", source_by_id)
    )
    errors.extend(
        _source_id_errors(
            primary_ids,
            "listedInstrument.primarySourceIds",
            source_by_id,
            require_primary=True,
        )
    )
    if isinstance(source_ids, list) and isinstance(primary_ids, list):
        if not set(primary_ids) <= set(source_ids):
            errors.append(
                "listedInstrument.primarySourceIds must be a subset of sourceIds"
            )
    ratio = value.get("depositaryRatio")
    if ratio is not None:
        if not isinstance(ratio, dict):
            errors.append("listedInstrument.depositaryRatio must be an object")
        else:
            allowed_ratio = {
                "adrShares",
                "underlyingShares",
                "sourceIds",
                "primarySourceIds",
            }
            ratio_extras = set(ratio) - allowed_ratio
            if ratio_extras:
                errors.append(
                    "listedInstrument.depositaryRatio has unsupported fields: "
                    f"{sorted(ratio_extras)}"
                )
            for field in ("adrShares", "underlyingShares"):
                if not _number(ratio.get(field)) or float(ratio[field]) <= 0:
                    errors.append(
                        f"listedInstrument.depositaryRatio.{field} must be positive"
                    )
            ratio_sources = ratio.get("sourceIds")
            ratio_primary = ratio.get("primarySourceIds")
            errors.extend(
                _source_id_errors(
                    ratio_sources,
                    "listedInstrument.depositaryRatio.sourceIds",
                    source_by_id,
                )
            )
            errors.extend(
                _source_id_errors(
                    ratio_primary,
                    "listedInstrument.depositaryRatio.primarySourceIds",
                    source_by_id,
                    require_primary=True,
                )
            )
            if isinstance(ratio_sources, list) and isinstance(ratio_primary, list):
                if not set(ratio_primary) <= set(ratio_sources):
                    errors.append(
                        "listedInstrument.depositaryRatio.primarySourceIds must be a subset of sourceIds"
                    )
    return errors


def _normalize_listed_instrument(
    raw: Any,
    *,
    ticker: str,
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    value = copy.deepcopy(_object(raw, "listedInstrument"))
    for field in (
        "instrumentId",
        "ticker",
        "exchange",
        "listing",
        "instrumentType",
        "tradingCurrency",
        "underlyingSecurity",
    ):
        if isinstance(value.get(field), str):
            value[field] = value[field].strip()
    source_by_id = {
        row.get("id"): row
        for row in sources
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    errors = listed_instrument_errors(
        value, ticker=ticker, source_by_id=source_by_id
    )
    if errors:
        raise CanonicalPacketError("; ".join(errors))
    return value


def financial_history_errors(
    value: Any,
    *,
    scenario_policy: Any = None,
    reported_anchors: Any = None,
    source_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    """Validate six-column reported history and LTM policy reconciliation."""

    if not isinstance(value, dict):
        return ["financialHistory must be an object"]
    errors: list[str] = []
    extras = set(value) - {"headers", "valuesByMetric", "sourceIds", "notes"}
    if extras:
        errors.append(f"financialHistory has unsupported fields: {sorted(extras)}")
    headers = value.get("headers")
    if not (
        isinstance(headers, list)
        and len(headers) == 6
        and all(isinstance(item, str) and item.strip() for item in headers)
    ):
        errors.append("financialHistory.headers must contain exactly six nonblank strings")
        ltm_indexes: list[int] = []
    else:
        ltm_indexes = [
            index for index, header in enumerate(headers) if header.strip().casefold() == "ltm"
        ]
        if len(ltm_indexes) != 1:
            errors.append("financialHistory.headers must contain exactly one LTM column")

    values = value.get("valuesByMetric")
    source_map = value.get("sourceIds")
    notes = value.get("notes", {})
    if not isinstance(values, dict):
        errors.append("financialHistory.valuesByMetric must be an object")
        values = {}
    if not isinstance(source_map, dict):
        errors.append("financialHistory.sourceIds must be an object")
        source_map = {}
    if not isinstance(notes, dict):
        errors.append("financialHistory.notes must be an object when supplied")
        notes = {}
    allowed_metrics = set(FINANCIAL_HISTORY_METRICS)
    unsupported = (set(values) | set(source_map) | set(notes)) - allowed_metrics
    if unsupported:
        errors.append(
            "financialHistory contains unsupported metrics "
            f"{sorted(unsupported)}; producer-supplied FCF is forbidden"
        )
    missing = REQUIRED_FINANCIAL_HISTORY_METRICS - set(values)
    if missing:
        errors.append(
            f"financialHistory.valuesByMetric is missing required metrics: {sorted(missing)}"
        )
    if set(source_map) != set(values):
        errors.append(
            "financialHistory.sourceIds must have exactly the same metric keys as valuesByMetric"
        )
    if not set(notes) <= set(values):
        errors.append("financialHistory.notes contains a metric absent from valuesByMetric")
    for metric, row in values.items():
        if not isinstance(row, list) or len(row) != 6:
            errors.append(f"financialHistory.valuesByMetric[{metric!r}] must contain exactly six values")
            continue
        if any(item is not None and not _number(item) for item in row):
            errors.append(
                f"financialHistory.valuesByMetric[{metric!r}] must contain only finite numbers or null"
            )
        if not any(_number(item) for item in row):
            errors.append(
                f"financialHistory.valuesByMetric[{metric!r}] must contain at least one numeric value"
            )
        errors.extend(
            _source_id_errors(
                source_map.get(metric),
                f"financialHistory.sourceIds[{metric!r}]",
                source_by_id,
            )
        )
    for metric, note in notes.items():
        if not isinstance(note, str):
            errors.append(f"financialHistory.notes[{metric!r}] must be a string")

    if isinstance(reported_anchors, dict):
        anchors = reported_anchors
        anchor_owner = "reportedAnchors"
    else:
        anchors = _scenario_policy_anchors(scenario_policy)
        anchor_owner = "scenarioPolicy"
    if len(ltm_indexes) == 1 and isinstance(anchors, dict):
        ltm_index = ltm_indexes[0]
        reconciliations = {
            "Revenue ($mm)": ("ltmRevenue", None),
            "Operating Income ($mm)": (
                "ltmOperatingIncome",
                "gaapOperatingIncome"
                if isinstance(scenario_policy, dict)
                and scenario_policy.get("schemaVersion") == "scenario-policy-v3"
                else None,
            ),
        }
        if _is_preprofit_policy(scenario_policy):
            reconciliations.update(
                {
                    "Gross Profit ($mm)": ("ltmGrossProfit", None),
                    "Operating Cash Flow ($mm)": ("ltmOperatingCashFlow", None),
                    "Capex ($mm)": ("ltmCashCapex", None),
                    "Cash & Equivalents ($mm)": ("cashAndEquivalents", None),
                    "Total Debt ($mm)": ("totalDebt", None),
                }
            )
            missing_preprofit_metrics = sorted(set(reconciliations) - set(values))
            if missing_preprofit_metrics:
                errors.append(
                    "pre-profit V4/V5 financialHistory is missing required reconciled metrics: "
                    f"{missing_preprofit_metrics}"
                )
        else:
            reconciliations["Diluted Shares (mm)"] = ("dilutedShares", None)
        for metric, (anchor_name, diagnostic_field) in reconciliations.items():
            row = values.get(metric)
            anchor = anchors.get(anchor_name)
            ltm_value = row[ltm_index] if isinstance(row, list) and len(row) == 6 else None
            if diagnostic_field:
                anchor_value = (
                    scenario_policy.get("diagnostics", {})
                    .get("bridges", {})
                    .get("currentLtm", {})
                    .get(diagnostic_field)
                )
            else:
                anchor_value = anchor.get("value") if isinstance(anchor, dict) else None
            if not _close(ltm_value, anchor_value):
                errors.append(
                    f"financialHistory LTM {metric} differs from {anchor_owner} {anchor_name}"
                )
            history_sources = source_map.get(metric)
            anchor_sources = anchor.get("sourceIds") if isinstance(anchor, dict) else None
            if not (
                isinstance(history_sources, list)
                and isinstance(anchor_sources, list)
                and set(anchor_sources) <= set(history_sources)
            ):
                errors.append(
                    f"financialHistory {metric} source support differs from {anchor_owner} {anchor_name}"
                )
    return errors


def _normalize_financial_history(
    raw: Any,
    *,
    scenario_policy: dict[str, Any] | None = None,
    reported_anchors: dict[str, Any] | None = None,
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    value = copy.deepcopy(_object(raw, "financialHistory"))
    source_by_id = {
        row.get("id"): row
        for row in sources
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    errors = financial_history_errors(
        value,
        scenario_policy=scenario_policy,
        reported_anchors=reported_anchors,
        source_by_id=source_by_id,
    )
    if errors:
        raise CanonicalPacketError("; ".join(errors))
    return value


def prior_setup_backtest_errors(
    value: Any,
    *,
    ticker: Any,
    research_date: Any,
    listed_instrument: Any,
    source_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    """Validate empirical prior-setup identity, completeness, and arithmetic."""

    if not isinstance(value, dict):
        return ["priorSetupBacktest must be an object"]
    errors: list[str] = []
    allowed = {
        "required",
        "applicabilityReason",
        "sourceId",
        "securityInstrumentId",
        "securityTicker",
        "benchmarkTicker",
        "asOfDate",
        "landingDate",
        "asOfPrice",
        "landingPrice",
        "benchmarkStartPrice",
        "benchmarkEndPrice",
        "actualReturn",
        "benchmarkReturn",
        "relativeReturn",
        "knownFactsAtAsOfDate",
        "reconstructedRecommendation",
        "reconstructedSizing",
        "reconstructed2xGate",
        "reconstructed2xRequiredPrice",
        "reconstructedEventSetup",
        "reconstructedTechnicalSetup",
        "scorecard",
        "alternateBenchmarkTicker",
        "alternateBenchmarkStartPrice",
        "alternateBenchmarkEndPrice",
        "alternateBenchmarkReturn",
        "scenarioHit",
        "missType",
        "learning",
        "dataQuality",
        "notes",
    }
    extras = set(value) - allowed
    if extras:
        errors.append(f"priorSetupBacktest has unsupported fields: {sorted(extras)}")
    if not isinstance(value.get("required"), bool):
        errors.append("priorSetupBacktest.required must be boolean")
    for field in ("applicabilityReason", "sourceId"):
        if not isinstance(value.get(field), str) or not value[field].strip():
            errors.append(f"priorSetupBacktest.{field} must be a nonblank string")
    source_id = value.get("sourceId")
    if isinstance(source_id, str) and source_id and source_id not in source_by_id:
        errors.append(f"priorSetupBacktest.sourceId contains unresolved source {source_id}")
    if value.get("required") is not True:
        return errors

    required_strings = (
        "securityInstrumentId",
        "securityTicker",
        "benchmarkTicker",
        "asOfDate",
        "landingDate",
        "knownFactsAtAsOfDate",
        "reconstructedRecommendation",
        "reconstructedSizing",
        "reconstructed2xGate",
        "reconstructedEventSetup",
        "reconstructedTechnicalSetup",
    )
    for field in required_strings:
        if not isinstance(value.get(field), str) or not value[field].strip():
            errors.append(f"priorSetupBacktest.{field} must be a nonblank string when required")
    instrument_id = (
        listed_instrument.get("instrumentId")
        if isinstance(listed_instrument, dict)
        else None
    )
    if value.get("securityInstrumentId") != instrument_id:
        errors.append(
            "priorSetupBacktest.securityInstrumentId differs from listedInstrument"
        )
    if value.get("securityTicker") != ticker:
        errors.append("priorSetupBacktest.securityTicker differs from canonical ticker")
    if not re.fullmatch(r"^[A-Z][A-Z0-9.-]{0,11}$", str(value.get("benchmarkTicker", ""))):
        errors.append("priorSetupBacktest.benchmarkTicker is invalid")

    positive_fields = (
        "asOfPrice",
        "landingPrice",
        "benchmarkStartPrice",
        "benchmarkEndPrice",
    )
    for field in positive_fields:
        if not _number(value.get(field)) or float(value[field]) <= 0:
            errors.append(f"priorSetupBacktest.{field} must be a positive number when required")
    for field in ("actualReturn", "benchmarkReturn", "relativeReturn"):
        if not _number(value.get(field)):
            errors.append(f"priorSetupBacktest.{field} must be numeric when required")

    as_of: date | None = None
    landing: date | None = None
    research: date | None = None
    try:
        as_of = date.fromisoformat(str(value.get("asOfDate")))
    except ValueError:
        errors.append("priorSetupBacktest.asOfDate must be an ISO date")
    try:
        landing = date.fromisoformat(str(value.get("landingDate")))
    except ValueError:
        errors.append("priorSetupBacktest.landingDate must be an ISO date")
    try:
        research = date.fromisoformat(str(research_date))
    except ValueError:
        errors.append("researchDate must be an ISO date for priorSetupBacktest")
    if as_of and landing:
        if not as_of < landing:
            errors.append("priorSetupBacktest.asOfDate must precede landingDate")
    if landing and research and landing > research:
        errors.append("priorSetupBacktest.landingDate cannot be after researchDate")

    if all(_number(value.get(field)) for field in positive_fields):
        actual = float(value["landingPrice"]) / float(value["asOfPrice"]) - 1
        benchmark = (
            float(value["benchmarkEndPrice"])
            / float(value["benchmarkStartPrice"])
            - 1
        )
        relative = actual - benchmark
        if not _close(value.get("actualReturn"), actual):
            errors.append("priorSetupBacktest.actualReturn does not recalculate")
        if not _close(value.get("benchmarkReturn"), benchmark):
            errors.append("priorSetupBacktest.benchmarkReturn does not recalculate")
        if not _close(value.get("relativeReturn"), relative):
            errors.append("priorSetupBacktest.relativeReturn does not recalculate")

    scorecard = value.get("scorecard")
    if not isinstance(scorecard, dict):
        errors.append("priorSetupBacktest.scorecard must be an object when required")
    else:
        extras = set(scorecard) - {*BACKTEST_SCORE_FIELDS, "notes"}
        if extras:
            errors.append(
                f"priorSetupBacktest.scorecard has unsupported fields: {sorted(extras)}"
            )
        for field in BACKTEST_SCORE_FIELDS:
            if scorecard.get(field) not in BACKTEST_SCORE_VALUES:
                errors.append(
                    f"priorSetupBacktest.scorecard.{field} is invalid"
                )
        if "notes" in scorecard and not isinstance(scorecard.get("notes"), str):
            errors.append("priorSetupBacktest.scorecard.notes must be a string")
    return errors


def _normalize_prior_setup_backtest(
    raw: Any,
    *,
    ticker: str,
    research_date: str,
    listed_instrument: dict[str, Any],
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    value = copy.deepcopy(_object(raw, "priorSetupBacktest"))
    for field, field_value in list(value.items()):
        if isinstance(field_value, str):
            value[field] = field_value.strip()
    source_by_id = {
        row.get("id"): row
        for row in sources
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    errors = prior_setup_backtest_errors(
        value,
        ticker=ticker,
        research_date=research_date,
        listed_instrument=listed_instrument,
        source_by_id=source_by_id,
    )
    if errors:
        raise CanonicalPacketError("; ".join(errors))
    return value


def _normalize_claims(raw_claims: Any, manifest: dict[str, Any] | None) -> list[dict[str, Any]]:
    raw_rows = _array(raw_claims, "contextClaims")
    manifest_rows = _manifest_value(manifest, "claims")
    manifest_rows = manifest_rows if isinstance(manifest_rows, list) else []
    manifest_by_id = {
        row.get("claimId"): row
        for row in manifest_rows
        if isinstance(row, dict) and row.get("claimId")
    }
    if manifest_by_id and {row.get("claimId") for row in raw_rows if isinstance(row, dict)} != set(manifest_by_id):
        raise CanonicalPacketError("contextClaims and manifest.claims have different claim IDs")
    result: list[dict[str, Any]] = []
    for index, value in enumerate(raw_rows):
        row = copy.deepcopy(_object(value, f"contextClaims[{index}]"))
        claim_id = row.get("claimId")
        manifest_row = manifest_by_id.get(claim_id, {})
        status = _coalesce(
            f"contextClaims[{index}].status",
            row.get("status"),
            row.get("epistemicStatus"),
            required=True,
        )
        if status not in ALLOWED_CLAIM_STATUS:
            raise CanonicalPacketError(f"contextClaims[{index}].status is invalid")
        for field in ("claim", "sourceIds", "primarySourceIds"):
            row[field] = _coalesce(
                f"contextClaims[{index}].{field}",
                row.get(field),
                manifest_row.get(field),
            )
        if "material" in manifest_row:
            row["material"] = _coalesce(
                f"contextClaims[{index}].material", row.get("material"), manifest_row.get("material")
            )
        row.pop("epistemicStatus", None)
        row["status"] = status
        boundary_errors = context_boundary_errors(row, f"contextClaims[{index}]")
        if boundary_errors:
            raise CanonicalPacketError("; ".join(boundary_errors))
        result.append(row)
    return result


def _normalize_bridges(
    proposals: Any,
    legacy_review: Any,
    manifest: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw_proposal_rows = _array(proposals, "contextBridges")
    proposal_rows: list[dict[str, Any]] = []
    proposal_ids: set[str] = set()
    for index, value in enumerate(raw_proposal_rows):
        row = copy.deepcopy(_object(value, f"contextBridges[{index}]"))
        bridge_id = row.get("bridgeId")
        if not isinstance(bridge_id, str) or not bridge_id:
            raise CanonicalPacketError(f"contextBridges[{index}].bridgeId is required")
        if bridge_id in proposal_ids:
            raise CanonicalPacketError(f"duplicate proposed bridge id: {bridge_id}")
        proposal_ids.add(bridge_id)
        if "destination" in row:
            row["destination"] = _normalize_controlled_token(row.get("destination"))
        if "target" in row:
            row["target"] = normalize_bridge_target(row.get("destination"), row.get("target"))
        boundary_errors = context_boundary_errors(row, f"contextBridges[{index}]")
        if boundary_errors:
            raise CanonicalPacketError("; ".join(boundary_errors))
        proposal_rows.append(row)
    proposal_by_id = {
        row.get("bridgeId"): copy.deepcopy(row)
        for row in proposal_rows
        if isinstance(row, dict) and row.get("bridgeId")
    }
    if isinstance(legacy_review, list):
        review_rows = legacy_review
    else:
        manifest_rows = _manifest_value(manifest, "bridgeDecisions")
        review_rows = manifest_rows if isinstance(manifest_rows, list) else []
    if isinstance(legacy_review, list) and manifest is not None:
        manifest_rows = _manifest_value(manifest, "bridgeDecisions")
        if isinstance(manifest_rows, list) and legacy_review != manifest_rows:
            raise CanonicalPacketError("bridgeReview and manifest.bridgeDecisions differ")
    if not review_rows:
        # A packet already using the normalized contract stores reviewed rows in
        # contextBridges and technical hashes in technicalIndependence.
        if all(
            isinstance(row, dict)
            and row.get("status") in ALLOWED_BRIDGE_STATUS
            and row.get("changeType") in ALLOWED_CHANGE_TYPE
            for row in proposal_rows
        ):
            normalized_rows: list[dict[str, Any]] = []
            for row in proposal_rows:
                normalized_row = copy.deepcopy(row)
                normalized_row["destination"] = _normalize_controlled_token(
                    normalized_row.get("destination")
                )
                normalized_row["target"] = normalize_bridge_target(
                    normalized_row.get("destination"), normalized_row.get("target")
                )
                normalized_row["changeType"] = _normalize_controlled_token(
                    normalized_row.get("changeType")
                )
                expected_stability_key = derive_bridge_stability_key(
                    normalized_row["destination"],
                    normalized_row["target"],
                    normalized_row["changeType"],
                )
                supplied_stability_key = normalized_row.get("stabilityKey")
                if (
                    supplied_stability_key is not None
                    and supplied_stability_key != expected_stability_key
                ):
                    raise CanonicalPacketError(
                        f"bridge {normalized_row.get('bridgeId')}.stabilityKey conflicts with deterministic derivation"
                    )
                normalized_row["stabilityKey"] = expected_stability_key
                normalized_rows.append(normalized_row)
            return normalized_rows, []
        raise CanonicalPacketError("reviewed bridge decisions are required")
    reviewed: list[dict[str, Any]] = []
    for index, value in enumerate(review_rows):
        review = copy.deepcopy(_object(value, f"bridgeDecisions[{index}]"))
        bridge_id = review.get("bridgeId")
        if not isinstance(bridge_id, str) or not bridge_id:
            raise CanonicalPacketError(f"bridgeDecisions[{index}].bridgeId is required")
        proposal = proposal_by_id.get(bridge_id, {})
        row = copy.deepcopy(proposal)
        for key, value in review.items():
            # Independent review is allowed to sharpen rationale,
            # counterevidence, falsifiers, and double-count controls. It may not
            # silently review a different claim, destination, or target under
            # the same stable bridge ID.
            conflict = key in row and row[key] != value and key in {"claimId", "destination", "target"}
            if key == "target" and conflict:
                conflict = normalize_bridge_target(row.get("destination"), row[key]) != normalize_bridge_target(
                    review.get("destination", row.get("destination")), value
                )
            if conflict:
                raise CanonicalPacketError(
                    f"bridge {bridge_id}.{key} conflicts between proposal and independent review"
                )
            row[key] = copy.deepcopy(value)
        row["status"] = review.get("status")
        row["changeType"] = _coalesce(
            f"bridge {bridge_id}.changeType", review.get("changeType"), review.get("applicationType")
        )
        row.pop("applicationType", None)
        row["destination"] = _normalize_controlled_token(row.get("destination"))
        row["target"] = normalize_bridge_target(row.get("destination"), row.get("target"))
        row["changeType"] = _normalize_controlled_token(row.get("changeType"))
        expected_stability_key = derive_bridge_stability_key(
            row["destination"], row["target"], row["changeType"]
        )
        supplied_stability_key = _coalesce(
            f"bridge {bridge_id}.stabilityKey",
            proposal.get("stabilityKey"),
            review.get("stabilityKey"),
            required=False,
        )
        if supplied_stability_key is not None and supplied_stability_key != expected_stability_key:
            raise CanonicalPacketError(
                f"bridge {bridge_id}.stabilityKey conflicts with deterministic derivation"
            )
        row["stabilityKey"] = expected_stability_key
        boundary_errors = context_boundary_errors(row, f"bridgeDecisions[{index}]")
        if boundary_errors:
            raise CanonicalPacketError("; ".join(boundary_errors))
        reviewed.append(row)
    return reviewed, copy.deepcopy(proposal_rows)


def _normalize_scenarios(raw: Any, current_price: float) -> list[dict[str, Any]]:
    rows = _array(raw, "valuationModel.scenarios")
    if len(rows) != 3:
        raise CanonicalPacketError("valuationModel.scenarios must contain exactly bear/base/bull")
    result: list[dict[str, Any]] = []
    for index, value in enumerate(rows):
        row = copy.deepcopy(_object(value, f"valuationModel.scenarios[{index}]"))
        identifier = _coalesce_scenario_id(
            f"valuationModel.scenarios[{index}].id", row.get("id"), row.get("scenarioId")
        )
        probability = row.get("probability")
        target = row.get("targetPrice")
        if not (_number(probability) and _number(target)):
            raise CanonicalPacketError(f"valuationModel.scenarios[{index}] requires numeric probability/targetPrice")
        computed_return = float(target) / current_price - 1
        if row.get("return") is not None and not _close(row.get("return"), computed_return):
            raise CanonicalPacketError(f"valuationModel.scenarios[{index}].return conflicts with recalculation")
        row.pop("scenarioId", None)
        row["id"] = identifier
        row["return"] = computed_return
        result.append(row)
    if {row["id"] for row in result} != {"bear", "base", "bull"}:
        raise CanonicalPacketError("valuationModel.scenarios must contain unique bear/base/bull IDs")
    return sorted(result, key=lambda row: {"bear": 0, "base": 1, "bull": 2}[row["id"]])


def _validate_or_set_derived(container: dict[str, Any], key: str, value: float, path: str) -> None:
    if key in container and container[key] is not None and not _close(container[key], value):
        raise CanonicalPacketError(f"{path}.{key} conflicts with deterministic recalculation")
    container[key] = value


def _normalize_valuation_ineligible(
    raw: Any,
    decision: dict[str, Any],
    *,
    ticker: str,
    research_date: str,
    market_data_date: str,
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    valuation = copy.deepcopy(_object(raw, "valuationModel"))
    current = _coalesce(
        "valuationModel.currentPrice",
        valuation.get("currentPrice"),
        decision.get("currentPrice"),
    )
    if not _number(current) or float(current) <= 0:
        raise CanonicalPacketError("valuationModel.currentPrice must be positive")
    valuation["currentPrice"] = float(current)
    valuation["eligibility"] = _normalize_valuation_eligibility(
        valuation.get("eligibility"),
        ticker=ticker,
        research_date=research_date,
        market_data_date=market_data_date,
        sources=sources,
    )
    source_by_id = {
        row.get("id"): row
        for row in sources
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    errors = valuation_ineligible_errors(
        valuation,
        ticker=ticker,
        research_date=research_date,
        market_data_date=market_data_date,
        source_by_id=source_by_id,
    )
    if errors:
        raise CanonicalPacketError("; ".join(errors))
    return valuation


def _normalize_valuation(
    raw: Any,
    decision: dict[str, Any],
    *,
    sources: list[dict[str, Any]],
    ticker: str | None = None,
    market_data_date: str | None = None,
    instrument_id: str | None = None,
) -> dict[str, Any]:
    valuation = copy.deepcopy(_object(raw, "valuationModel"))
    scenario_policy = copy.deepcopy(
        _object(valuation.get("scenarioPolicy"), "valuationModel.scenarioPolicy")
    )
    is_v3_policy = scenario_policy.get("schemaVersion") == "scenario-policy-v3"
    policy_errors = (
        validate_scenario_policy_v3(scenario_policy, sources=sources)
        if is_v3_policy
        else validate_valuation_policy(scenario_policy, sources=sources)
    )
    if policy_errors:
        raise CanonicalPacketError("; ".join(policy_errors))
    if not is_v3_policy:
        try:
            scenario_policy = build_valuation_policy(
                scenario_policy["inputs"], sources=sources
            )
        except (ValuationPolicyDispatchError, ValueError) as exc:
            raise CanonicalPacketError(str(exc)) from exc
    if ticker is not None and scenario_policy.get("ticker") != ticker:
        raise CanonicalPacketError(
            "scenarioPolicy ticker differs from canonical ticker"
        )
    if (
        market_data_date is not None
        and scenario_policy.get("asOfDate") != market_data_date
    ):
        raise CanonicalPacketError(
            "scenarioPolicy asOfDate differs from marketDataDate"
        )
    if (
        _is_preprofit_policy(scenario_policy)
        and instrument_id is not None
        and scenario_policy.get("instrumentId") != instrument_id
    ):
        raise CanonicalPacketError(
            "scenarioPolicy instrumentId differs from listedInstrument"
        )
    policy_anchors = _scenario_policy_anchors(scenario_policy)
    latest_revenue = float(policy_anchors["ltmRevenue"]["value"])
    _validate_or_set_derived(
        valuation, "latestRevenue", latest_revenue, "valuationModel"
    )
    supplied_horizon = valuation.get("horizonMonths")
    if supplied_horizon is not None and supplied_horizon != scenario_policy["horizonMonths"]:
        raise CanonicalPacketError(
            "valuationModel.horizonMonths conflicts with deterministic scenarioPolicy"
        )
    valuation["horizonMonths"] = scenario_policy["horizonMonths"]
    supplied_method = valuation.get("method")
    if supplied_method is not None and supplied_method != scenario_policy["methodVersion"]:
        raise CanonicalPacketError(
            "valuationModel.method conflicts with deterministic scenarioPolicy"
        )
    valuation["method"] = scenario_policy["methodVersion"]
    policy_current = _scenario_policy_current_price(scenario_policy)
    current_price = _coalesce(
        "valuationModel.currentPrice",
        valuation.get("currentPrice"),
        decision.get("currentPrice"),
        policy_current,
    )
    if not _number(current_price) or float(current_price) <= 0:
        raise CanonicalPacketError("valuationModel.currentPrice must be positive")
    current_price = float(current_price)
    raw_scenarios = valuation.get("scenarios", scenario_policy["scenarios"])
    scenarios = _normalize_scenarios(raw_scenarios, current_price)
    if scenarios != scenario_policy["scenarios"]:
        raise CanonicalPacketError(
            "valuationModel.scenarios conflict with deterministic scenarioPolicy construction"
        )
    probability_sum = sum(float(row["probability"]) for row in scenarios)
    if not _close(probability_sum, 1.0):
        raise CanonicalPacketError("valuationModel scenario probabilities do not sum to one")
    expected_target = sum(float(row["probability"]) * float(row["targetPrice"]) for row in scenarios)
    expected_return = expected_target / current_price - 1
    probability_loss = sum(
        float(row["probability"]) for row in scenarios if float(row["targetPrice"]) < current_price
    )
    weighted_loss = sum(
        float(row["probability"]) * (1 - float(row["targetPrice"]) / current_price)
        for row in scenarios
        if float(row["targetPrice"]) < current_price
    )
    conditional_loss = weighted_loss / probability_loss if probability_loss else 0.0
    valuation["currentPrice"] = current_price
    valuation["scenarioPolicy"] = scenario_policy
    if _is_preprofit_policy(scenario_policy):
        expected_policy_identity = _preprofit_policy_identity(scenario_policy)
        supplied_policy_identity = valuation.get("policy")
        if supplied_policy_identity is not None:
            if not isinstance(supplied_policy_identity, dict):
                raise CanonicalPacketError("valuationModel.policy must be an object")
            if set(supplied_policy_identity) != PREPROFIT_POLICY_IDENTITY_FIELDS:
                raise CanonicalPacketError(
                    "valuationModel.policy requires the exact V4/V5 policy identity fields"
                )
            if supplied_policy_identity != expected_policy_identity:
                raise CanonicalPacketError(
                    "valuationModel.policy conflicts with deterministic scenarioPolicy identity"
                )
        valuation["policy"] = expected_policy_identity
    elif "policy" in valuation:
        raise CanonicalPacketError(
            "valuationModel.policy is only supported for scenario-policy-v4/v5"
        )
    valuation["scenarios"] = scenarios
    _validate_or_set_derived(valuation, "expectedTarget", expected_target, "valuationModel")
    existing_expected = valuation.get("decisionMath", {}).get("expectedReturn") if isinstance(valuation.get("decisionMath"), dict) else None
    if existing_expected is not None and not _close(existing_expected, expected_return):
        raise CanonicalPacketError("valuationModel.decisionMath.expectedReturn conflicts with recalculation")
    _validate_or_set_derived(valuation, "expectedReturn", expected_return, "valuationModel")
    _validate_or_set_derived(valuation, "probabilityOfLoss", probability_loss, "valuationModel")
    _validate_or_set_derived(valuation, "conditionalExpectedLoss", conditional_loss, "valuationModel")
    qualifying = sum(
        float(row["probability"]) for row in scenarios if float(row["targetPrice"]) >= 2 * current_price
    )
    existing_two_x = valuation.get("twoX") if isinstance(valuation.get("twoX"), dict) else {}
    try:
        verdict = derive_two_x_verdict(current_price, scenarios)
    except DecisionPolicyError as exc:
        raise CanonicalPacketError(str(exc)) from exc
    for path, supplied in (
        ("valuationModel.twoX.verdict", existing_two_x.get("verdict")),
        ("decision.twoXVerdict", decision.get("twoXVerdict")),
    ):
        if supplied is not None and supplied != verdict:
            raise CanonicalPacketError(f"{path} conflicts with deterministic 2x verdict {verdict}")
    required_price = 2 * current_price
    for key, computed in (("qualifyingProbability", qualifying), ("requiredPrice", required_price)):
        if key in existing_two_x and not _close(existing_two_x[key], computed):
            raise CanonicalPacketError(f"valuationModel.twoX.{key} conflicts with recalculation")
    if valuation.get("twoXRequiredPrice") is not None and not _close(valuation["twoXRequiredPrice"], required_price):
        raise CanonicalPacketError("valuationModel.twoXRequiredPrice conflicts with recalculation")
    valuation.pop("twoXRequiredPrice", None)
    valuation["twoX"] = {
        **copy.deepcopy(existing_two_x),
        "verdict": verdict,
        "qualifyingProbability": qualifying,
        "requiredPrice": required_price,
    }
    try:
        required_return, maximum_loss = decision_hurdles_for_scenario_policy(
            scenario_policy
        )
        entry_policy = derive_valuation_entry_policy(
            data_quality=scenario_policy["valuationDataQuality"],
            scenarios=scenarios,
            required_expected_return=required_return,
            maximum_loss_probability=maximum_loss,
        )
    except DecisionPolicyError as exc:
        raise CanonicalPacketError(str(exc)) from exc
    supplied_entry_policy = valuation.get("entryPolicy")
    if supplied_entry_policy is not None and supplied_entry_policy != entry_policy:
        raise CanonicalPacketError(
            "valuationModel.entryPolicy conflicts with deterministic valuation entry policy"
        )
    valuation["entryPolicy"] = entry_policy
    return valuation


def _nearest(values: Iterable[Any], current: float, *, support: bool, path: str) -> float:
    numbers = [float(value) for value in values if _number(value)]
    eligible = [value for value in numbers if value <= current] if support else [value for value in numbers if value >= current]
    if not eligible:
        raise CanonicalPacketError(f"{path} has no level on the actionable side of current price")
    return max(eligible) if support else min(eligible)


def _normalize_technical(
    raw: Any,
    decision: dict[str, Any],
    technical_independence: dict[str, Any],
    sources: list[dict[str, Any]],
    listed_instrument: dict[str, Any],
) -> dict[str, Any]:
    value = _object(raw, "technicalSetup")
    instrument_id = value.get("instrumentId")
    if not isinstance(instrument_id, str) or not instrument_id.strip():
        raise CanonicalPacketError("technicalSetup.instrumentId must be a nonblank string")
    instrument_id = instrument_id.strip()
    if instrument_id != listed_instrument.get("instrumentId"):
        raise CanonicalPacketError(
            "technicalSetup.instrumentId differs from listedInstrument"
        )
    current = _coalesce(
        "technicalSetup.currentPrice",
        value.get("currentPrice"),
        value.get("price"),
        value.get("lastClose"),
        decision.get("currentPrice"),
    )
    if not _number(current) or float(current) <= 0:
        raise CanonicalPacketError("technicalSetup.currentPrice must be positive")
    current = float(current)
    levels = value.get("levels") if isinstance(value.get("levels"), dict) else {}
    if value.get("nearestSupport") is not None:
        support = float(value["nearestSupport"])
    elif isinstance(value.get("supportLevels"), list):
        support = _nearest(value["supportLevels"], current, support=True, path="technicalSetup.supportLevels")
    elif isinstance(levels.get("supportZone"), list):
        support = _nearest(levels["supportZone"], current, support=True, path="technicalSetup.levels.supportZone")
    else:
        raise CanonicalPacketError("technicalSetup.nearestSupport is required")
    if value.get("nearestResistance") is not None:
        resistance = float(value["nearestResistance"])
    elif isinstance(value.get("resistanceLevels"), list):
        resistance = _nearest(value["resistanceLevels"], current, support=False, path="technicalSetup.resistanceLevels")
    elif levels.get("nearResistance") is not None:
        resistance = float(levels["nearResistance"])
    else:
        raise CanonicalPacketError("technicalSetup.nearestResistance is required")
    source_ids = value.get("sourceIds")
    if source_ids is None and value.get("sourceId") is not None:
        source_ids = [value["sourceId"]]
    if source_ids is None:
        market_ids = {
            row.get("id")
            for row in sources
            if isinstance(row, dict)
            and any(token in str(row.get("type", "")).lower() for token in ("market", "ohlcv", "price"))
        }
        source_ids = [
            source_id
            for source_id in decision.get("sourceIds", [])
            if source_id in market_ids
        ]
    technical_hash = _coalesce(
        "technicalSetup.technicalSha256",
        value.get("technicalSha256"),
        value.get("technicalHash"),
        technical_independence.get("preContextSha256"),
    )
    normalized = {
        **copy.deepcopy(value),
        "instrumentId": instrument_id,
        "asOfDate": _date(
            _coalesce("technicalSetup.asOfDate", value.get("asOfDate"), value.get("asOf")),
            "technicalSetup.asOfDate",
        ),
        "currentPrice": current,
        "nearestSupport": support,
        "nearestResistance": resistance,
        "buyRange": copy.deepcopy(
            _coalesce("technicalSetup.buyRange", value.get("buyRange"))
        ),
        "posture": str(_coalesce("technicalSetup.posture", decision.get("technicalPosture"))),
        "sourceIds": copy.deepcopy(_array(source_ids, "technicalSetup.sourceIds")),
        "technicalSha256": technical_hash,
    }
    technical_errors = validate_technical_entry(normalized)
    if technical_errors:
        raise CanonicalPacketError("; ".join(technical_errors))
    return normalized


def _normalize_decision_withheld(
    raw: Any,
    *,
    valuation: dict[str, Any],
    technical: dict[str, Any],
    listed_instrument: dict[str, Any],
) -> dict[str, Any]:
    decision = copy.deepcopy(_object(raw, "decision"))
    allowed = RESEARCH_ONLY_DECISION_FIELDS | RESEARCH_ONLY_OPTIONAL_DECISION_FIELDS
    extras = set(decision) - allowed
    missing = RESEARCH_ONLY_DECISION_FIELDS - set(decision)
    if extras:
        raise CanonicalPacketError(
            "research-only decision has forbidden investment outputs: "
            f"{sorted(extras)}"
        )
    if missing:
        raise CanonicalPacketError(
            f"research-only decision is missing fields: {sorted(missing)}"
        )
    if decision.get("investmentDecisionStatus") != "not_issued":
        raise CanonicalPacketError(
            "decision.investmentDecisionStatus must be not_issued"
        )
    instrument_id = decision.get("instrumentId")
    if not isinstance(instrument_id, str) or not instrument_id.strip():
        raise CanonicalPacketError("decision.instrumentId must be a nonblank string")
    instrument_id = instrument_id.strip()
    if instrument_id != listed_instrument.get("instrumentId"):
        raise CanonicalPacketError("decision.instrumentId differs from listedInstrument")
    if instrument_id != technical.get("instrumentId"):
        raise CanonicalPacketError("decision.instrumentId differs from technicalSetup")
    current = _coalesce(
        "decision.currentPrice",
        decision.get("currentPrice"),
        valuation.get("currentPrice"),
        technical.get("currentPrice"),
    )
    if not _number(current) or float(current) <= 0:
        raise CanonicalPacketError("decision.currentPrice must be positive")
    posture = decision.get("technicalPosture")
    if posture not in TECHNICAL_POSTURES:
        raise CanonicalPacketError("decision.technicalPosture is not controlled")
    if posture != technical.get("posture"):
        raise CanonicalPacketError(
            "decision.technicalPosture differs from technical setup"
        )
    technical_range = decision.get("technicalBuyRange")
    if technical_range != technical.get("buyRange"):
        raise CanonicalPacketError(
            "decision.technicalBuyRange differs from OHLCV technical setup"
        )
    if not (
        isinstance(technical_range, list)
        and len(technical_range) == 2
        and all(_number(value) for value in technical_range)
        and 0 < float(technical_range[0]) <= float(technical_range[1])
    ):
        raise CanonicalPacketError(
            "decision.technicalBuyRange must contain two positive ordered bounds"
        )
    if decision.get("evidenceConfidence") not in {"high", "medium", "low"}:
        raise CanonicalPacketError("decision.evidenceConfidence is not controlled")
    eligibility = valuation.get("eligibility")
    explanation = decision.get("valuationStatusExplanation")
    unlock = decision.get("valuationUnlockCondition")
    if not isinstance(explanation, str) or not explanation.strip():
        raise CanonicalPacketError(
            "decision.valuationStatusExplanation must be nonblank"
        )
    if not isinstance(unlock, str) or not unlock.strip():
        raise CanonicalPacketError(
            "decision.valuationUnlockCondition must be nonblank"
        )
    if isinstance(eligibility, dict):
        if explanation.strip() != eligibility.get("reason"):
            raise CanonicalPacketError(
                "decision.valuationStatusExplanation differs from valuation eligibility reason"
            )
        if unlock.strip() != eligibility.get("unlockCondition"):
            raise CanonicalPacketError(
                "decision.valuationUnlockCondition differs from valuation eligibility unlockCondition"
            )
    for field in ("falsifier", "technicalMonitoringCaveat"):
        value = decision.get(field)
        if not isinstance(value, str) or not value.strip():
            raise CanonicalPacketError(f"decision.{field} must be nonblank")
        decision[field] = re.sub(r"\s+", " ", value).strip()
    if not re.search(r"\bmonitor(?:ing)?\b", decision["technicalMonitoringCaveat"], re.I):
        raise CanonicalPacketError(
            "decision.technicalMonitoringCaveat must label technical levels as monitoring-only"
        )
    for field in RESEARCH_ONLY_OPTIONAL_DECISION_FIELDS:
        if field in decision:
            value = decision.get(field)
            if not isinstance(value, str) or not value.strip():
                raise CanonicalPacketError(f"decision.{field} must be nonblank when supplied")
            decision[field] = re.sub(r"\s+", " ", value).strip()
    for field in ("sourceIds", "claimIds", "bridgeIds"):
        values = decision.get(field)
        if not isinstance(values, list) or not values:
            raise CanonicalPacketError(f"decision.{field} must be a non-empty array")
        if len(values) != len(set(values)):
            raise CanonicalPacketError(f"decision.{field} contains duplicates")
    decision["instrumentId"] = instrument_id
    decision["currentPrice"] = float(current)
    decision["technicalPosture"] = technical["posture"]
    decision["technicalBuyRange"] = copy.deepcopy(technical["buyRange"])
    decision["valuationStatusExplanation"] = explanation.strip()
    decision["valuationUnlockCondition"] = unlock.strip()
    return decision


def _normalize_decision(
    raw: Any,
    *,
    data_quality: str,
    valuation: dict[str, Any],
    technical: dict[str, Any],
    listed_instrument: dict[str, Any],
    context_bridges: list[dict[str, Any]],
) -> dict[str, Any]:
    decision = copy.deepcopy(_object(raw, "decision"))
    instrument_id = decision.get("instrumentId")
    if not isinstance(instrument_id, str) or not instrument_id.strip():
        raise CanonicalPacketError("decision.instrumentId must be a nonblank string")
    instrument_id = instrument_id.strip()
    if instrument_id != listed_instrument.get("instrumentId"):
        raise CanonicalPacketError("decision.instrumentId differs from listedInstrument")
    if instrument_id != technical.get("instrumentId"):
        raise CanonicalPacketError("decision.instrumentId differs from technicalSetup")
    decision["instrumentId"] = instrument_id
    raw_scenarios = _array(decision.get("scenarios"), "decision.scenarios")
    if len(raw_scenarios) != 3:
        raise CanonicalPacketError("decision.scenarios must contain exactly bear/base/bull")
    normalized_scenarios: list[dict[str, Any]] = []
    for index, value in enumerate(raw_scenarios):
        row = copy.deepcopy(_object(value, f"decision.scenarios[{index}]"))
        identifier = _coalesce_scenario_id(
            f"decision.scenarios[{index}].scenarioId", row.get("scenarioId"), row.get("id")
        )
        if not (_number(row.get("probability")) and _number(row.get("targetPrice"))):
            raise CanonicalPacketError(
                f"decision.scenarios[{index}] requires numeric probability/targetPrice"
            )
        row.pop("id", None)
        row["scenarioId"] = identifier.upper()
        normalized_scenarios.append(row)
    try:
        scenarios_by_id(normalized_scenarios)
        valuation_data_quality = valuation.get("scenarioPolicy", {}).get(
            "valuationDataQuality"
        )
        if valuation_data_quality != "complete":
            raise CanonicalPacketError(
                "scenarioPolicy.valuationDataQuality must deterministically be complete"
            )
        required_return, maximum_loss = decision_hurdles_for_scenario_policy(
            valuation.get("scenarioPolicy")
        )
        derived_recommendation = derive_recommendation_class(
            data_quality=valuation_data_quality,
            current_price=valuation["currentPrice"],
            expected_return=valuation["expectedReturn"],
            loss_probability=valuation["probabilityOfLoss"],
            scenarios=valuation["scenarios"],
            required_expected_return=required_return,
            maximum_loss_probability=maximum_loss,
        )
        derived_two_x = derive_two_x_verdict(valuation["currentPrice"], valuation["scenarios"])
    except DecisionPolicyError as exc:
        raise CanonicalPacketError(str(exc)) from exc
    supplied_recommendation = decision.get("recommendationClass")
    if supplied_recommendation not in RECOMMENDATION_CLASSES:
        raise CanonicalPacketError("decision.recommendationClass is not controlled")
    if supplied_recommendation != derived_recommendation:
        raise CanonicalPacketError(
            "decision.recommendationClass conflicts with deterministic recommendation "
            f"{derived_recommendation}"
        )
    supplied_two_x = decision.get("twoXVerdict")
    if supplied_two_x not in TWO_X_VERDICTS:
        raise CanonicalPacketError("decision.twoXVerdict is not controlled")
    if supplied_two_x != derived_two_x:
        raise CanonicalPacketError(
            f"decision.twoXVerdict conflicts with deterministic 2x verdict {derived_two_x}"
        )
    supplied_posture = decision.get("technicalPosture")
    if supplied_posture not in TECHNICAL_POSTURES:
        raise CanonicalPacketError("decision.technicalPosture is not controlled")
    if supplied_posture != technical.get("posture"):
        raise CanonicalPacketError("decision.technicalPosture differs from technical setup")
    decision["scenarios"] = sorted(
        normalized_scenarios,
        key=lambda row: {"BEAR": 0, "BASE": 1, "BULL": 2}[row["scenarioId"]],
    )
    decision["recommendationClass"] = derived_recommendation
    decision["twoXVerdict"] = derived_two_x
    decision["technicalPosture"] = technical["posture"]
    try:
        entry_policy = derive_actionable_entry_policy(
            valuation_entry_policy=valuation["entryPolicy"],
            technical_buy_range=technical["buyRange"],
        )
    except DecisionPolicyError as exc:
        raise CanonicalPacketError(str(exc)) from exc
    supplied_entry_policy = decision.get("entryPolicy")
    if supplied_entry_policy is not None and supplied_entry_policy != entry_policy:
        raise CanonicalPacketError(
            "decision.entryPolicy conflicts with deterministic valuation/technical intersection"
        )
    for field, supplied, expected in (
        (
            "valuationEntryCeiling",
            decision.get("valuationEntryCeiling"),
            entry_policy["valuationEntryCeiling"],
        ),
        (
            "technicalBuyRange",
            decision.get("technicalBuyRange"),
            entry_policy["technicalBuyRange"],
        ),
        (
            "actionableBuyRange",
            decision.get("actionableBuyRange"),
            entry_policy["actionableBuyRange"],
        ),
        ("buyRange", decision.get("buyRange"), entry_policy["actionableBuyRange"]),
    ):
        if supplied is not None:
            matches = _close(supplied, expected) if _number(supplied) else supplied == expected
            if not matches:
                raise CanonicalPacketError(
                    f"decision.{field} conflicts with deterministic entry policy"
                )
    decision["entryPolicy"] = entry_policy
    decision["valuationEntryCeiling"] = entry_policy["valuationEntryCeiling"]
    decision["technicalBuyRange"] = copy.deepcopy(entry_policy["technicalBuyRange"])
    decision["actionableBuyRange"] = copy.deepcopy(entry_policy["actionableBuyRange"])
    decision["buyRange"] = copy.deepcopy(entry_policy["actionableBuyRange"])
    for field in DECISION_PROSE_FIELDS:
        value = decision.get(field)
        if not isinstance(value, str) or not value.strip():
            raise CanonicalPacketError(f"decision.{field} must be a nonblank string")
        decision[field] = re.sub(r"\s+", " ", value).strip()
    if listed_instrument.get("instrumentType") == "adr":
        vehicle = decision["vehicle"]
        ticker = re.escape(str(listed_instrument.get("ticker", "")))
        if not re.search(rf"(?<![A-Z0-9.-]){ticker}(?![A-Z0-9.-])", vehicle, re.I):
            raise CanonicalPacketError(
                "decision.vehicle must identify the listed ADR ticker"
            )
        if not re.search(r"\bADR\b", vehicle, re.I):
            raise CanonicalPacketError(
                "decision.vehicle must identify the security as an ADR"
            )
    prose_errors = decision_prose_errors(decision, context_bridges)
    if prose_errors:
        raise CanonicalPacketError("; ".join(prose_errors))
    return decision


def normalize_canonical_packet(
    packet: dict[str, Any],
    *,
    manifest: dict[str, Any] | None = None,
    context_packet: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a deterministic canonical packet without rounding.

    ``manifest`` and ``context_packet`` are evidence, not override layers. If a
    value appears in more than one component, the values must agree.
    """

    raw = copy.deepcopy(_object(packet, "packet"))
    manifest = copy.deepcopy(manifest) if manifest is not None else None
    if manifest is not None:
        _object(manifest, "manifest")
    context_packet = copy.deepcopy(context_packet) if context_packet is not None else None
    if context_packet is not None:
        _object(context_packet, "contextPacket")
    out = copy.deepcopy(raw)
    out.pop("canonicalResearchSha256", None)  # Self-hashes are non-canonical and unstable.
    out["schemaVersion"] = SCHEMA_VERSION
    out["packetVersion"] = str(
        _coalesce(
            "packetVersion",
            raw.get("packetVersion"),
            raw.get("version"),
            _manifest_value(
                manifest, "artifacts", "canonicalPacket", "packetVersion"
            ),
        )
    )
    out.pop("version", None)
    if not CANONICAL_PACKET_VERSION_RE.fullmatch(out["packetVersion"]):
        raise CanonicalPacketError("packetVersion must be 1.3+")
    manifest_policy_set = _manifest_value(manifest, "valuationPolicySetVersion")
    if (
        manifest_policy_set == CONTROLLED_CLAIMS_POLICY_SET_VERSION
        and _version_tuple(out["packetVersion"]) < CONTROLLED_CLAIMS_PACKET_VERSION
    ):
        raise CanonicalPacketError(
            "valuation-policy-set-v3 requires packetVersion 1.8+"
        )
    raw_publication = raw.get("publication")
    manifest_publication = _manifest_value(manifest, "publication")
    for value, path in (
        (raw_publication, "publication"),
        (manifest_publication, "manifest.publication"),
    ):
        if value is not None:
            if not isinstance(value, dict):
                raise CanonicalPacketError(f"{path} must be an object")
            if set(value) != {"mode"}:
                raise CanonicalPacketError(f"{path} must contain only mode")
            if value.get("mode") not in PUBLICATION_MODES:
                raise CanonicalPacketError(f"{path}.mode is invalid")
    explicit_publication = raw_publication is not None or manifest_publication is not None
    if explicit_publication:
        mode = _coalesce(
            "publication.mode",
            raw_publication.get("mode") if isinstance(raw_publication, dict) else None,
            manifest_publication.get("mode")
            if isinstance(manifest_publication, dict)
            else None,
        )
        out["publication"] = {"mode": mode}
    else:
        mode = "valued"
        out.pop("publication", None)
    if mode == "research_only" and _version_tuple(out["packetVersion"]) < RESEARCH_ONLY_PACKET_VERSION:
        raise CanonicalPacketError("research_only requires packetVersion 1.6+")
    manifest_data_quality = _manifest_value(manifest, "dataQuality")
    if _manifest_value(manifest, "status") == "blocked_external":
        manifest_data_quality = _coalesce(
            "externalBlock.previousDataQuality",
            _manifest_value(manifest, "externalBlock", "previousDataQuality"),
            required=True,
        )
    identity_pairs = {
        "runId": (raw.get("runId"), _manifest_value(manifest, "runId")),
        "ticker": (raw.get("ticker"), _manifest_value(manifest, "ticker")),
        "company": (raw.get("company"), _manifest_value(manifest, "company")),
        "researchDate": (raw.get("researchDate"), _manifest_value(manifest, "dates", "researchAsOf")),
        "marketDataDate": (raw.get("marketDataDate"), _manifest_value(manifest, "dates", "marketDataAsOf")),
        "dataQuality": (raw.get("dataQuality"), manifest_data_quality),
    }
    for field, values in identity_pairs.items():
        out[field] = _coalesce(field, *values)
    out["researchDate"] = _date(out["researchDate"], "researchDate")
    out["marketDataDate"] = _date(out["marketDataDate"], "marketDataDate")
    if out["dataQuality"] not in ALLOWED_DATA_QUALITY:
        raise CanonicalPacketError("dataQuality is invalid")
    out["sources"] = _normalize_sources(raw.get("sources"), manifest)
    out["sourceCount"] = len(out["sources"])
    out["listedInstrument"] = _normalize_listed_instrument(
        raw.get("listedInstrument"), ticker=out["ticker"], sources=out["sources"]
    )
    context_memo = copy.deepcopy(_object(raw.get("contextMemo"), "contextMemo"))
    context_schema = _coalesce(
        "contextMemo.schemaVersion",
        context_memo.get("schemaVersion"),
        context_packet.get("schemaVersion") if context_packet else None,
        _manifest_value(manifest, "artifacts", "contextPacket", "schemaVersion"),
    )
    if context_schema != CONTEXT_SCHEMA_VERSION:
        raise CanonicalPacketError("contextMemo.schemaVersion must be context-packet-v1")
    context_memo["schemaVersion"] = context_schema
    out["contextMemo"] = context_memo
    out["contextClaims"] = _normalize_claims(raw.get("contextClaims"), manifest)
    if context_packet is not None:
        metadata = context_packet.get("metadata") if isinstance(context_packet.get("metadata"), dict) else {}
        for field, context_field in (("ticker", "ticker"), ("company", "company"), ("researchDate", "asOfDate")):
            if metadata.get(context_field) is not None and metadata.get(context_field) != out[field]:
                raise CanonicalPacketError(
                    f"contextPacket.metadata.{context_field} differs from canonical {field}"
                )
        packet_claims = context_packet.get("claims")
        if not isinstance(packet_claims, list):
            raise CanonicalPacketError("contextPacket.claims must be an array")
        boundary_errors = context_boundary_errors(packet_claims, "contextPacket.claims")
        if boundary_errors:
            raise CanonicalPacketError("; ".join(boundary_errors))
        context_claim_ids = {
            row.get("claimId") for row in packet_claims if isinstance(row, dict) and row.get("claimId")
        }
        canonical_claim_ids = {row.get("claimId") for row in out["contextClaims"]}
        if context_claim_ids != canonical_claim_ids:
            raise CanonicalPacketError("Context packet and canonical packet have different claim IDs")
    reviewed, proposals = _normalize_bridges(raw.get("contextBridges"), raw.get("bridgeReview"), manifest)
    if (
        raw.get("schemaVersion") == SCHEMA_VERSION
        and raw.get("bridgeReview") is None
        and isinstance(raw.get("proposedBridges"), list)
    ):
        proposals = copy.deepcopy(raw["proposedBridges"])
    out["proposedBridges"] = proposals
    out["contextBridges"] = reviewed
    if context_packet is not None:
        context_proposals = context_packet.get("proposedBridges")
        if not isinstance(context_proposals, list):
            raise CanonicalPacketError("contextPacket.proposedBridges must be an array")
        boundary_errors = context_boundary_errors(
            context_proposals, "contextPacket.proposedBridges"
        )
        if boundary_errors:
            raise CanonicalPacketError("; ".join(boundary_errors))
        context_bridge_ids = {
            row.get("bridgeId")
            for row in context_proposals
            if isinstance(row, dict) and row.get("bridgeId")
        }
        proposal_ids = {row.get("bridgeId") for row in proposals if isinstance(row, dict)}
        if context_bridge_ids != proposal_ids:
            raise CanonicalPacketError("Context packet and canonical packet have different proposed bridge IDs")
    out.pop("bridgeReview", None)
    manifest_technical = _manifest_value(manifest, "technicalIndependence")
    raw_technical = raw.get("technicalIndependence")
    legacy_hashes = raw.get("bridgeReview") if isinstance(raw.get("bridgeReview"), dict) else None
    technical = _coalesce(
        "technicalIndependence", raw_technical, legacy_hashes, manifest_technical
    )
    technical = copy.deepcopy(_object(technical, "technicalIndependence"))
    if "technicalDataHashBefore" in technical or "technicalDataHashAfter" in technical:
        technical = {
            "preContextSha256": technical.get("technicalDataHashBefore"),
            "postContextSha256": technical.get("technicalDataHashAfter"),
        }
    out["technicalIndependence"] = technical
    manifest_changes = _manifest_value(manifest, "modelChanges")
    raw_changes = raw.get("modelChanges")
    if raw_changes is None:
        raw_changes = manifest_changes if manifest_changes is not None else []
    elif manifest_changes is not None and raw_changes != manifest_changes:
        raise CanonicalPacketError("modelChanges and manifest.modelChanges differ")
    out["modelChanges"] = copy.deepcopy(_array(raw_changes, "modelChanges"))
    decision = _coalesce_decision(
        raw.get("decision"), _manifest_value(manifest, "decision")
    )
    if mode == "research_only":
        out["valuationModel"] = _normalize_valuation_ineligible(
            raw.get("valuationModel"),
            decision,
            ticker=out["ticker"],
            research_date=out["researchDate"],
            market_data_date=out["marketDataDate"],
            sources=out["sources"],
        )
        if (
            out["valuationModel"]["eligibility"].get("schemaVersion")
            == VALUATION_ELIGIBILITY_SCHEMA_VERSION_V2
            and _version_tuple(out["packetVersion"]) < PREPROFIT_PACKET_VERSION
        ):
            raise CanonicalPacketError(
                "valuation-eligibility-v2 requires packetVersion 1.7+"
            )
        if (
            out["valuationModel"]["eligibility"].get("schemaVersion")
            == VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3
            and _version_tuple(out["packetVersion"])
            < CONTROLLED_CLAIMS_PACKET_VERSION
        ):
            raise CanonicalPacketError(
                "valuation-eligibility-v3 requires packetVersion 1.8+"
            )
        eligibility_schema_version = out["valuationModel"]["eligibility"].get(
            "schemaVersion"
        )
        if (
            eligibility_schema_version == VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3
            and manifest_policy_set is not None
            and manifest_policy_set != CONTROLLED_CLAIMS_POLICY_SET_VERSION
        ):
            raise CanonicalPacketError(
                "valuation-eligibility-v3 requires manifest valuation-policy-set-v3"
            )
        if (
            manifest_policy_set == CONTROLLED_CLAIMS_POLICY_SET_VERSION
            and eligibility_schema_version != VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3
        ):
            raise CanonicalPacketError(
                "valuation-policy-set-v3 research-only packets require valuation-eligibility-v3"
            )
        out["financialHistory"] = _normalize_financial_history(
            raw.get("financialHistory"),
            reported_anchors=out["valuationModel"]["reportedAnchors"],
            sources=out["sources"],
        )
        out["technicalSetup"] = _normalize_technical(
            raw.get("technicalSetup"),
            decision,
            technical,
            out["sources"],
            out["listedInstrument"],
        )
        out["decision"] = _normalize_decision_withheld(
            decision,
            valuation=out["valuationModel"],
            technical=out["technicalSetup"],
            listed_instrument=out["listedInstrument"],
        )
    else:
        out["valuationModel"] = _normalize_valuation(
            raw.get("valuationModel"),
            decision,
            sources=out["sources"],
            ticker=out["ticker"],
            market_data_date=out["marketDataDate"],
            instrument_id=out["listedInstrument"]["instrumentId"],
        )
        if _is_preprofit_policy(out["valuationModel"].get("scenarioPolicy")):
            scenario_contract = _preprofit_policy_contract(
                out["valuationModel"].get("scenarioPolicy")
            )
            if (
                isinstance(scenario_contract, dict)
                and _version_tuple(out["packetVersion"])
                < scenario_contract["packetVersion"]
            ):
                raise CanonicalPacketError(
                    f"{scenario_contract['schemaVersion']} requires packetVersion "
                    f"{scenario_contract['packetVersion'][0]}."
                    f"{scenario_contract['packetVersion'][1]}+"
                )
            if (
                manifest_policy_set in {
                    PREPROFIT_POLICY_SET_VERSION,
                    CONTROLLED_CLAIMS_POLICY_SET_VERSION,
                }
                and isinstance(scenario_contract, dict)
                and scenario_contract["policySetVersion"] != manifest_policy_set
            ):
                raise CanonicalPacketError(
                    "scenarioPolicy pre-profit version conflicts with manifest valuationPolicySetVersion"
                )
            if (
                isinstance(scenario_contract, dict)
                and scenario_contract["schemaVersion"]
                == CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION
                and manifest_policy_set is not None
                and manifest_policy_set != CONTROLLED_CLAIMS_POLICY_SET_VERSION
            ):
                raise CanonicalPacketError(
                    "scenario-policy-v5 requires manifest valuation-policy-set-v3"
                )
        out["financialHistory"] = _normalize_financial_history(
            raw.get("financialHistory"),
            scenario_policy=out["valuationModel"]["scenarioPolicy"],
            sources=out["sources"],
        )
        out["technicalSetup"] = _normalize_technical(
            raw.get("technicalSetup"),
            decision,
            technical,
            out["sources"],
            out["listedInstrument"],
        )
        out["decision"] = _normalize_decision(
            decision,
            data_quality=out["dataQuality"],
            valuation=out["valuationModel"],
            technical=out["technicalSetup"],
            listed_instrument=out["listedInstrument"],
            context_bridges=out["contextBridges"],
        )
    out["priorSetupBacktest"] = _normalize_prior_setup_backtest(
        raw.get("priorSetupBacktest"),
        ticker=out["ticker"],
        research_date=out["researchDate"],
        listed_instrument=out["listedInstrument"],
        sources=out["sources"],
    )
    if "businessDrivers" in raw:
        preprofit_supplemental = (
            mode == "valued"
            and _is_preprofit_policy(
                out.get("valuationModel", {}).get("scenarioPolicy")
            )
        )
        if mode == "research_only" or preprofit_supplemental:
            integration = (
                raw.get("businessDrivers", {}).get("decisionIntegration")
                if isinstance(raw.get("businessDrivers"), dict)
                else None
            )
            status = (
                integration.get("status")
                if isinstance(integration, dict)
                else integration
            )
            bindings = (
                integration.get("inputBindings")
                if isinstance(integration, dict)
                else None
            )
            if status != "supplemental_not_incorporated":
                raise CanonicalPacketError(
                    "research-only and pre-profit V4/V5 Business Drivers must be supplemental_not_incorporated"
                )
            if bindings not in (None, []):
                raise CanonicalPacketError(
                    "research-only and pre-profit V4/V5 Business Drivers cannot carry valuation input bindings"
                )
        try:
            out["businessDrivers"] = normalize_business_drivers(
                raw.get("businessDrivers"),
                sources=out["sources"],
                context_claims=out["contextClaims"],
                context_bridges=out["contextBridges"],
                valuation_model=out["valuationModel"],
                decision=out["decision"],
                research_date=out["researchDate"],
            )
        except BusinessDriversError as exc:
            raise CanonicalPacketError(str(exc)) from exc
    try:
        out.update(normalize_integrated_views(out))
    except IntegratedViewsError as exc:
        raise CanonicalPacketError(str(exc)) from exc
    return out


def validate_canonical_packet(packet: dict[str, Any]) -> list[str]:
    """Recompute the canonical release invariants; stored labels are not proof."""

    errors: list[str] = []

    def add(condition: bool, message: str) -> None:
        if not condition:
            errors.append(message)

    if not isinstance(packet, dict):
        return ["packet must be an object"]
    required = {
        "schemaVersion", "packetVersion", "runId", "ticker", "company", "researchDate",
        "marketDataDate", "dataQuality", "sources", "listedInstrument",
        "financialHistory", "priorSetupBacktest", "contextMemo", "contextClaims",
        "proposedBridges", "contextBridges", "modelChanges", "technicalIndependence", "valuationModel",
        "technicalSetup", "decision",
    }
    add(required <= set(packet), f"missing canonical fields: {sorted(required - set(packet))}")
    add(packet.get("schemaVersion") == SCHEMA_VERSION, f"schemaVersion must be {SCHEMA_VERSION}")
    add(
        bool(
            CANONICAL_PACKET_VERSION_RE.fullmatch(
                str(packet.get("packetVersion", ""))
            )
        ),
        "packetVersion must be 1.3+",
    )
    publication = packet.get("publication")
    if publication is not None:
        add(isinstance(publication, dict), "publication must be an object")
        if isinstance(publication, dict):
            add(set(publication) == {"mode"}, "publication must contain only mode")
            add(
                publication.get("mode") in PUBLICATION_MODES,
                "publication.mode is invalid",
            )
    mode = canonical_publication_mode(packet)
    if mode == "research_only":
        add(
            _version_tuple(packet.get("packetVersion"))
            >= RESEARCH_ONLY_PACKET_VERSION,
            "research_only requires packetVersion 1.6+",
        )
    add(packet.get("dataQuality") in ALLOWED_DATA_QUALITY, "dataQuality is invalid")
    try:
        research_date = date.fromisoformat(str(packet.get("researchDate")))
        market_date = date.fromisoformat(str(packet.get("marketDataDate")))
        add(research_date >= market_date, "researchDate cannot precede marketDataDate")
    except ValueError:
        research_date = None
        errors.append("researchDate/marketDataDate must be ISO dates")

    sources = packet.get("sources") if isinstance(packet.get("sources"), list) else []
    add(bool(sources), "sources must be a non-empty array")
    source_by_id: dict[str, dict[str, Any]] = {}
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            errors.append(f"sources[{index}] must be an object")
            continue
        source_id = source.get("id")
        add(isinstance(source_id, str) and bool(source_id), f"sources[{index}].id is required")
        if isinstance(source_id, str) and source_id:
            add(source_id not in source_by_id, f"duplicate source id {source_id}")
            source_by_id[source_id] = source
        add(isinstance(source.get("primary"), bool), f"source {source_id or index}.primary must be boolean")
        add(str(source.get("url", "")).startswith("https://"), f"source {source_id or index}.url must use HTTPS")
        try:
            published = date.fromisoformat(str(source.get("publishedAt")))
            if research_date:
                add(published <= research_date, f"source {source_id or index} is post-as-of")
        except ValueError:
            errors.append(f"source {source_id or index}.publishedAt must be an ISO date")
    add(packet.get("sourceCount", len(sources)) == len(sources), "sourceCount does not reconcile")
    listed_instrument = packet.get("listedInstrument")
    errors.extend(
        listed_instrument_errors(
            listed_instrument,
            ticker=packet.get("ticker"),
            source_by_id=source_by_id,
        )
    )

    context = packet.get("contextMemo")
    add(isinstance(context, dict) and context.get("schemaVersion") == CONTEXT_SCHEMA_VERSION, "Context packet schema is invalid")
    claims = packet.get("contextClaims") if isinstance(packet.get("contextClaims"), list) else []
    add(bool(claims), "contextClaims must be non-empty")
    claim_by_id: dict[str, dict[str, Any]] = {}
    claim_text_keys: set[str] = set()
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            errors.append(f"contextClaims[{index}] must be an object")
            continue
        claim_id = claim.get("claimId")
        add(isinstance(claim_id, str) and bool(claim_id), f"contextClaims[{index}].claimId is required")
        if isinstance(claim_id, str) and claim_id:
            add(claim_id not in claim_by_id, f"duplicate claim id {claim_id}")
            claim_by_id[claim_id] = claim
        add(claim.get("status") in ALLOWED_CLAIM_STATUS, f"claim {claim_id or index}.status is invalid")
        for field in ("sourceIds", "primarySourceIds"):
            values = claim.get(field)
            add(isinstance(values, list), f"claim {claim_id or index}.{field} must be an array")
            for source_id in values if isinstance(values, list) else []:
                add(source_id in source_by_id, f"claim {claim_id or index} has unresolved source {source_id}")
                if field == "primarySourceIds" and source_id in source_by_id:
                    add(source_by_id[source_id].get("primary") is True, f"claim {claim_id or index} source {source_id} is not primary")
        if claim.get("material", True):
            add(bool(claim.get("primarySourceIds")), f"material claim {claim_id or index} lacks primary support")
        for field in ("claim", "counterEvidence", "falsifier"):
            add(bool(claim.get(field)), f"claim {claim_id or index}.{field} is required")
        claim_text_key = _semantic_text_key(claim.get("claim"))
        if claim_text_key:
            add(
                claim_text_key not in claim_text_keys,
                f"claim {claim_id or index} duplicates another normalized Context claim; consolidate related claims",
            )
            claim_text_keys.add(claim_text_key)
        errors.extend(context_boundary_errors(claim, f"contextClaims[{index}]"))

    bridges = packet.get("contextBridges") if isinstance(packet.get("contextBridges"), list) else []
    add(bool(bridges), "contextBridges must be non-empty")
    bridge_by_id: dict[str, dict[str, Any]] = {}
    applied_stability_keys: set[str] = set()
    for index, bridge in enumerate(bridges):
        if not isinstance(bridge, dict):
            errors.append(f"contextBridges[{index}] must be an object")
            continue
        bridge_id = bridge.get("bridgeId")
        add(isinstance(bridge_id, str) and bool(bridge_id), f"contextBridges[{index}].bridgeId is required")
        if isinstance(bridge_id, str) and bridge_id:
            add(bridge_id not in bridge_by_id, f"duplicate bridge id {bridge_id}")
            bridge_by_id[bridge_id] = bridge
        add(bridge.get("claimId") in claim_by_id, f"bridge {bridge_id or index} has unresolved claim")
        add(bridge.get("status") in ALLOWED_BRIDGE_STATUS, f"bridge {bridge_id or index}.status is invalid")
        destination = bridge.get("destination")
        target = str(bridge.get("target") or "")
        add(destination in {"memo", "model"}, f"bridge {bridge_id or index}.destination is invalid")
        add(target in (MODEL_TARGETS if destination == "model" else MEMO_TARGETS), f"bridge {bridge_id or index}.target is invalid")
        add(not TECHNICAL_RE.search(target), f"bridge {bridge_id or index} targets technical data")
        change_type = bridge.get("changeType")
        add(change_type in ALLOWED_CHANGE_TYPE, f"bridge {bridge_id or index}.changeType is invalid")
        try:
            expected_stability_key = derive_bridge_stability_key(
                destination, target, change_type
            )
            add(
                bridge.get("stabilityKey") == expected_stability_key,
                f"bridge {bridge_id or index}.stabilityKey does not recalculate",
            )
        except CanonicalPacketError:
            expected_stability_key = None
        errors.extend(context_boundary_errors(bridge, f"contextBridges[{index}]"))
        for field in ("sourceIds", "primarySourceIds"):
            values = bridge.get(field)
            add(isinstance(values, list), f"bridge {bridge_id or index}.{field} must be an array")
            for source_id in values if isinstance(values, list) else []:
                add(source_id in source_by_id, f"bridge {bridge_id or index} has unresolved source {source_id}")
        if bridge.get("status") == "applied":
            if expected_stability_key is not None:
                add(
                    expected_stability_key not in applied_stability_keys,
                    f"applied stabilityKey {expected_stability_key} is duplicated; consolidate the claims/bridges",
                )
                applied_stability_keys.add(expected_stability_key)
            add(bridge.get("independentValidation") == "passed", f"applied bridge {bridge_id or index} lacks independent validation")
            add(bool(bridge.get("primarySourceIds")), f"applied bridge {bridge_id or index} lacks primary support")
            for field in ("counterEvidence", "falsifier", "doubleCountGroup", "rationale"):
                add(bool(bridge.get(field)), f"applied bridge {bridge_id or index}.{field} is required")
            if change_type == "numeric":
                add(
                    False,
                    f"applied numeric/model bridge {bridge_id or index} is forbidden in automated full mode; use supporting_only or rejected",
                )
            else:
                add("beforeValue" not in bridge and "afterValue" not in bridge, f"memo-only bridge {bridge_id or index} has numeric values")

    add(
        REQUIRED_APPLIED_MEMO_KEYS <= applied_stability_keys,
        "applied memo bridges must cover thesis, risk, and invalidation exactly once",
    )
    add(
        applied_stability_keys <= REQUIRED_APPLIED_MEMO_KEYS | OPTIONAL_APPLIED_MEMO_KEYS,
        "only catalyst may be added to the required applied memo bridge keys",
    )

    changes = packet.get("modelChanges") if isinstance(packet.get("modelChanges"), list) else []
    add(
        not changes,
        "modelChanges must be empty because automated full mode cannot apply numeric/model Context bridges",
    )
    changes_by_bridge: dict[str, list[dict[str, Any]]] = {}
    for index, change in enumerate(changes):
        if not isinstance(change, dict):
            errors.append(f"modelChanges[{index}] must be an object")
            continue
        bridge_id = change.get("bridgeId")
        bridge = bridge_by_id.get(bridge_id)
        add(bridge is not None, f"modelChanges[{index}] has no reviewed bridge")
        if bridge:
            add(bridge.get("status") == "applied" and bridge.get("changeType") == "numeric", f"modelChanges[{index}] is not backed by an applied numeric bridge")
            for field in ("target", "beforeValue", "afterValue", "scenarioRecalculated"):
                left, right = change.get(field), bridge.get(field)
                matches = _close(left, right) if _number(left) and _number(right) else left == right
                add(matches, f"modelChanges[{index}].{field} differs from bridge")
        changes_by_bridge.setdefault(str(bridge_id), []).append(change)
    for bridge_id, bridge in bridge_by_id.items():
        if bridge.get("status") == "applied" and bridge.get("changeType") == "numeric":
            add(len(changes_by_bridge.get(bridge_id, [])) == 1, f"numeric bridge {bridge_id} must have exactly one model change")
    proposals = packet.get("proposedBridges") if isinstance(packet.get("proposedBridges"), list) else []
    add(bool(proposals), "proposedBridges must be non-empty")
    proposal_ids = [row.get("bridgeId") for row in proposals if isinstance(row, dict)]
    add(len(proposal_ids) == len(set(proposal_ids)), "proposedBridges contain duplicate IDs")
    for bridge_id in proposal_ids:
        add(bridge_id in bridge_by_id, f"proposed bridge {bridge_id} has no reviewed disposition")
    for index, proposal in enumerate(proposals):
        if isinstance(proposal, dict):
            errors.extend(context_boundary_errors(proposal, f"proposedBridges[{index}]"))

    technical_independence = packet.get("technicalIndependence")
    if isinstance(technical_independence, dict):
        before = technical_independence.get("preContextSha256")
        after = technical_independence.get("postContextSha256")
        add(isinstance(before, str) and bool(HEX64_RE.fullmatch(before)), "technicalIndependence.preContextSha256 is invalid")
        add(isinstance(after, str) and bool(HEX64_RE.fullmatch(after)), "technicalIndependence.postContextSha256 is invalid")
        add(before == after, "context merge changed technical data")
    else:
        errors.append("technicalIndependence must be an object")

    valuation = packet.get("valuationModel") if isinstance(packet.get("valuationModel"), dict) else {}
    decision = packet.get("decision") if isinstance(packet.get("decision"), dict) else {}
    technical = packet.get("technicalSetup") if isinstance(packet.get("technicalSetup"), dict) else {}
    if mode == "research_only":
        eligibility = valuation.get("eligibility")
        if (
            isinstance(eligibility, dict)
            and eligibility.get("schemaVersion")
            == VALUATION_ELIGIBILITY_SCHEMA_VERSION_V2
        ):
            add(
                _version_tuple(packet.get("packetVersion"))
                >= PREPROFIT_PACKET_VERSION,
                "valuation-eligibility-v2 requires packetVersion 1.7+",
            )
        if (
            isinstance(eligibility, dict)
            and eligibility.get("schemaVersion")
            == VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3
        ):
            add(
                _version_tuple(packet.get("packetVersion"))
                >= CONTROLLED_CLAIMS_PACKET_VERSION,
                "valuation-eligibility-v3 requires packetVersion 1.8+",
            )
        errors.extend(
            valuation_ineligible_errors(
                packet.get("valuationModel"),
                ticker=packet.get("ticker"),
                research_date=packet.get("researchDate"),
                market_data_date=packet.get("marketDataDate"),
                source_by_id=source_by_id,
            )
        )
        errors.extend(
            financial_history_errors(
                packet.get("financialHistory"),
                reported_anchors=valuation.get("reportedAnchors"),
                source_by_id=source_by_id,
            )
        )
        errors.extend(
            prior_setup_backtest_errors(
                packet.get("priorSetupBacktest"),
                ticker=packet.get("ticker"),
                research_date=packet.get("researchDate"),
                listed_instrument=listed_instrument,
                source_by_id=source_by_id,
            )
        )
        errors.extend(validate_technical_entry(technical))
        allowed_decision_fields = (
            RESEARCH_ONLY_DECISION_FIELDS | RESEARCH_ONLY_OPTIONAL_DECISION_FIELDS
        )
        extras = set(decision) - allowed_decision_fields
        missing = RESEARCH_ONLY_DECISION_FIELDS - set(decision)
        add(
            not extras,
            "research-only decision has forbidden investment outputs: "
            f"{sorted(extras)}",
        )
        add(
            not missing,
            f"research-only decision is missing fields: {sorted(missing)}",
        )
        add(
            decision.get("investmentDecisionStatus") == "not_issued",
            "decision.investmentDecisionStatus must be not_issued",
        )
        add(
            decision.get("evidenceConfidence") in {"high", "medium", "low"},
            "decision.evidenceConfidence is not controlled",
        )
        current = valuation.get("currentPrice")
        add(
            _number(current) and float(current) > 0,
            "valuationModel.currentPrice must be positive",
        )
        add(
            _close(decision.get("currentPrice"), current),
            "decision currentPrice differs from valuation",
        )
        add(
            _close(technical.get("currentPrice"), current),
            "technical currentPrice differs from valuation",
        )
        add(
            technical.get("asOfDate") == packet.get("marketDataDate"),
            "technical asOfDate differs from marketDataDate",
        )
        instrument_id = (
            listed_instrument.get("instrumentId")
            if isinstance(listed_instrument, dict)
            else None
        )
        add(
            isinstance(technical.get("instrumentId"), str)
            and bool(technical.get("instrumentId", "").strip()),
            "technicalSetup.instrumentId must be a nonblank string",
        )
        add(
            technical.get("instrumentId") == instrument_id,
            "technicalSetup.instrumentId differs from listedInstrument",
        )
        add(
            isinstance(decision.get("instrumentId"), str)
            and bool(decision.get("instrumentId", "").strip()),
            "decision.instrumentId must be a nonblank string",
        )
        add(
            decision.get("instrumentId") == instrument_id,
            "decision.instrumentId differs from listedInstrument",
        )
        add(
            decision.get("instrumentId") == technical.get("instrumentId"),
            "decision.instrumentId differs from technicalSetup",
        )
        add(
            decision.get("technicalPosture") in TECHNICAL_POSTURES,
            "decision technical posture is not controlled",
        )
        add(
            decision.get("technicalPosture") == technical.get("posture"),
            "decision technical posture differs from technical setup",
        )
        add(
            decision.get("technicalBuyRange") == technical.get("buyRange"),
            "decision technicalBuyRange differs from OHLCV technical setup",
        )
        eligibility = valuation.get("eligibility")
        add(
            isinstance(eligibility, dict)
            and decision.get("valuationStatusExplanation")
            == eligibility.get("reason"),
            "decision valuationStatusExplanation differs from valuation eligibility reason",
        )
        add(
            isinstance(eligibility, dict)
            and decision.get("valuationUnlockCondition")
            == eligibility.get("unlockCondition"),
            "decision valuationUnlockCondition differs from valuation eligibility unlockCondition",
        )
        for field in ("falsifier", "technicalMonitoringCaveat"):
            add(
                isinstance(decision.get(field), str)
                and bool(decision.get(field, "").strip()),
                f"decision.{field} must be nonblank",
            )
        add(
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
        for source_id in (
            technical.get("sourceIds", [])
            if isinstance(technical.get("sourceIds"), list)
            else []
        ):
            add(
                source_id in source_by_id,
                f"technical setup has unresolved source {source_id}",
            )
        if isinstance(technical_independence, dict):
            add(
                technical.get("technicalSha256")
                == technical_independence.get("preContextSha256"),
                "technicalSetup hash differs from independence hash",
            )
            try:
                add(
                    derive_technical_sha256(technical)
                    == technical_independence.get("preContextSha256"),
                    "technicalIndependence hash differs from deterministic technical payload",
                )
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
        for field, lookup in (
            ("sourceIds", source_by_id),
            ("claimIds", claim_by_id),
            ("bridgeIds", bridge_by_id),
        ):
            values = decision.get(field)
            add(
                isinstance(values, list) and bool(values),
                f"decision.{field} must be a non-empty array",
            )
            if isinstance(values, list):
                add(
                    len(values) == len(set(values)),
                    f"decision.{field} contains duplicates",
                )
                for value in values:
                    add(value in lookup, f"decision.{field} has unresolved ID {value}")
        if "businessDrivers" in packet:
            business_drivers = packet.get("businessDrivers")
            if business_drivers is None:
                errors.append("businessDrivers must be an object when present")
            else:
                integration = (
                    business_drivers.get("decisionIntegration")
                    if isinstance(business_drivers, dict)
                    else None
                )
                integration_status = (
                    integration.get("status")
                    if isinstance(integration, dict)
                    else integration
                )
                add(
                    integration_status == "supplemental_not_incorporated",
                    "research-only Business Drivers must be supplemental_not_incorporated",
                )
                if isinstance(integration, dict):
                    add(
                        integration.get("inputBindings") == [],
                        "research-only Business Drivers cannot carry valuation input bindings",
                    )
                errors.extend(
                    validate_business_drivers(
                        business_drivers,
                        sources=sources,
                        context_claims=claims,
                        context_bridges=bridges,
                        valuation_model=valuation,
                        decision=decision,
                        research_date=packet.get("researchDate"),
                    )
                )
        errors.extend(validate_integrated_views(packet))
        return errors
    errors.extend(decision_prose_errors(decision, bridges))
    scenario_policy = valuation.get("scenarioPolicy")
    policy_errors = (
        validate_scenario_policy_v3(scenario_policy, sources=sources)
        if isinstance(scenario_policy, dict)
        and scenario_policy.get("schemaVersion") == "scenario-policy-v3"
        else validate_valuation_policy(scenario_policy, sources=sources)
    )
    errors.extend(policy_errors)
    if isinstance(scenario_policy, dict):
        add(scenario_policy.get("ticker") == packet.get("ticker"), "scenarioPolicy ticker differs from canonical ticker")
        add(scenario_policy.get("asOfDate") == packet.get("marketDataDate"), "scenarioPolicy asOfDate differs from marketDataDate")
        if _is_preprofit_policy(scenario_policy):
            add(
                scenario_policy.get("instrumentId")
                == listed_instrument.get("instrumentId"),
                "scenarioPolicy instrumentId differs from listedInstrument",
            )
            scenario_contract = _preprofit_policy_contract(scenario_policy)
            add(
                isinstance(scenario_contract, dict)
                and _version_tuple(packet.get("packetVersion"))
                >= scenario_contract["packetVersion"],
                "qualified V4/V5 scenario policy requires its packet-version boundary",
            )
            try:
                expected_policy_identity = _preprofit_policy_identity(scenario_policy)
                add(
                    valuation.get("policy") == expected_policy_identity,
                    "valuationModel.policy differs from deterministic V4/V5 policy identity",
                )
            except CanonicalPacketError as exc:
                errors.append(str(exc))
        else:
            add(
                "policy" not in valuation,
                "valuationModel.policy is only supported for scenario-policy-v4/v5",
            )
    errors.extend(
        financial_history_errors(
            packet.get("financialHistory"),
            scenario_policy=scenario_policy,
            source_by_id=source_by_id,
        )
    )
    errors.extend(
        prior_setup_backtest_errors(
            packet.get("priorSetupBacktest"),
            ticker=packet.get("ticker"),
            research_date=packet.get("researchDate"),
            listed_instrument=listed_instrument,
            source_by_id=source_by_id,
        )
    )
    errors.extend(validate_technical_entry(technical))
    current = valuation.get("currentPrice")
    scenarios = valuation.get("scenarios") if isinstance(valuation.get("scenarios"), list) else []
    expected_valuation_entry_policy: dict[str, Any] | None = None
    if _number(current) and float(current) > 0 and len(scenarios) == 3 and all(
        isinstance(row, dict) and _number(row.get("probability")) and _number(row.get("targetPrice"))
        for row in scenarios
    ):
        expected_target = sum(float(row["probability"]) * float(row["targetPrice"]) for row in scenarios)
        expected_return = expected_target / float(current) - 1
        probability_loss = sum(float(row["probability"]) for row in scenarios if float(row["targetPrice"]) < float(current))
        weighted_loss = sum(
            float(row["probability"]) * (1 - float(row["targetPrice"]) / float(current))
            for row in scenarios if float(row["targetPrice"]) < float(current)
        )
        conditional_loss = weighted_loss / probability_loss if probability_loss else 0.0
        add(_close(sum(float(row["probability"]) for row in scenarios), 1), "scenario probabilities do not sum to one")
        add({row.get("id") for row in scenarios} == {"bear", "base", "bull"}, "scenario IDs must be bear/base/bull")
        add(_close(valuation.get("expectedTarget"), expected_target), "expectedTarget does not recalculate")
        add(_close(valuation.get("expectedReturn"), expected_return), "expectedReturn does not recalculate")
        add(_close(valuation.get("probabilityOfLoss"), probability_loss), "probabilityOfLoss does not recalculate")
        add(_close(valuation.get("conditionalExpectedLoss"), conditional_loss), "conditionalExpectedLoss does not recalculate")
        for row in scenarios:
            add(_close(row.get("return"), float(row["targetPrice"]) / float(current) - 1), f"scenario {row.get('id')} return does not recalculate")
        if isinstance(scenario_policy, dict) and isinstance(scenario_policy.get("scenarios"), list):
            add(scenarios == scenario_policy["scenarios"], "valuation scenarios differ from deterministic scenarioPolicy")
            policy_current = _scenario_policy_current_price(scenario_policy)
            add(_close(current, policy_current), "valuation currentPrice differs from scenarioPolicy")
            policy_anchors = _scenario_policy_anchors(scenario_policy)
            policy_revenue = policy_anchors.get("ltmRevenue", {}).get("value")
            add(_close(valuation.get("latestRevenue"), policy_revenue), "valuation latestRevenue differs from scenarioPolicy")
            add(valuation.get("horizonMonths") == scenario_policy.get("horizonMonths"), "valuation horizonMonths differs from scenarioPolicy")
            add(valuation.get("method") == scenario_policy.get("methodVersion"), "valuation method differs from scenarioPolicy")
        two_x = valuation.get("twoX") if isinstance(valuation.get("twoX"), dict) else {}
        qualifying = sum(float(row["probability"]) for row in scenarios if float(row["targetPrice"]) >= 2 * float(current))
        add(_close(two_x.get("qualifyingProbability"), qualifying), "2x probability does not recalculate")
        add(_close(two_x.get("requiredPrice"), 2 * float(current)), "2x required price does not recalculate")
        try:
            expected_two_x = derive_two_x_verdict(current, scenarios)
            required_return, maximum_loss = decision_hurdles_for_scenario_policy(
                scenario_policy if isinstance(scenario_policy, dict) else None
            )
            expected_recommendation = derive_recommendation_class(
                data_quality=(scenario_policy or {}).get("valuationDataQuality"),
                current_price=current,
                expected_return=expected_return,
                loss_probability=probability_loss,
                scenarios=scenarios,
                required_expected_return=required_return,
                maximum_loss_probability=maximum_loss,
            )
            add(two_x.get("verdict") in TWO_X_VERDICTS, "valuation 2x verdict is not controlled")
            add(two_x.get("verdict") == expected_two_x, "valuation 2x verdict does not recalculate")
            add(decision.get("twoXVerdict") in TWO_X_VERDICTS, "decision 2x verdict is not controlled")
            add(decision.get("twoXVerdict") == expected_two_x, "decision 2x verdict does not recalculate")
            add(decision.get("recommendationClass") in RECOMMENDATION_CLASSES, "decision recommendationClass is not controlled")
            add(decision.get("recommendationClass") == expected_recommendation, "decision recommendationClass does not recalculate")
            expected_valuation_entry_policy = derive_valuation_entry_policy(
                data_quality=(scenario_policy or {}).get("valuationDataQuality"),
                scenarios=scenarios,
                required_expected_return=required_return,
                maximum_loss_probability=maximum_loss,
            )
            add(
                valuation.get("entryPolicy") == expected_valuation_entry_policy,
                "valuationModel.entryPolicy does not recalculate",
            )
        except DecisionPolicyError as exc:
            errors.append(str(exc))
    else:
        errors.append("valuation scenarios/currentPrice are invalid")

    add(_close(decision.get("currentPrice"), current), "decision currentPrice differs from valuation")
    add(_close(decision.get("expectedReturn"), valuation.get("expectedReturn")), "decision expectedReturn differs from valuation")
    add(_close(decision.get("lossProbability"), valuation.get("probabilityOfLoss")), "decision lossProbability differs from valuation")
    add(_close(decision.get("twoXRequiredPrice"), 2 * float(current)) if _number(current) else False, "decision twoXRequiredPrice does not recalculate")
    add(decision.get("technicalPosture") in TECHNICAL_POSTURES, "decision technical posture is not controlled")
    add(decision.get("technicalPosture") == technical.get("posture"), "decision technical posture differs from technical setup")
    add(
        isinstance(valuation.get("entryPolicy"), dict)
        and valuation.get("entryPolicy", {}).get("methodVersion")
        == VALUATION_ENTRY_POLICY_VERSION,
        "valuationModel.entryPolicy method is invalid",
    )
    if expected_valuation_entry_policy is not None:
        try:
            expected_actionable_entry_policy = derive_actionable_entry_policy(
                valuation_entry_policy=expected_valuation_entry_policy,
                technical_buy_range=technical.get("buyRange"),
            )
            add(
                decision.get("entryPolicy") == expected_actionable_entry_policy,
                "decision.entryPolicy does not recalculate",
            )
            add(
                decision.get("entryPolicy", {}).get("methodVersion")
                == ACTIONABLE_ENTRY_POLICY_VERSION
                if isinstance(decision.get("entryPolicy"), dict)
                else False,
                "decision.entryPolicy method is invalid",
            )
            add(
                _close(
                    decision.get("valuationEntryCeiling"),
                    expected_actionable_entry_policy["valuationEntryCeiling"],
                ),
                "decision valuationEntryCeiling differs from valuation policy",
            )
            add(
                decision.get("technicalBuyRange")
                == expected_actionable_entry_policy["technicalBuyRange"],
                "decision technicalBuyRange differs from OHLCV technical setup",
            )
            add(
                decision.get("actionableBuyRange")
                == expected_actionable_entry_policy["actionableBuyRange"],
                "decision actionableBuyRange does not match the valuation/technical intersection",
            )
            add(
                decision.get("buyRange")
                == expected_actionable_entry_policy["actionableBuyRange"],
                "decision buyRange must alias actionableBuyRange",
            )
            if decision.get("actionableBuyRange") == decision.get("technicalBuyRange"):
                add(
                    expected_actionable_entry_policy["bindingConstraint"]
                    in {"technical", "valuation_and_technical"},
                    "decision silently duplicates the technical range without a nonbinding valuation ceiling",
                )
        except DecisionPolicyError as exc:
            errors.append(str(exc))
    add(_close(technical.get("currentPrice"), current), "technical currentPrice differs from valuation")
    add(technical.get("asOfDate") == packet.get("marketDataDate"), "technical asOfDate differs from marketDataDate")
    instrument_id = (
        listed_instrument.get("instrumentId")
        if isinstance(listed_instrument, dict)
        else None
    )
    add(
        isinstance(technical.get("instrumentId"), str)
        and bool(technical.get("instrumentId", "").strip()),
        "technicalSetup.instrumentId must be a nonblank string",
    )
    add(
        technical.get("instrumentId") == instrument_id,
        "technicalSetup.instrumentId differs from listedInstrument",
    )
    add(
        isinstance(decision.get("instrumentId"), str)
        and bool(decision.get("instrumentId", "").strip()),
        "decision.instrumentId must be a nonblank string",
    )
    add(
        decision.get("instrumentId") == instrument_id,
        "decision.instrumentId differs from listedInstrument",
    )
    add(
        decision.get("instrumentId") == technical.get("instrumentId"),
        "decision.instrumentId differs from technicalSetup",
    )
    if isinstance(listed_instrument, dict) and listed_instrument.get("instrumentType") == "adr":
        vehicle = str(decision.get("vehicle", ""))
        ticker_pattern = re.escape(str(listed_instrument.get("ticker", "")))
        add(
            bool(
                re.search(
                    rf"(?<![A-Z0-9.-]){ticker_pattern}(?![A-Z0-9.-])",
                    vehicle,
                    re.I,
                )
            ),
            "decision.vehicle must identify the listed ADR ticker",
        )
        add(
            bool(re.search(r"\bADR\b", vehicle, re.I)),
            "decision.vehicle must identify the security as an ADR",
        )
    for source_id in technical.get("sourceIds", []) if isinstance(technical.get("sourceIds"), list) else []:
        add(source_id in source_by_id, f"technical setup has unresolved source {source_id}")
    decision_scenarios = decision.get("scenarios") if isinstance(decision.get("scenarios"), list) else []
    try:
        decision_by_id = scenarios_by_id(decision_scenarios)
        valuation_by_id = scenarios_by_id(scenarios)
        for scenario_id in ("bear", "base", "bull"):
            for field in ("probability", "targetPrice"):
                add(
                    _close(decision_by_id[scenario_id].get(field), valuation_by_id[scenario_id].get(field)),
                    f"decision {scenario_id} {field} differs from valuation",
                )
    except DecisionPolicyError as exc:
        errors.append(str(exc))
    if isinstance(technical_independence, dict):
        add(technical.get("technicalSha256") == technical_independence.get("preContextSha256"), "technicalSetup hash differs from independence hash")
        try:
            add(
                derive_technical_sha256(technical) == technical_independence.get("preContextSha256"),
                "technicalIndependence hash differs from deterministic technical payload",
            )
        except (TypeError, ValueError) as exc:
            errors.append(str(exc))
    for field, lookup in (("sourceIds", source_by_id), ("claimIds", claim_by_id), ("bridgeIds", bridge_by_id)):
        values = decision.get(field)
        add(isinstance(values, list), f"decision.{field} must be an array")
        for value in values if isinstance(values, list) else []:
            add(value in lookup, f"decision.{field} has unresolved ID {value}")
    dilution = decision.get("dilution")
    if isinstance(dilution, dict):
        basic, diluted, reported = dilution.get("basicShares"), dilution.get("dilutedShares"), dilution.get("dilutionPct")
        add(_number(basic) and float(basic) > 0, "decision.dilution.basicShares must be positive")
        add(_number(diluted) and _number(basic) and float(diluted) >= float(basic), "decision.dilution.dilutedShares is invalid")
        if _number(basic) and float(basic) > 0 and _number(diluted):
            add(_close(reported, float(diluted) / float(basic) - 1), "decision dilutionPct does not recalculate")
        if isinstance(scenario_policy, dict):
            if _is_preprofit_policy(scenario_policy):
                try:
                    policy_basic, policy_diluted = (
                        _preprofit_decision_share_basis(scenario_policy)
                    )
                except DecisionPolicyError as exc:
                    policy_basic, policy_diluted = None, None
                    errors.append(str(exc))
                add(
                    _close(basic, policy_basic),
                    "decision basicShares differs from pre-profit V4/V5 point-in-time basic shares",
                )
                add(
                    _close(diluted, policy_diluted),
                    "decision dilutedShares differs from pre-profit V4/V5 base final shares",
                )
            else:
                policy_shares = (
                    _scenario_policy_anchors(scenario_policy)
                    .get("dilutedShares", {})
                    .get("value")
                )
                add(
                    _close(diluted, policy_shares),
                    "decision dilutedShares differs from latest reported scenarioPolicy shares",
                )
    else:
        errors.append("decision.dilution must be an object")
    if "businessDrivers" in packet:
        if packet.get("businessDrivers") is None:
            errors.append("businessDrivers must be an object when present")
        else:
            if _is_preprofit_policy(scenario_policy):
                integration = packet.get("businessDrivers", {}).get(
                    "decisionIntegration"
                )
                integration_status = (
                    integration.get("status")
                    if isinstance(integration, dict)
                    else integration
                )
                add(
                    integration_status == "supplemental_not_incorporated",
                    "pre-profit V4/V5 Business Drivers must be supplemental_not_incorporated",
                )
                if isinstance(integration, dict):
                    add(
                        integration.get("inputBindings") == [],
                        "pre-profit V4/V5 Business Drivers cannot carry valuation input bindings",
                    )
            errors.extend(
                validate_business_drivers(
                    packet.get("businessDrivers"),
                    sources=sources,
                    context_claims=claims,
                    context_bridges=bridges,
                    valuation_model=valuation,
                    decision=decision,
                    research_date=packet.get("researchDate"),
                )
            )
    errors.extend(validate_integrated_views(packet))
    return errors


def write_canonical_packet(path: str | Path, packet: dict[str, Any]) -> str:
    """Write deterministic bytes atomically and return their SHA-256."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = canonical_json_bytes(packet)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(payload)
    temporary.replace(destination)
    return hashlib.sha256(payload).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise CanonicalPacketError(f"{path} must contain a JSON object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    normalize = subparsers.add_parser("normalize")
    normalize.add_argument("--input", type=Path, required=True)
    normalize.add_argument("--manifest", type=Path)
    normalize.add_argument("--context-packet", type=Path)
    normalize.add_argument("--output", type=Path, required=True)
    validate = subparsers.add_parser("validate")
    validate.add_argument("input", type=Path)
    hash_parser = subparsers.add_parser("hash")
    hash_parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "normalize":
            normalized = normalize_canonical_packet(
                _load(args.input),
                manifest=_load(args.manifest) if args.manifest else None,
                context_packet=_load(args.context_packet) if args.context_packet else None,
            )
            errors = validate_canonical_packet(normalized)
            if errors:
                print(json.dumps({"ok": False, "errors": errors}, indent=2))
                return 1
            digest = write_canonical_packet(args.output, normalized)
            print(json.dumps({"ok": True, "output": str(args.output), "sha256": digest}))
            return 0
        if args.command == "validate":
            errors = validate_canonical_packet(_load(args.input))
            print(json.dumps({"ok": not errors, "errors": errors}, indent=2))
            return 0 if not errors else 1
        print(json.dumps({"sha256": sha256_file(args.input)}))
        return 0
    except (OSError, json.JSONDecodeError, CanonicalPacketError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

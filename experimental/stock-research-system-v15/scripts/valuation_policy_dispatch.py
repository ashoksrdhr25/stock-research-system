#!/usr/bin/env python3
"""Version-exact dispatcher for the V2 through V5 valuation policies."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, Mapping

from issuer_adjusted_scenario_policy import (
    INPUT_SCHEMA_VERSION as ISSUER_ADJUSTED_INPUT_SCHEMA_VERSION,
    OUTPUT_SCHEMA_VERSION as ISSUER_ADJUSTED_OUTPUT_SCHEMA_VERSION,
    IssuerAdjustedScenarioPolicyError,
    build_issuer_adjusted_scenario_policy,
)
from controlled_capital_claims_scenario_policy import (
    INPUT_SCHEMA_VERSION as CONTROLLED_CLAIMS_INPUT_SCHEMA_VERSION,
    METHOD_VERSION as CONTROLLED_CLAIMS_METHOD_VERSION,
    OUTPUT_SCHEMA_VERSION as CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION,
    ControlledCapitalClaimsScenarioPolicyError,
    build_controlled_capital_claims_scenario_policy,
    validate_controlled_capital_claims_scenario_policy,
)
from preprofit_capital_intensive_scenario_policy import (
    INPUT_SCHEMA_VERSION as PREPROFIT_INPUT_SCHEMA_VERSION,
    OUTPUT_SCHEMA_VERSION as PREPROFIT_OUTPUT_SCHEMA_VERSION,
    PreprofitCapitalIntensiveScenarioPolicyError,
    build_preprofit_capital_intensive_scenario_policy,
    validate_preprofit_capital_intensive_scenario_policy,
)
from scenario_policy import (
    INPUT_SCHEMA_VERSION as ORDINARY_INPUT_SCHEMA_VERSION,
    OUTPUT_SCHEMA_VERSION as ORDINARY_OUTPUT_SCHEMA_VERSION,
    ScenarioPolicyError,
    build_scenario_policy,
    validate_scenario_policy,
)


SUPPORTED_INPUT_SCHEMA_VERSIONS = (
    ORDINARY_INPUT_SCHEMA_VERSION,
    ISSUER_ADJUSTED_INPUT_SCHEMA_VERSION,
    PREPROFIT_INPUT_SCHEMA_VERSION,
    CONTROLLED_CLAIMS_INPUT_SCHEMA_VERSION,
)
SUPPORTED_OUTPUT_SCHEMA_VERSIONS = (
    ORDINARY_OUTPUT_SCHEMA_VERSION,
    ISSUER_ADJUSTED_OUTPUT_SCHEMA_VERSION,
    PREPROFIT_OUTPUT_SCHEMA_VERSION,
    CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION,
)

SELECTION_INPUT_SCHEMA_VERSION_V2 = "valuation-policy-selection-input-v2"
SELECTION_OUTPUT_SCHEMA_VERSION_V2 = "valuation-policy-selection-v2"
POLICY_SET_VERSION_V2 = "valuation-policy-set-v2"
VALUATION_ELIGIBILITY_SCHEMA_VERSION_V2 = "valuation-eligibility-v2"
SELECTION_INPUT_SCHEMA_VERSION_V3 = "valuation-policy-selection-input-v3"
SELECTION_OUTPUT_SCHEMA_VERSION_V3 = "valuation-policy-selection-v3"
POLICY_SET_VERSION_V3 = "valuation-policy-set-v3"
VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3 = "valuation-eligibility-v3"

# Compatibility aliases remain pinned to policy-set V2.  Existing callers and
# frozen V2 selection fixtures therefore reconstruct without a version switch.
SELECTION_INPUT_SCHEMA_VERSION = SELECTION_INPUT_SCHEMA_VERSION_V2
SELECTION_OUTPUT_SCHEMA_VERSION = SELECTION_OUTPUT_SCHEMA_VERSION_V2
POLICY_SET_VERSION = POLICY_SET_VERSION_V2
PREPROFIT_POLICY_ID = "preprofit_capital_intensive_peer_forward_gp"
POLICY_ORDER = (
    "ordinary_source_forward",
    "ordinary_reported_trend",
    "issuer_adjusted_reported_trend",
    PREPROFIT_POLICY_ID,
)
POLICY_SPECS_V2 = {
    "ordinary_source_forward": {
        "inputSchemaVersion": ORDINARY_INPUT_SCHEMA_VERSION,
        "outputSchemaVersion": ORDINARY_OUTPUT_SCHEMA_VERSION,
        "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
        "forecastMode": "source_forward",
    },
    "ordinary_reported_trend": {
        "inputSchemaVersion": ORDINARY_INPUT_SCHEMA_VERSION,
        "outputSchemaVersion": ORDINARY_OUTPUT_SCHEMA_VERSION,
        "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
        "forecastMode": "reported_trend",
    },
    "issuer_adjusted_reported_trend": {
        "inputSchemaVersion": ISSUER_ADJUSTED_INPUT_SCHEMA_VERSION,
        "outputSchemaVersion": ISSUER_ADJUSTED_OUTPUT_SCHEMA_VERSION,
        "methodVersion": "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1",
        "forecastMode": "issuer_adjusted_reported_trend",
    },
    PREPROFIT_POLICY_ID: {
        "inputSchemaVersion": PREPROFIT_INPUT_SCHEMA_VERSION,
        "outputSchemaVersion": PREPROFIT_OUTPUT_SCHEMA_VERSION,
        "methodVersion": "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1",
        "forecastMode": PREPROFIT_POLICY_ID,
    },
}
POLICY_SPECS_V3 = copy.deepcopy(POLICY_SPECS_V2)
POLICY_SPECS_V3[PREPROFIT_POLICY_ID] = {
    "inputSchemaVersion": CONTROLLED_CLAIMS_INPUT_SCHEMA_VERSION,
    "outputSchemaVersion": CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION,
    "methodVersion": CONTROLLED_CLAIMS_METHOD_VERSION,
    "forecastMode": PREPROFIT_POLICY_ID,
}
POLICY_SPECS = POLICY_SPECS_V2
SELECTION_CONFIGS = {
    SELECTION_INPUT_SCHEMA_VERSION_V2: {
        "outputSchemaVersion": SELECTION_OUTPUT_SCHEMA_VERSION_V2,
        "policySetVersion": POLICY_SET_VERSION_V2,
        "policySpecs": POLICY_SPECS_V2,
    },
    SELECTION_INPUT_SCHEMA_VERSION_V3: {
        "outputSchemaVersion": SELECTION_OUTPUT_SCHEMA_VERSION_V3,
        "policySetVersion": POLICY_SET_VERSION_V3,
        "policySpecs": POLICY_SPECS_V3,
    },
}


class ValuationPolicyDispatchError(ValueError):
    """Raised when a caller requests an unsupported or malformed policy version."""


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _selection_error(message: str) -> ValuationPolicyDispatchError:
    return ValuationPolicyDispatchError(f"VALUATION_POLICY_SELECTION_BLOCKED: {message}")


def _nonblank_ids(value: Any, *, path: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise _selection_error(f"{path} must be a non-empty array")
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise _selection_error(f"{path}[{index}] must be a nonblank ID")
        if item in result:
            raise _selection_error(f"{path} contains duplicate {item}")
        result.append(item)
    return sorted(result)


def _candidate_identity(raw: Mapping[str, Any], policy_id: str) -> tuple[Any, Any, Any]:
    if policy_id == PREPROFIT_POLICY_ID:
        target_inputs = raw.get("targetInputs")
        if not isinstance(target_inputs, Mapping):
            return None, None, None
        market = raw.get("marketComparison")
        current = market.get("currentPrice") if isinstance(market, Mapping) else None
        return target_inputs.get("ticker"), target_inputs.get("asOfDate"), current
    current = raw.get("currentPrice")
    return raw.get("ticker"), raw.get("asOfDate"), current


def _normalized_frozen_quote(
    value: Any, *, market_data_as_of: str, path: str
) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise _selection_error(f"{path} must be an evidence object")
    price = value.get("value")
    if (
        not isinstance(price, (int, float))
        or isinstance(price, bool)
        or float(price) <= 0
    ):
        raise _selection_error(f"{path}.value must be positive")
    basis = value.get("basis")
    unit = value.get("unit")
    if not isinstance(basis, str) or not basis.strip():
        raise _selection_error(f"{path}.basis must be nonblank")
    if not isinstance(unit, str) or not unit.strip():
        raise _selection_error(f"{path}.unit must be nonblank")
    source_ids = _nonblank_ids(value.get("sourceIds"), path=f"{path}.sourceIds")
    primary_source_ids = _nonblank_ids(
        value.get("primarySourceIds"), path=f"{path}.primarySourceIds"
    )
    if not set(primary_source_ids) <= set(source_ids):
        raise _selection_error(f"{path}.primarySourceIds must be a subset of sourceIds")
    observed_at = value.get("observedAt", market_data_as_of)
    if observed_at != market_data_as_of:
        raise _selection_error(
            f"{path} observation date must equal selection marketDataAsOf"
        )
    # V2/V3 name the listed-security quote in its trading currency while the
    # USD-only V4 contract names USD explicitly.  Those are the same economic
    # unit for the shared USD-listed instrument; no other unit alias is
    # accepted by this selector comparison.
    normalized_unit = (
        "listed_security_price"
        if unit
        in {
            "trading_currency_per_listed_security",
            "usd_per_listed_security",
        }
        else unit
    )
    return {
        "value": float(price),
        "basis": basis,
        "unit": normalized_unit,
        "observedAt": observed_at,
        "sourceIds": source_ids,
        "primarySourceIds": primary_source_ids,
    }


def _embedded_source_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, Mapping):
        for key, child in value.items():
            if key in {"sourceIds", "primarySourceIds"} and isinstance(child, list):
                found.update(item for item in child if isinstance(item, str) and item)
            else:
                found.update(_embedded_source_ids(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_embedded_source_ids(child))
    return found


def _normalize_selection_input(raw: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise _selection_error("selection input must be an object")
    value = copy.deepcopy(dict(raw))
    expected = {
        "schemaVersion",
        "policySetVersion",
        "ticker",
        "asOfDate",
        "marketDataAsOf",
        "candidates",
    }
    if set(value) != expected:
        raise _selection_error(
            "selection input must contain exact fields; "
            f"missing={sorted(expected - set(value))}, extras={sorted(set(value) - expected)}"
        )
    selection_schema = value.get("schemaVersion")
    config = SELECTION_CONFIGS.get(selection_schema)
    if config is None:
        raise _selection_error(
            "schemaVersion must be one of " f"{sorted(SELECTION_CONFIGS)}"
        )
    policy_set_version = config["policySetVersion"]
    policy_specs = config["policySpecs"]
    if value.get("policySetVersion") != policy_set_version:
        raise _selection_error(
            f"policySetVersion must be {policy_set_version}"
        )
    ticker = str(value.get("ticker") or "").strip().upper()
    if not ticker or len(ticker) > 12:
        raise _selection_error("ticker is invalid")
    try:
        as_of = date.fromisoformat(str(value.get("asOfDate"))).isoformat()
        market_as_of = date.fromisoformat(str(value.get("marketDataAsOf"))).isoformat()
    except (TypeError, ValueError) as exc:
        raise _selection_error("asOfDate and marketDataAsOf must be ISO dates") from exc
    if date.fromisoformat(market_as_of) > date.fromisoformat(as_of):
        raise _selection_error("marketDataAsOf cannot be after asOfDate")
    candidates = value.get("candidates")
    if not isinstance(candidates, list) or len(candidates) != len(POLICY_ORDER):
        raise _selection_error("candidates must cover exactly the installed policy order")
    normalized_candidates: list[dict[str, Any]] = []
    observed_quotes: list[dict[str, Any]] = []
    for index, (candidate, expected_policy_id) in enumerate(zip(candidates, POLICY_ORDER)):
        path = f"candidates[{index}]"
        if not isinstance(candidate, Mapping):
            raise _selection_error(f"{path} must be an object")
        if set(candidate) != {"policyId", "input", "sourceIds"}:
            raise _selection_error(f"{path} must contain policyId, input, and sourceIds")
        if candidate.get("policyId") != expected_policy_id:
            raise _selection_error(
                f"{path}.policyId must be {expected_policy_id}; policy order is immutable"
            )
        candidate_input = candidate.get("input")
        if not isinstance(candidate_input, Mapping):
            raise _selection_error(f"{path}.input must be an object")
        candidate_input = copy.deepcopy(dict(candidate_input))
        spec = policy_specs[expected_policy_id]
        if candidate_input.get("schemaVersion") != spec["inputSchemaVersion"]:
            raise _selection_error(
                f"{path}.input.schemaVersion must be {spec['inputSchemaVersion']}"
            )
        if expected_policy_id != PREPROFIT_POLICY_ID:
            if candidate_input.get("forecastMode") != spec["forecastMode"]:
                raise _selection_error(
                    f"{path}.input.forecastMode must be {spec['forecastMode']}"
                )
            if candidate_input.get("horizonMonths") != 18:
                raise _selection_error(f"{path}.input.horizonMonths must be 18")
            anchors = candidate_input.get("anchors")
            required_base_anchors = {
                "ltmRevenue",
                "ltmOperatingIncome",
                "priorLtmRevenue",
                "priorLtmOperatingIncome",
                "dilutedShares",
            }
            if not isinstance(anchors, Mapping) or not required_base_anchors <= set(anchors):
                raise _selection_error(
                    f"{path}.input must carry the complete reported base-anchor set"
                )
            if expected_policy_id == "issuer_adjusted_reported_trend":
                required_adjusted_fields = {
                    "issuerAdjustedPeriods",
                    "issuerAdjustedBridges",
                    "adjustmentDefinitionSha256",
                    "contingentDilutionEffects",
                }
                if not required_adjusted_fields <= set(candidate_input):
                    raise _selection_error(
                        f"{path}.input must carry the attempted issuer-adjusted reconciliation fields"
                    )
        else:
            target_inputs = candidate_input.get("targetInputs")
            if isinstance(target_inputs, Mapping):
                predecessor = target_inputs.get("predecessorPolicyAttempts")
                if predecessor not in (None, []):
                    raise _selection_error(
                        f"{path}.input predecessorPolicyAttempts must be absent or empty; the selector derives them"
                    )
                target_inputs = copy.deepcopy(dict(target_inputs))
                target_inputs.pop("predecessorPolicyAttempts", None)
                candidate_input["targetInputs"] = target_inputs
        candidate_ticker, candidate_as_of, candidate_quote = _candidate_identity(
            candidate_input, expected_policy_id
        )
        if candidate_ticker is None or str(candidate_ticker).strip().upper() != ticker:
            raise _selection_error(f"{path}.input ticker differs from selection ticker")
        if candidate_as_of is None or str(candidate_as_of) != as_of:
            raise _selection_error(f"{path}.input asOfDate differs from selection asOfDate")
        observed_quotes.append(
            _normalized_frozen_quote(
                candidate_quote,
                market_data_as_of=market_as_of,
                path=f"{path}.input currentPrice",
            )
        )
        candidate_source_ids = _nonblank_ids(
            candidate.get("sourceIds"), path=f"{path}.sourceIds"
        )
        embedded_source_ids = sorted(_embedded_source_ids(candidate_input))
        if candidate_source_ids != embedded_source_ids:
            raise _selection_error(
                f"{path}.sourceIds must equal the source union embedded in the attempted input"
            )
        normalized_candidates.append(
            {
                "policyId": expected_policy_id,
                "input": candidate_input,
                "sourceIds": candidate_source_ids,
            }
        )
    if any(quote != observed_quotes[0] for quote in observed_quotes[1:]):
        raise _selection_error(
            "candidate current prices must use the same frozen quote evidence"
        )
    return {
        "schemaVersion": selection_schema,
        "policySetVersion": policy_set_version,
        "ticker": ticker,
        "asOfDate": as_of,
        "marketDataAsOf": market_as_of,
        "candidates": normalized_candidates,
    }


def _anchor_number(raw: Mapping[str, Any], name: str) -> float | None:
    anchors = raw.get("anchors")
    anchor = anchors.get(name) if isinstance(anchors, Mapping) else None
    value = anchor.get("value") if isinstance(anchor, Mapping) else None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _reason_codes(
    policy_id: str, message: str, raw: Mapping[str, Any]
) -> list[str]:
    lowered = message.lower()
    if policy_id == "ordinary_source_forward":
        if (_anchor_number(raw, "ltmOperatingIncome") or 0) <= 0:
            return ["nonpositive_reported_operating_income"]
        if "source" in lowered or "forward" in lowered or "horizon" in lowered:
            return [
                "missing_same_horizon_forward_evidence",
                "ordinary_policy_input_ineligible",
            ]
        return ["ordinary_policy_input_ineligible"]
    if policy_id == "ordinary_reported_trend":
        current = _anchor_number(raw, "ltmOperatingIncome")
        prior = _anchor_number(raw, "priorLtmOperatingIncome")
        if current is None or prior is None or min(current, prior) <= 0:
            return ["nonpositive_reported_operating_income"]
        return ["ordinary_policy_input_ineligible"]
    if policy_id == "issuer_adjusted_reported_trend":
        current = _anchor_number(raw, "ltmOperatingIncome")
        prior = _anchor_number(raw, "priorLtmOperatingIncome")
        if (
            current is not None
            and prior is not None
            and min(current, prior) <= 0
        ):
            return ["nonpositive_issuer_adjusted_operating_income"]
        return ["incomplete_issuer_adjusted_reconciliation"]
    if raw.get("schemaVersion") == CONTROLLED_CLAIMS_INPUT_SCHEMA_VERSION:
        if (
            "common-value pool" in lowered
            or "common-equity" in lowered
            or "unique consistent positive solution" in lowered
        ):
            return ["nonpositive_or_unsolved_common_equity"]
        if any(
            token in lowered
            for token in (
                "capitalclaimbasis",
                "capital-claim",
                "capital claim",
                "claim ledger",
                "claim ids",
                "convertible-debt claims",
                "preferred claims",
                "reported anchor",
                "distributions are zero",
                "payoffmodel",
                "conversionsharebasis",
                "offsetdisposition",
                "convertible debt",
                "convertibledebt",
                "preferred equity",
                "preferredequity",
            )
        ):
            return ["missing_or_invalid_controlled_capital_claim_ledger"]
        if "gross profit" in lowered:
            return ["nonpositive_or_missing_reported_gross_profit"]
        if (
            "sharecount" in lowered
            or "share count" in lowered
            or "basic-share" in lowered
            or "claim universe" in lowered
        ):
            return ["incomplete_point_in_time_share_claims"]
        if "capital intensity" in lowered or "cash capex" in lowered:
            return ["capital_intensity_below_policy_minimum"]
        if "peer" in lowered:
            return ["missing_or_invalid_predeclared_peer_set"]
        if "forward" in lowered or "horizon" in lowered or "gross margin" in lowered:
            return ["missing_same_horizon_forward_gross_profit_evidence"]
        if "funding" in lowered or "cash" in lowered or "debt" in lowered:
            return ["missing_conservative_net_funding_evidence"]
        return ["preprofit_policy_input_ineligible"]
    if "gross profit" in lowered:
        return ["nonpositive_or_missing_reported_gross_profit"]
    if "convertible" in lowered:
        return ["unsupported_convertible_claim_interaction"]
    if (
        "sharecount" in lowered
        or "share count" in lowered
        or "basic-share" in lowered
        or "claim universe" in lowered
    ):
        return ["incomplete_point_in_time_share_claims"]
    if "capital intensity" in lowered or "cash capex" in lowered:
        return ["capital_intensity_below_policy_minimum"]
    if "peer" in lowered:
        return ["missing_or_invalid_predeclared_peer_set"]
    if "forward" in lowered or "horizon" in lowered or "gross margin" in lowered:
        return ["missing_same_horizon_forward_gross_profit_evidence"]
    if "funding" in lowered or "cash" in lowered or "debt" in lowered:
        return ["missing_conservative_net_funding_evidence"]
    return ["preprofit_policy_input_ineligible"]


def _predecessor_projection(attempts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    projected: list[dict[str, Any]] = []
    for attempt in attempts:
        if attempt["policyId"] == PREPROFIT_POLICY_ID:
            break
        if attempt["status"] != "ineligible":
            raise _selection_error("V4 cannot run after an eligible predecessor")
        projected.append(
            {
                "policyId": attempt["policyId"],
                "methodVersion": attempt["methodVersion"],
                "status": "ineligible",
                "reasonCodes": copy.deepcopy(attempt["reasonCodes"]),
                "sourceIds": copy.deepcopy(attempt["sourceIds"]),
            }
        )
    return projected


def _build_candidate(
    policy_id: str,
    raw: Mapping[str, Any],
    *,
    attempts: list[dict[str, Any]],
    sources: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    candidate = copy.deepcopy(dict(raw))
    if policy_id == PREPROFIT_POLICY_ID:
        target_inputs = candidate.get("targetInputs")
        if not isinstance(target_inputs, Mapping):
            raise PreprofitCapitalIntensiveScenarioPolicyError(
                "PREPROFIT_CAPITAL_INTENSIVE_BLOCKED: targetInputs must be an object"
            )
        target_inputs = copy.deepcopy(dict(target_inputs))
        target_inputs["predecessorPolicyAttempts"] = _predecessor_projection(attempts)
        candidate["targetInputs"] = target_inputs
    return build_valuation_policy(candidate, sources=sources)


def select_valuation_policy_set(
    raw: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute the installed policy set in fixed order and freeze proof of every attempt.

    This is the release-selection API. ``build_valuation_policy`` remains the
    version-exact reconstruction router for already-selected policies.
    """

    normalized = _normalize_selection_input(raw)
    selection_config = SELECTION_CONFIGS[normalized["schemaVersion"]]
    policy_specs = selection_config["policySpecs"]
    source_map = {
        row.get("id"): row
        for row in (sources or [])
        if isinstance(row, Mapping) and isinstance(row.get("id"), str)
    }
    if sources is not None:
        for index, candidate in enumerate(normalized["candidates"]):
            for source_id in candidate["sourceIds"]:
                row = source_map.get(source_id)
                if row is None:
                    raise _selection_error(
                        f"candidates[{index}].sourceIds contains unresolved source {source_id}"
                    )
                published = row.get("publishedAt") or row.get("asOfDate")
                try:
                    published_date = date.fromisoformat(str(published))
                except (TypeError, ValueError) as exc:
                    raise _selection_error(
                        f"selection source {source_id} lacks an ISO publication date"
                    ) from exc
                if published_date > date.fromisoformat(normalized["asOfDate"]):
                    raise _selection_error(f"selection source {source_id} is post-as-of")
            _, _, current_quote = _candidate_identity(
                candidate["input"], candidate["policyId"]
            )
            quote_source_ids = _nonblank_ids(
                current_quote.get("sourceIds")
                if isinstance(current_quote, Mapping)
                else None,
                path=f"candidates[{index}].input currentPrice.sourceIds",
            )
            for source_id in quote_source_ids:
                row = source_map[source_id]
                published = row.get("publishedAt") or row.get("asOfDate")
                if str(published) != normalized["marketDataAsOf"]:
                    raise _selection_error(
                        f"candidate current-price source {source_id} date must equal marketDataAsOf"
                    )
    attempts: list[dict[str, Any]] = []
    selected_policy: dict[str, Any] | None = None
    selected_policy_id: str | None = None
    expected_errors = (
        ScenarioPolicyError,
        IssuerAdjustedScenarioPolicyError,
        PreprofitCapitalIntensiveScenarioPolicyError,
        ControlledCapitalClaimsScenarioPolicyError,
        ValuationPolicyDispatchError,
    )
    for candidate in normalized["candidates"]:
        policy_id = candidate["policyId"]
        spec = policy_specs[policy_id]
        candidate_input = candidate["input"]
        try:
            input_hash = canonical_sha256(candidate_input)
        except (TypeError, ValueError) as exc:
            raise _selection_error(
                f"{policy_id} attempted input is not canonical-JSON serializable"
            ) from exc
        try:
            policy = _build_candidate(
                policy_id,
                candidate_input,
                attempts=attempts,
                sources=sources,
            )
        except expected_errors as exc:
            message = str(exc)
            reasons = sorted(_reason_codes(policy_id, message, candidate_input))
            failure_payload = {
                "policyId": policy_id,
                "inputSha256": input_hash,
                "message": message,
                "reasonCodes": reasons,
            }
            attempts.append(
                {
                    "policyId": policy_id,
                    "methodVersion": spec["methodVersion"],
                    "inputSchemaVersion": spec["inputSchemaVersion"],
                    "inputSha256": input_hash,
                    "status": "ineligible",
                    "reasonCodes": reasons,
                    "sourceIds": copy.deepcopy(candidate["sourceIds"]),
                    "failureMessage": message,
                    "failureSha256": canonical_sha256(failure_payload),
                    "scenarioPolicySha256": None,
                }
            )
            continue
        if policy.get("schemaVersion") != spec["outputSchemaVersion"]:
            raise _selection_error(f"{policy_id} emitted the wrong output schema")
        if policy.get("methodVersion") != spec["methodVersion"]:
            raise _selection_error(f"{policy_id} emitted the wrong methodVersion")
        selected_policy = policy
        selected_policy_id = policy_id
        attempts.append(
            {
                "policyId": policy_id,
                "methodVersion": spec["methodVersion"],
                "inputSchemaVersion": spec["inputSchemaVersion"],
                "inputSha256": input_hash,
                "status": "selected",
                "reasonCodes": [],
                "sourceIds": copy.deepcopy(candidate["sourceIds"]),
                "failureMessage": None,
                "failureSha256": None,
                "scenarioPolicySha256": policy.get("scenarioPolicySha256"),
            }
        )
        break
    output: dict[str, Any] = {
        "schemaVersion": selection_config["outputSchemaVersion"],
        "policySetVersion": selection_config["policySetVersion"],
        "ticker": normalized["ticker"],
        "asOfDate": normalized["asOfDate"],
        "marketDataAsOf": normalized["marketDataAsOf"],
        "inputSha256": canonical_sha256(normalized),
        "inputs": normalized,
        "attempts": attempts,
        "selectedPolicyId": selected_policy_id,
        "selectedPolicy": selected_policy,
    }
    output["selectionSha256"] = canonical_sha256(output)
    return output


def validate_valuation_policy_selection(
    selection: Any,
    *,
    sources: list[dict[str, Any]] | None = None,
) -> list[str]:
    if not isinstance(selection, Mapping):
        return ["valuation policy selection must be an object"]
    inputs = selection.get("inputs")
    if not isinstance(inputs, Mapping):
        return ["valuation policy selection.inputs must be an object"]
    try:
        expected = select_valuation_policy_set(inputs, sources=sources)
    except ValuationPolicyDispatchError as exc:
        return [str(exc)]
    if dict(selection) == expected:
        return []
    errors: list[str] = []
    for key in expected:
        if selection.get(key) != expected.get(key):
            errors.append(
                f"valuation policy selection.{key} conflicts with deterministic reconstruction"
            )
    extras = sorted(set(selection) - set(expected))
    if extras:
        errors.append(f"valuation policy selection contains unsupported fields {extras}")
    return errors or ["valuation policy selection differs from deterministic reconstruction"]


def eligibility_attempts_from_selection(selection: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Project a fully ineligible selection into the canonical eligibility ledger."""

    attempts = selection.get("attempts")
    if not isinstance(attempts, list) or len(attempts) != len(POLICY_ORDER):
        raise _selection_error("research-only selection must attempt every installed policy")
    if selection.get("selectedPolicyId") is not None or selection.get("selectedPolicy") is not None:
        raise _selection_error("an eligible policy cannot be projected as research-only")
    result: list[dict[str, Any]] = []
    for policy_id, attempt in zip(POLICY_ORDER, attempts):
        if not isinstance(attempt, Mapping) or attempt.get("policyId") != policy_id:
            raise _selection_error("selection attempts do not follow installed policy order")
        if attempt.get("status") != "ineligible":
            raise _selection_error("research-only selection contains an eligible attempt")
        result.append(
            {
                "policyId": policy_id,
                "methodVersion": attempt.get("methodVersion"),
                "status": "ineligible",
                "reasonCodes": copy.deepcopy(attempt.get("reasonCodes")),
                "sourceIds": copy.deepcopy(attempt.get("sourceIds")),
            }
        )
    return result


def build_valuation_eligibility_from_selection(
    selection: Mapping[str, Any],
    *,
    research_date: str,
    reason: str,
    unlock_condition: str,
) -> dict[str, Any]:
    """Derive the version-matched V2 or V3 research-only eligibility artifact."""

    try:
        normalized_research_date = date.fromisoformat(str(research_date)).isoformat()
    except (TypeError, ValueError) as exc:
        raise _selection_error("research_date must be an ISO date") from exc
    if not isinstance(reason, str) or not reason.strip():
        raise _selection_error("research-only reason must be nonblank")
    if not isinstance(unlock_condition, str) or not unlock_condition.strip():
        raise _selection_error("research-only unlock condition must be nonblank")
    try:
        market_data_date = date.fromisoformat(str(selection.get("marketDataAsOf")))
    except (TypeError, ValueError) as exc:
        raise _selection_error("selection marketDataAsOf must be an ISO date") from exc
    if date.fromisoformat(normalized_research_date) < market_data_date:
        raise _selection_error("research_date cannot be before selection marketDataAsOf")
    attempts = eligibility_attempts_from_selection(selection)
    source_ids = sorted(
        {
            source_id
            for attempt in attempts
            for source_id in attempt["sourceIds"]
        }
    )
    if not source_ids:
        raise _selection_error("research-only eligibility must retain attempt sources")
    selection_schema = selection.get("schemaVersion")
    if selection_schema == SELECTION_OUTPUT_SCHEMA_VERSION_V2:
        eligibility_schema = VALUATION_ELIGIBILITY_SCHEMA_VERSION_V2
        policy_set_version = POLICY_SET_VERSION_V2
    elif selection_schema == SELECTION_OUTPUT_SCHEMA_VERSION_V3:
        eligibility_schema = VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3
        policy_set_version = POLICY_SET_VERSION_V3
    else:
        raise _selection_error(
            "research-only selection schemaVersion must be valuation-policy-selection-v2 or v3"
        )
    if selection.get("policySetVersion") != policy_set_version:
        raise _selection_error(
            "research-only selection policySetVersion conflicts with schemaVersion"
        )
    return {
        "schemaVersion": eligibility_schema,
        "policySetVersion": policy_set_version,
        "ticker": selection.get("ticker"),
        "asOfDate": normalized_research_date,
        "marketDataAsOf": market_data_date.isoformat(),
        "status": "ineligible",
        "reasonCode": "no_supported_valuation_policy",
        "reason": " ".join(reason.split()),
        "policyAttempts": attempts,
        "sourceIds": source_ids,
        "unlockCondition": " ".join(unlock_condition.split()),
    }


def select_valuation_policy_set_v3(
    raw: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build only a policy-set-V3 selection proof."""

    if raw.get("schemaVersion") != SELECTION_INPUT_SCHEMA_VERSION_V3:
        raise _selection_error(
            f"V3 selector requires {SELECTION_INPUT_SCHEMA_VERSION_V3}"
        )
    return select_valuation_policy_set(raw, sources=sources)


def build_valuation_eligibility_v3_from_selection(
    selection: Mapping[str, Any],
    *,
    research_date: str,
    reason: str,
    unlock_condition: str,
) -> dict[str, Any]:
    """Project only a fully ineligible V3 selection into eligibility V3."""

    if selection.get("schemaVersion") != SELECTION_OUTPUT_SCHEMA_VERSION_V3:
        raise _selection_error(
            f"V3 eligibility projection requires {SELECTION_OUTPUT_SCHEMA_VERSION_V3}"
        )
    return build_valuation_eligibility_from_selection(
        selection,
        research_date=research_date,
        reason=reason,
        unlock_condition=unlock_condition,
    )


def _issuer_adjusted_builder_input(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Strip only the two deterministic anchors emitted by the V3 builder.

    Frozen V3 policies embed their derived forward anchors inside ``inputs``.
    The historical builder correctly accepts only the five producer-supplied
    anchors, so reconstruction must remove the emitted pair before calling it.
    The rebuilt output is still compared byte-for-byte with the frozen policy,
    which means tampering with either derived anchor remains detectable.
    """

    normalized = copy.deepcopy(dict(raw))
    anchors = normalized.get("anchors")
    if isinstance(anchors, Mapping):
        normalized_anchors = copy.deepcopy(dict(anchors))
        normalized_anchors.pop("forwardRevenue", None)
        normalized_anchors.pop("forwardOperatingMargin", None)
        normalized["anchors"] = normalized_anchors
    return normalized


def _schema_version(value: Any, *, path: str) -> str:
    if not isinstance(value, Mapping):
        raise ValuationPolicyDispatchError(f"{path} must be an object")
    schema_version = value.get("schemaVersion")
    if not isinstance(schema_version, str) or not schema_version:
        raise ValuationPolicyDispatchError(f"{path}.schemaVersion is required")
    return schema_version


def build_valuation_policy(
    raw: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build exactly the policy selected by the input schema version."""

    schema_version = _schema_version(raw, path="valuation policy input")
    if schema_version == ORDINARY_INPUT_SCHEMA_VERSION:
        return build_scenario_policy(raw, sources=sources)
    if schema_version == ISSUER_ADJUSTED_INPUT_SCHEMA_VERSION:
        return build_issuer_adjusted_scenario_policy(
            _issuer_adjusted_builder_input(raw), sources=sources
        )
    if schema_version == PREPROFIT_INPUT_SCHEMA_VERSION:
        return build_preprofit_capital_intensive_scenario_policy(raw, sources=sources)
    if schema_version == CONTROLLED_CLAIMS_INPUT_SCHEMA_VERSION:
        return build_controlled_capital_claims_scenario_policy(raw, sources=sources)
    raise ValuationPolicyDispatchError(
        "unsupported valuation policy input schemaVersion "
        f"{schema_version}; expected one of {list(SUPPORTED_INPUT_SCHEMA_VERSIONS)}"
    )


def _validate_issuer_adjusted_policy(
    policy: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None,
) -> list[str]:
    inputs = policy.get("inputs")
    if not isinstance(inputs, Mapping):
        return ["scenarioPolicy.inputs must be an object"]
    try:
        expected = build_issuer_adjusted_scenario_policy(
            _issuer_adjusted_builder_input(inputs), sources=sources
        )
    except IssuerAdjustedScenarioPolicyError as exc:
        return [str(exc)]
    if dict(policy) == expected:
        return []
    errors: list[str] = []
    for key in expected:
        if policy.get(key) != expected.get(key):
            errors.append(
                f"scenarioPolicy.{key} conflicts with deterministic reconstruction"
            )
    extras = sorted(set(policy) - set(expected))
    if extras:
        errors.append(f"scenarioPolicy contains unsupported fields {extras}")
    return errors or ["scenarioPolicy differs from deterministic reconstruction"]


def validate_valuation_policy(
    policy: Any,
    *,
    sources: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Validate exactly the policy selected by the output schema version."""

    try:
        schema_version = _schema_version(policy, path="scenarioPolicy")
    except ValuationPolicyDispatchError as exc:
        return [str(exc)]
    if schema_version == ORDINARY_OUTPUT_SCHEMA_VERSION:
        return validate_scenario_policy(policy, sources=sources)
    if schema_version == ISSUER_ADJUSTED_OUTPUT_SCHEMA_VERSION:
        return _validate_issuer_adjusted_policy(policy, sources=sources)
    if schema_version == PREPROFIT_OUTPUT_SCHEMA_VERSION:
        return validate_preprofit_capital_intensive_scenario_policy(
            policy, sources=sources
        )
    if schema_version == CONTROLLED_CLAIMS_OUTPUT_SCHEMA_VERSION:
        return validate_controlled_capital_claims_scenario_policy(
            policy, sources=sources
        )
    return [
        "unsupported scenarioPolicy.schemaVersion "
        f"{schema_version}; expected one of {list(SUPPORTED_OUTPUT_SCHEMA_VERSIONS)}"
    ]


def _load_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _load_sources(path: str | None) -> list[dict[str, Any]] | None:
    if path is None:
        return None
    value = _load_json(path)
    if isinstance(value, dict):
        value = value.get("sources")
    if not isinstance(value, list):
        raise ValuationPolicyDispatchError(
            "sources file must contain an array or an object with a sources array"
        )
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build or validate the deterministic valuation-policy selection proof."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    select_parser = subparsers.add_parser("select")
    select_parser.add_argument("--input", required=True)
    select_parser.add_argument("--sources")
    select_parser.add_argument("--output", required=True)
    validate_parser = subparsers.add_parser("validate-selection")
    validate_parser.add_argument("selection")
    validate_parser.add_argument("--sources")
    eligibility_parser = subparsers.add_parser("eligibility")
    eligibility_parser.add_argument("--selection", required=True)
    eligibility_parser.add_argument("--sources")
    eligibility_parser.add_argument("--research-date", required=True)
    eligibility_parser.add_argument("--reason", required=True)
    eligibility_parser.add_argument("--unlock-condition", required=True)
    eligibility_parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        sources = _load_sources(args.sources)
        if args.command == "select":
            selection = select_valuation_policy_set(
                _load_json(args.input), sources=sources
            )
            Path(args.output).write_text(
                json.dumps(
                    selection,
                    sort_keys=True,
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                )
                + "\n",
                encoding="utf-8",
            )
            return 0
        if args.command == "validate-selection":
            selection = _load_json(args.selection)
            errors = validate_valuation_policy_selection(selection, sources=sources)
            if errors:
                for error in errors:
                    print(error, file=sys.stderr)
                return 1
            print("valuation policy selection: OK")
            return 0
        selection = _load_json(args.selection)
        errors = validate_valuation_policy_selection(selection, sources=sources)
        if errors:
            for error in errors:
                print(error, file=sys.stderr)
            return 1
        eligibility = build_valuation_eligibility_from_selection(
            selection,
            research_date=args.research_date,
            reason=args.reason,
            unlock_condition=args.unlock_condition,
        )
        Path(args.output).write_text(
            json.dumps(
                eligibility,
                sort_keys=True,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
        return 0
    except (
        OSError,
        json.JSONDecodeError,
        ValuationPolicyDispatchError,
        ScenarioPolicyError,
        IssuerAdjustedScenarioPolicyError,
        PreprofitCapitalIntensiveScenarioPolicyError,
        ControlledCapitalClaimsScenarioPolicyError,
    ) as exc:
        print(str(exc), file=sys.stderr)
        return 1


# Explicit names for integrations that describe the dispatch operation in
# scenario-policy terminology.  Existing policy functions remain untouched.
build_scenario_policy_by_version = build_valuation_policy
validate_scenario_policy_by_version = validate_valuation_policy


__all__ = [
    "POLICY_ORDER",
    "POLICY_SET_VERSION",
    "POLICY_SET_VERSION_V2",
    "POLICY_SET_VERSION_V3",
    "SELECTION_INPUT_SCHEMA_VERSION",
    "SELECTION_INPUT_SCHEMA_VERSION_V2",
    "SELECTION_INPUT_SCHEMA_VERSION_V3",
    "SELECTION_OUTPUT_SCHEMA_VERSION",
    "SELECTION_OUTPUT_SCHEMA_VERSION_V2",
    "SELECTION_OUTPUT_SCHEMA_VERSION_V3",
    "SUPPORTED_INPUT_SCHEMA_VERSIONS",
    "SUPPORTED_OUTPUT_SCHEMA_VERSIONS",
    "VALUATION_ELIGIBILITY_SCHEMA_VERSION_V2",
    "VALUATION_ELIGIBILITY_SCHEMA_VERSION_V3",
    "ValuationPolicyDispatchError",
    "build_scenario_policy_by_version",
    "build_valuation_eligibility_from_selection",
    "build_valuation_eligibility_v3_from_selection",
    "build_valuation_policy",
    "canonical_sha256",
    "eligibility_attempts_from_selection",
    "select_valuation_policy_set",
    "select_valuation_policy_set_v3",
    "validate_scenario_policy_by_version",
    "validate_valuation_policy",
    "validate_valuation_policy_selection",
]


if __name__ == "__main__":
    raise SystemExit(main())

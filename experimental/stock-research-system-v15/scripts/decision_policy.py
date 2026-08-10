#!/usr/bin/env python3
"""Deterministic recommendation and 2x decision policy.

The helpers in this module are the public machine contract shared by packet
normalization, workbook audits, and qualification readbacks.  They accept
scenario identifiers case-insensitively and never translate narrative
synonyms into controlled decision labels.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Iterable, Mapping


RECOMMENDATION_CLASSES = frozenset({"buy", "watch", "avoid"})
TWO_X_VERDICTS = frozenset({"credible", "bull_case_only", "not_credible"})
TECHNICAL_POSTURES = frozenset(
    {"entry_supported", "wait_for_retest", "wait_for_reclaim", "no_technical_entry"}
)
VALUATION_ENTRY_POLICY_VERSION = "valuation-entry-v1"
ACTIONABLE_ENTRY_POLICY_VERSION = "valuation-technical-entry-v1"
REQUIRED_EXPECTED_RETURN = 0.15
PREPROFIT_REQUIRED_EXPECTED_RETURN = 0.25
MAXIMUM_LOSS_PROBABILITY = 0.35
PREPROFIT_POLICY_ID = "preprofit_capital_intensive_peer_forward_gp"
PREPROFIT_METHOD_VERSION = (
    "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1"
)
CONTROLLED_CLAIMS_METHOD_VERSION = (
    "qualified-peer-forward-gross-profit-yield-net-funding-capital-claims-18m-v2"
)


class DecisionPolicyError(ValueError):
    """Raised when deterministic decision inputs are incomplete or ambiguous."""


def _finite_number(value: Any, path: str) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(float(value))
    ):
        raise DecisionPolicyError(f"{path} must be a finite number")
    return float(value)


def scenarios_by_id(scenarios: Iterable[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """Return exactly one bear/base/bull scenario keyed in lowercase.

    Both canonical ``id`` and decision-surface ``scenarioId`` are supported.
    Identifiers are normalized case-insensitively; duplicate or unknown IDs
    fail rather than being ordered positionally.
    """

    result: dict[str, Mapping[str, Any]] = {}
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, Mapping):
            raise DecisionPolicyError(f"scenarios[{index}] must be an object")
        raw_identifier = scenario.get("id", scenario.get("scenarioId"))
        identifier = str(raw_identifier or "").strip().lower()
        if identifier not in {"bear", "base", "bull"}:
            raise DecisionPolicyError(f"scenarios[{index}] has an invalid scenario ID")
        if identifier in result:
            raise DecisionPolicyError(f"duplicate {identifier} scenario")
        result[identifier] = scenario
    if set(result) != {"bear", "base", "bull"}:
        raise DecisionPolicyError("scenarios must contain exactly bear, base, and bull")
    return result


def _scenario_math(
    scenarios: Iterable[Mapping[str, Any]],
) -> tuple[dict[str, Mapping[str, Any]], list[dict[str, float | str]]]:
    indexed = scenarios_by_id(scenarios)
    rows: list[dict[str, float | str]] = []
    probability_sum = 0.0
    for identifier in ("bear", "base", "bull"):
        row = indexed[identifier]
        probability = _finite_number(
            row.get("probability"), f"{identifier.upper()}.probability"
        )
        target = _finite_number(
            row.get("targetPrice"), f"{identifier.upper()}.targetPrice"
        )
        if not 0 <= probability <= 1:
            raise DecisionPolicyError(
                f"{identifier.upper()}.probability must be between zero and one"
            )
        if target < 0:
            raise DecisionPolicyError(
                f"{identifier.upper()}.targetPrice must be nonnegative"
            )
        probability_sum += probability
        rows.append(
            {
                "id": identifier,
                "probability": probability,
                "targetPrice": target,
            }
        )
    if not math.isclose(probability_sum, 1.0, rel_tol=1e-12, abs_tol=1e-12):
        raise DecisionPolicyError("scenario probabilities must sum to one")
    return indexed, rows


def _loss_probability_ceiling(
    rows: list[dict[str, float | str]], maximum_loss_probability: float
) -> float:
    """Return the highest scenario-price threshold that meets the loss limit.

    A target equal to the entry price is not a loss, matching the recommendation
    policy's strict ``targetPrice < currentPrice`` calculation. Grouping equal
    targets before advancing the cumulative probability keeps the result stable
    when two scenarios share a target.
    """

    grouped: dict[float, float] = {}
    for row in rows:
        target = float(row["targetPrice"])
        grouped[target] = grouped.get(target, 0.0) + float(row["probability"])
    cumulative_below = 0.0
    ceiling: float | None = None
    for target in sorted(grouped):
        if cumulative_below <= maximum_loss_probability + 1e-12:
            ceiling = target
        cumulative_below += grouped[target]
    if ceiling is None:
        raise DecisionPolicyError(
            "no positive entry price satisfies the maximum loss probability"
        )
    return ceiling


def derive_valuation_entry_policy(
    *,
    data_quality: Any,
    scenarios: Iterable[Mapping[str, Any]],
    required_expected_return: Any = REQUIRED_EXPECTED_RETURN,
    maximum_loss_probability: Any = MAXIMUM_LOSS_PROBABILITY,
) -> dict[str, Any]:
    """Derive the highest entry price that still meets the ``buy`` hurdles.

    The ceiling is independent of OHLCV. It is the minimum of three prices:
    the price that yields the required probability-weighted expected return,
    the BASE target (so BASE is not a loss), and the highest price satisfying
    the maximum scenario loss probability. The 15%/35% defaults are the same
    controlled thresholds used by :func:`derive_recommendation_class`.
    """

    if data_quality != "complete":
        raise DecisionPolicyError(
            "valuationDataQuality must be complete to derive an entry ceiling"
        )
    required_return = _finite_number(
        required_expected_return, "requiredExpectedReturn"
    )
    maximum_loss = _finite_number(
        maximum_loss_probability, "maximumLossProbability"
    )
    if required_return <= -1:
        raise DecisionPolicyError("requiredExpectedReturn must be greater than -1")
    if not 0 <= maximum_loss <= 1:
        raise DecisionPolicyError(
            "maximumLossProbability must be between zero and one"
        )
    indexed, rows = _scenario_math(scenarios)
    expected_target = sum(
        float(row["probability"]) * float(row["targetPrice"]) for row in rows
    )
    base_target = float(indexed["base"]["targetPrice"])
    expected_return_ceiling = expected_target / (1.0 + required_return)
    base_non_loss_ceiling = base_target
    loss_probability_ceiling = _loss_probability_ceiling(rows, maximum_loss)
    candidates = {
        "expected_return": expected_return_ceiling,
        "base_non_loss": base_non_loss_ceiling,
        "loss_probability": loss_probability_ceiling,
    }
    ceiling = min(candidates.values())
    if not math.isfinite(ceiling) or ceiling <= 0:
        raise DecisionPolicyError(
            "scenario math does not support a positive valuation entry ceiling"
        )
    binding = [
        key
        for key, value in candidates.items()
        if math.isclose(value, ceiling, rel_tol=1e-12, abs_tol=1e-12)
    ]
    expected_return_at_ceiling = expected_target / ceiling - 1.0
    loss_probability_at_ceiling = sum(
        float(row["probability"])
        for row in rows
        if float(row["targetPrice"]) < ceiling
    )
    if expected_return_at_ceiling + 1e-12 < required_return:
        raise DecisionPolicyError("derived entry ceiling misses the expected-return hurdle")
    if base_target + 1e-12 < ceiling:
        raise DecisionPolicyError("derived entry ceiling exceeds the BASE target")
    if loss_probability_at_ceiling > maximum_loss + 1e-12:
        raise DecisionPolicyError("derived entry ceiling exceeds the loss-probability limit")
    input_payload = {
        "methodVersion": VALUATION_ENTRY_POLICY_VERSION,
        "valuationDataQuality": data_quality,
        "requiredExpectedReturn": required_return,
        "maximumLossProbability": maximum_loss,
        "scenarios": rows,
    }
    input_sha256 = hashlib.sha256(
        json.dumps(
            input_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    return {
        "methodVersion": VALUATION_ENTRY_POLICY_VERSION,
        "inputSha256": input_sha256,
        "requiredExpectedReturn": required_return,
        "maximumLossProbability": maximum_loss,
        "expectedTarget": expected_target,
        "baseTarget": base_target,
        "expectedReturnCeiling": expected_return_ceiling,
        "baseNonLossCeiling": base_non_loss_ceiling,
        "lossProbabilityCeiling": loss_probability_ceiling,
        "valuationEntryCeiling": ceiling,
        "bindingConstraints": binding,
        "expectedReturnAtCeiling": expected_return_at_ceiling,
        "lossProbabilityAtCeiling": loss_probability_at_ceiling,
    }


def derive_actionable_entry_policy(
    *,
    valuation_entry_policy: Mapping[str, Any],
    technical_buy_range: Any,
) -> dict[str, Any]:
    """Intersect the OHLCV-only technical range with the valuation ceiling."""

    if not isinstance(valuation_entry_policy, Mapping):
        raise DecisionPolicyError("valuationEntryPolicy must be an object")
    if valuation_entry_policy.get("methodVersion") != VALUATION_ENTRY_POLICY_VERSION:
        raise DecisionPolicyError(
            f"valuationEntryPolicy.methodVersion must be {VALUATION_ENTRY_POLICY_VERSION}"
        )
    ceiling = _finite_number(
        valuation_entry_policy.get("valuationEntryCeiling"),
        "valuationEntryPolicy.valuationEntryCeiling",
    )
    if ceiling <= 0:
        raise DecisionPolicyError("valuationEntryCeiling must be positive")
    if not isinstance(technical_buy_range, (list, tuple)) or len(technical_buy_range) != 2:
        raise DecisionPolicyError("technicalBuyRange must contain two numeric bounds")
    lower = _finite_number(technical_buy_range[0], "technicalBuyRange[0]")
    upper = _finite_number(technical_buy_range[1], "technicalBuyRange[1]")
    if lower <= 0 or upper <= 0:
        raise DecisionPolicyError("technicalBuyRange bounds must be positive")
    if lower > upper:
        raise DecisionPolicyError("technicalBuyRange bounds are reversed")
    if ceiling < lower:
        actionable: list[float] | None = None
        binding = "no_overlap"
    else:
        actionable = [lower, min(upper, ceiling)]
        if math.isclose(ceiling, upper, rel_tol=1e-12, abs_tol=1e-12):
            binding = "valuation_and_technical"
        elif ceiling < upper:
            binding = "valuation"
        else:
            binding = "technical"
    return {
        "methodVersion": ACTIONABLE_ENTRY_POLICY_VERSION,
        "valuationMethodVersion": VALUATION_ENTRY_POLICY_VERSION,
        "valuationInputSha256": valuation_entry_policy.get("inputSha256"),
        "valuationEntryCeiling": ceiling,
        "technicalBuyRange": [lower, upper],
        "actionableBuyRange": actionable,
        "bindingConstraint": binding,
    }


def derive_two_x_verdict(current_price: Any, scenarios: Iterable[Mapping[str, Any]]) -> str:
    """Derive the controlled 2x verdict from BASE and BULL target prices."""

    current = _finite_number(current_price, "currentPrice")
    if current <= 0:
        raise DecisionPolicyError("currentPrice must be positive")
    indexed = scenarios_by_id(scenarios)
    base_target = _finite_number(indexed["base"].get("targetPrice"), "BASE.targetPrice")
    bull_target = _finite_number(indexed["bull"].get("targetPrice"), "BULL.targetPrice")
    required = 2.0 * current
    if base_target >= required:
        return "credible"
    if bull_target >= required:
        return "bull_case_only"
    return "not_credible"


def derive_recommendation_class(
    *,
    data_quality: Any,
    current_price: Any,
    expected_return: Any,
    loss_probability: Any,
    scenarios: Iterable[Mapping[str, Any]],
    required_expected_return: Any = REQUIRED_EXPECTED_RETURN,
    maximum_loss_probability: Any = MAXIMUM_LOSS_PROBABILITY,
) -> str:
    """Derive ``buy``/``watch``/``avoid`` from the canonical decision math."""

    current = _finite_number(current_price, "currentPrice")
    expected = _finite_number(expected_return, "expectedReturn")
    loss = _finite_number(loss_probability, "lossProbability")
    required_return = _finite_number(
        required_expected_return, "requiredExpectedReturn"
    )
    maximum_loss = _finite_number(
        maximum_loss_probability, "maximumLossProbability"
    )
    if current <= 0:
        raise DecisionPolicyError("currentPrice must be positive")
    if not 0 <= loss <= 1:
        raise DecisionPolicyError("lossProbability must be between zero and one")
    if required_return <= -1:
        raise DecisionPolicyError("requiredExpectedReturn must be greater than -1")
    if not 0 <= maximum_loss <= 1:
        raise DecisionPolicyError(
            "maximumLossProbability must be between zero and one"
        )
    indexed = scenarios_by_id(scenarios)
    base_target = _finite_number(indexed["base"].get("targetPrice"), "BASE.targetPrice")
    base_is_nonnegative = base_target >= current
    if (
        data_quality == "complete"
        and expected >= required_return
        and base_is_nonnegative
        and loss <= maximum_loss
    ):
        return "buy"
    if expected > 0 and base_is_nonnegative:
        return "watch"
    return "avoid"


def decision_hurdles_for_scenario_policy(
    scenario_policy: Mapping[str, Any] | None,
) -> tuple[float, float]:
    """Return the controlled decision hurdles for a qualified policy lane.

    Existing operating-income policies retain the historical 15%/35% hurdle.
    The pre-profit capital-intensive lane uses a higher 25% return hurdle to
    compensate for peer dispersion, funding risk, and the absence of positive
    operating income.  The method identity must match as well as the policy ID;
    a partially labelled object cannot opt into the alternate threshold.
    """

    preprofit_identity = (
        ("scenario-policy-v4", PREPROFIT_METHOD_VERSION),
        ("scenario-policy-v5", CONTROLLED_CLAIMS_METHOD_VERSION),
    )
    if (
        isinstance(scenario_policy, Mapping)
        and scenario_policy.get("policyId") == PREPROFIT_POLICY_ID
        and (
            scenario_policy.get("schemaVersion"),
            scenario_policy.get("methodVersion"),
        )
        in preprofit_identity
    ):
        return PREPROFIT_REQUIRED_EXPECTED_RETURN, MAXIMUM_LOSS_PROBABILITY
    return REQUIRED_EXPECTED_RETURN, MAXIMUM_LOSS_PROBABILITY


__all__ = [
    "ACTIONABLE_ENTRY_POLICY_VERSION",
    "CONTROLLED_CLAIMS_METHOD_VERSION",
    "DecisionPolicyError",
    "MAXIMUM_LOSS_PROBABILITY",
    "PREPROFIT_METHOD_VERSION",
    "PREPROFIT_POLICY_ID",
    "PREPROFIT_REQUIRED_EXPECTED_RETURN",
    "RECOMMENDATION_CLASSES",
    "REQUIRED_EXPECTED_RETURN",
    "TECHNICAL_POSTURES",
    "TWO_X_VERDICTS",
    "VALUATION_ENTRY_POLICY_VERSION",
    "derive_actionable_entry_policy",
    "decision_hurdles_for_scenario_policy",
    "derive_recommendation_class",
    "derive_two_x_verdict",
    "derive_valuation_entry_policy",
    "scenarios_by_id",
]

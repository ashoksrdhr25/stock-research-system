#!/usr/bin/env python3
"""Source-anchored, deterministic 18-month public-equity scenario policy.

This module deliberately does less than a general valuation model.  It accepts
one evidence-backed forward operating anchor and applies one fixed relative
equity-value/operating-income sensitivity grid. The target-price ratio is
dimensionless, so ADR/listing currency and reporting currency cancel instead of
being mixed through an unsupported FX conversion. The coordinator selects exact
forward evidence or the deterministic reported-trend fallback. Current and prior
reported LTM anchors carry explicit, comparable periods; callers block instead
of inventing assumptions when neither input can be frozen.
"""

from __future__ import annotations

import argparse
import calendar
import copy
import hashlib
import json
import math
import sys
from datetime import date
from pathlib import Path
from typing import Any, Mapping


INPUT_SCHEMA_VERSION = "scenario-policy-input-v2"
OUTPUT_SCHEMA_VERSION = "scenario-policy-v2"
METHOD_VERSION = "source-anchored-relative-equity-operating-income-18m-v3"
HORIZON_MONTHS = 18
SCENARIO_IDS = ("bear", "base", "bull")
PROBABILITIES = {"bear": 0.25, "base": 0.50, "bull": 0.25}
SENSITIVITIES = {
    "bear": {"revenueMultiplier": 0.90, "marginDelta": -0.02, "relativeValuationFactor": 0.85},
    "base": {"revenueMultiplier": 1.00, "marginDelta": 0.00, "relativeValuationFactor": 1.00},
    "bull": {"revenueMultiplier": 1.10, "marginDelta": 0.02, "relativeValuationFactor": 1.15},
}
REPORTED_TREND_RETENTION = 0.50
CURRENT_LTM_BASES = frozenset(
    {"latest_twelve_months_reported", "latest_twelve_months_company_adjusted"}
)
COMPANY_ADJUSTED_LTM_BASIS = "latest_twelve_months_company_adjusted"
PRIMARY_AUTHORITIES = frozenset(
    {"primary", "company_primary", "regulator_primary", "primary_research", "market_data"}
)
ISSUER_AUTHORITIES = frozenset({"primary", "company_primary"})
REPORTED_BASIS = {
    "ltmRevenue": CURRENT_LTM_BASES,
    "ltmOperatingIncome": CURRENT_LTM_BASES,
    "dilutedShares": "latest_reported_diluted_weighted_average",
    "priorLtmRevenue": "prior_twelve_months_reported",
    "priorLtmOperatingIncome": "prior_twelve_months_reported",
}
FORWARD_BASES = frozenset({"consensus_median", "management_guidance_midpoint"})
FORECAST_MODES = frozenset({"source_forward", "reported_trend"})
LTM_PERIOD_MIN_DAYS = 350
LTM_PERIOD_MAX_DAYS = 380
LTM_DURATION_TOLERANCE_DAYS = 7


class ScenarioPolicyError(ValueError):
    """Raised when scenario policy inputs are missing, unsupported, or conflict."""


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


def _finite(value: Any, path: str) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(float(value))
    ):
        raise ScenarioPolicyError(f"SCENARIO_POLICY_BLOCKED: {path} must be a finite number")
    return float(value)


def _iso_date(value: Any, path: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError) as exc:
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: {path} must be an ISO date"
        ) from exc


def _mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ScenarioPolicyError(f"SCENARIO_POLICY_BLOCKED: {path} must be an object")
    return value


def _strict_keys(value: Mapping[str, Any], allowed: set[str], path: str) -> None:
    extras = sorted(set(value) - allowed)
    if extras:
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: {path} contains unsupported fields {extras}"
        )


def _source_ids(value: Any, path: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: {path} must be a non-empty array"
        )
    result: list[str] = []
    for index, source_id in enumerate(value):
        if not isinstance(source_id, str) or not source_id:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}[{index}] must be a source ID"
            )
        if source_id in result:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path} contains duplicate {source_id}"
            )
        result.append(source_id)
    return sorted(result)


def _normalize_anchor(
    value: Any,
    *,
    name: str,
    expected_basis: str | frozenset[str] | None = None,
    expected_unit: str,
    forward: bool = False,
    reported_period: bool = False,
) -> dict[str, Any]:
    anchor = copy.deepcopy(dict(_mapping(value, f"anchors.{name}")))
    allowed = {"value", "basis", "unit", "sourceIds", "primarySourceIds"}
    if forward:
        allowed |= {"horizonEndDate", "observedAt"}
    if reported_period:
        allowed |= {"periodStartDate", "periodEndDate"}
    _strict_keys(anchor, allowed, f"anchors.{name}")
    number = _finite(anchor.get("value"), f"anchors.{name}.value")
    basis = str(anchor.get("basis") or "")
    unit = str(anchor.get("unit") or "")
    if unit != expected_unit:
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: anchors.{name}.unit must be {expected_unit}"
        )
    if expected_basis is not None:
        allowed_bases = (
            {expected_basis} if isinstance(expected_basis, str) else set(expected_basis)
        )
        if basis not in allowed_bases:
            allowed_text = (
                next(iter(allowed_bases))
                if len(allowed_bases) == 1
                else "one of " + ", ".join(sorted(allowed_bases))
            )
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: anchors.{name}.basis must be {allowed_text}"
            )
    if forward and basis not in FORWARD_BASES | {"reported_trend_extrapolation"}:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forward anchors require consensus_median "
            "or management_guidance_midpoint evidence, or the deterministic reported-trend fallback"
        )
    source_ids = _source_ids(anchor.get("sourceIds"), f"anchors.{name}.sourceIds")
    primary_source_ids = anchor.get("primarySourceIds", [])
    if not isinstance(primary_source_ids, list):
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: anchors.{name}.primarySourceIds must be an array"
        )
    primary_source_ids = sorted(primary_source_ids)
    if any(not isinstance(item, str) or not item for item in primary_source_ids):
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: anchors.{name}.primarySourceIds contains an invalid ID"
        )
    if not set(primary_source_ids) <= set(source_ids):
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: anchors.{name}.primarySourceIds must be a subset of sourceIds"
        )
    if (
        expected_basis is not None
        or basis in {"management_guidance_midpoint", "reported_trend_extrapolation"}
    ) and not primary_source_ids:
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: anchors.{name} requires primary support"
        )
    normalized = {
        "value": number,
        "basis": basis,
        "unit": unit,
        "sourceIds": source_ids,
        "primarySourceIds": primary_source_ids,
    }
    if forward:
        normalized["horizonEndDate"] = _iso_date(
            anchor.get("horizonEndDate"), f"anchors.{name}.horizonEndDate"
        )
        normalized["observedAt"] = _iso_date(
            anchor.get("observedAt"), f"anchors.{name}.observedAt"
        )
    if reported_period:
        period_start = _iso_date(
            anchor.get("periodStartDate"), f"anchors.{name}.periodStartDate"
        )
        period_end = _iso_date(
            anchor.get("periodEndDate"), f"anchors.{name}.periodEndDate"
        )
        if date.fromisoformat(period_end) <= date.fromisoformat(period_start):
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: anchors.{name} periodEndDate must be after periodStartDate"
            )
        normalized["periodStartDate"] = period_start
        normalized["periodEndDate"] = period_end
    return normalized


def _normalize_contingent_dilution_effects(value: Any) -> list[dict[str, Any]]:
    """Normalize coordinator-owned, scenario-contingent incremental shares."""

    if not isinstance(value, list):
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: contingentDilutionEffects must be an array"
        )
    effects: list[dict[str, Any]] = []
    effect_ids: set[str] = set()
    economic_effect_ids: set[str] = set()
    for index, raw_effect in enumerate(value):
        path = f"contingentDilutionEffects[{index}]"
        effect = copy.deepcopy(dict(_mapping(raw_effect, path)))
        _strict_keys(
            effect,
            {
                "effectId",
                "linkedEconomicEffectId",
                "scenarioIds",
                "incrementalShares",
                "milestoneDescription",
                "sourceIds",
                "primarySourceIds",
            },
            path,
        )
        effect_id = str(effect.get("effectId") or "").strip()
        linked_economic_effect_id = str(
            effect.get("linkedEconomicEffectId") or ""
        ).strip()
        milestone = str(effect.get("milestoneDescription") or "").strip()
        if not effect_id:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}.effectId must be non-empty"
            )
        if effect_id in effect_ids:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: duplicate contingent dilution effectId {effect_id}"
            )
        if not linked_economic_effect_id:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}.linkedEconomicEffectId must be non-empty"
            )
        if linked_economic_effect_id in economic_effect_ids:
            raise ScenarioPolicyError(
                "SCENARIO_POLICY_BLOCKED: duplicate linkedEconomicEffectId "
                f"{linked_economic_effect_id} would double-apply one economic effect"
            )
        scenario_ids = effect.get("scenarioIds")
        if not isinstance(scenario_ids, list) or not scenario_ids:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}.scenarioIds must be a non-empty array"
            )
        if any(not isinstance(item, str) or item not in SCENARIO_IDS for item in scenario_ids):
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}.scenarioIds contains an unsupported scenario"
            )
        if len(scenario_ids) != len(set(scenario_ids)):
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}.scenarioIds contains a duplicate application"
            )
        incremental_shares = _finite(
            effect.get("incrementalShares"), f"{path}.incrementalShares"
        )
        if incremental_shares <= 0:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}.incrementalShares must be positive"
            )
        if not milestone:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}.milestoneDescription must be non-empty"
            )
        source_ids = _source_ids(effect.get("sourceIds"), f"{path}.sourceIds")
        primary_source_ids = _source_ids(
            effect.get("primarySourceIds"), f"{path}.primarySourceIds"
        )
        if not set(primary_source_ids) <= set(source_ids):
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {path}.primarySourceIds must be a subset of sourceIds"
            )
        effect_ids.add(effect_id)
        economic_effect_ids.add(linked_economic_effect_id)
        effects.append(
            {
                "effectId": effect_id,
                "linkedEconomicEffectId": linked_economic_effect_id,
                "scenarioIds": [
                    scenario_id
                    for scenario_id in SCENARIO_IDS
                    if scenario_id in scenario_ids
                ],
                "incrementalShares": incremental_shares,
                "milestoneDescription": milestone,
                "sourceIds": source_ids,
                "primarySourceIds": primary_source_ids,
            }
        )
    return sorted(effects, key=lambda row: row["effectId"])


def _validate_ltm_periods(
    anchors: Mapping[str, Mapping[str, Any]],
    *,
    as_of: str,
) -> None:
    current_revenue = anchors["ltmRevenue"]
    current_operating_income = anchors["ltmOperatingIncome"]
    prior_revenue = anchors["priorLtmRevenue"]
    prior_operating_income = anchors["priorLtmOperatingIncome"]

    current_period = (
        current_revenue["periodStartDate"],
        current_revenue["periodEndDate"],
    )
    if current_revenue["basis"] != current_operating_income["basis"]:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: ltmRevenue and ltmOperatingIncome must use the same current LTM basis"
        )
    if current_period != (
        current_operating_income["periodStartDate"],
        current_operating_income["periodEndDate"],
    ):
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: ltmRevenue and ltmOperatingIncome must cover the same reported period"
        )
    prior_period = (
        prior_revenue["periodStartDate"],
        prior_revenue["periodEndDate"],
    )
    if prior_period != (
        prior_operating_income["periodStartDate"],
        prior_operating_income["periodEndDate"],
    ):
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: priorLtmRevenue and priorLtmOperatingIncome must cover the same reported period"
        )

    current_start, current_end = map(date.fromisoformat, current_period)
    prior_start, prior_end = map(date.fromisoformat, prior_period)
    if current_end > date.fromisoformat(as_of):
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: latest LTM period end is post-as-of"
        )
    current_duration = (current_end - current_start).days
    prior_duration = (prior_end - prior_start).days
    for label, duration in (
        ("latest LTM", current_duration),
        ("prior LTM", prior_duration),
    ):
        if not LTM_PERIOD_MIN_DAYS <= duration <= LTM_PERIOD_MAX_DAYS:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {label} period must span approximately 12 months"
            )
    if abs(current_duration - prior_duration) > LTM_DURATION_TOLERANCE_DAYS:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: latest and prior LTM periods must have comparable duration"
        )
    if current_start <= prior_end:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: latest LTM period must start after the prior LTM period ends"
        )
    start_shift = (current_start - prior_start).days
    end_shift = (current_end - prior_end).days
    if not (
        LTM_PERIOD_MIN_DAYS <= start_shift <= LTM_PERIOD_MAX_DAYS
        and LTM_PERIOD_MIN_DAYS <= end_shift <= LTM_PERIOD_MAX_DAYS
    ):
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: latest and prior LTM periods must be approximately one year apart"
        )


def _validate_source_ledger(
    inputs: Mapping[str, Any],
    sources: list[dict[str, Any]] | None,
) -> None:
    if sources is None:
        return
    source_by_id = {
        row.get("id"): row
        for row in sources
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    as_of = date.fromisoformat(str(inputs["asOfDate"]))
    evidence_records = [
        inputs["currentPrice"],
        *inputs["anchors"].values(),
        *inputs["contingentDilutionEffects"],
    ]
    for record in evidence_records:
        for source_id in record["sourceIds"]:
            if source_id not in source_by_id:
                raise ScenarioPolicyError(
                    f"SCENARIO_POLICY_BLOCKED: unresolved scenario source {source_id}"
                )
            source = source_by_id[source_id]
            published = _iso_date(
                source.get("publishedAt", source.get("date")),
                f"sources[{source_id}].publishedAt",
            )
            if date.fromisoformat(published) > as_of:
                raise ScenarioPolicyError(
                    f"SCENARIO_POLICY_BLOCKED: scenario source {source_id} is post-as-of"
                )
        for source_id in record["primarySourceIds"]:
            source = source_by_id.get(source_id, {})
            is_primary = source.get("primary") is True or source.get("authority") in PRIMARY_AUTHORITIES
            if not is_primary:
                raise ScenarioPolicyError(
                    f"SCENARIO_POLICY_BLOCKED: scenario source {source_id} is not primary"
                )
    current_anchors = (inputs["anchors"]["ltmRevenue"], inputs["anchors"]["ltmOperatingIncome"])
    if any(anchor["basis"] == COMPANY_ADJUSTED_LTM_BASIS for anchor in current_anchors):
        adjusted_primary_ids = {
            source_id
            for anchor in current_anchors
            for source_id in anchor["primarySourceIds"]
        }
        for source_id in sorted(adjusted_primary_ids):
            authority = source_by_id[source_id].get("authority")
            if authority not in ISSUER_AUTHORITIES:
                raise ScenarioPolicyError(
                    "SCENARIO_POLICY_BLOCKED: company-adjusted current LTM anchors require issuer-reported primary support"
                )


def _normalize_input(
    raw: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    value = copy.deepcopy(dict(_mapping(raw, "scenario policy input")))
    _strict_keys(
        value,
        {
            "schemaVersion", "ticker", "asOfDate", "horizonMonths", "forecastMode",
            "currentPrice", "anchors", "contingentDilutionEffects",
        },
        "scenario policy input",
    )
    if value.get("schemaVersion") != INPUT_SCHEMA_VERSION:
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: schemaVersion must be {INPUT_SCHEMA_VERSION}"
        )
    ticker = str(value.get("ticker") or "").strip().upper()
    if not ticker or len(ticker) > 12:
        raise ScenarioPolicyError("SCENARIO_POLICY_BLOCKED: ticker is invalid")
    if value.get("horizonMonths") != HORIZON_MONTHS:
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: horizonMonths must be {HORIZON_MONTHS}"
        )
    as_of = _iso_date(value.get("asOfDate"), "asOfDate")
    forecast_mode = str(value.get("forecastMode") or "")
    if forecast_mode not in FORECAST_MODES:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forecastMode must be source_forward or reported_trend"
        )
    current = _normalize_anchor(
        value.get("currentPrice"),
        name="currentPrice",
        expected_basis="frozen_market_close",
        expected_unit="trading_currency_per_listed_security",
    )
    contingent_dilution_effects = _normalize_contingent_dilution_effects(
        value.get("contingentDilutionEffects")
    )
    anchors_raw = _mapping(value.get("anchors"), "anchors")
    base_names = {
        "ltmRevenue", "ltmOperatingIncome", "priorLtmRevenue", "priorLtmOperatingIncome",
        "dilutedShares",
    }
    allowed_names = base_names | {"forwardRevenue", "forwardOperatingMargin"}
    required_names = allowed_names if forecast_mode == "source_forward" else base_names
    if not required_names <= set(anchors_raw) or not set(anchors_raw) <= allowed_names:
        missing = sorted(required_names - set(anchors_raw))
        extras = sorted(set(anchors_raw) - allowed_names)
        raise ScenarioPolicyError(
            f"SCENARIO_POLICY_BLOCKED: anchors require exact fields; missing={missing}, extras={extras}"
        )
    anchors: dict[str, dict[str, Any]] = {}
    for name in (
        "ltmRevenue", "ltmOperatingIncome", "priorLtmRevenue", "priorLtmOperatingIncome",
        "dilutedShares",
    ):
        unit = (
            "listed_security_equivalent_millions"
            if name == "dilutedShares"
            else "reporting_currency_millions"
        )
        anchors[name] = _normalize_anchor(
            anchors_raw[name],
            name=name,
            expected_basis=REPORTED_BASIS[name],
            expected_unit=unit,
            reported_period=name in {
                "ltmRevenue", "ltmOperatingIncome",
                "priorLtmRevenue", "priorLtmOperatingIncome",
            },
        )
    _validate_ltm_periods(anchors, as_of=as_of)
    if forecast_mode == "reported_trend":
        prior_revenue = anchors["priorLtmRevenue"]["value"]
        prior_operating_income = anchors["priorLtmOperatingIncome"]["value"]
        ltm_revenue = anchors["ltmRevenue"]["value"]
        ltm_operating_income = anchors["ltmOperatingIncome"]["value"]
        if min(prior_revenue, prior_operating_income, ltm_revenue, ltm_operating_income) <= 0:
            raise ScenarioPolicyError(
                "SCENARIO_POLICY_BLOCKED: reported-trend fallback requires positive current and prior LTM revenue/operating income"
            )
        trailing_growth = max(-0.25, min(0.50, ltm_revenue / prior_revenue - 1))
        growth = trailing_growth * REPORTED_TREND_RETENTION
        current_margin = ltm_operating_income / ltm_revenue
        prior_margin = prior_operating_income / prior_revenue
        trailing_margin_change = max(-0.05, min(0.05, current_margin - prior_margin))
        margin_change = trailing_margin_change * REPORTED_TREND_RETENTION
        forward_margin = max(0.05, min(0.60, current_margin + margin_change))
        source_ids = sorted(
            set(anchors["ltmRevenue"]["sourceIds"])
            | set(anchors["ltmOperatingIncome"]["sourceIds"])
            | set(anchors["priorLtmRevenue"]["sourceIds"])
            | set(anchors["priorLtmOperatingIncome"]["sourceIds"])
        )
        primary_ids = sorted(
            set(anchors["ltmRevenue"]["primarySourceIds"])
            | set(anchors["ltmOperatingIncome"]["primarySourceIds"])
            | set(anchors["priorLtmRevenue"]["primarySourceIds"])
            | set(anchors["priorLtmOperatingIncome"]["primarySourceIds"])
        )
        as_of_value = date.fromisoformat(as_of)
        month_index = as_of_value.month - 1 + HORIZON_MONTHS
        year = as_of_value.year + month_index // 12
        month = month_index % 12 + 1
        day = min(as_of_value.day, calendar.monthrange(year, month)[1])
        horizon_end = date(year, month, day).isoformat()
        derived_forward = {
            "forwardRevenue": {
                "value": ltm_revenue * (1 + growth),
                "basis": "reported_trend_extrapolation",
                "unit": "reporting_currency_millions",
                "sourceIds": source_ids,
                "primarySourceIds": primary_ids,
                "horizonEndDate": horizon_end,
                "observedAt": as_of,
            },
            "forwardOperatingMargin": {
                "value": forward_margin,
                "basis": "reported_trend_extrapolation",
                "unit": "ratio",
                "sourceIds": source_ids,
                "primarySourceIds": primary_ids,
                "horizonEndDate": horizon_end,
                "observedAt": as_of,
            },
        }
        for name, expected in derived_forward.items():
            if name in anchors_raw:
                supplied = _normalize_anchor(
                    anchors_raw[name],
                    name=name,
                    expected_unit=expected["unit"],
                    forward=True,
                )
                if supplied != expected:
                    raise ScenarioPolicyError(
                        f"SCENARIO_POLICY_BLOCKED: anchors.{name} conflicts with deterministic reported-trend fallback"
                    )
            anchors[name] = expected
    else:
        anchors["forwardRevenue"] = _normalize_anchor(
            anchors_raw["forwardRevenue"],
            name="forwardRevenue",
            expected_unit="reporting_currency_millions",
            forward=True,
        )
        anchors["forwardOperatingMargin"] = _normalize_anchor(
            anchors_raw["forwardOperatingMargin"],
            name="forwardOperatingMargin",
            expected_unit="ratio",
            forward=True,
        )
        if anchors["forwardRevenue"]["basis"] not in FORWARD_BASES:
            raise ScenarioPolicyError(
                "SCENARIO_POLICY_BLOCKED: source_forward mode requires consensus or management evidence"
            )
    if anchors["forwardRevenue"]["basis"] != anchors["forwardOperatingMargin"]["basis"]:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forward revenue and margin must use the same evidence basis"
        )
    if anchors["forwardRevenue"]["horizonEndDate"] != anchors["forwardOperatingMargin"]["horizonEndDate"]:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forward revenue and margin must use the same horizon end date"
        )
    if anchors["forwardRevenue"]["observedAt"] != anchors["forwardOperatingMargin"]["observedAt"]:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forward revenue and margin must use the same observation date"
        )
    if date.fromisoformat(anchors["forwardRevenue"]["observedAt"]) > date.fromisoformat(as_of):
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forward estimate observation is post-as-of"
        )
    horizon_days = (
        date.fromisoformat(anchors["forwardRevenue"]["horizonEndDate"])
        - date.fromisoformat(as_of)
    ).days
    if not 450 <= horizon_days <= 650:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forward estimate horizon must be 15-21 months after as-of"
        )
    normalized = {
        "schemaVersion": INPUT_SCHEMA_VERSION,
        "ticker": ticker,
        "asOfDate": as_of,
        "horizonMonths": HORIZON_MONTHS,
        "forecastMode": forecast_mode,
        "currentPrice": current,
        "anchors": anchors,
        "contingentDilutionEffects": contingent_dilution_effects,
    }
    _validate_source_ledger(normalized, sources)
    return normalized


def build_scenario_policy(
    raw: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return the one allowed 18-month scenario construction.

    The function does not accept producer-authored probabilities, per-scenario
    growth rates, margins, valuation factors, targets, or contingent shares.
    Contingent dilution is accepted only through the coordinator-owned input
    ledger and is applied once in each explicitly named scenario.
    """

    inputs = _normalize_input(raw, sources=sources)
    anchors = inputs["anchors"]
    current_price = inputs["currentPrice"]["value"]
    ltm_revenue = anchors["ltmRevenue"]["value"]
    ltm_operating_income = anchors["ltmOperatingIncome"]["value"]
    forward_revenue = anchors["forwardRevenue"]["value"]
    forward_margin = anchors["forwardOperatingMargin"]["value"]
    shares = anchors["dilutedShares"]["value"]
    if ltm_revenue <= 0 or ltm_operating_income <= 0 or forward_revenue <= 0 or shares <= 0:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: revenue, operating income, and diluted shares must be positive"
        )
    ltm_margin = ltm_operating_income / ltm_revenue
    if not 0.05 <= ltm_margin <= 0.60:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: source-anchored relative equity/operating-income policy is not valid when LTM operating margin is outside 5%-60%"
        )
    if not 0.05 <= forward_margin <= 0.60:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forward operating margin must be between 5% and 60%"
        )
    forward_ratio = forward_revenue / ltm_revenue
    if not 0.75 <= forward_ratio <= 2.00:
        raise ScenarioPolicyError(
            "SCENARIO_POLICY_BLOCKED: forward revenue must be 75%-200% of reported LTM revenue"
        )
    current_equity_value = current_price * shares
    scenarios: list[dict[str, Any]] = []
    for scenario_id in SCENARIO_IDS:
        sensitivity = SENSITIVITIES[scenario_id]
        revenue = forward_revenue * sensitivity["revenueMultiplier"]
        margin = forward_margin + sensitivity["marginDelta"]
        if not 0.01 <= margin <= 0.65:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {scenario_id} operating margin falls outside 1%-65%"
            )
        relative_valuation_factor = sensitivity["relativeValuationFactor"]
        operating_income = revenue * margin
        operating_income_index = operating_income / ltm_operating_income
        equity_value_index = operating_income_index * relative_valuation_factor
        pre_dilution_target_price = current_price * equity_value_index
        applicable_effects = [
            copy.deepcopy(effect)
            for effect in inputs["contingentDilutionEffects"]
            if scenario_id in effect["scenarioIds"]
        ]
        applicable_effect_ids = [effect["effectId"] for effect in applicable_effects]
        if len(applicable_effect_ids) != len(set(applicable_effect_ids)):
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {scenario_id} contingent dilution contains duplicate effects"
            )
        incremental_contingent_shares = sum(
            effect["incrementalShares"] for effect in applicable_effects
        )
        diluted_shares = shares + incremental_contingent_shares
        dilution_factor = shares / diluted_shares
        target_price = pre_dilution_target_price * dilution_factor
        if target_price <= 0:
            raise ScenarioPolicyError(
                f"SCENARIO_POLICY_BLOCKED: {scenario_id} target price is non-positive"
            )
        scenarios.append(
            {
                "id": scenario_id,
                "probability": PROBABILITIES[scenario_id],
                "revenue": revenue,
                "revenueGrowth": revenue / ltm_revenue - 1,
                "operatingMargin": margin,
                "operatingIncome": operating_income,
                "operatingIncomeIndex": operating_income_index,
                "relativeValuationFactor": relative_valuation_factor,
                "equityValueIndex": equity_value_index,
                "reportedDilutedShares": shares,
                "applicableContingentDilutionEffectIds": applicable_effect_ids,
                "applicableContingentDilutionEffects": applicable_effects,
                "incrementalContingentShares": incremental_contingent_shares,
                "dilutedShares": diluted_shares,
                "dilutionFactor": dilution_factor,
                "preDilutionTargetPrice": pre_dilution_target_price,
                "targetPrice": target_price,
                "return": target_price / current_price - 1,
            }
        )
    output: dict[str, Any] = {
        "schemaVersion": OUTPUT_SCHEMA_VERSION,
        "methodVersion": METHOD_VERSION,
        "ticker": inputs["ticker"],
        "asOfDate": inputs["asOfDate"],
        "horizonMonths": HORIZON_MONTHS,
        "valuationDataQuality": "complete",
        "inputSha256": _sha256(inputs),
        "inputs": copy.deepcopy(inputs),
        "probabilityPolicy": copy.deepcopy(PROBABILITIES),
        "sensitivityPolicy": copy.deepcopy(SENSITIVITIES),
        "derived": {
            "ltmOperatingMargin": ltm_margin,
            "forwardRevenueToLtm": forward_ratio,
            "currentEquityValue": current_equity_value,
            "relativeModelIdentity": (
                "target/current = operating-income-index × "
                "relative-valuation-factor × dilution-factor"
            ),
        },
        "scenarios": scenarios,
    }
    output["scenarioPolicySha256"] = _sha256(output)
    return output


def validate_scenario_policy(
    policy: Any,
    *,
    sources: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Rebuild a policy from embedded inputs and report every conflict."""

    if not isinstance(policy, Mapping):
        return ["scenarioPolicy must be an object"]
    inputs = policy.get("inputs")
    try:
        expected = build_scenario_policy(_mapping(inputs, "scenarioPolicy.inputs"), sources=sources)
    except ScenarioPolicyError as exc:
        return [str(exc)]
    if dict(policy) != expected:
        errors: list[str] = []
        for key in (
            "schemaVersion", "methodVersion", "ticker", "asOfDate", "horizonMonths",
            "valuationDataQuality",
            "inputSha256", "probabilityPolicy", "sensitivityPolicy", "derived", "scenarios",
            "scenarioPolicySha256",
        ):
            if policy.get(key) != expected.get(key):
                errors.append(f"scenarioPolicy.{key} conflicts with deterministic reconstruction")
        extras = sorted(set(policy) - set(expected))
        if extras:
            errors.append(f"scenarioPolicy contains unsupported fields {extras}")
        return errors or ["scenarioPolicy differs from deterministic reconstruction"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = json.loads(args.input.read_text(encoding="utf-8"))
        sources = None
        if args.sources:
            source_value = json.loads(args.sources.read_text(encoding="utf-8"))
            sources = source_value.get("sources") if isinstance(source_value, dict) else source_value
            if not isinstance(sources, list):
                raise ScenarioPolicyError(
                    "SCENARIO_POLICY_BLOCKED: --sources must contain an array or a sources array"
                )
        output = build_scenario_policy(raw, sources=sources)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(_canonical_bytes(output))
        print(output["scenarioPolicySha256"])
        return 0
    except (OSError, json.JSONDecodeError, ScenarioPolicyError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "HORIZON_MONTHS",
    "INPUT_SCHEMA_VERSION",
    "METHOD_VERSION",
    "OUTPUT_SCHEMA_VERSION",
    "PROBABILITIES",
    "REPORTED_TREND_RETENTION",
    "SENSITIVITIES",
    "ScenarioPolicyError",
    "build_scenario_policy",
    "validate_scenario_policy",
]

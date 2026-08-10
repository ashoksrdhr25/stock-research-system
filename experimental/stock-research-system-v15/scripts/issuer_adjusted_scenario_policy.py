#!/usr/bin/env python3
"""Build the fail-closed issuer-adjusted reported-trend scenario policy.

Use this policy only when current and prior GAAP LTM operating income cannot
support the ordinary scenario-policy construction and the issuer publishes
complete period reconciliations for the same adjustment definition. The builder
reconstructs both LTM periods from fiscal-year plus current YTD less prior YTD,
then applies the same fixed 18-month probability and sensitivity policy used by
the canonical relative-operating-income model.
"""

from __future__ import annotations

import argparse
import calendar
import copy
import hashlib
import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Mapping

from scenario_policy import _normalize_contingent_dilution_effects


INPUT_SCHEMA_VERSION = "scenario-policy-input-v3"
OUTPUT_SCHEMA_VERSION = "scenario-policy-v3"
METHOD_VERSION = "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1"
FORECAST_MODE = "issuer_adjusted_reported_trend"
HORIZON_MONTHS = 18
TREND_RETENTION = 0.50
SCENARIO_IDS = ("bear", "base", "bull")
PROBABILITIES = {"bear": 0.25, "base": 0.50, "bull": 0.25}
SENSITIVITIES = {
    "bear": {"revenueMultiplier": 0.90, "marginDelta": -0.02, "relativeValuationFactor": 0.85},
    "base": {"revenueMultiplier": 1.00, "marginDelta": 0.00, "relativeValuationFactor": 1.00},
    "bull": {"revenueMultiplier": 1.10, "marginDelta": 0.02, "relativeValuationFactor": 1.15},
}
ADJUSTMENT_COMPONENTS = (
    "stock_based_compensation",
    "acquired_intangible_amortization",
    "restructuring",
)
ADJUSTMENT_DEFINITION = {
    "allowedComponents": list(ADJUSTMENT_COMPONENTS),
    "bridgeFormula": "fiscal_year + current_ytd - prior_ytd",
    "componentTreatment": {
        "acquired_intangible_amortization": "issuer_quantified_add_back",
        "restructuring": "separately_quantified_one_time_add_back",
        "stock_based_compensation": "issuer_quantified_add_back",
    },
    "definitionVersion": "issuer-adjusted-operating-income-v1",
    "priorLtmRestructuringRequirement": "zero",
    "reconciliationFormula": "gaap_operating_income + stock_based_compensation + acquired_intangible_amortization + restructuring = issuer_adjusted_operating_income",
}
RECONCILIATION_TOLERANCE = 0.001


class IssuerAdjustedScenarioPolicyError(ValueError):
    """Raised when the issuer-adjusted bridge is unsupported or inconsistent."""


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
        raise IssuerAdjustedScenarioPolicyError(f"{path} must be a finite number")
    return float(value)


def _mapping(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise IssuerAdjustedScenarioPolicyError(f"{path} must be an object")
    return copy.deepcopy(dict(value))


def _strict_keys(value: Mapping[str, Any], allowed: set[str], path: str) -> None:
    extras = sorted(set(value) - allowed)
    if extras:
        raise IssuerAdjustedScenarioPolicyError(
            f"{path} contains unsupported fields {extras}"
        )


def _iso_date(value: Any, path: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError) as exc:
        raise IssuerAdjustedScenarioPolicyError(f"{path} must be an ISO date") from exc


def _source_ids(value: Any, path: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise IssuerAdjustedScenarioPolicyError(f"{path} must be a non-empty array")
    if any(not isinstance(item, str) or not item for item in value):
        raise IssuerAdjustedScenarioPolicyError(f"{path} contains an invalid source ID")
    if len(value) != len(set(value)):
        raise IssuerAdjustedScenarioPolicyError(f"{path} contains duplicate source IDs")
    return sorted(value)


def _add_months(value: str, months: int) -> str:
    parsed = date.fromisoformat(value)
    month_index = parsed.month - 1 + months
    year = parsed.year + month_index // 12
    month = month_index % 12 + 1
    day = min(parsed.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


def _normalize_anchor(
    value: Any,
    *,
    path: str,
    basis: str,
    unit: str,
    dated_period: bool = False,
) -> dict[str, Any]:
    row = _mapping(value, path)
    allowed = {"value", "basis", "unit", "sourceIds", "primarySourceIds"}
    if dated_period:
        allowed |= {"periodStartDate", "periodEndDate"}
    _strict_keys(row, allowed, path)
    if row.get("basis") != basis:
        raise IssuerAdjustedScenarioPolicyError(f"{path}.basis must be {basis}")
    if row.get("unit") != unit:
        raise IssuerAdjustedScenarioPolicyError(f"{path}.unit must be {unit}")
    normalized = {
        "value": _finite(row.get("value"), f"{path}.value"),
        "basis": basis,
        "unit": unit,
        "sourceIds": _source_ids(row.get("sourceIds"), f"{path}.sourceIds"),
        "primarySourceIds": _source_ids(
            row.get("primarySourceIds"), f"{path}.primarySourceIds"
        ),
    }
    if not set(normalized["primarySourceIds"]) <= set(normalized["sourceIds"]):
        raise IssuerAdjustedScenarioPolicyError(
            f"{path}.primarySourceIds must be a subset of sourceIds"
        )
    if dated_period:
        start = _iso_date(row.get("periodStartDate"), f"{path}.periodStartDate")
        end = _iso_date(row.get("periodEndDate"), f"{path}.periodEndDate")
        duration = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
        if not 350 <= duration <= 380:
            raise IssuerAdjustedScenarioPolicyError(
                f"{path} must cover an approximately twelve-month period"
            )
        normalized["periodStartDate"] = start
        normalized["periodEndDate"] = end
    return normalized


def _normalize_period(value: Any, index: int, as_of: str) -> dict[str, Any]:
    path = f"issuerAdjustedPeriods[{index}]"
    row = _mapping(value, path)
    _strict_keys(
        row,
        {
            "periodId",
            "periodKind",
            "periodStartDate",
            "periodEndDate",
            "unit",
            "revenue",
            "gaapOperatingIncome",
            "adjustments",
            "issuerAdjustedOperatingIncome",
            "sourceIds",
            "primarySourceIds",
        },
        path,
    )
    period_id = str(row.get("periodId") or "").strip()
    if not period_id:
        raise IssuerAdjustedScenarioPolicyError(f"{path}.periodId is required")
    period_kind = row.get("periodKind")
    if period_kind not in {"fiscal_year", "year_to_date"}:
        raise IssuerAdjustedScenarioPolicyError(f"{path}.periodKind is invalid")
    start = _iso_date(row.get("periodStartDate"), f"{path}.periodStartDate")
    end = _iso_date(row.get("periodEndDate"), f"{path}.periodEndDate")
    if start > end or end > as_of:
        raise IssuerAdjustedScenarioPolicyError(f"{path} has an invalid period")
    if row.get("unit") != "reporting_currency_millions":
        raise IssuerAdjustedScenarioPolicyError(
            f"{path}.unit must be reporting_currency_millions"
        )
    adjustments = _mapping(row.get("adjustments"), f"{path}.adjustments")
    if set(adjustments) != set(ADJUSTMENT_COMPONENTS):
        raise IssuerAdjustedScenarioPolicyError(
            f"{path}.adjustments must contain the controlled component set"
        )
    normalized_adjustments: dict[str, dict[str, Any]] = {}
    adjustment_total = 0.0
    for component in ADJUSTMENT_COMPONENTS:
        component_row = _mapping(adjustments[component], f"{path}.adjustments.{component}")
        allowed = {"value"} | ({"separatelyQuantified"} if component == "restructuring" else set())
        _strict_keys(component_row, allowed, f"{path}.adjustments.{component}")
        amount = _finite(component_row.get("value"), f"{path}.adjustments.{component}.value")
        if amount < 0:
            raise IssuerAdjustedScenarioPolicyError(
                f"{path}.adjustments.{component}.value cannot be negative"
            )
        if component == "restructuring":
            separately_quantified = component_row.get("separatelyQuantified")
            if not isinstance(separately_quantified, bool):
                raise IssuerAdjustedScenarioPolicyError(
                    f"{path}.adjustments.restructuring.separatelyQuantified must be boolean"
                )
            if amount and not separately_quantified:
                raise IssuerAdjustedScenarioPolicyError(
                    f"{path} restructuring must be separately quantified"
                )
            normalized_adjustments[component] = {
                "separatelyQuantified": separately_quantified,
                "value": amount,
            }
        else:
            normalized_adjustments[component] = {"value": amount}
        adjustment_total += amount
    gaap = _finite(row.get("gaapOperatingIncome"), f"{path}.gaapOperatingIncome")
    adjusted = _finite(
        row.get("issuerAdjustedOperatingIncome"),
        f"{path}.issuerAdjustedOperatingIncome",
    )
    if abs(gaap + adjustment_total - adjusted) > RECONCILIATION_TOLERANCE:
        raise IssuerAdjustedScenarioPolicyError(
            f"{path}.issuerAdjustedOperatingIncome does not reconcile"
        )
    source_ids = _source_ids(row.get("sourceIds"), f"{path}.sourceIds")
    primary_ids = _source_ids(row.get("primarySourceIds"), f"{path}.primarySourceIds")
    if not set(primary_ids) <= set(source_ids):
        raise IssuerAdjustedScenarioPolicyError(
            f"{path}.primarySourceIds must be a subset of sourceIds"
        )
    return {
        "adjustments": normalized_adjustments,
        "gaapOperatingIncome": gaap,
        "issuerAdjustedOperatingIncome": adjusted,
        "periodEndDate": end,
        "periodId": period_id,
        "periodKind": period_kind,
        "periodStartDate": start,
        "primarySourceIds": primary_ids,
        "revenue": _finite(row.get("revenue"), f"{path}.revenue"),
        "sourceIds": source_ids,
        "unit": "reporting_currency_millions",
    }


def _build_bridge(
    spec: dict[str, Any],
    *,
    name: str,
    periods: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    _strict_keys(
        spec,
        {"basis", "fiscalYearPeriodId", "currentYtdPeriodId", "priorYtdPeriodId"},
        f"issuerAdjustedBridges.{name}",
    )
    if spec.get("basis") != "fiscal_year_plus_current_ytd_minus_prior_ytd":
        raise IssuerAdjustedScenarioPolicyError(
            f"issuerAdjustedBridges.{name}.basis is invalid"
        )
    try:
        fiscal_year = periods[spec["fiscalYearPeriodId"]]
        current_ytd = periods[spec["currentYtdPeriodId"]]
        prior_ytd = periods[spec["priorYtdPeriodId"]]
    except KeyError as exc:
        raise IssuerAdjustedScenarioPolicyError(
            f"issuerAdjustedBridges.{name} references an unknown period"
        ) from exc
    if fiscal_year["periodKind"] != "fiscal_year" or any(
        row["periodKind"] != "year_to_date" for row in (current_ytd, prior_ytd)
    ):
        raise IssuerAdjustedScenarioPolicyError(
            f"issuerAdjustedBridges.{name} period kinds are invalid"
        )
    if fiscal_year["periodStartDate"] != prior_ytd["periodStartDate"]:
        raise IssuerAdjustedScenarioPolicyError(
            f"issuerAdjustedBridges.{name} fiscal year and prior YTD do not share a start"
        )
    if date.fromisoformat(current_ytd["periodEndDate"]) <= date.fromisoformat(
        prior_ytd["periodEndDate"]
    ):
        raise IssuerAdjustedScenarioPolicyError(
            f"issuerAdjustedBridges.{name} current YTD is not later than prior YTD"
        )
    calculate = lambda field: round(
        fiscal_year[field] + current_ytd[field] - prior_ytd[field], 3
    )
    adjustments = {
        component: round(
            fiscal_year["adjustments"][component]["value"]
            + current_ytd["adjustments"][component]["value"]
            - prior_ytd["adjustments"][component]["value"],
            3,
        )
        for component in ADJUSTMENT_COMPONENTS
    }
    if any(value < -RECONCILIATION_TOLERANCE for value in adjustments.values()):
        raise IssuerAdjustedScenarioPolicyError(
            f"issuerAdjustedBridges.{name} creates a negative adjustment"
        )
    adjustment_load = round(sum(adjustments.values()), 3)
    gaap = calculate("gaapOperatingIncome")
    adjusted = calculate("issuerAdjustedOperatingIncome")
    reconciliation_difference = adjusted - (gaap + adjustment_load)
    if abs(reconciliation_difference) > RECONCILIATION_TOLERANCE:
        raise IssuerAdjustedScenarioPolicyError(
            f"issuerAdjustedBridges.{name} does not reconcile"
        )
    revenue = calculate("revenue")
    if revenue <= 0 or adjusted <= 0:
        raise IssuerAdjustedScenarioPolicyError(
            f"issuerAdjustedBridges.{name} requires positive revenue and adjusted operating income"
        )
    source_ids = sorted(
        set(fiscal_year["sourceIds"])
        | set(current_ytd["sourceIds"])
        | set(prior_ytd["sourceIds"])
    )
    primary_ids = sorted(
        set(fiscal_year["primarySourceIds"])
        | set(current_ytd["primarySourceIds"])
        | set(prior_ytd["primarySourceIds"])
    )
    return {
        "adjustmentLoad": adjustment_load,
        "adjustmentLoadPercentOfRevenue": adjustment_load / revenue * 100,
        "adjustmentLoadToRevenue": adjustment_load / revenue,
        "adjustments": adjustments,
        "basis": "fiscal_year_plus_current_ytd_minus_prior_ytd",
        "gaapOperatingIncome": gaap,
        "issuerAdjustedOperatingIncome": adjusted,
        "periodEndDate": current_ytd["periodEndDate"],
        "periodStartDate": (
            date.fromisoformat(prior_ytd["periodEndDate"]) + timedelta(days=1)
        ).isoformat(),
        "primarySourceIds": primary_ids,
        "reconciliationDifference": 0.0 if abs(reconciliation_difference) <= RECONCILIATION_TOLERANCE else reconciliation_difference,
        "revenue": revenue,
        "sourceIds": source_ids,
    }


def _validate_sources(inputs: dict[str, Any], sources: list[dict[str, Any]] | None) -> None:
    if sources is None:
        return
    source_by_id = {
        row.get("id"): row
        for row in sources
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }

    def check(ids: list[str], path: str, *, primary: bool = False) -> None:
        for source_id in ids:
            row = source_by_id.get(source_id)
            if row is None:
                raise IssuerAdjustedScenarioPolicyError(
                    f"{path} contains unresolved source {source_id}"
                )
            if primary and row.get("primary") is not True:
                raise IssuerAdjustedScenarioPolicyError(
                    f"{path} source {source_id} is not primary"
                )

    for path, row in [("currentPrice", inputs["currentPrice"]), *[(f"anchors.{key}", value) for key, value in inputs["anchors"].items()]]:
        check(row["sourceIds"], f"{path}.sourceIds")
        check(row["primarySourceIds"], f"{path}.primarySourceIds", primary=True)
    for period in inputs["issuerAdjustedPeriods"]:
        check(period["sourceIds"], f"period {period['periodId']}.sourceIds")
        check(period["primarySourceIds"], f"period {period['periodId']}.primarySourceIds", primary=True)


def build_issuer_adjusted_scenario_policy(
    raw: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return the deterministic issuer-adjusted V3 policy."""

    value = _mapping(raw, "scenario policy input")
    _strict_keys(
        value,
        {
            "schemaVersion",
            "ticker",
            "asOfDate",
            "horizonMonths",
            "forecastMode",
            "currentPrice",
            "anchors",
            "contingentDilutionEffects",
            "issuerAdjustedPeriods",
            "issuerAdjustedBridges",
            "adjustmentDefinitionSha256",
        },
        "scenario policy input",
    )
    if value.get("schemaVersion") != INPUT_SCHEMA_VERSION:
        raise IssuerAdjustedScenarioPolicyError(
            f"schemaVersion must be {INPUT_SCHEMA_VERSION}"
        )
    ticker = str(value.get("ticker") or "").strip().upper()
    if not ticker or len(ticker) > 12:
        raise IssuerAdjustedScenarioPolicyError("ticker is invalid")
    as_of = _iso_date(value.get("asOfDate"), "asOfDate")
    if value.get("horizonMonths") != HORIZON_MONTHS:
        raise IssuerAdjustedScenarioPolicyError(
            f"horizonMonths must be {HORIZON_MONTHS}"
        )
    if value.get("forecastMode") != FORECAST_MODE:
        raise IssuerAdjustedScenarioPolicyError(
            f"forecastMode must be {FORECAST_MODE}"
        )
    definition_hash = _sha256(ADJUSTMENT_DEFINITION)
    if value.get("adjustmentDefinitionSha256") != definition_hash:
        raise IssuerAdjustedScenarioPolicyError(
            "adjustmentDefinitionSha256 does not match the controlled definition"
        )
    current_price = _normalize_anchor(
        value.get("currentPrice"),
        path="currentPrice",
        basis="frozen_market_close",
        unit="trading_currency_per_listed_security",
    )
    if current_price["value"] <= 0:
        raise IssuerAdjustedScenarioPolicyError("currentPrice.value must be positive")
    anchors_raw = _mapping(value.get("anchors"), "anchors")
    if set(anchors_raw) != {
        "ltmRevenue",
        "ltmOperatingIncome",
        "priorLtmRevenue",
        "priorLtmOperatingIncome",
        "dilutedShares",
    }:
        raise IssuerAdjustedScenarioPolicyError(
            "anchors must contain the exact reported and issuer-adjusted base set"
        )
    anchors = {
        "ltmRevenue": _normalize_anchor(
            anchors_raw["ltmRevenue"],
            path="anchors.ltmRevenue",
            basis="latest_twelve_months_reported",
            unit="reporting_currency_millions",
            dated_period=True,
        ),
        "ltmOperatingIncome": _normalize_anchor(
            anchors_raw["ltmOperatingIncome"],
            path="anchors.ltmOperatingIncome",
            basis="latest_twelve_months_issuer_adjusted_constructed",
            unit="reporting_currency_millions",
            dated_period=True,
        ),
        "priorLtmRevenue": _normalize_anchor(
            anchors_raw["priorLtmRevenue"],
            path="anchors.priorLtmRevenue",
            basis="prior_twelve_months_reported",
            unit="reporting_currency_millions",
            dated_period=True,
        ),
        "priorLtmOperatingIncome": _normalize_anchor(
            anchors_raw["priorLtmOperatingIncome"],
            path="anchors.priorLtmOperatingIncome",
            basis="prior_twelve_months_issuer_adjusted_constructed",
            unit="reporting_currency_millions",
            dated_period=True,
        ),
        "dilutedShares": _normalize_anchor(
            anchors_raw["dilutedShares"],
            path="anchors.dilutedShares",
            basis="latest_reported_diluted_weighted_average",
            unit="listed_security_equivalent_millions",
        ),
    }
    if anchors["dilutedShares"]["value"] <= 0:
        raise IssuerAdjustedScenarioPolicyError("dilutedShares must be positive")
    for revenue_name, income_name in (
        ("ltmRevenue", "ltmOperatingIncome"),
        ("priorLtmRevenue", "priorLtmOperatingIncome"),
    ):
        if (
            anchors[revenue_name]["periodStartDate"],
            anchors[revenue_name]["periodEndDate"],
        ) != (
            anchors[income_name]["periodStartDate"],
            anchors[income_name]["periodEndDate"],
        ):
            raise IssuerAdjustedScenarioPolicyError(
                f"{revenue_name} and {income_name} periods differ"
            )
    period_rows = value.get("issuerAdjustedPeriods")
    if not isinstance(period_rows, list) or len(period_rows) < 5:
        raise IssuerAdjustedScenarioPolicyError(
            "issuerAdjustedPeriods must contain the bridge periods"
        )
    normalized_periods = [
        _normalize_period(row, index, as_of) for index, row in enumerate(period_rows)
    ]
    normalized_periods.sort(key=lambda row: (row["periodEndDate"], row["periodId"]))
    periods = {row["periodId"]: row for row in normalized_periods}
    if len(periods) != len(normalized_periods):
        raise IssuerAdjustedScenarioPolicyError(
            "issuerAdjustedPeriods contains duplicate period IDs"
        )
    bridge_specs_raw = _mapping(value.get("issuerAdjustedBridges"), "issuerAdjustedBridges")
    if set(bridge_specs_raw) != {"priorLtm", "currentLtm"}:
        raise IssuerAdjustedScenarioPolicyError(
            "issuerAdjustedBridges must contain priorLtm and currentLtm"
        )
    bridge_specs = {
        name: _mapping(bridge_specs_raw[name], f"issuerAdjustedBridges.{name}")
        for name in ("currentLtm", "priorLtm")
    }
    bridges = {
        name: _build_bridge(bridge_specs[name], name=name, periods=periods)
        for name in ("currentLtm", "priorLtm")
    }
    if abs(bridges["priorLtm"]["adjustments"]["restructuring"]) > RECONCILIATION_TOLERANCE:
        raise IssuerAdjustedScenarioPolicyError(
            "priorLtm restructuring must be zero under the controlled definition"
        )
    anchor_bridge_pairs = {
        "ltmRevenue": ("currentLtm", "revenue"),
        "ltmOperatingIncome": ("currentLtm", "issuerAdjustedOperatingIncome"),
        "priorLtmRevenue": ("priorLtm", "revenue"),
        "priorLtmOperatingIncome": ("priorLtm", "issuerAdjustedOperatingIncome"),
    }
    for anchor_name, (bridge_name, bridge_field) in anchor_bridge_pairs.items():
        if abs(anchors[anchor_name]["value"] - bridges[bridge_name][bridge_field]) > RECONCILIATION_TOLERANCE:
            raise IssuerAdjustedScenarioPolicyError(
                f"anchors.{anchor_name} differs from the {bridge_name} reconstruction"
            )
        if anchors[anchor_name]["sourceIds"] != bridges[bridge_name]["sourceIds"]:
            raise IssuerAdjustedScenarioPolicyError(
                f"anchors.{anchor_name}.sourceIds differ from the reconstructed bridge"
            )
        if anchors[anchor_name]["primarySourceIds"] != bridges[bridge_name]["primarySourceIds"]:
            raise IssuerAdjustedScenarioPolicyError(
                f"anchors.{anchor_name}.primarySourceIds differ from the reconstructed bridge"
            )
    prior_revenue = anchors["priorLtmRevenue"]["value"]
    current_revenue = anchors["ltmRevenue"]["value"]
    prior_income = anchors["priorLtmOperatingIncome"]["value"]
    current_income = anchors["ltmOperatingIncome"]["value"]
    if min(prior_revenue, current_revenue, prior_income, current_income) <= 0:
        raise IssuerAdjustedScenarioPolicyError(
            "issuer-adjusted trend requires positive current and prior revenue and operating income"
        )
    reported_growth = current_revenue / prior_revenue - 1
    current_margin = current_income / current_revenue
    prior_margin = prior_income / prior_revenue
    forward_revenue = current_revenue * (1 + reported_growth * TREND_RETENTION)
    forward_margin = current_margin + (current_margin - prior_margin) * TREND_RETENTION
    if not 0.05 <= forward_margin <= 0.60:
        raise IssuerAdjustedScenarioPolicyError(
            "forward issuer-adjusted margin falls outside 5%-60%"
        )
    horizon_end = _add_months(as_of, HORIZON_MONTHS)
    forward_sources = bridges["currentLtm"]["sourceIds"]
    forward_primary = bridges["currentLtm"]["primarySourceIds"]
    anchors["forwardRevenue"] = {
        "basis": "issuer_adjusted_reported_trend_extrapolation",
        "horizonEndDate": horizon_end,
        "observedAt": as_of,
        "primarySourceIds": forward_primary,
        "sourceIds": forward_sources,
        "unit": "reporting_currency_millions",
        "value": forward_revenue,
    }
    anchors["forwardOperatingMargin"] = {
        "basis": "issuer_adjusted_reported_trend_extrapolation",
        "horizonEndDate": horizon_end,
        "observedAt": as_of,
        "primarySourceIds": forward_primary,
        "sourceIds": forward_sources,
        "unit": "ratio",
        "value": forward_margin,
    }
    inputs = {
        "adjustmentDefinitionSha256": definition_hash,
        "anchors": anchors,
        "asOfDate": as_of,
        "contingentDilutionEffects": _normalize_contingent_dilution_effects(
            value.get("contingentDilutionEffects")
        ),
        "currentPrice": current_price,
        "forecastMode": FORECAST_MODE,
        "horizonMonths": HORIZON_MONTHS,
        "issuerAdjustedBridges": bridge_specs,
        "issuerAdjustedPeriods": normalized_periods,
        "schemaVersion": INPUT_SCHEMA_VERSION,
        "ticker": ticker,
    }
    _validate_sources(inputs, sources)
    shares = anchors["dilutedShares"]["value"]
    scenarios: list[dict[str, Any]] = []
    for scenario_id in SCENARIO_IDS:
        settings = SENSITIVITIES[scenario_id]
        revenue = forward_revenue * settings["revenueMultiplier"]
        margin = forward_margin + settings["marginDelta"]
        if not 0.01 <= margin <= 0.65:
            raise IssuerAdjustedScenarioPolicyError(
                f"{scenario_id} operating margin falls outside 1%-65%"
            )
        operating_income = revenue * margin
        operating_index = operating_income / current_income
        applicable_effects = [
            copy.deepcopy(effect)
            for effect in inputs["contingentDilutionEffects"]
            if scenario_id in effect["scenarioIds"]
        ]
        incremental_shares = sum(
            effect["incrementalShares"] for effect in applicable_effects
        )
        diluted_shares = shares + incremental_shares
        dilution_factor = shares / diluted_shares
        equity_index = (
            operating_index
            * settings["relativeValuationFactor"]
            * dilution_factor
        )
        pre_dilution_equity_index = operating_index * settings["relativeValuationFactor"]
        pre_dilution_target = current_price["value"] * pre_dilution_equity_index
        target = pre_dilution_target * dilution_factor
        scenarios.append(
            {
                "applicableContingentDilutionEffectIds": [
                    effect["effectId"] for effect in applicable_effects
                ],
                "applicableContingentDilutionEffects": applicable_effects,
                "dilutedShares": diluted_shares,
                "dilutionFactor": dilution_factor,
                "equityValueIndex": equity_index,
                "id": scenario_id,
                "incrementalContingentShares": incremental_shares,
                "operatingIncome": operating_income,
                "operatingIncomeIndex": operating_index,
                "operatingMargin": margin,
                "preDilutionTargetPrice": pre_dilution_target,
                "probability": PROBABILITIES[scenario_id],
                "relativeValuationFactor": settings["relativeValuationFactor"],
                "reportedDilutedShares": shares,
                "return": target / current_price["value"] - 1,
                "revenue": revenue,
                "revenueGrowth": revenue / current_revenue - 1,
                "targetPrice": target,
            }
        )
    output: dict[str, Any] = {
        "asOfDate": as_of,
        "derived": {
            "currentEquityValue": current_price["value"] * shares,
            "forwardRevenueToLtm": forward_revenue / current_revenue,
            "ltmOperatingMargin": current_margin,
            "relativeModelIdentity": "target/current = operating-income-index × relative-valuation-factor × dilution-factor",
        },
        "diagnostics": {
            "adjustmentDefinition": copy.deepcopy(ADJUSTMENT_DEFINITION),
            "adjustmentDefinitionSha256": definition_hash,
            "adjustmentLoadChangePercentagePoints": (
                bridges["currentLtm"]["adjustmentLoadPercentOfRevenue"]
                - bridges["priorLtm"]["adjustmentLoadPercentOfRevenue"]
            ),
            "bridges": bridges,
            "reconciliationToleranceReportingCurrencyMillions": RECONCILIATION_TOLERANCE,
        },
        "horizonMonths": HORIZON_MONTHS,
        "inputSha256": _sha256(inputs),
        "inputs": inputs,
        "methodVersion": METHOD_VERSION,
        "probabilityPolicy": copy.deepcopy(PROBABILITIES),
        "scenarios": scenarios,
        "schemaVersion": OUTPUT_SCHEMA_VERSION,
        "sensitivityPolicy": copy.deepcopy(SENSITIVITIES),
        "ticker": ticker,
        "valuationDataQuality": "complete",
    }
    output["scenarioPolicySha256"] = _sha256(output)
    return output


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = _load(args.input)
        sources_value = _load(args.sources) if args.sources else None
        if isinstance(sources_value, dict):
            sources_value = sources_value.get("sources")
        if sources_value is not None and not isinstance(sources_value, list):
            raise IssuerAdjustedScenarioPolicyError(
                "sources file must be an array or an object with sources[]"
            )
        output = build_issuer_adjusted_scenario_policy(raw, sources=sources_value)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_suffix(args.output.suffix + ".tmp")
        temporary.write_bytes(_canonical_bytes(output))
        temporary.replace(args.output)
        print(
            json.dumps(
                {
                    "ok": True,
                    "output": str(args.output),
                    "scenarioPolicySha256": output["scenarioPolicySha256"],
                },
                sort_keys=True,
            )
        )
        return 0
    except (IssuerAdjustedScenarioPolicyError, OSError, json.JSONDecodeError) as exc:
        print(f"SCENARIO_POLICY_BLOCKED: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

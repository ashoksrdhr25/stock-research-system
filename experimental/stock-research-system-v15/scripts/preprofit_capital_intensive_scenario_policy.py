#!/usr/bin/env python3
"""Deterministic V4 valuation for pre-profit, capital-intensive issuers.

The target is anchored to a frozen, predeclared peer distribution of forward
gross-profit yields.  The issuer's current price is deliberately isolated in a
comparison-only block and is never an input to target construction.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from datetime import date
from typing import Any, Mapping


POLICY_ID = "preprofit_capital_intensive_peer_forward_gp"
INPUT_SCHEMA_VERSION = "scenario-policy-input-v4"
OUTPUT_SCHEMA_VERSION = "scenario-policy-v4"
TARGET_BLOCK_SCHEMA_VERSION = "preprofit-capital-intensive-target-block-v1"
PEER_SET_SCHEMA_VERSION = "predeclared-peer-set-v1"
SHARE_COUNT_SCHEMA_VERSION = "point-in-time-share-count-v1"
METHOD_VERSION = "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1"
FORECAST_MODE = POLICY_ID
HORIZON_MONTHS = 18
SCENARIO_IDS = ("bear", "base", "bull")
PROBABILITIES = {"bear": 0.25, "base": 0.50, "bull": 0.25}
SENSITIVITIES = {
    "bear": {
        "revenueMultiplier": 0.90,
        "grossMarginDelta": -0.02,
        "peerYieldQuantile": "q75",
    },
    "base": {
        "revenueMultiplier": 1.00,
        "grossMarginDelta": 0.00,
        "peerYieldQuantile": "q50",
    },
    "bull": {
        "revenueMultiplier": 1.10,
        "grossMarginDelta": 0.02,
        "peerYieldQuantile": "q25",
    },
}
QUANTILE_METHOD = "nearest-rank"
SELECTION_RULE_VERSION = "capital-intensive-pure-play-peer-selection-v1"
PRIMARY_AUTHORITIES = frozenset(
    {"primary", "company_primary", "regulator_primary", "primary_research", "market_data"}
)
LTM_MIN_DAYS = 350
LTM_MAX_DAYS = 380
MAX_REPORTED_STALENESS_DAYS = 150
MAX_SHARE_COUNT_STALENESS_DAYS = 120
MAX_FORWARD_STALENESS_DAYS = 120
MIN_FORWARD_HORIZON_DAYS = 450
MAX_FORWARD_HORIZON_DAYS = 650
MAX_PEER_HORIZON_DIFFERENCE_DAYS = 45
MIN_CAPITAL_INTENSITY = 0.20
MIN_PEERS = 5
MAX_PEERS = 12
MAX_YIELD_DISPERSION = 3.0
SHARE_COUNT_UNIT = "listed_security_equivalent_millions"
BASIC_SHARE_BASIS = "point_in_time_basic_shares_outstanding"
ORDINARY_CLAIM_BASIS = "gross_point_in_time_listed_security_equivalent_claim"
CLAIM_UNIVERSE_BASIS = "issuer_disclosed_equity_claim_universe"
ORDINARY_DILUTION_DISPOSITIONS = frozenset(
    {"complete_with_claims", "complete_no_claims"}
)
ORDINARY_CLAIM_TYPES = frozenset(
    {
        "restricted_stock_units",
        "performance_share_units_maximum",
        "employee_options_gross",
        "noncontingent_warrants_gross",
        "other_equity_settled_gross",
    }
)

PREDECESSOR_SPECS = {
    "ordinary_reported_trend": {
        "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
        "requiredReasonCode": "nonpositive_reported_operating_income",
    },
    "ordinary_source_forward": {
        "methodVersion": "source-anchored-relative-equity-operating-income-18m-v3",
        "requiredReasonCode": "nonpositive_reported_operating_income",
    },
    "issuer_adjusted_reported_trend": {
        "methodVersion": (
            "issuer-adjusted-reported-trend-relative-equity-operating-income-18m-v1"
        ),
        "allowedRequiredReasonCodes": {
            "incomplete_issuer_adjusted_reconciliation",
            "nonpositive_issuer_adjusted_operating_income",
        },
    },
}


class PreprofitCapitalIntensiveScenarioPolicyError(ValueError):
    """Raised when V4 eligibility or deterministic reconstruction fails."""


def _blocked(message: str) -> PreprofitCapitalIntensiveScenarioPolicyError:
    return PreprofitCapitalIntensiveScenarioPolicyError(
        f"PREPROFIT_POLICY_BLOCKED: {message}"
    )


def canonical_json_bytes(value: Any) -> bytes:
    """Return the byte representation used by every V4 hash."""

    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    """Return a lowercase SHA-256 digest of canonical JSON."""

    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _mapping(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise _blocked(f"{path} must be an object")
    return copy.deepcopy(dict(value))


def _exact_keys(value: Mapping[str, Any], expected: set[str], path: str) -> None:
    missing = sorted(expected - set(value))
    extras = sorted(set(value) - expected)
    if missing or extras:
        raise _blocked(
            f"{path} requires exact fields; missing={missing}, extras={extras}"
        )


def _finite(value: Any, path: str) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(float(value))
    ):
        raise _blocked(f"{path} must be a finite number")
    return float(value)


def _nonblank(value: Any, path: str, *, uppercase: bool = False) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _blocked(f"{path} must be a non-empty string")
    result = value.strip()
    return result.upper() if uppercase else result


def _iso_date(value: Any, path: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError) as exc:
        raise _blocked(f"{path} must be an ISO date") from exc


def _source_ids(value: Any, path: str, *, allow_empty: bool = False) -> list[str]:
    if not isinstance(value, list) or (not value and not allow_empty):
        requirement = "an array" if allow_empty else "a non-empty array"
        raise _blocked(f"{path} must be {requirement}")
    result: list[str] = []
    for index, source_id in enumerate(value):
        normalized = _nonblank(source_id, f"{path}[{index}]")
        if normalized in result:
            raise _blocked(f"{path} contains duplicate source ID {normalized}")
        result.append(normalized)
    return sorted(result)


def _normalize_evidence(
    value: Any,
    *,
    path: str,
    basis: str,
    unit: str,
    period: bool = False,
    balance: bool = False,
    forward: bool = False,
    market: bool = False,
    primary_required: bool = True,
) -> dict[str, Any]:
    row = _mapping(value, path)
    expected = {"value", "basis", "unit", "sourceIds", "primarySourceIds"}
    if period:
        expected |= {"periodStartDate", "periodEndDate"}
    if balance:
        expected.add("balanceSheetDate")
    if forward:
        expected |= {"horizonEndDate", "observedAt", "consensusSnapshotId"}
    if market:
        expected.add("observedAt")
    _exact_keys(row, expected, path)
    if row.get("basis") != basis:
        raise _blocked(f"{path}.basis must be {basis}")
    if row.get("unit") != unit:
        raise _blocked(f"{path}.unit must be {unit}")
    source_ids = _source_ids(row.get("sourceIds"), f"{path}.sourceIds")
    primary_ids = _source_ids(
        row.get("primarySourceIds"),
        f"{path}.primarySourceIds",
        allow_empty=not primary_required,
    )
    if not set(primary_ids) <= set(source_ids):
        raise _blocked(f"{path}.primarySourceIds must be a subset of sourceIds")
    normalized: dict[str, Any] = {
        "value": _finite(row.get("value"), f"{path}.value"),
        "basis": basis,
        "unit": unit,
        "sourceIds": source_ids,
        "primarySourceIds": primary_ids,
    }
    if period:
        start = _iso_date(row.get("periodStartDate"), f"{path}.periodStartDate")
        end = _iso_date(row.get("periodEndDate"), f"{path}.periodEndDate")
        duration = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
        if not LTM_MIN_DAYS <= duration <= LTM_MAX_DAYS:
            raise _blocked(f"{path} must cover approximately twelve months")
        normalized["periodStartDate"] = start
        normalized["periodEndDate"] = end
    if balance:
        normalized["balanceSheetDate"] = _iso_date(
            row.get("balanceSheetDate"), f"{path}.balanceSheetDate"
        )
    if forward:
        normalized["horizonEndDate"] = _iso_date(
            row.get("horizonEndDate"), f"{path}.horizonEndDate"
        )
        normalized["observedAt"] = _iso_date(
            row.get("observedAt"), f"{path}.observedAt"
        )
        normalized["consensusSnapshotId"] = _nonblank(
            row.get("consensusSnapshotId"), f"{path}.consensusSnapshotId"
        )
    if market:
        normalized["observedAt"] = _iso_date(
            row.get("observedAt"), f"{path}.observedAt"
        )
    return normalized


def _validate_reported_dates(
    anchors: Mapping[str, Mapping[str, Any]],
    as_of: str,
    *,
    prefix: str,
    names: tuple[str, ...] = (
        "ltmRevenue",
        "ltmGrossProfit",
        "ltmOperatingIncome",
        "ltmOperatingCashFlow",
        "ltmCashCapex",
    ),
) -> None:
    periods = {
        (anchors[name]["periodStartDate"], anchors[name]["periodEndDate"])
        for name in names
    }
    if len(periods) != 1:
        raise _blocked(f"{prefix} reported LTM anchors must cover the same period")
    _, period_end = next(iter(periods))
    staleness = (date.fromisoformat(as_of) - date.fromisoformat(period_end)).days
    if not 0 <= staleness <= MAX_REPORTED_STALENESS_DAYS:
        raise _blocked(f"{prefix} reported LTM period is post-as-of or stale")


def _validate_balance_dates(
    anchors: Mapping[str, Mapping[str, Any]],
    as_of: str,
    *,
    prefix: str,
    names: tuple[str, ...] = (
        "cashAndEquivalents",
        "totalDebt",
        "convertibleDebt",
        "leaseLiabilities",
        "preferredEquity",
        "nonControllingInterests",
    ),
) -> None:
    dates = {anchors[name]["balanceSheetDate"] for name in names}
    if len(dates) != 1:
        raise _blocked(f"{prefix} balance-sheet anchors must use one date")
    balance_date = next(iter(dates))
    staleness = (date.fromisoformat(as_of) - date.fromisoformat(balance_date)).days
    if not 0 <= staleness <= MAX_REPORTED_STALENESS_DAYS:
        raise _blocked(f"{prefix} balance sheet is post-as-of or stale")


def _validate_forward_dates(
    anchors: Mapping[str, Mapping[str, Any]],
    as_of: str,
    *,
    prefix: str,
    subject_horizon: str | None = None,
    names: tuple[str, ...] = (
        "forwardRevenue",
        "forwardGrossMargin",
        "forwardCumulativeOperatingCashFlow",
        "forwardCumulativeCashCapex",
    ),
) -> None:
    horizon_dates = {anchors[name]["horizonEndDate"] for name in names}
    observed_dates = {anchors[name]["observedAt"] for name in names}
    snapshots = {anchors[name]["consensusSnapshotId"] for name in names}
    if len(horizon_dates) != 1 or len(observed_dates) != 1 or len(snapshots) != 1:
        raise _blocked(
            f"{prefix} forward anchors must share horizon, observation date, and snapshot"
        )
    horizon = next(iter(horizon_dates))
    observed = next(iter(observed_dates))
    observed_staleness = (date.fromisoformat(as_of) - date.fromisoformat(observed)).days
    if not 0 <= observed_staleness <= MAX_FORWARD_STALENESS_DAYS:
        raise _blocked(f"{prefix} forward snapshot is post-as-of or stale")
    horizon_days = (date.fromisoformat(horizon) - date.fromisoformat(as_of)).days
    if not MIN_FORWARD_HORIZON_DAYS <= horizon_days <= MAX_FORWARD_HORIZON_DAYS:
        raise _blocked(f"{prefix} forward horizon must be 15-21 months after as-of")
    if subject_horizon is not None:
        difference = abs(
            (date.fromisoformat(horizon) - date.fromisoformat(subject_horizon)).days
        )
        if difference > MAX_PEER_HORIZON_DIFFERENCE_DAYS:
            raise _blocked(f"{prefix} forward horizon is not comparable to the issuer")


def _normalize_predecessor_attempts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise _blocked("targetInputs.predecessorPolicyAttempts must be an array")
    rows: dict[str, dict[str, Any]] = {}
    for index, raw in enumerate(value):
        path = f"targetInputs.predecessorPolicyAttempts[{index}]"
        row = _mapping(raw, path)
        _exact_keys(
            row,
            {"policyId", "methodVersion", "status", "reasonCodes", "sourceIds"},
            path,
        )
        policy_id = _nonblank(row.get("policyId"), f"{path}.policyId")
        if policy_id not in PREDECESSOR_SPECS or policy_id in rows:
            raise _blocked(f"{path}.policyId is unsupported or duplicated")
        spec = PREDECESSOR_SPECS[policy_id]
        if row.get("methodVersion") != spec["methodVersion"]:
            raise _blocked(f"{path}.methodVersion conflicts with the predecessor policy")
        if row.get("status") != "ineligible":
            raise _blocked(f"{path}.status must be ineligible")
        reason_codes = _source_ids(row.get("reasonCodes"), f"{path}.reasonCodes")
        if "requiredReasonCode" in spec and spec["requiredReasonCode"] not in reason_codes:
            raise _blocked(f"{path} lacks the required ineligibility reason")
        allowed_reasons = spec.get("allowedRequiredReasonCodes")
        if allowed_reasons and not set(reason_codes) & set(allowed_reasons):
            raise _blocked(f"{path} lacks an issuer-adjusted ineligibility reason")
        rows[policy_id] = {
            "policyId": policy_id,
            "methodVersion": spec["methodVersion"],
            "status": "ineligible",
            "reasonCodes": reason_codes,
            "sourceIds": _source_ids(row.get("sourceIds"), f"{path}.sourceIds"),
        }
    if set(rows) != set(PREDECESSOR_SPECS):
        raise _blocked("all ordinary and issuer-adjusted predecessor attempts must be ineligible")
    return [rows[policy_id] for policy_id in sorted(rows)]


def _normalize_share_count_basis(value: Any, as_of: str) -> dict[str, Any]:
    path = "targetInputs.shareCountBasis"
    row = _mapping(value, path)
    _exact_keys(
        row,
        {
            "schemaVersion",
            "shareCountDate",
            "unit",
            "ordinaryDilutionDisposition",
            "basicSharesOutstanding",
            "ordinaryDilutiveClaims",
            "coverage",
        },
        path,
    )
    if row.get("schemaVersion") != SHARE_COUNT_SCHEMA_VERSION:
        raise _blocked(f"{path}.schemaVersion must be {SHARE_COUNT_SCHEMA_VERSION}")
    if row.get("unit") != SHARE_COUNT_UNIT:
        raise _blocked(f"{path}.unit must be {SHARE_COUNT_UNIT}")
    share_count_date = _iso_date(row.get("shareCountDate"), f"{path}.shareCountDate")
    staleness = (
        date.fromisoformat(as_of) - date.fromisoformat(share_count_date)
    ).days
    if not 0 <= staleness <= MAX_SHARE_COUNT_STALENESS_DAYS:
        raise _blocked(f"{path}.shareCountDate is post-as-of or stale")

    basic_path = f"{path}.basicSharesOutstanding"
    basic_row = _mapping(row.get("basicSharesOutstanding"), basic_path)
    _exact_keys(
        basic_row,
        {"value", "basis", "sourceIds", "primarySourceIds"},
        basic_path,
    )
    if basic_row.get("basis") != BASIC_SHARE_BASIS:
        raise _blocked(f"{basic_path}.basis must be {BASIC_SHARE_BASIS}")
    basic_value = _finite(basic_row.get("value"), f"{basic_path}.value")
    if basic_value <= 0:
        raise _blocked(f"{basic_path}.value must be positive")
    basic_source_ids = _source_ids(
        basic_row.get("sourceIds"), f"{basic_path}.sourceIds"
    )
    basic_primary_ids = _source_ids(
        basic_row.get("primarySourceIds"), f"{basic_path}.primarySourceIds"
    )
    if not set(basic_primary_ids) <= set(basic_source_ids):
        raise _blocked(f"{basic_path}.primarySourceIds must be a subset of sourceIds")
    basic = {
        "value": basic_value,
        "basis": BASIC_SHARE_BASIS,
        "sourceIds": basic_source_ids,
        "primarySourceIds": basic_primary_ids,
    }

    raw_claims = row.get("ordinaryDilutiveClaims")
    if not isinstance(raw_claims, list):
        raise _blocked(f"{path}.ordinaryDilutiveClaims must be an array")
    claims: list[dict[str, Any]] = []
    claim_ids: set[str] = set()
    for index, raw_claim in enumerate(raw_claims):
        claim_path = f"{path}.ordinaryDilutiveClaims[{index}]"
        claim = _mapping(raw_claim, claim_path)
        _exact_keys(
            claim,
            {
                "claimId",
                "claimType",
                "incrementalShares",
                "basis",
                "sourceIds",
                "primarySourceIds",
            },
            claim_path,
        )
        claim_id = _nonblank(claim.get("claimId"), f"{claim_path}.claimId")
        if claim_id in claim_ids:
            raise _blocked(f"{claim_path}.claimId duplicates {claim_id}")
        claim_type = _nonblank(claim.get("claimType"), f"{claim_path}.claimType")
        if claim_type not in ORDINARY_CLAIM_TYPES:
            raise _blocked(f"{claim_path}.claimType is unsupported")
        if claim.get("basis") != ORDINARY_CLAIM_BASIS:
            raise _blocked(f"{claim_path}.basis must be {ORDINARY_CLAIM_BASIS}")
        incremental_shares = _finite(
            claim.get("incrementalShares"), f"{claim_path}.incrementalShares"
        )
        if incremental_shares <= 0:
            raise _blocked(f"{claim_path}.incrementalShares must be positive")
        source_ids = _source_ids(
            claim.get("sourceIds"), f"{claim_path}.sourceIds"
        )
        primary_ids = _source_ids(
            claim.get("primarySourceIds"), f"{claim_path}.primarySourceIds"
        )
        if not set(primary_ids) <= set(source_ids):
            raise _blocked(
                f"{claim_path}.primarySourceIds must be a subset of sourceIds"
            )
        claim_ids.add(claim_id)
        claims.append(
            {
                "claimId": claim_id,
                "claimType": claim_type,
                "incrementalShares": incremental_shares,
                "basis": ORDINARY_CLAIM_BASIS,
                "sourceIds": source_ids,
                "primarySourceIds": primary_ids,
            }
        )
    claims.sort(key=lambda claim: claim["claimId"])

    disposition = _nonblank(
        row.get("ordinaryDilutionDisposition"),
        f"{path}.ordinaryDilutionDisposition",
    )
    if disposition not in ORDINARY_DILUTION_DISPOSITIONS:
        raise _blocked(f"{path}.ordinaryDilutionDisposition is unsupported")
    if disposition == "complete_with_claims" and not claims:
        raise _blocked(
            f"{path}.ordinaryDilutionDisposition requires ordinaryDilutiveClaims"
        )
    if disposition == "complete_no_claims" and claims:
        raise _blocked(
            f"{path}.ordinaryDilutionDisposition conflicts with ordinaryDilutiveClaims"
        )

    coverage_path = f"{path}.coverage"
    coverage_row = _mapping(row.get("coverage"), coverage_path)
    _exact_keys(
        coverage_row,
        {"status", "basis", "sourceIds", "primarySourceIds"},
        coverage_path,
    )
    if coverage_row.get("status") != "complete":
        raise _blocked(f"{coverage_path}.status must be complete")
    if coverage_row.get("basis") != CLAIM_UNIVERSE_BASIS:
        raise _blocked(f"{coverage_path}.basis must be {CLAIM_UNIVERSE_BASIS}")
    coverage_source_ids = _source_ids(
        coverage_row.get("sourceIds"), f"{coverage_path}.sourceIds"
    )
    coverage_primary_ids = _source_ids(
        coverage_row.get("primarySourceIds"),
        f"{coverage_path}.primarySourceIds",
    )
    if not set(coverage_primary_ids) <= set(coverage_source_ids):
        raise _blocked(
            f"{coverage_path}.primarySourceIds must be a subset of sourceIds"
        )
    return {
        "schemaVersion": SHARE_COUNT_SCHEMA_VERSION,
        "shareCountDate": share_count_date,
        "unit": SHARE_COUNT_UNIT,
        "ordinaryDilutionDisposition": disposition,
        "basicSharesOutstanding": basic,
        "ordinaryDilutiveClaims": claims,
        "coverage": {
            "status": "complete",
            "basis": CLAIM_UNIVERSE_BASIS,
            "sourceIds": coverage_source_ids,
            "primarySourceIds": coverage_primary_ids,
        },
    }


def _normalize_contingent_dilution(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise _blocked("targetInputs.contingentDilutionEffects must be an array")
    rows: list[dict[str, Any]] = []
    effect_ids: set[str] = set()
    economic_ids: set[str] = set()
    claim_ids: set[str] = set()
    for index, raw in enumerate(value):
        path = f"targetInputs.contingentDilutionEffects[{index}]"
        row = _mapping(raw, path)
        _exact_keys(
            row,
            {
                "effectId",
                "claimId",
                "linkedEconomicEffectId",
                "scenarioIds",
                "incrementalShares",
                "milestoneDescription",
                "sourceIds",
                "primarySourceIds",
            },
            path,
        )
        effect_id = _nonblank(row.get("effectId"), f"{path}.effectId")
        claim_id = _nonblank(row.get("claimId"), f"{path}.claimId")
        economic_id = _nonblank(
            row.get("linkedEconomicEffectId"), f"{path}.linkedEconomicEffectId"
        )
        if effect_id in effect_ids or economic_id in economic_ids:
            raise _blocked(f"{path} duplicates an effect or linked economic effect")
        if claim_id in claim_ids:
            raise _blocked(f"{path}.claimId duplicates {claim_id}")
        scenario_ids = row.get("scenarioIds")
        if not isinstance(scenario_ids, list) or not scenario_ids:
            raise _blocked(f"{path}.scenarioIds must be a non-empty array")
        if any(item not in SCENARIO_IDS for item in scenario_ids):
            raise _blocked(f"{path}.scenarioIds contains an unsupported scenario")
        if len(set(scenario_ids)) != len(scenario_ids):
            raise _blocked(f"{path}.scenarioIds contains duplicates")
        shares = _finite(row.get("incrementalShares"), f"{path}.incrementalShares")
        if shares <= 0:
            raise _blocked(f"{path}.incrementalShares must be positive")
        source_ids = _source_ids(row.get("sourceIds"), f"{path}.sourceIds")
        primary_ids = _source_ids(
            row.get("primarySourceIds"), f"{path}.primarySourceIds"
        )
        if not set(primary_ids) <= set(source_ids):
            raise _blocked(f"{path}.primarySourceIds must be a subset of sourceIds")
        effect_ids.add(effect_id)
        economic_ids.add(economic_id)
        claim_ids.add(claim_id)
        rows.append(
            {
                "effectId": effect_id,
                "claimId": claim_id,
                "linkedEconomicEffectId": economic_id,
                "scenarioIds": [item for item in SCENARIO_IDS if item in scenario_ids],
                "incrementalShares": shares,
                "milestoneDescription": _nonblank(
                    row.get("milestoneDescription"), f"{path}.milestoneDescription"
                ),
                "sourceIds": source_ids,
                "primarySourceIds": primary_ids,
            }
        )
    return sorted(rows, key=lambda row: row["effectId"])


def _validate_claim_ledger_separation(
    share_count_basis: Mapping[str, Any],
    contingent_effects: list[dict[str, Any]],
) -> None:
    ordinary_claim_ids = {
        claim["claimId"] for claim in share_count_basis["ordinaryDilutiveClaims"]
    }
    contingent_claim_ids = {effect["claimId"] for effect in contingent_effects}
    overlap = sorted(ordinary_claim_ids & contingent_claim_ids)
    if overlap:
        raise _blocked(
            "ordinary and contingent dilution ledgers reuse claim IDs " f"{overlap}"
        )


def _subject_anchor_specs() -> dict[str, dict[str, Any]]:
    return {
        "ltmRevenue": {"basis": "latest_twelve_months_reported", "unit": "usd_millions", "period": True},
        "ltmGrossProfit": {"basis": "latest_twelve_months_reported", "unit": "usd_millions", "period": True},
        "ltmOperatingIncome": {"basis": "latest_twelve_months_reported", "unit": "usd_millions", "period": True},
        "ltmOperatingCashFlow": {"basis": "latest_twelve_months_reported", "unit": "usd_millions", "period": True},
        "ltmCashCapex": {"basis": "latest_twelve_months_reported_cash_capex", "unit": "usd_millions", "period": True},
        "cashAndEquivalents": {"basis": "latest_reported", "unit": "usd_millions", "balance": True},
        "totalDebt": {"basis": "latest_reported", "unit": "usd_millions", "balance": True},
        "convertibleDebt": {"basis": "latest_reported_convertible_debt", "unit": "usd_millions", "balance": True},
        "leaseLiabilities": {"basis": "latest_reported", "unit": "usd_millions", "balance": True},
        "preferredEquity": {"basis": "latest_reported", "unit": "usd_millions", "balance": True},
        "nonControllingInterests": {"basis": "latest_reported", "unit": "usd_millions", "balance": True},
        "forwardRevenue": {"basis": "consensus_median", "unit": "usd_millions", "forward": True, "primary_required": False},
        "forwardGrossMargin": {"basis": "consensus_median", "unit": "ratio", "forward": True, "primary_required": False},
        "forwardCumulativeOperatingCashFlow": {"basis": "consensus_median_cumulative", "unit": "usd_millions", "forward": True, "primary_required": False},
        "forwardCumulativeCashCapex": {"basis": "consensus_median_cumulative", "unit": "usd_millions", "forward": True, "primary_required": False},
    }


def _normalize_subject_anchors(value: Any, as_of: str) -> dict[str, dict[str, Any]]:
    raw = _mapping(value, "targetInputs.anchors")
    specs = _subject_anchor_specs()
    _exact_keys(raw, set(specs), "targetInputs.anchors")
    anchors = {
        name: _normalize_evidence(
            raw[name], path=f"targetInputs.anchors.{name}", **spec
        )
        for name, spec in specs.items()
    }
    _validate_reported_dates(anchors, as_of, prefix="issuer")
    _validate_balance_dates(anchors, as_of, prefix="issuer")
    _validate_forward_dates(anchors, as_of, prefix="issuer")
    if anchors["ltmRevenue"]["value"] <= 0:
        raise _blocked("issuer LTM revenue must be positive")
    if not 0 < anchors["ltmGrossProfit"]["value"] <= anchors["ltmRevenue"]["value"]:
        raise _blocked("issuer LTM gross profit must be positive and no greater than revenue")
    if anchors["ltmOperatingIncome"]["value"] > 0:
        raise _blocked("issuer must have non-positive reported LTM operating income")
    if anchors["ltmCashCapex"]["value"] <= 0:
        raise _blocked("issuer LTM cash capex must be positive")
    if anchors["ltmCashCapex"]["value"] / anchors["ltmRevenue"]["value"] < MIN_CAPITAL_INTENSITY:
        raise _blocked("issuer does not meet the 20% LTM cash-capex intensity gate")
    for name in (
        "cashAndEquivalents",
        "totalDebt",
        "convertibleDebt",
        "leaseLiabilities",
        "preferredEquity",
        "nonControllingInterests",
    ):
        if anchors[name]["value"] < 0:
            raise _blocked(f"issuer {name} cannot be negative")
    if anchors["convertibleDebt"]["value"] > anchors["totalDebt"]["value"]:
        raise _blocked("issuer convertible debt cannot exceed total debt")
    if (
        anchors["convertibleDebt"]["value"] > 0
        or anchors["preferredEquity"]["value"] > 0
    ):
        raise _blocked(
            "unsupported_convertible_claim_interaction: convertible debt or preferred "
            "equity requires a controlled conversion policy"
        )
    forward_revenue = anchors["forwardRevenue"]["value"]
    if forward_revenue <= 0:
        raise _blocked("issuer forward revenue must be positive")
    if not 0.50 <= forward_revenue / anchors["ltmRevenue"]["value"] <= 5.00:
        raise _blocked("issuer forward revenue is not comparable to LTM revenue")
    gross_margin = anchors["forwardGrossMargin"]["value"]
    if not 0.05 <= gross_margin <= 0.80:
        raise _blocked("issuer forward gross margin must be between 5% and 80%")
    if anchors["forwardCumulativeCashCapex"]["value"] <= 0:
        raise _blocked("issuer forward cumulative cash capex must be positive")
    return anchors


def _peer_anchor_specs() -> dict[str, dict[str, Any]]:
    return {
        "currentPrice": {"basis": "frozen_market_close", "unit": "peer_currency_per_listed_security", "market": True},
        "basicSharesOutstanding": {"basis": "latest_reported_basic_shares_outstanding", "unit": "listed_security_equivalent_millions", "balance": True},
        "cashAndEquivalents": {"basis": "latest_reported", "unit": "peer_currency_millions", "balance": True},
        "totalDebt": {"basis": "latest_reported", "unit": "peer_currency_millions", "balance": True},
        "leaseLiabilities": {"basis": "latest_reported", "unit": "peer_currency_millions", "balance": True},
        "preferredEquity": {"basis": "latest_reported", "unit": "peer_currency_millions", "balance": True},
        "nonControllingInterests": {"basis": "latest_reported", "unit": "peer_currency_millions", "balance": True},
        "ltmRevenue": {"basis": "latest_twelve_months_reported", "unit": "peer_currency_millions", "period": True},
        "ltmCashCapex": {"basis": "latest_twelve_months_reported_cash_capex", "unit": "peer_currency_millions", "period": True},
        "forwardRevenue": {"basis": "consensus_median", "unit": "peer_currency_millions", "forward": True, "primary_required": False},
        "forwardGrossMargin": {"basis": "consensus_median", "unit": "ratio", "forward": True, "primary_required": False},
    }


def _normalize_peer_observation(
    value: Any,
    *,
    index: int,
    as_of: str,
    issuer_ticker: str,
    issuer_ultimate_parent_id: str,
    archetype: str,
    subject_horizon: str,
) -> dict[str, Any]:
    path = f"targetInputs.peerSet.observations[{index}]"
    row = _mapping(value, path)
    specs = _peer_anchor_specs()
    identity_fields = {
        "peerId",
        "ultimateParentId",
        "ticker",
        "currency",
        "purePlay",
        "archetypeCode",
        "sourceIds",
    }
    _exact_keys(row, identity_fields | set(specs), path)
    peer_id = _nonblank(row.get("peerId"), f"{path}.peerId")
    ticker = _nonblank(row.get("ticker"), f"{path}.ticker", uppercase=True)
    if ticker == issuer_ticker:
        raise _blocked(f"{path} cannot contain the issuer")
    ultimate_parent_id = _nonblank(
        row.get("ultimateParentId"), f"{path}.ultimateParentId", uppercase=True
    )
    if ultimate_parent_id == issuer_ultimate_parent_id:
        raise _blocked(
            f"{path} cannot contain the issuer's ultimate parent or another listing of it"
        )
    currency = _nonblank(row.get("currency"), f"{path}.currency", uppercase=True)
    if len(currency) != 3 or not currency.isalpha():
        raise _blocked(f"{path}.currency must be a three-letter ISO currency")
    if row.get("purePlay") is not True:
        raise _blocked(f"{path}.purePlay must be true")
    if row.get("archetypeCode") != archetype:
        raise _blocked(f"{path}.archetypeCode conflicts with the predeclared selection")
    anchors = {
        name: _normalize_evidence(row[name], path=f"{path}.{name}", **spec)
        for name, spec in specs.items()
    }
    _validate_reported_dates(
        anchors,
        as_of,
        prefix=f"peer {peer_id}",
        names=("ltmRevenue", "ltmCashCapex"),
    )
    _validate_balance_dates(
        anchors,
        as_of,
        prefix=f"peer {peer_id}",
        names=(
            "cashAndEquivalents",
            "totalDebt",
            "leaseLiabilities",
            "preferredEquity",
            "nonControllingInterests",
            "basicSharesOutstanding",
        ),
    )
    _validate_forward_dates(
        anchors,
        as_of,
        prefix=f"peer {peer_id}",
        subject_horizon=subject_horizon,
        names=("forwardRevenue", "forwardGrossMargin"),
    )
    market_staleness = (
        date.fromisoformat(as_of) - date.fromisoformat(anchors["currentPrice"]["observedAt"])
    ).days
    if not 0 <= market_staleness <= 7:
        raise _blocked(f"peer {peer_id} market close is post-as-of or stale")
    if anchors["currentPrice"]["value"] <= 0 or anchors["basicSharesOutstanding"]["value"] <= 0:
        raise _blocked(f"peer {peer_id} price and shares must be positive")
    if anchors["ltmRevenue"]["value"] <= 0 or anchors["ltmCashCapex"]["value"] <= 0:
        raise _blocked(f"peer {peer_id} LTM revenue and cash capex must be positive")
    if anchors["ltmCashCapex"]["value"] / anchors["ltmRevenue"]["value"] < MIN_CAPITAL_INTENSITY:
        raise _blocked(f"peer {peer_id} does not meet the 20% cash-capex intensity gate")
    for name in (
        "cashAndEquivalents",
        "totalDebt",
        "leaseLiabilities",
        "preferredEquity",
        "nonControllingInterests",
    ):
        if anchors[name]["value"] < 0:
            raise _blocked(f"peer {peer_id} {name} cannot be negative")
    forward_revenue = anchors["forwardRevenue"]["value"]
    if forward_revenue <= 0 or not 0.50 <= forward_revenue / anchors["ltmRevenue"]["value"] <= 5.00:
        raise _blocked(f"peer {peer_id} forward revenue is invalid")
    if not 0.05 <= anchors["forwardGrossMargin"]["value"] <= 0.80:
        raise _blocked(f"peer {peer_id} forward gross margin is invalid")
    return {
        "peerId": peer_id,
        "ultimateParentId": ultimate_parent_id,
        "ticker": ticker,
        "currency": currency,
        "purePlay": True,
        "archetypeCode": archetype,
        **anchors,
        "sourceIds": _source_ids(row.get("sourceIds"), f"{path}.sourceIds"),
    }


def _normalize_peer_set(
    value: Any,
    *,
    as_of: str,
    issuer_ticker: str,
    issuer_ultimate_parent_id: str,
    subject_horizon: str,
) -> dict[str, Any]:
    path = "targetInputs.peerSet"
    row = _mapping(value, path)
    _exact_keys(
        row,
        {"schemaVersion", "selection", "selectionSha256", "observationsFrozenAt", "observations"},
        path,
    )
    if row.get("schemaVersion") != PEER_SET_SCHEMA_VERSION:
        raise _blocked(f"{path}.schemaVersion must be {PEER_SET_SCHEMA_VERSION}")
    selection = _mapping(row.get("selection"), f"{path}.selection")
    _exact_keys(
        selection,
        {"peerSetId", "archetypeCode", "selectionRuleVersion", "frozenAt", "selectedPeerIds", "sourceIds"},
        f"{path}.selection",
    )
    if selection.get("selectionRuleVersion") != SELECTION_RULE_VERSION:
        raise _blocked(f"{path}.selection.selectionRuleVersion is unsupported")
    selected_ids = selection.get("selectedPeerIds")
    if not isinstance(selected_ids, list) or not MIN_PEERS <= len(selected_ids) <= MAX_PEERS:
        raise _blocked(f"{path} must predeclare {MIN_PEERS}-{MAX_PEERS} peers")
    normalized_ids = sorted(
        _nonblank(peer_id, f"{path}.selection.selectedPeerIds[{index}]")
        for index, peer_id in enumerate(selected_ids)
    )
    if len(set(normalized_ids)) != len(normalized_ids):
        raise _blocked(f"{path}.selection.selectedPeerIds contains duplicates")
    normalized_selection = {
        "peerSetId": _nonblank(selection.get("peerSetId"), f"{path}.selection.peerSetId"),
        "archetypeCode": _nonblank(
            selection.get("archetypeCode"), f"{path}.selection.archetypeCode"
        ),
        "selectionRuleVersion": SELECTION_RULE_VERSION,
        "frozenAt": _iso_date(selection.get("frozenAt"), f"{path}.selection.frozenAt"),
        "selectedPeerIds": normalized_ids,
        "sourceIds": _source_ids(selection.get("sourceIds"), f"{path}.selection.sourceIds"),
    }
    expected_selection_hash = canonical_sha256(normalized_selection)
    if row.get("selectionSha256") != expected_selection_hash:
        raise _blocked(f"{path}.selectionSha256 does not match the frozen selection")
    frozen = normalized_selection["frozenAt"]
    observations_frozen = _iso_date(
        row.get("observationsFrozenAt"), f"{path}.observationsFrozenAt"
    )
    if not frozen < observations_frozen <= as_of:
        raise _blocked(f"{path} selection and observation freeze dates are invalid")
    raw_observations = row.get("observations")
    if not isinstance(raw_observations, list):
        raise _blocked(f"{path}.observations must be an array")
    observations = [
        _normalize_peer_observation(
            raw_observation,
            index=index,
            as_of=as_of,
            issuer_ticker=issuer_ticker,
            issuer_ultimate_parent_id=issuer_ultimate_parent_id,
            archetype=normalized_selection["archetypeCode"],
            subject_horizon=subject_horizon,
        )
        for index, raw_observation in enumerate(raw_observations)
    ]
    observations.sort(key=lambda item: item["peerId"])
    observed_ids = [item["peerId"] for item in observations]
    if observed_ids != normalized_ids:
        raise _blocked(f"{path}.observations must exactly match the predeclared peers")
    tickers = [item["ticker"] for item in observations]
    parents = [item["ultimateParentId"] for item in observations]
    if len(set(tickers)) != len(tickers) or len(set(parents)) != len(parents):
        raise _blocked(f"{path} cannot duplicate tickers or ultimate parents")
    for observation in observations:
        for anchor_name in ("currentPrice", "forwardRevenue", "forwardGrossMargin"):
            observed_at = observation[anchor_name]["observedAt"]
            if not frozen < observed_at <= observations_frozen:
                raise _blocked(
                    f"{path} {observation['peerId']} {anchor_name} must be observed after selection and by observationsFrozenAt"
                )
    return {
        "schemaVersion": PEER_SET_SCHEMA_VERSION,
        "selection": normalized_selection,
        "selectionSha256": expected_selection_hash,
        "observationsFrozenAt": observations_frozen,
        "observations": observations,
    }


def _evidence_records(target_inputs: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    records: list[Mapping[str, Any]] = []
    records.append(target_inputs["issuerIdentity"])
    records.extend(target_inputs["anchors"].values())
    records.extend(target_inputs["predecessorPolicyAttempts"])
    share_count_basis = target_inputs["shareCountBasis"]
    records.append(share_count_basis["basicSharesOutstanding"])
    records.extend(share_count_basis["ordinaryDilutiveClaims"])
    records.append(share_count_basis["coverage"])
    records.extend(target_inputs["contingentDilutionEffects"])
    peer_set = target_inputs["peerSet"]
    records.append(peer_set["selection"])
    for observation in peer_set["observations"]:
        records.append(observation)
        for name in _peer_anchor_specs():
            records.append(observation[name])
    return records


def _validate_source_ledger(
    target_inputs: Mapping[str, Any],
    sources: list[dict[str, Any]] | None,
    *,
    extra_records: list[Mapping[str, Any]] | None = None,
) -> None:
    if sources is None:
        return
    source_by_id: dict[str, Mapping[str, Any]] = {}
    for index, raw in enumerate(sources):
        if not isinstance(raw, Mapping):
            raise _blocked(f"sources[{index}] must be an object")
        source_id = _nonblank(raw.get("id"), f"sources[{index}].id")
        if source_id in source_by_id:
            raise _blocked(f"sources contains duplicate ID {source_id}")
        source_by_id[source_id] = raw
    as_of = date.fromisoformat(target_inputs["asOfDate"])
    records = _evidence_records(target_inputs) + list(extra_records or [])
    for record in records:
        for source_id in record.get("sourceIds", []):
            source = source_by_id.get(source_id)
            if source is None:
                raise _blocked(f"unresolved source {source_id}")
            raw_date = source.get("publishedAt", source.get("date"))
            try:
                published = date.fromisoformat(str(raw_date)[:10])
            except (TypeError, ValueError) as exc:
                raise _blocked(f"source {source_id} has no valid published date") from exc
            if published > as_of:
                raise _blocked(f"source {source_id} is post-as-of")
        for source_id in record.get("primarySourceIds", []):
            source = source_by_id.get(source_id)
            if source is None:
                raise _blocked(f"unresolved primary source {source_id}")
            if source.get("primary") is not True and source.get("authority") not in PRIMARY_AUTHORITIES:
                raise _blocked(f"source {source_id} is not primary")
    share_count_date = date.fromisoformat(
        target_inputs["shareCountBasis"]["shareCountDate"]
    )
    share_count_records = [
        target_inputs["shareCountBasis"]["basicSharesOutstanding"],
        *target_inputs["shareCountBasis"]["ordinaryDilutiveClaims"],
        target_inputs["shareCountBasis"]["coverage"],
    ]
    for record in share_count_records:
        for source_id in record["sourceIds"]:
            source = source_by_id[source_id]
            raw_date = source.get("publishedAt", source.get("date"))
            published = date.fromisoformat(str(raw_date)[:10])
            if published < share_count_date:
                raise _blocked(
                    f"share-count source {source_id} predates shareCountDate"
                )
    selection = target_inputs["peerSet"]["selection"]
    selection_frozen = date.fromisoformat(selection["frozenAt"])
    for source_id in selection["sourceIds"]:
        source = source_by_id[source_id]
        raw_date = source.get("publishedAt", source.get("date"))
        published = date.fromisoformat(str(raw_date)[:10])
        if published > selection_frozen:
            raise _blocked(
                f"peer-selection source {source_id} was published after selection.frozenAt"
            )
    observations_frozen = date.fromisoformat(
        target_inputs["peerSet"]["observationsFrozenAt"]
    )
    for observation in target_inputs["peerSet"]["observations"]:
        for anchor_name in ("currentPrice", "forwardRevenue", "forwardGrossMargin"):
            for source_id in observation[anchor_name]["sourceIds"]:
                source = source_by_id[source_id]
                raw_date = source.get("publishedAt", source.get("date"))
                published = date.fromisoformat(str(raw_date)[:10])
                if not selection_frozen < published <= observations_frozen:
                    raise _blocked(
                        f"peer {observation['peerId']} {anchor_name} source {source_id} must postdate selection and not exceed observationsFrozenAt"
                    )


def _normalize_target_inputs(
    value: Any, *, sources: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    row = _mapping(value, "targetInputs")
    _exact_keys(
        row,
        {
            "ticker",
            "instrumentId",
            "issuerIdentity",
            "asOfDate",
            "horizonMonths",
            "valuationCurrency",
            "predecessorPolicyAttempts",
            "anchors",
            "shareCountBasis",
            "peerSet",
            "contingentDilutionEffects",
        },
        "targetInputs",
    )
    ticker = _nonblank(row.get("ticker"), "targetInputs.ticker", uppercase=True)
    if len(ticker) > 12:
        raise _blocked("targetInputs.ticker is invalid")
    instrument_id = _nonblank(row.get("instrumentId"), "targetInputs.instrumentId")
    raw_issuer_identity = _mapping(
        row.get("issuerIdentity"), "targetInputs.issuerIdentity"
    )
    _exact_keys(
        raw_issuer_identity,
        {"ultimateParentId", "sourceIds", "primarySourceIds"},
        "targetInputs.issuerIdentity",
    )
    issuer_identity_source_ids = _source_ids(
        raw_issuer_identity.get("sourceIds"),
        "targetInputs.issuerIdentity.sourceIds",
    )
    issuer_identity_primary_ids = _source_ids(
        raw_issuer_identity.get("primarySourceIds"),
        "targetInputs.issuerIdentity.primarySourceIds",
    )
    if not set(issuer_identity_primary_ids) <= set(issuer_identity_source_ids):
        raise _blocked(
            "targetInputs.issuerIdentity.primarySourceIds must be a subset of sourceIds"
        )
    issuer_identity = {
        "ultimateParentId": _nonblank(
            raw_issuer_identity.get("ultimateParentId"),
            "targetInputs.issuerIdentity.ultimateParentId",
            uppercase=True,
        ),
        "sourceIds": issuer_identity_source_ids,
        "primarySourceIds": issuer_identity_primary_ids,
    }
    as_of = _iso_date(row.get("asOfDate"), "targetInputs.asOfDate")
    if row.get("horizonMonths") != HORIZON_MONTHS:
        raise _blocked(f"targetInputs.horizonMonths must be {HORIZON_MONTHS}")
    if row.get("valuationCurrency") != "USD":
        raise _blocked("targetInputs.valuationCurrency must be USD")
    anchors = _normalize_subject_anchors(row.get("anchors"), as_of)
    share_count_basis = _normalize_share_count_basis(
        row.get("shareCountBasis"), as_of
    )
    contingent_dilution_effects = _normalize_contingent_dilution(
        row.get("contingentDilutionEffects")
    )
    _validate_claim_ledger_separation(
        share_count_basis, contingent_dilution_effects
    )
    normalized = {
        "ticker": ticker,
        "instrumentId": instrument_id,
        "issuerIdentity": issuer_identity,
        "asOfDate": as_of,
        "horizonMonths": HORIZON_MONTHS,
        "valuationCurrency": "USD",
        "predecessorPolicyAttempts": _normalize_predecessor_attempts(
            row.get("predecessorPolicyAttempts")
        ),
        "anchors": anchors,
        "shareCountBasis": share_count_basis,
        "peerSet": _normalize_peer_set(
            row.get("peerSet"),
            as_of=as_of,
            issuer_ticker=ticker,
            issuer_ultimate_parent_id=issuer_identity["ultimateParentId"],
            subject_horizon=anchors["forwardRevenue"]["horizonEndDate"],
        ),
        "contingentDilutionEffects": contingent_dilution_effects,
    }
    _validate_source_ledger(normalized, sources)
    return normalized


def _nearest_rank(values: list[float], quantile: float) -> float:
    if not values:
        raise _blocked("peer yield distribution is empty")
    ordered = sorted(values)
    index = max(0, math.ceil(quantile * len(ordered)) - 1)
    return ordered[index]


def _peer_distribution(peer_set: Mapping[str, Any]) -> dict[str, Any]:
    observations: list[dict[str, Any]] = []
    for peer in peer_set["observations"]:
        equity_value = (
            peer["currentPrice"]["value"]
            * peer["basicSharesOutstanding"]["value"]
        )
        debt_like_claims = sum(
            peer[name]["value"]
            for name in (
                "totalDebt",
                "leaseLiabilities",
                "preferredEquity",
                "nonControllingInterests",
            )
        )
        enterprise_value = equity_value + debt_like_claims - peer["cashAndEquivalents"]["value"]
        forward_revenue = peer["forwardRevenue"]["value"]
        forward_margin = peer["forwardGrossMargin"]["value"]
        forward_gross_profit = forward_revenue * forward_margin
        if enterprise_value <= 0 or forward_gross_profit <= 0:
            raise _blocked(f"peer {peer['peerId']} has non-positive EV or forward gross profit")
        forward_gp_yield = forward_gross_profit / enterprise_value
        if not 0.01 <= forward_gp_yield <= 2.00:
            raise _blocked(f"peer {peer['peerId']} forward gross-profit yield is implausible")
        observations.append(
            {
                "peerId": peer["peerId"],
                "ticker": peer["ticker"],
                "ultimateParentId": peer["ultimateParentId"],
                "equityValueLocalCurrencyMillions": equity_value,
                "enterpriseValueLocalCurrencyMillions": enterprise_value,
                "forwardRevenueLocalCurrencyMillions": forward_revenue,
                "forwardGrossMargin": forward_margin,
                "forwardGrossProfitLocalCurrencyMillions": forward_gross_profit,
                "forwardGrossProfitYield": forward_gp_yield,
            }
        )
    yields = [row["forwardGrossProfitYield"] for row in observations]
    q25 = _nearest_rank(yields, 0.25)
    q50 = _nearest_rank(yields, 0.50)
    q75 = _nearest_rank(yields, 0.75)
    if q25 <= 0 or q75 / q25 > MAX_YIELD_DISPERSION:
        raise _blocked("peer gross-profit-yield distribution is too dispersed")
    return {
        "quantileMethod": QUANTILE_METHOD,
        "peerCount": len(observations),
        "observations": observations,
        "q25": q25,
        "q50": q50,
        "q75": q75,
        "scenarioYield": {"bear": q75, "base": q50, "bull": q25},
    }


def _funding_bridge(anchors: Mapping[str, Mapping[str, Any]]) -> dict[str, float]:
    total_debt = anchors["totalDebt"]["value"]
    convertible_debt = anchors["convertibleDebt"]["value"]
    lease = anchors["leaseLiabilities"]["value"]
    preferred = anchors["preferredEquity"]["value"]
    non_controlling = anchors["nonControllingInterests"]["value"]
    claims = total_debt + lease + preferred + non_controlling
    ltm_ocf = anchors["ltmOperatingCashFlow"]["value"]
    annualized_ocf = ltm_ocf * 1.5
    forward_ocf = anchors["forwardCumulativeOperatingCashFlow"]["value"]
    selected_ocf = min(0.0, annualized_ocf, forward_ocf)
    ltm_capex = anchors["ltmCashCapex"]["value"]
    annualized_capex = ltm_capex * 1.5
    forward_capex = anchors["forwardCumulativeCashCapex"]["value"]
    selected_capex = max(annualized_capex, forward_capex)
    cash = anchors["cashAndEquivalents"]["value"]
    adjustment = cash - claims + selected_ocf - selected_capex
    return {
        "cashAndEquivalentsUsdMillions": cash,
        "totalDebtUsdMillions": total_debt,
        "convertibleDebtIncludedInTotalDebtUsdMillions": convertible_debt,
        "leaseLiabilitiesUsdMillions": lease,
        "preferredEquityUsdMillions": preferred,
        "nonControllingInterestsUsdMillions": non_controlling,
        "debtLikeClaimsUsdMillions": claims,
        "ltmOperatingCashFlowUsdMillions": ltm_ocf,
        "annualizedLtmOperatingCashFlowUsdMillions": annualized_ocf,
        "forwardCumulativeOperatingCashFlowUsdMillions": forward_ocf,
        "selectedOperatingCashFlowUsdMillions": selected_ocf,
        "ltmCashCapexUsdMillions": ltm_capex,
        "annualizedLtmCashCapexUsdMillions": annualized_capex,
        "forwardCumulativeCashCapexUsdMillions": forward_capex,
        "selectedCashCapexUsdMillions": selected_capex,
        "netFundingAdjustmentUsdMillions": adjustment,
    }


def _build_target_block_from_normalized(target_inputs: Mapping[str, Any]) -> dict[str, Any]:
    anchors = target_inputs["anchors"]
    distribution = _peer_distribution(target_inputs["peerSet"])
    funding = _funding_bridge(anchors)
    ltm_revenue = anchors["ltmRevenue"]["value"]
    forward_revenue = anchors["forwardRevenue"]["value"]
    forward_margin = anchors["forwardGrossMargin"]["value"]
    share_count_basis = target_inputs["shareCountBasis"]
    basic_shares = share_count_basis["basicSharesOutstanding"]["value"]
    ordinary_dilutive_shares = sum(
        claim["incrementalShares"]
        for claim in share_count_basis["ordinaryDilutiveClaims"]
    )
    base_diluted_shares = basic_shares + ordinary_dilutive_shares
    if base_diluted_shares <= 0:
        raise _blocked("base diluted shares must be positive")
    scenarios: list[dict[str, Any]] = []
    for scenario_id in SCENARIO_IDS:
        settings = SENSITIVITIES[scenario_id]
        revenue = forward_revenue * settings["revenueMultiplier"]
        gross_margin = forward_margin + settings["grossMarginDelta"]
        if not 0.01 <= gross_margin <= 0.85:
            raise _blocked(f"{scenario_id} gross margin falls outside 1%-85%")
        gross_profit = revenue * gross_margin
        peer_yield = distribution[settings["peerYieldQuantile"]]
        enterprise_value = gross_profit / peer_yield
        equity_value = enterprise_value + funding["netFundingAdjustmentUsdMillions"]
        if equity_value <= 0:
            raise _blocked(
                f"{scenario_id} equity value is non-positive after the conservative funding bridge"
            )
        applicable_effects = [
            copy.deepcopy(effect)
            for effect in target_inputs["contingentDilutionEffects"]
            if scenario_id in effect["scenarioIds"]
        ]
        effect_ids = [effect["effectId"] for effect in applicable_effects]
        if len(effect_ids) != len(set(effect_ids)):
            raise _blocked(f"{scenario_id} contingent dilution duplicates an effect")
        incremental_shares = sum(
            effect["incrementalShares"] for effect in applicable_effects
        )
        diluted_shares = base_diluted_shares + incremental_shares
        if diluted_shares <= 0:
            raise _blocked(f"{scenario_id} diluted shares must be positive")
        dilution_factor = base_diluted_shares / diluted_shares
        pre_contingent_target = equity_value / base_diluted_shares
        target = pre_contingent_target * dilution_factor
        scenarios.append(
            {
                "id": scenario_id,
                "probability": PROBABILITIES[scenario_id],
                "revenueMultiplier": settings["revenueMultiplier"],
                "grossMarginDelta": settings["grossMarginDelta"],
                "peerYieldQuantile": settings["peerYieldQuantile"],
                "forwardGrossProfitYield": peer_yield,
                "revenue": revenue,
                "grossMargin": gross_margin,
                "grossProfit": gross_profit,
                "enterpriseValue": enterprise_value,
                "netFundingAdjustment": funding["netFundingAdjustmentUsdMillions"],
                "equityValue": equity_value,
                "baseDilutedShares": base_diluted_shares,
                "applicableContingentDilutionEffectIds": effect_ids,
                "applicableContingentDilutionEffects": applicable_effects,
                "incrementalContingentShares": incremental_shares,
                "dilutedShares": diluted_shares,
                "dilutionFactor": dilution_factor,
                "preContingentTargetPrice": pre_contingent_target,
                "targetPrice": target,
            }
        )
    derived = {
        "ltmGrossMargin": anchors["ltmGrossProfit"]["value"] / ltm_revenue,
        "capitalIntensity": anchors["ltmCashCapex"]["value"] / ltm_revenue,
        "forwardRevenueToLtm": forward_revenue / ltm_revenue,
        "peerCount": distribution["peerCount"],
        "basicSharesOutstanding": basic_shares,
        "ordinaryDilutiveShares": ordinary_dilutive_shares,
        "baseDilutedShares": base_diluted_shares,
        "absoluteValuationIdentity": (
            "target = (scenario-forward-gross-profit / frozen-peer-forward-"
            "gross-profit-yield + conservative-net-funding-adjustment) / scenario-diluted-shares; "
            "any non-positive scenario equity value blocks valuation"
        ),
    }
    return {
        "schemaVersion": TARGET_BLOCK_SCHEMA_VERSION,
        "policyId": POLICY_ID,
        "ticker": target_inputs["ticker"],
        "instrumentId": target_inputs["instrumentId"],
        "asOfDate": target_inputs["asOfDate"],
        "horizonMonths": HORIZON_MONTHS,
        "targetInputSha256": canonical_sha256(target_inputs),
        "probabilityPolicy": copy.deepcopy(PROBABILITIES),
        "sensitivityPolicy": copy.deepcopy(SENSITIVITIES),
        "derived": derived,
        "fundingBridge": funding,
        "peerYieldDistribution": distribution,
        "scenarios": scenarios,
    }


def build_target_block(
    target_inputs: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the price-independent target block from strict V4 target inputs."""

    normalized = _normalize_target_inputs(target_inputs, sources=sources)
    return _build_target_block_from_normalized(normalized)


def _normalize_full_input(
    raw: Mapping[str, Any], *, sources: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    row = _mapping(raw, "scenario policy input")
    _exact_keys(
        row,
        {"schemaVersion", "policyId", "forecastMode", "targetInputs", "marketComparison"},
        "scenario policy input",
    )
    if row.get("schemaVersion") != INPUT_SCHEMA_VERSION:
        raise _blocked(f"schemaVersion must be {INPUT_SCHEMA_VERSION}")
    if row.get("policyId") != POLICY_ID:
        raise _blocked(f"policyId must be {POLICY_ID}")
    if row.get("forecastMode") != FORECAST_MODE:
        raise _blocked(f"forecastMode must be {FORECAST_MODE}")
    target_inputs = _normalize_target_inputs(row.get("targetInputs"), sources=sources)
    comparison = _mapping(row.get("marketComparison"), "marketComparison")
    _exact_keys(comparison, {"currentPrice"}, "marketComparison")
    current_price = _normalize_evidence(
        comparison.get("currentPrice"),
        path="marketComparison.currentPrice",
        basis="frozen_market_close",
        unit="usd_per_listed_security",
        market=True,
    )
    if current_price["value"] <= 0:
        raise _blocked("marketComparison.currentPrice.value must be positive")
    as_of = date.fromisoformat(target_inputs["asOfDate"])
    observed = date.fromisoformat(current_price["observedAt"])
    if not 0 <= (as_of - observed).days <= 7:
        raise _blocked("marketComparison.currentPrice is post-as-of or stale")
    _validate_source_ledger(target_inputs, sources, extra_records=[current_price])
    return {
        "schemaVersion": INPUT_SCHEMA_VERSION,
        "policyId": POLICY_ID,
        "forecastMode": FORECAST_MODE,
        "targetInputs": target_inputs,
        "marketComparison": {"currentPrice": current_price},
    }


def build_preprofit_capital_intensive_scenario_policy(
    raw: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the fail-closed V4 policy and attach comparison-only returns."""

    inputs = _normalize_full_input(raw, sources=sources)
    target_inputs = inputs["targetInputs"]
    target_block = _build_target_block_from_normalized(target_inputs)
    current_price = inputs["marketComparison"]["currentPrice"]["value"]
    scenarios = [
        {**copy.deepcopy(scenario), "return": scenario["targetPrice"] / current_price - 1}
        for scenario in target_block["scenarios"]
    ]
    output: dict[str, Any] = {
        "schemaVersion": OUTPUT_SCHEMA_VERSION,
        "policyId": POLICY_ID,
        "methodVersion": METHOD_VERSION,
        "ticker": target_inputs["ticker"],
        "instrumentId": target_inputs["instrumentId"],
        "asOfDate": target_inputs["asOfDate"],
        "horizonMonths": HORIZON_MONTHS,
        "forecastMode": FORECAST_MODE,
        "valuationDataQuality": "complete",
        "inputSha256": canonical_sha256(inputs),
        "targetInputSha256": target_block["targetInputSha256"],
        "targetBlockSha256": canonical_sha256(target_block),
        "inputs": inputs,
        "probabilityPolicy": copy.deepcopy(PROBABILITIES),
        "sensitivityPolicy": copy.deepcopy(SENSITIVITIES),
        "derived": copy.deepcopy(target_block["derived"]),
        "targetBlock": target_block,
        "scenarios": scenarios,
    }
    output["scenarioPolicySha256"] = canonical_sha256(output)
    return output


def validate_preprofit_capital_intensive_scenario_policy(
    policy: Any,
    *,
    sources: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Rebuild a V4 policy from embedded inputs and report conflicts."""

    if not isinstance(policy, Mapping):
        return ["scenarioPolicy must be an object"]
    try:
        expected = build_preprofit_capital_intensive_scenario_policy(
            _mapping(policy.get("inputs"), "scenarioPolicy.inputs"), sources=sources
        )
    except PreprofitCapitalIntensiveScenarioPolicyError as exc:
        return [str(exc)]
    if dict(policy) == expected:
        return []
    errors: list[str] = []
    for key in expected:
        if policy.get(key) != expected.get(key):
            errors.append(f"scenarioPolicy.{key} conflicts with deterministic reconstruction")
    extras = sorted(set(policy) - set(expected))
    if extras:
        errors.append(f"scenarioPolicy contains unsupported fields {extras}")
    return errors or ["scenarioPolicy differs from deterministic reconstruction"]


__all__ = [
    "FORECAST_MODE",
    "HORIZON_MONTHS",
    "INPUT_SCHEMA_VERSION",
    "METHOD_VERSION",
    "OUTPUT_SCHEMA_VERSION",
    "PEER_SET_SCHEMA_VERSION",
    "POLICY_ID",
    "PROBABILITIES",
    "SENSITIVITIES",
    "SHARE_COUNT_SCHEMA_VERSION",
    "TARGET_BLOCK_SCHEMA_VERSION",
    "PreprofitCapitalIntensiveScenarioPolicyError",
    "build_preprofit_capital_intensive_scenario_policy",
    "build_target_block",
    "canonical_json_bytes",
    "canonical_sha256",
    "validate_preprofit_capital_intensive_scenario_policy",
]

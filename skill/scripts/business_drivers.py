#!/usr/bin/env python3
"""Normalize and validate the canonical Business Drivers extension.

Historical ``business-drivers-v1`` payloads remain readable. V2 is deliberately
generic: five operating lenses are disposed for the company's archetype, while
deterministic checks prove traceability, model math, holdout hygiene, and any
claimed handoff into canonical valuation.
"""

from __future__ import annotations

import calendar
import copy
import hashlib
import json
import math
import re
from collections import Counter
from datetime import date, datetime
from typing import Any, Iterable

from workbook_model import validate_and_evaluate as validate_and_evaluate_workbook_model


BUSINESS_DRIVERS_V1 = "business-drivers-v1"
BUSINESS_DRIVERS_V2 = "business-drivers-v2"
ENHANCED_PACKET_VERSION = (1, 9, 0)

EVIDENCE_CLASSES = {
    "reported",
    "derived",
    "assumption",
    "backsolve",
    "allocation",
    "proxy",
    "scenario",
}
LENS_IDS = {"demand", "capacity", "product", "deployment_margin", "unit_economics"}
MODULE_STATUSES = {"modeled", "not_applicable", "insufficient_disclosure"}
ARCHETYPES = {
    "subscription_saas",
    "usage_based",
    "transactional",
    "marketplace",
    "hardware_systems",
    "semiconductor",
    "biopharma",
    "financials",
    "consumer",
    "industrial",
    "energy_resources",
    "mixed",
    "other",
}
AGGREGATION_ROLES = {"primary", "component", "allocation", "transfer"}
RECONCILIATION_RELATIONSHIPS = {
    "sum_to_parent",
    "non_additive_allocation",
    "transfer",
}
HOLDOUT_DISPOSITIONS = {
    "archived_ex_ante",
    "reconstructed_point_in_time",
    "prospective_pending",
    "not_applicable",
}
INTEGRATION_STATUSES = {"supplemental_not_incorporated", "reconciled_input"}
SCENARIO_IDS = {"bear", "base", "bull"}
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
UNIT_ECONOMIC_RE = re.compile(r"(?:^|[_\s/-])(cac|ltv|payback)(?:$|[_\s/-])", re.I)
UNIT_DEFINITION_KEYS = {
    "cohort",
    "cost_pool",
    "gross_margin",
    "horizon",
    "retention",
    "numerator",
    "denominator",
}
BENCHMARK_PREFIX_RE = re.compile(
    r"^(comparable|directional_only|not_comparable)\s*:\s*\S", re.I
)
VALIDATION_OVERCLAIM_RE = re.compile(
    r"\b(?:is|was|has been|now|fully)\s+validated\b|"
    r"\bvalidates?\s+(?:the\s+)?(?:model|method|forecast|approach)\b|"
    r"\bvalidation\s+(?:is\s+)?complete\b",
    re.I,
)
DISCLOSURE_STATUSES = {"modeled", "insufficient_disclosure", "not_applicable"}
DISCLOSURE_MATERIALITIES = {"material", "supporting", "not_material"}


class BusinessDriversError(ValueError):
    """Raised when normalization would hide an invalid operating model."""


def _number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _close(left: Any, right: Any, tolerance: float = 1e-9) -> bool:
    if not _number(left) or not _number(right):
        return False
    return math.isclose(float(left), float(right), rel_tol=tolerance, abs_tol=tolerance)


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _parse_timestamp_date(value: Any) -> date | None:
    parsed = _parse_date(value)
    if parsed is not None:
        return parsed
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _version_tuple(value: Any) -> tuple[int, int, int]:
    match = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?", str(value or ""))
    if not match:
        return (0, 0, 0)
    return tuple(int(part or 0) for part in match.groups())  # type: ignore[return-value]


def _enhanced_contract_required(packet_version: str | None) -> bool:
    return _version_tuple(packet_version) >= ENHANCED_PACKET_VERSION


def _uses_economic_hash(value: dict[str, Any]) -> bool:
    return any(
        field in value
        for field in (
            "economicModelSha256",
            "forecastHorizon",
            "disclosureInventory",
            "workbookModel",
            "deliveryBinding",
            "deliveryBindingSha256",
        )
    )


def _add_calendar_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _deterministic_hash(value: Any, *, path: str) -> str:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise BusinessDriversError(f"{path} is not canonical JSON") from exc
    return hashlib.sha256(encoded).hexdigest()


def derive_delivery_binding_sha256(value: dict[str, Any]) -> str:
    """Hash only external delivery identity/evidence, never economic inputs."""

    binding = value.get("deliveryBinding")
    if not isinstance(binding, dict):
        raise BusinessDriversError("businessDrivers.deliveryBinding must be an object")
    return _deterministic_hash(binding, path="businessDrivers.deliveryBinding")


def derive_economic_model_sha256(value: dict[str, Any]) -> str:
    """Hash economic content while excluding every delivery identity field."""

    payload = copy.deepcopy(value)
    for field in (
        "modelSha256",
        "economicModelSha256",
        "deliveryBinding",
        "deliveryBindingSha256",
        "googleSheetUrl",
    ):
        payload.pop(field, None)
    return _deterministic_hash(payload, path="businessDrivers")


def _check_keys(
    value: dict[str, Any], allowed: set[str], path: str, errors: list[str]
) -> None:
    extras = sorted(set(value) - allowed)
    if extras:
        errors.append(f"{path} has unsupported fields: {extras}")


def _ids(
    value: Any,
    *,
    path: str,
    errors: list[str],
    lookup: dict[str, Any] | set[str] | None = None,
    nonempty: bool = True,
) -> list[str]:
    if not isinstance(value, list):
        errors.append(f"{path} must be an array")
        return []
    if nonempty and not value:
        errors.append(f"{path} must be non-empty")
    result: list[str] = []
    for index, item in enumerate(value):
        if not _nonblank(item):
            errors.append(f"{path}[{index}] must be a nonblank string")
        else:
            result.append(item)
    if len(result) != len(set(result)):
        errors.append(f"{path} contains duplicate IDs")
    if lookup is not None:
        for item in result:
            if item not in lookup:
                errors.append(f"{path} has unresolved ID {item}")
    return result


def _evidence(
    row: dict[str, Any],
    *,
    path: str,
    source_by_id: dict[str, dict[str, Any]],
    errors: list[str],
) -> list[str]:
    evidence_class = row.get("evidenceClass")
    if evidence_class not in EVIDENCE_CLASSES:
        errors.append(f"{path}.evidenceClass is not controlled")
    source_ids = _ids(
        row.get("sourceIds"),
        path=f"{path}.sourceIds",
        errors=errors,
        lookup=source_by_id,
    )
    if evidence_class == "reported" and source_ids and not any(
        source_by_id.get(source_id, {}).get("primary") is True for source_id in source_ids
    ):
        errors.append(f"{path} reported evidence lacks a primary source")
    return source_ids


def _unit_definition_keys(value: Any) -> set[str]:
    if not isinstance(value, str):
        return set()
    keys: set[str] = set()
    for part in value.split(";"):
        key, separator, detail = part.partition("=")
        if separator and detail.strip():
            keys.add(key.strip().lower())
    return keys


def _resolve_json_pointer(root: Any, pointer: Any) -> tuple[bool, Any]:
    if not isinstance(pointer, str) or not pointer.startswith("/valuationModel/"):
        return False, None
    current = root
    for raw_token in pointer.split("/")[1:]:
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict) and token in current:
            current = current[token]
        elif isinstance(current, list) and token.isdigit() and int(token) < len(current):
            current = current[int(token)]
        else:
            return False, None
    return True, current


def derive_business_drivers_sha256(value: dict[str, Any]) -> str:
    """Return the deterministic legacy or delivery-independent economic hash."""

    payload = copy.deepcopy(value)
    payload.pop("modelSha256", None)
    if _uses_economic_hash(value):
        return derive_economic_model_sha256(value)
    try:
        encoded = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise BusinessDriversError("businessDrivers is not canonical JSON") from exc
    return hashlib.sha256(encoded).hexdigest()


def _validate_v1(value: dict[str, Any]) -> list[str]:
    """Apply only compatibility-safe checks to an existing V1 release."""

    errors: list[str] = []
    if value.get("modelVersion") != BUSINESS_DRIVERS_V1:
        errors.append(f"businessDrivers.modelVersion must be {BUSINESS_DRIVERS_V1}")
    if "modelSha256" in value and not (
        isinstance(value.get("modelSha256"), str)
        and HEX64_RE.fullmatch(value["modelSha256"])
    ):
        errors.append("businessDrivers.modelSha256 is invalid")
    for field in ("modelAsOfDate", "decisionAsOfDate"):
        if field in value and _parse_date(value.get(field)) is None:
            errors.append(f"businessDrivers.{field} must be an ISO date")
    if "dataQuality" in value and value.get("dataQuality") not in {
        "complete",
        "partial",
        "blocked",
    }:
        errors.append("businessDrivers.dataQuality is invalid")
    integration = value.get("decisionIntegration")
    if integration is not None:
        status = integration.get("status") if isinstance(integration, dict) else integration
        if status not in INTEGRATION_STATUSES:
            errors.append("businessDrivers.decisionIntegration status is invalid")
    return errors


def validate_business_drivers(
    value: Any,
    *,
    sources: Iterable[Any] = (),
    context_claims: Iterable[Any] = (),
    context_bridges: Iterable[Any] = (),
    valuation_model: dict[str, Any] | None = None,
    decision: dict[str, Any] | None = None,
    research_date: str | None = None,
    packet_version: str | None = None,
) -> list[str]:
    """Return deterministic errors for an optional Business Drivers payload."""

    del decision  # Reserved for future decision-fact bindings; valuation owns numeric handoff.
    if value is None:
        return []
    if not isinstance(value, dict):
        return ["businessDrivers must be an object"]
    if value.get("modelVersion") == BUSINESS_DRIVERS_V1:
        errors = _validate_v1(value)
        if _enhanced_contract_required(packet_version):
            errors.append(
                "packetVersion 1.9+ Business Drivers must use business-drivers-v2"
            )
        return errors
    if value.get("modelVersion") != BUSINESS_DRIVERS_V2:
        return [
            "businessDrivers.modelVersion must be business-drivers-v1 or business-drivers-v2"
        ]

    errors: list[str] = []
    enhanced_required = _enhanced_contract_required(packet_version)
    enhanced = enhanced_required or _uses_economic_hash(value)
    _check_keys(
        value,
        {
            "modelVersion",
            "modelSha256",
            "economicModelSha256",
            "modelAsOfDate",
            "decisionAsOfDate",
            "modelStatus",
            "dataQuality",
            "headline",
            "summary",
            "evidenceBoundary",
            "googleSheetUrl",
            "deliveryBinding",
            "deliveryBindingSha256",
            "archetype",
            "forecastPeriods",
            "forecastHorizon",
            "disclosureInventory",
            "workbookModel",
            "decisionIntegration",
            "modules",
            "drivers",
            "kpis",
            "forecastSeries",
            "reconciliations",
            "scenarios",
            "sensitivities",
            "monitoring",
            "holdout",
            "integratedTakeaways",
            "investmentHandoff",
            "checks",
        },
        "businessDrivers",
        errors,
    )

    model_hash = value.get("modelSha256")
    if not (isinstance(model_hash, str) and HEX64_RE.fullmatch(model_hash)):
        errors.append("businessDrivers.modelSha256 is invalid")
    else:
        try:
            if model_hash != derive_business_drivers_sha256(value):
                errors.append("businessDrivers.modelSha256 does not recalculate")
        except BusinessDriversError as exc:
            errors.append(str(exc))
    if enhanced:
        economic_hash = value.get("economicModelSha256")
        if not (isinstance(economic_hash, str) and HEX64_RE.fullmatch(economic_hash)):
            errors.append("businessDrivers.economicModelSha256 is invalid")
        elif economic_hash != model_hash:
            errors.append(
                "businessDrivers.economicModelSha256 must equal modelSha256"
            )
        if "googleSheetUrl" in value:
            errors.append(
                "enhanced businessDrivers must keep Google Sheet identity in deliveryBinding"
            )

    model_date = _parse_date(value.get("modelAsOfDate"))
    decision_date = _parse_date(value.get("decisionAsOfDate"))
    canonical_date = _parse_date(research_date) if research_date is not None else None
    if model_date is None:
        errors.append("businessDrivers.modelAsOfDate must be an ISO date")
    if decision_date is None:
        errors.append("businessDrivers.decisionAsOfDate must be an ISO date")
    if model_date and decision_date and model_date > decision_date:
        errors.append("businessDrivers.modelAsOfDate cannot follow decisionAsOfDate")
    if canonical_date and decision_date and decision_date != canonical_date:
        errors.append("businessDrivers.decisionAsOfDate must equal canonical researchDate")
    if value.get("dataQuality") not in {"complete", "partial", "blocked"}:
        errors.append("businessDrivers.dataQuality is invalid")
    for field in ("modelStatus", "headline", "summary", "evidenceBoundary"):
        if not _nonblank(value.get(field)):
            errors.append(f"businessDrivers.{field} must be nonblank")
    if "googleSheetUrl" in value and not re.match(
        r"^https://docs\.google\.com/spreadsheets/d/", str(value.get("googleSheetUrl", ""))
    ):
        errors.append("businessDrivers.googleSheetUrl must be a native Google Sheets URL")

    source_by_id = {
        row.get("id"): row
        for row in sources
        if isinstance(row, dict) and _nonblank(row.get("id"))
    }
    claim_by_id = {
        row.get("claimId"): row
        for row in context_claims
        if isinstance(row, dict) and _nonblank(row.get("claimId"))
    }
    bridge_by_id = {
        row.get("bridgeId"): row
        for row in context_bridges
        if isinstance(row, dict) and _nonblank(row.get("bridgeId"))
    }
    applied_memo_bridges = {
        bridge_id
        for bridge_id, bridge in bridge_by_id.items()
        if bridge.get("status") == "applied" and bridge.get("destination") == "memo"
    }

    archetype = value.get("archetype")
    if not isinstance(archetype, dict):
        errors.append("businessDrivers.archetype must be an object")
    else:
        _check_keys(
            archetype,
            {"primary", "secondary", "rationale"},
            "businessDrivers.archetype",
            errors,
        )
        if archetype.get("primary") not in ARCHETYPES:
            errors.append("businessDrivers.archetype.primary is invalid")
        secondary = archetype.get("secondary")
        if not isinstance(secondary, list):
            errors.append("businessDrivers.archetype.secondary must be an array")
        else:
            if len(secondary) != len(set(secondary)):
                errors.append("businessDrivers.archetype.secondary contains duplicates")
            for item in secondary:
                if item not in ARCHETYPES:
                    errors.append(f"businessDrivers.archetype.secondary has invalid value {item}")
        if not _nonblank(archetype.get("rationale")):
            errors.append("businessDrivers.archetype.rationale must be nonblank")

    periods = value.get("forecastPeriods")
    if not isinstance(periods, list) or not periods or not all(_nonblank(item) for item in periods):
        errors.append("businessDrivers.forecastPeriods must be a non-empty string array")
        periods = []
    elif len(periods) != len(set(periods)):
        errors.append("businessDrivers.forecastPeriods contains duplicates")
    period_set = set(periods)

    if enhanced:
        horizon = value.get("forecastHorizon")
        if not isinstance(horizon, dict):
            errors.append("businessDrivers.forecastHorizon must be an object")
        else:
            _check_keys(
                horizon,
                {
                    "startDate",
                    "endDate",
                    "horizonMonths",
                    "coveredPeriodIds",
                    "rationale",
                },
                "businessDrivers.forecastHorizon",
                errors,
            )
            required_horizon_fields = {
                "startDate",
                "endDate",
                "horizonMonths",
                "coveredPeriodIds",
                "rationale",
            }
            missing_horizon_fields = required_horizon_fields - set(horizon)
            if missing_horizon_fields:
                errors.append(
                    "businessDrivers.forecastHorizon is missing fields: "
                    f"{sorted(missing_horizon_fields)}"
                )
            start_date = _parse_date(horizon.get("startDate"))
            end_date = _parse_date(horizon.get("endDate"))
            months = horizon.get("horizonMonths")
            if start_date is None:
                errors.append("businessDrivers.forecastHorizon.startDate must be an ISO date")
            if end_date is None:
                errors.append("businessDrivers.forecastHorizon.endDate must be an ISO date")
            if start_date and decision_date and start_date != decision_date:
                errors.append(
                    "businessDrivers.forecastHorizon.startDate must equal decisionAsOfDate"
                )
            if not isinstance(months, int) or isinstance(months, bool) or not 12 <= months <= 18:
                errors.append(
                    "businessDrivers.forecastHorizon.horizonMonths must be an integer from 12 through 18"
                )
            elif start_date and end_date and end_date != _add_calendar_months(start_date, months):
                errors.append(
                    "businessDrivers.forecastHorizon.endDate does not match its calendar-month declaration"
                )
            covered_periods = _ids(
                horizon.get("coveredPeriodIds"),
                path="businessDrivers.forecastHorizon.coveredPeriodIds",
                errors=errors,
                lookup=period_set,
            )
            if set(covered_periods) != period_set:
                errors.append(
                    "businessDrivers.forecastHorizon.coveredPeriodIds must cover every forecastPeriod"
                )
            if not _nonblank(horizon.get("rationale")):
                errors.append("businessDrivers.forecastHorizon.rationale must be nonblank")

        delivery = value.get("deliveryBinding")
        if delivery is not None:
            if not isinstance(delivery, dict):
                errors.append("businessDrivers.deliveryBinding must be an object")
            else:
                required_delivery_fields = {
                    "economicModelSha256",
                    "spreadsheetId",
                    "googleSheetUrl",
                    "verifiedAt",
                    "readbackSha256",
                }
                allowed_delivery_fields = required_delivery_fields | {
                    "sourceWorkbookSha256"
                }
                _check_keys(
                    delivery,
                    allowed_delivery_fields,
                    "businessDrivers.deliveryBinding",
                    errors,
                )
                missing_delivery_fields = required_delivery_fields - set(delivery)
                if missing_delivery_fields:
                    errors.append(
                        "businessDrivers.deliveryBinding is missing fields: "
                        f"{sorted(missing_delivery_fields)}"
                    )
                if delivery.get("economicModelSha256") != value.get("economicModelSha256"):
                    errors.append(
                        "businessDrivers.deliveryBinding.economicModelSha256 differs from the economic model"
                    )
                spreadsheet_id = delivery.get("spreadsheetId")
                if not _nonblank(spreadsheet_id):
                    errors.append(
                        "businessDrivers.deliveryBinding.spreadsheetId must be nonblank"
                    )
                sheet_url = delivery.get("googleSheetUrl")
                match = re.match(
                    r"^https://docs\.google\.com/spreadsheets/d/([^/]+)",
                    str(sheet_url or ""),
                )
                if match is None:
                    errors.append(
                        "businessDrivers.deliveryBinding.googleSheetUrl must be a native Google Sheets URL"
                    )
                elif spreadsheet_id != match.group(1):
                    errors.append(
                        "businessDrivers.deliveryBinding spreadsheetId differs from googleSheetUrl"
                    )
                if _parse_timestamp_date(delivery.get("verifiedAt")) is None:
                    errors.append(
                        "businessDrivers.deliveryBinding.verifiedAt must be an ISO date or timestamp"
                    )
                for hash_field in ("readbackSha256", "sourceWorkbookSha256"):
                    if hash_field in delivery and not (
                        isinstance(delivery.get(hash_field), str)
                        and HEX64_RE.fullmatch(delivery[hash_field])
                    ):
                        errors.append(
                            f"businessDrivers.deliveryBinding.{hash_field} is invalid"
                        )
                delivery_hash = value.get("deliveryBindingSha256")
                if not (
                    isinstance(delivery_hash, str)
                    and HEX64_RE.fullmatch(delivery_hash)
                ):
                    errors.append("businessDrivers.deliveryBindingSha256 is invalid")
                else:
                    try:
                        if delivery_hash != derive_delivery_binding_sha256(value):
                            errors.append(
                                "businessDrivers.deliveryBindingSha256 does not recalculate"
                            )
                    except BusinessDriversError as exc:
                        errors.append(str(exc))
        elif "deliveryBindingSha256" in value:
            errors.append(
                "businessDrivers.deliveryBindingSha256 requires deliveryBinding"
            )

    modules = value.get("modules")
    module_by_id: dict[str, dict[str, Any]] = {}
    module_by_lens: dict[str, dict[str, Any]] = {}
    if not isinstance(modules, list):
        errors.append("businessDrivers.modules must be an array")
        modules = []
    for index, module in enumerate(modules):
        path = f"businessDrivers.modules[{index}]"
        if not isinstance(module, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(
            module,
            {"moduleId", "lens", "label", "status", "rationale", "driverIds", "kpiIds", "sourceIds"},
            path,
            errors,
        )
        module_id = module.get("moduleId")
        if not _nonblank(module_id):
            errors.append(f"{path}.moduleId must be nonblank")
            continue
        if module_id in module_by_id:
            errors.append(f"businessDrivers.modules duplicates {module_id}")
        module_by_id[module_id] = module
        lens = module.get("lens")
        if lens not in LENS_IDS:
            errors.append(f"{path}.lens is invalid")
        elif lens in module_by_lens:
            errors.append(f"businessDrivers.modules duplicates lens {lens}")
        else:
            module_by_lens[lens] = module
        status = module.get("status")
        if status not in MODULE_STATUSES:
            errors.append(f"{path}.status is invalid")
        for field in ("label", "rationale"):
            if not _nonblank(module.get(field)):
                errors.append(f"{path}.{field} must be nonblank")
        driver_ids = _ids(
            module.get("driverIds"),
            path=f"{path}.driverIds",
            errors=errors,
            nonempty=status == "modeled",
        )
        kpi_ids = _ids(
            module.get("kpiIds"),
            path=f"{path}.kpiIds",
            errors=errors,
            nonempty=status == "modeled",
        )
        _ids(
            module.get("sourceIds"),
            path=f"{path}.sourceIds",
            errors=errors,
            lookup=source_by_id,
        )
        if status != "modeled" and (driver_ids or kpi_ids):
            errors.append(f"{path} cannot carry modeled IDs when status is {status}")
    if set(module_by_lens) != LENS_IDS:
        errors.append("businessDrivers.modules must dispose all five operating lenses exactly once")

    drivers = value.get("drivers")
    driver_by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(drivers, list) or not drivers:
        errors.append("businessDrivers.drivers must be a non-empty array")
        drivers = []
    for index, driver in enumerate(drivers):
        path = f"businessDrivers.drivers[{index}]"
        if not isinstance(driver, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(
            driver,
            {
                "driverId",
                "moduleId",
                "label",
                "mechanism",
                "evidenceClass",
                "baseAssumption",
                "sensitivity",
                "investmentImplication",
                "sourceIds",
                "contextClaimIds",
                "decisionBridgeIds",
            },
            path,
            errors,
        )
        driver_id = driver.get("driverId")
        if not _nonblank(driver_id):
            errors.append(f"{path}.driverId must be nonblank")
            continue
        if driver_id in driver_by_id:
            errors.append(f"businessDrivers.drivers duplicates {driver_id}")
        driver_by_id[driver_id] = driver
        module = module_by_id.get(driver.get("moduleId"))
        if module is None or module.get("status") != "modeled":
            errors.append(f"{path}.moduleId must resolve to a modeled module")
        elif driver_id not in (module.get("driverIds") or []):
            errors.append(f"business driver {driver_id} is not declared by its module")
        for field in ("label", "mechanism", "baseAssumption", "sensitivity", "investmentImplication"):
            if not _nonblank(driver.get(field)):
                errors.append(f"{path}.{field} must be nonblank")
        _evidence(driver, path=path, source_by_id=source_by_id, errors=errors)
        _ids(
            driver.get("contextClaimIds"),
            path=f"{path}.contextClaimIds",
            errors=errors,
            lookup=claim_by_id,
        )
        _ids(
            driver.get("decisionBridgeIds"),
            path=f"{path}.decisionBridgeIds",
            errors=errors,
            lookup=applied_memo_bridges,
        )
    for module_id, module in module_by_id.items():
        for driver_id in module.get("driverIds", []) if isinstance(module.get("driverIds"), list) else []:
            if driver_id not in driver_by_id:
                errors.append(f"businessDrivers module {module_id} references unknown driver {driver_id}")

    if enhanced:
        inventory = value.get("disclosureInventory")
        inventory_by_lens: dict[str, list[dict[str, Any]]] = {
            lens: [] for lens in LENS_IDS
        }
        mechanism_ids: set[str] = set()
        driver_inventory_counts: Counter[str] = Counter()
        if not isinstance(inventory, list) or not inventory:
            errors.append(
                "businessDrivers.disclosureInventory must be a non-empty array"
            )
            inventory = []
        for index, item in enumerate(inventory):
            path = f"businessDrivers.disclosureInventory[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{path} must be an object")
                continue
            required_inventory_fields = {
                "mechanismId",
                "lens",
                "label",
                "materiality",
                "status",
                "rationale",
                "sourceIds",
                "driverIds",
            }
            _check_keys(item, required_inventory_fields, path, errors)
            missing_inventory_fields = required_inventory_fields - set(item)
            if missing_inventory_fields:
                errors.append(
                    f"{path} is missing fields: {sorted(missing_inventory_fields)}"
                )
            mechanism_id = item.get("mechanismId")
            if not _nonblank(mechanism_id):
                errors.append(f"{path}.mechanismId must be nonblank")
            elif mechanism_id in mechanism_ids:
                errors.append(
                    f"businessDrivers.disclosureInventory duplicates {mechanism_id}"
                )
            else:
                mechanism_ids.add(mechanism_id)
            lens = item.get("lens")
            if lens not in LENS_IDS:
                errors.append(f"{path}.lens is invalid")
            else:
                inventory_by_lens[lens].append(item)
            status = item.get("status")
            materiality = item.get("materiality")
            if status not in DISCLOSURE_STATUSES:
                errors.append(f"{path}.status is invalid")
            if materiality not in DISCLOSURE_MATERIALITIES:
                errors.append(f"{path}.materiality is invalid")
            if status == "not_applicable":
                if materiality != "not_material":
                    errors.append(
                        f"{path}.materiality must be not_material when status is not_applicable"
                    )
            elif status in {"modeled", "insufficient_disclosure"} and materiality == "not_material":
                errors.append(
                    f"{path}.materiality cannot be not_material when status is {status}"
                )
            for field in ("label", "rationale"):
                if not _nonblank(item.get(field)):
                    errors.append(f"{path}.{field} must be nonblank")
            source_ids = _ids(
                item.get("sourceIds"),
                path=f"{path}.sourceIds",
                errors=errors,
                lookup=source_by_id,
                nonempty=status != "not_applicable",
            )
            item_driver_ids = _ids(
                item.get("driverIds"),
                path=f"{path}.driverIds",
                errors=errors,
                lookup=driver_by_id,
                nonempty=status == "modeled",
            )
            if status != "modeled" and item_driver_ids:
                errors.append(
                    f"{path}.driverIds must be empty when status is {status}"
                )
            if status == "not_applicable" and source_ids:
                # Sources may document a non-applicability conclusion, so this is
                # allowed and remains outside the minimum-content heuristic.
                pass
            for driver_id in item_driver_ids:
                driver_inventory_counts[driver_id] += 1
                driver = driver_by_id.get(driver_id)
                module = module_by_id.get(driver.get("moduleId")) if driver else None
                if module is not None and module.get("lens") != lens:
                    errors.append(
                        f"{path}.driverIds contains {driver_id} from a different operating lens"
                    )
        for lens in sorted(LENS_IDS):
            rows = inventory_by_lens[lens]
            if not rows:
                errors.append(
                    f"businessDrivers.disclosureInventory omits operating lens {lens}"
                )
                continue
            module = module_by_lens.get(lens, {})
            module_status = module.get("status")
            statuses = {row.get("status") for row in rows}
            if module_status == "modeled" and "modeled" not in statuses:
                errors.append(
                    f"businessDrivers disclosure inventory for modeled lens {lens} has no modeled mechanism"
                )
            if module_status == "insufficient_disclosure" and statuses != {
                "insufficient_disclosure"
            }:
                errors.append(
                    f"businessDrivers disclosure inventory for lens {lens} conflicts with insufficient_disclosure module"
                )
            if module_status == "not_applicable" and statuses != {"not_applicable"}:
                errors.append(
                    f"businessDrivers disclosure inventory for lens {lens} conflicts with not_applicable module"
                )
        missing_driver_coverage = sorted(
            driver_id
            for driver_id in driver_by_id
            if driver_inventory_counts[driver_id] == 0
        )
        duplicate_driver_coverage = sorted(
            driver_id
            for driver_id, count in driver_inventory_counts.items()
            if count > 1
        )
        if missing_driver_coverage:
            errors.append(
                "businessDrivers disclosure inventory does not cover drivers "
                f"{missing_driver_coverage}"
            )
        if duplicate_driver_coverage:
            errors.append(
                "businessDrivers disclosure inventory covers drivers more than once "
                f"{duplicate_driver_coverage}"
            )

    kpis = value.get("kpis")
    kpi_by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(kpis, list) or not kpis:
        errors.append("businessDrivers.kpis must be a non-empty array")
        kpis = []
    for index, metric in enumerate(kpis):
        path = f"businessDrivers.kpis[{index}]"
        if not isinstance(metric, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(
            metric,
            {
                "metricId",
                "moduleId",
                "label",
                "period",
                "value",
                "unit",
                "evidenceClass",
                "formula",
                "interpretation",
                "definition",
                "benchmarkComparability",
                "sourceIds",
            },
            path,
            errors,
        )
        metric_id = metric.get("metricId")
        if not _nonblank(metric_id):
            errors.append(f"{path}.metricId must be nonblank")
            continue
        if metric_id in kpi_by_id:
            errors.append(f"businessDrivers.kpis duplicates {metric_id}")
        kpi_by_id[metric_id] = metric
        module = module_by_id.get(metric.get("moduleId"))
        if module is None or module.get("status") != "modeled":
            errors.append(f"{path}.moduleId must resolve to a modeled module")
        elif metric_id not in (module.get("kpiIds") or []):
            errors.append(f"businessDrivers KPI {metric_id} is not declared by its module")
        for field in ("label", "unit", "formula", "interpretation"):
            if not _nonblank(metric.get(field)):
                errors.append(f"{path}.{field} must be nonblank")
        if metric.get("period") not in period_set:
            errors.append(f"{path}.period is not in forecastPeriods")
        if not _number(metric.get("value")):
            errors.append(f"{path}.value must be a finite number")
        _evidence(metric, path=path, source_by_id=source_by_id, errors=errors)
        if UNIT_ECONOMIC_RE.search(f"{metric_id} {metric.get('label', '')}"):
            definition = metric.get("definition")
            missing_keys = UNIT_DEFINITION_KEYS - _unit_definition_keys(definition)
            if missing_keys:
                errors.append(
                    f"{path}.definition lacks unit-economics fields {sorted(missing_keys)}"
                )
            comparability = metric.get("benchmarkComparability")
            if not isinstance(comparability, str) or not BENCHMARK_PREFIX_RE.match(comparability.strip()):
                errors.append(
                    f"{path}.benchmarkComparability must begin comparable:, directional_only:, or not_comparable:"
                )
    for module_id, module in module_by_id.items():
        for metric_id in module.get("kpiIds", []) if isinstance(module.get("kpiIds"), list) else []:
            if metric_id not in kpi_by_id:
                errors.append(f"businessDrivers module {module_id} references unknown KPI {metric_id}")

    # A driver is KPI-covered through its modeled module. This is the exact V2
    # data relationship; monitoring and takeaways link drivers directly.
    kpi_covered_drivers = {
        driver_id
        for module in module_by_id.values()
        if module.get("status") == "modeled" and module.get("kpiIds")
        for driver_id in module.get("driverIds", [])
    }

    forecast_series = value.get("forecastSeries")
    series_by_id: dict[str, dict[str, Any]] = {}
    decision_series_by_role: dict[str, str] = {}
    if not isinstance(forecast_series, list) or not forecast_series:
        errors.append("businessDrivers.forecastSeries must be a non-empty array")
        forecast_series = []
    for index, series in enumerate(forecast_series):
        path = f"businessDrivers.forecastSeries[{index}]"
        if not isinstance(series, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(
            series,
            {
                "metricId",
                "label",
                "unit",
                "values",
                "evidenceClass",
                "sourceIds",
                "aggregationRole",
                "decisionRole",
                "reconciliationGroupId",
            },
            path,
            errors,
        )
        metric_id = series.get("metricId")
        if not _nonblank(metric_id):
            errors.append(f"{path}.metricId must be nonblank")
            continue
        if metric_id in series_by_id or metric_id in kpi_by_id:
            errors.append(f"businessDrivers metric ID {metric_id} is duplicated")
        series_by_id[metric_id] = series
        for field in ("label", "unit"):
            if not _nonblank(series.get(field)):
                errors.append(f"{path}.{field} must be nonblank")
        role = series.get("aggregationRole")
        if role not in AGGREGATION_ROLES:
            errors.append(f"{path}.aggregationRole is invalid")
        decision_role = series.get("decisionRole")
        if decision_role is not None:
            if decision_role not in {"top_line", "profitability"}:
                errors.append(f"{path}.decisionRole is invalid")
            elif decision_role in decision_series_by_role:
                errors.append(f"businessDrivers.forecastSeries duplicates decisionRole {decision_role}")
            else:
                decision_series_by_role[decision_role] = metric_id
            if decision_role == "top_line" and role != "primary":
                errors.append(f"{path} top_line decisionRole requires aggregationRole primary")
        _evidence(series, path=path, source_by_id=source_by_id, errors=errors)
        series_values = series.get("values")
        if not isinstance(series_values, list) or len(series_values) != len(periods):
            errors.append(f"{path}.values must align one-for-one with forecastPeriods")
        elif not all(_number(item) for item in series_values):
            errors.append(f"{path}.values must contain only finite numbers")
        group_id = series.get("reconciliationGroupId")
        if role in {"component", "allocation", "transfer"} and not _nonblank(group_id):
            errors.append(f"{path}.reconciliationGroupId is required for routed series")
        if role == "primary" and group_id is not None:
            errors.append(f"{path} primary series cannot declare a reconciliation group")

    reconciliations = value.get("reconciliations")
    reconciliation_by_id: dict[str, dict[str, Any]] = {}
    component_counts: Counter[str] = Counter()
    primary_sum_parent_ids: set[str] = set()
    if not isinstance(reconciliations, list) or not reconciliations:
        errors.append("businessDrivers.reconciliations must be a non-empty array")
        reconciliations = []
    for index, group in enumerate(reconciliations):
        path = f"businessDrivers.reconciliations[{index}]"
        if not isinstance(group, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(
            group,
            {
                "groupId",
                "parentMetricId",
                "componentMetricIds",
                "relationship",
                "transferMetricId",
                "sourceMetricId",
                "destinationMetricId",
                "netZero",
                "tolerance",
            },
            path,
            errors,
        )
        group_id = group.get("groupId")
        if not _nonblank(group_id):
            errors.append(f"{path}.groupId must be nonblank")
            continue
        if group_id in reconciliation_by_id:
            errors.append(f"businessDrivers.reconciliations duplicates {group_id}")
        reconciliation_by_id[group_id] = group
        relationship = group.get("relationship")
        if relationship not in RECONCILIATION_RELATIONSHIPS:
            errors.append(f"{path}.relationship is invalid")
        tolerance = group.get("tolerance")
        if not _number(tolerance) or float(tolerance) < 0:
            errors.append(f"{path}.tolerance must be a nonnegative finite number")
            tolerance = 0.0
        tolerance = float(tolerance)
        if relationship == "transfer":
            if "parentMetricId" in group or "componentMetricIds" in group:
                errors.append(f"{path} transfer cannot use parent/component fields")
            transfer_id = group.get("transferMetricId")
            source_id = group.get("sourceMetricId")
            destination_id = group.get("destinationMetricId")
            if len({transfer_id, source_id, destination_id}) != 3:
                errors.append(f"{path} transfer, source, and destination metrics must be distinct")
            for field, metric_id in (
                ("transferMetricId", transfer_id),
                ("sourceMetricId", source_id),
                ("destinationMetricId", destination_id),
            ):
                if metric_id not in series_by_id:
                    errors.append(f"{path}.{field} is unresolved")
            transfer_series = series_by_id.get(transfer_id)
            source_series = series_by_id.get(source_id)
            destination_series = series_by_id.get(destination_id)
            if transfer_series:
                component_counts[str(transfer_id)] += 1
                if transfer_series.get("aggregationRole") != "transfer":
                    errors.append(f"{path}.transferMetricId must use aggregationRole transfer")
                if transfer_series.get("reconciliationGroupId") != group_id:
                    errors.append(f"{path} is not declared by transfer series {transfer_id}")
            if group.get("netZero") is not True:
                errors.append(f"{path}.netZero must be true")
            if transfer_series and source_series and destination_series:
                for period_index, period in enumerate(periods):
                    rows = (
                        transfer_series.get("values", []),
                        source_series.get("values", []),
                        destination_series.get("values", []),
                    )
                    if any(period_index >= len(row) for row in rows):
                        continue
                    transfer_value, source_value, destination_value = (
                        float(row[period_index]) for row in rows
                    )
                    if transfer_value < -tolerance:
                        errors.append(f"{path} transfer is negative in {period}")
                    if transfer_value > abs(source_value) + tolerance:
                        errors.append(f"{path} transfer exceeds its source series in {period}")
                    if transfer_value > abs(destination_value) + tolerance:
                        errors.append(f"{path} transfer exceeds its destination series in {period}")
            continue

        parent_id = group.get("parentMetricId")
        parent = series_by_id.get(parent_id)
        if parent is None:
            errors.append(f"{path}.parentMetricId is unresolved")
        component_ids = _ids(
            group.get("componentMetricIds"),
            path=f"{path}.componentMetricIds",
            errors=errors,
            lookup=series_by_id,
        )
        if parent_id in component_ids:
            errors.append(f"{path} cannot include its parent as a component")
        for component_id in component_ids:
            component_counts[component_id] += 1
            component = series_by_id.get(component_id, {})
            if component.get("reconciliationGroupId") != group_id:
                errors.append(f"{path} is not declared by component {component_id}")
            role = component.get("aggregationRole")
            if relationship == "sum_to_parent" and role != "component":
                errors.append(f"{path} sum_to_parent requires component routes")
            if relationship == "non_additive_allocation" and role != "allocation":
                errors.append(f"{path} non_additive_allocation requires allocation routes")
        if parent and all(component_id in series_by_id for component_id in component_ids):
            parent_values = parent.get("values", [])
            for period_index, period in enumerate(periods):
                if period_index >= len(parent_values) or any(
                    period_index >= len(series_by_id[component_id].get("values", []))
                    for component_id in component_ids
                ):
                    continue
                calculated = sum(
                    float(series_by_id[component_id]["values"][period_index])
                    for component_id in component_ids
                )
                if not _close(parent_values[period_index], calculated, tolerance):
                    errors.append(f"{path} does not reconcile in {period}")
        if relationship == "sum_to_parent" and parent and parent.get("aggregationRole") == "primary":
            primary_sum_parent_ids.add(str(parent_id))
    if not primary_sum_parent_ids:
        errors.append("businessDrivers requires a sum_to_parent reconciliation for a primary series")
    for metric_id, series in series_by_id.items():
        role = series.get("aggregationRole")
        count = component_counts[metric_id]
        if role in {"component", "allocation", "transfer"} and count != 1:
            errors.append(
                f"businessDrivers forecast series {metric_id} must appear in exactly one matching reconciliation"
            )
        if role == "primary" and count:
            errors.append(f"businessDrivers primary series {metric_id} cannot be a reconciliation component")

    scenarios = value.get("scenarios")
    scenario_by_id: dict[str, dict[str, Any]] = {}
    scenario_output_keys: dict[str, set[tuple[str, str]]] = {}
    if not isinstance(scenarios, list):
        errors.append("businessDrivers.scenarios must be an array")
        scenarios = []
    for index, scenario in enumerate(scenarios):
        path = f"businessDrivers.scenarios[{index}]"
        if not isinstance(scenario, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(scenario, {"id", "probability", "outputs", "interpretation"}, path, errors)
        scenario_id = scenario.get("id")
        if scenario_id not in SCENARIO_IDS:
            errors.append(f"{path}.id is invalid")
            continue
        if scenario_id in scenario_by_id:
            errors.append(f"businessDrivers.scenarios duplicates {scenario_id}")
        scenario_by_id[scenario_id] = scenario
        if not _nonblank(scenario.get("interpretation")):
            errors.append(f"{path}.interpretation must be nonblank")
        outputs = scenario.get("outputs")
        if not isinstance(outputs, list) or not outputs:
            errors.append(f"{path}.outputs must be a non-empty array")
            outputs = []
        keys: set[tuple[str, str]] = set()
        for output_index, output in enumerate(outputs):
            output_path = f"{path}.outputs[{output_index}]"
            if not isinstance(output, dict):
                errors.append(f"{output_path} must be an object")
                continue
            _check_keys(output, {"metricId", "period", "value"}, output_path, errors)
            metric_id = output.get("metricId")
            period = output.get("period")
            if metric_id not in series_by_id:
                errors.append(f"{output_path}.metricId is unresolved")
            if period not in period_set:
                errors.append(f"{output_path}.period is not in forecastPeriods")
            if not _number(output.get("value")):
                errors.append(f"{output_path}.value must be a finite number")
            key = (str(metric_id), str(period))
            if key in keys:
                errors.append(f"{path}.outputs duplicates {key}")
            keys.add(key)
            if scenario_id == "base" and metric_id in series_by_id and period in period_set:
                period_index = periods.index(period)
                series_values = series_by_id[metric_id].get("values", [])
                if period_index < len(series_values) and not _close(output.get("value"), series_values[period_index]):
                    errors.append(f"{output_path} base value differs from forecastSeries")
        scenario_output_keys[scenario_id] = keys
    if set(scenario_by_id) != SCENARIO_IDS:
        errors.append("businessDrivers.scenarios must contain bear, base, and bull exactly once")
    if len({frozenset(keys) for keys in scenario_output_keys.values()}) > 1:
        errors.append("businessDrivers scenario output metric/period sets must match")
    probabilities = [scenario.get("probability") for scenario in scenario_by_id.values()]
    supplied_probabilities = [item for item in probabilities if item is not None]
    if supplied_probabilities:
        if len(supplied_probabilities) != 3 or not all(_number(item) for item in supplied_probabilities):
            errors.append("businessDrivers scenario probabilities must be all supplied or all omitted")
        elif not _close(sum(float(item) for item in supplied_probabilities), 1.0):
            errors.append("businessDrivers scenario probabilities do not sum to one")
    base_keys = scenario_output_keys.get("base", set())
    for primary_id in primary_sum_parent_ids:
        if not any(metric_id == primary_id for metric_id, _ in base_keys):
            errors.append(f"businessDrivers base scenario omits primary forecast series {primary_id}")
    if enhanced:
        workbook_errors, _ = validate_and_evaluate_workbook_model(
            value.get("workbookModel"), value
        )
        errors.extend(workbook_errors)
        workbook_model = value.get("workbookModel")
        if isinstance(workbook_model, dict):
            for index, node in enumerate(
                workbook_model.get("nodes", [])
                if isinstance(workbook_model.get("nodes"), list)
                else []
            ):
                if not isinstance(node, dict):
                    continue
                if node.get("period") not in period_set:
                    errors.append(
                        f"workbookModel.nodes[{index}].period is not in forecastPeriods"
                    )
                for source_id in (
                    node.get("sourceIds", [])
                    if isinstance(node.get("sourceIds"), list)
                    else []
                ):
                    if source_id not in source_by_id:
                        errors.append(
                            f"workbookModel.nodes[{index}].sourceIds has unresolved ID {source_id}"
                        )

    sensitivity_driver_coverage: set[str] = set()
    sensitivity_ids: set[str] = set()
    sensitivities = value.get("sensitivities")
    if not isinstance(sensitivities, list) or not sensitivities:
        errors.append("businessDrivers.sensitivities must be a non-empty array")
        sensitivities = []
    for index, sensitivity in enumerate(sensitivities):
        path = f"businessDrivers.sensitivities[{index}]"
        if not isinstance(sensitivity, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(
            sensitivity,
            {"sensitivityId", "label", "change", "impact", "driverIds", "sourceIds"},
            path,
            errors,
        )
        sensitivity_id = sensitivity.get("sensitivityId")
        if not _nonblank(sensitivity_id):
            errors.append(f"{path}.sensitivityId must be nonblank")
        elif sensitivity_id in sensitivity_ids:
            errors.append(f"businessDrivers.sensitivities duplicates {sensitivity_id}")
        else:
            sensitivity_ids.add(sensitivity_id)
        for field in ("label", "change", "impact"):
            if not _nonblank(sensitivity.get(field)):
                errors.append(f"{path}.{field} must be nonblank")
        sensitivity_driver_coverage.update(
            _ids(
                sensitivity.get("driverIds"),
                path=f"{path}.driverIds",
                errors=errors,
                lookup=driver_by_id,
            )
        )
        _ids(
            sensitivity.get("sourceIds"),
            path=f"{path}.sourceIds",
            errors=errors,
            lookup=source_by_id,
        )

    monitoring_driver_coverage: set[str] = set()
    monitoring_ids: set[str] = set()
    monitoring = value.get("monitoring")
    if not isinstance(monitoring, list) or not monitoring:
        errors.append("businessDrivers.monitoring must be a non-empty array")
        monitoring = []
    for index, item in enumerate(monitoring):
        path = f"businessDrivers.monitoring[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(
            item,
            {"itemId", "observable", "threshold", "investmentImpact", "driverIds", "sourceIds"},
            path,
            errors,
        )
        item_id = item.get("itemId")
        if not _nonblank(item_id):
            errors.append(f"{path}.itemId must be nonblank")
        elif item_id in monitoring_ids:
            errors.append(f"businessDrivers.monitoring duplicates {item_id}")
        else:
            monitoring_ids.add(item_id)
        for field in ("observable", "threshold", "investmentImpact"):
            if not _nonblank(item.get(field)):
                errors.append(f"{path}.{field} must be nonblank")
        monitoring_driver_coverage.update(
            _ids(
                item.get("driverIds"),
                path=f"{path}.driverIds",
                errors=errors,
                lookup=driver_by_id,
            )
        )
        _ids(
            item.get("sourceIds"),
            path=f"{path}.sourceIds",
            errors=errors,
            lookup=source_by_id,
        )

    takeaway_driver_coverage: set[str] = set()
    takeaway_bridge_coverage: set[str] = set()
    takeaway_ids: set[str] = set()
    takeaways = value.get("integratedTakeaways")
    if not isinstance(takeaways, list) or not takeaways:
        errors.append("businessDrivers.integratedTakeaways must be a non-empty array")
        takeaways = []
    for index, takeaway in enumerate(takeaways):
        path = f"businessDrivers.integratedTakeaways[{index}]"
        if not isinstance(takeaway, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(
            takeaway,
            {
                "takeawayId",
                "headline",
                "finding",
                "investmentImplication",
                "evidenceClass",
                "driverIds",
                "contextClaimIds",
                "decisionBridgeIds",
                "sourceIds",
            },
            path,
            errors,
        )
        takeaway_id = takeaway.get("takeawayId")
        if not _nonblank(takeaway_id):
            errors.append(f"{path}.takeawayId must be nonblank")
        elif takeaway_id in takeaway_ids:
            errors.append(f"businessDrivers.integratedTakeaways duplicates {takeaway_id}")
        else:
            takeaway_ids.add(takeaway_id)
        for field in ("headline", "finding", "investmentImplication"):
            if not _nonblank(takeaway.get(field)):
                errors.append(f"{path}.{field} must be nonblank")
        _evidence(takeaway, path=path, source_by_id=source_by_id, errors=errors)
        takeaway_driver_coverage.update(
            _ids(
                takeaway.get("driverIds"),
                path=f"{path}.driverIds",
                errors=errors,
                lookup=driver_by_id,
            )
        )
        _ids(
            takeaway.get("contextClaimIds"),
            path=f"{path}.contextClaimIds",
            errors=errors,
            lookup=claim_by_id,
        )
        takeaway_bridge_coverage.update(
            _ids(
                takeaway.get("decisionBridgeIds"),
                path=f"{path}.decisionBridgeIds",
                errors=errors,
                lookup=applied_memo_bridges,
            )
        )

    driver_ids = set(driver_by_id)
    if driver_ids - kpi_covered_drivers:
        errors.append(f"businessDrivers KPI reverse coverage is missing {sorted(driver_ids - kpi_covered_drivers)}")
    if driver_ids - sensitivity_driver_coverage:
        errors.append(f"businessDrivers sensitivity reverse coverage is missing {sorted(driver_ids - sensitivity_driver_coverage)}")
    if driver_ids - monitoring_driver_coverage:
        errors.append(f"businessDrivers monitoring reverse coverage is missing {sorted(driver_ids - monitoring_driver_coverage)}")
    if driver_ids - takeaway_driver_coverage:
        errors.append(f"businessDrivers takeaway reverse coverage is missing {sorted(driver_ids - takeaway_driver_coverage)}")
    if applied_memo_bridges - takeaway_bridge_coverage:
        errors.append(
            f"businessDrivers takeaways do not cover applied memo bridges {sorted(applied_memo_bridges - takeaway_bridge_coverage)}"
        )

    integration = value.get("decisionIntegration")
    if not isinstance(integration, dict):
        errors.append("businessDrivers.decisionIntegration must be an object")
    else:
        _check_keys(
            integration,
            {"status", "explanation", "nextAction", "informs", "doesNotChange", "inputBindings"},
            "businessDrivers.decisionIntegration",
            errors,
        )
        status = integration.get("status")
        if status not in INTEGRATION_STATUSES:
            errors.append("businessDrivers.decisionIntegration.status is invalid")
        for field in ("explanation", "nextAction"):
            if not _nonblank(integration.get(field)):
                errors.append(f"businessDrivers.decisionIntegration.{field} must be nonblank")
        _ids(
            integration.get("informs"),
            path="businessDrivers.decisionIntegration.informs",
            errors=errors,
        )
        does_not_change = _ids(
            integration.get("doesNotChange"),
            path="businessDrivers.decisionIntegration.doesNotChange",
            errors=errors,
        )
        normalized_boundaries = {
            re.sub(r"[^a-z0-9]+", "_", item.lower()).strip("_")
            for item in does_not_change
        }
        bindings = integration.get("inputBindings")
        if not isinstance(bindings, list):
            errors.append("businessDrivers.decisionIntegration.inputBindings must be an array")
            bindings = []
        if status == "supplemental_not_incorporated":
            if bindings:
                errors.append("supplemental Business Drivers cannot carry valuation input bindings")
            for boundary in ("valuation", "recommendation", "technical_setup"):
                if boundary not in normalized_boundaries:
                    errors.append(f"supplemental Business Drivers must state they do not change {boundary}")
        binding_roles: set[str] = set()
        bound_metric_ids: dict[str, str] = {}
        valuation_root = {"valuationModel": valuation_model or {}}
        for index, binding in enumerate(bindings):
            path = f"businessDrivers.decisionIntegration.inputBindings[{index}]"
            if not isinstance(binding, dict):
                errors.append(f"{path} must be an object")
                continue
            _check_keys(
                binding,
                {"role", "driverMetricId", "driverPeriod", "driverValue", "valuationPath", "valuationValue", "unit"},
                path,
                errors,
            )
            role = binding.get("role")
            if role not in {"top_line", "profitability"}:
                errors.append(f"{path}.role is invalid")
            else:
                if role in binding_roles:
                    errors.append(f"businessDrivers inputBindings duplicates role {role}")
                binding_roles.add(role)
            metric_id = binding.get("driverMetricId")
            series = series_by_id.get(metric_id)
            if series is None:
                errors.append(f"{path}.driverMetricId is unresolved")
            period = binding.get("driverPeriod")
            expected_driver_value: Any = None
            if series:
                if period not in period_set:
                    errors.append(f"{path}.driverPeriod is not in forecastPeriods")
                else:
                    series_values = series.get("values", [])
                    period_index = periods.index(period)
                    if period_index < len(series_values):
                        expected_driver_value = series_values[period_index]
                if binding.get("unit") != series.get("unit"):
                    errors.append(f"{path}.unit differs from its forecast series")
                if role == "top_line" and series.get("aggregationRole") != "primary":
                    errors.append(f"{path} top_line must bind a primary forecast series")
                if role in {"top_line", "profitability"} and series.get("decisionRole") != role:
                    errors.append(f"{path} must bind a forecast series with decisionRole {role}")
            if not _close(binding.get("driverValue"), expected_driver_value):
                errors.append(f"{path}.driverValue differs from forecastSeries")
            resolved, valuation_value = _resolve_json_pointer(
                valuation_root, binding.get("valuationPath")
            )
            if not resolved:
                errors.append(f"{path}.valuationPath does not resolve")
            elif not _close(binding.get("valuationValue"), valuation_value):
                errors.append(f"{path}.valuationValue differs from canonical valuation")
            if not _close(binding.get("driverValue"), binding.get("valuationValue")):
                errors.append(f"{path} driver and valuation values do not reconcile")
            if role in {"top_line", "profitability"} and isinstance(metric_id, str):
                bound_metric_ids[role] = metric_id
        if status == "reconciled_input":
            if binding_roles != {"top_line", "profitability"}:
                errors.append("reconciled Business Drivers require exact top_line and profitability bindings")
            if bound_metric_ids.get("top_line") == bound_metric_ids.get("profitability"):
                errors.append("top_line and profitability bindings must use different forecast metrics")

    holdout = value.get("holdout")
    if not isinstance(holdout, dict):
        errors.append("businessDrivers.holdout must be an object")
    else:
        _check_keys(
            holdout,
            {
                "disposition",
                "vintageId",
                "cutoffDate",
                "frozenAt",
                "forecastArtifactSha256",
                "validationClaim",
                "unit",
                "forecastSourceIds",
                "actualSourceIds",
                "rows",
                "metrics",
                "caveats",
            },
            "businessDrivers.holdout",
            errors,
        )
        disposition = holdout.get("disposition")
        if disposition not in HOLDOUT_DISPOSITIONS:
            errors.append("businessDrivers.holdout.disposition is invalid")
        for field in ("vintageId", "validationClaim"):
            if not _nonblank(holdout.get(field)):
                errors.append(f"businessDrivers.holdout.{field} must be nonblank")
        caveats = holdout.get("caveats")
        if not isinstance(caveats, list) or not caveats or not all(_nonblank(item) for item in caveats):
            errors.append("businessDrivers.holdout.caveats must be a non-empty string array")
        forecast_source_ids = _ids(
            holdout.get("forecastSourceIds"),
            path="businessDrivers.holdout.forecastSourceIds",
            errors=errors,
            lookup=source_by_id,
            nonempty=disposition != "not_applicable",
        )
        actual_source_ids = _ids(
            holdout.get("actualSourceIds"),
            path="businessDrivers.holdout.actualSourceIds",
            errors=errors,
            lookup=source_by_id,
            nonempty=disposition in {"archived_ex_ante", "reconstructed_point_in_time"},
        )
        overlap = set(forecast_source_ids) & set(actual_source_ids)
        if overlap:
            errors.append(f"businessDrivers.holdout forecast and actual source sets overlap: {sorted(overlap)}")
        rows = holdout.get("rows")
        if not isinstance(rows, list):
            errors.append("businessDrivers.holdout.rows must be an array")
            rows = []
        if disposition in {"prospective_pending", "not_applicable"}:
            if actual_source_ids or rows or holdout.get("metrics") not in (None, {}):
                errors.append(f"businessDrivers {disposition} holdout cannot publish actual results")
            if disposition == "prospective_pending":
                cutoff = _parse_date(holdout.get("cutoffDate"))
                if cutoff is None:
                    errors.append("businessDrivers prospective holdout cutoffDate must be an ISO date")
                elif decision_date and cutoff > decision_date:
                    errors.append("businessDrivers prospective holdout cutoffDate cannot follow decisionAsOfDate")
                frozen = _parse_timestamp_date(holdout.get("frozenAt"))
                if frozen is None:
                    errors.append("businessDrivers prospective holdout frozenAt must be an ISO date or timestamp")
                elif cutoff and frozen > cutoff:
                    errors.append("businessDrivers prospective holdout was frozen after its cutoff")
                artifact_hash = holdout.get("forecastArtifactSha256")
                if not (isinstance(artifact_hash, str) and HEX64_RE.fullmatch(artifact_hash)):
                    errors.append("businessDrivers prospective holdout forecastArtifactSha256 is invalid")
                if cutoff:
                    for source_id in forecast_source_ids:
                        published = _parse_date(source_by_id.get(source_id, {}).get("publishedAt"))
                        if published and published > cutoff:
                            errors.append(f"businessDrivers holdout forecast source {source_id} is post-cutoff leakage")
                if VALIDATION_OVERCLAIM_RE.search(str(holdout.get("validationClaim", ""))):
                    errors.append("prospective_pending holdout cannot claim validation")
        elif disposition in {"archived_ex_ante", "reconstructed_point_in_time"}:
            cutoff = _parse_date(holdout.get("cutoffDate"))
            if cutoff is None:
                errors.append("businessDrivers.holdout.cutoffDate must be an ISO date")
            elif decision_date and cutoff > decision_date:
                errors.append("businessDrivers.holdout.cutoffDate cannot follow decisionAsOfDate")
            frozen = _parse_timestamp_date(holdout.get("frozenAt"))
            if frozen is None:
                errors.append("businessDrivers.holdout.frozenAt must be an ISO date or timestamp")
            elif cutoff and disposition == "archived_ex_ante" and frozen > cutoff:
                errors.append("businessDrivers archived holdout was frozen after its cutoff")
            elif cutoff and disposition == "reconstructed_point_in_time" and frozen <= cutoff:
                errors.append("businessDrivers reconstructed holdout must be frozen after its cutoff")
            artifact_hash = holdout.get("forecastArtifactSha256")
            if not (isinstance(artifact_hash, str) and HEX64_RE.fullmatch(artifact_hash)):
                errors.append("businessDrivers.holdout.forecastArtifactSha256 is invalid")
            if disposition == "reconstructed_point_in_time" and VALIDATION_OVERCLAIM_RE.search(
                str(holdout.get("validationClaim", ""))
            ):
                errors.append("one reconstructed holdout cannot claim the model is validated")
            if cutoff:
                for source_id in forecast_source_ids:
                    published = _parse_date(source_by_id.get(source_id, {}).get("publishedAt"))
                    if published and published > cutoff:
                        errors.append(f"businessDrivers holdout forecast source {source_id} is post-cutoff leakage")
                for source_id in actual_source_ids:
                    published = _parse_date(source_by_id.get(source_id, {}).get("publishedAt"))
                    if published and published <= cutoff:
                        errors.append(f"businessDrivers holdout actual source {source_id} is not post-cutoff evidence")
            if not rows:
                errors.append("businessDrivers completed holdout rows must be non-empty")
            forecasts: list[float] = []
            actuals: list[float] = []
            row_errors: list[float] = []
            row_metric_ids: set[str] = set()
            for index, row in enumerate(rows):
                path = f"businessDrivers.holdout.rows[{index}]"
                if not isinstance(row, dict):
                    errors.append(f"{path} must be an object")
                    continue
                _check_keys(
                    row,
                    {"metricId", "label", "forecast", "actual", "error", "errorPct", "forecastSourceIds", "actualSourceIds"},
                    path,
                    errors,
                )
                metric_id = row.get("metricId")
                if metric_id not in series_by_id:
                    errors.append(f"{path}.metricId does not resolve to forecastSeries")
                elif metric_id in row_metric_ids:
                    errors.append(f"businessDrivers.holdout.rows duplicates {metric_id}")
                else:
                    row_metric_ids.add(metric_id)
                if not _nonblank(row.get("label")):
                    errors.append(f"{path}.label must be nonblank")
                row_forecast_sources = _ids(
                    row.get("forecastSourceIds"),
                    path=f"{path}.forecastSourceIds",
                    errors=errors,
                    lookup=source_by_id,
                )
                row_actual_sources = _ids(
                    row.get("actualSourceIds"),
                    path=f"{path}.actualSourceIds",
                    errors=errors,
                    lookup=source_by_id,
                )
                if not set(row_forecast_sources) <= set(forecast_source_ids):
                    errors.append(f"{path}.forecastSourceIds escapes the frozen forecast set")
                if not set(row_actual_sources) <= set(actual_source_ids):
                    errors.append(f"{path}.actualSourceIds escapes the actual set")
                forecast = row.get("forecast")
                actual = row.get("actual")
                if not _number(forecast) or not _number(actual) or float(actual) == 0:
                    errors.append(f"{path}.forecast must be finite and actual must be finite and nonzero")
                    continue
                forecast_float = float(forecast)
                actual_float = float(actual)
                error = forecast_float - actual_float
                error_pct = error / actual_float
                if not _close(row.get("error"), error):
                    errors.append(f"{path}.error does not recalculate")
                if not _close(row.get("errorPct"), error_pct):
                    errors.append(f"{path}.errorPct does not recalculate")
                forecasts.append(forecast_float)
                actuals.append(actual_float)
                row_errors.append(error)
            metrics = holdout.get("metrics")
            if not isinstance(metrics, dict):
                errors.append("businessDrivers completed holdout metrics must be an object")
            elif rows and len(forecasts) == len(rows):
                _check_keys(
                    metrics,
                    {"totalForecast", "totalActual", "totalErrorPct", "componentWape", "offsettingErrorGap"},
                    "businessDrivers.holdout.metrics",
                    errors,
                )
                total_forecast = sum(forecasts)
                total_actual = sum(actuals)
                denominator = sum(abs(item) for item in actuals)
                total_error_pct = (total_forecast - total_actual) / total_actual
                component_wape = sum(abs(item) for item in row_errors) / denominator
                offsetting_gap = component_wape - abs(total_error_pct)
                for field, expected in (
                    ("totalForecast", total_forecast),
                    ("totalActual", total_actual),
                    ("totalErrorPct", total_error_pct),
                    ("componentWape", component_wape),
                    ("offsettingErrorGap", offsetting_gap),
                ):
                    if not _close(metrics.get(field), expected):
                        errors.append(f"businessDrivers.holdout.metrics.{field} does not recalculate")

    handoff = value.get("investmentHandoff")
    if not isinstance(handoff, dict):
        errors.append("businessDrivers.investmentHandoff must be an object")
    else:
        _check_keys(
            handoff,
            {"headlineMetrics", "boundary"},
            "businessDrivers.investmentHandoff",
            errors,
        )
        headline_metrics = handoff.get("headlineMetrics")
        if not isinstance(headline_metrics, list) or not headline_metrics:
            errors.append("businessDrivers.investmentHandoff.headlineMetrics must be non-empty")
            headline_metrics = []
        for index, metric in enumerate(headline_metrics):
            path = f"businessDrivers.investmentHandoff.headlineMetrics[{index}]"
            if not isinstance(metric, dict):
                errors.append(f"{path} must be an object")
                continue
            _check_keys(
                metric,
                {"metricId", "label", "value", "unit", "period", "interpretation"},
                path,
                errors,
            )
            metric_id = metric.get("metricId")
            forecast_metric = series_by_id.get(metric_id)
            kpi_metric = kpi_by_id.get(metric_id)
            if forecast_metric is None and kpi_metric is None:
                errors.append(f"{path}.metricId is unresolved")
            for field in ("label", "unit", "interpretation"):
                if not _nonblank(metric.get(field)):
                    errors.append(f"{path}.{field} must be nonblank")
            if not _number(metric.get("value")):
                errors.append(f"{path}.value must be a finite number")
            if forecast_metric:
                period = metric.get("period")
                if period not in period_set:
                    errors.append(f"{path}.period is not in forecastPeriods")
                else:
                    values = forecast_metric.get("values", [])
                    index_in_periods = periods.index(period)
                    if index_in_periods < len(values) and not _close(metric.get("value"), values[index_in_periods]):
                        errors.append(f"{path}.value differs from forecastSeries")
                if metric.get("unit") != forecast_metric.get("unit"):
                    errors.append(f"{path}.unit differs from forecastSeries")
            elif kpi_metric:
                if metric.get("period") != kpi_metric.get("period"):
                    errors.append(f"{path}.period differs from KPI")
                if not _close(metric.get("value"), kpi_metric.get("value")):
                    errors.append(f"{path}.value differs from KPI")
                if metric.get("unit") != kpi_metric.get("unit"):
                    errors.append(f"{path}.unit differs from KPI")
        boundary = handoff.get("boundary")
        if not isinstance(boundary, dict):
            errors.append("businessDrivers.investmentHandoff.boundary must be an object")
        else:
            _check_keys(
                boundary,
                {"headline", "detail", "investmentImplication", "sourceIds", "driverIds", "contextClaimIds", "decisionBridgeIds"},
                "businessDrivers.investmentHandoff.boundary",
                errors,
            )
            for field in ("headline", "detail", "investmentImplication"):
                if not _nonblank(boundary.get(field)):
                    errors.append(f"businessDrivers.investmentHandoff.boundary.{field} must be nonblank")
            _ids(
                boundary.get("sourceIds"),
                path="businessDrivers.investmentHandoff.boundary.sourceIds",
                errors=errors,
                lookup=source_by_id,
            )
            _ids(
                boundary.get("driverIds"),
                path="businessDrivers.investmentHandoff.boundary.driverIds",
                errors=errors,
                lookup=driver_by_id,
            )
            _ids(
                boundary.get("contextClaimIds"),
                path="businessDrivers.investmentHandoff.boundary.contextClaimIds",
                errors=errors,
                lookup=claim_by_id,
            )
            _ids(
                boundary.get("decisionBridgeIds"),
                path="businessDrivers.investmentHandoff.boundary.decisionBridgeIds",
                errors=errors,
                lookup=applied_memo_bridges,
            )

    checks = value.get("checks")
    check_names: set[str] = set()
    if not isinstance(checks, list) or not checks:
        errors.append("businessDrivers.checks must be a non-empty array")
        checks = []
    for index, check in enumerate(checks):
        path = f"businessDrivers.checks[{index}]"
        if not isinstance(check, dict):
            errors.append(f"{path} must be an object")
            continue
        _check_keys(check, {"check", "status", "detail"}, path, errors)
        name = check.get("check")
        if not _nonblank(name):
            errors.append(f"{path}.check must be nonblank")
        elif name in check_names:
            errors.append(f"businessDrivers.checks duplicates {name}")
        else:
            check_names.add(name)
        if check.get("status") != "OK":
            errors.append(f"{path}.status must be OK")
        if not _nonblank(check.get("detail")):
            errors.append(f"{path}.detail must be nonblank")

    return errors


def normalize_business_drivers(
    value: Any,
    *,
    sources: Iterable[Any] = (),
    context_claims: Iterable[Any] = (),
    context_bridges: Iterable[Any] = (),
    valuation_model: dict[str, Any] | None = None,
    decision: dict[str, Any] | None = None,
    research_date: str | None = None,
    packet_version: str | None = None,
) -> dict[str, Any]:
    """Copy and hash-bind V2, preserving historical V1 bytes."""

    if not isinstance(value, dict):
        raise BusinessDriversError("businessDrivers must be an object")
    out = copy.deepcopy(value)
    if out.get("modelVersion") == BUSINESS_DRIVERS_V2:
        supplied_hash = out.get("modelSha256")
        supplied_economic_hash = out.get("economicModelSha256")
        supplied_delivery_hash = out.get("deliveryBindingSha256")
        expected_hash = derive_business_drivers_sha256(out)
        if supplied_hash is not None and supplied_hash != expected_hash:
            raise BusinessDriversError(
                "businessDrivers.modelSha256 conflicts with deterministic payload hash"
            )
        out["modelSha256"] = expected_hash
        if _enhanced_contract_required(packet_version) or _uses_economic_hash(out):
            if (
                supplied_economic_hash is not None
                and supplied_economic_hash != expected_hash
            ):
                raise BusinessDriversError(
                    "businessDrivers.economicModelSha256 conflicts with deterministic payload hash"
                )
            out["economicModelSha256"] = expected_hash
            if "deliveryBinding" in out:
                expected_delivery_hash = derive_delivery_binding_sha256(out)
                if (
                    supplied_delivery_hash is not None
                    and supplied_delivery_hash != expected_delivery_hash
                ):
                    raise BusinessDriversError(
                        "businessDrivers.deliveryBindingSha256 conflicts with deterministic delivery hash"
                    )
                out["deliveryBindingSha256"] = expected_delivery_hash
    errors = validate_business_drivers(
        out,
        sources=sources,
        context_claims=context_claims,
        context_bridges=context_bridges,
        valuation_model=valuation_model,
        decision=decision,
        research_date=research_date,
        packet_version=packet_version,
    )
    if errors:
        raise BusinessDriversError("; ".join(errors))
    return out

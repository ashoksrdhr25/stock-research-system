#!/usr/bin/env python3
"""Deterministic V5 valuation with symmetric controlled capital claims.

V5 is additive to the frozen V4 policy.  It retains the same qualified-peer
forward-gross-profit-yield framework while representing convertible debt,
convertible preferred, and nonconvertible preferred through one source-backed
claim ledger for the subject and every peer.  The subject current price stays
outside the target inputs and cannot affect target construction.
"""

from __future__ import annotations

import copy
import math
from datetime import date
from typing import Any, Mapping

import preprofit_capital_intensive_scenario_policy as v4


POLICY_ID = v4.POLICY_ID
INPUT_SCHEMA_VERSION = "scenario-policy-input-v5"
OUTPUT_SCHEMA_VERSION = "scenario-policy-v5"
TARGET_BLOCK_SCHEMA_VERSION = "preprofit-capital-intensive-target-block-v2"
PEER_SET_SCHEMA_VERSION = "predeclared-peer-set-v2"
CAPITAL_CLAIM_SCHEMA_VERSION = "controlled-capital-claims-v1"
SHARE_COUNT_SCHEMA_VERSION = v4.SHARE_COUNT_SCHEMA_VERSION
METHOD_VERSION = (
    "qualified-peer-forward-gross-profit-yield-net-funding-"
    "capital-claims-18m-v2"
)
FORECAST_MODE = POLICY_ID
HORIZON_MONTHS = v4.HORIZON_MONTHS
SCENARIO_IDS = v4.SCENARIO_IDS
PROBABILITIES = v4.PROBABILITIES
SENSITIVITIES = v4.SENSITIVITIES
QUANTILE_METHOD = v4.QUANTILE_METHOD
SELECTION_RULE_VERSION = v4.SELECTION_RULE_VERSION
MAX_CLAIM_STALENESS_DAYS = 150
CLAIM_COVERAGE_BASIS = (
    "issuer_disclosed_convertible_and_preferred_claim_universe"
)
CONVERSION_SHARE_BASIS = (
    "maximum_contractual_listed_security_equivalent_shares"
)
CONVERTIBLE_PAYOFF_MODEL = "holder_max_senior_or_conversion"
FIXED_PAYOFF_MODEL = "fixed_senior_claim"
CONVERTIBLE_OFFSETS = frozenset({"none", "excluded_conservative"})
DISTRIBUTION_TREATMENTS = frozenset(
    {
        "none",
        "included_in_forward_operating_cash_flow",
        "additional_funding_outflow",
    }
)
CONVERTIBLE_CLAIM_TYPES = frozenset(
    {"convertible_debt", "convertible_preferred"}
)
CLAIM_TYPES = CONVERTIBLE_CLAIM_TYPES | {"nonconvertible_preferred"}
SOLVER_TOLERANCE = 1e-12


ControlledCapitalClaimsScenarioPolicyError = (
    v4.PreprofitCapitalIntensiveScenarioPolicyError
)
canonical_json_bytes = v4.canonical_json_bytes
canonical_sha256 = v4.canonical_sha256
_blocked = v4._blocked


def _numbers_equal(left: float, right: float) -> bool:
    return math.isclose(left, right, rel_tol=1e-12, abs_tol=1e-9)


def _normalize_subject_anchors(value: Any, as_of: str) -> dict[str, dict[str, Any]]:
    raw = v4._mapping(value, "targetInputs.anchors")
    specs = v4._subject_anchor_specs()
    v4._exact_keys(raw, set(specs), "targetInputs.anchors")
    anchors = {
        name: v4._normalize_evidence(
            raw[name], path=f"targetInputs.anchors.{name}", **spec
        )
        for name, spec in specs.items()
    }
    v4._validate_reported_dates(anchors, as_of, prefix="issuer")
    v4._validate_balance_dates(anchors, as_of, prefix="issuer")
    v4._validate_forward_dates(anchors, as_of, prefix="issuer")
    if anchors["ltmRevenue"]["value"] <= 0:
        raise _blocked("issuer LTM revenue must be positive")
    if not 0 < anchors["ltmGrossProfit"]["value"] <= anchors["ltmRevenue"]["value"]:
        raise _blocked(
            "issuer LTM gross profit must be positive and no greater than revenue"
        )
    if anchors["ltmOperatingIncome"]["value"] > 0:
        raise _blocked("issuer must have non-positive reported LTM operating income")
    if anchors["ltmCashCapex"]["value"] <= 0:
        raise _blocked("issuer LTM cash capex must be positive")
    if (
        anchors["ltmCashCapex"]["value"] / anchors["ltmRevenue"]["value"]
        < v4.MIN_CAPITAL_INTENSITY
    ):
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
    specs = copy.deepcopy(v4._peer_anchor_specs())
    specs["convertibleDebt"] = {
        "basis": "latest_reported_convertible_debt",
        "unit": "peer_currency_millions",
        "balance": True,
    }
    return specs


def _normalize_capital_claim_basis(
    value: Any,
    *,
    anchors: Mapping[str, Mapping[str, Any]],
    as_of: str,
    currency: str,
    path: str,
) -> dict[str, Any]:
    row = v4._mapping(value, path)
    v4._exact_keys(
        row,
        {"schemaVersion", "claimDate", "currency", "coverage", "claims"},
        path,
    )
    if row.get("schemaVersion") != CAPITAL_CLAIM_SCHEMA_VERSION:
        raise _blocked(
            f"{path}.schemaVersion must be {CAPITAL_CLAIM_SCHEMA_VERSION}"
        )
    if row.get("currency") != currency:
        raise _blocked(f"{path}.currency must be {currency}")
    claim_date = v4._iso_date(row.get("claimDate"), f"{path}.claimDate")
    staleness = (date.fromisoformat(as_of) - date.fromisoformat(claim_date)).days
    if not 0 <= staleness <= MAX_CLAIM_STALENESS_DAYS:
        raise _blocked(f"{path}.claimDate is post-as-of or stale")

    coverage_path = f"{path}.coverage"
    coverage = v4._mapping(row.get("coverage"), coverage_path)
    v4._exact_keys(
        coverage,
        {"status", "basis", "sourceIds", "primarySourceIds"},
        coverage_path,
    )
    if coverage.get("status") != "complete":
        raise _blocked(f"{coverage_path}.status must be complete")
    if coverage.get("basis") != CLAIM_COVERAGE_BASIS:
        raise _blocked(f"{coverage_path}.basis must be {CLAIM_COVERAGE_BASIS}")
    coverage_source_ids = v4._source_ids(
        coverage.get("sourceIds"), f"{coverage_path}.sourceIds"
    )
    coverage_primary_ids = v4._source_ids(
        coverage.get("primarySourceIds"), f"{coverage_path}.primarySourceIds"
    )
    if not set(coverage_primary_ids) <= set(coverage_source_ids):
        raise _blocked(
            f"{coverage_path}.primarySourceIds must be a subset of sourceIds"
        )
    anchor_primary_ids = set(anchors["convertibleDebt"]["primarySourceIds"]) | set(
        anchors["preferredEquity"]["primarySourceIds"]
    )
    if not anchor_primary_ids <= set(coverage_primary_ids):
        raise _blocked(
            f"{coverage_path} must retain the primary evidence for both reported anchors"
        )

    raw_claims = row.get("claims")
    if not isinstance(raw_claims, list):
        raise _blocked(f"{path}.claims must be an array")
    claims: list[dict[str, Any]] = []
    claim_ids: set[str] = set()
    expected_fields = {
        "claimId",
        "claimType",
        "includedInAnchor",
        "anchorValue",
        "seniorClaimValue",
        "maximumConversionShares",
        "payoffModel",
        "conversionShareBasis",
        "offsetDisposition",
        "horizonCashDistributions",
        "distributionTreatment",
        "sourceIds",
        "primarySourceIds",
    }
    for index, raw_claim in enumerate(raw_claims):
        claim_path = f"{path}.claims[{index}]"
        claim = v4._mapping(raw_claim, claim_path)
        v4._exact_keys(claim, expected_fields, claim_path)
        claim_id = v4._nonblank(claim.get("claimId"), f"{claim_path}.claimId")
        if claim_id in claim_ids:
            raise _blocked(f"{claim_path}.claimId duplicates {claim_id}")
        claim_type = v4._nonblank(
            claim.get("claimType"), f"{claim_path}.claimType"
        )
        if claim_type not in CLAIM_TYPES:
            raise _blocked(f"{claim_path}.claimType is unsupported")
        expected_anchor = (
            "totalDebt" if claim_type == "convertible_debt" else "preferredEquity"
        )
        if claim.get("includedInAnchor") != expected_anchor:
            raise _blocked(
                f"{claim_path}.includedInAnchor must be {expected_anchor}"
            )
        anchor_value = v4._finite(
            claim.get("anchorValue"), f"{claim_path}.anchorValue"
        )
        senior_value = v4._finite(
            claim.get("seniorClaimValue"), f"{claim_path}.seniorClaimValue"
        )
        maximum_shares = v4._finite(
            claim.get("maximumConversionShares"),
            f"{claim_path}.maximumConversionShares",
        )
        distributions = v4._finite(
            claim.get("horizonCashDistributions"),
            f"{claim_path}.horizonCashDistributions",
        )
        if anchor_value <= 0 or senior_value <= 0:
            raise _blocked(
                f"{claim_path} anchorValue and seniorClaimValue must be positive"
            )
        if distributions < 0:
            raise _blocked(
                f"{claim_path}.horizonCashDistributions cannot be negative"
            )
        treatment = v4._nonblank(
            claim.get("distributionTreatment"),
            f"{claim_path}.distributionTreatment",
        )
        if treatment not in DISTRIBUTION_TREATMENTS:
            raise _blocked(f"{claim_path}.distributionTreatment is unsupported")
        if (distributions == 0) != (treatment == "none"):
            raise _blocked(
                f"{claim_path} distributions are zero exactly when treatment is none"
            )
        if claim_type in CONVERTIBLE_CLAIM_TYPES:
            if maximum_shares <= 0:
                raise _blocked(
                    f"{claim_path}.maximumConversionShares must be positive"
                )
            if claim.get("payoffModel") != CONVERTIBLE_PAYOFF_MODEL:
                raise _blocked(
                    f"{claim_path}.payoffModel must be {CONVERTIBLE_PAYOFF_MODEL}"
                )
            if claim.get("conversionShareBasis") != CONVERSION_SHARE_BASIS:
                raise _blocked(
                    f"{claim_path}.conversionShareBasis must be {CONVERSION_SHARE_BASIS}"
                )
            if claim.get("offsetDisposition") not in CONVERTIBLE_OFFSETS:
                raise _blocked(
                    f"{claim_path}.offsetDisposition must be none or excluded_conservative"
                )
        else:
            if maximum_shares != 0:
                raise _blocked(
                    f"{claim_path}.maximumConversionShares must be zero"
                )
            if claim.get("payoffModel") != FIXED_PAYOFF_MODEL:
                raise _blocked(
                    f"{claim_path}.payoffModel must be {FIXED_PAYOFF_MODEL}"
                )
            if claim.get("conversionShareBasis") != "not_applicable":
                raise _blocked(
                    f"{claim_path}.conversionShareBasis must be not_applicable"
                )
            if claim.get("offsetDisposition") != "not_applicable":
                raise _blocked(
                    f"{claim_path}.offsetDisposition must be not_applicable"
                )
        source_ids = v4._source_ids(
            claim.get("sourceIds"), f"{claim_path}.sourceIds"
        )
        primary_ids = v4._source_ids(
            claim.get("primarySourceIds"), f"{claim_path}.primarySourceIds"
        )
        if not set(primary_ids) <= set(source_ids):
            raise _blocked(
                f"{claim_path}.primarySourceIds must be a subset of sourceIds"
            )
        anchor_primary_ids = set(anchors[expected_anchor]["primarySourceIds"])
        if not anchor_primary_ids & set(primary_ids):
            raise _blocked(
                f"{claim_path} must retain primary evidence for its reported anchor"
            )
        claim_ids.add(claim_id)
        claims.append(
            {
                "claimId": claim_id,
                "claimType": claim_type,
                "includedInAnchor": expected_anchor,
                "anchorValue": anchor_value,
                "seniorClaimValue": senior_value,
                "maximumConversionShares": maximum_shares,
                "payoffModel": claim.get("payoffModel"),
                "conversionShareBasis": claim.get("conversionShareBasis"),
                "offsetDisposition": claim.get("offsetDisposition"),
                "horizonCashDistributions": distributions,
                "distributionTreatment": treatment,
                "sourceIds": source_ids,
                "primarySourceIds": primary_ids,
            }
        )
    claims.sort(key=lambda item: item["claimId"])
    convertible_debt = sum(
        claim["anchorValue"]
        for claim in claims
        if claim["claimType"] == "convertible_debt"
    )
    preferred = sum(
        claim["anchorValue"]
        for claim in claims
        if claim["claimType"] in {"convertible_preferred", "nonconvertible_preferred"}
    )
    if not _numbers_equal(convertible_debt, anchors["convertibleDebt"]["value"]):
        raise _blocked(
            f"{path} convertible-debt claims do not reconcile to convertibleDebt"
        )
    if not _numbers_equal(preferred, anchors["preferredEquity"]["value"]):
        raise _blocked(
            f"{path} preferred claims do not reconcile to preferredEquity"
        )
    if anchors["convertibleDebt"]["value"] > anchors["totalDebt"]["value"]:
        raise _blocked(f"{path} convertibleDebt cannot exceed totalDebt")
    return {
        "schemaVersion": CAPITAL_CLAIM_SCHEMA_VERSION,
        "claimDate": claim_date,
        "currency": currency,
        "coverage": {
            "status": "complete",
            "basis": CLAIM_COVERAGE_BASIS,
            "sourceIds": coverage_source_ids,
            "primarySourceIds": coverage_primary_ids,
        },
        "claims": claims,
    }


def _validate_claim_id_separation(
    share_count_basis: Mapping[str, Any],
    capital_claim_basis: Mapping[str, Any],
    contingent_effects: list[dict[str, Any]] | None = None,
    *,
    path: str,
) -> None:
    ordinary_ids = {
        claim["claimId"] for claim in share_count_basis["ordinaryDilutiveClaims"]
    }
    capital_ids = {claim["claimId"] for claim in capital_claim_basis["claims"]}
    contingent_ids = {
        effect["claimId"] for effect in (contingent_effects or [])
    }
    overlap = sorted(
        (ordinary_ids & capital_ids)
        | (ordinary_ids & contingent_ids)
        | (capital_ids & contingent_ids)
    )
    if overlap:
        raise _blocked(f"{path} reuses claim IDs across claim ledgers {overlap}")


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
    row = v4._mapping(value, path)
    specs = _peer_anchor_specs()
    identity_fields = {
        "peerId",
        "ultimateParentId",
        "ticker",
        "currency",
        "purePlay",
        "archetypeCode",
        "shareCountBasis",
        "capitalClaimBasis",
        "sourceIds",
    }
    v4._exact_keys(row, identity_fields | set(specs), path)
    peer_id = v4._nonblank(row.get("peerId"), f"{path}.peerId")
    ticker = v4._nonblank(row.get("ticker"), f"{path}.ticker", uppercase=True)
    if ticker == issuer_ticker:
        raise _blocked(f"{path} cannot contain the issuer")
    parent = v4._nonblank(
        row.get("ultimateParentId"), f"{path}.ultimateParentId", uppercase=True
    )
    if parent == issuer_ultimate_parent_id:
        raise _blocked(
            f"{path} cannot contain the issuer's ultimate parent or another listing of it"
        )
    currency = v4._nonblank(row.get("currency"), f"{path}.currency", uppercase=True)
    if len(currency) != 3 or not currency.isalpha():
        raise _blocked(f"{path}.currency must be a three-letter ISO currency")
    if row.get("purePlay") is not True:
        raise _blocked(f"{path}.purePlay must be true")
    if row.get("archetypeCode") != archetype:
        raise _blocked(f"{path}.archetypeCode conflicts with the predeclared selection")
    anchors = {
        name: v4._normalize_evidence(row[name], path=f"{path}.{name}", **spec)
        for name, spec in specs.items()
    }
    v4._validate_reported_dates(
        anchors,
        as_of,
        prefix=f"peer {peer_id}",
        names=("ltmRevenue", "ltmCashCapex"),
    )
    v4._validate_balance_dates(
        anchors,
        as_of,
        prefix=f"peer {peer_id}",
        names=(
            "cashAndEquivalents",
            "totalDebt",
            "convertibleDebt",
            "leaseLiabilities",
            "preferredEquity",
            "nonControllingInterests",
            "basicSharesOutstanding",
        ),
    )
    v4._validate_forward_dates(
        anchors,
        as_of,
        prefix=f"peer {peer_id}",
        subject_horizon=subject_horizon,
        names=("forwardRevenue", "forwardGrossMargin"),
    )
    market_staleness = (
        date.fromisoformat(as_of)
        - date.fromisoformat(anchors["currentPrice"]["observedAt"])
    ).days
    if not 0 <= market_staleness <= 7:
        raise _blocked(f"peer {peer_id} market close is post-as-of or stale")
    if anchors["currentPrice"]["value"] <= 0:
        raise _blocked(f"peer {peer_id} price must be positive")
    if anchors["ltmRevenue"]["value"] <= 0 or anchors["ltmCashCapex"]["value"] <= 0:
        raise _blocked(f"peer {peer_id} LTM revenue and cash capex must be positive")
    if (
        anchors["ltmCashCapex"]["value"] / anchors["ltmRevenue"]["value"]
        < v4.MIN_CAPITAL_INTENSITY
    ):
        raise _blocked(
            f"peer {peer_id} does not meet the 20% cash-capex intensity gate"
        )
    for name in (
        "cashAndEquivalents",
        "totalDebt",
        "convertibleDebt",
        "leaseLiabilities",
        "preferredEquity",
        "nonControllingInterests",
    ):
        if anchors[name]["value"] < 0:
            raise _blocked(f"peer {peer_id} {name} cannot be negative")
    if anchors["convertibleDebt"]["value"] > anchors["totalDebt"]["value"]:
        raise _blocked(f"peer {peer_id} convertibleDebt cannot exceed totalDebt")
    forward_revenue = anchors["forwardRevenue"]["value"]
    if (
        forward_revenue <= 0
        or not 0.50 <= forward_revenue / anchors["ltmRevenue"]["value"] <= 5.00
    ):
        raise _blocked(f"peer {peer_id} forward revenue is invalid")
    if not 0.05 <= anchors["forwardGrossMargin"]["value"] <= 0.80:
        raise _blocked(f"peer {peer_id} forward gross margin is invalid")
    share_count_basis = v4._normalize_share_count_basis(
        row.get("shareCountBasis"), as_of
    )
    basic_anchor = anchors["basicSharesOutstanding"]
    basic_claim = share_count_basis["basicSharesOutstanding"]
    if not _numbers_equal(basic_anchor["value"], basic_claim["value"]):
        raise _blocked(
            f"peer {peer_id} point-in-time basic shares do not reconcile to the reported anchor"
        )
    if basic_anchor["balanceSheetDate"] != share_count_basis["shareCountDate"]:
        raise _blocked(
            f"peer {peer_id} basic-share anchor date conflicts with shareCountDate"
        )
    if (
        basic_anchor["sourceIds"] != basic_claim["sourceIds"]
        or basic_anchor["primarySourceIds"] != basic_claim["primarySourceIds"]
    ):
        raise _blocked(
            f"peer {peer_id} same-value basic-share evidence drifts across ledgers"
        )
    capital_claim_basis = _normalize_capital_claim_basis(
        row.get("capitalClaimBasis"),
        anchors=anchors,
        as_of=as_of,
        currency=currency,
        path=f"{path}.capitalClaimBasis",
    )
    _validate_claim_id_separation(
        share_count_basis,
        capital_claim_basis,
        path=f"peer {peer_id}",
    )
    return {
        "peerId": peer_id,
        "ultimateParentId": parent,
        "ticker": ticker,
        "currency": currency,
        "purePlay": True,
        "archetypeCode": archetype,
        **anchors,
        "shareCountBasis": share_count_basis,
        "capitalClaimBasis": capital_claim_basis,
        "sourceIds": v4._source_ids(row.get("sourceIds"), f"{path}.sourceIds"),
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
    row = v4._mapping(value, path)
    v4._exact_keys(
        row,
        {
            "schemaVersion",
            "selection",
            "selectionSha256",
            "observationsFrozenAt",
            "observations",
        },
        path,
    )
    if row.get("schemaVersion") != PEER_SET_SCHEMA_VERSION:
        raise _blocked(f"{path}.schemaVersion must be {PEER_SET_SCHEMA_VERSION}")
    selection = v4._mapping(row.get("selection"), f"{path}.selection")
    v4._exact_keys(
        selection,
        {
            "peerSetId",
            "archetypeCode",
            "selectionRuleVersion",
            "frozenAt",
            "selectedPeerIds",
            "sourceIds",
        },
        f"{path}.selection",
    )
    if selection.get("selectionRuleVersion") != SELECTION_RULE_VERSION:
        raise _blocked(f"{path}.selection.selectionRuleVersion is unsupported")
    selected_ids = selection.get("selectedPeerIds")
    if (
        not isinstance(selected_ids, list)
        or not v4.MIN_PEERS <= len(selected_ids) <= v4.MAX_PEERS
    ):
        raise _blocked(f"{path} must predeclare {v4.MIN_PEERS}-{v4.MAX_PEERS} peers")
    normalized_ids = sorted(
        v4._nonblank(peer_id, f"{path}.selection.selectedPeerIds[{index}]")
        for index, peer_id in enumerate(selected_ids)
    )
    if len(set(normalized_ids)) != len(normalized_ids):
        raise _blocked(f"{path}.selection.selectedPeerIds contains duplicates")
    normalized_selection = {
        "peerSetId": v4._nonblank(
            selection.get("peerSetId"), f"{path}.selection.peerSetId"
        ),
        "archetypeCode": v4._nonblank(
            selection.get("archetypeCode"), f"{path}.selection.archetypeCode"
        ),
        "selectionRuleVersion": SELECTION_RULE_VERSION,
        "frozenAt": v4._iso_date(
            selection.get("frozenAt"), f"{path}.selection.frozenAt"
        ),
        "selectedPeerIds": normalized_ids,
        "sourceIds": v4._source_ids(
            selection.get("sourceIds"), f"{path}.selection.sourceIds"
        ),
    }
    selection_hash = canonical_sha256(normalized_selection)
    if row.get("selectionSha256") != selection_hash:
        raise _blocked(f"{path}.selectionSha256 does not match the frozen selection")
    frozen = normalized_selection["frozenAt"]
    observations_frozen = v4._iso_date(
        row.get("observationsFrozenAt"), f"{path}.observationsFrozenAt"
    )
    if not frozen < observations_frozen <= as_of:
        raise _blocked(f"{path} selection and observation freeze dates are invalid")
    raw_observations = row.get("observations")
    if not isinstance(raw_observations, list):
        raise _blocked(f"{path}.observations must be an array")
    observations = [
        _normalize_peer_observation(
            observation,
            index=index,
            as_of=as_of,
            issuer_ticker=issuer_ticker,
            issuer_ultimate_parent_id=issuer_ultimate_parent_id,
            archetype=normalized_selection["archetypeCode"],
            subject_horizon=subject_horizon,
        )
        for index, observation in enumerate(raw_observations)
    ]
    observations.sort(key=lambda item: item["peerId"])
    if [item["peerId"] for item in observations] != normalized_ids:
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
        "selectionSha256": selection_hash,
        "observationsFrozenAt": observations_frozen,
        "observations": observations,
    }


def _source_date(source: Mapping[str, Any], source_id: str) -> date:
    raw_date = source.get("publishedAt", source.get("date"))
    try:
        return date.fromisoformat(str(raw_date)[:10])
    except (TypeError, ValueError) as exc:
        raise _blocked(f"source {source_id} has no valid published date") from exc


def _validate_extended_source_ledger(
    target_inputs: Mapping[str, Any],
    sources: list[dict[str, Any]] | None,
) -> None:
    if sources is None:
        return
    source_by_id: dict[str, Mapping[str, Any]] = {}
    for index, source in enumerate(sources):
        if not isinstance(source, Mapping):
            raise _blocked(f"sources[{index}] must be an object")
        source_id = v4._nonblank(source.get("id"), f"sources[{index}].id")
        if source_id in source_by_id:
            raise _blocked(f"sources contains duplicate ID {source_id}")
        source_by_id[source_id] = source
    as_of = date.fromisoformat(target_inputs["asOfDate"])
    entity_rows = [
        (
            "issuer",
            target_inputs["shareCountBasis"],
            target_inputs["capitalClaimBasis"],
            target_inputs["anchors"]["convertibleDebt"],
        )
    ]
    entity_rows.extend(
        (
            f"peer {peer['peerId']}",
            peer["shareCountBasis"],
            peer["capitalClaimBasis"],
            peer["convertibleDebt"],
        )
        for peer in target_inputs["peerSet"]["observations"]
    )
    for label, share_basis, capital_basis, convertible_anchor in entity_rows:
        records = [
            convertible_anchor,
            share_basis["basicSharesOutstanding"],
            *share_basis["ordinaryDilutiveClaims"],
            share_basis["coverage"],
            capital_basis["coverage"],
            *capital_basis["claims"],
        ]
        for record in records:
            for source_id in record.get("sourceIds", []):
                source = source_by_id.get(source_id)
                if source is None:
                    raise _blocked(f"unresolved source {source_id}")
                if _source_date(source, source_id) > as_of:
                    raise _blocked(f"source {source_id} is post-as-of")
            for source_id in record.get("primarySourceIds", []):
                source = source_by_id.get(source_id)
                if source is None:
                    raise _blocked(f"unresolved primary source {source_id}")
                if (
                    source.get("primary") is not True
                    and source.get("authority") not in v4.PRIMARY_AUTHORITIES
                ):
                    raise _blocked(f"source {source_id} is not primary")
        share_date = date.fromisoformat(share_basis["shareCountDate"])
        for record in [
            share_basis["basicSharesOutstanding"],
            *share_basis["ordinaryDilutiveClaims"],
            share_basis["coverage"],
        ]:
            for source_id in record["sourceIds"]:
                if _source_date(source_by_id[source_id], source_id) < share_date:
                    raise _blocked(
                        f"{label} share-count source {source_id} predates shareCountDate"
                    )
        claim_date = date.fromisoformat(capital_basis["claimDate"])
        for source_id in capital_basis["coverage"]["sourceIds"]:
            source = source_by_id[source_id]
            if (
                source.get("primary") is not True
                and source.get("authority") not in v4.PRIMARY_AUTHORITIES
            ):
                raise _blocked(
                    f"{label} capital-claim coverage source {source_id} is not primary"
                )
            if _source_date(source, source_id) < claim_date:
                raise _blocked(
                    f"{label} capital-claim coverage source {source_id} predates claimDate"
                )


def _normalize_target_inputs(
    value: Any, *, sources: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    row = v4._mapping(value, "targetInputs")
    v4._exact_keys(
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
            "capitalClaimBasis",
            "peerSet",
            "contingentDilutionEffects",
        },
        "targetInputs",
    )
    ticker = v4._nonblank(row.get("ticker"), "targetInputs.ticker", uppercase=True)
    if len(ticker) > 12:
        raise _blocked("targetInputs.ticker is invalid")
    instrument_id = v4._nonblank(
        row.get("instrumentId"), "targetInputs.instrumentId"
    )
    identity_raw = v4._mapping(
        row.get("issuerIdentity"), "targetInputs.issuerIdentity"
    )
    v4._exact_keys(
        identity_raw,
        {"ultimateParentId", "sourceIds", "primarySourceIds"},
        "targetInputs.issuerIdentity",
    )
    identity_source_ids = v4._source_ids(
        identity_raw.get("sourceIds"), "targetInputs.issuerIdentity.sourceIds"
    )
    identity_primary_ids = v4._source_ids(
        identity_raw.get("primarySourceIds"),
        "targetInputs.issuerIdentity.primarySourceIds",
    )
    if not set(identity_primary_ids) <= set(identity_source_ids):
        raise _blocked(
            "targetInputs.issuerIdentity.primarySourceIds must be a subset of sourceIds"
        )
    identity = {
        "ultimateParentId": v4._nonblank(
            identity_raw.get("ultimateParentId"),
            "targetInputs.issuerIdentity.ultimateParentId",
            uppercase=True,
        ),
        "sourceIds": identity_source_ids,
        "primarySourceIds": identity_primary_ids,
    }
    as_of = v4._iso_date(row.get("asOfDate"), "targetInputs.asOfDate")
    if row.get("horizonMonths") != HORIZON_MONTHS:
        raise _blocked(f"targetInputs.horizonMonths must be {HORIZON_MONTHS}")
    if row.get("valuationCurrency") != "USD":
        raise _blocked("targetInputs.valuationCurrency must be USD")
    anchors = _normalize_subject_anchors(row.get("anchors"), as_of)
    share_count_basis = v4._normalize_share_count_basis(
        row.get("shareCountBasis"), as_of
    )
    capital_claim_basis = _normalize_capital_claim_basis(
        row.get("capitalClaimBasis"),
        anchors=anchors,
        as_of=as_of,
        currency="USD",
        path="targetInputs.capitalClaimBasis",
    )
    contingent_effects = v4._normalize_contingent_dilution(
        row.get("contingentDilutionEffects")
    )
    _validate_claim_id_separation(
        share_count_basis,
        capital_claim_basis,
        contingent_effects,
        path="issuer",
    )
    normalized = {
        "ticker": ticker,
        "instrumentId": instrument_id,
        "issuerIdentity": identity,
        "asOfDate": as_of,
        "horizonMonths": HORIZON_MONTHS,
        "valuationCurrency": "USD",
        "predecessorPolicyAttempts": v4._normalize_predecessor_attempts(
            row.get("predecessorPolicyAttempts")
        ),
        "anchors": anchors,
        "shareCountBasis": share_count_basis,
        "capitalClaimBasis": capital_claim_basis,
        "peerSet": _normalize_peer_set(
            row.get("peerSet"),
            as_of=as_of,
            issuer_ticker=ticker,
            issuer_ultimate_parent_id=identity["ultimateParentId"],
            subject_horizon=anchors["forwardRevenue"]["horizonEndDate"],
        ),
        "contingentDilutionEffects": contingent_effects,
    }
    v4._validate_source_ledger(normalized, sources)
    _validate_extended_source_ledger(normalized, sources)
    return normalized


def _base_diluted_shares(share_count_basis: Mapping[str, Any]) -> tuple[float, float, float]:
    basic = share_count_basis["basicSharesOutstanding"]["value"]
    ordinary = sum(
        claim["incrementalShares"]
        for claim in share_count_basis["ordinaryDilutiveClaims"]
    )
    total = basic + ordinary
    if total <= 0:
        raise _blocked("base diluted shares must be positive")
    return basic, ordinary, total


def _peer_distribution(peer_set: Mapping[str, Any]) -> dict[str, Any]:
    observations: list[dict[str, Any]] = []
    for peer in peer_set["observations"]:
        _, ordinary_shares, base_shares = _base_diluted_shares(
            peer["shareCountBasis"]
        )
        price = peer["currentPrice"]["value"]
        equity_value = price * base_shares
        straight_debt = peer["totalDebt"]["value"] - peer["convertibleDebt"]["value"]
        fixed_preferred = sum(
            claim["seniorClaimValue"]
            for claim in peer["capitalClaimBasis"]["claims"]
            if claim["claimType"] == "nonconvertible_preferred"
        )
        convertible_values: list[dict[str, Any]] = []
        for claim in peer["capitalClaimBasis"]["claims"]:
            if claim["claimType"] not in CONVERTIBLE_CLAIM_TYPES:
                continue
            as_converted_value = claim["maximumConversionShares"] * price
            senior_value = claim["seniorClaimValue"]
            settlement = (
                "as_converted"
                if as_converted_value >= senior_value
                else "senior_claim"
            )
            convertible_values.append(
                {
                    "claimId": claim["claimId"],
                    "claimType": claim["claimType"],
                    "settlement": settlement,
                    "conversionThreshold": senior_value
                    / claim["maximumConversionShares"],
                    "seniorClaimValue": senior_value,
                    "maximumConversionShares": claim["maximumConversionShares"],
                    "economicClaimValue": max(senior_value, as_converted_value),
                }
            )
        convertible_values.sort(key=lambda item: item["claimId"])
        convertible_total = sum(
            claim["economicClaimValue"] for claim in convertible_values
        )
        leases = peer["leaseLiabilities"]["value"]
        nci = peer["nonControllingInterests"]["value"]
        cash = peer["cashAndEquivalents"]["value"]
        enterprise_value = (
            equity_value
            + straight_debt
            + leases
            + nci
            + fixed_preferred
            + convertible_total
            - cash
        )
        forward_revenue = peer["forwardRevenue"]["value"]
        forward_margin = peer["forwardGrossMargin"]["value"]
        forward_gp = forward_revenue * forward_margin
        if enterprise_value <= 0 or forward_gp <= 0:
            raise _blocked(
                f"peer {peer['peerId']} has non-positive EV or forward gross profit"
            )
        forward_yield = forward_gp / enterprise_value
        if not 0.01 <= forward_yield <= 2.00:
            raise _blocked(
                f"peer {peer['peerId']} forward gross-profit yield is implausible"
            )
        observations.append(
            {
                "peerId": peer["peerId"],
                "ticker": peer["ticker"],
                "ultimateParentId": peer["ultimateParentId"],
                "basicSharesOutstanding": peer["shareCountBasis"]
                ["basicSharesOutstanding"]["value"],
                "ordinaryDilutiveShares": ordinary_shares,
                "baseDilutedShares": base_shares,
                "equityValueLocalCurrencyMillions": equity_value,
                "straightDebtLocalCurrencyMillions": straight_debt,
                "leaseLiabilitiesLocalCurrencyMillions": leases,
                "nonControllingInterestsLocalCurrencyMillions": nci,
                "fixedPreferredClaimsLocalCurrencyMillions": fixed_preferred,
                "convertibleCapitalClaimValues": convertible_values,
                "convertibleCapitalClaimValueLocalCurrencyMillions": convertible_total,
                "cashAndEquivalentsLocalCurrencyMillions": cash,
                "enterpriseValueLocalCurrencyMillions": enterprise_value,
                "forwardRevenueLocalCurrencyMillions": forward_revenue,
                "forwardGrossMargin": forward_margin,
                "forwardGrossProfitLocalCurrencyMillions": forward_gp,
                "forwardGrossProfitYield": forward_yield,
            }
        )
    yields = [item["forwardGrossProfitYield"] for item in observations]
    q25 = v4._nearest_rank(yields, 0.25)
    q50 = v4._nearest_rank(yields, 0.50)
    q75 = v4._nearest_rank(yields, 0.75)
    if q25 <= 0 or q75 / q25 > v4.MAX_YIELD_DISPERSION:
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


def _funding_bridge(
    anchors: Mapping[str, Mapping[str, Any]],
    capital_claim_basis: Mapping[str, Any],
) -> dict[str, float]:
    cash = anchors["cashAndEquivalents"]["value"]
    total_debt = anchors["totalDebt"]["value"]
    convertible_debt = anchors["convertibleDebt"]["value"]
    straight_debt = total_debt - convertible_debt
    leases = anchors["leaseLiabilities"]["value"]
    preferred_anchor = anchors["preferredEquity"]["value"]
    fixed_preferred = sum(
        claim["seniorClaimValue"]
        for claim in capital_claim_basis["claims"]
        if claim["claimType"] == "nonconvertible_preferred"
    )
    nci = anchors["nonControllingInterests"]["value"]
    additional_distributions = sum(
        claim["horizonCashDistributions"]
        for claim in capital_claim_basis["claims"]
        if claim["distributionTreatment"] == "additional_funding_outflow"
    )
    ltm_ocf = anchors["ltmOperatingCashFlow"]["value"]
    annualized_ocf = ltm_ocf * 1.5
    forward_ocf = anchors["forwardCumulativeOperatingCashFlow"]["value"]
    selected_ocf = min(0.0, annualized_ocf, forward_ocf)
    ltm_capex = anchors["ltmCashCapex"]["value"]
    annualized_capex = ltm_capex * 1.5
    forward_capex = anchors["forwardCumulativeCashCapex"]["value"]
    selected_capex = max(annualized_capex, forward_capex)
    claims_before_convertibles = straight_debt + leases + nci + fixed_preferred
    adjustment = (
        cash
        + selected_ocf
        - selected_capex
        - claims_before_convertibles
        - additional_distributions
    )
    return {
        "cashAndEquivalentsUsdMillions": cash,
        "totalDebtUsdMillions": total_debt,
        "convertibleDebtIncludedInTotalDebtUsdMillions": convertible_debt,
        "straightDebtUsdMillions": straight_debt,
        "leaseLiabilitiesUsdMillions": leases,
        "preferredEquityAnchorUsdMillions": preferred_anchor,
        "fixedPreferredClaimsUsdMillions": fixed_preferred,
        "nonControllingInterestsUsdMillions": nci,
        "claimsBeforeConvertibleSettlementUsdMillions": claims_before_convertibles,
        "additionalCapitalClaimDistributionsUsdMillions": additional_distributions,
        "ltmOperatingCashFlowUsdMillions": ltm_ocf,
        "annualizedLtmOperatingCashFlowUsdMillions": annualized_ocf,
        "forwardCumulativeOperatingCashFlowUsdMillions": forward_ocf,
        "selectedOperatingCashFlowUsdMillions": selected_ocf,
        "ltmCashCapexUsdMillions": ltm_capex,
        "annualizedLtmCashCapexUsdMillions": annualized_capex,
        "forwardCumulativeCashCapexUsdMillions": forward_capex,
        "selectedCashCapexUsdMillions": selected_capex,
        "commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions": adjustment,
    }


def _solve_common_equity_price(
    common_value_pool: float,
    base_diluted_shares: float,
    capital_claim_basis: Mapping[str, Any],
) -> tuple[float, list[dict[str, Any]], float]:
    claims = [
        claim
        for claim in capital_claim_basis["claims"]
        if claim["claimType"] in CONVERTIBLE_CLAIM_TYPES
    ]
    claims.sort(
        key=lambda claim: (
            claim["seniorClaimValue"] / claim["maximumConversionShares"],
            claim["claimId"],
        )
    )
    thresholds = sorted(
        {
            claim["seniorClaimValue"] / claim["maximumConversionShares"]
            for claim in claims
        }
    )
    candidates: list[float] = []
    for converted_group_count in range(len(thresholds) + 1):
        converted_thresholds = set(thresholds[:converted_group_count])
        converted = [
            claim
            for claim in claims
            if claim["seniorClaimValue"] / claim["maximumConversionShares"]
            in converted_thresholds
        ]
        unconverted = [claim for claim in claims if claim not in converted]
        numerator = common_value_pool - sum(
            claim["seniorClaimValue"] for claim in unconverted
        )
        denominator = base_diluted_shares + sum(
            claim["maximumConversionShares"] for claim in converted
        )
        price = numerator / denominator
        if price <= 0:
            continue
        lower = thresholds[converted_group_count - 1] if converted_group_count else None
        upper = (
            thresholds[converted_group_count]
            if converted_group_count < len(thresholds)
            else None
        )
        lower_ok = lower is None or price >= lower - SOLVER_TOLERANCE
        upper_ok = upper is None or price < upper - SOLVER_TOLERANCE
        if lower_ok and upper_ok:
            candidates.append(price)
    if len(candidates) != 1:
        raise _blocked(
            "common-equity capital-claim equation has no unique consistent positive solution"
        )
    price = candidates[0]
    settlements: list[dict[str, Any]] = []
    incremental_shares = 0.0
    for claim in sorted(claims, key=lambda item: item["claimId"]):
        threshold = claim["seniorClaimValue"] / claim["maximumConversionShares"]
        as_converted = price >= threshold - SOLVER_TOLERANCE
        settlement = "as_converted" if as_converted else "senior_claim"
        if as_converted:
            incremental_shares += claim["maximumConversionShares"]
        settlements.append(
            {
                "claimId": claim["claimId"],
                "claimType": claim["claimType"],
                "settlement": settlement,
                "conversionThreshold": threshold,
                "seniorClaimValue": claim["seniorClaimValue"],
                "maximumConversionShares": claim["maximumConversionShares"],
                "economicClaimValue": max(
                    claim["seniorClaimValue"],
                    claim["maximumConversionShares"] * price,
                ),
            }
        )
    reconstructed = base_diluted_shares * price + sum(
        settlement["economicClaimValue"] for settlement in settlements
    )
    if not math.isclose(
        reconstructed,
        common_value_pool,
        rel_tol=1e-10,
        abs_tol=1e-8,
    ):
        raise _blocked("common-equity capital-claim solution does not reconstruct")
    return price, settlements, incremental_shares


def _build_target_block_from_normalized(
    target_inputs: Mapping[str, Any]
) -> dict[str, Any]:
    anchors = target_inputs["anchors"]
    distribution = _peer_distribution(target_inputs["peerSet"])
    funding = _funding_bridge(anchors, target_inputs["capitalClaimBasis"])
    ltm_revenue = anchors["ltmRevenue"]["value"]
    forward_revenue = anchors["forwardRevenue"]["value"]
    forward_margin = anchors["forwardGrossMargin"]["value"]
    basic_shares, ordinary_shares, base_shares = _base_diluted_shares(
        target_inputs["shareCountBasis"]
    )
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
        common_pool = (
            enterprise_value
            + funding[
                "commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions"
            ]
        )
        if common_pool <= 0:
            raise _blocked(
                f"{scenario_id} common-value pool is non-positive after the conservative funding bridge"
            )
        pre_contingent, settlements, incremental_convertible = (
            _solve_common_equity_price(
                common_pool,
                base_shares,
                target_inputs["capitalClaimBasis"],
            )
        )
        post_conversion_shares = base_shares + incremental_convertible
        convertible_factor = base_shares / post_conversion_shares
        applicable_effects = [
            copy.deepcopy(effect)
            for effect in target_inputs["contingentDilutionEffects"]
            if scenario_id in effect["scenarioIds"]
        ]
        effect_ids = [effect["effectId"] for effect in applicable_effects]
        if len(effect_ids) != len(set(effect_ids)):
            raise _blocked(f"{scenario_id} contingent dilution duplicates an effect")
        incremental_contingent = sum(
            effect["incrementalShares"] for effect in applicable_effects
        )
        diluted_shares = post_conversion_shares + incremental_contingent
        if diluted_shares <= 0:
            raise _blocked(f"{scenario_id} diluted shares must be positive")
        contingent_factor = post_conversion_shares / diluted_shares
        dilution_factor = base_shares / diluted_shares
        target = pre_contingent * contingent_factor
        if target <= 0:
            raise _blocked(f"{scenario_id} target price must be positive")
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
                "commonValuePoolAdjustmentBeforeConvertibleClaims": funding[
                    "commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions"
                ],
                "commonValuePoolBeforeConvertibleClaims": common_pool,
                "baseDilutedShares": base_shares,
                "incrementalConvertibleShares": incremental_convertible,
                "postConversionShares": post_conversion_shares,
                "convertibleDilutionFactor": convertible_factor,
                "capitalClaimSettlements": settlements,
                "preContingentTargetPrice": pre_contingent,
                "applicableContingentDilutionEffectIds": effect_ids,
                "applicableContingentDilutionEffects": applicable_effects,
                "incrementalContingentShares": incremental_contingent,
                "dilutedShares": diluted_shares,
                "contingentDilutionFactor": contingent_factor,
                "dilutionFactor": dilution_factor,
                "targetPrice": target,
            }
        )
    derived = {
        "ltmGrossMargin": anchors["ltmGrossProfit"]["value"] / ltm_revenue,
        "capitalIntensity": anchors["ltmCashCapex"]["value"] / ltm_revenue,
        "forwardRevenueToLtm": forward_revenue / ltm_revenue,
        "peerCount": distribution["peerCount"],
        "basicSharesOutstanding": basic_shares,
        "ordinaryDilutiveShares": ordinary_shares,
        "baseDilutedShares": base_shares,
        "absoluteValuationIdentity": (
            "enterprise value = scenario forward gross profit / frozen peer forward gross-profit yield; "
            "common-value pool subtracts straight debt, leases, NCI, fixed preferred, cash capex, "
            "selected operating cash outflow, and additional claim distributions before solving "
            "base shares times price plus holder-max convertible claims; contingent dilution applies once afterward"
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
    """Build the price-independent V5 target block."""

    normalized = _normalize_target_inputs(target_inputs, sources=sources)
    return _build_target_block_from_normalized(normalized)


def _normalize_full_input(
    raw: Mapping[str, Any], *, sources: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    row = v4._mapping(raw, "scenario policy input")
    v4._exact_keys(
        row,
        {
            "schemaVersion",
            "policyId",
            "forecastMode",
            "targetInputs",
            "marketComparison",
        },
        "scenario policy input",
    )
    if row.get("schemaVersion") != INPUT_SCHEMA_VERSION:
        raise _blocked(f"schemaVersion must be {INPUT_SCHEMA_VERSION}")
    if row.get("policyId") != POLICY_ID:
        raise _blocked(f"policyId must be {POLICY_ID}")
    if row.get("forecastMode") != FORECAST_MODE:
        raise _blocked(f"forecastMode must be {FORECAST_MODE}")
    target_inputs = _normalize_target_inputs(row.get("targetInputs"), sources=sources)
    comparison = v4._mapping(row.get("marketComparison"), "marketComparison")
    v4._exact_keys(comparison, {"currentPrice"}, "marketComparison")
    current_price = v4._normalize_evidence(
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
    v4._validate_source_ledger(
        target_inputs, sources, extra_records=[current_price]
    )
    return {
        "schemaVersion": INPUT_SCHEMA_VERSION,
        "policyId": POLICY_ID,
        "forecastMode": FORECAST_MODE,
        "targetInputs": target_inputs,
        "marketComparison": {"currentPrice": current_price},
    }


def build_controlled_capital_claims_scenario_policy(
    raw: Mapping[str, Any],
    *,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the fail-closed V5 policy and attach comparison-only returns."""

    inputs = _normalize_full_input(raw, sources=sources)
    target_inputs = inputs["targetInputs"]
    target_block = _build_target_block_from_normalized(target_inputs)
    current_price = inputs["marketComparison"]["currentPrice"]["value"]
    scenarios = [
        {
            **copy.deepcopy(scenario),
            "return": scenario["targetPrice"] / current_price - 1,
        }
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


def validate_controlled_capital_claims_scenario_policy(
    policy: Any,
    *,
    sources: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Rebuild a V5 policy from its embedded inputs and report conflicts."""

    if not isinstance(policy, Mapping):
        return ["scenarioPolicy must be an object"]
    try:
        expected = build_controlled_capital_claims_scenario_policy(
            v4._mapping(policy.get("inputs"), "scenarioPolicy.inputs"),
            sources=sources,
        )
    except ControlledCapitalClaimsScenarioPolicyError as exc:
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


__all__ = [
    "CAPITAL_CLAIM_SCHEMA_VERSION",
    "ControlledCapitalClaimsScenarioPolicyError",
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
    "build_controlled_capital_claims_scenario_policy",
    "build_target_block",
    "canonical_json_bytes",
    "canonical_sha256",
    "validate_controlled_capital_claims_scenario_policy",
]

#!/usr/bin/env python3
"""Audit the stock-research XLSX package against one canonical packet.

The audit is intentionally low freedom and dependency free.  It reads the XLSX
ZIP/XML package directly, requires fixed cells and formulas, verifies formula
caches against canonical full-precision values, resolves styles/number formats,
and enforces exactly six finance checks on the Checks sheet.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import posixpath
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping
from xml.etree import ElementTree as ET

from canonical_packet import canonical_sha256
from decision_policy import DecisionPolicyError, derive_two_x_verdict, scenarios_by_id
from preprofit_capital_intensive_scenario_policy import (
    validate_preprofit_capital_intensive_scenario_policy,
)
from controlled_capital_claims_scenario_policy import (
    validate_controlled_capital_claims_scenario_policy,
)


SCHEMA_VERSION = "stock-research-workbook-audit-v1"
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
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
DOC_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
XML_NS = {"x": NS, "r": DOC_REL_NS, "p": REL_NS}
FORMULA_ERROR_RE = re.compile(r"#(?:REF!|DIV/0!|VALUE!|NAME\?|N/A|NUM!|NULL!)", re.I)
CELL_REF_RE = re.compile(r"^([A-Z]{1,3})([1-9][0-9]*)$")
FULL_PRECISION_TOLERANCE = 1e-12
CHECK_TOLERANCE = 1e-9

V4_SCENARIO_SCHEMA_VERSION = "scenario-policy-v4"
V4_POLICY_SET_VERSION = "valuation-policy-set-v2"
V4_POLICY_ID = "preprofit_capital_intensive_peer_forward_gp"
V4_METHOD_VERSION = "qualified-peer-forward-gross-profit-yield-net-funding-18m-v1"
V4_VALUATION_FORMULA_PROFILE = "peer_forward_gp_net_funding_v1"
V4_CHECK_TOLERANCE_NUMBER_FORMAT = "0.0E+00"
V4_SCENARIO_QUANTILE_CELLS = {
    "bull": "$B$71",
    "base": "$B$72",
    "bear": "$B$73",
}
V4_FUNDING_CELLS = {
    "cashAndEquivalentsUsdMillions": "B42",
    "totalDebtUsdMillions": "B43",
    "leaseLiabilitiesUsdMillions": "B44",
    "preferredEquityUsdMillions": "B45",
    "nonControllingInterestsUsdMillions": "B46",
    "debtLikeClaimsUsdMillions": "B47",
    "selectedOperatingCashFlowUsdMillions": "B48",
    "selectedCashCapexUsdMillions": "B49",
    "netFundingAdjustmentUsdMillions": "B50",
}
V4_PROFILE_CELL = "B51"
V4_TARGET_INPUT_SHA_CELL = "B52"
V4_TARGET_BLOCK_SHA_CELL = "B53"
V4_POLICY_IDENTITY_CELLS = {
    "policySetVersion": {
        "label": "Policy Set Version",
        "labelCell": "F42",
        "valueCell": "G42",
    },
    "policyId": {"label": "Policy ID", "labelCell": "F43", "valueCell": "G43"},
    "schemaVersion": {
        "label": "Schema Version",
        "labelCell": "F44",
        "valueCell": "G44",
    },
    "methodVersion": {
        "label": "Method Version",
        "labelCell": "F45",
        "valueCell": "G45",
    },
    "status": {"label": "Status", "labelCell": "F46", "valueCell": "G46"},
    "inputSha256": {
        "label": "Input SHA-256",
        "labelCell": "F47",
        "valueCell": "G47",
    },
    "targetInputSha256": {
        "label": "Target Input SHA-256",
        "labelCell": "F48",
        "valueCell": "G48",
    },
    "targetBlockSha256": {
        "label": "Target Block SHA-256",
        "labelCell": "F49",
        "valueCell": "G49",
    },
    "scenarioPolicySha256": {
        "label": "Scenario Policy SHA-256",
        "labelCell": "F50",
        "valueCell": "G50",
    },
}
V4_PEER_FIRST_ROW = 57
V4_PEER_LAST_ROW = 68
V4_QUANTILE_CELLS = {"q25": "B71", "q50": "B72", "q75": "B73"}
V4_SHARE_SUMMARY_CELLS = {
    "schemaVersion": {"label": "Schema Version", "labelCell": "A77", "valueCell": "B77"},
    "shareCountDate": {"label": "Share Count Date", "labelCell": "A78", "valueCell": "B78"},
    "unit": {"label": "Unit", "labelCell": "A79", "valueCell": "B79"},
    "ordinaryDilutionDisposition": {
        "label": "Ordinary Dilution Disposition",
        "labelCell": "A80",
        "valueCell": "B80",
    },
    "coverage": {
        "label": "Coverage",
        "labelCell": "A81",
        "statusCell": "B81",
        "basisCell": "C81",
        "sourceIdsCell": "D81",
        "primarySourceIdsCell": "E81",
    },
    "basicSharesOutstanding": {
        "label": "Basic Shares Outstanding (mm)",
        "labelCell": "A82",
        "valueCell": "B82",
        "basisCell": "C82",
        "sourceIdsCell": "D82",
        "primarySourceIdsCell": "E82",
    },
    "ordinaryDilutiveShares": {
        "label": "Ordinary Dilutive Shares (mm)",
        "labelCell": "A83",
        "valueCell": "B83",
    },
    "baseDilutedShares": {
        "label": "Base Diluted Shares (mm)",
        "labelCell": "A84",
        "valueCell": "B84",
    },
}
V4_ORDINARY_CLAIM_HEADER_ROW = 86
V4_ORDINARY_CLAIM_FIRST_ROW = 87
V4_ORDINARY_CLAIM_HEADERS = {
    "claimId": ("A", "claim_id"),
    "claimType": ("B", "claim_type"),
    "incrementalShares": ("C", "incremental_shares_mm"),
    "basis": ("D", "basis"),
    "sourceIds": ("E", "source_ids"),
    "primarySourceIds": ("F", "primary_source_ids"),
}

V5_SCENARIO_SCHEMA_VERSION = "scenario-policy-v5"
V5_POLICY_SET_VERSION = "valuation-policy-set-v3"
V5_POLICY_ID = V4_POLICY_ID
V5_METHOD_VERSION = (
    "qualified-peer-forward-gross-profit-yield-net-funding-"
    "capital-claims-18m-v2"
)
V5_VALUATION_FORMULA_PROFILE = "peer_forward_gp_net_funding_capital_claims_v2"
V5_CHECK_TOLERANCE_NUMBER_FORMAT = V4_CHECK_TOLERANCE_NUMBER_FORMAT
V5_SCENARIO_QUANTILE_CELLS = {
    "bull": "$B$83",
    "base": "$B$84",
    "bear": "$B$85",
}
V5_FUNDING_CELLS = {
    "cashAndEquivalentsUsdMillions": "B42",
    "totalDebtUsdMillions": "B43",
    "convertibleDebtIncludedInTotalDebtUsdMillions": "B44",
    "straightDebtUsdMillions": "B45",
    "leaseLiabilitiesUsdMillions": "B46",
    "preferredEquityAnchorUsdMillions": "B47",
    "fixedPreferredClaimsUsdMillions": "B48",
    "nonControllingInterestsUsdMillions": "B49",
    "claimsBeforeConvertibleSettlementUsdMillions": "B50",
    "additionalCapitalClaimDistributionsUsdMillions": "B51",
    "ltmOperatingCashFlowUsdMillions": "B52",
    "annualizedLtmOperatingCashFlowUsdMillions": "B53",
    "forwardCumulativeOperatingCashFlowUsdMillions": "B54",
    "selectedOperatingCashFlowUsdMillions": "B55",
    "ltmCashCapexUsdMillions": "B56",
    "annualizedLtmCashCapexUsdMillions": "B57",
    "forwardCumulativeCashCapexUsdMillions": "B58",
    "selectedCashCapexUsdMillions": "B59",
    "commonValuePoolAdjustmentBeforeConvertibleClaimsUsdMillions": "B60",
}
V5_PROFILE_CELL = "B61"
V5_HASH_CELLS = {
    "inputSha256": "B62",
    "targetInputSha256": "B63",
    "targetBlockSha256": "B64",
    "scenarioPolicySha256": "B65",
}
V5_SOLVER_TOLERANCE_CELL = "B66"
V5_POLICY_IDENTITY_CELLS = V4_POLICY_IDENTITY_CELLS
V5_PEER_FIRST_ROW = 69
V5_PEER_LAST_ROW = 80
V5_QUANTILE_CELLS = {"q25": "B83", "q50": "B84", "q75": "B85"}
V5_SHARE_SUMMARY_CELLS = {
    "schemaVersion": {"label": "Schema Version", "labelCell": "A89", "valueCell": "B89"},
    "shareCountDate": {"label": "Share Count Date", "labelCell": "A90", "valueCell": "B90"},
    "unit": {"label": "Unit", "labelCell": "A91", "valueCell": "B91"},
    "ordinaryDilutionDisposition": {
        "label": "Ordinary Dilution Disposition",
        "labelCell": "A92",
        "valueCell": "B92",
    },
    "coverage": {
        "label": "Coverage",
        "labelCell": "A93",
        "statusCell": "B93",
        "basisCell": "C93",
        "sourceIdsCell": "D93",
        "primarySourceIdsCell": "E93",
    },
    "basicSharesOutstanding": {
        "label": "Basic Shares Outstanding (mm)",
        "labelCell": "A94",
        "valueCell": "B94",
        "basisCell": "C94",
        "sourceIdsCell": "D94",
        "primarySourceIdsCell": "E94",
    },
    "ordinaryDilutiveShares": {
        "label": "Ordinary Dilutive Shares (mm)",
        "labelCell": "A95",
        "valueCell": "B95",
    },
    "baseDilutedShares": {
        "label": "Base Diluted Shares (mm)",
        "labelCell": "A96",
        "valueCell": "B96",
    },
}
V5_ORDINARY_CLAIM_HEADER_ROW = 98
V5_ORDINARY_CLAIM_FIRST_ROW = 99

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


SCENARIO_CELLS = {
    "bull": {"probability": "B17", "operatingIncome": "F17", "target": "G17", "return": "H17", "contribution": "I17"},
    "base": {"probability": "B18", "operatingIncome": "F18", "target": "G18", "return": "H18", "contribution": "I18"},
    "bear": {"probability": "B20", "operatingIncome": "F20", "target": "G20", "return": "H20", "contribution": "I20"},
}

PRICE_SENTINEL_CELLS = (
    ("Valuation Model", "B6", "current_price"),
    ("Valuation Model", "G17", "bull_target"),
    ("Valuation Model", "G18", "base_target"),
    ("Valuation Model", "G20", "bear_target"),
    ("Valuation Model", "B28", "base_target_summary"),
    ("Valuation Model", "B29", "expected_target"),
    ("Valuation Model", "B33", "two_x_required_price"),
)
RESEARCH_ONLY_PRICE_SENTINEL_CELLS = (
    ("Valuation Model", "B6", "current_price"),
    ("Valuation Model", "B33", "two_x_required_price"),
)

DECISION_TEXT_CELLS = {
    "vehicle": "B8",
    "primaryDownside": "F6",
    "falsifier": "F8",
}

NO_ACTIONABLE_ENTRY_TEXT = "No actionable overlap"
ENTRY_BINDING_CONSTRAINTS = {
    "technical",
    "valuation",
    "valuation_and_technical",
    "no_overlap",
}
ENTRY_SENTINEL_CELLS = {
    "setupBuyRange": {"labelCell": "A9", "label": "Setup / Buy Range", "valueCell": "B9"},
    "valuationEntryCeiling": {
        "labelCell": "E13",
        "label": "Valuation Entry Ceiling",
        "valueCell": "F13",
    },
    "technicalBuyRange": {
        "labelCell": "E14",
        "label": "Technical Buy Range",
        "valueCell": "F14",
    },
    "actionableBuyRange": {
        "labelCell": "E15",
        "label": "Actionable Buy Range",
        "valueCell": "F15",
    },
    "bindingConstraint": {
        "labelCell": "E16",
        "label": "Binding Constraint",
        "valueCell": "F16",
    },
}

SUMMARY_FINANCIAL_CONTEXT_FORMULA = (
    '=IF(ISNUMBER(\'Financial History\'!G6),TEXT(\'Financial History\'!G6,"$#,##0")&"mm LTM revenue","N/A revenue")'
    '&"; "&IF(ISNUMBER(\'Financial History\'!G9),TEXT(\'Financial History\'!G9,"0.0%")&" GM","N/A GM")'
    '&"; "&IF(ISNUMBER(\'Financial History\'!G13),TEXT(\'Financial History\'!G13,"0.0%")&" EBITDA margin","N/A EBITDA margin")'
    '&"; "&IF(ISNUMBER(\'Financial History\'!G18),TEXT(\'Financial History\'!G18,"0.0%")&" FCF margin","N/A FCF margin")'
    '&"; "&IF(ISNUMBER(\'Financial History\'!G22),TEXT(\'Financial History\'!G22,"0.0x")&" net leverage","N/A net leverage")'
)
SUMMARY_MODEL_OUTPUT_FORMULAS = {
    "B36": '=IF(ISNUMBER(\'Financial History\'!G18),\'Financial History\'!G18,"N/A")',
    "B37": '=IF(ISNUMBER(\'Financial History\'!G22),\'Financial History\'!G22,"N/A")',
}

FCF_COLUMNS = ("B", "C", "D", "E", "F", "G")

FINANCIAL_METRIC_ROWS = {
    "Revenue ($mm)": 6,
    "Gross Profit ($mm)": 8,
    "Opex ($mm)": 10,
    "EBITDA ($mm)": 12,
    "Diluted EPS": 14,
    "Operating Cash Flow ($mm)": 15,
    "Capex ($mm)": 16,
    "Cash & Equivalents ($mm)": 19,
    "Total Debt ($mm)": 20,
    "Diluted Shares (mm)": 23,
    "Operating Income ($mm)": 24,
}
DERIVED_FINANCIAL_ROWS = {
    "revenueGrowth": ("Revenue Growth %", 7),
    "grossMargin": ("Gross Margin %", 9),
    "opexPercentRevenue": ("Opex % Revenue", 11),
    "ebitdaMargin": ("EBITDA Margin %", 13),
    "freeCashFlow": ("Free Cash Flow ($mm)", 17),
    "fcfMargin": ("FCF Margin %", 18),
    "netDebt": ("Net Debt ($mm)", 21),
    "netLeverage": ("Net Leverage", 22),
    "operatingMargin": ("Operating Margin %", 25),
}
REQUIRED_FINANCIAL_METRICS = {
    "Revenue ($mm)",
    "Operating Income ($mm)",
    "Diluted Shares (mm)",
}
TECHNICAL_SENTINELS = {
    "asOfDate": ("As-of Date", "B6"),
    "sourceIds": ("Price Source", "B7"),
    "currentPrice": ("Current Price", "B8"),
    "sma20": ("20 DMA", "B11"),
    "sma50": ("50 DMA", "B12"),
    "sma200": ("200 DMA", "B14"),
    "rsi14": ("RSI", "B15"),
    "atr14": ("ATR", "B18"),
    "nearestSupport": ("Nearest Support", "B19"),
    "nearestResistance": ("Nearest Resistance", "B20"),
    "buyRange": ("Buy Zone", "B24"),
    "posture": ("Technical Action", "B30"),
}

CHECK_ROWS = [
    {
        "row": 5,
        "id": "CHK-001",
        "semanticKey": "scenario_probability_sum",
        "evidence": "Valuation Model!B17:B21,B25",
        "expected": 1.0,
        "actualFormula": "='Valuation Model'!B25",
    },
    {
        "row": 6,
        "id": "CHK-002",
        "semanticKey": "scenario_returns",
        "evidence": "Valuation Model!G17:G18,G20,H17:H18,H20",
        "expected": 0.0,
        "actualFormula": (
            "=MAX(ABS('Valuation Model'!H17-('Valuation Model'!G17/'Valuation Model'!B6-1)),"
            "ABS('Valuation Model'!H18-('Valuation Model'!G18/'Valuation Model'!B6-1)),"
            "ABS('Valuation Model'!H20-('Valuation Model'!G20/'Valuation Model'!B6-1)))"
        ),
    },
    {
        "row": 7,
        "id": "CHK-003",
        "semanticKey": "expected_value_and_return",
        "evidence": "Valuation Model!B26,B29",
        "expected": 0.0,
        "actualFormula": (
            "=MAX(ABS('Valuation Model'!B29-SUMPRODUCT('Valuation Model'!B17:B21,'Valuation Model'!G17:G21)),"
            "ABS('Valuation Model'!B26-SUMPRODUCT('Valuation Model'!B17:B21,'Valuation Model'!H17:H21)))"
        ),
    },
    {
        "row": 8,
        "id": "CHK-004",
        "semanticKey": "downside_probability_and_conditional_loss",
        "evidence": "Valuation Model!B27,B30",
        "expected": 0.0,
        "actualFormula": (
            "=MAX(ABS('Valuation Model'!B27-SUMIF('Valuation Model'!H17:H21,\"<0\",'Valuation Model'!B17:B21)),"
            "ABS('Valuation Model'!B30-IF('Valuation Model'!B27=0,0,-SUMIF('Valuation Model'!H17:H21,\"<0\","
            "'Valuation Model'!I17:I21)/'Valuation Model'!B27)))"
        ),
    },
    {
        "row": 9,
        "id": "CHK-005",
        "semanticKey": "two_x_required_price_and_verdict",
        "evidence": "Valuation Model!B33;Decision!B26",
        "expected": None,
        "actualFormula": "='Decision'!B26",
    },
    {
        "row": 10,
        "id": "CHK-006",
        "semanticKey": "dilution",
        "evidence": "Valuation Model!B13:B14,C14",
        "expected": 0.0,
        "actualFormula": "=ABS('Valuation Model'!C14-('Valuation Model'!B14/'Valuation Model'!B13-1))",
    },
]

RESEARCH_ONLY_CHECK_ROWS = [
    {
        "row": 5,
        "id": "RO-001",
        "semanticKey": "publication_mode_and_policy_gate",
        "evidence": "Summary!B10;Valuation Model!B12",
        "expected": 1.0,
        "actualFormula": '=IF(AND(\'Summary\'!B10="research_only",\'Valuation Model\'!B12="policy_ineligible"),1,0)',
    },
    {
        "row": 6,
        "id": "RO-002",
        "semanticKey": "valuation_outputs_blank",
        "evidence": "Valuation Model!B17:I21,K17:K21,B25:B30",
        "expected": 0.0,
        "actualFormula": "=COUNT('Valuation Model'!B17:I21,'Valuation Model'!K17:K21,'Valuation Model'!B25:B30)",
    },
    {
        "row": 7,
        "id": "RO-003",
        "semanticKey": "investment_decision_not_issued",
        "evidence": "Decision!B6,B26",
        "expected": 1.0,
        "actualFormula": '=IF(AND(\'Decision\'!B6="Not issued",\'Decision\'!B26="not_issued"),1,0)',
    },
    {
        "row": 8,
        "id": "RO-004",
        "semanticKey": "technical_range_preserved_non_decisional",
        "evidence": "Technical Setup!B24;Decision!F14:F15",
        "expected": 1.0,
        "actualFormula": '=IF(AND(\'Technical Setup\'!B24<>"",\'Decision\'!F14=\'Technical Setup\'!B24,\'Decision\'!F15="No actionable overlap"),1,0)',
    },
    {
        "row": 9,
        "id": "RO-005",
        "semanticKey": "two_x_hurdle_only_no_verdict",
        "evidence": "Valuation Model!B6,B33;Decision!B26",
        "expected": 1.0,
        "actualFormula": '=IF(AND(ABS(\'Valuation Model\'!B33-2*\'Valuation Model\'!B6)<=0.000000001,\'Decision\'!B26="not_issued"),1,0)',
    },
    {
        "row": 10,
        "id": "RO-006",
        "semanticKey": "reported_anchor_reconciliation",
        "evidence": "Valuation Model!B7:B9;Financial History!G6,G23:G24",
        "expected": 0.0,
        "actualFormula": (
            "=MAX(ABS('Valuation Model'!B7-'Financial History'!G23),"
            "ABS('Valuation Model'!B8-'Financial History'!G6),"
            "ABS('Valuation Model'!B9-'Financial History'!G24))"
        ),
    },
]

CHECK_HEADER = [
    "check_id",
    "semantic_key",
    "status",
    "formula_or_cell_evidence",
    "actual",
    "expected",
    "tolerance",
]


@dataclass(frozen=True)
class Cell:
    ref: str
    formula: str | None
    value: Any
    style_index: int
    cell_type: str | None


def _failure(code: str, message: str, path: str) -> dict[str, str]:
    return {"code": code, "message": message, "path": path}


def _sha256_file(path: str | Path) -> str:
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


def _close(left: Any, right: Any, tolerance: float = FULL_PRECISION_TOLERANCE) -> bool:
    return _number(left) and _number(right) and math.isclose(
        float(left), float(right), rel_tol=tolerance, abs_tol=tolerance
    )


def _normalize_formula(value: str | None) -> str:
    if value is None:
        return ""
    formula = value[1:] if value.startswith("=") else value
    return re.sub(r"\s+", "", formula).upper()


def _column_index(cell_ref: str) -> int:
    match = CELL_REF_RE.fullmatch(cell_ref)
    if not match:
        return -1
    result = 0
    for character in match.group(1):
        result = result * 26 + ord(character) - 64
    return result


def _row_index(cell_ref: str) -> int:
    match = CELL_REF_RE.fullmatch(cell_ref)
    return int(match.group(2)) if match else -1


class XlsxReader:
    def __init__(self, workbook_path: Path):
        self.workbook_path = workbook_path
        self.archive = zipfile.ZipFile(workbook_path)
        self.shared_strings = self._shared_strings()
        self.number_formats, self.style_number_format_ids = self._styles()
        self.sheet_paths = self._sheet_paths()
        self.sheets = {name: self._sheet(path) for name, path in self.sheet_paths.items()}

    def close(self) -> None:
        self.archive.close()

    def _read_xml(self, name: str) -> ET.Element:
        return ET.fromstring(self.archive.read(name))

    def _shared_strings(self) -> list[str]:
        if "xl/sharedStrings.xml" not in self.archive.namelist():
            return []
        root = self._read_xml("xl/sharedStrings.xml")
        return ["".join(node.itertext()) for node in root.findall("x:si", XML_NS)]

    def _styles(self) -> tuple[dict[int, str], list[int]]:
        root = self._read_xml("xl/styles.xml")
        custom = {
            int(node.attrib["numFmtId"]): node.attrib.get("formatCode", "")
            for node in root.findall("x:numFmts/x:numFmt", XML_NS)
        }
        cell_xfs = root.find("x:cellXfs", XML_NS)
        style_ids = [
            int(node.attrib.get("numFmtId", "0"))
            for node in list(cell_xfs) if node.tag == f"{{{NS}}}xf"
        ] if cell_xfs is not None else [0]
        return custom, style_ids or [0]

    def _sheet_paths(self) -> dict[str, str]:
        workbook = self._read_xml("xl/workbook.xml")
        relationships = self._read_xml("xl/_rels/workbook.xml.rels")
        targets = {
            node.attrib.get("Id"): node.attrib.get("Target", "")
            for node in relationships.findall("p:Relationship", XML_NS)
        }
        result: dict[str, str] = {}
        for node in workbook.findall("x:sheets/x:sheet", XML_NS):
            name = node.attrib.get("name", "")
            relationship_id = node.attrib.get(f"{{{DOC_REL_NS}}}id")
            target = targets.get(relationship_id, "")
            normalized = posixpath.normpath(target.lstrip("/"))
            if normalized.startswith("../") or normalized == "..":
                raise ValueError(f"worksheet target escapes package: {target}")
            if not normalized.startswith("xl/"):
                normalized = posixpath.normpath(posixpath.join("xl", normalized))
            result[name] = normalized
        return result

    def _cell_value(self, node: ET.Element, cell_type: str | None) -> Any:
        if cell_type == "inlineStr":
            inline = node.find("x:is", XML_NS)
            return "".join(inline.itertext()) if inline is not None else ""
        value_node = node.find("x:v", XML_NS)
        if value_node is None:
            return None
        raw = value_node.text or ""
        if cell_type == "s":
            try:
                return self.shared_strings[int(raw)]
            except (ValueError, IndexError):
                return None
        if cell_type in {"str", "e"}:
            return raw
        if cell_type == "b":
            return raw == "1"
        try:
            return float(raw)
        except ValueError:
            return raw

    def _sheet(self, path: str) -> dict[str, Cell]:
        root = self._read_xml(path)
        cells: dict[str, Cell] = {}
        for node in root.findall(".//x:c", XML_NS):
            ref = node.attrib.get("r", "")
            if not ref or ref in cells:
                raise ValueError(f"duplicate or missing cell reference in {path}: {ref}")
            formula_node = node.find("x:f", XML_NS)
            style_index = int(node.attrib.get("s", "0"))
            cells[ref] = Cell(
                ref=ref,
                formula=None if formula_node is None else (formula_node.text or ""),
                value=self._cell_value(node, node.attrib.get("t")),
                style_index=style_index,
                cell_type=node.attrib.get("t"),
            )
        return cells

    def cell(self, sheet: str, ref: str) -> Cell | None:
        return self.sheets.get(sheet, {}).get(ref)

    def format_code(self, cell: Cell) -> str:
        if cell.style_index < 0 or cell.style_index >= len(self.style_number_format_ids):
            raise ValueError(f"cell {cell.ref} has invalid style index {cell.style_index}")
        number_format_id = self.style_number_format_ids[cell.style_index]
        built_in = {
            0: "General",
            1: "0",
            2: "0.00",
            9: "0%",
            10: "0.00%",
            14: "mm-dd-yy",
            164: "custom",
        }
        return self.number_formats.get(number_format_id, built_in.get(number_format_id, f"builtin:{number_format_id}"))


def _is_percent_format(format_code: str) -> bool:
    code = re.sub(r'"(?:[^"]|"")*"', "", format_code)
    code = re.sub(r"\\.", "", code)
    return "%" in code


def _scenario_values(canonical: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    valuation = canonical.get("valuationModel")
    if not isinstance(valuation, Mapping):
        raise ValueError("canonical.valuationModel must be an object")
    scenarios = valuation.get("scenarios")
    if not isinstance(scenarios, list):
        raise ValueError("canonical.valuationModel.scenarios must be an array")
    return scenarios_by_id(scenarios)


def _claims_v4_formula_profile(canonical: Mapping[str, Any]) -> bool:
    valuation = canonical.get("valuationModel")
    if not isinstance(valuation, Mapping):
        return False
    scenario_policy = valuation.get("scenarioPolicy")
    declared_policy = valuation.get("policy")
    return bool(
        isinstance(scenario_policy, Mapping)
        and (
            scenario_policy.get("schemaVersion") == V4_SCENARIO_SCHEMA_VERSION
            or scenario_policy.get("methodVersion") == V4_METHOD_VERSION
            or (
                scenario_policy.get("policyId") == V4_POLICY_ID
                and scenario_policy.get("schemaVersion") != V5_SCENARIO_SCHEMA_VERSION
                and scenario_policy.get("methodVersion") != V5_METHOD_VERSION
                and (
                    not isinstance(declared_policy, Mapping)
                    or declared_policy.get("policySetVersion") != V5_POLICY_SET_VERSION
                )
            )
        )
    ) or bool(
        isinstance(declared_policy, Mapping)
        and declared_policy.get("policySetVersion") == V4_POLICY_SET_VERSION
        and declared_policy.get("policyId") == V4_POLICY_ID
    )


def _claims_v5_formula_profile(canonical: Mapping[str, Any]) -> bool:
    valuation = canonical.get("valuationModel")
    if not isinstance(valuation, Mapping):
        return False
    scenario_policy = valuation.get("scenarioPolicy")
    declared_policy = valuation.get("policy")
    return bool(
        isinstance(scenario_policy, Mapping)
        and (
            scenario_policy.get("schemaVersion") == V5_SCENARIO_SCHEMA_VERSION
            or scenario_policy.get("methodVersion") == V5_METHOD_VERSION
        )
    ) or bool(
        isinstance(declared_policy, Mapping)
        and declared_policy.get("policySetVersion") == V5_POLICY_SET_VERSION
        and declared_policy.get("policyId") == V5_POLICY_ID
    )


def v5_workbook_layout(
    *,
    peer_count: int,
    ordinary_claim_count: int,
    subject_capital_claim_count: int,
    peer_ordinary_claim_count: int,
    peer_capital_claim_count: int,
    threshold_group_count: int,
    convertible_claim_count: int,
) -> dict[str, Any]:
    """Return the deterministic dynamic V5 ledger/solver row map."""

    counts = {
        "peer_count": peer_count,
        "ordinary_claim_count": ordinary_claim_count,
        "subject_capital_claim_count": subject_capital_claim_count,
        "peer_ordinary_claim_count": peer_ordinary_claim_count,
        "peer_capital_claim_count": peer_capital_claim_count,
        "threshold_group_count": threshold_group_count,
        "convertible_claim_count": convertible_claim_count,
    }
    for name, value in counts.items():
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"V5 workbook layout {name} must be a nonnegative integer")
    if not 5 <= peer_count <= 12:
        raise ValueError("V5 workbook layout peer_count must be from 5 through 12")
    if threshold_group_count > convertible_claim_count:
        raise ValueError("V5 threshold groups cannot exceed convertible claims")

    ordinary_last = V5_ORDINARY_CLAIM_FIRST_ROW + max(1, ordinary_claim_count) - 1
    subject_capital_section = ordinary_last + 2
    subject_capital_header = subject_capital_section + 1
    subject_capital_summary_first = subject_capital_header + 1
    subject_capital_summary_last = subject_capital_summary_first + 6
    subject_claim_section = subject_capital_summary_last + 2
    subject_claim_header = subject_claim_section + 1
    subject_claim_first = subject_claim_header + 1
    subject_claim_last = subject_claim_first + max(1, subject_capital_claim_count) - 1
    peer_share_section = subject_claim_last + 2
    peer_share_header = peer_share_section + 1
    peer_share_first = peer_share_header + 1
    peer_share_last = peer_share_first + peer_count - 1
    peer_ordinary_section = peer_share_last + 2
    peer_ordinary_header = peer_ordinary_section + 1
    peer_ordinary_first = peer_ordinary_header + 1
    peer_ordinary_last = peer_ordinary_first + max(1, peer_ordinary_claim_count) - 1
    peer_capital_section = peer_ordinary_last + 2
    peer_capital_header = peer_capital_section + 1
    peer_capital_first = peer_capital_header + 1
    peer_capital_last = peer_capital_first + max(1, peer_capital_claim_count) - 1
    solver_group_section = peer_capital_last + 2
    solver_group_header = solver_group_section + 1
    solver_group_first = solver_group_header + 1
    solver_group_last = solver_group_first + max(1, threshold_group_count) - 1
    solver_candidate_section = solver_group_last + 2
    solver_candidate_header = solver_candidate_section + 1
    solver_candidate_first = solver_candidate_header + 1
    candidate_count = 3 * (threshold_group_count + 1)
    solver_candidate_last = solver_candidate_first + candidate_count - 1
    solver_summary_section = solver_candidate_last + 2
    solver_summary_header = solver_summary_section + 1
    solver_summary_rows = {
        "bull": solver_summary_header + 1,
        "base": solver_summary_header + 2,
        "bear": solver_summary_header + 3,
    }
    settlement_section = solver_summary_rows["bear"] + 2
    settlement_header = settlement_section + 1
    settlement_first = settlement_header + 1
    settlement_last = settlement_first + max(1, 3 * convertible_claim_count) - 1
    candidate_rows: dict[str, list[int]] = {}
    next_candidate = solver_candidate_first
    for scenario_id in ("bull", "base", "bear"):
        candidate_rows[scenario_id] = list(
            range(next_candidate, next_candidate + threshold_group_count + 1)
        )
        next_candidate += threshold_group_count + 1
    return {
        **counts,
        "ordinary_claim_last": ordinary_last,
        "subject_capital_section": subject_capital_section,
        "subject_capital_header": subject_capital_header,
        "subject_capital_summary_first": subject_capital_summary_first,
        "subject_capital_summary_last": subject_capital_summary_last,
        "subject_claim_section": subject_claim_section,
        "subject_claim_header": subject_claim_header,
        "subject_claim_first": subject_claim_first,
        "subject_claim_last": subject_claim_last,
        "peer_share_section": peer_share_section,
        "peer_share_header": peer_share_header,
        "peer_share_first": peer_share_first,
        "peer_share_last": peer_share_last,
        "peer_ordinary_section": peer_ordinary_section,
        "peer_ordinary_header": peer_ordinary_header,
        "peer_ordinary_first": peer_ordinary_first,
        "peer_ordinary_last": peer_ordinary_last,
        "peer_capital_section": peer_capital_section,
        "peer_capital_header": peer_capital_header,
        "peer_capital_first": peer_capital_first,
        "peer_capital_last": peer_capital_last,
        "solver_group_section": solver_group_section,
        "solver_group_header": solver_group_header,
        "solver_group_first": solver_group_first,
        "solver_group_last": solver_group_last,
        "solver_candidate_section": solver_candidate_section,
        "solver_candidate_header": solver_candidate_header,
        "solver_candidate_first": solver_candidate_first,
        "solver_candidate_last": solver_candidate_last,
        "solver_candidate_rows": candidate_rows,
        "solver_summary_section": solver_summary_section,
        "solver_summary_header": solver_summary_header,
        "solver_summary_rows": solver_summary_rows,
        "settlement_section": settlement_section,
        "settlement_header": settlement_header,
        "settlement_first": settlement_first,
        "settlement_last": settlement_last,
    }


def _v4_number(value: Mapping[str, Any], key: str, path: str) -> float:
    raw = value.get(key)
    if not _number(raw):
        raise ValueError(f"{path}.{key} must be a finite number")
    return float(raw)


def _v4_source_id_text(value: Any, path: str) -> str:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{path} must be a nonempty source-ID array")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f"{path} must contain only nonblank source-ID strings")
    if len(set(value)) != len(value):
        raise ValueError(f"{path} must not contain duplicate source IDs")
    return ", ".join(value)


def expected_v4_share_count_cell_sentinels(
    scenario_policy: Mapping[str, Any],
) -> dict[str, Any]:
    inputs = scenario_policy.get("inputs")
    target_inputs = inputs.get("targetInputs") if isinstance(inputs, Mapping) else None
    share_basis = (
        target_inputs.get("shareCountBasis")
        if isinstance(target_inputs, Mapping)
        else None
    )
    if not isinstance(share_basis, Mapping):
        raise ValueError("scenario policy V4 shareCountBasis must be an object")
    basic = share_basis.get("basicSharesOutstanding")
    coverage = share_basis.get("coverage")
    claims = share_basis.get("ordinaryDilutiveClaims")
    if not isinstance(basic, Mapping):
        raise ValueError("scenario policy V4 basicSharesOutstanding must be an object")
    if not isinstance(coverage, Mapping):
        raise ValueError("scenario policy V4 share-count coverage must be an object")
    if not isinstance(claims, list):
        raise ValueError("scenario policy V4 ordinaryDilutiveClaims must be an array")
    basic_value = _v4_number(basic, "value", "scenario policy V4 basicSharesOutstanding")
    ordinary_total = math.fsum(
        _v4_number(claim, "incrementalShares", f"scenario policy V4 ordinaryDilutiveClaims[{index}]")
        for index, claim in enumerate(claims)
        if isinstance(claim, Mapping)
    )
    if len([claim for claim in claims if isinstance(claim, Mapping)]) != len(claims):
        raise ValueError("scenario policy V4 ordinaryDilutiveClaims contains a non-object")

    def simple_summary(field: str, value: Any) -> dict[str, Any]:
        contract = V4_SHARE_SUMMARY_CELLS[field]
        return {
            "labelCell": f"Valuation Model!{contract['labelCell']}",
            "label": contract["label"],
            "valueCell": f"Valuation Model!{contract['valueCell']}",
            "value": value,
        }

    summary: dict[str, Any] = {
        "schemaVersion": simple_summary("schemaVersion", share_basis.get("schemaVersion")),
        "shareCountDate": simple_summary("shareCountDate", share_basis.get("shareCountDate")),
        "unit": simple_summary("unit", share_basis.get("unit")),
        "ordinaryDilutionDisposition": simple_summary(
            "ordinaryDilutionDisposition",
            share_basis.get("ordinaryDilutionDisposition"),
        ),
        "coverage": {
            "labelCell": "Valuation Model!A81",
            "label": V4_SHARE_SUMMARY_CELLS["coverage"]["label"],
            "statusCell": "Valuation Model!B81",
            "status": coverage.get("status"),
            "basisCell": "Valuation Model!C81",
            "basis": coverage.get("basis"),
            "sourceIdsCell": "Valuation Model!D81",
            "sourceIds": _v4_source_id_text(
                coverage.get("sourceIds"),
                "scenario policy V4 shareCountBasis.coverage.sourceIds",
            ),
            "primarySourceIdsCell": "Valuation Model!E81",
            "primarySourceIds": _v4_source_id_text(
                coverage.get("primarySourceIds"),
                "scenario policy V4 shareCountBasis.coverage.primarySourceIds",
            ),
        },
        "basicSharesOutstanding": {
            "labelCell": "Valuation Model!A82",
            "label": V4_SHARE_SUMMARY_CELLS["basicSharesOutstanding"]["label"],
            "valueCell": "Valuation Model!B82",
            "value": basic_value,
            "basisCell": "Valuation Model!C82",
            "basis": basic.get("basis"),
            "sourceIdsCell": "Valuation Model!D82",
            "sourceIds": _v4_source_id_text(
                basic.get("sourceIds"),
                "scenario policy V4 shareCountBasis.basicSharesOutstanding.sourceIds",
            ),
            "primarySourceIdsCell": "Valuation Model!E82",
            "primarySourceIds": _v4_source_id_text(
                basic.get("primarySourceIds"),
                "scenario policy V4 shareCountBasis.basicSharesOutstanding.primarySourceIds",
            ),
        },
        "ordinaryDilutiveShares": simple_summary(
            "ordinaryDilutiveShares", ordinary_total
        ),
        "baseDilutedShares": simple_summary(
            "baseDilutedShares", basic_value + ordinary_total
        ),
    }
    headers = {
        field: {
            "cell": f"Valuation Model!{column}{V4_ORDINARY_CLAIM_HEADER_ROW}",
            "value": label,
        }
        for field, (column, label) in V4_ORDINARY_CLAIM_HEADERS.items()
    }
    claim_rows: list[dict[str, Any]] = []
    for index, claim in enumerate(claims):
        row = V4_ORDINARY_CLAIM_FIRST_ROW + index
        claim_rows.append(
            {
                "claimId": {
                    "cell": f"Valuation Model!A{row}",
                    "value": claim.get("claimId"),
                },
                "claimType": {
                    "cell": f"Valuation Model!B{row}",
                    "value": claim.get("claimType"),
                },
                "incrementalShares": {
                    "cell": f"Valuation Model!C{row}",
                    "value": _v4_number(
                        claim,
                        "incrementalShares",
                        f"scenario policy V4 ordinaryDilutiveClaims[{index}]",
                    ),
                },
                "basis": {
                    "cell": f"Valuation Model!D{row}",
                    "value": claim.get("basis"),
                },
                "sourceIds": {
                    "cell": f"Valuation Model!E{row}",
                    "value": _v4_source_id_text(
                        claim.get("sourceIds"),
                        f"scenario policy V4 ordinaryDilutiveClaims[{index}].sourceIds",
                    ),
                },
                "primarySourceIds": {
                    "cell": f"Valuation Model!F{row}",
                    "value": _v4_source_id_text(
                        claim.get("primarySourceIds"),
                        f"scenario policy V4 ordinaryDilutiveClaims[{index}].primarySourceIds",
                    ),
                },
            }
        )
    core_reconciliation = {
        "baseDilutedSharesTop": {
            "cell": "Valuation Model!B7",
            "value": basic_value + ordinary_total,
        },
        "basicSharesAudit": {
            "cell": "Valuation Model!B13",
            "value": basic_value,
        },
        "baseDilutedSharesAudit": {
            "cell": "Valuation Model!B14",
            "value": basic_value + ordinary_total,
        },
        "ordinaryDilutionPct": {
            "cell": "Valuation Model!C14",
            "value": (basic_value + ordinary_total) / basic_value - 1,
        },
    }
    top_scenarios = scenario_policy.get("scenarios")
    if not isinstance(top_scenarios, list):
        raise ValueError("scenario policy V4 scenarios must be an array")
    scenario_by_id = {
        row.get("id"): row for row in top_scenarios if isinstance(row, Mapping)
    }
    if set(scenario_by_id) != {"bear", "base", "bull"}:
        raise ValueError("scenario policy V4 must contain bear/base/bull scenarios")
    scenario_rows = {"bull": 17, "base": 18, "bear": 20}
    scenario_denominators = {
        scenario_id: {
            "cell": f"Valuation Model!K{scenario_rows[scenario_id]}",
            "value": _v4_number(
                scenario_by_id[scenario_id],
                "dilutedShares",
                f"scenario policy V4 {scenario_id}",
            ),
        }
        for scenario_id in ("bear", "base", "bull")
    }
    return {
        "summary": summary,
        "ordinaryClaimHeaders": headers,
        "ordinaryClaims": claim_rows,
        "coreReconciliation": core_reconciliation,
        "scenarioDenominators": scenario_denominators,
    }


def _v4_policy_contract(canonical: Mapping[str, Any]) -> dict[str, Any]:
    valuation = canonical.get("valuationModel")
    if not isinstance(valuation, Mapping):
        raise ValueError("canonical.valuationModel must be an object")
    policy = valuation.get("scenarioPolicy")
    if not isinstance(policy, Mapping):
        raise ValueError("canonical.valuationModel.scenarioPolicy must be an object")
    reconstruction_errors = validate_preprofit_capital_intensive_scenario_policy(policy)
    if reconstruction_errors:
        raise ValueError(
            "scenario policy V4 deterministic reconstruction failed: "
            + "; ".join(reconstruction_errors)
        )
    for key, expected in (
        ("schemaVersion", V4_SCENARIO_SCHEMA_VERSION),
        ("policyId", V4_POLICY_ID),
        ("methodVersion", V4_METHOD_VERSION),
        ("valuationDataQuality", "complete"),
    ):
        if policy.get(key) != expected:
            raise ValueError(f"scenario policy V4 {key} must be {expected}")

    identity = {
        "policySetVersion": V4_POLICY_SET_VERSION,
        "policyId": V4_POLICY_ID,
        "schemaVersion": V4_SCENARIO_SCHEMA_VERSION,
        "methodVersion": V4_METHOD_VERSION,
        "inputSha256": policy.get("inputSha256"),
        "targetInputSha256": policy.get("targetInputSha256"),
        "targetBlockSha256": policy.get("targetBlockSha256"),
        "scenarioPolicySha256": policy.get("scenarioPolicySha256"),
        "status": "selected",
    }
    sha_re = re.compile(r"^[0-9a-f]{64}$")
    for key in (
        "inputSha256",
        "targetInputSha256",
        "targetBlockSha256",
        "scenarioPolicySha256",
    ):
        if not isinstance(identity[key], str) or not sha_re.fullmatch(identity[key]):
            raise ValueError(f"scenario policy V4 {key} must be lowercase SHA-256")
    declared_identity = valuation.get("policy")
    if not isinstance(declared_identity, Mapping) or dict(declared_identity) != identity:
        raise ValueError("canonical.valuationModel.policy differs from the exact V4 policy identity")

    inputs = policy.get("inputs")
    target_inputs = inputs.get("targetInputs") if isinstance(inputs, Mapping) else None
    if not isinstance(inputs, Mapping) or not isinstance(target_inputs, Mapping):
        raise ValueError("scenario policy V4 inputs.targetInputs must be an object")
    if canonical_sha256(inputs) != identity["inputSha256"]:
        raise ValueError("scenario policy V4 inputSha256 differs from canonical inputs")
    if canonical_sha256(target_inputs) != identity["targetInputSha256"]:
        raise ValueError("scenario policy V4 targetInputSha256 differs from target inputs")
    anchors = target_inputs.get("anchors") if isinstance(target_inputs, Mapping) else None
    if not isinstance(anchors, Mapping):
        raise ValueError("scenario policy V4 inputs.targetInputs.anchors must be an object")
    for forbidden_anchor in (
        "basicSharesOutstanding",
        "dilutedShares",
        "reportedDilutedShares",
    ):
        if forbidden_anchor in anchors:
            raise ValueError(
                "scenario policy V4 cannot use historical share anchor "
                f"{forbidden_anchor} as its target denominator"
            )
    anchor_values: dict[str, float] = {}
    for key in ("ltmRevenue", "ltmOperatingIncome"):
        anchor = anchors.get(key)
        raw = anchor.get("value") if isinstance(anchor, Mapping) else anchor
        if not _number(raw):
            raise ValueError(f"scenario policy V4 anchor {key} must be numeric")
        anchor_values[key] = float(raw)

    target_block = policy.get("targetBlock")
    if not isinstance(target_block, Mapping):
        raise ValueError("scenario policy V4 targetBlock must be an object")
    if target_block.get("schemaVersion") != "preprofit-capital-intensive-target-block-v1":
        raise ValueError("scenario policy V4 targetBlock schemaVersion is invalid")
    if target_block.get("targetInputSha256") != identity["targetInputSha256"]:
        raise ValueError("scenario policy V4 targetBlock targetInputSha256 differs")
    if canonical_sha256(target_block) != identity["targetBlockSha256"]:
        raise ValueError("scenario policy V4 targetBlockSha256 differs from targetBlock")
    hashable_policy = dict(policy)
    hashable_policy.pop("scenarioPolicySha256", None)
    if canonical_sha256(hashable_policy) != identity["scenarioPolicySha256"]:
        raise ValueError("scenario policy V4 scenarioPolicySha256 differs from policy")

    share_count_sentinels = expected_v4_share_count_cell_sentinels(policy)
    share_basis = target_inputs.get("shareCountBasis")
    if not isinstance(share_basis, Mapping):
        raise ValueError("scenario policy V4 shareCountBasis must be an object")
    basic = share_basis.get("basicSharesOutstanding")
    claims = share_basis.get("ordinaryDilutiveClaims")
    coverage = share_basis.get("coverage")
    if not isinstance(basic, Mapping) or not isinstance(claims, list) or not isinstance(coverage, Mapping):
        raise ValueError("scenario policy V4 share-count ledger is incomplete")
    basic_shares = _v4_number(
        basic,
        "value",
        "scenario policy V4 shareCountBasis.basicSharesOutstanding",
    )
    ordinary_claim_ids: set[str] = set()
    ordinary_dilutive_shares = 0.0
    for index, claim in enumerate(claims):
        if not isinstance(claim, Mapping):
            raise ValueError(
                f"scenario policy V4 ordinaryDilutiveClaims[{index}] must be an object"
            )
        claim_id = claim.get("claimId")
        if not isinstance(claim_id, str) or not claim_id or claim_id in ordinary_claim_ids:
            raise ValueError(
                f"scenario policy V4 ordinaryDilutiveClaims[{index}].claimId is blank or duplicated"
            )
        ordinary_claim_ids.add(claim_id)
        ordinary_dilutive_shares += _v4_number(
            claim,
            "incrementalShares",
            f"scenario policy V4 ordinaryDilutiveClaims[{index}]",
        )
    base_diluted_shares = basic_shares + ordinary_dilutive_shares
    if base_diluted_shares <= 0:
        raise ValueError("scenario policy V4 base diluted shares must be positive")
    contingent_effects = target_inputs.get("contingentDilutionEffects")
    if not isinstance(contingent_effects, list):
        raise ValueError("scenario policy V4 contingentDilutionEffects must be an array")
    contingent_claim_ids: set[str] = set()
    for index, effect in enumerate(contingent_effects):
        if not isinstance(effect, Mapping):
            raise ValueError(
                f"scenario policy V4 contingentDilutionEffects[{index}] must be an object"
            )
        claim_id = effect.get("claimId")
        if not isinstance(claim_id, str) or not claim_id:
            raise ValueError(
                f"scenario policy V4 contingentDilutionEffects[{index}].claimId is required"
            )
        contingent_claim_ids.add(claim_id)
    overlap = sorted(ordinary_claim_ids & contingent_claim_ids)
    if overlap:
        raise ValueError(
            f"scenario policy V4 ordinary and contingent claims overlap {overlap}"
        )
    for derived_path, derived in (
        ("derived", policy.get("derived")),
        ("targetBlock.derived", target_block.get("derived")),
    ):
        if not isinstance(derived, Mapping):
            raise ValueError(f"scenario policy V4 {derived_path} must be an object")
        for field, expected in (
            ("basicSharesOutstanding", basic_shares),
            ("ordinaryDilutiveShares", ordinary_dilutive_shares),
            ("baseDilutedShares", base_diluted_shares),
        ):
            if not _close(derived.get(field), expected):
                raise ValueError(
                    f"scenario policy V4 {derived_path}.{field} does not reconcile"
                )

    funding = target_block.get("fundingBridge")
    if not isinstance(funding, Mapping):
        raise ValueError("scenario policy V4 fundingBridge must be an object")
    funding_values = {
        key: _v4_number(funding, key, "scenario policy V4 fundingBridge")
        for key in V4_FUNDING_CELLS
    }
    expected_debt_like = sum(
        funding_values[key]
        for key in (
            "totalDebtUsdMillions",
            "leaseLiabilitiesUsdMillions",
            "preferredEquityUsdMillions",
            "nonControllingInterestsUsdMillions",
        )
    )
    if not _close(funding_values["debtLikeClaimsUsdMillions"], expected_debt_like):
        raise ValueError("scenario policy V4 debt-like claims do not reconcile")
    expected_net_funding = (
        funding_values["cashAndEquivalentsUsdMillions"]
        + funding_values["selectedOperatingCashFlowUsdMillions"]
        - funding_values["selectedCashCapexUsdMillions"]
        - expected_debt_like
    )
    if not _close(
        funding_values["netFundingAdjustmentUsdMillions"], expected_net_funding
    ):
        raise ValueError("scenario policy V4 net funding adjustment does not reconcile")

    distribution = target_block.get("peerYieldDistribution")
    if not isinstance(distribution, Mapping):
        raise ValueError("scenario policy V4 peerYieldDistribution must be an object")
    if distribution.get("quantileMethod") != "nearest-rank":
        raise ValueError("scenario policy V4 peer quantile method must be nearest-rank")
    observations = distribution.get("observations")
    if not isinstance(observations, list) or not 5 <= len(observations) <= 12:
        raise ValueError("scenario policy V4 peer observations must contain 5-12 rows")
    if distribution.get("peerCount") != len(observations):
        raise ValueError("scenario policy V4 peerCount differs from observations")
    observation_values: list[dict[str, Any]] = []
    for index, observation in enumerate(observations):
        if not isinstance(observation, Mapping):
            raise ValueError(f"scenario policy V4 peer observation {index} must be an object")
        numeric = {
            key: _v4_number(
                observation,
                key,
                f"scenario policy V4 peer observations[{index}]",
            )
            for key in (
                "equityValueLocalCurrencyMillions",
                "enterpriseValueLocalCurrencyMillions",
                "forwardRevenueLocalCurrencyMillions",
                "forwardGrossMargin",
                "forwardGrossProfitLocalCurrencyMillions",
                "forwardGrossProfitYield",
            )
        }
        expected_gp = (
            numeric["forwardRevenueLocalCurrencyMillions"]
            * numeric["forwardGrossMargin"]
        )
        if not _close(numeric["forwardGrossProfitLocalCurrencyMillions"], expected_gp):
            raise ValueError(f"scenario policy V4 peer observation {index} gross profit does not reconcile")
        expected_yield = expected_gp / numeric["enterpriseValueLocalCurrencyMillions"]
        if not _close(numeric["forwardGrossProfitYield"], expected_yield):
            raise ValueError(f"scenario policy V4 peer observation {index} yield does not reconcile")
        observation_values.append({"raw": observation, **numeric})

    ordered_yields = sorted(row["forwardGrossProfitYield"] for row in observation_values)

    def nearest_rank(percentile: float) -> float:
        return ordered_yields[max(0, math.ceil(len(ordered_yields) * percentile) - 1)]

    quantiles = {
        "q25": nearest_rank(0.25),
        "q50": nearest_rank(0.50),
        "q75": nearest_rank(0.75),
    }
    for key, expected in quantiles.items():
        if not _close(distribution.get(key), expected):
            raise ValueError(f"scenario policy V4 peer {key} does not use nearest-rank")

    target_scenarios = target_block.get("scenarios")
    if not isinstance(target_scenarios, list):
        raise ValueError("scenario policy V4 targetBlock.scenarios must be an array")
    target_by_id = scenarios_by_id(target_scenarios)
    top_by_id = _scenario_values(canonical)
    for scenario_id, quantile in (("bull", "q25"), ("base", "q50"), ("bear", "q75")):
        scenario = target_by_id[scenario_id]
        top_scenario = top_by_id[scenario_id]
        if scenario.get("peerYieldQuantile") != quantile:
            raise ValueError(f"scenario policy V4 {scenario_id} peer quantile is invalid")
        for forbidden_field in ("reportedDilutedShares", "preDilutionTargetPrice"):
            if forbidden_field in scenario or forbidden_field in top_scenario:
                raise ValueError(
                    f"scenario policy V4 {scenario_id} contains deprecated {forbidden_field}"
                )
        for key in (
            "probability",
            "revenueMultiplier",
            "grossMargin",
            "forwardGrossProfitYield",
            "enterpriseValue",
            "netFundingAdjustment",
            "equityValue",
            "baseDilutedShares",
            "incrementalContingentShares",
            "dilutedShares",
            "dilutionFactor",
            "preContingentTargetPrice",
            "targetPrice",
        ):
            if not _number(scenario.get(key)):
                raise ValueError(f"scenario policy V4 {scenario_id}.{key} must be numeric")
        if not _close(scenario["forwardGrossProfitYield"], quantiles[quantile]):
            raise ValueError(f"scenario policy V4 {scenario_id} yield differs from selected quantile")
        if not _close(
            scenario.get("netFundingAdjustment"),
            funding_values["netFundingAdjustmentUsdMillions"],
        ):
            raise ValueError(f"scenario policy V4 {scenario_id} net funding adjustment differs")
        expected_equity = float(scenario["enterpriseValue"]) + expected_net_funding
        if expected_equity <= 0:
            raise ValueError(
                f"scenario policy V4 {scenario_id} equity value must remain positive after funding"
            )
        if not _close(scenario["equityValue"], expected_equity):
            raise ValueError(f"scenario policy V4 {scenario_id} equity value does not reconcile")
        if not _close(scenario["baseDilutedShares"], base_diluted_shares):
            raise ValueError(
                f"scenario policy V4 {scenario_id} base diluted shares differ from the ordinary claim ledger"
            )
        applicable_effects = scenario.get("applicableContingentDilutionEffects")
        applicable_effect_ids = scenario.get("applicableContingentDilutionEffectIds")
        if not isinstance(applicable_effects, list) or not isinstance(applicable_effect_ids, list):
            raise ValueError(
                f"scenario policy V4 {scenario_id} applicable contingent effects must be arrays"
            )
        reconstructed_effect_ids: list[str] = []
        incremental_contingent = 0.0
        for index, effect in enumerate(applicable_effects):
            if not isinstance(effect, Mapping):
                raise ValueError(
                    f"scenario policy V4 {scenario_id} contingent effect {index} must be an object"
                )
            effect_id = effect.get("effectId")
            claim_id = effect.get("claimId")
            if not isinstance(effect_id, str) or not effect_id:
                raise ValueError(
                    f"scenario policy V4 {scenario_id} contingent effect {index} lacks effectId"
                )
            if claim_id in ordinary_claim_ids:
                raise ValueError(
                    f"scenario policy V4 {scenario_id} contingent effect overlaps the ordinary claim ledger"
                )
            reconstructed_effect_ids.append(effect_id)
            incremental_contingent += _v4_number(
                effect,
                "incrementalShares",
                f"scenario policy V4 {scenario_id} contingent effect {index}",
            )
        if reconstructed_effect_ids != applicable_effect_ids or len(set(reconstructed_effect_ids)) != len(reconstructed_effect_ids):
            raise ValueError(
                f"scenario policy V4 {scenario_id} contingent effect IDs do not reconcile"
            )
        if not _close(scenario["incrementalContingentShares"], incremental_contingent):
            raise ValueError(
                f"scenario policy V4 {scenario_id} incremental contingent shares do not reconcile"
            )
        expected_scenario_shares = base_diluted_shares + incremental_contingent
        if not _close(scenario["dilutedShares"], expected_scenario_shares):
            raise ValueError(
                f"scenario policy V4 {scenario_id} diluted shares do not apply contingent claims exactly once"
            )
        expected_dilution_factor = base_diluted_shares / expected_scenario_shares
        if not _close(scenario["dilutionFactor"], expected_dilution_factor):
            raise ValueError(
                f"scenario policy V4 {scenario_id} dilution factor does not reconcile"
            )
        expected_pre_contingent_target = (
            float(scenario["equityValue"]) / base_diluted_shares
        )
        if not _close(
            scenario["preContingentTargetPrice"], expected_pre_contingent_target
        ):
            raise ValueError(
                f"scenario policy V4 {scenario_id} preContingentTargetPrice does not reconcile"
            )
        expected_target = float(scenario["equityValue"]) / expected_scenario_shares
        if not _close(scenario["targetPrice"], expected_target):
            raise ValueError(f"scenario policy V4 {scenario_id} target does not reconcile")
        for key, value in scenario.items():
            if key == "return":
                continue
            if key in top_scenario and not _matches(top_scenario[key], value):
                raise ValueError(f"scenario policy V4 top scenario {scenario_id}.{key} differs from target block")

    decision = canonical.get("decision")
    dilution = decision.get("dilution") if isinstance(decision, Mapping) else None
    if not isinstance(dilution, Mapping):
        raise ValueError("scenario policy V4 canonical decision.dilution must be an object")
    expected_dilution_pct = base_diluted_shares / basic_shares - 1
    for field, expected in (
        ("basicShares", basic_shares),
        ("dilutedShares", base_diluted_shares),
        ("dilutionPct", expected_dilution_pct),
    ):
        if not _close(dilution.get(field), expected):
            raise ValueError(
                f"scenario policy V4 decision.dilution.{field} differs from the point-in-time share ledger"
            )

    return {
        "scenarioPolicy": policy,
        "identity": identity,
        "anchorValues": anchor_values,
        "funding": funding_values,
        "distribution": distribution,
        "observations": observation_values,
        "quantiles": quantiles,
        "targetScenarios": target_by_id,
        "shareCountBasis": share_basis,
        "shareCountSentinels": share_count_sentinels,
        "basicShares": basic_shares,
        "ordinaryDilutiveShares": ordinary_dilutive_shares,
        "baseDilutedShares": base_diluted_shares,
        "ordinaryClaimCount": len(claims),
    }


def _v5_policy_contract(canonical: Mapping[str, Any]) -> dict[str, Any]:
    valuation = canonical.get("valuationModel")
    if not isinstance(valuation, Mapping):
        raise ValueError("canonical.valuationModel must be an object")
    policy = valuation.get("scenarioPolicy")
    if not isinstance(policy, Mapping):
        raise ValueError("canonical.valuationModel.scenarioPolicy must be an object")
    reconstruction_errors = validate_controlled_capital_claims_scenario_policy(policy)
    if reconstruction_errors:
        raise ValueError(
            "scenario policy V5 deterministic reconstruction failed: "
            + "; ".join(reconstruction_errors)
        )
    for key, expected in (
        ("schemaVersion", V5_SCENARIO_SCHEMA_VERSION),
        ("policyId", V5_POLICY_ID),
        ("methodVersion", V5_METHOD_VERSION),
        ("valuationDataQuality", "complete"),
    ):
        if policy.get(key) != expected:
            raise ValueError(f"scenario policy V5 {key} must be {expected}")

    identity = {
        "policySetVersion": V5_POLICY_SET_VERSION,
        "policyId": V5_POLICY_ID,
        "schemaVersion": V5_SCENARIO_SCHEMA_VERSION,
        "methodVersion": V5_METHOD_VERSION,
        "inputSha256": policy.get("inputSha256"),
        "targetInputSha256": policy.get("targetInputSha256"),
        "targetBlockSha256": policy.get("targetBlockSha256"),
        "scenarioPolicySha256": policy.get("scenarioPolicySha256"),
        "status": "selected",
    }
    sha_re = re.compile(r"^[0-9a-f]{64}$")
    for key in V5_HASH_CELLS:
        if not isinstance(identity[key], str) or not sha_re.fullmatch(identity[key]):
            raise ValueError(f"scenario policy V5 {key} must be lowercase SHA-256")
    declared_identity = valuation.get("policy")
    if not isinstance(declared_identity, Mapping) or dict(declared_identity) != identity:
        raise ValueError("canonical.valuationModel.policy differs from the exact V5 policy identity")

    inputs = policy.get("inputs")
    target_inputs = inputs.get("targetInputs") if isinstance(inputs, Mapping) else None
    if not isinstance(inputs, Mapping) or not isinstance(target_inputs, Mapping):
        raise ValueError("scenario policy V5 inputs.targetInputs must be an object")
    if canonical_sha256(inputs) != identity["inputSha256"]:
        raise ValueError("scenario policy V5 inputSha256 differs from canonical inputs")
    if canonical_sha256(target_inputs) != identity["targetInputSha256"]:
        raise ValueError("scenario policy V5 targetInputSha256 differs from target inputs")
    target_block = policy.get("targetBlock")
    if not isinstance(target_block, Mapping):
        raise ValueError("scenario policy V5 targetBlock must be an object")
    if target_block.get("schemaVersion") != "preprofit-capital-intensive-target-block-v2":
        raise ValueError("scenario policy V5 targetBlock schemaVersion is invalid")
    if target_block.get("targetInputSha256") != identity["targetInputSha256"]:
        raise ValueError("scenario policy V5 targetBlock targetInputSha256 differs")
    if canonical_sha256(target_block) != identity["targetBlockSha256"]:
        raise ValueError("scenario policy V5 targetBlockSha256 differs from targetBlock")
    hashable_policy = dict(policy)
    hashable_policy.pop("scenarioPolicySha256", None)
    if canonical_sha256(hashable_policy) != identity["scenarioPolicySha256"]:
        raise ValueError("scenario policy V5 scenarioPolicySha256 differs from policy")

    anchors = target_inputs.get("anchors")
    share_basis = target_inputs.get("shareCountBasis")
    capital_basis = target_inputs.get("capitalClaimBasis")
    peer_set = target_inputs.get("peerSet")
    if not all(isinstance(item, Mapping) for item in (anchors, share_basis, capital_basis, peer_set)):
        raise ValueError("scenario policy V5 target input ledgers are incomplete")
    basic = share_basis.get("basicSharesOutstanding")
    ordinary_claims = share_basis.get("ordinaryDilutiveClaims")
    if not isinstance(basic, Mapping) or not isinstance(ordinary_claims, list):
        raise ValueError("scenario policy V5 subject share-count ledger is incomplete")
    basic_shares = _v4_number(
        basic, "value", "scenario policy V5 shareCountBasis.basicSharesOutstanding"
    )
    ordinary_dilutive_shares = math.fsum(
        _v4_number(
            claim,
            "incrementalShares",
            f"scenario policy V5 ordinaryDilutiveClaims[{index}]",
        )
        for index, claim in enumerate(ordinary_claims)
        if isinstance(claim, Mapping)
    )
    if len([claim for claim in ordinary_claims if isinstance(claim, Mapping)]) != len(ordinary_claims):
        raise ValueError("scenario policy V5 ordinaryDilutiveClaims contains a non-object")
    base_diluted_shares = basic_shares + ordinary_dilutive_shares

    subject_claims = capital_basis.get("claims")
    if not isinstance(subject_claims, list) or any(not isinstance(item, Mapping) for item in subject_claims):
        raise ValueError("scenario policy V5 subject capital claims must be an array of objects")
    subject_convertibles = [
        claim
        for claim in subject_claims
        if claim.get("claimType") in {"convertible_debt", "convertible_preferred"}
    ]
    threshold_values = sorted(
        {
            _v4_number(claim, "seniorClaimValue", "scenario policy V5 capital claim")
            / _v4_number(claim, "maximumConversionShares", "scenario policy V5 capital claim")
            for claim in subject_convertibles
        }
    )
    threshold_groups = [
        {
            "threshold": threshold,
            "claims": sorted(
                [
                    claim
                    for claim in subject_convertibles
                    if (
                        float(claim["seniorClaimValue"])
                        / float(claim["maximumConversionShares"])
                    ) == threshold
                ],
                key=lambda item: item["claimId"],
            ),
        }
        for threshold in threshold_values
    ]

    peer_inputs = peer_set.get("observations")
    distribution = target_block.get("peerYieldDistribution")
    observations = distribution.get("observations") if isinstance(distribution, Mapping) else None
    if not isinstance(peer_inputs, list) or not isinstance(observations, list):
        raise ValueError("scenario policy V5 peer inputs and distribution must be arrays")
    if not 5 <= len(observations) <= 12 or len(peer_inputs) != len(observations):
        raise ValueError("scenario policy V5 peer observations must contain matching 5-12 rows")
    peer_input_by_id = {
        peer.get("peerId"): peer for peer in peer_inputs if isinstance(peer, Mapping)
    }
    if len(peer_input_by_id) != len(peer_inputs):
        raise ValueError("scenario policy V5 peer input IDs are missing or duplicated")
    peer_rows: list[dict[str, Any]] = []
    peer_ordinary_rows: list[dict[str, Any]] = []
    peer_capital_rows: list[dict[str, Any]] = []
    for observation in observations:
        if not isinstance(observation, Mapping):
            raise ValueError("scenario policy V5 peer distribution contains a non-object")
        peer_id = observation.get("peerId")
        peer_input = peer_input_by_id.get(peer_id)
        if not isinstance(peer_input, Mapping):
            raise ValueError(f"scenario policy V5 peer {peer_id!r} lacks its input ledger")
        peer_share = peer_input.get("shareCountBasis")
        peer_capital = peer_input.get("capitalClaimBasis")
        if not isinstance(peer_share, Mapping) or not isinstance(peer_capital, Mapping):
            raise ValueError(f"scenario policy V5 peer {peer_id!r} ledgers are incomplete")
        peer_rows.append({"input": peer_input, "observation": observation})
        for claim in peer_share.get("ordinaryDilutiveClaims", []):
            if not isinstance(claim, Mapping):
                raise ValueError(f"scenario policy V5 peer {peer_id!r} ordinary claim is not an object")
            peer_ordinary_rows.append({"peerId": peer_id, "claim": claim})
        for claim in peer_capital.get("claims", []):
            if not isinstance(claim, Mapping):
                raise ValueError(f"scenario policy V5 peer {peer_id!r} capital claim is not an object")
            peer_capital_rows.append({"peerId": peer_id, "claim": claim})

    funding = target_block.get("fundingBridge")
    if not isinstance(funding, Mapping):
        raise ValueError("scenario policy V5 fundingBridge must be an object")
    funding_values = {
        key: _v4_number(funding, key, "scenario policy V5 fundingBridge")
        for key in V5_FUNDING_CELLS
    }
    target_scenarios = target_block.get("scenarios")
    if not isinstance(target_scenarios, list):
        raise ValueError("scenario policy V5 targetBlock.scenarios must be an array")
    target_by_id = scenarios_by_id(target_scenarios)
    top_by_id = _scenario_values(canonical)
    for scenario_id in ("bear", "base", "bull"):
        target_scenario = target_by_id[scenario_id]
        top_scenario = top_by_id[scenario_id]
        if not isinstance(target_scenario.get("capitalClaimSettlements"), list):
            raise ValueError(f"scenario policy V5 {scenario_id} settlement ledger is missing")
        for key, value in target_scenario.items():
            if key in top_scenario and not _matches(top_scenario[key], value):
                raise ValueError(
                    f"scenario policy V5 top scenario {scenario_id}.{key} differs from target block"
                )

    decision = canonical.get("decision")
    dilution = decision.get("dilution") if isinstance(decision, Mapping) else None
    if not isinstance(dilution, Mapping):
        raise ValueError("scenario policy V5 canonical decision.dilution must be an object")
    base_final_shares = float(target_by_id["base"]["dilutedShares"])
    for field, expected in (
        ("basicShares", basic_shares),
        ("dilutedShares", base_final_shares),
        ("dilutionPct", base_final_shares / basic_shares - 1),
    ):
        if not _close(dilution.get(field), expected):
            raise ValueError(
                f"scenario policy V5 decision.dilution.{field} differs from the base-scenario final shares"
            )

    layout = v5_workbook_layout(
        peer_count=len(peer_rows),
        ordinary_claim_count=len(ordinary_claims),
        subject_capital_claim_count=len(subject_claims),
        peer_ordinary_claim_count=len(peer_ordinary_rows),
        peer_capital_claim_count=len(peer_capital_rows),
        threshold_group_count=len(threshold_groups),
        convertible_claim_count=len(subject_convertibles),
    )
    return {
        "scenarioPolicy": policy,
        "identity": identity,
        "anchors": anchors,
        "funding": funding_values,
        "distribution": distribution,
        "peerRows": peer_rows,
        "shareCountBasis": share_basis,
        "capitalClaimBasis": capital_basis,
        "ordinaryClaims": ordinary_claims,
        "subjectClaims": subject_claims,
        "subjectConvertibles": subject_convertibles,
        "peerOrdinaryRows": peer_ordinary_rows,
        "peerCapitalRows": peer_capital_rows,
        "thresholdGroups": threshold_groups,
        "targetScenarios": target_by_id,
        "basicShares": basic_shares,
        "ordinaryDilutiveShares": ordinary_dilutive_shares,
        "baseDilutedShares": base_diluted_shares,
        "layout": layout,
    }


def expected_v5_capital_claim_cell_sentinel_counts(
    canonical: Mapping[str, Any],
) -> dict[str, int]:
    """Return the exact V5 visible-ledger and solver row counts.

    ResearchRunV1 binds these counts alongside the fixed policy-identity cells so
    that a workbook audit cannot be substituted with one covering a shorter
    subject/peer ledger or a truncated piecewise-solver settlement surface.
    """

    contract = _v5_policy_contract(canonical)
    layout = contract["layout"]
    return {
        "peerObservationCount": layout["peer_count"],
        "subjectOrdinaryClaimCount": layout["ordinary_claim_count"],
        "subjectCapitalClaimCount": layout["subject_capital_claim_count"],
        "subjectConvertibleClaimCount": layout["convertible_claim_count"],
        "peerOrdinaryClaimCount": layout["peer_ordinary_claim_count"],
        "peerCapitalClaimCount": layout["peer_capital_claim_count"],
        "thresholdGroupCount": layout["threshold_group_count"],
        "solverCandidateCount": 3 * (layout["threshold_group_count"] + 1),
        "scenarioSettlementCount": sum(
            len(contract["targetScenarios"][scenario_id]["capitalClaimSettlements"])
            for scenario_id in ("bull", "base", "bear")
        ),
    }


def expected_v5_capital_claim_cell_sentinels(
    canonical: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the full canonical V5 valuation-ledger/solver cell readback map."""

    contract = _v5_policy_contract(canonical)
    layout = contract["layout"]
    policy = contract["scenarioPolicy"]
    anchors = contract["anchors"]
    share_basis = contract["shareCountBasis"]
    capital_basis = contract["capitalClaimBasis"]
    cells: dict[str, Any] = {}

    def put(ref: str, value: Any) -> None:
        cells[f"Valuation Model!{ref}"] = value

    put("B7", float(contract["targetScenarios"]["base"]["dilutedShares"]))
    put("B13", contract["basicShares"])
    put("B14", float(contract["targetScenarios"]["base"]["dilutedShares"]))
    put(
        "C14",
        float(contract["targetScenarios"]["base"]["dilutedShares"])
        / contract["basicShares"]
        - 1,
    )
    top_rows = {"bull": 17, "base": 18, "bear": 20}
    for scenario_id, row in top_rows.items():
        scenario = contract["targetScenarios"][scenario_id]
        for column, value in {
            "B": scenario["probability"],
            "C": float(scenario["revenue"]) / float(anchors["ltmRevenue"]["value"]) - 1,
            "D": scenario["grossMargin"],
            "E": scenario["forwardGrossProfitYield"],
            "F": scenario["commonValuePoolBeforeConvertibleClaims"],
            "G": scenario["targetPrice"],
            "K": scenario["dilutedShares"],
        }.items():
            put(f"{column}{row}", value)

    for field, ref in V5_FUNDING_CELLS.items():
        put(ref, contract["funding"][field])
    put(V5_PROFILE_CELL, V5_VALUATION_FORMULA_PROFILE)
    for field, ref in V5_HASH_CELLS.items():
        put(ref, policy[field])
    put(V5_SOLVER_TOLERANCE_CELL, 1e-12)

    for ref, value in {
        "B89": share_basis["schemaVersion"],
        "B90": share_basis["shareCountDate"],
        "B91": share_basis["unit"],
        "B92": share_basis["ordinaryDilutionDisposition"],
        "B93": share_basis["coverage"]["status"],
        "C93": share_basis["coverage"]["basis"],
        "D93": _v4_source_id_text(
            share_basis["coverage"]["sourceIds"],
            "V5 subject share coverage sourceIds",
        ),
        "E93": _v4_source_id_text(
            share_basis["coverage"]["primarySourceIds"],
            "V5 subject share coverage primarySourceIds",
        ),
        "B94": contract["basicShares"],
        "C94": share_basis["basicSharesOutstanding"]["basis"],
        "D94": _v4_source_id_text(
            share_basis["basicSharesOutstanding"]["sourceIds"],
            "V5 subject basic sourceIds",
        ),
        "E94": _v4_source_id_text(
            share_basis["basicSharesOutstanding"]["primarySourceIds"],
            "V5 subject basic primarySourceIds",
        ),
        "B95": contract["ordinaryDilutiveShares"],
        "B96": contract["baseDilutedShares"],
    }.items():
        put(ref, value)
    for index, claim in enumerate(contract["ordinaryClaims"]):
        row = V5_ORDINARY_CLAIM_FIRST_ROW + index
        for column, value in zip(
            "ABCDEF",
            (
                claim["claimId"],
                claim["claimType"],
                claim["incrementalShares"],
                claim["basis"],
                _v4_source_id_text(
                    claim["sourceIds"], f"V5 ordinary claim {index} sourceIds"
                ),
                _v4_source_id_text(
                    claim["primarySourceIds"],
                    f"V5 ordinary claim {index} primarySourceIds",
                ),
            ),
        ):
            put(f"{column}{row}", value)

    summary_first = layout["subject_capital_summary_first"]
    for ref, value in {
        f"B{summary_first}": capital_basis["schemaVersion"],
        f"B{summary_first + 1}": capital_basis["claimDate"],
        f"B{summary_first + 2}": capital_basis["currency"],
        f"B{summary_first + 3}": capital_basis["coverage"]["status"],
        f"C{summary_first + 3}": capital_basis["coverage"]["basis"],
        f"D{summary_first + 3}": _v4_source_id_text(
            capital_basis["coverage"]["sourceIds"],
            "V5 subject capital coverage sourceIds",
        ),
        f"E{summary_first + 3}": _v4_source_id_text(
            capital_basis["coverage"]["primarySourceIds"],
            "V5 subject capital coverage primarySourceIds",
        ),
        f"B{summary_first + 4}": float(anchors["convertibleDebt"]["value"]),
        f"B{summary_first + 5}": float(anchors["preferredEquity"]["value"]),
        f"B{summary_first + 6}": len(contract["subjectClaims"]),
    }.items():
        put(ref, value)
    for index, claim in enumerate(contract["subjectClaims"]):
        row = layout["subject_claim_first"] + index
        threshold = (
            float(claim["seniorClaimValue"])
            / float(claim["maximumConversionShares"])
            if claim["claimType"] in {"convertible_debt", "convertible_preferred"}
            else ""
        )
        for column, value in zip(
            "ABCDEFGHIJKLMN",
            (
                claim["claimId"],
                claim["claimType"],
                claim["includedInAnchor"],
                claim["anchorValue"],
                claim["seniorClaimValue"],
                claim["maximumConversionShares"],
                threshold,
                claim["payoffModel"],
                claim["conversionShareBasis"],
                claim["offsetDisposition"],
                claim["horizonCashDistributions"],
                claim["distributionTreatment"],
                _v4_source_id_text(
                    claim["sourceIds"], f"V5 subject capital claim {index} sourceIds"
                ),
                _v4_source_id_text(
                    claim["primarySourceIds"],
                    f"V5 subject capital claim {index} primarySourceIds",
                ),
            ),
        ):
            put(f"{column}{row}", value)

    peer_observation_by_id = {
        peer["observation"]["peerId"]: peer["observation"]
        for peer in contract["peerRows"]
    }
    peer_input_by_id = {
        peer["observation"]["peerId"]: peer["input"]
        for peer in contract["peerRows"]
    }
    for index, peer in enumerate(contract["peerRows"]):
        row = V5_PEER_FIRST_ROW + index
        raw = peer["input"]
        observation = peer["observation"]
        for column, value in {
            "A": observation["peerId"],
            "B": observation["ticker"],
            "C": raw["currentPrice"]["value"],
            "D": observation["basicSharesOutstanding"],
            "E": observation["ordinaryDilutiveShares"],
            "F": observation["baseDilutedShares"],
            "G": raw["totalDebt"]["value"],
            "H": raw["convertibleDebt"]["value"],
            "I": observation["straightDebtLocalCurrencyMillions"],
            "J": observation["leaseLiabilitiesLocalCurrencyMillions"],
            "K": observation["nonControllingInterestsLocalCurrencyMillions"],
            "L": observation["fixedPreferredClaimsLocalCurrencyMillions"],
            "M": observation["convertibleCapitalClaimValueLocalCurrencyMillions"],
            "N": observation["cashAndEquivalentsLocalCurrencyMillions"],
            "O": observation["equityValueLocalCurrencyMillions"],
            "P": observation["enterpriseValueLocalCurrencyMillions"],
            "Q": observation["forwardRevenueLocalCurrencyMillions"],
            "R": observation["forwardGrossMargin"],
            "S": observation["forwardGrossProfitLocalCurrencyMillions"],
            "T": observation["forwardGrossProfitYield"],
            "U": observation["ultimateParentId"],
            "V": "qualified",
        }.items():
            put(f"{column}{row}", value)
        peer_share = raw["shareCountBasis"]
        share_row = layout["peer_share_first"] + index
        for column, value in zip(
            "ABCDEFGHIJKLM",
            (
                observation["peerId"],
                peer_share["schemaVersion"],
                peer_share["shareCountDate"],
                peer_share["unit"],
                peer_share["ordinaryDilutionDisposition"],
                peer_share["coverage"]["status"],
                peer_share["coverage"]["basis"],
                _v4_source_id_text(
                    peer_share["coverage"]["sourceIds"],
                    f"V5 peer {index} share coverage sourceIds",
                ),
                _v4_source_id_text(
                    peer_share["coverage"]["primarySourceIds"],
                    f"V5 peer {index} share coverage primarySourceIds",
                ),
                peer_share["basicSharesOutstanding"]["value"],
                peer_share["basicSharesOutstanding"]["basis"],
                _v4_source_id_text(
                    peer_share["basicSharesOutstanding"]["sourceIds"],
                    f"V5 peer {index} basic sourceIds",
                ),
                _v4_source_id_text(
                    peer_share["basicSharesOutstanding"]["primarySourceIds"],
                    f"V5 peer {index} basic primarySourceIds",
                ),
            ),
        ):
            put(f"{column}{share_row}", value)
    for index, row_value in enumerate(contract["peerOrdinaryRows"]):
        row = layout["peer_ordinary_first"] + index
        claim = row_value["claim"]
        for column, value in zip(
            "ABCDEFG",
            (
                row_value["peerId"],
                claim["claimId"],
                claim["claimType"],
                claim["incrementalShares"],
                claim["basis"],
                _v4_source_id_text(
                    claim["sourceIds"], f"V5 peer ordinary claim {index} sourceIds"
                ),
                _v4_source_id_text(
                    claim["primarySourceIds"],
                    f"V5 peer ordinary claim {index} primarySourceIds",
                ),
            ),
        ):
            put(f"{column}{row}", value)
    for index, row_value in enumerate(contract["peerCapitalRows"]):
        row = layout["peer_capital_first"] + index
        peer_id = row_value["peerId"]
        claim = row_value["claim"]
        threshold = (
            float(claim["seniorClaimValue"])
            / float(claim["maximumConversionShares"])
            if claim["claimType"] in {"convertible_debt", "convertible_preferred"}
            else ""
        )
        if threshold == "":
            settlement = "fixed_senior_claim"
            economic_value = float(claim["seniorClaimValue"])
        else:
            matching = next(
                item
                for item in peer_observation_by_id[peer_id][
                    "convertibleCapitalClaimValues"
                ]
                if item["claimId"] == claim["claimId"]
            )
            settlement = matching["settlement"]
            economic_value = matching["economicClaimValue"]
        for column, value in zip(
            "ABCDEFGHIJKLMNOPQR",
            (
                peer_id,
                claim["claimId"],
                claim["claimType"],
                claim["includedInAnchor"],
                claim["anchorValue"],
                claim["seniorClaimValue"],
                claim["maximumConversionShares"],
                threshold,
                claim["payoffModel"],
                claim["conversionShareBasis"],
                claim["offsetDisposition"],
                claim["horizonCashDistributions"],
                claim["distributionTreatment"],
                float(peer_input_by_id[peer_id]["currentPrice"]["value"]),
                settlement,
                economic_value,
                _v4_source_id_text(
                    claim["sourceIds"], f"V5 peer capital claim {index} sourceIds"
                ),
                _v4_source_id_text(
                    claim["primarySourceIds"],
                    f"V5 peer capital claim {index} primarySourceIds",
                ),
            ),
        ):
            put(f"{column}{row}", value)

    for quantile, ref in V5_QUANTILE_CELLS.items():
        put(ref, float(contract["distribution"][quantile]))
    for index, group in enumerate(contract["thresholdGroups"]):
        row = layout["solver_group_first"] + index
        for column, value in {
            "A": index + 1,
            "B": ", ".join(claim["claimId"] for claim in group["claims"]),
            "C": group["threshold"],
            "D": math.fsum(
                float(claim["seniorClaimValue"]) for claim in group["claims"]
            ),
            "E": math.fsum(
                float(claim["maximumConversionShares"])
                for claim in group["claims"]
            ),
            "F": len(group["claims"]),
        }.items():
            put(f"{column}{row}", value)
    thresholds = [group["threshold"] for group in contract["thresholdGroups"]]
    for scenario_id in ("bull", "base", "bear"):
        scenario = contract["targetScenarios"][scenario_id]
        for converted_count, row in enumerate(
            layout["solver_candidate_rows"][scenario_id]
        ):
            converted_groups = contract["thresholdGroups"][:converted_count]
            unconverted_groups = contract["thresholdGroups"][converted_count:]
            converted_senior = math.fsum(
                float(claim["seniorClaimValue"])
                for group in converted_groups
                for claim in group["claims"]
            )
            converted_shares = math.fsum(
                float(claim["maximumConversionShares"])
                for group in converted_groups
                for claim in group["claims"]
            )
            unconverted_senior = math.fsum(
                float(claim["seniorClaimValue"])
                for group in unconverted_groups
                for claim in group["claims"]
            )
            common_pool = float(scenario["commonValuePoolBeforeConvertibleClaims"])
            candidate_price = (common_pool - unconverted_senior) / (
                contract["baseDilutedShares"] + converted_shares
            )
            lower = thresholds[converted_count - 1] if converted_count else ""
            upper = (
                thresholds[converted_count]
                if converted_count < len(thresholds)
                else ""
            )
            lower_ok = int(lower == "" or candidate_price >= lower - 1e-12)
            upper_ok = int(upper == "" or candidate_price < upper - 1e-12)
            for column, value in {
                "A": scenario_id,
                "B": converted_count,
                "C": lower,
                "D": upper,
                "E": converted_senior,
                "F": converted_shares,
                "G": unconverted_senior,
                "H": common_pool,
                "I": candidate_price,
                "J": lower_ok,
                "K": upper_ok,
                "L": int(candidate_price > 0 and lower_ok and upper_ok),
            }.items():
                put(f"{column}{row}", value)
        summary_row = layout["solver_summary_rows"][scenario_id]
        for column, value in {
            "A": scenario_id,
            "B": 1,
            "C": scenario["preContingentTargetPrice"],
            "D": scenario["incrementalConvertibleShares"],
            "E": scenario["postConversionShares"],
            "F": scenario["convertibleDilutionFactor"],
            "G": scenario["incrementalContingentShares"],
            "H": scenario["dilutedShares"],
            "I": scenario["contingentDilutionFactor"],
            "J": scenario["dilutionFactor"],
            "K": scenario["targetPrice"],
        }.items():
            put(f"{column}{summary_row}", value)
    settlement_row = layout["settlement_first"]
    for scenario_id in ("bull", "base", "bear"):
        for settlement in contract["targetScenarios"][scenario_id][
            "capitalClaimSettlements"
        ]:
            for column, value in zip(
                "ABCDEFGH",
                (
                    scenario_id,
                    settlement["claimId"],
                    settlement["claimType"],
                    settlement["conversionThreshold"],
                    settlement["seniorClaimValue"],
                    settlement["maximumConversionShares"],
                    settlement["settlement"],
                    settlement["economicClaimValue"],
                ),
            ):
                put(f"{column}{settlement_row}", value)
            settlement_row += 1
    return cells


def _source_ids(value: Any, path: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"{path} must be a nonempty source-ID array")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f"{path} must contain only nonblank source-ID strings")
    if len(set(value)) != len(value):
        raise ValueError(f"{path} must not contain duplicate source IDs")
    return value


def _canonical_financial_history(canonical: Mapping[str, Any]) -> dict[str, Any]:
    value = canonical.get("financialHistory")
    if not isinstance(value, Mapping):
        raise ValueError("canonical.financialHistory must be an object")
    headers = value.get("headers")
    if (
        not isinstance(headers, list)
        or len(headers) != 6
        or any(not isinstance(item, str) or not item.strip() for item in headers)
        or len(set(headers)) != 6
    ):
        raise ValueError("canonical.financialHistory.headers must contain six distinct nonblank labels")
    values = value.get("valuesByMetric")
    sources = value.get("sourceIds")
    if not isinstance(values, Mapping) or not isinstance(sources, Mapping):
        raise ValueError("canonical.financialHistory valuesByMetric/sourceIds must be objects")
    allowed = set(FINANCIAL_METRIC_ROWS)
    if set(values) - allowed or set(sources) - allowed:
        raise ValueError("canonical.financialHistory contains an unsupported metric")
    if set(values) != set(sources):
        raise ValueError("canonical.financialHistory sourceIds keys must match valuesByMetric")
    if not REQUIRED_FINANCIAL_METRICS.issubset(values):
        raise ValueError("canonical.financialHistory is missing a required metric")
    for metric, metric_values in values.items():
        if not isinstance(metric_values, list) or len(metric_values) != 6:
            raise ValueError(f"canonical.financialHistory.valuesByMetric.{metric} must have six periods")
        if any(item is not None and not _number(item) for item in metric_values):
            raise ValueError(f"canonical.financialHistory.valuesByMetric.{metric} contains an invalid value")
        if not any(_number(item) for item in metric_values):
            raise ValueError(f"canonical.financialHistory.valuesByMetric.{metric} is blank")
        _source_ids(sources[metric], f"canonical.financialHistory.sourceIds.{metric}")
    return {"headers": headers, "valuesByMetric": values, "sourceIds": sources}


def _derived_financial_values(values: Mapping[str, Any]) -> dict[str, list[float | None]]:
    def metric(name: str) -> list[Any]:
        raw = values.get(name)
        return raw if isinstance(raw, list) and len(raw) == 6 else [None] * 6

    revenue = metric("Revenue ($mm)")
    gross_profit = metric("Gross Profit ($mm)")
    opex = metric("Opex ($mm)")
    ebitda = metric("EBITDA ($mm)")
    ocf = metric("Operating Cash Flow ($mm)")
    capex = metric("Capex ($mm)")
    cash = metric("Cash & Equivalents ($mm)")
    debt = metric("Total Debt ($mm)")
    operating_income = metric("Operating Income ($mm)")

    def ratio(numerator: Any, denominator: Any) -> float | None:
        if not _number(numerator) or not _number(denominator) or float(denominator) == 0:
            return None
        return float(numerator) / float(denominator)

    revenue_growth: list[float | None] = [None]
    for index in range(1, 6):
        prior = revenue[index - 1]
        current = revenue[index]
        value = ratio(current, prior)
        revenue_growth.append(value - 1 if value is not None else None)

    free_cash_flow = [
        float(ocf[index]) - float(capex[index])
        if _number(ocf[index]) and _number(capex[index]) and float(capex[index]) > 0
        else None
        for index in range(6)
    ]
    net_debt = [
        float(debt[index]) - float(cash[index])
        if _number(debt[index]) and _number(cash[index])
        else None
        for index in range(6)
    ]
    return {
        "revenueGrowth": revenue_growth,
        "grossMargin": [ratio(gross_profit[index], revenue[index]) for index in range(6)],
        "opexPercentRevenue": [ratio(opex[index], revenue[index]) for index in range(6)],
        "ebitdaMargin": [ratio(ebitda[index], revenue[index]) for index in range(6)],
        "freeCashFlow": free_cash_flow,
        "fcfMargin": [ratio(free_cash_flow[index], revenue[index]) for index in range(6)],
        "netDebt": net_debt,
        "netLeverage": [ratio(net_debt[index], ebitda[index]) for index in range(6)],
        "operatingMargin": [ratio(operating_income[index], revenue[index]) for index in range(6)],
    }


def _canonical_technical(canonical: Mapping[str, Any]) -> dict[str, Any]:
    technical = canonical.get("technicalSetup")
    if not isinstance(technical, Mapping):
        raise ValueError("canonical.technicalSetup must be an object")
    indicators = technical.get("indicators")
    if not isinstance(indicators, Mapping):
        raise ValueError("canonical.technicalSetup.indicators must be an object")
    source_display = "; ".join(_source_ids(technical.get("sourceIds"), "canonical.technicalSetup.sourceIds"))
    buy_range = technical.get("buyRange")
    if (
        not isinstance(buy_range, list)
        or len(buy_range) != 2
        or any(not _number(item) for item in buy_range)
        or float(buy_range[0]) > float(buy_range[1])
    ):
        raise ValueError("canonical.technicalSetup.buyRange must contain two numbers")
    result = {
        "asOfDate": technical.get("asOfDate"),
        "sourceIds": source_display,
        "currentPrice": technical.get("currentPrice"),
        "sma20": indicators.get("sma20"),
        "sma50": indicators.get("sma50"),
        "sma200": indicators.get("sma200"),
        "rsi14": indicators.get("rsi14"),
        "atr14": indicators.get("atr14"),
        "nearestSupport": technical.get("nearestSupport"),
        "nearestResistance": technical.get("nearestResistance"),
        "buyRange": json.dumps(buy_range, separators=(",", ":"), ensure_ascii=False),
        "posture": technical.get("posture"),
    }
    for field in ("currentPrice", "sma20", "sma50", "sma200", "rsi14", "atr14", "nearestSupport", "nearestResistance"):
        if not _number(result[field]):
            raise ValueError(f"canonical.technicalSetup.{field} must be numeric")
    if not isinstance(result["asOfDate"], str) or not result["asOfDate"].strip():
        raise ValueError("canonical.technicalSetup.asOfDate must be nonblank")
    if not isinstance(result["posture"], str) or not result["posture"].strip():
        raise ValueError("canonical.technicalSetup.posture must be nonblank")
    return result


def _canonical_earnings(canonical: Mapping[str, Any]) -> tuple[list[list[Any]], list[list[Any]]]:
    tracker = canonical.get("earningsTracker", {})
    if not isinstance(tracker, Mapping):
        raise ValueError("canonical.earningsTracker must be an object")
    result: list[list[list[Any]]] = []
    for field, limit in (("rows", 8), ("catalystSetupRows", 10)):
        rows = tracker.get(field, [])
        if not isinstance(rows, list) or len(rows) > limit:
            raise ValueError(f"canonical.earningsTracker.{field} exceeds its fixed capacity")
        if any(not isinstance(row, list) or len(row) != 12 for row in rows):
            raise ValueError(f"canonical.earningsTracker.{field} rows must contain exactly 12 columns")
        result.append(rows)
    return result[0], result[1]


def _matches(actual: Any, expected: Any) -> bool:
    if expected is None:
        return actual in (None, "")
    if _number(expected):
        return _close(actual, expected)
    return actual == expected


def _canonical_entry_range(value: Any, path: str, *, allow_null: bool = False) -> list[Any] | None:
    if value is None and allow_null:
        return None
    if (
        not isinstance(value, list)
        or len(value) != 2
        or any(not _number(item) or float(item) <= 0 for item in value)
        or float(value[0]) > float(value[1])
    ):
        suffix = " or null" if allow_null else ""
        raise ValueError(f"{path} must be an ascending two-number range{suffix}")
    return value


def _ranges_equal(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    return (
        isinstance(left, list)
        and isinstance(right, list)
        and len(left) == 2
        and len(right) == 2
        and all(_close(a, b) for a, b in zip(left, right))
    )


def _canonical_entry_sentinels(decision: Mapping[str, Any]) -> dict[str, Any]:
    policy = decision.get("entryPolicy")
    if not isinstance(policy, Mapping):
        raise ValueError("canonical.decision.entryPolicy must be an object")
    ceiling = decision.get("valuationEntryCeiling")
    if not _number(ceiling) or float(ceiling) <= 0:
        raise ValueError("canonical.decision.valuationEntryCeiling must be positive")
    technical = _canonical_entry_range(
        decision.get("technicalBuyRange"),
        "canonical.decision.technicalBuyRange",
    )
    actionable = _canonical_entry_range(
        decision.get("actionableBuyRange"),
        "canonical.decision.actionableBuyRange",
        allow_null=True,
    )
    binding = policy.get("bindingConstraint")
    if binding not in ENTRY_BINDING_CONSTRAINTS:
        raise ValueError("canonical.decision.entryPolicy.bindingConstraint is invalid")
    if not _number(policy.get("valuationEntryCeiling")) or not _close(
        policy["valuationEntryCeiling"], ceiling
    ):
        raise ValueError("canonical.decision.entryPolicy valuation ceiling differs from decision")
    if not _ranges_equal(policy.get("technicalBuyRange"), technical):
        raise ValueError("canonical.decision.entryPolicy technical range differs from decision")
    if not _ranges_equal(policy.get("actionableBuyRange"), actionable):
        raise ValueError("canonical.decision.entryPolicy actionable range differs from decision")
    if not _ranges_equal(decision.get("buyRange"), actionable):
        raise ValueError("canonical.decision.buyRange must alias actionableBuyRange")
    if (binding == "no_overlap") != (actionable is None):
        raise ValueError("canonical.decision entry binding constraint conflicts with actionable range")
    return {
        "setupBuyRange": actionable,
        "valuationEntryCeiling": ceiling,
        "technicalBuyRange": technical,
        "actionableBuyRange": actionable,
        "bindingConstraint": binding,
    }


def _entry_range_display(value: list[Any] | None) -> str:
    return (
        NO_ACTIONABLE_ENTRY_TEXT
        if value is None
        else json.dumps(value, separators=(",", ":"), ensure_ascii=False)
    )


def _entry_cell_matches(field: str, actual: Any, expected: Any) -> bool:
    if field in {"setupBuyRange", "technicalBuyRange", "actionableBuyRange"}:
        if expected is None:
            return actual == NO_ACTIONABLE_ENTRY_TEXT
        if not isinstance(actual, str):
            return False
        try:
            parsed = json.loads(actual)
        except json.JSONDecodeError:
            return False
        return _ranges_equal(parsed, expected)
    return _matches(actual, expected)


def _reported_anchor_number(value: Any, path: str) -> float:
    raw = value.get("value") if isinstance(value, Mapping) else value
    if not _number(raw):
        raise ValueError(f"{path} must be numeric or an object with a numeric value")
    return float(raw)


def _canonical_research_only(canonical: Mapping[str, Any]) -> dict[str, Any]:
    publication = canonical.get("publication")
    if not isinstance(publication, Mapping) or publication.get("mode") != "research_only":
        raise ValueError('canonical.publication.mode must be "research_only"')
    valuation = canonical.get("valuationModel")
    decision = canonical.get("decision")
    if not isinstance(valuation, Mapping):
        raise ValueError("canonical.valuationModel must be an object in research-only mode")
    if not isinstance(decision, Mapping):
        raise ValueError("canonical.decision must be an object in research-only mode")
    valuation_extras = set(valuation) - RESEARCH_ONLY_VALUATION_FIELDS
    valuation_missing = RESEARCH_ONLY_VALUATION_FIELDS - set(valuation)
    if valuation_extras:
        raise ValueError(
            "research-only valuationModel has forbidden valuation outputs: "
            f"{sorted(valuation_extras)}"
        )
    if valuation_missing:
        raise ValueError(
            f"research-only valuationModel is missing fields: {sorted(valuation_missing)}"
        )
    allowed_decision = RESEARCH_ONLY_DECISION_FIELDS | RESEARCH_ONLY_OPTIONAL_DECISION_FIELDS
    decision_extras = set(decision) - allowed_decision
    decision_missing = RESEARCH_ONLY_DECISION_FIELDS - set(decision)
    if decision_extras:
        raise ValueError(
            "research-only decision has forbidden investment outputs: "
            f"{sorted(decision_extras)}"
        )
    if decision_missing:
        raise ValueError(
            f"research-only decision is missing fields: {sorted(decision_missing)}"
        )
    if valuation.get("status") != "valuation_ineligible":
        raise ValueError('canonical.valuationModel.status must be "valuation_ineligible"')
    if decision.get("investmentDecisionStatus") != "not_issued":
        raise ValueError('canonical.decision.investmentDecisionStatus must be "not_issued"')

    current_price = _reported_anchor_number(
        valuation.get("currentPrice"), "canonical.valuationModel.currentPrice"
    )
    if current_price <= 0:
        raise ValueError("canonical.valuationModel.currentPrice must be positive")
    anchors = valuation.get("reportedAnchors")
    if not isinstance(anchors, Mapping):
        raise ValueError("canonical.valuationModel.reportedAnchors must be an object")
    expected_anchor_fields = {
        "ltmRevenue",
        "ltmOperatingIncome",
        "priorLtmRevenue",
        "priorLtmOperatingIncome",
        "dilutedShares",
    }
    if set(anchors) != expected_anchor_fields:
        raise ValueError(
            "canonical.valuationModel.reportedAnchors must contain the exact reported-anchor set"
        )
    reported_anchors = {
        field: _reported_anchor_number(
            anchors.get(field), f"canonical.valuationModel.reportedAnchors.{field}"
        )
        for field in expected_anchor_fields
    }
    if (
        reported_anchors["ltmRevenue"] <= 0
        or reported_anchors["priorLtmRevenue"] <= 0
        or reported_anchors["dilutedShares"] <= 0
    ):
        raise ValueError("research-only revenue and diluted-share anchors must be positive")
    if not isinstance(valuation.get("eligibility"), Mapping):
        raise ValueError("canonical.valuationModel.eligibility must be an object")

    technical = canonical.get("technicalSetup")
    if not isinstance(technical, Mapping):
        raise ValueError("canonical.technicalSetup must be an object")
    technical_range = _canonical_entry_range(
        technical.get("buyRange"), "canonical.technicalSetup.buyRange"
    )
    decision_technical_range = _canonical_entry_range(
        decision.get("technicalBuyRange"), "canonical.decision.technicalBuyRange"
    )
    if not _ranges_equal(technical_range, decision_technical_range):
        raise ValueError("canonical.decision.technicalBuyRange must preserve the technical range")
    if not _close(decision.get("currentPrice"), current_price):
        raise ValueError("canonical.decision.currentPrice differs from valuationModel")
    if decision.get("technicalPosture") != technical.get("posture"):
        raise ValueError("canonical.decision.technicalPosture differs from technicalSetup")
    listed = canonical.get("listedInstrument")
    if isinstance(listed, Mapping):
        instrument_id = listed.get("instrumentId")
        if decision.get("instrumentId") != instrument_id:
            raise ValueError("canonical.decision.instrumentId differs from listedInstrument")
        if technical.get("instrumentId") != instrument_id:
            raise ValueError("canonical.technicalSetup.instrumentId differs from listedInstrument")
    if decision.get("evidenceConfidence") not in {"high", "medium", "low"}:
        raise ValueError("canonical.decision.evidenceConfidence is not controlled")
    caveat = decision.get("technicalMonitoringCaveat")
    if not isinstance(caveat, str) or not re.search(r"\bmonitor(?:ing)?\b", caveat, re.I):
        raise ValueError("canonical.decision.technicalMonitoringCaveat must be monitoring-only")

    return {
        "valuation": valuation,
        "decision": decision,
        "currentPrice": current_price,
        "reportedAnchors": reported_anchors,
        "requiredPrice": current_price * 2,
        "entrySentinels": {
            "setupBuyRange": None,
            "valuationEntryCeiling": None,
            "technicalBuyRange": technical_range,
            "actionableBuyRange": None,
            "bindingConstraint": "valuation_unavailable",
        },
    }


def _required_formula_contract(
    *,
    research_only: bool = False,
    valuation_formula_profile: str | None = None,
    v4_peer_count: int | None = None,
    v4_ordinary_claim_count: int | None = None,
    v5_peer_count: int | None = None,
    v5_ordinary_claim_count: int | None = None,
    v5_subject_capital_claim_count: int | None = None,
    v5_peer_ordinary_claim_count: int | None = None,
    v5_peer_capital_claim_count: int | None = None,
    v5_threshold_group_count: int | None = None,
    v5_convertible_claim_count: int | None = None,
    v5_group_representative_rows: list[int] | None = None,
) -> dict[tuple[str, str], str]:
    if research_only and valuation_formula_profile is not None:
        raise ValueError("research-only workbooks cannot declare a valuation formula profile")
    if valuation_formula_profile not in (
        None,
        V4_VALUATION_FORMULA_PROFILE,
        V5_VALUATION_FORMULA_PROFILE,
    ):
        raise ValueError(f"unsupported valuation formula profile {valuation_formula_profile!r}")
    v4 = valuation_formula_profile == V4_VALUATION_FORMULA_PROFILE
    v5 = valuation_formula_profile == V5_VALUATION_FORMULA_PROFILE
    if v4 and (
        not isinstance(v4_peer_count, int)
        or isinstance(v4_peer_count, bool)
        or not 5 <= v4_peer_count <= 12
    ):
        raise ValueError("V4 formula contract requires a peer count from 5 through 12")
    if not v4 and v4_peer_count is not None:
        raise ValueError("v4_peer_count is only valid for the V4 formula profile")
    if v4 and (
        not isinstance(v4_ordinary_claim_count, int)
        or isinstance(v4_ordinary_claim_count, bool)
        or v4_ordinary_claim_count < 0
    ):
        raise ValueError("V4 formula contract requires a nonnegative ordinary claim count")
    if not v4 and v4_ordinary_claim_count is not None:
        raise ValueError(
            "v4_ordinary_claim_count is only valid for the V4 formula profile"
        )
    v5_values = {
        "peer_count": v5_peer_count,
        "ordinary_claim_count": v5_ordinary_claim_count,
        "subject_capital_claim_count": v5_subject_capital_claim_count,
        "peer_ordinary_claim_count": v5_peer_ordinary_claim_count,
        "peer_capital_claim_count": v5_peer_capital_claim_count,
        "threshold_group_count": v5_threshold_group_count,
        "convertible_claim_count": v5_convertible_claim_count,
    }
    v5_layout: dict[str, Any] | None = None
    if v5:
        if any(value is None for value in v5_values.values()):
            raise ValueError("V5 formula contract requires every ledger and solver count")
        v5_layout = v5_workbook_layout(**v5_values)  # type: ignore[arg-type]
        if (
            not isinstance(v5_group_representative_rows, list)
            or len(v5_group_representative_rows) != v5_threshold_group_count
            or any(
                not isinstance(row, int)
                or isinstance(row, bool)
                or not v5_layout["subject_claim_first"] <= row <= v5_layout["subject_claim_last"]
                for row in v5_group_representative_rows
            )
        ):
            raise ValueError("V5 formula contract requires one subject-claim representative row per threshold group")
    else:
        if any(value is not None for value in v5_values.values()) or v5_group_representative_rows is not None:
            raise ValueError("V5 counts are only valid for the V5 formula profile")
    formulas: dict[tuple[str, str], str] = {}
    formulas[("Summary", "C26")] = SUMMARY_FINANCIAL_CONTEXT_FORMULA
    for ref, formula in SUMMARY_MODEL_OUTPUT_FORMULAS.items():
        formulas[("Summary", ref)] = formula
    scenario_rows = (17, 18, 19, 20, 21) if research_only else (17, 18, 20)
    for row in scenario_rows:
        guard = 'IF($B$12="policy_ineligible","",' if research_only else ""
        close_guard = ")" if research_only else ""
        if v5:
            scenario_id = {17: "bull", 18: "base", 20: "bear"}[row]
            summary_row = v5_layout["solver_summary_rows"][scenario_id]  # type: ignore[index]
            formulas[("Valuation Model", f"E{row}")] = (
                f'={V5_SCENARIO_QUANTILE_CELLS[scenario_id]}'
            )
            formulas[("Valuation Model", f"F{row}")] = (
                f'=IF(COUNT($B$8,C{row},D{row},E{row},$B$60)<5,"",'
                f'IFERROR(($B$8*(1+C{row})*D{row}/E{row})+$B$60,""))'
            )
            formulas[("Valuation Model", f"G{row}")] = f'=$K${summary_row}'
            formulas[("Valuation Model", f"K{row}")] = f'=$H${summary_row}'
        elif v4:
            formulas[("Valuation Model", f"E{row}")] = (
                f'={V4_SCENARIO_QUANTILE_CELLS[{17: "bull", 18: "base", 20: "bear"}[row]]}'
            )
            formulas[("Valuation Model", f"F{row}")] = (
                f'=IF(COUNT($B$8,C{row},D{row},E{row},$B$50)<5,"",'
                f'IFERROR(($B$8*(1+C{row})*D{row}/E{row})+$B$50,""))'
            )
            formulas[("Valuation Model", f"G{row}")] = (
                f'=IF(COUNT(F{row},K{row})<2,"",IFERROR(F{row}/K{row},""))'
            )
        else:
            formulas[("Valuation Model", f"F{row}")] = (
                f'={guard}IF(COUNT($B$8,C{row},D{row})<3,"",IFERROR($B$8*(1+C{row})*D{row},"")){close_guard}'
            )
            formulas[("Valuation Model", f"G{row}")] = (
                f'={guard}IF(COUNT($B$6,$B$7,$B$9,F{row},E{row},K{row})<6,"",'
                f'IFERROR($B$6*(F{row}/$B$9)*E{row}*($B$7/K{row}),"")){close_guard}'
            )
        formulas[("Valuation Model", f"H{row}")] = (
            f'={guard}IF(OR(G{row}="",NOT(ISNUMBER($B$6))),"",IFERROR(G{row}/$B$6-1,"")){close_guard}'
        )
        formulas[("Valuation Model", f"I{row}")] = (
            f'={guard}IF(H{row}="","",IFERROR(B{row}*H{row},"")){close_guard}'
        )
    formulas.update(
        ({
            ("Valuation Model", "B25"): '=IF($B$12="policy_ineligible","",SUM(B17:B21))',
            ("Valuation Model", "B26"): '=IF($B$12="policy_ineligible","",SUM(I17:I21))',
            ("Valuation Model", "B27"): '=IF($B$12="policy_ineligible","",SUMIF(H17:H21,"<0",B17:B21))',
            ("Valuation Model", "B28"): '=IF($B$12="policy_ineligible","",G18)',
            ("Valuation Model", "B29"): '=IF($B$12="policy_ineligible","",SUMPRODUCT(B17:B21,G17:G21))',
            ("Valuation Model", "B30"): '=IF($B$12="policy_ineligible","",IF(B27=0,0,-SUMIF(H17:H21,"<0",I17:I21)/B27))',
            ("Valuation Model", "B33"): '=IF(ISNUMBER(B6),B6*2,"")',
            ("Decision", "B25"): '=IF(\'Valuation Model\'!B12="policy_ineligible","",\'Valuation Model\'!B26)',
            ("Decision", "B26"): (
                '=IF(\'Valuation Model\'!B12="policy_ineligible","not_issued",'
                'IF(\'Valuation Model\'!G18>=\'Valuation Model\'!B33,"credible",'
                'IF(\'Valuation Model\'!G17>=\'Valuation Model\'!B33,"bull_case_only","not_credible")))'
            ),
        } if research_only else {
            ("Valuation Model", "B25"): "=SUM(B17:B21)",
            ("Valuation Model", "B26"): "=SUM(I17:I21)",
            ("Valuation Model", "B27"): '=SUMIF(H17:H21,"<0",B17:B21)',
            ("Valuation Model", "B28"): "=G18",
            ("Valuation Model", "B29"): "=SUMPRODUCT(B17:B21,G17:G21)",
            ("Valuation Model", "B30"): '=IF(B27=0,0,-SUMIF(H17:H21,"<0",I17:I21)/B27)',
            ("Valuation Model", "B33"): '=IF(ISNUMBER(B6),B6*2,"")',
            ("Valuation Model", "C14"): '=IF(B13=0,"",B14/B13-1)',
            ("Decision", "B26"): (
                '=IF(\'Valuation Model\'!G18>=\'Valuation Model\'!B33,"credible",'
                'IF(\'Valuation Model\'!G17>=\'Valuation Model\'!B33,"bull_case_only","not_credible"))'
            ),
        })
    )
    if v4:
        claim_last_row = V4_ORDINARY_CLAIM_FIRST_ROW + max(
            1, v4_ordinary_claim_count
        ) - 1
        formulas[("Valuation Model", "B7")] = "=$B$14"
        formulas[("Valuation Model", "B13")] = "=$B$82"
        formulas[("Valuation Model", "B14")] = "=$B$84"
        formulas[("Valuation Model", "B47")] = "=SUM(B43:B46)"
        formulas[("Valuation Model", "B50")] = "=B42+B48-B49-B47"
        formulas[("Valuation Model", "B83")] = (
            f"=SUM(C{V4_ORDINARY_CLAIM_FIRST_ROW}:C{claim_last_row})"
        )
        formulas[("Valuation Model", "B84")] = "=B82+B83"
        for row in range(V4_PEER_FIRST_ROW, V4_PEER_LAST_ROW + 1):
            formulas[("Valuation Model", f"E{row}")] = (
                f'=IF(COUNT(C{row},D{row})<2,"",IFERROR(C{row}*D{row},""))'
            )
            formulas[("Valuation Model", f"G{row}")] = (
                f'=IF(COUNT(E{row},F{row})<2,"",IFERROR(E{row}/F{row},""))'
            )
        peer_yield_range = f"G57:G{56 + v4_peer_count}"
        formulas[("Valuation Model", "B71")] = (
            f'=IF(COUNT({peer_yield_range})=0,"",SMALL({peer_yield_range},'
            f'ROUNDUP(COUNT({peer_yield_range})*0.25,0)))'
        )
        formulas[("Valuation Model", "B72")] = (
            f'=IF(COUNT({peer_yield_range})=0,"",SMALL({peer_yield_range},'
            f'ROUNDUP(COUNT({peer_yield_range})*0.50,0)))'
        )
        formulas[("Valuation Model", "B73")] = (
            f'=IF(COUNT({peer_yield_range})=0,"",SMALL({peer_yield_range},'
            f'ROUNDUP(COUNT({peer_yield_range})*0.75,0)))'
        )
    if v5:
        assert v5_layout is not None
        subject_first = v5_layout["subject_claim_first"]
        subject_last = v5_layout["subject_claim_last"]
        formulas[("Valuation Model", "B7")] = "=$B$14"
        formulas[("Valuation Model", "B13")] = "=$B$94"
        formulas[("Valuation Model", "B14")] = (
            f'=$H${v5_layout["solver_summary_rows"]["base"]}'
        )
        formulas[("Valuation Model", "B45")] = "=B43-B44"
        formulas[("Valuation Model", "B48")] = (
            f'=SUMIFS($E${subject_first}:$E${subject_last},$B${subject_first}:$B${subject_last},"nonconvertible_preferred")'
        )
        formulas[("Valuation Model", "B50")] = "=SUM(B45:B46,B48:B49)"
        formulas[("Valuation Model", "B51")] = (
            f'=SUMIFS($K${subject_first}:$K${subject_last},$L${subject_first}:$L${subject_last},"additional_funding_outflow")'
        )
        formulas[("Valuation Model", "B53")] = "=B52*1.5"
        formulas[("Valuation Model", "B55")] = "=MIN(0,B53,B54)"
        formulas[("Valuation Model", "B57")] = "=B56*1.5"
        formulas[("Valuation Model", "B59")] = "=MAX(B57,B58)"
        formulas[("Valuation Model", "B60")] = "=B42+B55-B59-B50-B51"
        formulas[("Valuation Model", "B95")] = (
            f'=SUM(C{V5_ORDINARY_CLAIM_FIRST_ROW}:C{v5_layout["ordinary_claim_last"]})'
        )
        formulas[("Valuation Model", "B96")] = "=B94+B95"
        capital_summary_first = v5_layout["subject_capital_summary_first"]
        formulas[("Valuation Model", f"B{capital_summary_first + 4}")] = (
            f'=SUMIFS($D${subject_first}:$D${subject_last},$B${subject_first}:$B${subject_last},"convertible_debt")'
        )
        formulas[("Valuation Model", f"B{capital_summary_first + 5}")] = (
            f'=SUMIFS($D${subject_first}:$D${subject_last},$B${subject_first}:$B${subject_last},"convertible_preferred")+'
            f'SUMIFS($D${subject_first}:$D${subject_last},$B${subject_first}:$B${subject_last},"nonconvertible_preferred")'
        )
        formulas[("Valuation Model", f"B{capital_summary_first + 6}")] = (
            f'=COUNTA($A${subject_first}:$A${subject_last})'
        )
        for index in range(v5_subject_capital_claim_count):  # type: ignore[arg-type]
            row = subject_first + index
            formulas[("Valuation Model", f"G{row}")] = (
                f'=IF(OR(B{row}="convertible_debt",B{row}="convertible_preferred"),E{row}/F{row},"")'
            )
        peer_ordinary_first = v5_layout["peer_ordinary_first"]
        peer_ordinary_last = v5_layout["peer_ordinary_last"]
        peer_capital_first = v5_layout["peer_capital_first"]
        peer_capital_last = v5_layout["peer_capital_last"]
        for index in range(v5_peer_count):  # type: ignore[arg-type]
            row = V5_PEER_FIRST_ROW + index
            peer_share_row = v5_layout["peer_share_first"] + index
            formulas[("Valuation Model", f"D{row}")] = f'=$J${peer_share_row}'
            formulas[("Valuation Model", f"E{row}")] = (
                f'=SUMIF($A${peer_ordinary_first}:$A${peer_ordinary_last},A{row},$D${peer_ordinary_first}:$D${peer_ordinary_last})'
            )
            formulas[("Valuation Model", f"F{row}")] = f'=D{row}+E{row}'
            formulas[("Valuation Model", f"I{row}")] = f'=G{row}-H{row}'
            formulas[("Valuation Model", f"L{row}")] = (
                f'=SUMIFS($F${peer_capital_first}:$F${peer_capital_last},$A${peer_capital_first}:$A${peer_capital_last},A{row},$C${peer_capital_first}:$C${peer_capital_last},"nonconvertible_preferred")'
            )
            formulas[("Valuation Model", f"M{row}")] = (
                f'=SUMIFS($P${peer_capital_first}:$P${peer_capital_last},$A${peer_capital_first}:$A${peer_capital_last},A{row},$C${peer_capital_first}:$C${peer_capital_last},"convertible_debt")+'
                f'SUMIFS($P${peer_capital_first}:$P${peer_capital_last},$A${peer_capital_first}:$A${peer_capital_last},A{row},$C${peer_capital_first}:$C${peer_capital_last},"convertible_preferred")'
            )
            formulas[("Valuation Model", f"O{row}")] = f'=C{row}*F{row}'
            formulas[("Valuation Model", f"P{row}")] = f'=O{row}+I{row}+J{row}+K{row}+L{row}+M{row}-N{row}'
            formulas[("Valuation Model", f"S{row}")] = f'=Q{row}*R{row}'
            formulas[("Valuation Model", f"T{row}")] = f'=S{row}/P{row}'
        for index in range(v5_peer_capital_claim_count):  # type: ignore[arg-type]
            row = peer_capital_first + index
            formulas[("Valuation Model", f"H{row}")] = f'=IF(G{row}>0,F{row}/G{row},"")'
            formulas[("Valuation Model", f"N{row}")] = (
                f'=SUMIF($A${V5_PEER_FIRST_ROW}:$A${V5_PEER_LAST_ROW},A{row},$C${V5_PEER_FIRST_ROW}:$C${V5_PEER_LAST_ROW})'
            )
            formulas[("Valuation Model", f"O{row}")] = (
                f'=IF(OR(C{row}="convertible_debt",C{row}="convertible_preferred"),IF(G{row}*N{row}>=F{row},"as_converted","senior_claim"),"fixed_senior_claim")'
            )
            formulas[("Valuation Model", f"P{row}")] = (
                f'=IF(OR(C{row}="convertible_debt",C{row}="convertible_preferred"),MAX(F{row},G{row}*N{row}),F{row})'
            )
        peer_yield_range = f"T{V5_PEER_FIRST_ROW}:T{V5_PEER_FIRST_ROW + v5_peer_count - 1}"  # type: ignore[operator]
        for percentile, ref in ((0.25, "B83"), (0.50, "B84"), (0.75, "B85")):
            formulas[("Valuation Model", ref)] = (
                f'=IF(COUNT({peer_yield_range})=0,"",SMALL({peer_yield_range},'
                f'ROUNDUP(COUNT({peer_yield_range})*{percentile:.2f},0)))'
            )
        for index, representative_row in enumerate(v5_group_representative_rows or []):
            row = v5_layout["solver_group_first"] + index
            formulas[("Valuation Model", f"C{row}")] = f'=$G${representative_row}'
            formulas[("Valuation Model", f"D{row}")] = (
                f'=SUMIF($G${subject_first}:$G${subject_last},C{row},$E${subject_first}:$E${subject_last})'
            )
            formulas[("Valuation Model", f"E{row}")] = (
                f'=SUMIF($G${subject_first}:$G${subject_last},C{row},$F${subject_first}:$F${subject_last})'
            )
            formulas[("Valuation Model", f"F{row}")] = (
                f'=COUNTIF($G${subject_first}:$G${subject_last},C{row})'
            )
        top_rows = {"bull": 17, "base": 18, "bear": 20}
        group_count = v5_threshold_group_count  # type: ignore[assignment]
        for scenario_id in ("bull", "base", "bear"):
            for converted_count, row in enumerate(v5_layout["solver_candidate_rows"][scenario_id]):
                lower_row = v5_layout["solver_group_first"] + converted_count - 1
                upper_row = v5_layout["solver_group_first"] + converted_count
                converted_last = v5_layout["solver_group_first"] + converted_count - 1
                formulas[("Valuation Model", f"C{row}")] = '=""' if converted_count == 0 else f'=$C${lower_row}'
                formulas[("Valuation Model", f"D{row}")] = '=""' if converted_count == group_count else f'=$C${upper_row}'
                formulas[("Valuation Model", f"E{row}")] = "=0" if converted_count == 0 else f'=SUM($D${v5_layout["solver_group_first"]}:$D${converted_last})'
                formulas[("Valuation Model", f"F{row}")] = "=0" if converted_count == 0 else f'=SUM($E${v5_layout["solver_group_first"]}:$E${converted_last})'
                formulas[("Valuation Model", f"G{row}")] = (
                    "=0" if group_count == 0 else
                    f'=SUM($D${v5_layout["solver_group_first"]}:$D${v5_layout["solver_group_first"] + group_count - 1})-E{row}'
                )
                formulas[("Valuation Model", f"H{row}")] = f'=$F${top_rows[scenario_id]}'
                formulas[("Valuation Model", f"I{row}")] = (
                    f'=IFERROR((H{row}-G{row})/($B$96+F{row}),"")'
                )
                formulas[("Valuation Model", f"J{row}")] = f'=IF(C{row}="",1,IF(I{row}>=C{row}-$B$66,1,0))'
                formulas[("Valuation Model", f"K{row}")] = f'=IF(D{row}="",1,IF(I{row}<D{row}-$B$66,1,0))'
                formulas[("Valuation Model", f"L{row}")] = f'=IF(AND(I{row}>0,J{row}=1,K{row}=1),1,0)'
        for scenario_id in ("bull", "base", "bear"):
            row = v5_layout["solver_summary_rows"][scenario_id]
            candidate_rows = v5_layout["solver_candidate_rows"][scenario_id]
            first, last = candidate_rows[0], candidate_rows[-1]
            formulas[("Valuation Model", f"B{row}")] = f'=SUM(L{first}:L{last})'
            formulas[("Valuation Model", f"C{row}")] = f'=IF(B{row}=1,SUMPRODUCT(I{first}:I{last},L{first}:L{last}),"")'
            formulas[("Valuation Model", f"D{row}")] = f'=SUMPRODUCT(F{first}:F{last},L{first}:L{last})'
            formulas[("Valuation Model", f"E{row}")] = f'=$B$96+D{row}'
            formulas[("Valuation Model", f"F{row}")] = f'=$B$96/E{row}'
            formulas[("Valuation Model", f"H{row}")] = f'=E{row}+G{row}'
            formulas[("Valuation Model", f"I{row}")] = f'=E{row}/H{row}'
            formulas[("Valuation Model", f"J{row}")] = f'=$B$96/H{row}'
            formulas[("Valuation Model", f"K{row}")] = f'=C{row}*I{row}'
        settlement_row = v5_layout["settlement_first"]
        for scenario_id in ("bull", "base", "bear"):
            summary_row = v5_layout["solver_summary_rows"][scenario_id]
            for _ in range(v5_convertible_claim_count):  # type: ignore[arg-type]
                row = settlement_row
                formulas[("Valuation Model", f"D{row}")] = (
                    f'=SUMIF($A${subject_first}:$A${subject_last},B{row},$G${subject_first}:$G${subject_last})'
                )
                formulas[("Valuation Model", f"E{row}")] = (
                    f'=SUMIF($A${subject_first}:$A${subject_last},B{row},$E${subject_first}:$E${subject_last})'
                )
                formulas[("Valuation Model", f"F{row}")] = (
                    f'=SUMIF($A${subject_first}:$A${subject_last},B{row},$F${subject_first}:$F${subject_last})'
                )
                formulas[("Valuation Model", f"G{row}")] = (
                    f'=IF($C${summary_row}>=D{row}-$B$66,"as_converted","senior_claim")'
                )
                formulas[("Valuation Model", f"H{row}")] = f'=MAX(E{row},F{row}*$C${summary_row})'
                settlement_row += 1
    for column in FCF_COLUMNS:
        column_index = FCF_COLUMNS.index(column)
        if column_index > 0:
            prior_column = FCF_COLUMNS[column_index - 1]
            formulas[("Financial History", f"{column}7")] = (
                f'=IF(OR(NOT(ISNUMBER({column}6)),NOT(ISNUMBER({prior_column}6)),{prior_column}6=0),"",'
                f'IFERROR({column}6/{prior_column}6-1,""))'
            )
        for row, numerator_row, denominator_row in (
            (9, 8, 6),
            (11, 10, 6),
            (13, 12, 6),
            (18, 17, 6),
            (22, 21, 12),
        ):
            formulas[("Financial History", f"{column}{row}")] = (
                f'=IF(OR(NOT(ISNUMBER({column}{numerator_row})),NOT(ISNUMBER({column}{denominator_row})),'
                f'{column}{denominator_row}=0),"",IFERROR({column}{numerator_row}/{column}{denominator_row},""))'
            )
        formulas[("Financial History", f"{column}21")] = (
            f'=IF(OR(NOT(ISNUMBER({column}20)),NOT(ISNUMBER({column}19))),"",'
            f'IFERROR({column}20-{column}19,""))'
        )
        formulas[("Financial History", f"{column}17")] = (
            f'=IF(OR(NOT(ISNUMBER({column}15)),NOT(ISNUMBER({column}16)),{column}16<=0),"",'
            f'IFERROR({column}15-{column}16,""))'
        )
        formulas[("Financial History", f"{column}25")] = (
            f'=IF(COUNT({column}24,{column}6)<2,"",IFERROR({column}24/{column}6,""))'
        )
    for check in (RESEARCH_ONLY_CHECK_ROWS if research_only else CHECK_ROWS):
        row = check["row"]
        if not research_only and check["id"] == "CHK-005":
            status_formula = (
                f'=IF(AND(E{row}=F{row},ABS(\'Valuation Model\'!B33-2*\'Valuation Model\'!B6)<=G{row}),"OK","CHECK")'
            )
        else:
            status_formula = f'=IF(ABS(E{row}-F{row})<=G{row},"OK","CHECK")'
        formulas[("Checks", f"C{row}")] = status_formula
        formulas[("Checks", f"E{row}")] = check["actualFormula"]
    return formulas


def audit_workbook(workbook_path: str | Path, canonical: Mapping[str, Any]) -> dict[str, Any]:
    workbook_path = Path(workbook_path)
    workbook_hash = _sha256_file(workbook_path) if workbook_path.is_file() else None
    canonical_hash = canonical_sha256(canonical)
    publication = canonical.get("publication")
    research_only = isinstance(publication, Mapping) and publication.get("mode") == "research_only"
    v4_claimed = not research_only and _claims_v4_formula_profile(canonical)
    v5_claimed = not research_only and _claims_v5_formula_profile(canonical)
    valuation_formula_profile = (
        V5_VALUATION_FORMULA_PROFILE
        if v5_claimed
        else V4_VALUATION_FORMULA_PROFILE
        if v4_claimed
        else None
    )
    valuation_policy: dict[str, Any] | None = None
    v4_contract: dict[str, Any] | None = None
    v5_contract: dict[str, Any] | None = None
    check_profile = "research_only" if research_only else "full"
    failures: list[dict[str, str]] = []
    formula_errors: list[str] = []
    required_cells: dict[str, dict[str, Any]] = {}
    sentinel_cells: dict[str, dict[str, Any]] = {}
    number_formats: list[dict[str, Any]] = []
    check_report: list[dict[str, Any]] = []
    decision_text_report: list[dict[str, Any]] = []
    entry_sentinel_report: list[dict[str, Any]] = []
    free_cash_flow_report: list[dict[str, Any]] = []
    financial_history_report: list[dict[str, Any]] = []
    derived_financial_report: list[dict[str, Any]] = []
    technical_report: list[dict[str, Any]] = []
    earnings_report: list[dict[str, Any]] = []
    instrument_report: dict[str, Any] = {}

    def add(code: str, condition: bool, message: str, path: str) -> None:
        if not condition:
            failures.append(_failure(code, message, path))

    try:
        if research_only:
            research_contract = _canonical_research_only(canonical)
            scenarios = {}
            valuation = research_contract["valuation"]
            decision = research_contract["decision"]
            current_price = research_contract["currentPrice"]
            expected_target = None
            expected_return = None
            probability_loss = None
            conditional_loss = None
            required_price = research_contract["requiredPrice"]
            expected_verdict = "not_issued"
            decision_text = {}
            entry_sentinels = research_contract["entrySentinels"]
            reported_anchors = research_contract["reportedAnchors"]
        else:
            if v4_claimed and v5_claimed:
                raise ValueError("canonical cannot claim both V4 and V5 workbook profiles")
            if v5_claimed:
                v5_contract = _v5_policy_contract(canonical)
                valuation_policy = v5_contract["identity"]
            elif v4_claimed:
                v4_contract = _v4_policy_contract(canonical)
                valuation_policy = v4_contract["identity"]
            scenarios = _scenario_values(canonical)
            valuation = canonical.get("valuationModel") if isinstance(canonical.get("valuationModel"), Mapping) else {}
            decision = canonical.get("decision") if isinstance(canonical.get("decision"), Mapping) else {}
            current_price = float(valuation["currentPrice"])
            expected_target = float(valuation["expectedTarget"])
            expected_return = float(valuation["expectedReturn"])
            probability_loss = float(valuation["probabilityOfLoss"])
            conditional_loss = float(valuation["conditionalExpectedLoss"])
            two_x = valuation.get("twoX") if isinstance(valuation.get("twoX"), Mapping) else {}
            required_price = float(two_x["requiredPrice"])
            expected_verdict = derive_two_x_verdict(current_price, valuation["scenarios"])
            dilution = decision.get("dilution") if isinstance(decision.get("dilution"), Mapping) else {}
            basic_shares = float(dilution["basicShares"])
            diluted_shares = float(dilution["dilutedShares"])
            dilution_pct = float(dilution["dilutionPct"])
            decision_text = {}
            for field in DECISION_TEXT_CELLS:
                value = decision[field]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"canonical.decision.{field} must be a nonblank string")
                decision_text[field] = value
            entry_sentinels = _canonical_entry_sentinels(decision)
            reported_anchors = {}
        financial_history = _canonical_financial_history(canonical)
        technical_sentinels = _canonical_technical(canonical)
        if research_only:
            if not _close(technical_sentinels["currentPrice"], current_price):
                raise ValueError("canonical valuation and technical current prices differ")
            for anchor_field, metric in (
                ("ltmRevenue", "Revenue ($mm)"),
                ("ltmOperatingIncome", "Operating Income ($mm)"),
                ("dilutedShares", "Diluted Shares (mm)"),
            ):
                latest = financial_history["valuesByMetric"][metric][5]
                if not _close(latest, reported_anchors[anchor_field]):
                    raise ValueError(
                        f"canonical.valuationModel.reportedAnchors.{anchor_field} differs from latest financial history"
                    )
        earnings_rows, catalyst_rows = _canonical_earnings(canonical)
        blank_derived_formula_cells: set[str] = set()
        financial_values = financial_history["valuesByMetric"]
        derived_financial_values = _derived_financial_values(financial_values)
        for field, (_, row) in DERIVED_FINANCIAL_ROWS.items():
            for index, column in enumerate(FCF_COLUMNS):
                if field == "revenueGrowth" and index == 0:
                    continue
                if derived_financial_values[field][index] is None:
                    blank_derived_formula_cells.add(f"Financial History!{column}{row}")
        if research_only:
            blank_derived_formula_cells.update(
                {
                    *(f"Valuation Model!{column}{row}" for row in range(17, 22) for column in "FGHI"),
                    *(f"Valuation Model!B{row}" for row in range(25, 31)),
                    "Decision!B25",
                }
            )
        elif v4_contract is not None:
            populated_peer_rows = len(v4_contract["observations"])
            blank_derived_formula_cells.update(
                f"Valuation Model!{column}{row}"
                for row in range(
                    V4_PEER_FIRST_ROW + populated_peer_rows,
                    V4_PEER_LAST_ROW + 1,
                )
                for column in "EG"
            )
        elif v5_contract is not None:
            layout = v5_contract["layout"]
            for index, claim in enumerate(v5_contract["subjectClaims"]):
                if claim.get("claimType") == "nonconvertible_preferred":
                    blank_derived_formula_cells.add(
                        f"Valuation Model!G{layout['subject_claim_first'] + index}"
                    )
            for index, row in enumerate(v5_contract["peerCapitalRows"]):
                if row["claim"].get("claimType") == "nonconvertible_preferred":
                    blank_derived_formula_cells.add(
                        f"Valuation Model!H{layout['peer_capital_first'] + index}"
                    )
            group_count = layout["threshold_group_count"]
            for scenario_rows in layout["solver_candidate_rows"].values():
                blank_derived_formula_cells.add(
                    f"Valuation Model!C{scenario_rows[0]}"
                )
                blank_derived_formula_cells.add(
                    f"Valuation Model!D{scenario_rows[group_count]}"
                )
        listed_instrument = canonical.get("listedInstrument")
        if listed_instrument is None:
            instrument_id = None
        elif not isinstance(listed_instrument, Mapping) or not isinstance(listed_instrument.get("instrumentId"), str) or not listed_instrument["instrumentId"].strip():
            raise ValueError("canonical.listedInstrument.instrumentId must be a nonblank string")
        else:
            instrument_id = listed_instrument["instrumentId"]
    except (KeyError, TypeError, ValueError, DecisionPolicyError) as exc:
        invalid_report = {
            "schemaVersion": SCHEMA_VERSION,
            "workbookFileName": workbook_path.name,
            "workbookSha256": workbook_hash,
            "canonicalResearchSha256": canonical_hash,
            "checkProfile": check_profile,
            "pass": False,
            "formulaCount": 0,
            "formulaErrors": [],
            "requiredCells": {},
            "checks": [],
            "numberFormats": [],
            "decisionTextCells": [],
            "entrySentinelCells": [],
            "freeCashFlowChecks": [],
            "financialHistoryCells": [],
            "derivedFinancialCells": [],
            "technicalSentinelCells": [],
            "earningsRows": [],
            "instrumentSentinel": {},
            "failures": [_failure("canonical_contract_invalid", str(exc), "canonical")],
        }
        if valuation_formula_profile is not None:
            invalid_report["valuationFormulaProfile"] = valuation_formula_profile
        if valuation_policy is not None:
            invalid_report["valuationPolicy"] = valuation_policy
        return invalid_report

    reader: XlsxReader | None = None
    try:
        reader = XlsxReader(workbook_path)
        add("workbook_tab_order", list(reader.sheet_paths) == REQUIRED_TABS, "workbook tabs differ from exact 14-tab order", "workbook.tabs")

        all_formula_cells = [
            (sheet_name, cell)
            for sheet_name, cells in reader.sheets.items()
            for cell in cells.values()
            if cell.formula is not None
        ]
        formula_count = len(all_formula_cells)
        add("workbook_zero_formulas", formula_count > 0, "workbook contains zero formulas", "workbook.formulas")
        for sheet_name, cell in all_formula_cells:
            location = f"{sheet_name}!{cell.ref}"
            if FORMULA_ERROR_RE.search(cell.formula or "") or (
                isinstance(cell.value, str) and FORMULA_ERROR_RE.search(cell.value)
            ):
                formula_errors.append(f"{location}: formula error")
        add("workbook_formula_error", not formula_errors, "workbook contains explicit formula errors", "workbook.formulas")

        for (sheet_name, ref), expected_formula in _required_formula_contract(
            research_only=research_only,
            valuation_formula_profile=valuation_formula_profile,
            v4_peer_count=(
                len(v4_contract["observations"])
                if v4_contract is not None
                else None
            ),
            v4_ordinary_claim_count=(
                v4_contract["ordinaryClaimCount"]
                if v4_contract is not None
                else None
            ),
            v5_peer_count=(
                len(v5_contract["peerRows"])
                if v5_contract is not None
                else None
            ),
            v5_ordinary_claim_count=(
                len(v5_contract["ordinaryClaims"])
                if v5_contract is not None
                else None
            ),
            v5_subject_capital_claim_count=(
                len(v5_contract["subjectClaims"])
                if v5_contract is not None
                else None
            ),
            v5_peer_ordinary_claim_count=(
                len(v5_contract["peerOrdinaryRows"])
                if v5_contract is not None
                else None
            ),
            v5_peer_capital_claim_count=(
                len(v5_contract["peerCapitalRows"])
                if v5_contract is not None
                else None
            ),
            v5_threshold_group_count=(
                len(v5_contract["thresholdGroups"])
                if v5_contract is not None
                else None
            ),
            v5_convertible_claim_count=(
                len(v5_contract["subjectConvertibles"])
                if v5_contract is not None
                else None
            ),
            v5_group_representative_rows=(
                [
                    v5_contract["layout"]["subject_claim_first"]
                    + next(
                        index
                        for index, claim in enumerate(v5_contract["subjectClaims"])
                        if claim["claimId"] == group["claims"][0]["claimId"]
                    )
                    for group in v5_contract["thresholdGroups"]
                ]
                if v5_contract is not None
                else None
            ),
        ).items():
            cell = reader.cell(sheet_name, ref)
            location = f"{sheet_name}!{ref}"
            add("workbook_formula_missing", cell is not None and cell.formula is not None, "required finance/check formula is missing", location)
            if cell is not None and cell.formula is not None:
                blank_cache_allowed = location in blank_derived_formula_cells
                add(
                    "workbook_cache_missing",
                    cell.value is not None or blank_cache_allowed,
                    "required finance/check formula cache is missing",
                    location,
                )
                add(
                    (
                        "workbook_v5_formula_contract"
                        if valuation_formula_profile == V5_VALUATION_FORMULA_PROFILE
                        and sheet_name == "Valuation Model"
                        else "workbook_v4_formula_contract"
                        if valuation_formula_profile == V4_VALUATION_FORMULA_PROFILE
                        and sheet_name == "Valuation Model"
                        else "workbook_fcf_formula_contract"
                        if sheet_name == "Financial History" and ref[0] in FCF_COLUMNS and ref[1:] == "17"
                        else "workbook_operating_margin_formula_contract"
                        if sheet_name == "Financial History" and ref[0] in FCF_COLUMNS and ref[1:] == "25"
                        else "workbook_derived_financial_formula_contract"
                        if sheet_name == "Financial History" and _row_index(ref) in {
                            row for _, row in DERIVED_FINANCIAL_ROWS.values()
                        }
                        else "workbook_formula_contract"
                    ),
                    _normalize_formula(cell.formula) == _normalize_formula(expected_formula),
                    "required formula differs from fixed cell contract",
                    location,
                )
                if (
                    valuation_formula_profile == V4_VALUATION_FORMULA_PROFILE
                    and sheet_name == "Valuation Model"
                    and (
                        ref in {
                            "B7", "B13", "B14", "B47", "B50", "B71", "B72", "B73", "B83", "B84",
                            "E17", "F17", "G17", "E18", "F18", "G18", "E20", "F20", "G20",
                        }
                        or (
                            V4_PEER_FIRST_ROW <= _row_index(ref) <= V4_PEER_LAST_ROW
                            and ref[0] in {"E", "G"}
                        )
                    )
                ):
                    add(
                        "workbook_v4_target_price_dependency",
                        re.search(r"(?<![A-Z0-9_])\$?B\$?6(?![0-9])", cell.formula, re.I) is None,
                        "V4 target-construction formula references the subject current price",
                        location,
                    )
                if (
                    valuation_formula_profile == V5_VALUATION_FORMULA_PROFILE
                    and sheet_name == "Valuation Model"
                    and ref not in {"H17", "H18", "H20", "B33"}
                ):
                    add(
                        "workbook_v5_target_price_dependency",
                        re.search(r"(?<![A-Z0-9_])\$?B\$?6(?![0-9])", cell.formula, re.I) is None,
                        "V5 target-construction formula references the subject current price",
                        location,
                    )
                required_cells[location] = {
                    # XLSX stores formula text without the leading equals sign,
                    # while native Google Sheets readback and ResearchRunV1 use
                    # the user-facing formula representation.  Emit that
                    # canonical representation at the audit boundary so the
                    # audit is directly consumable by the release validator.
                    "formula": (
                        cell.formula
                        if cell.formula.startswith("=")
                        else f"={cell.formula}"
                    ),
                    "cachedValue": "" if cell.value is None and blank_cache_allowed else cell.value,
                    "styleIndex": cell.style_index,
                }

        if v4_contract is not None:
            policy_identity_cells: dict[str, dict[str, Any]] = {}
            for field, contract in V4_POLICY_IDENTITY_CELLS.items():
                label_location = f"Valuation Model!{contract['labelCell']}"
                value_location = f"Valuation Model!{contract['valueCell']}"
                label_cell = reader.cell("Valuation Model", contract["labelCell"])
                value_cell = reader.cell("Valuation Model", contract["valueCell"])
                actual_label = label_cell.value if label_cell is not None else None
                actual_value = value_cell.value if value_cell is not None else None
                add(
                    "workbook_v4_policy_identity_label_mismatch",
                    actual_label == contract["label"],
                    f"V4 policy identity label {field} differs from the fixed cell contract",
                    label_location,
                )
                value_present = (
                    isinstance(actual_value, str) and bool(actual_value)
                )
                add(
                    "workbook_v4_policy_identity_missing",
                    value_present,
                    f"V4 policy identity field {field} is missing from its fixed cell",
                    value_location,
                )
                if value_present:
                    add(
                        "workbook_v4_policy_identity_mismatch",
                        actual_value == v4_contract["identity"][field],
                        f"V4 policy identity field {field} differs from canonical bytes",
                        value_location,
                    )
                policy_identity_cells[field] = {
                    "labelCell": label_location,
                    "label": actual_label,
                    "valueCell": value_location,
                    "value": actual_value,
                }
            sentinel_cells["valuationPolicyCells"] = policy_identity_cells

            expected_share_cells = v4_contract["shareCountSentinels"]

            def read_share_sentinel_record(
                expected_record: Mapping[str, Any],
                *,
                path: str,
            ) -> dict[str, Any]:
                actual_record: dict[str, Any] = {}
                default_cell = expected_record.get("cell")
                for key, expected in expected_record.items():
                    if key == "cell" or key.endswith("Cell"):
                        actual_record[key] = expected
                        continue
                    cell_address = (
                        default_cell
                        if isinstance(default_cell, str)
                        else expected_record.get(f"{key}Cell")
                    )
                    if not isinstance(cell_address, str) or "!" not in cell_address:
                        raise ValueError(
                            f"invalid V4 share-count sentinel address at {path}.{key}"
                        )
                    sheet_name, ref = cell_address.split("!", 1)
                    cell = reader.cell(sheet_name, ref)
                    actual = cell.value if cell is not None else None
                    actual_record[key] = actual
                    present = cell is not None and actual not in (None, "")
                    add(
                        "workbook_v4_share_count_missing",
                        present,
                        f"V4 share-count field {path}.{key} is missing",
                        cell_address,
                    )
                    if present:
                        add(
                            (
                                "workbook_v4_share_count_label_mismatch"
                                if key == "label" or path.startswith("ordinaryClaimHeaders")
                                else "workbook_v4_share_count_mismatch"
                            ),
                            _matches(actual, expected),
                            f"V4 share-count field {path}.{key} differs from canonical",
                            cell_address,
                        )
                return actual_record

            actual_share_cells: dict[str, Any] = {
                "summary": {
                    field: read_share_sentinel_record(
                        record,
                        path=f"summary.{field}",
                    )
                    for field, record in expected_share_cells["summary"].items()
                },
                "ordinaryClaimHeaders": {
                    field: read_share_sentinel_record(
                        record,
                        path=f"ordinaryClaimHeaders.{field}",
                    )
                    for field, record in expected_share_cells[
                        "ordinaryClaimHeaders"
                    ].items()
                },
                "ordinaryClaims": [],
                "coreReconciliation": {
                    field: read_share_sentinel_record(
                        record,
                        path=f"coreReconciliation.{field}",
                    )
                    for field, record in expected_share_cells[
                        "coreReconciliation"
                    ].items()
                },
                "scenarioDenominators": {
                    field: read_share_sentinel_record(
                        record,
                        path=f"scenarioDenominators.{field}",
                    )
                    for field, record in expected_share_cells[
                        "scenarioDenominators"
                    ].items()
                },
            }
            for index, expected_claim in enumerate(
                expected_share_cells["ordinaryClaims"]
            ):
                actual_share_cells["ordinaryClaims"].append(
                    {
                        field: read_share_sentinel_record(
                            record,
                            path=f"ordinaryClaims[{index}].{field}",
                        )
                        for field, record in expected_claim.items()
                    }
                )
            first_extra_claim_row = (
                V4_ORDINARY_CLAIM_FIRST_ROW
                + v4_contract["ordinaryClaimCount"]
            )
            for ref, cell in reader.sheets.get("Valuation Model", {}).items():
                if (
                    _row_index(ref) >= first_extra_claim_row
                    and 1 <= _column_index(ref) <= 6
                    and (cell.value not in (None, "") or cell.formula is not None)
                ):
                    add(
                        "workbook_v4_share_count_extra_claim",
                        False,
                        "V4 ordinary claim ledger contains an extra populated row",
                        f"Valuation Model!{ref}",
                    )
            sentinel_cells["valuationShareCountCells"] = actual_share_cells

        if v5_contract is not None:
            policy_identity_cells: dict[str, dict[str, Any]] = {}
            for field, contract in V5_POLICY_IDENTITY_CELLS.items():
                label_location = f"Valuation Model!{contract['labelCell']}"
                value_location = f"Valuation Model!{contract['valueCell']}"
                label_cell = reader.cell("Valuation Model", contract["labelCell"])
                value_cell = reader.cell("Valuation Model", contract["valueCell"])
                actual_label = label_cell.value if label_cell is not None else None
                actual_value = value_cell.value if value_cell is not None else None
                add(
                    "workbook_v5_policy_identity_label_mismatch",
                    actual_label == contract["label"],
                    f"V5 policy identity label {field} differs from the fixed cell contract",
                    label_location,
                )
                add(
                    "workbook_v5_policy_identity_missing",
                    isinstance(actual_value, str) and bool(actual_value),
                    f"V5 policy identity field {field} is missing from its fixed cell",
                    value_location,
                )
                if isinstance(actual_value, str) and actual_value:
                    add(
                        "workbook_v5_policy_identity_mismatch",
                        actual_value == v5_contract["identity"][field],
                        f"V5 policy identity field {field} differs from canonical bytes",
                        value_location,
                    )
                policy_identity_cells[field] = {
                    "labelCell": label_location,
                    "label": actual_label,
                    "valueCell": value_location,
                    "value": actual_value,
                }
            sentinel_cells["valuationPolicyCells"] = policy_identity_cells
            sentinel_cells["valuationCapitalClaimCounts"] = (
                expected_v5_capital_claim_cell_sentinel_counts(canonical)
            )
            expected_capital_claim_cells = (
                expected_v5_capital_claim_cell_sentinels(canonical)
            )
            actual_capital_claim_cells: dict[str, Any] = {}
            for location, expected in expected_capital_claim_cells.items():
                sheet_name, ref = location.split("!", 1)
                cell = reader.cell(sheet_name, ref)
                actual = "" if cell is None or cell.value is None else cell.value
                actual_capital_claim_cells[location] = actual
                add(
                    "workbook_v5_capital_claim_cell_missing",
                    cell is not None,
                    "V5 capital-claim sentinel cell is missing from the workbook",
                    location,
                )
                if cell is not None:
                    add(
                        "workbook_v5_capital_claim_cell_mismatch",
                        _matches(actual, expected),
                        "V5 capital-claim sentinel cell differs from canonical",
                        location,
                    )
            sentinel_cells["valuationCapitalClaimCells"] = (
                actual_capital_claim_cells
            )

            layout = v5_contract["layout"]
            valuation_cells = reader.sheets.get("Valuation Model", {})

            def reject_v5_extra_row(
                row: int,
                *,
                first_column: int,
                last_column: int,
                code: str,
                message: str,
            ) -> None:
                for ref, cell in valuation_cells.items():
                    if (
                        _row_index(ref) == row
                        and first_column <= _column_index(ref) <= last_column
                        and (cell.value not in (None, "") or cell.formula is not None)
                    ):
                        add(code, False, message, f"Valuation Model!{ref}")

            for row, first_column, last_column, label in (
                (
                    V5_ORDINARY_CLAIM_FIRST_ROW
                    + layout["ordinary_claim_count"],
                    1,
                    6,
                    "subject ordinary-claim ledger",
                ),
                (
                    layout["subject_claim_first"]
                    + layout["subject_capital_claim_count"],
                    1,
                    14,
                    "subject capital-claim ledger",
                ),
                (
                    layout["peer_share_first"] + layout["peer_count"],
                    1,
                    13,
                    "peer share-count ledger",
                ),
                (
                    layout["peer_ordinary_first"]
                    + layout["peer_ordinary_claim_count"],
                    1,
                    7,
                    "peer ordinary-claim ledger",
                ),
                (
                    layout["peer_capital_first"]
                    + layout["peer_capital_claim_count"],
                    1,
                    18,
                    "peer capital-claim ledger",
                ),
                (
                    layout["solver_group_first"]
                    + layout["threshold_group_count"],
                    1,
                    6,
                    "convertible threshold-group ledger",
                ),
                (
                    layout["solver_candidate_last"] + 1,
                    1,
                    12,
                    "piecewise solver candidate ledger",
                ),
                (
                    layout["solver_summary_rows"]["bear"] + 1,
                    1,
                    11,
                    "scenario solver summary ledger",
                ),
            ):
                reject_v5_extra_row(
                    row,
                    first_column=first_column,
                    last_column=last_column,
                    code="workbook_v5_ledger_extra_row",
                    message=f"V5 {label} contains an extra populated row",
                )

            expected_settlement_count = sum(
                len(
                    v5_contract["targetScenarios"][scenario_id][
                        "capitalClaimSettlements"
                    ]
                )
                for scenario_id in ("bull", "base", "bear")
            )
            first_extra_settlement_row = (
                layout["settlement_first"] + expected_settlement_count
            )
            for ref, cell in valuation_cells.items():
                if (
                    _row_index(ref) >= first_extra_settlement_row
                    and 1 <= _column_index(ref) <= 8
                    and (cell.value not in (None, "") or cell.formula is not None)
                ):
                    add(
                        "workbook_v5_settlement_extra_row",
                        False,
                        "V5 scenario settlement ledger contains an extra populated row",
                        f"Valuation Model!{ref}",
                    )

            peer_formula_columns = {4, 5, 6, 9, 12, 13, 15, 16, 19, 20}
            for ref, cell in valuation_cells.items():
                row = _row_index(ref)
                column = _column_index(ref)
                if not (
                    V5_PEER_FIRST_ROW + layout["peer_count"]
                    <= row
                    <= V5_PEER_LAST_ROW
                    and 1 <= column <= 22
                ):
                    continue
                add(
                    "workbook_v5_peer_extra_observation",
                    cell.value in (None, ""),
                    "V5 fixed peer table contains data beyond the qualified peer span",
                    f"Valuation Model!{ref}",
                )
                add(
                    "workbook_v5_peer_extra_observation",
                    cell.formula is None or column in peer_formula_columns,
                    "V5 fixed peer table contains an unexpected formula beyond the qualified peer span",
                    f"Valuation Model!{ref}",
                )

        expected_values: dict[tuple[str, str], Any] = {
            ("Summary", "B36"): (
                derived_financial_values["fcfMargin"][5]
                if derived_financial_values["fcfMargin"][5] is not None
                else "N/A"
            ),
            ("Summary", "B37"): (
                derived_financial_values["netLeverage"][5]
                if derived_financial_values["netLeverage"][5] is not None
                else "N/A"
            ),
            ("Valuation Model", "B6"): current_price,
            ("Valuation Model", "B33"): required_price,
            ("Decision", "B26"): expected_verdict,
        }
        if research_only:
            expected_values.update(
                {
                    ("Summary", "B10"): "research_only",
                    ("Valuation Model", "B7"): reported_anchors["dilutedShares"],
                    ("Valuation Model", "B8"): reported_anchors["ltmRevenue"],
                    ("Valuation Model", "B9"): reported_anchors["ltmOperatingIncome"],
                    ("Valuation Model", "B12"): "policy_ineligible",
                    ("Decision", "B6"): "Not issued",
                    ("Decision", "B8"): "No investment vehicle issued",
                }
            )
        else:
            expected_values.update(
                {
                    ("Valuation Model", "B25"): 1.0,
                    ("Valuation Model", "B26"): expected_return,
                    ("Valuation Model", "B27"): probability_loss,
                    ("Valuation Model", "B28"): float(scenarios["base"]["targetPrice"]),
                    ("Valuation Model", "B29"): expected_target,
                    ("Valuation Model", "B30"): conditional_loss,
                    ("Valuation Model", "B13"): basic_shares,
                    ("Valuation Model", "B14"): diluted_shares,
                    ("Valuation Model", "C14"): dilution_pct,
                }
            )
            if v4_contract is not None:
                policy = v4_contract["scenarioPolicy"]
                anchors = v4_contract["anchorValues"]
                funding = v4_contract["funding"]
                expected_values.update(
                    {
                        ("Valuation Model", "B7"): v4_contract["baseDilutedShares"],
                        ("Valuation Model", "B8"): anchors["ltmRevenue"],
                        ("Valuation Model", "B9"): anchors["ltmOperatingIncome"],
                        ("Valuation Model", "B12"): V4_METHOD_VERSION,
                        ("Valuation Model", "B82"): v4_contract["basicShares"],
                        ("Valuation Model", "B83"): v4_contract["ordinaryDilutiveShares"],
                        ("Valuation Model", "B84"): v4_contract["baseDilutedShares"],
                        ("Valuation Model", V4_PROFILE_CELL): V4_VALUATION_FORMULA_PROFILE,
                        ("Valuation Model", V4_TARGET_INPUT_SHA_CELL): policy["targetInputSha256"],
                        ("Valuation Model", V4_TARGET_BLOCK_SHA_CELL): policy["targetBlockSha256"],
                    }
                )
                for funding_key, ref in V4_FUNDING_CELLS.items():
                    expected_values[("Valuation Model", ref)] = funding[funding_key]
                for index, observation in enumerate(v4_contract["observations"]):
                    row = V4_PEER_FIRST_ROW + index
                    raw = observation["raw"]
                    for column, key in (
                        ("A", "peerId"),
                        ("B", "ticker"),
                        ("C", "forwardRevenueLocalCurrencyMillions"),
                        ("D", "forwardGrossMargin"),
                        ("E", "forwardGrossProfitLocalCurrencyMillions"),
                        ("F", "enterpriseValueLocalCurrencyMillions"),
                        ("G", "forwardGrossProfitYield"),
                        ("H", "ultimateParentId"),
                        ("I", "equityValueLocalCurrencyMillions"),
                    ):
                        expected_values[("Valuation Model", f"{column}{row}")] = raw[key]
                    expected_values[("Valuation Model", f"J{row}")] = "qualified"
                for quantile, ref in V4_QUANTILE_CELLS.items():
                    expected_values[("Valuation Model", ref)] = v4_contract["quantiles"][quantile]
            if v5_contract is not None:
                policy = v5_contract["scenarioPolicy"]
                anchors = v5_contract["anchors"]
                funding = v5_contract["funding"]
                layout = v5_contract["layout"]
                share_basis = v5_contract["shareCountBasis"]
                capital_basis = v5_contract["capitalClaimBasis"]
                expected_values.update(
                    {
                        ("Valuation Model", "B7"): diluted_shares,
                        ("Valuation Model", "B8"): float(anchors["ltmRevenue"]["value"]),
                        ("Valuation Model", "B9"): float(anchors["ltmOperatingIncome"]["value"]),
                        ("Valuation Model", "B12"): V5_METHOD_VERSION,
                        ("Valuation Model", "B94"): v5_contract["basicShares"],
                        ("Valuation Model", "B95"): v5_contract["ordinaryDilutiveShares"],
                        ("Valuation Model", "B96"): v5_contract["baseDilutedShares"],
                        ("Valuation Model", V5_PROFILE_CELL): V5_VALUATION_FORMULA_PROFILE,
                        ("Valuation Model", V5_SOLVER_TOLERANCE_CELL): 1e-12,
                    }
                )
                for hash_field, ref in V5_HASH_CELLS.items():
                    expected_values[("Valuation Model", ref)] = policy[hash_field]
                for funding_key, ref in V5_FUNDING_CELLS.items():
                    expected_values[("Valuation Model", ref)] = funding[funding_key]
                share_summary = {
                    "B89": share_basis["schemaVersion"],
                    "B90": share_basis["shareCountDate"],
                    "B91": share_basis["unit"],
                    "B92": share_basis["ordinaryDilutionDisposition"],
                    "B93": share_basis["coverage"]["status"],
                    "C93": share_basis["coverage"]["basis"],
                    "D93": _v4_source_id_text(share_basis["coverage"]["sourceIds"], "V5 subject share coverage sourceIds"),
                    "E93": _v4_source_id_text(share_basis["coverage"]["primarySourceIds"], "V5 subject share coverage primarySourceIds"),
                    "C94": share_basis["basicSharesOutstanding"]["basis"],
                    "D94": _v4_source_id_text(share_basis["basicSharesOutstanding"]["sourceIds"], "V5 subject basic sourceIds"),
                    "E94": _v4_source_id_text(share_basis["basicSharesOutstanding"]["primarySourceIds"], "V5 subject basic primarySourceIds"),
                }
                for ref, value in share_summary.items():
                    expected_values[("Valuation Model", ref)] = value
                for index, claim in enumerate(v5_contract["ordinaryClaims"]):
                    row = V5_ORDINARY_CLAIM_FIRST_ROW + index
                    values = (
                        claim["claimId"],
                        claim["claimType"],
                        claim["incrementalShares"],
                        claim["basis"],
                        _v4_source_id_text(claim["sourceIds"], f"V5 ordinary claim {index} sourceIds"),
                        _v4_source_id_text(claim["primarySourceIds"], f"V5 ordinary claim {index} primarySourceIds"),
                    )
                    for column, value in zip("ABCDEF", values):
                        expected_values[("Valuation Model", f"{column}{row}")] = value
                capital_summary_first = layout["subject_capital_summary_first"]
                capital_summary = {
                    f"B{capital_summary_first}": capital_basis["schemaVersion"],
                    f"B{capital_summary_first + 1}": capital_basis["claimDate"],
                    f"B{capital_summary_first + 2}": capital_basis["currency"],
                    f"B{capital_summary_first + 3}": capital_basis["coverage"]["status"],
                    f"C{capital_summary_first + 3}": capital_basis["coverage"]["basis"],
                    f"D{capital_summary_first + 3}": _v4_source_id_text(capital_basis["coverage"]["sourceIds"], "V5 subject capital coverage sourceIds"),
                    f"E{capital_summary_first + 3}": _v4_source_id_text(capital_basis["coverage"]["primarySourceIds"], "V5 subject capital coverage primarySourceIds"),
                    f"B{capital_summary_first + 4}": float(anchors["convertibleDebt"]["value"]),
                    f"B{capital_summary_first + 5}": float(anchors["preferredEquity"]["value"]),
                    f"B{capital_summary_first + 6}": len(v5_contract["subjectClaims"]),
                }
                for ref, value in capital_summary.items():
                    expected_values[("Valuation Model", ref)] = value
                for index, claim in enumerate(v5_contract["subjectClaims"]):
                    row = layout["subject_claim_first"] + index
                    threshold = (
                        float(claim["seniorClaimValue"]) / float(claim["maximumConversionShares"])
                        if claim["claimType"] in {"convertible_debt", "convertible_preferred"}
                        else None
                    )
                    values = (
                        claim["claimId"], claim["claimType"], claim["includedInAnchor"],
                        claim["anchorValue"], claim["seniorClaimValue"], claim["maximumConversionShares"],
                        threshold, claim["payoffModel"], claim["conversionShareBasis"],
                        claim["offsetDisposition"], claim["horizonCashDistributions"],
                        claim["distributionTreatment"],
                        _v4_source_id_text(claim["sourceIds"], f"V5 subject capital claim {index} sourceIds"),
                        _v4_source_id_text(claim["primarySourceIds"], f"V5 subject capital claim {index} primarySourceIds"),
                    )
                    for column, value in zip("ABCDEFGHIJKLMN", values):
                        if value is not None:
                            expected_values[("Valuation Model", f"{column}{row}")] = value
                for index, peer in enumerate(v5_contract["peerRows"]):
                    row = V5_PEER_FIRST_ROW + index
                    raw, observation = peer["input"], peer["observation"]
                    peer_values = {
                        "A": observation["peerId"], "B": observation["ticker"],
                        "C": raw["currentPrice"]["value"],
                        "D": observation["basicSharesOutstanding"],
                        "E": observation["ordinaryDilutiveShares"],
                        "F": observation["baseDilutedShares"],
                        "G": raw["totalDebt"]["value"], "H": raw["convertibleDebt"]["value"],
                        "I": observation["straightDebtLocalCurrencyMillions"],
                        "J": observation["leaseLiabilitiesLocalCurrencyMillions"],
                        "K": observation["nonControllingInterestsLocalCurrencyMillions"],
                        "L": observation["fixedPreferredClaimsLocalCurrencyMillions"],
                        "M": observation["convertibleCapitalClaimValueLocalCurrencyMillions"],
                        "N": observation["cashAndEquivalentsLocalCurrencyMillions"],
                        "O": observation["equityValueLocalCurrencyMillions"],
                        "P": observation["enterpriseValueLocalCurrencyMillions"],
                        "Q": observation["forwardRevenueLocalCurrencyMillions"],
                        "R": observation["forwardGrossMargin"],
                        "S": observation["forwardGrossProfitLocalCurrencyMillions"],
                        "T": observation["forwardGrossProfitYield"],
                        "U": observation["ultimateParentId"], "V": "qualified",
                    }
                    for column, value in peer_values.items():
                        expected_values[("Valuation Model", f"{column}{row}")] = value
                    peer_share = raw["shareCountBasis"]
                    share_row = layout["peer_share_first"] + index
                    peer_share_values = (
                        observation["peerId"], peer_share["schemaVersion"], peer_share["shareCountDate"],
                        peer_share["unit"], peer_share["ordinaryDilutionDisposition"],
                        peer_share["coverage"]["status"], peer_share["coverage"]["basis"],
                        _v4_source_id_text(peer_share["coverage"]["sourceIds"], f"V5 peer {index} share coverage sourceIds"),
                        _v4_source_id_text(peer_share["coverage"]["primarySourceIds"], f"V5 peer {index} share coverage primarySourceIds"),
                        peer_share["basicSharesOutstanding"]["value"], peer_share["basicSharesOutstanding"]["basis"],
                        _v4_source_id_text(peer_share["basicSharesOutstanding"]["sourceIds"], f"V5 peer {index} basic sourceIds"),
                        _v4_source_id_text(peer_share["basicSharesOutstanding"]["primarySourceIds"], f"V5 peer {index} basic primarySourceIds"),
                    )
                    for column, value in zip("ABCDEFGHIJKLM", peer_share_values):
                        expected_values[("Valuation Model", f"{column}{share_row}")] = value
                for index, row_value in enumerate(v5_contract["peerOrdinaryRows"]):
                    row = layout["peer_ordinary_first"] + index
                    claim = row_value["claim"]
                    values = (
                        row_value["peerId"], claim["claimId"], claim["claimType"], claim["incrementalShares"],
                        claim["basis"], _v4_source_id_text(claim["sourceIds"], f"V5 peer ordinary claim {index} sourceIds"),
                        _v4_source_id_text(claim["primarySourceIds"], f"V5 peer ordinary claim {index} primarySourceIds"),
                    )
                    for column, value in zip("ABCDEFG", values):
                        expected_values[("Valuation Model", f"{column}{row}")] = value
                peer_observation_by_id = {
                    peer["observation"]["peerId"]: peer["observation"] for peer in v5_contract["peerRows"]
                }
                peer_input_by_id = {
                    peer["observation"]["peerId"]: peer["input"] for peer in v5_contract["peerRows"]
                }
                for index, row_value in enumerate(v5_contract["peerCapitalRows"]):
                    row = layout["peer_capital_first"] + index
                    peer_id, claim = row_value["peerId"], row_value["claim"]
                    peer_price = float(peer_input_by_id[peer_id]["currentPrice"]["value"])
                    threshold = (
                        float(claim["seniorClaimValue"]) / float(claim["maximumConversionShares"])
                        if claim["claimType"] in {"convertible_debt", "convertible_preferred"}
                        else None
                    )
                    if threshold is None:
                        settlement = "fixed_senior_claim"
                        economic_value = float(claim["seniorClaimValue"])
                    else:
                        matching = next(
                            item for item in peer_observation_by_id[peer_id]["convertibleCapitalClaimValues"]
                            if item["claimId"] == claim["claimId"]
                        )
                        settlement = matching["settlement"]
                        economic_value = matching["economicClaimValue"]
                    values = (
                        peer_id, claim["claimId"], claim["claimType"], claim["includedInAnchor"],
                        claim["anchorValue"], claim["seniorClaimValue"], claim["maximumConversionShares"], threshold,
                        claim["payoffModel"], claim["conversionShareBasis"], claim["offsetDisposition"],
                        claim["horizonCashDistributions"], claim["distributionTreatment"], peer_price,
                        settlement, economic_value,
                        _v4_source_id_text(claim["sourceIds"], f"V5 peer capital claim {index} sourceIds"),
                        _v4_source_id_text(claim["primarySourceIds"], f"V5 peer capital claim {index} primarySourceIds"),
                    )
                    for column, value in zip("ABCDEFGHIJKLMNOPQR", values):
                        if value is not None:
                            expected_values[("Valuation Model", f"{column}{row}")] = value
                for quantile, ref in V5_QUANTILE_CELLS.items():
                    expected_values[("Valuation Model", ref)] = float(v5_contract["distribution"][quantile])
                for index, group in enumerate(v5_contract["thresholdGroups"]):
                    row = layout["solver_group_first"] + index
                    expected_values[("Valuation Model", f"A{row}")] = index + 1
                    expected_values[("Valuation Model", f"B{row}")] = ", ".join(claim["claimId"] for claim in group["claims"])
                    expected_values[("Valuation Model", f"C{row}")] = group["threshold"]
                    expected_values[("Valuation Model", f"D{row}")] = math.fsum(float(claim["seniorClaimValue"]) for claim in group["claims"])
                    expected_values[("Valuation Model", f"E{row}")] = math.fsum(float(claim["maximumConversionShares"]) for claim in group["claims"])
                    expected_values[("Valuation Model", f"F{row}")] = len(group["claims"])
                for scenario_id in ("bull", "base", "bear"):
                    scenario = v5_contract["targetScenarios"][scenario_id]
                    thresholds = [group["threshold"] for group in v5_contract["thresholdGroups"]]
                    for converted_count, row in enumerate(layout["solver_candidate_rows"][scenario_id]):
                        converted_groups = v5_contract["thresholdGroups"][:converted_count]
                        unconverted_groups = v5_contract["thresholdGroups"][converted_count:]
                        converted_senior = math.fsum(float(claim["seniorClaimValue"]) for group in converted_groups for claim in group["claims"])
                        converted_shares = math.fsum(float(claim["maximumConversionShares"]) for group in converted_groups for claim in group["claims"])
                        unconverted_senior = math.fsum(float(claim["seniorClaimValue"]) for group in unconverted_groups for claim in group["claims"])
                        common_pool = float(scenario["commonValuePoolBeforeConvertibleClaims"])
                        candidate_price = (common_pool - unconverted_senior) / (v5_contract["baseDilutedShares"] + converted_shares)
                        lower = thresholds[converted_count - 1] if converted_count else None
                        upper = thresholds[converted_count] if converted_count < len(thresholds) else None
                        lower_ok = 1 if lower is None or candidate_price >= lower - 1e-12 else 0
                        upper_ok = 1 if upper is None or candidate_price < upper - 1e-12 else 0
                        consistent = 1 if candidate_price > 0 and lower_ok and upper_ok else 0
                        candidate_values = {
                            "A": scenario_id, "B": converted_count,
                            "E": converted_senior, "F": converted_shares, "G": unconverted_senior,
                            "H": common_pool, "I": candidate_price, "J": lower_ok, "K": upper_ok, "L": consistent,
                        }
                        if lower is not None:
                            candidate_values["C"] = lower
                        if upper is not None:
                            candidate_values["D"] = upper
                        for column, value in candidate_values.items():
                            expected_values[("Valuation Model", f"{column}{row}")] = value
                    summary_row = layout["solver_summary_rows"][scenario_id]
                    summary_values = {
                        "A": scenario_id, "B": 1,
                        "C": scenario["preContingentTargetPrice"],
                        "D": scenario["incrementalConvertibleShares"],
                        "E": scenario["postConversionShares"],
                        "F": scenario["convertibleDilutionFactor"],
                        "G": scenario["incrementalContingentShares"],
                        "H": scenario["dilutedShares"],
                        "I": scenario["contingentDilutionFactor"],
                        "J": scenario["dilutionFactor"],
                        "K": scenario["targetPrice"],
                    }
                    for column, value in summary_values.items():
                        expected_values[("Valuation Model", f"{column}{summary_row}")] = value
                settlement_row = layout["settlement_first"]
                for scenario_id in ("bull", "base", "bear"):
                    for settlement in v5_contract["targetScenarios"][scenario_id]["capitalClaimSettlements"]:
                        values = (
                            scenario_id, settlement["claimId"], settlement["claimType"],
                            settlement["conversionThreshold"], settlement["seniorClaimValue"],
                            settlement["maximumConversionShares"], settlement["settlement"],
                            settlement["economicClaimValue"],
                        )
                        for column, value in zip("ABCDEFGH", values):
                            expected_values[("Valuation Model", f"{column}{settlement_row}")] = value
                        settlement_row += 1
            for scenario_id, cells in SCENARIO_CELLS.items():
                scenario = scenarios[scenario_id]
                probability = float(scenario["probability"])
                target = float(scenario["targetPrice"])
                scenario_shares = float(scenario["dilutedShares"])
                if scenario_shares <= 0:
                    raise ValueError(f"canonical valuation scenario {scenario_id} dilutedShares must be positive")
                scenario_return = target / current_price - 1
                expected_values[("Valuation Model", cells["probability"])] = probability
                expected_values[("Valuation Model", cells["target"])] = target
                expected_values[("Valuation Model", cells["return"])] = scenario_return
                expected_values[("Valuation Model", cells["contribution"])] = probability * scenario_return
                expected_values[("Valuation Model", f"K{_row_index(cells['target'])}")] = scenario_shares
                if v4_contract is not None:
                    target_scenario = v4_contract["targetScenarios"][scenario_id]
                    row = _row_index(cells["target"])
                    expected_values[("Valuation Model", f"C{row}")] = (
                        float(target_scenario["revenue"])
                        / v4_contract["anchorValues"]["ltmRevenue"]
                        - 1
                    )
                    expected_values[("Valuation Model", f"D{row}")] = float(
                        target_scenario["grossMargin"]
                    )
                    expected_values[("Valuation Model", f"E{row}")] = float(
                        target_scenario["forwardGrossProfitYield"]
                    )
                    expected_values[("Valuation Model", f"F{row}")] = float(
                        target_scenario["equityValue"]
                    )
                if v5_contract is not None:
                    target_scenario = v5_contract["targetScenarios"][scenario_id]
                    row = _row_index(cells["target"])
                    expected_values[("Valuation Model", f"C{row}")] = (
                        float(target_scenario["revenue"])
                        / float(v5_contract["anchors"]["ltmRevenue"]["value"])
                        - 1
                    )
                    expected_values[("Valuation Model", f"D{row}")] = float(target_scenario["grossMargin"])
                    expected_values[("Valuation Model", f"E{row}")] = float(target_scenario["forwardGrossProfitYield"])
                    expected_values[("Valuation Model", f"F{row}")] = float(target_scenario["commonValuePoolBeforeConvertibleClaims"])

        for (sheet_name, ref), expected in expected_values.items():
            cell = reader.cell(sheet_name, ref)
            location = f"{sheet_name}!{ref}"
            add("workbook_cache_missing", cell is not None and cell.value is not None, "required cached value is missing", location)
            if cell is None or cell.value is None:
                continue
            matches = _close(cell.value, expected) if _number(expected) else cell.value == expected
            add(
                (
                    "workbook_v5_cache_stale"
                    if valuation_formula_profile == V5_VALUATION_FORMULA_PROFILE
                    and sheet_name == "Valuation Model"
                    else "workbook_v4_cache_stale"
                    if valuation_formula_profile == V4_VALUATION_FORMULA_PROFILE
                    and sheet_name == "Valuation Model"
                    else "workbook_cache_stale"
                ),
                matches,
                f"cached value {cell.value!r} differs from canonical {expected!r}",
                location,
            )
            sentinel_cells[location] = {
                "cachedValue": cell.value,
                "canonicalValue": expected,
            }

        if research_only:
            forbidden_output_cells = [
                *(f"{column}{row}" for row in range(17, 22) for column in "BCDEFGHIK"),
                *(f"B{row}" for row in range(25, 31)),
                "B13",
                "B14",
                "C14",
                "B34",
            ]
            for ref in forbidden_output_cells:
                cell = reader.cell("Valuation Model", ref)
                actual = cell.value if cell is not None else None
                add(
                    "workbook_research_only_valuation_output_present",
                    actual in (None, ""),
                    "research-only workbook contains a valuation scenario or decision output",
                    f"Valuation Model!{ref}",
                )
            for ref in ("B10", "B14", "B15", "B16", "B25", "F13"):
                cell = reader.cell("Decision", ref)
                actual = cell.value if cell is not None else None
                add(
                    "workbook_research_only_decision_output_present",
                    actual in (None, ""),
                    "research-only workbook contains an investment decision output",
                    f"Decision!{ref}",
                )

        for field, ref in (() if research_only else DECISION_TEXT_CELLS.items()):
            cell = reader.cell("Decision", ref)
            location = f"Decision!{ref}"
            present = cell is not None and isinstance(cell.value, str) and bool(cell.value.strip())
            add(
                "workbook_decision_text_missing",
                present,
                f"canonical decision field {field} is missing from its fixed cell",
                location,
            )
            if present:
                add(
                    "workbook_decision_text_mismatch",
                    cell.value == decision_text[field],
                    f"workbook decision field {field} differs from canonical",
                    location,
                )
            decision_text_report.append(
                {
                    "field": field,
                    "cell": location,
                    "value": cell.value if cell is not None else None,
                    "canonicalValue": decision_text[field],
                }
            )

        for field, contract in ENTRY_SENTINEL_CELLS.items():
            label_ref = contract["labelCell"]
            value_ref = contract["valueCell"]
            label_cell = reader.cell("Decision", label_ref)
            add(
                "workbook_entry_sentinel_label_mismatch",
                label_cell is not None and label_cell.value == contract["label"],
                f"entry sentinel label for {field} differs from the fixed map",
                f"Decision!{label_ref}",
            )
            value_cell = reader.cell("Decision", value_ref)
            actual = value_cell.value if value_cell is not None else None
            expected = entry_sentinels[field]
            add(
                "workbook_entry_sentinel_mismatch",
                _entry_cell_matches(field, actual, expected),
                f"entry sentinel {field} differs from canonical",
                f"Decision!{value_ref}",
            )
            entry_sentinel_report.append(
                {
                    "field": field,
                    "cell": f"Decision!{value_ref}",
                    "value": actual,
                    "canonicalValue": (
                        _entry_range_display(expected)
                        if field in {"setupBuyRange", "technicalBuyRange", "actionableBuyRange"}
                        else expected
                    ),
                }
            )

        instrument_cell = reader.cell("Decision", "F11")
        instrument_actual = instrument_cell.value if instrument_cell is not None else None
        add(
            "workbook_instrument_sentinel_mismatch",
            _matches(instrument_actual, instrument_id),
            "Decision listed-instrument sentinel differs from canonical",
            "Decision!F11",
        )
        instrument_report = {
            "field": "listedInstrument.instrumentId",
            "cell": "Decision!F11",
            "value": instrument_actual,
            "canonicalValue": instrument_id,
        }

        for index, expected in enumerate(financial_history["headers"]):
            ref = f"{chr(ord('B') + index)}5"
            cell = reader.cell("Financial History", ref)
            actual = cell.value if cell is not None else None
            add("workbook_financial_header_mismatch", actual == expected, "financial period header differs from canonical", f"Financial History!{ref}")
        for metric, row in FINANCIAL_METRIC_ROWS.items():
            label_cell = reader.cell("Financial History", f"A{row}")
            add(
                "workbook_financial_label_mismatch",
                label_cell is not None and label_cell.value == metric,
                "financial metric label differs from the fixed standard map",
                f"Financial History!A{row}",
            )
            expected_values_row = financial_history["valuesByMetric"].get(metric, [None] * 6)
            for index, expected in enumerate(expected_values_row):
                ref = f"{chr(ord('B') + index)}{row}"
                cell = reader.cell("Financial History", ref)
                actual = cell.value if cell is not None else None
                add(
                    "workbook_financial_value_mismatch",
                    _matches(actual, expected),
                    f"financial value for {metric} differs from canonical",
                    f"Financial History!{ref}",
                )
                financial_history_report.append(
                    {"metric": metric, "cell": f"Financial History!{ref}", "value": actual, "canonicalValue": expected}
                )
            expected_source = "; ".join(financial_history["sourceIds"].get(metric, []))
            source_cell = reader.cell("Financial History", f"H{row}")
            source_actual = source_cell.value if source_cell is not None else None
            add(
                "workbook_financial_source_mismatch",
                _matches(source_actual, expected_source or None),
                f"financial source IDs for {metric} differ from canonical",
                f"Financial History!H{row}",
            )

        for field, (label, row) in DERIVED_FINANCIAL_ROWS.items():
            label_cell = reader.cell("Financial History", f"A{row}")
            add(
                "workbook_derived_financial_label_mismatch",
                label_cell is not None and label_cell.value == label,
                f"derived financial label for {field} differs from the fixed map",
                f"Financial History!A{row}",
            )
            for index, column in enumerate(FCF_COLUMNS):
                expected = derived_financial_values[field][index]
                ref = f"{column}{row}"
                cell = reader.cell("Financial History", ref)
                actual = cell.value if cell is not None else None
                if field != "freeCashFlow":
                    add(
                        (
                            "workbook_operating_margin_cache_stale"
                            if field == "operatingMargin"
                            else "workbook_derived_financial_cache_stale"
                        ),
                        _matches(actual, expected),
                        f"derived financial cache for {field} differs from canonical inputs",
                        f"Financial History!{ref}",
                    )
                derived_financial_report.append(
                    {
                        "field": field,
                        "cell": f"Financial History!{ref}",
                        "value": actual,
                        "canonicalValue": expected,
                    }
                )

        for field, (label, ref) in TECHNICAL_SENTINELS.items():
            row = _row_index(ref)
            label_cell = reader.cell("Technical Setup", f"A{row}")
            add(
                "workbook_technical_label_mismatch",
                label_cell is not None and label_cell.value == label,
                "technical sentinel label differs from the fixed map",
                f"Technical Setup!A{row}",
            )
            value_cell = reader.cell("Technical Setup", ref)
            actual = value_cell.value if value_cell is not None else None
            expected = technical_sentinels[field]
            matches_technical = (
                _entry_cell_matches("technicalBuyRange", actual, json.loads(expected))
                if field == "buyRange"
                else _matches(actual, expected)
            )
            add(
                "workbook_technical_sentinel_mismatch",
                matches_technical,
                f"technical sentinel {field} differs from canonical",
                f"Technical Setup!{ref}",
            )
            source_cell = reader.cell("Technical Setup", f"C{row}")
            source_actual = source_cell.value if source_cell is not None else None
            expected_source = technical_sentinels["sourceIds"]
            add(
                "workbook_technical_source_mismatch",
                source_actual == expected_source,
                f"technical sentinel {field} source IDs differ from canonical",
                f"Technical Setup!C{row}",
            )
            technical_report.append(
                {"field": field, "cell": f"Technical Setup!{ref}", "value": actual, "canonicalValue": expected}
            )

        for rows, first_row, capacity, kind in (
            (earnings_rows, 5, 8, "earnings"),
            (catalyst_rows, 17, 10, "catalyst"),
        ):
            for row_offset in range(capacity):
                expected_row = rows[row_offset] if row_offset < len(rows) else [None] * 12
                actual_row = []
                for column_offset, expected in enumerate(expected_row):
                    ref = f"{chr(ord('A') + column_offset)}{first_row + row_offset}"
                    cell = reader.cell("Earnings Tracker", ref)
                    actual = cell.value if cell is not None else None
                    actual_row.append(actual)
                    add(
                        "workbook_earnings_row_mismatch",
                        _matches(actual, expected),
                        f"{kind} row differs from canonical",
                        f"Earnings Tracker!{ref}",
                    )
                if row_offset < len(rows):
                    earnings_report.append({"kind": kind, "row": first_row + row_offset, "values": actual_row})

        for column in FCF_COLUMNS:
            ocf_cell = reader.cell("Financial History", f"{column}15")
            capex_cell = reader.cell("Financial History", f"{column}16")
            fcf_cell = reader.cell("Financial History", f"{column}17")
            ocf_value = ocf_cell.value if ocf_cell is not None else None
            capex_value = capex_cell.value if capex_cell is not None else None
            fcf_value = fcf_cell.value if fcf_cell is not None else None
            ocf_present = ocf_value not in (None, "")
            capex_present = capex_value not in (None, "")
            ocf_numeric = _number(ocf_value)
            capex_numeric = _number(capex_value)
            fcf_numeric = _number(fcf_value)

            add(
                "workbook_ocf_cache_invalid",
                not ocf_present or ocf_numeric,
                "Operating Cash Flow cache must be numeric when populated",
                f"Financial History!{column}15",
            )
            add(
                "workbook_capex_cache_invalid",
                not capex_present or capex_numeric,
                "Capex cache must be numeric when populated",
                f"Financial History!{column}16",
            )
            if capex_numeric:
                add(
                    "workbook_capex_sign_convention",
                    float(capex_value) > 0,
                    "Capex must use a positive magnitude because Free Cash Flow subtracts Capex",
                    f"Financial History!{column}16",
                )

            expected_fcf = (
                float(ocf_value) - float(capex_value)
                if ocf_numeric and capex_numeric and float(capex_value) > 0
                else None
            )
            if expected_fcf is not None:
                add(
                    "workbook_fcf_cache_missing",
                    fcf_numeric,
                    "Free Cash Flow cache must be numeric when OCF and Capex are populated",
                    f"Financial History!{column}17",
                )
                if fcf_numeric:
                    add(
                        "workbook_fcf_cache_stale",
                        _close(fcf_value, expected_fcf),
                        f"Free Cash Flow cache {fcf_value!r} differs from OCF minus Capex {expected_fcf!r}",
                        f"Financial History!{column}17",
                    )
            else:
                add(
                    "workbook_fcf_partial_inputs",
                    fcf_value in (None, ""),
                    "Free Cash Flow must remain blank until both OCF and positive-magnitude Capex are numeric",
                    f"Financial History!{column}17",
                )

            free_cash_flow_report.append(
                {
                    "periodColumn": column,
                    "ocfCell": f"Financial History!{column}15",
                    "capexCell": f"Financial History!{column}16",
                    "fcfCell": f"Financial History!{column}17",
                    "ocf": ocf_value,
                    "capex": capex_value,
                    "fcf": fcf_value,
                    "expectedFcf": expected_fcf,
                    "formula": fcf_cell.formula if fcf_cell is not None else None,
                }
            )

        price_sentinels = (
            RESEARCH_ONLY_PRICE_SENTINEL_CELLS if research_only else PRICE_SENTINEL_CELLS
        )
        for sheet_name, ref, semantic in price_sentinels:
            cell = reader.cell(sheet_name, ref)
            location = f"{sheet_name}!{ref}"
            if cell is None:
                add("workbook_price_cell_missing", False, "price/target sentinel cell is missing", location)
                continue
            try:
                format_code = reader.format_code(cell)
            except ValueError as exc:
                add("workbook_number_format_invalid", False, str(exc), location)
                continue
            is_percent = _is_percent_format(format_code)
            add("workbook_price_percent_format", not is_percent, "price/target sentinel uses a percent number format", location)
            number_formats.append(
                {"semantic": semantic, "cell": location, "formatCode": format_code, "percent": is_percent}
            )

        for index, expected_header in enumerate(CHECK_HEADER, start=1):
            ref = f"{chr(64 + index)}4"
            cell = reader.cell("Checks", ref)
            add("workbook_checks_header", cell is not None and cell.value == expected_header, f"Checks header must be {expected_header}", f"Checks!{ref}")

        check_contracts = RESEARCH_ONLY_CHECK_ROWS if research_only else CHECK_ROWS
        for contract in check_contracts:
            row = contract["row"]
            expected = expected_verdict if contract["id"] == "CHK-005" else contract["expected"]
            values = {column: reader.cell("Checks", f"{column}{row}") for column in "ABCDEFG"}
            add("workbook_checks_mismatch", values["A"] is not None and values["A"].value == contract["id"], "check ID differs", f"Checks!A{row}")
            add("workbook_checks_mismatch", values["B"] is not None and values["B"].value == contract["semanticKey"], "check semantic key differs", f"Checks!B{row}")
            add("workbook_checks_mismatch", values["C"] is not None and values["C"].value == "OK", "check status cache must be OK", f"Checks!C{row}")
            add("workbook_checks_mismatch", values["D"] is not None and values["D"].value == contract["evidence"], "check evidence differs", f"Checks!D{row}")
            add("workbook_checks_mismatch", values["E"] is not None and values["E"].value is not None, "check actual cache is missing", f"Checks!E{row}")
            add("workbook_checks_mismatch", values["F"] is not None and values["F"].value is not None, "check expected value is missing", f"Checks!F{row}")
            add("workbook_checks_mismatch", values["G"] is not None and _close(values["G"].value, CHECK_TOLERANCE), "check tolerance must be 1e-9", f"Checks!G{row}")
            if valuation_formula_profile in {V4_VALUATION_FORMULA_PROFILE, V5_VALUATION_FORMULA_PROFILE} and values["G"] is not None:
                tolerance_location = f"Checks!G{row}"
                try:
                    tolerance_format = reader.format_code(values["G"])
                except ValueError as exc:
                    add(
                        "workbook_checks_tolerance_format",
                        False,
                        str(exc),
                        tolerance_location,
                    )
                else:
                    add(
                        "workbook_checks_tolerance_format",
                        tolerance_format.upper()
                        == V4_CHECK_TOLERANCE_NUMBER_FORMAT.upper(),
                        "capital-intensive check tolerance must use compact scientific notation",
                        tolerance_location,
                    )
                    number_formats.append(
                        {
                            "semantic": "check_tolerance",
                            "cell": tolerance_location,
                            "formatCode": tolerance_format,
                            "percent": _is_percent_format(tolerance_format),
                        }
                    )
            actual_value = values["E"].value if values["E"] else None
            expected_value = values["F"].value if values["F"] else None
            add(
                "workbook_checks_mismatch",
                (_close(actual_value, contract["expected"]) if contract["id"] != "CHK-005" else actual_value == expected_verdict),
                "check actual cache does not reconcile",
                f"Checks!E{row}",
            )
            add(
                "workbook_checks_mismatch",
                (_close(expected_value, expected) if _number(expected) else expected_value == expected),
                "check expected cache differs from canonical",
                f"Checks!F{row}",
            )
            check_report.append(
                {
                    "id": contract["id"],
                    "semanticKey": contract["semanticKey"],
                    "status": values["C"].value if values["C"] else None,
                    "statusCell": f"Checks!C{row}",
                    "formulaEvidence": contract["evidence"],
                    "actual": actual_value,
                    "expected": expected_value,
                    "tolerance": values["G"].value if values["G"] else None,
                    "actualCell": f"Checks!E{row}",
                }
            )

        for ref, cell in reader.sheets.get("Checks", {}).items():
            if _row_index(ref) >= 11 and 1 <= _column_index(ref) <= 7 and cell.value not in (None, ""):
                add("workbook_checks_extra_row", False, "Checks sheet contains rows beyond the exact six-row contract", f"Checks!{ref}")
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        failures.append(_failure("workbook_package_invalid", str(exc), "workbook"))
        formula_count = 0
    finally:
        if reader is not None:
            reader.close()

    report = {
        "schemaVersion": SCHEMA_VERSION,
        "workbookFileName": workbook_path.name,
        "workbookSha256": workbook_hash,
        "canonicalResearchSha256": canonical_hash,
        "checkProfile": check_profile,
        "pass": not failures,
        "formulaCount": formula_count,
        "formulaErrors": formula_errors,
        "requiredCells": required_cells,
        "sentinelCells": sentinel_cells,
        "checks": check_report,
        "numberFormats": number_formats,
        "decisionTextCells": decision_text_report,
        "entrySentinelCells": entry_sentinel_report,
        "freeCashFlowChecks": free_cash_flow_report,
        "financialHistoryCells": financial_history_report,
        "derivedFinancialCells": derived_financial_report,
        "technicalSentinelCells": technical_report,
        "earningsRows": earnings_report,
        "instrumentSentinel": instrument_report,
        "failures": failures,
    }
    if valuation_formula_profile is not None:
        report["valuationFormulaProfile"] = valuation_formula_profile
    if valuation_policy is not None:
        report["valuationPolicy"] = valuation_policy
    return report


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("canonical", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        canonical = json.loads(args.canonical.read_text(encoding="utf-8"))
        if not isinstance(canonical, dict):
            raise ValueError("canonical packet must be a JSON object")
        report = audit_workbook(args.workbook, canonical)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        report = {
            "schemaVersion": SCHEMA_VERSION,
            "workbookFileName": args.workbook.name,
            "workbookSha256": _sha256_file(args.workbook) if args.workbook.is_file() else None,
            "canonicalResearchSha256": None,
            "pass": False,
            "formulaCount": 0,
            "formulaErrors": [],
            "requiredCells": {},
            "sentinelCells": {},
            "checks": [],
            "numberFormats": [],
            "decisionTextCells": [],
            "entrySentinelCells": [],
            "freeCashFlowChecks": [],
            "financialHistoryCells": [],
            "derivedFinancialCells": [],
            "technicalSentinelCells": [],
            "earningsRows": [],
            "instrumentSentinel": {},
            "failures": [_failure("workbook_audit_runtime_error", str(exc), "workbook")],
        }
    _write_json(args.output, report)
    print(json.dumps({"ok": report["pass"], "output": str(args.output), "failureCount": len(report["failures"])}))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

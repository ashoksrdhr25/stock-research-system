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

ANALYSIS_COVERAGE_FAMILIES = (
    "financials",
    "earnings_catalysts",
    "balance_sheet",
    "market_landscape",
    "competition",
    "game_theory",
    "social_customer_evidence",
    "business_drivers",
    "gtm",
    "leadership",
)
ANALYSIS_COVERAGE_HEADERS = (
    "family",
    "status",
    "materiality",
    "rationale",
    "source_ids",
    "known_omissions",
    "reader_implication",
)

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


def expected_analysis_coverage_cells(canonical: Mapping[str, Any]) -> dict[str, Any]:
    """Return the exact physical coverage ledger required in the main workbook."""

    coverage = canonical.get("analysisCoverage")
    if coverage is None:
        return {}
    if not isinstance(coverage, Mapping):
        raise ValueError("canonical.analysisCoverage must be an object")
    if set(coverage) != set(ANALYSIS_COVERAGE_FAMILIES):
        raise ValueError("canonical.analysisCoverage must contain the exact ten-family ledger")
    sources = canonical.get("sources")
    if isinstance(sources, list):
        source_count = len(sources)
    elif isinstance(sources, Mapping) and isinstance(sources.get("rows"), list):
        source_count = len(sources["rows"])
    else:
        source_count = 0
    source_capacity = max(20, source_count)
    section_row = 4 + source_capacity + 2
    header_row = section_row + 1
    first_row = header_row + 1
    result: dict[str, Any] = {
        f"Sources & Audit!A{section_row}": "Analysis Coverage Ledger",
    }
    for index, header in enumerate(ANALYSIS_COVERAGE_HEADERS):
        result[f"Sources & Audit!{chr(ord('A') + index)}{header_row}"] = header
    for offset, family in enumerate(ANALYSIS_COVERAGE_FAMILIES):
        item = coverage.get(family)
        if not isinstance(item, Mapping):
            raise ValueError(f"canonical.analysisCoverage.{family} must be an object")
        row = first_row + offset
        values = (
            family,
            item.get("status"),
            item.get("materiality"),
            item.get("rationale"),
            ", ".join(str(value).strip() for value in item.get("sourceIds", [])),
            ", ".join(str(value).strip() for value in item.get("knownOmissions", [])),
            item.get("readerImplication"),
        )
        for index, value in enumerate(values):
            result[f"Sources & Audit!{chr(ord('A') + index)}{row}"] = value
    return result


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


def _required_formula_contract(*, research_only: bool = False) -> dict[tuple[str, str], str]:
    formulas: dict[tuple[str, str], str] = {}
    formulas[("Summary", "C26")] = SUMMARY_FINANCIAL_CONTEXT_FORMULA
    for ref, formula in SUMMARY_MODEL_OUTPUT_FORMULAS.items():
        formulas[("Summary", ref)] = formula
    scenario_rows = (17, 18, 19, 20, 21) if research_only else (17, 18, 20)
    for row in scenario_rows:
        guard = 'IF($B$12="policy_ineligible","",' if research_only else ""
        close_guard = ")" if research_only else ""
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
    analysis_coverage_cells: dict[str, Any] = {}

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
        expected_coverage_cells = expected_analysis_coverage_cells(canonical)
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
        listed_instrument = canonical.get("listedInstrument")
        if listed_instrument is None:
            instrument_id = None
        elif not isinstance(listed_instrument, Mapping) or not isinstance(listed_instrument.get("instrumentId"), str) or not listed_instrument["instrumentId"].strip():
            raise ValueError("canonical.listedInstrument.instrumentId must be a nonblank string")
        else:
            instrument_id = listed_instrument["instrumentId"]
    except (KeyError, TypeError, ValueError, DecisionPolicyError) as exc:
        return {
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
            "analysisCoverageCells": {},
            "failures": [_failure("canonical_contract_invalid", str(exc), "canonical")],
        }

    reader: XlsxReader | None = None
    try:
        reader = XlsxReader(workbook_path)
        add("workbook_tab_order", list(reader.sheet_paths) == REQUIRED_TABS, "workbook tabs differ from exact 14-tab order", "workbook.tabs")

        for location, expected in expected_coverage_cells.items():
            sheet_name, ref = location.split("!", 1)
            cell = reader.cell(sheet_name, ref)
            actual = cell.value if cell is not None else None
            add(
                "workbook_analysis_coverage_cell_mismatch",
                cell is not None and actual == expected,
                f"analysis coverage cell differs from canonical value {expected!r}",
                location,
            )
            if cell is not None:
                analysis_coverage_cells[location] = actual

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
            research_only=research_only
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
                        "workbook_fcf_formula_contract"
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

        for (sheet_name, ref), expected in expected_values.items():
            cell = reader.cell(sheet_name, ref)
            location = f"{sheet_name}!{ref}"
            add("workbook_cache_missing", cell is not None and cell.value is not None, "required cached value is missing", location)
            if cell is None or cell.value is None:
                continue
            matches = _close(cell.value, expected) if _number(expected) else cell.value == expected
            add("workbook_cache_stale", matches, f"cached value {cell.value!r} differs from canonical {expected!r}", location)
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

    return {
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
        "analysisCoverageCells": analysis_coverage_cells,
        "failures": failures,
    }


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

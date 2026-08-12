#!/usr/bin/env python3
"""Deterministic mutation tests for the public XLSX workbook audit."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from audit_stock_research_workbook import (  # noqa: E402
    CHECK_HEADER,
    CHECK_ROWS,
    DECISION_TEXT_CELLS,
    DERIVED_FINANCIAL_ROWS,
    DOC_REL_NS,
    ENTRY_SENTINEL_CELLS,
    FCF_COLUMNS,
    FINANCIAL_METRIC_ROWS,
    NS,
    NO_ACTIONABLE_ENTRY_TEXT,
    REL_NS,
    RESEARCH_ONLY_CHECK_ROWS,
    REQUIRED_TABS,
    SUMMARY_FINANCIAL_CONTEXT_FORMULA,
    SUMMARY_MODEL_OUTPUT_FORMULAS,
    TECHNICAL_SENTINELS,
    _derived_financial_values,
    _canonical_research_only,
    _number,
    _required_formula_contract,
    audit_workbook,
    expected_analysis_coverage_cells,
)


ET.register_namespace("", NS)
ET.register_namespace("r", DOC_REL_NS)

GUARDED_DERIVED_REFS = ("C7", "B9", "B11", "B13", "B18", "B21", "B22")


def canonical_fixture() -> dict:
    current_price = 100.0
    scenarios = [
        {"id": "bear", "probability": 0.25, "targetPrice": 60.0, "revenueGrowth": 0.0, "operatingMargin": 0.075, "relativeValuationFactor": 0.8, "operatingIncome": 75.0, "dilutedShares": 105.0},
        {"id": "base", "probability": 0.50, "targetPrice": 160.0, "revenueGrowth": 0.0, "operatingMargin": 0.16, "relativeValuationFactor": 1.0, "operatingIncome": 160.0, "dilutedShares": 105.0},
        {"id": "bull", "probability": 0.25, "targetPrice": 220.0, "revenueGrowth": 0.0, "operatingMargin": 11.0 / 60.0, "relativeValuationFactor": 1.2, "operatingIncome": 550.0 / 3.0, "dilutedShares": 105.0},
    ]
    return {
        "version": "1.1",
        "runId": "AMD-20260710-workbook-audit",
        "ticker": "AMD",
        "listedInstrument": {"instrumentId": "US-AMD-COMMON"},
        "financialHistory": {
            "headers": ["FY-4A", "FY-3A", "FY-2A", "FY-1A", "FY0A", "LTM"],
            "valuesByMetric": {
                "Revenue ($mm)": [800.0, 840.0, 880.0, 920.0, 960.0, 1000.0],
                "Gross Profit ($mm)": [320.0, 344.4, 369.6, 395.6, 422.4, 450.0],
                "Opex ($mm)": [240.0, 247.8, 255.2, 262.2, 268.8, 275.0],
                "Operating Income ($mm)": [64.0, 71.4, 79.2, 87.4, 96.0, 105.0],
                "EBITDA ($mm)": [90.0, 96.0, 103.0, 111.0, 120.0, 130.0],
                "Operating Cash Flow ($mm)": [100.0, 110.0, 120.0, 130.0, 140.0, 150.0],
                "Capex ($mm)": [20.0, 21.0, 22.0, 23.0, 24.0, 25.0],
                "Cash & Equivalents ($mm)": [100.0, 105.0, 110.0, 115.0, 120.0, 125.0],
                "Total Debt ($mm)": [300.0, 295.0, 290.0, 285.0, 280.0, 275.0],
                "Diluted Shares (mm)": [100.0, 101.0, 102.0, 103.0, 104.0, 105.0],
            },
            "sourceIds": {
                "Revenue ($mm)": ["SRC-FIN-1", "SRC-FIN-2"],
                "Gross Profit ($mm)": ["SRC-FIN-1"],
                "Opex ($mm)": ["SRC-FIN-1"],
                "Operating Income ($mm)": ["SRC-FIN-1", "SRC-FIN-2"],
                "EBITDA ($mm)": ["SRC-FIN-1"],
                "Operating Cash Flow ($mm)": ["SRC-FIN-1"],
                "Capex ($mm)": ["SRC-FIN-1"],
                "Cash & Equivalents ($mm)": ["SRC-FIN-1"],
                "Total Debt ($mm)": ["SRC-FIN-1"],
                "Diluted Shares (mm)": ["SRC-FIN-1", "SRC-FIN-2"],
            },
        },
        "technicalSetup": {
            "asOfDate": "2026-07-10",
            "currentPrice": 100.0,
            "indicators": {"sma20": 96.0, "sma50": 92.0, "sma200": 80.0, "rsi14": 57.25, "atr14": 4.5},
            "nearestSupport": 94.0,
            "nearestResistance": 108.0,
            "buyRange": [92.0, 96.0],
            "posture": "wait_for_retest",
            "sourceIds": ["SRC-MARKET"],
        },
        "earningsTracker": {
            "rows": [["Q2 2026", "2026-07-10", 250.0, 0.12, 0.55, 40.0, 1.25, 5.0, 0.05, "raised", "primary filing", "SRC-FIN-2"]],
            "catalystSetupRows": [["Next earnings", "revenue", "beat guide", "pending", "pending", "review_required", "none", "wait", "monitor", "SRC-FIN-2", "complete", "canonical row"]],
        },
        "valuationModel": {
            "currentPrice": current_price,
            "scenarioPolicy": {
                "inputs": {
                    "anchors": {
                        "ltmRevenue": {"value": 1000.0},
                        "ltmOperatingIncome": {"value": 100.0},
                    }
                }
            },
            "scenarios": scenarios,
            "expectedTarget": 150.0,
            "expectedReturn": 0.5,
            "probabilityOfLoss": 0.25,
            "conditionalExpectedLoss": 0.4,
            "twoX": {
                "requiredPrice": 200.0,
                "verdict": "bull_case_only",
                "qualifyingProbability": 0.25,
            },
        },
        "decision": {
            "vehicle": "Buy through unlevered common shares after the required setup confirms.",
            "primaryDownside": "Over 12–18 months, slower adoption could reduce revenue growth and valuation, lowering owner returns.",
            "falsifier": "At the next two quarterly reviews, two revenue misses would downgrade the recommendation to watch.",
            "buyRange": [92.0, 95.0],
            "valuationEntryCeiling": 95.0,
            "technicalBuyRange": [92.0, 96.0],
            "actionableBuyRange": [92.0, 95.0],
            "entryPolicy": {
                "valuationEntryCeiling": 95.0,
                "technicalBuyRange": [92.0, 96.0],
                "actionableBuyRange": [92.0, 95.0],
                "bindingConstraint": "valuation",
            },
            "dilution": {
                "basicShares": 100.0,
                "dilutedShares": 105.0,
                "dilutionPct": 0.05,
            }
        },
    }


def sparse_financial_fixture() -> dict:
    canonical = canonical_fixture()
    financial = canonical["financialHistory"]
    for metric in (
        "Gross Profit ($mm)",
        "Opex ($mm)",
        "EBITDA ($mm)",
        "Operating Cash Flow ($mm)",
        "Capex ($mm)",
        "Cash & Equivalents ($mm)",
        "Total Debt ($mm)",
    ):
        financial["valuesByMetric"].pop(metric)
        financial["sourceIds"].pop(metric)
    financial["valuesByMetric"]["Revenue ($mm)"][:3] = [None, None, None]
    financial["valuesByMetric"]["Operating Income ($mm)"][:3] = [None, None, None]
    return canonical


def research_only_canonical_fixture() -> dict:
    canonical = canonical_fixture()
    canonical["publication"] = {"mode": "research_only"}
    canonical["technicalSetup"]["instrumentId"] = "US-AMD-COMMON"
    canonical["valuationModel"] = {
        "status": "valuation_ineligible",
        "currentPrice": 100.0,
        "reportedAnchors": {
            "ltmRevenue": {"value": 1000.0},
            "ltmOperatingIncome": {"value": 105.0},
            "priorLtmRevenue": {"value": 960.0},
            "priorLtmOperatingIncome": {"value": 96.0},
            "dilutedShares": {"value": 105.0},
        },
        "eligibility": {"status": "ineligible"},
    }
    canonical["decision"] = {
        "investmentDecisionStatus": "not_issued",
        "instrumentId": "US-AMD-COMMON",
        "evidenceConfidence": "medium",
        "currentPrice": 100.0,
        "technicalPosture": "wait_for_retest",
        "technicalBuyRange": [92.0, 96.0],
        "valuationStatusExplanation": "Every installed valuation policy is ineligible.",
        "valuationUnlockCondition": "Wait for source-backed eligible valuation inputs.",
        "falsifier": "Two operating misses would end the monitoring thesis.",
        "technicalMonitoringCaveat": "The technical range is monitoring-only.",
        "sourceIds": ["SRC-FIN-1", "SRC-MARKET"],
        "claimIds": ["CLM-1"],
        "bridgeIds": ["BRG-1"],
    }
    return canonical


def analysis_coverage_canonical_fixture() -> dict:
    canonical = canonical_fixture()
    canonical["packetVersion"] = "1.9"
    canonical["sources"] = [{"id": "SRC-FIN-1"}]
    canonical["analysisCoverage"] = {
        family: {
            "status": "insufficient_disclosure",
            "materiality": "material",
            "rationale": f"The {family} evidence was checked but remains incomplete.",
            "sourceIds": ["SRC-FIN-1"],
            "knownOmissions": [f"Missing complete {family} evidence."],
            "readerImplication": f"Treat {family} conclusions as an explicit evidence gap.",
        }
        for family in (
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
    }
    return canonical


def _cell(ref: str, value=None, *, formula: str | None = None, style: int = 0) -> ET.Element:
    attributes = {"r": ref}
    if style:
        attributes["s"] = str(style)
    is_string = isinstance(value, str)
    if is_string:
        attributes["t"] = "str" if formula is not None else "inlineStr"
    cell = ET.Element(f"{{{NS}}}c", attributes)
    if formula is not None:
        formula_node = ET.SubElement(cell, f"{{{NS}}}f")
        formula_node.text = formula[1:] if formula.startswith("=") else formula
    if is_string and formula is None:
        inline = ET.SubElement(cell, f"{{{NS}}}is")
        text = ET.SubElement(inline, f"{{{NS}}}t")
        text.text = value
    elif value is not None:
        cached = ET.SubElement(cell, f"{{{NS}}}v")
        if isinstance(value, bool):
            cached.text = "1" if value else "0"
        else:
            cached.text = str(value)
    return cell


def _sheet_bytes(cells: list[ET.Element]) -> bytes:
    root = ET.Element(f"{{{NS}}}worksheet")
    sheet_data = ET.SubElement(root, f"{{{NS}}}sheetData")
    rows: dict[int, ET.Element] = {}
    for cell in sorted(cells, key=lambda item: (int(''.join(filter(str.isdigit, item.attrib['r']))), item.attrib['r'])):
        row_number = int("".join(filter(str.isdigit, cell.attrib["r"])))
        row = rows.setdefault(row_number, ET.Element(f"{{{NS}}}row", {"r": str(row_number)}))
        row.append(cell)
    for row_number in sorted(rows):
        sheet_data.append(rows[row_number])
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _styles_bytes() -> bytes:
    root = ET.Element(f"{{{NS}}}styleSheet")
    num_fmts = ET.SubElement(root, f"{{{NS}}}numFmts", {"count": "1"})
    ET.SubElement(num_fmts, f"{{{NS}}}numFmt", {"numFmtId": "164", "formatCode": "$#,##0.00"})
    fonts = ET.SubElement(root, f"{{{NS}}}fonts", {"count": "1"})
    ET.SubElement(fonts, f"{{{NS}}}font")
    fills = ET.SubElement(root, f"{{{NS}}}fills", {"count": "1"})
    ET.SubElement(fills, f"{{{NS}}}fill")
    borders = ET.SubElement(root, f"{{{NS}}}borders", {"count": "1"})
    ET.SubElement(borders, f"{{{NS}}}border")
    xfs = ET.SubElement(root, f"{{{NS}}}cellXfs", {"count": "3"})
    ET.SubElement(xfs, f"{{{NS}}}xf", {"numFmtId": "0", "fontId": "0", "fillId": "0", "borderId": "0", "xfId": "0"})
    ET.SubElement(xfs, f"{{{NS}}}xf", {"numFmtId": "164", "fontId": "0", "fillId": "0", "borderId": "0", "xfId": "0", "applyNumberFormat": "1"})
    ET.SubElement(xfs, f"{{{NS}}}xf", {"numFmtId": "10", "fontId": "0", "fillId": "0", "borderId": "0", "xfId": "0", "applyNumberFormat": "1"})
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _workbook_parts(sheet_names: list[str]) -> tuple[bytes, bytes]:
    workbook = ET.Element(f"{{{NS}}}workbook")
    sheets = ET.SubElement(workbook, f"{{{NS}}}sheets")
    relationships = ET.Element(f"{{{REL_NS}}}Relationships")
    for index, name in enumerate(sheet_names, start=1):
        ET.SubElement(
            sheets,
            f"{{{NS}}}sheet",
            {"name": name, "sheetId": str(index), f"{{{DOC_REL_NS}}}id": f"rId{index}"},
        )
        ET.SubElement(
            relationships,
            f"{{{REL_NS}}}Relationship",
            {
                "Id": f"rId{index}",
                "Type": f"{DOC_REL_NS}/worksheet",
                "Target": f"worksheets/sheet{index}.xml",
            },
        )
    return (
        ET.tostring(workbook, encoding="utf-8", xml_declaration=True),
        ET.tostring(relationships, encoding="utf-8", xml_declaration=True),
    )


def write_workbook(
    path: Path,
    *,
    canonical: dict | None = None,
    remove_formulas: bool = False,
    stale_cache: bool = False,
    percent_price: bool = False,
    check_id_mismatch: bool = False,
    formula_error: bool = False,
    conditional_loss_cache: float | None = None,
    optional_formula_without_cache: bool = False,
    decision_text_mismatch: str | None = None,
    decision_text_missing: str | None = None,
    fcf_plus_formula: bool = False,
    negative_capex: bool = False,
    zero_capex: bool = False,
    stale_fcf_cache: bool = False,
    financial_value_blank: bool = False,
    financial_value_stale: bool = False,
    financial_source_stale: bool = False,
    financial_label_alias: bool = False,
    technical_mismatch: bool = False,
    earnings_mismatch: bool = False,
    instrument_mismatch: bool = False,
    missing_scenario_shares: bool = False,
    entry_sentinel_mismatch: str | None = None,
    summary_legacy_formula: bool = False,
    stale_margin_cache: bool = False,
    missing_populated_derived_cache: bool = False,
    derived_formula_mismatch_ref: str | None = None,
    stale_blank_derived_ref: str | None = None,
    missing_populated_derived_ref: str | None = None,
    summary_model_formula_mismatch_ref: str | None = None,
    analysis_coverage_mismatch: bool = False,
) -> None:
    formulas = _required_formula_contract()
    canonical = copy.deepcopy(canonical or canonical_fixture())
    valuation = canonical["valuationModel"]
    decision = canonical["decision"]
    scenario_by_id = {row["id"].lower(): row for row in valuation["scenarios"]}
    policy_anchors = valuation["scenarioPolicy"]["inputs"]["anchors"]
    current_price = float(valuation["currentPrice"])
    dilution = decision["dilution"]
    diluted_shares = float(dilution["dilutedShares"])
    scenario_rows = {"bull": 17, "base": 18, "bear": 20}
    valuation_values = {
        "B6": current_price,
        "B7": diluted_shares,
        "B8": float(policy_anchors["ltmRevenue"]["value"]),
        "B9": float(policy_anchors["ltmOperatingIncome"]["value"]),
        "B13": float(dilution["basicShares"]),
        "B14": diluted_shares,
        "C14": float(dilution["dilutionPct"]),
        "B25": sum(float(row["probability"]) for row in scenario_by_id.values()),
        "B26": float(valuation["expectedReturn"]),
        "B27": float(valuation["probabilityOfLoss"]),
        "B28": float(scenario_by_id["base"]["targetPrice"]),
        "B29": float(valuation["expectedTarget"]),
        "B30": float(valuation["conditionalExpectedLoss"]) if conditional_loss_cache is None else conditional_loss_cache,
        "B33": float(valuation["twoX"]["requiredPrice"]),
    }
    for scenario_id, row_number in scenario_rows.items():
        scenario = scenario_by_id[scenario_id]
        target = float(scenario["targetPrice"])
        scenario_return = target / current_price - 1
        valuation_values.update(
            {
                f"B{row_number}": float(scenario["probability"]),
                f"C{row_number}": float(scenario["revenueGrowth"]),
                f"D{row_number}": float(scenario["operatingMargin"]),
                f"E{row_number}": float(scenario["relativeValuationFactor"]),
                f"F{row_number}": float(scenario["operatingIncome"]),
                f"G{row_number}": (
                    999.0 if stale_cache and scenario_id == "base" else target
                ),
                f"H{row_number}": scenario_return,
                f"I{row_number}": float(scenario["probability"]) * scenario_return,
                f"K{row_number}": None if missing_scenario_shares and scenario_id == "bull" else float(scenario["dilutedShares"]),
            }
        )
    workbook_cells: dict[str, list[ET.Element]] = {name: [] for name in REQUIRED_TABS}
    for location, value in expected_analysis_coverage_cells(canonical).items():
        sheet_name, ref = location.split("!", 1)
        if analysis_coverage_mismatch and ref == "B28":
            value = "complete"
        workbook_cells[sheet_name].append(_cell(ref, value))
    if optional_formula_without_cache:
        workbook_cells["Summary"].append(_cell("A1", None, formula='=IF(TRUE,"","")'))
    summary_formula = (
        '=IFERROR(TEXT(\'Financial History\'!G18,"0.0%")&" FCF margin; "'
        '&TEXT(\'Financial History\'!G22,"0.0x")&" net leverage","Pending")'
        if summary_legacy_formula
        else formulas[("Summary", "C26")]
    )
    financial_values = canonical["financialHistory"]["valuesByMetric"]
    summary_derived_values = _derived_financial_values(financial_values)
    ltm_revenue = financial_values["Revenue ($mm)"][5]
    ltm_gross_margin = summary_derived_values["grossMargin"][5]
    ltm_ebitda_margin = summary_derived_values["ebitdaMargin"][5]
    ltm_fcf_margin = summary_derived_values["fcfMargin"][5]
    ltm_net_leverage = summary_derived_values["netLeverage"][5]
    summary_context = "; ".join(
        [
            f"${float(ltm_revenue):,.0f}mm LTM revenue" if _number(ltm_revenue) else "N/A revenue",
            f"{float(ltm_gross_margin):.1%} GM" if _number(ltm_gross_margin) else "N/A GM",
            (
                f"{float(ltm_ebitda_margin):.1%} EBITDA margin"
                if _number(ltm_ebitda_margin)
                else "N/A EBITDA margin"
            ),
            f"{float(ltm_fcf_margin):.1%} FCF margin" if _number(ltm_fcf_margin) else "N/A FCF margin",
            (
                f"{float(ltm_net_leverage):.1f}x net leverage"
                if _number(ltm_net_leverage)
                else "N/A net leverage"
            ),
        ]
    )
    workbook_cells["Summary"].append(
        _cell(
            "C26",
            summary_context,
            formula=None if remove_formulas else summary_formula,
        )
    )
    for ref, field in (("B36", "fcfMargin"), ("B37", "netLeverage")):
        value = summary_derived_values[field][5]
        if value is None:
            value = "N/A"
        formula = None if remove_formulas else SUMMARY_MODEL_OUTPUT_FORMULAS[ref]
        if summary_model_formula_mismatch_ref == ref:
            formula = f"='Financial History'!G{18 if ref == 'B36' else 22}"
        workbook_cells["Summary"].append(_cell(ref, value, formula=formula))
    formula_refs = {ref for sheet, ref in formulas if sheet == "Valuation Model"}
    price_refs = {"B6", "G17", "G18", "G20", "B28", "B29", "B33"}
    for ref, value in valuation_values.items():
        formula = formulas.get(("Valuation Model", ref)) if ref in formula_refs and not remove_formulas else None
        if formula_error and ref == "B26":
            value = "#REF!"
        style = 2 if percent_price and ref == "B6" else (1 if ref in price_refs else 0)
        workbook_cells["Valuation Model"].append(_cell(ref, value, formula=formula, style=style))

    financial = canonical["financialHistory"]
    for index, header in enumerate(financial["headers"]):
        workbook_cells["Financial History"].append(_cell(f"{chr(ord('B') + index)}5", header))
    for metric, row in FINANCIAL_METRIC_ROWS.items():
        label = "EBITDA ($mm)" if financial_label_alias and metric == "Operating Income ($mm)" else metric
        workbook_cells["Financial History"].append(_cell(f"A{row}", label))
        values = financial["valuesByMetric"].get(metric, [None] * 6)
        for index, value in enumerate(values):
            if financial_value_blank and metric == "Revenue ($mm)" and index == 5:
                value = None
            if financial_value_stale and metric == "Revenue ($mm)" and index == 5:
                value = 999.0
            workbook_cells["Financial History"].append(_cell(f"{chr(ord('B') + index)}{row}", value))
        source = "; ".join(financial["sourceIds"].get(metric, []))
        if financial_source_stale and metric == "Revenue ($mm)":
            source = "SRC-WRONG"
        if source:
            workbook_cells["Financial History"].append(_cell(f"H{row}", source))

    derived_values = _derived_financial_values(financial["valuesByMetric"])
    for field, (label, row) in DERIVED_FINANCIAL_ROWS.items():
        workbook_cells["Financial History"].append(_cell(f"A{row}", label))
        if field in {"freeCashFlow", "operatingMargin"}:
            continue
        for index, column in enumerate(FCF_COLUMNS):
            if field == "revenueGrowth" and index == 0:
                continue
            ref = f"{column}{row}"
            formula = None if remove_formulas else formulas[("Financial History", ref)]
            if derived_formula_mismatch_ref == ref:
                formula = "=0"
            value = derived_values[field][index]
            if stale_blank_derived_ref == ref:
                value = 0.0
            if missing_populated_derived_ref == ref:
                value = None
            workbook_cells["Financial History"].append(_cell(ref, value, formula=formula))

    ocf_values = financial["valuesByMetric"].get("Operating Cash Flow ($mm)", [None] * 6)
    capex_values = financial["valuesByMetric"].get("Capex ($mm)", [None] * 6)
    revenue_values = financial["valuesByMetric"]["Revenue ($mm)"]
    operating_values = financial["valuesByMetric"]["Operating Income ($mm)"]
    for index, column in enumerate(FCF_COLUMNS):
        ocf = ocf_values[index]
        capex = capex_values[index]
        if negative_capex and column == "B" and isinstance(capex, (int, float)):
            capex = -abs(capex)
            workbook_cells["Financial History"] = [
                cell for cell in workbook_cells["Financial History"] if cell.attrib["r"] != "B16"
            ]
            workbook_cells["Financial History"].append(_cell("B16", capex))
        if zero_capex and column == "B":
            capex = 0.0
            workbook_cells["Financial History"] = [
                cell for cell in workbook_cells["Financial History"] if cell.attrib["r"] != "B16"
            ]
            workbook_cells["Financial History"].append(_cell("B16", capex))
        fcf_formula = None if remove_formulas else formulas[("Financial History", f"{column}17")]
        fcf = (
            float(ocf) - float(capex)
            if isinstance(ocf, (int, float))
            and not isinstance(ocf, bool)
            and isinstance(capex, (int, float))
            and not isinstance(capex, bool)
            and capex > 0
            else None
        )
        if fcf_plus_formula and column == "B":
            fcf_formula = '=IF(OR(NOT(ISNUMBER(B15)),NOT(ISNUMBER(B16)),B16<=0),"",IFERROR(B15+B16,""))'
            fcf = ocf + capex
        if stale_fcf_cache and column == "B":
            fcf = 999.0
        if missing_populated_derived_cache and column == "B":
            fcf = None
        if stale_blank_derived_ref == f"{column}17":
            fcf = 0.0
        if missing_populated_derived_ref == f"{column}17":
            fcf = None
        if derived_formula_mismatch_ref == f"{column}17":
            fcf_formula = "=0"
        workbook_cells["Financial History"].append(_cell(f"{column}17", fcf, formula=fcf_formula))

        margin_formula = None if remove_formulas else formulas[("Financial History", f"{column}25")]
        margin = (
            float(operating_values[index]) / float(revenue_values[index])
            if isinstance(operating_values[index], (int, float))
            and not isinstance(operating_values[index], bool)
            and isinstance(revenue_values[index], (int, float))
            and not isinstance(revenue_values[index], bool)
            and revenue_values[index] != 0
            else None
        )
        if stale_margin_cache and column == "B":
            margin = 999.0
        if missing_populated_derived_cache and column == "B":
            margin = None
        if stale_blank_derived_ref == f"{column}25":
            margin = 0.0
        if missing_populated_derived_ref == f"{column}25":
            margin = None
        if derived_formula_mismatch_ref == f"{column}25":
            margin_formula = "=0"
        workbook_cells["Financial History"].append(_cell(f"{column}25", margin, formula=margin_formula))

    decision_formula = None if remove_formulas else formulas[("Decision", "B26")]
    verdict = str(valuation["twoX"]["verdict"])
    workbook_cells["Decision"].append(_cell("B26", verdict, formula=decision_formula))
    for field, ref in DECISION_TEXT_CELLS.items():
        if decision_text_missing == field:
            continue
        value = decision[field]
        if decision_text_mismatch == field:
            value = f"MUTATED {field}"
        workbook_cells["Decision"].append(_cell(ref, value))
    instrument_id = canonical["listedInstrument"]["instrumentId"]
    workbook_cells["Decision"].append(_cell("F11", "MUTATED" if instrument_mismatch else instrument_id))
    entry_policy = decision["entryPolicy"]
    entry_values = {
        "setupBuyRange": decision["actionableBuyRange"],
        "valuationEntryCeiling": decision["valuationEntryCeiling"],
        "technicalBuyRange": decision["technicalBuyRange"],
        "actionableBuyRange": decision["actionableBuyRange"],
        "bindingConstraint": entry_policy["bindingConstraint"],
    }
    for field, contract in ENTRY_SENTINEL_CELLS.items():
        value = entry_values[field]
        if field in {"setupBuyRange", "technicalBuyRange", "actionableBuyRange"}:
            value = (
                NO_ACTIONABLE_ENTRY_TEXT
                if value is None
                else json.dumps(value, separators=(",", ":"))
            )
        if entry_sentinel_mismatch == field:
            value = (
                999.0
                if field == "valuationEntryCeiling"
                else "technical"
                if field == "bindingConstraint"
                else "[1,2]"
            )
        workbook_cells["Decision"].extend(
            [
                _cell(contract["labelCell"], contract["label"]),
                _cell(contract["valueCell"], value),
            ]
        )

    technical = canonical["technicalSetup"]
    technical_values = {
        "asOfDate": technical["asOfDate"],
        "sourceIds": "; ".join(technical["sourceIds"]),
        "currentPrice": technical["currentPrice"],
        "sma20": technical["indicators"]["sma20"],
        "sma50": technical["indicators"]["sma50"],
        "sma200": technical["indicators"]["sma200"],
        "rsi14": technical["indicators"]["rsi14"],
        "atr14": technical["indicators"]["atr14"],
        "nearestSupport": technical["nearestSupport"],
        "nearestResistance": technical["nearestResistance"],
        "buyRange": json.dumps(technical["buyRange"], separators=(",", ":")),
        "posture": technical["posture"],
    }
    for field, (label, ref) in TECHNICAL_SENTINELS.items():
        row = int("".join(filter(str.isdigit, ref)))
        value = technical_values[field]
        if technical_mismatch and field == "sma20":
            value = 999.0
        workbook_cells["Technical Setup"].extend(
            [
                _cell(f"A{row}", label),
                _cell(ref, value),
                _cell(f"C{row}", technical_values["sourceIds"]),
            ]
        )

    earnings_tracker = canonical.get("earningsTracker")
    if not isinstance(earnings_tracker, dict):
        earnings_tracker = {}
    for rows, first_row in (
        (earnings_tracker.get("rows", []), 5),
        (earnings_tracker.get("catalystSetupRows", []), 17),
    ):
        for row_offset, row in enumerate(rows):
            for column_offset, value in enumerate(row):
                if earnings_mismatch and first_row == 5 and row_offset == 0 and column_offset == 2:
                    value = 999.0
                workbook_cells["Earnings Tracker"].append(
                    _cell(f"{chr(ord('A') + column_offset)}{first_row + row_offset}", value)
                )

    for index, header in enumerate(CHECK_HEADER, start=1):
        workbook_cells["Checks"].append(_cell(f"{chr(64 + index)}4", header))
    for contract in CHECK_ROWS:
        row = contract["row"]
        identifier = "CHK-999" if check_id_mismatch and row == 5 else contract["id"]
        expected = verdict if contract["id"] == "CHK-005" else contract["expected"]
        actual = expected
        workbook_cells["Checks"].extend(
            [
                _cell(f"A{row}", identifier),
                _cell(f"B{row}", contract["semanticKey"]),
                _cell(f"C{row}", "OK", formula=None if remove_formulas else formulas[("Checks", f"C{row}")]),
                _cell(f"D{row}", contract["evidence"]),
                _cell(f"E{row}", actual, formula=None if remove_formulas else formulas[("Checks", f"E{row}")]),
                _cell(f"F{row}", expected),
                _cell(f"G{row}", 1e-9),
            ]
        )

    workbook_xml, rels_xml = _workbook_parts(REQUIRED_TABS)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        archive.writestr("xl/styles.xml", _styles_bytes())
        for index, name in enumerate(REQUIRED_TABS, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _sheet_bytes(workbook_cells[name]))


class WorkbookAuditTests(unittest.TestCase):
    def audit(self, **mutations) -> dict:
        with tempfile.TemporaryDirectory() as temporary:
            workbook = Path(temporary) / "stock-research.xlsx"
            canonical = copy.deepcopy(mutations.get("canonical") or canonical_fixture())
            mutations["canonical"] = canonical
            write_workbook(workbook, **mutations)
            return audit_workbook(workbook, canonical)

    @staticmethod
    def failure_codes(report: dict) -> set[str]:
        return {row["code"] for row in report["failures"]}

    def test_research_only_formula_profile_is_guarded_and_distinct(self) -> None:
        full = _required_formula_contract()
        research_only = _required_formula_contract(research_only=True)
        self.assertEqual("=SUM(B17:B21)", full[("Valuation Model", "B25")])
        self.assertIn(
            '$B$12="policy_ineligible"',
            research_only[("Valuation Model", "B25")],
        )
        self.assertIn(
            '"not_issued"', research_only[("Decision", "B26")]
        )
        self.assertIn(("Decision", "B25"), research_only)
        self.assertNotIn(("Valuation Model", "C14"), research_only)
        for row in range(17, 22):
            for column in "FGHI":
                self.assertIn(
                    '$B$12="policy_ineligible"',
                    research_only[("Valuation Model", f"{column}{row}")],
                )
        self.assertEqual(
            [f"RO-{index:03d}" for index in range(1, 7)],
            [row["id"] for row in RESEARCH_ONLY_CHECK_ROWS],
        )
        self.assertEqual(
            [f"CHK-{index:03d}" for index in range(1, 7)],
            [row["id"] for row in CHECK_ROWS],
        )
        self.assertEqual(
            "reported_anchor_reconciliation",
            RESEARCH_ONLY_CHECK_ROWS[-1]["semanticKey"],
        )

    def test_research_only_canonical_requires_forbidden_outputs_to_be_absent(self) -> None:
        canonical = research_only_canonical_fixture()
        contract = _canonical_research_only(canonical)
        self.assertEqual("not_issued", contract["decision"]["investmentDecisionStatus"])
        self.assertEqual(200.0, contract["requiredPrice"])
        for parent, field, value in (
            ("decision", "recommendationClass", None),
            ("valuationModel", "scenarios", None),
            ("valuationModel", "expectedReturn", None),
            ("valuationModel", "twoX", None),
            ("decision", "valuationEntryCeiling", None),
            ("decision", "actionableBuyRange", None),
        ):
            with self.subTest(path=f"{parent}.{field}"):
                mutated = copy.deepcopy(canonical)
                mutated[parent][field] = value
                with self.assertRaises(ValueError):
                    _canonical_research_only(mutated)

    def test_exact_fixture_passes(self) -> None:
        report = self.audit()
        self.assertTrue(report["pass"], report["failures"])
        self.assertEqual(6, len(report["checks"]))
        self.assertGreater(report["formulaCount"], 0)
        self.assertEqual([], report["formulaErrors"])
        self.assertTrue(
            all(
                evidence["formula"].startswith("=")
                for evidence in report["requiredCells"].values()
            ),
            "audit formula evidence must use native-Sheet-ready formula syntax",
        )
        self.assertEqual(
            ["Decision!B8", "Decision!F6", "Decision!F8"],
            [row["cell"] for row in report["decisionTextCells"]],
        )
        self.assertEqual(
            ["Decision!B9", "Decision!F13", "Decision!F14", "Decision!F15", "Decision!F16"],
            [row["cell"] for row in report["entrySentinelCells"]],
        )
        self.assertEqual(6, len(report["freeCashFlowChecks"]))
        self.assertTrue(
            all(row["fcf"] == row["expectedFcf"] for row in report["freeCashFlowChecks"])
        )

    def test_analysis_coverage_cells_are_exact_and_tamper_evident(self) -> None:
        canonical = analysis_coverage_canonical_fixture()
        report = self.audit(canonical=canonical)
        self.assertTrue(report["pass"], report["failures"])
        self.assertEqual(
            expected_analysis_coverage_cells(canonical),
            report["analysisCoverageCells"],
        )
        tampered = self.audit(canonical=canonical, analysis_coverage_mismatch=True)
        self.assertFalse(tampered["pass"])
        self.assertIn(
            "workbook_analysis_coverage_cell_mismatch",
            self.failure_codes(tampered),
        )

    def test_fixed_decision_text_cells_must_match_canonical(self) -> None:
        for field in DECISION_TEXT_CELLS:
            with self.subTest(field=field):
                report = self.audit(decision_text_mismatch=field)
                self.assertFalse(report["pass"])
                self.assertIn("workbook_decision_text_mismatch", self.failure_codes(report))

    def test_fixed_decision_text_cells_are_required(self) -> None:
        for field in DECISION_TEXT_CELLS:
            with self.subTest(field=field):
                report = self.audit(decision_text_missing=field)
                self.assertFalse(report["pass"])
                self.assertIn("workbook_decision_text_missing", self.failure_codes(report))

    def test_fcf_plus_capex_formula_is_rejected(self) -> None:
        report = self.audit(fcf_plus_formula=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_fcf_formula_contract", self.failure_codes(report))

    def test_negative_capex_convention_is_rejected(self) -> None:
        report = self.audit(negative_capex=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_capex_sign_convention", self.failure_codes(report))

    def test_fcf_cache_must_reconcile_to_ocf_less_capex(self) -> None:
        report = self.audit(stale_fcf_cache=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_fcf_cache_stale", self.failure_codes(report))

    def test_fcf_requires_strictly_positive_capex(self) -> None:
        report = self.audit(zero_capex=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_capex_sign_convention", self.failure_codes(report))
        self.assertIn("workbook_financial_value_mismatch", self.failure_codes(report))

    def test_financial_values_cannot_be_blank_or_stale(self) -> None:
        for mutation in ("financial_value_blank", "financial_value_stale"):
            with self.subTest(mutation=mutation):
                report = self.audit(**{mutation: True})
                self.assertFalse(report["pass"])
                self.assertIn("workbook_financial_value_mismatch", self.failure_codes(report))

    def test_financial_sources_and_labels_are_exact(self) -> None:
        source_report = self.audit(financial_source_stale=True)
        self.assertFalse(source_report["pass"])
        self.assertIn("workbook_financial_source_mismatch", self.failure_codes(source_report))
        label_report = self.audit(financial_label_alias=True)
        self.assertFalse(label_report["pass"])
        self.assertIn("workbook_financial_label_mismatch", self.failure_codes(label_report))

    def test_producer_supplied_fcf_metric_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workbook = Path(temporary) / "stock-research.xlsx"
            write_workbook(workbook)
            canonical = canonical_fixture()
            canonical["financialHistory"]["valuesByMetric"]["Free Cash Flow ($mm)"] = [80.0] * 6
            canonical["financialHistory"]["sourceIds"]["Free Cash Flow ($mm)"] = ["SRC-FIN-1"]
            report = audit_workbook(workbook, canonical)
        self.assertFalse(report["pass"])
        self.assertIn("canonical_contract_invalid", self.failure_codes(report))

    def test_technical_sentinel_is_exact(self) -> None:
        report = self.audit(technical_mismatch=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_technical_sentinel_mismatch", self.failure_codes(report))

    def test_earnings_populated_row_is_exact(self) -> None:
        report = self.audit(earnings_mismatch=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_earnings_row_mismatch", self.failure_codes(report))

    def test_earnings_row_must_have_exactly_twelve_columns(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workbook = Path(temporary) / "stock-research.xlsx"
            write_workbook(workbook)
            canonical = canonical_fixture()
            canonical["earningsTracker"]["rows"][0].pop()
            report = audit_workbook(workbook, canonical)
        self.assertFalse(report["pass"])
        self.assertIn("canonical_contract_invalid", self.failure_codes(report))

    def test_active_scenario_requires_diluted_shares(self) -> None:
        report = self.audit(missing_scenario_shares=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_cache_missing", self.failure_codes(report))

    def test_listed_instrument_sentinel_is_exact(self) -> None:
        report = self.audit(instrument_mismatch=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_instrument_sentinel_mismatch", self.failure_codes(report))

    def test_entry_policy_sentinels_are_exact(self) -> None:
        for field in ENTRY_SENTINEL_CELLS:
            with self.subTest(field=field):
                report = self.audit(entry_sentinel_mismatch=field)
                self.assertFalse(report["pass"])
                self.assertIn("workbook_entry_sentinel_mismatch", self.failure_codes(report))

    def test_no_overlap_is_explicit_in_both_action_cells(self) -> None:
        canonical = canonical_fixture()
        decision = canonical["decision"]
        decision["valuationEntryCeiling"] = 90.0
        decision["actionableBuyRange"] = None
        decision["buyRange"] = None
        decision["entryPolicy"].update(
            {
                "valuationEntryCeiling": 90.0,
                "actionableBuyRange": None,
                "bindingConstraint": "no_overlap",
            }
        )
        report = self.audit(canonical=canonical)
        self.assertTrue(report["pass"], report["failures"])
        by_field = {row["field"]: row for row in report["entrySentinelCells"]}
        self.assertEqual(NO_ACTIONABLE_ENTRY_TEXT, by_field["setupBuyRange"]["value"])
        self.assertEqual(NO_ACTIONABLE_ENTRY_TEXT, by_field["actionableBuyRange"]["value"])

    def test_summary_financial_context_formula_uses_na_for_blank_metrics(self) -> None:
        self.assertIn('"N/A FCF margin"', SUMMARY_FINANCIAL_CONTEXT_FORMULA)
        self.assertIn('"N/A net leverage"', SUMMARY_FINANCIAL_CONTEXT_FORMULA)
        report = self.audit(summary_legacy_formula=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_formula_contract", self.failure_codes(report))

    def test_summary_model_outputs_distinguish_unavailable_from_true_zero(self) -> None:
        sparse_report = self.audit(canonical=sparse_financial_fixture())
        self.assertTrue(sparse_report["pass"], sparse_report["failures"])
        self.assertEqual("N/A", sparse_report["requiredCells"]["Summary!B36"]["cachedValue"])
        self.assertEqual("N/A", sparse_report["requiredCells"]["Summary!B37"]["cachedValue"])

        zero_canonical = canonical_fixture()
        financial = zero_canonical["financialHistory"]["valuesByMetric"]
        financial["Operating Cash Flow ($mm)"][5] = financial["Capex ($mm)"][5]
        financial["Total Debt ($mm)"][5] = financial["Cash & Equivalents ($mm)"][5]
        zero_report = self.audit(canonical=zero_canonical)
        self.assertTrue(zero_report["pass"], zero_report["failures"])
        self.assertEqual(0.0, zero_report["requiredCells"]["Summary!B36"]["cachedValue"])
        self.assertEqual(0.0, zero_report["requiredCells"]["Summary!B37"]["cachedValue"])

        for ref in SUMMARY_MODEL_OUTPUT_FORMULAS:
            with self.subTest(ref=ref):
                report = self.audit(summary_model_formula_mismatch_ref=ref)
                self.assertFalse(report["pass"])
                self.assertIn("workbook_formula_contract", self.failure_codes(report))

    def test_sparse_optional_financials_allow_only_expected_blank_formula_caches(self) -> None:
        report = self.audit(canonical=sparse_financial_fixture())
        self.assertTrue(report["pass"], report["failures"])
        for ref in (
            "Financial History!C7",
            "Financial History!B9",
            "Financial History!B11",
            "Financial History!B13",
            "Financial History!B17",
            "Financial History!B18",
            "Financial History!B21",
            "Financial History!B22",
            "Financial History!B25",
        ):
            self.assertEqual("", report["requiredCells"][ref]["cachedValue"])

    def test_all_guarded_derived_financial_formulas_are_exact(self) -> None:
        for ref in GUARDED_DERIVED_REFS:
            with self.subTest(ref=ref):
                report = self.audit(derived_formula_mismatch_ref=ref)
                self.assertFalse(report["pass"])
                self.assertIn(
                    "workbook_derived_financial_formula_contract",
                    self.failure_codes(report),
                )

    def test_all_guarded_sparse_derived_caches_reject_false_zero(self) -> None:
        for ref in GUARDED_DERIVED_REFS:
            with self.subTest(ref=ref):
                report = self.audit(
                    canonical=sparse_financial_fixture(),
                    stale_blank_derived_ref=ref,
                )
                self.assertFalse(report["pass"])
                self.assertIn(
                    "workbook_derived_financial_cache_stale",
                    self.failure_codes(report),
                )

    def test_all_populated_guarded_derived_cells_require_caches(self) -> None:
        for ref in GUARDED_DERIVED_REFS:
            with self.subTest(ref=ref):
                report = self.audit(missing_populated_derived_ref=ref)
                self.assertFalse(report["pass"])
                self.assertIn("workbook_cache_missing", self.failure_codes(report))

    def test_sparse_blank_derived_cells_reject_stale_numeric_caches(self) -> None:
        fcf_report = self.audit(canonical=sparse_financial_fixture(), stale_fcf_cache=True)
        self.assertFalse(fcf_report["pass"])
        self.assertIn("workbook_fcf_partial_inputs", self.failure_codes(fcf_report))
        margin_report = self.audit(canonical=sparse_financial_fixture(), stale_margin_cache=True)
        self.assertFalse(margin_report["pass"])
        self.assertIn("workbook_operating_margin_cache_stale", self.failure_codes(margin_report))

    def test_populated_derived_cells_require_formula_caches(self) -> None:
        report = self.audit(missing_populated_derived_cache=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_cache_missing", self.failure_codes(report))
        self.assertIn("workbook_fcf_cache_missing", self.failure_codes(report))

    def test_zero_formulas_is_rejected(self) -> None:
        report = self.audit(remove_formulas=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_zero_formulas", self.failure_codes(report))
        self.assertIn("workbook_formula_missing", self.failure_codes(report))

    def test_stale_formula_cache_is_rejected(self) -> None:
        report = self.audit(stale_cache=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_cache_stale", self.failure_codes(report))

    def test_price_percent_format_is_rejected(self) -> None:
        report = self.audit(percent_price=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_price_percent_format", self.failure_codes(report))

    def test_checks_semantics_mismatch_is_rejected(self) -> None:
        report = self.audit(check_id_mismatch=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_checks_mismatch", self.failure_codes(report))

    def test_formula_error_cache_is_rejected(self) -> None:
        report = self.audit(formula_error=True)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_formula_error", self.failure_codes(report))

    def test_optional_blank_formula_without_cache_is_allowed(self) -> None:
        report = self.audit(optional_formula_without_cache=True)
        self.assertTrue(report["pass"], report["failures"])

    def test_v8r1_conditional_loss_cache_defect_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            workbook = Path(temporary) / "stock-research.xlsx"
            write_workbook(
                workbook,
                conditional_loss_cache=1.0897331986213739,
            )
            canonical = canonical_fixture()
            canonical["valuationModel"]["conditionalExpectedLoss"] = 0.27243329965534346
            report = audit_workbook(workbook, canonical)
        self.assertFalse(report["pass"])
        self.assertIn("workbook_cache_stale", self.failure_codes(report))
        self.assertTrue(
            any(row["path"] == "Valuation Model!B30" for row in report["failures"])
        )


if __name__ == "__main__":
    unittest.main()

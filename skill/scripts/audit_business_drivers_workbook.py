#!/usr/bin/env python3
"""Directly audit the exported executable Business Drivers XLSX package."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import math
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from audit_stock_research_workbook import XlsxReader
from business_drivers import derive_economic_model_sha256
from workbook_model import REFERENCE_RE, validate_and_evaluate


SCHEMA_VERSION = "business-drivers-workbook-audit-v2"
PROVIDER_CONTRACT_SCHEMA_VERSION = "business-drivers-provider-readback-contract-v1"
REQUIRED_TABS = [
    "Cover", "Modules", "Driver Inputs", "KPI Schedule", "Forecast Model",
    "Operating Scenarios", "Monitoring", "Sources & Audit", "Checks",
]
FORMULA_ERROR_RE = re.compile(r"#(?:REF!|DIV/0!|VALUE!|NAME\?|N/A|NUM!|NULL!)", re.I)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def provider_cell(
    sheet: str,
    address: str,
    semantic_key: str,
    expected_value: Any,
    *,
    expected_formula: str | None = None,
) -> dict[str, Any]:
    """Return one low-freedom Google readback requirement.

    ``formulaPolicy`` is always explicit so an editable literal cannot be
    replaced by a formula that happens to have the same cached value.
    """

    return {
        "sheet": sheet,
        "address": address,
        "semanticKey": semantic_key,
        "formulaPolicy": "exact" if expected_formula is not None else "absent",
        "expectedFormula": expected_formula,
        "expectedValue": expected_value,
    }


def normalize_formula(value: str | None) -> str:
    return re.sub(r"\s+", "", (value or "").lstrip("=")).upper()


def expected_excel_formula(formula: str, rows: dict[str, int]) -> str:
    return REFERENCE_RE.sub(lambda match: f"E{rows[match.group(1)]}", formula)


def scenario_completeness_formula(bindings: list[Any]) -> str:
    if not bindings:
        raise ValueError("scenarioOutputBindings must be nonempty")
    scenario_range = "'Operating Scenarios'!$A$5:$A$1000"
    metric_range = "'Operating Scenarios'!$C$5:$C$1000"
    period_range = "'Operating Scenarios'!$D$5:$D$1000"
    helper_end_row = 12 + len(bindings)
    clauses = [
        f"COUNTA({scenario_range})={len(bindings)}",
        f"COUNTA({metric_range})={len(bindings)}",
        f"COUNTA({period_range})={len(bindings)}",
        f'COUNTIF($D$13:$D${helper_end_row},"OK")={len(bindings)}',
    ]
    return f'=IF(AND({",".join(clauses)}),"OK","FAIL")'


def scenario_coordinate_check_formula(row: int) -> str:
    return (
        "=IF(COUNTIFS('Operating Scenarios'!$A$5:$A$1000,"
        f"A{row},'Operating Scenarios'!$C$5:$C$1000,B{row},"
        f"'Operating Scenarios'!$D$5:$D$1000,C{row})=1,\"OK\",\"FAIL\")"
    )


def expected_check_formulas(bindings: list[Any]) -> dict[str, str]:
    return {
        "C5": '=IF(\'Cover\'!B7="business-drivers-v2","OK","FAIL")',
        "C6": '=IF(LEN(\'Cover\'!B8)=64,"OK","FAIL")',
        "C7": '=IF(LEN(\'Sources & Audit\'!K6)=0,"OK","FAIL")',
        "C8": scenario_completeness_formula(bindings),
        "C9": '=IF(\'Cover\'!B16="NOT_CREATED_BY_LOCAL_BUILDER","OK","FAIL")',
    }


def close_enough(left: Any, right: Any, tolerance: float = 1e-12) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return False
    if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
        return False
    if not math.isfinite(float(left)) or not math.isfinite(float(right)):
        return False
    return abs(float(left) - float(right)) <= tolerance * max(1.0, abs(float(left)), abs(float(right)))


def audit(
    workbook: Path,
    model: dict[str, Any],
    *,
    ticker: str,
    run_id: str,
) -> dict[str, Any]:
    failures: list[dict[str, str]] = []
    provider_cells: list[dict[str, Any]] = []

    def add(code: str, condition: bool, detail: str, location: str) -> None:
        if not condition:
            failures.append({"code": code, "detail": detail, "location": location})

    model_errors, values = validate_and_evaluate(model.get("workbookModel"), model)
    economic_hash = derive_economic_model_sha256(model)
    if model.get("modelSha256") != economic_hash or (model.get("economicModelSha256") or model.get("modelSha256")) != economic_hash:
        model_errors.append("economic model hash does not recalculate")
    for error in model_errors:
        failures.append({"code": "canonical_workbook_model_invalid", "detail": error, "location": "model.workbookModel"})
    graph = model.get("workbookModel") if isinstance(model.get("workbookModel"), dict) else {}
    nodes = graph.get("nodes") if isinstance(graph.get("nodes"), list) else []
    rows = {node.get("nodeId"): index + 5 for index, node in enumerate(nodes) if isinstance(node, dict)}
    reader: XlsxReader | None = None
    formula_count = 0
    workbook_sha256 = sha256_file(workbook) if workbook.is_file() else None
    try:
        reader = XlsxReader(workbook)
        add("tab_order", list(reader.sheet_paths) == REQUIRED_TABS, "exported workbook tab order differs", "workbook")
        for cell_ref, semantic_key, expected in (
            ("B5", "cover_ticker", ticker),
            ("B6", "cover_run_id", run_id),
            ("B7", "cover_model_version", "business-drivers-v2"),
            ("B8", "cover_economic_model_sha256", economic_hash),
            ("B16", "cover_external_delivery_boundary", "NOT_CREATED_BY_LOCAL_BUILDER"),
        ):
            cell = reader.cell("Cover", cell_ref)
            add(
                "cover_binding",
                cell is not None and cell.formula is None and cell.value == expected,
                f"Cover {cell_ref} differs from its literal binding",
                f"Cover!{cell_ref}",
            )
            provider_cells.append(provider_cell("Cover", cell_ref, semantic_key, expected))

        for node in nodes:
            if not isinstance(node, dict) or node.get("nodeId") not in rows:
                continue
            row = rows[node["nodeId"]]
            value_cell = reader.cell("Forecast Model", f"E{row}")
            kind_cell = reader.cell("Forecast Model", f"F{row}")
            add("node_kind", kind_cell is not None and kind_cell.value == node.get("kind"), "exported node kind differs", f"Forecast Model!F{row}")
            if node.get("kind") == "input":
                add("input_literal", value_cell is not None and value_cell.formula is None, "input node must remain an editable literal", f"Forecast Model!E{row}")
                add("input_value", value_cell is not None and float(value_cell.value) == float(node.get("value")), "input node value differs", f"Forecast Model!E{row}")
                provider_cells.append(
                    provider_cell(
                        "Forecast Model",
                        f"E{row}",
                        f"workbook_node:{node['nodeId']}",
                        node.get("value"),
                    )
                )
            elif node.get("kind") == "formula":
                formula_count += 1
                expected_formula = expected_excel_formula(str(node.get("formula")), rows)
                add("formula_present", value_cell is not None and bool(value_cell.formula), "formula node is not a real XLSX formula", f"Forecast Model!E{row}")
                add("formula_exact", value_cell is not None and normalize_formula(value_cell.formula) == normalize_formula(expected_formula), "formula node differs from canonical DAG compilation", f"Forecast Model!E{row}")
                add("formula_value", node.get("nodeId") in values, "formula node failed deterministic evaluation", f"workbookModel.nodes[{node.get('nodeId')}]")
                add("formula_cache", value_cell is not None and close_enough(value_cell.value, values.get(node.get("nodeId"))), "formula cache differs from authoritative DAG evaluation", f"Forecast Model!E{row}")
                provider_cells.append(
                    provider_cell(
                        "Forecast Model",
                        f"E{row}",
                        f"workbook_node:{node['nodeId']}",
                        values.get(node.get("nodeId")),
                        expected_formula=f"={expected_formula}",
                    )
                )

        scenario_bindings = graph.get("scenarioOutputBindings") if isinstance(graph.get("scenarioOutputBindings"), list) else []
        expected_scenario_coordinates: list[tuple[Any, Any, Any]] = []
        for index, binding in enumerate(scenario_bindings):
            row = index + 5
            node_row = rows.get(binding.get("nodeId")) if isinstance(binding, dict) else None
            cell = reader.cell("Operating Scenarios", f"E{row}")
            expected = f"'Forecast Model'!E{node_row}" if node_row else ""
            add("scenario_formula", cell is not None and normalize_formula(cell.formula) == normalize_formula(expected), "scenario output is not formula-linked to its canonical DAG node", f"Operating Scenarios!E{row}")
            add("scenario_cache", cell is not None and close_enough(cell.value, values.get(binding.get("nodeId")) if isinstance(binding, dict) else None), "scenario formula cache differs from authoritative DAG evaluation", f"Operating Scenarios!E{row}")
            if isinstance(binding, dict):
                coordinate = (
                    binding.get("scenarioId"),
                    binding.get("metricId"),
                    binding.get("period"),
                )
                expected_scenario_coordinates.append(coordinate)
                for column, field, value in (
                    ("A", "scenario_id", coordinate[0]),
                    ("C", "metric_id", coordinate[1]),
                    ("D", "period", coordinate[2]),
                ):
                    coordinate_cell = reader.cell("Operating Scenarios", f"{column}{row}")
                    add(
                        "scenario_coordinate",
                        coordinate_cell is not None
                        and coordinate_cell.formula is None
                        and coordinate_cell.value == value,
                        "scenario output coordinate differs from the canonical binding order",
                        f"Operating Scenarios!{column}{row}",
                    )
                    provider_cells.append(
                        provider_cell(
                            "Operating Scenarios",
                            f"{column}{row}",
                            "scenario_coordinate:"
                            f"{coordinate[0]}:{coordinate[1]}:{coordinate[2]}:{field}",
                            value,
                        )
                    )
                provider_cells.append(
                    provider_cell(
                        "Operating Scenarios",
                        f"E{row}",
                        "scenario_output:"
                        f"{binding.get('scenarioId')}:{binding.get('metricId')}:{binding.get('period')}",
                        values.get(binding.get("nodeId")),
                        expected_formula=f"={expected}",
                    )
                )

                helper_row = index + 13
                for column, field, value in (
                    ("A", "scenario_id", coordinate[0]),
                    ("B", "metric_id", coordinate[1]),
                    ("C", "period", coordinate[2]),
                ):
                    helper_cell = reader.cell("Checks", f"{column}{helper_row}")
                    add(
                        "scenario_expected_coordinate",
                        helper_cell is not None
                        and helper_cell.formula is None
                        and helper_cell.value == value,
                        "scenario-check helper coordinate differs from the canonical binding",
                        f"Checks!{column}{helper_row}",
                    )
                    provider_cells.append(
                        provider_cell(
                            "Checks",
                            f"{column}{helper_row}",
                            "scenario_expected_coordinate:"
                            f"{coordinate[0]}:{coordinate[1]}:{coordinate[2]}:{field}",
                            value,
                        )
                    )
                helper_formula = scenario_coordinate_check_formula(helper_row)
                helper_status = reader.cell("Checks", f"D{helper_row}")
                add(
                    "scenario_expected_coordinate_check",
                    helper_status is not None
                    and normalize_formula(helper_status.formula) == normalize_formula(helper_formula)
                    and helper_status.value == "OK",
                    "scenario-check helper is not the required formula-backed OK",
                    f"Checks!D{helper_row}",
                )
                provider_cells.append(
                    provider_cell(
                        "Checks",
                        f"D{helper_row}",
                        "scenario_expected_coordinate_check:"
                        f"{coordinate[0]}:{coordinate[1]}:{coordinate[2]}",
                        "OK",
                        expected_formula=helper_formula,
                    )
                )

        actual_scenario_coordinates: list[tuple[Any, Any, Any]] = []
        for row in range(5, 1001):
            coordinate = tuple(
                reader.cell("Operating Scenarios", f"{column}{row}").value
                if reader.cell("Operating Scenarios", f"{column}{row}") is not None
                else None
                for column in ("A", "C", "D")
            )
            if any(value not in {None, ""} for value in coordinate):
                add(
                    "scenario_coordinate_completeness",
                    all(value not in {None, ""} for value in coordinate),
                    "scenario output row has an incomplete coordinate",
                    f"Operating Scenarios!A{row}:D{row}",
                )
                actual_scenario_coordinates.append(coordinate)
        add(
            "scenario_coordinate_set",
            Counter(actual_scenario_coordinates) == Counter(expected_scenario_coordinates),
            "scenario output coordinates differ from the exact canonical set",
            "Operating Scenarios!A5:D1000",
        )

        for address, expected_formula in expected_check_formulas(scenario_bindings).items():
            check_cell = reader.cell("Checks", address)
            add(
                "visible_check",
                check_cell is not None
                and normalize_formula(check_cell.formula) == normalize_formula(expected_formula)
                and check_cell.value == "OK",
                "visible workbook check is not the required formula-backed OK",
                f"Checks!{address}",
            )
            provider_cells.append(
                provider_cell(
                    "Checks",
                    address,
                    f"visible_check:DRV-{int(address[1:]) - 4:03d}",
                    "OK",
                    expected_formula=expected_formula,
                )
            )

        for sheet_name, cells in reader.sheets.items():
            for ref, cell in cells.items():
                if cell.formula:
                    add("formula_error", not FORMULA_ERROR_RE.search(cell.formula), "formula error token found", f"{sheet_name}!{ref}")
                if isinstance(cell.value, str):
                    add("value_error", not FORMULA_ERROR_RE.search(cell.value), "formula error value found", f"{sheet_name}!{ref}")
        formula_count = sum(1 for cells in reader.sheets.values() for cell in cells.values() if cell.formula)
        add("formula_count", formula_count > 0, "exported workbook contains no formulas", "workbook")
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
        failures.append({"code": "xlsx_invalid", "detail": str(exc), "location": "workbook"})
    finally:
        if reader is not None:
            reader.close()
    provider_contract: dict[str, Any] | None = None
    provider_contract_sha256: str | None = None
    if not failures and workbook_sha256 is not None:
        checked_coordinates = [f"{item['sheet']}!{item['address']}" for item in provider_cells]
        add(
            "provider_contract_duplicate_cell",
            len(checked_coordinates) == len(set(checked_coordinates)),
            "provider readback contract contains duplicate cells",
            "providerReadbackContract.cells",
        )
        if not failures:
            provider_contract = {
                "schemaVersion": PROVIDER_CONTRACT_SCHEMA_VERSION,
                "artifactKind": "driver_sheet",
                "ticker": ticker,
                "runId": run_id,
                "driverWorkbookSha256": workbook_sha256,
                "sourceWorkbookSha256": workbook_sha256,
                "modelSha256": economic_hash,
                "tabs": REQUIRED_TABS,
                "cells": provider_cells,
            }
            provider_contract_sha256 = canonical_sha256(provider_contract)
    return {
        "schemaVersion": SCHEMA_VERSION,
        "ticker": ticker,
        "runId": run_id,
        "workbookFileName": workbook.name,
        "workbookSha256": workbook_sha256,
        "sourceWorkbookSha256": workbook_sha256,
        "sourceWorkbookSha256Meaning": "exported_9_tab_driver_xlsx_byte_sha256",
        "modelVersion": model.get("modelVersion"),
        "modelSha256": model.get("modelSha256"),
        "economicModelSha256": economic_hash,
        "tabs": REQUIRED_TABS,
        "formulaCount": formula_count,
        "pass": not failures,
        "localOnly": True,
        "nativeGoogleSheetCreated": False,
        "providerReadbackVerified": False,
        "providerReadbackContract": provider_contract,
        "providerReadbackContractSha256": provider_contract_sha256,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("--ticker", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        model = json.loads(args.model.read_text(encoding="utf-8"))
        if not isinstance(model, dict):
            raise ValueError("model must be a JSON object")
        report = audit(args.workbook, model, ticker=args.ticker.upper(), run_id=args.run_id)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        report = {"schemaVersion": SCHEMA_VERSION, "pass": False, "failures": [{"code": "audit_runtime_error", "detail": str(exc), "location": "workbook"}]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.name + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(json.dumps({"ok": report.get("pass"), "output": str(args.output), "failureCount": len(report.get("failures", []))}))
    return 0 if report.get("pass") else 1


if __name__ == "__main__":
    raise SystemExit(main())

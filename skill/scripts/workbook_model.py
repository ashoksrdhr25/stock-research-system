#!/usr/bin/env python3
"""Validate and deterministically evaluate Business Drivers workbook-model V1."""

from __future__ import annotations

import argparse
import ast
import math
import re
from collections import defaultdict
from typing import Any


SCHEMA_VERSION = "business-drivers-workbook-model-v1"
MODEL_KEYS = {"schemaVersion", "nodes", "outputBindings", "scenarioOutputBindings"}
COMMON_NODE_KEYS = {"nodeId", "label", "period", "unit", "kind", "evidenceClass", "sourceIds"}
INPUT_NODE_KEYS = COMMON_NODE_KEYS | {"value"}
FORMULA_NODE_KEYS = COMMON_NODE_KEYS | {"formula"}
OUTPUT_BINDING_KEYS = {"metricId", "period", "nodeId"}
SCENARIO_BINDING_KEYS = {"scenarioId", "metricId", "period", "nodeId"}
EVIDENCE_CLASSES = {"reported", "derived", "assumption", "backsolve", "allocation", "proxy", "scenario"}
NODE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,95}$")
REFERENCE_RE = re.compile(r"@\{([A-Za-z][A-Za-z0-9_.:-]{0,95})\}")
FORMULA_RE = re.compile(r"^(?:[0-9eE.+*/()\-\s]|@\{[A-Za-z][A-Za-z0-9_.:-]{0,95}\})+$")


class WorkbookModelError(ValueError):
    pass


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _close(left: Any, right: Any, tolerance: float = 1e-12) -> bool:
    return _number(left) and _number(right) and abs(float(left) - float(right)) <= tolerance * max(1.0, abs(float(left)), abs(float(right)))


def _eval_numeric(expression: str) -> float:
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise WorkbookModelError(f"invalid arithmetic formula: {expression!r}") from exc

    def visit(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and _number(node.value):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add): return left + right
            if isinstance(node.op, ast.Sub): return left - right
            if isinstance(node.op, ast.Mult): return left * right
            if right == 0: raise WorkbookModelError("formula divides by zero")
            return left / right
        raise WorkbookModelError("formula contains an unsupported expression")

    value = visit(tree)
    if not math.isfinite(value):
        raise WorkbookModelError("formula result must be finite")
    return value


def validate_and_evaluate(workbook_model: Any, business_drivers: dict[str, Any]) -> tuple[list[str], dict[str, float]]:
    errors: list[str] = []
    if not isinstance(workbook_model, dict):
        return ["businessDrivers.workbookModel must be an object"], {}
    if set(workbook_model) != MODEL_KEYS:
        errors.append(f"workbookModel must contain exactly {sorted(MODEL_KEYS)}")
    if workbook_model.get("schemaVersion") != SCHEMA_VERSION:
        errors.append(f"workbookModel.schemaVersion must be {SCHEMA_VERSION}")
    nodes = workbook_model.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        return [*errors, "workbookModel.nodes must be a nonempty array"], {}
    node_map: dict[str, dict[str, Any]] = {}
    formula_refs: dict[str, list[str]] = {}
    input_count = formula_count = 0
    for index, node in enumerate(nodes):
        path = f"workbookModel.nodes[{index}]"
        if not isinstance(node, dict):
            errors.append(f"{path} must be an object")
            continue
        kind = node.get("kind")
        expected_keys = INPUT_NODE_KEYS if kind == "input" else FORMULA_NODE_KEYS if kind == "formula" else COMMON_NODE_KEYS
        if set(node) != expected_keys:
            errors.append(f"{path} must contain exactly {sorted(expected_keys)}")
        node_id = node.get("nodeId")
        if not _nonblank(node_id) or not NODE_ID_RE.fullmatch(node_id):
            errors.append(f"{path}.nodeId is invalid")
            continue
        if node_id in node_map:
            errors.append(f"workbookModel nodeId {node_id!r} is duplicated")
        node_map[node_id] = node
        for key in ("label", "period", "unit"):
            if not _nonblank(node.get(key)):
                errors.append(f"{path}.{key} must be nonblank")
        if node.get("evidenceClass") not in EVIDENCE_CLASSES:
            errors.append(f"{path}.evidenceClass is invalid")
        source_ids = node.get("sourceIds")
        if not isinstance(source_ids, list) or any(not _nonblank(item) for item in source_ids) or len(source_ids) != len(set(source_ids)):
            errors.append(f"{path}.sourceIds must be a unique string array")
        if kind == "input":
            input_count += 1
            if not _number(node.get("value")):
                errors.append(f"{path}.value must be finite")
        elif kind == "formula":
            formula_count += 1
            formula = node.get("formula")
            if not _nonblank(formula) or not FORMULA_RE.fullmatch(formula):
                errors.append(f"{path}.formula contains unsupported syntax")
            else:
                refs = REFERENCE_RE.findall(formula)
                if not refs:
                    errors.append(f"{path}.formula must reference at least one node")
                if len(refs) != len(set(refs)):
                    errors.append(f"{path}.formula must not repeat node references")
                formula_refs[node_id] = refs
        else:
            errors.append(f"{path}.kind must be input or formula")
    if input_count < 1 or formula_count < 1:
        errors.append("workbookModel requires at least one input and one formula node")
    for node_id, refs in formula_refs.items():
        unresolved = sorted(set(refs) - set(node_map))
        if unresolved:
            errors.append(f"workbookModel node {node_id!r} has unresolved refs {unresolved}")

    visiting: set[str] = set()
    values: dict[str, float] = {}

    def evaluate(node_id: str) -> float:
        if node_id in values: return values[node_id]
        if node_id in visiting: raise WorkbookModelError(f"workbookModel contains a cycle at {node_id!r}")
        node = node_map[node_id]
        if node.get("kind") == "input":
            values[node_id] = float(node["value"])
            return values[node_id]
        visiting.add(node_id)
        formula = str(node.get("formula", ""))
        expression = REFERENCE_RE.sub(lambda match: repr(evaluate(match.group(1))), formula)
        result = _eval_numeric(expression)
        visiting.remove(node_id)
        values[node_id] = result
        return result

    if not errors:
        try:
            for node_id in sorted(node_map): evaluate(node_id)
        except (KeyError, WorkbookModelError) as exc:
            errors.append(str(exc))

    series = {item.get("metricId"): item for item in business_drivers.get("forecastSeries", []) if isinstance(item, dict)}
    periods = business_drivers.get("forecastPeriods", [])
    expected_outputs = {(metric_id, period) for metric_id in series for period in periods}
    output_bindings = workbook_model.get("outputBindings")
    seen_outputs: dict[tuple[str, str], dict[str, Any]] = {}
    if not isinstance(output_bindings, list):
        errors.append("workbookModel.outputBindings must be an array")
        output_bindings = []
    for index, binding in enumerate(output_bindings):
        path = f"workbookModel.outputBindings[{index}]"
        if not isinstance(binding, dict) or set(binding) != OUTPUT_BINDING_KEYS:
            errors.append(f"{path} must contain exactly {sorted(OUTPUT_BINDING_KEYS)}")
            continue
        coordinate = (binding.get("metricId"), binding.get("period"))
        if coordinate in seen_outputs: errors.append(f"{path} duplicates output coordinate {coordinate}")
        seen_outputs[coordinate] = binding
        node = node_map.get(binding.get("nodeId"))
        series_row = series.get(binding.get("metricId"))
        if not node or node.get("kind") != "formula": errors.append(f"{path}.nodeId must resolve to a formula node")
        if not series_row or binding.get("period") not in periods: errors.append(f"{path} references an unknown forecast coordinate")
        elif node:
            period_index = periods.index(binding["period"])
            if node.get("period") != binding["period"] or node.get("unit") != series_row.get("unit"):
                errors.append(f"{path} node period/unit differs from forecastSeries")
            if binding.get("nodeId") in values and not _close(values[binding["nodeId"]], series_row.get("values", [])[period_index]):
                errors.append(f"{path} evaluated value differs from forecastSeries")
    if set(seen_outputs) != expected_outputs:
        errors.append(f"workbookModel.outputBindings coverage differs; missing={sorted(expected_outputs - set(seen_outputs))}, extra={sorted(set(seen_outputs) - expected_outputs)}")

    expected_scenarios: dict[tuple[str, str, str], Any] = {}
    for scenario in business_drivers.get("scenarios", []):
        if not isinstance(scenario, dict): continue
        for output in scenario.get("outputs", []):
            if isinstance(output, dict): expected_scenarios[(scenario.get("id"), output.get("metricId"), output.get("period"))] = output.get("value")
    scenario_bindings = workbook_model.get("scenarioOutputBindings")
    seen_scenarios: dict[tuple[str, str, str], dict[str, Any]] = {}
    if not isinstance(scenario_bindings, list):
        errors.append("workbookModel.scenarioOutputBindings must be an array")
        scenario_bindings = []
    for index, binding in enumerate(scenario_bindings):
        path = f"workbookModel.scenarioOutputBindings[{index}]"
        if not isinstance(binding, dict) or set(binding) != SCENARIO_BINDING_KEYS:
            errors.append(f"{path} must contain exactly {sorted(SCENARIO_BINDING_KEYS)}")
            continue
        coordinate = (binding.get("scenarioId"), binding.get("metricId"), binding.get("period"))
        if coordinate in seen_scenarios: errors.append(f"{path} duplicates scenario coordinate {coordinate}")
        seen_scenarios[coordinate] = binding
        node = node_map.get(binding.get("nodeId"))
        series_row = series.get(binding.get("metricId"))
        if coordinate not in expected_scenarios: errors.append(f"{path} references an unknown scenario coordinate")
        if not node or node.get("kind") != "formula": errors.append(f"{path}.nodeId must resolve to a formula node")
        elif series_row:
            if node.get("period") != binding.get("period") or node.get("unit") != series_row.get("unit"):
                errors.append(f"{path} node period/unit differs from scenario output")
            if binding.get("nodeId") in values and not _close(values[binding["nodeId"]], expected_scenarios.get(coordinate)):
                errors.append(f"{path} evaluated value differs from scenario output")
    if set(seen_scenarios) != set(expected_scenarios):
        errors.append(f"workbookModel.scenarioOutputBindings coverage differs; missing={sorted(set(expected_scenarios) - set(seen_scenarios))}, extra={sorted(set(seen_scenarios) - set(expected_scenarios))}")
    return errors, values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=argparse.FileType("r", encoding="utf-8"))
    args = parser.parse_args()
    import json
    business_drivers = json.load(args.model)
    errors, values = validate_and_evaluate(business_drivers.get("workbookModel"), business_drivers)
    print(json.dumps({"ok": not errors, "errors": errors, "values": values}, indent=2, sort_keys=True))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

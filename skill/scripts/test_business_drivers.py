#!/usr/bin/env python3
"""Regression tests for the canonical Business Drivers V2 contract."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from business_drivers import (  # noqa: E402
    derive_business_drivers_sha256,
    derive_delivery_binding_sha256,
    normalize_business_drivers,
    validate_business_drivers,
)


class BusinessDriversTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sources = [
            {"id": "S1", "publishedAt": "2026-07-01", "primary": True},
            {"id": "S0", "publishedAt": "2024-01-15", "primary": False},
            {"id": "S2", "publishedAt": "2025-01-15", "primary": True},
        ]
        self.claims = [{"claimId": "C1"}]
        self.bridges = [{"bridgeId": "B1", "status": "applied", "destination": "memo"}]
        self.valuation = {
            "scenarios": [{"id": "base", "revenue": 600.0, "operatingMargin": 0.22}]
        }

    def model(self) -> dict:
        disposition = lambda module_id, lens, label, status, rationale: {
            "moduleId": module_id,
            "lens": lens,
            "label": label,
            "status": status,
            "rationale": rationale,
            "driverIds": [],
            "kpiIds": [],
            "sourceIds": ["S1"],
        }
        return {
            "modelVersion": "business-drivers-v2",
            "modelAsOfDate": "2026-07-10",
            "decisionAsOfDate": "2026-07-10",
            "modelStatus": "Research-grade / source-labeled",
            "dataQuality": "partial",
            "headline": "Royalty-bearing unit volume and price determine the operating path.",
            "summary": "The model connects units and royalty rates to period-specific revenue.",
            "evidenceBoundary": "History is reported; future units and pricing are assumptions.",
            "googleSheetUrl": "https://docs.google.com/spreadsheets/d/driver-model-v2/edit",
            "archetype": {
                "primary": "semiconductor",
                "secondary": ["transactional"],
                "rationale": "Licensing revenue is driven by royalty-bearing semiconductor units.",
            },
            "forecastPeriods": ["Q4-2026E", "FY2028E"],
            "decisionIntegration": {
                "status": "supplemental_not_incorporated",
                "explanation": "The model sharpens monitoring but remains outside valuation.",
                "nextAction": "Bind exact revenue and profitability during the next rerun.",
                "informs": ["thesis", "monitoring"],
                "doesNotChange": ["valuation", "recommendation", "technical_setup"],
                "inputBindings": [],
            },
            "modules": [
                {
                    "moduleId": "MOD-DEMAND",
                    "lens": "demand",
                    "label": "End-market demand",
                    "status": "modeled",
                    "rationale": "Unit demand is the main volume driver.",
                    "driverIds": ["DRV-UNITS"],
                    "kpiIds": ["KPI-UNITS"],
                    "sourceIds": ["S1"],
                },
                disposition("MOD-CAPACITY", "capacity", "Supply capacity", "insufficient_disclosure", "Product-level capacity is not disclosed."),
                disposition("MOD-PRODUCT", "product", "Product mix", "not_applicable", "The disclosed bridge is unit-based."),
                disposition("MOD-MARGIN", "deployment_margin", "Cost to serve", "insufficient_disclosure", "Cohort cost-to-serve is not disclosed."),
                disposition("MOD-UNIT", "unit_economics", "Acquisition economics", "not_applicable", "CAC and LTV are not decision-useful for licensing."),
            ],
            "drivers": [
                {
                    "driverId": "DRV-UNITS",
                    "moduleId": "MOD-DEMAND",
                    "label": "Royalty-bearing units",
                    "mechanism": "Units multiplied by realized royalty rate produce licensing revenue.",
                    "evidenceClass": "assumption",
                    "baseAssumption": "Unit volume grows with the served end market.",
                    "sensitivity": "A 5% unit change moves revenue proportionally before mix.",
                    "investmentImplication": "Reported units are the cleanest top-line test.",
                    "sourceIds": ["S1"],
                    "contextClaimIds": ["C1"],
                    "decisionBridgeIds": ["B1"],
                }
            ],
            "kpis": [
                {
                    "metricId": "KPI-UNITS",
                    "moduleId": "MOD-DEMAND",
                    "label": "Royalty-bearing units",
                    "period": "FY2028E",
                    "value": 120.0,
                    "unit": "mm units",
                    "evidenceClass": "assumption",
                    "formula": "Prior-period units times one plus growth",
                    "interpretation": "This is the main volume assumption.",
                    "sourceIds": ["S1"],
                }
            ],
            "forecastSeries": [
                {
                    "metricId": "revenue_total",
                    "label": "Total licensing revenue",
                    "unit": "$mm",
                    "values": [500.0, 600.0],
                    "evidenceClass": "scenario",
                    "sourceIds": ["S1"],
                    "aggregationRole": "primary",
                    "decisionRole": "top_line",
                },
                {
                    "metricId": "revenue_royalty",
                    "label": "Royalty revenue",
                    "unit": "$mm",
                    "values": [500.0, 600.0],
                    "evidenceClass": "scenario",
                    "sourceIds": ["S1"],
                    "aggregationRole": "component",
                    "reconciliationGroupId": "REC-REVENUE",
                },
                {
                    "metricId": "retained_revenue",
                    "label": "Retained route revenue",
                    "unit": "$mm",
                    "values": [300.0, 360.0],
                    "evidenceClass": "allocation",
                    "sourceIds": ["S1"],
                    "aggregationRole": "allocation",
                    "reconciliationGroupId": "REC-ROUTE",
                },
                {
                    "metricId": "partner_revenue",
                    "label": "Partner route revenue",
                    "unit": "$mm",
                    "values": [200.0, 240.0],
                    "evidenceClass": "allocation",
                    "sourceIds": ["S1"],
                    "aggregationRole": "allocation",
                    "reconciliationGroupId": "REC-ROUTE",
                },
                {
                    "metricId": "channel_transfer",
                    "label": "Channel transfer",
                    "unit": "$mm",
                    "values": [50.0, 60.0],
                    "evidenceClass": "allocation",
                    "sourceIds": ["S1"],
                    "aggregationRole": "transfer",
                    "reconciliationGroupId": "REC-TRANSFER",
                },
            ],
            "reconciliations": [
                {
                    "groupId": "REC-REVENUE",
                    "parentMetricId": "revenue_total",
                    "componentMetricIds": ["revenue_royalty"],
                    "relationship": "sum_to_parent",
                    "tolerance": 0.001,
                },
                {
                    "groupId": "REC-ROUTE",
                    "parentMetricId": "revenue_royalty",
                    "componentMetricIds": ["retained_revenue", "partner_revenue"],
                    "relationship": "non_additive_allocation",
                    "tolerance": 0.001,
                },
                {
                    "groupId": "REC-TRANSFER",
                    "relationship": "transfer",
                    "transferMetricId": "channel_transfer",
                    "sourceMetricId": "retained_revenue",
                    "destinationMetricId": "partner_revenue",
                    "netZero": True,
                    "tolerance": 0.001,
                },
            ],
            "scenarios": [
                {"id": "bear", "probability": 0.25, "outputs": [{"metricId": "revenue_total", "period": "FY2028E", "value": 480.0}], "interpretation": "End-market demand contracts."},
                {"id": "base", "probability": 0.50, "outputs": [{"metricId": "revenue_total", "period": "FY2028E", "value": 600.0}], "interpretation": "Units grow with the served market."},
                {"id": "bull", "probability": 0.25, "outputs": [{"metricId": "revenue_total", "period": "FY2028E", "value": 720.0}], "interpretation": "Units and price improve."},
            ],
            "sensitivities": [
                {"sensitivityId": "SENS-UNITS", "label": "Unit volume", "change": "Plus or minus 5% units", "impact": "Revenue moves proportionally before mix.", "driverIds": ["DRV-UNITS"], "sourceIds": ["S1"]}
            ],
            "monitoring": [
                {"itemId": "MON-UNITS", "observable": "Reported royalty-bearing units", "threshold": "Two quarters below the base path", "investmentImpact": "A sustained miss weakens the thesis.", "driverIds": ["DRV-UNITS"], "sourceIds": ["S1"]}
            ],
            "holdout": {
                "disposition": "prospective_pending",
                "vintageId": "VINTAGE-2026-07-10",
                "cutoffDate": "2026-07-10",
                "frozenAt": "2026-07-10T12:00:00Z",
                "forecastArtifactSha256": "c" * 64,
                "validationClaim": "The frozen model awaits its first post-cutoff actual period.",
                "forecastSourceIds": ["S1"],
                "actualSourceIds": [],
                "rows": [],
                "caveats": ["No actual was available at model freeze."],
            },
            "integratedTakeaways": [
                {"takeawayId": "TAKE-UNITS", "headline": "Unit volume is the cleanest operating test.", "finding": "The base case depends on visible unit growth.", "investmentImplication": "Use reported units as the first review trigger.", "evidenceClass": "derived", "driverIds": ["DRV-UNITS"], "contextClaimIds": ["C1"], "decisionBridgeIds": ["B1"], "sourceIds": ["S1"]}
            ],
            "investmentHandoff": {
                "headlineMetrics": [
                    {"metricId": "revenue_total", "label": "Base licensing revenue", "value": 600.0, "unit": "$mm", "period": "FY2028E", "interpretation": "Declared operating output, not yet a valuation input."}
                ],
                "boundary": {"headline": "Revenue bridge remains supplemental.", "detail": "The model is not frozen into valuation.", "investmentImplication": "Use units for monitoring, not to overwrite the target.", "sourceIds": ["S1"], "driverIds": ["DRV-UNITS"], "contextClaimIds": ["C1"], "decisionBridgeIds": ["B1"]},
            },
            "checks": [
                {"check": "Revenue reconciliation", "status": "OK", "detail": "Components equal the declared primary output."}
            ],
        }

    def normalize(self, model: dict | None = None) -> dict:
        return normalize_business_drivers(
            self.model() if model is None else model,
            sources=self.sources,
            context_claims=self.claims,
            context_bridges=self.bridges,
            valuation_model=self.valuation,
            decision={},
            research_date="2026-07-10",
        )

    def errors(self, model: dict) -> list[str]:
        model["modelSha256"] = derive_business_drivers_sha256(model)
        return validate_business_drivers(
            model,
            sources=self.sources,
            context_claims=self.claims,
            context_bridges=self.bridges,
            valuation_model=self.valuation,
            decision={},
            research_date="2026-07-10",
        )

    def enhance(self, model: dict | None = None) -> dict:
        model = copy.deepcopy(self.model() if model is None else model)
        model.pop("googleSheetUrl", None)
        model["forecastHorizon"] = {
            "startDate": "2026-07-10",
            "endDate": "2028-01-10",
            "horizonMonths": 18,
            "coveredPeriodIds": copy.deepcopy(model["forecastPeriods"]),
            "rationale": "The declared horizon covers the next operating and investment review window.",
        }
        model["disclosureInventory"] = []
        for module in model["modules"]:
            model["disclosureInventory"].append(
                {
                    "mechanismId": f"MECH-{module['lens'].upper()}",
                    "lens": module["lens"],
                    "label": module["label"],
                    "materiality": (
                        "material" if module["status"] != "not_applicable" else "not_material"
                    ),
                    "status": module["status"],
                    "rationale": module["rationale"],
                    "sourceIds": copy.deepcopy(module["sourceIds"]),
                    "driverIds": copy.deepcopy(module["driverIds"]),
                }
            )

        nodes: list[dict] = []
        output_bindings: list[dict] = []
        for series in model["forecastSeries"]:
            for period, value in zip(model["forecastPeriods"], series["values"]):
                coordinate = f"{series['metricId']}.{period}".replace("-", ".")
                input_id = f"input.{coordinate}"
                output_id = f"output.{coordinate}"
                common = {
                    "label": series["label"],
                    "period": period,
                    "unit": series["unit"],
                    "evidenceClass": series["evidenceClass"],
                    "sourceIds": copy.deepcopy(series["sourceIds"]),
                }
                nodes.append(
                    {"nodeId": input_id, "kind": "input", "value": value, **common}
                )
                nodes.append(
                    {
                        "nodeId": output_id,
                        "kind": "formula",
                        "formula": f"@{{{input_id}}}",
                        **common,
                    }
                )
                output_bindings.append(
                    {"metricId": series["metricId"], "period": period, "nodeId": output_id}
                )
        scenario_bindings: list[dict] = []
        series_by_id = {row["metricId"]: row for row in model["forecastSeries"]}
        for scenario in model["scenarios"]:
            for output in scenario["outputs"]:
                series = series_by_id[output["metricId"]]
                coordinate = (
                    f"{scenario['id']}.{output['metricId']}.{output['period']}".replace("-", ".")
                )
                input_id = f"scenario.input.{coordinate}"
                output_id = f"scenario.output.{coordinate}"
                common = {
                    "label": f"{scenario['id']} {series['label']}",
                    "period": output["period"],
                    "unit": series["unit"],
                    "evidenceClass": "scenario",
                    "sourceIds": copy.deepcopy(series["sourceIds"]),
                }
                nodes.append(
                    {"nodeId": input_id, "kind": "input", "value": output["value"], **common}
                )
                nodes.append(
                    {"nodeId": output_id, "kind": "formula", "formula": f"@{{{input_id}}}", **common}
                )
                scenario_bindings.append(
                    {
                        "scenarioId": scenario["id"],
                        "metricId": output["metricId"],
                        "period": output["period"],
                        "nodeId": output_id,
                    }
                )
        model["workbookModel"] = {
            "schemaVersion": "business-drivers-workbook-model-v1",
            "nodes": nodes,
            "outputBindings": output_bindings,
            "scenarioOutputBindings": scenario_bindings,
        }
        return model

    def test_v2_normalizes_hashes_and_validates(self) -> None:
        first = self.normalize()
        second = self.normalize(first)
        self.assertEqual(first, second)
        self.assertEqual(first["modelSha256"], derive_business_drivers_sha256(first))
        self.assertEqual([], self.errors(copy.deepcopy(first)))

    def test_v19_economic_model_has_horizon_inventory_and_executable_graph(self) -> None:
        normalized = normalize_business_drivers(
            self.enhance(),
            sources=self.sources,
            context_claims=self.claims,
            context_bridges=self.bridges,
            valuation_model=self.valuation,
            decision={},
            research_date="2026-07-10",
            packet_version="1.9",
        )
        self.assertEqual(normalized["modelSha256"], normalized["economicModelSha256"])
        self.assertEqual(
            [],
            validate_business_drivers(
                normalized,
                sources=self.sources,
                context_claims=self.claims,
                context_bridges=self.bridges,
                valuation_model=self.valuation,
                decision={},
                research_date="2026-07-10",
                packet_version="1.9",
            ),
        )

    def test_v19_horizon_inventory_and_formula_mutations_fail_closed(self) -> None:
        cases = [
            (
                "short horizon",
                lambda value: value["forecastHorizon"].__setitem__("horizonMonths", 11),
                "12 through 18",
            ),
            (
                "missing mechanism lens",
                lambda value: value["disclosureInventory"].pop(),
                "omits operating lens",
            ),
            (
                "unbound forecast coordinate",
                lambda value: value["workbookModel"]["outputBindings"].pop(),
                "outputBindings coverage differs",
            ),
            (
                "formula drift",
                lambda value: value["workbookModel"]["nodes"][-1].__setitem__(
                    "formula", value["workbookModel"]["nodes"][-1]["formula"] + " + 1"
                ),
                "differs from scenario output",
            ),
        ]
        for label, mutate, expected in cases:
            model = self.enhance()
            mutate(model)
            model["modelSha256"] = derive_business_drivers_sha256(model)
            model["economicModelSha256"] = model["modelSha256"]
            errors = validate_business_drivers(
                model,
                sources=self.sources,
                context_claims=self.claims,
                context_bridges=self.bridges,
                valuation_model=self.valuation,
                decision={},
                research_date="2026-07-10",
                packet_version="1.9",
            )
            with self.subTest(label=label):
                self.assertTrue(any(expected in error for error in errors), errors)

    def test_delivery_binding_changes_delivery_hash_not_economic_hash(self) -> None:
        model = self.enhance()
        model["deliveryBinding"] = {
            "economicModelSha256": "0" * 64,
            "spreadsheetId": "sheet-one",
            "googleSheetUrl": "https://docs.google.com/spreadsheets/d/sheet-one/edit",
            "verifiedAt": "2026-07-10T15:00:00Z",
            "readbackSha256": "a" * 64,
            "sourceWorkbookSha256": "b" * 64,
        }
        economic_hash = derive_business_drivers_sha256(model)
        model["deliveryBinding"]["economicModelSha256"] = economic_hash
        model["modelSha256"] = economic_hash
        model["economicModelSha256"] = economic_hash
        model["deliveryBindingSha256"] = derive_delivery_binding_sha256(model)
        first_delivery_hash = model["deliveryBindingSha256"]
        model["deliveryBinding"].update(
            {
                "spreadsheetId": "sheet-two",
                "googleSheetUrl": "https://docs.google.com/spreadsheets/d/sheet-two/edit",
            }
        )
        self.assertEqual(economic_hash, derive_business_drivers_sha256(model))
        self.assertNotEqual(first_delivery_hash, derive_delivery_binding_sha256(model))

    def test_canonical_validator_delegates_to_authoritative_workbook_runtime(self) -> None:
        model = self.enhance()
        model["modelSha256"] = derive_business_drivers_sha256(model)
        model["economicModelSha256"] = model["modelSha256"]
        with patch(
            "business_drivers.validate_and_evaluate_workbook_model",
            return_value=(["shared workbook runtime sentinel"], {}),
        ) as shared_runtime:
            errors = validate_business_drivers(
                model,
                sources=self.sources,
                context_claims=self.claims,
                context_bridges=self.bridges,
                valuation_model=self.valuation,
                decision={},
                research_date="2026-07-10",
                packet_version="1.9",
            )
        shared_runtime.assert_called_once_with(model["workbookModel"], model)
        self.assertIn("shared workbook runtime sentinel", errors)

    def test_v1_remains_compatible(self) -> None:
        legacy = {
            "modelVersion": "business-drivers-v1",
            "modelSha256": "b" * 64,
            "driverKpiSections": [{"metrics": [{"evidenceClass": "analyst backsolve"}]}],
            "decisionIntegration": {"status": "supplemental_not_incorporated"},
        }
        self.assertEqual(legacy, self.normalize(legacy))

    def test_v19_rejects_legacy_business_drivers_v1(self) -> None:
        legacy = {
            "modelVersion": "business-drivers-v1",
            "modelAsOfDate": "2026-07-10",
            "decisionAsOfDate": "2026-07-10",
            "dataQuality": "partial",
        }
        self.assertTrue(
            any(
                "must use business-drivers-v2" in error
                for error in validate_business_drivers(legacy, packet_version="1.9")
            )
        )

    def test_lens_evidence_and_reverse_coverage_fail_closed(self) -> None:
        model = self.normalize()
        model["modules"].pop()
        model["drivers"][0]["evidenceClass"] = "analyst estimate"
        model["monitoring"][0]["driverIds"] = []
        errors = self.errors(model)
        self.assertTrue(any("all five operating lenses" in error for error in errors))
        self.assertTrue(any("evidenceClass is not controlled" in error for error in errors))
        self.assertTrue(any("monitoring reverse coverage" in error for error in errors))

    def test_reconciliation_transfer_and_base_scenario_math_fail_closed(self) -> None:
        model = self.normalize()
        transfer = next(row for row in model["forecastSeries"] if row["metricId"] == "channel_transfer")
        transfer["aggregationRole"] = "component"
        model["forecastSeries"][1]["values"][1] = 590.0
        model["scenarios"][1]["outputs"][0]["value"] = 601.0
        errors = self.errors(model)
        self.assertTrue(any("transferMetricId must use aggregationRole transfer" in error for error in errors))
        self.assertTrue(any("does not reconcile in FY2028E" in error for error in errors))
        self.assertTrue(any("base value differs from forecastSeries" in error for error in errors))

    def test_unit_economics_requires_definition_and_comparability_contract(self) -> None:
        model = self.normalize()
        model["kpis"][0]["metricId"] = "KPI-LTV-CAC"
        model["kpis"][0]["label"] = "LTV / CAC"
        model["modules"][0]["kpiIds"] = ["KPI-LTV-CAC"]
        errors = self.errors(model)
        self.assertTrue(any("definition lacks unit-economics fields" in error for error in errors))
        self.assertTrue(any("benchmarkComparability" in error for error in errors))
        model["kpis"][0]["definition"] = (
            "cohort=FY2028 acquired customers; cost_pool=allocated acquisition spend; "
            "gross_margin=subscription gross margin; horizon=60 months; retention=gross logo retention; "
            "numerator=discounted cohort gross profit; denominator=allocated acquisition cost"
        )
        model["kpis"][0]["benchmarkComparability"] = "directional_only: external cohort mix differs"
        self.assertFalse(any("unit-economics" in error or "benchmarkComparability" in error for error in self.errors(model)))

    def test_completed_holdout_rejects_leakage_and_bad_error_math(self) -> None:
        model = self.normalize()
        model["holdout"] = {
            "disposition": "reconstructed_point_in_time",
            "vintageId": "FY25-HOLDOUT",
            "cutoffDate": "2024-02-01",
            "frozenAt": "2026-01-01T12:00:00Z",
            "forecastArtifactSha256": "a" * 64,
            "validationClaim": "One reconstructed vintage is directionally useful and does not support a validation claim.",
            "unit": "$mm",
            "forecastSourceIds": ["S0"],
            "actualSourceIds": ["S2"],
            "rows": [{"metricId": "revenue_total", "label": "Revenue", "forecast": 90.0, "actual": 100.0, "error": -10.0, "errorPct": -0.1, "forecastSourceIds": ["S0"], "actualSourceIds": ["S2"]}],
            "metrics": {"totalForecast": 90.0, "totalActual": 100.0, "totalErrorPct": -0.1, "componentWape": 0.1, "offsettingErrorGap": 0.0},
            "caveats": ["One reconstructed vintage does not validate driver assumptions."],
        }
        valid_errors = self.errors(copy.deepcopy(model))
        self.assertFalse(any("holdout" in error for error in valid_errors), valid_errors)
        model["holdout"]["actualSourceIds"] = ["S0"]
        model["holdout"]["rows"][0]["actualSourceIds"] = ["S0"]
        model["holdout"]["rows"][0]["error"] = 10.0
        errors = self.errors(model)
        self.assertTrue(any("source sets overlap" in error for error in errors))
        self.assertTrue(any("actual source S0 is not post-cutoff" in error for error in errors))
        self.assertTrue(any("error does not recalculate" in error for error in errors))

    def test_supplemental_and_reconciled_input_bindings_are_distinct(self) -> None:
        model = self.model()
        model["forecastSeries"].append({"metricId": "operating_margin", "label": "Operating margin", "unit": "ratio", "values": [0.20, 0.22], "evidenceClass": "scenario", "sourceIds": ["S1"], "aggregationRole": "primary", "decisionRole": "profitability"})
        model["decisionIntegration"] = {
            "status": "reconciled_input",
            "explanation": "Exact revenue and margin are frozen into the base valuation.",
            "nextAction": "Refresh both values together after the next filing.",
            "informs": ["valuation", "thesis", "monitoring"],
            "doesNotChange": ["technical_setup"],
            "inputBindings": [
                {"role": "top_line", "driverMetricId": "revenue_total", "driverPeriod": "FY2028E", "driverValue": 600.0, "valuationPath": "/valuationModel/scenarios/0/revenue", "valuationValue": 600.0, "unit": "$mm"},
                {"role": "profitability", "driverMetricId": "operating_margin", "driverPeriod": "FY2028E", "driverValue": 0.22, "valuationPath": "/valuationModel/scenarios/0/operatingMargin", "valuationValue": 0.22, "unit": "ratio"},
            ],
        }
        normalized = self.normalize(model)
        self.assertEqual([], self.errors(copy.deepcopy(normalized)))
        normalized["decisionIntegration"]["inputBindings"][1]["valuationValue"] = 0.23
        errors = self.errors(normalized)
        self.assertTrue(any("differs from canonical valuation" in error for error in errors))
        self.assertTrue(any("driver and valuation values do not reconcile" in error for error in errors))

    def test_investment_handoff_must_reconcile_to_declared_metric(self) -> None:
        model = self.normalize()
        model["investmentHandoff"]["headlineMetrics"][0]["value"] = 601.0
        self.assertTrue(any("value differs from forecastSeries" in error for error in self.errors(model)))


if __name__ == "__main__":
    unittest.main()

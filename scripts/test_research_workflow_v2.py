from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parent.parent
SKILL_SCRIPTS = PACKAGE_ROOT / "skill" / "scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

from research_workflow import (  # noqa: E402
    WorkflowError,
    _next_action,
    command_build_driver_local,
    command_build_local,
    command_start,
    _release_status,
)


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def manifest(root: Path) -> tuple[Path, dict[str, object]]:
    value: dict[str, object] = {
        "schemaVersion": "research-run-v1",
        "releaseContractVersion": "public-stock-research-v2",
        "runId": "ACME-20260812-12345678",
        "ticker": "ACME",
        "company": "Acme Corp",
        "status": "bridges_reviewed",
        "publication": {"mode": "research_only"},
        "dates": {"analysisDate": "2026-08-12"},
        "artifacts": {},
    }
    path = root / "ResearchRun_ACME_2026-08-12.json"
    write_json(path, value)
    return path, value


def economic_packet(*, delivered: bool) -> dict[str, object]:
    drivers: dict[str, object] = {
        "modelVersion": "business-drivers-v2",
        "economicModelSha256": "a" * 64,
        "modelSha256": "a" * 64,
    }
    if delivered:
        drivers.update(
            {
                "deliveryBinding": {
                    "economicModelSha256": "a" * 64,
                    "spreadsheetId": "sheet-id",
                    "googleSheetUrl": "https://docs.google.com/spreadsheets/d/sheet-id/edit",
                    "verifiedAt": "2026-08-12T12:00:00Z",
                    "readbackSha256": "b" * 64,
                    "sourceWorkbookSha256": "c" * 64,
                },
                "deliveryBindingSha256": "d" * 64,
            }
        )
    return {
        "schemaVersion": "canonical-research-packet-v1",
        "packetVersion": "1.9",
        "runId": "ACME-20260812-12345678",
        "ticker": "ACME",
        "sources": [{"id": "SRC-1"}],
        "businessDrivers": drivers,
    }


class NextActionTests(unittest.TestCase):
    def base(self) -> dict[str, object]:
        return {
            "status": "bridges_reviewed",
            "ticker": "ACME",
            "publication": {"mode": "research_only"},
            "artifacts": {},
        }

    def test_driver_sequence_is_explicit(self) -> None:
        value = self.base()
        first = _next_action(value)
        self.assertIn("build-driver-local", first["command"])

        value["artifacts"] = {
            "driverWorkbook": {"sha256": "a" * 64},
            "driverWorkbookAudit": {"sha256": "b" * 64},
        }
        provider = _next_action(value)
        self.assertEqual(provider["kind"], "external")
        self.assertIn("--expected-source-workbook-sha256", provider["command"])

        value["artifacts"]["driverSheetReadback"] = {"sha256": "c" * 64}
        final_local = _next_action(value)
        self.assertIn("build-local", final_local["command"])

        value["artifacts"].update(
            {
                "canonicalPacket": {},
                "workbook": {},
                "workbookAudit": {},
                "writeback": {},
            }
        )
        transition = _next_action(value)
        self.assertIn("transition", transition["command"])
        self.assertIn("local_built", transition["command"])

    def test_partial_driver_local_binding_fails_closed(self) -> None:
        value = self.base()
        value["artifacts"] = {"driverWorkbook": {}}
        self.assertEqual(_next_action(value)["kind"], "invalid")


class BuildPlanTests(unittest.TestCase):
    def test_driver_build_precedes_main_and_has_no_self_hash_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path, _ = manifest(root)
            packet = economic_packet(delivered=False)
            canonical = root / "economic.json"
            model = root / "drivers.json"
            sources = root / "sources.json"
            patch = root / "driver.patch.json"
            write_json(canonical, packet)
            write_json(model, packet["businessDrivers"])
            write_json(sources, {"sources": packet["sources"]})
            args = argparse.Namespace(
                manifest=manifest_path,
                canonical=canonical,
                driver_model=model,
                sources=sources,
                patch_output=patch,
                execute=False,
                apply_manifest=False,
            )
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(command_build_driver_local(args), 0)
            plan = json.loads(output.getvalue())
            self.assertEqual(plan["phase"], "economic_model_to_driver_xlsx")
            self.assertIn("canonical_packet.py", " ".join(plan["preflightCommand"]))
            self.assertNotIn("--sourceWorkbookSha256", plan["command"])
            self.assertIn("create_business_drivers_workbook.mjs", " ".join(plan["command"]))

    def test_main_build_requires_delivery_bound_driver_and_manifest_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path, value = manifest(root)
            value["artifacts"] = {
                "driverWorkbook": {},
                "driverWorkbookAudit": {},
                "driverSheetReadback": {},
            }
            write_json(manifest_path, value)
            canonical = root / "final.json"
            write_json(canonical, economic_packet(delivered=True))
            args = argparse.Namespace(
                manifest=manifest_path,
                canonical=canonical,
                patch_output=root / "local.patch.json",
                execute=False,
                apply_manifest=False,
            )
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(command_build_local(args), 0)
            plan = json.loads(output.getvalue())
            self.assertEqual(plan["phase"], "delivery_bound_canonical_to_main_workbook")
            commands = "\n".join(" ".join(command) for command in plan["commands"])
            self.assertIn("create_stock_research_workbook.mjs", commands)
            self.assertNotIn("create_business_drivers_workbook.mjs", commands)

            write_json(canonical, economic_packet(delivered=False))
            with self.assertRaisesRegex(WorkflowError, "delivery-bound"):
                command_build_local(args)


class StartGateTests(unittest.TestCase):
    def test_installed_release_status_preserves_candidate_boundary(self) -> None:
        installed = PACKAGE_ROOT / "skill" / "RELEASE_STATUS.json"
        with mock.patch("research_workflow.RELEASE_STATUS_PATH", Path("/missing/root-status.json")), \
             mock.patch("research_workflow.SKILL_ROOT", PACKAGE_ROOT / "skill"):
            status = _release_status()
        self.assertEqual(status["stable"]["gitTag"], "v1.0.0")
        self.assertEqual(status["publicV2"]["channel"], "release_candidate")
        self.assertIs(status["publicV2"]["productionAuthority"], False)
        self.assertTrue(installed.is_file())

    def test_external_override_does_not_bypass_release_candidate_gate(self) -> None:
        args = argparse.Namespace(
            config=Path("missing.json"),
            allow_unready_external=True,
            allow_release_candidate=False,
        )
        check = {
            "ok": False,
            "blockers": [
                {
                    "code": "public_v2_release_candidate_unqualified",
                    "nextAction": "Run only an explicit canary.",
                }
            ],
        }
        output = io.StringIO()
        with mock.patch("research_workflow.doctor", return_value=check), \
             contextlib.redirect_stdout(output):
            self.assertEqual(command_start(args), 2)
        self.assertIs(json.loads(output.getvalue())["started"], False)

    def test_explicit_release_candidate_opt_in_is_not_an_external_override(self) -> None:
        args = argparse.Namespace(
            config=Path("missing.json"),
            allow_unready_external=False,
            allow_release_candidate=True,
        )
        check = {
            "ok": False,
            "blockers": [
                {
                    "code": "sites_not_initialized",
                    "nextAction": "Initialize Sites.",
                }
            ],
        }
        output = io.StringIO()
        with mock.patch("research_workflow.doctor", return_value=check), \
             contextlib.redirect_stdout(output):
            self.assertEqual(command_start(args), 2)
        self.assertIs(json.loads(output.getvalue())["started"], False)


if __name__ == "__main__":
    unittest.main()

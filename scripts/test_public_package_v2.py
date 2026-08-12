from __future__ import annotations

import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
PACKAGE_ROOT = SCRIPT_DIR.parent
SPEC = importlib.util.spec_from_file_location("validate_package_module", SCRIPT_DIR / "validate-package.py")
assert SPEC is not None and SPEC.loader is not None
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)


class PublicPackageV2Tests(unittest.TestCase):
    def test_experimental_v15_is_frozen_before_v2(self) -> None:
        self.assertEqual(len(VALIDATOR.PRE_V2_STABLE_FILES), 35)
        self.assertEqual(len(VALIDATOR.V15_CANDIDATE_FILES), 48)
        self.assertTrue(VALIDATOR.V2_STABLE_FILES.isdisjoint(VALIDATOR.V15_CANDIDATE_FILES))
        for relative in VALIDATOR.V2_STABLE_FILES:
            self.assertTrue((VALIDATOR.STABLE_ROOT / relative).is_file(), relative)
            self.assertFalse((VALIDATOR.EXPERIMENTAL_ROOT / relative).exists(), relative)

    def test_capability_example_grants_nothing(self) -> None:
        value = json.loads((PACKAGE_ROOT / "config" / "stock-research-capabilities.example.json").read_text(encoding="utf-8"))
        self.assertEqual(value["schemaVersion"], "stock-research-capabilities-v1")
        for key in (
            "publicEquityResearch", "googleNativeCreate", "googleProviderReadback",
            "sitesBuild", "sitesDeployVerify",
        ):
            self.assertIs(value[key], False)

    def test_release_status_keeps_public_v2_unqualified_and_nondefault(self) -> None:
        value = json.loads(
            (PACKAGE_ROOT / "config" / "release-status.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(value["stable"]["gitTag"], "v1.0.0")
        self.assertIs(value["stable"]["installedByDefault"], True)
        self.assertEqual(value["publicV2"]["channel"], "release_candidate")
        self.assertEqual(value["publicV2"]["qualificationStatus"], "unqualified")
        self.assertIs(value["publicV2"]["promotionAuthorized"], False)
        self.assertIs(value["publicV2"]["installedByDefault"], False)
        self.assertIs(value["publicV2"]["productionAuthority"], False)
        installed = json.loads(
            (PACKAGE_ROOT / "skill" / "RELEASE_STATUS.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(installed["stableProductionTag"], "v1.0.0")
        self.assertEqual(
            installed["completionMeaning"], "canary_mechanics_complete_only"
        )
        self.assertIs(installed["productionAuthority"], False)

    def test_validation_modes_are_distinct(self) -> None:
        source = (SCRIPT_DIR / "validate-package.py").read_text(encoding="utf-8")
        self.assertIn('choices=("package", "workspace", "release")', source)
        self.assertIn("def validate_workspace", source)
        self.assertIn("def validate_release", source)

    def test_ignored_build_outputs_are_not_treated_as_public_package_bytes(self) -> None:
        errors: list[str] = []
        VALIDATOR.validate_privacy(PACKAGE_ROOT, errors)
        self.assertFalse(
            any("site/dist/" in error or "site/.wrangler/" in error for error in errors),
            errors,
        )

    def test_ignored_python_cache_files_do_not_change_public_tree_bytes(self) -> None:
        cache = PACKAGE_ROOT / "skill" / "scripts" / "__pycache__" / "validator-regression.pyc"
        cache.parent.mkdir(exist_ok=True)
        try:
            cache.write_bytes(b"compiled")
            files = VALIDATOR.relative_files(PACKAGE_ROOT / "skill")
            self.assertNotIn("scripts/__pycache__/validator-regression.pyc", files)
            errors: list[str] = []
            VALIDATOR.validate_privacy(PACKAGE_ROOT, errors)
            self.assertFalse(any("validator-regression.pyc" in error for error in errors))
        finally:
            cache.unlink(missing_ok=True)

    def test_installer_rejects_destination_resolving_inside_repository(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            link = root / "repository-link"
            link.symlink_to(PACKAGE_ROOT, target_is_directory=True)
            destination = link / "candidate-install" / "stock-research-system"
            result = subprocess.run(
                [
                    str(SCRIPT_DIR / "install-skill.sh"),
                    "--destination",
                    str(destination),
                    "--release-candidate",
                ],
                cwd=PACKAGE_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("resolves inside repository source", result.stderr)
            self.assertFalse((PACKAGE_ROOT / "candidate-install").exists())


if __name__ == "__main__":
    unittest.main()

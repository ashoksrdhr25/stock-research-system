#!/usr/bin/env python3
"""Fail-closed structural and privacy validation for the public package."""

from __future__ import annotations

import argparse
from functools import lru_cache
import hashlib
import json
import re
import os
import subprocess
import sys
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parent.parent
STABLE_ROOT = PACKAGE_ROOT / "skill"
EXPERIMENTAL_ROOT = PACKAGE_ROOT / "experimental" / "stock-research-system-v15"
COMPANION_ROOT = PACKAGE_ROOT / "companion-skills"
RELEASE_STATUS_PATH = PACKAGE_ROOT / "config" / "release-status.json"

PRE_V2_STABLE_FILES = {
    "SKILL.md",
    "agents/openai.yaml",
    "references/business-drivers-contract-v2.md",
    "references/canonical-research-packet-v1.md",
    "references/context-bridge-policy-v1.md",
    "references/deterministic-decision-contract-v1.md",
    "references/evaluation-rubric.md",
    "references/full-run-contract.md",
    "references/integrated-investor-views-contract-v1.md",
    "references/research-only-publication-contract-v1.md",
    "references/research-run-v1.md",
    "references/scenario-valuation-contract-v1.md",
    "references/workbook-audit-contract-v1.md",
    "schemas/canonical-research-packet-v1.schema.json",
    "scripts/audit_stock_research_workbook.py",
    "scripts/business_drivers.py",
    "scripts/canonical_packet.py",
    "scripts/create_stock_research_workbook.mjs",
    "scripts/decision_policy.py",
    "scripts/integrated_views.py",
    "scripts/issuer_adjusted_scenario_policy.py",
    "scripts/numeric_leaf_diff.py",
    "scripts/research_run.py",
    "scripts/scenario_policy.py",
    "scripts/technical_entry.py",
    "scripts/test_business_drivers.py",
    "scripts/test_canonical_packet.py",
    "scripts/test_decision_policy.py",
    "scripts/test_integrated_views.py",
    "scripts/test_issuer_adjusted_scenario_policy.py",
    "scripts/test_numeric_leaf_diff.py",
    "scripts/test_research_run.py",
    "scripts/test_scenario_policy.py",
    "scripts/test_technical_entry.py",
    "scripts/test_workbook_audit.py",
}

V2_STABLE_FILES = {
    "RELEASE_STATUS.json",
    "scripts/analysis_coverage.py",
    "scripts/assemble_research_packet.py",
    "scripts/business_drivers_workbook_contract.py",
    "scripts/audit_business_drivers_workbook.py",
    "scripts/create_business_drivers_workbook.mjs",
    "scripts/provider_readback.py",
    "scripts/record_driver_readback.py",
    "scripts/research_workflow.py",
    "scripts/test_public_v2_tooling.py",
    "scripts/workbook_model.py",
}

STABLE_FILES = PRE_V2_STABLE_FILES | V2_STABLE_FILES

# Experimental V15 is a frozen pre-public-v2 candidate. Do not make additions
# to the public-v2 release-candidate tree appear inside experimental by set
# inheritance.
V15_CANDIDATE_FILES = PRE_V2_STABLE_FILES | {
    "references/controlled-capital-claims-contract-v1.md",
    "references/preprofit-capital-intensive-valuation-contract-v1.md",
    "schemas/controlled-capital-claims-v1.schema.json",
    "schemas/predeclared-peer-set-v1.schema.json",
    "schemas/predeclared-peer-set-v2.schema.json",
    "schemas/valuation-policy-selection-v2.schema.json",
    "schemas/valuation-policy-selection-v3.schema.json",
    "scripts/controlled_capital_claims_scenario_policy.py",
    "scripts/preprofit_capital_intensive_scenario_policy.py",
    "scripts/test_controlled_capital_claims_scenario_policy.py",
    "scripts/test_preprofit_capital_intensive_scenario_policy.py",
    "scripts/test_valuation_policy_dispatch.py",
    "scripts/valuation_policy_dispatch.py",
}

EXPERIMENTAL_METADATA_FILES = {"README.md", "STATUS.json"}

COMPANION_FILES = {
    "build-company-context": {
        "SKILL.md",
        "agents/openai.yaml",
        "references/context-packet-v1.md",
        "references/corpus-map.md",
        "references/evaluation-rubric.md",
        "references/narrative-grammar.md",
        "scripts/validate_context_packet.py",
    },
    "no-ai-slop": {
        "LICENSE",
        "SKILL.md",
        "UPSTREAM.md",
        "agents/openai.yaml",
        "eval.md",
    },
}

FORBIDDEN_SUFFIXES = {".pyc", ".pyo"}
IGNORED_SCAN_PARTS = {".git", "node_modules"}
FORBIDDEN_PATH_PARTS = {
    "__pycache__",
    ".DS_Store",
    ".env",
    ".next",
    ".vinext",
    ".wrangler",
    "coverage",
    "dist",
    "outputs",
}
PRIVATE_PATTERNS = {
    "absolute user path": re.compile(
        r"(?:/Users/(?!example(?:/|\b))[A-Za-z0-9._-]+/|"
        r"/home/(?!example(?:/|\b))[A-Za-z0-9._-]+/|"
        r"[A-Za-z]:\\\\Users\\\\(?!example(?:\\\\|\b))[A-Za-z0-9._-]+\\\\)"
    ),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "OpenAI key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    "real Google Sheet ID": re.compile(
        r"docs\.google\.com/spreadsheets/d/([A-Za-z0-9_-]{20,})(?:[/#?]|$)"
    ),
    "private legacy release ID": re.compile(
        r'"(?:META|MSFT|NBIS|QCOM|TEAM)-20[0-9]{6}-[0-9a-f]{8}"'
    ),
}


@lru_cache(maxsize=None)
def _is_git_ignored(path: Path) -> bool:
    try:
        relative = path.relative_to(PACKAGE_ROOT).as_posix()
    except ValueError:
        return False
    result = subprocess.run(
        ["git", "check-ignore", "-q", "--", relative],
        cwd=PACKAGE_ROOT,
        check=False,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
    )
    return result.returncode == 0


def relative_files(root: Path) -> set[str]:
    """Return distributable source files, excluding ignored generated bytes."""

    files: set[str] = set()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        generated = (
            path.suffix in FORBIDDEN_SUFFIXES
            or any(
                part in FORBIDDEN_PATH_PARTS | IGNORED_SCAN_PARTS
                for part in relative.parts
            )
        )
        if generated and _is_git_ignored(path):
            continue
        files.add(relative.as_posix())
    return files


def tree_sha256(root: Path, files: set[str]) -> str:
    digest = hashlib.sha256()
    for relative in sorted(files):
        payload = (root / relative).read_bytes()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(payload).digest())
    return digest.hexdigest()


def validate_skill_frontmatter(
    path: Path, expected_name: str, errors: list[str]
) -> None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        errors.append(f"{path}: missing YAML frontmatter")
        return
    closing = text.find("\n---\n", 4)
    if closing < 0:
        errors.append(f"{path}: unterminated YAML frontmatter")
        return
    frontmatter = text[4:closing]
    names = re.findall(r"^name:\s*(.+?)\s*$", frontmatter, re.MULTILINE)
    descriptions = re.findall(
        r"^description:\s*(.+?)\s*$", frontmatter, re.MULTILINE
    )
    if names != [expected_name]:
        errors.append(f"{path}: expected exactly one {expected_name} name")
    if len(descriptions) != 1 or not descriptions[0]:
        errors.append(f"{path}: expected exactly one nonempty description")


def validate_privacy(root: Path, errors: list[str]) -> None:
    for path in root.rglob("*"):
        if path.is_dir():
            continue
        package_relative = path.relative_to(PACKAGE_ROOT)
        if ".git" in package_relative.parts:
            continue
        relative = package_relative.as_posix()
        generated = path.suffix in FORBIDDEN_SUFFIXES or any(
            part in FORBIDDEN_PATH_PARTS | IGNORED_SCAN_PARTS
            for part in package_relative.parts
        )
        if generated:
            # Package validation covers the public source tree, not transient
            # build/output bytes that Git is already guaranteed to exclude.
            # Fail if a generated/private path is not ignored; otherwise do not
            # read or report operator-local contents from that path.
            first_generated_index = next(
                (
                    index
                    for index, part in enumerate(package_relative.parts)
                    if part in FORBIDDEN_PATH_PARTS | IGNORED_SCAN_PARTS
                ),
                None,
            )
            ignored_target = (
                PACKAGE_ROOT.joinpath(*package_relative.parts[: first_generated_index + 1])
                if first_generated_index is not None
                else path
            )
            if _is_git_ignored(ignored_target) or _is_git_ignored(path):
                continue
            errors.append(
                f"{relative}: forbidden private/generated path component or "
                "compiled Python artifact is not ignored"
            )
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            errors.append(f"{relative}: unexpected binary file")
            continue
        for label, pattern in PRIVATE_PATTERNS.items():
            if pattern.search(text):
                errors.append(f"{relative}: contains {label}")


def validate_ignored_paths(errors: list[str]) -> None:
    """Require sensitive/generated public-workspace paths to stay ignored."""

    required = [
        "config/stock-research-delivery.json",
        "config/stock-research-capabilities.json",
        "outputs/stock-research/EXAMPLE/run.json",
        "work/example.provider-request.json",
        "work/example.provider-response.json",
        "work/example.provider-readback-envelope.json",
        "work/example.provider-readback-verification.json",
        "work/example.assembly-record.json",
        "site/data/reports/EXAMPLE.json",
        "site/node_modules/example",
        "site/dist/example",
        "site/.wrangler/example",
    ]
    for relative in required:
        result = subprocess.run(
            ["git", "check-ignore", "-q", "--", relative],
            cwd=PACKAGE_ROOT,
            check=False,
            env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"},
        )
        if result.returncode != 0:
            errors.append(f"{relative}: sensitive/generated path is not ignored")


def validate_status(errors: list[str]) -> None:
    path = EXPERIMENTAL_ROOT / "STATUS.json"
    try:
        status = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{path}: invalid status metadata: {exc}")
        return
    required = {
        "channel": "experimental",
        "qualificationStatus": "unqualified",
        "promotionAuthorized": False,
        "mayReplaceStable": False,
        "installerSelectable": False,
        "sourceCandidateFileCount": 48,
        "stablePackage": "../../skill",
    }
    for key, expected in required.items():
        if status.get(key) != expected:
            errors.append(
                f"{path}: {key} must be {expected!r}, got {status.get(key)!r}"
            )


def validate_release_status(errors: list[str]) -> dict[str, object]:
    """Validate the machine-readable channel and promotion boundary."""

    status = load_json_object(RELEASE_STATUS_PATH, errors)
    if status.get("schemaVersion") != "stock-research-release-status-v1":
        errors.append(f"{RELEASE_STATUS_PATH}: invalid schemaVersion")
        return status
    stable = status.get("stable") if isinstance(status.get("stable"), dict) else {}
    candidate = status.get("publicV2") if isinstance(status.get("publicV2"), dict) else {}
    experimental = (
        status.get("experimentalV15")
        if isinstance(status.get("experimentalV15"), dict)
        else {}
    )
    stable_required = {
        "version": "1.0.0",
        "gitTag": "v1.0.0",
        "installedByDefault": True,
        "productionAuthority": True,
    }
    candidate_required = {
        "releaseContractVersion": "public-stock-research-v2",
        "packetVersion": "1.9",
        "channel": "release_candidate",
        "qualificationStatus": "unqualified",
        "promotionAuthorized": False,
        "installedByDefault": False,
        "productionAuthority": False,
    }
    experimental_required = {
        "channel": "experimental",
        "qualificationStatus": "unqualified",
        "promotionAuthorized": False,
        "installedByDefault": False,
        "productionAuthority": False,
        "base": "pre-public-v2-stable",
    }
    for label, actual, required in (
        ("stable", stable, stable_required),
        ("publicV2", candidate, candidate_required),
        ("experimentalV15", experimental, experimental_required),
    ):
        for key, expected in required.items():
            if actual.get(key) != expected:
                errors.append(
                    f"{RELEASE_STATUS_PATH}: {label}.{key} must be "
                    f"{expected!r}, got {actual.get(key)!r}"
                )
    requirements = candidate.get("qualificationRequirements")
    if requirements != ["rubric_canaries_pass", "live_end_to_end_runs_pass"]:
        errors.append(
            f"{RELEASE_STATUS_PATH}: publicV2 qualification requirements are incomplete"
        )
    installed_status_path = STABLE_ROOT / "RELEASE_STATUS.json"
    installed = load_json_object(installed_status_path, errors)
    installed_required = {
        "schemaVersion": "stock-research-skill-release-status-v1",
        "channel": "release_candidate",
        "releaseContractVersion": "public-stock-research-v2",
        "packetVersion": "1.9",
        "qualificationStatus": "unqualified",
        "promotionAuthorized": False,
        "productionAuthority": False,
        "installedByDefault": False,
        "stableProductionVersion": "1.0.0",
        "stableProductionTag": "v1.0.0",
        "completionMeaning": "canary_mechanics_complete_only",
    }
    for key, expected in installed_required.items():
        if installed.get(key) != expected:
            errors.append(
                f"{installed_status_path}: {key} must be {expected!r}, "
                f"got {installed.get(key)!r}"
            )
    return status


def load_json_object(path: Path, errors: list[str]) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"{path}: invalid JSON: {exc}")
        return {}
    if not isinstance(value, dict):
        errors.append(f"{path}: expected a JSON object")
        return {}
    return value


def validate_public_scaffolding(errors: list[str]) -> None:
    hosting_path = PACKAGE_ROOT / "site" / ".openai" / "hosting.json"
    hosting = load_json_object(hosting_path, errors)
    if "project_id" in hosting:
        errors.append(f"{hosting_path}: public template must not contain project_id")
    if set(hosting) - {"d1", "r2"}:
        errors.append(
            f"{hosting_path}: public template contains unexpected hosting metadata"
        )

    reports_root = PACKAGE_ROOT / "site" / "data" / "reports"
    expected_reports = {"index.ts", "publication-modes.json"}
    actual_reports = relative_files(reports_root) if reports_root.is_dir() else set()
    if actual_reports != expected_reports:
        errors.append(
            "public Sites registry must contain only its empty skeleton; "
            f"found={sorted(actual_reports)}"
        )
    modes_path = reports_root / "publication-modes.json"
    if load_json_object(modes_path, errors):
        errors.append(f"{modes_path}: public publication registry must be empty")

    config_path = PACKAGE_ROOT / "config" / "stock-research-delivery.example.json"
    config = load_json_object(config_path, errors)
    sites = config.get("sites") if isinstance(config.get("sites"), dict) else {}
    if sites.get("setupStatus") != "uninitialized":
        errors.append(f"{config_path}: Sites setupStatus must be uninitialized")
    if "projectId" in sites or "baseUrl" in sites:
        errors.append(f"{config_path}: public example must not contain a Sites identity")

    capabilities_path = PACKAGE_ROOT / "config" / "stock-research-capabilities.example.json"
    capabilities = load_json_object(capabilities_path, errors)
    if capabilities.get("schemaVersion") != "stock-research-capabilities-v1":
        errors.append(f"{capabilities_path}: invalid capability schemaVersion")
    for key in (
        "publicEquityResearch",
        "googleNativeCreate",
        "googleProviderReadback",
        "sitesBuild",
        "sitesDeployVerify",
    ):
        if capabilities.get(key) is not False:
            errors.append(f"{capabilities_path}: public example {key} must default false")


def validate_package() -> tuple[list[str], dict[str, object]]:
    errors: list[str] = []
    stable_files = relative_files(STABLE_ROOT) if STABLE_ROOT.is_dir() else set()
    experimental_files = (
        relative_files(EXPERIMENTAL_ROOT) if EXPERIMENTAL_ROOT.is_dir() else set()
    )

    if stable_files != STABLE_FILES:
        missing = sorted(STABLE_FILES - stable_files)
        extra = sorted(stable_files - STABLE_FILES)
        errors.append(f"stable file set mismatch; missing={missing}, extra={extra}")

    expected_experimental = V15_CANDIDATE_FILES | EXPERIMENTAL_METADATA_FILES
    if experimental_files != expected_experimental:
        missing = sorted(expected_experimental - experimental_files)
        extra = sorted(experimental_files - expected_experimental)
        errors.append(f"experimental file set mismatch; missing={missing}, extra={extra}")

    if len(V15_CANDIDATE_FILES) != 48:
        errors.append("validator bug: V15 source candidate set must contain 48 files")
    leaked_v2_files = sorted(
        relative for relative in V2_STABLE_FILES if (EXPERIMENTAL_ROOT / relative).exists()
    )
    if leaked_v2_files:
        errors.append(
            "experimental V15 is frozen on pre-v2 stable semantics and must not "
            f"contain v2 files: {leaked_v2_files}"
        )

    for skill_root in (STABLE_ROOT, EXPERIMENTAL_ROOT):
        skill_md = skill_root / "SKILL.md"
        if skill_md.is_file():
            validate_skill_frontmatter(skill_md, "stock-research-system", errors)
        else:
            errors.append(f"{skill_md}: missing")

    companion_summary: dict[str, dict[str, object]] = {}
    for name, expected_files in COMPANION_FILES.items():
        root = COMPANION_ROOT / name
        actual_files = relative_files(root) if root.is_dir() else set()
        if actual_files != expected_files:
            missing = sorted(expected_files - actual_files)
            extra = sorted(actual_files - expected_files)
            errors.append(
                f"companion {name} file set mismatch; missing={missing}, extra={extra}"
            )
        skill_md = root / "SKILL.md"
        if skill_md.is_file():
            validate_skill_frontmatter(skill_md, name, errors)
        else:
            errors.append(f"{skill_md}: missing")
        companion_summary[name] = {
            "fileCount": len(actual_files),
            "treeSha256": tree_sha256(root, actual_files) if actual_files else None,
        }

    validate_status(errors)
    release_status = validate_release_status(errors)
    validate_public_scaffolding(errors)
    validate_ignored_paths(errors)
    # Scan the complete public tree, not only the installable skills. This also
    # protects the Sites template, documentation, configuration examples, and
    # release automation from accidental private identifiers or generated data.
    validate_privacy(PACKAGE_ROOT, errors)

    # The public-v2 candidate must not accidentally receive the V15-only
    # implementation.
    for relative in V15_CANDIDATE_FILES - STABLE_FILES:
        if (STABLE_ROOT / relative).exists():
            errors.append(f"public-v2 candidate contains experimental file: {relative}")

    summary: dict[str, object] = {
        "schemaVersion": "public-package-validation-v1",
        "status": "pass" if not errors else "fail",
        "releaseStatus": release_status,
        "releaseChannel": "public-v2-release-candidate",
        "qualificationStatus": "unqualified",
        "productionAuthority": False,
        "installedByDefault": False,
        "stableDefaultTag": "v1.0.0",
        "publicV2CandidateFileCount": len(stable_files),
        "publicV2AdditiveFileCount": len(V2_STABLE_FILES & stable_files),
        "publicV2CandidateTreeSha256": tree_sha256(STABLE_ROOT, stable_files)
        if stable_files
        else None,
        "experimentalCandidateFileCount": len(
            experimental_files - EXPERIMENTAL_METADATA_FILES
        ),
        "experimentalMetadataFileCount": len(
            experimental_files & EXPERIMENTAL_METADATA_FILES
        ),
        "experimentalTreeSha256": tree_sha256(
            EXPERIMENTAL_ROOT, experimental_files
        )
        if experimental_files
        else None,
        "companions": companion_summary,
        "promotionAuthorized": False,
        "experimentalBase": "pre-public-v2-stable",
        "errors": errors,
    }
    return errors, summary


def validate_workspace() -> tuple[list[str], dict[str, object]]:
    """Validate an initialized operator workspace without requiring delivery."""

    errors: list[str] = []
    config_path = PACKAGE_ROOT / "config" / "stock-research-delivery.json"
    capabilities_path = PACKAGE_ROOT / "config" / "stock-research-capabilities.json"
    config = load_json_object(config_path, errors) if config_path.is_file() else {}
    capabilities = load_json_object(capabilities_path, errors) if capabilities_path.is_file() else {}
    if not config_path.is_file():
        errors.append("operator delivery configuration is missing")
    else:
        sites = config.get("sites") if isinstance(config.get("sites"), dict) else {}
        if sites.get("setupStatus") != "ready":
            errors.append("operator Sites setupStatus must be ready")
        for key in ("projectId", "baseUrl"):
            if not isinstance(sites.get(key), str) or not sites[key].strip():
                errors.append(f"operator Sites {key} is missing")
        if sites.get("privacy") != "owner_only":
            errors.append("operator Sites privacy must be owner_only by default")
    if capabilities.get("schemaVersion") != "stock-research-capabilities-v1":
        errors.append("capability declaration is missing or invalid")
    else:
        for key in (
            "publicEquityResearch",
            "googleNativeCreate",
            "googleProviderReadback",
            "sitesBuild",
            "sitesDeployVerify",
        ):
            if capabilities.get(key) is not True:
                errors.append(f"declared capability {key} is unavailable")
    summary = {
        "schemaVersion": "public-workspace-validation-v1",
        "status": "pass" if not errors else "fail",
        "deliveryConfig": str(config_path),
        "capabilityDeclaration": str(capabilities_path),
        "errors": errors,
    }
    return errors, summary


def validate_release(manifest_path: Path, require_complete: bool) -> tuple[list[str], dict[str, object]]:
    """Delegate one release to the canonical ResearchRun validator."""

    script = STABLE_ROOT / "scripts" / "research_run.py"
    command = [sys.executable, str(script), "validate", str(manifest_path)]
    if require_complete:
        command.append("--require-complete")
    result = subprocess.run(command, cwd=PACKAGE_ROOT, capture_output=True, text=True, check=False)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {
            "ok": False,
            "errors": [result.stderr.strip() or result.stdout.strip() or "release validator produced no JSON"],
        }
    errors = payload.get("errors") if isinstance(payload.get("errors"), list) else []
    if result.returncode and not errors:
        errors = ["release validation failed"]
    summary = {
        "schemaVersion": "public-release-validation-v1",
        "status": "pass" if not errors and result.returncode == 0 else "fail",
        "manifest": str(manifest_path.resolve()),
        "requireComplete": require_complete,
        "researchRun": payload,
        "errors": errors,
    }
    return errors, summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("package", "workspace", "release"),
        default="package",
        help="validate the distributable package, initialized workspace, or one release",
    )
    parser.add_argument("--manifest", type=Path, help="ResearchRun manifest for --mode release")
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument(
        "--json", action="store_true", help="emit the validation summary as JSON"
    )
    args = parser.parse_args()
    if args.mode == "workspace":
        errors, summary = validate_workspace()
    elif args.mode == "release":
        if args.manifest is None:
            parser.error("--mode release requires --manifest")
        errors, summary = validate_release(args.manifest, args.require_complete)
    else:
        if args.manifest is not None or args.require_complete:
            parser.error("--manifest/--require-complete apply only to --mode release")
        errors, summary = validate_package()
    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    elif errors:
        print("Public package validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
    else:
        if args.mode == "package":
            print(
                "Public package validation passed: "
                f"{summary['publicV2CandidateFileCount']} public-v2 candidate files; "
                f"{summary['experimentalCandidateFileCount']} quarantined V15 source files."
            )
        else:
            print(f"Public {args.mode} validation passed.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

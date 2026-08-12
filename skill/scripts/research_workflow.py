#!/usr/bin/env python3
"""Local coordinator for a resumable stock-research release.

The coordinator makes the next legal local step explicit. It does not conduct
research, contact Google, publish Sites, or manufacture external verification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from research_run import STAGES, discover_research_runs, load_json, validate_manifest


SKILL_ROOT = Path(__file__).resolve().parent.parent


def _discover_package_root() -> Path:
    """Find the public workspace when this script runs from an installed skill."""

    for candidate in (SKILL_ROOT.parent, Path.cwd().resolve()):
        if (
            (candidate / "config" / "release-status.json").is_file()
            and (candidate / "site").is_dir()
        ):
            return candidate
    return SKILL_ROOT.parent


PACKAGE_ROOT = _discover_package_root()
RELEASE_STATUS_PATH = PACKAGE_ROOT / "config" / "release-status.json"
RUN_TOOL = SKILL_ROOT / "scripts" / "research_run.py"
CANONICAL_TOOL = SKILL_ROOT / "scripts" / "canonical_packet.py"
WORKBOOK_TOOL = SKILL_ROOT / "scripts" / "create_stock_research_workbook.mjs"
WORKBOOK_AUDIT_TOOL = SKILL_ROOT / "scripts" / "audit_stock_research_workbook.py"
DRIVER_WORKBOOK_TOOL = SKILL_ROOT / "scripts" / "create_business_drivers_workbook.mjs"
DRIVER_READBACK_TOOL = SKILL_ROOT / "scripts" / "record_driver_readback.py"


class WorkflowError(ValueError):
    pass


def _load_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkflowError(f"{label} is not valid readable JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise WorkflowError(f"{label} must be a JSON object")
    return value


def _resolve(root: Path, raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else root / path


def _config(path: Path) -> dict[str, Any]:
    value = _load_object(path, "delivery configuration")
    if value.get("schemaVersion") != "stock-research-delivery-v1":
        raise WorkflowError("delivery configuration schemaVersion is invalid")
    return value


def _release_status() -> dict[str, Any]:
    if RELEASE_STATUS_PATH.is_file():
        value = _load_object(RELEASE_STATUS_PATH, "release status")
        if value.get("schemaVersion") != "stock-research-release-status-v1":
            raise WorkflowError("release status schemaVersion is invalid")
        return value
    installed_path = SKILL_ROOT / "RELEASE_STATUS.json"
    value = _load_object(installed_path, "installed skill release status")
    if value.get("schemaVersion") != "stock-research-skill-release-status-v1":
        raise WorkflowError("installed skill release status schemaVersion is invalid")
    return {
        "schemaVersion": "stock-research-release-status-v1",
        "stable": {
            "version": value.get("stableProductionVersion"),
            "gitTag": value.get("stableProductionTag"),
            "installedByDefault": True,
            "productionAuthority": True,
        },
        "publicV2": {
            key: value.get(key)
            for key in (
                "releaseContractVersion",
                "packetVersion",
                "channel",
                "qualificationStatus",
                "promotionAuthorized",
                "installedByDefault",
                "productionAuthority",
            )
        },
    }


def _output_root(config_path: Path, config: dict[str, Any]) -> Path:
    outputs = config.get("outputs") if isinstance(config.get("outputs"), dict) else {}
    raw = outputs.get("stockResearchRoot")
    if not isinstance(raw, str) or not raw.strip():
        raise WorkflowError("delivery configuration outputs.stockResearchRoot is missing")
    return _resolve(config_path.parent.parent, raw).resolve()


def _sites_route(config: dict[str, Any], ticker: str) -> str | None:
    sites = config.get("sites") if isinstance(config.get("sites"), dict) else {}
    base_url = sites.get("baseUrl")
    template = sites.get("tickerRouteTemplate", "/research/{TICKER}")
    if isinstance(base_url, str) and base_url.strip() and isinstance(template, str):
        return base_url.rstrip("/") + template.replace("{TICKER}", ticker.upper())
    return None


def doctor(
    config_path: Path, *, allow_release_candidate: bool = False
) -> dict[str, Any]:
    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    checks: dict[str, Any] = {}

    release_status = _release_status()
    public_v2 = (
        release_status.get("publicV2")
        if isinstance(release_status.get("publicV2"), dict)
        else {}
    )
    candidate_ready = (
        public_v2.get("channel") == "release_candidate"
        and public_v2.get("qualificationStatus") == "qualified"
        and public_v2.get("promotionAuthorized") is True
        and public_v2.get("productionAuthority") is True
    )
    checks["releaseCandidate"] = {
        "releaseContractVersion": public_v2.get("releaseContractVersion"),
        "packetVersion": public_v2.get("packetVersion"),
        "channel": public_v2.get("channel"),
        "qualificationStatus": public_v2.get("qualificationStatus"),
        "promotionAuthorized": public_v2.get("promotionAuthorized"),
        "productionAuthority": public_v2.get("productionAuthority"),
    }
    if not candidate_ready:
        candidate_notice = {
            "code": "public_v2_release_candidate_unqualified",
            "nextAction": "Use the default stable v1.0.0 workflow for production. Run public v2 only as an explicitly authorized canary until rubric canaries and live end-to-end runs qualify it.",
        }
        if allow_release_candidate:
            warnings.append(candidate_notice)
        else:
            blockers.append(candidate_notice)

    python_ok = sys.version_info >= (3, 9)
    checks["python"] = {"ok": python_ok, "version": sys.version.split()[0]}
    if not python_ok:
        blockers.append({"code": "python_version", "nextAction": "Install Python 3.9 or newer."})
    node_path = shutil.which("node")
    checks["node"] = {"ok": bool(node_path), "path": node_path}
    if not node_path:
        blockers.append({"code": "node_missing", "nextAction": "Install Node.js before local workbook or Site builds."})

    companions = {}
    for name in ("build-company-context", "no-ai-slop"):
        candidates = [
            SKILL_ROOT.parent / name / "SKILL.md",
            SKILL_ROOT.parent / "companion-skills" / name / "SKILL.md",
        ]
        present = any(path.is_file() for path in candidates)
        companions[name] = present
        if not present:
            blockers.append({"code": f"companion_{name}_missing", "nextAction": f"Install the bundled {name} skill as a sibling of stock-research-system."})
    checks["companions"] = companions

    capabilities_path = config_path.parent / "stock-research-capabilities.json"
    capabilities = _load_object(capabilities_path, "capability declaration") if capabilities_path.is_file() else {}
    checks["capabilityDeclaration"] = {"path": str(capabilities_path), "present": capabilities_path.is_file()}
    if capabilities.get("schemaVersion") != "stock-research-capabilities-v1":
        blockers.append({"code": "capability_declaration_missing", "nextAction": "Create config/stock-research-capabilities.json from the example and record only capabilities actually available in this Codex environment."})
    else:
        for key, next_action in (
            ("publicEquityResearch", "Enable the public-equity research capability."),
            ("googleNativeCreate", "Connect a Google adapter that can create a native Google Sheet."),
            ("googleProviderReadback", "Connect a Google adapter that can capture independent provider readback evidence."),
            ("sitesBuild", "Enable the Sites build capability."),
            ("sitesDeployVerify", "Enable authenticated Sites deployment and live-route verification."),
        ):
            if capabilities.get(key) is not True:
                blockers.append({"code": f"capability_{key}_unavailable", "nextAction": next_action})

    if not config_path.is_file():
        blockers.append({"code": "delivery_config_missing", "nextAction": "Copy config/stock-research-delivery.example.json to the ignored operator configuration and complete setup."})
        checks["deliveryConfig"] = {"ok": False, "path": str(config_path)}
        config: dict[str, Any] = {}
    else:
        config = _config(config_path)
        sites = config.get("sites") if isinstance(config.get("sites"), dict) else {}
        ready = sites.get("setupStatus") == "ready" and all(
            isinstance(sites.get(key), str) and sites[key].strip() for key in ("projectId", "baseUrl")
        )
        checks["deliveryConfig"] = {"ok": ready, "path": str(config_path), "sitesSetupStatus": sites.get("setupStatus")}
        if not ready:
            blockers.append({"code": "sites_not_initialized", "nextAction": "Initialize your private Sites project and add its projectId/baseUrl to the ignored delivery configuration."})

    generated_registry = PACKAGE_ROOT / "site" / "data" / "reports"
    unexpected_reports = sorted(
        path.name for path in generated_registry.glob("*.json")
        if path.name != "publication-modes.json"
    ) if generated_registry.is_dir() else []
    checks["workspace"] = {"unexpectedTrackedReportFiles": unexpected_reports}
    if unexpected_reports:
        blockers.append({"code": "workspace_report_data_present", "nextAction": "Move generated report data to the ignored operator workspace before starting a new public-package run."})

    git_root = PACKAGE_ROOT / ".git"
    if git_root.exists() and shutil.which("git"):
        git_status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=PACKAGE_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        workspace_changes = [line for line in git_status.stdout.splitlines() if line.strip()]
        checks["workspace"]["changes"] = workspace_changes
        if git_status.returncode != 0:
            blockers.append({"code": "workspace_git_unreadable", "nextAction": "Repair the Git workspace before starting a release."})
        elif workspace_changes:
            blockers.append({"code": "workspace_changes", "nextAction": "Review and commit or intentionally preserve tracked and untracked source changes before starting a release."})

    return {
        "schemaVersion": "stock-research-doctor-v1",
        "releaseContractVersion": "public-stock-research-v2",
        "ok": not blockers,
        "checks": checks,
        "blockers": blockers,
        "warnings": warnings,
        "nextAction": blockers[0]["nextAction"] if blockers else "Run research_workflow.py start for the exact ticker.",
        "externalCapabilitiesAreOperatorDeclarations": True,
        "releaseCandidateCanaryAuthorized": allow_release_candidate,
    }


def _find_manifest(output_root: Path, ticker: str) -> tuple[Path | None, dict[str, Any] | None]:
    runs = discover_research_runs(output_root, ticker=ticker)
    active = next((item for item in runs if item.get("active")), None)
    if not active:
        return None, None
    path = Path(str(active["manifest"]))
    return path, load_json(path)


def _next_action(manifest: dict[str, Any]) -> dict[str, Any]:
    status = manifest.get("status")
    if status == "blocked_external":
        block = manifest.get("externalBlock") if isinstance(manifest.get("externalBlock"), dict) else {}
        return {
            "kind": "external_resume",
            "stage": block.get("stage"),
            "action": block.get("resumeAction"),
            "reason": block.get("reason"),
            "command": f"python3 skill/scripts/research_workflow.py resume --ticker {manifest.get('ticker')}",
        }
    if status == "complete":
        return {"kind": "terminal", "stage": "complete", "action": "Create a lineage-linked ResearchRun for any revision.", "command": None}
    if status not in STAGES:
        return {"kind": "invalid", "stage": status, "action": "Repair or replace the invalid manifest before continuing.", "command": None}
    next_stage = STAGES[STAGES.index(status) + 1]
    publication = manifest.get("publication") if isinstance(manifest.get("publication"), dict) else {}
    if status == "bridges_reviewed" and publication.get("mode") is None:
        return {"kind": "local", "stage": status, "action": "Freeze publication.mode as valued or research_only after qualified eligibility evidence.", "command": None}
    if status == "bridges_reviewed":
        artifacts = manifest.get("artifacts") if isinstance(manifest.get("artifacts"), dict) else {}
        has_driver_workbook = isinstance(artifacts.get("driverWorkbook"), dict)
        has_driver_audit = isinstance(artifacts.get("driverWorkbookAudit"), dict)
        has_driver_readback = isinstance(artifacts.get("driverSheetReadback"), dict)
        has_main_local = all(
            isinstance(artifacts.get(key), dict)
            for key in ("canonicalPacket", "workbook", "workbookAudit", "writeback")
        )
        if has_driver_workbook != has_driver_audit:
            return {
                "kind": "invalid",
                "stage": status,
                "action": "Repair the partial Driver local-artifact binding; driverWorkbook and driverWorkbookAudit must be recorded together.",
                "command": None,
            }
        if has_driver_workbook and not has_driver_readback:
            return {
                "kind": "external",
                "stage": status,
                "action": "Create the native Driver Sheet from the audited 9-tab XLSX, verify the audit-derived provider contract, then run record-driver-readback.",
                "command": "python3 skill/scripts/provider_readback.py DRIVER_ENVELOPE --expected-run-id RUN_ID --expected-ticker TICKER --expected-source-workbook-sha256 DRIVER_XLSX_SHA256 --expected-model-sha256 MODEL_SHA256 --expected-driver-workbook-audit DRIVER_AUDIT --expected-driver-workbook-audit-sha256 DRIVER_AUDIT_SHA256 --output DRIVER_VERIFICATION",
            }
        if has_driver_readback and not has_main_local:
            return {
                "kind": "local",
                "stage": status,
                "action": "Build and audit the final 14-tab workbook from the delivery-bound canonical packet, patch the local artifacts, then transition to local_built.",
                "command": "python3 skill/scripts/research_workflow.py build-local --manifest MANIFEST --canonical FINAL_CANONICAL --patch-output LOCAL_PATCH --execute",
            }
        if has_main_local:
            return {
                "kind": "local",
                "stage": status,
                "action": "Validate the complete local artifact set, then transition to local_built.",
                "command": "python3 skill/scripts/research_run.py transition MANIFEST --to local_built",
            }
        return {
            "kind": "local",
            "stage": status,
            "action": "Assemble the packet 1.9 economic draft. If it contains Business Drivers V2, run build-driver-local before external Driver delivery; otherwise freeze the canonical packet and run build-local.",
            "command": "python3 skill/scripts/research_workflow.py build-driver-local --manifest MANIFEST --canonical ECONOMIC_DRAFT --driver-model DRIVER_MODEL --sources SOURCES --patch-output DRIVER_PATCH --execute",
        }
    action_map = {
        "research": "Complete and validate the Context packet, then transition to context_validated.",
        "context_validated": "Review every Context bridge and preserve technical independence, then transition to bridges_reviewed.",
        "bridges_reviewed": "Assemble packet 1.9, validate coverage, build and audit local workbooks, then transition to local_built.",
        "local_built": "Use an authenticated Google adapter to create/read back every required native Sheet; verify provider envelopes, then transition to sheet_verified.",
        "sheet_verified": "Render and validate the Sheet-bound Sites snapshot, then transition to site_validated.",
        "site_validated": "Deploy owner-only and verify the live route/snapshot hash, then transition to deployed.",
        "deployed": "Pass every release gate with --require-complete, then transition to complete.",
    }
    external = status in {"local_built", "site_validated"}
    return {
        "kind": "external" if external else "local",
        "stage": status,
        "nextStage": next_stage,
        "action": action_map[status],
        "command": f"python3 skill/scripts/research_run.py transition MANIFEST --to {next_stage}",
    }


def status_result(config_path: Path, ticker: str) -> dict[str, Any]:
    config = _config(config_path)
    release_status = _release_status()
    candidate = (
        release_status.get("publicV2")
        if isinstance(release_status.get("publicV2"), dict)
        else {}
    )
    output_root = _output_root(config_path, config)
    path, manifest = _find_manifest(output_root, ticker)
    if not manifest:
        return {
            "ok": True,
            "ticker": ticker.upper(),
            "manifest": None,
            "status": "not_started",
            "releaseCandidate": candidate,
            "nextAction": "Start a new run only as an explicitly authorized public-v2 canary; use stable v1.0.0 for production.",
            "siteRoute": _sites_route(config, ticker),
        }
    errors = validate_manifest(manifest, path)
    return {
        "ok": not errors,
        "ticker": ticker.upper(),
        "manifest": str(path),
        "runId": manifest.get("runId"),
        "releaseContractVersion": manifest.get("releaseContractVersion"),
        "releaseCandidate": candidate,
        "status": manifest.get("status"),
        "publicationMode": (manifest.get("publication") or {}).get("mode"),
        "siteRoute": _sites_route(config, ticker),
        "validationErrors": errors,
        "nextAction": _next_action(manifest),
    }


def _run(command: list[str]) -> int:
    return subprocess.run(command, cwd=PACKAGE_ROOT, check=False).returncode


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _tree_sha256(root: Path) -> str:
    files = sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix not in {".pyc", ".pyo"}
    )
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(bytes.fromhex(_sha256_file(path)))
    return digest.hexdigest()


def _require_v2_bridges_manifest(manifest: dict[str, Any], *, command: str) -> None:
    if manifest.get("status") != "bridges_reviewed":
        raise WorkflowError(f"{command} requires a manifest at bridges_reviewed")
    if manifest.get("releaseContractVersion") != "public-stock-research-v2":
        raise WorkflowError(
            f"{command} supports only releaseContractVersion public-stock-research-v2"
        )
    if (manifest.get("publication") or {}).get("mode") not in {
        "valued",
        "research_only",
    }:
        raise WorkflowError(f"{command} requires a frozen publication.mode")


def _require_packet_identity(
    packet: dict[str, Any], manifest: dict[str, Any], *, label: str
) -> None:
    if packet.get("packetVersion") != "1.9":
        raise WorkflowError(
            f"public-stock-research-v2 {label} requires canonical packetVersion 1.9"
        )
    if packet.get("runId") != manifest.get("runId") or packet.get(
        "ticker"
    ) != manifest.get("ticker"):
        raise WorkflowError(f"{label} run/ticker identity differs from the manifest")


def _relative_artifact(manifest_path: Path, artifact_path: Path) -> str:
    try:
        return artifact_path.resolve().relative_to(manifest_path.resolve().parent).as_posix()
    except ValueError as exc:
        raise WorkflowError(f"artifact {artifact_path} must stay beneath the manifest directory") from exc


def _write_json_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def command_start(args: argparse.Namespace) -> int:
    config_path = args.config.resolve()
    check = doctor(
        config_path, allow_release_candidate=args.allow_release_candidate
    )
    if not check["ok"]:
        external_codes = {
            "capability_googleNativeCreate_unavailable",
            "capability_googleProviderReadback_unavailable",
            "capability_sitesBuild_unavailable",
            "capability_sitesDeployVerify_unavailable",
            "sites_not_initialized",
        }
        blocker_codes = {item.get("code") for item in check.get("blockers", [])}
        allowed_codes: set[str] = set()
        if args.allow_unready_external:
            allowed_codes.update(external_codes)
        if args.allow_release_candidate:
            allowed_codes.add("public_v2_release_candidate_unqualified")
        if not blocker_codes <= allowed_codes:
            print(json.dumps({**check, "started": False}, indent=2, sort_keys=True))
            return 2
    config = _config(config_path)
    output_root = _output_root(config_path, config)
    existing_path, existing = _find_manifest(output_root, args.ticker)
    if existing:
        print(json.dumps({"ok": True, "created": False, "manifest": str(existing_path), "status": existing.get("status"), "nextAction": _next_action(existing)}, indent=2))
        return 0
    ticker_dir = output_root / args.ticker.upper()
    manifest = ticker_dir / f"ResearchRun_{args.ticker.upper()}_{args.analysis_date}.json"
    command = [
        sys.executable, str(RUN_TOOL), "create", "--output", str(manifest), "--root", str(output_root),
        "--ticker", args.ticker, "--company", args.company, "--prompt", args.prompt,
        "--model", args.model, "--reasoning-effort", args.reasoning_effort,
        "--analysis-date", args.analysis_date, "--research-as-of", args.research_as_of,
        "--market-data-as-of", args.market_data_as_of, "--mode", "full",
    ]
    return _run(command)


def command_doctor(args: argparse.Namespace) -> int:
    result = doctor(
        args.config.resolve(),
        allow_release_candidate=args.allow_release_candidate,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


def command_status(args: argparse.Namespace) -> int:
    try:
        result = status_result(args.config.resolve(), args.ticker)
    except (OSError, WorkflowError, ValueError, json.JSONDecodeError) as exc:
        result = {"ok": False, "errors": [str(exc)]}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") else 1


def command_resume(args: argparse.Namespace) -> int:
    config_path = args.config.resolve()
    config = _config(config_path)
    output_root = _output_root(config_path, config)
    path, manifest = _find_manifest(output_root, args.ticker)
    if not manifest:
        print(json.dumps({"ok": False, "errors": ["no active same-ticker ResearchRun exists"]}, indent=2))
        return 2
    if manifest.get("status") != "blocked_external":
        print(json.dumps({"ok": True, "manifest": str(path), "resumed": False, "nextAction": _next_action(manifest)}, indent=2))
        return 0
    target = manifest.get("resumeStatus")
    if target not in STAGES:
        print(json.dumps({"ok": False, "errors": ["blocked manifest has no valid resumeStatus"]}, indent=2))
        return 2
    return _run([sys.executable, str(RUN_TOOL), "transition", str(path), "--to", target])


def command_next_action(args: argparse.Namespace) -> int:
    return command_status(args)


def command_build_driver_local(args: argparse.Namespace) -> int:
    if args.apply_manifest and not args.execute:
        raise WorkflowError("build-driver-local --apply-manifest requires --execute")
    manifest_path = args.manifest.resolve()
    manifest = _load_object(manifest_path, "manifest")
    _require_v2_bridges_manifest(manifest, command="build-driver-local")
    canonical = args.canonical.resolve()
    packet = _load_object(canonical, "economic canonical draft")
    _require_packet_identity(packet, manifest, label="build-driver-local")
    business_drivers = packet.get("businessDrivers")
    if not isinstance(business_drivers, dict) or business_drivers.get(
        "modelVersion"
    ) != "business-drivers-v2":
        raise WorkflowError("build-driver-local requires business-drivers-v2")
    if "deliveryBinding" in business_drivers or "deliveryBindingSha256" in business_drivers:
        raise WorkflowError("build-driver-local requires the pre-delivery economic packet")
    driver_model = args.driver_model.resolve()
    sources = args.sources.resolve()
    if _load_object(driver_model, "Driver model") != business_drivers:
        raise WorkflowError("--driver-model must exactly equal canonical businessDrivers")
    if _load_object(sources, "Driver source ledger").get("sources") != packet.get(
        "sources"
    ):
        raise WorkflowError("--sources must contain the exact canonical source ledger")
    artifacts = manifest.get("artifacts") if isinstance(manifest.get("artifacts"), dict) else {}
    if isinstance(artifacts.get("driverSheetReadback"), dict):
        raise WorkflowError("Driver delivery is already bound; start a new run to rebuild the Driver XLSX")

    output_dir = manifest_path.parent
    stem = f"{manifest['ticker']}_Investment_Analysis_{manifest['dates']['analysisDate']}"
    workbook = output_dir / f"{stem}.driver-model.xlsx"
    audit = output_dir / f"{stem}.driver-model.audit.json"
    previews = output_dir / f"{stem}.driver-model.previews"
    command = [
        "node",
        str(DRIVER_WORKBOOK_TOOL),
        "--ticker",
        manifest["ticker"],
        "--runId",
        manifest["runId"],
        "--model",
        str(driver_model),
        "--sources",
        str(sources),
        "--output",
        str(workbook),
        "--audit",
        str(audit),
        "--previewDir",
        str(previews),
    ]
    preflight_command = [
        sys.executable,
        str(CANONICAL_TOOL),
        "validate",
        str(canonical),
    ]
    result = {
        "schemaVersion": "stock-research-driver-local-build-plan-v1",
        "releaseContractVersion": manifest.get("releaseContractVersion"),
        "ok": True,
        "localOnly": True,
        "phase": "economic_model_to_driver_xlsx",
        "manifest": str(manifest_path),
        "economicCanonicalDraft": str(canonical),
        "preflightCommand": preflight_command,
        "command": command,
        "manifestPatch": str(args.patch_output.resolve()),
        "externalNextAction": "Apply the Driver artifact patch, create the native Driver Sheet with an authenticated adapter, and verify the exact audit-derived provider contract.",
    }
    if not args.execute:
        print(json.dumps(result, indent=2))
        return 0
    if _run(preflight_command) or _run(command):
        return 1
    if not workbook.is_file() or not audit.is_file():
        raise WorkflowError("Driver builder did not produce both XLSX and direct audit")
    audit_value = _load_object(audit, "Driver workbook audit")
    workbook_sha = _sha256_file(workbook)
    audit_sha = _sha256_file(audit)
    contract_sha = audit_value.get("providerReadbackContractSha256")
    if (
        audit_value.get("schemaVersion") != "business-drivers-workbook-audit-v2"
        or audit_value.get("pass") is not True
        or audit_value.get("workbookSha256") != workbook_sha
        or audit_value.get("sourceWorkbookSha256") != workbook_sha
        or not isinstance(contract_sha, str)
        or len(contract_sha) != 64
    ):
        raise WorkflowError("Driver workbook audit does not bind the exported XLSX and provider contract")
    artifact_patch = {
        "driverWorkbook": {
            "path": _relative_artifact(manifest_path, workbook),
            "sha256": workbook_sha,
            "ticker": manifest["ticker"],
        },
        "driverWorkbookAudit": {
            "path": _relative_artifact(manifest_path, audit),
            "sha256": audit_sha,
            "ticker": manifest["ticker"],
            "schemaVersion": "business-drivers-workbook-audit-v2",
            "providerReadbackContractSha256": contract_sha,
        },
    }
    patch = {"artifacts": artifact_patch}
    patch_output = args.patch_output.resolve()
    _write_json_atomic(patch_output, patch)
    if args.apply_manifest and _run(
        [sys.executable, str(RUN_TOOL), "update", str(manifest_path), "--patch", str(patch_output)]
    ):
        return 1
    provider_command = [
        sys.executable,
        str(SKILL_ROOT / "scripts" / "provider_readback.py"),
        "DRIVER_ENVELOPE",
        "--expected-run-id",
        manifest["runId"],
        "--expected-ticker",
        manifest["ticker"],
        "--expected-source-workbook-sha256",
        workbook_sha,
        "--expected-model-sha256",
        str(audit_value.get("modelSha256")),
        "--expected-driver-workbook-audit",
        str(audit),
        "--expected-driver-workbook-audit-sha256",
        audit_sha,
        "--output",
        "DRIVER_VERIFICATION",
    ]
    print(
        json.dumps(
            {
                **result,
                "executed": True,
                "manifestPatched": args.apply_manifest,
                "artifacts": artifact_patch,
                "providerVerificationCommand": provider_command,
            },
            indent=2,
        )
    )
    return 0


def command_build_local(args: argparse.Namespace) -> int:
    if args.apply_manifest and not args.execute:
        raise WorkflowError("build-local --apply-manifest requires --execute")
    manifest_path = args.manifest.resolve()
    manifest = _load_object(manifest_path, "manifest")
    _require_v2_bridges_manifest(manifest, command="build-local")
    canonical = args.canonical.resolve()
    packet = _load_object(canonical, "final canonical packet")
    _require_packet_identity(packet, manifest, label="build-local")
    business_drivers = packet.get("businessDrivers")
    artifacts = manifest.get("artifacts") if isinstance(manifest.get("artifacts"), dict) else {}
    if isinstance(business_drivers, dict) and business_drivers.get("modelVersion") == "business-drivers-v2":
        if not isinstance(business_drivers.get("deliveryBinding"), dict) or not isinstance(
            business_drivers.get("deliveryBindingSha256"), str
        ):
            raise WorkflowError("Business Drivers V2 build-local requires the delivery-bound final canonical packet")
        for key in ("driverWorkbook", "driverWorkbookAudit", "driverSheetReadback"):
            if not isinstance(artifacts.get(key), dict):
                raise WorkflowError(f"Business Drivers V2 build-local requires manifest artifact {key}")

    output_dir = manifest_path.parent
    stem = f"{manifest['ticker']}_Investment_Analysis_{manifest['dates']['analysisDate']}"
    workbook = output_dir / f"{stem}.xlsx"
    previews = output_dir / f"{stem}.previews"
    audit = output_dir / f"{stem}.workbook-audit.json"
    writeback = output_dir / f"{stem}.writeback.json"
    commands = [
        [sys.executable, str(CANONICAL_TOOL), "validate", str(canonical)],
        [
            "node",
            str(WORKBOOK_TOOL),
            "--ticker",
            manifest["ticker"],
            "--company",
            manifest["company"],
            "--date",
            manifest["dates"]["analysisDate"],
            "--researchDataPath",
            str(canonical),
            "--outputPath",
            str(workbook),
            "--previewDir",
            str(previews),
        ],
        [sys.executable, str(WORKBOOK_AUDIT_TOOL), str(workbook), str(canonical), "--output", str(audit)],
    ]
    result = {
        "schemaVersion": "stock-research-local-build-plan-v1",
        "releaseContractVersion": manifest.get("releaseContractVersion"),
        "ok": True,
        "localOnly": True,
        "phase": "delivery_bound_canonical_to_main_workbook",
        "manifest": str(manifest_path),
        "canonical": str(canonical),
        "commands": commands,
        "manifestPatch": str(args.patch_output.resolve()),
        "externalNextAction": "Apply the local patch, validate and transition to local_built, then create and verify the main native Google Sheet.",
    }
    if not args.execute:
        print(json.dumps(result, indent=2))
        return 0
    for command in commands:
        if _run(command):
            return 1
    missing = [str(path) for path in (canonical, workbook, audit, writeback) if not path.is_file()]
    if missing:
        raise WorkflowError(f"main local builder did not produce required artifacts: {missing}")
    artifact_patch = {
        "canonicalPacket": {
            "path": _relative_artifact(manifest_path, canonical),
            "sha256": _sha256_file(canonical),
            "ticker": manifest["ticker"],
            "schemaVersion": "canonical-research-packet-v1",
            "packetVersion": "1.9",
        },
        "workbook": {
            "path": _relative_artifact(manifest_path, workbook),
            "sha256": _sha256_file(workbook),
            "ticker": manifest["ticker"],
        },
        "workbookAudit": {
            "path": _relative_artifact(manifest_path, audit),
            "sha256": _sha256_file(audit),
            "ticker": manifest["ticker"],
            "schemaVersion": "stock-research-workbook-audit-v1",
        },
        "writeback": {
            "path": _relative_artifact(manifest_path, writeback),
            "sha256": _sha256_file(writeback),
            "ticker": manifest["ticker"],
        },
    }
    patch = {"skillRevisionSha256": _tree_sha256(SKILL_ROOT), "artifacts": artifact_patch}
    patch_output = args.patch_output.resolve()
    _write_json_atomic(patch_output, patch)
    if args.apply_manifest and _run(
        [sys.executable, str(RUN_TOOL), "update", str(manifest_path), "--patch", str(patch_output)]
    ):
        return 1
    print(
        json.dumps(
            {
                **result,
                "executed": True,
                "manifestPatched": args.apply_manifest,
                "skillRevisionSha256": patch["skillRevisionSha256"],
                "artifacts": artifact_patch,
            },
            indent=2,
        )
    )
    return 0


def command_record_driver_readback(args: argparse.Namespace) -> int:
    manifest = _load_object(args.manifest.resolve(), "manifest")
    _require_v2_bridges_manifest(manifest, command="record-driver-readback")
    command = [
        sys.executable, str(DRIVER_READBACK_TOOL),
        "--manifest", str(args.manifest.resolve()),
        "--canonical", str(args.canonical.resolve()),
        "--verification", str(args.verification.resolve()),
        "--canonical-output", str(args.canonical_output.resolve()),
        "--readback-output", str(args.readback_output.resolve()),
        "--patch-output", str(args.patch_output.resolve()),
    ]
    if args.apply_manifest:
        command.append("--apply-manifest")
    return _run(command)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=PACKAGE_ROOT / "config" / "stock-research-delivery.json")
    subparsers = parser.add_subparsers(dest="command", required=True)
    doctor_parser = subparsers.add_parser("doctor")
    doctor_parser.add_argument(
        "--allow-release-candidate",
        action="store_true",
        help="Treat the public-v2 qualification blocker as a warning for an explicit canary; this grants no production authority",
    )
    doctor_parser.set_defaults(func=command_doctor)
    start = subparsers.add_parser("start")
    for key in ("ticker", "company", "prompt", "model", "reasoning-effort", "analysis-date", "research-as-of", "market-data-as-of"):
        start.add_argument(f"--{key}", required=True)
    start.add_argument("--allow-unready-external", action="store_true", help="Create only the resumable local manifest despite declared external blockers")
    start.add_argument(
        "--allow-release-candidate",
        action="store_true",
        help="Explicitly authorize an unqualified public-v2 canary run; this grants no production authority",
    )
    start.set_defaults(func=command_start)
    for name, function in (("status", command_status), ("next-action", command_next_action), ("resume", command_resume)):
        child = subparsers.add_parser(name)
        child.add_argument("--ticker", required=True)
        child.set_defaults(func=function)
    driver_build = subparsers.add_parser("build-driver-local")
    driver_build.add_argument("--manifest", type=Path, required=True)
    driver_build.add_argument("--canonical", type=Path, required=True)
    driver_build.add_argument("--driver-model", type=Path, required=True)
    driver_build.add_argument("--sources", type=Path, required=True)
    driver_build.add_argument("--patch-output", type=Path, required=True)
    driver_build.add_argument("--execute", action="store_true")
    driver_build.add_argument("--apply-manifest", action="store_true")
    driver_build.set_defaults(func=command_build_driver_local)
    build = subparsers.add_parser("build-local")
    build.add_argument("--manifest", type=Path, required=True)
    build.add_argument("--canonical", type=Path, required=True)
    build.add_argument("--patch-output", type=Path, required=True)
    build.add_argument("--execute", action="store_true")
    build.add_argument("--apply-manifest", action="store_true")
    build.set_defaults(func=command_build_local)
    readback = subparsers.add_parser("record-driver-readback")
    readback.add_argument("--manifest", type=Path, required=True)
    readback.add_argument("--canonical", type=Path, required=True)
    readback.add_argument("--verification", type=Path, required=True)
    readback.add_argument("--canonical-output", type=Path, required=True)
    readback.add_argument("--readback-output", type=Path, required=True)
    readback.add_argument("--patch-output", type=Path, required=True)
    readback.add_argument("--apply-manifest", action="store_true")
    readback.set_defaults(func=command_record_driver_readback)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return int(args.func(args))
    except (OSError, WorkflowError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

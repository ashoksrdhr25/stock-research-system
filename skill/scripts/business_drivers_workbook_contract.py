#!/usr/bin/env python3
"""Expose the authoritative Python Driver-workbook preflight to other runtimes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from business_drivers import derive_economic_model_sha256
from workbook_model import validate_and_evaluate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    try:
        model = json.loads(args.model.read_text(encoding="utf-8"))
        if not isinstance(model, dict):
            raise ValueError("model must be a JSON object")
        errors, values = validate_and_evaluate(model.get("workbookModel"), model)
        economic_hash = derive_economic_model_sha256(model)
        declared = model.get("economicModelSha256") or model.get("modelSha256")
        if model.get("modelSha256") != economic_hash or declared != economic_hash:
            errors.append("economic model hash does not recalculate")
        result = {
            "schemaVersion": "business-drivers-workbook-preflight-v1",
            "ok": not errors,
            "economicModelSha256": economic_hash,
            "evaluatedNodeValues": values,
            "errors": errors,
        }
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        result = {
            "schemaVersion": "business-drivers-workbook-preflight-v1",
            "ok": False,
            "errors": [str(exc)],
        }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Validate a ContextPacketV1 without retaining source transcript text."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


REQUIRED_TOP = {
    "schemaVersion",
    "metadata",
    "framing",
    "eras",
    "businessMachine",
    "powerFormation",
    "mistakesAndCounterfactuals",
    "currentChapter",
    "unresolvedQuestions",
    "claims",
    "proposedBridges",
    "sources",
    "quality",
}
CLAIM_CLASSES = {
    "structural_tailwind",
    "company_capability",
    "constraint",
    "historical_analogue",
    "regime_change",
}
EPISTEMIC = {"observed", "inferred", "hypothesis"}
DIRECTIONS = {"supports", "challenges", "conditional"}
CONFIDENCE = {"high", "medium", "low"}
BRIDGE_STATUS = {"supporting_only", "proposed"}
MODEL_TARGETS = {
    "scenario_probability",
    "revenue_growth",
    "ebitda_margin",
    "ev_ebitda_multiple",
    "diluted_shares",
    "scenario_note",
}
MEMO_TARGETS = {"thesis", "catalyst", "risk", "invalidation", "way_to_be_wrong"}
FORBIDDEN_KEY = re.compile(r"(full_?transcript|transcript_?body|transcript_?text|raw_?transcript)", re.I)
FORBIDDEN_TEXT = [
    re.compile(r"/Users/", re.I),
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
]
TECHNICAL_TERMS = re.compile(
    r"support|resistance|moving_average|dma|rsi|volume|atr|wave|stop_level|chart|ohlcv|trend",
    re.I,
)


def add(errors: list[str], condition: bool, message: str) -> None:
    if not condition:
        errors.append(message)


def walk(value: Any, path: str = "$"):
    yield path, value
    if isinstance(value, dict):
        for key, item in value.items():
            yield from walk(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from walk(item, f"{path}[{index}]")


def validate(packet: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    add(errors, REQUIRED_TOP <= set(packet), f"missing top-level fields: {sorted(REQUIRED_TOP - set(packet))}")
    add(errors, packet.get("schemaVersion") == "context-packet-v1", "schemaVersion must be context-packet-v1")

    metadata = packet.get("metadata", {})
    add(errors, isinstance(metadata, dict), "metadata must be an object")
    if not isinstance(metadata, dict):
        metadata = {}
    for field in ["ticker", "company", "asOfDate", "generatedAt", "scope", "decisionQuestion", "horizon"]:
        add(errors, bool(metadata.get(field)), f"metadata.{field} is required")
    add(errors, metadata.get("scope") in {"full", "limited_history"}, "metadata.scope must be full or limited_history")

    framing = packet.get("framing", {})
    add(errors, isinstance(framing, dict), "framing must be an object")
    if not isinstance(framing, dict):
        framing = {}
    for field in ["centralQuestion", "oneSentenceArc", "whyNow", "readerPrerequisites"]:
        add(errors, field in framing and framing.get(field) not in (None, ""), f"framing.{field} is required")
    add(
        errors,
        isinstance(framing.get("readerPrerequisites"), list) and bool(framing.get("readerPrerequisites")),
        "framing.readerPrerequisites must be a non-empty array",
    )

    sources = packet.get("sources", [])
    source_ids: set[str] = set()
    add(errors, isinstance(sources, list), "sources must be an array")
    for index, source in enumerate(sources if isinstance(sources, list) else []):
        add(errors, isinstance(source, dict), f"sources[{index}] must be an object")
        if not isinstance(source, dict):
            continue
        sid = source.get("id")
        add(errors, bool(sid), f"sources[{index}].id is required")
        if sid:
            add(errors, sid not in source_ids, f"duplicate source id: {sid}")
            source_ids.add(sid)
        for field in ["date", "type", "name", "url", "use", "confidence"]:
            add(errors, bool(source.get(field)), f"sources[{index}].{field} is required")
        if source.get("url"):
            add(errors, str(source["url"]).startswith("https://"), f"sources[{index}].url must use https")

    used_source_ids: list[tuple[str, str]] = []
    for path, value in walk(packet):
        if path.endswith(".sourceIds") or path.endswith(".primarySourceIds"):
            add(errors, isinstance(value, list), f"{path} must be an array")
            if isinstance(value, list):
                used_source_ids.extend((path, str(item)) for item in value)
    for path, sid in used_source_ids:
        add(errors, sid in source_ids, f"{path} references missing source id {sid}")

    eras = packet.get("eras", [])
    add(errors, isinstance(eras, list), "eras must be an array")
    minimum_eras = 4 if metadata.get("scope") == "full" else 1
    add(errors, isinstance(eras, list) and len(eras) >= minimum_eras, f"eras must contain at least {minimum_eras} rows")
    era_ids: set[str] = set()
    for index, era in enumerate(eras if isinstance(eras, list) else []):
        add(errors, isinstance(era, dict), f"eras[{index}] must be an object")
        if not isinstance(era, dict):
            continue
        for field in ["id", "order", "period", "title", "tension", "decision", "consequence", "capabilityBuilt", "legacyToday", "investmentReadThrough", "sourceIds", "narrativeBlocks"]:
            add(errors, field in era and era.get(field) not in (None, ""), f"eras[{index}].{field} is required")
        if era.get("id"):
            add(errors, era["id"] not in era_ids, f"duplicate era id: {era['id']}")
            era_ids.add(era["id"])
        for block_index, block in enumerate(era.get("narrativeBlocks", [])):
            add(errors, isinstance(block, dict), f"eras[{index}].narrativeBlocks[{block_index}] must be an object")
            if not isinstance(block, dict):
                continue
            add(errors, block.get("kind") in {"fact", "interpretation", "open_question"}, f"eras[{index}].narrativeBlocks[{block_index}].kind invalid")
            add(errors, bool(block.get("text")), f"eras[{index}].narrativeBlocks[{block_index}].text is required")
            add(errors, isinstance(block.get("sourceIds"), list), f"eras[{index}].narrativeBlocks[{block_index}].sourceIds must be an array")

    machine = packet.get("businessMachine", {})
    add(errors, isinstance(machine, dict), "businessMachine must be an object")
    if not isinstance(machine, dict):
        machine = {}
    for field in ["customerPromise", "valueChainPosition", "revenueEngine", "costEngine", "reinvestmentLoop", "bottlenecks", "stakeholderIncentives", "sourceIds"]:
        add(errors, field in machine and machine.get(field) not in (None, ""), f"businessMachine.{field} is required")

    powers = packet.get("powerFormation", [])
    add(errors, isinstance(powers, list) and bool(powers), "powerFormation must be a non-empty array")
    power_ids: set[str] = set()
    for index, row in enumerate(powers if isinstance(powers, list) else []):
        add(errors, isinstance(row, dict), f"powerFormation[{index}] must be an object")
        if not isinstance(row, dict):
            continue
        for field in ["id", "capabilityOrConstraint", "formedInEra", "mechanism", "evidence", "erosionRisk", "sourceIds", "confidence"]:
            add(errors, field in row and row.get(field) not in (None, ""), f"powerFormation[{index}].{field} is required")
        if row.get("id"):
            add(errors, row["id"] not in power_ids, f"duplicate power id: {row['id']}")
            power_ids.add(row["id"])
        add(errors, row.get("formedInEra") in era_ids, f"powerFormation[{index}].formedInEra does not resolve")
        add(errors, row.get("confidence") in CONFIDENCE, f"powerFormation[{index}].confidence invalid")

    mistakes = packet.get("mistakesAndCounterfactuals", [])
    add(errors, isinstance(mistakes, list) and bool(mistakes), "mistakesAndCounterfactuals must be a non-empty array")
    mistake_ids: set[str] = set()
    for index, row in enumerate(mistakes if isinstance(mistakes, list) else []):
        add(errors, isinstance(row, dict), f"mistakesAndCounterfactuals[{index}] must be an object")
        if not isinstance(row, dict):
            continue
        for field in ["id", "event", "actualChoice", "alternative", "consequence", "lesson", "sourceIds", "confidence"]:
            add(errors, field in row and row.get(field) not in (None, ""), f"mistakesAndCounterfactuals[{index}].{field} is required")
        if row.get("id"):
            add(errors, row["id"] not in mistake_ids, f"duplicate mistake id: {row['id']}")
            mistake_ids.add(row["id"])
        add(errors, row.get("confidence") in CONFIDENCE, f"mistakesAndCounterfactuals[{index}].confidence invalid")

    current = packet.get("currentChapter", {})
    add(errors, isinstance(current, dict), "currentChapter must be an object")
    for field in ["title", "whatIsNew", "whatRhymes", "evidenceWindow", "sourceIds", "confidence"]:
        add(errors, isinstance(current, dict) and field in current and current.get(field) not in (None, ""), f"currentChapter.{field} is required")
    add(errors, isinstance(current, dict) and current.get("confidence") in CONFIDENCE, "currentChapter.confidence invalid")

    unresolved = packet.get("unresolvedQuestions", [])
    add(errors, isinstance(unresolved, list) and bool(unresolved), "unresolvedQuestions must be a non-empty array")

    claims = packet.get("claims", [])
    claim_by_id: dict[str, dict[str, Any]] = {}
    add(errors, isinstance(claims, list) and bool(claims), "claims must be a non-empty array")
    for index, claim in enumerate(claims if isinstance(claims, list) else []):
        add(errors, isinstance(claim, dict), f"claims[{index}] must be an object")
        if not isinstance(claim, dict):
            continue
        cid = claim.get("claimId")
        add(errors, bool(cid), f"claims[{index}].claimId is required")
        if cid:
            add(errors, cid not in claim_by_id, f"duplicate claim id: {cid}")
            claim_by_id[cid] = claim
        add(errors, bool(claim.get("claim")), f"claims[{index}].claim is required")
        add(errors, claim.get("class") in CLAIM_CLASSES, f"claims[{index}].class invalid")
        add(errors, claim.get("epistemicStatus") in EPISTEMIC, f"claims[{index}].epistemicStatus invalid")
        add(errors, claim.get("direction") in DIRECTIONS, f"claims[{index}].direction invalid")
        add(errors, claim.get("confidence") in CONFIDENCE, f"claims[{index}].confidence invalid")
        for field in ["horizon", "sourceIds", "primarySourceIds", "counterEvidence", "falsifier", "reviewTrigger"]:
            add(errors, field in claim and claim.get(field) not in (None, ""), f"claims[{index}].{field} is required")

    bridges = packet.get("proposedBridges", [])
    bridge_ids: set[str] = set()
    targets_by_claim: dict[str, list[dict[str, Any]]] = {}
    add(errors, isinstance(bridges, list), "proposedBridges must be an array")
    for index, bridge in enumerate(bridges if isinstance(bridges, list) else []):
        add(errors, isinstance(bridge, dict), f"proposedBridges[{index}] must be an object")
        if not isinstance(bridge, dict):
            continue
        bid = bridge.get("bridgeId")
        add(errors, bool(bid), f"proposedBridges[{index}].bridgeId is required")
        if bid:
            add(errors, bid not in bridge_ids, f"duplicate bridge id: {bid}")
            bridge_ids.add(bid)
        cid = bridge.get("claimId")
        add(errors, cid in claim_by_id, f"proposedBridges[{index}].claimId does not resolve")
        destination = bridge.get("destination")
        target = bridge.get("target")
        add(errors, destination in {"model", "memo"}, f"proposedBridges[{index}].destination invalid")
        allowed = MODEL_TARGETS if destination == "model" else MEMO_TARGETS
        add(errors, target in allowed, f"proposedBridges[{index}].target invalid for {destination}")
        add(errors, not TECHNICAL_TERMS.search(str(target or "")), f"proposedBridges[{index}] targets a forbidden technical field")
        add(errors, bridge.get("status") in BRIDGE_STATUS, f"proposedBridges[{index}].status must be supporting_only or proposed")
        add(errors, bridge.get("confidence") in CONFIDENCE, f"proposedBridges[{index}].confidence invalid")
        for field in ["scenario", "baselineValue", "proposedValue", "unit", "mechanism", "rationale", "counterEvidence", "falsifier", "doubleCountGroup", "lastReviewed"]:
            add(errors, field in bridge, f"proposedBridges[{index}].{field} is required")
        if cid in claim_by_id:
            add(errors, bool(claim_by_id[cid].get("primarySourceIds")), f"proposed bridge claim {cid} lacks primarySourceIds")
        targets_by_claim.setdefault(str(cid), []).append(bridge)

    for cid, rows in targets_by_claim.items():
        if len(rows) > 1:
            groups = {row.get("doubleCountGroup") for row in rows}
            add(errors, None not in groups and "" not in groups and len(groups) == 1, f"claim {cid} affects multiple targets without one shared doubleCountGroup")
            add(errors, all("double count" in str(row.get("rationale", "")).lower() or "non-dup" in str(row.get("rationale", "")).lower() for row in rows), f"claim {cid} multi-target rationale must address double counting")

    for path, value in walk(packet):
        key = path.rsplit(".", 1)[-1]
        add(errors, not FORBIDDEN_KEY.search(key), f"forbidden transcript field at {path}")
        if isinstance(value, str):
            for pattern in FORBIDDEN_TEXT:
                add(errors, not pattern.search(value), f"privacy-sensitive text at {path}")
            for quoted in re.findall(r"[\"“]([^\"”]{1,500})[\"”]", value):
                add(errors, len(quoted.split()) <= 25, f"possible quote over 25 words at {path}")

    quality = packet.get("quality", {})
    add(errors, isinstance(quality, dict), "quality must be an object")
    if not isinstance(quality, dict):
        quality = {}
    for field in ["dataQuality", "sourceCoverage", "knownLimitations", "validatorVersion"]:
        add(errors, field in quality and quality.get(field) not in (None, ""), f"quality.{field} is required")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("packet", type=Path)
    args = parser.parse_args()
    try:
        packet = json.loads(args.packet.read_text(encoding="utf-8"))
    except Exception as exc:  # pragma: no cover - CLI error surface
        print(f"ERROR: could not read JSON: {exc}", file=sys.stderr)
        return 2
    if not isinstance(packet, dict):
        print("ERROR: packet root must be an object", file=sys.stderr)
        return 2
    errors = validate(packet)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        print(f"FAIL: {len(errors)} validation error(s)")
        return 1
    print("OK: valid ContextPacketV1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

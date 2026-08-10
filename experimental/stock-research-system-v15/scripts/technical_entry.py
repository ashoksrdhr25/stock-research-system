#!/usr/bin/env python3
"""Build a deterministic technical-entry packet from frozen daily OHLCV.

The implementation uses only ticker OHLCV.  It deliberately excludes company
history, valuation, narrative judgment, and portfolio state.  JSON row arrays,
the qualification fixture ``{"rows": [...]}`` wrapper, common nested wrappers,
Yahoo chart payloads, and CSV inputs are accepted.  Every wrapper normalizes to
the same canonical row bytes before the input hash is calculated.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from decision_policy import TECHNICAL_POSTURES


METHOD_VERSION = "technical-entry-v1"
ATR_PERIOD = 14
RSI_PERIOD = 14
MA_PERIODS = (20, 50, 200)
SUPPORT_LOOKBACK = 126
PIVOT_WINDOW = 3
BUY_RANGE_ATR_MULTIPLE = 0.5
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
TECHNICAL_HASH_FIELDS = (
    "methodVersion",
    "inputSha256",
    "asOfDate",
    "currentPrice",
    "indicatorInputs",
    "indicators",
    "supportAnchor",
    "nearestSupport",
    "nearestResistance",
    "buyRange",
    "posture",
    "sourceIds",
    "rowCount",
    "firstDate",
    "lastDate",
)


class TechnicalEntryError(ValueError):
    """Raised when frozen OHLCV cannot support a deterministic technical read."""


def _canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _finite(value: Any, path: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise TechnicalEntryError(f"{path} must be numeric") from exc
    if not math.isfinite(number):
        raise TechnicalEntryError(f"{path} must be finite")
    return number


def _normalized_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _extract_yahoo_rows(value: Mapping[str, Any]) -> list[dict[str, Any]] | None:
    chart = value.get("chart")
    if not isinstance(chart, Mapping):
        return None
    results = chart.get("result")
    if not isinstance(results, list) or not results or not isinstance(results[0], Mapping):
        return None
    result = results[0]
    timestamps = result.get("timestamp")
    indicators = result.get("indicators")
    quotes = indicators.get("quote") if isinstance(indicators, Mapping) else None
    adjusted_rows = indicators.get("adjclose") if isinstance(indicators, Mapping) else None
    if not isinstance(timestamps, list) or not isinstance(quotes, list) or not quotes:
        return None
    quote = quotes[0] if isinstance(quotes[0], Mapping) else None
    if quote is None:
        return None
    adjusted = []
    if isinstance(adjusted_rows, list) and adjusted_rows and isinstance(adjusted_rows[0], Mapping):
        adjusted = adjusted_rows[0].get("adjclose") or []
    fields = {name: quote.get(name) for name in ("open", "high", "low", "close", "volume")}
    if any(not isinstance(values, list) or len(values) != len(timestamps) for values in fields.values()):
        return None
    rows: list[dict[str, Any]] = []
    for index, timestamp in enumerate(timestamps):
        close = fields["close"][index]
        rows.append(
            {
                "date": datetime.fromtimestamp(int(timestamp), tz=timezone.utc).date().isoformat(),
                "open": fields["open"][index],
                "high": fields["high"][index],
                "low": fields["low"][index],
                "close": close,
                "adjustedClose": adjusted[index] if len(adjusted) == len(timestamps) else close,
                "volume": fields["volume"][index],
            }
        )
    return rows


def extract_ohlcv_rows(value: Any, *, symbol: str | None = None) -> list[Mapping[str, Any]]:
    """Extract a row array from supported public fixture/container shapes."""

    if isinstance(value, list) and all(isinstance(row, Mapping) for row in value):
        return value
    if not isinstance(value, Mapping):
        raise TechnicalEntryError("OHLCV input must be a row array or object wrapper")
    yahoo_rows = _extract_yahoo_rows(value)
    if yahoo_rows is not None:
        return yahoo_rows
    rows = value.get("rows")
    if isinstance(rows, list) and all(isinstance(row, Mapping) for row in rows):
        return rows
    for key in ("data", "ohlcv", "prices", "historical"):
        nested = value.get(key)
        if isinstance(nested, (list, Mapping)):
            try:
                return extract_ohlcv_rows(nested, symbol=symbol)
            except TechnicalEntryError:
                pass
    series = value.get("series")
    if isinstance(series, list):
        candidates = [row for row in series if isinstance(row, Mapping)]
        if symbol:
            matching = [row for row in candidates if str(row.get("symbol", "")).upper() == symbol.upper()]
            if matching:
                candidates = matching
        security = [row for row in candidates if row.get("role") == "security"]
        if security:
            candidates = security
        successful: list[list[Mapping[str, Any]]] = []
        for candidate in candidates:
            try:
                successful.append(extract_ohlcv_rows(candidate, symbol=symbol))
            except TechnicalEntryError:
                continue
        if len(successful) == 1:
            return successful[0]
        if len(successful) > 1:
            raise TechnicalEntryError("OHLCV series wrapper is ambiguous; provide --symbol")
    raise TechnicalEntryError("OHLCV object contains no supported rows wrapper")


def _row_value(row: Mapping[str, Any], field: str, index: int) -> Any:
    aliases = {
        "date": ("date", "datetime", "timestamp"),
        "open": ("open",),
        "high": ("high",),
        "low": ("low",),
        "close": ("close",),
        "adjustedClose": ("adjustedclose", "adjclose"),
        "volume": ("volume",),
    }
    by_key = {_normalized_key(key): value for key, value in row.items()}
    for alias in aliases[field]:
        if alias in by_key:
            return by_key[alias]
    if field == "adjustedClose" and "close" in by_key:
        return by_key["close"]
    raise TechnicalEntryError(f"rows[{index}] lacks {field}")


def normalize_ohlcv_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    as_of_date: str | None = None,
) -> list[dict[str, Any]]:
    """Validate and sort daily rows without rounding any numeric input."""

    normalized: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        raw_date = _row_value(row, "date", index)
        try:
            if isinstance(raw_date, (int, float)) and not isinstance(raw_date, bool):
                row_date = datetime.fromtimestamp(int(raw_date), tz=timezone.utc).date().isoformat()
            else:
                row_date = date.fromisoformat(str(raw_date)[:10]).isoformat()
        except (TypeError, ValueError, OSError) as exc:
            raise TechnicalEntryError(f"rows[{index}].date must be an ISO date") from exc
        values = {
            field: _finite(_row_value(row, field, index), f"rows[{index}].{field}")
            for field in ("open", "high", "low", "close", "adjustedClose", "volume")
        }
        if min(values["open"], values["high"], values["low"], values["close"], values["adjustedClose"]) <= 0:
            raise TechnicalEntryError(f"rows[{index}] prices must be positive")
        if values["volume"] < 0:
            raise TechnicalEntryError(f"rows[{index}].volume cannot be negative")
        if values["high"] < max(values["open"], values["low"], values["close"]):
            raise TechnicalEntryError(f"rows[{index}].high is inconsistent")
        if values["low"] > min(values["open"], values["high"], values["close"]):
            raise TechnicalEntryError(f"rows[{index}].low is inconsistent")
        normalized.append({"date": row_date, **values})
    normalized.sort(key=lambda row: row["date"])
    dates = [row["date"] for row in normalized]
    if len(dates) != len(set(dates)):
        raise TechnicalEntryError("OHLCV rows contain duplicate dates")
    if not normalized:
        raise TechnicalEntryError("OHLCV rows are empty")
    if as_of_date is not None:
        try:
            expected = date.fromisoformat(as_of_date).isoformat()
        except ValueError as exc:
            raise TechnicalEntryError("asOfDate must be an ISO date") from exc
        future = [row["date"] for row in normalized if row["date"] > expected]
        if future:
            raise TechnicalEntryError("OHLCV input contains post-as-of observations")
        if normalized[-1]["date"] != expected:
            raise TechnicalEntryError(
                f"last OHLCV date {normalized[-1]['date']} does not match asOfDate {expected}"
            )
    return normalized


def load_ohlcv_rows(
    path: str | Path,
    *,
    symbol: str | None = None,
    as_of_date: str | None = None,
) -> list[dict[str, Any]]:
    """Load CSV or JSON OHLCV and return canonical daily rows."""

    source = Path(path)
    if source.suffix.lower() == ".csv":
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            extracted: Sequence[Mapping[str, Any]] = list(csv.DictReader(handle))
    else:
        extracted = extract_ohlcv_rows(json.loads(source.read_text(encoding="utf-8")), symbol=symbol)
    return normalize_ohlcv_rows(extracted, as_of_date=as_of_date)


def _sma(closes: Sequence[float], period: int) -> float:
    if len(closes) < period:
        raise TechnicalEntryError(f"at least {period} closes are required")
    return math.fsum(closes[-period:]) / period


def _atr(rows: Sequence[Mapping[str, Any]], period: int) -> float:
    if len(rows) < period:
        raise TechnicalEntryError(f"at least {period} OHLCV rows are required for ATR")
    true_ranges: list[float] = []
    previous_close: float | None = None
    for row in rows:
        high, low, close = float(row["high"]), float(row["low"]), float(row["close"])
        true_range = high - low if previous_close is None else max(
            high - low, abs(high - previous_close), abs(low - previous_close)
        )
        true_ranges.append(true_range)
        previous_close = close
    value = math.fsum(true_ranges[:period]) / period
    for true_range in true_ranges[period:]:
        value = ((period - 1) * value + true_range) / period
    return value


def _rsi(closes: Sequence[float], period: int) -> float:
    if len(closes) < period + 1:
        raise TechnicalEntryError(f"at least {period + 1} closes are required for RSI")
    changes = [closes[index] - closes[index - 1] for index in range(1, len(closes))]
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    average_gain = math.fsum(gains[:period]) / period
    average_loss = math.fsum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:]):
        average_gain = ((period - 1) * average_gain + gain) / period
        average_loss = ((period - 1) * average_loss + loss) / period
    if average_gain == 0 and average_loss == 0:
        return 50.0
    if average_loss == 0:
        return 100.0
    relative_strength = average_gain / average_loss
    return 100.0 - 100.0 / (1.0 + relative_strength)


def _pivot_candidates(
    rows: Sequence[Mapping[str, Any]], *, field: str, lookback: int, window: int
) -> list[dict[str, Any]]:
    start = max(window, len(rows) - lookback)
    end = len(rows) - window
    candidates: list[dict[str, Any]] = []
    for index in range(start, end):
        value = float(rows[index][field])
        neighbors = [float(rows[position][field]) for position in range(index - window, index + window + 1)]
        is_pivot = value == (min(neighbors) if field == "low" else max(neighbors))
        is_distinct = any(neighbor != value for neighbor in neighbors)
        if is_pivot and is_distinct:
            candidates.append(
                {
                    "kind": "pivot_low" if field == "low" else "pivot_high",
                    "price": value,
                    "date": rows[index]["date"],
                    "priority": 5,
                }
            )
    return candidates


def _support_anchor(
    rows: Sequence[Mapping[str, Any]], current: float, moving_averages: Mapping[str, float]
) -> dict[str, Any]:
    candidates = _pivot_candidates(rows, field="low", lookback=SUPPORT_LOOKBACK, window=PIVOT_WINDOW)
    period_by_name = {"sma20": 20, "sma50": 50, "sma200": 200}
    for name, price in moving_averages.items():
        candidates.append({"kind": name, "price": price, "date": None, "priority": 4 - period_by_name[name] / 1000})
    recent_start = max(0, len(rows) - 20)
    recent_index = min(
        range(recent_start, len(rows)),
        key=lambda index: (float(rows[index]["low"]), -index),
    )
    candidates.append(
        {
            "kind": "range_low_20",
            "price": float(rows[recent_index]["low"]),
            "date": rows[recent_index]["date"],
            "priority": 1,
        }
    )
    eligible = [candidate for candidate in candidates if 0 < float(candidate["price"]) <= current]
    if not eligible:
        raise TechnicalEntryError("no deterministic support candidate is below current price")
    chosen = max(
        eligible,
        key=lambda candidate: (
            float(candidate["price"]),
            float(candidate["priority"]),
            str(candidate.get("date") or ""),
        ),
    )
    return {key: chosen[key] for key in ("kind", "price", "date")}


def _nearest_resistance(
    rows: Sequence[Mapping[str, Any]], current: float, moving_averages: Mapping[str, float], atr: float
) -> float:
    candidates = _pivot_candidates(rows, field="high", lookback=SUPPORT_LOOKBACK, window=PIVOT_WINDOW)
    prices = [float(candidate["price"]) for candidate in candidates]
    prices.extend(float(value) for value in moving_averages.values())
    prices.append(max(float(row["high"]) for row in rows[-20:]))
    eligible = [price for price in prices if price >= current]
    return min(eligible) if eligible else current + 2.0 * atr


def derive_technical_posture(technical: Mapping[str, Any]) -> str:
    """Derive the controlled entry posture from deterministic technical fields."""

    current = _finite(technical.get("currentPrice"), "technical.currentPrice")
    indicators = technical.get("indicators")
    if not isinstance(indicators, Mapping):
        raise TechnicalEntryError("technical.indicators must be an object")
    rsi = _finite(indicators.get("rsi14"), "technical.indicators.rsi14")
    sma50 = _finite(indicators.get("sma50"), "technical.indicators.sma50")
    sma200 = _finite(indicators.get("sma200"), "technical.indicators.sma200")
    buy_range = technical.get("buyRange")
    if not isinstance(buy_range, list) or len(buy_range) != 2:
        raise TechnicalEntryError("technical.buyRange must contain two values")
    lower = _finite(buy_range[0], "technical.buyRange[0]")
    upper = _finite(buy_range[1], "technical.buyRange[1]")
    if current < sma200 and sma50 < sma200 and rsi < 40.0:
        return "no_technical_entry"
    if current < sma50:
        return "wait_for_reclaim"
    if lower <= current <= upper and rsi <= 70.0:
        return "entry_supported"
    return "wait_for_retest"


def technical_signature_payload(technical: Mapping[str, Any]) -> dict[str, Any]:
    """Return the exact non-self-referential payload bound by technicalSha256."""

    missing = [field for field in TECHNICAL_HASH_FIELDS if field not in technical]
    if missing:
        raise TechnicalEntryError(f"technical hash payload lacks fields: {missing}")
    return {field: technical[field] for field in TECHNICAL_HASH_FIELDS}


def derive_technical_sha256(technical: Mapping[str, Any]) -> str:
    """Hash the controlled technical payload, excluding ``technicalSha256`` itself."""

    return hashlib.sha256(_canonical_json_bytes(technical_signature_payload(technical))).hexdigest()


def build_technical_entry(
    rows: Sequence[Mapping[str, Any]],
    *,
    as_of_date: str | None = None,
    source_ids: Sequence[str],
) -> dict[str, Any]:
    """Compute the full-precision deterministic technical-entry object."""

    normalized = normalize_ohlcv_rows(rows, as_of_date=as_of_date)
    if len(normalized) < max(MA_PERIODS):
        raise TechnicalEntryError(f"at least {max(MA_PERIODS)} daily rows are required")
    if not source_ids or not all(isinstance(value, str) and value for value in source_ids):
        raise TechnicalEntryError("source_ids must contain at least one source ID")
    if len(source_ids) != len(set(source_ids)):
        raise TechnicalEntryError("source_ids cannot contain duplicates")
    normalized_source_ids = sorted(source_ids)
    closes = [float(row["close"]) for row in normalized]
    moving_averages = {f"sma{period}": _sma(closes, period) for period in MA_PERIODS}
    atr = _atr(normalized, ATR_PERIOD)
    rsi = _rsi(closes, RSI_PERIOD)
    current = closes[-1]
    support = _support_anchor(normalized, current, moving_averages)
    lower = max(0.0, float(support["price"]) - BUY_RANGE_ATR_MULTIPLE * atr)
    upper = float(support["price"]) + BUY_RANGE_ATR_MULTIPLE * atr
    input_hash = hashlib.sha256(_canonical_json_bytes({"rows": normalized})).hexdigest()
    technical: dict[str, Any] = {
        "methodVersion": METHOD_VERSION,
        "inputSha256": input_hash,
        "asOfDate": normalized[-1]["date"],
        "currentPrice": current,
        "indicatorInputs": {
            "atrPeriod": ATR_PERIOD,
            "rsiPeriod": RSI_PERIOD,
            "movingAveragePeriods": list(MA_PERIODS),
            "supportLookback": SUPPORT_LOOKBACK,
            "pivotWindow": PIVOT_WINDOW,
            "buyRangeAtrMultiple": BUY_RANGE_ATR_MULTIPLE,
        },
        "indicators": {
            "atr14": atr,
            "rsi14": rsi,
            **moving_averages,
        },
        "supportAnchor": support,
        "nearestSupport": float(support["price"]),
        "nearestResistance": _nearest_resistance(normalized, current, moving_averages, atr),
        "buyRange": [lower, upper],
        "posture": "",
        "sourceIds": normalized_source_ids,
        "rowCount": len(normalized),
        "firstDate": normalized[0]["date"],
        "lastDate": normalized[-1]["date"],
    }
    technical["posture"] = derive_technical_posture(technical)
    technical["technicalSha256"] = derive_technical_sha256(technical)
    return technical


def _close(left: Any, right: Any, tolerance: float = 1e-12) -> bool:
    try:
        return math.isclose(float(left), float(right), rel_tol=tolerance, abs_tol=tolerance)
    except (TypeError, ValueError):
        return False


def validate_technical_entry(technical: Any) -> list[str]:
    """Recompute the deterministic invariants of a canonical technical object."""

    errors: list[str] = []
    if not isinstance(technical, Mapping):
        return ["technicalSetup must be an object"]

    def add(condition: bool, message: str) -> None:
        if not condition:
            errors.append(message)

    add(technical.get("methodVersion") == METHOD_VERSION, f"technical methodVersion must be {METHOD_VERSION}")
    add(isinstance(technical.get("inputSha256"), str) and bool(HEX64_RE.fullmatch(str(technical.get("inputSha256", "")))), "technical inputSha256 is invalid")
    add(isinstance(technical.get("rowCount"), int) and not isinstance(technical.get("rowCount"), bool) and technical.get("rowCount", 0) >= max(MA_PERIODS), "technical rowCount must be at least 200")
    parsed_dates: dict[str, date] = {}
    for field in ("firstDate", "lastDate", "asOfDate"):
        try:
            parsed_dates[field] = date.fromisoformat(str(technical.get(field)))
        except ValueError:
            errors.append(f"technical {field} must be an ISO date")
    if set(parsed_dates) == {"firstDate", "lastDate", "asOfDate"}:
        add(parsed_dates["firstDate"] <= parsed_dates["lastDate"], "technical firstDate follows lastDate")
        add(parsed_dates["asOfDate"] == parsed_dates["lastDate"], "technical asOfDate differs from lastDate")
    inputs = technical.get("indicatorInputs")
    expected_inputs = {
        "atrPeriod": ATR_PERIOD,
        "rsiPeriod": RSI_PERIOD,
        "movingAveragePeriods": list(MA_PERIODS),
        "supportLookback": SUPPORT_LOOKBACK,
        "pivotWindow": PIVOT_WINDOW,
        "buyRangeAtrMultiple": BUY_RANGE_ATR_MULTIPLE,
    }
    add(isinstance(inputs, Mapping) and dict(inputs) == expected_inputs, "technical indicatorInputs differ from method contract")
    indicators = technical.get("indicators")
    add(isinstance(indicators, Mapping), "technical indicators must be an object")
    if isinstance(indicators, Mapping):
        for field in ("atr14", "rsi14", "sma20", "sma50", "sma200"):
            try:
                value = _finite(indicators.get(field), f"technical.indicators.{field}")
                add(value >= 0, f"technical indicator {field} cannot be negative")
            except TechnicalEntryError as exc:
                errors.append(str(exc))
        if _close(indicators.get("rsi14"), indicators.get("rsi14")):
            add(0 <= float(indicators["rsi14"]) <= 100, "technical RSI must be between zero and 100")
    anchor = technical.get("supportAnchor")
    add(isinstance(anchor, Mapping), "technical supportAnchor must be an object")
    current = technical.get("currentPrice")
    if isinstance(anchor, Mapping):
        add(anchor.get("kind") in {"pivot_low", "sma20", "sma50", "sma200", "range_low_20"}, "technical supportAnchor.kind is invalid")
        add(_close(anchor.get("price"), technical.get("nearestSupport")), "technical nearestSupport differs from supportAnchor")
        add(_close(anchor.get("price"), anchor.get("price")) and _close(current, current), "technical support/current price is invalid")
        if _close(anchor.get("price"), anchor.get("price")) and _close(current, current):
            add(float(anchor["price"]) <= float(current), "technical supportAnchor exceeds current price")
    if _close(technical.get("nearestResistance"), technical.get("nearestResistance")) and _close(current, current):
        add(float(technical["nearestResistance"]) >= float(current), "technical nearestResistance is below current price")
    buy_range = technical.get("buyRange")
    if isinstance(buy_range, list) and len(buy_range) == 2 and isinstance(indicators, Mapping) and isinstance(anchor, Mapping):
        atr = indicators.get("atr14")
        if _close(atr, atr) and _close(anchor.get("price"), anchor.get("price")):
            expected_lower = max(0.0, float(anchor["price"]) - BUY_RANGE_ATR_MULTIPLE * float(atr))
            expected_upper = float(anchor["price"]) + BUY_RANGE_ATR_MULTIPLE * float(atr)
            add(_close(buy_range[0], expected_lower) and _close(buy_range[1], expected_upper), "technical buyRange does not derive from supportAnchor and ATR")
    else:
        errors.append("technical buyRange must contain two values")
    try:
        expected_posture = derive_technical_posture(technical)
        add(technical.get("posture") in TECHNICAL_POSTURES, "technical posture is not controlled")
        add(technical.get("posture") == expected_posture, "technical posture does not recalculate")
    except TechnicalEntryError as exc:
        errors.append(str(exc))
    source_ids = technical.get("sourceIds")
    add(isinstance(source_ids, list) and bool(source_ids), "technical sourceIds must be non-empty")
    if isinstance(source_ids, list):
        add(all(isinstance(value, str) and bool(value) for value in source_ids), "technical sourceIds must contain strings")
        add(len(source_ids) == len(set(source_ids)), "technical sourceIds contain duplicates")
    try:
        expected_hash = derive_technical_sha256(technical)
        add(technical.get("technicalSha256") == expected_hash, "technicalSha256 does not match deterministic payload")
    except (TechnicalEntryError, TypeError, ValueError) as exc:
        errors.append(str(exc))
    return errors


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


__all__ = [
    "METHOD_VERSION",
    "TECHNICAL_HASH_FIELDS",
    "TechnicalEntryError",
    "build_technical_entry",
    "derive_technical_posture",
    "derive_technical_sha256",
    "extract_ohlcv_rows",
    "load_ohlcv_rows",
    "normalize_ohlcv_rows",
    "technical_signature_payload",
    "validate_technical_entry",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--source-id", action="append", required=True)
    parser.add_argument("--symbol")
    args = parser.parse_args()
    try:
        rows = load_ohlcv_rows(args.input, symbol=args.symbol, as_of_date=args.as_of)
        result = build_technical_entry(rows, as_of_date=args.as_of, source_ids=args.source_id)
        errors = validate_technical_entry(result)
        if errors:
            raise TechnicalEntryError("; ".join(errors))
        _write_json(args.output, result)
        print(json.dumps({"ok": True, "output": str(args.output), "technicalSha256": result["technicalSha256"]}))
        return 0
    except (OSError, json.JSONDecodeError, TechnicalEntryError) as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

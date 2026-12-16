#!/usr/bin/env python3
"""Join a completed prospective evaluation with aligned futures prices.

This does not create predictions. It only creates the simulator input after
strict provenance and timestamp checks pass.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path


REQUIRED_FORWARD = {"timestamp", "open", "high", "low", "close"}
REQUIRED_FUTURES = {"timestamp", "open", "close"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is not None:
        raise ValueError("timestamps must be UTC-naive")
    return parsed


def read_csv(path: Path, required: set[str]) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or not required <= set(rows[0]):
        raise ValueError(f"{path.name} has missing required columns")
    previous = None
    for row in rows:
        for key in required - {"timestamp"}:
            value = float(row[key])
            if not math.isfinite(value) or value <= 0:
                raise ValueError("prices must be finite and positive")
        if "high" in required and not (
            float(row["low"]) <= float(row["open"]) <= float(row["high"])
            and float(row["low"]) <= float(row["close"]) <= float(row["high"])
        ):
            raise ValueError("invalid OHLC bounds")
        current = timestamp(row["timestamp"])
        if previous is not None and current <= previous:
            raise ValueError(f"{path.name} timestamps must be sorted and unique")
        previous = current
    return rows


def read_predictions(path: Path) -> list[dict]:
    result = []
    previous = None
    with path.open() as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid prediction JSON at line {line_number}") from exc
            if row.get("partition") != "forward":
                raise ValueError("prediction ledger must contain only partition=forward")
            current = timestamp(row["decision_timestamp"])
            probability = row.get("probability")
            if isinstance(probability, bool) or not isinstance(probability, (int, float)) or not 0 <= probability <= 1:
                raise ValueError("prediction probability must be finite and in [0, 1]")
            if previous is not None and current <= previous:
                raise ValueError("prediction timestamps must be sorted and unique")
            result.append({"timestamp": current, "probability": float(probability)})
            previous = current
    if not result:
        raise ValueError("empty prediction ledger")
    return result


def join(evaluation_dir: Path, predictions_path: Path, futures_path: Path, output: Path,
         prediction_manifest_path: Path | None = None) -> dict:
    manifest_path = evaluation_dir / "manifest.json"
    forward_path = evaluation_dir / "forward.csv"
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("status") != "completed" or manifest.get("exit_status") != 0:
        raise ValueError("evaluation is not completed successfully")
    if not manifest.get("forward_sha256"):
        raise ValueError("evaluation has no forward hash")
    if sha256(forward_path) != manifest["forward_sha256"]:
        raise ValueError("forward.csv hash mismatch")
    prediction_manifest = (json.loads(prediction_manifest_path.read_text())
                           if prediction_manifest_path else manifest)
    prediction_hash = sha256(predictions_path)
    if (prediction_manifest.get("predictions_sha256") != prediction_hash
            and prediction_manifest.get("predictions_ledger_sha256") != prediction_hash):
        raise ValueError("prediction hash missing or mismatched in prediction manifest")
    if prediction_manifest_path:
        if prediction_manifest.get("diagnostic_only") is not True:
            raise ValueError("prediction manifest is not diagnostic-only")
        if prediction_manifest.get("evaluation_manifest_sha256") != sha256(manifest_path):
            raise ValueError("prediction manifest evaluation linkage mismatch")
    if manifest.get("storage_timezone") != "UTC-naive":
        raise ValueError("evaluation timezone contract missing")
    futures_manifest_path = futures_path.with_suffix(".manifest.json")
    futures_manifest = json.loads(futures_manifest_path.read_text())
    if (futures_manifest.get("instrument_type") != "futures"
            or not futures_manifest.get("contract")
            or not futures_manifest.get("source")
            or futures_manifest.get("storage_timezone") != "UTC-naive"
            or futures_manifest.get("data_sha256") != sha256(futures_path)):
        raise ValueError("invalid futures provenance manifest")

    forward = read_csv(forward_path, REQUIRED_FORWARD)
    predictions = read_predictions(predictions_path)
    futures = read_csv(futures_path, REQUIRED_FUTURES)
    forward_stamps = [timestamp(row["timestamp"]) for row in forward]
    prediction_stamps = [row["timestamp"] for row in predictions]
    futures_stamps = [timestamp(row["timestamp"]) for row in futures]
    if forward_stamps != prediction_stamps:
        raise ValueError("prediction timestamps must exactly match forward timestamps")
    if forward_stamps != futures_stamps:
        raise ValueError("futures timestamps must exactly match forward timestamps")

    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for candle, prediction, future in zip(forward, predictions, futures):
        rows.append({"timestamp": candle["timestamp"], "open": candle["open"],
                     "high": candle["high"], "low": candle["low"], "close": candle["close"],
                     "probability": prediction["probability"], "futures_open": future["open"],
                     "futures_close": future["close"]})
    input_path = output / "paper_input.csv"
    with input_path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    result = {"status": "completed", "orders_enabled": False,
              "live_ready": False, "evaluation_manifest_sha256": sha256(manifest_path),
              "forward_sha256": sha256(forward_path),
              "predictions_sha256": prediction_hash,
              "prediction_manifest_sha256": (sha256(prediction_manifest_path)
                                              if prediction_manifest_path else None),
              "futures_sha256": sha256(futures_path),
              "futures_manifest_sha256": sha256(futures_manifest_path),
              "futures_contract": futures_manifest["contract"],
              "diagnostic_only": True,
              "paper_input_sha256": sha256(input_path), "rows": len(rows),
              "timestamp_contract": "exact UTC-naive equality",
              "futures_source": str(futures_path.resolve())}
    (output / "join_manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluation-dir", required=True, type=Path)
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--futures", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--prediction-manifest", type=Path,
                        help="Separate diagnostic manifest binding predictions to evaluation")
    args = parser.parse_args()
    join(args.evaluation_dir, args.predictions, args.futures, args.output,
         args.prediction_manifest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

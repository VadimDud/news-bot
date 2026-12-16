import csv
import hashlib
import json
from pathlib import Path

import pytest

from scripts.join_lstm_paper_inputs import join


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def setup_inputs(tmp_path: Path):
    evaluation = tmp_path / "evaluation"
    evaluation.mkdir()
    candles = [{"timestamp": f"2026-01-01 10:{i:02d}:00", "open": "100", "high": "101",
                "low": "99", "close": "100.5"} for i in range(3)]
    forward = evaluation / "forward.csv"
    write_csv(forward, candles, list(candles[0]))
    manifest = {"status": "completed", "exit_status": 0,
                "forward_sha256": hashlib.sha256(forward.read_bytes()).hexdigest()}
    (evaluation / "manifest.json").write_text(json.dumps(manifest))
    predictions = tmp_path / "predictions.jsonl"
    predictions.write_text("".join(json.dumps({"partition": "forward",
        "decision_timestamp": row["timestamp"], "probability": .6}) + "\n" for row in candles))
    manifest.update(predictions_sha256=hashlib.sha256(predictions.read_bytes()).hexdigest(),
                    storage_timezone="UTC-naive")
    (evaluation / "manifest.json").write_text(json.dumps(manifest))
    futures = tmp_path / "futures.csv"
    write_csv(futures, [{"timestamp": row["timestamp"], "open": "200", "close": "201"}
                       for row in candles], ["timestamp", "open", "close"])
    futures.with_suffix(".manifest.json").write_text(json.dumps({
        "instrument_type": "futures", "contract": "SYNTHETIC", "source": "test",
        "storage_timezone": "UTC-naive",
        "data_sha256": hashlib.sha256(futures.read_bytes()).hexdigest()}))
    return evaluation, predictions, futures


def test_join_writes_simulator_input_and_hashes(tmp_path):
    evaluation, predictions, futures = setup_inputs(tmp_path)
    result = join(evaluation, predictions, futures, tmp_path / "joined")
    assert result["rows"] == 3
    assert result["live_ready"] is False
    assert "futures_open" in (tmp_path / "joined" / "paper_input.csv").read_text()


def test_join_rejects_forward_hash_mismatch(tmp_path):
    evaluation, predictions, futures = setup_inputs(tmp_path)
    (evaluation / "forward.csv").write_text((evaluation / "forward.csv").read_text() + "\n")
    with pytest.raises(ValueError, match="hash"):
        join(evaluation, predictions, futures, tmp_path / "joined")


def test_join_rejects_timestamp_mismatch(tmp_path):
    evaluation, predictions, futures = setup_inputs(tmp_path)
    futures.write_text(futures.read_text().replace("10:02:00", "10:03:00"))
    provenance = futures.with_suffix(".manifest.json")
    metadata = json.loads(provenance.read_text())
    metadata["data_sha256"] = hashlib.sha256(futures.read_bytes()).hexdigest()
    provenance.write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="exactly match"):
        join(evaluation, predictions, futures, tmp_path / "joined")


def test_join_rejects_non_forward_prediction(tmp_path):
    evaluation, predictions, futures = setup_inputs(tmp_path)
    lines = predictions.read_text().splitlines()
    row = json.loads(lines[0])
    row["partition"] = "validation"
    predictions.write_text(json.dumps(row) + "\n" + "\n".join(lines[1:]) + "\n")
    manifest_path = evaluation / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["predictions_sha256"] = hashlib.sha256(predictions.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="partition"):
        join(evaluation, predictions, futures, tmp_path / "joined")


def test_unbound_predictions_rejected(tmp_path):
    evaluation, predictions, futures = setup_inputs(tmp_path)
    predictions.write_text(predictions.read_text() + "\n")
    with pytest.raises(ValueError, match="prediction hash"):
        join(evaluation, predictions, futures, tmp_path / "joined")
    assert not (tmp_path / "joined").exists()


def test_spot_metadata_rejected(tmp_path):
    evaluation, predictions, futures = setup_inputs(tmp_path)
    path = futures.with_suffix(".manifest.json")
    path.write_text(path.read_text().replace('"futures"', '"stock"'))
    with pytest.raises(ValueError, match="provenance"):
        join(evaluation, predictions, futures, tmp_path / "joined")


def test_separate_diagnostic_manifest_binds_predictions(tmp_path):
    evaluation, predictions, futures = setup_inputs(tmp_path)
    diagnostic_manifest = tmp_path / "diagnostic-manifest.json"
    diagnostic_manifest.write_text(json.dumps({
        "diagnostic_only": True,
        "predictions_ledger_sha256": hashlib.sha256(predictions.read_bytes()).hexdigest(),
        "evaluation_manifest_sha256": hashlib.sha256(
            (evaluation / "manifest.json").read_bytes()).hexdigest()}))
    result = join(evaluation, predictions, futures, tmp_path / "joined",
                  diagnostic_manifest)
    assert result["prediction_manifest_sha256"] == hashlib.sha256(
        diagnostic_manifest.read_bytes()).hexdigest()

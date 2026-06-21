import csv
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from hme_bench.acquisition import CAMPAIGN_HEADERS
from hme_bench.finalists import (
    FinalistRunContext, FinalistRunInput, finalize_variant,
    select_worst_environment, verify_final_artifact,
    verify_selection_artifact, write_final_artifact, write_final_report,
    write_selection_artifact,
)
from hme_bench.protocol import load_protocol

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = ROOT / "configs/bench_protocol.json"
PROTOCOL = load_protocol(PROTOCOL_PATH)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evidence(tmp_path):
    paths = []
    for name in ("calibration", "leak", "controls"):
        path = tmp_path / f"{name}.txt"
        detail = "; droplets observed=false; particles above control=false" if name == "controls" else ""
        path.write_text(f"{name}: valid{detail}\n", encoding="utf-8")
        paths.append(path)
    manifest = tmp_path / "manifest.txt"
    manifest.write_text("frozen study manifest\npower_loss\n", encoding="utf-8")
    return (*paths, manifest)


def spot_raw(path, environment_id, gain_rh=60):
    settings = {"ac_22": (22, 25, 25), "ac_16": (16, 25, 22), "cold_6": (6, 25, 16)}
    inlet_temp, inlet_rh, inspired_temp = settings[environment_id]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CAMPAIGN_HEADERS, lineterminator="\n")
        writer.writeheader()
        for start in range(0, 1200, 60):
            writer.writerow({
                "timestamp_s": start + 60, "window_start_s": start,
                "window_end_s": start + 60, "flow_dp_source_sample_count": 1200,
                "co2_source_sample_count": 600, "flow_dp_max_source_gap_s": .05,
                "co2_max_source_gap_s": .1, "environment_id": environment_id,
                "flow_lpm": 30, "inlet_temp_c": inlet_temp,
                "inlet_rh_percent": inlet_rh, "inspired_temp_c": inspired_temp,
                "inspired_rh_percent": gain_rh, "pressure_drop_pa": 20,
                "inspired_co2_percent": .5, "dead_space_ml": 40,
                "droplets_detected": "false", "particles_above_control": "false",
            })


def context(tmp_path, raw, unit, replicate, environment, kind="spot"):
    calibration, leak, controls, manifest = evidence(tmp_path)
    return FinalistRunContext(
        run_id=f"{kind}-{unit}-{environment}", unit_id=unit, variant_id="V1",
        replicate=replicate, environment_id=environment, attempt_id=1, kind=kind,
        raw_path=raw, raw_sha256=digest(raw),
        calibration_evidence_path=calibration,
        calibration_evidence_sha256=digest(calibration),
        leak_evidence_path=leak, leak_evidence_sha256=digest(leak),
        controls_evidence_path=controls, controls_evidence_sha256=digest(controls),
        study_manifest_path=manifest, study_manifest_sha256=digest(manifest),
        protocol_config_sha256=digest(PROTOCOL_PATH), git_commit="a" * 40,
    )


def spot_inputs(tmp_path, same=False):
    inputs = []
    for replicate in (1, 2, 3):
        for environment in ("ac_22", "ac_16", "cold_6"):
            raw = tmp_path / f"{replicate}-{environment}.csv"
            spot_raw(raw, environment, 60 if same else {"ac_22": 65, "ac_16": 60, "cold_6": 55}[environment])
            inputs.append(FinalistRunInput(context(tmp_path, raw, f"U{replicate}", replicate, environment)))
    return tuple(inputs)


def test_worst_environment_selection_is_replayed_and_tie_is_conservative(tmp_path):
    selection = select_worst_environment(spot_inputs(tmp_path, same=True), PROTOCOL)
    assert selection.status == "APTA PARA ENSAYO LARGO"
    assert selection.environment_id == "cold_6"
    artifact = tmp_path / "selection.json"
    write_selection_artifact(artifact, selection)
    assert verify_selection_artifact(artifact, PROTOCOL) == selection


def test_selection_reopens_raw_and_detects_tampering(tmp_path):
    selection = select_worst_environment(spot_inputs(tmp_path), PROTOCOL)
    artifact = tmp_path / "selection.json"
    write_selection_artifact(artifact, selection)
    selection.inputs[0].context.raw_path.write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        verify_selection_artifact(artifact, PROTOCOL)


def test_requires_three_distinct_units_and_replicates(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    inputs[3] = FinalistRunInput(replace(inputs[3].context, unit_id="U1"))
    with pytest.raises(ValueError, match="three distinct"):
        select_worst_environment(tuple(inputs), PROTOCOL)


def test_failing_spot_discards_variant(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    failed = inputs[0].context.raw_path
    text = failed.read_text(encoding="utf-8").replace(",20,0.5,40,", ",100,0.5,40,")
    failed.write_text(text, encoding="utf-8")
    inputs[0] = FinalistRunInput(replace(inputs[0].context, raw_sha256=digest(failed)))
    result = select_worst_environment(tuple(inputs), PROTOCOL)
    assert result.status == "DESCARTADA"
    assert result.environment_id is None


def test_repeat_cannot_cherry_pick_acceptance_failure(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    first = inputs[0]
    second_raw = tmp_path / "repeat.csv"
    spot_raw(second_raw, first.context.environment_id, 70)
    second = FinalistRunInput(replace(
        context(tmp_path, second_raw, first.context.unit_id, first.context.replicate, first.context.environment_id),
        attempt_id=2, repeat_reason="power_loss",
        repeat_authorization_evidence_path=first.context.study_manifest_path,
        repeat_authorization_evidence_sha256=first.context.study_manifest_sha256,
    ))
    with pytest.raises(ValueError, match="cherry-pick"):
        select_worst_environment(tuple(inputs + [second]), PROTOCOL)


def test_final_artifact_and_report_require_replay(tmp_path):
    # Long raw fixture already contains exact 4 h windows for all environments.
    selection = select_worst_environment(spot_inputs(tmp_path), PROTOCOL)
    selection_path = tmp_path / "selection.json"
    write_selection_artifact(selection_path, selection)
    source = ROOT / "tests/fixtures/sample_campaign.csv"
    rows = list(csv.DictReader(source.open(newline="", encoding="utf-8")))
    long_inputs = []
    for replicate in (1, 2, 3):
        raw = tmp_path / f"long-{replicate}.csv"
        with raw.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=CAMPAIGN_HEADERS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(row for row in rows if row["environment_id"] == selection.environment_id)
        long_inputs.append(FinalistRunInput(context(
            tmp_path, raw, f"U{replicate}", replicate, selection.environment_id, "four_hour"
        )))
    final = finalize_variant(selection_path, tuple(long_inputs), PROTOCOL)
    assert final.status == "APROBADA PARA INTEGRACIÓN"
    artifact = tmp_path / "final.json"
    report = tmp_path / "report.md"
    write_final_artifact(artifact, final)
    assert verify_final_artifact(artifact, PROTOCOL).status == final.status
    write_final_report(report, artifact, PROTOCOL)
    assert "APROBADA PARA INTEGRACIÓN" in report.read_text(encoding="utf-8")

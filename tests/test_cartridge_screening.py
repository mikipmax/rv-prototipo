import csv
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from hme_bench.acceptance import evaluate_sample, evaluate_short_screening_sample
from hme_bench.acquisition import CAMPAIGN_HEADERS
from hme_bench.models import BenchSample, CampaignMeasurement
from hme_bench.protocol import load_protocol
from hme_bench.psychrometrics import absolute_humidity_mg_l
from hme_bench.screening import (
    ScreeningRunContext,
    evaluate_screening_csv,
    evaluate_screening_run,
)

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = load_protocol(ROOT / "configs/bench_protocol.json")
TEMPLATE = ROOT / "data/templates/cartridge_results.csv"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evidence(tmp_path):
    calibration = tmp_path / "calibration.txt"
    leak = tmp_path / "leak.txt"
    calibration.write_text("valid calibration\n", encoding="utf-8")
    leak.write_text("valid leak check\n", encoding="utf-8")
    return calibration, leak


def context(tmp_path, **changes):
    calibration, leak = evidence(tmp_path)
    values = dict(
        run_id="RUN-1", session_id="SESSION-1", unit_id="V01-R1",
        variant_id="V01", replicate=1, schedule_sequence="S30-003",
        schedule_sha256="b" * 64, raw_sha256="a" * 64,
        calibration_valid=True, leak_check_valid=True,
        calibration_evidence_path=calibration,
        calibration_evidence_sha256=digest(calibration),
        leak_evidence_path=leak, leak_evidence_sha256=digest(leak),
    )
    values.update(changes)
    return ScreeningRunContext(**values)


def sample(**changes):
    values = dict(
        environment_id="ac_16", flow_lpm=30, inspired_temp_c=20,
        humidity_gain_mg_l=5, pressure_drop_pa=99.999,
        inspired_co2_percent=0.999, dead_space_ml=49.999,
        retained_performance_percent=0, droplets_detected=False,
        particles_above_control=False,
    )
    values.update(changes)
    return BenchSample(**values)


def test_short_gate_exact_context_and_only_retention_excluded():
    assert evaluate_short_screening_sample(sample(), PROTOCOL).passed
    assert evaluate_sample(sample(), PROTOCOL).failures == ("retention",)
    with pytest.raises(ValueError, match="ac_16"):
        evaluate_short_screening_sample(sample(environment_id="control"), PROTOCOL)
    with pytest.raises(ValueError, match="30 or 60"):
        evaluate_short_screening_sample(sample(flow_lpm=15), PROTOCOL)


@pytest.mark.parametrize(("changes", "failure"), [
    ({"humidity_gain_mg_l": 4.999}, "humidity"),
    ({"inspired_temp_c": 19.999}, "temperature"),
    ({"pressure_drop_pa": 100}, "pressure"),
    ({"flow_lpm": 60, "pressure_drop_pa": 200}, "pressure"),
    ({"inspired_co2_percent": 1}, "co2"),
    ({"dead_space_ml": 50}, "dead_space"),
    ({"droplets_detected": True}, "droplets"),
    ({"particles_above_control": True}, "particles"),
])
def test_short_gate_enforces_other_criteria(changes, failure):
    assert evaluate_short_screening_sample(sample(**changes), PROTOCOL).failures == (failure,)


def measurement(start, flow=30, **changes):
    values = dict(
        timestamp_s=start + 60, window_start_s=start, window_end_s=start + 60,
        flow_dp_source_sample_count=1200, co2_source_sample_count=600,
        flow_dp_max_source_gap_s=0.05, co2_max_source_gap_s=0.1,
        environment_id="ac_16", flow_lpm=flow, inlet_temp_c=16,
        inlet_rh_percent=25, inspired_temp_c=22, inspired_rh_percent=60,
        pressure_drop_pa=80, inspired_co2_percent=0.7, dead_space_ml=40,
        droplets_detected=False, particles_above_control=False,
    )
    values.update(changes)
    inlet = absolute_humidity_mg_l(values["inlet_temp_c"], values["inlet_rh_percent"])
    inspired = absolute_humidity_mg_l(values["inspired_temp_c"], values["inspired_rh_percent"])
    values.update(inlet_humidity_mg_l=inlet, inspired_humidity_mg_l=inspired,
                  humidity_gain_mg_l=inspired - inlet)
    return CampaignMeasurement(**values)


def run(flow=30, end=1200):
    return tuple(measurement(start, flow) for start in range(0, end, 60))


def replace_channels(item, **changes):
    changed = replace(item, **changes)
    inlet = absolute_humidity_mg_l(changed.inlet_temp_c, changed.inlet_rh_percent)
    inspired = absolute_humidity_mg_l(changed.inspired_temp_c, changed.inspired_rh_percent)
    return replace(changed, inlet_humidity_mg_l=inlet,
                   inspired_humidity_mg_l=inspired,
                   humidity_gain_mg_l=inspired - inlet)


def test_temporal_integrity_exact_duration_and_stabilization(tmp_path):
    assert evaluate_screening_run(run(), PROTOCOL, context(tmp_path)).passed
    with pytest.raises(ValueError, match="exactly 1200"):
        evaluate_screening_run(run(end=1260), PROTOCOL, context(tmp_path))
    numeric = (replace_channels(run()[0], inspired_temp_c=0),) + run()[1:]
    assert evaluate_screening_run(numeric, PROTOCOL, context(tmp_path)).passed
    unsafe = (replace(run()[0], droplets_detected=True),) + run()[1:]
    assert not evaluate_screening_run(unsafe, PROTOCOL, context(tmp_path)).passed


@pytest.mark.parametrize(("index", "changes", "message"), [
    (2, {"flow_dp_source_sample_count": 1199}, "FLOW/DP"),
    (2, {"co2_max_source_gap_s": 0.201}, "CO2"),
    (2, {"humidity_gain_mg_l": 999}, "cache"),
    (2, {"flow_lpm": 15}, "30 or 60"),
])
def test_temporal_integrity_revalidates_direct_measurements(
    tmp_path, index, changes, message
):
    rows = list(run())
    rows[index] = replace(rows[index], **changes)
    with pytest.raises(ValueError, match=message):
        evaluate_screening_run(tuple(rows), PROTOCOL, context(tmp_path))


def test_late_failure_not_hidden(tmp_path):
    rows = list(run(60))
    rows[15] = replace(rows[15], pressure_drop_pa=200)
    result = evaluate_screening_run(tuple(rows), PROTOCOL, context(tmp_path))
    assert any("@960:pressure" in failure for failure in result.failures)


def write_raw(path, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CAMPAIGN_HEADERS, lineterminator="\n")
        writer.writeheader()
        for item in rows:
            writer.writerow({
                field: str(getattr(item, field)).lower()
                if field in {"droplets_detected", "particles_above_control"}
                else getattr(item, field)
                for field in CAMPAIGN_HEADERS
            })


def test_csv_hash_and_evidence_are_verified(tmp_path):
    raw = tmp_path / "raw.csv"
    write_raw(raw, run())
    ctx = context(tmp_path, raw_sha256=digest(raw))
    assert evaluate_screening_csv(raw, PROTOCOL, ctx).passed
    with pytest.raises(ValueError, match="raw SHA-256"):
        evaluate_screening_csv(raw, PROTOCOL, replace(ctx, raw_sha256="c" * 64))
    ctx.calibration_evidence_path.write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="calibration evidence"):
        evaluate_screening_csv(raw, PROTOCOL, ctx)


def test_template_empty_and_replay_fields_present():
    with TEMPLATE.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        assert list(reader) == []
        assert {
            "schema_version", "schedule_path", "raw_path",
            "calibration_evidence_path", "leak_evidence_path",
            "session_valid", "passed",
        } <= set(reader.fieldnames)

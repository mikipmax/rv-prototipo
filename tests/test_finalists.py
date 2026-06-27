import csv
import gzip
import json
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from hme_bench.acquisition import CAMPAIGN_HEADERS
from hme_bench.finalists import (
    FinalistRunContext, FinalistRunInput, ScreeningEligibilityInput, finalize_variant,
    parse_raw_channel,
    select_worst_environment, verify_final_artifact,
    verify_selection_artifact, write_final_artifact, write_final_report,
    write_selection_artifact,
    _evaluate_long, _evaluate_spot, _authorized_repeat,
)
from hme_bench.protocol import load_protocol
from hme_bench.screening import (
    ScreeningRunContext, ScreeningRunInput, finalize_screening_session,
    read_screening_schedule, write_finalized_session,
)
from experiments import generate_screening_schedule as scheduler

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = ROOT / "configs/bench_protocol.json"
PROTOCOL = load_protocol(PROTOCOL_PATH)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def short_flow_raw(path):
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        handle.write("# schema=HME_RAW_V1,channel=flow_dp,run_id=RUN-1,sample_rate_hz=20,duration_s=60\n")
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("timestamp_s", "flow_lpm", "pressure_drop_pa"))
        for index in range(1200):
            writer.writerow((f"{index / 20:.2f}", "30", "20"))


def two_window_raw(path, channel, rate, first_window, second_window):
    headers = {
        "flow_dp": ("timestamp_s", "flow_lpm", "pressure_drop_pa"),
        "co2": ("timestamp_s", "inspired_co2_percent"),
        "trh": ("timestamp_s", "inlet_temp_c", "inlet_rh_percent", "inspired_temp_c", "inspired_rh_percent"),
        "droplets_particles": ("timestamp_s", "droplets_detected", "particles_above_control"),
    }[channel]
    defaults = {
        "flow_dp": ("30", "20"),
        "co2": ("0.5",),
        "trh": ("16", "25", "22", "60"),
        "droplets_particles": ("false", "false"),
    }[channel]
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        handle.write(
            f"# schema=HME_RAW_V1,channel={channel},run_id=RUN-1,"
            f"sample_rate_hz={rate!r},duration_s=120\n"
        )
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(headers)
        for timestamp in (*first_window, *second_window):
            writer.writerow((f"{timestamp:.9f}", *defaults))


def evenly_spaced(start, end, count):
    if count == 1:
        return (start,)
    return tuple(start + (end - start) * index / (count - 1) for index in range(count))


def mutate_gzip_rows(path, field, value, count=1):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        metadata = handle.readline()
        reader = csv.DictReader(handle)
        headers = reader.fieldnames
        rows = list(reader)
    for row in rows[:count]:
        row[field] = str(value)
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        handle.write(metadata)
        writer = csv.DictWriter(handle, fieldnames=headers, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def test_raw_parser_streams_valid_gzip_and_summarizes_one_window(tmp_path):
    path = tmp_path / "flow.csv.gz"
    short_flow_raw(path)
    result = parse_raw_channel(path, "flow_dp", "RUN-1", duration_s=60)
    assert len(result) == 1
    assert result[0].sample_count == 1200
    assert dict(result[0].values)["max_pressure_drop_pa"] == 20


@pytest.mark.parametrize(
    "channel,rate,last_first,first_second,count",
    [
        ("flow_dp", 20, 59.9, 60.1, 1200),
        ("co2", 10, 59.8, 60.2, 600),
        ("trh", 1, 58.9, 61.1, 60),
        ("droplets_particles", 1 / 60, 0.0, 60.2, 1),
    ],
)
def test_raw_parser_rejects_gap_across_minute_boundary(
    tmp_path, channel, rate, last_first, first_second, count
):
    path = tmp_path / f"{channel}.csv.gz"
    two_window_raw(
        path,
        channel,
        rate,
        evenly_spaced(0.0, last_first, count),
        evenly_spaced(first_second, 119.95 if count > 1 else first_second, count),
    )
    with pytest.raises(ValueError, match="timestamp gap exceeds limit"):
        parse_raw_channel(path, channel, "RUN-1", duration_s=120)


@pytest.mark.parametrize(
    "channel,rate,last_first,first_second,count",
    [
        ("flow_dp", 20, 59.95, 60.05, 1200),
        ("co2", 10, 59.9, 60.1, 600),
        ("trh", 1, 59.0, 61.0, 60),
        ("droplets_particles", 1 / 60, 0.0, 60.1, 1),
    ],
)
def test_raw_parser_accepts_exact_global_gap_limit(
    tmp_path, channel, rate, last_first, first_second, count
):
    path = tmp_path / f"{channel}.csv.gz"
    two_window_raw(
        path,
        channel,
        rate,
        evenly_spaced(0.0, last_first, count),
        evenly_spaced(first_second, 119.95 if count > 1 else first_second, count),
    )
    assert len(parse_raw_channel(path, channel, "RUN-1", duration_s=120)) == 2


@pytest.mark.parametrize("mutation", [
    lambda text: text.replace("channel=flow_dp", "channel=co2", 1),
    lambda text: text.replace("run_id=RUN-1", "run_id=OTHER", 1),
    lambda text: text.replace("sample_rate_hz=20", "sample_rate_hz=19", 1),
    lambda text: text.replace("duration_s=60", "duration_s=59", 1),
    lambda text: text.replace("pressure_drop_pa", "bad_header", 1),
    lambda text: text.replace("0.00,30,20", "nan,30,20", 1),
    lambda text: text.replace("0.00,30,20", "0.00,30,501", 1),
    lambda text: "\n".join(text.splitlines()[:-1]) + "\n",
])
def test_raw_parser_rejects_semantic_tampering(tmp_path, mutation):
    path = tmp_path / "flow.csv.gz"
    short_flow_raw(path)
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        text = handle.read()
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        handle.write(mutation(text))
    with pytest.raises(ValueError):
        parse_raw_channel(path, "flow_dp", "RUN-1", duration_s=60)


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


def screening_raw(path, flow, control_type=""):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CAMPAIGN_HEADERS, lineterminator="\n")
        writer.writeheader()
        for start in range(0, 1200, 60):
            inspired_temp, inspired_rh = ((16, 25) if control_type == "blank" else (22, 60))
            writer.writerow({
                "timestamp_s": start + 60, "window_start_s": start,
                "window_end_s": start + 60, "flow_dp_source_sample_count": 1200,
                "co2_source_sample_count": 600, "flow_dp_max_source_gap_s": .05,
                "co2_max_source_gap_s": .1, "environment_id": "ac_16",
                "flow_lpm": flow, "inlet_temp_c": 16, "inlet_rh_percent": 25,
                "inspired_temp_c": inspired_temp, "inspired_rh_percent": inspired_rh,
                "pressure_drop_pa": 20, "inspired_co2_percent": .5,
                "dead_space_ml": 40, "droplets_detected": "false",
                "particles_above_control": "false",
            })


def screening_inputs(tmp_path, schedule):
    calibration, leak, _, _ = evidence(tmp_path)
    result = []
    for entry in read_screening_schedule(schedule):
        raw = tmp_path / f"elig-{entry.sequence_id}.csv"
        screening_raw(raw, entry.flow_lpm, entry.control_type)
        context = ScreeningRunContext(
            run_id=f"ELIG-{entry.sequence_id}", session_id=f"STAGE-{entry.stage}",
            unit_id=entry.unit_id, variant_id=entry.variant_id,
            replicate=int(entry.replicate) if entry.replicate else 0,
            schedule_sequence=entry.sequence_id, schedule_sha256=entry.schedule_sha256,
            raw_sha256=digest(raw), calibration_valid=True, leak_check_valid=True,
            calibration_evidence_path=calibration,
            calibration_evidence_sha256=digest(calibration),
            leak_evidence_path=leak, leak_evidence_sha256=digest(leak),
        )
        result.append(ScreeningRunInput(entry.sequence_id, raw, context))
    return tuple(result)


def eligibility(tmp_path):
    matrix = ROOT / "experiments/cartridge_matrix.csv"
    schedule30 = tmp_path / "stage30.csv"
    scheduler.write_schedule(schedule30, scheduler.build_schedule(30, 7, scheduler.load_stage30_units(matrix)))
    final30 = finalize_screening_session(schedule30, screening_inputs(tmp_path, schedule30), PROTOCOL)
    artifact30 = tmp_path / "stage30-finalized.csv"
    write_finalized_session(artifact30, final30)
    units = [item for item in scheduler.load_stage30_units(matrix) if item["variant_id"] == "V01"]
    prior = scheduler.PriorScheduleInfo(seed=7, sha256=digest(schedule30), units={})
    schedule60 = tmp_path / "stage60.csv"
    scheduler.write_schedule(schedule60, scheduler.build_schedule(60, 8, units, prior))
    final60 = finalize_screening_session(schedule60, screening_inputs(tmp_path, schedule60), PROTOCOL)
    artifact60 = tmp_path / "stage60-finalized.csv"
    write_finalized_session(artifact60, final60)
    return ScreeningEligibilityInput(
        artifact30, digest(artifact30), schedule30, digest(schedule30),
        artifact60, digest(artifact60), schedule60, digest(schedule60),
    )


def context(tmp_path, raw, unit, replicate, environment, kind="spot"):
    calibration, leak, controls, manifest = evidence(tmp_path)
    extra = {}
    if kind == "four_hour":
        aggregate = list(csv.DictReader(raw.open(newline="", encoding="utf-8")))
        run_id = f"{kind}-{unit}-{environment}"
        specs = {
            "flow_dp": (20, ("timestamp_s", "flow_lpm", "pressure_drop_pa")),
            "co2": (10, ("timestamp_s", "inspired_co2_percent")),
            "trh": (1, ("timestamp_s", "inlet_temp_c", "inlet_rh_percent", "inspired_temp_c", "inspired_rh_percent")),
            "droplets_particles": (1 / 60, ("timestamp_s", "droplets_detected", "particles_above_control")),
        }
        for channel, (rate, headers) in specs.items():
            path = tmp_path / f"{raw.stem}-{channel}.csv.gz"
            with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
                handle.write(f"# schema=HME_RAW_V1,channel={channel},run_id={run_id},sample_rate_hz={rate!r},duration_s=14400\n")
                writer = csv.DictWriter(handle, fieldnames=headers, lineterminator="\n")
                writer.writeheader()
                samples = 1 if channel == "droplets_particles" else int(rate * 60)
                for row in aggregate:
                    start = float(row["window_start_s"])
                    for sample in range(samples):
                        output = {"timestamp_s": f"{start + sample / rate:.6f}"}
                        for field in headers[1:]:
                            output[field] = row[field]
                        writer.writerow(output)
            prefix = "droplet_particle_evidence" if channel == "droplets_particles" else f"{channel}_raw"
            extra[f"{prefix}_path"] = path
            extra[f"{prefix}_sha256"] = digest(path)
        dead_calibration = tmp_path / "dead-space-calibration.txt"
        dead_calibration.write_text("dead-space calibration valid\n", encoding="utf-8")
        dead_space = tmp_path / f"{raw.stem}-dead-space.json"
        dead_space.write_text(json.dumps({
            "schema": "HME_DEAD_SPACE_V1", "run_id": run_id, "unit": "mL",
            "method": "gas_displacement", "instrument_id": "DS-01",
            "measured_dead_space_ml": 40, "expanded_uncertainty_ml": 1,
            "calibration_sha256": digest(dead_calibration),
        }), encoding="utf-8")
        mass = tmp_path / f"{raw.stem}-mass.json"
        mass_points = [{"time_min": minute, "mass_g": 10 + replicate * .01}
                       for minute in range(0, 241, 30)]
        mass.write_text(json.dumps({
            "schema": "HME_MASS_V1", "run_id": run_id, "unit": "g",
            "instrument_id": "BAL-01", "initial_mass_g": mass_points[0]["mass_g"],
            "final_mass_g": mass_points[-1]["mass_g"], "timepoint_count": 9,
            "timepoints": mass_points, "calibration_sha256": digest(calibration),
        }), encoding="utf-8")
        extra.update({
            "dead_space_evidence_path": dead_space,
            "dead_space_evidence_sha256": digest(dead_space),
            "dead_space_calibration_evidence_path": dead_calibration,
            "dead_space_calibration_evidence_sha256": digest(dead_calibration),
            "mass_evidence_path": mass,
            "mass_evidence_sha256": digest(mass),
        })
    run_id = f"{kind}-{unit}-{environment}"
    controls = tmp_path / f"controls-{run_id}.json"
    sample = {"humidity_gain_mg_l": 0.2, "inspired_temp_c": 16.0,
              "inspired_co2_percent": 0.04, "pressure_drop_pa": 1.0,
              "droplets_or_particles": False, "raw_sha256": "a" * 64}
    controls.write_text(json.dumps({
        "schema": "HME_CONTROLS_V1", "run_id": run_id,
        "session_id": f"CTRL-{run_id}", "environment_id": environment,
        "schedule_sha256": digest(manifest), "calibration_sha256": digest(calibration),
        "leak_sha256": digest(leak), "zero_sha256": "b" * 64,
        "controls": [
            {"phase": "pre", "control_type": "blank", **sample},
            {"phase": "pre", "control_type": "commercial", **sample},
            {"phase": "interleaved", "control_type": "commercial", **sample},
            {"phase": "post", "control_type": "blank", **sample},
            {"phase": "post", "control_type": "commercial", **sample},
        ],
    }), encoding="utf-8")
    return FinalistRunContext(
        run_id=run_id, unit_id=unit, variant_id="V01",
        replicate=replicate, environment_id=environment, attempt_id=1, kind=kind,
        raw_path=raw, raw_sha256=digest(raw),
        calibration_evidence_path=calibration,
        calibration_evidence_sha256=digest(calibration),
        leak_evidence_path=leak, leak_evidence_sha256=digest(leak),
        controls_evidence_path=controls, controls_evidence_sha256=digest(controls),
        study_manifest_path=manifest, study_manifest_sha256=digest(manifest),
        protocol_config_sha256=digest(PROTOCOL_PATH), git_commit="a" * 40,
        **extra,
    )


def spot_inputs(tmp_path, same=False):
    inputs = []
    for replicate in (1, 2, 3):
        for environment in ("ac_22", "ac_16", "cold_6"):
            raw = tmp_path / f"{replicate}-{environment}.csv"
            base_rh = 60 if same else {"ac_22": 65, "ac_16": 60, "cold_6": 55}[environment]
            spot_raw(raw, environment, base_rh + replicate * 0.01)
            inputs.append(FinalistRunInput(context(tmp_path, raw, f"V01-R{replicate}", replicate, environment)))
    return tuple(inputs)


def controls_payload(ctx, *, drift=False, unsafe=False, interleaved=True):
    base = {
        "humidity_gain_mg_l": 0.2, "inspired_temp_c": 16.0,
        "inspired_co2_percent": 0.04, "pressure_drop_pa": 1.0,
        "droplets_or_particles": False,
    }

    def obs(phase, control_type, **over):
        return {"phase": phase, "control_type": control_type,
                "raw_sha256": "a" * 64, **base, **over}

    controls = [
        obs("pre", "blank"), obs("pre", "commercial"),
        obs("post", "blank"), obs("post", "commercial"),
    ]
    if interleaved:
        controls.insert(2, obs("interleaved", "commercial"))
    if drift:
        controls[-1]["humidity_gain_mg_l"] = base["humidity_gain_mg_l"] + 5
    if unsafe:
        controls[0]["droplets_or_particles"] = True
    return {
        "schema": "HME_CONTROLS_V1", "run_id": ctx.run_id,
        "session_id": f"CTRL-{ctx.run_id}", "environment_id": ctx.environment_id,
        "schedule_sha256": ctx.study_manifest_sha256,
        "calibration_sha256": ctx.calibration_evidence_sha256,
        "leak_sha256": ctx.leak_evidence_sha256, "zero_sha256": "b" * 64,
        "controls": controls,
    }


def spot_with_controls(tmp_path, payload_mutator=None, **payload_kwargs):
    raw = tmp_path / "spot-controls.csv"
    spot_raw(raw, "ac_16", 60)
    ctx = context(tmp_path, raw, "V01-R1", 1, "ac_16")
    payload = controls_payload(ctx, **payload_kwargs)
    if payload_mutator is not None:
        payload_mutator(payload)
    ctx.controls_evidence_path.write_text(json.dumps(payload), encoding="utf-8")
    return FinalistRunInput(replace(
        ctx, controls_evidence_sha256=digest(ctx.controls_evidence_path)
    ))


def test_controls_evidence_is_structured_bound_and_drift_checked(tmp_path):
    # Valid structured controls evidence is accepted.
    _evaluate_spot(spot_with_controls(tmp_path), PROTOCOL)

    # Binding to the run/environment/calibration/leak/manifest is enforced.
    for mutate, match in (
        (lambda p: p.update(run_id="WRONG"), "controls"),
        (lambda p: p.update(environment_id="cold_6"), "controls"),
        (lambda p: p.update(schedule_sha256="0" * 64), "controls"),
        (lambda p: p.update(calibration_sha256="0" * 64), "controls"),
        (lambda p: p.update(leak_sha256="0" * 64), "controls"),
        (lambda p: p.update(schema="HME_CONTROLS_V2"), "controls"),
        (lambda p: p.pop("zero_sha256"), "controls"),
        (lambda p: p["controls"].pop(0), "controls"),
    ):
        with pytest.raises(ValueError, match=match):
            _evaluate_spot(spot_with_controls(tmp_path, mutate), PROTOCOL)

    # Drift beyond thresholds invalidates the control session.
    with pytest.raises(ValueError, match="drift"):
        _evaluate_spot(spot_with_controls(tmp_path, drift=True), PROTOCOL)

    # Any droplets/particles in a control invalidates the session.
    with pytest.raises(ValueError, match="safety violation"):
        _evaluate_spot(spot_with_controls(tmp_path, unsafe=True), PROTOCOL)

    # At least one interleaved commercial control is mandatory.
    with pytest.raises(ValueError, match="interleaved"):
        _evaluate_spot(spot_with_controls(tmp_path, interleaved=False), PROTOCOL)


def repeat_auth_payload(first_ctx, second_ctx):
    return {
        "schema": "HME_REPEAT_AUTH_V1",
        "original_attempt_id": 1, "repeat_attempt_id": 2,
        "unit_id": second_ctx.unit_id, "replicate": second_ctx.replicate,
        "environment_id": second_ctx.environment_id,
        "variant_id": second_ctx.variant_id, "kind": second_ctx.kind,
        "study_manifest_sha256": second_ctx.study_manifest_sha256,
        "cause": second_ctx.repeat_reason, "original_run_id": first_ctx.run_id,
        "original_timestamp_utc": "2026-06-21T10:00:00Z",
        "authorized_timestamp_utc": "2026-06-21T12:00:00Z",
    }


def authorize_repeat(tmp_path, first_ctx, second_ctx, mutate=None, name="repeat-auth.json"):
    payload = repeat_auth_payload(first_ctx, second_ctx)
    if mutate is not None:
        mutate(payload)
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return replace(
        second_ctx, repeat_authorization_evidence_path=path,
        repeat_authorization_evidence_sha256=digest(path),
    )


def build_repeat_pair(tmp_path, mutate=None, **second_overrides):
    raw1 = tmp_path / "auth-first.csv"
    spot_raw(raw1, "ac_16", 60)
    first = context(tmp_path, raw1, "V01-R1", 1, "ac_16")
    raw2 = tmp_path / "auth-second.csv"
    spot_raw(raw2, "ac_16", 62)
    second = replace(
        context(tmp_path, raw2, "V01-R1", 1, "ac_16"),
        attempt_id=2, repeat_reason="power_loss", **second_overrides,
    )
    second = authorize_repeat(tmp_path, first, second, mutate)
    return FinalistRunInput(first), FinalistRunInput(second)


def test_repeat_authorization_must_be_structured_and_bound(tmp_path):
    # A fully bound structured authorization is accepted.
    first, second = build_repeat_pair(tmp_path)
    _authorized_repeat(first, second)

    # Schema, identity, cause, manifest hash, original run and ordering are all bound.
    for mutate, match in (
        (lambda p: p.update(schema="HME_REPEAT_AUTH_V2"), "authorization"),
        (lambda p: p.pop("cause"), "authorization"),
        (lambda p: p.update(original_attempt_id=2), "authorization"),
        (lambda p: p.update(repeat_attempt_id=3), "authorization"),
        (lambda p: p.update(original_run_id="OTHER-RUN"), "authorization"),
        (lambda p: p.update(unit_id="U9"), "authorization"),
        (lambda p: p.update(environment_id="cold_6"), "authorization"),
        (lambda p: p.update(variant_id="V99"), "authorization"),
        (lambda p: p.update(kind="four_hour"), "authorization"),
        (lambda p: p.update(study_manifest_sha256="0" * 64), "authorization"),
        (lambda p: p.update(cause="undeclared_reason"), "authorization"),
        (lambda p: p.update(authorized_timestamp_utc="2026-06-20T00:00:00Z"), "authorization"),
        (lambda p: p.update(original_timestamp_utc="not-a-timestamp"), "authorization"),
        # Naive (timezone-less) timestamps must be rejected cleanly, not crash.
        (lambda p: p.update(authorized_timestamp_utc="2026-06-21T12:00:00"), "authorization"),
        (lambda p: p.update(original_timestamp_utc="2026-06-21T10:00:00"), "authorization"),
    ):
        first, second = build_repeat_pair(tmp_path, mutate=mutate)
        with pytest.raises(ValueError, match=match):
            _authorized_repeat(first, second)

    # The two attempts must share logical identity, kind, variant and manifest.
    for overrides in (
        {"variant_id": "V99"}, {"kind": "four_hour"},
    ):
        first, second = build_repeat_pair(tmp_path, **overrides)
        with pytest.raises(ValueError, match="authorization"):
            _authorized_repeat(first, second)


def test_worst_environment_selection_is_replayed_and_tie_is_conservative(tmp_path):
    selection = select_worst_environment(spot_inputs(tmp_path, same=True), PROTOCOL, eligibility(tmp_path))
    assert selection.status == "APTA PARA ENSAYO LARGO"
    assert selection.environment_id == "cold_6"
    artifact = tmp_path / "selection.json"
    write_selection_artifact(artifact, selection)
    assert verify_selection_artifact(artifact, PROTOCOL) == selection


def test_selection_reopens_raw_and_detects_tampering(tmp_path):
    selection = select_worst_environment(spot_inputs(tmp_path), PROTOCOL, eligibility(tmp_path))
    artifact = tmp_path / "selection.json"
    write_selection_artifact(artifact, selection)
    selection.inputs[0].context.raw_path.write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        verify_selection_artifact(artifact, PROTOCOL)


def test_eligibility_artifact_tampering_blocks_characterization(tmp_path):
    eligible = eligibility(tmp_path)
    eligible.stage30_artifact_path.write_text(
        eligible.stage30_artifact_path.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="stage30.*SHA-256"):
        select_worst_environment(spot_inputs(tmp_path), PROTOCOL, eligible)


def test_finalist_spot_gate_rejects_all_sixty_lpm(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    for index, item in enumerate(inputs):
        raw = item.context.raw_path
        rows = list(csv.DictReader(raw.open(newline="", encoding="utf-8")))
        with raw.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=CAMPAIGN_HEADERS, lineterminator="\n")
            writer.writeheader()
            for row in rows:
                row["flow_lpm"] = "60"
                writer.writerow(row)
        inputs[index] = FinalistRunInput(replace(item.context, raw_sha256=digest(raw)))
    with pytest.raises(ValueError, match="30 L/min"):
        select_worst_environment(tuple(inputs), PROTOCOL, eligibility(tmp_path))


def test_requires_three_distinct_units_and_replicates(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    inputs[3] = FinalistRunInput(replace(inputs[3].context, unit_id="U1"))
    with pytest.raises(ValueError, match="three distinct"):
        select_worst_environment(tuple(inputs), PROTOCOL, eligibility(tmp_path))


def test_spot_replicates_reject_shared_run_and_aggregate_identity(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    first, second = inputs[0], inputs[3]
    forged = replace(
        second.context, run_id=first.context.run_id,
        raw_path=first.context.raw_path, raw_sha256=first.context.raw_sha256,
    )
    controls_path = tmp_path / "forged-controls.json"
    controls_path.write_text(json.dumps(controls_payload(forged)), encoding="utf-8")
    forged = replace(
        forged, controls_evidence_path=controls_path,
        controls_evidence_sha256=digest(controls_path),
    )
    inputs[3] = FinalistRunInput(forged)
    with pytest.raises(ValueError, match="unique"):
        select_worst_environment(tuple(inputs), PROTOCOL, eligibility(tmp_path))


def test_failing_spot_discards_variant(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    failed = inputs[0].context.raw_path
    text = failed.read_text(encoding="utf-8").replace(",20,0.5,40,", ",100,0.5,40,")
    failed.write_text(text, encoding="utf-8")
    inputs[0] = FinalistRunInput(replace(inputs[0].context, raw_sha256=digest(failed)))
    result = select_worst_environment(tuple(inputs), PROTOCOL, eligibility(tmp_path))
    assert result.status == "DESCARTADA"
    assert result.environment_id is None


def test_repeat_cannot_cherry_pick_acceptance_failure(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    first = inputs[0]
    second_raw = tmp_path / "repeat.csv"
    spot_raw(second_raw, first.context.environment_id, 70)
    second_ctx = replace(
        context(tmp_path, second_raw, first.context.unit_id, first.context.replicate, first.context.environment_id),
        attempt_id=2, repeat_reason="power_loss",
    )
    second = FinalistRunInput(authorize_repeat(tmp_path, first.context, second_ctx))
    with pytest.raises(ValueError, match="cherry-pick"):
        select_worst_environment(tuple(inputs + [second]), PROTOCOL, eligibility(tmp_path))


def test_selection_artifact_preserves_and_replays_every_attempt(tmp_path):
    inputs = list(spot_inputs(tmp_path))
    first = inputs[0]
    first.context.raw_path.write_text("not,a,valid,campaign\n", encoding="utf-8")
    inputs[0] = FinalistRunInput(replace(
        first.context, raw_sha256=digest(first.context.raw_path)
    ))
    second_raw = tmp_path / "repeat-valid.csv"
    spot_raw(second_raw, first.context.environment_id, 70)
    second_context = replace(
        context(
            tmp_path, second_raw, first.context.unit_id, first.context.replicate,
            first.context.environment_id,
        ),
        attempt_id=2, repeat_reason="power_loss",
    )
    second = FinalistRunInput(authorize_repeat(tmp_path, first.context, second_context))

    selection = select_worst_environment(
        tuple(inputs + [second]), PROTOCOL, eligibility(tmp_path)
    )
    decision = next(
        item for item in selection.attempt_history
        if item.unit_id == first.context.unit_id
        and item.environment_id == first.context.environment_id
    )
    assert decision.selected_attempt_id == 2
    assert [item.attempt_id for item in decision.attempts] == [1, 2]
    assert decision.attempts[0].structurally_valid is False
    assert decision.attempts[1].structurally_valid is True
    assert next(
        item for item in selection.inputs
        if item.context.unit_id == first.context.unit_id
        and item.context.environment_id == first.context.environment_id
    ).context.attempt_id == 2

    artifact = tmp_path / "selection-with-repeat.json"
    write_selection_artifact(artifact, selection)
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    recorded = next(
        item for item in payload["attempt_history"]
        if item["unit_id"] == first.context.unit_id
        and item["environment_id"] == first.context.environment_id
    )
    assert recorded["selected_attempt_id"] == 2
    assert [item["attempt_id"] for item in recorded["attempts"]] == [1, 2]
    assert recorded["attempts"][0]["context"]["raw_sha256"] == digest(
        first.context.raw_path
    )
    assert verify_selection_artifact(artifact, PROTOCOL) == selection

    recorded["attempts"][0]["outcome"] = "FORGED"
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="semantic mismatch"):
        verify_selection_artifact(artifact, PROTOCOL)

    write_selection_artifact(artifact, selection)
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    recorded = next(
        item for item in payload["attempt_history"]
        if item["unit_id"] == first.context.unit_id
        and item["environment_id"] == first.context.environment_id
    )
    recorded["attempts"].pop(0)
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        verify_selection_artifact(artifact, PROTOCOL)


def approved_final(tmp_path):
    selection = select_worst_environment(spot_inputs(tmp_path), PROTOCOL, eligibility(tmp_path))
    selection_path = tmp_path / "selection.json"
    write_selection_artifact(selection_path, selection)
    source = ROOT / "tests/fixtures/sample_campaign.csv"
    rows = list(csv.DictReader(source.open(newline="", encoding="utf-8")))
    base = next(row for row in rows if row["environment_id"] == selection.environment_id)
    long_inputs = []
    for replicate in (1, 2, 3):
        raw = tmp_path / f"freeze-long-{replicate}.csv"
        with raw.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=CAMPAIGN_HEADERS, lineterminator="\n")
            writer.writeheader()
            for index in range(240):
                row = dict(base)
                row.update({
                    "timestamp_s": str((index + 1) * 60),
                    "window_start_s": str(index * 60),
                    "window_end_s": str((index + 1) * 60),
                    "flow_dp_source_sample_count": "1200",
                    "co2_source_sample_count": "600",
                    "flow_lpm": "15" if index == 1 else "60" if index == 2 else "30",
                    "pressure_drop_pa": str(20 + replicate * 0.1),
                })
                writer.writerow(row)
        long_inputs.append(FinalistRunInput(context(
            tmp_path, raw, f"V01-R{replicate}", replicate, selection.environment_id, "four_hour"
        )))
    final = finalize_variant(selection_path, tuple(long_inputs), PROTOCOL)
    artifact = tmp_path / "final.json"
    write_final_artifact(artifact, final)
    return selection_path, artifact, final


def test_final_artifact_freezes_selection_bytes_and_semantics(tmp_path):
    selection_path, artifact, final = approved_final(tmp_path)
    original = selection_path.read_text(encoding="utf-8")
    # Any change to the frozen selection file is rejected before replay.
    selection_path.write_text(original + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="selection.*SHA-256"):
        verify_final_artifact(artifact, PROTOCOL)
    selection_path.write_text(original, encoding="utf-8")
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    assert payload["selection"]["sha256"] == digest(selection_path)
    assert payload["selection"]["canonical_digest"]
    assert payload["selection"]["minimal"]["variant_id"] == final.variant_id
    assert verify_final_artifact(artifact, PROTOCOL).status == final.status


def test_final_report_contains_full_custody(tmp_path):
    selection_path, artifact, final = approved_final(tmp_path)
    report = tmp_path / "report.md"
    write_final_report(report, artifact, PROTOCOL)
    text = report.read_text(encoding="utf-8")
    payload = json.loads(artifact.read_text(encoding="utf-8"))

    # Custody hashes: final artifact, frozen selection, eligibility bundles.
    assert digest(artifact) in text
    assert payload["selection"]["sha256"] in text
    assert payload["selection"]["canonical_digest"] in text
    assert payload["eligibility"]["stage30_artifact_sha256"] in text
    assert payload["eligibility"]["stage60_artifact_sha256"] in text

    # Three independent physical units.
    for replicate in (1, 2, 3):
        assert f"V01-R{replicate}" in text

    # 27 checkpoints including the exact opening and closing windows.
    assert "27" in text
    assert "14340" in text and "14400" in text

    # Every required physical metric is reported.
    for label in (
        "Humedad", "Temperatura", "Presión", "CO2",
        "Espacio muerto", "Gotas", "Partículas", "Masa",
    ):
        assert label in text

    # Attempt history and raw provenance.
    assert "Intento" in text
    assert payload["inputs"][0]["flow_dp_raw_sha256"] in text
    assert payload["custody_summaries"][0]["mass_evidence_sha256"] in text

    # Status and safety language preserved.
    assert "APROBADA PARA INTEGRACIÓN" in text
    assert "NO USAR EN HUMANOS" in text


def test_final_artifact_and_report_require_replay(tmp_path):
    # Long raw fixture already contains exact 4 h windows for all environments.
    selection = select_worst_environment(spot_inputs(tmp_path), PROTOCOL, eligibility(tmp_path))
    selection_path = tmp_path / "selection.json"
    write_selection_artifact(selection_path, selection)
    source = ROOT / "tests/fixtures/sample_campaign.csv"
    rows = list(csv.DictReader(source.open(newline="", encoding="utf-8")))
    base = next(row for row in rows if row["environment_id"] == selection.environment_id)
    long_inputs = []
    for replicate in (1, 2, 3):
        raw = tmp_path / f"long-{replicate}.csv"
        with raw.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=CAMPAIGN_HEADERS, lineterminator="\n")
            writer.writeheader()
            generated = []
            for index in range(240):
                row = dict(base)
                row.update({
                    "timestamp_s": str((index + 1) * 60),
                    "window_start_s": str(index * 60),
                    "window_end_s": str((index + 1) * 60),
                    "flow_dp_source_sample_count": "1200",
                    "co2_source_sample_count": "600",
                    "flow_lpm": "15" if index == 1 else "60" if index == 2 else "30",
                    "pressure_drop_pa": str(20 + replicate * 0.1),
                })
                generated.append(row)
            writer.writerows(generated)
        long_inputs.append(FinalistRunInput(context(
            tmp_path, raw, f"V01-R{replicate}", replicate, selection.environment_id, "four_hour"
        )))
    final = finalize_variant(selection_path, tuple(long_inputs), PROTOCOL)
    assert final.status == "APROBADA PARA INTEGRACIÓN"
    assert len(final.checkpoints) == 27
    first = [item for item in final.checkpoints if item.run_id == long_inputs[0].context.run_id]
    assert (first[0].window_start_s, first[0].window_end_s) == (0, 60)
    assert (first[-1].window_start_s, first[-1].window_end_s) == (14340, 14400)
    duplicate_channel = list(long_inputs)
    duplicate_channel[1] = FinalistRunInput(replace(
        duplicate_channel[1].context,
        flow_dp_raw_path=duplicate_channel[0].context.flow_dp_raw_path,
        flow_dp_raw_sha256=duplicate_channel[0].context.flow_dp_raw_sha256,
    ))
    with pytest.raises(ValueError):
        finalize_variant(selection_path, tuple(duplicate_channel), PROTOCOL)
    first_input = long_inputs[0]
    trh_path = first_input.context.trh_raw_path
    original_trh = trh_path.read_bytes()
    for field, value, count, expected_failure in (
        ("inspired_rh_percent", 52, 60, "humidity"),
        ("inspired_temp_c", 13.8, 1, "temperature"),
        ("inlet_temp_c", 6.7, 1, "raw_inlet_environment"),
    ):
        trh_path.write_bytes(original_trh)
        mutate_gzip_rows(trh_path, field, value, count)
        changed = FinalistRunInput(replace(
            first_input.context, trh_raw_sha256=digest(trh_path)
        ))
        replay = _evaluate_long(changed, PROTOCOL)
        assert replay.run.passed is False
        assert any(expected_failure in failure for failure in replay.run.failures)
    trh_path.write_bytes(original_trh)
    dead_path = first_input.context.dead_space_evidence_path
    original_dead_bytes = dead_path.read_bytes()
    original_dead = json.loads(original_dead_bytes.decode("utf-8"))
    unsafe_dead = {**original_dead, "measured_dead_space_ml": 49, "expanded_uncertainty_ml": 2}
    dead_path.write_text(json.dumps(unsafe_dead), encoding="utf-8")
    unsafe_input = FinalistRunInput(replace(
        first_input.context, dead_space_evidence_sha256=digest(dead_path)
    ))
    unsafe_replay = _evaluate_long(unsafe_input, PROTOCOL)
    assert unsafe_replay.run.passed is False
    assert any("dead_space" in failure for failure in unsafe_replay.run.failures)
    for field, value in (("run_id", "WRONG"), ("unit", "L"), ("method", "liquid_fill")):
        dead_path.write_text(json.dumps({**original_dead, field: value}), encoding="utf-8")
        malformed = FinalistRunInput(replace(
            first_input.context, dead_space_evidence_sha256=digest(dead_path)
        ))
        with pytest.raises(ValueError, match="dead-space"):
            _evaluate_long(malformed, PROTOCOL)
    dead_path.write_bytes(original_dead_bytes)
    with pytest.raises(ValueError, match="dead-space SHA-256"):
        _evaluate_long(FinalistRunInput(replace(
            first_input.context, dead_space_evidence_sha256="0" * 64
        )), PROTOCOL)
    invalid_first = FinalistRunInput(replace(
        first_input.context, raw_sha256="0" * 64
    ))
    authorized_second = FinalistRunInput(authorize_repeat(
        tmp_path, invalid_first.context,
        replace(first_input.context, attempt_id=2, repeat_reason="power_loss"),
    ))
    repeated_final = finalize_variant(
        selection_path,
        (invalid_first, authorized_second, *long_inputs[1:]),
        PROTOCOL,
    )
    repeated_decision = next(
        item for item in repeated_final.attempt_history
        if item.unit_id == first_input.context.unit_id
    )
    assert repeated_decision.selected_attempt_id == 2
    assert [item.attempt_id for item in repeated_decision.attempts] == [1, 2]
    artifact = tmp_path / "final.json"
    report = tmp_path / "report.md"
    write_final_artifact(artifact, repeated_final)
    assert verify_final_artifact(artifact, PROTOCOL).status == repeated_final.status
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    recorded = next(
        item for item in payload["attempt_history"]
        if item["unit_id"] == first_input.context.unit_id
    )
    assert recorded["selected_attempt_id"] == 2
    assert [item["attempt_id"] for item in recorded["attempts"]] == [1, 2]
    recorded["attempts"].pop(0)
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        verify_final_artifact(artifact, PROTOCOL)
    write_final_artifact(artifact, repeated_final)
    write_final_report(report, artifact, PROTOCOL)
    assert "APROBADA PARA INTEGRACIÓN" in report.read_text(encoding="utf-8")
    long_inputs[0].context.trh_raw_path.write_text("tampered", encoding="utf-8")
    with pytest.raises(ValueError, match="TRH raw SHA-256"):
        verify_final_artifact(artifact, PROTOCOL)

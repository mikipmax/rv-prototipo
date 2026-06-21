from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from hme_bench.acquisition import read_campaign_measurements

FIXTURE = Path(__file__).parent / "fixtures" / "sample_campaign.csv"
HEADER = (
    "timestamp_s,window_start_s,window_end_s,flow_dp_source_sample_count,co2_source_sample_count,flow_dp_max_source_gap_s,co2_max_source_gap_s,"
    "environment_id,flow_lpm,inlet_temp_c,inlet_rh_percent,"
    "inspired_temp_c,inspired_rh_percent,pressure_drop_pa,"
    "inspired_co2_percent,dead_space_ml,droplets_detected,"
    "particles_above_control"
)
VALID_ROW = "60,0,60,1200,600,0.05,0.1,ac_16,30,16,25,22,60,80,0.7,40,false,false"

def test_reads_typed_campaign_measurements_and_calculates_humidity():
    measurements = read_campaign_measurements(FIXTURE)
    assert len(measurements) == 24
    first = measurements[0]
    assert first.environment_id == "control"
    assert first.flow_lpm == 30.0
    assert first.window_start_s == 0.0
    assert first.window_end_s == 60.0
    assert first.flow_dp_source_sample_count == 1200
    assert first.co2_source_sample_count == 600
    assert first.flow_dp_max_source_gap_s == 0.05
    assert first.co2_max_source_gap_s == 0.1
    assert first.humidity_gain_mg_l == pytest.approx(first.inspired_humidity_mg_l - first.inlet_humidity_mg_l)
    assert first.humidity_gain_mg_l >= 5.0
    with pytest.raises(FrozenInstanceError):
        first.flow_lpm = 60

@pytest.mark.parametrize("header", [HEADER.replace(",flow_lpm", ""), HEADER + ",extra", HEADER.replace("flow_lpm", "timestamp_s")])
def test_campaign_reader_requires_exact_headers(tmp_path, header):
    p = tmp_path / "bad.csv"
    p.write_text(f"{header}\n{VALID_ROW}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="encabezado"):
        read_campaign_measurements(p)

@pytest.mark.parametrize("value", ["0", "1", "yes", ""])
def test_campaign_reader_accepts_only_literal_booleans(tmp_path, value):
    p = tmp_path / "bad_bool.csv"
    row = VALID_ROW.replace(",false,false", f",{value},false")
    p.write_text(f"{HEADER}\n{row}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"fila 2.*droplets_detected"):
        read_campaign_measurements(p)

def test_campaign_reader_accepts_case_insensitive_booleans_and_bom(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_text(f"{HEADER}\n{VALID_ROW.replace(',false,false', ',TRUE,False')}\n", encoding="utf-8-sig")
    m = read_campaign_measurements(p)[0]
    assert m.droplets_detected is True
    assert m.particles_above_control is False

@pytest.mark.parametrize(("old", "new", "field"), [
    (",16,25,22,", ",51,25,22,", "inlet_temp_c"),
    (",16,25,22,", ",16,-1,22,", "inlet_rh_percent"),
    (",80,0.7,40,", ",NaN,0.7,40,", "pressure_drop_pa"),
    ("0.1,ac_16,", "0.1,,", "environment_id"),
])
def test_campaign_reader_rejects_invalid_values_contextually(tmp_path, old, new, field):
    p = tmp_path / "bad.csv"
    p.write_text(f"{HEADER}\n{VALID_ROW.replace(old, new)}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=rf"fila 2.*{field}"):
        read_campaign_measurements(p)

def test_campaign_reader_contextualizes_malformed_csv(tmp_path):
    p = tmp_path / "malformed.csv"
    p.write_text(f'"{HEADER}\n{VALID_ROW}\n', encoding="utf-8")
    with pytest.raises(ValueError, match=r"CSV invalido.*linea"):
        read_campaign_measurements(p)


@pytest.mark.parametrize("count", ["36000.0", "true", "-1", ""])
def test_campaign_reader_requires_strict_integer_source_count(tmp_path, count):
    p = tmp_path / "bad_count.csv"
    row = VALID_ROW.replace(",1200,600,0.05,0.1,ac_16", f",1200,{count},0.05,0.1,ac_16")
    p.write_text(f"{HEADER}\n{row}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"fila 2.*source_sample_count"):
        read_campaign_measurements(p)


@pytest.mark.parametrize("gap", ["-0.1", "NaN", "inf"])
def test_campaign_reader_rejects_invalid_source_gap(tmp_path, gap):
    p = tmp_path / "bad_gap.csv"
    row = VALID_ROW.replace(",0.05,0.1,ac_16", f",0.05,{gap},ac_16")
    p.write_text(f"{HEADER}\n{row}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"fila 2.*max_source_gap_s"):
        read_campaign_measurements(p)


def test_campaign_reader_keeps_channel_counts_distinct(tmp_path):
    p = tmp_path / "channels.csv"
    p.write_text(f"{HEADER}\n{VALID_ROW}\n", encoding="utf-8")
    m = read_campaign_measurements(p)[0]
    assert m.flow_dp_source_sample_count == 1200
    assert m.co2_source_sample_count == 600

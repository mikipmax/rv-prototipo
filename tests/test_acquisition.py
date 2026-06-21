from pathlib import Path

import pytest

from hme_bench.acquisition import read_samples


FIXTURE = Path(__file__).parent / "fixtures" / "sample_run.csv"
HEADER = (
    "timestamp_s,environment_id,flow_lpm,inlet_temp_c,inlet_rh_percent,"
    "inspired_temp_c,inspired_rh_percent"
)
VALID_ROW = "0.0,ac_16,30.0,16.0,25.0,21.0,50.0"


def test_read_samples_normalizes_measurements_and_adds_absolute_humidity():
    samples = read_samples(FIXTURE)

    assert len(samples) == 2
    assert samples[0]["environment_id"] == "ac_16"
    assert samples[1]["flow_lpm"] == pytest.approx(30.1)
    assert samples[0]["inspired_humidity_mg_l"] > samples[0]["inlet_humidity_mg_l"]


@pytest.mark.parametrize(
    "header",
    [
        HEADER.replace(",flow_lpm", ""),
        HEADER + ",unknown",
        HEADER.replace("flow_lpm", "timestamp_s"),
        "",
    ],
)
def test_read_samples_rejects_non_exact_headers(tmp_path, header):
    csv_path = tmp_path / "bad_header.csv"
    csv_path.write_text(f"{header}\n{VALID_ROW}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="encabezado"):
        read_samples(csv_path)


def test_read_samples_allows_header_only_file(tmp_path):
    csv_path = tmp_path / "empty_run.csv"
    csv_path.write_text(f"{HEADER}\n", encoding="utf-8")

    assert read_samples(csv_path) == []


def test_read_samples_rejects_empty_environment_id_with_context(tmp_path):
    csv_path = tmp_path / "empty_environment.csv"
    csv_path.write_text(
        f"{HEADER}\n0.0,,30.0,16.0,25.0,21.0,50.0\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match=r"fila 2.*environment_id"):
        read_samples(csv_path)


@pytest.mark.parametrize("bad_value", ["", "not-a-number", "NaN", "inf", "-inf"])
def test_read_samples_rejects_invalid_numeric_values_with_context(tmp_path, bad_value):
    csv_path = tmp_path / "bad_number.csv"
    csv_path.write_text(
        f"{HEADER}\n0.0,ac_16,{bad_value},16.0,25.0,21.0,50.0\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match=r"fila 2.*flow_lpm"):
        read_samples(csv_path)


@pytest.mark.parametrize(
    ("field", "row"),
    [
        ("inlet_rh_percent", "0.0,ac_16,30.0,16.0,101.0,21.0,50.0"),
        ("inspired_rh_percent", "0.0,ac_16,30.0,16.0,25.0,21.0,-0.1"),
    ],
)
def test_read_samples_contextualizes_relative_humidity_errors(tmp_path, field, row):
    csv_path = tmp_path / "bad_rh.csv"
    csv_path.write_text(f"{HEADER}\n{row}\n", encoding="utf-8")

    with pytest.raises(ValueError, match=rf"fila 2.*{field}"):
        read_samples(csv_path)


def test_read_samples_accepts_utf8_bom(tmp_path):
    csv_path = tmp_path / "bom.csv"
    csv_path.write_text(f"{HEADER}\n{VALID_ROW}\n", encoding="utf-8-sig")

    assert len(read_samples(csv_path)) == 1


def test_read_samples_contextualizes_malformed_csv(tmp_path):
    csv_path = tmp_path / "malformed.csv"
    csv_path.write_text(f'"{HEADER}\n{VALID_ROW}\n', encoding="utf-8")

    with pytest.raises(ValueError, match=r"CSV invalido.*linea"):
        read_samples(csv_path)


@pytest.mark.parametrize(
    ("field", "row"),
    [
        ("inlet_temp_c", "0.0,ac_16,30.0,-273.15,25.0,21.0,50.0"),
        ("inspired_temp_c", "0.0,ac_16,30.0,16.0,25.0,-237.3,50.0"),
        ("inlet_temp_c", "0.0,ac_16,30.0,50.1,25.0,21.0,50.0"),
    ],
)
def test_read_samples_rejects_temperatures_outside_instrument_range(
    tmp_path, field, row
):
    csv_path = tmp_path / "bad_temperature.csv"
    csv_path.write_text(f"{HEADER}\n{row}\n", encoding="utf-8")

    with pytest.raises(ValueError, match=rf"fila 2.*{field}"):
        read_samples(csv_path)

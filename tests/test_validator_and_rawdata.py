from pathlib import Path

import pytest

import main as cli_main
from modules.models import SurveyPoint
from modules.rawdata_serializer import RawDataError, RawDataSerializer
from modules.validator import ValidationError, normalize_points, validate_points


def test_normalize_and_validate_points_ok():
    pts = normalize_points([SurveyPoint(" p1 ", 500000, 2400000, 10.0, code=" edge ")])
    validated = validate_points(pts)
    assert validated[0].point_name == "P1"
    assert validated[0].code == "edge"


@pytest.mark.parametrize(
    "bad_points",
    [
        [],
        [SurveyPoint("P1", 500000, 2400000, 10.0), SurveyPoint("P1", 500010, 2400000, 10.0)],
        [SurveyPoint("نقطة1", 500000, 2400000, 10.0)],
        [SurveyPoint("P1", 0.0, 0.0, 10.0)],
    ],
)
def test_validate_points_rejects_invalid_input(bad_points):
    with pytest.raises(ValidationError):
        validate_points(bad_points)


def test_rawdata_serializer_rejects_oversized_x01_record():
    huge_name = "A" * 260
    pt = SurveyPoint(huge_name, 500000.0, 2400000.0, 10.0)
    with pytest.raises(RawDataError, match="255-byte"):
        RawDataSerializer._serialize_x01_record(pt, 2, 0)
    with pytest.raises(RawDataError, match="255-byte"):
        RawDataSerializer._serialize_x01_name_entry(pt, 2, False)


def test_cli_prints_only_zip_path(monkeypatch, capsys, tmp_path):
    csv_file = tmp_path / "pts.csv"
    csv_file.write_text("NAME,EASTING,NORTHING,ELEVATION\nP1,500100,2400000,10\n", encoding="utf-8")
    expected_zip = tmp_path / "out.zip"
    expected_log = tmp_path / "out.log"

    def fake_build_output_package(**kwargs):
        return expected_zip, expected_log

    monkeypatch.setattr(cli_main, "build_output_package", fake_build_output_package)
    monkeypatch.setattr(
        "sys.argv",
        [
            "main.py",
            "--job-name",
            "PLOT1",
            "--input-file",
            str(csv_file),
            "--template-dir",
            str(tmp_path),
            "--output-dir",
            str(tmp_path),
        ],
    )
    cli_main.main()
    captured = capsys.readouterr()
    assert captured.out.strip() == str(expected_zip)

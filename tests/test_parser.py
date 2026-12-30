from pathlib import Path

import pytest

from modules.parser import ParseError, load_points_file, parse_delimited_text

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_parse_delimited_english_csv():
    text = (
        "NAME,EASTING,NORTHING,ELEVATION,CODE\n"
        "P1,500100.1234,2400000.5678,10.25,EDGE\n"
        "P2,500120.0000,2400000.5678,10.30,EDGE\n"
    )
    points = parse_delimited_text(text, input_mode="utm")
    assert len(points) == 2
    assert points[0].point_name == "P1"
    assert points[0].easting == pytest.approx(500100.1234)
    assert points[0].northing == pytest.approx(2400000.5678)
    assert points[0].elevation == pytest.approx(10.25)
    assert points[0].code == "EDGE"


def test_parse_delimited_arabic_headers():
    text = (
        "اسم النقطة,شرقيات,شماليات,منسوب\n"
        "P1,500100,2400000,10.5\n"
        "P2,500120,2400000,10.6\n"
    )
    points = parse_delimited_text(text, input_mode="utm")
    assert len(points) == 2
    assert points[1].point_name == "P2"
    assert points[1].elevation == pytest.approx(10.6)


def test_load_sample_csv_files():
    utm_points = load_points_file(EXAMPLES_DIR / "sample_points.csv", input_mode="utm")
    assert len(utm_points) == 4
    assert utm_points[0].point_name == "GPS0001"

    latlon_points = load_points_file(EXAMPLES_DIR / "sample_points_latlon.csv", input_mode="latlon", zone_text="37 North")
    assert len(latlon_points) == 4
    assert latlon_points[0].latitude == pytest.approx(21.7)
    assert latlon_points[0].longitude == pytest.approx(39.0)
    assert latlon_points[0].easting == pytest.approx(500000.0, abs=0.01)


def test_load_sample_arabic_excel():
    pytest.importorskip("openpyxl")
    points = load_points_file(EXAMPLES_DIR / "sample_points_ar.xlsx", input_mode="utm")
    assert len(points) >= 1


def test_parse_invalid_numeric_raises():
    text = "NAME,EASTING,NORTHING,ELEVATION\nP1,abc,2400000,10.0\n"
    with pytest.raises(ParseError):
        parse_delimited_text(text, input_mode="utm")

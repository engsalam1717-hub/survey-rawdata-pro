from datetime import date

import pytest

from modules.cad_exporter import build_dxf_bytes, build_polyline_only_dxf_bytes, build_scr
from modules.models import ProjectSettings, SurveyPoint


def _sample_data():
    settings = ProjectSettings(
        job_name="PLOT1",
        creation_date=date(2026, 1, 1),
        show_coordinate_label=True,
        show_point_code=True,
    )
    points = [
        SurveyPoint("P1", 500100.12345, 2400000.98765, 10.5, code="EDGE"),
        SurveyPoint("P2", 500120.0, 2400000.0, 10.6, code="EDGE"),
        SurveyPoint("P3", 500120.0, 2400030.0, 10.7, code="CORNER"),
    ]
    return settings, points


def test_build_scr_contains_non_osnap_layers_and_4_decimal_coords():
    settings, points = _sample_data()
    scr = build_scr(points, settings)
    assert "_.UNDO _Begin" in scr
    assert "_.UNDO _End" in scr
    assert "_non 500100.1235,2400000.9877,10.5000" in scr
    assert 'P1 [EDGE]' in scr
    assert "E=500100.1235 N=2400000.9877" in scr


def test_build_scr_respects_hide_coords_and_code():
    settings, points = _sample_data()
    settings.show_coordinate_label = False
    settings.show_point_code = False
    scr = build_scr(points, settings)
    assert "E=500100.1235" not in scr
    assert "[EDGE]" not in scr


def test_build_dxf_bytes_produces_valid_dxf():
    pytest.importorskip("ezdxf")
    settings, points = _sample_data()
    dxf_bytes = build_dxf_bytes(points, settings)
    poly_bytes = build_polyline_only_dxf_bytes(points, settings)
    assert b"SECTION" in dxf_bytes
    assert b"EOF" in dxf_bytes
    assert b"P1 [EDGE]" in dxf_bytes
    assert b"P1 [EDGE]" not in poly_bytes

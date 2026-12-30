from modules.models import SurveyPoint
from modules.qa_qc import analyze_raw_rows


def _pt(name: str, e: float, n: float, z: float = 10.0) -> SurveyPoint:
    return SurveyPoint(point_name=name, easting=e, northing=n, elevation=z)


def test_valid_ccw_rectangle_has_no_errors():
    points = [
        _pt("P1", 500000, 2400000),
        _pt("P2", 500020, 2400000),
        _pt("P3", 500020, 2400030),
        _pt("P4", 500000, 2400030),
    ]
    rows = [
        {"point_name": p.point_name, "easting": str(p.easting), "northing": str(p.northing), "elevation": str(p.elevation)}
        for p in points
    ]
    report = analyze_raw_rows(rows, input_mode="utm", points=points)
    assert report.error_count == 0
    assert report.outlier_count == 0
    assert report.self_intersections == 0
    assert report.orientation == "CCW"


def test_duplicate_name_and_coords_and_missing_values():
    rows = [
        {"point_name": "P1", "easting": "500000", "northing": "2400000", "elevation": "10.0"},
        {"point_name": "P1", "easting": "500000", "northing": "2400000", "elevation": "10.0"},
        {"point_name": "", "easting": "500020", "northing": "2400000", "elevation": ""},
    ]
    report = analyze_raw_rows(rows, input_mode="utm", points=[])
    assert report.duplicate_names == 1
    assert report.duplicate_coordinates == 1
    assert report.missing_value_rows == 1
    assert any(item.code == "MISSING_Z" for item in report.items)


def test_segment_outlier_catches_500m_error_on_small_plot():
    points = [
        _pt("P1", 500000, 2400000),
        _pt("P2", 500020, 2400000),
        _pt("P3", 500020, 2400020),
        _pt("P4", 500520, 2400020),  # 500 m stray point on ~20 m plot
        _pt("P5", 500000, 2400020),
    ]
    report = analyze_raw_rows([], input_mode="utm", points=points)
    assert report.outlier_count >= 1
    assert any(item.code == "SEGMENT_OUTLIER" for item in report.items)


def test_bowtie_self_intersection_detected():
    points = [
        _pt("P1", 0, 0),
        _pt("P2", 10, 10),
        _pt("P3", 10, 0),
        _pt("P4", 0, 10),
    ]
    report = analyze_raw_rows([], input_mode="utm", points=points)
    assert report.self_intersections >= 1
    assert any(item.code == "SELF_INTERSECTION" and item.severity == "ERROR" for item in report.items)


def test_collinear_overlapping_segments_detected():
    points = [
        _pt("P1", 0, 0),
        _pt("P2", 10, 0),
        _pt("P3", 10, 5),
        _pt("P4", 2, 0),
        _pt("P5", 8, 0),
        _pt("P6", 0, 5),
    ]
    report = analyze_raw_rows([], input_mode="utm", points=points)
    assert report.self_intersections >= 1
    assert any(item.code == "SELF_INTERSECTION" and item.severity == "ERROR" for item in report.items)

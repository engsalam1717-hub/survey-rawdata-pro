from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import median
from typing import Iterable

from .models import SurveyPoint


@dataclass(slots=True)
class QAQCItem:
    severity: str
    code: str
    message: str
    row_number: int | None = None
    point_name: str | None = None


@dataclass(slots=True)
class QAQCReport:
    items: list[QAQCItem]
    valid_points: list[SurveyPoint]
    duplicate_names: int
    duplicate_coordinates: int
    missing_value_rows: int
    outlier_count: int
    self_intersections: int
    is_closed_explicitly: bool
    orientation: str

    @property
    def error_count(self) -> int:
        return sum(1 for item in self.items if item.severity == 'ERROR')

    @property
    def warning_count(self) -> int:
        return sum(1 for item in self.items if item.severity == 'WARNING')

    @property
    def info_count(self) -> int:
        return sum(1 for item in self.items if item.severity == 'INFO')


def _coerce_float(value: str | float | int | None) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(',', '')
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def _distance(a: SurveyPoint, b: SurveyPoint) -> float:
    return math.hypot(b.easting - a.easting, b.northing - a.northing)


def _signed_area(points: list[SurveyPoint]) -> float:
    if len(points) < 3:
        return 0.0
    area2 = 0.0
    for a, b in zip(points, points[1:] + [points[0]]):
        area2 += a.easting * b.northing - b.easting * a.northing
    return area2 / 2.0


def _segments(points: list[SurveyPoint]) -> list[tuple[SurveyPoint, SurveyPoint, int]]:
    if len(points) < 2:
        return []
    close = len(points) >= 3
    pairs = list(zip(points, points[1:] + ([points[0]] if close else [])))
    return [(a, b, idx + 1) for idx, (a, b) in enumerate(pairs)]


def _orientation(ax: float, ay: float, bx: float, by: float, cx: float, cy: float, eps: float = 1e-9) -> int:
    cross = (by - ay) * (cx - ax) - (bx - ax) * (cy - ay)
    if abs(cross) <= eps:
        return 0
    return 1 if cross > 0 else -1


def _on_segment_strict_overlap(a1: tuple[float, float], a2: tuple[float, float], b1: tuple[float, float], b2: tuple[float, float], eps: float = 1e-9) -> bool:
    if abs(a2[0] - a1[0]) >= abs(a2[1] - a1[1]):
        lo_a, hi_a = sorted((a1[0], a2[0]))
        lo_b, hi_b = sorted((b1[0], b2[0]))
    else:
        lo_a, hi_a = sorted((a1[1], a2[1]))
        lo_b, hi_b = sorted((b1[1], b2[1]))
    return min(hi_a, hi_b) - max(lo_a, lo_b) > eps


def _segments_intersect(a1, a2, b1, b2) -> bool:
    if a1 == b1 or a1 == b2 or a2 == b1 or a2 == b2:
        return False
    o1 = _orientation(*a1, *a2, *b1)
    o2 = _orientation(*a1, *a2, *b2)
    o3 = _orientation(*b1, *b2, *a1)
    o4 = _orientation(*b1, *b2, *a2)
    if o1 != o2 and o3 != o4 and 0 not in (o1, o2, o3, o4):
        return True
    if o1 == 0 and o2 == 0 and o3 == 0 and o4 == 0:
        return _on_segment_strict_overlap(a1, a2, b1, b2)
    return False


def analyze_raw_rows(rows: Iterable[dict[str, str]], *, input_mode: str, points: list[SurveyPoint]) -> QAQCReport:
    raw_rows = list(rows)
    items: list[QAQCItem] = []
    duplicate_names = 0
    duplicate_coordinates = 0
    missing_value_rows = 0
    outlier_count = 0
    self_intersections = 0

    seen_names: dict[str, int] = {}
    seen_coords: dict[tuple[float, float, float], int] = {}

    for idx, row in enumerate(raw_rows, start=1):
        name = str(row.get('point_name', '')).strip()
        coord1 = str(row.get('latitude' if input_mode == 'latlon' else 'easting', '')).strip()
        coord2 = str(row.get('longitude' if input_mode == 'latlon' else 'northing', '')).strip()
        elev = str(row.get('elevation', '')).strip()
        if not name or not coord1 or not coord2:
            missing_value_rows += 1
            items.append(QAQCItem('ERROR', 'MISSING_REQUIRED', 'Missing point name or coordinate value.', idx, name or None))
        if not elev:
            items.append(QAQCItem('WARNING', 'MISSING_Z', 'Elevation is empty. Program will not accept export until Z is provided.', idx, name or None))
        if name:
            if name in seen_names:
                duplicate_names += 1
                items.append(QAQCItem('ERROR', 'DUPLICATE_NAME', f"Duplicate point name '{name}'.", idx, name))
            else:
                seen_names[name] = idx

        v1 = _coerce_float(coord1)
        v2 = _coerce_float(coord2)
        vz = _coerce_float(elev)
        if coord1 and v1 is None or coord2 and v2 is None or elev and vz is None:
            items.append(QAQCItem('ERROR', 'INVALID_NUMERIC', 'One or more numeric values are invalid.', idx, name or None))
            continue
        if v1 is not None and v2 is not None and vz is not None:
            key = (round(v1, 9), round(v2, 9), round(vz, 4))
            if key in seen_coords:
                duplicate_coordinates += 1
                items.append(QAQCItem('WARNING', 'DUPLICATE_COORD', 'Another row has identical coordinates and elevation.', idx, name or None))
            else:
                seen_coords[key] = idx

    if points:
        lengths = [_distance(a, b) for a, b, _ in _segments(points)]
        if lengths:
            med = median(lengths)
            threshold = max(med * 5.0, 100.0) if med > 0 else 100.0
            for (a, b, seg_index), length in zip(_segments(points), lengths):
                if length > threshold:
                    outlier_count += 1
                    items.append(QAQCItem('WARNING', 'SEGMENT_OUTLIER', f'Segment {seg_index} length {length:.3f} m looks abnormally large.', seg_index, a.point_name))

        orientation = 'COLLINEAR'
        signed_area = _signed_area(points)
        if signed_area > 0:
            orientation = 'CCW'
        elif signed_area < 0:
            orientation = 'CW'
        else:
            orientation = 'COLLINEAR'

        explicit_closed = False
        if len(points) >= 2:
            explicit_closed = _distance(points[0], points[-1]) < 1e-6
            items.append(QAQCItem('INFO', 'POLYGON_CLOSURE', 'Polygon is explicitly closed by repeating the first point.' if explicit_closed else 'Polygon is open in input and will be closed logically during analysis/export.', None, None))
        if orientation != 'COLLINEAR':
            items.append(QAQCItem('INFO', 'POINT_ORDER', f'Point order orientation = {orientation}.', None, None))
        else:
            items.append(QAQCItem('WARNING', 'POINT_ORDER', 'Polygon area is near zero or points are collinear.', None, None))

        coords = [(p.easting, p.northing) for p in points]
        segs = list(zip(coords, coords[1:] + ([coords[0]] if len(points) >= 3 else [])))
        for i, (a1, a2) in enumerate(segs):
            for j, (b1, b2) in enumerate(segs):
                if j <= i + 1:
                    continue
                if i == 0 and j == len(segs) - 1:
                    continue
                if _segments_intersect(a1, a2, b1, b2):
                    self_intersections += 1
                    items.append(QAQCItem('ERROR', 'SELF_INTERSECTION', f'Segments {i+1} and {j+1} intersect.', None, None))
        if self_intersections == 0 and len(points) >= 4:
            items.append(QAQCItem('INFO', 'SELF_INTERSECTION', 'No self-intersection detected.', None, None))
    else:
        orientation = 'UNKNOWN'
        explicit_closed = False

    return QAQCReport(
        items=items,
        valid_points=points,
        duplicate_names=duplicate_names,
        duplicate_coordinates=duplicate_coordinates,
        missing_value_rows=missing_value_rows,
        outlier_count=outlier_count,
        self_intersections=self_intersections,
        is_closed_explicitly=explicit_closed,
        orientation=orientation,
    )

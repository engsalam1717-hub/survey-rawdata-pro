from __future__ import annotations

import math
from dataclasses import dataclass

from .models import SurveyPoint


@dataclass(slots=True)
class EdgeInfo:
    index: int
    start_point: str
    end_point: str
    length: float
    azimuth_deg: float
    bearing_text: str
    classification: str


@dataclass(slots=True)
class BoundaryAnalysis:
    area: float
    perimeter: float
    north_length: float
    south_length: float
    east_length: float
    west_length: float
    edges: list[EdgeInfo]
    orientation: str


def _bearing_text(azimuth_deg: float) -> str:
    az = azimuth_deg % 360.0
    if az <= 90:
        angle = az
        return f"N {angle:.2f}° E"
    if az <= 180:
        angle = 180 - az
        return f"S {angle:.2f}° E"
    if az <= 270:
        angle = az - 180
        return f"S {angle:.2f}° W"
    angle = 360 - az
    return f"N {angle:.2f}° W"


def analyze_boundary(points: list[SurveyPoint]) -> BoundaryAnalysis:
    if len(points) < 2:
        return BoundaryAnalysis(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, [], 'UNKNOWN')

    coords = [(p.easting, p.northing) for p in points]
    closed_coords = coords + [coords[0]] if len(points) >= 3 else coords
    centroid_e = sum(x for x, _ in coords) / len(coords)
    centroid_n = sum(y for _, y in coords) / len(coords)

    area2 = 0.0
    for (x1, y1), (x2, y2) in zip(closed_coords[:-1], closed_coords[1:]):
        area2 += x1 * y2 - x2 * y1
    area = abs(area2) * 0.5 if len(points) >= 3 else 0.0
    orientation = 'CCW' if area2 > 0 else 'CW' if area2 < 0 else 'COLLINEAR'

    north = south = east = west = perimeter = 0.0
    edges: list[EdgeInfo] = []

    edge_iter = list(zip(points, points[1:] + ([points[0]] if len(points) >= 3 else [])))
    for idx, (start, end) in enumerate(edge_iter, start=1):
        dx = end.easting - start.easting
        dy = end.northing - start.northing
        length = math.hypot(dx, dy)
        if length <= 0:
            continue
        perimeter += length
        azimuth = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
        mid_e = (start.easting + end.easting) / 2.0
        mid_n = (start.northing + end.northing) / 2.0

        if abs(dx) >= abs(dy):
            classification = 'north' if mid_n >= centroid_n else 'south'
        else:
            classification = 'east' if mid_e >= centroid_e else 'west'

        if classification == 'north':
            north += length
        elif classification == 'south':
            south += length
        elif classification == 'east':
            east += length
        else:
            west += length

        edges.append(
            EdgeInfo(
                index=idx,
                start_point=start.point_name,
                end_point=end.point_name,
                length=length,
                azimuth_deg=azimuth,
                bearing_text=_bearing_text(azimuth),
                classification=classification,
            )
        )

    return BoundaryAnalysis(area, perimeter, north, south, east, west, edges, orientation)

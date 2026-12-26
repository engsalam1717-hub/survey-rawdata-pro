from __future__ import annotations

import re
from typing import Iterable

from .models import SurveyPoint

POINT_NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,24}$")


class ValidationError(ValueError):
    pass



def normalize_point_name(name: str) -> str:
    value = name.strip().upper().replace(" ", "_")
    return value



def normalize_points(points: Iterable[SurveyPoint]) -> list[SurveyPoint]:
    normalized: list[SurveyPoint] = []
    for point in points:
        normalized.append(
            SurveyPoint(
                point_name=normalize_point_name(point.point_name),
                easting=float(point.easting),
                northing=float(point.northing),
                elevation=float(point.elevation),
                code=point.code.strip(),
                latitude=None if point.latitude is None else float(point.latitude),
                longitude=None if point.longitude is None else float(point.longitude),
            )
        )
    return normalized



def validate_points(points: Iterable[SurveyPoint]) -> list[SurveyPoint]:
    validated = list(points)
    if not validated:
        raise ValidationError("The point list is empty.")

    seen: set[str] = set()
    for index, point in enumerate(validated, start=1):
        if not point.point_name:
            raise ValidationError(f"Point name is empty at row {index}.")
        if not POINT_NAME_RE.match(point.point_name):
            raise ValidationError(
                f"Invalid point name '{point.point_name}'. Use English letters, numbers, dash, underscore, or dot only, max 24 chars."
            )
        if point.point_name in seen:
            raise ValidationError(f"Duplicate point name '{point.point_name}'.")
        seen.add(point.point_name)
        if abs(point.easting) < 0.001 and abs(point.northing) < 0.001:
            raise ValidationError(f"Point '{point.point_name}' has invalid Easting/Northing near zero.")
    return validated

"""Reads polylines from a DXF file so their vertices can be used as survey points."""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from .models import SurveyPoint
from .parser import ParseError

SAME_POINT_TOLERANCE = 0.001


@dataclass(slots=True)
class DxfPolyline:
    layer: str
    vertices: list[tuple[float, float, float]]
    closed: bool
    has_arcs: bool

    @property
    def area(self) -> float:
        if len(self.vertices) < 3:
            return 0.0
        x0, y0, _ = self.vertices[0]
        shifted = [(x - x0, y - y0) for x, y, _ in self.vertices]
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(shifted, shifted[1:] + shifted[:1]))) / 2.0

    @property
    def length(self) -> float:
        ends = self.vertices[1:] + (self.vertices[:1] if self.closed else [])
        return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(self.vertices, ends))


def _same(a: tuple[float, float, float], b: tuple[float, float, float]) -> bool:
    return abs(a[0] - b[0]) < SAME_POINT_TOLERANCE and abs(a[1] - b[1]) < SAME_POINT_TOLERANCE


def _clean(vertices: list[tuple[float, float, float]], closed: bool) -> tuple[list[tuple[float, float, float]], bool]:
    result: list[tuple[float, float, float]] = []
    for vertex in vertices:
        if not result or not _same(result[-1], vertex):
            result.append(vertex)
    if len(result) >= 4 and _same(result[0], result[-1]):
        result.pop()
        closed = True
    return result, closed


def _read(path: Path):
    try:
        import ezdxf
        from ezdxf import recover
    except Exception as exc:  # pragma: no cover
        raise ParseError("استيراد DXF محتاج مكتبة ezdxf.") from exc
    if path.suffix.lower() == ".dwg":
        raise ParseError("ملف DWG مش مدعوم. احفظه من الأوتوكاد بصيغة DXF واستورده.")
    try:
        return ezdxf.readfile(path)
    except (ezdxf.DXFError, UnicodeError):
        try:
            return recover.readfile(path)[0]
        except ezdxf.DXFError as exc:
            raise ParseError("الملف مش DXF سليم.") from exc
    except OSError as exc:
        raise ParseError("الملف مش DXF سليم أو مش قادر أفتحه.") from exc


def _entities(container, depth: int = 0):
    for entity in container:
        if entity.dxftype() == "INSERT" and depth < 5:
            yield from _entities(entity.virtual_entities(), depth + 1)
        else:
            yield entity


def read_polylines(path: Path) -> list[DxfPolyline]:
    found: list[DxfPolyline] = []
    for entity in _entities(_read(path).modelspace()):
        kind = entity.dxftype()
        if kind == "LWPOLYLINE":
            raw = [(p.x, p.y, p.z) for p in entity.vertices_in_wcs()]
            closed, arcs = bool(entity.closed), bool(entity.has_arc)
        elif kind == "POLYLINE" and (entity.is_2d_polyline or entity.is_3d_polyline):
            raw = [(p.x, p.y, p.z) for p in entity.points_in_wcs()]
            closed, arcs = bool(entity.is_closed), bool(entity.has_arc)
        else:
            continue
        vertices, closed = _clean(raw, closed)
        if len(vertices) >= 2:
            found.append(DxfPolyline(entity.dxf.layer, vertices, closed, arcs))
    if not found:
        raise ParseError("مفيش بولي لاين في الملف. لو الحدود مرسومة خطوط منفصلة، اعملها JOIN في الأوتوكاد الأول.")
    return sorted(found, key=lambda line: line.area, reverse=True)


def polyline_to_points(polyline: DxfPolyline) -> tuple[list[SurveyPoint], list[str]]:
    points = [SurveyPoint(f"P{i}", x, y, z) for i, (x, y, z) in enumerate(polyline.vertices, start=1)]
    notes = []
    if polyline.has_arcs:
        notes.append("تنبيه: البولي لاين فيه أقواس، واتاخد منها نقط البداية والنهاية بس، فالمساحة هتختلف عن الرسم.")
    if all(point.elevation == 0 for point in points):
        notes.append("تنبيه: البولي لاين من غير منسوب، فالمنسوب 0 لكل النقط. عدّله في الجدول لو عندك المنسوب.")
    if any(not (100_000 <= p.easting <= 900_000 and 0 <= p.northing <= 10_000_000) for p in points):
        notes.append("تنبيه: إحداثيات الرسم مش في مدى UTM، راجع إن الرسم على إحداثياته الحقيقية.")
    return points, notes

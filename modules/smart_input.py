"""Turns loosely formatted coordinate input into clean survey points.

Accepts one value per line, bare pairs, or full tables, recognises Lat/Long by the values
themselves, fixes swapped Lat/Long, drops a repeated closing point, and fills in missing
names and elevations. Everything it changes is reported in `SmartResult.notes`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .coordinates import latlon_to_utm, resolve_zone_and_hemisphere
from .models import SurveyPoint
from .parser import CANONICAL_HEADERS, ParseError, _normalize_header
from .validator import normalize_points, validate_points

MAX_LATLON_SPREAD_DEG = 2.0
ZONE_HALF_WIDTH_DEG = 3.5
CLOSING_TOLERANCE_M = 0.001
FIELDS = {"point_name", "easting", "northing", "elevation", "code", "latitude", "longitude"}
X_FIELDS = {"easting", "longitude"}
Y_FIELDS = {"northing", "latitude"}
THOUSANDS_RE = re.compile(r"^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$")


@dataclass(slots=True)
class SmartResult:
    points: list[SurveyPoint]
    mode: str
    notes: list[str] = field(default_factory=list)


def _number(text: str) -> float | None:
    cleaned = str(text).strip()
    if THOUSANDS_RE.match(cleaned):
        cleaned = cleaned.replace(",", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if value == value and abs(value) != float("inf") else None


def _canonical(cell: str) -> str | None:
    name = CANONICAL_HEADERS.get(_normalize_header(cell))
    return name if name in FIELDS else None


def _split_line(line: str) -> list[str]:
    line = line.strip(" ")
    if "\t" in line:
        cells = [cell.strip() for cell in line.split("\t")]
    elif ";" in line:
        cells = [cell.strip() for cell in line.split(";")]
    elif THOUSANDS_RE.match(line):
        cells = [line]
    elif "," in line:
        cells = [cell.strip() for cell in line.split(",")]
    else:
        cells = line.split()
    while cells and not cells[-1]:
        cells.pop()
    return cells


def _header_cells(line: str) -> list[str] | None:
    """Canonical names when every cell of the line is a known column title, else None."""
    for cells in (_split_line(line), re.split(r"\s{2,}", line.strip())):
        names = [_canonical(cell) for cell in cells]
        if names and all(names):
            return [name for name in names if name]
    return None


def _table_header(line: str) -> list[str] | None:
    """Titles of a table that may also hold columns the program does not know."""
    names = [_canonical(cell) or f"_{index}" for index, cell in enumerate(_split_line(line))]
    if X_FIELDS & set(names) and Y_FIELDS & set(names):
        return names
    return None


def _names_first(rows: list[list[str]]) -> bool:
    """Whether three-column rows are Name, X, Y rather than X, Y, Z."""
    if any(_number(row[0]) is None for row in rows):
        return True
    if not all(re.fullmatch(r"\d+", row[0]) for row in rows) or len({row[0] for row in rows}) != len(rows):
        return False
    tail = [(_number(row[1]), _number(row[2])) for row in rows]
    if any(a is None or b is None for a, b in tail):
        return False
    if all(abs(a) > 1000 and abs(b) > 1000 for a, b in tail):
        return True
    return all("." in row[1] and "." in row[2] for row in rows) and _looks_latlon(tail)


def _text_to_rows(text: str) -> list[dict[str, str]]:
    text = text.replace("\ufeff", "").replace("\u00a0", " ").replace("\u066b", ".").replace("\u066c", ",")
    text = re.sub(r"[\u200e\u200f\u202a-\u202e]", "", text)
    lines = [line.rstrip("\r") for line in text.split("\n") if line.strip()]
    if not lines:
        raise ParseError("مفيش إحداثيات في النص.")

    header: list[str] = []
    start = 0
    for index, line in enumerate(lines):
        if any(_number(cell) is not None for cell in _split_line(line)):
            break
        cells = _header_cells(line)
        if cells and not set(cells) & set(header):
            header += cells
            start = index + 1
            continue
        table = _table_header(line)
        if table:
            header = table
        elif header:
            break
        start = index + 1

    body = [_split_line(line) for line in lines[start:]]
    body = [cells for cells in body if any(cells)]
    if not body:
        raise ParseError("مفيش أرقام إحداثيات في النص.")

    if len(body) == 1 and len(body[0]) >= 6 and all(_number(c) is not None for c in body[0]) and not (header and len(header) == len(body[0])):
        body = [[cell] for cell in body[0]]

    has_xy = bool(X_FIELDS & set(header) and Y_FIELDS & set(header))

    if all(len(cells) == 1 for cells in body):
        columns = header if has_xy else ["easting", "northing"]
        values = [cells[0] for cells in body]
        if len(values) % len(columns):
            raise ParseError(
                f"عدد القيم {len(values)}، ومش بيتقسم على {len(columns)} لكل نقطة. راجع لو فيه رقم ناقص أو زيادة."
            )
        size = len(columns)
        return [dict(zip(columns, values[i:i + size])) for i in range(0, len(values), size)]

    if has_xy and max(len(cells) for cells in body) <= len(header):
        return [dict(zip(header, cells)) for cells in body]

    x_first = True
    if has_xy:
        x_first = next(name for name in header if name in X_FIELDS | Y_FIELDS) in X_FIELDS
    pair = ["easting", "northing"] if x_first else ["northing", "easting"]
    if has_xy and {"latitude", "longitude"} <= set(header):
        pair = ["longitude", "latitude"] if x_first else ["latitude", "longitude"]

    widths = {len(cells) for cells in body}
    if widths == {2}:
        columns = pair
    elif widths == {3}:
        columns = ["point_name", *pair] if _names_first(body) else [*pair, "elevation"]
    elif min(widths) >= 3:
        columns = ["point_name", *pair, "elevation", "code"]
    else:
        short = next(i for i, cells in enumerate(body, start=start + 1) if len(cells) != max(widths))
        raise ParseError(f"السطر {short} عدد أعمدته مختلف عن باقي السطور.")
    rows = []
    for cells in body:
        if len(cells) > len(columns):
            cells = cells[: len(columns) - 1] + [" ".join(cells[len(columns) - 1:])]
        rows.append(dict(zip(columns, cells)))
    return rows


def _looks_latlon(pairs: list[tuple[float, float]]) -> bool:
    """Small values packed within a couple of degrees: degrees, not metres."""
    for column in zip(*pairs):
        if any(abs(value) > 180 for value in column) or max(column) - min(column) > MAX_LATLON_SPREAD_DEG:
            return False
    return True


def _should_swap(lons: list[float], lats: list[float], zone_text: str | None, explicit: bool) -> bool:
    if any(abs(lat) > 90 for lat in lats):
        return all(abs(lon) <= 90 for lon in lons)
    zone, _ = resolve_zone_and_hemisphere(latitude=lats[0], longitude=lons[0], zone_text=zone_text)
    central = zone * 6 - 183

    def offset(values: list[float]) -> float:
        return max(abs(value - central) for value in values)

    if offset(lons) <= ZONE_HALF_WIDTH_DEG:
        return False
    if offset(lats) <= ZONE_HALF_WIDTH_DEG:
        return True
    return not explicit and offset(lats) < offset(lons)


def rows_to_points(rows: list[dict[str, str]], *, zone_text: str | None) -> SmartResult:
    """`rows` use the canonical field names. X is easting/longitude, Y is northing/latitude."""
    notes: list[str] = []
    parsed: list[tuple[dict[str, str], float, float]] = []
    use_grid = any(str(row.get("easting") or "").strip() and str(row.get("northing") or "").strip() for row in rows)
    x_key, y_key = ("easting", "northing") if use_grid else ("longitude", "latitude")
    for index, row in enumerate(rows, start=1):
        x_text, y_text = (str(row.get(key) or "").strip() for key in (x_key, y_key))
        if not x_text and not y_text:
            continue
        x, y = _number(x_text), _number(y_text)
        if x is None or y is None:
            label = str(row.get("point_name") or "").strip() or f"رقم {index}"
            raise ParseError(f"النقطة {label}: قيمة إحداثيات ناقصة أو مش رقم ({x_text or '-'} , {y_text or '-'}).")
        parsed.append((row, x, y))
    if not parsed:
        raise ParseError("مفيش نقط صالحة في البيانات.")

    xs = [x for _, x, _ in parsed]
    ys = [y for _, _, y in parsed]
    latlon = not use_grid or _looks_latlon(list(zip(xs, ys)))
    if latlon:
        if use_grid:
            notes.append("القيم اتعرفت على إنها Lat/Long (درجات)، واتحولت لـ UTM.")
        if _should_swap(xs, ys, zone_text, explicit=not use_grid):
            xs, ys = ys, xs
            notes.append("خط الطول وخط العرض كانوا معكوسين واتظبطوا.")

    taken = {str(row.get("point_name") or "").strip().upper() for row, _, _ in parsed}
    points: list[SurveyPoint] = []
    unnamed = no_elevation = 0
    next_number = 1
    for (row, _, _), x, y in zip(parsed, xs, ys):
        name = str(row.get("point_name") or "").strip()
        if not name:
            unnamed += 1
            while f"P{next_number}" in taken:
                next_number += 1
            name = f"P{next_number}"
            next_number += 1
        elevation_text = str(row.get("elevation") or "").strip()
        elevation = _number(elevation_text) if elevation_text else 0.0
        if elevation is None:
            raise ParseError(f"النقطة {name}: المنسوب مش رقم ({elevation_text}).")
        no_elevation += not elevation_text
        code = str(row.get("code") or "").strip()
        if latlon:
            zone, hemisphere = resolve_zone_and_hemisphere(latitude=y, longitude=x, zone_text=zone_text)
            utm = latlon_to_utm(y, x, zone_number=zone, hemisphere=hemisphere)
            points.append(SurveyPoint(name, utm.easting, utm.northing, elevation, code, latitude=y, longitude=x))
        else:
            points.append(SurveyPoint(name, x, y, elevation, code))

    if len(points) >= 4 and _same_place(points[0], points[-1]):
        last_row = parsed[-1][0]
        unnamed -= not str(last_row.get("point_name") or "").strip()
        no_elevation -= not str(last_row.get("elevation") or "").strip()
        points.pop()
        notes.append("آخر نقطة كانت تكرار لأول نقطة، فاتشالت والشكل بيتقفل لوحده.")
    if unnamed:
        notes.append(f"{unnamed} نقطة من غير اسم، واتسمّت تلقائي.")
    if no_elevation:
        notes.append(f"تنبيه: {no_elevation} نقطة من غير منسوب، واتحط لها 0. عدّلها في الجدول لو عندك المنسوب.")
    return SmartResult(validate_points(normalize_points(points)), "latlon" if latlon else "utm", notes)


def _same_place(a: SurveyPoint, b: SurveyPoint) -> bool:
    return abs(a.easting - b.easting) < CLOSING_TOLERANCE_M and abs(a.northing - b.northing) < CLOSING_TOLERANCE_M


def smart_parse_text(text: str, *, zone_text: str | None) -> SmartResult:
    return rows_to_points(_text_to_rows(text), zone_text=zone_text)


def smart_load_file(path: Path, *, zone_text: str | None) -> SmartResult:
    """CSV/TXT/TSV, or the first Excel sheet that has recognisable coordinate columns."""
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        return smart_parse_text(path.read_text(encoding="utf-8-sig"), zone_text=zone_text)
    from .excel_integration import open_workbook

    with open_workbook(path) as workbook:
        sheets = [[["" if value is None else str(value).strip() for value in values] for values in sheet.iter_rows(values_only=True)] for sheet in workbook.worksheets]
    for sheet in sheets:
        header: list[str] | None = None
        rows: list[dict[str, str]] = []
        for index, cells in enumerate(sheet):
            if header is None:
                names = [_canonical(cell) or f"_{i}" for i, cell in enumerate(cells)]
                if X_FIELDS & set(names) and Y_FIELDS & set(names):
                    header = names
                elif index >= 25:
                    break
            elif any(cells):
                rows.append(dict(zip(header, cells)))
        if rows:
            return rows_to_points(rows, zone_text=zone_text)
    raise ParseError("مفيش شيت فيه أعمدة شرقيات وشماليات أو خط طول وخط عرض.")

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Iterable

from .coordinates import CoordinateConversionError, latlon_to_utm, resolve_zone_and_hemisphere
from .models import SurveyPoint

try:
    from openpyxl import load_workbook
except Exception:  # pragma: no cover
    load_workbook = None

CANONICAL_HEADERS = {
    "point": "point_name",
    "name": "point_name",
    "point name": "point_name",
    "point_name": "point_name",
    "pt": "point_name",
    "ptid": "point_name",
    "point id": "point_name",
    "اسم النقطة": "point_name",
    "اسم": "point_name",
    "النقطة": "point_name",
    "رقم النقطة": "point_name",
    "easting": "easting",
    "east": "easting",
    "x": "easting",
    "e": "easting",
    "شرقيات": "easting",
    "شرقي": "easting",
    "الشرقيات": "easting",
    "northing": "northing",
    "north": "northing",
    "y": "northing",
    "n": "northing",
    "شماليات": "northing",
    "شمالي": "northing",
    "الشماليات": "northing",
    "elevation": "elevation",
    "elev": "elevation",
    "z": "elevation",
    "level": "elevation",
    "rl": "elevation",
    "منسوب": "elevation",
    "المنسوب": "elevation",
    "الارتفاع": "elevation",
    "code": "code",
    "desc": "code",
    "description": "code",
    "الوصف": "code",
    "الكود": "code",
    "latitude": "latitude",
    "latitude (n)": "latitude",
    "lat": "latitude",
    "lat n": "latitude",
    "خط العرض": "latitude",
    "longitude": "longitude",
    "longitude (e)": "longitude",
    "lon": "longitude",
    "long": "longitude",
    "lng": "longitude",
    "lon e": "longitude",
    "خط الطول": "longitude",
}
REQUIRED_UTM_HEADERS = {"point_name", "easting", "northing", "elevation"}
REQUIRED_LATLON_HEADERS = {"point_name", "latitude", "longitude", "elevation"}


class ParseError(ValueError):
    pass


def _normalize_header(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower().replace("_", " "))


def _coerce_float(text: str | float | int | None) -> float:
    if text is None:
        raise ValueError("Missing numeric value")
    cleaned = str(text).strip().replace(",", "")
    if not cleaned:
        raise ValueError("Missing numeric value")
    return float(cleaned)


def _detect_delimiter(sample: str) -> str:
    if "\t" in sample:
        return "\t"
    if ";" in sample and sample.count(";") >= sample.count(","):
        return ";"
    return ","


def _row_is_latlon(row: dict[str, str], preferred_mode: str = "auto") -> bool:
    if row.get("latitude", "") and row.get("longitude", ""):
        return True
    if preferred_mode == "latlon":
        return True
    return False


def _points_from_rows(rows: Iterable[dict[str, str]], *, preferred_mode: str = "auto", zone_text: str | None = None, first_row: int = 2) -> list[SurveyPoint]:
    points: list[SurveyPoint] = []
    for row_number, row in enumerate(rows, start=first_row):
        if not any(str(value or "").strip() for value in row.values()):
            continue
        try:
            point_name = (row.get("point_name") or "").strip()
            elevation = _coerce_float(row.get("elevation", "0"))
            code = (row.get("code") or "").strip()
            if _row_is_latlon(row, preferred_mode=preferred_mode):
                latitude = _coerce_float(row.get("latitude", ""))
                longitude = _coerce_float(row.get("longitude", ""))
                zone_number, hemisphere = resolve_zone_and_hemisphere(latitude=latitude, longitude=longitude, zone_text=zone_text)
                utm = latlon_to_utm(latitude, longitude, zone_number=zone_number, hemisphere=hemisphere)
                points.append(
                    SurveyPoint(
                        point_name=point_name,
                        easting=utm.easting,
                        northing=utm.northing,
                        elevation=elevation,
                        code=code,
                        latitude=latitude,
                        longitude=longitude,
                    )
                )
            else:
                easting = _coerce_float(row.get("easting", ""))
                northing = _coerce_float(row.get("northing", ""))
                points.append(SurveyPoint(point_name=point_name, easting=easting, northing=northing, elevation=elevation, code=code))
        except (CoordinateConversionError, Exception) as exc:
            raise ParseError(f"Invalid coordinate value in row {row_number}.") from exc
    return points


def parse_grid_rows(rows: Iterable[dict[str, str]], *, input_mode: str = "auto", zone_text: str | None = None) -> list[SurveyPoint]:
    translated_rows: list[dict[str, str]] = []
    for raw in rows:
        translated: dict[str, str] = {}
        for key, value in raw.items():
            canonical = CANONICAL_HEADERS.get(_normalize_header(key), key)
            translated[canonical] = "" if value is None else str(value)
        translated_rows.append(translated)
    if not translated_rows:
        raise ParseError("No manual grid rows were provided.")
    return _points_from_rows(translated_rows, preferred_mode=input_mode, zone_text=zone_text, first_row=1)


def _translate_dict_rows(fieldnames: list[str], row_iterable: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    translated_rows: list[dict[str, str]] = []
    for raw in row_iterable:
        translated: dict[str, str] = {}
        for source_header in fieldnames:
            value = raw.get(source_header, "")
            canonical = CANONICAL_HEADERS.get(_normalize_header(source_header), source_header.strip())
            translated[str(canonical)] = value or ""
        translated_rows.append(translated)
    return translated_rows


def parse_delimited_text(text: str, *, input_mode: str = "auto", zone_text: str | None = None) -> list[SurveyPoint]:
    stripped = text.strip()
    if not stripped:
        raise ParseError("No coordinate data was provided.")

    lines = [line for line in stripped.splitlines() if line.strip()]
    if not lines:
        raise ParseError("No coordinate data was provided.")

    delimiter = _detect_delimiter(lines[0])
    sample = "\n".join(lines[:5])
    reader = csv.DictReader(io.StringIO(sample), delimiter=delimiter)
    if reader.fieldnames:
        mapped_headers = [CANONICAL_HEADERS.get(_normalize_header(header), header.strip()) for header in reader.fieldnames]
        header_set = set(mapped_headers)
        if REQUIRED_UTM_HEADERS.issubset(header_set) or REQUIRED_LATLON_HEADERS.issubset(header_set):
            full_reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter)
            assert full_reader.fieldnames is not None
            translated_rows = _translate_dict_rows(list(full_reader.fieldnames), full_reader)
            return _points_from_rows(translated_rows, preferred_mode=input_mode, zone_text=zone_text)

    candidate_lines = []
    for line in lines:
        normalized = re.sub(r"[\t,;]", " ", line).strip()
        parts = [part for part in normalized.split() if part]
        if len(parts) < 4:
            continue
        candidate_lines.append(parts)

    if not candidate_lines:
        raise ParseError("Could not parse the coordinates. Expected either a header-based table or lines in the form: Point Easting Northing Elevation.")

    points: list[SurveyPoint] = []
    for row_number, parts in enumerate(candidate_lines, start=1):
        if row_number == 1 and _normalize_header(parts[0]) in {"name", "point", "pt", "ptid", "اسم", "اسم النقطة"}:
            continue
        point_name = parts[0]
        try:
            coord1 = _coerce_float(parts[1])
            coord2 = _coerce_float(parts[2])
            elevation = _coerce_float(parts[3])
        except Exception as exc:
            raise ParseError(f"Invalid line {row_number}: {' '.join(parts)}") from exc
        code = " ".join(parts[4:]) if len(parts) > 4 else ""

        if input_mode == "latlon":
            latitude = coord1
            longitude = coord2
            zone_number, hemisphere = resolve_zone_and_hemisphere(latitude=latitude, longitude=longitude, zone_text=zone_text)
            utm = latlon_to_utm(latitude, longitude, zone_number=zone_number, hemisphere=hemisphere)
            points.append(SurveyPoint(point_name, utm.easting, utm.northing, elevation, code, latitude=latitude, longitude=longitude))
        else:
            points.append(SurveyPoint(point_name, coord1, coord2, elevation, code))

    if not points:
        raise ParseError("No valid points were found in the provided text.")
    return points


def _sheet_to_points(path: Path, *, input_mode: str = "auto", zone_text: str | None = None) -> list[SurveyPoint]:
    if load_workbook is None:
        raise ParseError("Excel import يحتاج openpyxl. ثبّت المتطلبات أولاً أو شغّل build script المرفق.")

    workbook = load_workbook(path, data_only=True, read_only=True)
    for worksheet in workbook.worksheets:
        rows = list(worksheet.iter_rows(min_row=1, max_row=min(25, worksheet.max_row), values_only=True))
        header_row_index = None
        translated_headers: list[str] = []
        for idx, row in enumerate(rows, start=1):
            cells = ["" if cell is None else str(cell).strip() for cell in row]
            mapped = [CANONICAL_HEADERS.get(_normalize_header(cell), cell.strip()) for cell in cells if str(cell).strip()]
            header_set = set(mapped)
            if REQUIRED_UTM_HEADERS.issubset(header_set) or REQUIRED_LATLON_HEADERS.issubset(header_set):
                header_row_index = idx
                translated_headers = [CANONICAL_HEADERS.get(_normalize_header(cell), str(cell).strip()) for cell in cells]
                break
        if header_row_index is None:
            continue

        points: list[SurveyPoint] = []
        for row_number, row in enumerate(worksheet.iter_rows(min_row=header_row_index + 1, values_only=True), start=header_row_index + 1):
            values = ["" if cell is None else str(cell).strip() for cell in row]
            if not any(values):
                continue
            translated: dict[str, str] = {}
            for header, value in zip(translated_headers, values):
                translated[str(header)] = value
            if not any(translated.get(key, "") for key in {"easting", "northing", "latitude", "longitude"}):
                continue
            try:
                points.extend(_points_from_rows([translated], preferred_mode=input_mode, zone_text=zone_text))
            except ParseError as exc:
                raise ParseError(f"Invalid Excel row {row_number} in sheet '{worksheet.title}'.") from exc
        if points:
            return points

    raise ParseError("No valid worksheet was found in the Excel file. Required columns: Point/Name with either Easting/Northing or Latitude/Longitude, plus Elevation.")


def load_points_file(path: Path, *, input_mode: str = "auto", zone_text: str | None = None) -> list[SurveyPoint]:
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        return _sheet_to_points(path, input_mode=input_mode, zone_text=zone_text)
    text = path.read_text(encoding="utf-8-sig")
    return parse_delimited_text(text, input_mode=input_mode, zone_text=zone_text)

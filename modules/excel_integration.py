from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .parser import CANONICAL_HEADERS, ParseError, _normalize_header, load_workbook
from .smart_input import SmartResult, rows_to_points


@dataclass(slots=True)
class ExcelSheetInfo:
    name: str
    detected_header_row: int | None
    detected_headers: list[str]


@contextmanager
def open_workbook(path: Path):
    """Read-only workbook that is always closed, so Excel can save the file afterwards."""
    if load_workbook is None:
        raise ParseError('Excel integration requires openpyxl.')
    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        for ws in workbook.worksheets:
            ws.reset_dimensions()
        yield workbook
    finally:
        workbook.close()


def list_excel_sheets(path: Path) -> list[ExcelSheetInfo]:
    with open_workbook(path) as workbook:
        return [ExcelSheetInfo(ws.title, *_find_header(ws)) for ws in workbook.worksheets]


def _find_header(ws) -> tuple[int | None, list[str]]:
    best_row: int | None = None
    best_headers: list[str] = []
    best_score = -1
    for idx, row in enumerate(ws.iter_rows(min_row=1, max_row=25, values_only=True), start=1):
        headers = ['' if c is None else str(c).strip() for c in row]
        mapped = [CANONICAL_HEADERS.get(_normalize_header(h), h) for h in headers if str(h).strip()]
        score = sum(1 for h in mapped if h in {'point_name', 'easting', 'northing', 'elevation', 'code', 'latitude', 'longitude'})
        if score > best_score:
            best_score = score
            best_row = idx
            best_headers = headers
    return best_row, best_headers


def detect_header_row(path: Path, sheet_name: str) -> tuple[int | None, list[str]]:
    with open_workbook(path) as workbook:
        return _find_header(workbook[sheet_name])


def _sheet_headers(path: Path, sheet_name: str, header_row: int) -> list[str]:
    with open_workbook(path) as workbook:
        row = next(workbook[sheet_name].iter_rows(min_row=header_row, max_row=header_row, values_only=True), ())
    return ['' if c is None else str(c).strip() for c in row]


def get_sheet_headers(path: Path, sheet_name: str, header_row: int | None = None) -> tuple[int, list[str]]:
    hdr = header_row
    if hdr is None:
        hdr, headers = detect_header_row(path, sheet_name)
        if hdr is None:
            raise ParseError('Could not detect Excel headers.')
        return hdr, headers
    return hdr, _sheet_headers(path, sheet_name, hdr)


def suggested_mapping(headers: Iterable[str]) -> dict[str, str]:
    result = {'point_name': '', 'easting': '', 'northing': '', 'elevation': '', 'code': '', 'latitude': '', 'longitude': ''}
    for header in headers:
        canonical = CANONICAL_HEADERS.get(_normalize_header(header), '')
        if canonical in result and not result[canonical]:
            result[canonical] = header
    return result


def load_points_from_excel_sheet(path: Path, *, sheet_name: str, mapping: dict[str, str], header_row: int | None = None, zone_text: str | None = None) -> SmartResult:
    if header_row is None:
        header_row, _ = detect_header_row(path, sheet_name)
        if header_row is None:
            raise ParseError('Could not detect Excel header row.')
    headers = _sheet_headers(path, sheet_name, header_row)
    header_index = {header: idx for idx, header in enumerate(headers)}
    rows: list[dict[str, str]] = []
    with open_workbook(path) as workbook:
        data = [['' if c is None else str(c).strip() for c in row] for row in workbook[sheet_name].iter_rows(min_row=header_row + 1, values_only=True)]
    for values in data:
        if not any(values):
            continue
        translated: dict[str, str] = {}
        for target, source_header in mapping.items():
            if not source_header:
                continue
            idx = header_index.get(source_header)
            if idx is None:
                continue
            translated[target] = values[idx] if idx < len(values) else ''
        if not any(translated.get(k, '') for k in {'easting', 'northing', 'latitude', 'longitude'}):
            continue
        rows.append(translated)
    if not rows:
        raise ParseError(f'No data rows were found in Excel sheet: {sheet_name}')
    return rows_to_points(rows, zone_text=zone_text)

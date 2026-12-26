from __future__ import annotations

import csv
import hashlib
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from .boundary_report import write_boundary_report
from .cad_exporter import write_cad_files
from .geometry_analysis import analyze_boundary
from .kml_exporter import build_kml
from .models import ProjectSettings, SurveyPoint
from .number_format import computed, full_precision
from .preview_image import render_preview_png
from .rawdata_serializer import RawDataError, RawDataSerializer
from .report_generator import render_html_report

try:
    from openpyxl import Workbook
except Exception:  # pragma: no cover
    Workbook = None


class PackageBuildError(RuntimeError):
    pass


@dataclass(slots=True)
class ExportResult:
    cad_points_files: list[Path]
    polyline_files: list[Path]
    kml_files: list[Path]
    rawdata_files: list[Path]
    log_files: list[Path]
    submission_files: list[Path]
    boundary_report_files: list[Path]
    excel_files: list[Path]
    preview_files: list[Path]
    errors: list[str] = field(default_factory=list)

    def all_files(self) -> list[Path]:
        return self.cad_points_files + self.polyline_files + self.kml_files + self.rawdata_files + self.log_files + self.submission_files + self.boundary_report_files + self.excel_files + self.preview_files


def _grid_texts(point: SurveyPoint) -> tuple[str, str]:
    """Easting/northing as entered, or cleaned of float noise when converted from Lat/Long."""
    if point.latitude is None:
        return full_precision(point.easting), full_precision(point.northing)
    return computed(point.easting, 6), computed(point.northing, 6)


def _write_points_csv(path: Path, points: list[SurveyPoint]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Point", "Easting", "Northing", "Elevation", "Code", "Latitude", "Longitude"])
        for point in points:
            writer.writerow([point.point_name, *_grid_texts(point), full_precision(point.elevation), point.code, "" if point.latitude is None else full_precision(point.latitude), "" if point.longitude is None else full_precision(point.longitude)])


def _write_points_excel(path: Path, points: list[SurveyPoint]) -> Path:
    if Workbook is None:
        raise PackageBuildError("Excel export requires openpyxl.")
    wb = Workbook()
    ws = wb.active
    ws.title = "Points"
    ws.append(["Point", "Easting", "Northing", "Elevation", "Code", "Latitude", "Longitude"])
    for point in points:
        ws.append([point.point_name, *(float(text) for text in _grid_texts(point)), point.elevation, point.code, point.latitude, point.longitude])
    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 2, 12), 24)
    wb.save(path)
    return path


def _write_project_info(path: Path, settings: ProjectSettings, points: list[SurveyPoint]) -> None:
    lines = [f"Job Name: {settings.job_name}", f"Creation Date: {settings.creation_date.isoformat()}", f"Point Count: {len(points)}", f"System: {settings.system}", f"Zone: {settings.zone}", f"Datum: {settings.datum}", f"Projection: {settings.projection}", f"Distance Units: {settings.distance_units}", "", "CAD Settings:", f"- Text Style: {settings.cad_text_style}", f"- Font: {settings.cad_font_name}", f"- Paper Text Height (mm): {settings.cad_paper_text_height_mm}", f"- Annotation Scale: 1:{settings.cad_annotation_scale}", f"- Model Text Height: {settings.cad_model_text_height:.3f}", f"- Point Layer: {settings.point_layer}", f"- Name Layer: {settings.name_layer}", f"- Elevation Layer: {settings.elev_layer}", f"- Coordinate Layer: {settings.coord_layer}", f"- Polyline Layer: {settings.polyline_layer}", f"- Polygon Layer: {settings.polygon_layer}"]
    if settings.metadata:
        lines.extend(["", "Metadata:"])
        for key, value in sorted(settings.metadata.items()):
            lines.append(f"- {key}: {value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_verify(path: Path, points: list[SurveyPoint], files: list[Path]) -> None:
    eastings = [point.easting for point in points]
    northings = [point.northing for point in points]
    elevations = [point.elevation for point in points]
    lines = [f"Point Count: {len(points)}", f"Easting Range: {min(eastings):.3f} -> {max(eastings):.3f}", f"Northing Range: {min(northings):.3f} -> {max(northings):.3f}", f"Elevation Range: {min(elevations):.3f} -> {max(elevations):.3f}", "", "Files:"]
    for file in sorted(files, key=lambda item: item.name.lower()):
        digest = hashlib.sha256(file.read_bytes()).hexdigest()[:16]
        lines.append(f"- {file.name} | sha256[:16]={digest}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_export_log(path: Path, settings: ProjectSettings, points: list[SurveyPoint], files: list[Path], export_type: str) -> Path:
    now = datetime.now().isoformat(timespec="seconds")
    lines = [f"Export Type: {export_type}", f"Timestamp: {now}", f"Job Name: {settings.job_name}", f"Creation Date: {settings.creation_date.isoformat()}", f"Point Count: {len(points)}", f"System: {settings.system}", f"Zone: {settings.zone}", "", "Generated Files:"]
    for file in files:
        lines.append(f"- {file.name}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def build_output_package(*, template_dir: Path, output_root: Path, settings: ProjectSettings, points: list[SurveyPoint], version_tag: str = "V1") -> tuple[Path, Path]:
    output_root.mkdir(parents=True, exist_ok=True)
    timestamp = settings.creation_date.strftime("%Y%m%d") + "_120000"
    working_dir = output_root / f"{settings.job_name}_{timestamp}_{version_tag}_work"
    if working_dir.exists():
        shutil.rmtree(working_dir)
    working_dir.mkdir(parents=True, exist_ok=True)

    serializer = RawDataSerializer(template_dir)
    serializer.write_binary_package_files(working_dir, settings.job_name, points, settings)

    (working_dir / "Survey Report.html").write_text(render_html_report(settings, points), encoding="utf-8")
    _write_points_csv(working_dir / "POINTS.csv", points)
    _write_project_info(working_dir / "PROJECT_INFO.txt", settings, points)
    write_cad_files(working_dir, points, settings)
    if settings.export_kml:
        (working_dir / "POINTS.kml").write_text(build_kml(points, settings), encoding="utf-8")

    file_list = [path for path in working_dir.iterdir() if path.is_file()]
    _write_verify(working_dir / "VERIFY.txt", points, file_list)
    file_list = [path for path in working_dir.iterdir() if path.is_file()]
    log_path = _write_export_log(working_dir / "EXPORT_LOG.txt", settings, points, sorted(file_list), "RAW DATA PACKAGE")

    zip_name = f"{settings.job_name}_{timestamp}_{version_tag}_rawdata.zip"
    zip_path = output_root / zip_name
    with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
        for file in sorted(working_dir.iterdir(), key=lambda item: item.name.lower()):
            if file.is_file():
                archive.write(file, arcname=file.name)
    return zip_path, log_path


def export_cad_and_points(output_dir: Path, settings: ProjectSettings, points: list[SurveyPoint]) -> tuple[list[Path], Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    prefix = settings.job_name
    scr_path, dxf_path, _ = write_cad_files(output_dir, points, settings, prefix=prefix)
    csv_path = output_dir / f"{prefix}_POINTS.csv"
    _write_points_csv(csv_path, points)
    files = [scr_path, dxf_path, csv_path]
    log_path = _write_export_log(output_dir / f"{prefix}_EXPORT_LOG.txt", settings, points, files, "CAD + POINTS")
    return files, log_path


def export_polyline(output_dir: Path, settings: ProjectSettings, points: list[SurveyPoint]) -> tuple[list[Path], Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    _, _, polyline_path = write_cad_files(output_dir, points, settings, prefix=settings.job_name)
    files = [polyline_path]
    log_path = _write_export_log(output_dir / f"{settings.job_name}_EXPORT_LOG.txt", settings, points, files, "POLYLINE ONLY")
    return files, log_path


def export_kml_file(output_dir: Path, settings: ProjectSettings, points: list[SurveyPoint]) -> tuple[list[Path], Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{settings.job_name}_POINTS.kml"
    path.write_text(build_kml(points, settings), encoding="utf-8")
    files = [path]
    log_path = _write_export_log(output_dir / f"{settings.job_name}_EXPORT_LOG.txt", settings, points, files, "KML")
    return files, log_path


def export_boundary_report_file(output_dir: Path, settings: ProjectSettings, points: list[SurveyPoint]) -> tuple[list[Path], Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    analysis = analyze_boundary(points)
    report_path = write_boundary_report(output_dir / f"{settings.job_name}_BOUNDARY_REPORT.html", settings, points, analysis)
    files = [report_path]
    log_path = _write_export_log(output_dir / f"{settings.job_name}_BOUNDARY_REPORT_LOG.txt", settings, points, files, "BOUNDARY REPORT")
    return files, log_path


def export_excel_points_file(output_dir: Path, settings: ProjectSettings, points: list[SurveyPoint]) -> tuple[list[Path], Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    excel_path = _write_points_excel(output_dir / f"{settings.job_name}_POINTS.xlsx", points)
    files = [excel_path]
    log_path = _write_export_log(output_dir / f"{settings.job_name}_POINTS_XLSX_LOG.txt", settings, points, files, "EXCEL POINTS")
    return files, log_path


def export_preview_snapshot(output_dir: Path, settings: ProjectSettings, points: list[SurveyPoint], *, colors: dict[str, str] | None = None) -> tuple[list[Path], Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    image_path = render_preview_png(output_dir / f"{settings.job_name}_PREVIEW.png", points, colors=colors)
    files = [image_path]
    log_path = _write_export_log(output_dir / f"{settings.job_name}_PREVIEW_LOG.txt", settings, points, files, "PREVIEW IMAGE")
    return files, log_path


def build_full_submission_package(*, template_dir: Path, output_root: Path, settings: ProjectSettings, points: list[SurveyPoint], version_tag: str = "V1", colors: dict[str, str] | None = None) -> tuple[Path, list[Path]]:
    output_root.mkdir(parents=True, exist_ok=True)
    timestamp = settings.creation_date.strftime("%Y%m%d") + "_120000"
    package_root = output_root / f"{settings.job_name}_{timestamp}_{version_tag}_submission"
    if package_root.exists():
        shutil.rmtree(package_root)
    package_root.mkdir(parents=True, exist_ok=True)

    cad_dir = package_root / "01_CAD"
    poly_dir = package_root / "02_POLYLINE_DXF"
    kml_dir = package_root / "03_KML"
    raw_dir = package_root / "04_RAW_DATA"
    excel_dir = package_root / "05_EXCEL"
    report_dir = package_root / "06_REPORTS"
    preview_dir = package_root / "07_PREVIEW"

    created: list[Path] = []
    created += export_cad_and_points(cad_dir, settings, points)[0]
    created += export_polyline(poly_dir, settings, points)[0]
    created += export_kml_file(kml_dir, settings, points)[0]
    raw_zip, _ = build_output_package(template_dir=template_dir, output_root=raw_dir, settings=settings, points=points, version_tag=version_tag)
    created.append(raw_zip)
    created += export_excel_points_file(excel_dir, settings, points)[0]
    created += export_boundary_report_file(report_dir, settings, points)[0]
    created += export_preview_snapshot(preview_dir, settings, points, colors=colors)[0]
    overview = package_root / "PACKAGE_CONTENTS.txt"
    overview.write_text("\n".join([f"Submission Package: {settings.job_name}", "", *[str(p.relative_to(package_root)) for p in created]]), encoding="utf-8")
    created.append(overview)

    zip_path = output_root / f"{settings.job_name}_{timestamp}_{version_tag}_submission.zip"
    with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
        for file in package_root.rglob("*"):
            if file.is_file():
                archive.write(file, arcname=str(file.relative_to(package_root)))
    created.append(zip_path)
    return zip_path, created


def export_selected_outputs(*, template_dir: Path, settings: ProjectSettings, points: list[SurveyPoint], export_cad_points: bool, cad_points_dir: Path | None, export_polyline_only: bool, polyline_dir: Path | None, export_kml: bool, kml_dir: Path | None, export_rawdata: bool, rawdata_dir: Path | None, export_submission_package: bool = False, submission_dir: Path | None = None, export_boundary_report: bool = False, boundary_report_dir: Path | None = None, export_excel_points: bool = False, excel_dir: Path | None = None, export_preview_image: bool = False, preview_dir: Path | None = None, preview_colors: dict[str, str] | None = None, version_tag: str = "V1") -> ExportResult:
    cad_files: list[Path] = []
    polyline_files: list[Path] = []
    kml_files: list[Path] = []
    rawdata_files: list[Path] = []
    log_files: list[Path] = []
    submission_files: list[Path] = []
    boundary_files: list[Path] = []
    excel_files: list[Path] = []
    preview_files: list[Path] = []
    errors: list[str] = []

    if export_cad_points:
        if cad_points_dir is None:
            raise PackageBuildError("CAD/Points output folder was not specified.")
        cad_files, log_path = export_cad_and_points(cad_points_dir, settings, points)
        log_files.append(log_path)

    if export_polyline_only:
        if polyline_dir is None:
            raise PackageBuildError("Polyline output folder was not specified.")
        polyline_files, log_path = export_polyline(polyline_dir, settings, points)
        log_files.append(log_path)

    if export_kml:
        if kml_dir is None:
            raise PackageBuildError("KML output folder was not specified.")
        kml_files, log_path = export_kml_file(kml_dir, settings, points)
        log_files.append(log_path)

    if export_rawdata:
        if rawdata_dir is None:
            raise PackageBuildError("RAW DATA output folder was not specified.")
        try:
            zip_path, log_path = build_output_package(template_dir=template_dir, output_root=rawdata_dir, settings=settings, points=points, version_tag=version_tag)
            rawdata_files = [zip_path]
            log_files.append(log_path)
        except RawDataError as exc:
            errors.append(f"RAW DATA ZIP: {exc}")

    if export_submission_package:
        if submission_dir is None:
            raise PackageBuildError("Submission package folder was not specified.")
        try:
            _, submission_files = build_full_submission_package(template_dir=template_dir, output_root=submission_dir, settings=settings, points=points, version_tag=version_tag, colors=preview_colors)
        except RawDataError as exc:
            errors.append(f"Full Submission Package: {exc}")

    if export_boundary_report:
        if boundary_report_dir is None:
            raise PackageBuildError("Boundary report output folder was not specified.")
        boundary_files, log_path = export_boundary_report_file(boundary_report_dir, settings, points)
        log_files.append(log_path)

    if export_excel_points:
        if excel_dir is None:
            raise PackageBuildError("Excel points output folder was not specified.")
        excel_files, log_path = export_excel_points_file(excel_dir, settings, points)
        log_files.append(log_path)

    if export_preview_image:
        if preview_dir is None:
            raise PackageBuildError("Preview image output folder was not specified.")
        preview_files, log_path = export_preview_snapshot(preview_dir, settings, points, colors=preview_colors)
        log_files.append(log_path)

    return ExportResult(cad_files, polyline_files, kml_files, rawdata_files, log_files, submission_files, boundary_files, excel_files, preview_files, errors)

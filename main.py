from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from modules.models import ProjectSettings
from modules.package_builder import build_output_package
from modules.parser import ParseError, load_points_file, parse_delimited_text
from modules.smart_input import smart_load_file, smart_parse_text
from modules.validator import normalize_points, validate_points



def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Survey Raw Data Pro - generates RAW DATA package, HTML report, AutoCAD files, and KML from coordinates.")
    parser.add_argument("--job-name", required=True, help="Project/job name used in report and X## filenames.")
    parser.add_argument("--input-file", help="CSV/TXT/TSV/XLSX point file.")
    parser.add_argument("--input-text", help="Inline point text.")
    parser.add_argument("--input-mode", choices=["auto", "utm", "latlon"], default="auto", help="Interpretation mode for headerless input.")
    parser.add_argument("--template-dir", required=True, help="Folder containing Template.X01, Template.X22, and companion files.")
    parser.add_argument("--output-dir", required=True, help="Output folder for generated package.")
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"), help="Creation date in YYYY-MM-DD format.")
    parser.add_argument("--zone", default="37 North")
    parser.add_argument("--datum", default="WGS 1984")
    parser.add_argument("--system", default="World wide/UTM")
    parser.add_argument("--font", default="arial.ttf")
    parser.add_argument("--text-style", default="SURVEY_ANNOT")
    parser.add_argument("--paper-text-mm", type=float, default=2.5)
    parser.add_argument("--annotation-scale", type=int, default=100)
    parser.add_argument("--hide-coords", action="store_true")
    parser.add_argument("--show-code", action="store_true")
    parser.add_argument("--disable-kml", action="store_true")
    parser.add_argument("--kml-points-only", action="store_true")
    return parser.parse_args()



def _load_points(args: argparse.Namespace):
    if bool(args.input_file) == bool(args.input_text):
        raise ParseError("Provide either --input-file or --input-text.")
    if args.input_mode == "auto":
        result = smart_load_file(Path(args.input_file), zone_text=args.zone) if args.input_file else smart_parse_text(args.input_text, zone_text=args.zone)
        for note in result.notes:
            print(note, file=sys.stderr)
        return result.points
    if args.input_file:
        return load_points_file(Path(args.input_file), input_mode=args.input_mode, zone_text=args.zone)
    assert args.input_text is not None
    return parse_delimited_text(args.input_text, input_mode=args.input_mode, zone_text=args.zone)



def main() -> None:
    args = parse_args()
    points = validate_points(normalize_points(_load_points(args)))

    settings = ProjectSettings(
        job_name=args.job_name,
        creation_date=datetime.strptime(args.date, "%Y-%m-%d").date(),
        zone=args.zone,
        datum=args.datum,
        system=args.system,
        cad_font_name=args.font,
        cad_text_style=args.text_style,
        cad_paper_text_height_mm=args.paper_text_mm,
        cad_annotation_scale=args.annotation_scale,
        show_coordinate_label=not args.hide_coords,
        show_point_code=args.show_code,
        export_kml=not args.disable_kml,
        kml_include_points=True,
        kml_include_polyline=not args.kml_points_only,
        kml_include_polygon=not args.kml_points_only,
    )

    zip_path, _ = build_output_package(
        template_dir=Path(args.template_dir),
        output_root=Path(args.output_dir),
        settings=settings,
        points=points,
        version_tag="V1",
    )
    print(zip_path)


if __name__ == "__main__":
    main()

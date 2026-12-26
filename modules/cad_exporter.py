from __future__ import annotations

from pathlib import Path

from .models import ProjectSettings, SurveyPoint


def _require_ezdxf():
    try:
        import ezdxf  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "DXF export requires the 'ezdxf' package. Rebuild the application after installing requirements.txt."
        ) from exc
    return ezdxf


def _ensure_layer(doc, name: str, color: int) -> None:
    if name not in doc.layers:
        doc.layers.new(name=name, dxfattribs={"color": color, "linetype": "CONTINUOUS"})


def _ensure_text_style(doc, settings: ProjectSettings) -> str:
    style_name = settings.cad_text_style or "STANDARD"
    if style_name.upper() == "STANDARD":
        return "STANDARD"
    if style_name not in doc.styles:
        try:
            doc.styles.new(style_name, dxfattribs={"font": settings.cad_font_name or "arial.ttf"})
        except Exception:
            return "STANDARD"
    return style_name


def _build_doc(points: list[SurveyPoint], settings: ProjectSettings, *, include_labels: bool, include_polyline_only: bool):
    ezdxf = _require_ezdxf()
    doc = ezdxf.new("R2000")
    msp = doc.modelspace()

    layers = [
        (settings.point_layer, 1),
        (settings.name_layer, 2),
        (settings.elev_layer, 3),
        (settings.coord_layer, 4),
        (settings.polyline_layer, 5),
        (settings.polygon_layer, 6),
    ]
    for layer_name, color in layers:
        _ensure_layer(doc, layer_name, color)

    text_style = _ensure_text_style(doc, settings)
    text_height = settings.cad_model_text_height
    symbol_radius = settings.cad_point_symbol_radius
    name_dx, name_dy = settings.cad_name_offset
    elev_dx, elev_dy = settings.cad_elev_offset
    coord_dx, coord_dy = settings.cad_coord_offset

    def xy_vertices() -> list[tuple[float, float]]:
        return [(float(pt.easting), float(pt.northing)) for pt in points]

    if settings.kml_include_polyline and len(points) >= 2:
        msp.add_polyline2d(
            xy_vertices(),
            close=bool(settings.kml_close_polyline and len(points) >= 3),
            dxfattribs={"layer": settings.polyline_layer},
        )

    if settings.kml_include_polygon and len(points) >= 3:
        msp.add_polyline2d(
            xy_vertices(),
            close=True,
            dxfattribs={"layer": settings.polygon_layer},
        )

    if include_polyline_only:
        return doc

    for point in points:
        x = float(point.easting)
        y = float(point.northing)
        z = float(point.elevation)

        msp.add_point((x, y, z), dxfattribs={"layer": settings.point_layer})
        msp.add_circle((x, y, z), symbol_radius, dxfattribs={"layer": settings.point_layer})

        if not include_labels:
            continue

        point_label = point.point_name if not (settings.show_point_code and point.code) else f"{point.point_name} [{point.code}]"

        text_items = [
            (settings.name_layer, (x + name_dx, y + name_dy, z), point_label),
            (settings.elev_layer, (x + elev_dx, y + elev_dy, z), f"Z={point.elevation:.4f}"),
        ]
        if settings.show_coordinate_label:
            text_items.append(
                (settings.coord_layer, (x + coord_dx, y + coord_dy, z), f"E={point.easting:.4f} N={point.northing:.4f}")
            )

        for layer_name, insert, value in text_items:
            text = msp.add_text(
                value,
                dxfattribs={
                    "layer": layer_name,
                    "style": text_style,
                    "height": text_height,
                    "rotation": 0.0,
                },
            )
            try:
                text.set_placement(insert[:2], align="LEFT")
                text.dxf.insert = insert
            except Exception:
                text.dxf.insert = insert

    return doc


def _doc_to_bytes(doc) -> bytes:
    from io import StringIO

    stream = StringIO()
    doc.write(stream, fmt="asc")
    return stream.getvalue().encode(doc.output_encoding, errors="dxfreplace")


def build_dxf_bytes(points: list[SurveyPoint], settings: ProjectSettings) -> bytes:
    doc = _build_doc(points, settings, include_labels=True, include_polyline_only=False)
    return _doc_to_bytes(doc)


def build_polyline_only_dxf_bytes(points: list[SurveyPoint], settings: ProjectSettings) -> bytes:
    doc = _build_doc(points, settings, include_labels=False, include_polyline_only=True)
    return _doc_to_bytes(doc)


def build_scr(points: list[SurveyPoint], settings: ProjectSettings) -> str:
    # "_non" before each point: running object snaps also apply to script input and would move it.
    lines: list[str] = []
    lines.extend(
        [
            "_.UNDO _Control _All",
            "_.UNDO _Begin",
            f"_.-LAYER _M {settings.point_layer} _C 1 {settings.point_layer} ",
            f"_.-LAYER _M {settings.name_layer} _C 2 {settings.name_layer} ",
            f"_.-LAYER _M {settings.elev_layer} _C 3 {settings.elev_layer} ",
            f"_.-LAYER _M {settings.coord_layer} _C 4 {settings.coord_layer} ",
            f"_.-LAYER _M {settings.polyline_layer} _C 5 {settings.polyline_layer} ",
            f"_.-LAYER _M {settings.polygon_layer} _C 6 {settings.polygon_layer} ",
            f'_.-STYLE {settings.cad_text_style} "{settings.cad_font_name}" 0 1 0 N N',
            f"_.PDMODE {settings.pdmode}",
            f"_.PDSIZE {settings.pdsize}",
        ]
    )

    name_dx, name_dy = settings.cad_name_offset
    elev_dx, elev_dy = settings.cad_elev_offset
    coord_dx, coord_dy = settings.cad_coord_offset
    text_height = settings.cad_model_text_height

    if settings.kml_include_polyline and len(points) >= 2:
        lines.append(f"_.-LAYER _S {settings.polyline_layer} ")
        lines.append("_.PLINE")
        for pt in points:
            lines.append(f"_non {pt.easting:.4f},{pt.northing:.4f}")
        if settings.kml_close_polyline and len(points) >= 3:
            lines.append("C")
        else:
            lines.append("")

    if settings.kml_include_polygon and len(points) >= 3:
        lines.append(f"_.-LAYER _S {settings.polygon_layer} ")
        lines.append("_.PLINE")
        for pt in points:
            lines.append(f"_non {pt.easting:.4f},{pt.northing:.4f}")
        lines.append("C")

    for point in points:
        lines.append(f"_.-LAYER _S {settings.point_layer} ")
        lines.append(f"_.POINT _non {point.easting:.4f},{point.northing:.4f},{point.elevation:.4f}")
        lines.append(f"_.CIRCLE _non {point.easting:.4f},{point.northing:.4f},{point.elevation:.4f} {settings.cad_point_symbol_radius:.4f}")

        point_label = point.point_name if not (settings.show_point_code and point.code) else f"{point.point_name} [{point.code}]"

        lines.append(f"_.-LAYER _S {settings.name_layer} ")
        lines.append(
            f'_.TEXT _J _ML _non {point.easting + name_dx:.4f},{point.northing + name_dy:.4f},{point.elevation:.4f} {text_height:.4f} 0 "{point_label}"'
        )

        lines.append(f"_.-LAYER _S {settings.elev_layer} ")
        lines.append(
            f'_.TEXT _J _ML _non {point.easting + elev_dx:.4f},{point.northing + elev_dy:.4f},{point.elevation:.4f} {text_height:.4f} 0 "Z={point.elevation:.4f}"'
        )

        if settings.show_coordinate_label:
            lines.append(f"_.-LAYER _S {settings.coord_layer} ")
            lines.append(
                f'_.TEXT _J _ML _non {point.easting + coord_dx:.4f},{point.northing + coord_dy:.4f},{point.elevation:.4f} {text_height:.4f} 0 "E={point.easting:.4f} N={point.northing:.4f}"'
            )

    lines.append("_.UNDO _End")
    lines.append("")
    return "\n".join(lines)


def write_cad_files(directory: Path, points: list[SurveyPoint], settings: ProjectSettings, *, prefix: str = "") -> tuple[Path, Path, Path]:
    prefix_text = f"{prefix}_" if prefix else ""
    scr_path = directory / f"{prefix_text}POINTS.scr"
    dxf_path = directory / f"{prefix_text}POINTS.dxf"
    polyline_dxf_path = directory / f"{prefix_text}POLYLINE_ONLY.dxf"
    scr_path.write_text(build_scr(points, settings), encoding="utf-8")
    dxf_path.write_bytes(build_dxf_bytes(points, settings))
    polyline_dxf_path.write_bytes(build_polyline_only_dxf_bytes(points, settings))
    return scr_path, dxf_path, polyline_dxf_path

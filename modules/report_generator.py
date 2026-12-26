from __future__ import annotations

from html import escape

from .models import ProjectSettings, SurveyPoint


STYLE = """<style type=\"text/css\">\n    html { font-family: Arial }\n    body, table, td, th\n    {\n      font-size:12px;\n    }\n  </style>"""


def _format_creation_date(value) -> str:
    return f"{value.day} {value.strftime('%b %Y')}"


def _kv_row(label: str, value: str) -> str:
    return (
        f'<tr>\n<th width="20%" align="left">{escape(label)}</th>\n'
        f'<td width="80%" align="left">{escape(value)}</td>\n</tr>'
    )


def _caption(title: str, bold: bool = False) -> str:
    text = f"<b>{escape(title)}</b>" if bold else escape(title)
    return f'<caption align="top"><p align="left">{text}</p></caption>'


def _table_kv(title: str, rows: list[tuple[str, str]], *, bold_caption: bool = False, trailing_br: bool = False) -> str:
    content = "\n".join(_kv_row(label, value) for label, value in rows)
    suffix = " <br>" if trailing_br else ""
    return f'<table border=1 width=100% cellpadding=2 rules=cols>{_caption(title, bold_caption)}\n{content}\n</table>{suffix}'


def _row_5pairs(pairs: list[tuple[str, str]]) -> str:
    padded = pairs[:]
    while len(padded) < 5:
        padded.append(("", ""))
    cols: list[str] = []
    for label, value in padded[:5]:
        cols.append(f'<th width="9%" align="left">{escape(label)}</th>')
        cols.append(f'<td width="11%" align="right">{escape(value)}</td>')
    return "<tr>\n" + "\n".join(cols) + "\n</tr>"


def _table_5pairs(title: str, rows: list[list[tuple[str, str]]], *, trailing_br: bool = False) -> str:
    content = "\n".join(_row_5pairs(row) for row in rows)
    suffix = " <br>" if trailing_br else ""
    return f'<table border=1 width=100% cellpadding=2 rules=cols>{_caption(title)}\n{content}\n</table>{suffix}'


def _reduced_point_table(point: SurveyPoint) -> str:
    return f'''<table border=1 width=100% cellpadding=2 rules=cols><tr>
<th width="9%" align="left">Point</th>
<td width="11%" align="right">{escape(point.point_name)}</td>
<th width="9%" align="left">East</th>
<td width="11%" align="right">{point.easting:.3f}</td>
<th width="9%" align="left">North</th>
<td width="11%" align="right">{point.northing:.3f}</td>
<th width="9%" align="left">Elevation</th>
<td width="11%" align="right">{point.elevation:.3f}</td>
<th width="9%" align="left">Code</th>
<td width="11%" align="right">{escape(point.code)}</td>
</tr></table>'''


def render_html_report(settings: ProjectSettings, points: list[SurveyPoint]) -> str:
    creation_date = _format_creation_date(settings.creation_date)
    scale_ppm = settings.scale_ppm
    try:
        if scale_ppm and not str(scale_ppm).endswith("ppm"):
            scale_ppm = f"{float(scale_ppm):.5f}ppm"
    except Exception:
        if scale_ppm and not str(scale_ppm).endswith("ppm"):
            scale_ppm = f"{scale_ppm}ppm"

    feature_library_name = settings.metadata.get("feature_library_name", "SURVEY")
    feature_library_file = settings.metadata.get("feature_library_file", "SURVEY.fxl")
    feature_attr_support = settings.metadata.get("feature_attribute_support", "No")
    rover_elev_mask = settings.metadata.get("rover_elevation_mask", "10")
    rover_pdop_mask = settings.metadata.get("rover_pdop_mask", "6")
    magnetic_declination = settings.metadata.get("magnetic_declination", '0°00\'00"')
    distances_mode = settings.metadata.get("distances_mode", "Grid")
    neighborhood_adjustment = settings.metadata.get("neighborhood_adjustment", "Off")

    sections: list[str] = []
    sections.append(
        f'''<table border=1 width=100% cellpadding=2 rules=cols><tr>
<th width="20%" align="left">Job name</th>
<td width="80%" align="left">{escape(settings.job_name)}</td>
</tr>
<tr>
<th width="20%" align="left">Creation date</th>
<td width="80%" align="left">{escape(creation_date)}</td>
</tr>
<tr>
<th width="20%" align="left">Version</th>
<td width="80%" align="left">{escape(settings.version)}</td>
</tr>
<tr>
<th width="20%" align="left">Distance Units</th>
<td width="80%" align="left">{escape(settings.distance_units)}</td>
</tr>
<tr>
<th width="20%" align="left">Angle units</th>
<td width="80%" align="left">{escape(settings.angle_units)}</td>
</tr>
<tr>
<th width="20%" align="left">Pressure Units</th>
<td width="80%" align="left">{escape(settings.pressure_units)}</td>
</tr>
<tr>
<th width="20%" align="left">Temperature Units</th>
<td width="80%" align="left">{escape(settings.temperature_units)}</td>
</tr></table> <br>'''
    )

    coord_rows = [("System", settings.system), ("Zone", settings.zone), ("Datum", settings.datum)]
    proj_rows = [
        ("Projection", settings.projection),
        ("Origin lat", settings.origin_lat),
        ("Origin long", settings.origin_long),
        ("False easting", settings.false_easting),
        ("False northing", settings.false_northing),
        ("Scale", settings.scale),
        ("South azimuth (grid)", settings.south_azimuth),
        ("Grid coords", settings.grid_coords),
        ("Ellipsoid", settings.ellipsoid),
    ]
    datum_rows = [
        ("Type", settings.datum_transform_type),
        ("Semi-major axis", settings.datum_transform_a),
        ("Flattening", settings.datum_transform_f),
        ("Rotation X", settings.rotation_x),
        ("Rotation Y", settings.rotation_y),
        ("Rotation Z", settings.rotation_z),
        ("Translation X", settings.translation_x),
        ("Translation Y", settings.translation_y),
        ("Translation Z", settings.translation_z),
        ("Scale", scale_ppm),
    ]

    sections.append(_table_kv("Coordinate system (Job)", coord_rows))
    sections.append(_table_kv("Projection", proj_rows, trailing_br=True))
    sections.append(_table_kv("Local site", [("Type", settings.local_site_type)]))
    sections.append(_table_kv("Datum transformation", datum_rows, trailing_br=True))
    sections.append(" <br>")
    sections.append(_table_kv("Collected Field Data (ECEF deltas: APC to APC)", [], bold_caption=True, trailing_br=True))
    sections.append(_table_kv("Projection", proj_rows[:-2] + [("Ellipsoid", settings.ellipsoid)], trailing_br=True))
    sections.append(_table_kv("Local site", [("Type", settings.local_site_type)]))
    sections.append(_table_kv("Datum transformation", datum_rows))
    sections.append(_table_kv("Coordinate system", coord_rows, trailing_br=True))
    sections.append(
        _table_kv(
            "Corrections",
            [
                ("South azimuth (grid)", settings.south_azimuth),
                ("Grid coords", settings.grid_coords),
                ("Magnetic declination", magnetic_declination),
                ("Distances", distances_mode),
                ("Neighborhood adjustment", neighborhood_adjustment),
            ],
            trailing_br=True,
        )
    )
    sections.append(
        _table_kv(
            "Feature library",
            [
                ("Library name", feature_library_name),
                ("Library File Name", feature_library_file),
                ("Attribute Support", feature_attr_support),
            ],
            trailing_br=True,
        )
    )
    sections.append(
        _table_5pairs(
            "Rover options",
            [[("Elevation mask", rover_elev_mask), ("PDOP mask", rover_pdop_mask)]],
            trailing_br=True,
        )
    )
    sections.append(" <br> <br>")
    sections.append(_table_kv("Reduced points", [], bold_caption=True, trailing_br=True))
    sections.append("\n".join(_reduced_point_table(point) for point in points))

    body = "".join(sections)
    return f'''<html xmlns:msxsl="urn:schemas-microsoft-com:xslt">
<title>Survey Report</title>
<h1>Survey Report</h1>
{STYLE}
<head>
<META http-equiv="Content-Type" content="text/html; charset=utf-8">
</head>
<body>{body}</body>
</html>'''

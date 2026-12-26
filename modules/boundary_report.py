from __future__ import annotations

from html import escape
from pathlib import Path

from .geometry_analysis import BoundaryAnalysis
from .models import ProjectSettings, SurveyPoint


def render_boundary_report(settings: ProjectSettings, points: list[SurveyPoint], analysis: BoundaryAnalysis) -> str:
    edge_rows = []
    for edge in analysis.edges:
        edge_rows.append(
            f"<tr><td>{edge.index}</td><td>{escape(edge.start_point)}</td><td>{escape(edge.end_point)}</td><td>{edge.length:.3f}</td><td>{edge.azimuth_deg:.3f}</td><td>{escape(edge.bearing_text)}</td><td>{escape(edge.classification.title())}</td></tr>"
        )
    point_rows = []
    for idx, pt in enumerate(points, start=1):
        point_rows.append(
            f"<tr><td>{idx}</td><td>{escape(pt.point_name)}</td><td>{pt.easting:.4f}</td><td>{pt.northing:.4f}</td><td>{pt.elevation:.4f}</td><td>{escape(pt.code)}</td></tr>"
        )
    return f'''<html><head><meta charset="utf-8"><title>Boundary Report</title>
<style>
body{{font-family:Arial,Helvetica,sans-serif;font-size:12px;margin:20px;color:#222}}
h1,h2{{margin:0 0 12px 0}}
table{{width:100%;border-collapse:collapse;margin:0 0 16px 0}}
th,td{{border:1px solid #bfc7d1;padding:6px 8px}}
th{{background:#eef3f8;text-align:left}}
</style></head><body>
<h1>Boundary Report</h1>
<table>
<tr><th>Job Name</th><td>{escape(settings.job_name)}</td><th>Date</th><td>{settings.creation_date.isoformat()}</td></tr>
<tr><th>System</th><td>{escape(settings.system)}</td><th>Zone</th><td>{escape(settings.zone)}</td></tr>
<tr><th>Datum</th><td>{escape(settings.datum)}</td><th>Projection</th><td>{escape(settings.projection)}</td></tr>
</table>
<h2>Summary</h2>
<table>
<tr><th>Area</th><td>{analysis.area:.3f} m²</td><th>Perimeter</th><td>{analysis.perimeter:.3f} m</td></tr>
<tr><th>North Length</th><td>{analysis.north_length:.3f} m</td><th>South Length</th><td>{analysis.south_length:.3f} m</td></tr>
<tr><th>East Length</th><td>{analysis.east_length:.3f} m</td><th>West Length</th><td>{analysis.west_length:.3f} m</td></tr>
<tr><th>Orientation</th><td colspan="3">{escape(analysis.orientation)}</td></tr>
</table>
<h2>Boundary Segments</h2>
<table><tr><th>#</th><th>From</th><th>To</th><th>Length</th><th>Azimuth</th><th>Bearing</th><th>Classified Side</th></tr>{''.join(edge_rows)}</table>
<h2>Point List</h2>
<table><tr><th>#</th><th>Point</th><th>Easting</th><th>Northing</th><th>Elevation</th><th>Code</th></tr>{''.join(point_rows)}</table>
</body></html>'''


def write_boundary_report(path: Path, settings: ProjectSettings, points: list[SurveyPoint], analysis: BoundaryAnalysis) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_boundary_report(settings, points, analysis), encoding='utf-8')
    return path

from __future__ import annotations

from html import escape

from .coordinates import resolve_zone_and_hemisphere, utm_to_latlon
from .models import ProjectSettings, SurveyPoint


def _color_abgr(hex_rgb: str, alpha: str = "ff") -> str:
    rgb = hex_rgb.strip().lstrip("#")
    if len(rgb) != 6:
        rgb = "0000ff"
    rr, gg, bb = rgb[0:2], rgb[2:4], rgb[4:6]
    return f"{alpha}{bb}{gg}{rr}"



def _point_coordinates(point: SurveyPoint, settings: ProjectSettings) -> tuple[float, float]:
    if point.latitude is not None and point.longitude is not None:
        return point.latitude, point.longitude
    zone_number, hemisphere = resolve_zone_and_hemisphere(zone_text=settings.zone)
    geo = utm_to_latlon(point.easting, point.northing, zone_number, hemisphere)
    return geo.latitude, geo.longitude



def build_kml(points: list[SurveyPoint], settings: ProjectSettings) -> str:
    if not points:
        raise ValueError("No points available for KML export.")

    rows: list[tuple[SurveyPoint, float, float]] = []
    coord_parts: list[str] = []
    for point in points:
        lat, lon = _point_coordinates(point, settings)
        rows.append((point, lat, lon))
        coord_parts.append(f"{lon:.9f},{lat:.9f},{point.elevation:.3f}")

    coords_line = " ".join(coord_parts)
    closed_coords = coords_line + " " + coord_parts[0] if len(coord_parts) >= 3 else coords_line
    point_color = _color_abgr(settings.kml_point_color, "ff")
    line_color = _color_abgr(settings.kml_line_color, "ff")
    poly_fill_color = _color_abgr(settings.kml_polygon_fill_color, settings.kml_polygon_fill_alpha)

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2">',
        '<Document>',
        f"<name>{escape(settings.job_name)}</name>",
        f"<description>{escape(settings.kml_description)}</description>",
        '<Style id="pointStyle">',
        '<IconStyle>',
        f"<color>{point_color}</color>",
        f"<scale>{settings.kml_point_scale:.2f}</scale>",
        f"<Icon><href>{escape(settings.kml_icon_href)}</href></Icon>",
        '</IconStyle>',
        f"<LabelStyle><scale>{settings.kml_label_scale:.2f}</scale></LabelStyle>",
        '</Style>',
        '<Style id="lineStyle">',
        '<LineStyle>',
        f"<color>{line_color}</color>",
        f"<width>{settings.kml_line_width:.2f}</width>",
        '</LineStyle>',
        '</Style>',
        '<Style id="polygonStyle">',
        '<LineStyle>',
        f"<color>{line_color}</color>",
        f"<width>{settings.kml_line_width:.2f}</width>",
        '</LineStyle>',
        '<PolyStyle>',
        f"<color>{poly_fill_color}</color>",
        '</PolyStyle>',
        '</Style>',
    ]

    if settings.kml_include_points:
        parts.extend(['<Folder>', '<name>Points</name>'])
        for point, lat, lon in rows:
            parts.extend(
                [
                    '<Placemark>',
                    f"<name>{escape(point.point_name)}</name>",
                    f"<description>{escape(_build_point_description(point, lat, lon))}</description>",
                    '<styleUrl>#pointStyle</styleUrl>',
                    f"<Point><coordinates>{lon:.9f},{lat:.9f},{point.elevation:.3f}</coordinates></Point>",
                    '</Placemark>',
                ]
            )
        parts.extend(['</Folder>'])

    if settings.kml_include_polyline and len(points) >= 2:
        coords_to_use = closed_coords if settings.kml_close_polyline and len(points) >= 3 else coords_line
        parts.extend(
            [
                '<Placemark>',
                f"<name>{escape(settings.kml_polyline_name)}</name>",
                '<styleUrl>#lineStyle</styleUrl>',
                '<LineString>',
                '<tessellate>1</tessellate>',
                f"<coordinates>{coords_to_use}</coordinates>",
                '</LineString>',
                '</Placemark>',
            ]
        )

    if settings.kml_include_polygon and len(points) >= 3:
        parts.extend(
            [
                '<Placemark>',
                f"<name>{escape(settings.kml_polygon_name)}</name>",
                '<styleUrl>#polygonStyle</styleUrl>',
                '<Polygon>',
                '<tessellate>1</tessellate>',
                '<outerBoundaryIs>',
                '<LinearRing>',
                f"<coordinates>{closed_coords}</coordinates>",
                '</LinearRing>',
                '</outerBoundaryIs>',
                '</Polygon>',
                '</Placemark>',
            ]
        )

    parts.extend(['</Document>', '</kml>'])
    return "\n".join(parts) + "\n"



def _build_point_description(point: SurveyPoint, lat: float, lon: float) -> str:
    fields = [
        f"Easting={point.easting:.3f}",
        f"Northing={point.northing:.3f}",
        f"Elevation={point.elevation:.3f}",
        f"Latitude={lat:.9f}",
        f"Longitude={lon:.9f}",
    ]
    if point.code:
        fields.append(f"Code={point.code}")
    return " | ".join(fields)

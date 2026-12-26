from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(slots=True)
class SurveyPoint:
    point_name: str
    easting: float
    northing: float
    elevation: float
    code: str = ""
    latitude: float | None = None
    longitude: float | None = None


@dataclass(slots=True)
class ProjectSettings:
    job_name: str
    creation_date: date
    version: str = "Trimble General Survey 3.21"
    distance_units: str = "Meters"
    angle_units: str = "Degrees"
    pressure_units: str = "mbar"
    temperature_units: str = "Celsius"
    system: str = "World wide/UTM"
    zone: str = "37 North"
    datum: str = "WGS 1984"
    projection: str = "Transverse Mercator"
    origin_lat: str = '0\N{DEGREE SIGN}00\'00.00000"N'
    origin_long: str = '39\N{DEGREE SIGN}00\'00.00000"E'
    false_easting: str = "500000.000"
    false_northing: str = "0.000"
    scale: str = "0.99960000"
    south_azimuth: str = "No"
    grid_coords: str = "Increase North-East"
    ellipsoid: str = "Semi-major axis: 6378137.000  Flattening: 298.25722356"
    local_site_type: str = "Grid"
    datum_transform_type: str = "Seven parameter"
    datum_transform_a: str = "6378137.000"
    datum_transform_f: str = "298.257223"
    rotation_x: str = '0\N{DEGREE SIGN}00\'00.0000"'
    rotation_y: str = '0\N{DEGREE SIGN}00\'00.0000"'
    rotation_z: str = '0\N{DEGREE SIGN}00\'00.0000"'
    translation_x: str = "0.000"
    translation_y: str = "0.000"
    translation_z: str = "0.000"
    scale_ppm: str = "0.000"

    cad_text_style: str = "SURVEY_ANNOT"
    cad_font_name: str = "arial.ttf"
    cad_paper_text_height_mm: float = 2.5
    cad_annotation_scale: int = 100
    point_symbol_radius_factor: float = 0.35
    point_layer: str = "SURV_POINT"
    name_layer: str = "SURV_NAME"
    elev_layer: str = "SURV_ELEV"
    coord_layer: str = "SURV_COORD"
    polyline_layer: str = "SURV_PLINE"
    polygon_layer: str = "SURV_POLYGON"
    show_coordinate_label: bool = True
    show_point_code: bool = False
    pdmode: int = 35
    pdsize: float = 0.0

    export_kml: bool = True
    kml_include_points: bool = True
    kml_include_polyline: bool = True
    kml_include_polygon: bool = True
    kml_close_polyline: bool = True
    kml_description: str = "Exported from Survey Raw Data Pro"
    kml_polyline_name: str = "Survey Polyline"
    kml_polygon_name: str = "Survey Polygon"
    kml_icon_href: str = "http://maps.google.com/mapfiles/kml/pushpin/red-pushpin.png"
    kml_point_scale: float = 1.0
    kml_label_scale: float = 0.8
    kml_line_width: float = 3.0
    kml_point_color: str = "ff0000"
    kml_line_color: str = "0000ff"
    kml_polygon_fill_color: str = "00ff00"
    kml_polygon_fill_alpha: str = "40"

    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def cad_model_text_height(self) -> float:
        scale = max(int(self.cad_annotation_scale), 1)
        return max((float(self.cad_paper_text_height_mm) / 1000.0) * scale, 0.001)

    @property
    def cad_name_offset(self) -> tuple[float, float]:
        h = self.cad_model_text_height
        return (1.2 * h, 1.2 * h)

    @property
    def cad_elev_offset(self) -> tuple[float, float]:
        h = self.cad_model_text_height
        return (1.2 * h, -1.4 * h)

    @property
    def cad_coord_offset(self) -> tuple[float, float]:
        h = self.cad_model_text_height
        return (1.2 * h, -2.9 * h)

    @property
    def cad_point_symbol_radius(self) -> float:
        return max(self.cad_model_text_height * self.point_symbol_radius_factor, 0.05)

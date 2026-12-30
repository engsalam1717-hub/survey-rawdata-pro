from __future__ import annotations

import math
import re
from dataclasses import dataclass

WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_E2 = WGS84_F * (2 - WGS84_F)
WGS84_E_PRIME2 = WGS84_E2 / (1 - WGS84_E2)
UTM_K0 = 0.9996


class CoordinateConversionError(ValueError):
    pass


@dataclass(slots=True)
class UTMCoordinate:
    easting: float
    northing: float
    zone_number: int
    hemisphere: str


@dataclass(slots=True)
class GeographicCoordinate:
    latitude: float
    longitude: float


ZONE_RE = re.compile(r"(?P<num>\d{1,2})\s*(?P<hem>North|South|[NnSs])?", re.IGNORECASE)


def parse_zone_string(zone_text: str | None) -> tuple[int | None, str | None]:
    text = (zone_text or "").strip()
    if not text:
        return None, None
    m = ZONE_RE.search(text)
    if not m:
        return None, None
    num = int(m.group("num"))
    hem_raw = (m.group("hem") or "").strip().lower()
    if hem_raw in {"n", "north"}:
        hemisphere = "N"
    elif hem_raw in {"s", "south"}:
        hemisphere = "S"
    else:
        hemisphere = None
    if not (1 <= num <= 60):
        raise CoordinateConversionError(f"Invalid UTM zone number: {num}")
    return num, hemisphere



def format_zone_label(zone_number: int, hemisphere: str) -> str:
    return f"{zone_number} {'North' if hemisphere.upper() == 'N' else 'South'}"



def utm_zone_from_longitude(longitude: float) -> int:
    if not -180.0 <= longitude <= 180.0:
        raise CoordinateConversionError("Longitude must be between -180 and 180 degrees.")
    return int((longitude + 180.0) / 6.0) + 1



def latitude_to_hemisphere(latitude: float) -> str:
    return "N" if latitude >= 0 else "S"



def resolve_zone_and_hemisphere(*, latitude: float | None = None, longitude: float | None = None, zone_text: str | None = None) -> tuple[int, str]:
    parsed_zone, parsed_hemisphere = parse_zone_string(zone_text)
    if parsed_zone is None:
        if longitude is None:
            raise CoordinateConversionError("Longitude is required to auto-detect UTM zone.")
        parsed_zone = utm_zone_from_longitude(longitude)
    if parsed_hemisphere is None:
        if latitude is None:
            raise CoordinateConversionError("Latitude is required to determine hemisphere.")
        parsed_hemisphere = latitude_to_hemisphere(latitude)
    return parsed_zone, parsed_hemisphere.upper()



def latlon_to_utm(latitude: float, longitude: float, zone_number: int | None = None, hemisphere: str | None = None) -> UTMCoordinate:
    if not -80.0 <= latitude <= 84.0:
        raise CoordinateConversionError("Latitude is outside standard UTM limits (-80 to 84 degrees).")
    if not -180.0 <= longitude <= 180.0:
        raise CoordinateConversionError("Longitude must be between -180 and 180 degrees.")

    zone_number = zone_number or utm_zone_from_longitude(longitude)
    hemisphere = (hemisphere or latitude_to_hemisphere(latitude)).upper()
    if hemisphere not in {"N", "S"}:
        raise CoordinateConversionError("Hemisphere must be N or S.")

    lat_rad = math.radians(latitude)
    lon_rad = math.radians(longitude)
    lon_origin = (zone_number - 1) * 6 - 180 + 3
    lon_origin_rad = math.radians(lon_origin)

    n = WGS84_A / math.sqrt(1 - WGS84_E2 * math.sin(lat_rad) ** 2)
    t = math.tan(lat_rad) ** 2
    c = WGS84_E_PRIME2 * math.cos(lat_rad) ** 2
    a = math.cos(lat_rad) * (lon_rad - lon_origin_rad)

    m = (
        WGS84_A
        * (
            (1 - WGS84_E2 / 4 - 3 * WGS84_E2 ** 2 / 64 - 5 * WGS84_E2 ** 3 / 256) * lat_rad
            - (3 * WGS84_E2 / 8 + 3 * WGS84_E2 ** 2 / 32 + 45 * WGS84_E2 ** 3 / 1024) * math.sin(2 * lat_rad)
            + (15 * WGS84_E2 ** 2 / 256 + 45 * WGS84_E2 ** 3 / 1024) * math.sin(4 * lat_rad)
            - (35 * WGS84_E2 ** 3 / 3072) * math.sin(6 * lat_rad)
        )
    )

    easting = UTM_K0 * n * (
        a
        + (1 - t + c) * a ** 3 / 6
        + (5 - 18 * t + t ** 2 + 72 * c - 58 * WGS84_E_PRIME2) * a ** 5 / 120
    ) + 500000.0

    northing = UTM_K0 * (
        m
        + n
        * math.tan(lat_rad)
        * (
            a ** 2 / 2
            + (5 - t + 9 * c + 4 * c ** 2) * a ** 4 / 24
            + (61 - 58 * t + t ** 2 + 600 * c - 330 * WGS84_E_PRIME2) * a ** 6 / 720
        )
    )
    if hemisphere == "S":
        northing += 10000000.0

    return UTMCoordinate(easting=easting, northing=northing, zone_number=zone_number, hemisphere=hemisphere)



def utm_to_latlon(easting: float, northing: float, zone_number: int, hemisphere: str) -> GeographicCoordinate:
    hemisphere = hemisphere.upper()
    if hemisphere not in {"N", "S"}:
        raise CoordinateConversionError("Hemisphere must be N or S.")
    if not (1 <= int(zone_number) <= 60):
        raise CoordinateConversionError("UTM zone must be between 1 and 60.")

    x = easting - 500000.0
    y = northing
    if hemisphere == "S":
        y -= 10000000.0

    m = y / UTM_K0
    mu = m / (
        WGS84_A
        * (1 - WGS84_E2 / 4 - 3 * WGS84_E2 ** 2 / 64 - 5 * WGS84_E2 ** 3 / 256)
    )

    e1 = (1 - math.sqrt(1 - WGS84_E2)) / (1 + math.sqrt(1 - WGS84_E2))
    j1 = 3 * e1 / 2 - 27 * e1 ** 3 / 32
    j2 = 21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32
    j3 = 151 * e1 ** 3 / 96
    j4 = 1097 * e1 ** 4 / 512

    fp = mu + j1 * math.sin(2 * mu) + j2 * math.sin(4 * mu) + j3 * math.sin(6 * mu) + j4 * math.sin(8 * mu)

    c1 = WGS84_E_PRIME2 * math.cos(fp) ** 2
    t1 = math.tan(fp) ** 2
    n1 = WGS84_A / math.sqrt(1 - WGS84_E2 * math.sin(fp) ** 2)
    r1 = WGS84_A * (1 - WGS84_E2) / (1 - WGS84_E2 * math.sin(fp) ** 2) ** 1.5
    d = x / (n1 * UTM_K0)

    lat = fp - (n1 * math.tan(fp) / r1) * (
        d ** 2 / 2
        - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * WGS84_E_PRIME2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * WGS84_E_PRIME2 - 3 * c1 ** 2) * d ** 6 / 720
    )

    lon_origin = (zone_number - 1) * 6 - 180 + 3
    lon = math.radians(lon_origin) + (
        d
        - (1 + 2 * t1 + c1) * d ** 3 / 6
        + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * WGS84_E_PRIME2 + 24 * t1 ** 2) * d ** 5 / 120
    ) / math.cos(fp)

    return GeographicCoordinate(latitude=math.degrees(lat), longitude=math.degrees(lon))

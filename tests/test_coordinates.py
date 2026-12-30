import pytest

from modules.coordinates import (
    CoordinateConversionError,
    latlon_to_utm,
    parse_zone_string,
    resolve_zone_and_hemisphere,
    utm_to_latlon,
)


@pytest.mark.parametrize(
    ("zone_text", "expected"),
    [
        ("37 North", (37, "N")),
        ("37 South", (37, "S")),
        ("37N", (37, "N")),
        ("37s", (37, "S")),
        ("37", (37, None)),
        ("", (None, None)),
        (None, (None, None)),
        ("invalid", (None, None)),
    ],
)
def test_parse_zone_string(zone_text, expected):
    assert parse_zone_string(zone_text) == expected


@pytest.mark.parametrize("bad_zone", ["0", "61", "99 North"])
def test_parse_zone_string_invalid_number(bad_zone):
    with pytest.raises(CoordinateConversionError):
        parse_zone_string(bad_zone)


def test_resolve_zone_and_hemisphere_infers_from_latlon():
    assert resolve_zone_and_hemisphere(latitude=-33.8688, longitude=151.2093, zone_text="") == (56, "S")
    assert resolve_zone_and_hemisphere(latitude=-33.8688, longitude=151.2093, zone_text="56") == (56, "S")
    assert resolve_zone_and_hemisphere(latitude=21.7, longitude=39.0, zone_text="37") == (37, "N")


@pytest.mark.parametrize(
    ("lat", "lon", "expected_zone", "expected_hem"),
    [
        (21.7, 39.0, 37, "N"),
        (24.7136, 46.6753, 38, "N"),
        (-33.8688, 151.2093, 56, "S"),
    ],
)
def test_utm_roundtrip_precision(lat, lon, expected_zone, expected_hem):
    utm = latlon_to_utm(lat, lon)
    assert utm.zone_number == expected_zone
    assert utm.hemisphere == expected_hem
    geo = utm_to_latlon(utm.easting, utm.northing, utm.zone_number, utm.hemisphere)
    assert abs(geo.latitude - lat) < 1e-7
    assert abs(geo.longitude - lon) < 1e-7


def test_latlon_to_utm_bounds():
    with pytest.raises(CoordinateConversionError):
        latlon_to_utm(85.0, 39.0)
    with pytest.raises(CoordinateConversionError):
        latlon_to_utm(-81.0, 39.0)
    with pytest.raises(CoordinateConversionError):
        latlon_to_utm(21.7, 181.0)

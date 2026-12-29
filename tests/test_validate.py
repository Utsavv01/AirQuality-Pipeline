from validate import validate_reading, to_ugm3

SENSOR = {"location_id": 1, "parameter": "pm25", "units": "µg/m³"}


def reading(value):
    return {"value": value,
            "period": {"datetimeFrom": {"utc": "2026-12-28T08:00:00Z"}}}


def test_valid_reading():
    row, reason = validate_reading(reading(42.5), SENSOR)
    assert reason is None and row[3] == 42.5


def test_negative_rejected():
    assert validate_reading(reading(-5), SENSOR)[1] == "negative_value"


def test_impossible_rejected():
    assert validate_reading(reading(5000), SENSOR)[1] == "impossible_value"


def test_missing_field_rejected():
    assert validate_reading({}, SENSOR)[1] == "missing_field"


def test_ppm_conversion():
    assert to_ugm3(0.05, "no2", "ppm") == 0.05 * 1880
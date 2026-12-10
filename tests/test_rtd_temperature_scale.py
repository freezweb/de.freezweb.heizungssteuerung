import pytest

from heizung.lib.iohw import _raw_temp_value


@pytest.mark.parametrize('raw, expected', [
    (0, 0.0), (1, 0.1), (-1, -0.1), (80, 8.0), (81, 8.1),
    (92, 9.2), (119, 11.9), (120, 12.0), (121, 12.1),
    (-119, -11.9), (-120, -12.0), (-121, -12.1),
    (190, 19.0), (500, 50.0), (700, 70.0), ('81', 8.1),
])
def test_rtd_tenths_are_independent_of_temperature(raw, expected):
    assert _raw_temp_value(raw) == pytest.approx(expected)


@pytest.mark.parametrize('raw', [None, '', 'unavailable', 8000, -8000, 32767])
def test_existing_invalid_and_extreme_value_rejection_is_preserved(raw):
    assert _raw_temp_value(raw) is None


def test_crossing_twelve_degrees_has_no_artificial_temperature_jump():
    values = [_raw_temp_value(raw) for raw in range(115, 126)]
    assert all(b-a == pytest.approx(0.1) for a,b in zip(values, values[1:]))

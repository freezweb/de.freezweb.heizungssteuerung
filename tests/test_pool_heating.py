from heizung.lib.pool_heating import compute_pool_heating


def _compute(actual_c: float | None, previous_active: bool = False, **overrides):
    params = {
        "requested": True,
        "enabled": True,
        "actual_c": actual_c,
        "previous_active": previous_active,
        "target_c": 35.0,
        "hysteresis_k": 0.5,
        "vl_min_c": 38.0,
        "vl_max_c": 50.0,
        "vl_base_delta_k": 3.0,
        "vl_gain": 2.0,
    }
    params.update(overrides)
    return compute_pool_heating(**params)


def test_pool_heating_starts_below_target_minus_hysteresis():
    state = _compute(34.4)

    assert state.active is True
    assert state.vl_soll_c == 39.2
    assert state.reason == "heizen"


def test_pool_heating_holds_previous_state_inside_hysteresis():
    assert _compute(34.8, previous_active=True).active is True
    assert _compute(34.8, previous_active=False).active is False


def test_pool_heating_stops_at_target():
    state = _compute(35.0, previous_active=True)

    assert state.active is False
    assert state.vl_soll_c is None
    assert state.reason == "ziel_erreicht"


def test_pool_heating_raises_and_limits_flow_target_when_pool_is_cold():
    state = _compute(25.0)

    assert state.active is True
    assert state.vl_soll_c == 50.0


def test_pool_heating_is_safe_off_without_valid_pool_sensor():
    assert _compute(None).reason == "sensor_unplausibel"
    assert _compute(850.0).active is False


def test_pool_heating_requires_request_and_release():
    assert _compute(20.0, requested=False).reason == "keine_anforderung"
    assert _compute(20.0, enabled=False).reason == "freigabe_aus"

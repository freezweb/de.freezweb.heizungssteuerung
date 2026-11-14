from unittest.mock import Mock

from heizung.lib.cycle_timing import CycleTiming


def test_normal_cycle_is_silent():
    log = Mock()
    timer = CycleTiming(10, clock=lambda: 10.1)
    timer.mark("io")
    timer.report(log)
    log.warning.assert_not_called()


def test_slow_cycle_attributes_wait_to_section():
    log = Mock()
    times = iter([10.01, 10.52, 10.522])
    timer = CycleTiming(10, clock=lambda: next(times))
    timer.mark("read")
    timer.mark("relay")
    timer.mark("publish")
    timer.report(log)
    args = log.warning.call_args.args
    assert abs(args[1] - 522) < 0.001
    assert "relay=510.0ms" in args[2]
    assert "publish" not in args[2]

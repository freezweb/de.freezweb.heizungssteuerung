from pathlib import Path

from heizung.lib.config import IoMap, load_yaml
from heizung.lib.intercpu import IR_RTD_BASE, encode_input_registers
from heizung.lib.iohw import HardwareSnapshot


def test_keller_temperature_mapping_preserves_verified_channel_identity():
    path = Path(__file__).resolve().parents[1] / "config/io_map.keller.yaml.example"
    mapping = IoMap.from_dict(load_yaml(path))
    expected = {
        "K-RTD01": ("RTDValue_465_1", "hk_backup_rl"),
        "K-RTD02": ("RTDValue_465_2", "fbh_eg_rl"),
        "K-RTD03": ("RTDValue_554_1", "hk_backup_vl"),
        "K-RTD04": ("RTDValue_554_2", "fbh_eg_vl"),
    }
    assert {
        key: (channel.pictory_name, channel.komponente)
        for key, channel in mapping.rtd.items()
    } == expected
    readings = dict(zip(expected, (31.1, 22.2, 43.3, 24.4)))
    registers = encode_input_registers(
        mapping, HardwareSnapshot(rtd=readings), {}, {}, status=7, command_counter=1
    )
    assert [registers[IR_RTD_BASE + i] for i in range(4)] == [311, 222, 433, 244]

from heizung.__main__ import _pool_temperature_for_control, _publish_pool_discovery
from heizung.lib.config import AppConfig, ChannelConfig, IoMap
from heizung.lib.iohw import HardwareSnapshot
from heizung.lib.mqtt_bridge import MqttBridge
from pathlib import Path
from types import SimpleNamespace


class _Msg:
    def __init__(self, topic: str, payload: str) -> None:
        self.topic = topic
        self.payload = payload.encode()


class _Client:
    def __init__(self) -> None:
        self.messages = []
        self.rc = 0

    def publish(self, topic: str, payload: str, qos: int, retain: bool):
        self.messages.append((topic, payload, qos, retain))
        return SimpleNamespace(rc=self.rc)

    def subscribe(self, topic):
        pass


class _DiscoveryMqtt:
    base = "heizung"

    def __init__(self) -> None:
        self.messages = []

    def publish_json(self, topic: str, payload: dict, retain: bool) -> None:
        self.messages.append((topic, payload, retain))


def test_pv_flags_are_received_from_ha_mqtt():
    bridge = MqttBridge({"topics": {"base": "heizung"}})

    bridge._on_message(None, None, _Msg("heizung/pv/ueberschuss/set", "1"))
    bridge._on_message(None, None, _Msg("heizung/pv/mangel/set", "true"))
    bridge._on_message(None, None, _Msg("heizung/pv/mangel/set", "0"))

    assert bridge.pv == {"ueberschuss": True, "mangel": False}


def test_publish_skips_unchanged_payloads():
    bridge = MqttBridge({"topics": {"base": "heizung"}})
    client = _Client()
    bridge._client = client
    bridge.connected = True

    bridge.publish("heizung/temp/aussen/state", "20.0", retain=True)
    bridge.publish("heizung/temp/aussen/state", "20.0", retain=True)
    bridge.publish("heizung/temp/aussen/state", "20.1", retain=True)

    assert client.messages == [
        ("heizung/temp/aussen/state", "20.0", 0, True),
        ("heizung/temp/aussen/state", "20.1", 0, True),
    ]


def test_publish_force_resends_same_payload():
    bridge = MqttBridge({"topics": {"base": "heizung"}})
    client = _Client()
    bridge._client = client
    bridge.connected = True

    bridge.publish("heizung/status", "online", retain=True)
    bridge.publish("heizung/status", "online", retain=True, force=True)

    assert client.messages == [
        ("heizung/status", "online", 0, True),
        ("heizung/status", "online", 0, True),
    ]


def test_reconnect_republishes_current_burner_and_fault_states():
    bridge = MqttBridge({})
    client = _Client()
    bridge._client = client
    bridge._on_connect(client, None, None, 0)
    bridge.publish("heizung/brenner/state", "1", retain=True)
    bridge.publish("heizung/wasserdruck/stoerung", "0", retain=True)
    bridge._on_disconnect(client, None, 7)
    before = len(client.messages)
    bridge.publish("heizung/brenner/state", "0", retain=True)
    bridge.publish("heizung/wasserdruck/stoerung", "1", retain=True)
    assert len(client.messages) == before
    bridge._on_connect(client, None, None, 0)
    bridge.publish("heizung/brenner/state", "0", retain=True)
    bridge.publish("heizung/wasserdruck/stoerung", "1", retain=True)
    assert client.messages[-2:] == [
        ("heizung/brenner/state", "0", 0, True),
        ("heizung/wasserdruck/stoerung", "1", 0, True),
    ]


def test_reconnect_resends_even_unchanged_state():
    bridge = MqttBridge({})
    client = _Client()
    bridge._client = client
    bridge._on_connect(client, None, None, 0)
    bridge.publish("heizung/brenner/state", "0", retain=True)
    bridge._on_connect(client, None, None, 0)
    bridge.publish("heizung/brenner/state", "0", retain=True)
    assert sum(m[0] == "heizung/brenner/state" for m in client.messages) == 2


def test_failed_publish_is_retried_with_same_value():
    bridge = MqttBridge({})
    client = _Client()
    bridge._client = client
    bridge.connected = True
    client.rc = 4
    bridge.publish("heizung/brenner/state", "0", retain=True)
    assert "heizung/brenner/state" not in bridge._last_published
    client.rc = 0
    bridge.publish("heizung/brenner/state", "0", retain=True)
    assert len(client.messages) == 2
    assert bridge._last_published["heizung/brenner/state"] == "0"


def test_disconnect_during_publish_does_not_poison_new_cache():
    bridge = MqttBridge({})

    class DisconnectingClient(_Client):
        def publish(self, *args, **kwargs):
            result = super().publish(*args, **kwargs)
            bridge._on_disconnect(self, None, 7)
            return result

    bridge._client = DisconnectingClient()
    bridge.connected = True
    bridge.publish("heizung/brenner/state", "0", retain=True)
    assert bridge._last_published == {}


def test_gate_button_creates_camera_checked_request():
    bridge = MqttBridge({"topics": {"base": "heizung"}})

    bridge._on_message(None, None, _Msg("heizung/tor/oeffnen_ganz/cmd", "1"))

    command = bridge.drain_commands()[0]
    assert command.typ == "tor_request"
    assert command.name == "oeffnen_ganz"


def test_only_ha_release_reaches_physical_gate_command():
    bridge = MqttBridge({"topics": {"base": "heizung"}})

    bridge._on_message(None, None, _Msg("heizung/tor/freigabe/cmd", '{"command":"schliessen"}'))

    command = bridge.drain_commands()[0]
    assert command.typ == "tor_command"
    assert command.name == "schliessen"


def test_pool_flockung_canister_reset_command_is_received():
    bridge = MqttBridge({"topics": {"base": "heizung"}})

    bridge._on_message(None, None, _Msg("heizung/pool/flockung/kanister/reset", "1"))

    command = bridge.drain_commands()[0]
    assert command.typ == "pool_flockung_canister_reset"
    assert command.name == "pool_flockung"


def test_house_presence_is_received_from_ha_mqtt():
    bridge = MqttBridge({"topics": {"base": "heizung"}})

    bridge._on_message(None, None, _Msg("heizung/anwesenheit/zuhause/state", "1"))
    assert bridge.house_occupied is True

    bridge._on_message(None, None, _Msg("heizung/anwesenheit/zuhause/state", "0"))
    assert bridge.house_occupied is False


def test_pool_temperature_is_received_directly_from_esphome_mqtt():
    bridge = MqttBridge({"topics": {"base": "heizung"}})

    bridge._on_message(None, None, _Msg("heizung/pool/temperatur/state", "20.3125"))

    assert bridge.pool_temperature_c == 20.3125
    assert bridge.pool_temperature_last_seen_ts is not None


def test_invalid_pool_temperature_preserves_last_valid_sample():
    bridge = MqttBridge({"topics": {"base": "heizung"}})
    bridge.pool_temperature_c = 20.0
    bridge.pool_temperature_last_seen_ts = 1000.0

    bridge._on_message(None, None, _Msg("heizung/pool/temperatur/state", "unknown"))

    assert bridge.pool_temperature_c == 20.0
    assert bridge.pool_temperature_last_seen_ts == 1000.0


def test_pool_temperature_prefers_fresh_mqtt_and_falls_back_to_rtd():
    app_config = AppConfig(
        root_dir=Path("."),
        config_dir=Path("config"),
        io_map=IoMap(
            revpi={},
            do={},
            di={},
            ai={},
            ao={},
            rtd={"RTD10": ChannelConfig("RTD10", "rtd", "RTDValue_2", "pool_wasser")},
        ),
        settings={"pool": {"temperature_mqtt_max_age_s": 120}},
        mqtt={},
        modbus_map={},
    )
    snapshot = HardwareSnapshot(rtd={"RTD10": 18.0})
    bridge = MqttBridge({"topics": {"base": "heizung"}})
    bridge.pool_temperature_c = 21.25
    bridge.pool_temperature_last_seen_ts = 1000.0

    assert _pool_temperature_for_control(app_config, bridge, snapshot, 1050.0) == 21.25
    assert _pool_temperature_for_control(app_config, bridge, snapshot, 1201.0) == 18.0


def test_brauchwasser_absence_mode_command_is_received():
    bridge = MqttBridge({"topics": {"base": "heizung"}})

    bridge._on_message(None, None, _Msg("heizung/brauchwasser/abwesenheit/mode/set", "force_off"))

    command = bridge.drain_commands()[0]
    assert command.typ == "brauchwasser_abwesenheit_mode_set"
    assert command.name == "brauchwasser_abwesenheit"


def test_empty_set_payload_is_ignored():
    bridge = MqttBridge({"topics": {"base": "heizung"}})

    bridge._on_message(None, None, _Msg("heizung/rasen_bewaesserung/regen_heute_mm/set", ""))

    assert bridge.drain_commands() == []


def test_pool_flockung_discovery_uses_home_assistant_volume_units():
    mqtt = _DiscoveryMqtt()

    _publish_pool_discovery(mqtt, "homeassistant", {"identifiers": ["heizung"]})

    units = {
        payload["object_id"]: payload.get("unit_of_measurement")
        for _, payload, _ in mqtt.messages
    }
    assert units["heizung_hauptsteuerung_pool_flockung_letzte_zugabe_ml"] == "mL"
    assert units["heizung_hauptsteuerung_pool_flockung_kanister_rest_ml"] == "mL"
    assert units["heizung_hauptsteuerung_pool_flockung_kanister_verbrauch_ml"] == "mL"
    assert units["heizung_hauptsteuerung_pool_flockung_verbrauch_heute_ml"] == "mL"
    assert units["heizung_hauptsteuerung_pool_flockung_verbrauch_tag_ml"] == "mL/d"

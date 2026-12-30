"""Tests for the entities and behavior added by this fork.

Core's tests are kept in separate files so they can be updated from upstream.
"""

from copy import deepcopy
from functools import partial
from typing import Any
from unittest.mock import Mock

from aioshelly.exceptions import DeviceConnectionError, RpcCallError
from aioshelly.rpc_device import RpcDevice
import pytest

from homeassistant.components.shelly.const import DOMAIN
from homeassistant.components.shelly.utils import get_rpc_switch_button_ui_key
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import EntityRegistry

from pytest_homeassistant.common import async_load_json_object_fixture

from . import MOCK_MAC, get_entity, init_integration

UI_COMPONENTS = [("powerstrip_ui", "POWERSTRIP_UI"), ("plugs_ui", "PLUGS_UI")]


@pytest.fixture(autouse=True)
def real_setters(mock_rpc_device: Mock) -> None:
    """Send the typed aioshelly setters through call_rpc to check the RPC calls."""
    for name in ("switch_setconfig", "plugs_ui_setconfig", "powerstrip_ui_setconfig"):
        setattr(
            mock_rpc_device, name, partial(getattr(RpcDevice, name), mock_rpc_device)
        )


async def _setup(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    mock_rpc_device: Mock,
    ui: str = "powerstrip_ui",
    changes: dict[str, dict[str, Any]] | None = None,
    fixture: str = "power_strip_gen4.json",
) -> dict[str, Any]:
    """Set up a device from a fixture and return its mutable config."""
    data = deepcopy(await async_load_json_object_fixture(hass, fixture, DOMAIN))
    config, status = data["config"], data["status"]
    if "switch:0" in config:
        config["switch:0"].update(undervoltage_limit=180, in_locked=False)
    if ui != "powerstrip_ui":
        config[ui] = config.pop("powerstrip_ui")
        status[ui] = status.pop("powerstrip_ui")
    for key, values in (changes or {}).items():
        config[key].update(values)

    monkeypatch.setattr(mock_rpc_device, "shelly", data["shelly"])
    monkeypatch.setattr(mock_rpc_device, "status", status)
    monkeypatch.setattr(mock_rpc_device, "config", config)
    await init_integration(hass, gen=4)
    mock_rpc_device.call_rpc.reset_mock()
    mock_rpc_device.update_config.reset_mock()
    return config


def _entity_id(hass: HomeAssistant, domain: str, unique_id: str) -> str:
    """Return the entity id of an entity which must exist."""
    entity_id = get_entity(hass, domain, unique_id)
    assert entity_id, f"Missing {domain} entity {unique_id}"
    return entity_id


def _switch_config(**config: Any) -> tuple[str, dict[str, Any]]:
    return "Switch.SetConfig", {"id": 0, "config": config}


# (domain, unique id, service, service data, expected RPC method and params)
WRITES = [
    *(
        ("number", f"switch:0-switch_{key}", "set_value", {"value": value})
        + (_switch_config(**{key: value}),)
        for key, value in (
            ("power_limit", 2000),
            ("voltage_limit", 250),
            ("undervoltage_limit", 200),
            ("current_limit", 10.5),
            ("auto_on_delay", 30),
            ("auto_off_delay", 45),
        )
    ),
    *(
        ("switch", f"switch:0-{key}", f"turn_{state}", {})
        + (_switch_config(**{key: state == "on"}),)
        for key in (
            "autorecover_voltage_errors",
            "auto_on",
            "auto_off",
            "reverse",
        )
        for state in ("on", "off")
    ),
    *(
        ("switch", "switch:0-switch_in_locked", f"turn_{state}", {})
        + (_switch_config(in_locked=state == "on"),)
        for state in ("on", "off")
    ),
    *(
        ("switch", "sys-eco_mode", f"turn_{state}", {})
        + (("Sys.SetConfig", {"config": {"device": {"eco_mode": state == "on"}}}),)
        for state in ("on", "off")
    ),
    *(
        ("switch", "cloud-cloud", f"turn_{state}", {})
        + (("Cloud.SetConfig", {"config": {"enable": state == "on"}}),)
        for state in ("on", "off")
    ),
    (
        "select",
        "switch:0-initial_state",
        "select_option",
        {"option": "restore_last"},
        _switch_config(initial_state="restore_last"),
    ),
    (
        "text",
        "switch:0-output_name",
        "set_value",
        {"value": "Desk"},
        _switch_config(name="Desk"),
    ),
    (
        "text",
        "sys-device_name",
        "set_value",
        {"value": "Office"},
        ("Sys.SetConfig", {"config": {"device": {"name": "Office"}}}),
    ),
    (
        "button",
        "switch:0-switch_reset_counters",
        "press",
        {},
        ("Switch.ResetCounters", {"id": 0}),
    ),
]


@pytest.mark.parametrize(
    ("domain", "unique_id", "service", "data", "rpc"),
    WRITES,
)
async def test_write(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    domain: str,
    unique_id: str,
    service: str,
    data: dict[str, Any],
    rpc: tuple[str, dict[str, Any]],
) -> None:
    """Test the RPC call sent by each new entity."""
    await _setup(hass, monkeypatch, mock_rpc_device)

    await hass.services.async_call(
        domain,
        service,
        {"entity_id": _entity_id(hass, domain, unique_id), **data},
        blocking=True,
    )

    mock_rpc_device.call_rpc.assert_called_once_with(*rpc)


@pytest.mark.parametrize("error", [DeviceConnectionError, RpcCallError(-1, "error")])
@pytest.mark.parametrize(
    ("domain", "unique_id", "service", "data"),
    [
        ("number", "switch:0-switch_power_limit", "set_value", {"value": 1}),
        ("switch", "switch:0-auto_on", "turn_on", {}),
        ("select", "switch:0-initial_state", "select_option", {"option": "off"}),
        ("text", "sys-device_name", "set_value", {"value": "x"}),
        ("button", "switch:0-switch_reset_counters", "press", {}),
        ("time", "powerstrip_ui-{}_night_mode_start_time", "set_value", {"time": "1:00"}),
    ],
)
async def test_write_errors(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    domain: str,
    unique_id: str,
    service: str,
    data: dict[str, Any],
    error: Exception,
) -> None:
    """Test that a failed write raises a Home Assistant error."""
    await _setup(hass, monkeypatch, mock_rpc_device)
    entity_id = _entity_id(hass, domain, unique_id.format("powerstrip_ui"))
    mock_rpc_device.call_rpc.side_effect = error

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            domain, service, {"entity_id": entity_id, **data}, blocking=True
        )

    mock_rpc_device.update_config.assert_not_called()


@pytest.mark.parametrize(
    ("domain", "unique_id", "state"),
    [
        ("number", "switch:0-switch_power_limit", "3360"),
        ("number", "switch:0-switch_voltage_limit", "280"),
        ("number", "switch:0-switch_undervoltage_limit", "180"),
        ("number", "switch:0-switch_current_limit", "12.0"),
        ("number", "switch:0-switch_auto_on_delay", "60.0"),
        ("number", "switch:0-switch_auto_off_delay", "60.0"),
        ("switch", "switch:0-autorecover_voltage_errors", "off"),
        ("switch", "switch:0-switch_in_locked", "off"),
        ("switch", "switch:0-auto_on", "off"),
        ("switch", "switch:0-auto_off", "off"),
        ("switch", "switch:0-reverse", "off"),
        ("select", "switch:0-initial_state", "on"),
        ("select", "switch:0-button_mode", "momentary"),
        ("text", "switch:0-output_name", ""),
        ("text", "switch:1-output_name", "Switch 1 name"),
    ],
)
async def test_output_state(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    domain: str,
    unique_id: str,
    state: str,
) -> None:
    """Test the state of the per output entities."""
    await _setup(hass, monkeypatch, mock_rpc_device)

    assert hass.states.get(_entity_id(hass, domain, unique_id)).state == state


@pytest.mark.parametrize(
    ("domain", "unique_id"),
    [
        ("number", "switch:0-switch_power_limit"),
        ("number", "switch:0-switch_voltage_limit"),
        ("number", "switch:0-switch_undervoltage_limit"),
        ("number", "switch:0-switch_current_limit"),
        ("switch", "switch:0-autorecover_voltage_errors"),
        ("switch", "switch:0-switch_in_locked"),
        ("switch", "switch:0-reverse"),
    ],
)
async def test_not_created_without_config_field(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    domain: str,
    unique_id: str,
) -> None:
    """Test entities are skipped when the device lacks the setting."""
    data = await async_load_json_object_fixture(hass, "power_strip_gen4.json", DOMAIN)
    config = deepcopy(data["config"])
    config["switch:0"].pop(unique_id.split("-", 1)[1].removeprefix("switch_"), None)
    monkeypatch.setattr(mock_rpc_device, "shelly", data["shelly"])
    monkeypatch.setattr(mock_rpc_device, "status", data["status"])
    monkeypatch.setattr(mock_rpc_device, "config", config)

    await init_integration(hass, gen=4)

    assert get_entity(hass, domain, unique_id) is None


async def test_device_entities(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test the state of the device level entities."""
    config = await _setup(hass, monkeypatch, mock_rpc_device)

    for domain, unique_id, state in (
        ("sensor", "sys-device_id", mock_rpc_device.shelly["id"]),
        ("text", "sys-device_name", config["sys"]["device"]["name"] or ""),
        ("switch", "sys-eco_mode", "on" if config["sys"]["device"]["eco_mode"] else "off"),
        ("switch", "cloud-cloud", "on" if config["cloud"]["enable"] else "off"),
    ):
        assert hass.states.get(_entity_id(hass, domain, unique_id)).state == state


async def test_unset_device_name_is_blank(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test an unset device name is not reported as unknown."""
    await _setup(
        hass,
        monkeypatch,
        mock_rpc_device,
        changes={"sys": {"device": {"name": None}}},
    )

    assert hass.states.get(_entity_id(hass, "text", "sys-device_name")).state == ""


@pytest.mark.parametrize(
    ("in_mode", "has_match_input"),
    [("follow", True), ("flip", True), ("momentary", False), ("detached", False)],
)
async def test_initial_state_options(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    in_mode: str,
    has_match_input: bool,
) -> None:
    """Test match_input is offered only for inputs with a persisted state."""
    await _setup(
        hass, monkeypatch, mock_rpc_device, changes={"switch:0": {"in_mode": in_mode}}
    )

    state = hass.states.get(_entity_id(hass, "select", "switch:0-initial_state"))
    assert ("match_input" in state.attributes["options"]) is has_match_input


@pytest.mark.parametrize(("ui", "method"), UI_COMPONENTS)
@pytest.mark.parametrize(
    ("domain", "key", "service", "data", "patch"),
    [
        (
            "switch",
            "night_mode",
            "turn_on",
            {},
            {"leds": {"night_mode": {"enable": True}}},
        ),
        (
            "switch",
            "night_mode",
            "turn_off",
            {},
            {"leds": {"night_mode": {"enable": False}}},
        ),
        (
            "number",
            "night_mode_brightness",
            "set_value",
            {"value": 40},
            {"leds": {"night_mode": {"brightness": 40}}},
        ),
        (
            "select",
            "led_mode",
            "select_option",
            {"option": "power"},
            {"leds": {"mode": "power"}},
        ),
        (
            "time",
            "night_mode_start_time",
            "set_value",
            {"time": "22:30"},
            {"leds": {"night_mode": {"active_between": ["22:30", "00:00"]}}},
        ),
        (
            "time",
            "night_mode_end_time",
            "set_value",
            {"time": "06:05"},
            {"leds": {"night_mode": {"active_between": ["00:00", "06:05"]}}},
        ),
    ],
)
async def test_led_write(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    ui: str,
    method: str,
    domain: str,
    key: str,
    service: str,
    data: dict[str, Any],
    patch: dict[str, Any],
) -> None:
    """Test LED settings of Plug S and Power Strip."""
    await _setup(hass, monkeypatch, mock_rpc_device, ui)

    await hass.services.async_call(
        domain,
        service,
        {"entity_id": _entity_id(hass, domain, f"{ui}-{ui}_{key}"), **data},
        blocking=True,
    )

    mock_rpc_device.call_rpc.assert_called_once_with(
        f"{method}.SetConfig", {"config": patch}
    )


@pytest.mark.parametrize(("ui", "method"), UI_COMPONENTS)
@pytest.mark.parametrize(
    ("led_mode", "state", "colors"),
    [
        ("power", "10.0", {"power": {"brightness": 50}}),
        (
            "switch",
            "100.0",
            {"switch:0": {"on": {"brightness": 50}, "off": {"brightness": 50}}},
        ),
    ],
)
async def test_led_brightness(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    ui: str,
    method: str,
    led_mode: str,
    state: str,
    colors: dict[str, Any],
) -> None:
    """Test LED brightness follows the LED indication mode."""
    data = await async_load_json_object_fixture(hass, "power_strip_gen4.json", DOMAIN)
    leds = deepcopy(data["config"]["powerstrip_ui"]["leds"]) | {"mode": led_mode}
    await _setup(hass, monkeypatch, mock_rpc_device, ui, {ui: {"leds": leds}})
    entity_id = _entity_id(hass, "number", f"{ui}-{ui}_leds_brightness")
    assert hass.states.get(entity_id).state == state

    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": 50}, blocking=True
    )

    mock_rpc_device.call_rpc.assert_called_once_with(
        f"{method}.SetConfig", {"config": {"leds": {"colors": colors}}}
    )


@pytest.mark.parametrize(("ui", "method"), UI_COMPONENTS)
@pytest.mark.parametrize(
    ("color_state", "rgb"), [("on", (0, 255, 0)), ("off", (255, 0, 0))]
)
async def test_led_color(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    ui: str,
    method: str,
    color_state: str,
    rgb: tuple[int, int, int],
) -> None:
    """Test the LED on and off color entities."""
    await _setup(hass, monkeypatch, mock_rpc_device, ui)
    entity_id = _entity_id(hass, "light", f"{ui}-{ui}_led_{color_state}_color")
    state = hass.states.get(entity_id)
    assert state.state == "on"
    assert state.attributes["rgb_color"] == rgb
    assert state.attributes["brightness"] == 255

    await hass.services.async_call(
        "light",
        "turn_on",
        {"entity_id": entity_id, "rgb_color": [0, 0, 255], "brightness": 51},
        blocking=True,
    )

    mock_rpc_device.call_rpc.assert_called_once_with(
        f"{method}.SetConfig",
        {
            "config": {
                "leds": {
                    "colors": {
                        "switch:0": {
                            color_state: {"rgb": [0, 0, 100], "brightness": 20}
                        }
                    }
                }
            }
        },
    )

    # The entity stores a preference only, so turning it on or off sends nothing
    mock_rpc_device.call_rpc.reset_mock()
    for service in ("turn_on", "turn_off"):
        await hass.services.async_call(
            "light", service, {"entity_id": entity_id}, blocking=True
        )
    mock_rpc_device.call_rpc.assert_not_called()


@pytest.mark.parametrize(("ui", "method"), UI_COMPONENTS)
async def test_button_mode(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    ui: str,
    method: str,
) -> None:
    """Test detaching the physical button."""
    await _setup(hass, monkeypatch, mock_rpc_device, ui)

    await hass.services.async_call(
        "select",
        "select_option",
        {
            "entity_id": _entity_id(hass, "select", "switch:0-button_mode"),
            "option": "detached",
        },
        blocking=True,
    )

    mock_rpc_device.call_rpc.assert_called_once_with(
        f"{method}.SetConfig",
        {"config": {"controls": {"switch:0": {"in_mode": "detached"}}}},
    )


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        ({}, None),
        ({"plugs_ui": {}}, None),
        ({"plugs_ui": {"controls": {"switch:0": {}}}}, "plugs_ui"),
        ({"powerstrip_ui": {"controls": {"switch:0": {}}}}, "powerstrip_ui"),
        ({"powerstrip_ui": {"controls": {"switch:1": {}}}}, None),
    ],
)
def test_get_rpc_switch_button_ui_key(
    config: dict[str, Any], expected: str | None
) -> None:
    """Test finding the UI component which owns a physical button."""
    assert get_rpc_switch_button_ui_key(config, "switch:0") == expected


async def test_state_is_updated_after_write(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test the new value is shown without waiting for the next update."""
    config = await _setup(hass, monkeypatch, mock_rpc_device)
    entity_id = _entity_id(hass, "switch", "switch:0-auto_on")
    mock_rpc_device.update_config.side_effect = lambda: config["switch:0"].update(
        auto_on=True
    )

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )

    assert hass.states.get(entity_id).state == "on"


@pytest.mark.parametrize("error", [DeviceConnectionError, RpcCallError(-1, "error")])
async def test_refresh_error_keeps_device_available(
    hass: HomeAssistant,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
) -> None:
    """Test a failed config refresh after a successful write is ignored."""
    await _setup(hass, monkeypatch, mock_rpc_device)
    entity_id = _entity_id(hass, "switch", "switch:0-auto_on")
    mock_rpc_device.update_config.side_effect = error

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )

    assert hass.states.get(entity_id).state == "off"


async def test_entities_survive_reload(
    hass: HomeAssistant,
    entity_registry: EntityRegistry,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that reloading the integration keeps all entities."""
    await _setup(hass, monkeypatch, mock_rpc_device)
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    before = {
        entity.unique_id
        for entity in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    }

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    entities = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    assert {entity.unique_id for entity in entities} == before
    for entity in entities:
        if not entity.disabled_by:
            state = hass.states.get(entity.entity_id)
            assert state and state.state != "unavailable", entity.entity_id


SWITCH_ONLY_ENTITIES = [
    ("button", "switch_reset_counters"),
    ("number", "switch_power_limit"),
    ("number", "switch_voltage_limit"),
    ("number", "switch_undervoltage_limit"),
    ("number", "switch_current_limit"),
    ("number", "switch_auto_on_delay"),
    ("number", "switch_auto_off_delay"),
    ("select", "initial_state"),
    ("switch", "autorecover_voltage_errors"),
    ("switch", "in_locked"),
    ("switch", "switch_in_locked"),
    ("switch", "auto_on"),
    ("switch", "auto_off"),
    ("switch", "reverse"),
    ("text", "output_name"),
]


async def test_cover_has_no_switch_settings(
    hass: HomeAssistant,
    entity_registry: EntityRegistry,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test a cover gets no switch entities and leftovers are removed."""
    data = deepcopy(
        await async_load_json_object_fixture(hass, "2pm_gen3_cover.json", DOMAIN)
    )
    # Fields which would otherwise let the entities pass their own conditions
    data["config"]["cover:0"].update(
        voltage_limit=280,
        undervoltage_limit=0,
        autorecover_voltage_errors=False,
        reverse=False,
    )
    for key in ("shelly", "status", "config"):
        monkeypatch.setattr(mock_rpc_device, key, data[key])
    entry = await init_integration(hass, gen=3, skip_setup=True)
    # Entities registered by version 0.1.0
    for domain, key in SWITCH_ONLY_ENTITIES:
        if key != "switch_in_locked":
            entity_registry.async_get_or_create(
                domain, DOMAIN, f"{MOCK_MAC}-cover:0-{key}", config_entry=entry
            )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    for domain, key in SWITCH_ONLY_ENTITIES:
        assert get_entity(hass, domain, f"cover:0-{key}") is None, key


@pytest.mark.parametrize(
    ("domain", "old", "new"),
    [
        ("switch", "switch:0-in_locked", "switch:0-switch_in_locked"),
        (
            "select",
            "plugs_ui-plugs_ui_leds_mode",
            "plugs_ui-plugs_ui_led_mode",
        ),
        (
            "select",
            "powerstrip_ui-powerstrip_ui_leds_mode",
            "powerstrip_ui-powerstrip_ui_led_mode",
        ),
    ],
)
async def test_migrate_to_core_entities(
    hass: HomeAssistant,
    entity_registry: EntityRegistry,
    mock_rpc_device: Mock,
    monkeypatch: pytest.MonkeyPatch,
    domain: str,
    old: str,
    new: str,
) -> None:
    """Test entities of older fork versions keep their entity id."""
    data = deepcopy(
        await async_load_json_object_fixture(hass, "power_strip_gen4.json", DOMAIN)
    )
    data["config"]["switch:0"]["in_locked"] = False
    if new.startswith("plugs_ui"):
        for part in ("config", "status"):
            data[part]["plugs_ui"] = data[part].pop("powerstrip_ui")
    for key in ("shelly", "status", "config"):
        monkeypatch.setattr(mock_rpc_device, key, data[key])
    entry = await init_integration(hass, gen=4, skip_setup=True)
    entity_id = entity_registry.async_get_or_create(
        domain,
        DOMAIN,
        f"{MOCK_MAC}-{old}",
        suggested_object_id="my_automations_use_this",
        config_entry=entry,
    ).entity_id

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert get_entity(hass, domain, old) is None
    assert get_entity(hass, domain, new) == entity_id
    assert hass.states.get(entity_id).state != "unavailable"

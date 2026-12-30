"""Time for Shelly."""

from dataclasses import dataclass
from datetime import time
from typing import Final, override

from aioshelly.const import RPC_GENERATIONS

from homeassistant.components.time import TimeEntity, TimeEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ShellyConfigEntry
from .entity import (
    RpcEntityDescription,
    ShellyRpcAttributeEntity,
    async_setup_entry_rpc,
    rpc_call,
)
from .utils import get_device_entry_gen

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class RpcTimeDescription(RpcEntityDescription, TimeEntityDescription):
    """Class to describe a RPC time entity."""

    active_between_index: int


class RpcLedNightModeTime(ShellyRpcAttributeEntity, TimeEntity):
    """Represent the LED night mode start/end time for PLUGS_UI/POWERSTRIP_UI."""

    entity_description: RpcTimeDescription

    @property
    @override
    def native_value(self) -> time | None:
        """Return the value reported by the time."""
        active_between = self.coordinator.device.config[self.key]["leds"][
            "night_mode"
        ].get("active_between", [])
        index = self.entity_description.active_between_index

        if len(active_between) <= index:
            return None

        hour, _, minute = active_between[index].partition(":")
        return time(int(hour), int(minute))

    @rpc_call
    @override
    async def async_set_value(self, value: time) -> None:
        """Change the time."""
        night_mode = self.coordinator.device.config[self.key]["leds"]["night_mode"]
        active_between = list(night_mode.get("active_between") or ["00:00", "00:00"])
        index = self.entity_description.active_between_index
        active_between[index] = f"{value.hour:02d}:{value.minute:02d}"

        method = (
            "PLUGS_UI.SetConfig"
            if self.key == "plugs_ui"
            else "POWERSTRIP_UI.SetConfig"
        )
        await self.call_rpc(
            method,
            {"config": {"leds": {"night_mode": {"active_between": active_between}}}},
        )
        await self.async_refresh_config()


RPC_TIMES: Final = {
    "plugs_ui_night_mode_start_time": RpcTimeDescription(
        key="plugs_ui",
        translation_key="night_mode_start_time",
        entity_category=EntityCategory.CONFIG,
        active_between_index=0,
        entity_class=RpcLedNightModeTime,
    ),
    "plugs_ui_night_mode_end_time": RpcTimeDescription(
        key="plugs_ui",
        translation_key="night_mode_end_time",
        entity_category=EntityCategory.CONFIG,
        active_between_index=1,
        entity_class=RpcLedNightModeTime,
    ),
    "powerstrip_ui_night_mode_start_time": RpcTimeDescription(
        key="powerstrip_ui",
        translation_key="night_mode_start_time",
        entity_category=EntityCategory.CONFIG,
        active_between_index=0,
        entity_class=RpcLedNightModeTime,
    ),
    "powerstrip_ui_night_mode_end_time": RpcTimeDescription(
        key="powerstrip_ui",
        translation_key="night_mode_end_time",
        entity_category=EntityCategory.CONFIG,
        active_between_index=1,
        entity_class=RpcLedNightModeTime,
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ShellyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up time entities."""
    if get_device_entry_gen(config_entry) in RPC_GENERATIONS:
        return _async_setup_rpc_entry(hass, config_entry, async_add_entities)

    return None


@callback
def _async_setup_rpc_entry(
    hass: HomeAssistant,
    config_entry: ShellyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up entities for RPC device."""
    async_setup_entry_rpc(
        hass, config_entry, async_add_entities, RPC_TIMES, RpcLedNightModeTime
    )

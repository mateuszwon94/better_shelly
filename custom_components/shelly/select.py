"""Select for Shelly."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, override

from aioshelly.const import RPC_GENERATIONS

from homeassistant.components.select import (
    DOMAIN as SELECT_DOMAIN,
    SelectEntity,
    SelectEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import ROLE_GENERIC
from .coordinator import ShellyConfigEntry, ShellyRpcCoordinator
from .entity import (
    RpcEntityDescription,
    ShellyRpcAttributeEntity,
    async_setup_entry_rpc,
    rpc_call,
)
from .utils import (
    async_remove_orphaned_entities,
    get_device_entry_gen,
    get_rpc_switch_button_ui_key,
    get_virtual_component_ids,
    is_view_for_platform,
)

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class RpcSelectDescription(RpcEntityDescription, SelectEntityDescription):
    """Class to describe a RPC select entity."""

    method: str


class RpcSelect(ShellyRpcAttributeEntity, SelectEntity):
    """Represent a RPC select entity."""

    entity_description: RpcSelectDescription
    _id: int

    def __init__(
        self,
        coordinator: ShellyRpcCoordinator,
        key: str,
        attribute: str,
        description: RpcSelectDescription,
    ) -> None:
        """Initialize select."""
        super().__init__(coordinator, key, attribute, description)

        if self.option_map:
            self._attr_options = list(self.option_map.values())

    @property
    @override
    def current_option(self) -> str | None:
        """Return the selected entity option to represent the entity state."""
        if isinstance(self.attribute_value, str) and self.option_map:
            return self.option_map[self.attribute_value]

        return None

    @rpc_call
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the value."""
        method = getattr(self.coordinator.device, self.entity_description.method)

        if TYPE_CHECKING:
            assert method is not None

        if self.reversed_option_map:
            await method(self._id, self.reversed_option_map[option])
        else:
            await method(self._id, option)


class RpcCuryModeSelect(RpcSelect):
    """Represent a RPC select entity for Cury modes."""

    @property
    @override
    def current_option(self) -> str | None:
        """Return the selected entity option to represent the entity state."""
        if self.attribute_value is None:
            return "none"

        if TYPE_CHECKING:
            assert isinstance(self.attribute_value, str)

        return self.attribute_value


class RpcSwitchConfigSelect(RpcSelect):
    """Represent a RPC select entity backed by the Switch component config."""

    @property
    @override
    def current_option(self) -> str | None:
        """Return the selected entity option to represent the entity state."""
        return self.coordinator.device.config[self.key].get(
            self.entity_description.sub_key
        )

    @rpc_call
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the value."""
        await self.call_rpc(
            "Switch.SetConfig",
            {"id": self._id, "config": {self.entity_description.sub_key: option}},
        )
        await self.async_refresh_config()


class RpcInitialStateSelect(RpcSwitchConfigSelect):
    """Represent a RPC select entity for a switch's power-on state.

    The "match_input" option only has an effect on switches whose associated
    input has a persisted state (in_mode: follow/flip), so it's hidden for
    switches without such an input, mirroring the device's own web UI.
    """

    @property
    @override
    def options(self) -> list[str]:
        """Return a set of selectable options."""
        options = self.entity_description.options
        if TYPE_CHECKING:
            assert options is not None

        in_mode = self.coordinator.device.config[self.key].get("in_mode")
        if in_mode not in ("follow", "flip"):
            return [option for option in options if option != "match_input"]

        return options


class RpcButtonModeSelect(RpcSelect):
    """Represent a RPC select entity for a switch's physical button mode."""

    @property
    @override
    def current_option(self) -> str | None:
        """Return the selected entity option to represent the entity state."""
        config = self.coordinator.device.config
        if (ui_key := get_rpc_switch_button_ui_key(config, self.key)) is None:
            return None

        return config[ui_key]["controls"][self.key].get("in_mode")

    @rpc_call
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the value."""
        config = self.coordinator.device.config
        if (ui_key := get_rpc_switch_button_ui_key(config, self.key)) is None:
            return

        method = (
            "PLUGS_UI.SetConfig" if ui_key == "plugs_ui" else "POWERSTRIP_UI.SetConfig"
        )
        await self.call_rpc(
            method, {"config": {"controls": {self.key: {"in_mode": option}}}}
        )
        await self.async_refresh_config()


class RpcLedModeSelect(RpcSelect):
    """Represent a RPC select entity for the LED indication mode."""

    @property
    @override
    def current_option(self) -> str | None:
        """Return the selected entity option to represent the entity state."""
        return self.coordinator.device.config[self.key]["leds"].get("mode")

    @rpc_call
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the value."""
        method = (
            "PLUGS_UI.SetConfig"
            if self.key == "plugs_ui"
            else "POWERSTRIP_UI.SetConfig"
        )
        await self.call_rpc(method, {"config": {"leds": {"mode": option}}})
        await self.async_refresh_config()


RPC_SELECT_ENTITIES: Final = {
    "initial_state": RpcSelectDescription(
        key="switch",
        switch_only=True,
        sub_key="initial_state",
        translation_key="initial_state",
        options=["off", "on", "restore_last", "match_input"],
        entity_category=EntityCategory.CONFIG,
        supported=lambda status: True,
        method="switch_set_config",
        entity_class=RpcInitialStateSelect,
    ),
    "button_mode": RpcSelectDescription(
        key="switch",
        translation_key="button_mode",
        options=["momentary", "detached"],
        entity_category=EntityCategory.CONFIG,
        removal_condition=lambda config, _status, key: (
            get_rpc_switch_button_ui_key(config, key) is None
        ),
        method="switch_set_config",
        entity_class=RpcButtonModeSelect,
    ),
    "plugs_ui_leds_mode": RpcSelectDescription(
        key="plugs_ui",
        translation_key="leds_mode",
        options=["power", "switch", "off"],
        entity_category=EntityCategory.CONFIG,
        method="switch_set_config",
        entity_class=RpcLedModeSelect,
    ),
    "powerstrip_ui_leds_mode": RpcSelectDescription(
        key="powerstrip_ui",
        translation_key="leds_mode",
        options=["power", "switch", "off"],
        entity_category=EntityCategory.CONFIG,
        method="switch_set_config",
        entity_class=RpcLedModeSelect,
    ),
    "cury_mode": RpcSelectDescription(
        key="cury",
        sub_key="mode",
        translation_key="cury_mode",
        options=[
            "hall",
            "bedroom",
            "living_room",
            "lavatory_room",
            "none",
            "reception",
            "workplace",
        ],
        method="cury_set_mode",
        entity_class=RpcCuryModeSelect,
    ),
    "enum_generic": RpcSelectDescription(
        key="enum",
        sub_key="value",
        removal_condition=lambda config, _status, key: (
            not is_view_for_platform(config, key, SELECT_DOMAIN)
        ),
        method="enum_set",
        role=ROLE_GENERIC,
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ShellyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up select entities."""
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
    coordinator = config_entry.runtime_data.rpc
    assert coordinator

    async_setup_entry_rpc(
        hass, config_entry, async_add_entities, RPC_SELECT_ENTITIES, RpcSelect
    )

    # the user can remove virtual components from the device configuration, so
    # we need to remove orphaned entities
    virtual_text_ids = get_virtual_component_ids(
        coordinator.device.config, SELECT_DOMAIN
    )
    async_remove_orphaned_entities(
        hass,
        config_entry.entry_id,
        coordinator.mac,
        SELECT_DOMAIN,
        virtual_text_ids,
        "enum",
    )

"""Text for Shelly."""

from dataclasses import dataclass
from typing import Final, override

from aioshelly.const import RPC_GENERATIONS

from homeassistant.components.text import (
    DOMAIN as TEXT_DOMAIN,
    TextEntity,
    TextEntityDescription,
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
    get_rpc_channel_name,
    get_virtual_component_ids,
    is_view_for_platform,
)

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class RpcTextDescription(RpcEntityDescription, TextEntityDescription):
    """Class to describe a RPC text entity."""


class RpcText(ShellyRpcAttributeEntity, TextEntity):
    """Represent a RPC text entity."""

    entity_description: RpcTextDescription
    attribute_value: str | None
    _id: int

    def __init__(
        self,
        coordinator: ShellyRpcCoordinator,
        key: str,
        attribute: str,
        description: RpcTextDescription,
    ) -> None:
        """Initialize sensor."""
        super().__init__(coordinator, key, attribute, description)
        self._attr_name = get_rpc_channel_name(coordinator.device, key)

    @property
    @override
    def native_value(self) -> str | None:
        """Return value of sensor."""
        return self.attribute_value

    @rpc_call
    @override
    async def async_set_value(self, value: str) -> None:
        """Change the value."""
        await self.coordinator.device.text_set(self._id, value)


class RpcDeviceNameText(RpcText):
    """Represent the device name as configured on the device itself (Sys.device.name).

    This is the name shown throughout Shelly's own web UI/app - distinct from
    the friendly name assigned in Home Assistant.
    """

    def __init__(
        self,
        coordinator: ShellyRpcCoordinator,
        key: str,
        attribute: str,
        description: RpcTextDescription,
    ) -> None:
        """Initialize text."""
        super().__init__(coordinator, key, attribute, description)
        # RpcText.__init__ hardcodes _attr_name to the channel name, which
        # doesn't apply to this device-level entity. Setting _attr_name = None
        # would NOT undo this: HA's Entity._name_internal() treats an explicit
        # None as "this is the device's main entity" and shows the bare device
        # name. We must delete the attribute entirely so translation_key based
        # resolution takes over.
        if hasattr(self, "_attr_name"):
            del self._attr_name

    @property
    @override
    def native_value(self) -> str | None:
        """Return value of sensor."""
        # The device reports an unset name as `null`. Returning None here
        # would make HA report the entity state as "unknown", which reads as
        # if the device were literally named "unknown" - show an empty
        # string instead so the UI displays a blank field.
        return self.coordinator.device.config[self.key]["device"].get("name") or ""

    @rpc_call
    @override
    async def async_set_value(self, value: str) -> None:
        """Change the value."""
        await self.coordinator.device.call_rpc(
            "Sys.SetConfig", {"config": {"device": {"name": value}}}
        )
        await self.async_refresh_config()


class RpcSwitchNameText(RpcText):
    """Represent a switch/output's own name (Switch.config.name).

    This is the name of the physical output/channel itself, as configured on
    the device (and shown throughout Shelly's own web UI/app) - distinct from
    both the Home Assistant friendly name and the whole-device name exposed
    by RpcDeviceNameText (Sys.device.name).
    """

    def __init__(
        self,
        coordinator: ShellyRpcCoordinator,
        key: str,
        attribute: str,
        description: RpcTextDescription,
    ) -> None:
        """Initialize text."""
        super().__init__(coordinator, key, attribute, description)
        # RpcText.__init__ hardcodes _attr_name via get_rpc_channel_name(),
        # which returns None here for switches with more than one channel and
        # no custom name set yet. An explicit None is not the same as leaving
        # the attribute unset (see RpcDeviceNameText for why) - delete it
        # so translation_key based naming takes over instead.
        if hasattr(self, "_attr_name"):
            del self._attr_name

    @property
    @override
    def native_value(self) -> str | None:
        """Return value of sensor."""
        # An unset output name is reported as `null` - show an empty string
        # instead of None so the UI displays a blank field rather than the
        # literal word "unknown" (mirrors RpcDeviceNameText).
        return (
            self.coordinator.device.config[self.key].get(
                self.entity_description.sub_key
            )
            or ""
        )

    @rpc_call
    @override
    async def async_set_value(self, value: str) -> None:
        """Change the value."""
        await self.coordinator.device.switch_setconfig(self._id, {"name": value})
        await self.async_refresh_config()


RPC_TEXT_ENTITIES: Final = (
    RpcTextDescription(
        key="text_generic",
        components=("text",),
        sub_key="value",
        removal_condition=lambda config, _status, key: (
            not is_view_for_platform(config, key, TEXT_DOMAIN)
        ),
        role=ROLE_GENERIC,
    ),
    RpcTextDescription(
        key="device_name",
        components=("sys",),
        translation_key="device_name",
        entity_category=EntityCategory.CONFIG,
        entity_class=RpcDeviceNameText,
    ),
    RpcTextDescription(
        key="output_name",
        components=("switch",),
        sub_key="name",
        translation_key="output_name",
        entity_category=EntityCategory.CONFIG,
        supported=lambda _status: True,
        entity_class=RpcSwitchNameText,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ShellyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up text entities."""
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
        hass, config_entry, async_add_entities, RPC_TEXT_ENTITIES, RpcText
    )

    # the user can remove virtual components from the device configuration, so
    # we need to remove orphaned entities
    virtual_text_ids = get_virtual_component_ids(coordinator.device.config, TEXT_DOMAIN)
    async_remove_orphaned_entities(
        hass,
        config_entry.entry_id,
        coordinator.mac,
        TEXT_DOMAIN,
        virtual_text_ids,
        "text",
    )

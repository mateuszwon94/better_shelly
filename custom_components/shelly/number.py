"""Number for Shelly."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, cast, override

from aioshelly.block_device import Block
from aioshelly.const import RPC_GENERATIONS
from aioshelly.exceptions import DeviceConnectionError, InvalidAuthError
from aioshelly.rpc_device import RpcDevice
from aioshelly.rpc_device.models import ShellyWallDisplayUiBrightness

from homeassistant.components.number import (
    DOMAIN as NUMBER_DOMAIN,
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberExtraStoredData,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfRatio,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.entity_registry import RegistryEntry

from .const import (
    CONF_SLEEP_PERIOD,
    DOMAIN,
    LOGGER,
    MODEL_FRANKEVER_WATER_VALVE,
    MODEL_LINKEDGO_ST802_THERMOSTAT,
    MODEL_LINKEDGO_ST1820_THERMOSTAT,
    ROLE_GENERIC,
    TRV_CHANNEL,
    VIRTUAL_NUMBER_MODE_MAP,
)
from .coordinator import ShellyBlockCoordinator, ShellyConfigEntry, ShellyRpcCoordinator
from .entity import (
    BlockEntityDescription,
    RpcEntityDescription,
    ShellyRpcAttributeEntity,
    ShellyRpcEntity,
    ShellySleepingBlockAttributeEntity,
    async_setup_entry_block,
    async_setup_entry_rpc,
    get_entity_blu_trv_device_info,
    rpc_call,
)
from .utils import (
    async_remove_orphaned_entities,
    get_device_entry_gen,
    get_virtual_component_ids,
    get_virtual_component_unit,
    get_virtual_component_view,
    is_rpc_ledstrip_control_available,
    is_rpc_wall_display_brightness_supported,
    is_view_for_platform,
)

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class BlockNumberDescription(BlockEntityDescription, NumberEntityDescription):
    """Class to describe a BLOCK sensor."""


@dataclass(frozen=True, kw_only=True)
class RpcNumberDescription(RpcEntityDescription, NumberEntityDescription):
    """Class to describe a RPC number entity."""

    max_fn: Callable[[dict], float] | None = None
    min_fn: Callable[[dict], float] | None = None
    step_fn: Callable[[dict], float] | None = None
    mode_fn: Callable[[dict], NumberMode] | None = None
    method: Callable[[RpcDevice, int, float], Awaitable[None]]


class RpcNumber(ShellyRpcAttributeEntity, NumberEntity):
    """Represent a RPC number entity."""

    entity_description: RpcNumberDescription
    attribute_value: float | None
    _id: int

    def __init__(
        self,
        coordinator: ShellyRpcCoordinator,
        key: str,
        attribute: str,
        description: RpcNumberDescription,
    ) -> None:
        """Initialize sensor."""
        super().__init__(coordinator, key, attribute, description)

        if description.max_fn is not None:
            self._attr_native_max_value = description.max_fn(
                coordinator.device.config[key]
            )
        if description.min_fn is not None:
            self._attr_native_min_value = description.min_fn(
                coordinator.device.config[key]
            )
        if description.step_fn is not None:
            self._attr_native_step = description.step_fn(coordinator.device.config[key])
        if description.mode_fn is not None:
            self._attr_mode = description.mode_fn(coordinator.device.config[key])

    @property
    @override
    def native_value(self) -> float | None:
        """Return value of number."""
        return self.attribute_value

    @rpc_call
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the value."""
        await self.entity_description.method(self.coordinator.device, self._id, value)


class RpcLedStripNumber(RpcNumber):
    """Represent a RPC LED strip effect option entity."""

    @property
    @override
    def available(self) -> bool:
        """Return if entity is available."""
        if TYPE_CHECKING:
            assert self.entity_description.sub_key is not None

        return super().available and is_rpc_ledstrip_control_available(
            self.coordinator.config_entry.runtime_data.rpc_ledstrip_effects,
            self.status,
            self.entity_description.sub_key,
        )


@dataclass(frozen=True, kw_only=True)
class RpcWallDisplayBrightnessNumberDescription(NumberEntityDescription):
    """Class to describe a RPC Wall Display brightness number."""

    entity_class: type[RpcWallDisplayBrightnessNumber]


class RpcWallDisplayBrightnessNumber(ShellyRpcEntity, NumberEntity):
    """Represent a RPC Wall Display brightness config number."""

    entity_description: RpcWallDisplayBrightnessNumberDescription

    def __init__(
        self,
        coordinator: ShellyRpcCoordinator,
        description: RpcWallDisplayBrightnessNumberDescription,
    ) -> None:
        """Initialize Wall Display brightness number."""
        super().__init__(coordinator, "ui")
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.mac}-ui-{description.key}"

    @property
    def brightness_config(self) -> dict[str, Any]:
        """Display brightness config."""
        return cast(dict[str, Any], self.coordinator.device.config["ui"]["brightness"])

    @property
    @override
    def native_value(self) -> float:
        """Return the brightness config value."""
        return cast(float, self.brightness_config[self.entity_description.key])

    @rpc_call
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the brightness config value."""
        brightness = cast(
            ShellyWallDisplayUiBrightness, {self.entity_description.key: round(value)}
        )
        await self.coordinator.device.wall_display_ui_setconfig(
            {"brightness": brightness}
        )


class RpcWallDisplayLevelNumber(RpcWallDisplayBrightnessNumber):
    """Represent a RPC Wall Display brightness level number."""

    @property
    @override
    def available(self) -> bool:
        """Return if entity is available."""
        # The device ignores the level while auto brightness is on
        return super().available and not self.brightness_config["auto"]


class RpcBluTrvNumber(RpcNumber):
    """Represent a RPC BluTrv number."""

    def __init__(
        self,
        coordinator: ShellyRpcCoordinator,
        key: str,
        attribute: str,
        description: RpcNumberDescription,
    ) -> None:
        """Initialize."""

        super().__init__(coordinator, key, attribute, description)
        self._attr_device_info = get_entity_blu_trv_device_info(coordinator, key)


class RpcBluTrvExtTempNumber(RpcBluTrvNumber):
    """Represent a RPC BluTrv External Temperature number."""

    _reported_value: float | None = None

    @property
    @override
    def native_value(self) -> float | None:
        """Return value of number."""
        return self._reported_value

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the value."""
        await super().async_set_native_value(value)

        self._reported_value = value
        self.async_write_ha_state()


BLOCK_NUMBERS: dict[tuple[str, str], BlockNumberDescription] = {
    ("device", "valvePos"): BlockNumberDescription(
        key="device|valvepos",
        translation_key="valve_position",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        available=lambda block: cast(int, block.valveError) != 1,
        entity_category=EntityCategory.CONFIG,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
    ),
}


class RpcSwitchConfigNumber(RpcNumber):
    """Represent a RPC number entity backed by the device config."""

    @property
    @override
    def native_value(self) -> float | None:
        """Return value of number."""
        return self.coordinator.device.config[self.key].get(
            self.entity_description.sub_key
        )

    @rpc_call
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Change the value."""
        await self.entity_description.method(self.coordinator.device, self._id, value)
        await self.async_refresh_config()


class RpcLedNightModeBrightnessNumber(RpcSwitchConfigNumber):
    """Represent the LED night mode brightness for PLUGS_UI/POWERSTRIP_UI."""

    @property
    @override
    def native_value(self) -> float | None:
        """Return value of number."""
        return self.coordinator.device.config[self.key]["leds"]["night_mode"].get(
            "brightness"
        )


class RpcLedBrightnessNumber(RpcSwitchConfigNumber):
    """Represent the overall (non-night-mode) LED brightness for PLUGS_UI/POWERSTRIP_UI.

    The relevant config path depends on the current LED indication mode: in
    "power" mode it's a single shared "colors.power.brightness"; in "switch"
    mode it's the on/off color brightness (shared across all outputs, see
    RpcLedColorLight), which is kept in sync between "on" and "off" since the
    real Shelly web UI only exposes a single brightness slider.
    """

    @property
    @override
    def native_value(self) -> float | None:
        """Return value of number."""
        leds = self.coordinator.device.config[self.key]["leds"]
        if leds.get("mode") == "power":
            return leds["colors"]["power"].get("brightness")
        return leds["colors"]["switch:0"]["on"].get("brightness")


def _led_colors(ui_config: dict[str, Any], brightness: float) -> dict[str, Any]:
    """Return the colors config which changes the LED brightness."""
    if ui_config["leds"].get("mode") == "power":
        return {"power": {"brightness": brightness}}
    return {
        "switch:0": {
            "on": {"brightness": brightness},
            "off": {"brightness": brightness},
        }
    }


RPC_NUMBERS: Final = (
    RpcNumberDescription(
        key="external_temperature",
        components=("blutrv",),
        sub_key="current_C",
        translation_key="external_temperature",
        native_min_value=-50,
        native_max_value=50,
        native_step=0.1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        method=lambda device, id_, value: device.blu_trv_set_external_temperature(
            id_, value
        ),
        entity_class=RpcBluTrvExtTempNumber,
    ),
    RpcNumberDescription(
        key="number_generic",
        components=("number",),
        sub_key="value",
        removal_condition=lambda config, _, key: (
            not is_view_for_platform(config, key, NUMBER_DOMAIN)
        ),
        max_fn=lambda config: config["max"],
        min_fn=lambda config: config["min"],
        mode_fn=lambda config: VIRTUAL_NUMBER_MODE_MAP.get(
            get_virtual_component_view(config), NumberMode.BOX
        ),
        step_fn=lambda config: config["meta"]["ui"].get("step"),
        unit=get_virtual_component_unit,
        method=lambda device, id_, value: device.number_set(id_, value),
        role=ROLE_GENERIC,
    ),
    RpcNumberDescription(
        key="number_current_limit",
        components=("number",),
        sub_key="value",
        translation_key="current_limit",
        device_class=NumberDeviceClass.CURRENT,
        max_fn=lambda config: config["max"],
        min_fn=lambda config: config["min"],
        mode_fn=lambda _: NumberMode.SLIDER,
        step_fn=lambda config: config["meta"]["ui"].get("step"),
        unit=get_virtual_component_unit,
        method=lambda device, id_, value: device.number_set(id_, value),
        role="current_limit",
    ),
    RpcNumberDescription(
        key="number_position",
        components=("number",),
        sub_key="value",
        translation_key="valve_position",
        entity_registry_enabled_default=False,
        max_fn=lambda config: config["max"],
        min_fn=lambda config: config["min"],
        mode_fn=lambda _: NumberMode.SLIDER,
        step_fn=lambda config: config["meta"]["ui"].get("step"),
        unit=get_virtual_component_unit,
        method=lambda device, id_, value: device.number_set(id_, value),
        role="position",
        models={MODEL_FRANKEVER_WATER_VALVE},
    ),
    RpcNumberDescription(
        key="number_target_humidity",
        components=("number",),
        sub_key="value",
        translation_key="target_humidity",
        device_class=NumberDeviceClass.HUMIDITY,
        entity_registry_enabled_default=False,
        max_fn=lambda config: config["max"],
        min_fn=lambda config: config["min"],
        mode_fn=lambda _: NumberMode.SLIDER,
        step_fn=lambda config: config["meta"]["ui"].get("step"),
        unit=get_virtual_component_unit,
        method=lambda device, id_, value: device.number_set(id_, value),
        role="target_humidity",
        models={MODEL_LINKEDGO_ST802_THERMOSTAT, MODEL_LINKEDGO_ST1820_THERMOSTAT},
    ),
    RpcNumberDescription(
        key="number_target_temperature",
        components=("number",),
        sub_key="value",
        translation_key="target_temperature",
        device_class=NumberDeviceClass.TEMPERATURE,
        entity_registry_enabled_default=False,
        max_fn=lambda config: config["max"],
        min_fn=lambda config: config["min"],
        mode_fn=lambda _: NumberMode.SLIDER,
        step_fn=lambda config: config["meta"]["ui"].get("step"),
        unit=get_virtual_component_unit,
        method=lambda device, id_, value: device.number_set(id_, value),
        role="target_temperature",
        models={MODEL_LINKEDGO_ST802_THERMOSTAT, MODEL_LINKEDGO_ST1820_THERMOSTAT},
    ),
    RpcNumberDescription(
        key="valve_position",
        components=("blutrv",),
        sub_key="pos",
        translation_key="valve_position",
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        method=lambda device, id_, value: device.blu_trv_set_valve_position(id_, value),
        removal_condition=lambda config, _, key: (
            config[key].get("enable", True) is True
        ),
        entity_class=RpcBluTrvNumber,
    ),
    RpcNumberDescription(
        key="left_slot_intensity",
        components=("cury",),
        sub_key="slots",
        translation_key="left_slot_intensity",
        value=lambda status, _: status["left"]["intensity"],
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        method=lambda device, id_, value: device.cury_set(
            id_, slot="left", intensity=round(value)
        ),
        available=lambda status: (
            (left := status["left"]) is not None
            and left.get("vial", {}).get("level", -1) != -1
        ),
    ),
    RpcNumberDescription(
        key="right_slot_intensity",
        components=("cury",),
        sub_key="slots",
        translation_key="right_slot_intensity",
        value=lambda status, _: status["right"]["intensity"],
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        method=lambda device, id_, value: device.cury_set(
            id_, slot="right", intensity=round(value)
        ),
        available=lambda status: (
            (right := status["right"]) is not None
            and right.get("vial", {}).get("level", -1) != -1
        ),
    ),
    RpcNumberDescription(
        key="ledstrip_speed",
        components=("ledstrip",),
        sub_key="speed",
        translation_key="effect_speed",
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        method=lambda device, id_, value: device.ledstrip_set(
            id_, {"speed": round(value)}
        ),
        supported=lambda _: True,
        entity_class=RpcLedStripNumber,
    ),
    RpcNumberDescription(
        key="ledstrip_intensity",
        components=("ledstrip",),
        sub_key="intensity",
        translation_key="effect_intensity",
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        method=lambda device, id_, value: device.ledstrip_set(
            id_, {"intensity": round(value)}
        ),
        supported=lambda _: True,
        entity_class=RpcLedStripNumber,
    ),
    RpcNumberDescription(
        key="switch_power_limit",
        components=("switch",),
        sub_key="power_limit",
        translation_key="power_limit",
        device_class=NumberDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        native_min_value=0,
        native_max_value=3500,
        native_step=1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        supported=lambda status: True,
        removal_condition=lambda config, _status, key: "power_limit" not in config[key],
        method=lambda device, id_, value: device.switch_setconfig(
            id_, {"power_limit": value}
        ),
        entity_class=RpcSwitchConfigNumber,
    ),
    RpcNumberDescription(
        key="switch_voltage_limit",
        components=("switch",),
        sub_key="voltage_limit",
        translation_key="voltage_limit",
        device_class=NumberDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        native_min_value=0,
        native_max_value=280,
        native_step=1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        supported=lambda status: True,
        removal_condition=lambda config, _status, key: (
            "voltage_limit" not in config[key]
        ),
        method=lambda device, id_, value: device.switch_setconfig(
            id_, {"voltage_limit": value}
        ),
        entity_class=RpcSwitchConfigNumber,
    ),
    RpcNumberDescription(
        key="switch_undervoltage_limit",
        components=("switch",),
        sub_key="undervoltage_limit",
        translation_key="undervoltage_limit",
        device_class=NumberDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        native_min_value=0,
        native_max_value=280,
        native_step=1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        supported=lambda status: True,
        removal_condition=lambda config, _status, key: (
            "undervoltage_limit" not in config[key]
        ),
        method=lambda device, id_, value: device.switch_setconfig(
            id_, {"undervoltage_limit": value}
        ),
        entity_class=RpcSwitchConfigNumber,
    ),
    RpcNumberDescription(
        key="switch_current_limit",
        components=("switch",),
        sub_key="current_limit",
        translation_key="current_limit",
        device_class=NumberDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        native_min_value=0,
        native_max_value=16,
        native_step=0.1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        supported=lambda status: True,
        removal_condition=lambda config, _status, key: (
            "current_limit" not in config[key]
        ),
        method=lambda device, id_, value: device.switch_setconfig(
            id_, {"current_limit": value}
        ),
        entity_class=RpcSwitchConfigNumber,
    ),
    RpcNumberDescription(
        key="switch_auto_on_delay",
        components=("switch",),
        sub_key="auto_on_delay",
        translation_key="auto_on_delay",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        native_min_value=0,
        native_max_value=604800,
        native_step=1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        supported=lambda status: True,
        method=lambda device, id_, value: device.switch_setconfig(
            id_, {"auto_on_delay": value}
        ),
        entity_class=RpcSwitchConfigNumber,
    ),
    RpcNumberDescription(
        key="switch_auto_off_delay",
        components=("switch",),
        sub_key="auto_off_delay",
        translation_key="auto_off_delay",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        native_min_value=0,
        native_max_value=604800,
        native_step=1,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        supported=lambda status: True,
        method=lambda device, id_, value: device.switch_setconfig(
            id_, {"auto_off_delay": value}
        ),
        entity_class=RpcSwitchConfigNumber,
    ),
    RpcNumberDescription(
        key="plugs_ui_night_mode_brightness",
        components=("plugs_ui",),
        translation_key="night_mode_brightness",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        entity_category=EntityCategory.CONFIG,
        method=lambda device, _id, value: device.plugs_ui_setconfig(
            {"leds": {"night_mode": {"brightness": value}}}
        ),
        entity_class=RpcLedNightModeBrightnessNumber,
    ),
    RpcNumberDescription(
        key="plugs_ui_leds_brightness",
        components=("plugs_ui",),
        translation_key="led_brightness",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        entity_category=EntityCategory.CONFIG,
        method=lambda device, _id, value: device.plugs_ui_setconfig(
            {"leds": {"colors": _led_colors(device.config["plugs_ui"], value)}}
        ),
        entity_class=RpcLedBrightnessNumber,
    ),
    RpcNumberDescription(
        key="powerstrip_ui_night_mode_brightness",
        components=("powerstrip_ui",),
        translation_key="night_mode_brightness",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        entity_category=EntityCategory.CONFIG,
        method=lambda device, _id, value: device.powerstrip_ui_setconfig(
            {"leds": {"night_mode": {"brightness": value}}}
        ),
        entity_class=RpcLedNightModeBrightnessNumber,
    ),
    RpcNumberDescription(
        key="powerstrip_ui_leds_brightness",
        components=("powerstrip_ui",),
        translation_key="led_brightness",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        entity_category=EntityCategory.CONFIG,
        method=lambda device, _id, value: device.powerstrip_ui_setconfig(
            {"leds": {"colors": _led_colors(device.config["powerstrip_ui"], value)}}
        ),
        entity_class=RpcLedBrightnessNumber,
    ),
)


WALL_DISPLAY_BRIGHTNESS_NUMBERS: Final = (
    RpcWallDisplayBrightnessNumberDescription(
        key="level",
        translation_key="display_brightness",
        entity_category=EntityCategory.CONFIG,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        mode=NumberMode.SLIDER,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        entity_class=RpcWallDisplayLevelNumber,
    ),
    RpcWallDisplayBrightnessNumberDescription(
        key="min_level",
        translation_key="min_auto_display_brightness",
        entity_category=EntityCategory.CONFIG,
        native_min_value=1,
        native_max_value=50,
        native_step=1,
        mode=NumberMode.SLIDER,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        entity_class=RpcWallDisplayBrightnessNumber,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ShellyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up number entities."""
    if get_device_entry_gen(config_entry) in RPC_GENERATIONS:
        return _async_setup_rpc_entry(hass, config_entry, async_add_entities)

    return _async_setup_block_entry(hass, config_entry, async_add_entities)


@callback
def _async_setup_block_entry(
    hass: HomeAssistant,
    config_entry: ShellyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up entities for BLOCK device."""
    if config_entry.data[CONF_SLEEP_PERIOD]:
        async_setup_entry_block(
            hass,
            config_entry,
            async_add_entities,
            BLOCK_NUMBERS,
            BlockSleepingNumber,
        )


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
        hass, config_entry, async_add_entities, RPC_NUMBERS, RpcNumber
    )

    # The Wall Display does not report the ui component in the status
    if is_rpc_wall_display_brightness_supported(coordinator):
        brightness = coordinator.device.config["ui"]["brightness"]
        async_add_entities(
            description.entity_class(coordinator, description)
            for description in WALL_DISPLAY_BRIGHTNESS_NUMBERS
            if description.key in brightness
        )

    # the user can remove virtual components from the device configuration, so
    # we need to remove orphaned entities
    virtual_number_ids = get_virtual_component_ids(
        coordinator.device.config, NUMBER_DOMAIN
    )
    async_remove_orphaned_entities(
        hass,
        config_entry.entry_id,
        coordinator.mac,
        NUMBER_DOMAIN,
        virtual_number_ids,
        "number",
    )


class BlockSleepingNumber(ShellySleepingBlockAttributeEntity, RestoreNumber):
    """Represent a block sleeping number."""

    entity_description: BlockNumberDescription

    def __init__(
        self,
        coordinator: ShellyBlockCoordinator,
        block: Block | None,
        attribute: str,
        description: BlockNumberDescription,
        entry: RegistryEntry | None = None,
    ) -> None:
        """Initialize the sleeping sensor."""
        self.restored_data: NumberExtraStoredData | None = None
        super().__init__(coordinator, block, attribute, description, entry)

    @override
    async def async_added_to_hass(self) -> None:
        """Handle entity which will be added."""
        await super().async_added_to_hass()
        self.restored_data = await self.async_get_last_number_data()

    @property
    @override
    def native_value(self) -> float | None:
        """Return value of number."""
        if self.block is not None:
            return cast(float, self.attribute_value)

        if self.restored_data is None:
            return None

        return cast(float, self.restored_data.native_value)

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Set value."""
        LOGGER.debug(
            "Setting thermostat position for entity %s to %s", self.name, value
        )
        try:
            await self.coordinator.device.set_thermostat_state(TRV_CHANNEL, pos=value)
        except DeviceConnectionError as err:
            self.coordinator.last_update_success = False
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_communication_action_error",
                translation_placeholders={
                    "entity": self.entity_id,
                    "device": self.coordinator.name,
                },
            ) from err
        except InvalidAuthError:
            await self.coordinator.async_shutdown_device_and_start_reauth()
        self.async_write_ha_state()

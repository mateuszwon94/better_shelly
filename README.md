# Shelly (dev fork) for Home Assistant

[![Release](https://img.shields.io/github/v/release/mateuszwon94/better_shelly?label=release)](https://github.com/mateuszwon94/better_shelly/releases/latest)
[![License](https://img.shields.io/github/license/mateuszwon94/better_shelly?label=license)](LICENSE)

More settings of [Shelly](https://www.shelly.com) Gen2 and newer devices, right in your Home Assistant. This is a fork of the built-in [Shelly integration](https://www.home-assistant.io/integrations/shelly/) that adds entities for options so far available mostly in the Shelly web panel and app.

**What you get:**

- ⚡ power, current and voltage limits, including the undervoltage threshold
- 🔌 power-on state, auto on and off timers, physical button lock
- 💡 LED mode, colors and brightness, including the night mode schedule
- 🏷️ editable device and output names
- 🌿 eco mode, Shelly Cloud switch and energy counter reset
- 🏠 everything the original integration of Home Assistant 2026.12.4 can do

> [!NOTE]
> This is an unofficial development version of the integration, not affiliated with Shelly or the Home Assistant project. It replaces the built-in Shelly integration and **is not updated together with Home Assistant**.

## Installation

You need Home Assistant 2026.12.0 or newer. The new entities were built with the Shelly Plug S Gen3 and Power Strip 4 Gen4 in mind.

### Marketplace (recommended, Home Assistant 2026.11 or newer)

[![Open this repository in the Marketplace in your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=mateuszwon94&repository=better_shelly&category=integration)

1. Click the button above to open the integration page in your Home Assistant.
2. Install the integration.
3. Restart Home Assistant.

<details>
<summary>Button not working, or running an older Home Assistant? Add the repository manually</summary>

**Home Assistant 2026.11 or newer**

1. Go to **Settings** > **Marketplace**.
2. In the top-right corner, choose **Add from link**.
3. Paste `https://github.com/mateuszwon94/better_shelly` and confirm.
4. Find **Shelly (dev fork)** on the list and install it.

**Older versions (HACS)**

1. Open HACS and choose **Custom repositories** from the menu (⋮).
2. Paste `https://github.com/mateuszwon94/better_shelly` and select the **Integration** category.
3. Find **Shelly (dev fork)**, click **Download** and restart Home Assistant.

</details>

### Manually

1. Download the **Source code** of the [latest release](https://github.com/mateuszwon94/better_shelly/releases/latest) and unpack it.
2. Copy the whole `custom_components/shelly` directory to `/config/custom_components/shelly`.
3. Restart Home Assistant.

## Configuration

If your Shelly devices are already configured, there is nothing to do: this version of the integration takes them over after the restart.

You add a new device the same way as in the original:

[![Add the Shelly integration to your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=shelly)

All other options are described in the [Shelly integration documentation](https://www.home-assistant.io/integrations/shelly/).

## Added entities

These entities apply to Gen2 and newer devices. They appear only when the device supports the feature.

### Output (relay)

These entities are not created for covers (roller shutter profile), except the input lock, which is disabled by default there.

| Entity | Description |
| --- | --- |
| Power limit, Current limit | Power and current limits |
| Voltage limit, Undervoltage limit | Upper and lower voltage limits |
| Autorecover voltage errors | Automatic recovery after a voltage error |
| Power-on state | State after power is restored: off, on, last state or matching the input |
| Auto-on, Auto-on delay | Automatic switching on and its delay |
| Auto-off, Auto-off delay | Automatic switching off and its delay |
| Detach switch | Detaches the physical button from the output |
| Input lock | Locks the physical button (also part of the original integration, here enabled by default) |
| Reverse power measurement | Reverses the direction of power measurement; takes effect after a device restart |
| Output name | Output name stored on the device |
| Reset energy counters | Resets the energy counters |

### LEDs (Plug S and Power Strip)

| Entity | Description |
| --- | --- |
| LED mode | Indicates the output state, power consumption, or nothing |
| LED on color, LED off color | Colors for an output that is on and off |
| LED brightness | LED brightness |
| Night mode, Night mode brightness | Night mode and its brightness |
| Night mode start time, Night mode end time | Night mode hours |

The colors are shared by all outputs of a power strip.

### Device

| Entity | Description |
| --- | --- |
| Device name | Name stored on the device, independent of the name in Home Assistant |
| Device ID | Device identifier (diagnostic, read-only) |
| Eco mode | Power saving mode |
| Cloud connection | Connection to Shelly Cloud |

> [!WARNING]
> These entities write settings directly to the device. Set the limits according to its specification and the connected load.

## Example: lock the button at night

This automation locks the physical button at 22:00 and unlocks it at 7:00. Replace the entity name with yours; you can find it on the device page.

```yaml
alias: Lock the button at night
triggers:
  - trigger: time
    at: "22:00:00"
    id: "on"
  - trigger: time
    at: "07:00:00"
    id: "off"
actions:
  - action: "switch.turn_{{ trigger.id }}"
    target:
      entity_id: switch.DEVICE_NAME_input_lock
```

## FAQ

<details>
<summary>What happens to "Lock physical button" and "LED indication mode" from version 0.1?</summary>

Home Assistant added the same functions, so the fork now uses its entities, named **Input lock** and **LED mode**. Existing entities are moved over and keep their entity ID, history and settings.

</details>

<details>
<summary>How does it differ from the original integration, apart from the new entities?</summary>

A temporary network error while refreshing the configuration after saving new settings does not mark the whole device as unavailable. An empty device name is shown as a blank field instead of "unknown".

</details>

<details>
<summary>How do I go back to the original integration?</summary>

Remove the integration in the Marketplace (or HACS), or delete the `/config/custom_components/shelly` directory, then restart Home Assistant. Do not remove your configured devices: the built-in integration takes them over. The added entities will then be unavailable and you can delete them.

</details>

<details>
<summary>Will these features make it into Home Assistant?</summary>

I would like to clean them up and propose them to the official integration some day. For now they are available only in this fork.

</details>

<details>
<summary>How do I report a problem?</summary>

[Open an issue](https://github.com/mateuszwon94/better_shelly/issues) and include the device model and firmware, your Home Assistant version, the integration version and the error from **Settings** > **System** > **Logs**. Remove IP addresses, MAC addresses and device identifiers before sending. Do not report problems with this fork to Home Assistant.

</details>

<details>
<summary>For developers</summary>

Python 3.14 is required. Run in PowerShell from the repository directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements_dev.txt
.\.venv\Scripts\python.exe -m ruff check custom_components
```

The tests are the Home Assistant 2026.12.4 `shelly` tests plus `test_fork.py` for the changes in this fork. Home Assistant tests do not run natively on Windows, so use Linux or WSL:

```bash
uv venv -p 3.14 ~/.venvs/better_shelly
source ~/.venvs/better_shelly/bin/activate
uv pip install -r requirements_test.txt
python -m pytest
```

</details>

## Credits and license

This project is based on the `shelly` integration from [Home Assistant Core](https://github.com/home-assistant/core), created by its authors listed in [manifest.json](custom_components/shelly/manifest.json), and uses the [aioshelly](https://github.com/home-assistant-libs/aioshelly) library. The whole project, including the changes made in this fork, is available under the [Apache 2.0 license](LICENSE). The Shelly name and marks belong to their owner.

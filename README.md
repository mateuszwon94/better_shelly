# Shelly (dev fork)

A private, work-in-progress fork of the **Shelly** integration built into [Home Assistant](https://www.home-assistant.io/integrations/shelly/) core (`homeassistant/components/shelly`), developed locally as a custom integration (`custom_components/shelly`). This repository is used to try out additional entities and features for my Shelly Gen2/Gen3 devices (Shelly Plug S Gen3, Shelly Power Strip 4 Gen4), before (if ever) they make their way into the official integration.

## What changed compared to the original integration

Compared to the stock Home Assistant Core Shelly integration, this fork adds a number of entities exposing configuration fields and actions from the Shelly Gen2/Gen3 RPC API that the stock integration doesn't expose: power/voltage/current limits plus the previously missing undervoltage limit (`undervoltage_limit`), a physical button lock (`in_locked`), auto-recovery after voltage errors, initial output state and input/button mode, LED mode and color/brightness (including night-mode schedule and brightness), eco mode, the device name (also fixing it showing the literal "unknown" instead of a blank field), the per-output/channel name (`output_name`, distinct from the device name), a read-only diagnostic "Device ID" sensor, a Shelly cloud connection switch, and an energy counters reset button; it also fixes a bug where a transient network error while refreshing the config after a write could mark the whole device as unavailable, and includes a full icon audit (Material Design Icons) for all added entities.

## Future plans

Eventually I'd like to properly clean up some (or all) of these changes and propose them as a contribution to the official Shelly integration in Home Assistant Core — I just haven't had the time to sit down and do that properly yet, so for now these features live in this fork as a custom integration installed manually or via HACS.

## Installation

### Via HACS (as a custom repository)

This integration isn't part of the default HACS store, so you need to add this repository manually as a "custom repository":

1. Open HACS in Home Assistant.
2. Click the menu (⋮) in the top-right corner → **Custom repositories**.
3. Paste this repository's URL, choose **Integration** as the category, and confirm.
4. Search for "Shelly (dev fork)" in HACS, open the integration page, and click **Download**.
5. Restart Home Assistant.
6. Add the integration as usual: **Settings → Devices & services → Add integration → Shelly** (or reconfigure your existing Shelly devices if you were previously using the stock integration).

### Manually

1. Copy the [custom_components/shelly](custom_components/shelly) directory from this repository into the `custom_components/shelly` folder of your Home Assistant configuration (next to `configuration.yaml`). Create the `custom_components` folder if it doesn't exist yet.
2. Make sure you overwrite/replace the entire `shelly` folder, not just selected files.
3. Restart Home Assistant.
4. Add the integration as usual: **Settings → Devices & services → Add integration → Shelly** (or just restart if the integration was already configured — Home Assistant will automatically use the code from `custom_components` instead of the version bundled with core).

> **Note:** a custom component with the same `domain` (`shelly`) completely replaces the built-in Shelly integration from Home Assistant core. When updating Home Assistant Core, keep in mind that this custom version doesn't get updated automatically together with core.

## License

This project is based on the `shelly` integration from [Home Assistant Core](https://github.com/home-assistant/core), which is licensed under the **Apache License 2.0**. In accordance with its terms, this entire fork (including the changes made) is released under the same license — the full text is available in the [LICENSE](LICENSE) file. Copyright to the original integration code belongs to Home Assistant / Nabu Casa, Inc. and the authors listed under `codeowners` in [manifest.json](custom_components/shelly/manifest.json).

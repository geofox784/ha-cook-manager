# Cook Manager for Home Assistant

> [!WARNING]
> **Pre-alpha: please don't use this yet.** It is still being built and tested. Alarms may not
> work, and any update may break your setup or change how it behaves.

Alarms, cook sessions, rate of rise and a dashboard card for temperature probes you already
have in Home Assistant. It was made for ThermoWorks RFX through
[ThermoWorks Cloud](https://github.com/a2hill/ha-thermoworks-cloud), but works with any
temperature sensor. It never contacts ThermoWorks itself.

Needs Home Assistant 2026.10 or newer.

> Cook Manager relies on your probes, Wi-Fi, a cloud service and your phone. Don't let it be
> the only thing watching food safety or a fire.

## Install

**HACS:** ⋮ → Custom repositories → add this repository as an *Integration*, then download it.
**By hand:** copy `custom_components/cook_manager` into your `config/custom_components` folder.

Restart Home Assistant, then go to **Settings → Devices & services → Add integration → Cook
Manager**. ThermoWorks probes, the gateway and the scan interval are filled in for you. Choose
the phones to notify. Use a probe's *Change probe* to set its name, color and role.

## Dashboard

Add the **Cook Manager** card to any dashboard. It needs no options and adapts to phones,
tablets and laptops. For a whole page of it:

```yaml
title: Cook
type: panel
cards:
  - type: custom:cook-manager-card
```

The time buttons are remembered separately on each device.

## How it behaves

| | |
|---|---|
| **A cook starts** | when you arm a high alarm or press Start cook; when a probe with an armed alarm passes 100 °F; or when an ambient probe passes 100 °F |
| **It asks first** | when a meat probe with no armed alarm passes 100 °F and no cook is running |
| **A cook ends** | when every meat probe that got hot has been under 80 °F for 5 minutes or silent for 30; 5 minutes after the last high alarm is disarmed; or after 2 hours of hearing nothing |
| **It never ends** | because meat is still cold, or during a gateway outage of less than 2 hours |
| **End Cook** | disarms the alarms and keeps their targets |
| **Ending by itself** | leaves alarms armed, so a mistake can't silence one |
| **An armed alarm triggers** | once each time a current reading reaches its target, whether or not a cook is running, and even if that happened during an outage or restart. Moving the target past the reading doesn't trigger it |
| **Low alarms** | are only for ambient probes, and wait until the probe has been above the target |
| **Critical alerts** | are off by default. Turn them on to have triggered temperature alarms sound through silent mode and Focus |
| **Rate of rise** | is a trend line over 10 minutes, and unknown until there is enough good data |

### Polling

ThermoWorks Cloud should fetch readings every 30 seconds, all the time. That is 2,880 requests
a day, and ThermoWorks' free plan allows 3,000. Its own default is 30 minutes, so Cook Manager
adds a warning under **Settings → System → Repairs** whenever the interval isn't 30 seconds.
Open the warning to correct it in one step. Cook Manager never changes the interval by itself.

### Set several probes at once

```yaml
action: cook_manager.set_target
data:
  device_id: [<probe>, <probe>]
  temperature: 203
```

## Problems

- **A probe says "Not reporting":** its reading is too old. Sources often keep showing the last
  reading, so Cook Manager goes by when it was measured.
- **Everything is unavailable:** ThermoWorks' request limit may have run out. Each download
  of ThermoWorks' diagnostics uses a request.
- **Readings arrive late:** the diagnostics from Cook Manager's ⋮ menu include a log of recent
  updates for each probe, with when each reading was saved, when the probe was last seen and
  when the update arrived. It starts again when Cook Manager or Home Assistant restarts.
- **Anything else:** open an issue with the diagnostics from Cook Manager's ⋮ menu.

## Development

`engine.py` has all the cooking logic and no Home Assistant imports, so tests simulate
whole cooks. Run `pip install -r requirements-test.txt`, then `pytest` and `ruff check .`.

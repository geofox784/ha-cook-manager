<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/cook_manager/brand/dark_logo@2x.png">
  <img src="custom_components/cook_manager/brand/logo@2x.png" alt="Cook Manager" width="300">
</picture>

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

The clock above the first chart sets how much time both charts show. It starts on *This cook*
during a cook, and another pick is remembered on each device. The arrows above each chart set
which temperatures it shows: everything, a fixed range or, for ambient probes,
from 10° below the low alarm to 10° above the high one. The cog lists
every probe, to hide any of them in its chart, and then has the settings for both charts, such as clock
time or time since the start of the cook, and for that chart. That changes only the chart, not the alarms, and a
hidden probe is shown again once you remove it and add it back.

With only one chart, it is twice as tall on a wide screen. Point at a chart to see the readings at
that time. Times when a probe wasn't reporting are left empty.

There is no limit on the number of probes, of either kind. There are eight colors, so from the ninth
probe on, some start with the same one.

When the battery of a probe's device is low, 20% by default, you get an alert, once until it's charged,
and its level appears in red to the left of the temperature. *Alerts* in the settings changes the
percentage. *Always show battery level*, behind the probes' gear, also shows it when it isn't low, with
a ? while the probe isn't reporting. This needs a battery sensor in Home Assistant. A probe that is
wired to a gateway shows the gateway's battery.

The cog above the probes has everything about them: names, battery levels, colors, presets, lost contact and what
the tiles show. Change a name there, for example to *Chicken*, and alerts and Home Assistant use
it too. Clear it to get the first name back. Tap a probe's temperature for its history, or its name
for its device page. Drag a tile to move it; on a touchscreen, hold it for
a moment first. On a phone, a row above the charts shows all current temperatures.

Each probe's arrow points sideways while the temperature is level, and turns further up or down
the faster it changes. You can hide it. A food probe says *Almost done!* from 10° before its
target. A triggered alarm turns its probe red. A probe that stopped reporting shows ---- instead
of a number, with when it was last seen. The card follows Home Assistant's light or dark theme.

The button beside the gear at the top puts the charts above or beside the probes on a wide screen.
Lines under it warn you when there's no contact with the gateway, when nobody gets alerts, or when ThermoWorks isn't polled every 30 seconds.
Close one of the last two with its ×, and turn it back on under *Alerts* in the settings.
After an update, a page that still runs the old version says so, with a *Refresh* button. The version is at the bottom of the card's settings, with a button to its page in the Marketplace or HACS.

The gear at the top has the settings for the layout, alerts and cooks, and adds phones. Every
setting has an ⓘ that explains it, and the box at the top of each settings window searches them. They are saved in the integration, so they apply on all devices
and when no dashboard is open. *Configure* has the rest of the setup: the gateway, the polling
interval and removing phones.

## How it behaves

These are the defaults. The gear can change the temperatures and times.

| | |
|---|---|
| **A cook starts** | when you arm an alarm or press *Start cook*; when a food probe with an armed alarm passes 100 °F; or when an ambient probe passes 120 °F. You get no notification |
| **Its start time** | can be moved earlier or later, on the card or with the *Cook started time* entity. During a cook the chart begins there, unless you pick another time range |
| **It asks first** | when a food probe with no armed alarm passes 100 °F, which has its own setting, whether or not a cook is running. Its *Set high alarm* button lets you type the temperature in the alert |
| **A cook ends** | when every food probe that got hot has been under 80 °F for 5 minutes or silent for 30; 1 minute after the last alarm is disarmed; or after the gateway has been silent for 2 hours and no probe reports either. Each way of starting and ending can be turned off |
| **It never ends** | because food is still cold, or during an outage of less than 2 hours |
| **Ending a cook** | disarms every alarm and keeps the targets. If it ends by itself, or you end it from one alert while other alarms are armed, you get a notification with *Undo* |
| **Undo** | brings back the cook, its start time and its alarms. It's also on the card, for 12 hours or until the next cook |
| **A probe that returns hot** | after a cook ended because of silence brings back the cook and its alarms by itself, and you're told |
| **Setting a target** | arms the alarm, for one probe or for all food probes |
| **A food alarm triggers** | when a current reading reaches its target, whether or not a cook is running, and even if that happened during an outage or restart. Arming it at or below the current reading triggers it at once |
| **Its alert** | can end the cook, raise the target by 5 °F (3 °C) or disarm the alarm |
| **Reminders** | repeat every 5 minutes until you use one of those buttons, or do the same on the card. Opening the app doesn't stop them. Food and ambient alarms each have their own time |
| **"Almost done"** | comes 10 °F before a food probe's target |
| **An ambient alarm triggers** | at once when the reading reaches its limit, or after 3 minutes in a row in the warning zone, which is the last 25 °F before it. The probe's tile counts down that time. The chart shades the zone and draws a dashed line at the limit. Change the zone with the button next to each ambient alarm on the card, or turn all zones off under *Alerts* in the settings. Its reminders stop when the temperature is back out of the zone |
| **Low alarms** | are only for ambient probes, and wait until the probe has been above the warning zone. An armed low alarm has to be below an armed high one |
| **"Max temperature exceeded"** | comes when any sensor in a probe reaches the max temperature of the device itself, with or without an alarm or a cook. For an RFX MEAT that is 212 °F unless you change it |
| **Rate of rise** | is a trend line over 10 minutes, and unknown until there is enough good data. There is a sensor for the rate per hour and one per minute |

### Alerts

Each kind of alert can be **Off**, **Regular** or **Critical**. Regular follows the phone's own
sound settings. Critical sounds even when the phone is silenced or in Do Not Disturb. Everything
starts as Regular, except "max temperature exceeded", which is Critical and can be set for each probe.

Turning off "Cook automatically ended" only hides that message. Cooks still end by themselves
unless you turn that off too, and the card still has *Undo*.

Each phone has an *Alerts to …* switch on the Cook Manager device, so automations can change who
gets alerts. The card warns you when every phone is off.

### Presets

The fork and knife beside a food probe's alarm lists cuts and doneness. Picking one sets the
target. You can add your own behind the probes' cog. The built-in ones are finished temperatures:
doneness from
[ThermoWorks](https://thermoworks.com/blogs/thermoblog/chef-recommended-tw-approved), safe
minimums from
[FoodSafety.gov](https://www.foodsafety.gov/food-safety-charts/safe-minimum-internal-temperatures),
and higher ones that are usual for barbecue cuts. Rare to medium steak is below the 145 °F that
FoodSafety.gov advises.

The star on an ambient probe's tile lists ambient temperatures. Picking 250 °F sets and arms the
high alarm at 300 °F and the low alarm at 200 °F. You can add your own behind the probes' cog, and
change how far the alarms are from them. The built-in ones follow [Smoked BBQ Source's
chart](https://www.smokedbbqsource.com/smoking-times-temperatures).

### Lost contact

Every time a probe with an armed alarm stops reporting, you get an alert. *Lost contact* behind
the probes' cog, or *Dropout alert* on the probe's page, sets how long it may be silent. Choose
the mode that the probe is set to in the ThermoWorks app:

| Mode | Reports at a steady temperature | Alerts after | Failed reports allowed |
|---|---|---|---|
| ThermoWorks RFX 1° | every 30 s | 75 s | 0 |
| ThermoWorks RFX 1.5° | every 60 s | 2 min | 0 |
| ThermoWorks RFX 3° | every 3 min | 4 min | 0 |
| Custom | | your choice | |

An RFX MEAT starts in 3° mode, which is how it ships, and other probes in Custom with 4 minutes.
ThermoWorks doesn't share the setting, so Cook Manager can't read it. If a probe's reports look
like another mode, it suggests that one, but never switches by itself. If the source is polled
less often than every 30 seconds, the extra time is added.

If the gateway stops reporting, you get one alert about that instead of one for each probe. The
same goes for all probes going silent at once when there is no gateway sensor. Cook Manager works
out how long to wait from how often the gateway reports, or you can enter a time.

### Device pages

Almost every setting of the card is also an entity, on the page of its probe or of Cook Manager itself,
so automations can change it. Those about the charts are disabled until you enable them. To read what a
setting does, open it there, then choose ⋮ → *Details*. Names, the order of probes and your own presets
can only be changed on the card.

A probe's page also shows the battery level of its real device, and *Visit* opens that device's page.

### Automations

Each probe has a *High alarm triggered* and a *Max temperature exceeded* binary sensor, and ambient probes also
have *Low alarm triggered*. Use them to switch on lights, speakers or a siren. A triggered
sensor stays on until the alarm is dealt with, even if the probe's notifications are off.

### AI assistants

An AI assistant in Home Assistant, or one connected through the
[MCP server](https://www.home-assistant.io/integrations/mcp_server/), can answer "how is the
brisket doing?" and act on "tell me when it reaches 203". It gets tools for what you expose to it
under **Settings → Voice assistants → Expose**:

| To let it | Expose |
|---|---|
| See a probe and the cook | any Cook Manager entity of that probe |
| Set, arm or disarm a probe's alarm | its *High alarm* or *High alarm temperature*, and for the low alarm *Low alarm* or *Low alarm temperature* |
| Start a cook | *Cook: start* |
| End a cook, and undo that | *Cook: end* |

If Home Assistant exposes new entities by itself, it has already exposed the alarm switches.
Ending a cook disarms every alarm, including those of probes you didn't expose. The assistant is
told when a probe isn't reporting, and when an alarm it armed wouldn't reach any phone. An MCP
server that is set to read-only can only see.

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

### Demo probes

*Show 5 demo probes*, in the first setup or later in the card's settings, adds made-up probes, to try the card before you set up your own or
to see how it works with more of them. They don't alert phones unless you turn that on, don't start a
cook until you arm one of their alarms, and don't keep a cook with real probes from ending. Turning
them off removes them.

## Problems

- **A probe says "Last seen":** it has been silent for longer than its dropout alert allows,
  or its reading is too old. Sources often keep showing the last
  reading, so Cook Manager goes by when it was measured.
- **Everything is unavailable:** ThermoWorks' request limit may have run out. Each download
  of ThermoWorks' diagnostics uses a request.
- **The dashboard says "Configuration error" after a restart:** the page was opened before Cook
  Manager had started. Refresh it.
- **Readings arrive late:** the diagnostics from Cook Manager's ⋮ menu include a log of recent
  updates for each probe, with when each reading was saved, when the probe was last seen and
  when the update arrived. It starts again when Cook Manager or Home Assistant restarts.
- **Anything else:** open an issue with the diagnostics from Cook Manager's ⋮ menu.

## Development

`engine.py` has all the cooking logic, `settings.py` every setting, and neither has Home Assistant
imports, so tests simulate whole cooks. Run `pip install -r requirements-test.txt`, then `pytest`
and `ruff check .`.

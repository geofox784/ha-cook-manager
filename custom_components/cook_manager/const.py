"""Constants."""

from homeassistant.const import Platform

DOMAIN = "cook_manager"
VERSION = "0.1.13"
SUBENTRY_PROBE = "probe"

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.DATETIME,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONF_NOTIFY = "notify"
CONF_GATEWAY = "gateway_last_seen"
CONF_POLLING = "polling_interval_entity"
CONF_PROBES = "probes"
CONF_TEMPERATURE = "temperature_entity"
CONF_ROLE = "role"
CONF_COLOR = "color"
CONF_LIMIT = "max_temperature"  # saved in °F, or None for no limit
CONF_LIMIT_ALERT = "limit_alert"
CONF_FIRST_NAME = "first_name"  # what a probe was called before it was renamed on the card
CONF_DEMOS = "demo_probes"  # in the first setup: add those
CONF_DEMO = "demo"  # a made-up probe, to try the card with
SIGNAL_SETTINGS = f"{DOMAIN}_settings"  # the settings changed, or Cook Manager started or stopped

# How often the source should poll. ThermoWorks' free plan allows 4 requests a minute and
# 3,000 a day; this uses 2,880. Changing it here is enough: the texts take it from here.
POLL_SECONDS = 30
ISSUE_POLLING = "polling_interval"
COLORS = ["red", "blue", "green", "black", "yellow", "orange", "purple", "teal"]

THERMOWORKS = "thermoworks_cloud"

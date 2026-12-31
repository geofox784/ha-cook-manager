"""Constants."""

from homeassistant.const import Platform

DOMAIN = "cook_manager"
VERSION = "0.1.1"
SUBENTRY_PROBE = "probe"

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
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

# ThermoWorks' free plan allows 4 requests a minute and 3,000 a day. Every change of interval
# costs an extra request, so 15 seconds leaves no room, and RFX MEAT probes only transmit
# about once a minute anyway.
FREE_REQUESTS_PER_DAY = 3000
DEFAULT_INTERVALS = {"fast": 30, "medium": 60, "slow": 300}
COLORS = ["red", "blue", "green", "black", "yellow", "orange", "purple", "teal"]

THERMOWORKS = "thermoworks_cloud"

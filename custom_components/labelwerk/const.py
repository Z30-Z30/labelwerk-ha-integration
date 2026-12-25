"""Constants for the Labelwerk integration."""

from datetime import timedelta
import logging

DOMAIN = "labelwerk"
LOGGER = logging.getLogger(__package__)

# Each poll asks a USB printer for its status, so this is deliberately slow
SCAN_INTERVAL = timedelta(minutes=5)

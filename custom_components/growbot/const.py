"""Constants for the Growbot integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "growbot"

# Name prefixes used to filter devices during discovery / selection.
GROWBOT_PREFIX: Final = "growbot"
MIFLORA_PREFIX: Final = "miflora"

# mDNS / zeroconf service type that ESPHome devices advertise.
ESPHOME_ZEROCONF_TYPE: Final = "_esphomelib._tcp.local."

# Config-entry data keys.
# entry.data = {
#     CONF_GROWBOTS: {
#         "<growbot node name>": {
#             CONF_SCANNER_SOURCE: "<bt mac / scanner source>",
#             CONF_MIFLORA: ["AA:BB:CC:DD:EE:FF", ...],
#         },
#         ...
#     }
# }
CONF_GROWBOTS: Final = "growbots"
CONF_SCANNER_SOURCE: Final = "scanner_source"
CONF_MIFLORA: Final = "miflora"

# config_flow context bookkeeping keys.
CONF_SELECTED_GROWBOTS: Final = "selected_growbots"
CONF_GROWBOT_INDEX: Final = "growbot_index"

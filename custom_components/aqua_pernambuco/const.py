"""Constants for the AQUA Pernambuco integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "aqua_pernambuco"

CONF_AREA_ID: Final = "area_id"
CONF_CDC: Final = "cdc"
CONF_REGISTRATION: Final = "registration"
CONF_LOCATION: Final = "location"

ATTRIBUTION: Final = "Dados do Calendário Público AQUA Pernambuco"
MANUFACTURER: Final = "AQUA Pernambuco"
PUBLIC_SITE_URL: Final = (
    "https://gis.aquapernambuco.com.br/portal/apps/experiencebuilder/"
    "experience/?id=b373271ef6f1439ab6c3bdd184ad7964"
)

UPDATE_INTERVAL: Final = timedelta(minutes=30)
LOOKBACK: Final = timedelta(days=1)
LOOKAHEAD: Final = timedelta(days=90)
# Distance used to warn that the chosen point sits near another area.
BORDER_CHECK_DISTANCE_M: Final = 100
# Keep entities available on cached data while polls fail for this long.
STALE_AFTER: Final = timedelta(hours=6)

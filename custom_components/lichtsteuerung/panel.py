"""Meldet die eigene Seite in der Seitenleiste an."""

from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

_URL = f"/{DOMAIN}_static"


async def async_register_panel(hass: HomeAssistant) -> None:
    """Dateien ausliefern und Seite eintragen."""
    integration = await async_get_integration(hass, DOMAIN)
    folder = str(Path(__file__).parent / "frontend")
    await hass.http.async_register_static_paths([StaticPathConfig(_URL, folder, False)])
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=DOMAIN,
        webcomponent_name="lichtsteuerung-panel",
        sidebar_title="Lichtsteuerung",
        sidebar_icon="mdi:lightbulb-group",
        # Die Version im Link verhindert, dass Browser alte Stände zeigen
        module_url=f"{_URL}/panel.js?v={integration.version}",
        require_admin=False,
        embed_iframe=False,
    )

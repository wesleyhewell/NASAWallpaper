"""Paths and APOD source settings shared by the fetcher and the menu bar app."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# Keep in step with DATA_DIR in common.sh (the shell scripts can't import this module).
BASE_DIR     = Path.home() / ".nasa_wallpaper"
IMAGES_DIR   = BASE_DIR / "images"
LOGS_DIR     = BASE_DIR / "logs"
HISTORY_FILE = BASE_DIR / "history.json"
CURRENT_FILE = BASE_DIR / "current"

# APOD moved to science.nasa.gov in late 2026. The old api.nasa.gov/planetary/apod
# endpoint now fails, and old apod.nasa.gov page links all redirect to the landing page.
# The new endpoint needs no API key.
APOD_API_BASE = "https://science.nasa.gov/wp-json/wp/v2/apod-basic"
APOD_HOME = "https://science.nasa.gov/apod/"

# NASA publishes each day's APOD on US Eastern time. Asking for the local date
# from a timezone ahead of New York requests a picture that isn't posted yet.
APOD_TIMEZONE = ZoneInfo("America/New_York")


def apod_today() -> date:
    """The newest date NASA has published an APOD for."""
    return datetime.now(APOD_TIMEZONE).date()


def apod_api_url(day: date) -> str:
    # The endpoint takes the date as YYMMDD, e.g. .../apod-basic/261218
    return f"{APOD_API_BASE}/{day.strftime('%y%m%d')}"

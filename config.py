import json
from pathlib import Path

BASE_DIR     = Path.home() / ".nasa_wallpaper"
IMAGES_DIR   = BASE_DIR / "images"
LOGS_DIR     = BASE_DIR / "logs"
HISTORY_FILE = BASE_DIR / "history.json"
CONFIG_FILE  = BASE_DIR / "config.json"

NASA_API_BASE = "https://api.nasa.gov/planetary/apod"


def load_config() -> dict:
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text())
    return {"api_key": "DEMO_KEY"}


def load_history() -> dict:
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text())
        except json.JSONDecodeError:
            return {}
    return {}


def save_history(data: dict):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(data, indent=2))

"""Record of downloaded APODs, and which one is on the desktop now."""

import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from config import BASE_DIR, CURRENT_FILE, HISTORY_FILE


@dataclass(frozen=True)
class HistoryEntry:
    path: Path
    title: str = ""
    page_url: str = ""  # Entries saved before the science.nasa.gov move don't have this
    hdurl: str = ""
    media_type: str = ""
    explanation: str = ""

    @property
    def image_exists(self) -> bool:
        return self.path.is_file()


def _load_all() -> dict:
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text())
        except json.JSONDecodeError:
            return {}
    return {}


def get_entry(day: date) -> HistoryEntry | None:
    raw = _load_all().get(day.isoformat())
    if not raw:
        return None
    known = HistoryEntry.__dataclass_fields__
    fields = {k: v for k, v in raw.items() if k in known}
    fields["path"] = Path(fields.get("path", ""))
    return HistoryEntry(**fields)


def save_entry(day: date, entry: HistoryEntry):
    data = _load_all()
    data[day.isoformat()] = {**asdict(entry), "path": str(entry.path)}
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(data, indent=2))


def get_current_date() -> date | None:
    """The date of the APOD most recently set as the wallpaper."""
    try:
        return date.fromisoformat(CURRENT_FILE.read_text().strip())
    except (FileNotFoundError, ValueError):
        return None


def get_current_entry() -> tuple[date, HistoryEntry] | None:
    """The date and history entry of the APOD on the desktop now, if known."""
    day = get_current_date()
    entry = get_entry(day) if day else None
    return (day, entry) if entry else None


def set_current_date(day: date):
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    CURRENT_FILE.write_text(day.isoformat())

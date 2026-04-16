#!/usr/bin/env python3
"""
NASA APOD Wallpaper — Menu Bar App
Provides a persistent macOS menu bar icon with two key actions:
  - View Today's APOD (opens browser)
  - Revert to Yesterday (sets yesterday's wallpaper)
Also automatically re-applies the wallpaper when a display is connected.
"""

import objc
import subprocess
import sys
import webbrowser
from datetime import date, timedelta
from pathlib import Path

import rumps
from AppKit import NSApplication, NSApplicationActivationPolicyAccessory, NSWorkspace  # noqa: F401
from Foundation import NSNotificationCenter

# Allow running from any directory
sys.path.insert(0, str(Path(__file__).parent))

from config import LOGS_DIR, load_history

VENV_PYTHON = str(Path(__file__).parent / ".venv" / "bin" / "python3")
FETCHER = str(Path(__file__).parent / "nasa_wallpaper.py")


class NASAWallpaperApp(rumps.App):
    def __init__(self):
        super().__init__(
            "NASA",
            icon=self._icon_path(),
            template=True,  # Renders icon as template (adapts to light/dark menu bar)
            quit_button="Quit",
        )
        self.menu = [
            rumps.MenuItem("View Today's APOD", callback=self.open_today),
            rumps.MenuItem("Revert to Yesterday", callback=self.revert_yesterday),
            None,  # separator
            rumps.MenuItem("Fetch Today Now", callback=self.fetch_today),
            None,  # separator
        ]
        self._revert_proc = None

        # Register for display connection/disconnection events
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self,
            objc.selector(self._screens_changed_, signature=b"v@:@"),
            "NSApplicationDidChangeScreenParametersNotification",
            None,
        )

    def _icon_path(self) -> str | None:
        """Use a bundled icon if present, otherwise show app name as text."""
        p = Path(__file__).parent / "icon.png"
        if p.exists():
            return str(p)
        return None

    @rumps.clicked("View Today's APOD")
    def open_today(self, _):
        today = date.today()
        # APOD URL format: ap260416.html (2-digit year, month, day)
        apod_url = f"https://apod.nasa.gov/apod/ap{today.strftime('%y%m%d')}.html"
        webbrowser.open(apod_url)

    @rumps.clicked("Revert to Yesterday")
    def revert_yesterday(self, _):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self._set_date_wallpaper(yesterday, "Reverting...")

    @rumps.clicked("Fetch Today Now")
    def fetch_today(self, _):
        today = date.today().isoformat()
        self._set_date_wallpaper(today, "Fetching...")

    def _set_date_wallpaper(self, date_str: str, loading_title: str):
        """Launch nasa_wallpaper.py for the given date. Shows a loading indicator."""
        self.title = loading_title
        proc = subprocess.Popen(
            [VENV_PYTHON, FETCHER, "--date", date_str],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._revert_proc = proc
        self._revert_date = date_str
        rumps.Timer(self._check_proc_done, 2).start()

    def _check_proc_done(self, timer):
        proc = getattr(self, "_revert_proc", None)
        if proc is None or proc.poll() is not None:
            timer.stop()
            self.title = None  # Reset to icon-only display
            date_str = getattr(self, "_revert_date", "")
            history = load_history()
            entry = history.get(date_str, {})
            title = entry.get("title", date_str)
            rumps.notification(
                title="NASA APOD",
                subtitle="Wallpaper updated",
                message=title,
            )
            self._revert_proc = None
            self._revert_date = None

    def _screens_changed_(self, notification):
        """Re-apply today's wallpaper when a display is connected or disconnected."""
        today = date.today().isoformat()
        history = load_history()
        entry = history.get(today, {})
        img_path = entry.get("path", "")
        if img_path and Path(img_path).exists():
            # Use Popen (non-blocking) — this is called on the main thread
            subprocess.Popen(
                [VENV_PYTHON, FETCHER, "--date", today],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


if __name__ == "__main__":
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    # Hide from Dock — run as a background accessory (menu bar only)
    NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    NASAWallpaperApp().run()

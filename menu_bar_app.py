#!/usr/bin/env python3
"""
NASA APOD Wallpaper — Menu Bar App
Provides a persistent macOS menu bar icon with these actions:
  - View Current APOD (opens the page for the picture on the desktop now)
  - Revert to Yesterday (sets yesterday's wallpaper)
  - Fetch Today Now
Also re-applies the current wallpaper when a display is connected or disconnected.
"""

import subprocess
import sys
import webbrowser
from datetime import date, timedelta
from pathlib import Path

import objc
import rumps
from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
from Foundation import NSNotificationCenter, NSObject

from config import APOD_HOME, LOGS_DIR, apod_today
from history import get_current_entry, get_entry

VENV_PYTHON = str(Path(__file__).parent / ".venv" / "bin" / "python3")
FETCHER = str(Path(__file__).parent / "nasa_wallpaper.py")


def launch_fetcher(day: date) -> subprocess.Popen:
    """Run nasa_wallpaper.py for the given date without blocking the menu bar."""
    return subprocess.Popen(
        [VENV_PYTHON, FETCHER, "--date", day.isoformat()],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def notify(subtitle: str, message: str):
    """Show a notification. rumps needs an Info.plist beside the Python binary (install.sh
    writes one); without it, log instead of crashing the timer that called this."""
    try:
        rumps.notification(title="NASA APOD", subtitle=subtitle, message=message)
    except RuntimeError as e:
        print(f"Notification failed ({subtitle}: {message}): {e}", file=sys.stderr)


class ScreenChangeObserver(NSObject):
    """Notification Center only delivers to Objective-C objects, which rumps.App is not."""

    def initWithCallback_(self, callback):
        self = objc.super(ScreenChangeObserver, self).init()
        if self is None:
            return None
        self._callback = callback
        return self

    def screensChanged_(self, notification):
        self._callback()


class NASAWallpaperApp(rumps.App):
    def __init__(self):
        super().__init__(
            "NASA",
            icon=self._icon_path(),
            template=True,  # Renders icon as template (adapts to light/dark menu bar)
            quit_button="Quit",
        )
        self.menu = [
            rumps.MenuItem("View Current APOD", callback=self.open_current),
            rumps.MenuItem("Revert to Yesterday", callback=self.revert_yesterday),
            None,  # separator
            rumps.MenuItem("Fetch Today Now", callback=self.fetch_today),
            None,  # separator
        ]
        self._pending_proc: subprocess.Popen | None = None
        self._pending_date: date | None = None

        # Keep a reference so the observer isn't garbage-collected
        self._screen_observer = ScreenChangeObserver.alloc().initWithCallback_(self.reapply_current)
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self._screen_observer,
            "screensChanged:",
            "NSApplicationDidChangeScreenParametersNotification",
            None,
        )

    def _icon_path(self) -> str | None:
        """Use a bundled icon if present, otherwise show app name as text."""
        p = Path(__file__).parent / "icon.png"
        if p.exists():
            return str(p)
        return None

    def open_current(self, _):
        current = get_current_entry()
        if current:
            _, entry = current
            webbrowser.open(entry.page_url or APOD_HOME)
        else:
            webbrowser.open(APOD_HOME)

    def revert_yesterday(self, _):
        self._start_fetch(apod_today() - timedelta(days=1), "Reverting...")

    def fetch_today(self, _):
        self._start_fetch(apod_today(), "Fetching...")

    def _start_fetch(self, day: date, loading_title: str):
        """Fetch and apply the given date's APOD, showing a loading title until it finishes."""
        if self._pending_proc is not None:
            return  # One at a time; the running fetch will notify when done
        self.title = loading_title
        self._pending_proc = launch_fetcher(day)
        self._pending_date = day
        rumps.Timer(self._check_fetch_done, 2).start()

    def _check_fetch_done(self, timer):
        if self._pending_proc.poll() is None:
            return
        timer.stop()
        self.title = None  # Reset to icon-only display
        day = self._pending_date
        succeeded = self._pending_proc.returncode == 0
        self._pending_proc = None
        self._pending_date = None

        if succeeded:
            entry = get_entry(day)
            notify("Wallpaper updated", entry.title if entry and entry.title else day.isoformat())
        else:
            notify("Couldn't update the wallpaper", f"{day.isoformat()}: see {LOGS_DIR / 'fetch.log'}")

    def reapply_current(self):
        """Re-apply the current wallpaper when a display is connected or disconnected."""
        if self._pending_proc is not None:
            return  # The running fetch will set the wallpaper on every display
        current = get_current_entry()
        if current:
            day, entry = current
            if entry.image_exists:
                launch_fetcher(day)


if __name__ == "__main__":
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    # Hide from Dock — run as a background accessory (menu bar only)
    NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    NASAWallpaperApp().run()

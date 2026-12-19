#!/usr/bin/env python3
"""
NASA APOD Wallpaper Fetcher
Fetches NASA's Astronomy Picture of the Day and sets it as the desktop wallpaper.
Called by launchd at 6am daily, and on-demand by the menu bar app.

Usage: python nasa_wallpaper.py [--date YYYY-MM-DD]

Exits 0 when the wallpaper was set, 1 when it wasn't.
"""

import argparse
import ipaddress
import logging
import logging.handlers
import os
import re
import subprocess
import sys
import urllib.parse
from dataclasses import replace
from datetime import date
from pathlib import Path

import requests
from AppKit import NSScreen, NSWorkspace
from Foundation import NSURL
from PIL import Image

from config import IMAGES_DIR, LOGS_DIR, apod_api_url, apod_today
from history import HistoryEntry, get_entry, save_entry, set_current_date

MIN_IMAGE_DIMENSION = 200


class NotPublishedYet(Exception):
    pass


def setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOGS_DIR / "fetch.log"

    # Create file at 600 before the handler opens it, so it's never world-readable
    fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.close(fd)

    # Rotate at 1 MB, keep 7 backups (~1 week of daily runs with verbose output)
    handler = logging.handlers.RotatingFileHandler(
        log_path, maxBytes=1_000_000, backupCount=7
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)


def fetch_apod(target_date: date) -> dict:
    resp = requests.get(apod_api_url(target_date), timeout=30)
    if resp.status_code == 404:
        raise NotPublishedYet(f"NASA has no APOD for {target_date.isoformat()} (yet)")
    resp.raise_for_status()
    return resp.json()


def validate_url(url: str) -> bool:
    """Reject anything that isn't a plain https:// URL with a real public hostname.
    Prevents fetching file://, http://localhost, http://169.254.x.x, etc.
    from a potentially compromised API response."""
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https":
        logging.warning("Rejected non-HTTPS URL: %s", parsed.scheme)
        return False
    host = parsed.hostname or ""
    if not host or host in ("localhost", "127.0.0.1", "::1"):
        logging.warning("Rejected local hostname in URL")
        return False
    # Block link-local and private ranges (AWS metadata, internal hosts, etc.)
    try:
        addr = ipaddress.ip_address(host)
        if not addr.is_global:
            logging.warning("Rejected non-global IP in URL: %s", host)
            return False
    except ValueError:
        pass  # Not an IP address — hostname is fine
    return True


def download_file(url: str, dest: Path) -> bool:
    """Download url to dest. Returns True on success."""
    if not validate_url(url):
        logging.error("Refusing to fetch invalid or unsafe URL: %s", url)
        return False
    try:
        r = requests.get(url, stream=True, timeout=60)
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                f.write(chunk)
        return True
    except Exception as e:
        logging.error("Download failed: %s", e)
        dest.unlink(missing_ok=True)
        return False


def validate_image(path: Path) -> bool:
    """Use Pillow to verify the file is a real image and not a tiny placeholder."""
    try:
        with Image.open(path) as img:
            w, h = img.size
            if w < MIN_IMAGE_DIMENSION or h < MIN_IMAGE_DIMENSION:
                logging.warning("Image too small (%dx%d) at %s", w, h, path)
                return False
        return True
    except Exception as e:
        logging.error("Image validation failed for %s: %s", path, e)
        return False


def get_display_resolutions() -> list[tuple[int, int]]:
    """Return the native pixel resolution of every connected display."""
    try:
        out = subprocess.check_output(
            ["system_profiler", "SPDisplaysDataType"], text=True, timeout=10
        )
        return [
            (int(m.group(1)), int(m.group(2)))
            for m in re.finditer(r"Resolution:\s*(\d+)\s*x\s*(\d+)", out)
        ]
    except Exception:
        return []


def log_image_quality(path: Path):
    """Log the downloaded image resolution and flag it if it's below any display's native res."""
    with Image.open(path) as img:
        w, h = img.size

    displays = get_display_resolutions()
    if displays:
        for dw, dh in displays:
            if w < dw or h < dh:
                logging.warning(
                    "Image resolution %dx%d is below display resolution %dx%d — "
                    "macOS will upscale it",
                    w, h, dw, dh,
                )
        best = max(displays, key=lambda d: d[0] * d[1])
        coverage = (w * h) / (best[0] * best[1]) * 100
        logging.info("Image resolution: %dx%d (%.0f%% of %dx%d display)", w, h, coverage, *best)
    else:
        logging.info("Image resolution: %dx%d", w, h)


def get_image_for_apod(apod: dict, target_date: date) -> Path | None:
    """Download the APOD image. Returns local Path on success, None on failure.

    On video days NASA's hdurl is a still frame from the video, so it works the same way."""
    img_url = apod.get("hdurl")
    if not img_url:
        logging.warning("APOD for %s has no image (media_type=%s)",
                        target_date.isoformat(), apod.get("media_type"))
        return None

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    ext = Path(urllib.parse.urlparse(img_url).path).suffix or ".jpg"
    dest = IMAGES_DIR / f"{target_date.isoformat()}{ext}"
    if dest.exists() and validate_image(dest):
        return dest

    if download_file(img_url, dest) and validate_image(dest):
        log_image_quality(dest)
        return dest
    dest.unlink(missing_ok=True)
    return None


def set_wallpaper(image_path: Path) -> bool:
    """Set the wallpaper on every connected display. Returns True on success.

    NSWorkspace needs no Automation permission, unlike scripting System Events or Finder."""
    url = NSURL.fileURLWithPath_(str(image_path.resolve()))
    workspace = NSWorkspace.sharedWorkspace()
    screens = NSScreen.screens() or []
    if not screens:
        logging.error("No displays found; can't set the wallpaper")
        return False

    all_ok = True
    for screen in screens:
        # Keep each display's existing scaling and fill colour
        options = workspace.desktopImageOptionsForScreen_(screen) or {}
        ok, error = workspace.setDesktopImageURL_forScreen_options_error_(url, screen, options, None)
        if not ok:
            logging.error("Couldn't set wallpaper on %s: %s", screen.localizedName(), error)
            all_ok = False

    if all_ok:
        logging.info("Wallpaper set on %d display(s): %s", len(screens), image_path)
    return all_ok


def set_and_record_wallpaper(target: date, entry: HistoryEntry) -> bool:
    """Set the entry's image as the wallpaper and remember it as the current one."""
    if not set_wallpaper(entry.path):
        return False
    set_current_date(target)
    return True


def with_page_url(target: date, entry: HistoryEntry) -> HistoryEntry:
    """Entries saved before the move to science.nasa.gov have no page link, so
    View Current APOD can't open them. Look it up and save it. Best effort:
    on any error the entry is returned unchanged."""
    if entry.page_url:
        return entry
    try:
        page_url = fetch_apod(target).get("permalink", "")
    except Exception as e:
        logging.info("Couldn't look up the page link for %s: %s", target.isoformat(), e)
        return entry
    if not page_url:
        return entry
    entry = replace(entry, page_url=page_url)
    save_entry(target, entry)
    return entry


def main():
    setup_logging()

    parser = argparse.ArgumentParser(description="Fetch NASA APOD and set as wallpaper")
    parser.add_argument(
        "--date", default=None,
        help="Date to fetch (YYYY-MM-DD); defaults to the latest APOD (US Eastern date)",
    )
    args = parser.parse_args()

    target = date.fromisoformat(args.date) if args.date else apod_today()
    date_str = target.isoformat()

    logging.info("Starting APOD fetch for %s", date_str)

    # Idempotency: if already downloaded and file exists, just re-set the wallpaper
    entry = get_entry(target)
    if entry and entry.image_exists:
        logging.info("Already have image for %s, re-applying wallpaper.", date_str)
        entry = with_page_url(target, entry)
        if not set_and_record_wallpaper(target, entry):
            sys.exit(1)
        print(f"Wallpaper already set for {date_str}: {entry.title}")
        return

    try:
        apod = fetch_apod(target)
    except NotPublishedYet as e:
        logging.info("%s", e)
        sys.exit(1)
    except Exception as e:
        logging.error("APOD API error: %s", e)
        sys.exit(1)

    logging.info("APOD title: %s (media_type: %s)", apod.get("title"), apod.get("media_type"))

    img_path = get_image_for_apod(apod, target)
    if img_path is None:
        logging.warning("No usable image for %s. Skipping wallpaper update.", date_str)
        sys.exit(1)

    entry = HistoryEntry(
        path=img_path,
        title=apod.get("title", ""),
        page_url=apod.get("permalink") or apod.get("url", ""),
        hdurl=apod.get("hdurl", ""),
        media_type=apod.get("media_type", ""),
        explanation=apod.get("explanation", ""),
    )
    save_entry(target, entry)

    if not set_and_record_wallpaper(target, entry):
        sys.exit(1)
    print(f"Wallpaper updated: {entry.title or date_str}")
    logging.info("Done. Set wallpaper for %s: %s", date_str, entry.title)


if __name__ == "__main__":
    main()

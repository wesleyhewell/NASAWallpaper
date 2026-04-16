#!/usr/bin/env python3
"""
NASA APOD Wallpaper Fetcher
Fetches NASA's Astronomy Picture of the Day and sets it as the desktop wallpaper.
Called by launchd at 6am daily, and on-demand by the menu bar app.

Usage: python nasa_wallpaper.py [--date YYYY-MM-DD]
"""

import argparse
import logging
import logging.handlers
import re
import subprocess
import sys
import urllib.parse
from datetime import date
from pathlib import Path

# Allow running from any directory
sys.path.insert(0, str(Path(__file__).parent))

import requests

from config import (
    IMAGES_DIR,
    LOGS_DIR,
    NASA_API_BASE,
    load_config,
    load_history,
    save_history,
)


def setup_logging():
    import os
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
    cfg = load_config()
    params = {
        "api_key": cfg["api_key"],
        "date": target_date.isoformat(),
        "hd": "True",
    }
    try:
        resp = requests.get(NASA_API_BASE, params=params, timeout=30)
        resp.raise_for_status()
    except requests.HTTPError as e:
        # Redact the URL so the API key doesn't appear in logs
        raise requests.HTTPError(
            f"HTTP {e.response.status_code} from NASA API for date {target_date.isoformat()}",
            response=e.response,
        ) from None
    return resp.json()


def extract_youtube_id(url: str) -> str | None:
    patterns = [
        r"youtu\.be/([^?&/]+)",
        r"youtube\.com/embed/([^?&/]+)",
        r"youtube\.com/watch\?v=([^&]+)",
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None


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
    import ipaddress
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


def validate_image(path: Path, min_dimension: int = 200) -> bool:
    """Use Pillow to verify the file is a real image and not a tiny placeholder."""
    try:
        from PIL import Image
        with Image.open(path) as img:
            w, h = img.size
            if w < min_dimension or h < min_dimension:
                logging.warning("Image too small (%dx%d) at %s", w, h, path)
                return False
        return True
    except Exception as e:
        logging.error("Image validation failed for %s: %s", path, e)
        return False


def get_display_resolutions() -> list[tuple[int, int]]:
    """Return the native pixel resolution of every connected display."""
    import subprocess, re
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
    from PIL import Image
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
    """Download the APOD image. Returns local Path on success, None on failure."""
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    if apod["media_type"] == "image":
        img_url = apod.get("hdurl") or apod["url"]
        ext = Path(urllib.parse.urlparse(img_url).path).suffix or ".jpg"
        dest = IMAGES_DIR / f"{target_date.isoformat()}{ext}"

        if dest.exists() and validate_image(dest):
            return dest

        if not download_file(img_url, dest):
            return None
        if not validate_image(dest):
            dest.unlink(missing_ok=True)
            return None
        log_image_quality(dest)
        return dest

    elif apod["media_type"] == "video":
        vid_id = extract_youtube_id(apod.get("url", ""))
        if not vid_id:
            logging.warning("Could not extract YouTube ID from: %s", apod.get("url"))
            return None

        dest = IMAGES_DIR / f"{target_date.isoformat()}.jpg"
        if dest.exists() and validate_image(dest):
            return dest

        # Try HD thumbnail first, fall back to medium quality
        for quality in ("maxresdefault", "mqdefault"):
            thumb_url = f"https://img.youtube.com/vi/{vid_id}/{quality}.jpg"
            if download_file(thumb_url, dest) and validate_image(dest):
                log_image_quality(dest)
                return dest
            dest.unlink(missing_ok=True)

        logging.warning("All YouTube thumbnails failed for video ID: %s", vid_id)
        return None

    else:
        logging.warning("Unknown media_type: %s", apod.get("media_type"))
        return None


def set_wallpaper(image_path: Path):
    """Set the wallpaper on all connected displays via AppleScript."""
    posix_path = str(image_path.resolve())
    # Sanitize for AppleScript string embedding: escape backslashes, quotes,
    # and strip control characters (newlines, null bytes) that would break the script
    safe_path = (
        posix_path
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "")
        .replace("\r", "")
        .replace("\0", "")
    )

    script = f"""
tell application "System Events"
    set picFile to POSIX file "{safe_path}"
    set desktopList to a reference to every desktop
    repeat with d in desktopList
        set picture of d to picFile
    end repeat
end tell
"""
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        logging.error("System Events osascript failed: %s", result.stderr.strip())
        # Fallback: Finder approach for primary display
        fallback = f'tell application "Finder" to set desktop picture to POSIX file "{safe_path}"'
        fb_result = subprocess.run(
            ["osascript", "-e", fallback],
            capture_output=True,
            text=True,
        )
        if fb_result.returncode != 0:
            logging.error("Finder fallback also failed: %s", fb_result.stderr.strip())
        else:
            logging.info("Wallpaper set via Finder fallback: %s", posix_path)
    else:
        logging.info("Wallpaper set on all displays: %s", posix_path)


def main():
    setup_logging()

    parser = argparse.ArgumentParser(description="Fetch NASA APOD and set as wallpaper")
    parser.add_argument("--date", default=None, help="Date to fetch (YYYY-MM-DD), defaults to today")
    args = parser.parse_args()

    target = date.fromisoformat(args.date) if args.date else date.today()
    date_str = target.isoformat()

    logging.info("Starting APOD fetch for %s", date_str)

    history = load_history()

    # Idempotency: if already downloaded and file exists, just re-set the wallpaper
    if date_str in history and Path(history[date_str]["path"]).exists():
        logging.info("Already have image for %s, re-applying wallpaper.", date_str)
        set_wallpaper(Path(history[date_str]["path"]))
        print(f"Wallpaper already set for {date_str}: {history[date_str].get('title', '')}")
        return

    try:
        apod = fetch_apod(target)
    except requests.HTTPError as e:
        logging.error("APOD API HTTP error: %s", e)
        sys.exit(1)
    except Exception as e:
        logging.error("APOD API error: %s", e)
        sys.exit(1)

    logging.info("APOD title: %s (media_type: %s)", apod.get("title"), apod.get("media_type"))

    img_path = get_image_for_apod(apod, target)
    if img_path is None:
        logging.warning(
            "No usable image for %s (media_type=%s). Skipping wallpaper update.",
            date_str,
            apod.get("media_type"),
        )
        # Exit 0: not a fatal error, don't trigger launchd retry loop
        sys.exit(0)

    history[date_str] = {
        "path": str(img_path),
        "title": apod.get("title", ""),
        "url": apod.get("url", ""),
        "hdurl": apod.get("hdurl", ""),
        "media_type": apod.get("media_type", ""),
        "explanation": apod.get("explanation", ""),
    }
    save_history(history)

    set_wallpaper(img_path)
    print(f"Wallpaper updated: {apod.get('title', date_str)}")
    logging.info("Done. Set wallpaper for %s: %s", date_str, apod.get("title"))


if __name__ == "__main__":
    main()

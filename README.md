# NASA APOD Wallpaper

Automatically sets your macOS desktop wallpaper to NASA's [Astronomy Picture of the Day](https://science.nasa.gov/apod/) every morning at 6am. A menu bar app lets you revert to yesterday's wallpaper or open the current photo's page with its description.

## Features

- **Daily wallpaper** — fetches and sets the APOD every day at 6am (fires on wake if the Mac was asleep)
- **All displays** — sets the wallpaper on every connected monitor simultaneously
- **Hotplug aware** — re-applies the current wallpaper when you connect or disconnect a display
- **Menu bar controls** — quick access to revert or browse without opening anything
- **Video days handled** — on days NASA posts a video, the still image NASA provides for it is used

## Requirements

- macOS 13 or later
- [Homebrew](https://brew.sh)
- uv: `brew install uv`

You don't need to install Python yourself. The installer has uv download its own copy of the Python version named in `.python-version`, which Homebrew upgrades can't remove.

## Installation

```bash
git clone <repo-url>
cd NASAWallpaper
./install.sh
```

The installer will:
1. Create a Python virtual environment
2. Install the pinned dependencies from `requirements.txt` (`rumps`, `requests`, `Pillow`, `pyobjc-framework-Cocoa`)
3. Register two background services via launchd
4. Fetch and set today's wallpaper immediately

### Where the pictures come from

The app reads NASA's APOD feed at `science.nasa.gov/wp-json/wp/v2/apod-basic`, which needs no API key. NASA moved APOD to science.nasa.gov in late 2026, and the old `api.nasa.gov/planetary/apod` API no longer works. An old `~/.nasa_wallpaper/config.json` is ignored and can be deleted.

## Menu Bar

After installation, a **NASA** entry appears in your menu bar. Click it to access:

| Action | What it does |
|---|---|
| **View Current APOD** | Opens the NASA page for the picture on your desktop now, with the full description |
| **Revert to Yesterday** | Switches back to yesterday's wallpaper |
| **Fetch Today Now** | Manually triggers a fetch without waiting for 6am |
| **Quit** | Closes the menu bar app until you start it again or log in |

When you use **Revert to Yesterday** or **Fetch Today Now**, you get a notification when the fetch finishes or fails. The 6am fetch runs without notifications; if a morning's picture didn't change, check `~/.nasa_wallpaper/logs/fetch.log`.

"Today" means the current date in US Eastern time, because that's when NASA publishes each picture. From timezones ahead of New York, you get the newest picture NASA has posted.

## Permissions

None. The app sets the wallpaper through macOS's own desktop-picture API, which doesn't need Automation permission.

The wallpaper is set on the current Space of each display. If you use several Spaces, the others keep their own wallpaper.

## Data

All runtime data is stored in `~/.nasa_wallpaper/` (outside this repo):

```
~/.nasa_wallpaper/
├── history.json     # Every APOD downloaded (path, title, description, page and image URLs, media type)
├── current          # Date of the APOD on the desktop now
├── images/          # Downloaded images, one per day
└── logs/            # fetch.log (rotated at 1 MB), plus fetch_out/err.log and menubar_out/err.log from launchd
```

Images accumulate at roughly 2–10 MB/day depending on the photo. Clean up old ones manually by deleting files from `~/.nasa_wallpaper/images/`.

## Starting and Stopping

To stop the menu bar app (removes it from the menu bar until you start it again; **Quit** in the menu does the same):
```bash
launchctl stop com.nasawallpaper.menubar
```

To start it again:
```bash
launchctl start com.nasawallpaper.menubar
```

To disable it entirely so it no longer starts at login:
```bash
launchctl unload ~/Library/LaunchAgents/com.nasawallpaper.menubar.plist
```

To re-enable it:
```bash
launchctl load ~/Library/LaunchAgents/com.nasawallpaper.menubar.plist
```

The same commands work for the 6am fetch job — replace `menubar` with `fetch`. To manually trigger a fetch at any time:
```bash
cd /path/to/NASAWallpaper && .venv/bin/python3 nasa_wallpaper.py
```

Add `--date YYYY-MM-DD` to set a specific day's picture.

## Updating Dependencies

`requirements.in` lists the packages the app uses directly. `requirements.txt` pins exact versions of those packages and of everything they depend on, so every install gets the same versions.

To move to the newest versions:
```bash
uv pip compile requirements.in -o requirements.txt --python-version "$(cat .python-version)" --upgrade
uv pip sync --python .venv/bin/python3 requirements.txt
launchctl stop com.nasawallpaper.menubar && launchctl start com.nasawallpaper.menubar
```

To upgrade one package only, use `--upgrade-package rumps` in place of `--upgrade`. To add a package, add it to `requirements.in` and run the same commands. Commit both files.

## Changing the Python Version

The Python version lives in one place: `.python-version`. To move to a new version, for example 3.15:

```bash
echo "3.15" > .python-version
uv pip compile requirements.in -o requirements.txt --python-version "$(cat .python-version)"
./install.sh
```

The installer rebuilds `.venv` on the new version and restarts the app. If it fails because a package doesn't support that version yet, put the old version back in `.python-version` and run the same commands again.

When nothing else uses the old version any more, remove it with `uv python uninstall <old version>`.

## Uninstalling

```bash
./uninstall.sh
```

This removes the launchd agents so the app stops running. Your downloaded images and history are kept at `~/.nasa_wallpaper/`. To remove those too:

```bash
rm -rf ~/.nasa_wallpaper
```

## Project Structure

```
NASAWallpaper/
├── config.py           # Shared paths, APOD feed address and date rules
├── history.py          # Download history and the current wallpaper's date
├── nasa_wallpaper.py   # APOD fetcher and wallpaper setter
├── menu_bar_app.py     # Persistent menu bar app (rumps)
├── .python-version     # The Python version the app runs on
├── requirements.in     # Direct Python dependencies (edit this one)
├── requirements.txt    # Pinned versions, generated from requirements.in
├── common.sh           # Data folder and launchd labels shared by the shell scripts
├── install.sh          # One-shot installer (also generates launchd plists)
└── uninstall.sh        # Cleanup script
```

The launchd `.plist` files are generated by `install.sh` and written directly to `~/Library/LaunchAgents/` — they are not stored in the repo since they contain absolute paths specific to each machine.

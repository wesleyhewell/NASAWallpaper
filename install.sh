#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=common.sh
source "$PROJECT_DIR/common.sh"

PYTHON_VERSION="$(cat "$PROJECT_DIR/.python-version")"  # To change Python, edit .python-version
VENV="$PROJECT_DIR/.venv"
VENV_PYTHON="$VENV/bin/python3"

echo "=== NASA APOD Wallpaper Installer ==="
echo

# --- 1. Verify requirements ---
MACOS_MAJOR="$(sw_vers -productVersion | cut -d. -f1)"
if [ "$MACOS_MAJOR" -lt 13 ]; then
    echo "ERROR: macOS 13 or later is required (this Mac has $(sw_vers -productVersion))."
    exit 1
fi

# Homebrew puts uv in /opt/homebrew on Apple silicon and /usr/local on Intel.
UV="$(command -v uv || true)"
for CANDIDATE in /opt/homebrew/bin/uv /usr/local/bin/uv; do
    if [ -z "$UV" ] && [ -x "$CANDIDATE" ]; then
        UV="$CANDIDATE"
    fi
done
if [ -z "$UV" ]; then
    echo "ERROR: uv not found."
    echo "Install with: brew install uv"
    exit 1
fi

# --- 2. Create virtual environment ---
# A uv-managed Python isn't removed when Homebrew upgrades its own Pythons,
# so the venv keeps working. uv downloads it on first use.
echo "Creating virtual environment with Python $PYTHON_VERSION..."
"$UV" venv --quiet --python "$PYTHON_VERSION" --managed-python --clear "$VENV"

echo "Installing Python dependencies from requirements.txt..."
"$UV" pip sync --quiet --python "$VENV_PYTHON" "$PROJECT_DIR/requirements.txt"

# rumps can only show notifications when an Info.plist with a bundle ID sits
# beside the Python binary. Start from a fresh file so PlistBuddy's Add can't
# fail on a key that's already there.
INFO_PLIST="$VENV/bin/Info.plist"
rm -f "$INFO_PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string $MENUBAR_LABEL" "$INFO_PLIST" >/dev/null

# --- 3. Create runtime data directories ---
mkdir -p "$DATA_DIR/images" "$DATA_DIR/logs"
echo "Data directory: $DATA_DIR"

# --- 4. Generate and install LaunchAgent plists ---
echo
echo "Installing LaunchAgents..."
mkdir -p "$LAUNCH_AGENTS"

generate_plist() {
    local LABEL="$1"
    local SCRIPT="$2"
    local RUN_AT_LOAD="$3"
    local SCHEDULE="$4"   # optional XML block for StartCalendarInterval
    local NAME="${LABEL##*.}"

    # No KeepAlive: launchd would relaunch the menu bar app after Quit or `launchctl stop`.
    # Output goes to *_out.log; fetch.log belongs to the fetcher's own rotating logger.
    cat <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>${VENV_PYTHON}</string>
        <string>${PROJECT_DIR}/${SCRIPT}</string>
    </array>
    ${SCHEDULE}
    <key>RunAtLoad</key>
    <${RUN_AT_LOAD}/>
    <key>LimitLoadToSessionType</key>
    <string>Aqua</string>
    <key>StandardOutPath</key>
    <string>${DATA_DIR}/logs/${NAME}_out.log</string>
    <key>StandardErrorPath</key>
    <string>${DATA_DIR}/logs/${NAME}_err.log</string>
</dict>
</plist>
EOF
}

FETCH_SCHEDULE="<key>StartCalendarInterval</key>
    <dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>0</integer></dict>"

generate_plist "$FETCH_LABEL"   "nasa_wallpaper.py" "false" "$FETCH_SCHEDULE" > "$(plist_path "$FETCH_LABEL")"
generate_plist "$MENUBAR_LABEL" "menu_bar_app.py"   "true"  ""                > "$(plist_path "$MENUBAR_LABEL")"

for LABEL in "${ALL_LABELS[@]}"; do
    DEST="$(plist_path "$LABEL")"
    launchctl unload "$DEST" 2>/dev/null || true
    launchctl load "$DEST"
    echo "  Loaded: ${LABEL}.plist"
done

# --- 5. First fetch — set today's wallpaper immediately ---
echo
echo "Fetching today's NASA APOD (this may take a moment)..."
if ! "$VENV_PYTHON" "$PROJECT_DIR/nasa_wallpaper.py"; then
    echo "WARNING: The first fetch failed. Details in $DATA_DIR/logs/fetch.log"
    echo "         The 6am job will try again tomorrow, or use Fetch Today Now in the menu bar."
fi

echo
echo "=== Installation complete! ==="
echo
echo "What was set up:"
echo "  - Wallpaper will update automatically every day at 6:00am"
echo "  - Menu bar app is running now and will start at every login"
echo "  - Downloaded images stored in: $DATA_DIR/images/"
echo "  - Logs available at: $DATA_DIR/logs/"
echo
echo "If you quit the menu bar app, start it again with:"
echo "  launchctl start $MENUBAR_LABEL"
echo
echo "To uninstall, run: $PROJECT_DIR/uninstall.sh"

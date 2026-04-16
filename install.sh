#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
DATA_DIR="$HOME/.nasa_wallpaper"
LAUNCH_AGENTS="$HOME/Library/LaunchAgents"
PYTHON="/opt/homebrew/opt/python@3.12/bin/python3.12"
UV="/opt/homebrew/bin/uv"

echo "=== NASA APOD Wallpaper Installer ==="
echo

# --- 1. Verify dependencies ---
if ! command -v "$PYTHON" &>/dev/null; then
    echo "ERROR: Python 3.12 not found at $PYTHON"
    echo "Install with: brew install python@3.12"
    exit 1
fi

if ! command -v "$UV" &>/dev/null; then
    echo "ERROR: uv not found."
    echo "Install with: brew install uv"
    exit 1
fi

# --- 2. Create virtual environment ---
echo "Creating virtual environment with Python 3.12..."
"$UV" venv --python "$PYTHON" --clear "$PROJECT_DIR/.venv"

echo "Installing Python dependencies (rumps, requests, Pillow)..."
"$UV" pip install --quiet --python "$PROJECT_DIR/.venv/bin/python3" rumps requests Pillow

# --- 3. Create runtime data directories ---
mkdir -p "$DATA_DIR/images" "$DATA_DIR/logs"
echo "Data directory: $DATA_DIR"

# --- 4. NASA API key setup ---
CONFIG_FILE="$DATA_DIR/config.json"
if [ ! -f "$CONFIG_FILE" ]; then
    echo
    echo "NASA API Key Setup"
    echo "  DEMO_KEY works for personal use (30 req/hour, 50/day)."
    echo "  Get a free unlimited key at: https://api.nasa.gov/"
    echo -n "Enter your NASA API key [DEMO_KEY]: "
    read -r API_KEY
    API_KEY="${API_KEY:-DEMO_KEY}"
    printf '{"api_key": "%s"}\n' "$API_KEY" > "$CONFIG_FILE"
    chmod 600 "$CONFIG_FILE"
    echo "API key saved to $CONFIG_FILE"
else
    echo "Config already exists at $CONFIG_FILE (skipping API key prompt)"
fi

# --- 5. Generate and install LaunchAgent plists ---
echo
echo "Installing LaunchAgents..."

generate_plist() {
    local LABEL="$1"
    local SCRIPT="$2"
    local RUN_AT_LOAD="$3"
    local KEEP_ALIVE="$4"
    local SCHEDULE="$5"   # optional XML block for StartCalendarInterval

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
        <string>${PROJECT_DIR}/.venv/bin/python3</string>
        <string>${PROJECT_DIR}/${SCRIPT}</string>
    </array>
    ${SCHEDULE}
    <key>RunAtLoad</key>
    <${RUN_AT_LOAD}/>
    <key>KeepAlive</key>
    <${KEEP_ALIVE}/>
    <key>LimitLoadToSessionType</key>
    <string>Aqua</string>
    <key>StandardOutPath</key>
    <string>${DATA_DIR}/logs/${LABEL##*.}.log</string>
    <key>StandardErrorPath</key>
    <string>${DATA_DIR}/logs/${LABEL##*.}_err.log</string>
</dict>
</plist>
EOF
}

FETCH_SCHEDULE="<key>StartCalendarInterval</key>
    <dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>0</integer></dict>
    <key>ThrottleInterval</key><integer>60</integer>"

generate_plist "com.nasawallpaper.fetch"   "nasa_wallpaper.py" "false" "false" "$FETCH_SCHEDULE" \
    > "$LAUNCH_AGENTS/com.nasawallpaper.fetch.plist"
generate_plist "com.nasawallpaper.menubar" "menu_bar_app.py"   "true"  "true"  "" \
    > "$LAUNCH_AGENTS/com.nasawallpaper.menubar.plist"

for LABEL in com.nasawallpaper.fetch com.nasawallpaper.menubar; do
    DEST="$LAUNCH_AGENTS/${LABEL}.plist"
    launchctl unload "$DEST" 2>/dev/null || true
    launchctl load "$DEST"
    echo "  Loaded: ${LABEL}.plist"
done

# --- 6. First fetch — set today's wallpaper immediately ---
echo
echo "Fetching today's NASA APOD (this may take a moment)..."
"$PROJECT_DIR/.venv/bin/python3" "$PROJECT_DIR/nasa_wallpaper.py"

echo
echo "=== Installation complete! ==="
echo
echo "What was set up:"
echo "  - Wallpaper will update automatically every day at 6:00am"
echo "  - Menu bar app will start at next login (or you can start it now)"
echo "  - Downloaded images stored in: $DATA_DIR/images/"
echo "  - Logs available at: $DATA_DIR/logs/"
echo
echo "To start the menu bar app now (without logging out):"
echo "  launchctl start com.wesleyhewell.nasawallpaper.menubar"
echo
echo "To uninstall, run: $PROJECT_DIR/uninstall.sh"

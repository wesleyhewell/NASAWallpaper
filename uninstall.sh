#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=common.sh
source "$PROJECT_DIR/common.sh"

echo "=== NASA APOD Wallpaper Uninstaller ==="
echo

for LABEL in "${ALL_LABELS[@]}"; do
    DEST="$(plist_path "$LABEL")"
    if [ -f "$DEST" ]; then
        launchctl unload "$DEST" 2>/dev/null || true
        rm -f "$DEST"
        echo "Removed: ${LABEL}.plist"
    else
        echo "Not found (already removed?): ${LABEL}.plist"
    fi
done

echo
echo "LaunchAgents removed. The app will no longer run at login or 6am."
echo
echo "Downloaded images and history are still at: $DATA_DIR/"
echo "To delete them: rm -rf $DATA_DIR"

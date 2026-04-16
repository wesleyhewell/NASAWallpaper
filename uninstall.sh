#!/usr/bin/env bash
set -euo pipefail

LAUNCH_AGENTS="$HOME/Library/LaunchAgents"

echo "=== NASA APOD Wallpaper Uninstaller ==="
echo

for PLIST in \
    com.nasawallpaper.fetch.plist \
    com.nasawallpaper.menubar.plist
do
    DEST="$LAUNCH_AGENTS/$PLIST"
    if [ -f "$DEST" ]; then
        launchctl unload "$DEST" 2>/dev/null || true
        rm -f "$DEST"
        echo "Removed: $PLIST"
    else
        echo "Not found (already removed?): $PLIST"
    fi
done

echo
echo "LaunchAgents removed. The app will no longer run at login or 6am."
echo
echo "Downloaded images and config are still at: $HOME/.nasa_wallpaper/"
echo "To delete them: rm -rf $HOME/.nasa_wallpaper"

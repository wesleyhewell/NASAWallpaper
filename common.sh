# Shared settings for install.sh and uninstall.sh. Sourced, not run.
# Keep DATA_DIR in step with BASE_DIR in config.py (Python can't read this file).

DATA_DIR="$HOME/.nasa_wallpaper"
LAUNCH_AGENTS="$HOME/Library/LaunchAgents"

FETCH_LABEL="com.nasawallpaper.fetch"
MENUBAR_LABEL="com.nasawallpaper.menubar"
ALL_LABELS=("$FETCH_LABEL" "$MENUBAR_LABEL")

plist_path() {
    echo "$LAUNCH_AGENTS/$1.plist"
}

#!/bin/bash
# Run on macOS with Command Line Tools. A fresh output keeps installed apps intact.
set -euo pipefail
cd "$(dirname "$0")"
dest="${1:-$PWD/../build}"
plugin="$PWD/../plugins/context-insights"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/codex-insights.XXXXXXXX")"
app="$tmp/Codex 上下文洞察.app"
out="$dest/$(basename "$app")"
if [[ -e "$out" || -L "$out" ]]; then echo "已存在 $out，请选择新的输出目录" >&2; exit 1; fi
mkdir -p "$dest" "$app/Contents/MacOS" "$app/Contents/Resources/scripts" "$app/Contents/Resources/ui"
cp Info.plist "$app/Contents/"
plutil -lint "$app/Contents/Info.plist"
cp "$plugin"/scripts/{insights,rollout}.py "$app/Contents/Resources/scripts/"
cp "$plugin"/ui/{index.html,style.css,app.js} "$app/Contents/Resources/ui/"
clang -fobjc-arc -O2 -Wall -mmacosx-version-min=12.0 -framework Cocoa Launcher.m -o "$app/Contents/MacOS/ContextInsights"
clang -fobjc-arc -O2 -framework Cocoa icon.m -o "$tmp/icon"
"$tmp/icon" "$tmp/AppIcon.iconset"
iconutil -c icns "$tmp/AppIcon.iconset" -o "$app/Contents/Resources/AppIcon.icns"
codesign --force --sign - --timestamp=none "$app"
codesign --verify --deep --strict "$app"
mv "$app" "$out"
printf '%s\n' "$out"

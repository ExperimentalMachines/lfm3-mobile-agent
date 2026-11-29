#!/bin/bash
# Download the selected F-Droid APKs (data/fdroid/apps250.tsv: pkg, file, sha256) into ~/fdroid_apks, sha256-checked.
mkdir -p ~/fdroid_apks; cd ~/fdroid_apks; ok=0; bad=0
while IFS=$'\t' read -r pkg file sha; do
  [ -f "$pkg.apk" ] && { ok=$((ok+1)); continue; }
  curl -s --max-time 120 -o "$pkg.tmp" "https://f-droid.org/repo/$file" || { bad=$((bad+1)); continue; }
  if [ "$(sha256sum "$pkg.tmp" 2>/dev/null | cut -c1-64 || shasum -a 256 "$pkg.tmp" | cut -c1-64)" = "$sha" ]; then mv "$pkg.tmp" "$pkg.apk"; ok=$((ok+1)); else rm -f "$pkg.tmp"; bad=$((bad+1)); fi
done < "$1"
echo "fdroid apks: $ok ok, $bad failed"

#!/bin/zsh
# Prepare AndroidLab's Mac (arm64) AVD for eval/androidlab/run_androidlab.py.
#
#   eval/androidlab/prepare_mac_avd.sh [zip] [out_dir]
#     zip      android-eval-avd.zip (5.6 GB; downloaded from AndroidLab's Google Drive link if missing)
#     out_dir  default third_party/androidlab_avd (gitignored)
#
# What it does, and why:
#   1. unzip without the __MACOSX metadata;
#   2. fill AndroidLab's path placeholders ([ANDROID_AVD_HOME], [ANDROID_SDK_HOME]), as its tools/modify_mobile_to_avd.py;
#   3. flatten the disks. The benchmark's start state exists only inside the qcow2 overlays' internal snapshot
#      `default_boot` (2024-07-23; its RAM state is in encryptionkey.img.qcow2). The current emulator (37.1) cannot load
#      that snapshot (other system image / emulator build) and, on a cold boot, replaces the overlays with empty
#      ones: the device then comes up wiped (no Bluecoins data, alarms, contacts...). So the snapshot's disk state is
#      written into the base images (userdata qcow2, encryption key and cache raw) and the overlays are removed; every
#      boot (-read-only -no-snapshot-load) then starts from exactly that state and never writes to it.
set -euo pipefail
ROOT=${0:A:h:h:h}
ZIP=${1:-$ROOT/third_party/androidlab_download/android-eval-avd.zip}
OUT=${2:-$ROOT/third_party/androidlab_avd}
SDK=${ANDROID_HOME:-/opt/homebrew/share/android-commandlinetools}
QIMG=$SDK/emulator/qemu-img
AVD=$OUT/Pixel_7_Pro_API_33.avd

if [[ ! -f $ZIP ]]; then
  mkdir -p ${ZIP:h}
  curl -L --fail -o $ZIP \
    "https://drive.usercontent.google.com/download?id=19FnCaEh6VzR99Za-pvUoR-60iNe8mgom&export=download&confirm=t"
fi
[[ -e $AVD ]] && { echo "$AVD exists; remove it first"; exit 1; }
mkdir -p $OUT
unzip -q $ZIP -x "__MACOSX/*" "*.DS_Store" -d $OUT

sed -i '' "s#\[ANDROID_AVD_HOME\]#${OUT}#g" $OUT/Pixel_7_Pro_API_33.ini
sed -i '' "s#\[ANDROID_AVD_HOME\]#${OUT}#g; s#\[ANDROID_SDK_HOME\]#${SDK}#g" $AVD/config.ini
sed -i '' "s#\[ANDROID_AVD_HOME\]/\.\./avd#${OUT}#g; s#\[ANDROID_AVD_HOME\]#${OUT}#g; s#\[ANDROID_SDK_HOME\]#${SDK}#g" \
  $AVD/hardware-qemu.ini

cd $AVD
$QIMG snapshot -l -U userdata-qemu.img.qcow2 | grep -q default_boot
$QIMG convert -U -l snapshot.name=default_boot -O qcow2 userdata-qemu.img.qcow2 userdata-flat.qcow2
$QIMG convert -U -l snapshot.name=default_boot -O raw encryptionkey.img.qcow2 encryptionkey-flat.img
$QIMG convert -U -l snapshot.name=default_boot -O raw cache.img.qcow2 cache-flat.img
mv userdata-flat.qcow2 userdata-qemu.img
mv encryptionkey-flat.img encryptionkey.img
mv cache-flat.img cache.img
rm -f userdata-qemu.img.qcow2 encryptionkey.img.qcow2 cache.img.qcow2 multiinstance.lock
mv snapshots/default_boot/screenshot.png $OUT/home_screenshot.png
rm -rf snapshots/default_boot
$QIMG info userdata-qemu.img | grep -E "virtual size|disk size"
echo "AVD ready: $AVD (boot with ANDROID_AVD_HOME=$OUT; see eval/androidlab/README.md)"

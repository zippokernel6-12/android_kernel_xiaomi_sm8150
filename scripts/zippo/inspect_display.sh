#!/system/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Run from the host with adb shell sh < scripts/zippo/inspect_display.sh
# Do not print raw boot arguments, input names or device identifiers.
set -f

panel=unknown
touch=unknown
conflict=no

record_panel() {
	case "${1%%:*}" in
		dsi_tianma_nt37700_amoled_cmd_display) found=NT37700 ;;
		dsi_smd639_amoled_fhd_cmd_display) found=SMD639 ;;
		*) found=unrecognized ;;
	esac
	if [ "$panel" != unknown ] && [ "$panel" != "$found" ]; then
		conflict=yes
	fi
	panel=$found
}

record_input() {
	case "$1" in
		fts_ts) found=FTS ;;
		synaptics_dsx) found=DSX ;;
		*) return ;;
	esac
	if [ "$touch" != unknown ] && [ "$touch" != "$found" ]; then
		conflict=yes
	fi
	touch=$found
}

param=/sys/module/msm_drm/parameters/dsi_display0
if [ -r "$param" ]; then
	value=$(cat "$param" 2>/dev/null) && [ -n "$value" ] && record_panel "$value"
fi
if [ -r /proc/cmdline ]; then
	for arg in $(cat /proc/cmdline 2>/dev/null); do
		case "$arg" in
			--) break ;;
			msm_drm.dsi_display0=*) record_panel "${arg#*=}" ;;
		esac
	done
fi
# Globbing is safe again after parsing the command line.
set +f
for file in /sys/class/input/input*/name; do
	[ -r "$file" ] || continue
	name=$(cat "$file" 2>/dev/null) && record_input "$name"
done

case "$panel/$touch" in
	NT37700/FTS|SMD639/DSX) result=consistent ;;
	NT37700/DSX|SMD639/FTS) result=conflict ;;
	*) result=incomplete ;;
esac
[ "$conflict" = yes ] && result=conflict
printf 'panel=%s input=%s result=%s\n' "$panel" "$touch" "$result"

#!/bin/sh
# Run with sh -s or sh -s -- --test-image over authenticated SSH.
# Only fixed labels and numeric headroom in KiB leave the unit.
set -u
case $# in
    0) test_image=0 ;;
    1) [ "$1" = --test-image ] || { echo 'STOP  Expected only --test-image'; exit 2; }
       test_image=1 ;;
    *) echo 'STOP  Expected only --test-image'; exit 2 ;;
esac
failed=0
check() {
    label=$1
    shift
    if "$@" >/dev/null 2>&1; then
        echo "PASS  $label"
    else
        echo "FAIL  $label"
        failed=1
    fi
}

board=$(cat /tmp/sysinfo/board_name 2>/dev/null)
if [ "$board" != 'wavlink,wl-wn570hn2b-v6' ]; then
    echo 'STOP  Expected HN2 Rev. B v6 board identity'
    exit 2
fi
echo 'PASS  V6 board identity'

# Reject a RAM overlay even if the root mount itself says overlayfs.
overlay_mtd=$(awk '$4 == "\"rootfs_data\"" { sub(/^mtd/, "", $1); sub(/:$/, "", $1); print $1 }' /proc/mtd 2>/dev/null)
mount_ok() {
    awk -v path="$1" -v fs="$2" -v mode="$3" -v part="$overlay_mtd" '
        $2 == path && $3 == fs && index("," $4 ",", "," mode ",") {
            if (path == "/overlay" && (part !~ /^[0-9]+$/ || $1 != ("/dev/mtdblock" part))) next
            if (path == "/" && $4 !~ /(^|,)upperdir=\/overlay\/upper(,|$)/) next
            ok=1
        }
        END { exit !ok }
    ' /proc/mounts
}
check 'SquashFS ROM' mount_ok /rom squashfs ro
check 'Writable JFFS2 on MTD' mount_ok /overlay jffs2 rw
check 'Root uses the flash overlay' mount_ok / overlay rw
check 'Firmware region size' grep -Eq '^mtd[0-9]+: 00720000 00010000 "firmware"$' /proc/mtd
check 'Overlay partition present' grep -q '"rootfs_data"' /proc/mtd

# Inspect the installed policy without sourcing upgrade scripts or running package tools.
installed() {
    path=$(command -v "$1") && [ -f "$path" ] && [ -x "$path" ]
}
platform_requires() {
    awk -v flag="$1" '
        /^[[:space:]]*#/ { next }
        index($0, flag "=") {
            if ($0 !~ ("^(export[[:space:]]+)?" flag "=1([[:space:]]+#.*)?[[:space:]]*$")) exit 1
            required++
        }
        $0 ~ ("unset[[:space:]]+" flag) { exit 1 }
        END { if (required != 1) exit 1 }
    ' /lib/upgrade/platform.sh
}
metadata_required() {
    platform_requires REQUIRE_IMAGE_METADATA || return 1
    # Recognize the OpenWrt fwtool rejection guard, not a comment or a log message.
    awk '
        { $1=$1 }
        /^\[ "\$REQUIRE_IMAGE_METADATA" = "?1"? \] && return 1( #.*)?$/ { reject=1 }
        END { exit !reject }
    ' /lib/upgrade/fwtool.sh
}
# Match the installed V6 guards without executing the validator. An invalid
# image can be forced; a broken image cannot. Reject duplicate guards too.
nonforceable_guard() {
    validator=/usr/libexec/validate_firmware_image
    [ -f "$validator" ] && [ -x "$validator" ] || return 1
    awk -v result="$1" '
        BEGIN { guard="[ \"$" result "\" -ne 0 ]" }
        { $1=$1; sub(/ #.*/, "") }
        index($0, guard) == 1 {
            if ($0 != guard " && notify_firmware_broken") exit 1
            found++
        }
        END { if (found != 1) exit 1 }
    ' "$validator"
}
firmware_trust_key() {
    for key in /etc/opkg/keys/????????????????; do
        case "${key##*/}" in *[!0-9a-fA-F]*) continue ;; esac
        [ ! -L "$key" ] && [ -f "$key" ] && [ -r "$key" ] && [ -s "$key" ] && return 0
    done
    return 1
}
apk_trust_key() {
    for key in /etc/apk/keys/*.pem; do
        [ -f "$key" ] && [ -s "$key" ] || continue
        awk '
            NR == 1 && /^-----BEGIN PUBLIC KEY-----$/ { next }
            NR > 1 && /^[A-Za-z0-9+\/]+=*$/ { body=1; next }
            body && /^-----END PUBLIC KEY-----$/ { valid=1; exit }
            { exit }
            END { exit !valid }
        ' "$key" && return 0
    done
    return 1
}
check 'sysupgrade installed' installed sysupgrade
check 'mtd installed' installed mtd
check 'fwtool installed' installed fwtool
check 'ucert installed' installed ucert
check 'usign installed' installed usign
check 'Platform requires image metadata' metadata_required
check 'Platform requires image signature' platform_requires REQUIRE_IMAGE_SIGNATURE
check 'Firmware signature failure cannot be forced' nonforceable_guard FWTOOL_SIGNATURE
check 'Firmware device mismatch cannot be forced' nonforceable_guard FWTOOL_DEVICE_MATCH
check 'Firmware trust key present' firmware_trust_key
check 'apk installed' installed apk
check 'APK public trust key present' apk_trust_key

# Compare six bytes locally. Never print factory data, addresses or credentials.
factory=$(awk '$4 == "\"Factory\"" && $2 == "00010000" { sub(/:$/, "", $1); print $1 }' /proc/mtd 2>/dev/null)
mac_matches() {
    case "$factory" in mtd[0-9]|mtd[0-9][0-9]) ;; *) return 1 ;; esac
    expected=$(hexdump -v -n 6 -s "$1" -e '5/1 "%02x:" 1/1 "%02x"' "/dev/${factory}ro") || return 1
    case "$expected" in ?[02468ace]:*) ;; *) return 1 ;; esac
    [ "${#expected}" -eq 17 ] && [ -n "$(echo "$expected" | tr -d '0:')" ] || return 1
    [ "$expected" = "$(cat "$2")" ]
}
check 'LAN MAC matches Factory' mac_matches 40 /sys/class/net/eth0/address
check 'Bridge MAC matches Factory' mac_matches 40 /sys/class/net/br-lan/address
check 'Radio MAC matches EEPROM' mac_matches 4 /sys/class/ieee80211/phy0/macaddress
check 'Ethernet carrier' grep -qx 1 /sys/class/net/eth0/carrier
ap_supported() {
    modes=$(iw phy phy0 info) || return 1
    printf '%s\n' "$modes" | grep -Eq '[[:space:]]AP$'
}
check 'Radio advertises AP mode' ap_supported

# A factory-default radio is disabled. Capability alone is not a running AP.
check_wifi() {
    if ! devices=$(iw dev 2>/dev/null); then
        echo 'FAIL  Wi-Fi interface query'
        failed=1
        return
    fi
    aps=$(printf '%s\n' "$devices" | awk '
        /^phy#/ { radio=($1 == "phy#0"); dev="" }
        $1 == "Interface" { dev=$2 }
        radio && $1 == "type" && $2 == "AP" {
            if (dev !~ /^[[:alnum:]_][[:alnum:]_.-]*$/) exit 1
            print dev
        }
    ') || { echo 'FAIL  Wi-Fi AP interface'; failed=1; return; }
    if [ -z "$aps" ]; then
        echo 'SKIP  No Wi-Fi AP on phy0; activity, bridge and association untested'
        return
    fi
    for ap in $aps; do
        check 'Wi-Fi AP active' grep -qx up "/sys/class/net/$ap/operstate"
        check 'Wi-Fi AP in br-lan' test -d "/sys/class/net/br-lan/brif/$ap"
        if ! stations=$(iw dev "$ap" station dump 2>/dev/null); then
            echo 'FAIL  Wi-Fi station query'
            failed=1
        elif printf '%s\n' "$stations" | awk '
            $1 == "Station" { station=1 }
            station && $1 == "associated:" && $2 == "yes" { found=1 }
            END { exit !found }
        '; then
            echo 'PASS  Wi-Fi client associated'
        else
            echo 'SKIP  No confirmed Wi-Fi client association'
        fi
    done
}
check_wifi
check 'IPv4 forwarding off' grep -qx 0 /proc/sys/net/ipv4/ip_forward
check 'IPv6 forwarding off' grep -qx 0 /proc/sys/net/ipv6/conf/all/forwarding

leds_off=$(uci -q get 'system.@system[0].leds_off' 2>/dev/null || true)
for led in ethernet wifi indicator-4 indicator-5 indicator-11; do
    brightness="/sys/class/leds/green:$led/brightness"
    check "LED registered: $led" test -r "$brightness"
    if [ "$leds_off" = 1 ]; then
        check "LED override reads zero: $led" grep -qx 0 "$brightness"
    fi
done
[ "$leds_off" = 1 ] || echo 'SKIP  Global LED override is not enabled'
# No resource thresholds: these are observations, not acceptance gates.
headroom() {
    case "$2" in
        ''|*[!0-9]*) echo "INFO  $1: unknown" ;;
        *) echo "INFO  $1: $2 KiB" ;;
    esac
}
headroom 'Memory available' "$(awk '$1 == "MemAvailable:" && $3 == "kB" { print $2; exit }' /proc/meminfo 2>/dev/null)"
headroom 'Overlay available' "$(df -k /overlay 2>/dev/null | awk 'NF >= 5 && $NF == "/overlay" { print $(NF-2); exit }')"

# Never accept a caller-supplied path, URL, symlink or additional upgrade flags.
image=/tmp/hn2b-test.bin
if [ "$test_image" = 0 ]; then
    echo 'SKIP  Image test not requested'
elif [ "$failed" != 0 ]; then
    echo 'SKIP  Image test blocked by failed checks'
elif [ -L "$image" ]; then
    echo 'FAIL  Image test requires a regular file, not a symlink'
    failed=1
elif [ ! -e "$image" ]; then
    echo 'SKIP  Test image not present'
elif [ ! -f "$image" ] || [ ! -r "$image" ] || [ ! -s "$image" ]; then
    echo 'FAIL  Image test requires a readable nonempty regular file'
    failed=1
else
    check 'sysupgrade -T image validation' sysupgrade -T "$image" </dev/null
fi

echo 'SKIP  Power LED wiring, physical light output, reboot, RF and VLAN isolation need separate tests'
exit "$failed"

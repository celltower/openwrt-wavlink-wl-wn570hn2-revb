#!/bin/sh
# Run over an authenticated SSH connection. Only fixed labels leave the unit.
set -u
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
if [ "$board" != 'wavlink,wl-wn570hn2b-v5' ]; then
    echo 'STOP  Expected HN2 Rev. B v5 board identity'
    exit 2
fi
echo 'PASS  V5 board identity'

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
    iw phy phy0 info | grep -Eq '[[:space:]]AP$'
}
check 'Radio advertises AP mode' ap_supported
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
echo 'SKIP  Power LED wiring, physical light output, reboot, RF and VLAN isolation need separate tests'
exit "$failed"

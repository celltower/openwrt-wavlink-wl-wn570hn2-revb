# Installation — WAVLINK WL-WN570HN2 Rev. B

[Overview](README.md) · [Hardware tests](TESTING.md) · [Build from source](BUILD.md)

**Experimental, not approved for deployment.** For the AERIAL HS3 Rev. B with the M70HN2B layout only. This is not a sysupgrade file or a file for the vendor web updater. Do not upload it until there is a verified device-specific backup, a recovery plan, and approval to risk a failed boot. OEM restoration is untested. A failed flash may require serial access or a programmer.

## Choose the right file

| Origin | Filename |
|---|---|
| GitHub pre-release `v5-rc1` | `wavlink-wl-wn570hn2-revb-openwrt-25.12.7-v5-squashfs-candidate.bin` |
| Local OpenWrt build | `openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v5-squashfs-recovery.bin` |

The published candidate uses a shorter release name. Verify it against the release checksum. For a build you made yourself, use your own generated checksum instead. No ZIP, manifest, checksum or backup is a firmware image.

## What changes from v4

The earlier initramfs image itself was present in flash on the test unit. Its settings, password and keys, however, lived in RAM. The new candidate instead uses a Linux uImage followed by SquashFS and an OpenWrt JFFS2 overlay. Linux may now write inside the firmware region. This is **not** a RAM-only preview. Whether this bootloader preserves the appended root filesystem and whether the flash accepts writes still require hardware testing.

| Region | Start | End (exclusive) | Intended access |
|---|---|---|---|
| Bootloader | 0x000000 | 0x030000 | read-only |
| Config | 0x030000 | 0x040000 | read-only, not the OpenWrt overlay |
| Factory | 0x040000 | 0x050000 | read-only |
| Firmware | 0x050000 | 0x770000 | kernel, SquashFS, writable rootfs_data |
| Vendor | 0x770000 | 0x7f0000 | read-only |
| HW | 0x7f0000 | 0x800000 | read-only |

These are Linux boundaries, not safeguards against bootloader writes. Do not use the HA1 layout. No v4 settings are migrated automatically. Ethernet reads the six-byte LAN MAC from each unit's own Factory + 0x28 via NVMEM. The WLAN EEPROM starts at Factory + 0; the test unit's radio address was at +0x04. No fixed device MAC is supplied.

## Experimental U-Boot web recovery path

The regular OEM updater rejected the early image. The steps below describe the route used to boot the earlier wired test build. They do not establish that v5 is safe on every unit. Never upload a whole-chip backup, a partition dump or a ZIP.

1. Confirm the label and board revision, verify that a matching OEM recovery method and a private backup are available, and verify your exact candidate against its own `SHA256SUMS`. If you cannot tolerate a failed boot, stop.
2. Use the specified power supply. On a PoE injector connect the computer only to the non-powered LAN/data port. Use a direct, isolated Ethernet link with the static address below. Disconnect other uplinks; do not bridge Wi-Fi to Ethernet.
3. Starting from power off, hold Reset while applying power and release when recovery starts. Timing is not verified for all units. Visit `http://192.168.10.1/` and confirm the simple **Update Device Firmware** form. Stop if you see the vendor dashboard, LuCI or a redirect to another host.
4. Only for a deliberate hardware test, select the verified Rev. B `.bin` from the table above. Upload once and allow the device to reset automatically. Keep power connected. Neither the LEDs nor an upload confirmation prove the write has completed.
5. After automatic restart use the checks below and [record acceptance results](TESTING.md). If there is no response, check the wired route and link first. Do not retry blindly, manually erase flash or assume that a missing ping means it is safe to cut power.

## Isolated hardware acceptance test

1. Keep one computer directly connected over Ethernet, no sharing, bridging or uplink. Use `192.168.10.10/24` with no gateway or DNS. Leave Wi-Fi on the AP disabled. The initial login is `root` with an empty password at `https://192.168.10.1/` or `ssh root@192.168.10.1`. Set a unique password immediately. Never connect this test unit to a production network.
2. Wait for first-boot formatting to complete. Check the commands below. Expect a SquashFS `/rom`, JFFS2 `/overlay`, an overlay root and `rootfs_data` within the firmware region. An overlay backed by tmpfs is a **failure**, even if saving in LuCI works. Stop on flash errors or a missing partition. Never erase anything manually to force a mount.
3. Compare `eth0` and `br-lan` with the device's OEM **LAN** MAC, not the printed WLAN address. Verify there is no random Ethernet MAC warning. Do not share identifiers, backup files or flash contents.
4. After confirming persistent mounts, save a harmless test hostname via LuCI and change the LED setting. Confirm password login in a second session. After a controlled reboot, check both values, host key, password, MAC and mounts. Repeat after a clean shutdown and cold start. A reset or lost password means persistence failed. Keep the device isolated.
5. VLAN separation, actual LED behavior, radio calibration, regulatory configuration, secured client connectivity and stability are separate acceptance tests. No DHCP server or ready-made VLAN isolation is provided. Do not enable an unencrypted SSID.

```sh
ubus call system board
cat /proc/mtd
cat /proc/mounts
df -h / /rom /overlay /etc/config
dmesg | grep -Ei 'spi|nor|mtd|squashfs|jffs2|overlay|random MAC|error|fail'
logread | grep -Ei 'mount_root|overlay|jffs2'
ip link show eth0
ip link show br-lan
iw dev
```

Sources: [OpenWrt](https://github.com/openwrt/openwrt/tree/9b2171e9c4934faed2e074f9075c26686b55b505), [LuCI](https://github.com/openwrt/luci/tree/4574ce50db23612dffab7edd4ea2c3ac4bdc72c6), [packages](https://github.com/openwrt/packages/tree/68f46d5b72031fee03fb43cce1ec09899c4e7dc2).

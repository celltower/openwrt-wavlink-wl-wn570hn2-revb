# OpenWrt for the WAVLINK WL-WN570HN2 Rev. B

An unofficial build for the **AERIAL HS3** with the **M70HN2B** flash layout. It turns the unit into a 2.4 GHz access point with an Ethernet uplink, a web interface (LuCI) and SSH. It is not a router or an official OpenWrt image.

[Download v6](https://github.com/celltower/openwrt-wavlink-wl-wn570hn2-revb/releases/tag/v6) · [Installation](INSTALL.md) · [Hardware tests](TESTING.md) · [Build from source](BUILD.md)

**v6: Hardware tested – working.** The owner of one WL-WN570HN2 Rev. B (M70HN2B) confirmed that v6 boots and works as an access point. See [test results](#what-has-been-tested) for details.

> [!WARNING]
> **Rev. B only.** There is no verified way back to the original firmware. If you cannot recover a failed flash, do not install this build.

## Is this the right device?

Check the model **and** revision on the label. The test unit was marked `WL-WN570HN2 Rev. B` and originally ran `M70HN2B_V230718`. The product name or case alone is not enough. Stop if your unit is an HA1, HA2, another HN2 revision or has an unknown flash layout.

## Flash instructions

You do not need to compile anything. Read the [installation guide](INSTALL.md) before powering down the device. It covers backups, SHA-256 verification, wiring, the Reset button and first login.

| Starting point | File ending | Where to use it |
|---|---|---|
| Original firmware or v5 | `-squashfs-recovery.bin` | U-Boot **Update Device Firmware** page only. Expect to lose settings. |
| Verified v6 installation | `-squashfs-sysupgrade.bin` | A later compatible update signed by the same key. Check it in LuCI first. |
| Development | `-initramfs-kernel.bin` | RAM-based diagnostics. Do not upload it to either web updater. |

**Never use LuCI or the command line to upgrade from v5.** It lacks the program that writes the new firmware. Never force an update or use the vendor dashboard.

### First connection

| Setting | Default |
|---|---|
| Test computer | Ethernet `192.168.10.10`, mask `255.255.255.0`, no gateway or DNS |
| Access point | [LuCI over HTTPS](https://192.168.10.1/) or `ssh root@192.168.10.1` |
| First login | User `root`, empty password. Set a unique password immediately on the isolated link. |
| Wi-Fi | Off until configured. Keep Ethernet connected while testing. |
| Network | One LAN bridge. No DHCP server, routing, Internet uplink or VLAN isolation by default. |

A wireless client can connect without getting an IP address. On the isolated test network, give it an unused static address in the same subnet. Test access to LuCI, not an Internet site. See [Wi-Fi and network tests](TESTING.md#4-test-wi-fi-vlans-and-backups).

## What has been tested?

| Evidence | Result |
|---|---|
| v6, one physical unit | The owner reported successful testing on a Rev. B unit originally running `M70HN2B_V230718`. The report covers overall operation, not individual checklist results. |
| v6, offline | Image layout, protected partitions, firmware signature and four APK indexes passed verification. The checker passed 30 simulated tests. |
| v6, emulated MIPS programs | `sysupgrade -T` accepted the signed image and rejected seven invalid cases. Backup and restore recovered simulated settings. No flash was written. |
| Earlier build, one physical unit | An initramfs image booted. Ethernet, LuCI and SSH worked. A tester could turn off five indicators, but not the power LED. |

The [test checklist](TESTING.md) explains how to distinguish a pass from a skipped or blocked test. If you [report results](https://github.com/celltower/openwrt-wavlink-wl-wn570hn2-revb/issues), include the revision, original firmware version, image hash, steps and outcome. Leave out serial numbers, MAC addresses, SSIDs, credentials, raw logs, backups and flash dumps.

## Hardware specification

| Component | Rev. B details |
|---|---|
| Platform | MediaTek MT7628AN, 580 MHz · `ramips/mt76x8` |
| Memory | 64 MiB RAM class, 8 MiB SPI NOR flash, 64 KiB erase blocks. Chip markings not confirmed. |
| Firmware | OpenWrt 25.12.7, Linux 6.12.122. [Flash layout](INSTALL.md#flash-layout): 7,296 KiB for firmware, including 2,560 KiB for settings before filesystem overhead. |
| Ethernet | One 10/100 port, integrated switch using `swconfig`. 100 Mbit/s full duplex observed. |
| Wi-Fi | Integrated 2.4 GHz 802.11b/g/n radio, `mt76` driver. No 5 GHz. Antenna chain count not verified. |
| Controls | Reset button for U-Boot recovery. Ethernet, Wi-Fi and three additional indicators. Power LED wiring unknown. |
| Power and serial | Use the matching injector and supply. Voltage, current, UART location, pinout and baud rate have not been independently confirmed. |

## MAC address layout

The read-only `Factory` partition starts at `0x040000`. These offsets were checked on one unit. Each AP uses its own factory data, not a shared address.

| Interface | Offset from `Factory` | Purpose |
|---|---|---|
| LAN | `+0x28` | Six bytes read by Ethernet through NVMEM. Check `eth0` and `br-lan`. |
| WAN | `+0x2e` | Original firmware reference only. This build has no routed WAN. |
| 2.4 GHz | `+0x04` | Address inside the radio EEPROM, which starts at `+0x00`. |

## Repository guide

| If you want to… | Start here |
|---|---|
| Install the firmware | [Installation guide](INSTALL.md) and [release downloads](https://github.com/celltower/openwrt-wavlink-wl-wn570hn2-revb/releases/latest) |
| Check a device or run the offline tests | [Testing guide](TESTING.md) and [tests/](tests/) |
| Inspect the hardware definitions | [device/](device/) — base configuration, device tree and LED definitions |
| Build and verify an image | [Build guide](BUILD.md) and [scripts/](scripts/) |

## Sources and community

[Rev. B discussion on the OpenWrt Forum](https://forum.openwrt.org/t/support-for-wavlink-n300-wl-wn570hn2/29793/17) · [Build guide and source downloads](BUILD.md)

This community project is independent of WAVLINK and OpenWrt. Components retain their respective licenses. The toolkit contains this project's build files, not all upstream sources. See the release for the source archive and third-party notices. Do not flash archives, manifests or checksum files.

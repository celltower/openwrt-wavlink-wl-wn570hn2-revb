# OpenWrt for the WAVLINK WL-WN570HN2 Rev. B (AERIAL HS3)

Unofficial, experimental **M70HN2B** access-point port for OpenWrt 25.12.7 (`ramips/mt76x8`). This repository contains build inputs and validation tools, not a supported OpenWrt release. No ready-to-install binary is distributed here.

**Check the printed revision.** Do not use this profile for the HA1, HA2 or another HN2 revision. The firmware region on this layout is only 7,296 KiB. A wrong image or interrupted flash may require serial access or a programmer. There is no verified OEM rollback or sysupgrade path.

| Area | Evidence and limitations |
|---|---|
| Hardware | MT7628AN, 8 MiB SPI NOR, 64 MiB RAM class, 100 Mbit/s Ethernet, 2.4 GHz only. Tested on one Rev. B unit originally running `M70HN2B_V230718`. |
| Management | LuCI over HTTPS and Dropbear. The earlier RAM build booted and accepted SSH. Start on an isolated cable; set a password before enabling any radio. |
| Storage | V5 replaces the earlier RAM root with SquashFS and an intended JFFS2 overlay. Image layout verified offline; a read-write flash mount and persistence across cold boots still need independent confirmation. |
| Network | One Ethernet bridge, no DHCP server, forwarding disabled by default. Kernel 802.1Q support is not a configured trunk or a guarantee of VLAN isolation. |
| Hardware addresses | V5 reads the LAN MAC from Factory + `0x28`; the WLAN EEPROM starts at Factory + `0x00`. No personal MACs or per-device keys belong in these sources. |
| LEDs | The global LuCI switch was reported to turn off all indicators except power. The OEM LED script uses GPIOs 43, 44, 4, 5 and 11. The power circuit has not been identified. Do not copy GPIO 37 from a different model. |

## Start here

1. [Build and verify](BUILD.md) from pinned OpenWrt and feed revisions.
2. [Read the storage layout and installation limits](INSTALL.md) before considering a hardware test.
3. [Run the acceptance checklist](TESTING.md) to distinguish working features from untested ones.

In LuCI use **System → LED Configuration → Turn off all controllable LEDs → Save & Apply**. This overrides LED actions. It cannot cover unregistered indicators or the bootloader stage. The three extra outputs are configurable, not automatic signal bars.

## Sharing results

Report the hardware revision, OEM firmware version, build revision, test steps and redacted results. Never attach backups, flash dumps, key files, full system logs, serial numbers, MACs, SSIDs, private addresses or identifying photos. Run `python3 check-source.py` before sharing sources and review the exact diff manually. The check is not a guarantee of anonymity.

This is not affiliated with OpenWrt or WAVLINK. Upstream components retain their own licenses. Before redistributing any binary, review all applicable notices and corresponding source obligations; this build recipe alone is not a complete source distribution.

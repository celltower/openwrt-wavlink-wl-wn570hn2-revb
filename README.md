# WAVLINK WL-WN570HN2 Rev. B (AERIAL HS3)

Unofficial OpenWrt port for the **M70HN2B** hardware revision. This project targets a wired access point with a 2.4 GHz radio, LuCI and SSH. It is not an official OpenWrt image or a general-purpose router configuration.

**[Installation](INSTALL.md) · [Hardware tests](TESTING.md) · [Build from source](BUILD.md) · [OpenWrt discussion](https://forum.openwrt.org/t/support-for-wavlink-n300-wl-wn570hn2/29793/17)**

> [!WARNING]
> Experimental recovery image for **WL-WN570HN2 Rev. B only**. Never substitute an HA1, HA2 or another HN2 revision. Do not use LuCI's firmware upgrade page, `sysupgrade`, `mtd` or the OEM updater. Stock recovery is unverified. A failed flash may require serial access or a programmer.

## Download and verify

In GitHub **Releases**, choose `v5-rc1` and download the `.bin` and `SHA256SUMS` into the same directory. The optional `hn2b-v5-rc1-toolkit.zip` contains the build inputs, these guides and the read-only SSH checker. **Do not flash the ZIP.**

| Image | `wavlink-wl-wn570hn2-revb-openwrt-25.12.7-v5-squashfs-candidate.bin` |
|---|---|
| Build | OpenWrt 25.12.7 · Linux 6.12.122 · `ramips/mt76x8` |
| Format | U-Boot web recovery candidate · uImage + SquashFS |
| Size | 4,718,596 bytes |
| SHA-256 | `3ba5f71475710891df916557706ba13396481b1f9b028886e09b7dfcfd356eac` |

Run `shasum -a 256 -c SHA256SUMS` on macOS or `sha256sum -c SHA256SUMS` on Linux. Stop if the check fails. A matching checksum confirms the file, not compatibility with your hardware.

## Hardware specification

| Component | Rev. B observations |
|---|---|
| Product label | WAVLINK WL-WN570HN2 Rev. B, AERIAL HS3 |
| OEM firmware on the test unit | `M70HN2B_V230718` |
| SoC and RAM | MediaTek MT7628AN, 580 MHz · 64 MiB RAM class |
| Storage | 8 MiB SPI NOR · 64 KiB erase blocks · **7,296 KiB firmware partition** |
| Ethernet | One 10/100 port · integrated switch using `swconfig` · 100 Mbit/s full duplex observed |
| Wireless | Integrated 2.4 GHz 802.11b/g/n · `mt76` · no 5 GHz radio |
| Indicators | Ethernet, Wi-Fi and three configurable indicators. Power remains lit in the reported test. |
| Reset and power | Reset used to enter recovery. Use the specified injector and supply; electrical ratings and UART pinout not independently verified. |

## Flash instructions

Read [the full recovery procedure and partition map](INSTALL.md) **before powering down**. A backup is not a tested recovery path. Keep the device off shared networks throughout the test.

1. Confirm the label, verify the image and keep a private device-specific backup. Use an isolated Ethernet cable. Set the computer to `192.168.10.10/24`, with no Ethernet gateway or DNS. The AP does not provide DHCP.
2. From power off, hold Reset while applying power. Open `http://192.168.10.1/` and confirm the U-Boot **Update Device Firmware** form. Stop if you see LuCI or the vendor dashboard.
3. For an intentional hardware test, upload only the verified Rev. B `.bin` once. Do not interrupt power. Wait for automatic restart; an upload confirmation alone is not a successful boot.
4. Open `https://192.168.10.1/` or use `ssh root@192.168.10.1`. Initially use `root` with an empty password. Set a unique password immediately, keep Wi-Fi disabled and [verify the storage mounts](TESTING.md) before relying on saved settings.

## What works and what still needs testing

| Area | Evidence |
|---|---|
| Boot and management | An earlier initramfs build booted on one Rev. B unit and accepted SSH. Ethernet, the LuCI login page and the LED controls were reachable again in later checks. The running revision could not be authenticated in the latest session. |
| Persistent settings | The v5 image contains SquashFS, an overlay marker and the JFFS2 boot tools. The expected raw overlay area is 2,688 KiB. A writable mount and persistence after reboot and cold start are **not yet confirmed**. |
| LEDs | **System → LED Configuration → Turn off all controllable LEDs** switches off the five visible non-power indicators according to the tester. Power wiring is unknown. The three extra outputs are not automatic signal bars. |
| Networking | One Ethernet bridge, forwarding disabled by default, no DHCP server. 802.1Q support is compiled in; no trunk or SSID isolation is configured. VLAN isolation, secured Wi-Fi and sustained traffic still need testing. |
| Updates | No supported sysupgrade image or verified OEM rollback. The initramfs build does not preserve settings or migrate them to v5. |

## MAC address layout

Offsets are relative to the read-only `Factory` partition at `0x040000`. They were checked against one unit. No unit-specific address is embedded in the image.

| Interface | Source | Use |
|---|---|---|
| LAN | `Factory + 0x28`, 6 bytes | Ethernet NVMEM cell; verify `eth0` and `br-lan` on hardware |
| WAN | `Factory + 0x2e`, 6 bytes | OEM reference only; no routed WAN in this profile |
| 2.4 GHz | `Factory + 0x04`, within the EEPROM at `+0x00` | Radio address matched the original test unit on the earlier build |

## Contributing test results

Report the label revision, OEM version, image hash, steps and redacted pass/fail results. Never post raw flash, backups, logs, serial numbers, MACs, SSIDs, private keys or identifying photos. Before sharing source changes, run `python3 -B check-source.py` and review the diff manually.

This community project is independent of WAVLINK and OpenWrt. Upstream components retain their respective licenses. The toolkit is a build recipe, not a complete corresponding-source distribution. Review license and source obligations before redistributing firmware.

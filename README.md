# WAVLINK WL-WN570HN2 Rev. B (AERIAL HS3)

Unofficial OpenWrt port for the **M70HN2B** hardware revision. This project targets a wired access point with a 2.4 GHz radio, LuCI and SSH. It is not an official OpenWrt image or a general-purpose router configuration.

**[Installation](INSTALL.md) · [Hardware tests](TESTING.md) · [Build from source](BUILD.md) · [OpenWrt discussion](https://forum.openwrt.org/t/support-for-wavlink-n300-wl-wn570hn2/29793/17)**

> [!WARNING]
> Experimental **WL-WN570HN2 Rev. B only**. No HA1, HA2 or other HN2 revision. **Never upgrade from v5 through LuCI or the CLI.** Its running system lacks the flash writer. Do not force compatibility checks, run raw `mtd` commands or use the OEM updater. OEM rollback is unverified. A failed flash may require serial access or a programmer.

## Download and verify

[Download v6](https://github.com/celltower/openwrt-wavlink-wl-wn570hn2-revb/releases/tag/v6) · OpenWrt 25.12.7 · Linux 6.12.122 · `ramips/mt76x8`

This is an experimental release. **v6 has not yet been boot-tested on the device.** You do not need to build it yourself. Read [INSTALL.md](INSTALL.md) before selecting a file. Download the matching image and `SHA256SUMS`. The optional `hn2b-v6-toolkit.zip` contains the guides, build inputs and tests, not firmware.

| File suffix | Intended use |
|---|---|
| `-squashfs-recovery.bin` | U-Boot web recovery only. First install or migration from v5; expect to lose settings. |
| `-squashfs-sysupgrade.bin` | Only on an already verified v6-compatible installation trusting the same signer. Not for U-Boot. |
| `-initramfs-kernel.bin` | Development only. Separate RAM board ID and read-only Linux partitions. Not for either web updater. |

For the recovery image alone, run the following in the download directory on macOS (on Linux, replace `shasum -a 256` with `sha256sum`). For another file, select its exact name instead. Require an explicit `OK` for the file you intend to use. A matching checksum confirms file integrity, not hardware compatibility.

```sh
grep -F '  openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v6-squashfs-recovery.bin' SHA256SUMS | shasum -a 256 -c -
```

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
3. For an intentional hardware test, upload only the verified Rev. B `-squashfs-recovery.bin` once. Do not interrupt power. Wait for automatic restart; an upload confirmation alone is not a successful boot.
4. Open `https://192.168.10.1/` or use `ssh root@192.168.10.1`. Initially use `root` with an empty password. Set a unique password immediately, keep Wi-Fi disabled and [verify the storage mounts](TESTING.md) before relying on saved settings.

## What works and what still needs testing

| Area | Evidence |
|---|---|
| Boot and management | An earlier initramfs build booted on one Rev. B unit and accepted SSH. Ethernet, the LuCI login page and the LED controls were reachable again in later checks. The running revision could not be authenticated in the latest session. |
| Persistent settings | The initial v6 candidate has 2,560 KiB raw overlay capacity before JFFS2 overhead. A writable mount and persistence after reboot and cold start are **not yet confirmed**. |
| LEDs | **System → LED Configuration → Turn off all controllable LEDs** switches off the five visible non-power indicators according to the tester. Power wiring is unknown. The three extra outputs are not automatic signal bars. |
| Networking | One Ethernet bridge, forwarding disabled by default, no DHCP server. 802.1Q support is compiled in; no trunk or SSID isolation is configured. VLAN isolation, secured Wi-Fi and sustained traffic still need testing. |
| Updates | The v6 candidate passed offline signature, MIPS `sysupgrade -T` and synthetic backup/restore checks. No real v6 upgrade, settings migration or OEM rollback has been confirmed. |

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

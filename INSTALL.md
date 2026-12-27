# Install OpenWrt on the WAVLINK WL-WN570HN2 Rev. B

[Overview](README.md) · [Hardware tests](TESTING.md) · [Build from source](BUILD.md)

The owner of one Rev. B unit confirmed that v6 boots and works as an access point. These instructions describe that unit's U-Boot recovery page.

> [!WARNING]
> **Check the hardware revision before flashing.** A failed flash may require serial access or a flash programmer. Returning to the original firmware has not been verified.

Already running a verified v6 build? Skip to [later updates](#later-updates-from-v6). For a first installation or a move from v5, start here.

## 1. Check the device and prepare a backup

- **Label:** `WL-WN570HN2 Rev. B` (AERIAL HS3), M70HN2B layout. The test unit originally ran `M70HN2B_V230718`. If you cannot confirm the revision and [flash layout](#flash-layout), stop. Do not substitute an HA1, HA2 or another HN2 image.
- **Recovery:** Have a verified backup for this exact device and a recovery plan you can carry out. The U-Boot form is not a guarantee of recovery. Do not proceed if you need a guaranteed way back to stock.
- **Settings:** Save a private configuration backup before migrating. A settings archive is not a full device backup. It may contain passwords and private keys. Expect to reconfigure v6 manually; do not restore an entire older release archive over it.

## 2. Download and verify the recovery image

From the [v6 release](https://github.com/celltower/openwrt-wavlink-wl-wn570hn2-revb/releases/tag/v6), download `SHA256SUMS` and this file into the same folder:

```text
openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v6-squashfs-recovery.bin
```

Open a terminal in that folder. Choose **one** command for your computer.

### macOS

```sh
grep -F '  openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v6-squashfs-recovery.bin' SHA256SUMS | shasum -a 256 -c -
```

### Linux

```sh
grep -F '  openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v6-squashfs-recovery.bin' SHA256SUMS | sha256sum -c -
```

### Windows PowerShell

```powershell
Get-FileHash -Algorithm SHA256 .\openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v6-squashfs-recovery.bin | Format-List Hash
```

On macOS or Linux, require `OK` next to the exact filename. On Windows, compare all 64 characters with the recovery line in `SHA256SUMS` (case does not matter). **Stop on any mismatch, error or missing result.** A checksum checks the download, not your hardware. The recovery image does not carry a sysupgrade signature.

## 3. Connect one computer by Ethernet

1. Keep the AP off your normal network. Use a matching power supply and injector. Connect the computer only to the **unpowered LAN/data port** of the injector. The powered PoE port goes to the AP.
2. Set the computer's Ethernet adapter to `192.168.10.10` with subnet mask `255.255.255.0` (`/24`). Leave gateway and DNS blank. The AP does not assign addresses.
3. Turn off Internet sharing and bridging. The computer can keep its own Wi-Fi for Internet access if that network does not also use the test subnet. Make sure `192.168.10.1` goes through the cable.

## 4. Use the U-Boot recovery page

**Do not use the vendor dashboard or LuCI.** The vendor updater rejected an earlier image. The running v5 system lacks the flash writer, even if its web interface offers an upgrade button.

1. With the AP powered off, hold **Reset** while applying power. Release it when recovery starts. Exact timing may vary.
2. Open `http://192.168.10.1/`. Look for the simple U-Boot form titled **Update Device Firmware**. Stop if you see LuCI, a vendor dashboard or a redirect to another host.
3. Select only the verified `-squashfs-recovery.bin` from step 2. Upload it once. Never upload a sysupgrade image, initramfs kernel, archive, partition dump or full-chip backup here.
4. Keep power and Ethernet connected. Wait for the automatic restart. An upload confirmation, LED change or missing ping does **not** mean the write is finished. Do not interrupt power or retry blindly.
5. After the restart, open `https://192.168.10.1/`. If it does not respond, check the wired link, static address and route. Do not erase partitions or assume another flash will fix it.

## 5. Secure the first login and check storage

1. Log in to LuCI as `root` with an empty password on the isolated cable. Set a unique password immediately under **System → Administration**. Leave the AP's Wi-Fi disabled.
2. Wait for initial formatting to finish. Verify the SSH host key before signing in with `ssh root@192.168.10.1`. If a stored key differs, verify the device before changing the trusted key.
3. Run the [read-only checks](TESTING.md#2-run-the-read-only-checks). Expect a read-only SquashFS `/rom` and a writable JFFS2 `/overlay` on `rootfs_data`. If `/overlay` uses `tmpfs`, settings live in RAM. Stop on flash errors or missing partitions.
4. Follow the [restart tests](TESTING.md#3-prove-that-settings-survive-a-restart) before relying on saved settings. Verify the password, SSH host key, hostname, LAN address and LED preference after both a reboot and a cold start.

No Internet or DHCP is expected in this setup. Keep management access over Ethernet. For a [secured Wi-Fi test](TESTING.md#4-test-wi-fi-vlans-and-backups), use a second client with a static address. Do not enable an open network.

## Later updates from v6

This path is for an **already verified v6 installation** and a compatible update signed by the same firmware key. The upgrade check passed in emulation. There is no separate report of a completed on-device upgrade. It is not a way to install v6 from v5.

1. Back up the current configuration privately. Verify the archive, available RAM and `/tmp` space. Synchronize the AP clock under **System → System**. A wrong clock or expired signing certificate can block an update.
2. Download the new release's `-squashfs-sysupgrade.bin` and verify its own checksum. Use the exact new filename, not the recovery filename from step 2.
3. Follow the [non-flashing validation procedure](TESTING.md#5-validate-a-signed-v6-update-without-flashing). In **System → Backup / Flash Firmware**, compare the checksum and size. **Cancel before Continue** for a test. Stop on a warning or missing keep-settings option. Never force an upgrade.
4. Only for an intentional upgrade, select **Keep settings** for a compatible configuration. Extra packages are not reinstalled. Keep power and Ethernet connected until the automatic restart.
5. Reconnect at the previous management address if settings were kept, otherwise at `https://192.168.10.1/`. Check the installed version, login, storage and network before repeating the restart tests.

## Flash layout

The 8 MiB SPI NOR layout below uses byte offsets. The end address is **not** included. Linux write protection does not restrict what the bootloader can overwrite.

| Partition | Start | End | Purpose in this build |
|---|---|---|---|
| Bootloader | `0x000000` | `0x030000` | Read-only |
| Config | `0x030000` | `0x040000` | Read-only vendor data, not OpenWrt settings |
| Factory | `0x040000` | `0x050000` | Read-only radio calibration and [MAC addresses](README.md#mac-address-layout) |
| Firmware | `0x050000` | `0x770000` | Kernel, read-only SquashFS and writable `rootfs_data` |
| Vendor | `0x770000` | `0x7f0000` | Read-only |
| HW | `0x7f0000` | `0x800000` | Read-only |

The HA1 firmware region extends beyond this boundary. Do not use its images. The diagnostic `-initramfs-kernel.bin` runs its filesystem in RAM, but uploading it to U-Boot can still write flash. It is not a safe preview or a rollback image.

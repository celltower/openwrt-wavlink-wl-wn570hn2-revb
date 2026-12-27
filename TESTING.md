# Test OpenWrt on the WAVLINK WL-WN570HN2 Rev. B

[Overview](README.md) · [Installation](INSTALL.md) · [Build from source](BUILD.md)

Use this checklist to test the unofficial v6 release on an isolated **M70HN2B** access point (AP). The table summarizes the results reported so far. The steps below explain how to check your own unit.

| Evidence | What it tells you |
|---|---|
| v6 on one Rev. B unit | The owner confirmed that v6 boots and works as an access point. The original firmware was `M70HN2B_V230718`. |
| v6 offline tests | The firmware signature, MIPS `sysupgrade -T` and a backup and restore with simulated settings passed. See [Build from source](BUILD.md). |
| Scope of the hardware report | The owner did not report separate results for cold starts, settings retention, LEDs, secured Wi-Fi traffic, VLAN isolation or firmware upgrades. Returning to the original firmware remains unverified. |

> [!WARNING]
> Never upgrade from v5 through LuCI or the command line. It lacks the flash writer. Never force an upgrade, erase partitions, use raw `mtd` commands or interrupt a write. If the password disappears, storage falls back to RAM or flash errors appear, stop. Keep the AP isolated and inspect the mounts and logs privately.

## 1. Set up an isolated test

1. Confirm the label and board revision. Record the OEM version, exact image filename and SHA-256 hash. Verify the hash against a trusted `SHA256SUMS`.
2. Read [Installation](INSTALL.md) before flashing. Require a private backup, a recovery plan, stable power and explicit approval for any write, reboot or configuration change. Recovery may require serial access or a programmer.
3. Connect a trusted computer directly by Ethernet. On a PoE injector, use the unpowered data port for the computer. Keep the AP off other networks and disable sharing. If the computer stays on Wi-Fi, check that the wired route to the AP is unambiguous. Leave Wi-Fi off on the AP.
4. Set the computer to `192.168.10.10/24` with no gateway or DNS. The AP defaults to `192.168.10.1` and does not provide DHCP.
5. On first login, set a unique root password immediately. Keep the first session open until a second password login succeeds. For SSH, verify the host key before authenticating. Use your own key or enter the password locally.

## 2. Run the read-only checks

Wait for first-boot formatting to finish. On the **computer**, run the commands below from the root of the current checkout. If you have the original v6 toolkit ZIP, use the `TESTING.md` inside that ZIP instead.

```sh
ssh -T root@192.168.10.1 'sh -s' < tests/test-device.sh
```

The checker compares the LAN and radio addresses with the six bytes stored for each in the read-only `Factory` partition. It prints fixed labels and available memory and overlay space in KiB, not the addresses. It does not change settings, reboot, drive GPIOs or enable Wi-Fi.

| Result | Meaning |
|---|---|
| `PASS` | The named check passed. Exit `0` means no check failed, even if some were skipped. |
| `SKIP` | Not tested. Expect skips for inactive Wi-Fi, an unset LED override or an image test you did not request. Do not count these as passes. |
| `INFO` | A measurement or `unknown`. The checker sets no minimum for RAM or free space. |
| `FAIL` (exit `1`) | At least one check failed. Stop and investigate. |
| `STOP` (exit `2`) | Missing or different board ID, or invalid arguments. Do not continue. |
| SSH error (usually exit `255`) | Test blocked. Check the link, host key and login. This is not a firmware test result. |

The default check looks for installed tools, metadata and signature requirements, and firmware and APK trust keys. It does not validate an image. To test the checker itself without an AP, run `python3 -B tests/test-device.py` on a development computer.

### Inspect storage and addresses

Run these commands **on the AP** in an authenticated SSH session. Keep all raw output private. The `leds_off` setting may be absent until you enable the override in step 3.

```sh
ubus call system board
cat /proc/mtd
cat /proc/mounts
df -h / /rom /overlay /etc/config /tmp
dmesg | grep -Ei 'spi|nor|mtd|squashfs|jffs2|overlay|random MAC|error|fail'
logread | grep -Ei 'mount_root|overlay|jffs2'
uci -q get 'system.@system[0].leds_off'
ls /sys/class/leds
cat /sys/class/leds/green:*/brightness
iw dev
free
```

| Check | Required result |
|---|---|
| Board and flash | `wavlink,wl-wn570hn2b-v6`, a 7,296 KiB `firmware` partition with 64 KiB erase blocks, and `rootfs_data`. No recurring flash or filesystem errors. |
| `/rom` | Read-only SquashFS. |
| `/overlay` | Writable JFFS2 on the MTD block device for `rootfs_data`, not `tmpfs`. |
| `/` | Writable OverlayFS with `upperdir=/overlay/upper`. A mounted overlay alone does not prove that settings survive a restart. |
| Addresses | `eth0` and `br-lan` match the unit's original LAN address (`Factory + 0x28`). `phy0` matches the radio address (`Factory + 0x04`). Check for random MAC warnings. Do not publish the addresses. |

## 3. Prove that settings survive a restart

Proceed only with operator approval and after the storage checks pass. A login page, an LED change or a completed upload is not proof of persistence.

1. Save a harmless test hostname in LuCI. Under **System → LED Configuration**, enable **Turn off all controllable LEDs**. Select **Save & Apply**.
2. Repeat the checker. All five `green:` brightness values must be `0`. Watch the actual LEDs during traffic. Power may stay lit; its wiring is unknown. Never drive an unverified GPIO.
3. Once formatting and writes have finished, reboot through LuCI. Confirm the password, SSH host key, hostname, LED setting, LAN address and flash mounts. Repeat the read-only checks.
4. After a clean shutdown, disconnect and restore power. Repeat the same checks. If you cannot confirm a safe shutdown, record the cold start as blocked. Never cut power to simulate a failed write.

## 4. Test Wi-Fi, VLANs and backups

Keep wired management access throughout. Record each result separately. Do not treat a skipped test as evidence of stability.

| Test | What to check |
|---|---|
| Network services | Capture traffic during an isolated boot. The AP must not send DHCP offers or IPv6 router advertisements. Investigate any unexpected outbound connections. IPv4 and IPv6 forwarding must be off. |
| Secured Wi-Fi | Confirm calibration and set the correct country before enabling the radio. Use 2.4 GHz, HT20, WPA2-PSK with AES and the LAN bridge. Never enable an open network. |
| Wireless client | Give a second client an unused static address on the same subnet, without gateway or DNS. Repeat the checker: AP mode support, an active AP, membership in `br-lan` and client association are separate checks. Test LuCI, traffic in both directions with a wired peer, reconnects and memory use. No DHCP or Internet access is expected. |
| VLANs | No isolation is configured by default. With a managed switch and a separate management path, verify tagged traffic and connectivity within each test VLAN. Without a router, clients on different VLANs must not reach each other. |
| Backup and restore | Download this AP's own v6 backup. Privately check gzip integrity, the tar file list and expected configuration files. Change the hostname, restore the verified archive and check the original hostname, access and network settings after reboot. Never upload an untrusted archive. |
| Package management | Check the package view and free space. Refresh signed indexes only with an approved test uplink, DNS, a correct clock and enough RAM. Never run a blanket package upgrade or install incompatible kernel modules. |

## 5. Validate a signed v6 update without flashing

Use only a verified v6 installation that passed the earlier checks. The checker refuses v5 and the diagnostic board ID. Never test a forced upgrade. A successful dry run does not prove that a flash write will succeed.

1. Synchronize the AP clock in **System → System**. Verify the new `-squashfs-sysupgrade.bin` against its trusted checksum and confirm that the AP trusts the signer.
2. Check free RAM and `/tmp` space on the AP. With permission, copy the verified image to `/tmp/hn2b-test.bin` as a regular file, not a symlink. Do not overwrite an existing file.
3. From the **computer**, run the command below. It may create temporary validation files. It does not request a flash write or reboot.

```sh
ssh -T root@192.168.10.1 'sh -s -- --test-image' < tests/test-device.sh
```

Require the exact result `PASS  sysupgrade -T image validation`. A missing file can produce `SKIP` and exit `0`. Stop unless you see the pass line. Remove your staged copy before a separate LuCI test so that two images do not occupy RAM.

### Check LuCI before authorizing a real upgrade

1. In **System → Backup / Flash Firmware**, select the same verified sysupgrade file. Check the size, checksum and keep-settings option. Cancel on any warning or mismatch. For this test, **cancel before Continue** even if validation passes.
2. Only with separate approval, a verified backup and a recovery plan, follow [Installation](INSTALL.md) for a compatible signed v6-to-v6 upgrade. Keep power and Ethernet connected.
3. Verify the new build, hostname, LED override, password, keys, Wi-Fi and flash mounts. Repeat the warm reboot and cold start checks. Neither test proves OEM rollback or safety during a power failure.

## Report results without private data

Report the label revision, OEM version, image filename and SHA-256 hash, steps and a result for each test: `PASS`, `FAIL`, `SKIP` or `BLOCKED`. Explain skips and blockers. Keep raw logs, captures, backups, flash contents, credentials, keys, hostnames, serial numbers, MAC addresses and SSIDs private.

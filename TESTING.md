# Acceptance tests on an isolated Rev. B unit

Complete these checks before calling a build stable. A working LED switch, a responding login page or a successful upload is not a substitute for a storage test. Record the exact image hash and the result of each test. Keep raw output private.

## Read-only checks

Run the test from this directory on a trusted computer connected directly to the AP. Verify the SSH host key before authenticating. Use your own key or enter the password locally, never in a report.

```sh
ssh -T root@192.168.10.1 'sh -s' < test-device.sh
```

The script reads OpenWrt state, compares only the LAN and radio address bytes from the read-only Factory device and prints fixed labels. It does not reboot, change settings, drive GPIOs or enable Wi-Fi. Exit codes: `0` for all applicable checks passing, `1` for failed checks, `2` for a missing or different board identity. An SSH failure (normally `255`) is **blocked**, not a failed firmware test. The status of a mounted overlay alone cannot prove persistence across reboots. Run `python3 -B test-device.py` on a development machine to test the checker with simulated data only.

For details, use an authenticated SSH session on the direct Ethernet connection. The following raw output may contain personal data; do not post it.

```sh
ubus call system board
cat /proc/mtd
cat /proc/mounts
df -h / /rom /overlay /etc/config
uci -q get 'system.@system[0].leds_off'
ls /sys/class/leds
cat /sys/class/leds/green:*/brightness
iw dev
free
```

- Expect board `wavlink,wl-wn570hn2b-v6`, SquashFS on `/rom`, JFFS2 on `/overlay` with `rw`, and OverlayFS on `/`. A RAM overlay is not a pass. Check for `rootfs_data` and no repeated flash or filesystem errors.
- Check the LAN and radio addresses locally against the original unit. Do not post the values. Verify that no MAC was randomly generated at boot.
- With the global LED override enabled, check all five `green:` brightness values and observe the actual LEDs during traffic. Power may remain lit. Never drive an unverified GPIO as a test.

## V6 upgrade preflight

The default checker prints fixed labels and numeric resource headroom. It distinguishes radio capability, active AP, bridge membership and association. A skipped check is not a pass. It checks installed metadata and signature policies, binaries and trust stores, not the authenticity of an arbitrary file. See [BUILD.md](BUILD.md) for the isolated MIPS tests.

On an already verified v6 unit only, synchronize its clock, verify free RAM and `/tmp` space and obtain permission to stage the verified signed sysupgrade as `/tmp/hn2b-test.bin`. With the file already present, the following performs validation only. It can create temporary validation files. No firmware writes or reboot are requested.

```sh
ssh -T root@192.168.10.1 'sh -s -- --test-image' < test-device.sh
```

Require an explicit `PASS` for `sysupgrade -T`, not just exit code zero. Remove the staged copy before a separate LuCI test to avoid two images in RAM. The checker refuses other board IDs, including v5 and the diagnostic image. Do not test forced upgrades.

## Controlled tests requiring operator consent

| Test | Acceptance criterion |
|---|---|
| Password and LED setting | Set a unique password. Verify a second authenticated session before closing the first. Save the LED override in LuCI. |
| Warm reboot | After first-boot formatting and writes have completed, use LuCI's reboot action. Password, SSH host key, saved LED setting, correct LAN MAC and persistent mounts survive. |
| Cold start | After a clean shutdown, disconnect and restore power. Repeat the checks. Never interrupt a flash operation. |
| Wireless | Confirm calibration and country first. Set WPA2-PSK/AES, 2.4 GHz HT20 and LAN bridge membership. Connect a second client with an unused static address on the management subnet, without gateway or DNS. Verify LuCI, bidirectional traffic with a wired peer, reconnects and memory use. No DHCP or Internet is expected in isolation. Never open the SSID. |
| VLANs | Keep a management path. Verify tagged traffic on a managed switch and test that clients on different VLANs cannot reach each other without a router. |
| Network services | Capture boot on an isolated segment; no unsolicited DHCP offers, IPv6 router advertisements or unexpected external connections. |
| Backup and restore | Download the unit's own v6 archive. Validate gzip, tar contents and expected files privately. Change a harmless marker such as the hostname, then restore and verify the original marker, access and network settings after reboot. Never upload an untrusted archive. |
| Signed upgrade | Only after all prerequisite tests: verify acceptance in LuCI, cancel first, and separately authorize a compatible signed v6-to-v6 update. Verify build identity, saved hostname, LED override, password, keys, Wi-Fi and flash mounts. Repeat warm and cold starts. |
| Package management | Check the package view and storage. Test a signed feed refresh only with approved uplink, DNS, clock and memory headroom. Never run a blanket package upgrade or install incompatible kernel modules. |
| Recovery | OEM rollback and actual flash writes are unverified. A controlled cold boot is not proof of resilience to a power cut during a write. Never interrupt a write to test this. |

If the password disappears, remain isolated, stop the test and check mounts and logs. Do not erase partitions or force an upgrade to fix an overlay failure.

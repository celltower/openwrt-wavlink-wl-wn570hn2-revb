# Build OpenWrt for the WAVLINK WL-WN570HN2 Rev. B

[Overview](README.md) · [Installation](INSTALL.md) · [Hardware tests](TESTING.md)

This recipe builds the unofficial v6 images for the **M70HN2B** layout only. It uses OpenWrt 25.12.7 (`ramips/mt76x8`). It does not install firmware or guarantee a byte-for-byte copy of the release.

> [!WARNING]
> A fresh build creates its own signing keys. A device that trusts a different firmware key will reject your sysupgrade image. Never force an upgrade or upgrade from v5 through LuCI or the command line.

## Source downloads

The [v6 release](https://github.com/celltower/openwrt-wavlink-wl-wn570hn2-revb/releases/tag/v6) includes the following developer files. None of them can be flashed.

| File | Contents |
|---|---|
| `hn2b-v6-toolkit.zip` | Small, versioned copy of the project scripts, device definitions, guides and tests. The guides on `main` may be newer. |
| `hn2b-openwrt-25.12.7-sources.tar` | OpenWrt, LuCI and packages snapshots, package source archives, version-specific build settings and toolkits for v5-rc1 and v6. |
| `THIRD-PARTY-NOTICES.txt` | License and attribution notices, including the terms for the unmodified MediaTek radio firmware. See individual source files for further terms. |
| `SOURCE-SHA256SUMS` | Checksums for the source archive and notices. This is separate from the firmware checksums. |

To inspect the source bundle, download the last three files to a separate directory. Run `sha256sum -c SOURCE-SHA256SUMS` on Linux or `shasum -a 256 -c SOURCE-SHA256SUMS` on macOS. Require two `OK` results. Extract the tar file there and start with `hn2b-sources/README.txt`.

For the build below, use the current project checkout as `/input`. It contains `device/`, `scripts/` and `tests/`. If you downloaded the original v6 toolkit instead, follow the `BUILD.md` inside that ZIP: its scripts are in the top-level directory. The Git snapshots in the source archive do not contain Git metadata. The preparation scripts verify real Git revisions, so the standard build still uses Git checkouts. You can reuse the verified archives in `hn2b-sources/dl/` as a download cache.

## 1. Check the source on the host

Use a trusted computer with Docker, Python 3 and a POSIX-compatible shell. The Docker volume needs a case-sensitive Linux filesystem with at least 25 GiB free. The builder uses up to 6 GiB of RAM and seven parallel jobs. Docker, Git, the OpenWrt feeds and source downloads need network access.

Run the host commands from the directory containing this guide. Keep the same host shell open through export. Stop if any command fails.

```sh
python3 -B scripts/check-source.py
python3 -B tests/test-device.py
```

The first command checks the file list and looks for private data. Review the files yourself as well. The second tests the device checker with simulated data. It needs `sh`, `awk`, `cat`, `grep`, `hexdump` and `tr`, not an access point (AP).

## 2. Start a clean builder on the host

Mount only this source directory as `/input`, read-only. Do not mount a home directory, parent workspace, credentials or the Docker socket. Keep the build volume private: it will contain the full source tree and private keys.

```sh
docker build -t hn2b-builder:bookworm .
docker build --target emutest -t hn2b-emutest:bookworm .
volume=$(docker volume create)
printf 'Build volume: %s\n' "$volume"
docker run --rm --user 0:0 -v "${volume:?}:/work" hn2b-builder:bookworm \
  sh -ec 'mkdir -p /work/src; chown builder:builder /work /work/src'
docker run --rm -it --memory=6g -v "${volume:?}:/work" -v "$PWD:/input:ro" \
  hn2b-builder:bookworm bash
```

Docker assigns a new volume name each time. The host shell keeps it in `volume` for the offline test and export. The last command opens Bash inside the builder.

## 3. Prepare the OpenWrt tree inside the builder

Start with an empty `files/` overlay. Run `prepare-ap.py` without `--signing` first. Do not use Python's `-O` option: it disables checks. The script calls `prepare.py` and checks the pinned [LuCI](https://github.com/openwrt/luci/tree/4574ce50db23612dffab7edd4ea2c3ac4bdc72c6) and [packages](https://github.com/openwrt/packages/tree/68f46d5b72031fee03fb43cce1ec09899c4e7dc2) revisions. Do not bypass a revision mismatch.

```sh
set -eu
cd /work/src
git clone --depth 1 --branch v25.12.7 https://github.com/openwrt/openwrt.git .
test "$(git rev-parse HEAD)" = 9b2171e9c4934faed2e074f9075c26686b55b505
./scripts/feeds update packages luci
./scripts/feeds install luci-mod-admin-full luci-theme-bootstrap luci-app-package-manager rpcd-mod-rrdns cgi-io
python3 /input/scripts/prepare-ap.py
make defconfig
grep -Fx CONFIG_TARGET_ROOTFS_SQUASHFS=y .config
grep -Fx CONFIG_TARGET_ROOTFS_INITRAMFS=y .config
grep -Fx CONFIG_PACKAGE_luci-app-package-manager=y .config
make -j7 download
make -j7 tools/install toolchain/install
make -j7 package/system/ucert/host/compile
```

## 4. Sign, build and verify inside the builder

Choose the firmware signer **before** running `--signing`. Sign only images you have reviewed.

| Build | What to do in `/work/src` |
|---|---|
| First build with a new signer | Let `--signing` create the `usign` key pair. Back up `key-build` and `key-build.pub` securely offline. |
| Compatible update for an existing installation | Privately restore the original `key-build` and `key-build.pub` pair first. Keep the board ID `wavlink,wl-wn570hn2b-v6`. If you do not have the matching pair, stop. |

`--signing` issues a fresh `ucert` certificate and installs only the firmware public key in the image. The certificate is valid for one year. Check the build clock before signing and synchronize the AP clock before validating an update. The standalone recovery file has no sysupgrade signature.

```sh
python3 /input/scripts/prepare-ap.py --signing
make -j7
chmod 600 key-build private-key.pem
python3 /input/scripts/verify.py
exit
```

Require `Offline checks passed` and keep the three image hashes for comparison. `verify.py` checks the uImage CRCs, device trees, protected partitions, SquashFS contents, overlay space, credentials, Wi-Fi components, LuCI controls, sysupgrade metadata and signature. It checks the generated APK indexes with the keys from SquashFS.

APK uses a separate key to sign package indexes. Never copy either private key (`key-build` or `private-key.pem`) into `/input` or the export directory. APK checks packages against authenticated indexes. Do not treat an unindexed local APK as a signed release. These checks do not establish that public feeds are reachable or that the AP has the right time, enough flash space or a compatible kernel ABI.

## 5. Test the built programs offline on the host

After `exit`, run this in the original host shell. Use only a trusted build. The disposable container reads the build volume without changing it. It runs MIPS programs with static QEMU in a temporary `chroot`, without registering `binfmt` on the host. The test uses simulated device files. It has no network access and uses no real device nodes, bootloader or mounted flash.

```sh
docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add SYS_CHROOT \
  --security-opt no-new-privileges -v "${volume:?}:/work:ro" -v "$PWD:/input:ro" \
  hn2b-emutest:bookworm python3 -B /input/tests/test-upgrade.py
```

`test-upgrade.py` runs the firmware validator and `sysupgrade -T` with and without keeping settings. It checks that incompatible, untrusted, altered and unsigned images are rejected. It also tests APK index verification and backs up and restores simulated settings. Stop on any failure.

## 6. Export the verified files on the host

Use a new output directory. If `../hn2b-output` already exists, stop and choose a different name in both commands. Never share `/work`, the build tree, a key pair or a device backup.

```sh
mkdir ../hn2b-output &&
docker run --rm --network none --user "$(id -u):$(id -g)" \
  -v "${volume:?}:/work:ro" -v "$PWD/../hn2b-output:/out" hn2b-builder:bookworm sh -ec '
  cd /work/src/bin/targets/ramips/mt76x8
  profile=openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v6
  cp "$profile-squashfs-recovery.bin" "$profile-squashfs-sysupgrade.bin" \
     "$profile-initramfs-kernel.bin" "$profile.manifest" /out/
  cd /out
  sha256sum *.bin *.manifest > SHA256SUMS
  sha256sum -c SHA256SUMS'
```

Require `OK` for all four files. Compare the three image hashes in `SHA256SUMS` with the hashes from step 4.

| File suffix | Intended use |
|---|---|
| `-squashfs-recovery.bin` | U-Boot web recovery only. Not for the vendor updater. |
| `-squashfs-sysupgrade.bin` | Signed update for a verified, compatible v6 installation that trusts this signer. |
| `-initramfs-kernel.bin` | Development only. Never upload to a web updater. |

The flash and diagnostic kernels share userspace but use different device trees. Only the flash tree lets Linux write to the firmware partition. The diagnostic tree uses a separate `-ram` board ID. Its read-only partitions do not prevent U-Boot from writing flash.

Offline checks cannot prove that the AP boots, saves settings, writes flash safely, works over Wi-Fi or can be recovered. Read [Installation](INSTALL.md) before any hardware test. Complete the [hardware tests](TESTING.md) before calling a build stable.

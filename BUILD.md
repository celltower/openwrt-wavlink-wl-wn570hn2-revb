# Build the v6 test candidate

Use a case-sensitive Linux filesystem with at least 25 GiB free. Docker, Git, feeds and source downloads use the network. The firmware and APK keys are private and build-specific. Never publish `/work`, the full build tree, a keypair, or a device backup. This is a build recipe, not a claim of bit-identical reproducibility.

## 1. Prepare isolated containers

Run from this source directory on a trusted host. Choose a **new**, empty volume and output directory for a fresh build. Do not mount a home directory, parent workspace, credentials or Docker socket.

```sh
python3 -B check-source.py
python3 -B test-device.py
docker build -t hn2b-builder:bookworm .
docker build --target emutest -t hn2b-emutest:bookworm .
docker volume create hn2b-v6-clean
docker run --rm --user 0:0 -v hn2b-v6-clean:/work hn2b-builder:bookworm chown builder:builder /work /work/src
docker run --rm -it --memory=6g -v hn2b-v6-clean:/work -v "$PWD:/input:ro" hn2b-builder:bookworm bash
```

## 2. Inside the builder

```sh
set -eu
cd /work/src
git clone --depth 1 --branch v25.12.7 https://github.com/openwrt/openwrt.git .
test "$(git rev-parse HEAD)" = 9b2171e9c4934faed2e074f9075c26686b55b505
./scripts/feeds update packages luci
./scripts/feeds install luci-mod-admin-full luci-theme-bootstrap luci-app-package-manager rpcd-mod-rrdns cgi-io
python3 /input/prepare-ap.py
make defconfig
grep -Fx CONFIG_TARGET_ROOTFS_SQUASHFS=y .config
grep -Fx CONFIG_TARGET_ROOTFS_INITRAMFS=y .config
grep -Fx CONFIG_PACKAGE_luci-app-package-manager=y .config
make -j7 download
make -j7 tools/install toolchain/install
make -j7 package/system/ucert/host/compile
python3 /input/prepare-ap.py --signing
make -j7
chmod 600 key-build private-key.pem
python3 /input/verify.py
exit
```

`prepare-ap.py` checks the pinned [LuCI](https://github.com/openwrt/luci/tree/4574ce50db23612dffab7edd4ea2c3ac4bdc72c6) and [packages](https://github.com/openwrt/packages/tree/68f46d5b72031fee03fb43cce1ec09899c4e7dc2) revisions. It runs `prepare.py` internally. Use normal Python and an empty `files/` overlay. The flash and diagnostic kernels share userspace but have different device trees. Only the flash tree exposes a writable firmware partition.

### Signing continuity

`--signing` provisions the local `usign` keypair and `ucert` certificate after host tools have been built. It installs **only the public key** in the image. Keep the existing `key-build` and `key-build.pub` pair securely backed up offline. For another compatible build, provision that same pair privately in the new checkout **before** `--signing`, then issue a current certificate. A new keypair will not be trusted by previously installed devices. Keep the v6 board ID stable for compatible updates. The pinned certificate issuer uses a one-year validity window; synchronize the AP clock before validation. Only sign reviewed images. The recovery image is not authenticated by this mechanism.

APK uses a separate signing key for package **indexes**, not the firmware key. OpenWrt packages are checked against authenticated indexes; do not treat an unindexed local APK as a signed release. The offline verifier checks all generated indexes with the keys extracted from SquashFS. Public feeds, current clock, network reachability, available flash and kernel ABI are separate deployment checks.

## 3. Test the built userspace, then export

From the host, use only a trusted build in the disposable test container. It uses `chroot` and static MIPS QEMU in a temporary directory, not host binfmt registration. No real device nodes, network, bootloader or mounted flash are used. The build volume stays read-only.

```sh
docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add SYS_CHROOT --security-opt no-new-privileges \
  -v hn2b-v6-clean:/work:ro -v "$PWD:/input:ro" hn2b-emutest:bookworm python3 -B /input/test-upgrade.py
```

Stop on any error. `verify.py` checks uImage CRCs, device trees, protected partitions, root filesystem and overlay space, signer, compatibility, package indexes, credentials, Wi-Fi components and LuCI controls. `test-upgrade.py` runs the MIPS validator, `sysupgrade -T`, rejection cases, APK verification and a synthetic config backup/restore. Neither proves successful flash writes, recovery, RF performance or persistence. Complete [TESTING.md](TESTING.md) on hardware before a stable release.

```sh
mkdir ../hn2b-output
docker run --rm --network none -v hn2b-v6-clean:/work:ro -v "$PWD/../hn2b-output:/out" hn2b-builder:bookworm sh -ec '
  cd bin/targets/ramips/mt76x8
  cp openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v6-*.bin openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v6.manifest /out/
  cd /out
  sha256sum *.bin *.manifest > SHA256SUMS
  sha256sum -c SHA256SUMS'
```

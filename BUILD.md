# Build the v5 test candidate

The recipe targets Linux containers running Debian Bookworm. Use a fresh checkout on a case-sensitive filesystem with sufficient disk space for the OpenWrt toolchain (allow at least 25 GiB). The Docker build and feed steps download third-party software. This is a source recipe, not a claim of bit-for-bit reproducibility. Build-dependent package signing keys can change the image hash.

## 1. Prepare an isolated container

From the source directory, run the privacy check first. Use a new, empty volume name for every clean build. Keep the output directory outside this repository.

```sh
python3 check-source.py
docker build -t hn2b-builder:bookworm .
docker volume create hn2b-v5-clean
docker run --rm --user 0:0 -v hn2b-v5-clean:/work hn2b-builder:bookworm chown builder:builder /work /work/src
mkdir -p ../hn2b-output
docker run --rm -it --memory=5g -v hn2b-v5-clean:/work -v "$PWD:/input:ro" -v "$PWD/../hn2b-output:/out" hn2b-builder:bookworm bash
```

The builder runs as UID 1000. Ensure it can write to the output mount. Do not mount personal credentials, flash backups, the Docker socket or a parent directory. Only use the recipe on a trusted machine.

## 2. Prepare and build inside the container

```sh
set -eu
cd /work/src
git clone --depth 1 --branch v25.12.7 https://github.com/openwrt/openwrt.git .
test "$(git rev-parse HEAD)" = 9b2171e9c4934faed2e074f9075c26686b55b505
./scripts/feeds update packages luci
./scripts/feeds install luci-mod-admin-full luci-theme-bootstrap rpcd-mod-rrdns cgi-io
python3 /input/prepare-ap.py
make defconfig
grep -Fx CONFIG_TARGET_ROOTFS_SQUASHFS=y .config
grep -Fx '# CONFIG_TARGET_ROOTFS_INITRAMFS is not set' .config
make -j7 download
make -j7
python3 /input/verify.py
```

The upstream tag pins [LuCI](https://github.com/openwrt/luci/tree/4574ce50db23612dffab7edd4ea2c3ac4bdc72c6) and [packages](https://github.com/openwrt/packages/tree/68f46d5b72031fee03fb43cce1ec09899c4e7dc2). The preparation script verifies the revisions. Use normal Python, not optimized mode. `prepare-ap.py` invokes `prepare.py` internally: the diagnostic profile is an intermediate template, not the desired output. Do not run it separately. The scripts modify an isolated `/work/src` checkout and require an empty `files/` overlay.

## 3. Export only the verified image

After verification succeeds, still inside the container:

```sh
cd /work/src/bin/targets/ramips/mt76x8
image=openwrt-ramips-mt76x8-wavlink_wl-wn570hn2b-v5-squashfs-recovery.bin
test ! -e "/out/$image"
test ! -e /out/SHA256SUMS
cp "$image" /out/
sha256sum "$image" > /out/SHA256SUMS
cd /out
sha256sum -c SHA256SUMS
```

`verify.py` checks the kernel CRCs, device tree, MAC references, protected partitions, root filesystem and overlay marker, login defaults, LED control, VLAN and storage support. It does **not** test bootloader behavior, electrical wiring, wireless calibration or persistence on real flash. Do not publish the build tree, private signing keys, or the contents of `/work`.

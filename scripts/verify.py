"""Verify all three HN2B images and their trust stores against the local build."""
import os
import hashlib
import json
import subprocess
import tempfile
import lzma
from pathlib import Path
import struct
import zlib


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def fdt(*args):
    return subprocess.check_output(['fdtget', *args], input=dtb, stderr=subprocess.PIPE).decode().strip()


def cells(node, key):
    return tuple(map(int, fdt('-t', 'u', '-', node, key).split()))


def uimage(data, suffix):
    require(64 < len(data) <= 0x720000, 'Bad image size')
    magic, crc, _, size, load, entry, payload_crc, system, arch, kind, comp, _ = struct.unpack('>7I4B32s', data[:64])
    require((magic, system, arch, kind, comp) == (0x27051956, 5, 5, 2, 3), 'Not a Linux/MIPS LZMA kernel')
    require(load == entry == 0x80000000, 'Unexpected load or entry address')
    require(crc == zlib.crc32(data[:4] + bytes(4) + data[8:64]), 'Header CRC mismatch')
    payload = data[64:64+size]
    require(len(payload) == size and payload_crc == zlib.crc32(payload), 'Kernel CRC mismatch')
    tree = (target/f'image-mt7628an_{profile}{"-ram" if suffix else ""}.dtb').read_bytes()
    require(lzma.decompress(payload) == (target/('vmlinux' + suffix)).read_bytes() + tree, 'Kernel or DTB mismatch')
    return tree, 64 + size


host = Path('staging_dir/host/bin').resolve()
os.environ['PATH'] = str(host) + os.pathsep + os.environ['PATH']
profile = 'wavlink_wl-wn570hn2b-v6'
board = profile.replace('_', ',')
out = Path('bin/targets/ramips/mt76x8')
image, upgrade, diagnostic = [out/f'openwrt-ramips-mt76x8-{profile}-{suffix}.bin'
                              for suffix in ('squashfs-recovery', 'squashfs-sysupgrade', 'initramfs-kernel')]
target, = Path('build_dir').glob('target-*/linux-ramips_mt76x8')
raw = image.read_bytes()
dtb, offset = uimage(raw, '')
require(raw[offset:offset+4] == b'hsqs' and fdt('-', '/', 'compatible').split()[0] == board, 'Wrong recovery format')
require(len(raw) < upgrade.stat().st_size <= 0x720000, 'Wrong sysupgrade size including trailers')
require(subprocess.check_output(['fwtool', '-T', '-i', '/dev/null', upgrade]) == raw, 'Sysupgrade payload mismatch')
meta = json.loads(subprocess.check_output(['fwtool', '-i', '-', upgrade]))
require(meta['supported_devices'] == [board] and meta['metadata_version'] == '1.1' and meta['compat_version'] == '1.0'
        and meta['version']['board'] == profile and meta['version']['target'] == 'ramips/mt76x8'
        and meta['version']['version'] == '25.12.7', 'Incorrect compatibility metadata')
partitions = '/palmbus@10000000/spi@b00/flash@0/partitions'
layout = [('Bootloader', 0, 0x30000), ('Config', 0x30000, 0x10000),
          ('Factory', 0x40000, 0x10000), ('firmware', 0x50000, 0x720000),
          ('Vendor', 0x770000, 0x80000), ('HW', 0x7f0000, 0x10000)]
require(len(fdt('-l', '-', partitions).splitlines()) == len(layout), 'Extra partition')
for label, start, length in layout:
    node = f'{partitions}/partition@{start:x}'
    require(fdt('-', node, 'label') == label and cells(node, 'reg') == (start, length), 'Partition mismatch: ' + label)
    readonly = 'read-only' in fdt('-p', '-', node).splitlines()
    require(readonly == (label != 'firmware'), 'Incorrect write protection: ' + label)
require(fdt('-', partitions + '/partition@50000', 'compatible') == 'denx,uimage', 'Missing firmware parser')
factory = partitions + '/partition@40000/nvmem-layout/'
for dev, name, cell, reg in [('/ethernet@10100000', 'mac-address', 'macaddr@28', (0x28, 6)),
                             ('/wmac@10300000', 'eeprom', 'eeprom@0', (0, 0x400))]:
    require(cells(factory + cell, 'reg') == reg and fdt('-', dev, 'nvmem-cell-names') == name
            and cells(dev, 'nvmem-cells') == cells(factory + cell, 'phandle'), 'Bad NVMEM mapping: ' + name)
    require(not {'mac-address', 'local-mac-address'}.intersection(fdt('-p', '-', dev).splitlines()), 'Hardcoded MAC')

# The kernel rounds the absolute end of SquashFS up to a NOR erase block.
used, = struct.unpack_from('<Q', raw, offset + 40)
require(raw[offset:offset+used] == (target/'root.squashfs').read_bytes(), 'Root filesystem mismatch')
overlay = (offset + used + 0xffff) & ~0xffff
require(raw[overlay:] == bytes.fromhex('deadc0de'), 'Missing or misplaced OpenWrt overlay marker')
require(0x720000 - overlay >= 0x100000, 'Insufficient overlay space')
print('Expected rootfs_data:', hex(0x50000 + overlay), 'to 0x770000 exclusive;', (0x720000 - overlay) // 1024, 'KiB raw')
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)/'root'
    subprocess.run(['staging_dir/host/bin/unsquashfs4', '-no-progress', '-no-xattrs', '-d', root,
                    '-o', str(offset), '-excludes', image, 'dev/console'], check=True, stdout=subprocess.DEVNULL)
    files = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if not p.is_symlink() and p.is_file()}
    for tool in ('sbin/mtd', 'sbin/upgraded', 'sbin/sysupgrade', 'usr/bin/fwtool', 'usr/bin/apk', 'usr/bin/ucert',
                 'usr/bin/usign', 'usr/libexec/validate_firmware_image', 'usr/libexec/cgi-io', 'usr/libexec/package-manager-call',
                 'usr/sbin/iw', 'usr/sbin/wpad', 'bin/busybox'):
        require(tool in files and os.access(root/tool, os.X_OK), 'Missing executable: ' + tool)
    keys = root/'etc/opkg/keys'
    key, = keys.iterdir()
    require(key.name == subprocess.check_output(['usign', '-F', '-p', key], text=True).strip()
            and key.read_bytes() == Path('key-build.pub').read_bytes(), 'Unexpected firmware key')
    cert = Path(tmp)/'image.ucert'
    signed = subprocess.check_output(['fwtool', '-T', '-s', cert, upgrade])
    subprocess.run(['ucert', '-V', '-m', '-', '-c', cert, '-P', keys], input=signed, check=True)
    indexes = [out/'packages/packages.adb', *Path('bin/packages/mipsel_24kc').glob('*/packages.adb')]
    require(len(indexes) >= 3, 'Missing APK indexes')
    subprocess.run(['apk', 'verify', '--no-network', '--keys-dir', root/'etc/apk/keys', *indexes], check=True)
    require((root/'etc/rc.d/S95done').is_symlink(), 'Missing overlay finalization service')
require('sbin/mount_root' in files and b'mount_root' in files['lib/preinit/80_mount_root']
        and b'mount_root done' in files['etc/init.d/done'], 'Missing fstools boot sequence')
usr, = target.glob('linux-*/usr')
# OpenWrt appends locked service accounts when installing packages.
shadow = files['etc/shadow']
require(shadow.startswith(Path('package/base-files/files/etc/shadow').read_bytes())
        and shadow.startswith(b'root::'), 'Unexpected root password')
for line in shadow.splitlines()[1:]:
    user, password, *_ = line.split(b':')
    require(user != b'root' and password in (b'x', b'*', b'!'), 'Unexpected account password')
require([line.split(b':')[0] for line in files['etc/passwd'].splitlines()
         if line.split(b':')[2] == b'0'] == [b'root'], 'Unexpected privileged account')
require(files['etc/config/dropbear'] == Path('package/network/services/dropbear/files/dropbear.config').read_bytes(), 'Non-stock SSH configuration')
require(b'ssh-ed25519' in files['usr/sbin/dropbear'], 'Missing Ed25519 support')
require(b'$p$root' in files['etc/config/rpcd'] and 'www/cgi-bin/luci' in files, 'Missing LuCI root login')
require(files['etc/apk/keys/public-key.pem'] == Path('public-key.pem').read_bytes(), 'Unexpected APK public key')
for name in files:
    require(not name.endswith(('authorized_keys', 'authorized_keys2', '_host_key', 'private-key.pem', 'uhttpd.key', 'uhttpd.crt')), 'Unexpected credential: ' + name)
    require(name.split('/')[-1] not in ('dnsmasq', 'odhcpd', 'odhcp6c'), 'Unexpected DHCP component: ' + name)
for path in Path('files').rglob('*'):
    if path.is_file():
        require(files[str(path.relative_to('files'))] == path.read_bytes(), 'Overlay mismatch: ' + str(path))
require('etc/config/wireless' not in files and b'192.168.10.1' in files['etc/config/network'], 'Unexpected network defaults')
kernel_config = (usr.parent/'.config').read_text().splitlines()
require((usr/'initramfs_inc_data').read_bytes() in (target/'vmlinux-initramfs').read_bytes()
        and (usr/'initramfs_inc_data').read_bytes() not in (target/'vmlinux').read_bytes(), 'Wrong embedded initramfs')
for setting in ('VLAN_8021Q', 'BRIDGE_VLAN_FILTERING', 'LEDS_TRIGGER_NETDEV', 'NVMEM',
                'MTD_SPLIT_SQUASHFS_ROOT', 'MTD_ROOTFS_ROOT_DEV', 'MTD_SPLIT_UIMAGE_FW',
                'SQUASHFS_XZ', 'JFFS2_FS', 'OVERLAY_FS'):
    require('CONFIG_' + setting + '=y' in kernel_config, 'Missing ' + setting)
require(any('/leds-gpio.ko' in name for name in files), 'Missing GPIO LED driver')
require(b'leds_off' in files['etc/init.d/led'] and b'leds_off' in files['www/luci-static/resources/view/system/leds.js'], 'Missing LED control')
track = json.loads(files['usr/share/ucitrack/luci-mod-system-system.json'])
require(track['config'] == 'system' and track['init'] == 'led', 'Missing config reload')
require(subprocess.check_output(['fdtget', '-l', '-', '/leds'], input=dtb).splitlines() == [b'ethernet', b'wifi', b'indicator-4', b'indicator-5', b'indicator-11'], 'Unexpected LED nodes')
for label, pin in [('ethernet', 43), ('wifi', 44), ('indicator-4', 4), ('indicator-5', 5), ('indicator-11', 11)]:
    require(cells('/leds/' + label, 'gpios')[1:] == (pin, 1), 'Unexpected LED pin/polarity: ' + label)
flash = files['www/luci-static/resources/view/system/flash.js']
require(b'--force' not in flash and b'cntbtn.disabled = !is_valid' in flash and b'--test' in flash
        and b'192.168.10.1' in flash and b'--restore-backup' in flash, 'Missing LuCI safeguards')
require(b'REQUIRE_IMAGE_SIGNATURE=1' in files['lib/upgrade/platform.sh'] and
        b'REQUIRE_IMAGE_METADATA=1' in files['lib/upgrade/platform.sh'] and
        b'PART_NAME=firmware' in files['lib/upgrade/platform.sh'], 'Missing upgrade policy')
require(b'mtd partx' in files['lib/upgrade/stage2'] and b'-j "$UPGRADE_BACKUP"' in files['lib/upgrade/common.sh']
        and b'/etc/config/' in files['lib/upgrade/keep.d/base-files'], 'Missing backup support')
require(b'BEGIN CERTIFICATE' in files['etc/ssl/certs/ca-certificates.crt'] and files['etc/apk/keys/openwrt-25.12.pem']
        and 'www/luci-static/resources/view/package-manager.js' in files, 'Incomplete APK support')
feeds = files['etc/apk/repositories.d/distfeeds.list'].decode().splitlines()
require(feeds and all(line.startswith('https://downloads.openwrt.org/releases/25.12.7/') for line in feeds), 'Unexpected feeds')
for firmware in ('mt7628_e1.bin', 'mt7628_e2.bin', 'regulatory.db'):
    require(files['lib/firmware/' + firmware], 'Missing radio data: ' + firmware)
require(any(p.endswith('/mt7603e.ko') for p in files) and b'br-lan' in files['etc/config/network'], 'Incomplete AP support')
dtb, end = uimage(diagnostic.read_bytes(), '-initramfs')
require(end == diagnostic.stat().st_size and fdt('-', '/', 'compatible').split()[0] == board + '-ram', 'Wrong diagnostic image')
require(len(fdt('-l', '-', partitions).splitlines()) == len(layout), 'Extra diagnostic partition')
for label, start, length in layout:
    node = f'{partitions}/partition@{start:x}'
    require('read-only' in fdt('-p', '-', node).splitlines() and cells(node, 'reg') == (start, length)
            and fdt('-', node, 'label') == ('oem-image' if label == 'firmware' else label), 'Unsafe diagnostic partition')
print('Offline checks passed:', len(files), 'SquashFS files')
for artifact in (image, upgrade, diagnostic):
    print(hashlib.sha256(artifact.read_bytes()).hexdigest(), artifact.name)

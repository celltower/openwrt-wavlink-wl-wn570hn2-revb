"""Check the public uImage against the pinned OpenWrt build tree, without booting it."""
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


image, = Path('bin/targets/ramips/mt76x8').glob('*wl-wn570hn2b-v5-squashfs-recovery.bin')
raw = image.read_bytes()
require(64 < len(raw) <= 0x720000, 'Image exceeds the OEM firmware partition or is empty')
magic, crc, _, size, load, entry, payload_crc, os, arch, kind, comp, _ = struct.unpack('>7I4B32s', raw[:64])
require((magic, os, arch, kind, comp) == (0x27051956, 5, 5, 2, 3), 'Not a Linux/MIPS LZMA kernel')
require(load == entry == 0x80000000, 'Unexpected load or entry address')
require(crc == zlib.crc32(raw[:4] + bytes(4) + raw[8:64]), 'Header CRC mismatch')
offset = 64 + size
require(raw[offset:offset+4] == b'hsqs' and payload_crc == zlib.crc32(raw[64:offset]), 'Kernel CRC or rootfs offset mismatch')
kernel = lzma.decompress(raw[64:offset])
target, = Path('build_dir').glob('target-*/linux-ramips_mt76x8')
dtb = (target/'image-mt7628an_wavlink_wl-wn570hn2b-v5.dtb').read_bytes()
require(kernel.endswith(dtb) and b'wavlink,wl-wn570hn2b-v5\0' in dtb, 'Wrong device tree')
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
require('CONFIG_INITRAMFS_SOURCE=""' in kernel_config, 'Unexpected initramfs')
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
print('Offline checks passed:', len(raw), 'bytes;', len(files), 'SquashFS files')
print(hashlib.sha256(raw).hexdigest(), image.name)

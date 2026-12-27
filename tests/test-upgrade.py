"""Run the actual MIPS userspace in a disposable, offline chroot. No flash devices."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tarfile
import tempfile


# No host binfmt registration: dispatch guest ELF commands through static QEMU.
launcher = r'''
#include <unistd.h>
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv) {
    char path[256], *args[argc+5];

    const char *name = strrchr(argv[0], '/');
    name = name ? name + 1 : argv[0];
    if (strchr(name, '.') || !*name) return 126;
    snprintf(path, sizeof(path), "/guest/%s", name);
    args[0] = "/qemu";
    args[1] = "-0";
    args[2] = argv[0];
    args[3] = access(path, X_OK) ? "/guest/busybox" : path;
    for (int i = 1; i <= argc; i++) args[i+3] = argv[i];
    execv(args[0], args);
    return 127;
}
'''


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def prepare(root, image):
    offset = 64 + struct.unpack_from('>I', image.read_bytes(), 12)[0]
    subprocess.run(['staging_dir/host/bin/unsquashfs4', '-no-progress', '-no-xattrs', '-d', root,
                    '-o', str(offset), '-excludes', image, 'dev/console'], check=True, stdout=subprocess.DEVNULL)
    (root/'guest').mkdir()
    shutil.copyfile('/usr/bin/qemu-mipsel-static', root/'qemu')
    (root/'qemu').chmod(0o755)
    subprocess.run(['gcc', '-static', '-O2', '-x', 'c', '-', '-o', root/'dispatch'], input=launcher, text=True, check=True)
    for name in ('bin/busybox', 'sbin/uci', 'usr/bin/jshn', 'usr/bin/fwtool', 'usr/bin/ucert', 'usr/bin/usign', 'usr/bin/apk'):
        path = root/name
        path.rename(root/'guest'/path.name)
        os.link(root/'dispatch', path)
    # Supply regular fixture files only; never bind host /dev, /proc, /sys or network.
    for directory in ('dev', 'proc', 'tmp/sysinfo', 'tmp/.uci', 'tmp/lock', 'etc/uci-defaults'):
        (root/directory).mkdir(parents=True, exist_ok=True)
    (root/'dev/null').touch()
    (root/'dev/zero').write_bytes(bytes(4096))
    (root/'proc/mtd').write_text('mtd3: 00720000 00010000 "firmware"\n')
    (root/'tmp/sysinfo/board_name').write_text('wavlink,wl-wn570hn2b-v6\n')
    require(not any(p.is_block_device() or p.is_char_device() for p in root.rglob('*') if not p.is_symlink()),
            'Unexpected device node in fixture')


def run(root, *args, success=True):
    result = subprocess.run(['chroot', root, *args], env={'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'},
                            capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
    if (result.returncode == 0) != success or result.returncode not in (0, 1):
        raise SystemExit(f'{args}: exit {result.returncode}: {result.stderr[:600]}')
    return result.stdout


def exercise(root, upgrade, recovery, ram):
    path = '/tmp/hn2b-test.bin'
    test = root/path.lstrip('/')
    shutil.copyfile(upgrade, test)
    result = json.loads(run(root, '/usr/libexec/validate_firmware_image', path))
    require(result['valid'] and result['allow_backup'] and all(result['tests'].values()), f'Unexpected validation: {result}')
    run(root, '/sbin/sysupgrade', '-T', path)
    run(root, '/sbin/sysupgrade', '-T', '-n', path)
    print('PASS  Signed upgrade accepted with and without keep-settings in test mode', flush=True)

    def reject(label, expected=None):
        result = json.loads(run(root, '/usr/libexec/validate_firmware_image', path))
        require(not result['valid'] and not result['forceable'], 'Unsafe acceptance: ' + label)
        if expected is not None:
            tests = result['tests']
            require((tests['fwtool_signature'], tests['fwtool_device_match']) == expected,
                    'Unexpected reason for rejection: ' + label)
        run(root, '/sbin/sysupgrade', '-T', path, success=False)
        print('PASS  Rejected, non-forceable: ' + label, flush=True)

    identity = root/'tmp/sysinfo/board_name'
    identity.write_text('wavlink,wl-wn570hn2b-v5\n')
    reject('other board identity', (True, False))
    identity.write_text('wavlink,wl-wn570hn2b-v6\n')
    mtd = root/'proc/mtd'
    layout = mtd.read_bytes()
    mtd.write_bytes(layout.replace(b'00720000', b'00710000'))
    reject('wrong flash size', (True, True))
    mtd.write_bytes(layout)
    keys = root/'etc/opkg/keys'
    keys.rename(keys.with_name('offline'))
    keys.mkdir()
    reject('untrusted signer', (False, True))
    keys.rmdir()
    keys.with_name('offline').rename(keys)
    data = bytearray(upgrade.read_bytes())
    data[128] ^= 1
    test.write_bytes(data)
    reject('modified image')
    test.write_bytes(subprocess.check_output(['staging_dir/host/bin/fwtool', '-T', '-s', '/dev/null', upgrade]))
    reject('unsigned image with intact compatibility metadata', (False, True))
    for image in (recovery, ram):
        shutil.copyfile(image, test)
        reject(image.name.rsplit('-v6-', 1)[1], (False, False))

    index = root/'tmp/packages.adb'
    shutil.copyfile(upgrade.parent/'packages/packages.adb', index)
    run(root, '/usr/bin/apk', 'verify', '--no-network', '/tmp/packages.adb')
    content = bytearray(index.read_bytes())
    content[len(content)//2] ^= 1
    index.write_bytes(content)
    run(root, '/usr/bin/apk', 'verify', '--no-network', '/tmp/packages.adb', success=False)
    print('PASS  MIPS APK verified the index and rejected a corrupt copy', flush=True)

    network = root/'etc/config/network'
    system = root/'etc/config/system'
    system.write_text(system.read_text().replace("'OpenWrt'", "'hn2b-test'"))
    expected = (system.read_bytes(), network.read_bytes())
    require(b'hn2b-test' in expected[0], 'No synthetic setting')
    run(root, '/sbin/sysupgrade', '-b', '/tmp/backup.tar.gz')
    with tarfile.open(root/'tmp/backup.tar.gz', 'r:gz') as archive:
        require({'etc/config/system', 'etc/config/network', 'etc/shadow'} <= set(archive.getnames()), 'Incomplete archive')
        require(all(not p.name.startswith('/') and '..' not in Path(p.name).parts for p in archive), 'Unsafe backup paths')
    system.write_text('changed\n')
    network.write_text('changed\n')
    run(root, '/sbin/sysupgrade', '-r', '/tmp/backup.tar.gz')
    require((system.read_bytes(), network.read_bytes()) == expected, 'Backup mismatch')
    print('PASS  MIPS sysupgrade backup and restore, synthetic settings only')


if __name__ == '__main__':
    require(os.geteuid() == 0 and Path('/.dockerenv').exists() and Path.cwd() == Path('/work/src'),
            'Use the disposable test container in BUILD.md')
    out = Path('bin/targets/ramips/mt76x8')
    recovery, upgrade, ram = [next(out.glob('*wn570hn2b-v6-' + name + '.bin'))
                              for name in ('squashfs-recovery', 'squashfs-sysupgrade', 'initramfs-kernel')]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/'guest-root'
        prepare(root, recovery)
        exercise(root, upgrade, recovery, ram)

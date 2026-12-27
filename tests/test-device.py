"""Exercise the read-only device checks against synthetic OpenWrt fixtures."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

TOOLS = ('sysupgrade', 'mtd', 'fwtool', 'ucert', 'usign', 'apk')
GUARDS = {
    'FWTOOL_SIGNATURE': 'Firmware signature failure cannot be forced',
    'FWTOOL_DEVICE_MATCH': 'Firmware device mismatch cannot be forced',
}


class DeviceCheck(unittest.TestCase):
    def setUp(self):
        script = Path(__file__).resolve().with_suffix('.sh')
        tmp = tempfile.TemporaryDirectory(dir=script.parent)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.fixture = self.root / 'fixture'
        self.script = script.read_text()
        for prefix in ('/proc/', '/sys/class/', '/tmp/', '/dev/${factory}',
                       '/lib/upgrade/', '/usr/libexec/', '/etc/opkg/', '/etc/apk/'):
            self.script = self.script.replace(prefix, 'fixture' + prefix)

        # No fallback to a real upgrade, package manager or wireless command.
        self.bin = self.fixture / 'bin'
        self.bin.mkdir(parents=True)
        for name in ('awk', 'cat', 'grep', 'hexdump', 'tr'):
            target = shutil.which(name)
            if target is None:
                self.fail(f'Missing fixture dependency: {name}')
            (self.bin / name).symlink_to(target)
        for name in TOOLS:
            self.write('bin/' + name, r'''#!/bin/sh
printf '%s' "${0##*/}" >> fixture/calls
printf ' <%s>' "$@" >> fixture/calls
printf '\n' >> fixture/calls
echo private-probe-data
echo private-probe-data >&2
[ ! -e fixture/reject ]''')
            (self.bin / name).chmod(0o700)
        self.write('lib/upgrade/platform.sh', 'REQUIRE_IMAGE_METADATA=1\nREQUIRE_IMAGE_SIGNATURE=1')
        self.validator = self.fixture / 'usr/libexec/validate_firmware_image'
        self.write('usr/libexec/validate_firmware_image', '#!/bin/sh\necho private-probe-data >> fixture/calls\n' +
                   '\n'.join(f'\t[ "${result}" -ne 0 ] && notify_firmware_broken' for result in GUARDS))
        self.validator.chmod(0o755)
        self.firmware_key = self.fixture / 'etc/opkg/keys/0123456789abcdef'
        self.write('etc/opkg/keys/0123456789abcdef', 'private-firmware-key')
        self.write('lib/upgrade/fwtool.sh', '[ "$REQUIRE_IMAGE_METADATA" = 1 ] && return 1')
        self.write('etc/apk/keys/public-key.pem', '-----BEGIN PUBLIC KEY-----\n'
                   'c3ludGhldGlj\n-----END PUBLIC KEY-----')
        self.write('proc/meminfo', 'MemTotal: 60000 kB\nMemAvailable: 12345 kB')
        self.write('df', 'private-probe-data 4000 3000 1000 75% /overlay')
        self.write('devices', 'phy#0')
        self.write('phy', ' * AP')
        self.image = self.fixture / 'tmp/hn2b-test.bin'
        self.lan = bytes.fromhex('0200') + bytes(3) + bytes([1])
        self.radio = self.lan[:5] + bytes([2])
        self.write('tmp/sysinfo/board_name', 'wavlink,wl-wn570hn2b-v6')
        self.write('proc/mounts', '/dev/root /rom squashfs ro 0 0\n'
                   '/dev/mtdblock6 /overlay jffs2 rw,noatime 0 0\n'
                   'overlayfs:/overlay / overlay rw,upperdir=/overlay/upper,workdir=/overlay/work 0 0\n')
        self.write('proc/mtd', 'mtd2: 00010000 00010000 "Factory"\n'
                   'mtd3: 00720000 00010000 "firmware"\n'
                   'mtd6: 002a0000 00010000 "rootfs_data"\n')
        self.write('dev/mtd2ro', bytes(4) + self.radio + bytes(30) + self.lan)
        for dev in ('eth0', 'br-lan'):
            self.write(f'sys/class/net/{dev}/address', self.lan.hex(':'))
        self.write('sys/class/ieee80211/phy0/macaddress', self.radio.hex(':'))
        self.write('sys/class/net/eth0/carrier', '1')
        self.write('proc/sys/net/ipv4/ip_forward', '0')
        self.write('proc/sys/net/ipv6/conf/all/forwarding', '0')
        for name in ('ethernet', 'wifi', 'indicator-4', 'indicator-5', 'indicator-11'):
            self.write(f'sys/class/leds/green:{name}/brightness', '0')
        self.override = 1

    def write(self, name, data):
        path = self.fixture / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else (data + '\n').encode())

    def check_result(self, status, *markers, args=(), image_called=False):
        mocks = '''
iw() {
    echo private-probe-data >&2
    case "$*" in
        'phy phy0 info') cat fixture/phy ;;
        dev) cat fixture/devices ;;
        'dev '*' station dump') cat "fixture/stations/$2" ;;
        *) return 1 ;;
    esac
}
df() { [ "$*" = '-k /overlay' ] && cat fixture/df; }
uci() { echo "$LED_OVERRIDE"; }
'''
        calls = self.fixture / 'calls'
        calls.unlink(missing_ok=True)
        result = subprocess.run(['/bin/sh', '-s', '--', *args], cwd=self.root,
                                env={'PATH': str(self.bin), 'LC_ALL': 'C', 'LED_OVERRIDE': str(self.override)},
                                input=mocks + self.script, capture_output=True, text=True,
                                timeout=10, check=False)
        for private in (self.lan.hex(':'), self.radio.hex(':'), 'private-probe-data',
                        'private-ap', 'c3ludGhldGlj', self.firmware_key.name, 'private-firmware-key'):
            self.assertNotIn(private, result.stdout + result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(result.returncode, status, result.stdout)
        for marker in markers:
            self.assertIn(marker, result.stdout)
        self.assertEqual(calls.read_text() if calls.exists() else '',
                         'sysupgrade <-T> <fixture/tmp/hn2b-test.bin>\n' if image_called else '')
        return result.stdout

    def test_flash_overlay(self):
        self.check_result(0, 'PASS  Writable JFFS2 on MTD')

    def test_ram_fallback(self):
        self.write('proc/mounts', 'tmpfs /overlay tmpfs rw 0 0\n'
                   'overlayfs:/tmp / overlay rw,upperdir=/tmp/upper 0 0')
        self.check_result(1, 'FAIL  Root uses the flash overlay')

    def test_read_only_overlay(self):
        self.write('proc/mounts', '/dev/mtdblock6 /overlay jffs2 ro 0 0')
        self.check_result(1, 'FAIL  Writable JFFS2 on MTD')

    def test_wrong_flash_partition(self):
        path = self.root / 'fixture/proc/mounts'
        self.write('proc/mounts', path.read_text().replace('mtdblock6', 'mtdblock5'))
        self.check_result(1, 'FAIL  Writable JFFS2 on MTD')

    def test_wrong_board(self):
        self.image.write_bytes(b'test')
        for board in ('wavlink,wl-wn570hn2b-v5', 'other', ''):
            self.write('tmp/sysinfo/board_name', board)
            output = self.check_result(2, 'STOP', args=('--test-image',))
            self.assertEqual(len(output.splitlines()), 1)

    def test_upgrade_prerequisites(self):
        self.check_result(0, 'PASS  V6 board identity', *(f'PASS  {name} installed' for name in TOOLS),
                          'PASS  Platform requires image metadata', 'PASS  Platform requires image signature',
                          *(f'PASS  {label}' for label in GUARDS.values()),
                          'PASS  Firmware trust key present', 'PASS  APK public trust key present')

    def test_missing_tools_block_image_test(self):
        self.image.write_bytes(b'test')
        for name in TOOLS:
            with self.subTest(name=name):
                (self.bin / name).chmod(0o600)
                self.check_result(1, f'FAIL  {name} installed', 'SKIP  Image test blocked',
                                  args=('--test-image',))
                (self.bin / name).chmod(0o700)

    def test_metadata_not_required(self):
        for policy in ('# REQUIRE_IMAGE_METADATA=1', 'REQUIRE_IMAGE_METADATA=0',
                       'REQUIRE_IMAGE_METADATA=1\nREQUIRE_IMAGE_METADATA=0',
                       'REQUIRE_IMAGE_METADATA=1\nunset REQUIRE_IMAGE_METADATA'):
            with self.subTest(policy=policy):
                self.write('lib/upgrade/platform.sh', 'REQUIRE_IMAGE_SIGNATURE=1\n' + policy)
                self.check_result(1, 'FAIL  Platform requires image metadata')

    def test_signature_policy_blocks_image_test(self):
        self.image.write_bytes(b'test')
        for policy in ('', '# REQUIRE_IMAGE_SIGNATURE=1', 'REQUIRE_IMAGE_SIGNATURE=0',
                       'REQUIRE_IMAGE_SIGNATURE=1\nREQUIRE_IMAGE_SIGNATURE=0',
                       'REQUIRE_IMAGE_SIGNATURE=1\nunset REQUIRE_IMAGE_SIGNATURE'):
            with self.subTest(policy=policy):
                self.write('lib/upgrade/platform.sh', 'REQUIRE_IMAGE_METADATA=1\n' + policy)
                self.check_result(1, 'FAIL  Platform requires image signature',
                                  'PASS  Platform requires image metadata',
                                  'SKIP  Image test blocked', args=('--test-image',))

    def test_nonforceable_guards_independently_required(self):
        self.image.write_bytes(b'test')
        original = self.validator.read_text()
        for result, label in GUARDS.items():
            guard = f'[ "${result}" -ne 0 ] && notify_firmware_broken'
            forceable = guard.replace('notify_firmware_broken', 'notify_firmware_invalid')
            for replacement in ('', '# ' + guard, forceable, guard + '\n' + forceable,
                                guard.replace('-ne', '-eq'), guard + '\n' + guard):
                with self.subTest(result=result, replacement=replacement):
                    self.validator.write_text(original.replace(guard, replacement))
                    self.check_result(1, 'FAIL  ' + label, 'SKIP  Image test blocked',
                                      *(f'PASS  {other}' for other in GUARDS.values() if other != label),
                                      args=('--test-image',))

    def test_validator_must_be_installed_and_executable(self):
        self.validator.chmod(0o644)
        self.check_result(1, *(f'FAIL  {label}' for label in GUARDS.values()))
        self.validator.unlink()
        self.check_result(1, *(f'FAIL  {label}' for label in GUARDS.values()))

    def test_firmware_key_is_not_an_apk_key(self):
        self.image.write_bytes(b'test')
        key = self.firmware_key
        key.unlink()
        self.check_result(1, 'FAIL  Firmware trust key present', 'PASS  APK public trust key present',
                          'SKIP  Image test blocked', args=('--test-image',))

    def test_invalid_firmware_key_entries(self):
        key = self.firmware_key
        key.unlink()
        for name in (key.name[:-1], key.name + '0', key.name[:-1] + 'g', key.name + '.pub'):
            key.with_name(name).write_text('private-firmware-key')
        key.touch()
        key.with_name('a' * 16).symlink_to(self.fixture / 'etc/apk/keys/public-key.pem')
        key.with_name('b' * 16).mkdir()
        self.check_result(1, 'FAIL  Firmware trust key present')
        key.with_name(key.name.upper()).write_text('private-firmware-key')
        self.check_result(0, 'PASS  Firmware trust key present')

    def test_missing_metadata_handler(self):
        (self.fixture / 'lib/upgrade/fwtool.sh').unlink()
        self.check_result(1, 'FAIL  Platform requires image metadata')

    def test_ineffective_metadata_handler_blocks_image_test(self):
        self.image.write_bytes(b'test')
        for handler in ('# [ "$REQUIRE_IMAGE_METADATA" = 1 ] && return 1',
                        'echo "$REQUIRE_IMAGE_METADATA"',
                        '[ "$REQUIRE_IMAGE_METADATA" = 1 ] && return 0'):
            with self.subTest(handler=handler):
                self.write('lib/upgrade/fwtool.sh', handler)
                self.check_result(1, 'FAIL  Platform requires image metadata',
                                  'SKIP  Image test blocked', args=('--test-image',))

    def test_no_trust_key(self):
        key = self.fixture / 'etc/apk/keys/public-key.pem'
        key.unlink()
        self.check_result(1, 'FAIL  APK public trust key present')
        for content in ('', 'private-probe-data', '-----BEGIN PUBLIC KEY-----\n-----END PUBLIC KEY-----'):
            key.write_text(content)
            self.check_result(1, 'FAIL  APK public trust key present')

    def test_image_requires_opt_in_and_fixed_file(self):
        self.check_result(0, 'SKIP  Test image not present', args=('--test-image',))
        self.image.write_bytes(b'test')
        self.check_result(0, 'SKIP  Image test not requested')
        for args in (('-F',), ('--test-image', '-F'), ('--test-image', 'private-probe-data')):
            self.check_result(2, 'STOP', args=args)
        self.check_result(0, 'PASS  sysupgrade -T image validation', args=('--test-image',),
                          image_called=True)
        self.assertEqual(self.image.read_bytes(), b'test')

    def test_image_rejected(self):
        self.image.write_bytes(b'test')
        self.write('reject', '')
        self.check_result(1, 'FAIL  sysupgrade -T image validation', args=('--test-image',),
                          image_called=True)

    def test_unsafe_image(self):
        self.image.symlink_to(self.fixture / 'phy')
        self.check_result(1, 'FAIL  Image test requires', args=('--test-image',))
        self.image.unlink()
        self.image.touch()
        self.check_result(1, 'FAIL  Image test requires', args=('--test-image',))
        self.image.unlink()
        self.image.mkdir()
        self.check_result(1, 'FAIL  Image test requires', args=('--test-image',))

    def test_wifi_capability_required_even_if_disabled(self):
        self.write('phy', ' * managed')
        self.check_result(1, 'FAIL  Radio advertises AP mode', 'SKIP  No Wi-Fi AP')

    def test_wifi_disabled(self):
        self.write('devices', 'phy#0\n Interface private-ap\n type managed\n'
                   'phy#1\n Interface unrelated\n type AP')
        output = self.check_result(0, 'PASS  Radio advertises AP mode', 'SKIP  No Wi-Fi AP')
        self.assertNotIn('PASS  Wi-Fi', output)

    def setup_ap(self):
        self.write('devices', f'phy#0\n Interface private-ap\n addr {self.radio.hex(":")}\n'
                   ' ssid private-probe-data\n type AP')
        self.write('sys/class/net/private-ap/operstate', 'up')
        (self.fixture / 'sys/class/net/br-lan/brif/private-ap').mkdir(parents=True)
        self.station = f'Station {self.lan.hex(":")} (on private-ap)\n'
        self.write('stations/private-ap', self.station + ' associated: yes')

    def test_wifi_associated(self):
        self.setup_ap()
        self.check_result(0, 'PASS  Wi-Fi AP active', 'PASS  Wi-Fi AP in br-lan',
                          'PASS  Wi-Fi client associated')

    def test_wifi_idle(self):
        self.setup_ap()
        for stations in ('', self.station + ' associated: no'):
            self.write('stations/private-ap', stations)
            output = self.check_result(0, 'SKIP  No confirmed Wi-Fi client association')
            self.assertNotIn('PASS  Wi-Fi client associated', output)

    def test_wifi_inactive_or_unbridged(self):
        self.setup_ap()
        self.write('sys/class/net/private-ap/operstate', 'down')
        self.check_result(1, 'FAIL  Wi-Fi AP active')
        self.write('sys/class/net/private-ap/operstate', 'up')
        (self.fixture / 'sys/class/net/br-lan/brif/private-ap').rmdir()
        self.check_result(1, 'FAIL  Wi-Fi AP in br-lan')

    def test_wifi_probe_errors(self):
        self.setup_ap()
        (self.fixture / 'stations/private-ap').unlink()
        self.check_result(1, 'FAIL  Wi-Fi station query')
        (self.fixture / 'devices').unlink()
        self.check_result(1, 'FAIL  Wi-Fi interface query')

    def test_headroom_is_informational(self):
        self.check_result(0, 'INFO  Memory available: 12345 KiB', 'INFO  Overlay available: 1000 KiB')
        self.write('proc/meminfo', 'MemAvailable: 0 kB')
        self.write('df', 'private-probe-data 4000 4000 0 100% /overlay')
        self.check_result(0, 'INFO  Memory available: 0 KiB', 'INFO  Overlay available: 0 KiB')
        self.write('proc/meminfo', 'MemAvailable: private-probe-data kB')
        self.write('df', 'tmpfs 1 1 private-probe-data 100% /overlay')
        self.check_result(0, 'INFO  Memory available: unknown', 'INFO  Overlay available: unknown')

    def test_wrong_lan_address(self):
        self.write('sys/class/net/eth0/address', self.radio.hex(':'))
        self.check_result(1, 'FAIL  LAN MAC matches Factory')

    def test_led_still_on(self):
        self.write('sys/class/leds/green:wifi/brightness', '1')
        self.check_result(1, 'FAIL  LED override reads zero: wifi')

    def test_led_override_not_requested(self):
        self.override = 0
        self.check_result(0, 'SKIP  Global LED override')

    def test_forwarding_enabled(self):
        self.write('proc/sys/net/ipv4/ip_forward', '1')
        self.check_result(1, 'FAIL  IPv4 forwarding off')


if __name__ == '__main__':
    unittest.main()

"""Exercise the read-only device checks against synthetic OpenWrt fixtures."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class DeviceCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.script = Path(__file__).with_suffix('.sh').read_text()
        for prefix in ('/proc/', '/sys/class/', '/tmp/sysinfo/', '/dev/${factory}'):
            self.script = self.script.replace(prefix, 'fixture' + prefix)
        self.lan = bytes.fromhex('0200') + bytes(3) + bytes([1])
        self.radio = self.lan[:5] + bytes([2])
        self.write('tmp/sysinfo/board_name', 'wavlink,wl-wn570hn2b-v5')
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
        path = self.root / 'fixture' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else (data + '\n').encode())

    def check_result(self, status, marker):
        mocks = 'iw() { echo " * AP"; }\nuci() { echo %d; }\n' % self.override
        result = subprocess.run(['sh', '-s'], cwd=self.root, input=mocks + self.script,
                                capture_output=True, text=True, timeout=10)
        self.assertNotIn(self.lan.hex(':'), result.stdout + result.stderr)
        self.assertNotIn(self.radio.hex(':'), result.stdout + result.stderr)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        self.assertIn(marker, result.stdout)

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
        self.write('tmp/sysinfo/board_name', 'other')
        self.check_result(2, 'STOP')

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

"""Prepare the Rev. B AP and its separate, read-only diagnostic device tree."""
import argparse
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import runpy


src = Path(__file__).resolve().parents[1]/'device'
root = Path('/work/src')
ramips = root/'target/linux/ramips'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--signing', action='store_true', help='provision the local signing key after building host tools')
args = parser.parse_args()
if Path.cwd() != root or not __debug__:
    raise SystemExit('Run in /work/src using normal Python')
if args.signing:
    # APK has a separate keypair. Use the standard OpenWrt firmware signer and verifier.
    os.umask(0o077)
    host = root/'staging_dir/host/bin'
    os.environ['PATH'] = str(host) + os.pathsep + os.environ['PATH']
    secret, public, cert = [root/name for name in ('key-build', 'key-build.pub', 'key-build.ucert')]
    trust = root/'files/etc/opkg/keys'
    if not any(path.exists() for path in (secret, public, cert, trust)):
        subprocess.run([host/'usign', '-G', '-s', secret, '-p', public, '-c', 'HN2B firmware'], check=True)
    if not secret.is_file() or not public.is_file():
        raise SystemExit('Incomplete keypair: restore the existing signer, do not rotate silently')
    fingerprint = subprocess.check_output([host/'usign', '-F', '-p', public], text=True).strip()
    if subprocess.check_output([host/'usign', '-F', '-s', secret], text=True).strip() != fingerprint:
        raise SystemExit('Signing key mismatch')
    if trust.exists() and list(trust.iterdir()) != [trust/fingerprint]:
        raise SystemExit('Unexpected firmware trust store')
    subprocess.run([host/'ucert', '-I', '-c', cert, '-p', public, '-s', secret], check=True)
    trust.mkdir(parents=True, exist_ok=True)
    copyfile(public, trust/fingerprint)
    for directory in (trust.parent, trust):
        directory.chmod(0o755)
    (trust/fingerprint).chmod(0o644)
    raise SystemExit(0)
for feed, commit in {'luci':'4574ce50db23612dffab7edd4ea2c3ac4bdc72c6', 'packages':'68f46d5b72031fee03fb43cce1ec09899c4e7dc2'}.items():
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root/'feeds'/feed, text=True).strip() == commit
runpy.run_path(str(Path(__file__).with_name('prepare.py')))
old = 'wl-wn570hn2b-diag'
# This is a stable compatibility ID, not a release number to bump on each build.
new = 'wl-wn570hn2b-v6'
mk = ramips/'image/mt76x8.mk'
if f'define Device/wavlink_{new}\n' not in mk.read_text():
    with mk.open('a') as f:
        f.write(f'''
define Build/append-hn2b-ram-dtb
	cat $(KDIR)/image-mt7628an_wavlink_{new}-ram.dtb >> $@
endef

define Device/wavlink_{new}
  IMAGE_SIZE := 7296k
  DEVICE_VENDOR := WAVLINK
  DEVICE_MODEL := WL-WN570HN2 Rev B AP v6
  DEVICE_DTS := mt7628an_wavlink_{new} mt7628an_wavlink_{new}-ram
  KERNEL_INITRAMFS := kernel-bin | append-hn2b-ram-dtb | lzma | uImage lzma
  SUPPORTED_DEVICES := wavlink,{new}
  IMAGES := recovery.bin sysupgrade.bin
  IMAGE/recovery.bin := append-kernel | append-rootfs | pad-rootfs | check-size
  IMAGE/sysupgrade.bin := append-kernel | append-rootfs | pad-rootfs | append-metadata | check-size
endef
TARGET_DEVICES += wavlink_{new}
''')
net = ramips/'mt76x8/base-files/etc/board.d/02_network'
if f'wavlink,{new}' not in net.read_text():
    net.write_text(net.read_text().replace(f'wavlink,{old}', f'wavlink,{new}|\\\n\twavlink,{old}'))
dts = (src/f'mt7628an_wavlink_{old}.dts').read_text().replace(old,new).replace('wired diagnostics only','AP v6, SquashFS')
start = dts.index('/* No unverified')
dts = dts[:start] + '''/* Rev. B LAN is at 0x28; 0x2e is the OEM WAN address. */
&ethernet {
    nvmem-cells = <&macaddr_factory_28>;
    nvmem-cell-names = "mac-address";
};

&wmac {
    status = "okay";
    nvmem-cells = <&eeprom_factory_0>;
    nvmem-cell-names = "eeprom";
};
''' + dts[dts.index('&pcie'):]
factory = 'partition@40000 { label = "Factory"; reg = <0x40000 0x10000>; read-only; };'
assert dts.count(factory) == 1
dts = dts.replace(factory, '''partition@40000 {
                label = "Factory";
                reg = <0x40000 0x10000>;
                read-only;
                nvmem-layout {
                    compatible = "fixed-layout";
                    #address-cells = <1>;
                    #size-cells = <1>;
                    eeprom_factory_0: eeprom@0 { reg = <0 0x400>; };
                    macaddr_factory_28: macaddr@28 { reg = <0x28 6>; };
                };
            };''')
# Only the firmware partition may be split into kernel, rootfs and rootfs_data.
start = dts.index('/* OEM M70HN2B')
dts = dts[:start] + dts[dts.index('partitions {', start):]
firmware = 'partition@50000 { label = "oem-image"; reg = <0x50000 0x720000>; read-only; };'
assert dts.count(firmware) == 1
leds = (src/'hn2b-leds.dtsi').read_text()
ram = dts.replace(f'wavlink,{new}"', f'wavlink,{new}-ram"').replace('AP v6, SquashFS', 'AP v6, initramfs')
(ramips/'dts'/f'mt7628an_wavlink_{new}-ram.dts').write_text(ram + leds)
dts = dts.replace(firmware, '''partition@50000 {
                compatible = "denx,uimage";
                label = "firmware";
                reg = <0x50000 0x720000>;
            };''')
# Limit outputs to the five pins used by M70HN2B_V230718 led_switch.sh.
# GPIO 37 (power on the HA1) is not confirmed on the HN2 Rev. B.
dts += leds
(ramips/'dts'/f'mt7628an_wavlink_{new}.dts').write_text(dts)
config = root/'.config'
values = config.read_text().replace(old,new)
values += 'CONFIG_SIGNED_PACKAGES=y\n'
values = values.replace('# CONFIG_TARGET_ROOTFS_SQUASHFS is not set', 'CONFIG_TARGET_ROOTFS_SQUASHFS=y')
for name in ['kmod-leds-gpio', 'kmod-mt7603', 'wpad-basic-mbedtls', 'libustream-mbedtls',
             'px5g-mbedtls', 'uhttpd', 'uhttpd-mod-ubus', 'luci-mod-admin-full', 'luci-theme-bootstrap',
             'rpcd-mod-rrdns', 'iw', 'mtd', 'fwtool', 'ucert', 'usign', 'openwrt-keyring',
             'ca-bundle', 'uclient-fetch', 'apk-mbedtls', 'luci-app-package-manager']:
    values = values.replace(f'# CONFIG_PACKAGE_{name} is not set\n','')
    values += f'CONFIG_PACKAGE_{name}=y\n'
config.write_text(values)
# Reject missing signatures and compatibility failures even if force was requested.
platform = Path('lib/upgrade/platform.sh')
policy = (ramips/'mt76x8/base-files'/platform).read_text()
assert policy.count('REQUIRE_IMAGE_METADATA=1') == 1
assert policy.count('platform_check_image() {\n\treturn 0') == 1
policy = policy.replace('REQUIRE_IMAGE_METADATA=1', 'REQUIRE_IMAGE_METADATA=1\nREQUIRE_IMAGE_SIGNATURE=1')
policy = policy.replace('platform_check_image() {\n\treturn 0', '''platform_check_image() {
	[ "$(board_name)" = 'wavlink,wl-wn570hn2b-v6' ] || return 74
	[ -x /sbin/mtd ] || return 74
	grep -Eq '^mtd[0-9]+: 00720000 00010000 "firmware"$' /proc/mtd || return 74
	[ -f "$1" ] && [ "$(wc -c < "$1")" -le 7471104 ] || return 74
	return 0''')
validator = Path('usr/libexec/validate_firmware_image')
validation = (root/'package/base-files/files'/validator).read_text()
for result in ('FWTOOL_SIGNATURE', 'FWTOOL_DEVICE_MATCH'):
    guard = f'[ "${result}" -ne 0 ] && notify_firmware_invalid'
    assert validation.count(guard) == 1
    validation = validation.replace(guard, guard.replace('invalid', 'broken'))
for path, text in [(platform, policy), (validator, validation)]:
    out = root/'files'/path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    out.chmod(0o755)

etc = root/'files/etc'
network = etc/'config/network'
network.write_text(network.read_text().replace("config interface 'lan'\n    option device 'eth0'", """config device
    option name 'br-lan'
    option type 'bridge'
    list ports 'eth0'

config interface 'lan'
    option device 'br-lan'"""))
system = etc/'config/system'
defaults = system.read_text().replace('hn2b-diag','OpenWrt')
for led, device in [('ethernet', 'eth0'), ('wifi', 'phy0-ap0')]:
    defaults += f'''
config led 'led_{led}'
    option name '{led.title()}'
    option sysfs 'green:{led}'
    option trigger 'netdev'
    option dev '{device}'
    option mode 'link tx rx'
'''
system.write_text(defaults)

# Use the stock LED service and LuCI's existing system config reload handler.
view = Path('www/luci-static/resources/view/system/leds.js')
js = (root/'feeds/luci/modules/luci-mod-system/htdocs'/view.relative_to('www')).read_text()
anchor = "s = m.section(form.GridSection, 'led', '');"
if js.count(anchor) != 1:
    raise SystemExit('Unexpected LuCI LED view')
overlay = root/'files'/view
overlay.parent.mkdir(parents=True, exist_ok=True)
overlay.write_text(js.replace(anchor, """s = m.section(form.TypedSection, 'system');
		s.anonymous = true;
		s.addremove = false;
		o = s.option(form.Flag, 'leds_off', _('Turn off all controllable LEDs'),
			_('Overrides LED actions until unchecked. Power and boot indicators may remain lit.'));
		o.default = o.disabled;

		""" + anchor))
# This profile does not use LuCI's stock LAN address after a reset or clean upgrade.
flash = view.with_name('flash.js')
js = (root/'feeds/luci/modules/luci-mod-system/htdocs'/flash.relative_to('www')).read_text()
assert js.count("'192.168.1.1'") == 3
js = js.replace("'192.168.1.1'", "'192.168.10.1'")
# Upstream only disables Continue in the forceable branch. This AP never offers force.
start = js.index('if ((!is_valid || is_too_big')
end = js.index("body.push(E('div', { 'class': 'right' }", start)
js = js[:start] + 'cntbtn.disabled = !is_valid || is_too_big || res[2].code !== 0;\n\n\t\t\t\t' + js[end:]
start = js.index('opts.force[0].addEventListener')
end = js.index('opts.keep[0].addEventListener', start)
js = js[:start] + js[end:]
js = ''.join(line for line in js.splitlines(keepends=True) if '--force' not in line and 'is_forceable =' not in line)
(root/'files'/flash).write_text(js)
# Keep all IP forwarding disabled; wireless clients should only use layer 2.
(etc/'sysctl.d').mkdir(exist_ok=True)
(etc/'sysctl.d/99-hn2b.conf').write_text('net.ipv4.ip_forward=0\nnet.ipv6.conf.all.forwarding=0\n')
# No initial SSID. OpenWrt's mac80211 detection creates disabled interfaces.
(etc/'config/uhttpd').write_text('''config uhttpd 'main'
    list listen_http '0.0.0.0:80'
    list listen_https '0.0.0.0:443'
    option redirect_https '1'
    option home '/www'
    option rfc1918_filter '1'
    option max_requests '2'
    option max_connections '8'
    option cgi_prefix '/cgi-bin'
    option ubus_prefix '/ubus'
    option cert '/etc/uhttpd.crt'
    option key '/etc/uhttpd.key'

config cert 'defaults'
    option days '365'
    option key_type 'ec'
    option ec_curve 'P-256'
    option commonname 'hn2b-aptest'
''')

"""Generate the Rev. B SquashFS candidate in an isolated OpenWrt checkout."""
from pathlib import Path
import subprocess
import runpy


src = Path(__file__).resolve().parent
root = Path('/work/src')
ramips = root/'target/linux/ramips'
for feed, commit in {'luci':'4574ce50db23612dffab7edd4ea2c3ac4bdc72c6', 'packages':'68f46d5b72031fee03fb43cce1ec09899c4e7dc2'}.items():
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root/'feeds'/feed, text=True).strip() == commit
runpy.run_path(str(src/'prepare.py'))
old = 'wl-wn570hn2b-diag'
new = 'wl-wn570hn2b-v5'
mk = ramips/'image/mt76x8.mk'
if f'define Device/wavlink_{new}\n' not in mk.read_text():
    with mk.open('a') as f:
        f.write(f'''
define Device/wavlink_{new}
  IMAGE_SIZE := 7296k
  DEVICE_VENDOR := WAVLINK
  DEVICE_MODEL := WL-WN570HN2 Rev B AP v5
  IMAGES := recovery.bin
  IMAGE/recovery.bin := append-kernel | append-rootfs | pad-rootfs | check-size
endef
TARGET_DEVICES += wavlink_{new}
''')
net = ramips/'mt76x8/base-files/etc/board.d/02_network'
if f'wavlink,{new}' not in net.read_text():
    net.write_text(net.read_text().replace(f'wavlink,{old}', f'wavlink,{new}|\\\n\twavlink,{old}'))
dts = (src/f'mt7628an_wavlink_{old}.dts').read_text().replace(old,new).replace('wired diagnostics only','AP v5, SquashFS')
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
dts = dts.replace(firmware, '''partition@50000 {
                compatible = "denx,uimage";
                label = "firmware";
                reg = <0x50000 0x720000>;
            };''')
# Limit outputs to the five pins used by M70HN2B_V230718 led_switch.sh.
# GPIO 37 (power on the HA1) is not confirmed on the HN2 Rev. B.
dts += (src/'hn2b-leds.dtsi').read_text()
(ramips/'dts'/f'mt7628an_wavlink_{new}.dts').write_text(dts)
config = root/'.config'
values = config.read_text().replace(old,new)
values = values.replace('CONFIG_TARGET_ROOTFS_INITRAMFS=y', '# CONFIG_TARGET_ROOTFS_INITRAMFS is not set')
values = values.replace('CONFIG_TARGET_INITRAMFS_COMPRESSION_LZMA=y\n', '')
values = values.replace('# CONFIG_TARGET_ROOTFS_SQUASHFS is not set', 'CONFIG_TARGET_ROOTFS_SQUASHFS=y')
for name in ['kmod-leds-gpio','kmod-mt7603','wpad-basic-mbedtls','libustream-mbedtls','px5g-mbedtls','uhttpd','uhttpd-mod-ubus','luci-mod-admin-full','luci-theme-bootstrap','rpcd-mod-rrdns','iw']:
    values = values.replace(f'# CONFIG_PACKAGE_{name} is not set\n','')
    values += f'CONFIG_PACKAGE_{name}=y\n'
config.write_text(values)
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

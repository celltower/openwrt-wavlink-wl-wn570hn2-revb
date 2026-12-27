"""Install the wired-only profile in an isolated checkout of OpenWrt."""
from pathlib import Path
from shutil import copyfile
from subprocess import check_output

root = Path('/work/src')
src = Path(__file__).resolve().parents[1]/'device'
commit = check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
if commit != '9b2171e9c4934faed2e074f9075c26686b55b505':
    raise SystemExit('Expected the checked v25.12.7 commit')
board = 'wavlink_wl-wn570hn2b-diag'
ramips = root/'target/linux/ramips'
filename = f'mt7628an_{board}.dts'
copyfile(src/filename, ramips/'dts'/filename)
mk = ramips/'image/mt76x8.mk'
if f'define Device/{board}\n' not in mk.read_text():
    with mk.open('a') as f:
        f.write(f'''
define Device/{board}
  IMAGE_SIZE := 7296k
  DEVICE_VENDOR := WAVLINK
  DEVICE_MODEL := WL-WN570HN2 Rev B diagnostics
  IMAGES :=
endef
TARGET_DEVICES += {board}
''')
network = ramips/'mt76x8/base-files/etc/board.d/02_network'
text = network.read_text()
if 'wavlink,wl-wn570hn2b-diag' not in text:
    marker = 'widora,neo-32m)'
    assert text.count(marker) == 1
    network.write_text(text.replace(marker, 'wavlink,wl-wn570hn2b-diag|\\\n\t'+marker))
(root/'.config').write_text('CONFIG_IMAGEOPT=y\nCONFIG_PREINITOPT=y\n'+(src/'diag.config').read_text())
etc = root/'files/etc'
(etc/'config').mkdir(parents=True, exist_ok=True)
# Inherit OpenWrt's stock shadow and Dropbear configuration.
if any(p.is_file() or p.is_symlink() for p in (root/'files').rglob('*')):
    raise SystemExit('Use a clean files/ overlay; never reuse personal credentials.')
(etc/'config/network').write_text('''config interface 'loopback'
    option device 'lo'
    option proto 'static'
    option ipaddr '127.0.0.1'
    option netmask '255.0.0.0'

config switch 'sw0'
    option name 'switch0'
    option reset '1'
    option enable_vlan '0'

config interface 'lan'
    option device 'eth0'
    option proto 'static'
    option ipaddr '192.168.10.1'
    option netmask '255.255.255.0'
    option delegate '0'
    option ipv6 '0'
''')
(etc/'config/system').write_text('''config system
    option hostname 'hn2b-diag'
    option timezone 'UTC'
    option log_size '32'

config timeserver 'ntp'
    option enabled '0'
    option enable_server '0'
    option use_dhcp '0'
''')

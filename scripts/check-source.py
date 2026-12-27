"""Check the source tree or Git index without printing matched data."""
import argparse
import ipaddress
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = frozenset('''
.gitignore .dockerignore README.md BUILD.md INSTALL.md TESTING.md Dockerfile
device/diag.config device/hn2b-leds.dtsi device/mt7628an_wavlink_wl-wn570hn2b-diag.dts
scripts/prepare.py scripts/prepare-ap.py scripts/verify.py scripts/check-source.py
tests/test-device.sh tests/test-device.py tests/test-upgrade.py
'''.split())
PATTERNS = {
    'hardware address': r'\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b',
    'personal home path': r'/(?:Users|home)/[^/\s]+/|[A-Z]:\\Users\\',
    'email': r'[\w.+-]+@[\w.-]+\.[a-z]{2,}',
    'embedded credentials': r'https?://[^/\s@]+@|-----BEGIN [ A-Z]*PRIVATE KEY-----|\b(?:ssh-ed25519|ssh-rsa)\s+[A-Za-z0-9+/]{20,}',
    'token or password hash': r'\b(?:gh[pousr]_|github_pat_)[a-z0-9_]{15,}|\$[156]\$[./a-z0-9]{2,}\$[./a-z0-9]{16,}',
    # The HTTPS service references a file generated on first boot, not a key value.
    'device setting': r"(?im)^\s*option\s+(?!key\s+'/etc/uhttpd\.key'[ \t]*$)(?:key|password|macaddr|ssid)\s+\S+",
}


def inspect(name, data):
    if name not in ALLOWED or b'\0' in data:
        raise SystemExit('Unexpected path or binary data. Inspect the source directory privately.')
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise SystemExit(f'Not UTF-8: {name}') from None
    for category, pattern in PATTERNS.items():
        if re.search(pattern, text, re.IGNORECASE):
            raise SystemExit(f'{name}: possible {category}')
    for value in re.findall(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])', text):
        if name in {'scripts/prepare-ap.py', 'scripts/check-source.py'} and value == '192.168.1.1':  # Stock LuCI reconnect target
            continue
        if value not in {'0.0.0.0', '127.0.0.1', '255.0.0.0', '255.255.255.0', '192.168.10.1', '192.168.10.10', '192.168.10.255'}:
            try:
                ipaddress.IPv4Address(value)
            except ValueError:
                continue
            raise SystemExit(f'{name}: unexpected IP address')


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', action='store_true', help='check the complete staged snapshot')
    args = parser.parse_args()
    if args.index:
        names = {path.decode() for path in git('ls-files', '-z').split(b'\0') if path}
    else:
        names = set()
        directories = {ROOT / Path(name).parent for name in ALLOWED}
        for directory in directories:
            if directory.is_symlink() or not directory.is_dir():
                raise SystemExit('Missing or unsafe source directory.')
            for path in directory.iterdir():
                if path != ROOT/'.git' and path not in directories:
                    names.add(path.relative_to(ROOT).as_posix())
    if names != ALLOWED:
        raise SystemExit('Unexpected or missing files. Inspect locally; do not upload.')
    for name in sorted(names):
        if args.index:
            if not git('ls-files', '-s', '--', name).startswith(b'100644 '):
                raise SystemExit(f'Unexpected file mode: {name}')
            data = git('show', ':' + name)
        else:
            path = ROOT/name
            if path.is_symlink() or not path.is_file():
                raise SystemExit(f'Not a regular source file: {name}')
            data = path.read_bytes()
        inspect(name, data)
    print(f'{len(names)} source files passed basic privacy checks. Manual review still required.')


if __name__ == '__main__':
    main()

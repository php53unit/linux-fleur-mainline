"""Run on Debian 13 arm64 with curl, unzip, g++, libnode-dev and the original DEB in Downloads."""
import pulse_mobile
import hashlib
import json
import mmap
from pathlib import Path
import shutil
import struct
import subprocess

work = Path(__file__).resolve().parent / '.gtpulse-build'
work.mkdir(exist_ok=True)
if subprocess.check_output(['dpkg', '--print-architecture'], text=True).strip() != 'arm64':
    raise SystemExit('Build on Debian arm64')

def verify(path, digest):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise ValueError(f'Unexpected SHA256 for {path}')

def fetch(url, name, digest):
    path = work / name
    if not path.exists():
        subprocess.run(['curl', '-fsSL', '--retry', '2', url, '-o', path], check=True)
    verify(path, digest)
    return path

deb = Path.home() / 'Downloads/GTPulse-1.3.0-amd64.deb'
verify(deb, '5fac456c4130e0160b079033bb0ac0a8a87a150cebb0014af6f479af0d225b59')
if not (work / 'base/opt/GTPulse/resources/webapp.asar').exists():
    subprocess.run(['dpkg-deb', '-x', deb, work / 'base'], check=True)
for name, url, digest in [
    ('seshat', '@matrix-org/seshat-linux-arm64/-/seshat-linux-arm64-6.0.1.tgz',
     'a954347fbb441eb02018fc3815fe5e925fea540a7633b5839bc11fdf2e24b675'),
    ('pkcs17', 'pkcs11js/-/pkcs11js-2.1.7.tgz',
     '07779bef46c042a12b4e53ae42656d6d5c2ea3fcc667ca0889445143ed62e3b4'),
]:
    archive = fetch('https://registry.npmjs.org/' + url, name + '.tgz', digest)
    (work / name).mkdir(exist_ok=True)
    subprocess.run(['tar', 'xf', archive, '-C', work / name], check=True)
if not (work / 'pkcs11.node').exists():
    subprocess.run(['g++', '-std=c++17', '-shared', '-fPIC', '-O2', '-DNAPI_DISABLE_CPP_EXCEPTIONS',
                    '-I/usr/include/node', '-Iincludes', 'src/dl.cpp', 'src/common.cpp', 'src/main.cpp',
                    '-o', work / 'pkcs11.node'], cwd=work / 'pkcs17/package', check=True)
zipname = 'electron-v45.6.1-linux-arm64.zip'
runtime = fetch('https://github.com/electron/electron/releases/download/v45.6.1/' + zipname,
                zipname, '1943c907c218ad10579a0cab7b2a0e19c4ad3c3c0206f571de58b1cdba536213')
root = work / 'root'
app = root / 'opt/GTPulse'
app.mkdir(parents=True, exist_ok=True)
subprocess.run(['unzip', '-qo', runtime, '-d', app], check=True)
res = app / 'resources'
source = work / 'base/opt/GTPulse/resources'
binary = app / 'gtpulse'
if (app / 'electron').exists():
    (app / 'electron').rename(binary)

# Preserve the release's Electron fuse settings, including disabled Node and inspector flags.
with binary.open('r+b') as f, mmap.mmap(f.fileno(), 0) as exe:
    marker = b'dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX\x01\x09'
    pos = exe.find(marker)
    if pos < 0:
        raise ValueError('Unexpected Electron fuse format')
    pos += len(marker)
    exe[pos:pos+9] = b'010011001'

shutil.copytree(work / 'base/usr', root / 'usr', dirs_exist_ok=True)
shutil.copytree(source / 'build', res / 'build', dirs_exist_ok=True)
pulse_mobile.install()
modules = res / 'app.asar.unpacked/node_modules'
shutil.copytree(source / 'app.asar.unpacked/node_modules/pkcs11js', modules / 'pkcs11js', dirs_exist_ok=True)
shutil.copyfile(work / 'pkcs11.node', modules / 'pkcs11js/build/Release/pkcs11.node')
shutil.copytree(work / 'seshat/package', modules / '@matrix-org/seshat-linux-arm64', dirs_exist_ok=True)

# Only external files changed, so all packed offsets remain valid.
with (source / 'app.asar').open('rb') as src, (res / 'app.asar').open('wb') as dst:
    _, size, _, length = struct.unpack('<4I', src.read(16))
    header = json.loads(src.read(length))
    org = header['files']['node_modules']['files']['@matrix-org']['files']
    org['seshat-linux-arm64'] = org.pop('seshat-linux-x64')
    def refresh(entry, path):
        if 'files' in entry:
            for name, child in entry['files'].items():
                refresh(child, path / name)
        elif entry.get('unpacked'):
            data = path.read_bytes()
            entry['size'] = len(data)
            info = entry['integrity']
            block = info['blockSize']
            info['hash'] = hashlib.sha256(data).hexdigest()
            info['blocks'] = [hashlib.sha256(data[i:i+block]).hexdigest() for i in range(0,len(data),block)]
    refresh(header, res / 'app.asar.unpacked')
    payload = json.dumps(header, separators=(',',':'), ensure_ascii=False).encode()
    padded = (len(payload)+3) & ~3
    dst.write(struct.pack('<4I', 4, padded+8, padded+4, len(payload)))
    dst.write(payload.ljust(padded,b'\0'))
    src.seek(8+size)
    shutil.copyfileobj(src,dst)

launcher = root / 'usr/bin/gtpulse'
launcher.parent.mkdir(exist_ok=True)
launcher.write_text("""#!/bin/sh
exec /opt/GTPulse/gtpulse --ozone-platform=wayland --enable-wayland-ime --touch-events=enabled "$@"
""")
launcher.chmod(0o755)
desktop = root / 'usr/share/applications/glasstechchat.desktop'
desktop.write_text(desktop.read_text().replace('/opt/GTPulse/gtpulse','/usr/bin/gtpulse') + '\nX-Purism-FormFactor=Workstation;Mobile;\n')
control = root / 'DEBIAN/control'
control.parent.mkdir(exist_ok=True)
control.write_text(f"""Package: gtpulse
Version: 1.3.0-1+phosh4
Architecture: arm64
Maintainer: Local build <phosh@localhost>
Section: net
Priority: optional
Installed-Size: {subprocess.check_output(['du','-sk',root],text=True).split()[0]}
Depends: libc6 (>= 2.41), libstdc++6, libgtk-3-0t64, libnotify4, libnss3, libxss1, libxtst6, xdg-utils, libatspi2.0-0t64, libuuid1, libsecret-1-0, libasound2t64, libgbm1, libwayland-client0
Conflicts: glasstechchat
Replaces: glasstechchat
Description: GTPulse for Phosh on ARM64
 Local Debian build of the GlassTech Matrix desktop client.
""")
subprocess.run(['dpkg-deb','--root-owner-group','-Zgzip','-z3','--threads-max=2','--build',root,work.parent/'GTPulse-1.3.0-phosh-arm64.deb'],check=True)

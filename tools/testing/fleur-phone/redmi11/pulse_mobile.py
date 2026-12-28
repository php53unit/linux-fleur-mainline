"""Apply the Phosh layout to a fresh GTPulse 1.3.0 webapp, replacing the archive atomically."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import struct
import tempfile

HERE = Path(__file__).resolve().parent
WORK = HERE / '.gtpulse-build'


def rewrite(source, destination, transform):
    """Append replacements and update the Chromium Pickle header and integrity blocks."""
    with source.open('rb') as src, tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as dst:
        _, size, _, length = struct.unpack('<4I', src.read(16))
        tree = json.loads(src.read(length))
        start = size + 8
        offset = os.fstat(src.fileno()).st_size - start
        additions = []

        def entry(path):
            node = tree
            for part in path.split('/'):
                node = node['files'].setdefault(part, {})
            return node

        def read(path):
            node = entry(path)
            src.seek(start + int(node['offset']))
            return src.read(node['size']).decode()

        def write(path, text):
            nonlocal offset
            data = text.encode()
            chunk = 4194304
            entry(path).update(size=len(data), offset=str(offset), integrity=dict(
                algorithm='SHA256', hash=hashlib.sha256(data).hexdigest(), blockSize=chunk,
                blocks=[hashlib.sha256(data[i:i+chunk]).hexdigest() for i in range(0, len(data), chunk)]))
            additions.append(data)
            offset += len(data)

        transform(read, write)
        header = json.dumps(tree, separators=(',', ':'), ensure_ascii=False).encode()
        padded = (len(header)+3) & ~3
        dst.write(struct.pack('<4I', 4, padded+8, padded+4, len(header)))
        dst.write(header.ljust(padded, b'\0'))
        src.seek(start)
        shutil.copyfileobj(src, dst)
        dst.writelines(additions)
        os.fchmod(dst.fileno(), 0o644)
    os.replace(dst.name, destination)


def patch(read, write):
    index = read('index.html')
    bundle = 'bundles/4e4bdcc31e52ea5c9eea/element-web-app.js'
    app = read(bundle)
    # Skip the desktop split-pane controller on phones. It otherwise makes the list inert.
    changes = {
        'const d=t?void 0:this.getResizerViewModel()':
            'const d=t||window.matchMedia("(max-width: 899px)").matches?void 0:this.getResizerViewModel()',
        'className:"mx_RoomView_wrapper"},e)':
            'className:"mx_RoomView_wrapper"},s.createElement("button",{type:"button",className:"phosh-back","aria-label":"К списку чатов",onClick:()=>document.documentElement.dataset.pulsePane="list"},"Чаты"),e)',
    }
    for old, new in changes.items():
        if app.count(old) != 1:
            raise ValueError('Unexpected GTPulse bundle: '+old)
        app = app.replace(old, new)
    write(bundle, app)
    write('index.html', index.replace('</head>', '<link rel="stylesheet" href="phosh.css"><script defer src="phosh.js"></script></head>'))
    for ext in ('css', 'js'):
        write('phosh.'+ext, (HERE / ('pulse-mobile.'+ext)).read_text())


def install():
    rewrite(WORK/'base/opt/GTPulse/resources/webapp.asar',
            WORK/'root/opt/GTPulse/resources/webapp.asar', patch)


if __name__ == '__main__':
    install()

"""Exercise real UNIX datagrams in a private network, with stub HAL credentials."""
import os
import socket
import tempfile
import time
import threading
from pathlib import Path
from unittest.mock import patch
import engine
import waygps

assert os.getuid() == 0
with tempfile.TemporaryDirectory() as tmp:
    marker = Path(tmp)/'alive'
    marker.touch()
    waygps.EVENTS = tmp+'/events'
    for name in ('HAL','CONTROL'):
        setattr(waygps,name,getattr(waygps,name).replace(b'mtk_',b'tst_'))
    os.chmod(tmp,0o711)
    hal = socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
    hal.bind(waygps.HAL)
    hal.settimeout(.4)
    def send(uid,addr,data):
        pid = os.fork()
        if not pid:
            os.setgroups([])
            os.setgid(uid)
            os.setuid(uid)
            with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as s:
                s.sendto(data,addr)
            os._exit(0)
        assert os.waitpid(pid,0)[1]==0
    with patch('waygps.os.readlink',return_value='/vendor/bin/hw/fleur-hidl421'):
        t = threading.Thread(target=waygps.serve,args=(marker,),daemon=True)
        t.start()
        time.sleep(.1)
        assert t.is_alive()
        for op in (engine.START,engine.STOP):
            send(1000,waygps.CONTROL,op)
            time.sleep(.1)
            send(1021,waygps.EVENTS,b'gnss-test')
            try:
                data=hal.recv(128)
            except TimeoutError:
                data=None
            assert data == (b'gnss-test' if op == engine.START else None)
        marker.unlink()
        t.join(2)
        assert not t.is_alive()
print('Waydroid start, event forwarding and stop OK')

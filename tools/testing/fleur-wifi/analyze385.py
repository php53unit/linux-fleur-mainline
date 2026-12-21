"""Проверка аппаратного кадра v385: замер ACK при включённом изолированном CONN."""
from pathlib import Path
import re
import sys

from lk355 import require
from receive345 import valid

frame = Path(sys.argv[1]).read_bytes().strip()
require(valid(frame), "frame")
match = re.search(
    rb" conn=(\w+(?:-\w+)?) pre=([01]{2}:[0-9a-f]{2}) pulse=([01]{2}) "
    rb"mid=([0-9a-f]{5}:[0-9a-f]{5}) on=([01]{2}):([0-9a-f]{5}):([0-9a-f]{5}) "
    rb"post=([01]{2}:[0-9a-f]{2}) bus=([0-9a-f]{5}:[0-9a-f]{5})~"
    rb"([0-9a-f]{5}:[0-9a-f]{5}) rst=([01]:[01]) v18=(\w+):(\w+)", frame)
require(match, "fields")
(status, pre, pulse, mid, on_sta, on_prot, on_ack, post, pre_bus, post_bus,
 rst, pre_v18, post_v18) = match.groups()
require(status == b"ok" and pre == b"00:12" and post == b"00:12" and
        pulse == b"11" and mid == b"56000:56000" and on_sta == b"11" and
        on_prot == b"00000" and pre_bus == post_bus and
        rst == b"1:1" and pre_v18 == b"off" and post_v18 == b"off", "state")
print("V385_LIVE_OK pre=%s pulse=%d%d mid=%s on=%s:%s:%s post=%s bus=%s rst=%s v18=%s" % (
    pre.decode(), pulse[0] - 48, pulse[1] - 48, mid.decode(), on_sta.decode(),
    on_prot.decode(), on_ack.decode(), post.decode(), pre_bus.decode(),
    rst.decode(), pre_v18.decode()))

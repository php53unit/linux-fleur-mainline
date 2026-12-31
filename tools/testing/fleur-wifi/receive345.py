"""Чтение одного проверенного отчёта из указанного последовательного порта."""
import hashlib
import os
import re
import select
import sys
import termios
import time
import tty


def valid(line):
    body, _, digest = line.partition(b" sha256=")
    if hashlib.sha256(body).hexdigest().encode() != digest:
        return False
    stp_failed = False
    if body.startswith(b"MIEL410 "):
        body, _, cal = body.partition(b" cal410=")
        if cal and not re.fullmatch(rb"none|h[0-9a-f]{8}|d(?:[0-9a-f]{2}){1,114}|w0214[0-9a-f]{8}|x[0-9a-f]{12}", cal):
            return False
        parsed = re.fullmatch(rb"MIEL410 (slot=B .+ probe409=[^ ]+) stp410=([a-z]{2,8}):"
                              rb"(0|-[1-9][0-9]{0,3}):([0-9a-f]{2,3})", body)
        if not parsed or body.count(b" stp410=") != 1 or body.count(b" probe409=") != 1:
            return False
        previous, step, ret, bits = parsed.groups()
        if step in (b"ready", b"lease"):
            if cal not in (b"w021402000000", b"w021402000001", b"x02142a020000", b"x02142a020001"):
                return False
        elif step != b"cal" and cal not in (b"", b"none"):
            return False
        idle = previous.endswith(b" probe409=idle:0:00000000")
        if step == b"ready":
            if ret != b"0" or bits not in (b"1f", b"1ff") or idle or not re.search(rb" owner=(wlan0|quarantine):", previous):
                return False
        elif step in (b"idle", b"absent"):
            if ret != b"0" or bits != b"00" or re.search(rb" owner=(wlan0|quarantine):", previous):
                return False
        else:
            masks = {b"btif": b"00", b"query": b"00", b"mode": b"01",
                     b"full": b"03", b"chip": b"07", b"adie": b"0f", b"coex": b"1f", b"tssi": b"3f", b"ant": b"7f"}
            allowed = {b"cal": (b"0f", b"ff"), b"lease": (b"1f", b"1ff")}
            if bits not in allowed.get(step, (masks.get(step),)) or not -4095 <= int(ret) < 0 or not idle or \
                    b" owner=quarantine:-117:1 scan=skipped " not in previous:
                return False
            stp_failed = True
        body = b"MIEL409 " + previous
    if body.startswith(b"MIEL409 "):
        m = re.fullmatch(rb"MIEL409 (slot=B .+) probe409=([a-z]{2,12}):"
                         rb"(0|-?[1-9][0-9]{0,9}):([0-9a-f]{8})", body)
        if not m:
            return False
        previous, stage, code, detail = m.groups()
        if not -(1 << 31) <= int(code) < 1 << 31:
            return False
        if b" owner=wlan0:0:1 " in previous:
            if (stage, code, detail) != (b"ready", b"0", b"00000000"):
                return False
        elif b" owner=quarantine:-117:1 " in previous:
            failures = (b"wmt callback hif bus create irq wake adapter alloc own noack nic rings "
                        b"eco download fwmap tail fwbus sections fwstart fwready cap prereg "
                        b"register proc sys met reset parent startalloc starttc starttx startbus "
                        b"startrx startwait startlen startnoack starteid startseq startstatus "
                        b"txpending startpoll rxdesc rxsegment").split()
            if not stp_failed and (stage not in failures or code == b"0"):
                return False
            if stage == b"own" and code == b"-110" and not int(detail, 16) & 2:
                return False
            if stage in (b"startpoll", b"rxdesc", b"startwait") and code != b"-110":
                return False
            if stage == b"rxdesc" and int(detail, 16) >= 16:
                return False
            if stage == b"rxsegment" and code != b"-71":
                return False
            if stage == b"txpending":
                tx, dma = divmod(int(detail, 16), 65536)
                if code not in (b"-110", b"-5", b"-22"):
                    return False
                if code == b"-110" and (max(tx, dma) >= 512 or tx == dma):
                    return False
            if stage in (b"starteid", b"startseq", b"startstatus"):
                expected, eid, seq, status = bytes.fromhex(detail.decode("ascii"))
                if stage == b"starteid":
                    if eid == 1 or code != b"-71" or status:
                        return False
                elif stage == b"startseq":
                    if eid != 1 or seq == expected or code != b"-116" or status:
                        return False
                elif eid != 1 or seq != expected or not status or code != b"-121":
                    return False
        elif stage not in (b"absent", b"idle") or code != b"0" or detail != b"00000000":
            return False
        body = b"MIEL408 " + previous
    if body.startswith(b"MIEL408 "):
        match = re.fullmatch(
            rb"MIEL408 (slot=B .+) smc408=([0-5]):([0-4]):"
            rb"(absent|idle|conduit|control|gps|initial|lease|mismatch|order|set|partial|unproven|reject4)", body)
        if not match:
            return False
        previous, calls, groups, state = match.groups()
        counts = (int(calls), int(groups))
        if not 0 <= counts[0] - counts[1] <= 1:
            return False
        if state in (b"absent", b"idle", b"conduit", b"initial") and counts != (0, 0):
            return False
        if state in (b"reject4", b"unproven") and counts != (5, 4):
            return False
        if state == b"set" and not (1 <= counts[0] <= 4 and counts[1] == counts[0] - 1):
            return False
        if state == b"partial" and not (1 <= counts[0] == counts[1] <= 3):
            return False
        if state != b"reject4" and re.search(rb" owner=(wlan0|quarantine):", previous):
            return False
        if b" owner=quarantine:" in previous and b" load=wlan-drain-fail " not in previous:
            return False
        body = b"MIEL407 " + previous
    if body.startswith(b"MIEL407 "):
        match = re.fullmatch(
            rb"MIEL407 (slot=B .+) step=(none|miel-emi|miel-diag|wmt_build_in_adapter|"
            rb"btif|wmt_drv|wmt_chrdev_wifi|wlan_drv_gen4m|conn405) "
            rb"owner=(absent|(?:session|init|emi27|emi18|axi|conn|probe):-[1-9][0-9]{0,3}:0|"
            rb"quarantine:-117:1|wlan0:0:1) scan=(skipped|error|ok:[0-9]{1,5})", body)
        if not match:
            return False
        previous, step, owner, scan = match.groups()
        if owner != b"absent" and step != b"conn405":
            return False
        if owner != b"wlan0:0:1" and scan != b"skipped":
            return False
        if owner == b"wlan0:0:1" and b" load=ok " not in previous:
            return False
        body = b"MIEL406 " + previous
    if body.startswith(b"MIEL406 "):
        pair = rb"(?:unknown|[0-9a-f]{8}:[0-9a-f]{8})"
        match = re.fullmatch(rb"(MIEL406 .+) axidbg=" + pair + b"/" + pair, body)
        if not match:
            return False
        body = b"MIEL405" + match[1][7:]
    if body.startswith(b"MIEL405 "):
        if re.search(rb" load=(?!unavailable$|blocked:[a-z0-9-]+$)", body):
            body, count = re.subn(rb"(?<= emi=[0-9a-f]) emimap=[0-9a-f]{5}(?::[0-9a-f]{5}){3}(?= wc=)", b"", body)
            if count != 1:
                return False
        body = b"MIEL404" + body[7:]
    if body.startswith(b"MIEL404 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|"
                rb"v33-on-fail|v33-verify-fail|v28-on-fail|v28-verify-fail|"
                rb"rail-verify-fail|pin-fail|"
                rb"pulse-timeout|pwr-fail|act-fail|clear-on-timeout|"
                rb"rel-fail|ccu-fail|chip-fail|cfg-fail|adie-fail|"
                rb"key-fail|fw-load-fail|emi-fail|rf-restore-fail|mcu-pre-fail|"
                rb"mcu-deassert-fail|mcu-timeout|mcu-fault|wlan-handoff-fail|wlan-drain-fail|mcu-assert-fail|"
                rb"cfg-restore-fail|ccu-restore-fail|pin-restore-fail|"
                rb"key-restore-fail|reprotect-timeout|restore-timeout|"
                rb"v18-off-fail|v28-off-fail|v33-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"v33=[0-9a-f]:[0-9a-f]:[0-9a-f] "
                rb"v28=[0-9a-f]:[0-9a-f]:[0-9a-f] "
                rb"raw33=[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}:"
                rb"[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"raw28=[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"key=[0-9a-f]{8} keyf=[0-9a-f]{8} keyr=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{1,2} ccu=[0-9a-f]{8} "
                rb"pin=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{7} "
                rb"chip=[0-9a-f]{8}:[0-9a-f]:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"cfg=[0-9a-f]{3} adie=[0-9a-f]{4} rf=[0-9a-f]{2} aux=[0-9a-f]:[0-9a-f]:[0-9a-f]{2} "
                rb"emi=[0-9a-f] wc=[0-9a-f] "
                rb"mcu=[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{2}:-?[0-9]+:-?[0-9]+ "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL404 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL403 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|"
                rb"v33-on-fail|v33-verify-fail|v28-on-fail|v28-verify-fail|"
                rb"rail-verify-fail|pin-fail|"
                rb"pulse-timeout|pwr-fail|act-fail|clear-on-timeout|"
                rb"rel-fail|ccu-fail|chip-fail|cfg-fail|adie-fail|"
                rb"key-fail|fw-load-fail|emi-fail|rf-restore-fail|mcu-pre-fail|"
                rb"mcu-deassert-fail|mcu-timeout|mcu-fault|mcu-assert-fail|"
                rb"cfg-restore-fail|ccu-restore-fail|pin-restore-fail|"
                rb"key-restore-fail|reprotect-timeout|restore-timeout|"
                rb"v18-off-fail|v28-off-fail|v33-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"v33=[0-9a-f]:[0-9a-f]:[0-9a-f] "
                rb"v28=[0-9a-f]:[0-9a-f]:[0-9a-f] "
                rb"raw33=[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}:"
                rb"[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"raw28=[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"key=[0-9a-f]{8} keyf=[0-9a-f]{8} keyr=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{1,2} ccu=[0-9a-f]{8} "
                rb"pin=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{7} "
                rb"chip=[0-9a-f]{8}:[0-9a-f]:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"cfg=[0-9a-f]{3} adie=[0-9a-f]{4} rf=[0-9a-f]{2} aux=[0-9a-f]:[0-9a-f]:[0-9a-f]{2} "
                rb"emi=[0-9a-f] wc=[0-9a-f] "
                rb"mcu=[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{2}:-?[0-9]+:-?[0-9]+ "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL403 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL402 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|"
                rb"v33-on-fail|v33-verify-fail|v28-on-fail|v28-verify-fail|"
                rb"rail-verify-fail|pin-fail|"
                rb"pulse-timeout|pwr-fail|act-fail|clear-on-timeout|"
                rb"rel-fail|ccu-fail|chip-fail|cfg-fail|adie-fail|"
                rb"key-fail|fw-load-fail|emi-fail|rf-restore-fail|mcu-pre-fail|"
                rb"mcu-deassert-fail|mcu-timeout|mcu-fault|mcu-assert-fail|"
                rb"cfg-restore-fail|ccu-restore-fail|pin-restore-fail|"
                rb"key-restore-fail|reprotect-timeout|restore-timeout|"
                rb"v18-off-fail|v28-off-fail|v33-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"v33=[0-9a-f]:[0-9a-f]:[0-9a-f] "
                rb"v28=[0-9a-f]:[0-9a-f]:[0-9a-f] "
                rb"raw33=[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}:"
                rb"[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"raw28=[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"key=[0-9a-f]{8} keyf=[0-9a-f]{8} ccu=[0-9a-f]{8} "
                rb"pin=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{7} "
                rb"chip=[0-9a-f]{8}:[0-9a-f]:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"cfg=[0-9a-f]{3} adie=[0-9a-f]{4} rf=[0-9a-f]{2} aux=[0-9a-f]:[0-9a-f]:[0-9a-f]{2} "
                rb"emi=[0-9a-f] wc=[0-9a-f] "
                rb"mcu=[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{2}:-?[0-9]+:-?[0-9]+ "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL402 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL401 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|"
                rb"v33-on-fail|v33-verify-fail|v28-on-fail|v28-verify-fail|"
                rb"rail-verify-fail|pin-fail|"
                rb"pulse-timeout|pwr-fail|act-fail|clear-on-timeout|"
                rb"rel-fail|ccu-fail|chip-fail|cfg-fail|adie-fail|rf-restore-fail|mcu-pre-fail|"
                rb"mcu-deassert-fail|mcu-timeout|mcu-fault|mcu-assert-fail|"
                rb"cfg-restore-fail|ccu-restore-fail|"
                rb"pin-restore-fail|reprotect-timeout|restore-timeout|"
                rb"v18-off-fail|v28-off-fail|v33-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"v33=[0-9a-f]:[0-9a-f]:[0-9a-f] "
                rb"v28=[0-9a-f]:[0-9a-f]:[0-9a-f] "
                rb"raw33=[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}:"
                rb"[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"raw28=[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"key=[0-9a-f]{8} ccu=[0-9a-f]{8} "
                rb"pin=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{7} "
                rb"chip=[0-9a-f]{8}:[0-9a-f]:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"cfg=[0-9a-f]{3} adie=[0-9a-f]{4} rf=[0-9a-f]{2} aux=[0-9a-f]:[0-9a-f]:[0-9a-f]{2} "
                rb"mcu=[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{2}:-?[0-9]+:-?[0-9]+ "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL401 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL400 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|pin-fail|"
                rb"pulse-timeout|pwr-fail|act-fail|clear-on-timeout|"
                rb"rel-fail|ccu-fail|chip-fail|cfg-fail|adie-fail|rf-restore-fail|mcu-pre-fail|"
                rb"mcu-deassert-fail|mcu-timeout|mcu-fault|mcu-assert-fail|"
                rb"cfg-restore-fail|ccu-restore-fail|"
                rb"pin-restore-fail|reprotect-timeout|restore-timeout|"
                rb"v18-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"key=[0-9a-f]{8} ccu=[0-9a-f]{8} "
                rb"pin=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{7} "
                rb"chip=[0-9a-f]{8}:[0-9a-f]:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"cfg=[0-9a-f]{3} adie=[0-9a-f]{4} rf=[0-9a-f]{2} aux=[0-9a-f]:[0-9a-f]:[0-9a-f]{2} "
                rb"mcu=[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{2}:-?[0-9]+:-?[0-9]+ "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL400 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL399 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|pin-fail|"
                rb"pulse-timeout|pwr-fail|act-fail|clear-on-timeout|"
                rb"rel-fail|ccu-fail|chip-fail|cfg-fail|mcu-pre-fail|"
                rb"mcu-deassert-fail|mcu-timeout|mcu-fault|mcu-assert-fail|"
                rb"cfg-restore-fail|ccu-restore-fail|"
                rb"pin-restore-fail|reprotect-timeout|restore-timeout|"
                rb"v18-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"key=[0-9a-f]{8} ccu=[0-9a-f]{8} "
                rb"pin=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{7} "
                rb"chip=[0-9a-f]{8}:[0-9a-f]:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"cfg=[0-9a-f]{3} aux=[0-9a-f]:[0-9a-f]:[0-9a-f]{2} "
                rb"mcu=[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{2}:-?[0-9]+:-?[0-9]+ "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL399 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL398 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|pin-fail|"
                rb"pulse-timeout|pwr-fail|act-fail|clear-on-timeout|"
                rb"rel-fail|ccu-fail|chip-fail|cfg-fail|mcu-pre-fail|"
                rb"mcu-deassert-fail|mcu-timeout|mcu-fault|mcu-assert-fail|"
                rb"cfg-restore-fail|ccu-restore-fail|"
                rb"pin-restore-fail|reprotect-timeout|restore-timeout|"
                rb"v18-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"key=[0-9a-f]{8} ccu=[0-9a-f]{8} "
                rb"pin=[0-9a-f]{8}:[0-9a-f]{8}:[0-9a-f]{7} "
                rb"chip=[0-9a-f]{8}:[0-9a-f]:[0-9a-f]{4}:[0-9a-f]{4} "
                rb"cfg=[0-9a-f]{2} aux=[0-9a-f]:[0-9a-f]:[0-9a-f]{2} "
                rb"mcu=[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{2}:-?[0-9]+:-?[0-9]+ "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL398 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL397 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|pulse-timeout|"
                rb"pwr-fail|act-fail|clear-on-timeout|rel-fail|mcu-pre-fail|"
                rb"mcu-deassert-fail|mcu-timeout|mcu-fault|mcu-assert-fail|"
                rb"reprotect-timeout|restore-timeout|v18-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mcu=[0-9a-f]{8}:[0-9a-f]{8}:[0-9]{2}:-?[0-9]+:-?[0-9]+ "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL397 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL396 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|pulse-timeout|"
                rb"pwr-fail|act-fail|clear-on-timeout|rel-fail|reprotect-timeout|"
                rb"restore-timeout|v18-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"reprot=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL396 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL395 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|pulse-timeout|"
                rb"pwr-fail|act-fail|restore-timeout|v18-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"pulse=[01]{2} pwr=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL395 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL394 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        load = (rb"load=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|v18-on-fail|v18-verify-fail|pulse-timeout|"
                rb"act-fail|restore-timeout|v18-off-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} v18=[01]{3}:[01]{3}:[01]{3} "
                rb"pulse=[01]{2} act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5}:[01]{3} "
                rb"r=[01]{2}:[0-9a-f]{2}:[01]{3} post=[01]{2}:[0-9a-f]{2} "
                rb"bus=[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01])")
        match = re.fullmatch(rb"MIEL394 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + load, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL393 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        pulse = (rb"pulse=(?:unavailable|blocked:[a-z0-9-]+|"
                 rb"ok pre=[01]{3} on=[01]{3} off=[01]{3} "
                 rb"spm=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5} "
                 rb"ccif=[01] rst=-?[0-9]+ v18=[01]{3} "
                 rb"wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad)|"
                 rb"fail:[a-z0-9-]+ v18=(?:[01]{3}|---) ret=-?[0-9]+:-?[0-9]+)")
        match = re.fullmatch(rb"MIEL393 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm + rb" " + pulse, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL392 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        sspm = rb"sspm=(?:missing:0:0:0|present:-?[0-9]+:[0-9]+:[0-9]+)"
        match = re.fullmatch(rb"MIEL392 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4} " + sspm, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL391 "):
        vcn = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
               rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
               rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
               rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
               rb"xo=[0-3]:[0-9]{1,4} "
               rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        prov = (rb"prov=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|fail) spm=-?[0-9]+ dev=[01]{2} gate=[0-9a-f]{4} "
                rb"rst=-?[0-9]+ vcn=[01] wifi=[01] reg=[01] "
                rb"volt=-?[0-9]+ en=-?[0-9]+ v18=[01]{3})")
        match = re.fullmatch(rb"MIEL391 (slot=B .+) " + vcn + rb" " + prov +
                             rb" mods=[01]{4}", body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL390 "):
        state = (rb"vcn=(?:unavailable|blocked:[a-z0-9-]+|view-fail|"
                 rb"(?:ok|profile-fail) spm=[01]{2}:[0-9a-f]{2} "
                 rb"bus=[0-9a-f]{5}:[0-9a-f]{5} ccif=[01] rst=[01] "
                 rb"v18=[01]{3} wmt=[0-9]{1,3}:[0-9]{1,3} prof=(?:ok|bad) "
                 rb"xo=[0-3]:[0-9]{1,4} "
                 rb"raw=[0-9a-f]{4}(?::[0-9a-f]{4}){5})")
        match = re.fullmatch(rb"MIEL390 (slot=B .+) " + state, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL389 "):
        conn = (rb"conn=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|pulse-timeout|restore-timeout|"
                rb"clear-on-timeout|sample-fail|reprotect-timeout|"
                rb"reprotect-partial|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} pulse=[01]{2} mid=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r0=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r1=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r2=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r3=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"t0=[0-9a-f]{5}:[0-9a-f]{5} t1=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"t2=[0-9a-f]{5}:[0-9a-f]{5} t3=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"post=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5}~"
                rb"[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01] v18=(?:off|on|unknown):(?:off|on|unknown))")
        match = re.fullmatch(rb"MIEL389 (slot=B .+) " + conn, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL388 "):
        conn = (rb"conn=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|pulse-timeout|restore-timeout|"
                rb"clear-on-timeout|sample-fail|reprotect-timeout|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} pulse=[01]{2} mid=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r0=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r1=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r2=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"r3=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"post=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5}~"
                rb"[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01] v18=(?:off|on|unknown):(?:off|on|unknown))")
        match = re.fullmatch(rb"MIEL388 (slot=B .+) " + conn, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL387 "):
        conn = (rb"conn=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|pulse-timeout|restore-timeout|act-fail|"
                rb"clear-on-timeout|rel-fail|reprotect-timeout|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} pulse=[01]{2} mid=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"rel=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"post=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5}~"
                rb"[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01] v18=(?:off|on|unknown):(?:off|on|unknown))")
        match = re.fullmatch(rb"MIEL387 (slot=B .+) " + conn, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL386 "):
        conn = (rb"conn=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|pulse-timeout|restore-timeout|act-fail|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} pulse=[01]{2} mid=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"act=[01]{2}:[0-9a-f]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"post=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5}~"
                rb"[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01] v18=(?:off|on|unknown):(?:off|on|unknown))")
        match = re.fullmatch(rb"MIEL386 (slot=B .+) " + conn, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL385 "):
        conn = (rb"conn=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|pulse-timeout|restore-timeout|clear-on-timeout|"
                rb"reprotect-timeout|verify-fail) pre=[01]{2}:[0-9a-f]{2} pulse=[01]{2} "
                rb"mid=[0-9a-f]{5}:[0-9a-f]{5} on=[01]{2}:[0-9a-f]{5}:[0-9a-f]{5} "
                rb"post=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5}~"
                rb"[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01] v18=(?:off|on|unknown):(?:off|on|unknown))")
        match = re.fullmatch(rb"MIEL385 (slot=B .+) " + conn, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL384 "):
        conn = (rb"conn=(?:unavailable|blocked:[a-z0-9-]+|"
                rb"(?:ok|prot-timeout|pulse-timeout|restore-timeout|verify-fail) "
                rb"pre=[01]{2}:[0-9a-f]{2} pulse=[01]{2} mid=[0-9a-f]{5}:[0-9a-f]{5} "
                rb"post=[01]{2}:[0-9a-f]{2} bus=[0-9a-f]{5}:[0-9a-f]{5}~"
                rb"[0-9a-f]{5}:[0-9a-f]{5} rst=[01]:[01] v18=(?:off|on|unknown):(?:off|on|unknown))")
        match = re.fullmatch(rb"MIEL384 (slot=B .+) " + conn, body)
        if not match:
            return False
        body = b"MIEL383 " + match[1] + b" passive=unavailable"
    if body.startswith(b"MIEL383 "):
        # Полные слова передаются вместе; краткая сводка получается из них.
        full = re.fullmatch(
            rb"MIEL383 (slot=B .+) passive=ok raw=((?:[0-9a-f]{8}:){7}[0-9a-f]{8}) "
            rb"mcu_reset=([01]) vcn18=([01]{3})", body)
        if full:
            prefix, raw, reset, vcn = full.groups()
            words = [int(word, 16) for word in raw.split(b":")]
            prot = (words[0] & 0x16000) | (words[2] & 0x40000)
            ack = (words[1] & 0x16000) | (words[3] & 0x40000)
            state = (b"ok spm=%d%d:%02x bus=%05x:%05x ccif_gated=%d mcu_reset=%s vcn18=%s" %
                     ((words[5] >> 1) & 1, (words[6] >> 1) & 1, words[7] & 0x1f,
                      prot, ack, (words[4] >> 24) & 1, reset, vcn))
            body = b"MIEL381 " + prefix + b" passive=" + state
        else:
            short = re.fullmatch(rb"MIEL383 (slot=B .+) passive=(changed|unavailable)", body)
            if not short:
                return False
            body = b"MIEL381 " + short[1] + b" passive=" + short[2]
    if body.startswith(b"MIEL381 "):
        # Поля одного снимка передаются вместе. Нестабильность не равна нулю.
        match = re.fullmatch(rb"MIEL381 (slot=B .+) passive=(?:unavailable|changed|"
                             rb"ok spm=[01]{2}:[01][0-9a-f] bus=[0145][0246]000:[0145][0246]000 "
                             rb"ccif_gated=[01] mcu_reset=[01] vcn18=[01]{3})", body)
        if not match:
            return False
        body = b"MIEL378 " + match[1]
    if body.startswith(b"MIEL378 "):
        if b" emi=snapshot " in body:
            match = re.fullmatch(rb"(MIEL378 .+ apc29=[0-9a-f:]+) control31="
                                 rb"(?:match|zero|mismatch|changed|invalid)( lock=.+)", body)
            if not match:
                return False
            body = match[1] + match[2]
        body = b"MIEL377" + body[7:]
    if body.startswith(b"MIEL377 "):
        # Дополнение обязательно только у полного снимка, порядок регионов фиксирован.
        if b" emi=snapshot " in body:
            pair = rb"[08]0[0-9a-f]{6}:00[0-9a-f]{6}"
            extra = (rb" r29=(?:exact:(?:matches|unexpected)|(?:zero|reversed|mismatch):unknown)"
                     + b"".join(b" apc" + key + b"=" + pair for key in (b"18", b"27", b"29")))
            match = re.fullmatch(rb"(MIEL377 .+ r18=[a-z:]+)" + extra + rb"( lock=.+)", body)
            if not match:
                return False
            body = match[1] + match[2]
        body = b"MIEL375" + body[7:]
    if body.startswith(b"MIEL375 "):
        # Нельзя смешивать данные разных снимков или принимать половину пары.
        match = re.fullmatch(rb"MIEL375 (slot=B .+) (?:wdt_mode=unknown wdt_length=unknown|"
                             rb"wdt_mode=[0-9a-f]{8} wdt_length=[0-9a-f]{8})", body)
        if not match:
            return False
        body = b"MIEL351 " + match[1]
    if body.startswith(b"MIEL348 "):
        if body.endswith(b" stop=gps-owner-absent"):
            return bool(re.fullmatch(rb"MIEL348 slot=B errno=61 wmt=1 log=1 emi=unread r27=unknown r18=unknown lock=unknown gps_dt=(absent|[01]{2}) gps=unknown dma=unknown stop=gps-owner-absent", body))
        body = b"MIEL347" + body[7:]
    common = rb" slot=B errno=(missing|1|13|16|19|61|116) wmt=[01] log=[01]"
    extended = (rb" emi=unread gps_dt=(unknown|absent|[01]{2}) gps=unknown dma=unknown"
                rb" stop=(unknown|no-result|board-or-resources|busy|stale|denied|no-data|"
                rb"gps-provider-absent|read-not-requested)")
    region = rb"(?:exact:(?:matches|unexpected)|(?:zero|reversed|mismatch):unknown)"
    # Наблюдатель v351 не собирает сведения об узле GPS.
    observation = body.startswith(b"MIEL351 ")
    if observation and b" gps_dt=unknown gps=unknown dma=unknown " not in body:
        return False
    gps_dt = b"unknown" if observation else rb"(?:absent|[01]{2})"
    tail = rb" lock=unknown gps_dt=" + gps_dt + rb" gps=unknown dma=unknown stop="
    prefix = b"MIEL351" if observation else b"MIEL347"
    checked = prefix + rb" slot=B errno=13 wmt=1 log=1 emi="
    snapshot = (checked + rb"snapshot r27=" + region + rb" r18=" + region + tail
                + rb"(?:owner-lock-unverified|gps-conflict|profile-mismatch)")
    failed = (checked + rb"failed r27=unknown r18=unknown" + tail
              + rb"(?:changed|context-changed|service_echo|unsupported_or_error|firmware_error|"
                rb"out_of_dram|apc_format|offset_echo|command_echo)")
    unread = extended.replace(b"emi=unread", rb"emi=(?:unread|invalid) r27=unknown r18=unknown lock=unknown")
    return bool((re.fullmatch(snapshot, body) or re.fullmatch(failed, body)
                 or re.fullmatch(prefix + common + unread, body)
                 or re.fullmatch(b"MIEL345" + common, body)
                 or re.fullmatch(b"MIEL346" + common + extended, body)))


def receive(fd, timeout=30, prefix=b""):
    previous = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        deadline = time.monotonic() + timeout
        pending = b""
        while (left := deadline - time.monotonic()) > 0:
            if not select.select([fd], [], [], left)[0]:
                break
            data = os.read(fd, 512)
            if not data:
                raise EOFError("Порт закрыт")
            lines = (pending + data).split(b"\n")
            pending = lines.pop()[-2048:]
            for line in lines:
                line = line.removesuffix(b"\r")
                if line.startswith(prefix) and valid(line):
                    return line
        raise TimeoutError("За отведённое время корректный отчёт не получен")
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, previous)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("receive345.py PORT OUTPUT")
    os.umask(0o077)
    with open(sys.argv[1], "rb", buffering=0) as port:
        frame = receive(port.fileno())
    with open(sys.argv[2], "xb") as output:
        output.write(frame + b"\n")
    print(frame.decode("ascii"))

#!/usr/bin/python3
"""Синтетические SMS. Не открывает /dev/ttyC0 или пользовательскую базу."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import socket
import sqlite3
import tempfile
import unittest

from fleur_cellular import ATError, Unavailable, at
from fleur_pdu import decode, GSM
from fleur_sms import Receiver, init, save
from fleur_slots import SlotRadio

DualModel = runpy.run_path(str(Path(__file__).with_name("test-fleur-cellular.py")))["DualModel"]


def pdu(text, header=b"", gsm=False, address="04912143"):
    if gsm:
        padding = (len(header) * 8 + 6) // 7
        codes = [GSM.index(c) for c in text]
        size = padding + len(codes)
        bits = sum(code << (7 * i) for i, code in enumerate(codes, padding))
        data = (bits | int.from_bytes(header, "little")).to_bytes((size*7+7)//8, "little")
    else:
        data = header + text.encode("utf-16-be")
        size = len(data)
    prefix = ("40" if header else "00") + address + ("0000" if gsm else "0008")
    tpdu = bytes.fromhex(prefix + "62214221845321") + bytes([size]) + data
    return "00" + tpdu.hex(), len(tpdu)


def segment(seq, text, long=False):
    return decode(*pdu(text, (b"\x06\x08\x04\x00\x08" if long else b"\x05\x00\x03\x08")
                       + bytes([2, seq])))


class PDU(unittest.TestCase):
    def test_gsm_known(self):
        # Независимый вектор hellohello в GSM 7-bit.
        raw = "0000049121430000622142218453210ae8329bfd4697d9ec37"
        result = decode(raw, len(raw)//2-1)
        self.assertEqual((result.sender, result.text), ("+1234", "hellohello"))

    def test_cyrillic(self):
        result = decode(*pdu("Привет! <b>Тест</b>"))
        self.assertEqual(result.text, "Привет! <b>Тест</b>")
        self.assertNotIn("Привет", repr(result))

    def test_padding_and_escape(self):
        result = decode(*pdu("A\x1be", bytes.fromhex("050003070201"), True))
        self.assertEqual((result.text, result.seq, result.total), ("A€", 1, 2))

    def test_sender(self):
        self.assertEqual(decode(*pdu("x", address="05912143f5")).sender, "+12345")
        self.assertEqual(decode(*pdu("x", address="06d041e110")).sender, "ABC")

    def test_bad(self):
        body, n = pdu("txt")
        for raw, length in ((body, n-1), (body[:-2], n-1), ("ff", 0),
                            ("0001"+body[4:], n), (body[:14]+"04"+body[16:], n),
                            pdu("x", b"\x08\x00"), pdu("x", bytes.fromhex("050003070200"))):
            with self.assertRaises(ValueError):
                decode(raw, length)

    def test_segments(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        init(db)
        for slot, seq, text in ((2,2,"мир"), (1,1,"Здравствуй, "), (2,2,"мир")):
            save(db, slot, segment(seq, text))
        save(db, 1, segment(2, "друг!", True))
        self.assertEqual(db.execute("SELECT count(*) FROM inbox").fetchone()[0], 0)
        save(db, 2, segment(1, "Привет, "))
        save(db, 1, segment(2, "земля!"))
        save(db, 2, segment(1, "Привет, "))
        self.assertEqual(db.execute("SELECT slot,body FROM inbox ORDER BY slot").fetchall(),
                         [(1,"Здравствуй, земля!"), (2,"Привет, мир")])

    def test_at_fragments(self):
        raw, n = pdu("новое")
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        modem = at["AT"](a.fileno())
        modem.pending.extend(b"\r\n+CMGL: 1,0,,")
        b.sendall(f'{n}\r\n+CMTI: "SM", 1\r\n{raw}\r\nOK\r\n'.encode())
        self.assertEqual(modem.command("AT+CMGL=0", "+CMGL:", timeout=1),
                         [f"1,0,,{n},{raw}"])


class Model(DualModel):
    def __init__(self, slot):
        super().__init__()
        self.mask = self.channel = slot
        self.cnmi = {1:"1,2,2,1,0", 2:"1,2,2,1,0"}
        self.messages = {1:[], 2:[]}
        self.block = ""
        self.broken = False

    def command(self, command, prefix, timeout=10):
        self.commands.append(command)
        ch = self.channel
        if command == self.block:
            raise ATError("модем отклонил команду")
        if self.broken and command == "AT+CFUN?" and self.mask == 3 and ch == 1:
            return ["4"]
        if command == "AT+CFUN?":
            return ["0" if not self.mask else "1" if self.mask & ch else "4"]
        if command.startswith("AT+CFUN="):
            self.mask = self.channel if command.endswith("1") else 0
            return []
        if command == "AT+CREG?":
            return [f"0,{self.reg}"]
        if command == "AT+CNMI?":
            return [self.cnmi[ch]]
        if command == "AT+CNMI=2,1,0,0,0":
            self.cnmi[ch] = command.split("=")[1]
            return []
        if command == "AT+CMGF?":
            return ["0"]
        if command == "AT+CPMS?":
            return [",".join([f'"SM",{len(self.messages[ch])},5']*3)]
        if command == "AT+CMGL=0":
            return [f"{i},0,,{n},{raw}" for i,(raw,n) in enumerate(self.messages[ch], 1)]
        self.commands.pop()
        return super().command(command, prefix, timeout)


class Dual(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"inbox"
        self.path.touch()
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.m = Model(2)
        self.radio = SlotRadio(self.m, lambda:True, lambda _:None, initial_slot=2)
        self.rx = Receiver(self.radio, self.path)

    def tearDown(self):
        self.assertFalse(any(command.startswith(("AT+CMGD","AT+CMGS","AT+CNMA","AT+EAPNACT",
                                                "AT+CGDCONT=","AT+EDALLOW"))
                             for command in self.m.commands))

    def test_both(self):
        self.m.messages = {1:[pdu("тест")], 2:[pdu("hello", gsm=True)]}
        log = StringIO()
        with redirect_stdout(log):
            self.rx.poll()
            self.rx.poll()
        for word in ("hello", "тест", "1234"):
            self.assertNotIn(word, log.getvalue())
        self.assertEqual(self.m.commands.count("AT+CMGL=0"), 2)
        self.assertEqual(self.db.execute("SELECT slot,body FROM inbox ORDER BY slot").fetchall(),
                         [(1,"тест"), (2,"hello")])
        self.assertEqual((self.m.mask, self.m.channel), (3,2))
        self.radio.select(1)
        self.assertEqual((self.m.mask, self.m.channel), (3,1))
        self.assertEqual(self.m.commands.count("AT+EFUN=3"), 1)
        restarted = SlotRadio(self.m, lambda:True, lambda _:None)
        self.assertEqual(restarted.slot,1)
        Receiver(restarted, self.path).poll()
        self.assertEqual(self.db.execute("SELECT count(*) FROM inbox").fetchone()[0],2)

    def test_data_active(self):
        self.rx.poll()
        self.m.active = True
        self.m.messages[1].append(pdu("x"))
        self.rx.poll()
        self.assertTrue(self.m.active)
        self.assertEqual(self.m.channel,2)
        with self.assertRaises(Unavailable):
            self.radio.select(1)

    def test_off(self):
        self.rx.poll()
        self.radio.enable(False)
        self.rx.poll()
        self.assertEqual(self.m.mask,0)
        self.radio.enable(True)
        self.rx.poll()
        self.assertEqual((self.m.mask,self.m.channel),(3,2))

    def test_reject(self):
        self.m.block = "AT+EFUN=3"
        self.rx.poll()
        self.assertEqual((self.m.mask,self.m.channel),(2,2))
        self.assertNotIn("AT+CMGL=0", self.m.commands)

    def test_rollback(self):
        self.m.broken = True
        self.rx.poll()
        self.assertEqual((self.m.mask,self.m.channel),(2,2))

    def test_timeout(self):
        self.rx.poll()
        old = self.m.command
        def fail(command,*args,**kw):
            if command == "AT+CPMS?" and self.m.channel == 1:
                raise ATError("тайм-аут")
            return old(command,*args,**kw)
        self.m.command = fail
        with self.assertRaises(ATError):
            self.rx.poll()
        self.assertTrue(self.radio.desynced)
        self.assertEqual(self.m.channel,1)

    def test_no_storage(self):
        self.path.unlink()
        self.rx.poll()
        self.assertNotIn("AT+CMGL=0", self.m.commands)
        self.assertEqual(self.m.mask,2)

    def test_network_lost(self):
        self.m.reg = 2
        self.rx.poll()
        self.assertEqual(self.db.execute("SELECT count(*) FROM status WHERE state='search'").fetchone(), (2,))
        self.m.reg = 1
        self.rx.poll()
        self.assertEqual(self.db.execute("SELECT count(*) FROM status WHERE state='ready'").fetchone(), (2,))

    def test_channel_recovery(self):
        self.rx.poll()
        self.radio.enable(False)
        self.rx.attempted = False
        self.radio.enable(True)
        self.rx.poll()
        self.assertEqual((self.m.mask, self.m.channel), (3,2))
        self.m.secondary_busy = True
        with self.assertRaises(Unavailable):
            self.radio.select(1)
        self.assertEqual((self.m.mask, self.m.channel), (3,2))

    def test_full(self):
        self.m.messages[1] = [pdu(str(n)) for n in range(5)]
        self.rx.poll()
        self.assertEqual(self.db.execute("SELECT state FROM status WHERE slot=1").fetchone()[0],
                         "full")


if __name__ == "__main__":
    unittest.main()

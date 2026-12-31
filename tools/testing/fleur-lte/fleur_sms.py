"""Приём SMS в существующем последовательном исполнителе CCCI."""
from contextlib import closing
from pathlib import Path
import sqlite3

from fleur_cellular import ATError, Unavailable, require
from fleur_pdu import decode

DATABASE = Path("/var/lib/fleur-sms/inbox.db")


def save(db, slot, part):
    key = (slot, part.sender, part.ref, part.total)
    if db.execute("""SELECT 1 FROM parts WHERE slot=? AND sender=? AND ref=?
                     AND total=? AND seq=? AND stamp=? AND text=?""",
                  (*key, part.seq, part.stamp, part.text)).fetchone():
        return
    batch = None
    if part.total > 1:
        # Номер составного сообщения может повториться. Не смешиваем разные
        # карты, кодировки, дни и две части с одинаковым порядковым номером.
        batch = db.execute("""SELECT batch FROM parts WHERE slot=? AND sender=? AND ref=?
            AND total=? GROUP BY batch HAVING max(abs(stamp - ?)) < 86400
            AND max(seq = ?) = 0 ORDER BY max(stamp) DESC LIMIT 1""",
                           (*key, part.stamp, part.seq)).fetchone()
    if batch:
        number = batch[0]
    else:
        number = db.execute("SELECT coalesce(max(batch),0)+1 FROM parts").fetchone()[0]
    db.execute("INSERT INTO parts VALUES(?,?,?,?,?,?,?,?)",
               (number, *key, part.seq, part.stamp, part.text))


def init(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS parts(
            batch INTEGER, slot INTEGER, sender TEXT, ref TEXT, total INTEGER,
            seq INTEGER, stamp INTEGER, text TEXT, PRIMARY KEY(batch,seq));
        CREATE INDEX IF NOT EXISTS source ON parts(slot,sender,ref,total,seq,stamp);
        CREATE TABLE IF NOT EXISTS status(slot INTEGER PRIMARY KEY, state TEXT);
        CREATE VIEW IF NOT EXISTS inbox AS
            SELECT batch, slot, sender, min(stamp) AS stamp, group_concat(text,'') AS body
            FROM (SELECT * FROM parts ORDER BY batch,seq)
            GROUP BY batch HAVING count(*)=total;
    """)


def status(db, slot, state):
    db.execute("""INSERT INTO status VALUES(?,?) ON CONFLICT(slot)
                  DO UPDATE SET state=excluded.state WHERE state != excluded.state""", (slot, state))


class Receiver:
    def __init__(self, radio, path=DATABASE):
        self.radio = radio
        self.path = path
        self.previous = {}
        self.attempted = False
        self.last = None
        self.initialized = False
        self.problems = set()

    def collect(self, db, slot):
        r = self.radio
        r.verify(slot)
        require(r.read("AT+CPIN?") == ["READY"], "SIM unavailable")
        if r.send("AT+CMGF?") != [["0"]]:
            r.send("AT+CMGF=0")
            require(r.send("AT+CMGF?") == [["0"]], "PDU mode unavailable")
        # +CMTI не содержит номера SIM. Забираем только непрочитанные
        # сообщения с проверенного канала, даже если уведомление потерялось.
        if r.send("AT+CNMI?") != [list("21000")]:
            r.send("AT+CNMI=2,1,0,0,0")
            require(r.send("AT+CNMI?") == [list("21000")], "SMS mode unavailable")
        storage = r.read("AT+CPMS?")
        require(len(storage) == 9 and storage[0] == storage[6] == "SM"
                and all(storage[i].isdigit() for i in (1, 2)), "unknown SMS storage")
        used, size = map(int, storage[1:3])
        require(0 <= used <= size and size > 0, "invalid SMS capacity")
        if not used:
            self.problems.discard(slot)
        if used and self.previous.get(slot) != (used, size):
            r.verify_channel(slot)
            rows = r.send("AT+CMGL=0", 15)
            for row in rows:
                try:
                    if (len(row) != 5 or row[1] != "0" or not row[0].isdigit()
                            or not 1 <= int(row[0]) <= size):
                        raise ValueError()
                    save(db, slot, decode(row[4], int(row[3])))
                except ValueError:
                    self.problems.add(slot)
        # Готовность SIM и хранилища сама по себе не доказывает регистрацию.
        def registered(command):
            row = r.read(command)
            return len(row) >= 2 and row[1] in ("1", "5")

        online = registered("AT+CREG?") or registered("AT+CEREG?")
        state = "ready" if online else "search"
        if slot in self.problems:
            state = "unsupported"
        if used == size:
            state = "full"
        status(db, slot, state)
        return used, size

    def check_slot(self, db, slot):
        try:
            with db:
                current = self.collect(db, slot)
            self.previous[slot] = current
        except (ATError, Unavailable):
            if self.radio.desynced:
                raise
            self.previous.pop(slot, None)
            with db:
                status(db, slot, "error")

    def poll(self):
        r = self.radio
        snapshot = r.snapshot()
        try:
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True,
                                         timeout=1)) as db:
                if not self.initialized:
                    init(db)
                    self.initialized = True
                if not snapshot.power:
                    self.attempted = False
                    self.previous.clear()
                    with db:
                        for slot in (1, 2):
                            status(db, slot, "off")
                    result = "off"
                else:
                    if not self.attempted and not r.owns_context and r.idle():
                        self.attempted = True
                        r.dual_standby()
                    require(r.mask() == 3, "dual standby unavailable")
                    self.check_slot(db, r.slot)
                    with r.peer_channel() as peer:
                        self.check_slot(db, peer)
                    result = " ".join(f"SIM{n}={s}" for n, s in
                                      db.execute("SELECT * FROM status ORDER BY slot"))
        except (sqlite3.Error, ATError, Unavailable, OSError) as exc:
            if r.desynced:
                raise
            result = "unavailable " + type(exc).__name__
            if self.initialized and not isinstance(exc, sqlite3.Error):
                with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True,
                                             timeout=1)) as db, db:
                    for slot in (1, 2):
                        status(db, slot, "error")
        if self.last != result:
            print("CCCI SMS:", result, flush=True)
            self.last = result
        return snapshot

#!/usr/bin/env python3
"""Состояния голосовых вызовов MD1, без доступа к D-Bus и аудиотракту."""
from dataclasses import dataclass
import re
import time


class VoiceError(ValueError):
    pass


# 3GPP TS 27.007 +CLCC: active, held, dialing, alerting, incoming, waiting.
CLCC_STATES = (4, 5, 1, 2, 3, 6)
TERMINATED = 7


@dataclass(frozen=True)
class NetworkCall:
    index: int
    direction: int
    state: int
    multiparty: bool
    number: str


def parse_clcc(rows):
    result = {}
    for fields in rows:
        if len(fields) < 5 or not all(re.fullmatch(r"[0-9]+", x) for x in fields[:5]):
            raise VoiceError("invalid CLCC fields")
        index, direction, status, mode, multi = map(int, fields[:5])
        if index < 1 or index > 32 or direction not in (0, 1) or status > 5 or multi > 1:
            raise VoiceError("invalid CLCC state")
        if mode != 0:
            continue
        if index in result:
            raise VoiceError("duplicate CLCC index")
        number = fields[5] if len(fields) > 5 else ""
        if len(number) > 32 or any(not c.isprintable() for c in number):
            raise VoiceError("invalid CLCC number")
        result[index] = NetworkCall(index, 2 - direction, CLCC_STATES[status],
                                    bool(multi), number)
    return result


def dial_command(number):
    # Пропускаем только телефонный номер; AT-инъекция и USSD исключены.
    if not isinstance(number, str) or not re.fullmatch(r"\+?[0-9]{1,20}", number):
        raise VoiceError("invalid phone number")
    return f"ATD{number};"


def dtmf_command(tone):
    if not isinstance(tone, str) or not re.fullmatch(r"[0-9A-D*#]", tone):
        raise VoiceError("invalid DTMF tone")
    return "AT+VTS=" + tone


@dataclass
class TrackedCall:
    path: str
    index: int | None
    direction: int
    state: int
    reason: int
    multiparty: bool
    number: str
    started_at: float | None = None
    created_at: float = 0.0
    ended_at: float | None = None


class VoiceBook:
    def __init__(self, root="/org/freedesktop/ModemManager1/Call"):
        self.root = root
        self.serial = 0
        self.calls = {}

    def add(self, *, index=None, direction=2, state=0, number="", multiparty=False):
        self.serial += 1
        path = f"{self.root}/{self.serial}"
        call = TrackedCall(path, index, direction, state,
                           2 if direction == 1 else 0, multiparty, number,
                           created_at=time.monotonic())
        self.calls[path] = call
        return call

    def create(self, number):
        dial_command(number)
        if any(call.state != TERMINATED for call in self.calls.values()):
            raise VoiceError("call already exists")
        return self.add(number=number)

    def started(self, path):
        call = self.calls[path]
        if call.direction != 2 or call.state != 0:
            raise VoiceError("call is not pending")
        call.state, call.reason, call.started_at = 1, 1, time.monotonic()
        return ("changed", call, 0, 1, 1)

    def reconcile(self, rows):
        network = parse_clcc(rows)
        events = []
        assigned = set()
        for call in list(self.calls.values()):
            if call.state == TERMINATED:
                if call.ended_at is not None and time.monotonic() - call.ended_at >= 30:
                    del self.calls[call.path]
                    events.append(("deleted", call))
                continue
            item = network.get(call.index) if call.index is not None else None
            if item is None and call.index is None and call.direction == 2:
                item = next((entry for entry in network.values()
                             if entry.direction == 2 and entry.index not in assigned), None)
            if item is None:
                # GNOME Calls начинает набор после CreateCall; сирота не блокирует UI навсегда.
                if call.index is None and call.state == 0:
                    if time.monotonic() - call.created_at < 15:
                        continue
                    reason = 6
                else:
                    reason = 6 if call.index is None else 4
                if (call.index is None and call.started_at is not None
                        and time.monotonic() - call.started_at < 10):
                    continue
                old = call.state
                call.state, call.reason, call.ended_at = TERMINATED, reason, time.monotonic()
                events.append(("changed", call, old, TERMINATED, reason))
                continue
            assigned.add(item.index)
            call.index = item.index
            call.multiparty = item.multiparty
            if item.number:
                call.number = item.number
            if call.state != item.state:
                old = call.state
                call.state = item.state
                call.reason = 3 if item.state == 4 else (2 if item.direction == 1 else 1)
                events.append(("changed", call, old, item.state, call.reason))
        for item in network.values():
            if item.index in assigned:
                continue
            call = self.add(index=item.index, direction=item.direction,
                            state=item.state, number=item.number,
                            multiparty=item.multiparty)
            events.append(("added", call))
        return events

    def remove(self, path):
        call = self.calls.get(path)
        if call is None or call.state != TERMINATED:
            raise VoiceError("call not terminated")
        del self.calls[path]
        return call

#!/usr/bin/env python3
"""Проверка состояния CCCI и явный запрос запуска MD1."""
import argparse
import array
import fcntl
import os
from pathlib import Path
import re
import sys
import time

# Linux ARM64: _IOR('C', 1, unsigned int), _IO('C', 13).
GET_STATE = 0x80044301
DO_START = 0x430d
GET_MD_IMG_EXIST = 0x8004431e
GET_MD_TYPE = 0x8004431f
RELOAD_MD_TYPE = 0x4319
ULWCTG, ULWG = 12, 9
READY_SECONDS = 10
STATES = {0: "invalid/gated", 1: "booting", 2: "ready", 3: "exception"}


def state(fd):
    value = array.array("I", [0])
    fcntl.ioctl(fd, GET_STATE, value, True)
    if value[0] not in STATES:
        raise RuntimeError(f"Неизвестное состояние MD1: {value[0]}")
    return value[0]


def select_miel_lwg(fd):
    board = Path("/sys/firmware/devicetree/base/compatible").read_bytes().split(b"\0")
    if (board[0] != b"xiaomi,miel" or b"mediatek,mt6781" not in board
            or Path("/sys/kernel/ccci/version").read_text().strip() != "6"
            or not Path("/sys/kernel/ccci/boot").read_text().startswith("md1:0 ")):
        raise RuntimeError("Ожидался первый старт MD1 на miel с CCCI v6")

    # GET_MD_IMG_EXIST копирует весь массив MAX_IMG_NUM, хотя _IOR указывает u32.
    images = array.array("I", [0]) * 26
    fcntl.ioctl(fd, GET_MD_IMG_EXIST, images, True)
    if images[0] != ULWCTG or any(images[1:]):
        raise RuntimeError("Не подтверждён единственный образ ULWCTG от LK")

    current = array.array("I", [0])
    fcntl.ioctl(fd, GET_MD_TYPE, current, True)
    if current[0] != ULWCTG or state(fd) != 0:
        raise RuntimeError("Исходный профиль MD1 изменился")
    # Тип образа 12 задаёт возможности UBIN. Профиль платы ограничивает их.
    # Проверяем чтением, поскольку драйвер может игнорировать RELOAD без ошибки.
    fcntl.ioctl(fd, RELOAD_MD_TYPE, array.array("I", [ULWG]), True)
    fcntl.ioctl(fd, GET_MD_TYPE, current, True)
    if current[0] != ULWG or state(fd) != 0:
        raise RuntimeError("Не подтверждён профиль Lf/Lt/W/G до START")
    print("MD1 LK=12 profile=9 Lf/Lt/W/G", flush=True)


def exception_location(path=Path("/sys/kernel/md/mdee")):
    # Не выводим полный отчёт модема, только место ASSERT.
    try:
        report = path.read_text(encoding="ascii", errors="replace")
    except OSError:
        return None
    match = re.search(r"\[ASSERT\]\s+file:([A-Za-z0-9_./-]{1,160})\s+line:([0-9]{1,9})", report)
    return f"{match.group(1)}:{match.group(2)}" if match else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", action="store_true", help="Запросить запуск MD1")
    parser.add_argument("--timeout", type=int, default=90, help="Ожидание READY в секундах")
    parser.add_argument("--device", default="/dev/ccci_monitor")
    parser.add_argument("--miel-lwg", action="store_true",
                        help="выбрать Lf/Lt/W/G перед START и проверить READY в течение 10 с")
    args = parser.parse_args()
    if args.miel_lwg and (not args.start or args.device != "/dev/ccci_ioctl0"
                          or args.timeout <= READY_SECONDS):
        parser.error("--miel-lwg требует --start, /dev/ccci_ioctl0 и тайм-аут больше 10 с")
    if args.timeout <= 0:
        parser.error("Тайм-аут должен быть положительным")
    try:
        fd = os.open(args.device, os.O_RDWR | os.O_CLOEXEC)
        try:
            initial = state(fd)
            print(STATES[initial], flush=True)
            if initial == 3:
                location = exception_location()
                if location:
                    print(f"MD1 ASSERT в сохранённом отчёте: {location}", file=sys.stderr)
            if not args.start or (initial == 2 and not args.miel_lwg):
                return 0
            if initial != 0:
                raise RuntimeError("Запуск запрещён в текущем состоянии")
            # mdee переживает остановку и может остаться от предыдущего запуска.
            previous = exception_location()
            if args.miel_lwg:
                select_miel_lwg(fd)
            fcntl.ioctl(fd, DO_START)
            ready_since = None
            deadline = time.monotonic() + args.timeout
            while time.monotonic() < deadline:
                current = state(fd)
                if current == 2:
                    now = time.monotonic()
                    if ready_since is None:
                        ready_since = now
                    if not args.miel_lwg or now - ready_since >= READY_SECONDS:
                        print(STATES[current], flush=True)
                        return 0
                elif current != 3 and ready_since is not None:
                    raise RuntimeError("MD1 потерял READY")
                if current == 3:
                    location = exception_location()
                    if location and location == previous:
                        detail = " (место ASSERT не изменилось, свежесть отчёта неизвестна)"
                    else:
                        detail = f" ({location})" if location else ""
                    raise RuntimeError("MD1 перешёл в exception" + detail)
                time.sleep(0.5)
            raise RuntimeError("Истёк срок ожидания READY; автоматический сброс не выполняется")
        finally:
            os.close(fd)
    except (OSError, RuntimeError) as exc:
        print(f"MD1: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

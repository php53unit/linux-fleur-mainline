# SPDX-License-Identifier: GPL-2.0-only
"""Диагностика времени на копии потока v22. Не меняет выдачу GNSS."""
from math import isfinite

WEEK = 604800


def _bch(word):
    # BDS-SIS-ICD-B1I, §5.1.3. Проверяем остаток, биты не исправляем.
    for shift in range(10, -1, -1):
        if word & (1 << (shift + 4)):
            word ^= 0b10011 << shift
    return word == 0


def _pair(word):
    # После распаковки Xiaomi идут две группы по 11 бит и два остатка.
    return (_bch(((word >> 19) & 2047) << 4 | ((word >> 4) & 15)) and
            _bch(((word >> 8) & 2047) << 4 | (word & 15)))


def d2(first, second, third):
    """Три распакованных слова 0x4d -> (SOW, подкадр, страница подкадра 1, неделя) или None."""
    if not all(0 <= v < 1 << 32 for v in (first, second, third)):
        return None
    if first >> 19 != 0x712 or not _bch(first & 32767) or not _pair(second):
        return None
    sub = (first >> 12) & 7
    sow = ((first >> 4) & 255) << 12 | ((second >> 18) & 4095)
    if not 1 <= sub <= 5 or sow >= WEEK or sow % 3:
        return None
    page = week = None
    if sub == 1:
        page = (second >> 14) & 15
        if not 1 <= page <= 10:
            return None
        if page == 1:
            if not _pair(third):
                return None
            week = (third >> 13) & 8191
    return sow, sub, page, week


def d2_seconds(sow, sub):
    # SOW относится к началу кадра, каждый из пяти подкадров занимает 0,6 с.
    return (sow * 10 + (sub - 1) * 6) / 10


def how(tlm, word):
    """Структурная проверка TLM и HOW после распаковки Xiaomi, без битов чётности."""
    if not (0 <= tlm < 1 << 32 and 0 <= word < 1 << 32):
        return None
    count = (word >> 7) & 131071
    if (tlm >> 16) & 255 != 0x8b or count >= WEEK // 6:
        return None
    if (word >> 2) & 7 != (count - 1) % 5 + 1:
        return None
    return 6 * count


class TimeWindow:
    """Отдельный экземпляр на каждую шкалу. Входы в секундах."""

    def __init__(self):
        self.seen = {}
        self.last = None

    def classify(self, stamp, mono, reference, tolerance=12, week=None):
        """stamp — секунда недели, mono — монотонное время, reference — время от эпохи этой системы."""
        if (not all(map(isfinite, (stamp, mono, reference, tolerance))) or
                not 0 <= stamp < WEEK or not 0 <= tolerance < WEEK / 2):
            return 'invalid'
        if self.last is not None and mono < self.last:
            return 'invalid'
        self.last = mono
        # Два периода с запасом. Не путаем старые отметки со следующей неделей.
        while self.seen:
            oldest = next(iter(self.seen))
            if mono - self.seen[oldest] <= 420:
                break
            del self.seen[oldest]
        previous = self.seen.get(stamp)
        if previous is not None:
            if mono - previous < 3:
                return 'simultaneous'
            del self.seen[stamp]
        self.seen[stamp] = mono
        if previous is not None:
            return 'repeat'
        if week is None:
            delta = (stamp - reference + WEEK / 2) % WEEK - WEEK / 2
        else:
            delta = week * WEEK + stamp - reference
        return 'candidate' if abs(delta) <= tolerance else 'stale'

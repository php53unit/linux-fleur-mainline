#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверить синтаксис ALSA и используемые имена маршрутов без доступа к карте."""
import ctypes as c
from pathlib import Path
import re

lab = Path(__file__).resolve().parent
alsa = c.CDLL("libasound.so.2")
ptr = c.c_void_p
alsa.snd_config_top.argtypes = [c.POINTER(ptr)]
alsa.snd_input_buffer_open.argtypes = [c.POINTER(ptr), c.c_char_p, c.c_ssize_t]
alsa.snd_config_load.argtypes = [ptr, ptr]
alsa.snd_input_close.argtypes = [ptr]
alsa.snd_config_delete.argtypes = [ptr]

for path in sorted((lab / "ucm2").rglob("*.conf")):
    data = path.read_bytes()
    config, stream = ptr(), ptr()
    if alsa.snd_config_top(c.byref(config)) < 0:
        raise RuntimeError("нет конфигурации ALSA")
    try:
        if alsa.snd_input_buffer_open(c.byref(stream), data, len(data)) < 0:
            raise RuntimeError("нет входного потока")
        try:
            if alsa.snd_config_load(config, stream) < 0:
                raise ValueError(f"ошибка синтаксиса {path}")
        finally:
            alsa.snd_input_close(stream)
    finally:
        alsa.snd_config_delete(config)

hifi = (lab / "ucm2/Miel/MT6781/HiFi.conf").read_text()
voice = (lab / "ucm2/Miel/MT6781/VoiceCall.conf").read_text()
card = (lab / "ucm2/Miel/MT6781/MielMT6781.conf").read_text()
if 'SectionUseCase."Voice Call"' not in card or 'File "/Miel/MT6781/VoiceCall.conf"' not in card:
    raise ValueError("голосовой профиль не объявлен")
if set(re.findall(r'SectionDevice\."([^"]+)"', voice)) != {"Mic", "Earpiece", "Speaker"}:
    raise ValueError("неполный набор устройств голосового профиля")
if voice.count("name='MD1 Voice Route' on") != 1 or voice.count("name='MD1 Voice Route' off") != 1:
    raise ValueError("голосовой тракт не ограничен временем действия профиля")
devices = set(re.findall(r'SectionDevice\."([^"]+)"', hifi))
if devices != {"Mic", "Earpiece", "Speaker"}:
    raise ValueError(f"неожиданные устройства {devices}")
if "Headphones" in hifi or "HeadsetMic" in hifi:
    raise ValueError("остались неподтверждённые маршруты")
routes = set(re.findall(r"name='([^']+)'", hifi))
expected = {"DAC In Mux", "AIF Out Mux", "HPL Mux", "HPR Mux", "RCV Mux",
            "ADC L Mux", "ADC R Mux", "PGA L Mux", "PGA R Mux", "Mic Type Mux",
            "LOL Mux", "Speaker Switch"}
if routes != expected:
    raise ValueError(f"неожиданные маршруты {routes ^ expected}")
if 'CapturePCM "hw:${CardId},0"' not in hifi or 'PlaybackPCM "hw:${CardId},1"' not in hifi:
    raise ValueError("неверные номера PCM")
speaker = hifi.split('SectionDevice."Speaker" {', 1)[1].split('SectionDevice.', 1)[0]
if "PlaybackChannels 2" not in speaker or "PlaybackMixerElem" in speaker:
    raise ValueError("для пары FS1815 нужен стереовыход с общей программной громкостью")
print("MIEL_AUDIO_UCM_SYNTAX_OK")

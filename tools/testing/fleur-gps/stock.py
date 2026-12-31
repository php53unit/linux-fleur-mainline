#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверка ABI STP и соответствия L1/L5 исходникам MT6781 без распаковки."""
import hashlib
import re
import sys
import tarfile
from pathlib import Path

archive = Path(sys.argv[1])
with archive.open('rb') as stream:
    if hashlib.file_digest(stream, 'sha256').hexdigest() != '772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248':
        sys.exit("Unexpected MTK archive")
base = 'MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/'


def require(pattern, text):
    if not re.search(pattern, text):
        sys.exit("ABI mismatch " + pattern)


with tarfile.open(archive) as source:
    def read(name):
        return source.extractfile(base + name).read().decode()

    mk = read('gps/Makefile').split('ifeq ($(CONFIG_MACH_MT6781),y)')[1].split('endif')[0]
    require('CONFIG_GPSL5_SUPPORT', mk)
    require('CONFIG_GPS_CTRL_LNA_SUPPORT', mk)
    stp = read('common/common_main/include/stp_exp.h')
    wmt = read('common/common_main/core/wmt_func.c')
    lna = read('gps/lna_ctrl/src/gps_lna_drv.c')
    port = Path(__file__).with_name("gps412.inc").read_text()
    for suffix, name, channel, ctrl, band in (('', 'GPS', 2, 'WMTDRV_TYPE_GPS', 1),
                                               ('2', 'GPSL5', 6, '6', 5)):
        c = read('gps/stp_chrdev_gps' + suffix + '.c')
        require(r'#define\s+' + name + r'_TASK_INDX\s+\(' + str(channel) + r'\)', stp)
        require(r'wmt_core_func_ctrl_cmd\(' + ctrl + ',', wmt.split('wmt_func_' + name.lower() + '_ctrl(')[1].split('}')[0])
        for op in ('send', 'receive'):
            require('mtk_wcn_stp_' + op + r'_data\([^;]*' + name + '_TASK_INDX', c)
        require('gps_l' + str(band) + '_lna_dsp_ctrl', lna)
        require(r'\.type = ' + str(channel) + r', \.misc.name = "stpgps' + suffix + '"', port)
        for command, number in (('GPS_IC_HW_VERSION', 7), ('GPS_IC_FW_VERSION', 8),
                                ('CO_CLOCK_FLAG', 11), ('WMT_STATUS', 13),
                                ('TAKE_GPS_WAKELOCK', 14), ('GIVE_GPS_WAKELOCK', 15),
                                ('GET_GPS_LNA_PIN', 16)):
            if suffix:
                command = command.replace('GPS', 'GPS2') if 'GPS' in command else command + '2'
            require('#define COMBO_IOC_' + command + r'\s+' + str(number) + r'\b', c)
            require('case ' + str(number) + ':', port)
print('GPS412_STOCK_L1_L5_OK')

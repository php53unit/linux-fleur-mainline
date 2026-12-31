#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Макет sysfs, в том числе откат уже включённых ядер."""
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).with_name("idle24.sh").read_text()
with tempfile.TemporaryDirectory() as work:
    def write(path, value):
        dst = Path(work + path)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(str(value) + "\n")
        return dst

    src = src.replace("/sys/", work + "/sys/").replace("/proc/", work + "/proc/")
    src = src.replace("/run/fleur-idle24", work + "/marker")
    src = src.replace("$(uname -r)", "6.18.71-fleur").replace("$(findmnt -n -o SOURCE /)", "/dev/sdc59")
    src = src.replace('timeout 2 taskset -c "$n" /bin/true', 'true')
    src = src.replace('echo backup > "$param"', """echo 'armed=1 saved=1 fault=0 err=0 top=0000 sck=0001 en=000d' > "$param" """)
    src = src.replace('echo cancel > "$param"', """echo 'armed=0 saved=0 fault=0 err=0 top=0000' > "$param" """)
    src = src.replace('sleep 0.5', '''
        if [[ $n == 4 ]];then test "$(cat "$base/cpu5/cpuidle/state1/disable")" = 0;fi
        echo 4 > "$d/time"
        if [[ $n == 3 && $2 == late ]];then echo 1 > "$base/cpu5/cpuidle/state1/rejected";fi
        if [[ $n == 2 && $2 == reject ]];then echo 1 > "$d/rejected";fi
        if [[ ($n != 6 || $2 != timeout) && ($n != 5 || $2 != stuck) ]];then echo 4 > "$d/usage";fi''')
    script = write('/test', src)
    base = '/sys/devices/system/cpu/'
    write(base + 'online', '0-7')
    write(base + 'cpuidle/current_driver', 'psci_idle')
    write(base + 'cpuidle/current_governor', 'menu')
    write('/sys/class/power_supply/miel_usb/online', 0)
    write('/sys/class/power_supply/miel_battery/capacity', 83)
    write('/sys/module/miel_lvts/parameters/counters', "0 200 1 1 0 0x11\n1 200 0 0 0 0x11")
    write('/sys/class/power_supply/miel_battery/temp', 305)
    for j, name in enumerate(('miel_a55', 'miel_a76')):
        write(f'/sys/class/thermal/thermal_zone{j}/type', name)
        write(f'/sys/class/thermal/thermal_zone{j}/temp', 36000)
    for scenario in ('slot', 'no_irq', 'hot', 'ufs', 'wrong_cpu', 'stuck', 'reject', 'late', 'timeout', 'ok'):
        slot = 'b' if scenario == 'slot' else 'a'
        write('/proc/cmdline', f'androidboot.slot_suffix=_{slot} cpuidle.off=0')
        write('/sys/module/miel_freq/parameters/thermal_limited', 'Y' if scenario == 'hot' else 'N')
        write('/sys/fs/ext4/sdc59/errors_count', int(scenario == 'ufs'))
        power = 0 if scenario == 'no_irq' else 1
        param = write('/sys/module/miel_pwrap/parameters/wake24',
                      f'irq=158 wake=1 active=1 keys={power} rtc=1 armed=0 saved=0 fault=0 err=0 top=0000 psc=0065 pstat=0000 sck=0000 sstat=0000 en=000c latched=0060 released=1 cable=0 tails=0')
        controls = []
        for n in range(8):
            d = base + f'cpu{n}/cpuidle/'
            write(d + 'state0/disable', 0)
            write(d + 'state0/name', 'WFI')
            write(d + 'state1/name', 'cpuoff_b' if n >= 6 or scenario == 'wrong_cpu' else 'cpuoff_l')
            controls.append(write(d + 'state1/disable', 1))
            for key in ('time', 'usage', 'rejected'):
                write(d + 'state1/' + key, 0)
        cmd = ['bash', str(script)]
        run = subprocess.run(cmd + ['start', scenario], capture_output=True, text=True)
        assert (run.returncode == 0) == (scenario == 'ok'), (scenario, run)
        if scenario in ('stuck', 'reject', 'late', 'timeout'):
            assert 'V24_WFI' in run.stdout, (scenario, run.stderr)
        if scenario == 'ok':
            assert all(int(x.read_text()) == 0 for x in controls)
            subprocess.run(cmd + ['stop'], check=True)
        assert all(int(x.read_text()) == 1 for x in controls)
        assert 'armed=0 saved=0' in param.read_text()
        assert not Path(work + '/marker').exists()
        print("IDLE24_OK", scenario)

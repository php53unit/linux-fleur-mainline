#!/usr/bin/env python3
"""Показывает зависимости объектов от символов вне проверяемого набора."""
import argparse
from collections import defaultdict
from pathlib import Path
import runpy
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--objects', required=True, type=Path)
    parser.add_argument('--symvers', required=True, type=Path)
    parser.add_argument('--nm', default='aarch64-linux-gnu-nm')
    parser.add_argument('--system-map', type=Path, help='System.map того же ядра')
    parser.add_argument('--references', action='store_true', help='Показать объекты, использующие каждый отсутствующий символ')
    args = parser.parse_args()
    names = runpy.run_path(str(Path(__file__).with_name('build-objects.py')))['OBJECTS']
    objects = [args.objects / (name + '.o') for name in names]
    for path in objects:
        if not path.is_file():
            parser.error('Нет объекта ' + str(path))
    output = subprocess.check_output([args.nm, '-g', *map(str, objects)], text=True)
    defined, undefined = set(), set()
    for line in output.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == 'U':
            undefined.add(parts[1])
        elif len(parts) == 3 and parts[1] not in ('U', 'w', 'v'):
            defined.add(parts[2])
    exports = {parts[1] for line in args.symvers.read_text().splitlines()
               if len(parts := line.split()) >= 2}
    missing = sorted(undefined - defined - exports)
    print(f'Объектов: {len(objects)}. Символов вне набора и Module.symvers: {len(missing)}')
    if args.system_map:
        builtins = {parts[2] for line in args.system_map.read_text().splitlines()
                    if len(parts := line.split()) == 3 and parts[1].isupper()}
        missing = [name for name in missing if name not in builtins]
        print(f'После сверки с System.map остаётся: {len(missing)}')
    print('\n'.join(missing))
    if args.references:
        refs = defaultdict(list)
        for obj in objects:
            symbols = subprocess.check_output([args.nm, '-u', str(obj)], text=True)
            for line in symbols.splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[0] == 'U':
                    refs[parts[1]].append(obj.stem)
        for name in missing:
            print(f"{name}: {', '.join(refs[name])}")

    print('Это предварительная проверка. Встроенные символы могут отсутствовать в Module.symvers.')


if __name__ == '__main__':
    main()

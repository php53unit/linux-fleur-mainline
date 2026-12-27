#!/usr/bin/python3
"""Восстановить только сохранённое включение Cellular на A."""
import subprocess
import sys

sys.path.insert(0, "/usr/local/lib/fleur-lte")
from fleur_state import Store


def main():
    pref = Store().load()
    if pref is None or not pref.radio:
        return
    # Данные и SIM восстанавливает сам адаптер по проверенной записи.
    subprocess.run(["systemctl", "--no-block", "start", "fleur-cellular-start.service"],
                   check=True, timeout=10)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        print("Восстановление Cellular не подтверждено", file=sys.stderr)
        sys.exit(1)

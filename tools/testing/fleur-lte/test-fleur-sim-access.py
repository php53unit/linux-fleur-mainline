#!/usr/bin/python3
"""Проверка правила выбора SIM на частной шине, без вызовов настоящего модема."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from gi.repository import Gio, GLib

HERE = Path(__file__).resolve().parent
MM = "org.freedesktop.ModemManager1"
MODEM = "/org/freedesktop/ModemManager1/Modem/0"
IFACE = MM + ".Modem"
MEMBER = "SetPrimarySimSlot"
DBUS = "org.freedesktop.DBus"
DBUS_PATH = "/org/freedesktop/DBus"


class AccessTests(unittest.TestCase):
    def test_only_phosh_modem_zero(self):
        root = ET.parse(HERE / "fleur-sim.conf").getroot()
        policy, = root
        self.assertEqual((policy.tag, policy.attrib), ("policy", {"user": "phosh"}))
        rule, = policy
        self.assertEqual(rule.tag, "allow")
        self.assertEqual(rule.attrib, dict(send_destination=MM, send_path=MODEM,
                                          send_type="method_call", send_interface=IFACE,
                                          send_member=MEMBER))

    def test_live_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / "slot.conf"
            include = (HERE / "fleur-sim-runtime.conf").read_text().replace(
                "/run/fleur-sim-access/slot.conf", str(path))
            (directory / "runtime.conf").write_text(include)
            config = directory / "bus.conf"
            config.write_text(f"""<busconfig>
  <type>session</type><listen>unix:tmpdir={tmp}</listen>
  <policy context="default">
    <allow user="*"/><allow own="*"/><allow receive_sender="*"/>
    <allow send_destination="*"/>
    <deny send_destination="{MM}" send_type="method_call"/>
  </policy>
  <include>{directory}/runtime.conf</include>
</busconfig>""")
            with subprocess.Popen(["dbus-daemon", "--nofork", "--print-address=1",
                                   "--config-file=" + str(config)],
                                  stdout=subprocess.PIPE, text=True) as daemon:
                try:
                    address = daemon.stdout.readline().strip()
                    flags = (Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
                             Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
                    owner, client = [Gio.DBusConnection.new_for_address_sync(
                        address, flags, None, None) for _ in range(2)]
                    try:
                        owner.call_sync(DBUS, DBUS_PATH, DBUS, "RequestName",
                                        GLib.Variant("(su)", (MM, 4)), None, 0, 3000, None)

                        def check(path=MODEM, iface=IFACE, member=MEMBER, allowed=False):
                            # У владельца нет объектов. UnknownMethod доказывает доставку
                            # до получателя, AccessDenied означает отказ самой шины.
                            with self.assertRaises(GLib.Error) as error:
                                client.call_sync(owner.get_unique_name(), path, iface, member,
                                                 None, None, 0, 3000, None)
                            expected = "UnknownMethod" if allowed else "AccessDenied"
                            self.assertEqual(Gio.DBusError.get_remote_error(error.exception),
                                             DBUS + ".Error." + expected)

                        def reload_config():
                            client.call_sync(DBUS, DBUS_PATH, DBUS, "ReloadConfig",
                                             None, None, 0, 3000, None)

                        check()
                        text = (HERE / "fleur-sim.conf").read_text()
                        path.write_text(text.replace('user="phosh"', f'user="{os.getuid()}"'))
                        reload_config()
                        check(allowed=True)
                        check(path=MODEM[:-1] + "1")
                        check(iface=IFACE + ".Simple")
                        check(member="Enable")
                        path.unlink()
                        reload_config()
                        check()
                    finally:
                        client.close_sync()
                        owner.close_sync()
                finally:
                    daemon.terminate()


if __name__ == "__main__":
    unittest.main()

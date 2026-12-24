#!/usr/bin/python3
"""Проверка ресурса без запуска оболочки."""
import importlib.util
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location("overlay", Path(__file__).with_name("prepare-fleur-phosh-overlay.py"))
overlay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overlay)


class Tests(unittest.TestCase):
    def test_remove_only_cellular(self):
        data = b'''<interface>
      <object id="box">
        <child>
          <object class="PhoshQuickSetting"><signal handler="on_wwan_clicked"/></object>
        </child>
        <child>
          <object class="PhoshQuickSetting"><signal handler="on_wifi_clicked"/></object>
        </child>
      </object></interface>'''
        result = overlay.make_overlay(data)
        self.assertNotIn(b"on_wwan_clicked", result)
        self.assertIn(b"on_wifi_clicked", result)
        self.assertIsNotNone(ET.fromstring(result))

    def test_unknown_resource_rejected(self):
        with self.assertRaises(ValueError):
            overlay.make_overlay(b"<interface/>")


if __name__ == "__main__":
    unittest.main()

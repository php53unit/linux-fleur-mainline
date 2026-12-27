import importlib.util
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location("route",Path(__file__).with_name("fleur-call-route.py"))
route=importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)
names=["off","HiFi (Mic, Speaker)","HiFi (Earpiece, Mic)",
       "Voice Call (Mic, Speaker)","Voice Call (Earpiece, Mic)"]
def card(index):
    return [{"id":48,"type":"PipeWire:Interface:Device","info":{
        "props":{"device.name":route.DEVICE},"params":{
        "Profile":[{"index":index}],"EnumProfile":[{"index":i,"name":n} for i,n in enumerate(names)]}}}]
class TestRoute(unittest.TestCase):
    def test_hifi(self):
        self.assertEqual(route.profiles(card(1)),(48,1,4,1,False))
    def test_voice_ear(self):
        self.assertEqual(route.profiles(card(4)),(48,4,4,2,True))
    def test_voice_speaker(self):
        self.assertEqual(route.profiles(card(3)),(48,3,3,1,True))
    def test_missing(self):
        self.assertIsNone(route.profiles([]))
        data=card(1)
        data[0]["info"]["params"]["EnumProfile"].pop()
        self.assertIsNone(route.profiles(data))
unittest.main()

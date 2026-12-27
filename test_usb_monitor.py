import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

import usb_monitor as um


class MonitorTests(unittest.TestCase):
    def test_unknown_and_disconnected(self):
        device = um.make_device("ABCD", "0001", "s1", "Stick")
        current = {device["id"]: device}
        self.assertEqual(um.find_events({}, current, set())[0]["event"], "unknown_device")
        self.assertEqual(um.find_events({}, current, {device["id"]})[0]["event"], "connected")
        self.assertEqual(um.find_events(current, {}, set())[0]["event"], "disconnected")
        self.assertEqual(um.find_events(current, current, set()), [])

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux sysfs")
    def test_linux_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            for folder in ("1-1", "usb1"):
                path = Path(tmp, folder)
                path.mkdir()
                (path / "idVendor").write_text("abcd\n")
                (path / "idProduct").write_text("0001\n")
            devices = um.scan_linux(Path(tmp))
        self.assertEqual([d["id"] for d in devices], ["abcd:0001:"])

    def test_windows_parser(self):
        output = json.dumps({"InstanceId": "USB\\VID_ABCD&PID_0001\\XYZ",
                             "FriendlyName": "Stick"})
        self.assertEqual(um.parse_windows(output)[0]["id"], "abcd:0001:XYZ")
        self.assertEqual(um.parse_windows(""), [])

    def test_windows_empty_counters(self):
        output = json.dumps({"InstanceId": "USB\\VID_ABCD&PID_0001\\XYZ",
                             "Read": {}, "Written": {}})
        self.assertNotIn("read", um.parse_windows(output)[0])

    def test_macos_parser(self):
        tree = {"IORegistryEntryChildren": [
            {"idVendor": 0xABCD, "idProduct": 1, "USB Serial Number": "XYZ"}]}
        devices = um.parse_macos(plistlib.dumps(tree))
        self.assertEqual(devices[0]["id"], "abcd:0001:XYZ")


if __name__ == "__main__":
    unittest.main()
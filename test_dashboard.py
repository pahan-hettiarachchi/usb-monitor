import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import dashboard
import usb_monitor as um


def stick(read=0, written=0, blocked=False):
    device = um.make_device("abcd", "0001", "XYZ", "Stick")
    device.update(handle="1-1", blocked=blocked, blockable=True,
                  read=read, written=written)
    return device


class DashboardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.devices, self.calls = [], []
        self.tracker = dashboard.Tracker(
            root / "allow.json", root / "block.json", root / "events.log",
            scan=lambda: [dict(d) for d in self.devices],
            set_blocked=lambda d, b: self.calls.append(b))

    def test_history_records_transfer(self):
        self.tracker.poll()
        self.devices = [stick(read=100, written=50)]
        self.tracker.poll()
        self.devices = []
        self.tracker.poll()
        row = dashboard.history(self.tracker.log)[0]
        self.assertEqual((row["read"], row["written"]), (100, 50))
        self.assertIsNotNone(row["removed"])

    def test_drive_present_at_startup_counts_from_start(self):
        self.devices = [stick(read=1000)]
        self.tracker.poll()
        self.devices = [stick(read=1500)]
        self.tracker.poll()
        self.assertEqual(self.tracker.state()["connected"][0]["bytes_read"], 500)

    def test_block_is_reapplied_after_replug(self):
        self.devices = [stick()]
        self.tracker.poll()
        self.tracker.change_block("abcd:0001:XYZ", True)
        self.devices = []
        self.tracker.poll()
        self.devices = [stick()]
        self.tracker.poll()
        self.assertEqual(self.calls, [True, True])

    def test_trust_and_remove_trust(self):
        self.devices = [stick()]
        self.tracker.poll()
        self.tracker.change_trust("abcd:0001:XYZ", True)
        self.assertTrue(self.tracker.state()["connected"][0]["trusted"])
        self.tracker.change_trust("abcd:0001:XYZ", False)
        self.assertFalse(self.tracker.state()["connected"][0]["trusted"])

    def test_api_requires_token(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        port = server.server_address[1]
        server.RequestHandlerClass = dashboard.make_handler(self.tracker, "secret", port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{port}/api/state"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with self.assertRaises(urllib.error.HTTPError) as caught:
            opener.open(url)
        caught.exception.close()
        with opener.open(urllib.request.Request(url, headers={"X-Token": "secret"})) as reply:
            self.assertEqual(json.load(reply)["connected"], [])

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux sysfs")
    def test_linux_transfer_counters(self):
        root = self.tracker.log.parent
        device = root / "usbdevices" / "1-1"
        (device / "1-1:1.0").mkdir(parents=True)
        (device / "idVendor").write_text("abcd")
        (device / "idProduct").write_text("0001")
        (device / "1-1:1.0" / "bInterfaceClass").write_text("08")
        disk = root / "block" / "1-1" / "sda"
        disk.mkdir(parents=True)
        (disk / "stat").write_text("0 0 2 0 0 0 4 0 0 0 0")
        found = um.scan_linux(root / "usbdevices", root / "block" / "1-1")[0]
        self.assertEqual((found["read"], found["written"]), (1024, 2048))
        self.assertTrue(found["blockable"])


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Local web dashboard: connected USB devices, history and blocking."""
from __future__ import annotations

import argparse
import json
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import usb_monitor as um

PAGE = Path(__file__).with_name("dashboard.html")


class Tracker:
    def __init__(self, allowlist: Path, blocklist: Path, log: Path,
                 scan=um.scan, set_blocked=um.set_blocked):
        self.allowlist, self.blocklist, self.log = allowlist, blocklist, log
        self.scan, self.set_blocked = scan, set_blocked
        self.lock = threading.Lock()
        self.current: dict[str, dict] = {}
        self.start: dict[str, tuple[int, int]] = {}
        self.first_scan = True
        self.error = ""

    def load_blocked(self) -> dict[str, str]:
        if not self.blocklist.exists():
            return {}
        return json.loads(self.blocklist.read_text(encoding="utf-8"))

    def transfer(self, key: str, device: dict) -> None:
        """Turn the raw disk counters into bytes moved while we were watching."""
        if "read" not in device:
            old = self.current.get(key, {})
            device.update({k: old[k] for k in ("bytes_read", "bytes_written") if k in old})
            return
        # Drives present at startup are counted from now, new ones from zero.
        base = (device["read"], device["written"]) if self.first_scan else (0, 0)
        read0, written0 = self.start.setdefault(key, base)
        device["bytes_read"] = max(0, device["read"] - read0)
        device["bytes_written"] = max(0, device["written"] - written0)

    def poll(self) -> None:
        with self.lock:
            devices = self.scan()
            blocked = self.load_blocked()
            errors = []
            # Re-apply blocks, for example after a device is plugged in again.
            for device in devices:
                if device["id"] in blocked and not device["blocked"] and device["blockable"]:
                    try:
                        self.set_blocked(device, True)
                        device["blocked"] = True
                    except (OSError, RuntimeError, ValueError,
                            subprocess.SubprocessError) as error:
                        errors.append(f"Could not block {device['name']}: {error}")
            current = {d["id"]: d for d in devices}
            for key, device in current.items():
                self.transfer(key, device)
            allowed = um.load_allowlist(self.allowlist)
            for event in um.find_events(self.current, current, allowed):
                um.report(event, self.log)
                if event["event"] == "disconnected":
                    self.start.pop(event["id"], None)
            self.current, self.first_scan = current, False
            self.error = "; ".join(errors)

    def load_trusted(self) -> list[dict]:
        if not self.allowlist.exists():
            return []
        return json.loads(self.allowlist.read_text(encoding="utf-8"))

    def change_trust(self, key: str, trust: bool) -> None:
        with self.lock:
            device = self.current.get(key)
            if trust and not device:
                raise ValueError("Plug the device in first")
            entries = self.load_trusted()
            old = next((d for d in entries if d["id"] == key), None)
            entries = [d for d in entries if d["id"] != key]
            if trust:
                entries.append({k: device[k] for k in
                                ("id", "vendor_id", "product_id", "serial", "name")})
            self.allowlist.write_text(json.dumps(entries, indent=2), encoding="utf-8")
            target = device or old
            if target:
                um.report({**target, "event": "trusted" if trust else "untrusted"},
                          self.log)

    def change_block(self, key: str, block: bool) -> None:
        with self.lock:
            device = self.current.get(key)
            blocked = self.load_blocked()
            if device:
                self.set_blocked(device, block)
                device["blocked"] = block
            elif block or sys.platform == "win32":
                raise ValueError("Plug the device in first")
            if block:
                blocked[key] = device["name"]
            else:
                blocked.pop(key, None)
            self.blocklist.write_text(json.dumps(blocked, indent=2), encoding="utf-8")
            if device:
                um.report({**device, "event": "blocked" if block else "unblocked"}, self.log)

    def close(self) -> None:
        """Save transfer totals for devices still connected at shutdown."""
        with self.lock:
            for device in self.current.values():
                um.report({**device, "event": "monitor_stopped"}, self.log)

    def state(self) -> dict:
        with self.lock:
            allowed = um.load_allowlist(self.allowlist)
            rows = history(self.log)
            for row in rows:  # show live totals for devices still connected
                device = self.current.get(row["id"])
                if row["open"] and device:
                    row["read"] = device.get("bytes_read")
                    row["written"] = device.get("bytes_written")
            return {
                "connected": [{**d, "trusted": k in allowed}
                              for k, d in self.current.items()],
                "blocked": self.load_blocked(),
                "trusted": {d["id"]: d.get("name", d["id"])
                            for d in self.load_trusted()},
                "history": rows,
                "error": self.error,
            }


def history(log: Path, limit: int = 100) -> list[dict]:
    """Combine log events into one row per connection, newest first."""
    sessions: list[dict] = []
    active: dict[str, dict] = {}
    if not log.exists():
        return sessions
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
            kind, key = event["event"], event["id"]
        except (ValueError, KeyError):
            continue  # ignore a half-written line
        if kind in ("connected", "unknown_device"):
            active[key] = {"id": key, "name": event["name"], "plugged": event["time"],
                           "removed": None, "unknown": kind == "unknown_device",
                           "open": True, "read": None, "written": None}
            sessions.append(active[key])
            continue
        row = active.get(key)
        if row is None:
            continue
        row["read"] = event.get("bytes_read", row["read"])
        row["written"] = event.get("bytes_written", row["written"])
        if kind in ("disconnected", "monitor_stopped"):
            row["open"] = False
            row["removed"] = event["time"] if kind == "disconnected" else None
            del active[key]
    return sessions[::-1][:limit]


def make_handler(tracker: Tracker, token: str, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def send(self, status: int, body: bytes, kind: str = "application/json"):
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self, need_token: bool = True) -> bool:
            # The Host check stops DNS rebinding; the token stops other users.
            ok = self.headers.get("Host") in hosts and (
                not need_token or secrets.compare_digest(
                    self.headers.get("X-Token", "").encode(), token.encode()))
            if not ok:
                self.send(403, b'{"error": "Forbidden"}')
            return ok

        def do_GET(self):
            if self.path == "/":
                if self.allowed(need_token=False):
                    self.send(200, PAGE.read_bytes(), "text/html")
            elif self.path == "/api/state":
                if self.allowed():
                    self.send(200, json.dumps(tracker.state()).encode())
            else:
                self.send(404, b"{}")

        def do_POST(self):
            actions = {"/api/block": (tracker.change_block, True),
                       "/api/unblock": (tracker.change_block, False),
                       "/api/trust": (tracker.change_trust, True),
                       "/api/untrust": (tracker.change_trust, False)}
            if self.path not in actions:
                return self.send(404, b"{}")
            if not self.allowed():
                return
            try:
                length = min(int(self.headers.get("Content-Length", 0)), 4096)
                key = json.loads(self.rfile.read(length))["id"]
                action, value = actions[self.path]
                action(key, value)
                self.send(200, b"{}")
            except PermissionError:
                self.send(400, b'{"error": "Run as Administrator or with sudo"}')
            except (OSError, RuntimeError, ValueError, KeyError, TypeError,
                    subprocess.SubprocessError) as error:
                self.send(400, json.dumps({"error": str(error)}).encode())

        def log_message(self, *args):
            pass

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--interval", type=um.positive_float, default=2.0)
    args = parser.parse_args()

    tracker = Tracker(Path("allowlist.json"), Path("blocklist.json"), Path("usb_events.log"))
    token = secrets.token_urlsafe(24)
    server = ThreadingHTTPServer(("127.0.0.1", args.port),
                                 make_handler(tracker, token, args.port))
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            try:
                tracker.poll()
            except Exception as error:  # keep monitoring after a failed scan
                tracker.error = f"Scan failed: {error}"
                print(tracker.error, file=sys.stderr)
            stop.wait(args.interval)

    threading.Thread(target=watch, daemon=True).start()
    print(f"Open http://127.0.0.1:{args.port}/#{token}\nPress Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        stop.set()
        tracker.close()
        server.server_close()


if __name__ == "__main__":
    main()

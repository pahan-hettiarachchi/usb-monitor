# USB Device Monitor

[![Tests](https://github.com/pahan-hettiarachchi/usb-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/pahan-hettiarachchi/usb-monitor/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-lightgrey)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![Security](https://img.shields.io/badge/focus-endpoint%20security-red)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow)](LICENSE)

A lightweight, zero-dependency Python **endpoint security tool** that logs USB connections, raises real-time alerts when an untrusted device connects, tracks USB storage read/write totals, and lets you trust or block devices from a modern local web dashboard.
---
## Demo video = https://github.com/user-attachments/assets/1c07d844-9f59-451c-b605-ab6724799ce1

## Why USB Security Matters

Removable USB devices are one of the most common physical attack vectors on personal and workplace computers. A single unauthorized drive plugged into an unattended workstation can lead to:

- **Data exfiltration** — copying sensitive files onto external flash drives without leaving obvious traces
- **Malware delivery** — introducing trojans, ransomware, or infected executables from untrusted media
- **Rogue peripherals** — unauthorized hardware connecting to endpoints outside an approved inventory

**USB Device Monitor** brings **baseline allowlisting**, **structured audit logging**, and **active device blocking** to your local machine using only the Python standard library—no third-party packages, no background agents, and no cloud telemetry.

---

## Features

- Builds an allowlist from the devices you already use
- Alerts on unknown devices, including ones present at startup
- Logs connections, disconnections, trust changes, block actions, and transfer totals as JSON Lines (`usb_events.log`)
- Uses only the Python standard library (zero external dependencies)
- Modern web dashboard with:
  - **Dark / Light mode** toggle (saved in the browser)
  - Live **summary stat cards** (Connected Now, Unknown Connected, Trusted List, Blocked List)
  - **Collapsible date-grouped Connection History** (`Today`, `Yesterday`, and older dates) with instant search/filter
- Shows bytes read from and written to USB storage drives
- Blocks and unblocks devices directly from the dashboard
- Adds and removes trusted devices from the dashboard
- **Hardened local web server**: binds strictly to `127.0.0.1`, validates the `Host` header to stop DNS rebinding, requires a per-run cryptographic token (`#token`) on API requests, and renders device names with `textContent` only to prevent XSS from untrusted USB descriptors

---

## Screenshots

| | |
| --- | --- |
| ![Dashboard overview](screenshots/Screenshot%202026-12-27%20161931.png) | ![Connected devices](screenshots/Screenshot%202026-12-27%20162115.png) |
| ![Trusted and blocked lists](screenshots/Screenshot%202026-12-27%20162134.png) | ![Blocking workflow](screenshots/Screenshot%202026-12-27%20162146.png) |
| ![Collapsible connection history](screenshots/Screenshot%202026-12-27%20162207.png) | ![History expanded view](screenshots/Screenshot%202026-12-27%20162222.png) |

---

## Dashboard

```bash
python usb_monitor.py baseline   # trust your current devices first
python dashboard.py
```

Open the full link printed in the terminal (including the `#token` part). It changes on every start.

| Button | What it does |
| --- | --- |
| **Trust** | Adds a connected device to the trusted list (`allowlist.json`) |
| **Remove trust** | Takes a device off the trusted list |
| **Block** | Disables the device, and disables it again if it is replugged while monitoring |
| **Unblock** | Enables it again (on Windows, the device must be plugged in) |

Trusting a device does not unblock it.

### Blocking on Windows

Right-click **Windows PowerShell**, choose **Run as administrator**, go to the project folder and run `python dashboard.py`.

On Linux, run `sudo python3 dashboard.py` to allow blocking. Run either the dashboard or `monitor`, not both.

| Feature | Linux | Windows | macOS |
| --- | --- | --- | --- |
| Detect and history | Yes | Yes | Yes |
| Read/write totals | Storage drives | Storage drives | No |
| Blocking | Yes, except keyboards, mice, hubs and the system drive | USB storage drives only | No |

---

## Quick start

```bash
git clone https://github.com/pahan-hettiarachchi/usb-monitor.git
cd usb-monitor
python usb_monitor.py list       # show connected devices
python usb_monitor.py baseline   # trust what is connected now
python usb_monitor.py monitor    # start watching
```

On Linux and macOS, use `python3` if `python` is not found.

| Option | Default | Purpose |
| --- | --- | --- |
| `--allowlist` | `allowlist.json` | Trusted device file |
| `--log` | `usb_events.log` | Event log file |
| `--interval` | `2.0` | Seconds between scans |

---

## Example output

Illustrative, with made-up device details:

```text
INFO  connected: USB Mouse [1111:2222] serial=-
ALERT unknown_device: Flash Drive [3333:4444] serial=EXAMPLE123
INFO  disconnected: Flash Drive [3333:4444] serial=EXAMPLE123
```

---

## How it works

| OS | Source of device information |
| --- | --- |
| Linux | `/sys/bus/usb/devices` |
| Windows | PowerShell `Get-PnpDevice` |
| macOS | `ioreg` |

Each scan is compared with the previous one. A device is identified by vendor ID, product ID and serial number.

---

## Limitations

- **Blocking is not instant.** A device can act before the next scan.
- **Blocking is per device, not per port.** Without a serial number, identical models are blocked together.
- **Keyboards are never blocked**, so malicious USB keyboards (e.g., BadUSB / keystroke injection) are not stopped.
- **Transfer totals are byte counts.** File names are not recorded, and the operating system's own reads and writes are included. The last few seconds before removal may be missed.
- **Blocks can persist.** Unblock devices from the dashboard before deleting the project.
- **IDs can be spoofed.** A malicious device can imitate a trusted one.
- **Polling.** A device plugged in and removed between scans can be missed.
- **Identical devices** without serial numbers cannot be told apart.
- Anyone who can edit the allowlist can trust their own device.

---

## Files created when running

| File | Contents |
| --- | --- |
| `allowlist.json` | Trusted devices |
| `blocklist.json` | Blocked devices |
| `usb_events.log` | Event history |

These can contain serial numbers, so `.gitignore` keeps them out of Git.

---

## Troubleshooting

| Problem | Fix |
| --- | --- |
| "Run as Administrator or with sudo" | Restart the dashboard with elevated rights |
| "Access denied" in the browser | Open the newest link from the terminal |
| `ConnectionAbortedError` after closing or refreshing a tab | Usually harmless |

---

## Running tests

```bash
python -m unittest -v
```

---

## License

This project is licensed under the [MIT License](LICENSE).

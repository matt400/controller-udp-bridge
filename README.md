# Controller UDP bridge

**English** | [Polski](README.pl.md)

> **Work in progress.** This is not a stable program yet: expect bugs and breaking changes.

A UDP bridge that carries DualSense (PS5), DualShock 4, Xbox and Switch Pro controllers to a Windows PC over the local
network. A pad connects over Bluetooth to the **sender** (a small Linux device nearby, e.g. a Raspberry Pi or an old
phone), and on the PC it shows up as a virtual pad (through HIDMaestro). With a long video cable to the TV, the PC can
sit in another room while you play from the couch.

The receiver window handles console mode (picture and sound on the TV), remapping with per-pad and per-game profiles,
touchpad as a mouse, pairing pads and a master pad.

```
      Pad ──Bluetooth──> sender (sender/) ──network, UDP 5005──> PC (receiver/) ──> virtual DualSense / DS4 / Xbox 360 ──> games
                                                                        └──> DSU server (gyro for emulators)
```

## Screenshots

| | |
|---|---|
| ![Main window: pads with battery and latency, click a part to remap it](docs/img/main.png) | ![R2: adaptive trigger effect](docs/img/remap_trigger.png) |
| Main window: pads with battery and latency, click a part to remap it | R2: adaptive trigger effect |
| ![Test view: live inputs, gyro, stick drift](docs/img/test_view.png) | ![Pad self-test](docs/img/selftest.png) |
| Test view: live inputs, gyro, stick drift | Pad self-test |
| ![Pairing pads from the PC](docs/img/bt_drawer.png) | ![Diagnostics: network and Bluetooth links](docs/img/diagnostics.png) |
| Pairing pads from the PC | Diagnostics: network and Bluetooth links |
| ![Settings → Console mode](docs/img/settings_console.png) | ![Settings → Master](docs/img/settings_master.png) |
| Settings → Console mode | Settings → Master |
| ![Settings → Pads](docs/img/settings_pads.png) | ![Settings → Sender](docs/img/settings_sender.png) |
| Settings → Pads | Settings → Sender |
| ![On-screen keyboard (console mode)](docs/img/osk.png) |  |
| On-screen keyboard (console mode) |  |

## What you need

| | PC | Sender |
|---|---|---|
| Hardware | a Windows 10 / 11 computer | Raspberry Pi, an old phone with postmarketOS, or another Linux computer with Bluetooth |
| Software | [Python 3.11+](https://www.python.org/downloads/), [Git for Windows](https://git-scm.com/download/win), [.NET 10](https://dotnet.microsoft.com/download/dotnet/10.0) (for HIDMaestro) | Python 3.11+, `git`, BlueZ, systemd, a kernel with the `hid-playstation` driver |
| Network | the same local network as the sender | preferably a cable (Ethernet); Wi-Fi works but causes latency spikes |
| Bluetooth | - | built-in is enough; a USB dongle (e.g. TP-Link UB500) often has noticeably lower latency - the sender picks it automatically |

## Pad support

✅ works · ⚠️ with limits · ❌ not supported yet · — the pad does not have it

| Pad part | DualSense | DualShock 4 | Xbox 360 / One / Series | Switch Pro | Notes |
|---|:---:|:---:|:---:|:---:|---|
| Buttons (face, shoulders, D-pad, menu, PS / Guide) | ✅ | ✅ | ✅ | ✅ | remapping, per-pad and per-game profiles |
| Analog sticks | ✅ | ✅ | ✅ | ✅ | remap, deadzones, curves, drift test |
| Triggers L2/R2 (analog value) | ✅ | ✅ | ✅ | ⚠️ | remapping and threshold tuning; Switch Pro triggers are on/off only |
| Gyro and accelerometer | ✅ | ✅ | — | ❌ | DSU for emulators, aiming, tilt as a stick, calibration |
| Touchpad (click, 2 fingers) | ✅ | ✅ | — | — | touch in games or mouse (cursor, scroll, right button) |
| Battery and charging | ✅ | ✅ | ✅ | ✅ | level and warning, if the Linux driver reports the battery |
| Lightbar | ✅ | ⚠️ | — | — | own colour per pad, the game's colour or by battery; DualShock 4 needs the `hid-playstation` driver |
| Rumble (2 motors) | ✅ | ✅ | ✅ | ✅ | DualSense: through the driver and HID; others: through the Linux driver |
| Adaptive triggers | ✅ | — | — | — | resistance, click, vibration; from the profile or from the game |
| HD haptics | ✅ | — | — | ❌ | opt-in, from the game's audio, per pad |
| Speaker | ✅ | ❌ | — | — | opt-in, game sound over Bluetooth (Opus); needs libopus on the sender, master pad only |
| Microphone | ❌ | — | — | — | |
| Headphone jack | ❌ | ❌ | ❌ | — | |
| Mute button and its LED | ✅ | — | — | — | the LED follows what the game / program sets |
| Player LEDs | ✅ | — | — | ❌ | follow what the game sets |
| DualSense Edge extras (back buttons, Fn) | ❌ | — | — | — | |
| Pairing and switching the pad off | ✅ | ✅ | ✅ | ✅ | from the PC window, no need to walk to the sender |
| Virtual pad in games | DualSense | DualShock 4 | Xbox 360 | Xbox 360 | through HIDMaestro |

## Installation

### 1. PC (Windows)

In PowerShell or Command Prompt (as administrator when Python is installed for all users: the receiver runs as
administrator and does not see packages that pip put in your user profile):

```
git clone https://github.com/matt400/controller-udp-bridge
cd controller-udp-bridge\receiver
python -s -m pip install -r requirements.txt
python receiver_controller.py --autostart on
python receiver_controller.py
```

- The receiver runs as administrator and downloads [HIDMaestro](https://github.com/hifihedgehog/HIDMaestro) by itself.
  HIDMaestro needs **.NET 10**: if it is missing, Settings → Pads copies the install command, which you run in a normal
  terminal. With `--no-elevate` no virtual pad is created.
- Allow the receiver through Windows Firewall on **private networks** (UDP 5005).
- The receiver lives in the system tray. Note the PC's IP address (`ipconfig`), the sender needs it.

### 2. Sender (Linux)

Raspberry Pi OS / Debian / Ubuntu:

```
sudo apt install python3 python3-evdev bluez git
sudo git clone https://github.com/matt400/controller-udp-bridge /opt/controller-udp-bridge
cd /opt/controller-udp-bridge/sender
sudo cp sender.example.toml sender.toml
sudo nano sender.toml                   # uncomment and set: host = "PC's IP"
sudo ./install-service.sh
```

The service runs as root, so its code lives in a root-owned folder (`/opt`). The installer refuses a clone that another
user can change, e.g. one in your home folder (details: [docs/SECURITY.md](docs/SECURITY.md)).

postmarketOS / Alpine: `doas apk add python3 py3-evdev bluez git`, and `doas` instead of `sudo` in the other commands.

The sender runs as a systemd service and starts by itself when the device boots. Log: `journalctl -u dualsense-sender -f`.
Removing the service: `sudo ./install-service.sh --remove`.

### 3. Pad

1. In the window on the PC click the **Bluetooth** icon in the side menu, then **Scan**.
2. On the pad hold **Create + PS** until the lightbar starts blinking fast.
3. Click **Pair** next to the pad in the list.

After that the PS button is enough: the pad connects by itself.

### 4. Secure the link

In the window: Settings → Security → **Pair with the sender**, hold **Create + Options** on a pad, then press the button
sequence shown there. Details: [docs/SECURITY.md](docs/SECURITY.md).

## Updating

The **Update** button updates and restarts both the PC and the sender. By default (`update_channel = "stable"`) only
signed release tags are installed, and **no release has been published yet**: to get updates, set
`update_channel = "main"` (unverified) in `receiver.toml` and `sender.toml`. More:
[docs/SECURITY.md](docs/SECURITY.md#updates).

## Problems

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## More

- [docs/FEATURES.md](docs/FEATURES.md) – all features of the window, console mode, master pad, Wake-on-LAN and the Test view
- [docs/CONFIGURATION.md](docs/CONFIGURATION.md) – settings files (`sender.toml`, `receiver.toml`, `console.json`) and updating
- [docs/SECURITY.md](docs/SECURITY.md) – pairing, HMAC key, replay protection, what runs with which rights
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) – code structure and tests

## License

[MIT](LICENSE)

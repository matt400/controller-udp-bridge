# Controller UDP bridge

**English** | [Polski](README.pl.md)

**Supported HIDMaestro version: [v2.4.5](https://github.com/hifihedgehog/HIDMaestro/releases/tag/v2.4.5)** (downloaded automatically)

> **Work in progress:** expect bugs and breaking changes.

Play on a Windows PC in another room with a DualSense, DualShock 4, Xbox or Switch Pro controller. The pad connects over
Bluetooth to a small Linux device nearby (the **sender**, e.g. a Raspberry Pi or an old phone), which passes it over the
local network to the PC (the **receiver**). Games see a virtual pad.

```
Pad ──Bluetooth──> sender (Linux) ──network──> receiver (Windows) ──> games
```

It also has a console mode (picture and sound on the TV), remapping with per-game profiles, the touchpad as a mouse and
gyro for emulators (DSU). [All features](docs/FEATURES.md)

| ![Main window](docs/img/main.png) | ![Adaptive trigger settings](docs/img/remap_trigger.png) |
|---|---|

## What you need

- **PC:** Windows 10 / 11, [Python 3.11+](https://www.python.org/downloads/), [Git](https://git-scm.com/download/win),
  [.NET 10](https://dotnet.microsoft.com/download/dotnet/10.0), administrator rights
- **Sender:** Linux with systemd, Bluetooth and Python 3.11+, preferably on a network cable (Wi-Fi causes latency spikes)

## Pad support

| | DualSense | DualShock 4 | Xbox | Switch Pro |
|---|:---:|:---:|:---:|:---:|
| Buttons, sticks, rumble | ✅ | ✅ | ✅ | ✅ |
| Gyro | ✅ | ✅ | — | ❌ |
| Touchpad | ✅ | ✅ | — | — |
| Lightbar | ✅ | ❌ | — | — |
| Adaptive triggers | ✅ | — | — | — |
| HD haptics | ✅ | — | — | ❌ |
| Speaker | ✅ | ❌ | — | — |
| Games see it as | DualSense | DualShock 4 | Xbox 360 | Xbox 360 |

❌ not supported yet · — the pad does not have it. The microphone, headphone jack and DualSense Edge back buttons do not
work yet.

## Installation

### 1. PC

In a terminal opened as administrator:

```
git clone https://github.com/matt400/controller-udp-bridge
cd controller-udp-bridge\receiver
python -s -m pip install -r requirements.txt
python receiver_controller.py --autostart on
python receiver_controller.py
```

Allow it through Windows Firewall on private networks and note the PC's IP address (`ipconfig`).

### 2. Sender

Raspberry Pi OS / Debian / Ubuntu:

```
sudo apt install python3 python3-evdev bluez git
sudo git clone https://github.com/matt400/controller-udp-bridge /opt/controller-udp-bridge
cd /opt/controller-udp-bridge/sender
sudo cp sender.example.toml sender.toml
sudo nano sender.toml                   # uncomment and set: host = "PC's IP"
sudo ./install-service.sh
```

On postmarketOS, install with `doas apk add python3 py3-evdev bluez git` and use `doas` instead of `sudo`.

### 3. Pad

1. In the PC window: **Bluetooth** icon → **Scan**.
2. Put the pad in pairing mode (DualSense: hold **Create + PS** until the lightbar blinks fast).
3. Click **Pair** next to the pad. From then on, the PS button is enough.

### 4. Secure the link

Settings → Security → **Pair with the sender**, hold **Create + Options** on the pad and press the buttons shown.

## Updating

The **Update** button updates the PC and the sender. There is no stable release yet, so set `update_channel = "main"` in
`receiver.toml` and `sender.toml` first (these updates are [not verified](docs/SECURITY.md#updates)).

## More

[Troubleshooting](docs/TROUBLESHOOTING.md) · [Configuration](docs/CONFIGURATION.md) · [Security](docs/SECURITY.md) ·
[Development](docs/DEVELOPMENT.md) · [MIT license](LICENSE)

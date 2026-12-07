# Privileges: plan for running less code as root / administrator

**English** | [Polski](UPRAWNIENIA.pl.md)

Status: a plan (security audit item M3), not implemented yet. Both programs run fully privileged today: the sender as
root under systemd (with the restrictions in [SECURITY.md](SECURITY.md#files-and-permissions)), the receiver as
administrator (GUI, network parser, pythonnet and HIDMaestro in one process). A bug reachable from the network therefore
runs with those rights. The steps below shrink that, smallest risk first; each one needs testing on real hardware (a
phone with a pad, a Windows PC with HIDMaestro), which CI cannot do.

## Sender: a dedicated user instead of root

What root is used for now, and what can replace it:

| Needs | Why | Without root |
|---|---|---|
| `/dev/input/event*`, `/dev/hidraw*` | pad input, rumble and the HID output report | udev rule: the pad's nodes to group `dualsense` (`SUBSYSTEM=="hidraw"`, `SUBSYSTEM=="input"` matched by the Sony / Microsoft / Nintendo USB and Bluetooth ids) |
| `/dev/uinput` (if used) | virtual devices | udev rule: group `dualsense`, mode 0660 |
| `CAP_MKNOD` | a missing `/dev/hidrawN` node is created by hand | drop: with udev creating the node it is never missing |
| `/sys/class/leds/*`, `rfkill*/soft` | lightbar / player LEDs, Bluetooth adapter choice | udev rule: `RUN+="/bin/chgrp dualsense ..."` + `chmod g+w` on those attributes |
| `CAP_NET_RAW`, `CAP_NET_ADMIN` | raw HCI sockets (RSSI, link policy) | `AmbientCapabilities=CAP_NET_RAW CAP_NET_ADMIN` |
| `CAP_SYS_NICE`, `/dev/cpu_dma_latency` | SCHED_FIFO, fast cores, CPU latency | `AmbientCapabilities=CAP_SYS_NICE`; `cpu_dma_latency` via udev group |
| BlueZ over D-Bus (busctl) | scan, pair, trust, connect from the window | a D-Bus policy file allowing group `dualsense` the `org.bluez` interfaces the sender calls |
| `CAP_SETUID`, `CAP_SETGID`, `CAP_KILL`, `CAP_DAC_OVERRIDE`, `CAP_FOWNER` | git as the repository's owner, writing state files in a repository root does not own | drop: the service user owns the repository (or a state directory `StateDirectory=dualsense-sender`) and runs git as itself |

Steps:
1. `install-service.sh --user` (opt-in): create the system user `dualsense`, install `99-dualsense-sender.rules`
   (udev) and `dualsense-sender.conf` (D-Bus policy), set `User=dualsense`, `AmbientCapabilities=CAP_NET_RAW CAP_NET_ADMIN
   CAP_SYS_NICE` and the same three in `CapabilityBoundingSet`. Root stays the default until this is proven on real
   phones (postmarketOS, Debian-based, musl).
2. Move the state files (`slots.json`, `wol.json`, `remote_cfg.json`, `paired.json`, ...) to `StateDirectory=` so the code
   folder can be read-only for the service; the updater then needs the repository owned by `dualsense`.
3. Make the user mode the default; keep `--root` as the fallback.

## Receiver: a small elevated broker, an unprivileged GUI and network

Administrator is needed only for: creating and feeding the HIDMaestro virtual pads, the HID mouse (works on the UAC
desktop), `SendInput` into elevated windows, and the system actions (sleep, shut down, display switching, audio device
switching for the console mode). The window, the network parser, DSU, the profiles and the update check do not need it.

Steps:
1. **Broker process** (elevated, started by the autostart task): owns HIDMaestro and the HID mouse, exposes a named pipe
   `\\.\pipe\dualsense-bridge-<session>` whose DACL admits only the interactive user's SID. Messages are fixed-size
   structs (pad slot, report bytes, mouse deltas, action ids) validated by length, ranges and an allow-list of action ids;
   no Python objects, no paths, no command lines cross the pipe.
2. **Main process** (not elevated): network, DSU, window, settings; sends reports / mouse / action ids to the broker.
   Packet parsing - the code a network attacker reaches first - then runs without administrator rights.
3. The hot path (state -> report at up to 1 kHz) crosses the pipe as one write per report; measure the added latency
   (target: < 0.2 ms median) before switching over.
4. The updater, `pip` and the folder hardening stay in the elevated part, triggered by an explicit window action.

A first step needs no architecture change: keep the network parser free of anything privileged (it already only fills
`rx_state` and calls `rx_padin`), which is what the broker split builds on.

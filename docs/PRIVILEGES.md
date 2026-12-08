# Privileges: plan for running less code as root / administrator

**English** | [Polski](UPRAWNIENIA.pl.md)

Security audit item M3. The sender can run without root (opt-in, below); the receiver is still a plan. By default both
programs run fully privileged: the sender as root under systemd (with the restrictions in
[SECURITY.md](SECURITY.md#files-and-permissions)), the receiver as administrator (GUI, network parser, pythonnet and
HIDMaestro in one process), so a bug reachable from the network runs with those rights.

## Sender: the user "dualsense" instead of root (opt-in)

```
cd /opt/controller-udp-bridge/sender
sudo ./install-service.sh --user          # plus your usual arguments, e.g. --key
```

**Not tested on real hardware yet** - CI checks the installed files only. If something stops working, install again
without `--user` (run `sudo ./install-service.sh --own-root` to hand the repository back to root).

| Needs | Why | How the user gets it |
|---|---|---|
| `/dev/input/event*`, `/dev/hidraw*` | pad input, rumble, the HID output report | udev: Sony HID devices and joysticks to group `dualsense` |
| `/sys/class/leds/*`, `rfkill*/soft` | lightbar, Bluetooth adapter choice | udev: group write on those attributes |
| `/dev/cpu_dma_latency` | CPU wake-up latency | udev: group `dualsense` |
| raw HCI sockets, SCHED_FIFO, fast cores | RSSI, link policy, low latency | `CAP_NET_RAW`, `CAP_NET_ADMIN`, `CAP_SYS_NICE` (the only capabilities left) |
| BlueZ over D-Bus | scan, pair, connect from the window | a D-Bus policy for the user `dualsense` |
| git, state files | the Update button | the repository belongs to `dualsense` |

The installer creates the system user, copies `99-dualsense-sender.rules`, the D-Bus policy and a systemd drop-in, and
gives the repository to that user. `--remove` (or an install without `--user`) takes the three files away.

Limits:
- The repository belongs to the service user, so a compromised sender could change `install-service.sh`. Before running
  the installer again as root, check `git status` (or clone afresh).
- A missing `/dev/hidrawN` is no longer created by hand: udev has to create it.
- The rollback unit still runs as root (it restarts the service); its git runs as the repository owner.
- A deploy key for the updates: `sudo -u dualsense ./setup-update-key.sh`.

Left to do: keep state files in `StateDirectory=` so the code can be read-only for the service; make this the default once
proven on real phones (postmarketOS, Debian-based).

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

To be decided before the split (found while preparing it):
- **The HID mouse defeats the split.** It reaches the UAC prompt, so whoever may talk to the broker (a compromised
  network process, any program of the user) can click "Yes" and become administrator. Either the split mode drops the HID
  mouse (no cursor on UAC prompts or in programs that ignore injected input) or the split protects very little.
- **Pairing key.** `paired.json` is readable by administrators only; the unprivileged network process needs the key. Either
  the file becomes readable by the user, or the broker verifies and signs every packet.
- **Settings and code in one folder.** The split protects only if the user cannot change the broker's code, but then the
  unprivileged process cannot save `settings.json`, `remap.json` and the rest next to it: they have to move to
  `%LOCALAPPDATA%`, with a migration.
- **Game haptics and the speaker.** The composite pad's audio arrives in the process that owns HIDMaestro, so it has to
  cross the pipe too (as do rumble, lightbar and triggers on the way back).

A first step needs no architecture change: keep the network parser free of anything privileged (it already only fills
`rx_state` and calls `rx_padin`), which is what the broker split builds on.

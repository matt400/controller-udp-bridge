# Configuration

**English** | [Polski](KONFIGURACJA.pl.md)

All settings with their defaults and descriptions are in `sender/sender.example.toml` and
`receiver/receiver.example.toml`. Copy the file without `.example` and uncomment the lines you need. The receiver
reads `receiver.toml` next to `receiver_controller.py` by itself; the sender needs `--config sender.toml` (the
service installer adds it). Another file: `--config other.toml`. `*.toml` files are in `.gitignore` because they may contain the key.

When defaults change, the sender fixes lines with **old default values** in `sender.toml` by itself at startup
(e.g. `pad_min_dt = 0.004` -> `0.001`); your own settings, comments and file layout stay, a backup goes to
`sender.toml.bak`. Each key is migrated only once (the list is kept in `sender.toml.migrated`), so a value you set later is never
rewritten. Manually: `python3 sender/sender_migrate.py sender/sender.toml`.

Most receiver options can also be changed in the window, without editing the file: **Settings** (update channel, PS shortcuts
and confirmations, game profiles, silence timeouts, scrolling, the pad / DSU ports and addresses, window start options -
each on the page it belongs to). The sender's own settings are in **Settings → Sender**, both update channels in **Updates and
backups**. What the window saves goes to
`settings.json` and wins over `receiver.toml` (the toml values are what the window shows until the first save). Ports,
addresses and window start options count after a receiver restart (Save restarts it for you); the rest applies at once.
`key` and `allow` are not in the window (the key is paired in Settings → Network and security).

Most often changed:

| Setting | Where | Default | What it does |
|---|---|---|---|
| `host` | sender | 192.168.1.4 (example - set your own) | IP of the PC running the receiver |
| `pad_min_dt` | sender | 0.001 | min. interval between state packets (1 ms = 1000 Hz) |
| `idle_off_min` | sender | 15 | turn the pad off after this many minutes of inactivity, 0 = never |
| `low_latency` | sender | true | sender CPU without deep sleep + fastest cores (requires root) |
| `cpu_latency_us` | sender | 50 | `low_latency`: max. CPU wake-up time in µs |
| `rt_priority` | sender | 10 | SCHED_FIFO with this priority, `0` = normal scheduler (requires root; also works on musl - postmarketOS, Alpine) |
| `rumble` | sender | auto | rumble: `auto` (driver and HID report at once), `evdev`, `hidraw`, `off` |
| `haptics_buffer_ms` | sender | 20 | HD haptics: jitter buffer in ms (10-200); bigger = safer on a bad link, more delay |
| `speaker_buffer_ms` | sender | 30 | the pad's speaker (Bluetooth pad, needs libopus on the sender: `apt install libopus0` / `apk add opus`): jitter buffer in ms (20-200); bigger = fewer dropouts, more delay |
| `speaker_volume` | sender | 100 | the pad's speaker volume (0-255) |
| `speaker_opus_bytes` | sender | 80 | the speaker's Opus bytes per 10 ms frame (30-200; 80 = 64 kbit/s); bigger = better sound, more Bluetooth traffic |
| `speaker_opus_mode` | sender | hybrid | the speaker's Opus mode: `hybrid` (clean on the pad) or `celt` (the old mode: the pad dips the level at every frame edge, which sounds robotic); hybrid costs about 1 ms more CPU per frame |
| `speaker_opus_complexity` | sender | -1 | the Opus encoder's effort, 0-10: lower = less CPU on the sender device, possibly a little less clean sound; `-1` = automatic (1 for hybrid, 5 for celt) |
| `haptics_motors` | sender | haptics | when a game rumbles while haptics or the pad's speaker play (also the speaker alone): `haptics` (motors ignored, logged once) or `rumble` (motors pause the haptics and the speaker) |
| `key` | both | "" | shared HMAC key: signed packets and replay protection ([SECURITY.md](SECURITY.md)) |
| `pair_file` | both | `paired.json` | the key from pairing in the window (used only when `key` is empty); "" = no pairing |
| `update_channel` | both | stable | the **Update** button: `stable` = only release tags `v*` signed with a key from `common/allowed_signers`; `main` = the main branch, unverified ([SECURITY.md](SECURITY.md#updates)) |
| `stale_s` | receiver | 1.0 | silence from a pad longer than this [s] resets its state (buttons, sticks, triggers released); the pad stays plugged in until `unplug_s`. The sender sends a heartbeat every 50 ms, so even 1 s is 20 missed packets: lower values let go of held buttons sooner after a real drop, but a short Wi-Fi hiccup then releases the throttle or brake in the middle of a game |
| `in_bind` | receiver | 0.0.0.0 | address the pad socket listens on; the PC's address on the sender's network = packets from other networks never reach it (not there yet at startup: the receiver waits for it) |
| `dsu_bind` | receiver | 127.0.0.1 | DSU server address; `0.0.0.0` = emulator on another device |
| `dsu_allow` | receiver | [] | with `dsu_bind` open to the network: only these client IPs (e.g. `["192.168.1.30"]`; an entry that is not an IPv4 address is skipped, a list with none lets nobody in); `[]` = any |
| `mouse_sens`, `scroll_sens` | receiver | 0.5, 0.6 | touchpad mouse and scroll sensitivity |
| `ps_modifier` | receiver | true | PS as the shortcut key (PS goes to the game on release) |
| `ps_hold_action` | receiver | gamebar | long PS: `gamebar`, `bigpicture`, `none` |
| `game_profiles` | receiver | true | automatic profile based on the active window (the receiver's own window over a running game keeps the game's profile) |
| `osk_debug` | receiver | false | on-screen keyboard: log whether each focused control counts as a text field (type, class and name; names can be page titles), also with console mode off - for testing the detection |

Remap profiles are saved in `receiver/remap.json`, tied to the pad (MAC), not to the slot. A settings file that cannot be read
(e.g. a typo after a manual edit) is kept as `<name>.bad` before the program saves its own version. The pads the receiver has seen
(kind, last connection, the profile chosen by hand) are in `receiver/pads.json`, which is what lets a pad's profiles be
edited while it is switched off; the file is rebuilt as pads connect and needs no editing.

Console mode has its own file `receiver/console.json` (next to the script). A missing file or an invalid value =
defaults (the file is created and fixed, a corrupted one is kept as `console.json.bad`). Easiest to edit in the window
(Settings), but manual editing works too:

| Key | Default | What it does |
|---|---|---|
| `toggle_button` | `r2` | pad button: `r2`, `l2`, `ps`, `share`, `options`, `cross`, `circle`, `triangle`, `square`, `l1`, `r1`, `l3`, `r3`, `dpad_*` |
| `double_click_ms` | 400 | maximum interval between the two presses (200-2000) |
| `tv_screen` | "" | the screen you play on (device path, pick it in Settings; empty = Windows' "second screen only") |
| `audio_tv` | "" | the sound output of that screen; empty = found by the screen's name |
| `on_sound` | `tv` | sound with the mode on: `tv` (the screen you play on), `keep` (unchanged) or the name of another output |
| `off_picture`, `off_screens` | `prev`, [] | picture after turning the mode off: `prev` (the layout from before the mode) or `pick` (the screens listed in `off_screens`, one or more) |
| `off_sound` | `prev` | sound after turning the mode off: `prev` (the output from before the mode), `tv`, `keep` or the name of an output |
| `pad_lost` | `stay` | what happens when the pad disconnects with the mode on: `stay` = nothing changes, `off` = as when you turn the mode off, `own` = the mode turns off with the three keys below |
| `lost_picture`, `lost_screens`, `lost_sound` | `pick`, [], `prev` | picture and sound for `pad_lost` = `own` (values as for turning off; an empty list = every screen) |
| `timeout_s` | 60 | with `pad_lost` other than `stay`: no packets from the pad for this many seconds = disconnected (5-3600) |
| `startup_mode`, `startup_screens`, `startup_sound` | `prev`, [], `keep` | picture and sound at receiver start (`prev` = what Windows shows, brought back when the mode was on at the last shutdown) |
| `auto_on_master` | true | connecting the master pad turns console mode on |
| `allowed_apps` | desktop, Steam, launchers | mode switching only with these programs in the foreground; empty list = no restriction |
| `minimize` | true | with the mode on, a double touchpad click (no touchpad: Share / View) minimises / restores the game |
| `minimize_target` | `receiver` | what replaces the minimised game: `receiver` (window), `desktop` or `steam` (Big Picture) |
| `keyboard` | true | with the mode on, the pad-driven on-screen keyboard appears in text fields ([FEATURES.md](FEATURES.md)) |
| `tv_width`, `tv_height` | 2560, 1440 | TV resolution after turning the mode on (highest refresh rate for it; 0 = unchanged) |
| `tv_scale` | 200 | TV scaling in %: 100, 125, 150, 175, 200, 225, 250, 300... (0 = unchanged) |

Touchpad mouse, master pad, lightbar, game haptics, Wake-on-LAN, event log settings and virtual pads are in `receiver/settings.json`
(window → Settings, takes effect immediately). Virtual pads (`vpad`, always HIDMaestro; a `backend` key from an older version is ignored),
`fixed_slots` = fixed player order, `slot_mode` = how it is kept: `placeholder` (default; pad 2 waits ~1 s for pad 1, then a neutral pad holds the empty lower slot) | `hold` (waits up to 6 s, never a placeholder), `slot_grace_ms` = the placeholder wait in ms (0-5000, default 1000), `mirror` = the virtual pad follows the physical one (DualShock 4 → DS4, Xbox / other → Xbox 360; `false` = always a DualSense), `hm_auto` = download the
HIDMaestro version pinned in `receiver/hm_pin.json` from GitHub (to `receiver/hidmaestro/vX.Y.Z/`; a new version takes effect after a restart when
an older one is already in use; the previous version stays on disk, and a version that fails to load is written to `receiver/hidmaestro/state.json` as bad - after a restart the previous one loads, delete the file to try again; Settings → Pads and players has a restart button for it), `hm_dll` = a custom `HIDMaestro.Core.dll` or its folder (then no download; with a HIDMaestro already in use it counts after a restart). Window preferences (`ui`): `lang` = `pl` | `en`, `console_view` = `console` (default) | `pc` | `keep` (the layout the window takes when the console mode turns on; `console` = big pad-driven layout, `pc` = mouse layout, `keep` = never changes it), `pads_mode` = `dynamic` (the pad strip shows
the connected pads and, dimmed, the known ones that are not connected) | `fixed`, `pads_count` = how many pads `fixed` always shows (1-8). The number of slots is `slot_count` in `vpad` (1-8, 4 by default,
read at the start); `pads` in `receiver.toml` or `--pads` override it. The
sender stores the Wake-on-LAN settings from the window in `sender/wol.json`.
The sender stores the fixed pad → slot assignment in `sender/slots.json` (`slots_file = ""` disables it).
Gyro calibration from the window (Test view) is in `sender/gyro_cal.json` (`gyro_cal_file = ""` - not saved),
stick drift correction and the accessibility mode in `receiver/padcal.json`, pad tilt as a stick in `receiver/gyrostick.json`
(both next to `remap.json`, included in settings backups on update, as is `pads.json`).
Pad self-test reports (Test view) go to `receiver/reports/` (next to `settings.json`, not in the backups; delete them freely).

### Sender settings from the receiver window

Settings → Sender changes most `sender.toml` keys without touching the file: the receiver sends a signed `cfgset` packet, the
sender checks the value (type and range, `common/cfgspec.py`), applies it at once and saves it in `remote_cfg_file`
(`remote_cfg.json` by default; `""` switches remote changes off). Where both have a key, `remote_cfg.json` wins over
`sender.toml`; "Back to the config file" (or deleting the entry) restores the value from `sender.toml`. Some values are read when
something starts: haptics and speaker buffers, volume and Opus settings at the next sound stream, `grab_*`, `calibrate_s`, `rumble`
and `haptics_motors` when a pad connects next. `rt_priority`, `low_latency` and `cpu_latency_us` need root on the sender. Not
changeable from the window: `host`, `port`, `key`, the `*_file` paths, `bt_adapter`, `stats`. The receiver stores the choice
in `settings.json` (`sender.values`: only what differs from `sender.toml`) and sends it again when the sender comes online.
Changes need the HMAC key on both sides and protocol v3; without them the sender refuses and the window says why.

## Recommended setup (daily driver)

What a PC you play on every day should run with:
- **A paired key**, `key` empty on both sides (Settings → Network and security → Pair). A hand-typed key only if it is
  random (`python3 -c "import secrets; print(secrets.token_hex(24))"`); a weak one is reported at startup.
- **`in_bind` = the PC's address on the sender's network** (Settings → Network and security names it once the sender is connected),
  not `0.0.0.0`: packets from a VPN or public Wi-Fi never reach the receiver.
- **Windows firewall rule for UDP `in_port` on the Private profile only** (and the network set to Private), instead of
  allowing the program everywhere when Windows asks.
- **`update_channel = "stable"`** on both sides (the receiver's in and the sender's: Settings → Updates and backups) once
  the repository publishes signed releases; until then `main` is the conscious choice ([SECURITY.md](SECURITY.md#updates)).
- `dsu_bind = "127.0.0.1"` (the default) unless an emulator runs on another device; then `dsu_allow` with its address.
- `stale_s` at the default 1.0 on Wi-Fi.

## Updating

The **Update** button in the window (or in the tray icon menu) updates **both sides**:
- receiver: by `update_channel` - `stable` (the default) moves to the newest release tag `v*` signed with a key from
  `common/allowed_signers` (nothing signed = refused with the reason), `main` runs `git pull` of the main branch without
  verification - plus `pip install` when `requirements.txt` changed;
- sender: gets a command, does the same on the sender (its own `update_channel`; as the folder owner, also from the root
  service) and restarts itself;
- new code that does not come up within 30 s (or dies first) is rolled back to the previous version automatically and
  the window says "update rolled back, reason: ..." ([SECURITY.md](SECURITY.md#updates));
- the window waits for the sender's result (up to 20 s, with a countdown), shows both results and restarts the receiver;
  a sender that is still pulling after that does not hold the restart - its version shows next to "Sender online" when it is done.

While it runs, the button shows a turning ring and the stage as a percent (download, settings backup, libraries, sender).

The version (commit and date) sits in the top-left corner of the pad stage next to "Sender online". A bar with a
notice appears at the top of the window (the **Update** button is in the icon rail) when:
- a newer version is on GitHub - "Update available: 3 changes - title of the latest" (the window checks this in the
  background 20 s after start and every 30 min, without downloading code and without a login prompt; also a one-time
  tray notification);
- the sender has a different version than the receiver - "The sender has a different version (…) than the receiver
  (…)". This requires git clones on both sides (on the sender the README's clone in `/opt` and
  `install-service.sh` from that folder) and Git for Windows.
Settings and profiles (`console.json`, `settings.json`, `remap.json`, `sender.toml`, `slots.json`) are left untouched,
and after downloading a new version the receiver still makes a backup of them (Settings → Updates and backups) - in case the new
version changes something in them at startup.

A clone from the public repository's https address updates without logging in. A key is only needed for a private
fork or an SSH clone: the sender service runs as root and doesn't have your SSH key, so `git pull` ends with
`Could not read from remote repository`. In that case, once, on the sender, as a regular user (without `sudo` / `doas`):

```
cd controller-udp-bridge/sender
./setup-update-key.sh      # creates a read-only key in .git/ and prints what to paste on GitHub
./setup-update-key.sh      # after adding the key: checks access (prints "OK - the sender can reach ..." when it has access)
```

The reason a sender update failed is shown in the window on the PC (e.g. `Permission denied (publickey)`).
The sender only updates on the default branch (`main`): on another branch or a detached HEAD the window shows
`on branch feat/x, not main - run: git checkout main` instead of pulling.
Without the window: `update.bat` in the main folder (receiver only).

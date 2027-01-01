# Security

**English** | [Polski](BEZPIECZENSTWO.pl.md)

The receiver runs **as administrator** on the PC, the sender runs **as root**, and they talk over UDP on the local
network. Without a key anyone on that network can send them packets, so both sides run **fail-closed** until they are
paired (or share a `key`). Game input is the exception: without a key anyone on the network can steer the pads in a game,
which the window's pairing bar and the tray tooltip say until you pair. With `in_bind = "0.0.0.0"` (the default) the
receiver listens on every network adapter, VPNs and public Wi-Fi included; once the sender is connected, Settings →
Network and security names the PC's address on the sender's network to put in `in_bind` instead.

## What works without a key

Games keep working: pad input reaches the virtual pads, including PS in the game, trigger effects and switching the
remap profile. Everything that reaches beyond the game is off:
- receiver: the touchpad and gyro mouse (also on the UAC prompt), PS shortcuts and master pad actions (sleep, shutdown,
  close the game, swap players), taking the master over with PS + R3, the console mode and minimizing the game, the game's sound and HD haptics sent to the pad;
- receiver window in TV mode: the pad reaches only the pairing bar and the pairing block in Settings → Network and security;
- sender: update, pad power-off and the Wake-on-LAN / event log settings from the network are refused (Wake-on-LAN
  from the pad keeps its last saved settings); of the Bluetooth operations only list, scan, pair and connect run -
  disconnect, forget, power and the adapter choice answer "needs pairing". Pairing a new Bluetooth device needs
  someone at the pads: it runs only within 2 minutes after **Create + Options** were held on a pad already connected
  to the sender while the Bluetooth panel is open in the window (the pad flashes blue), or while no pad is paired with
  the sender yet (the first pad of a sender without a screen); otherwise the window says to hold Create + Options. HD
  haptics, speaker audio and the pad self-test from the network are dropped (the window's self-test asks for pairing);
  the game's rumble, lightbar, player LEDs and trigger effects still work;
- the receiver keeps the sender's address while the sender is alive and drops every packet from another host: such a
  packet neither redirects rumble, triggers or settings to itself nor reaches the pads, the event log, the Bluetooth
  list, the sender's version / update messages, its settings or the pad self-test (a restarted sender is taken over once
  the old address has been silent for 3 s). `in_bind` (the PC's address on the sender's network) keeps packets from other networks out.
- forged packets cannot exhaust memory: packets for a pad slot the receiver does not have are dropped before any
  further handling, and the duplicate filters on both sides remember a bounded number of streams (the ones silent for a
  second go first), however many distinct packets arrive.

With the same `key` on both sides every packet is signed (HMAC-SHA256) and sent in **protocol v3**: each packet also
carries a freshness token, so a recorded packet sent again later is rejected (replay protection). A ping is the one
packet accepted with an old token (a restarted side learns the clock from it), so with a key a ping counts as the
sender - its address, "online" in the window - only when its token is fresh; a replayed one only gets a pong back.

## Pairing (the easy way)

Leave `key` empty on both sides and pair from the window: Settings → Network and security → **Pair**. Until then a
bar on the main screen says pairing is required (or that the keys differ); its **Pair now** button starts it.

1. On any pad hold **Create + Options** until it flashes blue (an Xbox pad: View + Menu, a Switch Pro: Minus + Plus).
2. The window now shows six buttons (cross, circle, triangle, square, L1, R1 in some order), labelled for the connected
   pads: an Xbox pad's are A / B / Y / X / LB / RB, a Switch Pro's B / A / X / Y / L / R, an unknown pad's the
   direction. The buttons count by position, the same way the sender maps them in a game. Press them in that order on
   the same pad. It flashes green when it is done, red after a wrong button (start again).
3. The window now shows four more buttons: the receiver's own sequence. Press them on the pad as well. The sender does
   not know them (they are never sent), so this proves to the receiver that the sender it talks to is yours.
4. Both sides now use the same key, stored in `paired.json` next to each program (on the sender with mode 0600, on
   Windows encrypted and readable by administrators only - see [Files and permissions](#files-and-permissions)). The
   receiver also stores the sender's IP address there. Nothing to restart.

While pairing runs the window shows the sender's IP address; check that it is your phone. If an earlier pairing pinned
another address, the window says so - cancel unless you know why the phone's address changed.

How it works: the receiver and the sender agree on the key with a Diffie-Hellman exchange (2048-bit group, RFC 3526),
which someone listening on the network cannot turn into the key. Someone who answers in place of either side ends up
with a different key on each side, and then the sender expects a different button sequence from the one the window
shows: the first press fails. The receiver first sends only a hash (commitment) of its values and reveals them after the
sender has answered, so whoever sits in the middle has to fix his own values before he sees ours and cannot pick them to
make the two sequences equal: each exchange gives him a 1 in 46 656 chance. The sender completes at most 3 exchanges in
2 minutes ("too many pairing attempts" in the window after that), which caps his tries against the sequence on your
screen. The sender proves it saved the key (an HMAC with it) before the receiver switches. While pairing, the pads
do not control the game or the window.

The sender's sequence proves to the **sender** that the user sees the window; on its own it proves nothing to the
**receiver**. With the phone switched off, a host on the network could take the silent sender's address over, wait for
**Pair now** and run the whole exchange itself - it holds the key it agreed with the receiver, so its confirmation is
valid. That is what the receiver's own sequence (step 3) is for: it is drawn by the receiver, shown only in the window and
checked in pad state packets signed with the new key, so only the holder of the new key who also sees your screen can
press it. Until then the new key is only pending: nothing is saved, the receiver's earlier key (if any) stays in its
file, and everything beyond the game stays off exactly as without a key (mouse, PS shortcuts, master actions, console
mode, pad audio). The first wrong button, a cancel or 60 s without the sequence drop the pending key (1 in 1296 for a
blind guess, and every new try needs you to click **Pair now** again). The receiver also refuses to start pairing
while the sender's address is less than 10 s old or no pad has sent anything through it yet, takes pairing packets only
from the address the pairing started with, and pins the paired sender's IP address: it moves only after a packet
signed with the key and fresh, never after a replayed ping or an unsigned packet. When the two sides have different keys
(one was reinstalled, or the receiver's own sequence was pressed wrong after the sender had saved the new key), the sender's
packets are rejected and it looks offline: **Pair now** then talks to the address they come from, also only once it is
10 s old. The pad cannot be checked in that state; the receiver's own sequence still decides.

The sender takes part in an exchange only after Create + Options were held on one of its pads: until then a pairing
request is only noted. The gesture makes the sender send a random ticket to the PC, and only a request that carries this
ticket starts the exchange. Someone on the network who forges packets from the PC's address does not see the ticket, so he
cannot start an exchange of his own, use up the 3 attempts or cancel yours - and a stray request cannot turn normal play
into guesses. While one window's request is active, another one gets "the sender is already pairing with another window".
Only someone who can read the PC's traffic (a man in the middle) can still disrupt a pairing; he cannot make it succeed.

A key set in `receiver.toml` / `sender.toml` / `--key` / `PADKEY` always wins: pairing does not replace it (the window
says which side has one). `pair_file = ""` switches pairing off. Pair again any time to get a new key.

## Setting a key by hand

1. Generate one: Settings → Network and security → Advanced → **Copy a new key** (the key is marked so that the Windows clipboard history and
   the cloud clipboard do not keep it), or `python -c "import secrets; print(secrets.token_hex(24))"`.
2. Receiver: `key = "..."` in `receiver.toml` (or the `PADKEY` environment variable). Unlike a paired key (encrypted,
   readable by administrators only), a key written there stays plain text that your programs can read; pairing is the
   safer way.
3. Sender: `key = "..."` in `sender.toml`, or `sudo ./install-service.sh <PC IP> --key "..."` - the installer puts the
   key into `/etc/dualsense-sender.env` (mode 0600), not into the service command line, which every user can see in
   `ps`.
4. Restart both. The window warns about a mismatched key in the event log.

A key typed by hand must be random and long: every signed packet is an HMAC of content anyone on the network can see, so
one captured packet is enough to try guesses offline, as fast as the attacker's hardware allows. Both sides estimate the
strength of a hand-set key at startup and warn (the log, and Settings → Network and security in the window) below about 128 bits (32
hex digits or 22 URL-safe base64 characters) or with fewer than 8 different characters. The key still works; replace
it. Stretching a weak key with a key-derivation function would not help here (a 4-digit key stays 10 000 guesses), so
the fix is a random key or pairing, whose key is 256 random bits.

Both sides must run the same version (update them together with the Update button). A leftover `auth.json` from an
older version is no longer used and can be deleted.

## Other settings

| Setting | Where | Default | Why |
|---|---|---|---|
| `allow` | receiver | "" | accept packets only from this IP (the sender); a filter, not protection: a UDP source address is easy to fake on the local network, only the key authenticates |
| `dsu_bind` | receiver | `127.0.0.1` | the DSU server (gyro for emulators) only for this PC; `0.0.0.0` = an emulator on another device, but then anyone on the network sees the pads' motion and buttons, and a request with a faked address makes the receiver stream to someone else (capped by `dsu_max_clients`) |
| `dsu_max_clients` | receiver | 4 | at most this many DSU subscribers (each gets a stream of up to `dsu_hz` packets/s) |
| `dsu_allow` | receiver | `[]` | with `dsu_bind` open to the network: only these client IPs get answers and streams (e.g. the emulator device); requests with a wrong CRC32 are ignored either way |

## Files and permissions

- **Paired key (`paired.json`).** On Windows the receiver writes it with its own permissions, not the folder's: only
  SYSTEM and Administrators can open it, so a program you start without elevation cannot read the key and pose as the
  sender. The key inside is encrypted with DPAPI for this PC, so a copy of the file (a backup, a synced folder) is useless
  elsewhere. A file saved by an older version, or one that lost these permissions (**Secure** in the window resets them), is
  rewritten this way when the receiver starts as administrator - no need to pair again. A receiver running without
  elevation still saves and uses the key, and Settings → Network and security says the file is readable. A key set by hand in
  `receiver.toml` is not covered: that file keeps the folder's permissions.
- **Receiver folder.** The receiver (and the autostart task with highest privileges) runs code from its folder as
  administrator. If the folder belongs to your regular account, any program you run can change that code. Settings →
  Network and security → Program folder → **Secure** gives the folder to Administrators (read-only for regular users); the receiver still
  saves settings and updates itself. When the receiver runs from a git checkout this covers the whole repository
  including `.git`: the updater runs git as administrator there, so a `.git` you can write to (hooks, config) would
  run code as administrator at the next update check. The check looks at the owner **and** the permissions: a folder an
  administrator created under `C:\` belongs to Administrators but inherits "Authenticated Users: Modify" from the drive,
  so it counts as exposed too. While the folder is exposed the receiver does not run git at all (no update check, the
  Update button explains why) until you secure it. It also keeps no task that starts it as administrator without a UAC
  prompt: the autostart task drops to normal privileges and the start-on-demand admin task is removed, so every start
  asks through UAC (an autostart task whose receiver is gone, e.g. after moving the folder, is pointed at the running one);
  after **Secure** the tasks get their privileges back. Only a task that runs this receiver's own script is raised, and
  always with this receiver's Python: any program can write a task without privileges under that name. Python installed "for this user only"
  and an own HIDMaestro DLL in a folder you can write to have the same problem (and the same effect) - install Python for
  all users.
- **What runs as administrator.** Every Python the receiver starts (restart, elevation, the autostart and
  DualSenseBridgeAdmin tasks, pip) gets `-E -s`: no `PYTHON*` variables and no packages from your user profile
  (`%APPDATA%\Python`), which any of your programs could change. A task made by an older version gets the flags at the
  next start as administrator; a receiver started by hand as administrator without them is reported in Settings →
  Network and security. `update.bat` starts Python with the same flags, so running it as administrator does not load modules from
  your `PYTHONPATH` either, and by full path, never `python` from `PATH` or the current folder: the interpreter the
  receiver recorded when it last ran as administrator (`receiver\interpreter.txt`, the same one every elevated start
  uses), or without it `py.exe` from the Windows folder - start the receiver as administrator once before using
  `update.bat`. System tools (schtasks, icacls, shutdown, DisplaySwitch) are run from System32 by full path, and the
  updater running as administrator uses only Git installed for all users, never one from `PATH` or your profile: from
  `C:\Program Files`, or from the folder Git for Windows recorded in the registry (e.g. on another drive) when neither
  it nor any folder above it can be changed by an ordinary user. A folder on another drive often inherits "Authenticated
  Users: Modify" from the drive root; such an install is refused and named in Settings → Network and security. Steam Big Picture (the long-PS action, minimizing to Steam) is opened through Explorer, so Steam starts with
  your rights, not as administrator: the `steam://` handler is read from a part of the registry your programs can
  write. .NET 10 is not installed by the receiver (winget sits in a folder your programs can write to): Settings →
  Pads and players copies the install command for an ordinary terminal, then **Check now** finds it.
  An elevated process also inherits your environment variables, which any of your programs can change, so the
  receiver drops at startup those that would make git, pip, .NET or OpenSSL load or run something of yours: `GIT_*`,
  `GCM_*`, `PIP_*`, `DOTNET_*`, `COMPlus_*`, `CORECLR_*`, `PYTHONNET_*`, `OPENSSL_*`, `SSL_CERT_*` and a few more (their
  names, not values, are in the log). git as administrator ignores your `%USERPROFILE%\.gitconfig` (hooks, fsmonitor,
  credential helpers there ran as administrator) and, for an SSH remote, your `.ssh\config`; pip ignores `pip.ini` and
  `PIP_*`. .NET installed only in your profile (`DOTNET_ROOT`) is not used - install it for all users.
  Over SSH it also does not trust `.ssh\known_hosts` from your profile (your programs could add a fake github.com there):
  host keys come only from `common/github_known_hosts` (GitHub's published keys), so a remote on another SSH host fails
  the update - use an https remote there. The sender's update over SSH uses the same pinned keys (no key is accepted on
  first use), and both sides tell git to trust only their own repository despite its owner (not every repository).
- **Settings backups.** `remap_file` can point to a folder you may write to, while `backups/` sits next to
  `settings.json`. A backup copies only plain files there: a link (symbolic or hard) in place of a settings file is
  skipped, so it cannot make the receiver copy a file only administrators can read into a backup.
- **HIDMaestro download.** Besides the pinned SHA-256 of every file, the size of each file is checked in the zip's
  directory before anything is downloaded or written: a tampered release cannot fill the disk before the hash check.
- **Sender tools.** The sender (root) starts busctl, bluetoothctl, hciconfig and ip by full path from `/usr/sbin`,
  `/usr/bin`, `/sbin` and `/bin` only, never from `PATH`.
- **Sender folder.** The service runs as root, so the code must not be changeable by anyone else. The README clones it
  as root into `/opt`. The installer refuses a repository that another user owns or that sits under a folder others can
  change (in `/home/USER` your user could rename the repository and put their own in its place). An existing clone in
  your home folder: move it, e.g. `sudo mv ~/controller-udp-bridge /opt/`, and run `sudo ./install-service.sh --own-root
  ...` from `/opt/controller-udp-bridge/sender` (gives the repository to root; the Update button keeps working, run
  `setup-update-key.sh` with `sudo`/`doas` afterwards). `--allow-insecure` installs anyway, with a warning. The service
  starts Python with `-E -s` (no `PYTHON*` variables, no packages from root's home).
- **systemd.** A failure of the service runs `dualsense-sender-rollback.service` (see [Updates](#updates)); it acts only
  while an update is on probation. The service runs with `NoNewPrivileges`, a read-only file system outside the repository
  (`ProtectSystem=strict`), read-only `/home`, private `/tmp`, only the capabilities it needs (raw Bluetooth sockets,
  real-time scheduling, `mknod`, running git as the repository owner, writing in that folder), the network families it uses
  and no namespaces, mounts, kernel modules or debugging calls (`systemd-analyze security dualsense-sender` shows the rest). If something stops working on your system:
  `sudo systemctl edit dualsense-sender` and reset the offending option.

## Sender settings from the window

Changing the sender's settings (Settings → Sender) is accepted only in protocol v3 with a valid HMAC: a sender without a
key, or a packet in v2, answers with a refusal and changes nothing (see also "What works without a key" above). Every
value is range-checked by the sender; host, port, key and file paths cannot be changed this way. `remote_cfg_file = ""`
in `sender.toml` switches the feature off.

## Bluetooth from the window

Pairing from the window works only for game controllers; only pads get the "trusted" flag (a trusted device can
connect by itself). After pairing the adapter is no longer pairable. A device can still pretend to be a pad - pair
only while you are watching the list. Without a key the sender pairs a new device only right after Create + Options
held on a connected pad, or before its first pad (see "What works without a key"), so a host on the network cannot
add a fake pad by itself.

## Text from the network in the window

Names and messages that come from outside the receiver - Bluetooth device and adapter names, the sender's update error,
the commit subject - are shown as plain text, tooltips included. HTML in them appears as written, so a name cannot draw
fake window elements or make the receiver open a file or a network share (on Windows that would send your login hash to
whoever runs the share).

A pad's identity comes from the pad itself (a USB pad can report any serial number). Both sides accept only a MAC
address or a short device path as a pad id and turn anything else into a short hash, so a pad cannot pass itself off as
a game profile of another pad. Device names and ids are written to the sender's log without control characters. The
sender groups a pad's devices (pad, motion sensors, touchpad) by the HID device they belong to, so a device that reports
a connected pad's MAC cannot attach itself to that pad; while two devices claim one id, the first one keeps it and the
other is ignored with a line in the log.

## Updates

The receiver runs as administrator and the sender as root, so the **Update** button decides whose code gets those rights.

- **Signed releases only (`update_channel = "stable"`, the default).** An update moves only to the newest release tag
  `v*` that carries a valid SSH signature by a key listed in `common/allowed_signers` (checked with `git verify-tag`; a
  valid signature by any other key fails). The signers file is read from the version already installed, never from the
  one just downloaded, so a release cannot vouch for itself. Only a fast-forward is taken (no downgrade, nothing
  rewritten), and a release tag that was moved on GitHub is refused. A taken-over GitHub account or a bad merge on
  `main` therefore reaches nobody until someone with the signing key tags it.
- **No signed release yet** (the key is in `common/allowed_signers`, but no `v*` tag has been published): the stable channel refuses to update
  and the window says so. Set `update_channel = "main"` in both `receiver.toml` and `sender.toml` (or in Settings → Updates and backups
  for the receiver and Settings → Sender for the sender) to follow the main branch as before (`git pull --ff-only`,
  **unverified**) - an explicit choice. The sender's channel is changed like its other settings (protocol v3 with a valid
  HMAC only): it picks the update rule, while the code still comes from the sender's own git remote.
- **Publishing a signed release** (maintainer): add your public key to `common/allowed_signers`
  (`you@example.com namespaces="git" ssh-ed25519 AAAA...`) in a commit that users install once by hand or through the
  `main` channel; then `git tag -s v1.2.3 -m v1.2.3` with `gpg.format = ssh` and `user.signingkey` set, and push the tag.
- **Rollback.** Before restarting into new code the updater notes the previous commit in `.git/dualsense-update.json`.
  The new code is on probation: the sender must run its ping loop for 10 s, the receiver its network thread and window,
  within 30 s. Otherwise - or if an earlier start of the new code died - the repository is reset to the previous commit
  and the old version starts again; the window shows "update rolled back, reason: ...". Receiver code that cannot even be
  imported is undone at that same start (`receiver/rx_rescue.py`, standard library only); the exceptions are that file and
  `receiver_controller.py` themselves. On the sender a systemd
  `OnFailure=` unit (`dualsense-sender-rollback.service`, a root-owned copy of `sender/service/rollback.py` in
  `/usr/local/lib/dualsense-sender/` that updates cannot change) also rolls back new code that cannot even start, and
  `StartLimitIntervalSec` / `StartLimitBurst` stop an endless restart loop.

## Threat model

Who the protections above are for, and what each one stops. "Attacker" is a host on the same network (or on any
network `in_bind` lets in) that can send any UDP packet with any source address and record what it sees on the air.

| Threat | What stops it |
|---|---|
| Forged pad input / commands without a key | fail-closed: only game input works (see [What works without a key](#what-works-without-a-key)) |
| Forged or replayed packets with a key | HMAC-SHA256 on every packet, protocol v3 freshness token, exact-replay filter |
| A recorded ping replayed after the sender went quiet (to take its address: rumble, settings and the pairing hello would follow) | a ping counts as the sender (address, "online") only with a fresh token; a stale one gets just a pong to its own source |
| A weak hand-set key guessed offline from one captured packet | a strength check at startup on both sides (~128 bits), shown in the log and in Settings → Network and security; pairing gives 256 random bits |
| Passive listener during pairing | Diffie-Hellman: the key never travels |
| Man in the middle during pairing | the commitment + the sender's button sequence (1 in 46 656 per exchange, 3 exchanges per 2 min) |
| A host posing as the sender during pairing (the phone off, its address taken over) | the receiver's own button sequence: the key stays pending (nothing saved, no features beyond the game) until it is pressed in packets signed with that key; pairing refused for 10 s after the sender's address changes and before any pad; pairing packets only from the session's address; the sender's IP pinned and shown |
| A taken-over GitHub account or a bad merge reaching root / administrator through **Update** | the stable channel installs only release tags signed with a key from `common/allowed_signers` (read from the installed version), fast-forward only, moved tags refused; `main` is an explicit opt-in |
| An update that breaks the start (and with it the Update button) | probation with automatic rollback to the previous commit (in-process watchdog, a check at the next start, the sender's systemd `OnFailure=` unit outside the repository), a start limit |

Not covered yet: the amount of code that runs privileged (the whole receiver as administrator; the sender as root unless
installed with `--user`) - see [PRIVILEGES.md](PRIVILEGES.md).

## Reporting a problem

Open an issue on GitHub. For something that shouldn't be public, use GitHub's private vulnerability reporting
(Security tab → Report a vulnerability).

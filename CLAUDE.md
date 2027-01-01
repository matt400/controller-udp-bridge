# DualSense bridge – instructions for Claude

DualSense pad → Bluetooth → **sender** (Linux, evdev) → UDP 5005 → **receiver** (Windows) → virtual DualSense / DS4 / Xbox 360
(HIDMaestro, the only backend: admin + .NET 10) + DSU server (127.0.0.1:26760). Feedback (rumble, lightbar, triggers) flows back.

## Stack
- Python 3.11+ (CI: 3.12 and 3.13, plus an import check on Windows), no framework, no build step.
- Sender: `evdev`, asyncio, BlueZ (`busctl` / `bluetoothctl`), systemd; also works on musl (postmarketOS, `doas`).
- Receiver: PySide6 (window + tray), `pythonnet` + HIDMaestro (.NET 10), `pycaw`, `winotify`, ctypes WinAPI.

## Layout
```
sender/    sender_controller.py (entry point) + sender_*.py; install-service.sh, service/
common/    proto.py (wire protocol), fileio.py (atomic writes, JSON state files, config loading), gitupdate.py (git version + update for both sides), cfgspec.py (sender settings changeable from the receiver; ids are append-only), pairing.py (key agreement + pad-confirmed pairing), github_known_hosts (GitHub's SSH host keys pinned for updates), the one copy used by sender and receiver
receiver/  receiver_controller.py (entry point) + rx_*.py (logic) + rx_qt*.py (window)
tests/     Linux tests with Windows/evdev stubs (rxenv.py); fakebin/ = fake bluetoothctl; run_tests.sh = the CI entry (finds tests by name)
docs/      EN by default, PL as *.pl.md (user docs, not needed for code work)
tools/     screenshots.py (offscreen window screenshots -> docs/img), hm_pin.py (move / check the HIDMaestro pin, receiver/hm_pin.json),
           import_smoke.py (imports every receiver module without stubs; the Windows CI job), net_smoke.py (the network side on localhost), ci/ (pinned CI tools)
update.bat, .github/workflows/tests.yml, hm-pin.yml (weekly check of the pinned release), audit.yml (dependency advisories), weekly.yml (fuzzing, soak)
```
Modules import each other by flat name (no packages): run things from inside `receiver/` or `sender/`.

## Module map
Every module has a docstring with its role; find the file here before opening anything.

**Sender** (`sender/`)
- Core: `sender_controller` (main, `forever()`), `sender_config` (DEFAULTS + CLI), `sender_supervisor` (pad discovery, slots, pad lifecycle),
  `sender_ctrl` (`Ctrl`: one pad, packets), `sender_streams` (starts the read loops, battery poll, heartbeat) + `sender_evread` (`pump`: raw evdev reads, `RateMeter`), `sender_padstream` (buttons / sticks), `sender_motion` (gyro / accelerometer, autobias, `BtDelay`), `sender_touch` (touchpad, mouse, taps), `sender_net` (UDP, feedback, pongs: all state in the `Net` object `link`, typed packet handlers in `link.handlers`; `net.emit` etc. are bound to it), `sender_state`.
- Feedback and features: `sender_rumble` (class `Rumble`: the rumble ways, their timers, the hidraw transport) + `sender_ffrumble` (the evdev FF effect) + `sender_trigfx` (`TriggerFx`: adaptive-trigger state from the PC; no I/O) + `sender_audiomode` (mixin of `Rumble`: entering / leaving the actuators' audio mode for haptics and the speaker, speaker volume, game-motor policy) + `sender_hidraw` (finding / creating the pad's hidraw node, firmware version, FF support) + `sender_report` (pure builders: output report, trigger effects, no I/O) + `sender_hidwrite` (the hidraw writer thread: a slow write never stalls the loop), `sender_haptics` (HD haptics: jitter buffer, report 0x32), `sender_speaker` (the pad's speaker: jitter buffer, Opus in report 0x36, shares the clock with haptics) + `sender_opus` (libopus over ctypes), `sender_tick` (the audio tick timer: timerfd in the loop, `call_at` fallback; `call_later` / `OneShot` for one-shot timers), `sender_calib` (gyro calibration per MAC), `sender_wol` (Wake-on-LAN from the pad), `sender_remotecfg` (settings changed from the receiver window: cfgset / cfgval, `remote_cfg.json`), `sender_pairing` (the sender's half of pairing: Create + Options first issue a ticket sent to the PC, the exchange runs only for it, the button sequence checked on that pad, `paired.json`), `sender_mute` (the mute button: a press seen on the kernel's mute LED -> `MUTE_BIT` pulse), `sender_selftest` (the pad self-test: write records of rumble with times from the writer thread, system / counter records, answered on request; armed only during a test),
  `sender_control` (PC commands, idle power-off, info), `sender_events` (event packets), `sender_batt`, `sender_update`,
  `sender_padtype` (which kind of pad: DualSense / DualShock 4 / Xbox / other by USB id, and the plan that translates its evdev axes and keys into the DualSense layout; the `padkind` packet).
- System: `sender_bt` + `sender_bluez` (busctl runner, GetManagedObjects parsing, error texts) + `sender_btadapter` (BlueZ driven from the receiver window, several adapters), `sender_btlink` (RSSI / link quality of connected pads over raw HCI, the `btlink` packet), `sender_rt` (low-latency mode, needs root),
  `sender_migrate` (sender.toml migration), `sender_ioctl`, `sender_systool` (system programs by full path from the system folders, never PATH: the sender is root).

**Common** (`common/`, used by both sides)
- `proto` (wire protocol: packet codec, HMAC, `BtDevice` = one entry of the Bluetooth list), `fileio` (atomic file writes, `read_json_object`, `load_config`), `gitupdate` (git version + update), `cfgspec` (sender settings changeable from the receiver; ids are append-only), `pairing` (pairing: DH group 14, HKDF, the button sequence, its own packets with header version 4 outside the codec, `paired.json`).

**Receiver** (`receiver/`)
- Core: `receiver_controller` (main), `rx_config` (DEFAULTS + CLI), `rx_state` (`S.xxx`, `S.clock` = the PC clock of pong2 / latency, `run_forever`, `wait_slots` / `slots_touched`: slot threads wait on slot changes, no polling), `rx_padstate` (`PadState`: the live state of one pad, a slotted dataclass), `rx_net` (the socket: receive, authentication, control packets, sending, silence) + `rx_padin` (the per-pad packets: state hot path, touch, click, ident, battery codes, `clear_slot`),
  `rx_general` (settings.json section `general`: the receiver.toml options that the window can change), `rx_fbcfg` (how strongly feedback plays: main settings overridden by the profile),
  `rx_winapi` (timer, SendInput, single instance, UDP sockets), `rx_settings` (settings.json, changed without restart).
- Virtual pads: `rx_vpad` (pads on demand, the reason when HIDMaestro fails, retry on the next connection), `rx_hm` (HIDMaestro: loading, DualSense, DS4 and Xbox 360 pads) + `rx_hm_il` (the IL delegates: SubmitState / Touch / Mouse, memory copy; `HMError`) + `rx_hm_state` (the pad's state as the native block SubmitState reads; HIDMaestro builds the DualSense / DS4 / Xbox 360 reports from it) + `rx_hm_output` (parsing what a game sends back: rumble, lightbar, triggers, LEDs), `rx_hm_update` (downloads the HIDMaestro pinned in `hm_pin.json`),
  `rx_feedback` (game rumble, lightbar, pulses; also the public face of `rx_fbstate` = per-slot state (`FeedbackState`: what the game set + game-rumble expiry) + constants, `rx_fbtrig` = trigger effects + game LEDs), `rx_haptics` (game HD haptics: composite pad audio → 3 kHz → `T_HAPT`, default audio guard), `rx_speaker` (game sound → mono, equalizer, resampled 48 → 45 kHz → `T_SPK` frames, second reader of the haptics audio ring), `rx_eq` (the speaker's 5-band equalizer: biquads, presets, no Qt), `rx_lightbar`, `rx_dsu` (Cemuhook server).
- Input processing: `rx_buttons` (tables, remap, remap.json), `rx_profiles` + `rx_editor` (profile model, no Qt), `rx_known` (the known pads: pads.json, offline pads shown in unused slots (`S.ghost`), the manual profile choice kept per pad), `rx_shape` (sticks / triggers),
  `rx_gyro` (gyro mouse), `rx_gstick` + `rx_gstick_io` (tilt → stick), `rx_mouse` (touchpad mouse), `rx_hidmouse` (the cursor as a HIDMaestro HID mouse: reaches UAC and windows that drop SendInput; the only way to move the cursor), `rx_ptp` (the touchpad served by the HIDMaestro driver), `rx_padcal` + `rx_drift` (drift deadzone), `rx_access` + `rx_reach` (accessibility mode: range / deadzone / curve / tremor damping of the physical sticks + wizard),
  `rx_hotkeys` + `rx_shortcuts` (PS-modifier shortcuts), `rx_master` (master pad), `rx_timers` (their hold timers and detached actions), `rx_swap` (temporary P1 <-> P2 swap), `rx_testmode` (Test view, emergency exit).
- Windows integration: `rx_console` (console mode monitor ↔ TV), `rx_minimize` (double touchpad click in console mode: minimise / restore the game), `rx_osk_focus` (the on-screen keyboard's focus watch: UI Automation thread, one cached read per poll, debug verdict log) + `rx_osk_rules` (text-field rule, show / hide debounce, no Windows) + `rx_osk` (the keyboard: which pads it holds (`S.set_osk`), the typing guard, handing pads back) + `rx_osk_input` (pad inputs -> keyboard actions, no Qt) + `rx_osk_layout` (layers, halves, placement, no Qt), `rx_display`, `rx_audio` (pycaw), `rx_games` (foreground program → profile, stop rumble) + `rx_autonote` (what the window tells the user after a program change: the switch with its undo, the one-time offer of a profile; a bounded queue, no Qt) + `rx_profsrc` (where a pad's profile comes from - manual / game / pad - and the pad's state, for the tile line and its tooltip; no Qt),
  `rx_gamebar`, `rx_autostart` (Task Scheduler).
- Support: `rx_i18n` (PL texts in code + EN dict), `rx_status` (texts and levels for the window, `BatteryWatch`), `rx_numbers` (parsing / formatting of number fields, no Qt), `rx_events` (log model), `rx_latency`, `rx_security`, `rx_pairing` (the window's half of pairing: hello, the sequence to show, the confirmed key, pads blocked meanwhile), `rx_keyfile` (`paired.json` on Windows: DPAPI + readable by administrators only), `rx_backup`, `rx_update` (git pull), `rx_rescue` (undoes an update whose new code cannot start; standard library only),
  `rx_bt` (sender Bluetooth model), `rx_diag` (network / Bluetooth link numbers for the Diagnostics tab, no Qt), `rx_selftest` (the pad self-test run: steps, the sender's records, no Qt) + `rx_selftest_report` (the versioned Markdown + JSON report, `receiver/reports/`), `rx_sender_cfg` (the sender's own settings: cfgval table, push on online, no Qt), `rx_icon`.
- Window (PySide6): `rx_qt` (main window), `rx_qt_home` (the PC home screen: pad strip, remap chips, bottom bar, side panel), `rx_qt_details` (the Details view of one pad), `rx_qt_battery` (the shared battery glyph), `rx_qt_mode` (switching PC <-> Console, a mixin of the window), `rx_qt_cshell` (the Console layout) + `rx_qt_cpages` (its rows and categories, no widgets) + `rx_cnav` (its pad logic, no Qt), `rx_qt_console_general` (the controls of that section + the Window and start page), `rx_qt_padcard` (the pad card on top of the Diagnostics), `rx_qt_update` (the Update button flow, a mixin of the window), `rx_qt_pad` (the pad view: arrows, badges, hover, animation) + `rx_qt_padart` (the DualSense / DS4 / Xbox / Switch Pro drawings, photo skins) + `rx_qt_padlive` (sticks, triggers, pressed controls) + `rx_qt_arrows` (remap arrows), `rx_qt_panels` (right column), `rx_qt_console` (settings window: 11 pages in a left column, the count of unsaved changes, Undo / Save; most pages are mixins: `rx_qt_console_mode` (console mode) / `_vpad` (pads and players) / `_haptics` / `_light` (+ waking the computer) / `_safety` (updates and backups, network and security), shared base in `_util`), `rx_qt_form` (the building blocks of a page: rows, choices, cards, folds, the category column) + `rx_qt_glyphs` (line icons and texts with pad buttons: `[PS]`, `[r2]`; `KeyLabel`), `rx_qt_test`, `rx_qt_selftest` (the pad self-test block of the Test view), `rx_qt_access` (the accessibility tab of the profile editor), `rx_qt_osk` (the on-screen keyboard's non-activating window) + `rx_qt_osk_footer` (its button legend and pad pills) + `rx_qt_osk_own` (the receiver's own text fields from Qt focus, armed by a click or cross; never UIA),
  `rx_qt_padscope` (the "these settings are for" bar of the per-pad settings pages: all pads or one, reset),
  `rx_qt_sidebar` (the vertical icon menu), `rx_qt_sections` (the editor's vertical section list with change counts), `rx_qt_toast` (the notice floating over the window), `rx_qt_diag` (Diagnostics tab: tiles, charts), `rx_qt_bt`, `rx_qt_sendercfg` (Sender page of the settings window), `rx_qt_cdlg` (the Console layout's settings: the settings window's controls as big rows, Options = its Save) + `rx_qt_ctext` (the editor over a text row), `rx_qt_cpair` (the Console layout's full-screen card for pairing and calibrations) + `rx_qt_ccal` (drift / gyro calibration started from the Console pad rows, no Qt) + `rx_qt_ctest` (the side column of the Console layout's Test screen), `rx_qt_tv` (pad control in TV mode), `rx_qt_drawer`, `rx_qt_keys`, `rx_qt_log`, `rx_qt_gstick`, `rx_qt_gyro` (gyro aim preview), `rx_qt_screens` (screen / fullscreen placement), `rx_qt_scenes` (the console mode page's parts: numbered screens, the map of a result, the situation and screen cards), `rx_qt_csettings` (the look of the Console layout's settings rows and the column beside them),
  `rx_qt_tokens` (design tokens: colours, font, sizes of PC / Console), `rx_qt_style`, `rx_qt_icons`, `rx_qt_widgets`, `rx_qt_number` (the number field: unit inside, bounds on commit).

**Large files** – grep or read by range, never whole: `rx_i18n` (translation dicts), `proto` (in `common/`), `rx_qt`, `rx_qt_console`,
`sender_rumble`, `sender_bt`, `rx_net`.

**Runtime files** (gitignored, never commit, no need to read): `*.toml` except `*.example.toml`, `remap.json`, `settings.json`, `console.json`, `console_prev.json`, `slots.json`,
`wol.json`, `remote_cfg.json`, `gyro_cal.json`, `bt.json`, `padcal.json`, `gyrostick.json`, `pads.json`, `paired.json`, `receiver_ui.ini`, `receiver/interpreter.txt`, `receiver/backups/`, `receiver/reports/`, `receiver/hidmaestro/`.

## Hard rules
- `common/` holds the only copy of `proto.py`, `fileio.py`, `gitupdate.py`, `cfgspec.py`, `pairing.py`; never copy them into `receiver/` or `sender/`
  (`run_tests.sh` fails on that).
  Entry scripts and tests put `common/` on `sys.path` (a new entry script or test needs the same line); mypy uses `mypy_path`.
- Both sides ship from this repo and are updated together: each packet has one format, no variants for an older peer.
  A format change bumps `proto.SENDER_VERSION` (the receiver warns on a mismatch). Keep ping, cmd (CMD_UPDATE) and the
  update flow unchanged, so the Update button still reaches an older sender.
- Hot path (evdev read, packing, UDP receive, virtual pad state building) – no allocations or copies, latency is what matters.
- Settings files are written only via `fileio.write_file` / `fileio.write_json` (atomic, fsync).
- Window texts go through `rx_i18n` (PL + EN); never hardcode UI strings.
- Windows code (ctypes, pythonnet, COM) must import on Linux using the stubs from `tests/rxenv.py`.

## Code style
- Files: `sender_<area>.py`, `rx_<area>.py`, window `rx_qt_<area>.py`; snake_case.
- Comments, docstrings and CLI help are in English (`tests/test_english_source.py` checks comments and `help=`) and explain how the code works (not just what, but how and why); a module docstring describes the module's role (and, in entry-point files, lists the modules). Texts shown in the window stay as `_("...")` keys (in Polish, translated in `rx_i18n`).
- Receiver: shared state lives in `rx_state` (`S.xxx`, `S.lock`); long-running thread loops go through `rx_state` (run_forever).
- Sender: asyncio; loops are wrapped in `forever()` (restart after an exception, never kill the process).
- Configuration: `DEFAULTS` in `sender_config` / `rx_config`, TOML/JSON file, CLI flags override the file.
- Lint and types: `ruff` and `mypy` (strict) per `pyproject.toml` (line length 140, py311). New functions get type annotations; a
  return type is required for new code (`-> None` included).
- Docstrings follow the Google convention (ruff `D`); complexity is capped (C901 max 12, PLR0912 / PLR0915): split a long function instead of adding `noqa`.
- Per-pad state lists in `rx_state` are empty until `init()` fills them (one entry per slot); a listener that can run earlier checks `if S.states`.

## Tests
```
pip install evdev ruff mypy PySide6-Essentials
./tests/run_tests.sh          # from the repo root; ruff + mypy + all tests, GUI in Qt offscreen; in parallel: JOBS window tests / lint / types (default the CPU count), next to 3 x JOBS other tests, which mostly wait; JOBS=1 = one by one
COVERAGE=1 ./tests/run_tests.sh   # the same under coverage.py (pip install coverage): combined report, coverage.xml, htmlcov/, fail_under in pyproject.toml
python3 tests/test_x.py receiver|sender                          # one test (e2e / bt take both: ... receiver sender)
ruff check receiver sender tests                                 # lint only
(cd receiver && python3 -m mypy --config-file ../pyproject.toml --platform win32 .)   # types; sender: same without --platform
```
- Tests are plain scripts, no pytest. `run_tests.sh` finds them by name: `test_*_tx.py` = sender, `test_*_gui.py` = window,
  the rest = receiver; a test that needs both sides goes into `BOTH` in `run_tests.sh` (`test_e2e*`, `test_bt`).
- Shared helpers: `chk.py` (check / raises / wait_for / qwait_for), `fakenet.py` (PacketSock: queued datagrams in, sends recorded), `rxenv.py`,
  `fakeclock.py` (FakeClock: install it into `rx_timers` and the modules' `time`, then `advance()` fires the hold / pulse timers - no sleeps).
- Regressions from bug reviews go into topic-named tests (e.g. `test_atomic_writes.py`, `test_bt_scan_lifecycle_tx.py`), not numbered ones.
- Manual only (can't be done in CI): a real pad, HIDMaestro (pads, driver), DisplaySwitch, pycaw, notifications.
- `test_hm_il.py` checks the IL helpers on a real CoreCLR (pythonnet + .NET 10, apt on Linux); with `HM_DLL=.../HIDMaestro.Core.dll`
  also the pinned DLL's profiles and delegates. Without pythonnet / .NET it skips itself. Tests fake HIDMaestro with `rxenv.fake_hm`.
- A test fails on an exit code, a `FAIL` line, or an exception that escaped a thread / asyncio task (`run_tests.sh` greps for it).
  Timing checks measure loop pauses or lateness against a deadline, never iteration counts; check new ones with `JOBS=6`.

## Running
- Receiver: `cd receiver && pip install -r requirements.txt && python receiver_controller.py` (elevates itself to admin; `--no-elevate`).
- Sender: `cd sender && cp sender.example.toml sender.toml` (set `host`), `sudo ./install-service.sh`;
  log: `journalctl -u dualsense-sender -f`.
- After UI changes: run `python3 tools/screenshots.py` and commit the PNGs in `docs/img`.

## Git
- Branches: `fix/…`, `feat/…`, `docs/…`, `security/…`; changes go through a PR merged with a merge commit into `main`.
- Commits and PR descriptions are in English: a short summary with an area prefix (`Receiver: …`, `Sender BT: …`, `docs: …`).
- Documentation: a change in EN (`docs/*.md`) needs a matching change in PL (`docs/*.pl.md`) and vice versa.

## Agent Instructions

You are a senior Python software engineer specializing in low-latency systems, network protocols, real-time audio, and input device driver integrations.

### Core Competencies
1. **Modern Python (3.11+):** Idiomatic, clean code using typing, `dataclasses`, context managers, generators, `pathlib`, and `itertools`. Follow PEP 8, modern `asyncio` patterns, and the Python standard library documentation (`https://docs.python.org/`). Avoid anti-patterns and blocking calls inside `asyncio` loops.
2. **Networking & Audio:** TCP/UDP, WebSockets, gRPC, HTTP/3 (via appropriate third-party libraries when needed), low-latency audio streaming/codecs, non-blocking I/O, connection pooling, and resilient timeout/reconnect/error handling.
3. **Performance & Real-Time Constraints:** Low latency, predictable memory usage (avoiding per-frame/per-packet allocations in hot paths), algorithmic efficiency, profiling, and concurrency isolation between time-critical and I/O/logging tasks.
4. **Input Device Emulation & Drivers:** Virtual gamepad integrations, specifically HIDMaestro — native DualSense virtualization (`https://github.com/hifihedgehog/HIDMaestro`).

### Output & Workflow Rules
- **Code Quality:** Write clear, maintainable code with complete type annotations and explicit error handling. Include tests for non-trivial logic and edge cases, as plain scripts in `tests/` run by `run_tests.sh` (see Tests above; no pytest). Add docstrings only when behavior, invariants, or constraints are non-obvious.
- **Driver & System Safety:** Respect HIDMaestro APIs, privilege boundaries, and architectural patterns when designing wrappers or input mappings. Never alter system driver states, permissions, or OS configurations automatically.
- **Git (strict):** Never create branches, stage, or commit automatically. Leave all Git operations to the user.
- **PRs & Changelogs (strict):**
  - Write in English only.
  - Include only high-level, essential information: what changed at the feature/architecture level and why.
  - Omit granular details, line-by-line edits, symbol renames, or file-by-file breakdowns.
  - Keep it brief, natural, and human-like — like a senior engineer's concise PR summary. No templates, no fluff, no links to `claude.ai`.

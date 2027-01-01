# Features

**English** | [Polski](FUNKCJE.pl.md)

- **Virtual pads through HIDMaestro** - a DualSense, a DualShock 4 or an Xbox 360 pad, with buttons, sticks, triggers,
  touchpad, gyro, game rumble and the lightbar colour, plus everything the DualSense adds: adaptive trigger effects,
  player LEDs and the mute LED set by the game, the mute button as a button, game HD haptics and the pad's speaker
  (opt-in, the composite pad). HIDMaestro is the only backend: it needs administrator rights and .NET 10 (Settings → Pads and players
  copies the install command). It downloads itself from GitHub - the version pinned in `receiver/hm_pin.json` (a fixed link, the
  SHA-256 of every file checked), so a release the author publishes later is never installed on its own; the pin moves with
  a receiver update (only the DLL and its dependencies from the release zip, via HTTP Range), and the receiver starts as
  administrator (UAC; autostart task with highest privileges). An own `HIDMaestro.Core.dll` (Settings → Pads and players) is used
  at once when no HIDMaestro is loaded yet, otherwise after a receiver restart (the Pads and players page has a button for it); keep it in a folder only administrators can change (the receiver folder), otherwise
  Settings → Network and security warns: the DLL is loaded as administrator and has no pinned hash. The pad card (touchpad icon) shows what kind of pad the slot is.

  When HIDMaestro cannot work (still downloading, no .NET 10, no administrator rights, a driver error) or refuses to create a
  pad, there is no virtual pad and no fallback: the pad card shows "No virtual pad" with the reason, Settings → Pads and players names it,
  and the event log gets an error. The pad tries again on its next connection, or at once after HIDMaestro finishes
  downloading or .NET 10 is installed. Meanwhile the settings window greys out what needs HIDMaestro - game haptics and the
  speaker (their test buttons keep working) and the driver's touchpad - and says why.
- **DualShock 4, Xbox and other pads** next to the DualSense (sender v18+). The sender recognises the pad by its USB id (DualSense, DualShock 4,
  Xbox 360 / One / Series, Switch Pro; an unknown pad that calls itself an "Xbox" pad counts as Xbox) and translates it into the one layout
  the rest of the bridge speaks, so the remap, profiles, shortcuts and the window work for every pad. The right stick and the triggers are
  found from what the kernel driver reports (xpad, xpadneo, hid-microsoft, hid-sony, hid-playstation and hid-nintendo disagree on where they
  live); the Xbox X / Y buttons land on square / triangle by position; a D-pad or triggers that are buttons (Switch Pro) become a hat and
  full triggers. The sender tells the receiver what the pad is (the `padkind` packet), and the virtual pad follows it - **DualSense → DualSense**,
  **DualShock 4 → DS4**, **Xbox / other → Xbox 360** (all three through HIDMaestro), so a game shows the right button icons. The Xbox 360 pad
  reaches XInput through HIDMaestro's XUSB companion, and XInput rumble comes back from it. Settings → Pads and players → "Kind of pad in a game" turns it
  off (always a DualSense). A game that reads only XInput pads (e.g. A Way Out) does not see a virtual DualSense on its own; the
  **Rumble** tab of its game profile → "The game sees the pad as: Xbox 360" makes the virtual pad an Xbox 360 pad while that game
  is in front (kept over alt-tab, given back when the game exits), so the game reads the pad - remap included - without Steam Input.
  The same option can also fix a DualSense or a DualShock 4 whatever pad is held, and it works in a pad profile too (then it is the
  pad's own kind in every program). It is also a **quick switch** that needs no digging: a **Same as pad / PS / Xbox**
  switch in the profile bar of the window, a "The game sees the pad as" row on the pad's page in the Console layout
  (R1 on the remap screen cycles it), and **PS + D-pad up** (Xbox 360) / **down** (like the pad) on the pad itself while the
  touchpad is not the mouse (with the mouse on, those two stay the mouse sensitivity). It changes the profile in use and saves
  it at once; the master can reserve it ("Virtual pad kind").
  What a pad does not have simply does not exist: Xbox and other pads have no gyro, touchpad, lightbar, adaptive triggers, haptics or speaker;
  a DualShock 4 has gyro, touchpad and rumble (its lightbar keeps the driver's colour: the kernel exposes it as separate red / green / blue LEDs, not as the one RGB LED the sender sets). Rumble of these pads goes through the kernel driver (evdev),
  never through the DualSense HID report.
- **DSU server (Cemuhook)** with motion and touch for emulators (Cemu, Yuzu/Ryujinx, Dolphin) on this PC; an emulator
  on another device needs `dsu_bind = "0.0.0.0"`.
- **Who handles the touchpad** (Settings → Touchpad and mouse): the receiver (default, described below) or the **HIDMaestro driver**,
  which creates a Windows precision touchpad - cursor speed, taps, scrolling and gestures then come from
  Windows Settings → Touchpad, and the sliders of that page do not apply. If the driver touchpad
  cannot be created, the receiver handles it and the page says why. A newer HIDMaestro on GitHub is announced under the header; it
  is installed only once the project's pin moves.
- **Touchpad as mouse:** cursor, tap = left button, two-finger scrolling, two-finger tap = right button.
  Toggle: PS + touchpad click. A physical click doesn't move the cursor: movement from the last ~80 ms before the
  click is undone, the cursor stays still for ~150 ms after pressing and releasing, and dragging with the click held
  starts only after a clear finger movement. Sensitivity and these timings: Settings → Touchpad and mouse (takes effect immediately).
  The cursor (touchpad and gyro) goes through a virtual HID mouse from HIDMaestro, so it also works on the UAC prompt and
  in windows that ignore simulated input (e.g. the EA app); while HIDMaestro does not work the pad does not move the cursor.
- **One window for everything** (PySide6, tray icon):
  - on top, a strip with one tile per pad: its picture, battery and pad → game latency; up to four pads get full tiles,
    more get compact ones (and the strip scrolls when they do not fit). Which tiles show is a setting (Settings →
    Pads and players): **dynamic** - the connected pads and, dimmed, the known ones that are not connected, or **fixed** - the first N slots always (a connected pad beyond them shows
    too). Every tile has a line with the profile in use and how it was chosen (**auto** = the foreground game's profile, **manual** = chosen by
    hand until the window changes) and a status dot: green = it works on the pad, amber (pulsing) = the sender has not answered yet, so the
    remap works but trigger and lightbar effects wait, grey = the pad is not connected; the tooltip explains the choice (foreground window,
    rule, what happens in another window). A click picks the pad, a second click on the chosen one opens its **details** in the
    Diagnostics tab (a click on another tile there switches the pad, a click on the shown one closes it): the pad card with
    **real pad → game latency** (average, "usually ≤" = 95 out of 100 samples, and max over 5 s, with a segment bar:
    Bluetooth / sender / network / PC), **button → game** (the same for presses only - last 100, with reset), active
    profile, rumble test, pad power-off, master crown; ping, packet loss and Hz in the tooltip;
  - above the big pad: a line saying which game runs and which profile the pad uses for it (with a button that creates one for a
    game without it), then the profile being edited (whether it is in force now), what pad the game sees and the edit / new game profile icons; under it the remaps as colour chips (each has the colour of its
    arrow) and the Remapped / Input / Test / Details switch (**Details** = everything known about the pad on one page: address, firmware, battery, virtual pad, link and latency). **Edit**, a click on a part of the pad (or a chip) opens the profile editor in
    a panel on the right (creating a game profile opens it there at once); Test opens its panel there too. A notice floats over the
    window when a pad switches to a game profile by itself (**Undo**: this game's profile no longer switches on by itself on that pad,
    until the receiver restarts or you pick the profile in the window) and when a game comes to the front that has no profile
    on a connected pad (**Create profile** makes it and opens the editor; offered once per game and run; never for Windows' own programs and popular ones such as ShareX, browsers, Office or Discord - add others with `game_ignore` in `receiver.toml`). Notices show one at a
    time, only in the PC layout with the window in front: an offer waits for that, a notice about a switch is dropped after 20 s;
  - **event log** at the bottom of the window (list icon in the side menu): pad connections and disconnections, sender
    online / offline, master change, console mode, errors, updates, low battery; level filter (everything / warnings
    and errors / errors only), line limit, copy, clear (two clicks). The sender icon turns on **sender events**
    (off by default): pad connecting to the sender, Wake-on-LAN sent, lost contact with the receiver, errors - the
    sender keeps them while the receiver doesn't answer, so e.g. Wake-on-LAN appears after the PC starts with the real
    time. The log is in memory only (a restart clears it); the panel height can be dragged;
  - the **sender pill** in the corner of the pad stage ("● Sender online"): when the sender device has a battery (a phone, a laptop), the
    pill has a battery symbol filled to the charge level (green, amber up to 30 %, red when low) with the percentage;
    a light runs through the symbol while the device charges. A Raspberry Pi or another device without a battery shows
    no percentage;
  - in the middle, a live drawing of the connected pad (DualSense, DualShock 4, Xbox or Switch Pro) with remaps shown as arrows: click a button, trigger or stick to remap or tune it;
  - on the right, the profile (default / per game), the **Buttons**, **Rumble**, **Gyro**, **Accessibility**, **Changes**
    sections (a vertical list on the left edge, each with the number of changes made in it; the name of the edited profile and when it is used on top) and the **Save** button (Ctrl+S);
  - remapping buttons and sticks, gyro aiming (right stick / mouse); deadzones, curves and anti-deadzone in the
    "Advanced" section (every section is expanded by default and the panel scrolls; a header folds it). While the
    **Gyro aiming** section is expanded and the gyro is on, a live preview floats over the top-right corner of the pad drawing (like the tilt one; with
    both open they sit one under the other): the rotation of the pad, the anti-deadzone ring and - in the stick mode -
    the right stick the game gets, in the mouse mode the cursor speed;
  - **Pad tilt as a stick** (the **Gyro** tab: categories - basics, range and filter, automation, feedback - all expanded; while the tilt is on, a live preview floats over the top-right corner of the pad drawing, and the stick in the drawing moves with the tilt): tilting the pad drives an analog stick (or the d-pad), per pad (saved by MAC in `gyrostick.json` next
    to `remap.json`, applied immediately - not part of the profile). Front down = stick up, left / right = stick left /
    right, full 360° range. Settings: deadzone, max outer zone, smoothing (EMA), vertical / horizontal ratio, response
    curve (linear / cubic / aggressive), invert pitch / roll, clutch button (tilt works only while it is held), auto-sleep
    after the pad lies still, a button pressed at full tilt (e.g. L3 to sprint), center calibration and a live 2D
    preview with raw and filtered values. Returning to the deadzone zeroes the stick at once (no filter lag), small
    changes are not sent, and the stick is released when the foreground window changes, the pad drops out
    or the feature is switched off. Optionally the pad signals reaching full tilt (firm rumble tick /
    orange flash) and coming back to the deadzone (light tick / cyan flash) - rumble, lightbar colour or both;
  - **trigger effects** (adaptive triggers) L2 / R2 in the profile: **resistance** (strength 1-8, from which point of
    travel), a **click** like a gun trigger (point at 20-70 % of travel and strength) or **vibration** (from which
    point, strength, frequency). A game going through a virtual DS4 can't send this, so the sender sets it with a HID
    report. A game profile can override them or leave them "As in the pad profile"; in Settings → Master and shortcuts they can be
    reserved for the master only;
  - **trigger effects from games**: a game with DualSense support sets them on the virtual DualSense (HIDMaestro), and
    the receiver passes them to the pad unchanged (every mode the game sends). On a trigger with an effect in the
    profile the profile wins. They work
    in every program (Steam too), stay through alt-tab and disappear when the program that set them closes or the pad
    disconnects. The master feature "Trigger effects" covers them too. They require sender v11; the first effect from
    a game goes to the event log;
  - per-game profiles (`game.exe`) that switch on by themselves when the game is the active window and stay on while the
    receiver's window or the Xbox Game Bar covers a game that still runs, so you can look and tune without leaving the profile;
  - changes apply to the pad immediately, saving to `remap.json` is separate;
  - **profiles can be edited without the pad:** every pad the receiver has seen (and every pad that has a profile) stays in
    the pad strip as a dimmed "not connected" tile, so its profiles can be viewed, edited, created and switched at any
    time; in the Console layout a connected pad (or the mouse) does the navigating. A pad that connects later gets the
    profile edited for it, and the profile chosen by hand for it (until the active window changes). Only what needs the
    physical pad (press-to-assign, the Test view, calibrations) waits for it;
  - irreversible actions (pad power-off, profile deletion, reset, receiver restart) require a second click;
  - an **icon rail** on the left with a short caption under each icon, grouped by purpose: Diagnostics, Bluetooth, pad
    shortcuts, event log | full screen, settings | (at the bottom) update, restart, quit - description in the tooltip.
    Update, restart and quit still need a second click (the red button; the question is in the tooltip). The sender
    pill sits in the corner of the pad stage;
  - **Settings** (the gear icon, a second click goes back) open as a page of the main window - the icon rail and the pad strip
    stay - with the sections in one or two columns by width and switches instead of check boxes; Save / Cancel as before.
    The option descriptions are tooltips (hover a row; the line at the bottom says so), lists show their value on the right.
    In full screen (TV mode) they stay a window of their own, driven by the pad, with the descriptions as lines under the options;
  - the **editor** rows are compact: a switch or a slider and its value in one row, long explanations in tooltips, the Gyro
    tab and the Test view use two columns, the motion charts of the Test view sit under the pad;
  - **Diagnostics** (first icon of the side menu): live link monitoring in a separate tab. The top card is the
    network link to the sender: round trip, jitter (RFC 3550, from the sender's pings, no common clock needed), packet
    loss (gaps in the sequence numbers) with lost / late / duplicated totals, state packets per second. Below, a card
    per connected pad: report rate over Bluetooth, signal (RSSI) and link quality read by the sender's Bluetooth
    controller, how long the pad has been connected and how many times it reconnected. Each value has a one-minute
    chart (with a dashed average and a time axis) and min / avg / p95 / max (the Console layout lists the same numbers and charts as rows of its Diagnostics tab); green / amber / red marks the value. The same connection time is shown in small text on
    the pad card. The RSSI and link quality come from a new `btlink` packet (the sender asks the controller with HCI Read
    RSSI / Read Link Quality, needs root); an older sender or a controller that does not support the commands shows a
    dash. The RSSI is shown in dBm as the controller reports it (above -65 is green, below -80 red); many controllers do
    not compute the link quality (they answer 0) and then a dash is shown instead of 0 %;
    **Restart** is also in the tray menu;
  - **full screen = TV mode:** a larger interface (readable from the couch) and controlling the window with the pad
    while the window is active: D-pad - navigation, ✕ - select, ○ - back / leave full screen, L1 / R1 - previous / next
    pad, PS held - regular shortcuts;
  - **Console layout** (the PC / Console badge in the side menu, **Settings → Console mode → Layout of this window**, or
    **PS + Options held 1.5 s** to go back; System → "Turn off console mode (TV)" ends the TV mode): big elements for the couch, made for the pad (the mouse and the keyboard work too). Home = the pad almost
    full screen. A remap takes two steps: the D-pad or the left stick walks the pad's buttons and ✕ picks one, then the same walk points at
    what it should act as, with a preview on the pad: ✕ confirms, ○ cancels, □ = no change, △ = disabled, L1 = press the button that
    should replace it (Options held 1.2 s, Esc or 5 s of silence cancels). In the first step □ takes a remap back, △ all of them, Options saves and ○ opens the tabs (Pad = back to this screen, Pads, Settings, Diagnostics, Bluetooth, Shortcuts, Log, System: **L1 / R1**; the sender's state sits in the footer),
    **L2 / R2** switch the pad. Every option of the settings window is a big row on the Settings tab (‹ value › with the
    D-pad, the explanation under the list; ✕ on a text box opens the on-screen keyboard, a physical one types too); **Options** saves. Long
    pages show the path (category › section, row n / N) and a scroll bar; the footer lists only the buttons the selected row answers
    to, and while a change is unsaved it says so and asks to repeat the tab key before dropping it.
    Pairing with the sender (Settings → Network and security → Pair) and the calibrations on a pad's rows (Pads tab: measure stick drift,
    calibrate the gyroscope; the dead zones are applied at once) take the whole screen as a card with the instruction, the
    sequence to press or a progress bar; ○ (or Esc / a click) cancels a calibration (the sender may still finish and store a gyro calibration it has begun), a pairing is cancelled with the mouse or
    Esc because the pad's buttons are its answer.
    "Back to PC mode" is the first row of System. In the Test view hold **L1 + R1 for
    1.5 s** to leave (or press Esc / click the bar under the pad). The layout follows the console mode (TV) by default; `console_view` chooses what the window does
    when it turns on: `console`, `pc` or `keep`. The mouse and the pad never fight: the focus ring appears only after a
    pad press;
  - pad buttons shown as icons (with the full name in the tooltip);
  - **Pad shortcuts** (pad icon in the side menu): a panel sliding out from the side menu with all pad shortcuts, built from
    the current settings (console mode button, master actions, long PS); crown = master pad only. In TV mode:
    D-pad to the icon, ✕ opens, D-pad scrolls, ○ closes;
  - **sender Bluetooth from the window** (a sender behind the TV doesn't need a screen): the Bluetooth icon in the
    side menu with a status dot (green - working, blue - scanning, yellow - off, red - error, grey - no data) opens a
    panel sliding out from the side menu: **scanning** (with a countdown, stops by itself after 30 s - scanning takes radio
    time from connected pads), a device list (pads on top, signal strength during the scan, state) and the buttons
    **Pair** (pairing, trust and connection), **Connect**, **Disconnect**, **Forget**, and with the adapter off
    **Turn Bluetooth on**. In TV mode: D-pad to the icon, ✕ opens, D-pad moves only within the panel, ✕ clicks,
    ○ closes. DualSense pairing mode: Create + PS until the lightbar blinks fast. Requires sender v10 (systemd:
    `busctl`, BlueZ: `bluetoothctl`);
    **Bluetooth controller**: a list of all of the sender's Bluetooth modules with the device name (e.g.
    "Qualcomm WCN3990", "Realtek TP-Link UB5A Adapter"), type (built-in / USB dongle), hciN number and state; **Use**
    picks a module permanently (remembered by device, not by number). **Auto** - USB dongle before built-in;
    **Manual** - the sender changes nothing. Unselected ones are turned off (rfkill), the selected one runs without
    SNIFF mode (the pad doesn't put the link to sleep); plugging in / removing a dongle without a restart. Default
    mode: `bt_adapter` in `sender.toml`;
  - **accessibility mode** (the **Accessibility** tab, per pad, for a player who cannot push a stick all
    the way, e.g. with a hardware overlay): a switch plus sliders for a chosen stick - **range** (the game gets full deflection at e.g. 70 % of the travel,
    scaled radially), inner deadzone, response curve and **tremor damping** (a movement below the threshold is
    ignored; a threshold rather than a filter, so no added latency). It works on the physical stick before the
    profile, so it follows the stick through swaps and applies in every profile, game profiles too; the values stay
    saved when the switch is off (`receiver/padcal.json`). "Adjust to the hand" is a wizard: drift at rest, then the
    player circles the stick as far as is comfortable (6 s) - the range is the weakest direction, so every direction
    can reach 100 %. The result goes into the sliders (still editable, "Restore recommended"); all controls can be
    driven from another pad through TV mode. The green ring in the Test view's stick scope shows the range. While the
    wizard runs, the game gets a neutral pad;
  - **Test view** (the third switch under the pad) for the selected pad:
    - on the drawing, live buttons, trigger travel in % (raw 0-255 in the tooltip), sticks, fingers and the touchpad click (also in mouse mode);
    - under the drawing, gyro [°/s] and accelerometer [g] charts (3 axes, last 5 s, auto-scaling); on the right, the position of both
      sticks on a square-root scale (drift around 1-2 % is clearly visible);
    - **stick drift:** "Measure Drift" - sticks released for 3 s (the sender disables its deadzone for that time,
      otherwise it would clip deviations to ~2 %), result: the largest deflection at rest and a suggested deadzone
      (×1.25, rounded up to 1 %, min. 3 %); "Apply" saves it immediately as the **pad drift correction**
      (`receiver/padcal.json`, per MAC). It works in all profiles of this pad, game profiles too, as the minimum
      deadzone (a larger one from the profile stays) and follows the physical stick when sticks are swapped;
    - **gyro calibration:** the pad lies still for 3 s, the sender computes the offset and saves it on the sender per
      pad (`sender/gyro_cal.json`); a calibrated pad no longer calibrates when the sender starts (no need to put it
      down then), autobias still fine-tunes the offset in memory. Requires sender v9;
    - during the test the game gets a neutral state of the tested pad (the "Block output to games" switch, on by
      default): buttons, sticks, motion and touch don't reach the game, gyro mouse, PS shortcuts and
      console mode don't react. The block works only while the receiver window is active: it goes away when you
      switch to the game (another window in the foreground), leave the Test view, minimise / hide the window or close
      the receiver;
    - **touchpad as a mouse (the master pad):** it keeps moving the cursor in the Test view, so the window can be
      operated with it. The "Test touchpad" button captures it: the cursor stands, taps and clicks are not executed,
      and the fingers and the click show on the pad drawing. The capture ends with the PS button on the pad, after 8 s
      without a touch, with the same button (mouse), on leaving the Test view, or when the window loses focus;
    - **pad self-test:** one button runs a measuring scenario on the selected pad and leaves a **report** (text: Markdown
      tables plus one JSON block) that you copy ("Copy report") and paste into a chat - it is made for Claude, so a
      problem with vibration, latency or audio can be diagnosed from numbers. The output to the game stays blocked for the
      whole run (even with the lock switch off); leaving the Test view, another pad or the button stop it, and what was
      measured so far still goes to the report. The report is also saved to `receiver/reports/selftest-YYYY-MM-DD-HHMMSS.md`.
      Steps (each with a time limit): metadata (versions, pad, virtual pad kind, rumble ways, pad firmware, Bluetooth
      adapter); ~10 s of network and Bluetooth at rest (round trip, jitter, loss, RSSI, link quality, report rate);
      **latency** over a window you pick (5 / 15 / 30 / 60 s - press buttons and move the sticks): p50 / p95 / p99 / max of
      the total and of the segments Bluetooth / phone / network / PC, with the sample count; **vibration** - pulses on the
      small and the large motor at a few levels, from the PC's send to the end of the write to the pad on the sender
      (clock offset from the `pong2` packets), then the stop after the last command (the sender's 1.5 s watchdog) and the
      case "the game stopped sending" (motors off after about 1 s without rumble reports, or 0.25 s of reports without
      motors); **haptics and speaker** - a test stream (tone, silence, sweep) with the counters of both ends: frames sent
      and received, underruns, overruns, drops, buffer depth, time of a write; the **sender's processor** (governor, clocks,
      load, real-time mode) and the hidraw write numbers. The microphone is not supported and only flagged. The report
      states its own limits: vibration is measured to the end of the write, not to the motor; the sender's times carry up
      to half the round trip of clock error; the audio step measures the path, not the sound. Needs sender v19: with an
      older one the steps that need it are skipped, nothing of the test is sent to it;
    - in TV mode the tested pad doesn't control the window; holding ○ for 1 s leaves the test;
    - with the Test view open **no pad triggers shortcuts** (PS + button, master actions and takeover, console mode,
      PS + touchpad click) - testing buttons won't toggle anything;
    - **emergency exit from the pad: Options + Create** (pressed together) on the master pad (without a master in
      the settings - on any pad) ends the test without a mouse, also with the window hidden and when the master itself
      is being tested: the block goes away immediately, and buttons held at that moment are sent to the game as
      released until you let go of them. Without PS, so a long PS + △ (which turns the pad off) cannot trigger it.
- **PS shortcuts:**

  | Shortcut | Action |
  |---|---|
  | PS + Share | screenshot |
  | PS + d-pad up / down | mouse sensitivity |
  | PS + d-pad left / right | profile change |
  | long PS | Xbox Game Bar or Steam Big Picture |

  PS already held when the pad connects (turning the pad on by holding PS) doesn't open Game Bar and doesn't go to the
  game. The receiver disables opening Game Bar with the pad button (Windows treated PS as the Xbox button), and when
  Game Bar isn't installed, `ms-gamebar` links get a silent handler - no "Select an app" dialog pops up.

- **Console mode:** double-clicking the chosen pad button (**R2** by default) switches picture and sound between the
  monitor and the TV. R2 counts only when pressed deep (with hysteresis - a trembling trigger doesn't produce a double
  click) and only on its own: R2 together with another button (typical in a game) doesn't switch. **When the master
  pad connects, the mode turns on by itself** (`auto_on_master`); a double R2 turns it off and it stays off until the
  master connects again. Restarting the receiver from the window keeps the mode state. An old `console.json` with
  PS / mute changes to R2 by itself.
  **The mode doesn't switch in a game:** double R2 works only when a program from the `allowed_apps` list is in the
  foreground (desktop, Steam / Big Picture, launchers - the list is editable in Settings); in a game double R2 is
  simply ignored (no flash - it's normal gameplay), and turning it on when the master connects waits until the game
  leaves the foreground. Windows' own processes (e.g. `dwm.exe` right after start-up) do not hold it back, unless a game runs behind them.

  | | Display (`SetDisplayConfig`, fallback `DisplaySwitch.exe`) | Sound | Notification |
  |---|---|---|---|
  | ON | only the screen picked in Settings (`tv_screen`; nothing picked = `/external`), on the TV 2560×1440 and 200 % scaling (`tv_width`, `tv_height`, `tv_scale`) | `on_sound` | "Console mode on" |
  | OFF (double R2, the tray icon, the System tab) | `off_picture` (the layout from before the mode by default) | `off_sound` (the output from before by default) | "Console mode off" |
  | the pad disconnects, also by itself when idle (`pad_lost` = `stay`, default) | unchanged | unchanged | none |
  | no packets from the pad for `timeout_s` with `pad_lost` = `off` | as OFF | as OFF | as OFF |
  | the same with `pad_lost` = `own` | `lost_picture` | `lost_sound` | as OFF |
  | PC shutdown / sleep (master action, Start, Big Picture) | as at receiver start, before shutting down | as at receiver start | none |
  | receiver start (autostart at logon) | `startup_mode` (unchanged by default) | `startup_sound` | none |

  Any number of screens and sound outputs works: Settings → Console mode numbers the connected ones (a button shows the numbers on
  the screens themselves), and for each situation you pick which screens show the picture and where the sound plays. A small map
  beside each situation shows the result.
  Closing the receiver normally with console mode on works like OFF. Shutting down Windows sets the picture as at start (Windows remembers the screen layout - without
  this, after a start the picture, including the login screen, would be on the TV only). A display, sound or
  notification command error goes to the log and doesn't stop anything.
- **Minimise the game from the pad** (console mode only): a double touchpad click (pads without a touchpad - Xbox and
  others: a double Share / View) minimises the game in the foreground and shows the chosen screen instead
  (`minimize_target`: the receiver window by default, the desktop or Steam Big Picture); the same double click again
  brings the game back. It works like Alt+Tab, but to a known window: the target takes the foreground, a game in
  exclusive fullscreen minimises itself on losing focus, any other one is minimised explicitly. In the touchpad mouse
  mode it minimises only while a game is in the foreground (the second click is swallowed); on the desktop a double
  click stays a mouse double click, so returning to the game there is up to the taskbar / Alt+Tab. Master only by default (Settings → Master and shortcuts → "Hiding the game");
  if Steam Big Picture takes the foreground back after the minimise (a game started from it), the target is shown
  again; if a game crashes when it loses focus, run it borderless.
- **On-screen keyboard** (console mode only; desktop and browser): when the keyboard focus lands in a text field
  (detected through Windows UI Automation: search boxes, the address bar, web forms; not terminals, games, UAC or the
  login screen) a keyboard appears under the field (above it when there is no room) and disappears ~0.25 s after the
  focus leaves. While it is shown it takes the pad (the game gets a neutral pad, shortcuts stop, the touchpad still
  moves the cursor and can click the keys); closing
  it hands the pad back once its buttons are up. Controls, all at once:
  - **D-pad + Cross**: a cursor over the whole keyboard, Cross types its key;
  - **two sticks**: each moves its own cursor over its half of the letters, one key per push (held: repeats);
    **L2 / R2** type the key under it;
  - **□** backspace, **△** space, **Options** Enter, **○** close (until the field is clicked or another one is focused), **PS** close,
    **L1** shift (tap: the next letter; hold: while held), **R1** digits and symbols (with shift: a second page);
  - **holding** Cross / L2 / R2 on a, c, e, l, n, o, s, z, x types ą, ć, ę, ł, ń, ó, ś, ż, ź.

  **It does not work in the Start menu:** the menu is drawn over the keyboard.

  **In the receiver window** (PC and Console layout, console mode on) it works for every text box, number fields
  included. Like on a console it opens only on purpose: a click into the box (the touchpad too) opens it at once; a box
  reached with the D-pad only after **Cross** on it, so walking the settings with the D-pad never stops on a keyboard
  (on a number field ← / → still change the value). In the Console layout a text row opens an editor over itself; the
  text goes into the setting on Enter (**Options**) or when the keyboard is closed with **○**, Options on the row list
  saves as usual. The receiver's own fields are taken from Qt, not UI Automation, which used to hang the desktop there.

  Characters are sent as Unicode (Polish letters without changing the keyboard layout); nothing is sent when the focus
  moved to another field or window in the meantime. Typed text is never logged or shown (password fields included).
  Master only by default (Settings → Master and shortcuts → "On-screen keyboard"), never without pairing; off in Settings → Console
  mode (`keyboard` in `console.json`). `osk_debug = true` in `receiver.toml` logs the verdict for every focused control.
- **Master pad** (e.g. when kids are playing): selected features work on one pad only - console mode, system
  actions, long PS, PS in a game / Steam, screenshot, profile change, mouse, sensitivity. Another pad gets a red
  lightbar flash. The master is assigned to the pad (MAC), not to the slot. Quick change: the crown on the pad card or
  **PS + R3 held for 3 s** on the pad while the master isn't connected (gold flash; can be turned off; with the master
  connected another pad gets a red flash, so kids can't take it over). **Touchpad as mouse follows the master:**
  the master's touchpad controls the cursor, the other pads have DS4 touch (each pad can still toggle with PS +
  touchpad click); when there is no master or it isn't connected - according to `mouse_pads`. Master system actions:

  | Default | Action |
  |---|---|
  | PS + Options | pause the game (Esc) |
  | PS + △ (hold ~1 s) | close the game (doesn't close the desktop or Steam) |
  | to be set | put the PC to sleep, shut down the PC (10 s for `shutdown /a`) |
  | PS + □ | swap players P1 ↔ P2 while exactly two pads are connected; press again to swap back |

  The button from the combo (and PS itself) doesn't reach the game. PS shortcut buttons (Share, D-pad) and R3 can't
  be used for actions. When the master isn't connected: anyone can (default) or nobody.
  The swap changes only which pad feeds which virtual pad - nothing is re-plugged, so the game keeps its player assignment.
  Rumble, lightbar and trigger effects follow the player. It ends by itself when a pad connects or leaves.
- **Settings** (tray icon → Settings, or the button in the window): categories in three groups at the left; every option has its
  description under its name, rarely used ones wait folded under "Advanced". The bar at the bottom counts the unsaved changes,
  **Undo changes** brings the saved values back. Almost everything works right after Save; only the language, ports and addresses, the
  start of the window and the number of pads need a restart (it is asked for by itself). The Console layout lists the same options as
  big rows, without the folded ones.
  - From the couch
    - **Console mode:** which screen you play on, four situations (you turn the mode on / off, the pad disconnects, the computer
      starts) with their picture, sound and a map of the result, the pad button, the programs in which switching is allowed, the
      on-screen keyboard. "Try" turns the mode on for 10 s with the values from the window;
    - **Waking the computer:** Wake-on-LAN from the pad: enable, the button paired with PS, hold time; folded: MAC and broadcast
      (empty = automatic);
  - Pads
    - **Pads and players:** how many pads can play (1-8, 4 by default, after a restart; `pads` in `receiver.toml` / `--pads`
      override it; DSU serves pads 1-4 and XInput games see at most 4 Xbox pads), the players' fixed places, profiles that follow the
      game, the kind of pad in a game, the pad strip of the window; folded: waiting times and HIDMaestro (download, own DLL,
      .NET 10, what works now and why not);
    - **Master and shortcuts:** the master pad, what only it is allowed, what PS and PS + buttons do;
    - **Touchpad and mouse:** who serves the touchpad, cursor and scrolling speed; folded: click stabilisation;
    - **Pad light** and **Vibration and pad sound:** for all pads or for one - the buttons at the top choose whose settings you edit;
      the first change of a pad gives it settings of its own, "Remove its own" drops them;
  - Program
    - **Window and start:** language: Polski / English, the screen the window appears on (always centred; when the screen is
      missing - on an available one), filling the screen, a chosen size or full screen (also F11 and the side menu button), what
      shows after the start. After switching screens (console mode, TV resolution / scaling) the window returns to the centre and
      fits the screen. A pad connecting brings the window to the front - but not during a game (the same program list as in
      Console mode);
    - **Updates and backups:** the update channel of the computer and of the sender; backups of the settings files (`settings.json`,
      `console.json`, `remap.json`, `padcal.json`, `gyrostick.json`, `pads.json`) made on update (last 5, in `receiver/backups/`) or
      manually. "Restore" (two clicks) first saves a backup of the current files - so it can be undone too - and then restarts the
      receiver;
    - **Network and security:** pairing with the sender, **Secure** for the program folder, and on top what to fix (no HMAC
      key, DSU reachable from the network, receiver or Python folder writable without administrator rights); folded: ports,
      addresses, **Copy a new key** ([SECURITY.md](SECURITY.md));
    - **Sender:** the sender's own settings (below).
- **Lightbar** (Settings → Pad light), separately for each pad (MAC) or as the default for all:
  - **the game has priority only in a game** - outside a game (desktop, Steam / Big Picture, launchers - the same
    program list as in Console mode) your own colour always shows, even when Steam sets its own; in a game the game's
    colour replaces yours. The **"The game may change the colour"** option off = always the colour from settings. The
    first colour from the PC goes to the event log;
  - **solid colour** mode (colour picker; empty = `idle_lightbar`) or **colour by battery** (red at the threshold →
    yellow → green from 80 %);
  - **red blinking on low battery** - also in a game (over the game's colour), not while charging; with a red base
    colour it blinks red / off;
  - shortcut confirmations (master's gold flash, profile, mouse) are always on top;
  - the **low battery threshold** is shared with the warning on the pad card and the notification (`low_batt` from
    toml is only the initial value).
- **Intensity** (Settings → Vibration and pad sound, per pad or as the default): at 100 % the pad gets what the game sends.
  **Vibration intensity** (rumble and game haptics) scales the signal on the PC, **trigger effect intensity** (profile and game
  effects) lowers the power in the pad itself; 100 % down to 12.5 % in 8 steps, or off. These and the haptics strength and the speaker volume are the main
  values: the **Rumble** tab of a pad or game profile can give any of them its own value ("own value"), which applies while
  that profile is in use (a game profile inherits from the pad profile first). Leaving the game restores the main values.
- **Game haptics (HD haptics)** (Settings → Vibration and pad sound), opt-in, separately for each pad (MAC) or as the default; needs
  a virtual DualSense and sender v13+:
  - a game that drives the DualSense voice coils renders the waveform as audio on channels 3-4 of a USB audio device. With
    this option the virtual pad is created from HIDMaestro's `dualsense-composite` profile (it has that device); the
    receiver filters the waveform to 3 kHz / 8-bit and sends it to the sender, which plays it on the Bluetooth pad.
    It takes each piece of sound as soon as Windows hands it over, about 20 ms before the end of its USB transfer.
    Chunks go out at the audio clock; in silence nothing is sent (the stream ends with an end mark after ~150 ms);
  - **Strength** 0-200 % (applies at once), **Test haptics** sends a short 160 Hz tone to the chosen pad;
  - the first use installs a kernel driver (usbip-win2, bundled with HIDMaestro, which also updates an older one) and Windows adds a "Wireless Controller"
    sound device. The default audio output is kept: if Windows switches to it, the previous one is restored (console
    mode never lists it). Turning it on or off applies when the pad reconnects; if the composite pad cannot be created
    the pad works as before and the event log says why (no new attempt for 10 minutes or until the setting changes);
  - the sender must announce haptics (v13+, update it from the window); "Haptics" is also a master-only feature.
- **Pad speaker** (Settings → Vibration and pad sound), opt-in, separately for each pad (MAC) or as the default; needs
  a virtual DualSense, sender v14+ and libopus on the sender (`libopus0` / `opus`):
  - the game's sound from the "Wireless Controller" output (channels 1-2) is mixed to mono and resampled 48 -> 45 kHz (the pad
    plays each frame over its 10.667 ms report period, so the sound keeps its pitch and tempo); the sender encodes it with Opus
    and plays it on the pad's speaker through Bluetooth, sharing the clock with haptics.
    In silence nothing is sent (the stream ends with an end mark after ~150 ms, then the pad's volume goes to 0);
  - **Volume** 0-200 % (applies at once), **Test speaker** plays a short jingle (a few notes, about 1.3 s) on the chosen pad and says why when it
    cannot (no pad connected, old sender, not the master pad);
  - **Equalizer** with five bands (100 Hz and 8 kHz shelves, 300 Hz, 1 kHz and 3 kHz peaks), -12 .. +12 dB each, and the presets Flat /
    Voice / Bass (moving a slider switches the list to Custom). It shapes the mono sound before the soft clip, applies at once and is
    saved in `settings.json` like the volume: one default for all pads, or an own setting per pad (MAC). Flat costs nothing; five active
    bands take a few percent of one PC core. **Test speaker** plays the jingle with the equalizer shown in the window;
  - it uses the same composite pad and audio device as haptics, so the notes above apply (driver, default output,
    applies on reconnect). Without libopus the sender does not announce the speaker and haptics work as before;
  - "Speaker" is a master-only feature. Headphone jack and microphone are not supported.
- **Mute button and LEDs** (no setting, always on; sender v15+):
  - the pad's **mute button** reaches the PC as the mute button of the virtual DualSense (a virtual DS4 or Xbox 360 pad has no
    such button). The kernel driver does not report that button as an input event, it only toggles its own "muted" state and shows
    it on the pad's LED (`*:micmute` in sysfs). The sender watches that LED and turns every change into a short press (about
    80 ms). It cannot be remapped and does not take part in shortcuts. Without the kernel LED (an older kernel) the sender logs
    "mute button not available" and nothing else changes;
  - the **mute LED** and the **player LEDs** (the five LEDs under the lightbar) follow what a game or program sets on the virtual
    DualSense (for example a voice chat that lights the mute LED), sent to the pad in the same HID report as the rumble and resent
    every 5 s. Until a program sets one of them the kernel driver keeps it: the mute LED still follows the pad's own toggle, the
    player LEDs show the driver's number. The kernel also toggles its own mute state on every press, so a program that wants the LED
    to show something else sets it after the press has arrived;
  - the pad's **microphone** is not supported (its audio is not sent to the PC).
- **Wake-on-LAN from the pad** (Settings → Waking the computer): when the PC doesn't respond (off / asleep), **PS + Options
  held ~1 s** (button and time configurable) - the sender sends a magic packet. With the PC running the same combo goes
  to the receiver as usual (e.g. master pause), so nothing collides; long PS alone isn't suitable (that's how the pad
  is turned on). The pad confirms with a white flash and rumble, an error (e.g. unknown MAC) - with a red one.
  - The PC's MAC: entered in the window or **automatic** - the sender reads it from its ARP table while the PC is
    running and remembers it; broadcast address: entered, or the network broadcast towards the PC + `255.255.255.255`;
    the packet also goes directly to the PC's IP. The window shows what the sender will use.
  - The settings are sent to the sender (every 5 s and on change) and saved on the sender in `sender/wol.json` - with
    the PC off there's nowhere else to get them from.
  - The PC must have Wake-on-LAN enabled in BIOS / UEFI and in the network card properties (Power Management:
    "Allow this device to wake the computer", "Only allow a magic packet to wake the computer"); preferably over a
    cable - over Wi-Fi it usually doesn't work.
- **Pad power-off** from the PC or automatically after inactivity (15 min by default).
- **Pad → game latency** (average, "usually ≤" = 95th percentile, max; bar = segment averages) measured for every
  change of the pad's state (button, stick, motion), from the moment the sender's kernel received the report from the
  pad until the report is handed to the virtual DS4. The sender knows the PC clock from ping replies (like NTP, the
  sample with the lowest RTT), so the network is measured one-way, not as half the ping. Segments: **Bluetooth** -
  radio latency above the best case over 2 s (pad timestamps; the constant part of ~1-2 ms can't be measured),
  **sender** - kernel → send, **network**, **PC** - receive → virtual pad. Until the sender's clock is synchronised
  the card shows ping only.
  **Button → game** is the same measurement only for button, D-pad and trigger changes (crossing the press
  threshold, no sticks or gyro): the last 100 presses / releases with no time limit (presses are rare - 5 s would give
  only a few samples), cleared when the pad in the slot changes or with the ↻ icon on the card.
- **Rumble:** simultaneously through the driver (evdev FF) and directly with a HID report via `/dev/hidrawN`
  (sender as root), with flags depending on the pad's firmware, the lightbar colour in the same report; the `rumble`
  setting in `sender.toml`. The pad card shows "rumble: driver + HID" or the reason it's missing (no permission /
  missing in kernel / pad not found / different sender version). The rumble button on the pad card checks whether rumble reaches
  the pad.
- **Fixed player order:** the sender remembers which pad (MAC) was in which slot (`slots.json`), and the receiver
  plugs in virtual pads in slot order. When pad 2 connects first, it waits for pad 1 (1 s by default, Settings → Pads and players): pads switched on together are
  created in order with no extra device, so Steam Input sees nothing unusual. Only if pad 1 is late, slot 1 gets a
  **placeholder pad** (a neutral virtual pad) that pad 1 takes over later without replugging; it goes away together with
  the last pad from a higher slot. The alternative "wait" mode (Settings → Pads and players → When player 2 turns on first) waits up to 6 s and never
  creates a placeholder, but pad 2 can then end up as player 1.
  Disabling: Settings → Pads and players → "Fixed player places". HIDMaestro also creates pads with a fixed slot identity (the same
  device paths after every plug-in).
- **Sender settings from the window:** Settings → Sender changes the settings of `sender.toml` (pad limit, deadzones,
  packet rate, touchpad, rumble, haptics and speaker buffers, Opus, latency tweaks) with a description of each one. The
  sender applies a change at once, without a restart, keeps it in `remote_cfg.json` (`sender.toml` is never written) and
  says whether it counts now, from the next sound stream or after the pad reconnects. The choice is also kept in the
  receiver's `settings.json` (`sender`) and pushed again when the sender comes online. Needs the HMAC key and protocol v3;
  host, port, key, file paths and the Bluetooth adapter are not changeable from here. "Back to the config file" drops a change.
- **Low latency:**
  - buttons sent immediately, with repeats in case a packet is lost,
  - sticks, motion and touch without delay up to 1000 Hz (faster bursts of reports are merged, the latest state
    always arrives),
  - on the PC the virtual pad report goes out immediately from the thread that received the packet (no hand-off to
    another thread),
  - thread and process priorities, 1 ms timer on Windows,
  - sender (as root): CPU without deep sleep (PM QoS), process on the fastest cores and with a real-time scheduler -
    waking the CPU from sleep (on phones with a Snapdragon 845 up to ~6.5 ms) doesn't delay the pad or the ping.

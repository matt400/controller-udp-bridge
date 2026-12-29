"""Receiver: foreground program.

Automatic choice of the remap profile (profile "<pad>@<game.exe>"; it stays while the receiver's own window or the Game Bar
covers a game that still runs - profile_program) and stopping game rumble when the program changes
(leaving the game / alt-tab - rx_feedback.stop_game_rumble). Trigger effects survive a program change; they are
released only when the program that set them closes (release_closed).
"""
from __future__ import annotations

import re
import time
from typing import Any, Final

import rx_autonote
import rx_feedback as F
import rx_state as S
import rx_winapi as W
from rx_config import C

# Windows' own processes: some hold the foreground for a moment (dwm.exe at start-up, consent.exe on the UAC prompt, sihost.exe),
# the rest are listed so that none of them is ever taken for a game. Names only: a rule on the Windows folder would also hide
# games run by a program from it (javaw.exe).
SYSTEM_EXES: Final = frozenset("""
dwm.exe csrss.exe wininit.exe winlogon.exe logonui.exe userinit.exe smss.exe services.exe lsass.exe lsaiso.exe svchost.exe
fontdrvhost.exe sihost.exe taskhostw.exe taskhost.exe ctfmon.exe dllhost.exe runtimebroker.exe backgroundtaskhost.exe
audiodg.exe spoolsv.exe wudfhost.exe wmiprvse.exe smartscreen.exe securityhealthsystray.exe securityhealthhost.exe
consent.exe credentialuibroker.exe useroobebroker.exe lockapp.exe lockapphost.exe
explorer.exe applicationframehost.exe shellhost.exe shellexperiencehost.exe startmenuexperiencehost.exe searchhost.exe
searchapp.exe searchui.exe searchindexer.exe textinputhost.exe systemsettings.exe systemsettingsbroker.exe
systemsettingsadminflows.exe widgets.exe widgetservice.exe widgetboard.exe crossdeviceresume.exe pickerhost.exe
openwith.exe rundll32.exe msiexec.exe werfault.exe wermgr.exe displayswitch.exe fodhelper.exe
osk.exe tabtip.exe magnify.exe narrator.exe utilman.exe atbroker.exe
taskmgr.exe control.exe mmc.exe regedit.exe msconfig.exe perfmon.exe resmon.exe
cmd.exe powershell.exe pwsh.exe windowsterminal.exe conhost.exe openconsole.exe wscript.exe cscript.exe
gamebar.exe gamebarftserver.exe gamebarpresencewriter.exe
""".split())
# programs that are not games - they never reach the "recent games" list in the editor and get no profile offer (the profile still
# switches to the default one when you move to them from a game). Only names that no game is known to use; the user adds more with
# game_ignore in receiver.toml. A profile made by hand for one of them still works.
NOT_GAMES: Final = SYSTEM_EXES | frozenset(re.findall(r"\S.*?\.(?:exe|bin)(?=\s|$)", """
python.exe pythonw.exe py.exe pyw.exe
msedge.exe msedgewebview2.exe chrome.exe firefox.exe opera.exe brave.exe vivaldi.exe chromium.exe librewolf.exe waterfox.exe
iexplore.exe
notepad.exe mspaint.exe calculatorapp.exe calc.exe snippingtool.exe screenclippinghost.exe screensketch.exe photos.exe
microsoft.photos.exe microsoft.media.player.exe wmplayer.exe wordpad.exe write.exe charmap.exe mstsc.exe winstore.app.exe
phoneexperiencehost.exe olk.exe hxoutlook.exe ms-teams.exe copilot.exe clipchamp.exe quickassist.exe cleanmgr.exe dfrgui.exe
msinfo32.exe dxdiag.exe optionalfeatures.exe xboxpcapp.exe xboxpcappft.exe
sharex.exe greenshot.exe lightshot.exe flameshot.exe picpick.exe snagit32.exe snagiteditor.exe screentogif.exe
obs64.exe obs32.exe streamlabs obs.exe streamlabs desktop.exe bandicam.exe bdcam.exe
discord.exe discordptb.exe discordcanary.exe slack.exe teams.exe telegram.exe whatsapp.exe whatsapp.root.exe zoom.exe
skype.exe messenger.exe teamspeak.exe ts3client_win64.exe thunderbird.exe
spotify.exe tidal.exe foobar2000.exe itunes.exe applemusic.exe vlc.exe mpc-hc64.exe mpc-hc.exe mpc-be64.exe mpv.exe potplayermini64.exe
winword.exe excel.exe powerpnt.exe outlook.exe onenote.exe msaccess.exe soffice.exe soffice.bin acrobat.exe acrord32.exe
foxitpdfreader.exe sumatrapdf.exe obsidian.exe notion.exe onedrive.exe dropbox.exe googledrivefs.exe
code.exe devenv.exe pycharm64.exe idea64.exe webstorm64.exe rider64.exe clion64.exe sublime_text.exe notepad++.exe cursor.exe claude.exe
chatgpt.exe git-bash.exe mintty.exe putty.exe winscp.exe filezilla.exe docker desktop.exe postman.exe
7zfm.exe 7zg.exe winrar.exe totalcmd.exe totalcmd64.exe doublecmd.exe everything.exe powertoys.exe powertoys.settings.exe
powertoys.powerlauncher.exe autohotkey.exe autohotkey64.exe autohotkeyu64.exe qbittorrent.exe utorrent.exe bitwarden.exe 1password.exe
keepass.exe keepassxc.exe anydesk.exe teamviewer.exe parsecd.exe photoshop.exe illustrator.exe gimp.exe paintdotnet.exe audacity.exe
steam.exe steamwebhelper.exe epicgameslauncher.exe galaxyclient.exe eadesktop.exe ealauncher.exe upc.exe ubisoftconnect.exe battle.net.exe
riotclientux.exe playnite.desktopapp.exe playnite.fullscreenapp.exe modorganizer.exe
nvidia app.exe nvidia overlay.exe nvidia share.exe nvcplui.exe radeonsoftware.exe msiafterburner.exe rtss.exe hwinfo64.exe hwmonitor.exe
cpuz.exe gpu-z.exe crystaldiskinfo64.exe wallpaper32.exe wallpaper64.exe lghub.exe razer synapse 3.exe icue.exe armourycrate.exe
steelseriesggclient.exe ds4windows.exe dsx.exe
"""))      # by the ending, not by spaces: some names contain them
# Windows that only cover a game: the receiver's own (it runs under Python) and the Xbox Game Bar. Looking at the receiver must not
# change what it shows, and a setting changed there has to be tried on the profile the game uses.
COVERS: Final = frozenset(("python.exe", "pythonw.exe", "gamebar.exe", "gamebarftserver.exe"))
RECENT_MAX: Final = 12
POLL_S: Final = 0.5
PROCS_S: Final = 2.0            # the process snapshot is cached this long

recent: list[str] = []      # recently active programs (newest first) - suggestions in the game profile editor


def is_game(exe: str) -> bool:
    """Whether a foreground executable counts as a game: it is neither in the built-in NOT_GAMES list nor in the user's game_ignore."""
    return exe not in NOT_GAMES and exe not in C.GAME_IGNORE


def in_game(exe: str | None = None) -> bool:
    """Tell whether a game is in the foreground.

    A program outside the console-mode app list (desktop, Steam / Big Picture, launchers, this receiver - Settings ->
    Console mode) and outside NOT_GAMES. exe=None -> the program read last (S.game, refreshed every POLL_S). An empty
    console-mode list leaves NOT_GAMES alone.
    """
    exe = S.game if exe is None else exe
    if not exe:
        return False
    import rx_console          # rx_console -> rx_master -> rx_feedback -> (lazily) this module
    apps = rx_console.ctl.cfg.allowed_apps if rx_console.ctl is not None else rx_console.DEFAULT_APPS
    return exe not in apps and is_game(exe)


def profile_program(exe: str) -> str:
    """The program whose profile applies while ``exe`` is in front: itself, or under a covering window the last game that still runs.

    The last game, not the last window: opening the receiver from the taskbar or the tray puts explorer.exe in front for a moment.
    """
    if exe not in COVERS:
        return exe
    return next((e for e in tuple(recent) if in_game(e) and is_running(e)), exe)


def poll_once() -> None:
    """One foreground check.

    On a program change: stop game rumble, update the recent list, wake the feedback loop when the desktop <-> game state flips.
    Every time: let S.set_game pick the profile for every connected pad (with a confirmation pulse on the pad; a game can also exit
    behind the receiver's window) and release trigger effects of programs that have exited.
    """
    try:
        exe = W.foreground_exe()
    except OSError:
        return
    if not exe:
        return
    if exe != S.game:
        if S.game is not None:
            F.stop_game_rumble(f"{S.game} -> {exe}")
        changed = True
        _procs[1] = None       # a game started since the last snapshot must not count as closed when a covering window follows it
    else:
        changed = False
    if is_game(exe) and recent[:1] != [exe]:
        recent[:] = [exe, *[e for e in recent if e != exe][:RECENT_MAX - 1]]
    played = profile_program(exe)
    moved = S.set_game(exe, played) if changed or played != S.profile_game else []
    for i in moved:
        if not S.alive[i]:
            continue
        label = S.profile_label(S.active[i])
        print(f"Controller {i}: {played} -> profile {label}")
        F.pulse(i, "auto_default" if label == "default" else "auto_profile")
    if changed:
        rx_autonote.after_change(exe, moved, in_game(exe))
    if changed:
        F.fb_event.set()       # game <-> desktop: the game's lightbar colour applies only in a game (rx_feedback._target)
    release_closed()


_procs: list[Any] = [0.0, None]           # (time, set of running programs) - at most one process snapshot per PROCS_S


def is_running(exe: str, now: float | None = None) -> bool:
    """Whether a program runs, from a process snapshot cached for PROCS_S; True when the snapshot cannot be taken (unknown)."""
    now = time.monotonic() if now is None else now
    if _procs[1] is None or now - _procs[0] >= PROCS_S:
        try:
            _procs[:] = [now, W.running_exes()]
        except (OSError, AttributeError):
            return True
    return exe in _procs[1]


def release_closed(now: float | None = None) -> None:
    """Release what games that no longer run still hold: trigger effects (rx_feedback.forget_ended_games) and a profile's Xbox pad.

    The process snapshot is taken (and cached for PROCS_S) only when some slot holds something of a program that is not
    in the foreground - usually never.
    """
    now = time.monotonic() if now is None else now

    def running(exe: str) -> bool:
        # unknown counts as running: triggers / the Xbox pad stay (a switch to another game or a pad disconnect releases them)
        return is_running(exe, now)
    F.forget_ended_games(running)
    S.release_vpad(running)


S.not_in_game = lambda: not in_game()     # rx_state.sync_vpad: leaving a game for the desktop keeps its virtual pad kind


def watch_thread() -> None:
    """Thread body: poll the foreground program every POLL_S until the receiver stops."""
    while not S.stop.is_set():
        poll_once()
        S.stop.wait(POLL_S)

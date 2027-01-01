"""Receiver: the window language - Polish (the texts in the code) or English (the EN dictionary below).

    _("Zapisz")                  -> "Zapisz" or "Save"
    _("Pad {n}").format(n=2)     -> a translated template, then the values are inserted

The language is chosen in the window (Settings -> Window), saved in settings.json; a change takes effect after a receiver restart
(the window is built once). Console logs stay in English. tests/test_i18n.py checks that every text
from _("...") in the code has a translation.
"""
from __future__ import annotations

from typing import Final

LANGS: Final = {"pl": "Polski", "en": "English"}
lang = "pl"


def set_lang(code: str) -> None:
    """Select the language (an unknown code falls back to Polish)."""
    global lang
    lang = code if code in LANGS else "pl"


def _(text: str) -> str:
    """Translate a Polish UI text.

    The EN dictionary entry in English mode, otherwise the text itself (the Polish text is the lookup key).
    """
    return EN.get(text, text) if lang == "en" else text


EN: Final[dict[str, str]] = {
    "Wł.": "On",
    "Wył.": "Off",
    "Naciśnij {cross} lub ▶, aby wejść do: {name}": "Press {cross} or ▶ to open: {name}",
    "Teraz niedostępne.": "Not available right now.",
    "Lewo / prawo zmienia wartość.": "Left / right changes the value.",
    "{cross} włącza lub wyłącza opcję.": "{cross} turns the option on or off.",
    "{cross} dwa razy w ciągu {s} s: to wymaga potwierdzenia.": "{cross} twice within {s} s: this needs a confirmation.",
    "{cross}, a potem naciśnij przycisk na padzie.": "{cross}, then press the button on the pad.",
    "{cross} wykonuje akcję.": "{cross} runs the action.",
    "Otwórz": "Open",
    "Zmień": "Change",
    "Przełącz": "Toggle",
    "Wykonaj": "Run",
    "Do listy": "To the list",
    "●  Niezapisane zmiany": "●  Unsaved changes",
    "Niezapisane zmiany przepadną: {options} zapisuje, to samo jeszcze raz odrzuca":
        "Unsaved changes will be lost: {options} saves, the same key again discards them",
    "Brak połączonego pada": "No pad connected",
    "Włącz pad przyciskiem PS  ·  {circle} → Bluetooth: szukaj nowych": "Turn the pad on with PS  ·  {circle} → Bluetooth: scan for new",
    "Bateria {b}  ·  opóźnienie pad → gra {ms}": "Battery {b}  ·  pad → game latency {ms}",
    "Każdy przycisk zostanie przypisany  ·  bez naciśnięcia anuluje się po 5 s":
        "Every button will be bound  ·  with no press it cancels after 5 s",
    "Krótka wibracja i mignięcie lightbara.": "A short rumble and a lightbar blink.",
    "Na pewno? Naciśnij {cross} jeszcze raz": "Sure? Press {cross} again",
    "Naciśnij przycisk, który ma zastąpić {x}": "Press the button that should replace {x}",
    "Opóźnienie sieci (ping)": "Network latency (ping)",
    "Pad  ›  Przyciski": "Pad  ›  Buttons",
    "cofnij zaznaczoną": "undo the selected one",
    "przywróć wszystkie": "restore all",
    "Pad  ›  Test wejść": "Pad  ›  Input test",
    "Pad nie jest połączony": "The pad is not connected",
    "Pad nie jest połączony - nie ma czym przypisać.": "The pad is not connected - nothing to bind with.",
    "Brak pada do edycji.": "There is no pad to edit.",
    "Typ wirtualnego pada: Xbox / jak pad (PS + ↑ / ↓)": "Virtual pad kind: Xbox / like the pad (PS + ↑ / ↓)",
    "Bez myszy touchpada: wirtualny pad Xbox 360 w bieżącym profilu": "Touchpad mouse off: virtual Xbox 360 pad in the current profile",
    "Bez myszy touchpada: wirtualny pad jak fizyczny w bieżącym profilu":
        "Touchpad mouse off: virtual pad like the physical one in the current profile",
    "jak fizyczny pad": "like the physical pad",
    "Gra widzi pada jako: {kind}": "The game sees the pad as: {kind}",
    "Typ pada: {kind}": "Pad type: {kind}",
    "Za jaki pad gra uważa ten profil: taki jak trzymany, PlayStation (DualSense) albo Xbox 360. "
    "Zapisuje się od razu. Skrót na padzie: PS + ↑ (Xbox) / ↓ (jak pad), gdy touchpad nie jest myszką.":
        "Which pad the game takes this profile for: the one held, PlayStation (DualSense) or Xbox 360. Saved at once. "
        "Pad shortcut: PS + ↑ (Xbox) / ↓ (like the pad) while the touchpad is not the mouse.",
    "Dla tego profilu: taki pad, jaki trzymasz, PlayStation albo Xbox 360 (gry, które nie znają PlayStation). "
    "Zapisuje się od razu. Skrót: PS + ↑ / ↓.":
        "For this profile: the pad you hold, PlayStation or Xbox 360 (games that do not know PlayStation). "
        "Saved at once. Shortcut: PS + ↑ / ↓.",
    "Pobiera nową wersję z GitHuba dla receivera i nadajnika; oba uruchamiają się od nowa.":
        "Downloads the new version from GitHub for the receiver and the sender; both restart.",
    "Profil: {p}": "Profile: {p}",
    "Przełącz na układ Console (duże elementy, sterowanie padem)": "Switch to the Console layout (big elements, pad control)",
    "Przełącza okno na układ myszy. Skrót: PS + {options} przez 1,5 s.":
        "Switches the window to the mouse layout. Shortcut: PS + {options} held 1.5 s.",
    "Przyciski": "Buttons",
    "Przypisz naciśnięciem": "Bind by pressing",
    "Skanowanie na chwilę odbiera radio podłączonym padom (skoki opóźnienia).":
        "A scan takes the radio from connected pads for a while (latency spikes).",
    "Szukaj nowych padów": "Scan for new pads",
    "Ten pad może wszystko; pozostałe tylko to, na co mu pozwolisz.":
        "This pad can do everything; the others only what you allow.",
    "Test wejść": "Input test",
    "Test wejść  ·  pad pod testem nie steruje oknem  ·  wyjście: przytrzymaj {a} + {b}":
        "Input test  ·  the pad under test does not control the window  ·  exit: hold {a} + {b}",
    "Test: przytrzymaj {a} + {b} przez 1,5 s, aby wyjść (albo Esc / kliknięcie tutaj)":
        "Test: hold {a} + {b} for 1.5 s to leave (or Esc / a click here)",
    "Tryb PC": "PC mode",
    "Uruchamia receiver od nowa; pady na chwilę znikną.": "Restarts the receiver; the pads disappear for a moment.",
    "Urządzenia": "Devices",
    "Kontroler": "Controller",
    "Anuluj: kliknięcie myszą albo Esc": "Cancel: click with the mouse or press Esc",
    "Anuluj: {button} na padzie, kliknięcie myszą albo Esc": "Cancel: {button} on the pad, a mouse click or Esc",
    "Kalibracja nie powiodła się.": "Calibration failed.",
    "Kalibracja przerwana.": "Calibration cancelled.",
    "Nadajnik kończy poprzednią kalibrację - spróbuj za chwilę.":
        "The sender is finishing the previous calibration - try again in a moment.",
    "Nie czekam na wynik - nadajnik może jeszcze dokończyć i zapisać kalibrację żyroskopu.":
        "Not waiting for the result - the sender may still finish and store the gyro calibration.",
    "Nadajnik jeszcze nie opisał tego pada - spróbuj za chwilę.": "The sender has not described this pad yet - try again in a moment.",
    "Ostatni krok": "Last step",
    "Pad nie jest połączony.": "The pad is not connected.",
    "Pad się rozłączył - kalibracja przerwana.": "The pad disconnected - calibration cancelled.",
    "Parowanie z nadajnikiem": "Pairing with the sender",
    "Połóż pad nieruchomo na płaskiej powierzchni.": "Put the pad down, perfectly still, on a flat surface.",
    "Połóż pad nieruchomo: nadajnik zmierzy i zapisze offset żyroskopu. {circle} przerywa.": (
        "Put the pad down still: the sender measures and stores the gyro offset. {circle} cancels."),
    "Puść obie gałki i nie dotykaj pada przez chwilę.": "Let go of both sticks and leave the pad alone for a moment.",
    "Puść obie gałki: receiver zmierzy ich dryf i ustawi strefę martwą. {circle} przerywa.": (
        "Let go of both sticks: the receiver measures their drift and sets the dead zone. {circle} cancels."),
    "Skalibruj żyroskop": "Calibrate the gyroscope",
    "Usuń korekcję dryfu": "Remove the drift correction",
    "Wraca do ustawień profilu, bez korekty zmierzonej dla tego pada.": (
        "Back to the profile settings, without the correction measured for this pad."),
    "Zmierz dryf gałek": "Measure stick drift",
    "Żyroskop": "Gyroscope",
    "Utracone pakiety": "Lost packets",
    "Wróć do trybu PC": "Back to PC mode",
    "Wyłącz tryb konsoli (TV)": "Turn off console mode (TV)",
    "z okna": "from the window",
    "Wraca do ekranu i dźwięku komputera; ten sam efekt co dwuklik przycisku trybu na padzie.": (
        "Back to the PC screen and sound; the same as double-clicking the mode button on the pad."),
    "Wstecz": "Back",
    "Cofnij zmianę": "Undo the change",
    "Przywróć wszystkie": "Restore all",
    "Wyłącz przycisk": "Disable the button",
    "OD": "FROM",
    "DO": "TO",
    "Wszystkie pady": "All pads",
    "Wyłącz pad": "Turn the pad off",
    "Zakładka": "Tab",
    "Zatrzymuje receiver; wirtualne pady znikają.": "Stops the receiver; the virtual pads disappear.",
    "działa jak": "works like",
    "przytrzymaj {options} 1,2 s, aby anulować": "hold {options} for 1.2 s to cancel",
    "{n} z {total}": "{n} of {total}",
    "{cross} paruje i łączy; włącz najpierw tryb parowania na padzie.": "{cross} pairs and connects; put the pad in pairing mode first.",
    "{cross} rozłącza to urządzenie.": "{cross} disconnects this device.",
    "Wybierz przycisk": "Choose a button",
    "Wskaż cel": "Point at the target",
    "Zatwierdź": "Confirm",
    "Który przycisk ma robić coś innego?": "Which button should do something else?",
    "gałka lub d-pad: wskaż na padzie  ·  {x} wybierz": "stick or D-pad: point on the pad  ·  {x} to choose",
    "gałka lub d-pad: inny cel": "stick or D-pad: another target",
    "{pad}: rodzaj pada: {kind}": "{pad}: pad type: {kind}",
    "inny pad": "other pad",
    "Haptyka gry jest tylko dla pada master (Ustawienia → Master).": "Game haptics are for the master pad only (Settings → Master).",
    "Haptyka gry (HD haptics)": "Game haptics (HD haptics)",
    "Pad nie jest podłączony.": "The pad is not connected.",
    "Wątek {name} uległ awarii i startuje ponownie: {err}": "The {name} thread failed and is restarting: {err}",
    "Nieoczekiwany błąd w oknie: {err}": "Unexpected error in the window: {err}",
    "WIRTUALNY PAD": "VIRTUAL PAD",
    "Jak fizyczny pad": "Like the physical pad",
    "Xbox 360": "Xbox 360",
    "Gra widzi pada jako": "The game sees the pad as",
    "Wirtualny pad: {kind}": "Virtual pad: {kind}",
    "Xbox 360 dla gier, które nie obsługują pada PlayStation (np. A Way Out): gra czyta wtedy pada wprost, z remapem, "
    "bez Steam Input. Nie ma wtedy efektów spustów, haptyki ani głośnika pada. Odbiornik przełącza pada, gdy gra "
    "jest na wierzchu, i trzyma go do jej zamknięcia. DualSense lub DualShock 4 ustawiają ten rodzaj niezależnie "
    "od trzymanego pada.":
        "Xbox 360 for games that do not support a PlayStation pad (e.g. A Way Out): the game then reads the pad directly, "
        "with the remap, without Steam Input. There are no trigger effects, haptics or pad speaker then. The receiver "
        "switches the pad when the game comes to the front and keeps it until the game exits. DualSense or DualShock 4 "
        "fix that kind whatever pad is held.",
    "Self-test wymaga sparowania z nadajnikiem (Ustawienia → Bezpieczeństwo).":
        "The self-test needs pairing with the sender (Settings \u2192 Security).",
    "Ton próbny wysłany do pada.": "Test tone sent to the pad.",
    "Jingiel wysłany do pada.": "Jingle sent to the pad.",
    "{pad}: Windows przełączył domyślne wyjście dźwięku na pada - przywrócono poprzednie":
        "{pad}: Windows switched the default audio output to the pad - the previous one was restored",
    "{pad}: gra daje haptykę - pominięta (haptyka gry tylko dla pada master)":
        "{pad}: the game sends haptics - skipped (game haptics are for the master pad only)",
    "{pad}: haptyka gry - nie udało się utworzyć pada USB (composite): {err} - pad działa bez haptyki":
        "{pad}: game haptics - the USB (composite) pad could not be created: {err} - the pad works without haptics",
    "{pad}: pad z haptyką gry (HD haptics przez nadajnik)": "{pad}: pad with game haptics (HD haptics through the sender)",
    "Głośnik pada (dźwięk gry)": "Pad speaker (game sound)",
    "Głośność": "Volume",
    "Płaski": "Flat",
    "Głos": "Voice",
    "Bas": "Bass",
    "Głośnik pada jest tylko dla pada master (Ustawienia → Master).": "The pad speaker is for the master pad only (Settings → Master).",
    "{pad}: gra daje dźwięk - pominięty (głośnik pada tylko dla pada master)":
        "{pad}: the game sends sound - skipped (the pad speaker is for the master pad only)",
    "{pad}: pad z głośnikiem (dźwięk gry przez nadajnik)": "{pad}: pad with a speaker (game sound through the sender)",
    "Odrzucono pakiety nadajnika: inny klucz HMAC (key) w nadajniku i w receiverze - ustaw ten sam albo usuń go z obu":
        "Sender packets rejected: the HMAC key differs between the sender and the receiver - set the same key on both "
        "or remove it from both",
    "Odrzucono podpisane pakiety starego formatu (v2): nadajnik w starej wersji albo powtórzone nagranie "
    "- zaktualizuj nadajnik":
        "Signed packets in the old format (v2) rejected: an old sender version or a replayed recording - update the "
        "sender",
    "Brak klucza HMAC: mysz z touchpada, akcje systemowe padów, tryb konsoli i dźwięk do pada są wyłączone, a "
    "nadajnik odrzuca z sieci aktualizację, wyłączanie padów i ustawienia Wake-on-LAN. Sparuj nadajnik poniżej albo "
    "ustaw ten sam klucz (key) w receiverze i w nadajniku.":
        "No HMAC key: the touchpad mouse, the pads' system actions, the console mode and the pad audio are off, and the "
        "sender refuses update, pad power-off and Wake-on-LAN settings from the network. Pair the sender below, or set the same key on the "
        "receiver and the sender.",
    # pairing with the sender (rx_qt_console_safety, rx_pairing)
    "przytrzymaj razem, aż pad mrugnie na niebiesko": "hold both until the pad flashes blue",
    "Łączenie z nadajnikiem…": "Connecting to the sender…",
    "Na dowolnym padzie przytrzymaj {arm} - potem pojawi się tu sekwencja przycisków.":
        "On any pad hold {arm} - then the button sequence appears here.",
    "Na tym padzie wciśnij po kolei ({n} z {total}):": "On that pad press in this order ({n} of {total}):",
    "Sparowano, ale receiver nie zapisał klucza ({err}) - po restarcie sparuj ponownie.":
        "Paired, but the receiver could not save the key ({err}) - pair again after a restart.",
    "Klucz jest ustawiony w konfiguracji receivera (key / --key / PADKEY) - parowanie go nie zastępuje.":
        "The key is set in the receiver configuration (key / --key / PADKEY) - pairing does not replace it.",
    "Parowanie jest wyłączone (pair_file = \"\" w receiver.toml).": "Pairing is switched off (pair_file = \"\" in receiver.toml).",
    "Nadajnik jest offline - parowanie zadziała, gdy się połączy.": "The sender is offline - pairing works once it connects.",
    "Nadajnik dopiero się połączył - parowanie będzie możliwe za kilka sekund.":
        "The sender has only just connected - pairing will be possible in a few seconds.",
    "Najpierw połącz pad z nadajnikiem - sekwencję wciska się na padzie.":
        "Connect a pad to the sender first - the sequence is pressed on a pad.",
    "Zły przycisk sekwencji receivera - klucz odrzucony. Sparuj jeszcze raz (jeśli nic nie wciskałeś, ktoś w sieci "
    "podszywał się pod nadajnik).":
        "Wrong button of the receiver's sequence - the key was rejected. Pair again (if you pressed nothing, someone on the "
        "network was posing as the sender).",
    "Nadajnik: {ip}": "Sender: {ip}",
    "Klucz HMAC z konfiguracji (key / --key / PADKEY) jest za słaby (~{bits} bitów, potrzeba co najmniej {min}): z jednego "
    "podsłuchanego pakietu da się go odgadnąć. Usuń go z obu stron i sparuj nadajnik poniżej albo wygeneruj losowy: "
    "„Kopiuj nowy klucz”.":
        "The HMAC key from the configuration (key / --key / PADKEY) is too weak (~{bits} bits, at least {min} needed): it can "
        "be guessed from one captured packet. Remove it on both sides and pair the sender below, or generate a random one: "
        "\"Copy a new key\".",
    "nadajnik: aktualizacja wycofana, powód: {reason}": "sender: update rolled back, reason: {reason}",
    "Aktualizacja wycofana, powód: {reason}": "Update rolled back, reason: {reason}",
    "Aktualizacja nie powiodła się: {msg}": "Update failed: {msg}",
    "Uwaga: wcześniej sparowany nadajnik miał adres {old}. Jeśli to nie Twój telefon, anuluj.":
        "Note: the sender paired before had the address {old}. If this is not your phone, cancel.",
    "Ostatni krok: nadajnik przyjął klucz. Teraz wciśnij na padzie tę sekwencję receivera ({n} z {total}) - potwierdza, "
    "że to Twój nadajnik:":
        "Last step: the sender took the key. Now press this sequence of the receiver on the pad ({n} of {total}) - it "
        "confirms this is your sender:",
    "✓ Sparowano z nadajnikiem {ip} - pakiety są podpisane kluczem {fp}.":
        "✓ Paired with the sender {ip} - packets are signed with the key {fp}.",
    "Nadajnik nie odpowiada na parowanie - zaktualizuj go (przycisk Aktualizuj) i spróbuj ponownie.":
        "The sender does not answer pairing - update it (the Update button) and try again.",
    "Zły przycisk - parowanie przerwane. Spróbuj jeszcze raz.": "Wrong button - pairing stopped. Try again.",
    "Czas minął - spróbuj jeszcze raz.": "Time is up - try again.",
    "Nadajnik ma klucz w konfiguracji (sender.toml / --key / PADKEY) - parowanie go nie zastępuje. Usuń go tam albo wpisz "
    "ten sam klucz w receiverze.":
        "The sender has a key in its configuration (sender.toml / --key / PADKEY) - pairing does not replace it. Remove it "
        "there, or enter the same key in the receiver.",
    "Nadajnik nie mógł zapisać klucza (pair_file) - sprawdź jego log.": "The sender could not save the key (pair_file) - check its log.",
    "Parowanie przerwane w nadajniku (pad się rozłączył, zaczęto ponownie albo z innego okna).":
        "Pairing stopped on the sender (the pad disconnected, started again, or from another window).",
    "Parowanie jest wyłączone w nadajniku (pair_file = \"\" w sender.toml).":
        "Pairing is switched off on the sender (pair_file = \"\" in sender.toml).",
    "Parowanie nie powiodło się.": "Pairing failed.",
    "Za dużo prób parowania w krótkim czasie - spróbuj ponownie za 2 minuty.":
        "Too many pairing attempts in a short time - try again in 2 minutes.",
    "Nadajnik paruje się już z innym oknem - spróbuj ponownie za chwilę.":
        "The sender is already pairing with another window - try again in a moment.",
    "Sparuj teraz": "Pair now",
    "Bez klucza każdy w Twojej sieci może sterować padami w grach. Wymagane sparowanie z nadajnikiem: do tego czasu mysz "
    "z touchpada, akcje systemowe padów i tryb konsoli są wyłączone.":
        "Without a key anyone on your network can control the pads in games. Pairing with the sender required: until then "
        "the touchpad mouse, the pads' system actions and the console mode are off.",
    "⚠ Bez klucza: każdy w sieci może sterować padami w grach - sparuj nadajnik":
        "⚠ No key: anyone on the network can control the pads in games - pair the sender",
    "Receiver słucha na wszystkich kartach sieciowych (in_bind = 0.0.0.0), także w VPN i w publicznym Wi-Fi. Nadajnik "
    "łączy się przez {ip}: wpisz ten adres w Ustawienia → Ogólne → Sieć, a pakiety z innych sieci nie dotrą do receivera.":
        "The receiver listens on every network adapter (in_bind = 0.0.0.0), VPNs and public Wi-Fi included. The sender "
        "comes in through {ip}: enter this address in Settings → General → Network and packets from other networks will not reach "
        "the receiver.",
    "Receiver i nadajnik mają różne klucze - pady nie działają. Sparuj je ponownie.":
        "The receiver and the sender have different keys - the pads do not work. Pair them again.",
    "(Nadajnik offline - sparujesz, gdy się połączy.)": "(The sender is offline - you can pair once it connects.)",
    "Folder receivera może zmienić zwykły użytkownik (jest jego właścicielem albo ma prawo zapisu): dowolny program "
    "uruchomiony bez uprawnień może podmienić kod, który receiver wykonuje jako administrator. Aktualizacja jest "
    "wstrzymana. Użyj „Zabezpiecz folder”.":
        "A regular user can change the receiver folder (they own it or may write to it): any program running without "
        "privileges can replace code that the receiver runs as administrator. Updates are paused. Use "
        "\u201cSecure folder\u201d.",
    "Aktualizacja wstrzymana: folder receivera może zmienić zwykły użytkownik, a git działa jako administrator. "
    "Użyj Ustawienia → Bezpieczeństwo → „Zabezpiecz folder”.":
        "Update paused: a regular user can change the receiver folder, and git runs as administrator. Use "
        "Settings \u2192 Security \u2192 \u201cSecure folder\u201d.",
    "Folder zabezpieczony - zapis tylko dla administratorów": "Folder secured - only administrators can write to it",
    "Kopiuj nowy klucz": "Copy a new key",
    "Nie udało się zabezpieczyć folderu: {err}": "Could not secure the folder: {err}",
    "Potrzebne uprawnienia administratora": "Administrator rights needed",
    "Plik klucza parowania ({file}) mogą odczytać programy uruchomione bez uprawnień administratora: każdy z nich mógłby "
    "podszyć się pod nadajnik. Uruchom receiver jako administrator - zabezpieczy plik przy starcie.":
        "The paired key file ({file}) can be read by programs started without administrator rights: any of them could "
        "pose as the sender. Run the receiver as administrator - it protects the file at startup.",
    "Własny HIDMaestro.Core.dll (Ustawienia → Pady) leży w folderze, który może zmienić zwykły użytkownik: dowolny "
    "program może go podmienić, a receiver wczytuje go jako administrator. Przenieś go do folderu receivera albo "
    "wyczyść ścieżkę (wersja pobierana automatycznie jest sprawdzana sumą SHA-256).":
        "Your own HIDMaestro.Core.dll (Settings → Pads) is in a folder a regular user can change: any program can replace "
        "it, and the receiver loads it as administrator. Move it to the receiver folder or clear the path (the version "
        "downloaded automatically is checked against its SHA-256).",
    "Python jest zainstalowany tylko dla tego użytkownika ({dir}) - jego pliki też można podmienić bez uprawnień. "
    "Zainstaluj Pythona dla wszystkich użytkowników (Program Files).":
        "Python is installed for this user only ({dir}) - its files can also be replaced without privileges. Install "
        "Python for all users (Program Files).",
    "Serwer DSU jest dostępny z sieci (dsu_bind): każdy w sieci lokalnej widzi ruchy i przyciski padów, a podrobiony "
    "adres zamienia serwer w źródło ruchu do dowolnego hosta. Ustaw dsu_bind = \"127.0.0.1\", jeśli emulator działa "
    "na tym komputerze, albo dsu_allow na adres urządzenia z emulatorem.":
        "The DSU server is reachable from the network (dsu_bind): anyone on the local network sees pad motion and "
        "buttons, and a forged address turns the server into a traffic source aimed at any host. Set dsu_bind = "
        "\"127.0.0.1\" if the emulator runs on this PC, or dsu_allow to the address of the device with the emulator.",
    "Autostart bez uprawnień administratora: folder receivera (albo Python lub własny DLL) może zmienić "
    "zwykły użytkownik, więc start pyta przez UAC. Użyj Ustawienia → Bezpieczeństwo → „Zabezpiecz folder”.":
        "Autostart without administrator rights: a regular user can change the receiver folder (or Python, or an own DLL), "
        "so the start asks through UAC. Use Settings \u2192 Security \u2192 \u201cSecure folder\u201d.",
    "Nie udało się skopiować klucza do schowka - spróbuj ponownie.": "Could not copy the key to the clipboard - try again.",
    "✓ Nowy klucz w schowku - wpisz go jako key w receiver.toml i w sender.toml, potem uruchom oba programy ponownie.":
        "✓ New key in the clipboard - put it as key in receiver.toml and in sender.toml, then restart both programs.",
    "Odrzucono przeterminowane pakiety nadajnika (powtórzone nagranie albo problem z zegarem)":
        "Expired sender packets rejected (a replayed recording or a clock problem)",
    # ---------- main window ----------
    "Po zmianach": "Remapped",
    "Dostępna aktualizacja: {n}": "Update available: {n}",
    "Adres nadajnika: {ip}": "Sender address: {ip}",
    "Nadajnik ma inną wersję ({s}) niż receiver ({r}) - Aktualizuj pobierze tę samą na obu":
        "The sender has a different version ({s}) than the receiver ({r}) - Update gets the same one on both",
    "Kliknij Aktualizuj w oknie": "Click Update in the window",
    "{n} zmiana": "{n} change",
    "{n} zmiany": "{n} changes",
    "{n} zmian": "{n} changes",
    "Aktualizacja nie powiodła się: {err}": "Update failed: {err}",
    "Wejście": "Input",
    "Pad {n}": "Pad {n}",
    "Wyłącz": "Power off",
    "Wyłączyć?": "Turn off?",
    "Rozłącza pada przez Bluetooth - pad się wyłącza": "Disconnects the pad over Bluetooth - it switches off",
    "Test wibracji": "Test rumble",
    "Dziennik": "Log",
    "Brak zdarzeń": "No events",
    "wpisy: {n}": "entries: {n}",
    "Ukryte przez filtr: {n}": "Hidden by the filter: {n}",
    "System": "System",
    "Edytor profilu": "Profile editor",
    "Skróty": "Shortcuts",
    "Zamknij panel": "Close panel",
    "brak sygnału": "no signal",
    "Krótka wibracja i mignięcie lightbara - sprawdza, czy wibracja dochodzi do pada":
        "A short rumble and lightbar flash - checks that rumble reaches the pad",
    "Pad master - kliknij, aby zdjąć": "Master pad - click to remove",
    "Kliknij: ten pad zostaje masterem": "Click: this pad becomes the master",
    "●  połączony": "●  connected",
    "●  brak sygnału": "●  no signal",
    "○  niepodłączony": "○  not connected",
    "b/d": "n/a",
    "Wyjście: przytrzymaj {keys}": "Exit: hold {keys}",
    "Tryb testu": "Test Mode",
    "Aktywny": "Active",
    "Wyjście: Options + Create": "Exit: Options + Create",
    "Naciśnij Options + Create na padzie master, aby zakończyć test.": "Press Options + Create on the master pad to end the test.",
    "Naciśnij Options + Create na dowolnym padzie, aby zakończyć test.": "Press Options + Create on any pad to end the test.",
    "Skróty padów są wyłączone.": "Pad shortcuts are off.",
    ("Ten efekt nie zadziała: nadajnik nie ma dostępu do pada przez HID, a efekty spustów tego wymagają."):
        ("This effect won't work: trigger effects need HID access to the pad, and the sender doesn't have it."),
    "Brak bieżącego odczytu.": "No current reading.",
    "Pad nie przysłał jeszcze swojego adresu.": "The pad hasn't reported its address yet.",
    "Nadajnik nie raportuje teraz tej wartości.": "The sender isn't reporting this value right now.",
    "Pad nie zgłosił poziomu baterii.": "The pad hasn't reported its battery level.",
    "Wirtualny pad nie jest teraz utworzony.": "No virtual pad is created right now.",
    ("Odsetek pakietów nadajnika, których zabrakło w ostatniej sekundzie (luki w numeracji); wykres pokazuje ostatnie "
     "60 s. Liczniki utracone / spóźnione / zdublowane to sumy od uruchomienia receivera. Spóźnione i zdublowane "
     "pakiety nie wliczają się do strat."):
        ("Share of the sender's packets that went missing in the last second (gaps in the numbering); the chart shows the "
         "last 60 s. The lost / late / duplicated counters are totals since the receiver started. Late and duplicated "
         "packets don't count as loss."),
    "Liczniki od uruchomienia receivera.": "Counters since the receiver started.",
    ("Sieć, opóźnienie, wibracje, dźwięk i procesor nadajnika. Gra nie dostaje wejścia na czas testu."):
        ("Network, latency, vibration, audio and the sender's CPU. The game gets no input during the test."),
    "Otwórz folder": "Open Folder",
    "✓ Raport zapisany": "✓ Report saved successfully",
    "Test przerwany - zapisano raport z tego, co zdążono zmierzyć.": "Test stopped - a report of what was measured has been saved.",
    "✓ Raport skopiowany do schowka": "✓ Report copied to the clipboard",
    "Nie udało się otworzyć folderu ({err}).": "Couldn't open the folder ({err}).",
    "GAŁKI I DRYF": "STICKS & DRIFT",
    "KALIBRACJA ŻYROSKOPU": "GYROSCOPE CALIBRATION",
    "Lewa gałka (L)": "Left Stick (L)",
    "Prawa gałka (R)": "Right Stick (R)",
    "Dryf {v}": "Drift {v}",
    "Strefa martwa {v}": "Deadzone {v}",
    "Zmierz dryf ({s} s)": "Measure Drift ({s} s)",
    "Zastosuj kalibrację": "Apply Calibration",
    "Odłóż pad i nie dotykaj gałek.": "Put the pad down and don't touch the sticks.",
    "Połóż pad płasko i nie dotykaj go przez {s} s.": "Lay the pad flat and don't touch it for {s} s.",
    "Status: sprawdzam…": "Status: checking…",
    "Status: ✓ Skalibrowany": "Status: ✓ Calibrated",
    "Status: wymaga kalibracji": "Status: calibration needed",
    "Reset": "Reset",
    "Pokaż wszystkie zmiany": "Show all changes",
    ("Podczas edycji pad pokazuje tylko zmiany wybranego elementu. Włącz, aby zobaczyć cały profil."):
        ("While editing, the pad shows only the selected control's changes. Turn on to see the whole profile."),
    "Wirtualny pad: {pad}  ·  touchpad: {tp}": "Virtual pad: {pad}  ·  touchpad: {tp}",
    "dotyk w grze": "game touch",
    "wył.": "off",
    "mysz": "mouse",
    "profil: {name}": "profile: {name}",
    "domyślny": "default",
    "Okno na wierzchu: {x}": "Foreground window: {x}",
    "Wybrany ręcznie: {x}": "Chosen by hand: {x}",
    "Do zmiany okna: potem wraca wybór automatyczny": "Until the window changes, then the automatic choice returns",
    "Reguła: profil gry {x}": "Rule: the profile of {x}",
    "Gdy na wierzchu będzie inne okno: profil domyślny pada": "When another window is in front: the pad's default profile",
    "Reguła: profil tej gry cofnięty do restartu receivera, profil domyślny pada":
        "Rule: this game's profile was undone until the receiver restarts, the pad's default profile",
    "Profil gry {exe} nie włączy się sam do restartu receivera.":
        "The profile of {exe} will not switch on by itself until the receiver restarts.",
    "Reguła: brak profilu dla tego okna, profil domyślny pada": "Rule: no profile for this window, the pad's default profile",
    "Pad niepodłączony: profil zadziała po połączeniu": "Pad not connected: the profile takes effect when it connects",
    "Czekam na nadajnik: remap działa, efekty spustów i lightbar dojdą po jego odpowiedzi":
        "Waiting for the sender: the remap works, trigger effects and the lightbar follow once it answers",
    "ręcznie": "manual",
    "auto": "auto",
    "Kliknij: wybierz pad. Kliknij wybrany pad: szczegóły w Diagnostyce.":
        "Click: select the pad. Click the selected pad: details in Diagnostics.",
    "{pad}: {exe} nie ma jeszcze profilu.": "{pad}: {exe} has no profile yet.",
    "{pad} → {exe}. W innym oknie wraca profil domyślny.": "{pad} → {exe}. In another window the default profile returns.",
    "Utwórz profil": "Create profile",
    "Nie teraz": "Not now",
    "Otwiera edytor profilu: przyciski, spusty, gyro, wibracje, dostępność i lista zmian":
        "Opens the profile editor: buttons, triggers, gyro, rumble, accessibility and the list of changes",
    "WYBRANY PAD  ·  SZCZEGÓŁY": "SELECTED PAD  ·  DETAILS",
    "Touchpad jako mysz": "Touchpad as mouse",
    "Receiver (gesty receivera)": "Receiver (receiver gestures)",
    "Sterownik HIDMaestro (touchpad Windows)": "HIDMaestro driver (Windows touchpad)",
    "brak HIDMaestro.Core.dll": "HIDMaestro.Core.dll is missing",
    "Sterownik HIDMaestro jest niedostępny - touchpad obsługuje receiver. Powód: {why}":
        "The HIDMaestro driver is unavailable - the receiver handles the touchpad. Reason: {why}",
    "Touchpad ze sterownika niedostępny - działa obsługa receivera: {why}":
        "Driver touchpad unavailable - the receiver handles it: {why}",
    "sterownik przestał przyjmować raporty": "the driver stopped taking reports",
    "Mysz ze sterownika niedostępna - pad nie steruje kursorem: {why}":
        "Driver mouse unavailable - the pad cannot move the cursor: {why}",
    "Pad nie steruje kursorem. Powód: {why}": "The pad cannot move the cursor. Reason: {why}",
    "Nowa wersja HIDMaestro: {v} (receiver używa przypiętej {p}) - przyjdzie z aktualizacją receivera":
        "New HIDMaestro version: {v} (the receiver uses the pinned {p}) - it arrives with a receiver update",
    "Haptyka i głośnik z gry wymagają HIDMaestro (pad USB composite) - {why}. Testy działają.":
        "Game haptics and speaker need HIDMaestro (USB composite pad) - {why}. The tests work.",
    "Touchpad jako dotyk w grze": "Touchpad as touch in the game",
    "Ustawienia": "Settings",
    "Tryb konsoli, mysz touchpada, pad master, okno, język": "Console mode, touchpad mouse, master pad, window, language",
    "Uruchamia receiver od nowa (pady na chwilę znikną, niezapisane zmiany profilu przepadną)":
        "Restarts the receiver (pads disappear for a moment, unsaved profile changes are lost)",
    "Zakończ": "Quit",
    "Zakończyć?": "Quit?",
    "Zatrzymuje receiver - wirtualne pady znikają": "Stops the receiver - the virtual pads disappear",
    "Pełny ekran (F11)": "Full screen (F11)",
    "Wyjdź z pełnego ekranu (F11)": "Exit full screen (F11)",
    "Kliknij część pada, aby ją zremapować.": "Click any part of the pad to remap it.",
    "Profil": "Profile",
    "Adres Bluetooth": "Bluetooth address",
    "Bateria": "Battery",
    "Czas od odebrania raportu pada przez nadajnik do oddania go wirtualnemu padowi, średnia z ostatnich 5 sekund; "
    "linia pokazuje ostatnią minutę. Stała część radia Bluetooth (~1–2 ms) jest niemierzalna.":
        "From the sender receiving the pad's report to handing it to the virtual pad, the mean of the last 5 seconds; the line "
        "shows the last minute. The fixed part of the Bluetooth radio (~1-2 ms) cannot be measured.",
    "Gra widzi": "Game sees",
    "Nie obowiązuje": "Not in force",
    "Obowiązuje": "In force",
    "Obowiązuje · ręcznie": "In force · by hand",
    "Obowiązuje · auto": "In force · auto",
    "Profile gier włączają się same, gdy dana gra jest na wierzchu.": "Game profiles switch on by themselves while their game is in front.",
    "Spusty adaptacyjne": "Adaptive triggers",
    "Sygnał Bluetooth": "Bluetooth signal",
    "Typ pada": "Pad type",
    "Szczegóły": "Details",
    "niedostępne": "unavailable",
    "działają": "working",
    "Nadajnik nie odczytał wersji firmware tego pada (to nie DualSense albo brak dostępu do hidraw).":
        "The sender could not read this pad's firmware version (not a DualSense, or no hidraw access).",
    "Odczytane z pada przy połączeniu.": "Read from the pad when it connected.",
    "Wirtualny pad": "Virtual pad",
    "Za jaki pad gra uważa tego pada (ustawia się to na pasku nad padem).":
        "Which pad the game takes this pad for (set on the bar above the pad).",
    "brak - gra go nie widzi": "none - the game cannot see it",
    "inna niż receiver": "differs from the receiver",
    "pad master": "master pad",
    "zwykły pad": "ordinary pad",
    "ładuje się": "charging",
    "Jak fizyczny": "Same as pad",
    "Pad w grze": "Pad in game",
    "PS": "PS",
    "Xbox": "Xbox",
    "Firmware": "Firmware",
    "Ile raportów na sekundę nadajnik dostaje od pada przez Bluetooth.":
        "How many reports per second the sender gets from the pad over Bluetooth.",
    "Informacje o padzie": "Pad information",
    "Jakość łącza": "Link quality",
    "Odczytane podczas ostatniego samotestu pada.": "Read during the last pad self-test.",
    "Funkcje zastrzeżone w Ustawienia → Master działają tylko na padzie master.":
        "Features reserved in Settings → Master work on the master pad only.",
    "PlayStation": "PlayStation",
    "Pad nie jest teraz połączony - poniżej to, co o nim wiadomo.": "The pad is not connected now - below is what is known about it.",
    "Pad → gra (średnia z ostatnich sekund)": "Pad → game (mean of the last seconds)",
    "Przycisk → gra: brak pomiaru - naciśnij kilka przycisków.": "Button → game: no measurement yet - press a few buttons.",
    "Przycisk → gra: {avg} ms · {stats} · {n} z ostatnich {keep} naciśnięć":
        "Button → game: {avg} ms · {stats} · {n} of the last {keep} presses",
    "Raport pada": "Pad report rate",
    "Rola": "Role",
    "Zmienione ustawienia w tej sekcji (w całym profilu): {n}": "Settings changed in this section (whole profile): {n}",
    "Edytujesz profil: {name}": "Editing profile: {name}",
    "Edytujesz": "Editing",
    "Brak gry": "No game",
    "działa profil: {x}": "profile in use: {x}",
    "profil tej gry działa ({x})": "this game's profile is in use ({x})",
    "ta gra nie ma profilu, działa domyślny": "this game has no profile, the default one is in use",
    "profil tej gry cofnięty, działa domyślny": "this game's profile was undone, the default one is in use",
    "automatyczne profile gier wyłączone, działa domyślny": "automatic game profiles are off, the default one is in use",
    "pad niepodłączony": "pad not connected",
    "Utwórz profil tej gry": "Create a profile for this game",
    "Gra w tle: {x} (jej profil zostaje, gdy patrzysz na to okno)":
        "Game behind: {x} (its profile stays while you look at this window)",
    "Edytujesz „{edit}”, ale teraz obowiązuje „{use}”": "You are editing “{edit}”, but “{use}” is in force now",
    "Gyro": "Gyro",
    "Dostępność": "Accessibility",
    "Zmiany": "Changes",
    "Zmiany ({n})": "Changes ({n})",
    "Przypisania ({n})": "Remaps ({n})",
    "Zapisz": "Save",
    "Zapisz profil do remap.json (Ctrl+S)": "Write the profile to remap.json (Ctrl+S)",
    "Cofnij": "Revert",
    "Wróć do zapisanej wersji tego profilu": "Go back to the saved version of this profile",
    "Usuń wszystkie zmiany w tym profilu": "Clear every change in this profile",
    "Pokaż okno": "Show window",
    "●  Nadajnik online": "●  Sender online",
    "●  Nadajnik offline": "●  Sender offline",
    " (ładuje się)": " (charging)",
    "Ładuje się": "Charging",
    "Naładowany": "Charged",
    "Bateria nadajnika: {pct}%": "Sender battery: {pct}%",
    "Receiver: wersja {v}": "Receiver: version {v}",
    "Niska bateria": "Low battery",
    "DualSense bridge - NISKA BATERIA": "DualSense bridge - LOW BATTERY",
    "Nadajnik": "Sender",
    "Brak podłączonych padów": "No pads connected",
    # ---------- panels ----------
    "Nowy profil dla gry": "New profile for a game",
    "Usuń": "Delete",
    "Kasuje ten profil gry (drugie kliknięcie potwierdza)": "Deletes this game profile (a second click confirms)",
    "Edytuj profil": "Edit profile",
    "Usunąć?": "Sure?",
    "Nazwa programu jak w Menedżerze zadań → Szczegóły": "Program name as shown in Task Manager → Details",
    "Zacznij od bieżących ustawień": "Start from the current settings",
    "Utwórz": "Create",
    "Anuluj": "Cancel",
    "Program gry (jak w Menedżerze zadań → Szczegóły)": "Game program (as in Task Manager → Details)",
    "— wyłączony —": "— disabled —",
    "Kliknij przycisk, spust albo gałkę na rysunku pada, aby ją zremapować lub dostroić.":
        "Click a button, trigger or stick on the controller to remap or tune it.",
    "Działa jak": "Acts as",
    "Domyślnie": "Default",
    "Strefa martwa (ignoruj lekkie dotknięcia do)": "Deadzone (ignore light touches up to)",
    "Pełne wciśnięcie od": "Full press at",
    "Domyślna reakcja": "Default response",
    "Ruch gałki działa jak": "Stick movement acts as",
    "Odwróć X": "Invert X",
    "Odwróć Y": "Invert Y",
    "Strefa martwa": "Deadzone",
    "Pełne wychylenie od": "Full tilt at",
    "Krzywa (powyżej 1 = dokładniejsze małe ruchy)": "Curve (above 1 = finer small moves)",
    "Anty-strefa martwa (pokonuje strefę martwą gry)": "Anti-deadzone (beats the game's own deadzone)",
    "Wciśnięcie gałki ({b}) działa jak": "Stick press ({b}) acts as",
    "CELOWANIE ŻYROSKOPEM": "GYRO AIM",
    "Tryb": "Mode",
    "Obracaj padem, aby celować: jako prawa gałka (każda gra) albo jako mysz.":
        "Turn the pad to aim: as the right stick (any game) or as a mouse.",
    "Zawsze": "Always",
    "Aktywne (zawsze albo przy trzymanym przycisku)": "Active (always, or while holding the button)",
    "Czułość": "Sensitivity",
    "Odwróć w poziomie": "Invert horizontal",
    "Odwróć w pionie": "Invert vertical",
    "Anty-strefa martwa (małe obroty też ruszają widokiem)": "Anti-deadzone (small turns still move the view)",
    "Ten profil nie jest teraz używany.": "This profile is not in use right now.",
    "● Gyro aktywne": "● Gyro active",
    "Gyro nieaktywne": "Gyro idle",
    "Gyro nieaktywne — przytrzymaj {b}": "Gyro idle — hold {b}",
    "Usuń tę zmianę": "Remove this change",
    "Brak zmian - wszystko działa domyślnie.": "No changes - everything works as default.",
    # ---------- buttons and sticks ----------
    "Krzyżyk (X)": "Cross (X)",
    "Kółko (O)": "Circle (O)",
    "Trójkąt": "Triangle",
    "Kwadrat": "Square",
    "L1": "L1",
    "R1": "R1",
    "Share / Create": "Share / Create",
    "Options": "Options",
    "Przycisk PS": "PS button",
    "L3 (wciśnięcie gałki)": "L3 (stick press)",
    "R3 (wciśnięcie gałki)": "R3 (stick press)",
    "D-pad góra": "D-pad Up",
    "D-pad dół": "D-pad Down",
    "D-pad lewo": "D-pad Left",
    "D-pad prawo": "D-pad Right",
    "L2 (spust)": "L2 (trigger)",
    "R2 (spust)": "R2 (trigger)",
    "Lewa gałka": "Left stick",
    "Prawa gałka": "Right stick",
    "Wyłączona (środek)": "Disabled (centered)",
    "Lewa gałka (klik = L3)": "Left stick (click = L3)",
    "Prawa gałka (klik = R3)": "Right stick (click = R3)",
    "Wyłączone": "Off",
    "Prawa gałka (działa w każdej grze)": "Right stick (works in every game)",
    "Mysz (strzelanki na PC, menu)": "Mouse (PC shooters, menus)",
    "TOUCHPAD": "TOUCHPAD",
    # ---------- profile editor ----------
    "Wpisz nazwę pliku .exe gry, np. eldenring.exe": "Type the game's .exe file name, e.g. eldenring.exe",
    "Domyślny": "Default",
    "● = profil teraz w użyciu": "● = profile in use right now",
    "● Zastosowano na żywo - jeszcze niezapisane": "● Applied live - not saved yet",
    "● Profil gry jeszcze niezapisany": "● Game profile not saved yet",
    "✓ Zgodny z zapisanym profilem": "✓ Matches saved profile",
    "Używany teraz.": "In use right now.",
    "Używany automatycznie, gdy aktywnym oknem jest {name}.": "Used automatically while {name} is the active window.",
    "Używany, gdy żaden profil gry nie pasuje do aktywnego okna.": "Used when no game profile matches the active window.",
    "{text}  Aktywne okno: {game}.": "{text}  Active window: {game}.",
    "wyłączony": "disabled",
    "wyłączona": "disabled",
    "odwróć X": "invert X",
    "odwróć Y": "invert Y",
    "zawsze": "always",
    "przytrzymaj {b}": "hold {b}",
    "prawa gałka": "right stick",
    "Gyro: {mode}, {hold}, czułość {sens}×": "Gyro: {mode}, {hold}, sensitivity {sens}×",
    "Reakcja {b}: strefa martwa {dz}, pełne od {mx}": "{b} response: deadzone {dz}, full at {mx}",
    "strefa martwa": "deadzone",
    "pełne od": "full at",
    "krzywa": "curve",
    "anty-strefa martwa": "anti-deadzone",
    "{stick} - reakcja: {parts}": "{stick} response: {parts}",
    "Utworzono profil dla {exe} - zapisz go, żeby go zachować": "Profile for {exe} created - save it to keep it",
    "Profil dla {exe} już istnieje - otwarty do edycji": "A profile for {exe} already exists - opened for editing",
    "Cofnięty: do restartu receivera nie włączy się sam.": "Undone: does not switch on by itself until the receiver restarts.",
    "Używany tylko po wybraniu ręcznie (automatyczny wybór profilu gry jest wyłączony).":
        "Used only when chosen by hand (choosing the profile by the game is switched off).",
    "Reguła: automatyczny wybór profilu gry jest wyłączony, profil domyślny pada":
        "Rule: choosing the profile by the game is switched off, the pad's default profile",
    "Profil usunięty": "Profile deleted",
    "Zastosowano (niezapisane)": "Applied (not saved)",
    "usuwać można tylko profile gier": "only game profiles can be deleted",
    "Zapisano - {file}": "Saved - {file}",
    "Usunięto - {file}": "Deleted - {file}",
    "Usunięto": "Deleted",
    "Zapis nieudany: {err}": "Save failed: {err}",
    # ---------- link ----------
    "ping {ms} ms": "ping {ms} ms",
    "strata {pct}%": "loss {pct}%",
    "pad {hz} Hz": "pad {hz} Hz",
    "{n} pkt/s": "{n} pkt/s",
    # ---------- settings window ----------
    "Tryb konsoli": "Console mode",
    "tylko master": "master only",
    "Okno": "Window",
    "Tekst": "Text",
    "Edytuj": "Edit",
    "Klawiatura": "Keyboard",
    "Gotowe": "Done",
    "{cross} otwiera pole do wpisania tekstu (z klawiaturą ekranową w trybie konsoli).":
        "{cross} opens the field for typing (with the on-screen keyboard in console mode).",
    "{name} (niedostępne)": "{name} (unavailable)",
    "Przywróć domyślną listę": "Restore default list",
    "godz.": "h",
    "To nie jest poprawna wartość. Zakres: {r}": "That is not a valid value. Range: {r}",
    "Poprawiono do zakresu {r}": "Corrected to the range {r}",
    "Pad master": "Master pad",
    "{key} (teraz niepodłączony)": "{key} (not connected now)",
    "Pełny ekran": "Full screen",
    "Język": "Language",
    "Ten sam przycisk przypisano do dwóch akcji mastera.": "The same button is assigned to two master actions.",
    "Nie udało się zapisać {path}: {err}": "Could not save {path}: {err}",
    "Nie można odczytać urządzeń audio: {err} (pip install pycaw)": "Cannot read audio devices: {err} (pip install pycaw)",
    "Tryb konsoli nie działa w tym uruchomieniu.": "Console mode is not running in this session.",
    # ---------- master pad / mouse (rx_settings) ----------
    "Tryb konsoli (ekran i dźwięk)": "Console mode (screen and sound)",
    "Minimalizacja gry (tryb konsoli)": "Minimise the game (console mode)",
    "Klawiatura ekranowa (tryb konsoli)": "On-screen keyboard (console mode)",
    "usuń": "delete", "spacja": "space", "zamknij": "close", "wielkie": "shift", "symbole": "symbols",
    "{keys} wpisz z gałki · przytrzymaj: ą ę ś…": "{keys} type the stick key · hold: ą ę ś…",
    "Okno receivera": "Receiver window",
    "Pulpit": "Desktop",
    "Minimalizacja gry - błąd: {err}": "Minimise the game - error: {err}",
    "{pad}: gra {exe} zminimalizowana": "{pad}: game {exe} minimised",
    "{pad}: powrót do gry {exe}": "{pad}: back to the game {exe}",
    "Akcje systemowe (PS + przycisk)": "System actions (PS + button)",
    "Przytrzymanie PS: Game Bar / Big Picture": "Holding PS: Game Bar / Big Picture",
    "PS w grze i w Steam (menu, nakładka)": "PS in games and Steam (menu, overlay)",
    "Zrzut ekranu (PS + Share)": "Screenshot (PS + Share)",
    "Zmiana profilu (PS + ← / →)": "Profile change (PS + ← / →)",
    "Touchpad jako mysz (PS + klik)": "Touchpad as mouse (PS + click)",
    "Czułość myszy (PS + ↑ / ↓)": "Mouse sensitivity (PS + ↑ / ↓)",
    "Pauza gry (Esc)": "Pause game (Esc)",
    "Zamknij grę": "Close game",
    "Uśpij komputer": "Sleep the PC",
    "Wyłącz komputer": "Shut down the PC",
    "Zamień graczy P1 ↔ P2 (przy dwóch padach)": "Swap players P1 ↔ P2 (with two pads)",
    "Gracze wrócili na swoje miejsca (P1 i P2 jak na początku)": "Players are back in their own places (P1 and P2 as at the start)",
    "Zamiana graczy działa tylko przy dwóch połączonych padach": "Swapping players only works with exactly two connected pads",
    "Zamieniono graczy: {a} steruje teraz jako P{pb}, {b} jako P{pa}": "Players swapped: {a} now plays as P{pb}, {b} as P{pa}",
    "Zamiana graczy wyłączona ({why})": "Player swap turned off ({why})",
    "pad się rozłączył": "a pad disconnected",
    "połączył się pad": "a pad connected",
    "każdy pad może wszystko": "every pad can do everything",
    "zastrzeżone funkcje są wyłączone": "restricted features are off",
    "Pad {n} nie przysłał jeszcze identyfikatora (MAC) - spróbuj za chwilę":
        "Pad {n} has not sent its ID (MAC) yet - try again in a moment",
    "Bez zmian": "No change",
    "Zapisano": "Saved",
    # ---------- console mode (notifications) ----------
    "Tryb konsoli włączony": "Console mode on",
    "Tryb konsoli wyłączony": "Console mode off",
    "Brak sygnału z pada przez {s} s": "No signal from the pad for {s} s",
    "koniec testu": "end of test",
    "połączono pad master (pad {n})": "master pad connected (pad {n})",
    "po restarcie receivera": "after receiver restart",
    "zamknięcie receivera": "receiver closing",
    "wyłączanie komputera": "shutting down the PC",
    "usypianie komputera": "putting the PC to sleep",
    "wyłączanie Windows": "Windows shutting down",
    # ---------- console mode tab: devices and situations (rx_qt_console, rx_qt_scenes) ----------
    "Dźwięk": "Sound",
    "Obraz": "Picture",
    "Wybrany wcześniej ekran": "The screen picked earlier",
    "Włączasz tryb konsoli": "You turn console mode on",
    "Wyłączasz tryb konsoli": "You turn console mode off",
    "Pad się rozłączy": "The pad disconnects",
    "Startuje komputer": "The computer starts",
    "Obraz: {picture}. Dźwięk: {sound}.": "Picture: {picture}. Sound: {sound}.",
    "bez zmian": "unchanged",
    "Nie zmieniaj": "Don't change",
    "Nic nie zmieniaj": "Change nothing",
    "To samo, co przy wyłączaniu": "The same as when turning off",
    "Wybiorę osobno": "I'll choose separately",
    "Poczekaj, czy pad nie wróci": "Wait for the pad to come back",
    "Pad może wyłączyć się sam, gdy go nie używasz.": "The pad may switch itself off when you don't use it.",
    "Pad wyłącza się sam po {n} min bez ruchu.": "The pad switches itself off after {n} min without use.",
    "Nieużywany pad nie wyłącza się sam.": "An unused pad does not switch itself off.",
    "Zmień ten czas": "Change this time",
    "Przycisk na padzie": "Pad button",
    "Dwa szybkie naciśnięcia włączają i wyłączają tryb konsoli.": "Two quick presses turn console mode on and off.",
    "Włącz, gdy połączy się pad master": "Turn on when the master pad connects",
    "Bez ustawionego mastera: gdy połączy się pierwszy pad.": "Without a master set: when the first pad connects.",
    "Programy, przy których wolno przełączać": "Programs that allow switching",
    "Wygląd tego okna": "Layout of this window",
    "Duży układ obsłużysz padem z kanapy.": "The big layout is made for the pad, from the couch.",
    "Duży, na pada": "Big, for the pad",
    "Klawiatura ekranowa": "On-screen keyboard",
    "Nic nie rób": "Do nothing",
    "Zaawansowane": "Advanced",
    "Większe litery i ikony Windows z daleka.": "Larger Windows text and icons from a distance.",
    "Najdłuższa przerwa między naciśnięciami": "Longest pause between presses",
    "Zwiększ, jeśli podwójne naciśnięcie nie zawsze działa.": "Increase it if the double press does not always work.",
    "Wypróbuj na {s} s": "Try for {s} s",
    "z ikony w zasobniku": "from the tray icon",
    # ---------- window layout (sections, buttons) ----------
    "niepodłączony": "not connected",
    "Tryb konsoli: wybrany ekran jest niedostępny - przełączam na drugi ekran":
        "Console mode: the picked screen is unavailable - switching to the second screen",
    "Tryb konsoli: nie wykryto telewizora - obraz zostaje na obecnym ekranie":
        "Console mode: no TV detected - the picture stays on the current screen",
    "Tryb konsoli: telewizor jest już dostępny - przełączam": "Console mode: the TV is available now - switching",
    "Tryb konsoli: Windows przywrócił swój układ ekranów - ponowne przełączenie na TV":
        "Console mode: Windows restored its screen layout - switching to the TV again",
    "Tryb konsoli: obraz nie jest na wybranym ekranie - ponowne przełączenie":
        "Console mode: the picture is not on the picked screen - switching again",
    "Wibracja": "Rumble",
    "Wibracje": "Rumble",
    # ---------- rumble ----------
    "wibracja: niedostępna": "rumble: unavailable",
    "Na nadajniku: doas python3 sender_rumble.py --test": "On the sender: doas python3 sender_rumble.py --test",
    "wibracja: wyłączona": "rumble: off",
    "Ustaw wibracje na „automatycznie” (Ustawienia → Nadajnik → Wibracje) albo rumble = \"auto\" w sender.toml.":
        "Set rumble to \"automatic\" (Settings → Sender → Rumble) or rumble = \"auto\" in sender.toml.",
    "wibracja: brak w sterowniku": "rumble: missing in the driver",
    "Ten pad (nie DualSense) wibruje tylko przez sterownik jądra nadajnika, a ten nie obsługuje dla niego wibracji.":
        "This pad (not a DualSense) rumbles only through the sender's kernel driver, which has no rumble support for it.",
    "wibracja: brak uprawnień": "rumble: no permission",
    "Nadajnik nie może otworzyć /dev/hidraw - uruchom go przez doas albo zainstaluj usługę: doas ./install-service.sh":
        "The sender cannot open /dev/hidraw - run it with doas or install the service: doas ./install-service.sh",
    "wibracja: brak w jądrze": "rumble: missing in kernel",
    "Jądro nadajnika nie ma CONFIG_PLAYSTATION_FF ani CONFIG_HIDRAW - bez jednej z nich pad nie wibruje.":
        "The sender's kernel has neither CONFIG_PLAYSTATION_FF nor CONFIG_HIDRAW - the pad cannot rumble without one of them.",
    "wibracja: nie znaleziono pada": "rumble: pad not found",
    "Nadajnik nie znalazł /dev/hidraw tego pada - na nadajniku: doas python3 sender_rumble.py --test":
        "The sender did not find /dev/hidraw of this pad - on the sender: doas python3 sender_rumble.py --test",
    "sterownik": "driver",
    "wibracja: {ways}": "rumble: {ways}",
    # ---------- update ----------
    "Aktualizuj": "Update",
    "Aktualizować?": "Update?",
    "Aktualizuję…": "Updating…",
    "Pobieranie aktualizacji…": "Downloading update…",
    "Pobiera nową wersję z GitHuba (git pull) dla receivera i nadajnika; oba uruchamiają się od nowa":
        "Downloads the new version from GitHub (git pull) for the receiver and the sender; both restart",
    "wersja {v}": "version {v}",
    "nieznana": "unknown",
    "Ostatnia zmiana: {s}": "Latest change: {s}",
    "Wersja nieznana - folder nie jest klonem git": "Version unknown - the folder is not a git clone",
    "Nadajnik: wersja {s}, receiver: {r} - kliknij Aktualizuj": "Sender: version {s}, receiver: {r} - click Update",
    "Nadajnik: wersja {s}": "Sender: version {s}",
    "Nadajnik nie podaje wersji (starsza wersja albo nie klon git)":
        "The sender does not report its version (older version or not a git clone)",
    "nadajnik bez klucza - nie przyjmuje polecenia aktualizacji, sparuj go (Ustawienia → Bezpieczeństwo)":
        "the sender has no key - it does not accept the update command, pair it (Settings → Security)",
    "nadajnik niepołączony - zaktualizuje się następnym razem": "sender not connected - it will be updated next time",
    "nadajnik w starej wersji - zaktualizuj go raz ręcznie (git pull na urządzeniu nadajnika)":
        "the sender is too old - update it once by hand (git pull on the sender device)",
    "nadajnik: najnowsza wersja": "sender: latest version",
    "nadajnik: zaktualizowany, uruchamia się od nowa": "sender: updated, restarting",
    "nadajnik: jego folder to nie klon git - na urządzeniu nadajnika: "
    "git clone https://github.com/matt400/controller-udp-bridge i doas ./install-service.sh z nowego folderu":
        "sender: its folder is not a git clone - on the sender device: git clone https://github.com/matt400/controller-udp-bridge "
        "and doas ./install-service.sh from the new folder",
    "nadajnik: brak git na urządzeniu nadajnika (doas apk add git)": "sender: git missing on the sender device (doas apk add git)",
    "nadajnik: git pull nie powiódł się (szczegóły w logu nadajnika)": "sender: git pull failed (details in the sender log)",
    "nadajnik: git pull nie powiódł się: {msg}": "sender: git pull failed: {msg}",
    "usługa nadajnika nie ma dostępu do prywatnego repozytorium - na urządzeniu nadajnika raz: "
    "sender/setup-update-key.sh (klucz tylko do odczytu, instrukcja w skrypcie)":
        "the sender service has no access to the private repository - run once on the sender device: "
        "sender/setup-update-key.sh (read-only key, the script explains the steps)",
    "nadajnik nie odpowiedział": "the sender did not respond",
    "nadajnik jeszcze pobiera aktualizację - jego wersję zobaczysz przy „Nadajnik online”":
        "the sender is still updating - its version will show next to \"Sender online\"",
    "Czekam na nadajnik… {n} s": "Waiting for the sender… {n} s",
    "Instalacja bibliotek (pip) trwa zbyt długo - uruchom update.bat":
        "Installing libraries (pip) is taking too long - run update.bat",
    "Folder nie jest repozytorium git (pobrany jako ZIP?) - sklonuj: git clone https://github.com/matt400/controller-udp-bridge":
        "The folder is not a git repository (downloaded as ZIP?) - clone it: git clone https://github.com/matt400/controller-udp-bridge",
    "Nie znaleziono git w Program Files - zainstaluj Git for Windows dla wszystkich użytkowników (git-scm.com)":
        "git not found in Program Files - install Git for Windows for all users (git-scm.com)",
    "Git for Windows jest zainstalowany w folderze, który może zmienić zwykły użytkownik ({dir}): receiver "
    "działający jako administrator go nie uruchomi. Zainstaluj Git w C:\\Program Files albo zostaw zapis w tym "
    "folderze tylko administratorom.":
        "Git for Windows is installed in a folder an ordinary user can change ({dir}): the receiver running as administrator "
        "will not run it. Install Git in C:\\Program Files or leave write access to that folder to administrators only.",
    "Masz najnowszą wersję": "You have the latest version",
    "Zaktualizowano (zmian: {n}): {old} → {new}": "Updated (changes: {n}): {old} → {new}",
    "pip nie zadziałał ({msg}) - uruchom jako administrator: {cmd}": "pip failed ({msg}) - run as administrator: {cmd}",
    "pip: {msg}": "pip: {msg}",
    "nowe biblioteki zainstalowane": "new libraries installed",
    "Uruchom ponownie receiver (przycisk Restart w oknie), żeby działał nowy kod.":
        "Restart the receiver (Restart button in the window) to run the new code.",
    # ---------- icons ----------
    "Ekran": "Screen",
    "Uruchom ponownie": "Restart",
    "Kopie ustawień": "Settings backups",
    "Opóźnienie": "Latency",
    # ---------- latency pad -> game ----------
    "Opóźnienie pad → gra": "Latency pad → game",
    "średnia · {stats} ms · {n} próbek z 5 s": "average · {stats} ms · {n} samples from 5 s",
    "Bluetooth (ponad minimum)": "Bluetooth (above minimum)",
    "Nadajnik (jądro → wysłanie)": "Sender (kernel → send)",
    "Sieć": "Network",
    "PC (odbiór → wirtualny pad)": "PC (receive → virtual pad)",
    "Brak pomiaru: pad leży albo nadajnik jest w starszej wersji (Aktualizuj).":
        "No measurement: the pad is idle or the sender is an older version (Update).",
    "Średnie odcinków. Stała część radia Bluetooth (~1–2 ms) jest niemierzalna.":
        "Segment averages. The fixed part of the Bluetooth radio (~1–2 ms) cannot be measured.",
    "zwykle ≤ {p95} · max {max}": "usually ≤ {p95} · max {max}",
    "mediana {p50} · max {max}": "median {p50} · max {max}",
    "zwykle = 95 na 100 pomiarów było tak szybkich albo szybszych (od 50 próbek; wcześniej mediana), max = najwolniejszy pomiar":
        "usually = 95 of 100 measurements were this fast or faster (from 50 samples; before that the median), "
        "max = the slowest measurement",
    "Przycisk → gra": "Button → game",
    "Pad → gra": "Pad → game",
    "średnia · {stats} ms · {n} z ostatnich {keep} naciśnięć": "average · {stats} ms · {n} of the last {keep} presses",
    "Tylko przyciski, D-pad i spusty (wciśnięcie / puszczenie) - bez gałek i żyroskopu.":
        "Buttons, D-pad and triggers only (press / release) - no sticks or gyro.",
    "Wyzeruj pomiar przycisk → gra": "Reset the button → game measurement",
    "Wyzeruj": "Reset",
    # ---------- trigger effects ----------
    "EFEKT SPUSTU": "TRIGGER EFFECT",
    "Efekt": "Effect",
    "Jak w profilu pada": "As in the pad profile",
    "W tej grze spust działa tak, jak ustawiono w profilu domyślnym pada.":
        "In this game the trigger works as set in the pad's default profile.",
    "Wyłączony": "Off",
    "Spust bez efektu.": "Trigger without an effect.",
    "Opór": "Resistance",
    "Stały opór od wybranego miejsca skoku, np. gaz i hamulec w wyścigach.":
        "Constant resistance from the chosen point of travel, e.g. throttle and brake in racing games.",
    "Klik": "Click",
    "Opór narasta do wybranego punktu i puszcza z kliknięciem - jak spust broni.":
        "Resistance builds up to the chosen point and releases with a click - like a gun trigger.",
    "Drgania": "Vibration",
    "Spust drga stale od wybranego miejsca skoku.": "The trigger vibrates constantly from the chosen point of travel.",
    "Od (skok spustu)": "From (trigger travel)",
    "Punkt kliku (skok spustu)": "Click point (trigger travel)",
    "Siła": "Strength",
    "Siła drgań": "Vibration strength",
    "Częstotliwość drgań": "Vibration frequency",
    "Gra przez DS4 nie ustawi efektów DualSense, więc robi to nadajnik. W profilu gry „Jak w profilu pada” bierze "
    "ustawienie z profilu domyślnego.":
        "A game talking to a DS4 can't set DualSense effects, so the sender does. In a game profile "
        "“As in the pad profile” takes the setting from the default profile.",
    "Efekty spustów są tylko dla pada master (Ustawienia -> Master).":
        "Trigger effects are for the master pad only (Settings -> Master).",
    "Efekty spustów (opór, klik, wibracja)": "Trigger effects (resistance, click, vibration)",
    "Klik {b}: w {pos}%, siła {force}/8": "Click {b}: at {pos}%, strength {force}/8",
    "Wibracja {b}: od {start}%, siła {amp}/8, {freq} Hz": "Vibration {b}: from {start}%, strength {amp}/8, {freq} Hz",
    "Efekt {b}: wyłączony": "Effect {b}: off",
    "klik {n}": "click {n}",
    "drgania {n}": "vibr {n}",
    "bez efektu": "no effect",
    "Opór {b}: od {start}%, siła {force}/8": "Resistance {b}: from {start}%, strength {force}/8",
    "opór {n}": "resist {n}",
    "ZAAWANSOWANE: REAKCJA SPUSTU": "ADVANCED: TRIGGER RESPONSE",
    "ZAAWANSOWANE: REAKCJA GAŁKI": "ADVANCED: STICK RESPONSE",
    "Usuń wszystkie": "Remove all",
    "Usunąć wszystkie?": "Remove all?",
    # ---------- settings backups ----------
    "{pad}: {exe} ustawia efekty spustów - pominięte (efekty spustów tylko dla pada master)":
        "{pad}: {exe} sets trigger effects - ignored (trigger effects are master pad only)",
    "{pad}: {exe} ustawia efekty spustów - idą do pada (spust z efektem w profilu zostaje z profilu)":
        "{pad}: {exe} sets trigger effects - passed to the pad (a trigger with an effect in the profile keeps the profile's)",
    "Nie ma jeszcze żadnej kopii.": "No backups yet.",
    "Przywróć": "Restore",
    "Przywrócić?": "Restore?",
    "Nie udało się zrobić kopii: {err}": "Could not create a backup: {err}",
    "✓ Kopia zapisana.": "✓ Backup saved.",
    "Nie ma jeszcze plików ustawień do skopiowania.": "There are no settings files to back up yet.",
    "przed aktualizacją": "before update",
    "przed przywróceniem kopii": "before restoring a backup",
    "zrobiona ręcznie": "made manually",
    "Nie ma takiej kopii": "No such backup",
    "Kopia jest pusta": "The backup is empty",
    "Nie udało się przywrócić kopii: {err}": "Could not restore the backup: {err}",
    "Przywrócono kopię z {when} - receiver uruchomi się od nowa": "Restored the backup from {when} - the receiver will restart",
    "kopia ustawień zapisana": "settings backed up",
    "brak ustawień do skopiowania": "no settings to back up",
    "kopia ustawień nieudana: {err}": "settings backup failed: {err}",
    # ---------- event log ----------
    "Dziennik zdarzeń": "Event log",
    "DZIENNIK ZDARZEŃ": "EVENT LOG",
    "Schowaj dziennik zdarzeń": "Hide the event log",
    "Połączenia padów, master, tryb konsoli, błędy, aktualizacje": "Pad connections, master, console mode, errors, updates",
    "Wszystko": "Everything",
    "Ostrzeżenia": "Warnings",
    "Błędy": "Errors",
    "Wszystkie wpisy": "All entries",
    "Ostrzeżenia i błędy": "Warnings and errors",
    "Tylko błędy": "Errors only",
    " linii": " lines",
    "Limit linii w panelu (starsze znikają)": "Line limit in the panel (older lines disappear)",
    "Kopiuj": "Copy",
    "Kopiuj widoczne wpisy do schowka": "Copy the visible entries to the clipboard",
    "Wyczyść": "Clear",
    "Wyczyścić?": "Clear?",
    "Wyczyść dziennik": "Clear the log",
    "Zdarzenia z nadajnika: włączone": "Sender events: on",
    "Zdarzenia z nadajnika: wyłączone": "Sender events: off",
    "połączenia padów z nadajnikiem, Wake-on-LAN, błędy nadajnika": "pad connections to the sender, Wake-on-LAN, sender errors",
    "{pad} połączony": "{pad} connected",
    "{pad} rozłączony": "{pad} disconnected",
    "{pad}: pad {id}": "{pad}: pad {id}",
    "{pad}: brak sygnału przez {s} s - odłączony": "{pad}: no signal for {s} s - unplugged",
    "{pad}: przerwa w sygnale ponad {s} s": "{pad}: signal gap over {s} s",
    "{pad}: niska bateria ({pct}%)": "{pad}: low battery ({pct}%)",
    "{pad}: akcja mastera {action} nieudana: {err}": "{pad}: master action {action} failed: {err}",
    "Autostart ustawiony na uprawnienia administratora (HIDMaestro)": "Autostart set to administrator rights (HIDMaestro)",
    "Autostart wskazywał na receiver, którego nie ma pod zapisaną ścieżką (np. folder przeniesiono) - teraz uruchamia ten":
        "Autostart pointed to a receiver that is not at the stored path (e.g. the folder was moved) - it starts this one now",
    "Autostart nadal ma uprawnienia administratora - nie udało się ich odebrać: {err}":
        "Autostart still has administrator rights - taking them away failed: {err}",
    "Pady": "Pads",
    "HIDMaestro: sprawdzanie / pobieranie…": "HIDMaestro: checking / downloading…",
    "HIDMaestro {v} pobrany": "HIDMaestro {v} downloaded",
    " (przypięta wersja: {v})": " (pinned version: {v})",
    "Pobieranie HIDMaestro: {err}": "HIDMaestro download: {err}",
    "automatycznie": "automatic",
    " (od ostatniego zgłoszenia jeszcze: {n})": " (and {n} more since the last report)",
    "Receiver działa jako administrator, ale bez -E -s: Python wczytał pakiety z profilu użytkownika i zmienne PYTHON*, "
    "które może zmienić każdy program. Uruchom go ponownie przyciskiem w oknie albo z autostartu (te dodają -E -s same).":
        "The receiver runs as administrator but without -E -s: Python loaded packages from the user profile and PYTHON* "
        "variables, which any program can change. Restart it with the button in the window or from autostart (those add "
        "-E -s themselves).",
    "Skopiowano: {cmd} - wklej w zwykłym terminalu (bez administratora), potem „Sprawdź teraz”.":
        "Copied: {cmd} - paste it into an ordinary terminal (not as administrator), then \"Check now\".",
    "Brakuje .NET 10 - HIDMaestro go wymaga. Zainstaluj go poleceniem (przycisk niżej) albo ze strony {url}.":
        ".NET 10 is missing - HIDMaestro needs it. Install it with the command (button below) or from {url}.",
    "HIDMaestro {v} pobrany - zadziała po restarcie receivera": "HIDMaestro {v} downloaded - takes effect after a receiver restart",
    "Uruchom ponownie, by użyć HIDMaestro {v}": "Restart to use HIDMaestro {v}",
    "Wersje HIDMaestro, które nie zadziałały: {v}": "HIDMaestro versions that did not work: {v}",
    "Instalowanie zależności (pip)…": "Installing dependencies (pip)…",
    "✓ Zależności zainstalowane - wirtualne pady powstają teraz": "✓ Dependencies installed - virtual pads are being created now",
    "Sprawdź teraz": "Check now",
    "Pad zastępczy tylko gdy pad 1 nie dołączy w ~1 s": "Placeholder pad only if pad 1 does not join within ~1 s",
    "Czekaj do 6 s na pad 1 (bez pada zastępczego)": "Wait up to 6 s for pad 1 (no placeholder pad)",
    "Receiver działa bez uprawnień administratora - HIDMaestro nie utworzy padów.":
        "The receiver runs without administrator rights - HIDMaestro cannot create pads.",
    "Nadajnik online ({ip})": "Sender online ({ip})",
    "Nadajnik offline - brak pakietów od {s} s": "Sender offline - no packets for {s} s",
    "Komputer nie ma jeszcze adresu {ip} (in_bind) - pady ruszą, gdy się pojawi":
        "This PC does not have the address {ip} (in_bind) yet - the pads start once it appears",
    "Adres {ip} (in_bind) jest dostępny - receiver odbiera pady": "The address {ip} (in_bind) is there - the receiver takes pads",
    "Serwer DSU nie działa: port {port} zajęty albo brak adresu {ip} - pady działają, receiver próbuje dalej":
        "The DSU server is not running: port {port} is taken or the address {ip} is missing - the pads work, the receiver keeps trying",
    "Serwer DSU działa (port {port})": "The DSU server is running (port {port})",
    "Błąd obsługi pakietu: {err}": "Packet handling error: {err}",
    "Master: {pad}": "Master: {pad}",
    "{pad}: {feature} - tylko pad master (Ustawienia → Master)": "{pad}: {feature} - master pad only (Settings → Master)",
    "{pad}: {feature} - wymaga sparowania z nadajnikiem": "{pad}: {feature} - needs pairing with the sender",
    "Przejęcie mastera (PS + R3)": "Taking the master over (PS + R3)",
    "brak": "none",
    "Tryb konsoli: {what} - błąd: {err}": "Console mode: {what} - error: {err}",
    "Tryb konsoli: przełączenie pominięte - na pierwszym planie {exe}": "Console mode: switch skipped - {exe} in the foreground",
    "Klawiatura ekranowa: brak UI Automation ({err}) - klawiatura wyłączona":
        "On-screen keyboard: UI Automation unavailable ({err}) - keyboard off",
    "Dostępna aktualizacja - nowych zmian: {n}": "Update available - new changes: {n}",
    "Aktualizacja: {text}": "Update: {text}",
    "Nadajnik uruchomiony (wersja {arg})": "Sender started (version {arg})",
    "Pad {n} połączony z nadajnikiem ({arg})": "Pad {n} connected to the sender ({arg})",
    "Pad {n} rozłączony od nadajnika": "Pad {n} disconnected from the sender",
    "Pad {n} wyłączony przez nadajnik ({arg})": "Pad {n} switched off by the sender ({arg})",
    "Wysłano Wake-on-LAN do {arg} (pad {n})": "Wake-on-LAN sent to {arg} (pad {n})",
    "Wake-on-LAN nieudany: {arg}": "Wake-on-LAN failed: {arg}",
    "Nadajnik stracił kontakt z receiverem": "The sender lost contact with the receiver",
    "Sieć na nadajniku niedostępna": "Network on the sender unavailable",
    "Błąd nadajnika: {arg}": "Sender error: {arg}",
    "Pad {arg} pominięty - wszystkie sloty nadajnika zajęte (max_pads w sender.toml)":
        "Pad {arg} ignored - all sender slots are taken (max_pads in sender.toml)",
    "Zdarzenie nadajnika {code}: {arg}": "Sender event {code}: {arg}",
    # ---------- lightbar ----------
    "Lightbar": "Lightbar",
    "Aktualizacja nie odpowiada (git) - spróbuj ponownie albo uruchom update.bat":
        "The update isn't responding (git) - try again or run update.bat",
    "{pad}: gra ustawiła kolor lightbara {hex} - ma pierwszeństwo przed kolorem z ustawień "
    "(Ustawienia → Lightbar → „Gra może zmienić kolor”)":
        "{pad}: the game set the lightbar colour {hex} - it takes priority over the colour from "
        "settings (Settings → Lightbar → \"A game can change the colour\")",
    "{pad}: program na PC ustawił kolor lightbara {hex} - poza grą świeci kolor z ustawień, w grze ten":
        "{pad}: a program on the PC set the lightbar colour {hex} - outside a game the colour from settings shows, in a "
        "game this one",
    "{pad}: program na PC ustawił kolor lightbara {hex} - pominięty (zawsze kolor z ustawień)":
        "{pad}: a program on the PC set the lightbar colour {hex} - ignored (always the colour from settings)",
    "Pad": "Pad",
    "Kolor": "Colour",
    "Stały kolor": "Solid colour",
    "Kolor wg stanu baterii": "Colour by battery level",
    "Kolor lightbara": "Lightbar colour",
    # ---------- Wake-on-LAN ----------
    "Wake-on-LAN": "Wake-on-LAN",
    "Zły adres MAC - wpisz np. aa:bb:cc:dd:ee:ff albo zostaw puste.":
        "Invalid MAC address - enter e.g. aa:bb:cc:dd:ee:ff or leave it empty.",
    "Zły adres broadcast - wpisz np. 192.168.1.255 albo zostaw puste.":
        "Invalid broadcast address - enter e.g. 192.168.1.255 or leave it empty.",
    # ---------- Test view ----------
    "Test": "Test",
    "Po zmianach = to, co dostaje gra po remapowaniu. Wejście = to, co robi sam pad. Test = przyciski, spusty, gałki, "
    "touchpad i ruch na żywo, dryf gałek, kalibracja żyroskopu.":
        "Remapped = what the game gets after remapping. Input = what the pad itself does. Test = buttons, triggers, "
        "sticks, touchpad and motion live, stick drift, gyro calibration.",
    "Naciskaj przyciski, ruszaj gałkami, dotykaj touchpada - wszystko widać na żywo.":
        "Press buttons, move the sticks, touch the touchpad - everything shows live.",
    "Przytrzymaj ○, aby wyjść z testu.": "Hold ○ to leave the test.",
    "Blokuj wyjście do gry": "Block output to games",
    "Blokada wyjścia do gry": "Output to games blocked",
    "Na czas testu gra dostaje puszczone przyciski i gałki w środku tego pada; skróty pada, gyro-mysz i tryb konsoli "
    "też nie reagują. Touchpad jako mysz dalej steruje oknem (przycisk „Testuj touchpad” przechwytuje go na chwilę). "
    "Działa tylko przy aktywnym oknie - po przejściu do gry albo wyjściu z testu pad od razu do niej wraca.":
        "During the test, games get this pad with released buttons and centred sticks; pad shortcuts, gyro mouse "
        "and console mode don't react either. The touchpad mouse still operates the window (the \"Test touchpad\" "
        "button captures it for a moment). Only while this window is active - switching to the game or leaving the "
        "test gives the pad back right away.",
    "Testuj touchpad": "Test touchpad",
    "Zakończ test touchpada ({s} s)": "End touchpad test ({s} s)",
    "Touchpad steruje teraz kursorem. Po kliknięciu kursor stanie, a palce i klik pokażą się na rysunku pada.":
        "The touchpad moves the cursor now. After you click, the cursor stands and the fingers and the click show on "
        "the pad drawing.",
    "Kursor stoi - dotykaj touchpada, palce i klik widać na rysunku pada. Koniec: przycisk PS na padzie, {s} s bez "
    "dotyku albo ten przycisk (myszą).":
        "The cursor stands - touch the touchpad, the fingers and the click show on the pad drawing. To finish: the PS "
        "button on the pad, {s} s without a touch, or this button (with a mouse).",
    "BLOKADA": "OUTPUT LOCK",
    "Akcelerometr": "Accelerometer",
    "Dryf gałek": "Stick drift",
    "Skala pierwiastkowa: małe odchyłki są powiększone. Kropkowane okręgi: 5% i 25% wychylenia; niebieski: strefa "
    "martwa z korekcji dryfu; żółty: szczyt ostatniego pomiaru; zielony: zasięg z trybu dostępności.":
        "Square-root scale: small deviations are magnified. Dotted circles: 5% and 25% deflection; blue: deadzone from "
        "the drift correction; yellow: peak of the last measurement; green: range from the accessibility mode.",
    "Tryb dostępności tego pada": "Accessibility mode for this pad",
    "Zasięg, strefa martwa, krzywa i tłumienie drżenia gałek tego pada - działa od razu we wszystkich jego profilach "
    "(także profilach gier). Po wyłączeniu ustawienia zostają zapisane.":
        "Range, deadzone, curve and tremor damping of this pad's sticks - applies at once in all its profiles (game "
        "profiles too). The settings stay saved when it is switched off.",
    "Gałka": "Stick",
    "Obie gałki": "Both sticks",
    "Zasięg - przy tylu % wychylenia gra dostaje pełne": "Range - the game gets full deflection at this % of the travel",
    "Krzywa odpowiedzi (poniżej 1× małe ruchy mocniejsze)": "Response curve (below 1× small movements are stronger)",
    "Tłumienie drżenia": "Tremor damping",
    "Ruch gałki mniejszy niż ten próg (od ostatniej wartości) jest ignorowany - bez opóźnienia, ale też bez wygładzania "
    "dużych ruchów.":
        "A stick movement smaller than this threshold (from the last value) is ignored - no added delay, but large "
        "movements are not smoothed either.",
    "Przywróć zalecane": "Restore recommended",
    "Wraca do wartości z ostatniego kreatora (dla tej gałki).": "Goes back to the values from the last wizard run (for this stick).",
    "Usuwa ustawienia trybu dostępności tego pada": "Removes this pad's accessibility settings",
    "Ustawienia trybu dostępności usunięte": "Accessibility settings removed",
    "Kreator mierzy dryf w spoczynku, a potem zasięg: obracaj gałką dookoła, tak daleko, jak jest wygodnie. Wyniki "
    "trafiają do suwaków - możesz je dalej zmieniać.":
        "The wizard measures drift at rest, then the reach: circle the stick as far as is comfortable. The results go "
        "into the sliders - you can still change them.",
    "Gałki do kalibracji": "Sticks to calibrate",
    "Dostosuj do ręki": "Adjust to the hand",
    "Przerwij": "Stop",
    "Puść gałki i odłóż pad - mierzę dryf…": "Let go of the sticks and put the pad down - measuring drift…",
    "Przygotuj się: za chwilę obracaj gałką dookoła ({s}).": "Get ready: in a moment circle the stick around ({s}).",
    "Obracaj gałką dookoła, tak daleko jak wygodnie ({s})…": "Circle the stick around, as far as is comfortable ({s})…",
    "Gałka się ruszała - puść obie gałki i zacznij jeszcze raz.": "A stick was moving - let go of both sticks and start again.",
    "{s}: nie widzę pełnego koła - obróć gałką dookoła, w każdą stronę.":
        "{s}: I do not see a full circle - turn the stick all the way around, in every direction.",
    "{s}: gałka prawie się nie ruszała - spróbuj jeszcze raz.": "{s}: the stick hardly moved - try again.",
    "Gotowe - tryb dostępności włączony.": "Done - accessibility mode is on.",
    "{s}: zasięg {o}, strefa martwa {d}": "{s}: range {o}, deadzone {d}",
    "SELF-TEST PADA": "PAD SELF-TEST",
    "Okno pomiaru opóźnienia:": "Latency measurement window:",
    "Uruchom self-test": "Run self-test",
    "Przerwij self-test": "Stop self-test",
    "Kopiuj raport": "Copy report",
    "{n} próbek": "{n} samples",
    "Nie udało się zapisać raportu ({err}) - można go skopiować.": "Could not save the report ({err}) - you can still copy it.",
    "Metadane: wersje, pad, wirtualny pad": "Metadata: versions, pad, virtual pad",
    "Sieć i Bluetooth w spoczynku - nie dotykaj pada": "Network and Bluetooth at rest - do not touch the pad",
    "Opóźnienie - naciskaj przyciski i ruszaj gałkami": "Latency - press buttons and move the sticks",
    "Wibracje: impulsy, zatrzymanie, brak odświeżeń": "Vibration: pulses, stopping, no refreshes",
    "Strumień haptyki i głośnika (ścieżka, nie dźwięk)": "Haptics and speaker stream (the path, not the sound)",
    "Procesor i zapisy nadajnika": "Sender processor and writes",
    "Mikrofon (nieobsługiwany)": "Microphone (not supported)",
    "Wyjście do gry nie jest zablokowane - self-test działa w aktywnym oknie, w widoku Test.":
        "The output to the game is not blocked - the self-test runs in the active window, in the Test view.",
    "Mierzę…": "Measuring…",
    "Zapisuje proponowaną strefę martwą jako korekcję dryfu tego pada - działa od razu we wszystkich jego profilach "
    "(także profilach gier).":
        "Saves the proposed deadzone as this pad's drift correction - it works right away in all of its profiles "
        "(game profiles too).",
    "Zastosowano: L {l}, R {r}": "Applied: L {l}, R {r}",
    "Korekcja dryfu usunięta": "Drift correction removed",
    "Usuwa korekcję dryfu tego pada": "Removes this pad's drift correction",
    "Korekcja dryfu: L {l} · R {r}": "Drift correction: L {l} · R {r}",
    "Bez korekcji dryfu - strefa martwa tylko z profilu.": "No drift correction - deadzone from the profile only.",
    "Brak próbek - pad niepodłączony?": "No samples - is the pad disconnected?",
    "Gałka się ruszała - puść obie gałki i zmierz jeszcze raz.": "A stick was moving - let go of both sticks and measure again.",
    "Lewa": "Left",
    "Prawa": "Right",
    "{s}: dryf {peak} → strefa martwa {dz}": "{s}: drift {peak} → deadzone {dz}",
    "Kalibracja żyroskopu": "Gyro calibration",
    "Kalibruj żyroskop": "Calibrate gyro",
    "Nadajnik liczy offset żyroskopu i zapisuje go u siebie dla tego pada - po restarcie nie trzeba już kalibrować "
    "przy starcie.":
        "The sender measures the gyro offset and saves it itself for this pad - after a restart there's no need "
        "to calibrate at startup any more.",
    "Kalibruję - nie ruszaj pada…": "Calibrating - don't move the pad…",
    "Skalibrowano i zapisano w nadajniku.": "Calibrated and saved in the sender.",
    "Skalibrowano (pad bez MAC - bez zapisu, do restartu nadajnika).":
        "Calibrated (pad without a MAC - not saved, until the sender restarts).",
    "Pad się ruszał - połóż go nieruchomo i spróbuj jeszcze raz.": "The pad was moving - put it down still and try again.",
    "Brak danych z czujnika ruchu pada.": "No data from the pad's motion sensor.",
    "Brak odpowiedzi nadajnika.": "No reply from the sender.",
    "Pad niepodłączony.": "Pad not connected.",
    "Zapisana kalibracja z {date}.": "Saved calibration from {date}.",
    "Brak zapisanej kalibracji - nadajnik kalibruje pad przy starcie (pad musi wtedy leżeć).":
        "No saved calibration - the sender calibrates the pad at startup (it must lie still then).",
    "Offset teraz [°/s]: {v}": "Current offset [°/s]: {v}",
    "{pad}: żyroskop skalibrowany": "{pad}: gyro calibrated",
    "{pad}: kalibracja żyroskopu przerwana - pad się ruszał": "{pad}: gyro calibration aborted - the pad was moving",
    # ---------- Test view: leaving the pad ----------
    "{pad}: wyjście z widoku Test (Options + Create)": "{pad}: left the Test view (Options + Create)",
    "Wyjście z widoku Test z pada (Options + Create)": "Left the Test view from the pad (Options + Create)",
    # ---------- the sender's Bluetooth (rx_bt, the panel in the window) ----------
    "Bluetooth nadajnika: brak danych (nadajnik offline albo starsza wersja - Aktualizuj)":
        "Sender Bluetooth: no data (sender offline or an older version - Update)",
    "Bluetooth nadajnika: brak danych od {s} s": "Sender Bluetooth: no data for {s} s",
    "Bluetooth nadajnika: {state}": "Sender Bluetooth: {state}",
    "połączone: {n}": "connected: {n}",
    "skanowanie {s} s": "scanning {s} s",
    "włączony": "on",
    "zablokowany (rfkill)": "blocked (rfkill)",
    "brak adaptera": "no adapter",
    "usługa bluetooth nie działa": "bluetooth service not running",
    "brak uprawnień (nadajnik musi działać jako root)": "no permission (the sender must run as root)",
    "brak busctl (systemd) na nadajniku": "no busctl (systemd) on the sender",
    "błąd odczytu stanu": "cannot read the state",
    "Parowanie": "Pairing",
    "Łączenie": "Connecting",
    "Rozłączanie": "Disconnecting",
    "Usuwanie": "Removing",
    "Zasilanie Bluetooth": "Bluetooth power",
    "Zmiana kontrolera": "Controller change",
    "dongle USB": "USB dongle",
    "Kontroler Bluetooth": "Bluetooth controller",
    "Auto": "Auto",
    "Ręcznie": "Manual",
    "Wybrany": "Selected",
    "Zawsze kontroler wybrany przyciskiem Użyj (gdy go nie ma - jak Auto)":
        "Always the controller chosen with Use (if it is missing - like Auto)",
    "wewnętrzny USB": "internal USB",
    "wbudowany": "built-in",
    "Użyj": "Use",
    "używany": "in use",
    "wybrany": "selected",
    "Najlepszy kontroler: dongle USB przed wbudowanym (zwykle mniejsze opóźnienie), pozostałe wyłączone":
        "Best controller: USB dongle before built-in (usually lower latency), the others off",
    "Nadajnik nie zmienia kontrolerów - ustawiasz je sam (rfkill, bluetoothctl)":
        "The sender leaves controllers alone - set them yourself (rfkill, bluetoothctl)",
    "Dongle Bluetooth USB zwykle zmniejsza opóźnienie padów": "A USB Bluetooth dongle usually lowers pad latency",
    "Po zmianie kontrolera sparuj pady ponownie (każdy ma własny adres)":
        "After switching controllers pair the pads again (each has its own address)",
    "Skanowanie": "Scanning",
    "Operacja": "Operation",
    "sparowano i połączono": "paired and connected",
    "połączono": "connected",
    "rozłączono": "disconnected",
    "usunięto z nadajnika": "removed from the sender",
    "gotowe": "done",
    "rozpoczęte": "started",
    "nie udało się": "failed",
    "brak odpowiedzi urządzenia": "no answer from the device",
    "nadajnik nie widzi urządzenia - uruchom skanowanie": "the sender can't see the device - start scanning",
    "parowanie odrzucone - włącz tryb parowania na padzie": "pairing rejected - put the pad in pairing mode",
    "brak uprawnień": "no permission",
    "Bluetooth nadajnika wyłączony": "the sender's Bluetooth is off",
    "trwa inna operacja - spróbuj za chwilę": "another operation is running - try again in a moment",
    "wymaga sparowania z nadajnikiem": "needs pairing with the sender",
    "przytrzymaj Create + Options na połączonym padzie i spróbuj ponownie (albo sparuj z nadajnikiem)":
        "hold Create + Options on a connected pad and try again (or pair with the sender)",
    "BLUETOOTH NADAJNIKA": "SENDER BLUETOOTH",
    "Bluetooth nadajnika": "Sender Bluetooth",
    "Wybór kontrolera Bluetooth jest niedostępny (brak danych z nadajnika albo starsza wersja)":
        "Bluetooth controller choice is unavailable (no data from the sender, or an older version)",
    "Brak urządzeń - uruchom skanowanie i włącz tryb parowania na padzie.":
        "No devices - start scanning and put the pad in pairing mode.",
    "Kliknij: skanowanie, parowanie i łączenie padów z nadajnikiem": "Click: scan, pair and connect pads with the sender",
    "Lista niedostępna - Bluetooth nadajnika nie działa albo nadajnik jest offline.":
        "List unavailable - the sender's Bluetooth isn't working or the sender is offline.",
    "Połącz": "Connect",
    "Rozłącz": "Disconnect",
    "Sparuj": "Pair",
    "Skanuj ({s} s)": "Scan ({s} s)",
    "Zatrzymaj skanowanie ({s} s)": "Stop scanning ({s} s)",
    "Sygnał widać w trakcie skanowania": "Signal strength is shown while scanning",
    "Tryb parowania DualSense: przytrzymaj Create + PS, aż lightbar zacznie szybko migać. Skan zabiera radio "
    "połączonym padom - kończy się sam po {s} s.":
        "DualSense pairing mode: hold Create + PS until the light bar blinks fast. Scanning takes radio time from "
        "connected pads - it stops by itself after {s} s.",
    "Usuwa parowanie z nadajnika (np. pad sparowany potem z konsolą trzeba sparować od nowa)":
        "Removes the pairing from the sender (e.g. a pad later paired with a console must be paired again)",
    "Włącz Bluetooth": "Turn Bluetooth on",
    "Tryb kontrolera": "Controller mode",
    "Zamknij": "Close",
    "Zamknij panel (Esc, ○ na padzie)": "Close the panel (Esc, ○ on the pad)",
    "Zapomnij": "Forget",
    "Zapomnieć?": "Forget?",
    "{cross} przełącza nadajnik na ten kontroler.": "{cross} switches the sender to this controller.",
    "nowy": "new",
    "połączony": "connected",
    "sparowany": "paired",
    # ---------- pad shortcuts panel ----------
    '2 palce': '2 fingers',
    'Brak przypisanych akcji (Ustawienia → Master).': 'No actions assigned (Settings → Master).',
    'Minimalizuj grę / wróć do gry (tylko w trybie konsoli)': 'Minimise the game / return to it (console mode only)',
    'To samo na padach bez touchpada (Xbox, Switch)': 'The same on pads without a touchpad (Xbox, Switch)',
    'Obudź komputer (gdy jest wyłączony i receiver nie odpowiada)': 'Wake the PC (when it is off and the receiver does not answer)',
    'Czułość myszy touchpada +15 %': 'Touchpad mouse sensitivity +15 %',
    'Czułość myszy touchpada −15 %': 'Touchpad mouse sensitivity −15 %',
    'Przełączanie trybu działa tylko na pulpicie, w Steam i launcherach (lista w Ustawieniach), nie w grze.':
        'Switching the mode works only on the desktop, in Steam and launchers (list in Settings), not in a game.',
    'Korona = tylko pad master (Ustawienia → Master).': 'Crown = master pad only (Settings → Master).',
    'Krótko: PS dla gry i Steam (po puszczeniu)': 'Short: PS for the game and Steam (on release)',
    'Mysz: lewy przycisk': 'Mouse: left button',
    'Mysz: lewy przycisk (fizyczny klik; 2 palce = prawy)': 'Mouse: left button (physical click; 2 fingers = right)',
    'Mysz: prawy przycisk (stuknięcie dwoma palcami)': 'Mouse: right button (two-finger tap)',
    'Mysz: przewijanie (ruch dwoma palcami)': 'Mouse: scrolling (two-finger move)',
    'Następny profil pada': 'Next pad profile',
    'PS dla gry i Steam (od razu)': 'PS for the game and Steam (immediately)',
    'Poprzedni / następny pad': 'Previous / next pad',
    'Poprzedni profil pada': 'Previous pad profile',
    'Poruszanie się, suwaki, zakładki': 'Move around, sliders, tabs',
    'Przełącz: mysz ↔ dotyk DS4 (klik touchpada)': 'Toggle: mouse ↔ DS4 touch (touchpad click)',
    'SKRÓTY PADA': 'PAD SHORTCUTS',
    'Skróty pada': 'Pad shortcuts',
    'Skróty z PS': 'PS shortcuts',
    'Skróty z PS są wyłączone (ps_modifier = false).': 'PS shortcuts are off (ps_modifier = false).',
    'Ten pad zostaje masterem, gdy master nie jest połączony (mignie na złoto)':
        'This pad becomes the master while the master is not connected (flashes gold)',
    'Touchpad': 'Touchpad',
    'Tryb TV (okno na pełnym ekranie i aktywne)': 'TV mode (window fullscreen and active)',
    'Tylko pad master': 'Master pad only',
    'W widoku Test pozostałe skróty nie działają.': 'In the Test view the other shortcuts are off.',
    'Widok Test': 'Test view',
    'Wstecz: zamknij panel, Ustawienia, wyjdź z pełnego ekranu': 'Back: close the panel, Settings, leave fullscreen',
    'Wszystkie skróty działają na każdym podłączonym padzie.': 'All shortcuts work on every connected pad.',
    'Wszystkie skróty pada w tym receiverze': 'All pad shortcuts of this receiver',
    'Wybór / kliknięcie': 'Select / click',
    'Wyjście awaryjne z testu (pad master; działa też przy schowanym oknie)':
        'Emergency exit from the test (master pad; works with the window hidden too)',
    'Wyjście z testu w trybie TV (testowany pad)': 'Leave the test in TV mode (pad under test)',
    'Włącz / wyłącz: ekran i dźwięk na TV (dwa naciśnięcia w {ms} ms)': 'On / off: screen and sound on the TV (two presses within {ms} ms)',
    'klik': 'click',
    'stuknięcie': 'tap',
    'Xbox Game Bar (Win+G)': 'Xbox Game Bar (Win+G)',
    'Steam Big Picture': 'Steam Big Picture',
    'Zrzut ekranu (Obrazy\\Zrzuty ekranu)': 'Screenshot (Pictures\\Screenshots)',
    'Zrzut ekranu przez Game Bar': 'Screenshot via Game Bar',
    # ---------- autostart, console mode at startup ----------
    "Autostart przeniesiony do Harmonogramu zadań - receiver startuje zaraz po zalogowaniu":
        "Autostart moved to Task Scheduler - the receiver starts right after logon",
    "Receiver uruchomiony {s} s po starcie Windows": "Receiver started {s} s after Windows start",
    "Receiver uruchomiony {s} s po zalogowaniu do Windows": "Receiver started {s} s after Windows logon",
    "Tryb konsoli czeka - na pierwszym planie {exe} (dodaj go do listy programów w Ustawieniach, jeśli to nie gra)":
        "Console mode waits - {exe} is in the foreground (add it to the program list in Settings if it is not a game)",
    "połączono pad master (pad {n}), po {s} s czekania": "master pad connected (pad {n}), after waiting {s} s",
    "Tryb konsoli: auto-włączenie pominięte - restart receivera przy wyłączonym trybie":
        "Console mode: auto-on skipped - receiver restarted with console mode off",
    "Tryb konsoli: błąd - {err}": "Console mode: error - {err}",
    # the "Przechył" (tilt) card (rx_qt_gstick)
    "PRZECHYŁ: PODSTAWOWE": "TILT: BASICS",
    "PRZECHYŁ: ZAKRES I FILTR": "TILT: RANGE AND FILTER",
    "PRZECHYŁ: AUTOMATYKA": "TILT: AUTOMATION",
    "PRZECHYŁ: SYGNAŁ ZWROTNY": "TILT: FEEDBACK",
    "PRZECHYŁ - PODGLĄD": "TILT - PREVIEW",
    "Przechyl pada: przód w dół = gałka w górę, na bok = gałka w bok. Gałka na rysunku pada porusza się razem z nim.":
        "Tilt the pad: front down = stick up, sideways = stick sideways. The stick in the pad drawing moves with it.",
    "Włącz (dla tego pada)": "Enable (for this pad)",
    "Zastępuje wejście pada": "Replaces pad input",
    "Aktywne (sprzęgło)": "Active (clutch)",
    "Brak": "None",
    "Przycisk na skraju zakresu": "Button at full tilt",
    "Krzywa odpowiedzi": "Response curve",
    "Odwróć pitch": "Invert pitch",
    "Odwróć roll": "Invert roll",
    "Martwa strefa": "Deadzone",
    "Maksymalne wychylenie": "Max outer zone",
    "Wygładzanie": "Smoothing",
    "Czułość pionu względem poziomu": "Vertical vs horizontal sensitivity",
    "Uśpienie po bezruchu (0 = wyłączone)": "Auto-sleep when still (0 = off)",
    "Najmniejsza wysyłana zmiana": "Smallest change sent",
    "Przycisk od tylu % zasięgu": "Button from this % of range",
    "Zeruj po zmianie okna": "Zero on window change",
    "Zeruje gałkę, gdy na pierwszym planie zmieni się program": "Zeroes the stick when the foreground program changes",
    "Ustaw środek": "Set center",
    "Bieżące położenie pada staje się środkiem (0, 0) - trzymaj pada nieruchomo":
        "The current pad position becomes the center (0, 0) - hold the pad still",
    "Zeruj środek": "Reset center",
    "Raw: pitch {p:+.1f}°  roll {r:+.1f}°\nFiltered output: X {x:+.0f}%  Y {y:+.0f}%{s}":
        "Raw: pitch {p:+.1f}°  roll {r:+.1f}°\nFiltered output: X {x:+.0f}%  Y {y:+.0f}%{s}",
    "D-pad": "D-pad",
    "Brak (tylko podgląd)": "None (preview only)",
    "Liniowa": "Linear",
    "Wykładnicza (sześcienna)": "Exponential (cubic)",
    "Agresywna": "Aggressive",
    "Czeka na sprzęgło": "Waiting for the clutch",
    "Ustaw pada blisko środka": "Bring the pad close to center",
    "Uśpione (pad nieruchomy)": "Asleep (pad still)",
    "Kalibracja...": "Calibrating...",
    "● Steruje": "● Driving",
    "Wibracja i kolor": "Rumble and colour",
    "Sygnał przy skraju zakresu i powrocie do środka": "Signal at full tilt and when back in the center",
    "Środek ustawiony.": "Center set.",
    "Kalibracja nie wyszła - trzymaj pada nieruchomo przez chwilę.": "Calibration failed - hold the pad still for a moment.",
    "CELOWANIE - PODGLĄD": "AIMING - PREVIEW",
    "Obrót: poziomo {x:+.0f}°/s  pionowo {y:+.0f}°/s": "Rotation: horizontal {x:+.0f}°/s  vertical {y:+.0f}°/s",
    "Prawa gałka (wyjście): X {x:+.0f}%  Y {y:+.0f}%": "Right stick (output): X {x:+.0f}%  Y {y:+.0f}%",
    "Kursor: {x:+.0f} / {y:+.0f} px/s": "Cursor: {x:+.0f} / {y:+.0f} px/s",
    "Ustawione przez {source} - tutaj nie da się tego zmienić.": "Set by {source} - it cannot be changed here.",
    "Więcej niż 4 pady Xbox: gry XInput mogą nie widzieć któregoś z nich.":
        "More than 4 Xbox pads: XInput games may not see one of them.",
    "Ponad 4 pady Xbox - gra może go nie widzieć": "Over 4 Xbox pads - a game may not see it",
    "Diagnostyka": "Diagnostics",
    "Doskonałe": "Excellent",
    "Dobre": "Good",
    "Przeciętne": "Fair",
    "Słabe": "Poor",
    "Zamknij diagnostykę": "Close diagnostics",
    "Opóźnienie, jitter i straty pakietów w sieci oraz jakość łącza Bluetooth każdego pada na żywo":
        "Live network delay, jitter and packet loss, and the Bluetooth link quality of each pad",
    "SIEĆ  ·  NADAJNIK ↔ RECEIVER": "NETWORK  ·  SENDER ↔ RECEIVER",
    "Opóźnienie sieci (RTT)": "Network delay (RTT)",
    "Czas obiegu pinga: receiver → nadajnik → receiver (mediana z ostatnich pomiarów nadajnika). Na kablu zwykle poniżej 2 ms.":
        "Ping round trip: receiver → sender → receiver (the median of the sender's latest measurements). Usually under 2 ms "
        "on a cable.",
    "Jitter": "Jitter",
    "utracone": "lost",
    "spóźnione": "late",
    "zdublowane": "duplicated",
    "ponownie": "reconnects",
    "min": "min",
    "max": "max",
    "śr": "avg",
    "Jak bardzo odstępy między pingami nadajnika różnią się po drodze (RFC 3550). Skoki jittera to opóźnienia, które czujesz "
    "jako szarpnięcia.":
        "How much the spacing of the sender's pings changes on the way (RFC 3550). Jitter spikes are delays you feel as stutter.",
    "Utrata pakietów": "Packet loss",
    "Pakiety stanu na sekundę": "State packets per second",
    "Ile pakietów stanu padów dociera na sekundę (wszystkie pady razem).":
        "How many pad state packets arrive per second (all pads together).",
    "Raport pada (Bluetooth)": "Pad report rate (Bluetooth)",
    "Ile raportów na sekundę nadajnik dostaje od pada przez Bluetooth. Spadki oznaczają, że radio gubi albo opóźnia pakiety.":
        "How many reports per second the sender gets from the pad over Bluetooth. Drops mean the radio loses or delays packets.",
    "Sygnał Bluetooth (RSSI)": "Bluetooth signal (RSSI)",
    "Moc sygnału pada odczytana przez kontroler Bluetooth nadajnika, w dBm: im bliżej zera, tym lepiej "
    "(powyżej -65 dobrze, poniżej -80 słabo). Brak danych: starszy nadajnik albo kontroler nie podaje odczytu.":
        "The pad's signal power as read by the sender's Bluetooth controller, in dBm: the closer to zero the better "
        "(above -65 is good, below -80 is poor). No data: an older sender, or the controller gives no reading.",
    "Jakość łącza Bluetooth": "Bluetooth link quality",
    "Jakość łącza według kontrolera Bluetooth nadajnika (0-100 %). Wiele kontrolerów jej nie liczy - wtedy widać kreskę.":
        "Link quality as reported by the sender's Bluetooth controller (0-100 %). "
        "Many controllers do not compute it - then a dash is shown.",
    "min {lo} · śr {avg} · p95 {p95} · max {hi}": "min {lo} · avg {avg} · p95 {p95} · max {hi}",
    "teraz": "now",
    "Nadajnik online": "Sender online",
    "Nadajnik offline": "Sender offline",
    "Różne klucze - sparuj ponownie": "Keys differ - pair again",
    "Pakiety stanu": "State packets",
    "utracone {lost} · spóźnione {late} · zdublowane {dup}": "lost {lost} · late {late} · duplicated {dup}",
    "połączony od {t}": "connected for {t}",
    "ponowne połączenia: {n}": "reconnects: {n}",
    "Połączony od {t}": "Connected since {t}",
    "Martwa strefa gałek": "Stick deadzone",
    "Gesty dwoma palcami": "Two-finger gestures",
    "Głośność głośnika pada": "Pad speaker volume",
    "Tryb Opus": "Opus mode",
    "Tryb małego opóźnienia": "Low-latency mode",
    "Port pada (UDP)": "Pad port (UDP)",
    "Port pada i port serwera DSU muszą być różne.": "The pad port and the DSU server port must differ.",
    "Nadajnik offline - ustawienia zostaną wysłane, gdy wróci.":
        "The sender is offline - the settings will be sent when it is back.",
    ("Zmiana ustawień nadajnika wymaga klucza HMAC w odbiorniku i protokołu v3 (klucz w obu miejscach, ten"
     " sam)."):
        ("Changing the sender's settings needs an HMAC key in the receiver and protocol v3 (the same key on "
         "both sides)."),
    "Nadajnik nie ma klucza HMAC, więc odmawia zmian.": "The sender has no HMAC key, so it refuses changes.",
    "Nadajnik ma wyłączone zmiany z odbiornika (remote_cfg_file = \"\").":
        "The sender has changes from the receiver switched off (remote_cfg_file = \"\").",
    ("Brak odpowiedzi nadajnika - starsza wersja nie zna tych pakietów, albo odpowiedź jeszcze nie "
     "dotarła."):
        ("No answer from the sender - an older version does not know these packets, or the answer has not "
         "arrived yet."),
    "Nadajnik zna {n} z {total} ustawień - pozostałe wymagają nowszej wersji nadajnika (kliknij Aktualizuj).":
        "The sender knows {n} of {total} settings - the others need a newer sender version (click Update).",
    "Nadajnik odrzucił wartość ustawienia {name}": "The sender rejected the value of the setting {name}",
    "Ustawienia nadajnika z tego komputera wysłane ponownie ({n})": "Sender settings from this computer sent again ({n})",
    "Głośnik tego pada nie odtworzy dźwięku (potrzebny DualSense przez Bluetooth, raport HID i libopus na nadajniku).":
        "This pad's speaker will not play sound (it needs a DualSense over Bluetooth, the HID report and libopus on the sender).",
    "Nadajnik jest w innej wersji niż odbiornik - kliknij Aktualizuj.":
        "The sender runs a different version than the receiver - click Update.",
    "Nadajnik jeszcze nie opisał tego pada - chwilę…":
        "The sender has not described this pad yet - one moment…",
    "Nadajnik nie przysłał jeszcze opisu tego pada.":
        "The sender has not described this pad yet.",
    "Ten pad nie odtworzy haptyki (potrzebny DualSense przez Bluetooth i raport HID na nadajniku).":
        "This pad will not play haptics (it needs a DualSense over Bluetooth and the HID report on the sender).",
    "wibracja: brak danych":
        "rumble: no data",
    "wibracja: inna wersja nadajnika":
        "rumble: different sender version",
    "{pad}: gra daje dźwięk - głośnik tego pada go nie odtworzy (potrzebny DualSense przez Bluetooth, raport HID i libopus na nadajniku)":
        "{pad}: the game plays sound - this pad's speaker will not play it (it needs a DualSense over Bluetooth, the "
        "HID report and libopus on the sender)",
    "{pad}: gra daje haptykę - ten pad jej nie odtworzy (potrzebny DualSense przez Bluetooth i raport HID na nadajniku)":
        "{pad}: the game sends haptics - this pad will not play them (it needs a DualSense over Bluetooth and the HID "
        "report on the sender)",
    "{pad}: głośnik pada jest włączony, ale ten pad go nie odtworzy (potrzebny DualSense przez Bluetooth, raport "
    "HID i libopus na nadajniku)":
        "{pad}: the pad speaker is on, but this pad will not play it (it needs a DualSense over Bluetooth, the HID "
        "report and libopus on the sender)",
    "{pad}: haptyka gry jest włączona, ale ten pad jej nie odtworzy (potrzebny DualSense przez Bluetooth i raport HID na nadajniku)":
        "{pad}: game haptics are on, but this pad will not play them (it needs a DualSense over Bluetooth and the HID "
        "report on the sender)",
    "{pad}: nadajnik w innej wersji (v{tx}, odbiornik v{rx}) - kliknij Aktualizuj":
        "{pad}: the sender runs another version (v{tx}, receiver v{rx}) - click Update",
    "Brak wirtualnego pada - gra go nie widzi": "No virtual pad - the game does not see it",
    "Dopóki HIDMaestro nie działa, gry nie widzą żadnego pada. Pad spróbuje ponownie przy następnym połączeniu (albo od razu po "
    "pobraniu HIDMaestro / instalacji .NET 10).":
        "While HIDMaestro does not work, games see no pad at all. A pad tries again on its next connection (or right after "
        "HIDMaestro is downloaded / .NET 10 is installed).",
    "HIDMaestro jest jeszcze pobierany": "HIDMaestro is still being downloaded",
    "HIDMaestro nie działa": "HIDMaestro does not work",
    "HIDMaestro nie działa: {why}": "HIDMaestro does not work: {why}",
    "HIDMaestro {v} pobrany - wirtualne pady powstają teraz": "HIDMaestro {v} downloaded - creating the virtual pads now",
    "{pad}: brak wirtualnego pada - {err}. Następne połączenie pada spróbuje ponownie.":
        "{pad}: no virtual pad - {err}. The pad's next connection tries again.",
    "{pad}: błąd wirtualnego pada: {err}": "{pad}: virtual pad error: {err}",
    "{why}\nPad spróbuje ponownie przy następnym połączeniu.": "{why}\nThe pad tries again on its next connection.",
    "✓ .NET 10 zainstalowany - wirtualne pady powstają teraz": "✓ .NET 10 installed - creating the virtual pads now",
    # feedback intensity: main settings (Haptics and speaker) and profile overrides (editor -> Vibration)
    "Intensywność wibracji (rumble i haptyka)": "Vibration intensity (rumble and haptics)",
    "Intensywność efektów spustów": "Trigger effect intensity",
    "Intensywność wibracji: {v}": "Vibration intensity: {v}",
    "Intensywność efektów spustów: {v}": "Trigger effect intensity: {v}",
    "{pad}: gra używa haptyki HD": "{pad}: the game uses HD haptics",
    "{pad}: gra używa zwykłych wibracji (rumble)": "{pad}: the game uses classic rumble",
    "Efekty spustów są wyłączone (intensywność efektów spustów: wył.).": "Trigger effects are off (trigger effect intensity: off).",
    "SIŁA W TYM PROFILU": "STRENGTH IN THIS PROFILE",
    "własna wartość": "own value",
    "Siła haptyki gry (HD haptics)": "Game haptics strength (HD haptics)",
    "Siła haptyki gry: {v}%": "Game haptics strength: {v}%",
    "Głośność głośnika pada: {v}%": "Pad speaker volume: {v}%",
    "Bez „własnej” wartości profil gry bierze ją z profilu pada, a profil pada z Ustawień (Haptyka i głośnik).":
        "Without an \"own value\" a game profile takes it from the pad profile, and the pad profile from Settings (Haptics "
        "and speaker).",
    "Bez „własnej” wartości działa ustawienie z Ustawień (Haptyka i głośnik). Profile gier mogą je zmienić na czas gry.":
        "Without an \"own value\" the setting from Settings (Haptics and speaker) applies. Game profiles can change it while "
        "the game runs.",
    "0.0.0.0 oznacza każdą sieć, także VPN.": "0.0.0.0 means every network, a VPN too.",
    "1. Na którym ekranie grasz": "1. Which screen you play on",
    "100 % to tyle, ile wysyła gra. 0 % wyłącza.": "100 % is what the game sends. 0 % turns it off.",
    "127.0.0.1 oznacza tylko ten komputer.": "127.0.0.1 means this computer only.",
    "2. Co się dzieje z obrazem i dźwiękiem": "2. What happens with the picture and sound",
    "3. Kiedy się przełącza": "3. When it switches",
    "4. W trybie konsoli": "4. In console mode",
    "Adres IPv4 jest nieprawidłowy ({err}).": "The IPv4 address is not valid ({err}).",
    "Adres MAC komputera": "MAC address of the computer",
    "Adres dla emulatorów": "Address for emulators",
    "Adres rozgłoszeniowy (broadcast)": "Broadcast address",
    "Adresy po przecinku. Puste: bez wyjątków.": "Addresses separated by commas. Empty: no exceptions.",
    "Aktualizacje": "Updates",
    "Aktualizacje i kopie": "Updates and backups",
    "Automatycznie": "Automatic",
    "Bajty Opus na 10 ms.": "Opus bytes per 10 ms.",
    "Bez zmiany": "No change",
    "Bezruch to zmiana poniżej": "Stillness is a change below",
    "Biblioteki programu": "Program libraries",
    "Brak niezapisanych zmian": "No unsaved changes",
    "Budzenie komputera": "Waking the computer",
    "Budzenie z pada": "Waking from the pad",
    "Cały ekran z paskiem zadań": "Whole screen with the taskbar",
    "Chowa grę i pokazuje wybrane okno. Drugi raz wraca do gry.":
        "Hides the game and shows the chosen window. The second time it goes back to the game.",
    "Chowanie gry": "Hiding the game",
    "Chroni przed „zawieszonym” przyciskiem, gdy sieć się zatnie.": "Guards against a \"stuck\" button when the network stutters.",
    "Co mogą wtedy pozostałe pady.": "What the other pads may do then.",
    "Co pokazuje światło": "What the light shows",
    "Co się dzieje z obrazem i dźwiękiem": "What happens with the picture and sound",
    "Cofnij ruch tuż przed kliknięciem": "Undo movement just before a click",
    "Cofnij zmiany": "Undo changes",
    "Czekaj na pada": "Wait for a pad",
    "Docisk palca lekko przesuwa kursor. To go cofa.": "Pressing down shifts the cursor a little. This takes it back.",
    "Dokładna haptyka DualSense.": "Precise DualSense haptics.",
    "Dokładna haptyka w grach z obsługą DualSense. Od następnego połączenia pada.":
        "Precise haptics in games with DualSense support. From the next connection of the pad.",
    "Dokładność kodowania": "Encoding precision",
    "Domyślnie pad dostaje dokładnie to, co wysyła gra.": "By default the pad gets exactly what the game sends.",
    "Dozwolone inne komputery": "Other allowed computers",
    "Drugi ekran Windows": "Windows' second screen",
    "DualShock 4 jako DS4, Xbox i inne jako Xbox 360.": "DualShock 4 as DS4, Xbox and others as Xbox 360.",
    "Dwoma palcami.": "With two fingers.",
    "Działa na pulpicie, w Steamie i w launcherach z listy (programów: {n}).":
        "Works on the desktop, in Steam and in the launchers on the list (programs: {n}).",
    "Działa przy stałej liczbie miejsc.": "Counts with a fixed number of places.",
    "Działa przy stałym kolorze.": "Counts with a solid colour.",
    "Działa przy włączonych wibracjach HD.": "Counts while HD vibration is on.",
    "Działa przy „Wybrany rozmiar”.": "Counts with \"Chosen size\".",
    "Działa w trybie małego opóźnienia.": "Counts in the low latency mode.",
    "Dłużej oznacza mniej przypadkowych pobudek.": "Longer means fewer accidental wake-ups.",
    "Dźwięk gry w padzie": "Game sound in the pad",
    "Dźwięk gry w padzie.": "Game sound in the pad.",
    "Dźwięk po rozłączeniu pada": "Sound after the pad disconnects",
    "Edytuj listę": "Edit the list",
    "Efekty spustów": "Trigger effects",
    "Film leci dalej.": "The film goes on.",
    "Fioletowy": "Violet",
    "Folder programu": "Program folder",
    "Game Bar": "Game Bar",
    "Game Bar albo Big Picture.": "Game Bar or Big Picture.",
    "Gdy ekranu nie ma, okno pojawi się na dostępnym.": "When the screen is missing, the window opens on one that is there.",
    "Gdy gra wysyła oba rodzaje wibracji": "When a game sends both kinds of vibration",
    "Gdy gracz 2 włączy się pierwszy": "When player 2 turns on first",
    "Gdy grają dwa pady.": "When two pads play.",
    "Gdy master jest wyłączony": "When the master is off",
    "Gdy nic nie naciskasz.": "While you press nothing.",
    "Gdy pad leży nieruchomo, kamera przestaje uciekać.": "When the pad lies still, the camera stops drifting.",
    "Gdy pad się rozłączy": "When the pad disconnects",
    "Gotowe ustawienie": "Ready-made setting",
    "Gra może zmienić kolor": "The game may change the colour",
    "Gra zobaczy wtedy odłączony pad.": "The game then sees the pad unplugged.",
    "Gracze": "Players",
    "Granatowy": "Navy blue",
    "Granie z kanapy: obraz i dźwięk idą na wybrany ekran. Tu ustawiasz, co dzieje się w każdej sytuacji.":
        "Playing from the couch: picture and sound go to the chosen screen. Here you set what happens in each "
        "situation.",
    "Gry Xbox widzą najwyżej 4. Zmiana wymaga ponownego uruchomienia.": "Xbox games see 4 at most. The change needs a restart.",
    "Góra": "Treble",
    "Głośnik pada": "Pad speaker",
    "Głośnik w padzie": "Speaker in the pad",
    "Głośność głośnika w padzie": "Volume of the speaker in the pad",
    "HIDMaestro z GitHuba, wersja sprawdzona z tym programem.": "HIDMaestro from GitHub, the version tested with this program.",
    "Hybrid daje czysty głos. CELT to stary tryb.": "Hybrid gives a clean voice. CELT is the old mode.",
    "Ile czekać na pad 1": "How long to wait for pad 1",
    "Ile emulatorów naraz": "Emulators at once",
    "Ile miejsc pokazywać": "Places to show",
    "Ile padów może grać naraz": "Pads that can play at once",
    "Ile padów może grać, w jakiej kolejności i jak widzą je gry.": "How many pads can play, in what order, and how games see them.",
    "Ile padów obsługuje": "Pads it serves",
    "Inny: wybierz na padzie": "Another: choose on the pad",
    "Inny: {key}": "Another: {key}",
    "Jak długo trzymać": "How long to hold",
    "Jak gra widzi pada": "How a game sees the pad",
    "Jak kółko myszy": "Like a mouse wheel",
    "Jak w laptopie.": "As on a laptop.",
    "Jak w telefonie": "Like on a phone",
    "Jak wygląda to okno i co robi po włączeniu komputera.": "What this window looks like and what it does after the computer starts.",
    "Jak wysyłać wibracje": "How to send vibration",
    "Jakość dźwięku": "Sound quality",
    "Jeden próg dla wszystkich padów i wszystkich ostrzeżeń.": "One threshold for all pads and all warnings.",
    "Każdy pad": "Any pad",
    "Kiedy": "When",
    "Kiedy [PS] liczy się jako przytrzymany": "When [PS] counts as held",
    "Kierunek przewijania": "Scroll direction",
    "Klucz do wpisania ręcznie": "Key to type in by hand",
    "Kolor baterii przechodzi od zielonego do czerwonego.": "The battery colour goes from green to red.",
    "Kolor paska świetlnego i ostrzeżenie o słabej baterii.": "The colour of the light bar and the low battery warning.",
    "Kolor światła": "Light colour",
    "Kopiuj polecenie": "Copy the command",
    "Korektor głośnika": "Speaker equalizer",
    "Krzyżyk": "Cross",
    "Krótka wibracja i błysk światła.": "A short vibration and a flash of the light.",
    "Krótkie [PS] trafia do gry dopiero po puszczeniu.": "A short [PS] reaches the game only on release.",
    "Kto może sterować tym komputerem i przez jaką sieć.": "Who can control this computer, and through which network.",
    "Kto może tego używać": "Who may use it",
    "Kto obsługuje touchpad": "Who serves the touchpad",
    "Który pad jest masterem": "Which pad is the master",
    "Kursor i przewijanie": "Cursor and scrolling",
    "Kursor rusza po ruchu o": "The cursor moves after a movement of",
    "Kursor stoi chwilę po wciśnięciu i puszczeniu.": "The cursor stands still for a moment after a press and a release.",
    "Kółko": "Circle",
    "Lewa strzałka to palce, prawa to treść na ekranie.": "The left arrow is your fingers, the right one the content on the screen.",
    "Lista jest pusta: przełącza się zawsze, także w grze.": "The list is empty: it always switches, in a game too.",
    "Lista, z którą zaczyna program.": "The list the program starts with.",
    "Master i skróty": "Master and shortcuts",
    "Master to jeden pad z dodatkowymi prawami, na przykład gdy grają dzieci.":
        "The master is one pad with extra rights, for example when children play.",
    "Menu i nakładka.": "Menu and overlay.",
    "Miejsce gracza 1 musi być zajęte, żeby numery się zgadzały.": "Player 1's place must be taken for the numbers to match.",
    "Migaj na czerwono": "Blink red",
    "Mniej pakietów, trochę później.": "Fewer packets, a little later.",
    "Mogą wszystko": "May do everything",
    "Możesz też kliknąć koronę na karcie pada.": "You can also click the crown on the pad card.",
    "Na którym ekranie się otwiera": "Which screen it opens on",
    "Naciśnij przycisk na padzie…": "Press a button on the pad…",
    "Nadajnik jeszcze go nie zna. Wpisz go albo uruchom ten program, gdy nadajnik działa.":
        "The sender does not know it yet. Type it in, or run this program while the sender is on.",
    "Nadajnik wysyła sygnał, gdy komputer nie odpowiada.": "The sender sends a signal when the computer does not answer.",
    "Najczęściej zmieniane": "Changed most often",
    "Najdłuższe wybudzanie procesora": "Longest processor wake-up",
    "Najkrótszy odstęp pakietów przycisków": "Shortest gap between button packets",
    "Najkrótszy odstęp pakietów ruchu": "Shortest gap between motion packets",
    "Najnowsze": "Newest",
    "Największa liczba połączeń.": "The largest number of connections.",
    "Nic": "Nothing",
    "Nie przełączaj w trakcie gry": "Do not switch during a game",
    "Nie rusza kursorem na nadajniku.": "It does not move the cursor on the sender.",
    "Nie używaj": "Not used",
    "Nie więcej, niż ustawisz w „Pady i gracze”.": "No more than you set in \"Pads and players\".",
    "Niebieski": "Blue",
    "Niesparowany. Potwierdzasz sekwencją przycisków na padzie.": "Not paired. You confirm with a button sequence on the pad.",
    "Nigdy": "Never",
    "Niski środek": "Low mids",
    "Nowa kopia": "New copy",
    "Nowa wersja sterownika": "New driver version",
    "Np. Cemu i Dolphin.": "E.g. Cemu and Dolphin.",
    "Numery są na ekranach…": "The numbers are on the screens…",
    "Oba przyciski naraz.": "Both buttons together.",
    "Obraz po rozłączeniu pada": "Picture after the pad disconnects",
    "Od następnego połączenia pada.": "From the next connection of the pad.",
    "Odczytaj": "Read",
    "Odłącz pada od gry po ciszy": "Unplug the pad from the game after silence of",
    "Okno i start": "Window and start",
    "Okno nie chowa się za innymi.": "The window does not hide behind others.",
    "Opór i klik w [l2] i [r2].": "Resistance and click in [l2] and [r2].",
    "Opór, klik i drgania.": "Resistance, click and vibration.",
    "Opóźnienia": "Latency",
    "Ostrzegaj poniżej": "Warn below",
    "Oszczędza baterię. 0 oznacza nigdy. Co potem z obrazem i dźwiękiem: Tryb konsoli.":
        "Saves the battery. 0 means never. What then happens with picture and sound: Console mode.",
    "Otwiera wybrane okno.": "Opens the chosen window.",
    "Pad może mieć własne ustawienia.": "A pad can have settings of its own.",
    "Pad może obudzić komputer": "The pad can wake the computer",
    "Pad musi wtedy leżeć.": "The pad must lie still then.",
    "Pad wyłącza się sam": "The pad switches itself off",
    "Pad zagra krótki dźwięk.": "The pad plays a short sound.",
    "Pad zawibruje przez chwilę.": "The pad vibrates for a moment.",
    "Pady i bateria": "Pads and battery",
    "Pady i gracze": "Pads and players",
    "Pady tylko dla tego programu": "Pads only for this program",
    "Pasek padów w oknie": "Pad strip in the window",
    "Pauza, zamknięcie gry, uśpienie.": "Pause, closing the game, sleep.",
    "Pełny ekran włączysz też klawiszem F11.": "F11 turns full screen on as well.",
    "Pierwszeństwo programu": "Program priority",
    "Pierwszy start instaluje ją, trwa to chwilę.": "The first start installs it, which takes a moment.",
    "Pisanie padem.": "Typing with the pad.",
    "Po jednym w linii. Pusta lista: przełączaj zawsze, także w grze.": "One per line. An empty list: always switch, in a game too.",
    "Po rozłączeniu pada": "After the pad disconnects",
    "Po tym czasie jego miejsce zajmuje pad zastępczy.": "After this time a stand-in pad takes its place.",
    "Po tym czasie otwiera się wybrane okno.": "After this time the chosen window opens.",
    "Po uruchomieniu": "After the start",
    "Po {n} min bez ruchu": "After {n} min without use",
    "Pobieraj sterownik padów sam": "Download the pad driver automatically",
    "Poczekaj na pad 1 (do 6 s)": "Wait for pad 1 (up to 6 s)",
    "Podwójny klik touchpada w grze": "Double touchpad click in a game",
    "Podwójny klik touchpada.": "Double touchpad click.",
    "Podłączone i znane": "Connected and known",
    "Pojawia się, gdy wejdziesz w pole tekstowe.": "Appears when you enter a text field.",
    "Pokaż numery na ekranach": "Show the numbers on the screens",
    "Pokaż powiadomienie w Windows": "Show a Windows notification",
    "Pokaż to, co jest na nim zapisane.": "Show what is stored on it.",
    "Pomiar żyroskopu po połączeniu": "Gyroscope measurement after connecting",
    "Pomijaj drgania akcelerometru do": "Ignore accelerometer jitter up to",
    "Pomijaj drgania palca do": "Ignore finger jitter up to",
    "Pomijaj drgania żyroskopu do": "Ignore gyroscope jitter up to",
    "Poprawiaj po bezruchu przez": "Correct after stillness of",
    "Poprawiaj żyroskop sam": "Correct the gyroscope automatically",
    "Port dla emulatorów (DSU)": "Port for emulators (DSU)",
    "Potrzebny sterownikowi. Zainstalowany.": "Needed by the driver. Installed.",
    "Potwierdzaj skróty na padzie": "Confirm shortcuts on the pad",
    "Powiększenie w trybie konsoli": "Scaling in console mode",
    "Powyżej 100 % dźwięk może być zniekształcony.": "Above 100 % the sound can be distorted.",
    "Poziom sprzętowy, od 0 do 255.": "Hardware level, from 0 to 255.",
    "Połączenie z nadajnikiem": "Connection with the sender",
    "Procesor nadajnika nie zasypia w trakcie gry.": "The sender's processor does not sleep during a game.",
    "Program": "Program",
    "Program działa dalej. Zakończysz go z menu ikony.": "The program keeps running. You quit it from the icon's menu.",
    "Przeciąganie zaczyna się po ruchu o": "Dragging starts after a movement of",
    "Przed każdą aktualizacją robi się sama.": "Made automatically before every update.",
    "Przejęcie roli na padzie": "Taking over the role on the pad",
    "Przewijanie i prawy klik.": "Scrolling and right click.",
    "Przełączanie obrazu i dźwięku.": "Switching the picture and sound.",
    "Przy automatycznej poprawce.": "With the automatic correction.",
    "Przy pomiarze po połączeniu.": "With the measurement after connecting.",
    "Przy zegarze.": "Next to the clock.",
    "Przycisk [PS]": "The [PS] button",
    "Przyciski nie sterują samym nadajnikiem.": "The buttons do not control the sender itself.",
    "Przygaszone to znane pady, które są teraz wyłączone.": "Dimmed ones are known pads that are off now.",
    "Przyjmuj pady tylko z sieci": "Accept pads only from the network",
    "Przytrzymaj [PS] + [r3] przez {s} s, gdy master jest wyłączony.": "Hold [PS] + [r3] for {s} s while the master is off.",
    "Przytrzymaj [PS] i": "Hold [PS] and",
    "Przytrzymaj około 1 s.": "Hold for about 1 s.",
    "Przytrzymaj około 1 s. Masz 10 s na anulowanie.": "Hold for about 1 s. You have 10 s to cancel.",
    "Przytrzymanie [PS]": "Holding [PS]",
    "Przywróć układ": "Restore the layout",
    "Przywróć z kopii": "Restore from a copy",
    "Puste: nadajnik wyliczy go sam.": "Empty: the sender works it out.",
    "Puste: nadajnik zapamięta go sam.": "Empty: the sender remembers it.",
    "Puste: używaj pobranego.": "Empty: use the downloaded one.",
    "Puść wciśnięte przyciski po ciszy": "Release held buttons after silence of",
    "Rodzaj pada w grze": "Kind of pad in a game",
    "Rozdzielczość w trybie konsoli": "Resolution in console mode",
    "Ruch palca przy stuknięciu": "Finger movement during a tap",
    "Rysunek pokazuje wynik: świecą ekrany z obrazem, fale oznaczają dźwięk z ekranu.":
        "The drawing shows the result: screens with a picture are lit, waves mark sound from a screen.",
    "Share": "Share",
    "Sieć i bezpieczeństwo": "Network and security",
    "Sieć i ochrona": "Network and security",
    "Siła efektów spustów": "Trigger effect strength",
    "Siła wibracji": "Vibration strength",
    "Siła wibracji HD": "HD vibration strength",
    "Skróty [PS] + przycisk": "[PS] + button shortcuts",
    "Sparowany. Potwierdzasz sekwencją przycisków na padzie.": "Paired. You confirm with a button sequence on the pad.",
    "Sparuj ponownie": "Pair again",
    "Sprawdzaj baterię co": "Check the battery every",
    "Sprawdzone": "Verified",
    "Sprawdzone wersje z listy receivera. Bez nich sterownik się nie uruchomi.":
        "Tested versions from the receiver's list. The driver does not start without them.",
    "Sprawdzone: tylko podpisane wydania. Najnowsze: bez sprawdzania podpisu.":
        "Verified: signed releases only. Newest: without checking the signature.",
    "Sprawdź": "Check",
    "Sprawdź głośnik": "Check the speaker",
    "Sprawdź te ustawienia": "Check these settings",
    "Sprawdź wibracje": "Check the vibration",
    "Stan baterii": "Battery state",
    "Stała liczba miejsc": "Fixed number of places",
    "Stałe miejsca graczy": "Fixed player places",
    "Sterownik HIDMaestro": "HIDMaestro driver",
    "Sterownik działa tylko w programie uruchomionym jako administrator.": "The driver works only in a program run as administrator.",
    "Stuknięcie trwa najwyżej": "A tap lasts at most",
    "Stuknięcie w touchpad to klik": "A tap on the touchpad is a click",
    "Suwaki niżej zmieniają je na własne.": "The sliders below change it to your own.",
    "Sygnał „jestem” co": "\"I am here\" signal every",
    "Szukaj nowych padów co": "Look for new pads every",
    "Szybkość kursora": "Cursor speed",
    "Szybkość przewijania": "Scrolling speed",
    "Słaba bateria": "Low battery",
    "Taki jak w ręce": "Same as in your hand",
    "Taki sam jak na nadajniku.": "The same as on the sender.",
    "Także w grze.": "In a game too.",
    "Tam, gdzie ostatnio": "Where it was last",
    "Te ustawienia dotyczą": "These settings are for",
    "Te ustawienia dotyczą:": "These settings are for:",
    "Ten czas zmienisz w zakładce": "You change this time in the category",
    "Ten komputer": "This computer",
    "Ten pad ma własne ustawienia.": "This pad has its own settings.",
    "Ten pad wróci do ustawień dla wszystkich padów": "This pad goes back to the settings for all pads",
    "Ten program": "This program",
    "Ten sam pad jest zawsze graczem 1, bez względu na kolejność włączenia.":
        "The same pad is always player 1, whatever the order they are turned on.",
    "Ten sam, co przed trybem konsoli": "The same as before console mode",
    "To samo dla urządzenia, z którym łączą się pady.": "The same for the device the pads connect to.",
    "Touchpad i mysz": "Touchpad and mouse",
    "Touchpad pada może ruszać kursorem. Włączasz to przez [PS] + klik touchpada.":
        "The pad's touchpad can move the cursor. [PS] + touchpad click turns it on.",
    "Touchpad tylko dla tego programu": "Touchpad only for this program",
    "Trwa test: {name}…": "Testing: {name}…",
    "Tryb konsoli: wybrane ekrany są niedostępne - włączam wszystkie":
        "Console mode: the chosen screens are not available - lighting all of them",
    "Trzecia opcja: bez okna i ikony, dopóki nie włączysz pada.": "The third option: no window and no icon until you turn a pad on.",
    "Tu grasz, {size}": "You play here, {size}",
    "Tylko evdev": "evdev only",
    "Tylko grać": "Only play",
    "Tylko hidraw": "hidraw only",
    "Tylko ikona przy zegarze": "Only the icon next to the clock",
    "Tylko master": "Master only",
    "Tylko w trakcie gry. Na pulpicie i w Steamie zostaje Twój kolor.":
        "Only during a game. On the desktop and in Steam your colour stays.",
    "Tylko zapas. Nowy pad i tak jest widoczny od razu.": "Only a backup. A new pad is seen at once anyway.",
    "Tylko {name}": "Only {name}",
    "Układ ekranów. Grasz na: {name}": "Screen layout. You play on: {name}",
    "Uprawnienia administratora": "Administrator rights",
    "Uruchom z {v}": "Start with {v}",
    "Urządzenie, z którym łączą się pady. Zmiany działają od razu i zostają na nadajniku.":
        "The device the pads connect to. Changes work at once and stay on the sender.",
    "Ustawiana tylko na ekranie, na którym grasz.": "Set only on the screen you play on.",
    "Ustawienia początkowe": "Initial settings",
    "Ustawienia z nadajnika": "Settings from the sender",
    "Usuń własne": "Remove its own",
    "Uznaj, że pad leży, gdy zmiana jest poniżej": "The pad counts as still when the change is below",
    "Używa wspólnych. Zmiana niżej da mu własne.": "It uses the common ones. A change below gives it its own.",
    "Używają ich pady bez własnych ustawień.": "Used by pads without settings of their own.",
    "Wersje obu części programu i powrót do wcześniejszych ustawień.":
        "Versions of both parts of the program, and the way back to earlier settings.",
    "Wibracje HD": "HD vibration",
    "Wibracje HD z gry": "HD vibration from the game",
    "Wibracje i dźwięk": "Vibration and sound",
    "Wibracje i dźwięk pada": "Vibration and pad sound",
    "Wielkość okna": "Window size",
    "Windows ma własne gesty i ustawienia touchpada. Suwaki z tej strony wtedy nie działają.":
        "Windows has touchpad gestures and settings of its own. The sliders on this page do not work then.",
    "Większa bardziej obciąża nadajnik.": "A higher one loads the sender more.",
    "Większa wartość: mniej przypadkowych przeciągnięć.": "A larger value: fewer accidental drags.",
    "Większy liczy się jako przesunięcie.": "A larger one counts as a move.",
    "Większy: mniej przerw, większe opóźnienie.": "Larger: fewer gaps, more delay.",
    "Większy: mniej trzasków, większe opóźnienie.": "Larger: fewer crackles, more delay.",
    "Wszystko z tej strony wraca do sender.toml.": "Everything on this page goes back to sender.toml.",
    "Wybierz kopię": "Choose a copy",
    "Wybierz u góry podłączony pad.": "Choose a connected pad at the top.",
    "Wybrane ekrany": "Chosen screens",
    "Wybrany rozmiar": "Chosen size",
    "Wykryte ekrany: {n}. Nazwy podaje Windows, a numery odpowiadają mapie.":
        "Screens found: {n}. Windows gives the names; the numbers match the map.",
    "Wysoki środek": "High mids",
    "Wysyła Esc.": "Sends Esc.",
    "Wyłącz nieużywanego pada po": "Turn an unused pad off after",
    "Własne": "Custom",
    "Własny plik HIDMaestro.Core.dll": "Your own HIDMaestro.Core.dll file",
    "Własny…": "Custom…",
    "Włącz uśpiony lub wyłączony komputer przyciskami na padzie (Wake-on-LAN).":
        "Wake a sleeping or switched-off computer with buttons on the pad (Wake-on-LAN).",
    "Włącza tryb konsoli na chwilę, potem wraca.": "Turns console mode on for a moment, then goes back.",
    "Włączasz grę, a pad sam dostaje jej profil.": "You start a game and the pad gets its profile.",
    "Włączone": "On",
    "Z ekranu, na którym grasz": "From the screen you play on",
    "Z kanapy": "From the couch",
    "Zabezpiecz": "Secure",
    "Zabezpieczony: zwykłe programy nie mogą go zmienić.": "Secured: ordinary programs cannot change it.",
    "Zadziała od następnego dźwięku.": "Counts from the next sound.",
    "Zadziała po ponownym połączeniu pada.": "Counts after the pad reconnects.",
    "Zagraj": "Play",
    "Zainstalowany i aktualny.": "Installed and up to date.",
    "Zainstaluj": "Install",
    "Zajmij miejsce gracza 1": "Take player 1's place",
    "Zależy od nadajnika": "Depends on the sender",
    "Zamiast parowania. Ten sam klucz musi być na nadajniku.": "Instead of pairing. The sender must have the same key.",
    "Zamknięcie chowa okno do ikony": "Closing hides the window to the icon",
    "Zapas dźwięku": "Sound buffer",
    "Zapas wibracji HD": "HD vibration buffer",
    "Zapisane, czeka na nadajnik.": "Saved, waiting for the sender.",
    "Zapisuje obraz z gry.": "Saves a picture of the game.",
    "Zaraz po starcie": "Right after the start",
    "Zastąpi obecne ustawienia i uruchomi program ponownie.": "Replaces the current settings and restarts the program.",
    "Zatrzymaj kursor przy kliknięciu": "Hold the cursor during a click",
    "Zawibruj": "Vibrate",
    "Zawsze DualSense": "Always DualSense",
    "Zawsze na wierzchu": "Always on top",
    "Zielony": "Green",
    "Zmiana profilu": "Changing the profile",
    "Zmiana rodzaju pada w grze": "Changing the kind of pad in a game",
    "Zmiana wymaga ponownego uruchomienia.": "The change needs a restart.",
    "Zmieniaj profil razem z grą": "Change the profile with the game",
    "Zmienisz ją też na padzie: [PS] + [ud].": "You can also change it on the pad: [PS] + [ud].",
    "Zmień tylko, gdy pad nie wibruje.": "Change only when the pad does not vibrate.",
    "Zostaje na {name}": "Stays on {name}",
    "Zrzut ekranu": "Screenshot",
    "Zrzut ekranu (Game Bar)": "Screenshot (Game Bar)",
    "Zrzut ekranu (Windows)": "Screenshot (Windows)",
    "Zrób kopię": "Make a copy",
    "Zwiększ, jeśli postać sama się rusza.": "Raise it if the character moves by itself.",
    "Zwykłe i HD naraz. Pierwszeństwo mają:": "Ordinary and HD at once. First come:",
    "Zwykłe wibracje": "Ordinary vibration",
    "Zwykły": "Ordinary",
    "[PS] + [lr].": "[PS] + [lr].",
    "[PS] + [share]": "[PS] + [share]",
    "[PS] + [share].": "[PS] + [share].",
    "[PS] + [ud], w trybie myszy.": "[PS] + [ud], in the mouse mode.",
    "[PS] + [ud].": "[PS] + [ud].",
    "[PS] + klik touchpada.": "[PS] + touchpad click.",
    "[PS] + … pauzuje grę": "[PS] + … pauses the game",
    "[PS] + … usypia komputer": "[PS] + … puts the computer to sleep",
    "[PS] + … wyłącza komputer": "[PS] + … shuts the computer down",
    "[PS] + … zamienia graczy 1 i 2": "[PS] + … swaps players 1 and 2",
    "[PS] + … zamyka grę": "[PS] + … closes the game",
    "[PS] działa jako klawisz skrótów": "[PS] works as a shortcut key",
    "[PS] w grze i w Steamie": "[PS] in a game and in Steam",
    "barwa dźwięku": "tone of the sound",
    "bez wyjątków": "no exceptions",
    "dźwięk": "sound",
    "ekrany {n}": "screens {n}",
    "gdy kursor ucieka przy klikaniu": "when the cursor slips while clicking",
    "inny przycisk": "another button",
    "następna sytuacja": "next situation",
    "następne ustawienie": "next setting",
    "obraz": "picture",
    "opcji: {n}": "options: {n}",
    "porty, adresy, emulatory (DSU)": "ports, addresses, emulators (DSU)",
    "przełącz": "toggle",
    "strzałka w górę lub w dół": "up or down arrow",
    "strzałka w lewo lub w prawo": "left or right arrow",
    "ten sam, co przed trybem konsoli": "the same as before console mode",
    "teraz bez obrazu": "no picture now",
    "tylko {name}": "only {name}",
    "układ sprzed trybu konsoli": "the layout from before console mode",
    "wszystkie ekrany": "all screens",
    "wybierz": "select",
    "wymaga uprawnień root na nadajniku": "needs root rights on the sender",
    "zakładki": "categories",
    "zapisz": "save",
    "zmień": "change",
    "{key} (niepodłączony)": "{key} (not connected)",
    "{n} zmian do zapisania": "{n} changes to save",
    "{n} zmiana do zapisania": "{n} change to save",
    "{n} zmiany do zapisania": "{n} changes to save",
    "Łącz odczyty touchpada co": "Combine touchpad readings every",
    "Środek": "Mids",
    "Światło pada": "Pad light",
    "Żyroskop i touchpad": "Gyroscope and touchpad",
    "✓ Folder programu jest zabezpieczony.": "✓ The program folder is secured.",
    ",": ".",
    "0 wysyła każdą zmianę.": "0 sends every change.",
    "0 wyłącza.": "0 turns it off.",
}

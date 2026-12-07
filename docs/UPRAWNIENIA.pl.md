# Uprawnienia: plan uruchamiania mniejszej ilości kodu jako root / administrator

[English](PRIVILEGES.md) | **Polski**

Stan: plan (punkt M3 audytu bezpieczeństwa), jeszcze niewdrożony. Oba programy działają dziś z pełnymi uprawnieniami:
nadajnik jako root pod systemd (z ograniczeniami z [BEZPIECZENSTWO.pl.md](BEZPIECZENSTWO.pl.md#pliki-i-uprawnienia)),
receiver jako administrator (okno, parser sieci, pythonnet i HIDMaestro w jednym procesie). Błąd osiągalny z sieci
działa więc z tymi uprawnieniami. Poniższe kroki to zmniejszają, od najmniej ryzykownych; każdy wymaga testu na prawdziwym
sprzęcie (telefon z padem, PC z Windows i HIDMaestro), czego CI nie zrobi.

## Nadajnik: osobny użytkownik zamiast roota

Do czego dziś służy root i czym go zastąpić:

| Potrzeba | Po co | Bez roota |
|---|---|---|
| `/dev/input/event*`, `/dev/hidraw*` | wejście pada, wibracje, raport wyjściowy HID | reguła udev: węzły pada dla grupy `dualsense` (`SUBSYSTEM=="hidraw"`, `SUBSYSTEM=="input"` po identyfikatorach USB i Bluetooth Sony / Microsoft / Nintendo) |
| `/dev/uinput` (jeśli używany) | urządzenia wirtualne | reguła udev: grupa `dualsense`, tryb 0660 |
| `CAP_MKNOD` | brakujący węzeł `/dev/hidrawN` tworzony ręcznie | do usunięcia: gdy węzeł tworzy udev, nigdy go nie brakuje |
| `/sys/class/leds/*`, `rfkill*/soft` | lightbar / diody gracza, wybór adaptera Bluetooth | reguła udev: `RUN+="/bin/chgrp dualsense ..."` + `chmod g+w` na tych atrybutach |
| `CAP_NET_RAW`, `CAP_NET_ADMIN` | surowe gniazda HCI (RSSI, polityka łącza) | `AmbientCapabilities=CAP_NET_RAW CAP_NET_ADMIN` |
| `CAP_SYS_NICE`, `/dev/cpu_dma_latency` | SCHED_FIFO, szybkie rdzenie, opóźnienie CPU | `AmbientCapabilities=CAP_SYS_NICE`; `cpu_dma_latency` przez grupę udev |
| BlueZ przez D-Bus (busctl) | skanowanie, parowanie, zaufanie, łączenie z okna | plik polityki D-Bus pozwalający grupie `dualsense` na interfejsy `org.bluez`, których używa nadajnik |
| `CAP_SETUID`, `CAP_SETGID`, `CAP_KILL`, `CAP_DAC_OVERRIDE`, `CAP_FOWNER` | git jako właściciel repozytorium, zapis plików stanu w repozytorium nie roota | do usunięcia: użytkownik usługi jest właścicielem repozytorium (albo katalogu stanu `StateDirectory=dualsense-sender`) i uruchamia git sam |

Kroki:
1. `install-service.sh --user` (opcjonalnie): utworzyć użytkownika systemowego `dualsense`, zainstalować
   `99-dualsense-sender.rules` (udev) i `dualsense-sender.conf` (polityka D-Bus), ustawić `User=dualsense`,
   `AmbientCapabilities=CAP_NET_RAW CAP_NET_ADMIN CAP_SYS_NICE` i te same trzy w `CapabilityBoundingSet`. Root zostaje
   domyślny, dopóki to nie zadziała na prawdziwych telefonach (postmarketOS, Debian, musl).
2. Przenieść pliki stanu (`slots.json`, `wol.json`, `remote_cfg.json`, `paired.json`, ...) do `StateDirectory=`, żeby
   folder z kodem mógł być dla usługi tylko do odczytu; aktualizacja wymaga wtedy repozytorium należącego do `dualsense`.
3. Ustawić tryb użytkownika jako domyślny; `--root` zostaje awaryjnie.

## Receiver: mały proces podwyższony, okno i sieć bez uprawnień

Administrator jest potrzebny tylko do: tworzenia i zasilania wirtualnych padów HIDMaestro, myszy HID (działa na pulpicie
UAC), `SendInput` do okien z podwyższonymi uprawnieniami i akcji systemowych (uśpienie, wyłączenie, przełączanie ekranu i
urządzenia dźwięku w trybie konsoli). Okno, parser sieci, DSU, profile i sprawdzanie aktualizacji tego nie potrzebują.

Kroki:
1. **Proces pośredniczący** (podwyższony, uruchamiany przez zadanie autostartu): trzyma HIDMaestro i mysz HID, wystawia
   nazwany potok `\\.\pipe\dualsense-bridge-<sesja>` z DACL wpuszczającym tylko SID zalogowanego użytkownika. Wiadomości
   to struktury o stałym rozmiarze (slot pada, bajty raportu, ruch myszy, identyfikatory akcji) sprawdzane długością,
   zakresami i listą dozwolonych akcji; przez potok nie przechodzą obiekty Pythona, ścieżki ani wiersze poleceń.
2. **Proces główny** (bez podwyższenia): sieć, DSU, okno, ustawienia; wysyła raporty / mysz / identyfikatory akcji do
   pośrednika. Parsowanie pakietów - kod, do którego atakujący z sieci dociera pierwszy - działa wtedy bez uprawnień
   administratora.
3. Ścieżka gorąca (stan -> raport do 1 kHz) to jeden zapis do potoku na raport; przed przełączeniem zmierzyć dodane
   opóźnienie (cel: mediana < 0,2 ms).
4. Aktualizacja, `pip` i zabezpieczanie folderu zostają w części podwyższonej, wywoływane jawną akcją w oknie.

Pierwszy krok nie wymaga zmiany architektury: parser sieci nie dotyka niczego uprzywilejowanego (wypełnia tylko
`rx_state` i wywołuje `rx_padin`) - na tym buduje podział z pośrednikiem.

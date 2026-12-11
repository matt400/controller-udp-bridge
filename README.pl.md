# Controller UDP bridge

[English](README.md) | **Polski**

> **Projekt w trakcie prac (WIP).** To jeszcze nie jest stabilny program: spodziewaj się błędów i zmian łamiących zgodność.

Mostek UDP, który przenosi pady DualSense (PS5), DualShock 4, Xbox i Switch Pro do komputera z Windows przez sieć
lokalną. Pad łączy się przez Bluetooth z **nadajnikiem** (małym urządzeniem z Linuksem w pobliżu, np. Raspberry Pi albo
starym telefonem), a na PC działa jako wirtualny pad (przez HIDMaestro). Z długim kablem wideo do telewizora PC może
stać w innym pokoju, a Ty grasz z kanapy.

Okno receivera obsługuje tryb konsoli (obraz i dźwięk na TV), remapowanie z profilami per pad i per gra, touchpad jako
mysz, parowanie padów i pada master.

```
      Pad ──Bluetooth──> nadajnik (sender/) ──sieć, UDP 5005──> PC (receiver/) ──> wirtualny DualSense / DS4 / Xbox 360 ──> gry
                                                                       └──> serwer DSU (gyro dla emulatorów)
```

## Zrzuty ekranu

| | |
|---|---|
| ![Główne okno: pady z baterią i opóźnieniem, klik w część pada = remap](docs/img/main.png) | ![R2: efekt adaptacyjnego spustu](docs/img/remap_trigger.png) |
| Główne okno: pady z baterią i opóźnieniem, klik w część pada = remap | R2: efekt adaptacyjnego spustu |
| ![Widok Test: wejścia na żywo, żyroskop, dryf gałek](docs/img/test_view.png) | ![Self-test pada](docs/img/selftest.png) |
| Widok Test: wejścia na żywo, żyroskop, dryf gałek | Self-test pada |
| ![Parowanie padów z PC](docs/img/bt_drawer.png) | ![Diagnostyka: łącze sieciowe i Bluetooth](docs/img/diagnostics.png) |
| Parowanie padów z PC | Diagnostyka: łącze sieciowe i Bluetooth |
| ![Ustawienia → Tryb konsoli](docs/img/settings_console.png) | ![Ustawienia → Master](docs/img/settings_master.png) |
| Ustawienia → Tryb konsoli | Ustawienia → Master |
| ![Ustawienia → Pady](docs/img/settings_pads.png) | ![Ustawienia → Nadajnik](docs/img/settings_sender.png) |
| Ustawienia → Pady | Ustawienia → Nadajnik |
| ![Klawiatura ekranowa (tryb konsoli)](docs/img/osk.png) |  |
| Klawiatura ekranowa (tryb konsoli) |  |

## Czego potrzebujesz

| | PC | Nadajnik |
|---|---|---|
| Sprzęt | komputer z Windows 10 / 11 | Raspberry Pi, stary telefon z postmarketOS albo inny komputer z Linuksem i Bluetooth |
| Oprogramowanie | [Python 3.11+](https://www.python.org/downloads/), [Git for Windows](https://git-scm.com/download/win), [.NET 10](https://dotnet.microsoft.com/download/dotnet/10.0) (dla HIDMaestro) | Python 3.11+, `git`, BlueZ, systemd, jądro ze sterownikiem `hid-playstation` |
| Sieć | ta sama sieć lokalna co nadajnik | najlepiej kabel (Ethernet); Wi-Fi działa, ale daje skoki opóźnienia |
| Bluetooth | - | wbudowany wystarczy; dongle USB (np. TP-Link UB500) często ma wyraźnie mniejsze opóźnienie - nadajnik wybiera go sam |

## Obsługa pada

✅ działa · ⚠️ z ograniczeniami · ❌ jeszcze nieobsługiwane · — pad tego nie ma

| Element pada | DualSense | DualShock 4 | Xbox 360 / One / Series | Switch Pro | Uwagi |
|---|:---:|:---:|:---:|:---:|---|
| Przyciski (główne, L1/R1, D-pad, menu, PS / Guide) | ✅ | ✅ | ✅ | ✅ | remapowanie, profile per pad i per gra |
| Gałki analogowe | ✅ | ✅ | ✅ | ✅ | remap, deadzone, krzywe, test dryfu |
| Triggery L2/R2 (wartość analogowa) | ✅ | ✅ | ✅ | ⚠️ | remapowanie i regulacja progu; w Switch Pro spusty działają tylko zero-jedynkowo |
| Żyroskop i akcelerometr | ✅ | ✅ | — | ❌ | DSU dla emulatorów, celowanie, pochylenie jako gałka, kalibracja |
| Touchpad (kliknięcie, 2 palce) | ✅ | ✅ | — | — | dotyk w grach albo mysz (kursor, scroll, prawy przycisk) |
| Bateria i ładowanie | ✅ | ✅ | ✅ | ✅ | poziom i ostrzeżenie, jeśli sterownik w Linuksie podaje stan baterii |
| Lightbar | ✅ | ⚠️ | — | — | kolor własny per pad, z gry lub od baterii; DualShock 4 wymaga sterownika `hid-playstation` |
| Wibracje (2 silniki) | ✅ | ✅ | ✅ | ✅ | DualSense: przez sterownik i HID; pozostałe: przez sterownik w Linuksie |
| Adaptacyjne triggery | ✅ | — | — | — | opór, klik, wibracja; z profilu lub z gry |
| Haptyka HD | ✅ | — | — | ❌ | do włączenia, z dźwięku gry, per pad |
| Głośnik | ✅ | ❌ | — | — | do włączenia, dźwięk gry przez Bluetooth (Opus); wymaga libopus na nadajniku, tylko pad master |
| Mikrofon | ❌ | — | — | — | |
| Gniazdo słuchawkowe | ❌ | ❌ | ❌ | — | |
| Przycisk mute i jego dioda | ✅ | — | — | — | dioda wykonuje to, co ustawi gra / program |
| Diody gracza | ✅ | — | — | ❌ | wykonują to, co ustawi gra |
| Dodatki DualSense Edge (tylne przyciski, Fn) | ❌ | — | — | — | |
| Parowanie i wyłączanie pada | ✅ | ✅ | ✅ | ✅ | z okna na PC, bez podchodzenia do nadajnika |
| Wirtualny pad w grach | DualSense | DualShock 4 | Xbox 360 | Xbox 360 | przez HIDMaestro |

## Instalacja

### 1. PC (Windows)

W PowerShellu albo wierszu poleceń (jako administrator, gdy Python jest zainstalowany dla wszystkich użytkowników:
receiver działa jako administrator i nie widzi pakietów, które pip włożył do profilu użytkownika):

```
git clone https://github.com/matt400/controller-udp-bridge
cd controller-udp-bridge\receiver
python -s -m pip install -r requirements.txt
python receiver_controller.py --autostart on
python receiver_controller.py
```

- Receiver działa jako administrator i sam pobiera [HIDMaestro](https://github.com/hifihedgehog/HIDMaestro).
  HIDMaestro wymaga **.NET 10**: gdy go brakuje, Ustawienia → Pady kopiują polecenie instalacji, które uruchamiasz
  w zwykłym terminalu. Z `--no-elevate` żaden wirtualny pad nie powstanie.
- Zezwól receiverowi w zaporze Windows w **sieciach prywatnych** (UDP 5005).
- Receiver działa w zasobniku. Zapisz adres IP komputera (`ipconfig`), będzie potrzebny nadajnikowi.

### 2. Nadajnik (Linux)

Raspberry Pi OS / Debian / Ubuntu:

```
sudo apt install python3 python3-evdev bluez git
sudo git clone https://github.com/matt400/controller-udp-bridge /opt/controller-udp-bridge
cd /opt/controller-udp-bridge/sender
sudo cp sender.example.toml sender.toml
sudo nano sender.toml                   # odkomentuj i ustaw: host = "IP komputera"
sudo ./install-service.sh
```

Usługa działa jako root, więc jej kod leży w folderze roota (`/opt`). Instalator odmawia, gdy klon może zmienić inny
użytkownik, np. w Twoim katalogu domowym (szczegóły: [docs/BEZPIECZENSTWO.pl.md](docs/BEZPIECZENSTWO.pl.md)).

postmarketOS / Alpine: `doas apk add python3 py3-evdev bluez git`, a w pozostałych poleceniach `doas` zamiast `sudo`.

Nadajnik działa jako usługa systemd i startuje sam po włączeniu urządzenia. Log: `journalctl -u dualsense-sender -f`.
Usunięcie usługi: `sudo ./install-service.sh --remove`.

### 3. Pad

1. W oknie na PC kliknij ikonę **Bluetooth** w menu bocznym, potem **Skanuj**.
2. Na padzie przytrzymaj **Create + PS**, aż lightbar zacznie szybko migać.
3. Przy padzie na liście kliknij **Sparuj**.

Potem wystarczy przycisk PS: pad połączy się sam.

### 4. Zabezpiecz połączenie

W oknie: Ustawienia → Bezpieczeństwo → **Sparuj z nadajnikiem**, przytrzymaj na padzie **Create + Options**, potem
wciśnij pokazaną tam sekwencję przycisków. Szczegóły: [docs/BEZPIECZENSTWO.pl.md](docs/BEZPIECZENSTWO.pl.md).

## Aktualizacja

Przycisk **Aktualizuj** aktualizuje i uruchamia od nowa PC i nadajnik. Domyślnie (`update_channel = "stable"`)
instalowane są tylko podpisane tagi wydań, a **żadne wydanie nie zostało jeszcze opublikowane**: żeby dostawać
aktualizacje, ustaw `update_channel = "main"` (bez weryfikacji) w `receiver.toml` i `sender.toml`. Więcej:
[docs/BEZPIECZENSTWO.pl.md](docs/BEZPIECZENSTWO.pl.md#aktualizacje).

## Problemy

Zobacz [docs/PROBLEMY.pl.md](docs/PROBLEMY.pl.md).

## Więcej

- [docs/FUNKCJE.pl.md](docs/FUNKCJE.pl.md) – wszystkie funkcje okna, trybu konsoli, pada master, Wake-on-LAN i widoku Test
- [docs/KONFIGURACJA.pl.md](docs/KONFIGURACJA.pl.md) – pliki ustawień (`sender.toml`, `receiver.toml`, `console.json`) i aktualizacja
- [docs/BEZPIECZENSTWO.pl.md](docs/BEZPIECZENSTWO.pl.md) – parowanie, klucz HMAC, ochrona przed replay, co działa z jakimi uprawnieniami
- [docs/ROZWOJ.pl.md](docs/ROZWOJ.pl.md) – struktura kodu i testy

## Licencja

[MIT](LICENSE)

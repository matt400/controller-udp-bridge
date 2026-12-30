# Controller UDP bridge

[English](README.md) | **Polski**

**Wspierana wersja HIDMaestro: [v2.4.5](https://github.com/hifihedgehog/HIDMaestro/releases/tag/v2.4.5)** (pobiera się sama)

> **Projekt w trakcie prac:** spodziewaj się błędów i zmian łamiących zgodność.

Graj na PC z Windows stojącym w innym pokoju padem DualSense, DualShock 4, Xbox albo Switch Pro. Pad łączy się przez
Bluetooth z małym urządzeniem z Linuksem w pobliżu (**nadajnik**, np. Raspberry Pi albo stary telefon), a ono przekazuje
go siecią lokalną do PC (**receiver**). Gry widzą wirtualnego pada.

```
Pad ──Bluetooth──> nadajnik (Linux) ──sieć──> receiver (Windows) ──> gry
```

Do tego tryb konsoli (obraz i dźwięk na TV), remapowanie z profilami per gra, touchpad jako mysz i żyroskop dla
emulatorów (DSU). [Wszystkie funkcje](docs/FUNKCJE.pl.md)

| ![Główne okno](docs/img/main.png) | ![Ustawienia adaptacyjnego spustu](docs/img/remap_trigger.png) |
|---|---|

## Czego potrzebujesz

- **PC:** Windows 10 / 11, [Python 3.11+](https://www.python.org/downloads/), [Git](https://git-scm.com/download/win),
  [.NET 10](https://dotnet.microsoft.com/download/dotnet/10.0), uprawnienia administratora
- **Nadajnik:** Linux z systemd, Bluetooth i Pythonem 3.11+, najlepiej na kablu sieciowym (Wi-Fi daje skoki opóźnienia)

## Obsługa padów

| | DualSense | DualShock 4 | Xbox | Switch Pro |
|---|:---:|:---:|:---:|:---:|
| Przyciski, gałki, wibracje | ✅ | ✅ | ✅ | ✅ |
| Żyroskop | ✅ | ✅ | — | ❌ |
| Touchpad | ✅ | ✅ | — | — |
| Lightbar | ✅ | ❌ | — | — |
| Adaptacyjne triggery | ✅ | — | — | — |
| Haptyka HD | ✅ | — | — | ❌ |
| Głośnik | ✅ | ❌ | — | — |
| Gry widzą go jako | DualSense | DualShock 4 | Xbox 360 | Xbox 360 |

❌ jeszcze nieobsługiwane · — pad tego nie ma. Mikrofon, gniazdo słuchawkowe i tylne przyciski DualSense Edge jeszcze nie
działają.

## Instalacja

### 1. PC

W terminalu otwartym jako administrator:

```
git clone https://github.com/matt400/controller-udp-bridge
cd controller-udp-bridge\receiver
python -s -m pip install -r requirements.txt
python receiver_controller.py --autostart on
python receiver_controller.py
```

Zezwól na dostęp w zaporze Windows w sieciach prywatnych i zapisz adres IP komputera (`ipconfig`).

### 2. Nadajnik

Raspberry Pi OS / Debian / Ubuntu:

```
sudo apt install python3 python3-evdev bluez git
sudo git clone https://github.com/matt400/controller-udp-bridge /opt/controller-udp-bridge
cd /opt/controller-udp-bridge/sender
sudo cp sender.example.toml sender.toml
sudo nano sender.toml                   # odkomentuj i ustaw: host = "IP komputera"
sudo ./install-service.sh
```

Na postmarketOS zainstaluj pakiety przez `doas apk add python3 py3-evdev bluez git` i używaj `doas` zamiast `sudo`.

### 3. Pad

1. W oknie na PC: ikona **Bluetooth** → **Skanuj**.
2. Włącz w padzie tryb parowania (DualSense: przytrzymaj **Create + PS**, aż lightbar zacznie szybko migać).
3. Kliknij **Sparuj** przy padzie. Potem wystarczy przycisk PS.

### 4. Zabezpiecz połączenie

Ustawienia → Bezpieczeństwo → **Sparuj z nadajnikiem**, przytrzymaj na padzie **Create + Options** i wciśnij pokazane
przyciski.

## Aktualizacja

Przycisk **Aktualizuj** aktualizuje PC i nadajnik. Nie ma jeszcze stabilnego wydania, więc najpierw ustaw
`update_channel = "main"` w `receiver.toml` i `sender.toml` (te aktualizacje
[nie są weryfikowane](docs/BEZPIECZENSTWO.pl.md#aktualizacje)).

## Więcej

[Problemy](docs/PROBLEMY.pl.md) · [Konfiguracja](docs/KONFIGURACJA.pl.md) · [Bezpieczeństwo](docs/BEZPIECZENSTWO.pl.md) ·
[Rozwój](docs/ROZWOJ.pl.md) · [Licencja MIT](LICENSE)

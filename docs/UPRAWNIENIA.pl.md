# Uprawnienia: plan uruchamiania mniejszej ilości kodu jako root / administrator

[English](PRIVILEGES.md) | **Polski**

Punkt M3 audytu bezpieczeństwa. Nadajnik może działać bez roota (opcja, niżej); receiver to nadal plan. Domyślnie oba
programy działają z pełnymi uprawnieniami: nadajnik jako root pod systemd (z ograniczeniami z
[BEZPIECZENSTWO.pl.md](BEZPIECZENSTWO.pl.md#pliki-i-uprawnienia)), receiver jako administrator (okno, parser sieci,
pythonnet i HIDMaestro w jednym procesie), więc błąd osiągalny z sieci działa z tymi uprawnieniami.

## Nadajnik: użytkownik "dualsense" zamiast roota (opcja)

```
cd /opt/controller-udp-bridge/sender
sudo ./install-service.sh --user          # plus zwykłe argumenty, np. --key
```

**Jeszcze niesprawdzone na prawdziwym sprzęcie** - CI sprawdza tylko instalowane pliki. Jeśli coś przestanie działać,
zainstaluj ponownie bez `--user` (`sudo ./install-service.sh --own-root` oddaje repozytorium rootowi).

| Potrzeba | Po co | Skąd użytkownik to ma |
|---|---|---|
| `/dev/input/event*`, `/dev/hidraw*` | wejście pada, wibracje, raport wyjściowy HID | udev: urządzenia HID Sony i joysticki dla grupy `dualsense` |
| `/sys/class/leds/*`, `rfkill*/soft` | lightbar, wybór adaptera Bluetooth | udev: zapis dla grupy na tych atrybutach |
| `/dev/cpu_dma_latency` | opóźnienie wybudzania CPU | udev: grupa `dualsense` |
| surowe gniazda HCI, SCHED_FIFO, szybkie rdzenie | RSSI, polityka łącza, niskie opóźnienie | `CAP_NET_RAW`, `CAP_NET_ADMIN`, `CAP_SYS_NICE` (jedyne pozostałe uprawnienia) |
| BlueZ przez D-Bus | skanowanie, parowanie, łączenie z okna | polityka D-Bus dla użytkownika `dualsense` |
| git, pliki stanu | przycisk Aktualizuj | repozytorium należy do `dualsense` |

Instalator tworzy użytkownika systemowego, kopiuje `99-dualsense-sender.rules`, politykę D-Bus i plik drop-in systemd
oraz oddaje repozytorium temu użytkownikowi. `--remove` (albo instalacja bez `--user`) usuwa te trzy pliki.

Ograniczenia:
- Repozytorium należy do użytkownika usługi, więc przejęty nadajnik mógłby zmienić `install-service.sh`. Przed ponownym
  uruchomieniem instalatora jako root sprawdź `git status` (albo sklonuj od nowa).
- Brakujący `/dev/hidrawN` nie jest już tworzony ręcznie: musi go utworzyć udev.
- Usługa cofająca aktualizację nadal działa jako root (restartuje usługę); jej git działa jako właściciel repozytorium.
- Klucz wdrożeniowy do aktualizacji: `sudo -u dualsense ./setup-update-key.sh`.

Do zrobienia: pliki stanu w `StateDirectory=`, żeby kod mógł być dla usługi tylko do odczytu; tryb domyślny po
sprawdzeniu na prawdziwych telefonach (postmarketOS, Debian).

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

Do rozstrzygnięcia przed podziałem (wyszło przy przygotowaniach):
- **Mysz HID niweczy podział.** Sięga okna UAC, więc każdy, kto może rozmawiać z pośrednikiem (przejęty proces sieciowy,
  dowolny program użytkownika), może kliknąć "Tak" i zostać administratorem. Albo tryb z podziałem rezygnuje z myszy HID
  (brak kursora na oknie UAC i w programach odrzucających wstrzyknięte wejście), albo podział chroni bardzo niewiele.
- **Klucz parowania.** `paired.json` czytają tylko administratorzy, a proces sieciowy bez uprawnień potrzebuje klucza.
  Albo plik staje się czytelny dla użytkownika, albo pośrednik sprawdza i podpisuje każdy pakiet.
- **Ustawienia i kod w jednym folderze.** Podział chroni tylko wtedy, gdy użytkownik nie może zmienić kodu pośrednika,
  ale wtedy proces bez uprawnień nie zapisze obok `settings.json`, `remap.json` i reszty: muszą trafić do
  `%LOCALAPPDATA%`, z migracją.
- **Haptyka z gier i głośnik.** Dźwięk pada kompozytowego trafia do procesu, który trzyma HIDMaestro, więc też musi
  przejść przez potok (a w drugą stronę wibracje, lightbar i spusty).

Pierwszy krok nie wymaga zmiany architektury: parser sieci nie dotyka niczego uprzywilejowanego (wypełnia tylko
`rx_state` i wywołuje `rx_padin`) - na tym buduje podział z pośrednikiem.

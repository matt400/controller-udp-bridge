# Konfiguracja

[English](CONFIGURATION.md) | **Polski**

Wszystkie ustawienia z wartościami domyślnymi i opisem są w `sender/sender.example.toml` i
`receiver/receiver.example.toml`. Skopiuj plik bez `.example` i odkomentuj potrzebne linie. Receiver sam wczytuje
`receiver.toml` leżący obok `receiver_controller.py`; nadajnik potrzebuje `--config sender.toml` (dodaje go instalator
usługi). Inny plik: `--config inny.toml`. Pliki `*.toml` są w `.gitignore`, bo mogą zawierać klucz.

Po zmianie wartości domyślnych nadajnik przy starcie sam poprawia w `sender.toml` linie ze **starymi wartościami
domyślnymi** (np. `pad_min_dt = 0.004` -> `0.001`); własne ustawienia, komentarze i układ pliku zostają, kopia w
`sender.toml.bak`. Każdy klucz jest migrowany tylko raz (lista w `sender.toml.migrated`), więc wartość ustawiona później
nigdy nie jest nadpisywana. Ręcznie: `python3 sender/sender_migrate.py sender/sender.toml`.

Większość opcji odbiornika można też zmienić w oknie, bez edycji pliku: **Ustawienia** (kanał aktualizacji, skróty PS
i potwierdzenia, profile gier, limity ciszy, przewijanie, porty i adresy pada oraz DSU, opcje startu okna - każda na swojej
stronie). Własne ustawienia nadajnika są w **Ustawienia → Nadajnik**, oba kanały aktualizacji w **Aktualizacje i kopie**. Co okno zapisze, trafia do `settings.json` i ma
pierwszeństwo przed `receiver.toml` (do pierwszego zapisu okno pokazuje wartości z tomla). Porty, adresy i opcje startu okna
działają po restarcie odbiornika (Zapisz restartuje go za Ciebie), reszta od razu. `key` i `allow` nie ma w oknie (klucz
paruje się w Ustawienia → Sieć i bezpieczeństwo).

Najczęściej zmieniane:

| Ustawienie | Gdzie | Domyślnie | Co robi |
|---|---|---|---|
| `host` | sender | 192.168.1.4 (przykład - ustaw swój) | IP komputera z receiverem |
| `pad_min_dt` | sender | 0.001 | min. odstęp pakietów stanu (1 ms = 1000 Hz) |
| `idle_off_min` | sender | 15 | wyłącz pada po tylu minutach bez użycia, 0 = nigdy |
| `low_latency` | sender | true | procesor nadajnika bez głębokiego uśpienia + najszybsze rdzenie (wymaga roota) |
| `cpu_latency_us` | sender | 50 | `low_latency`: maks. czas wybudzenia procesora w µs |
| `rt_priority` | sender | 10 | SCHED_FIFO z tym priorytetem, `0` = zwykły planista (wymaga roota; działa też na musl - postmarketOS, Alpine) |
| `rumble` | sender | auto | wibracja: `auto` (sterownik i raport HID naraz), `evdev`, `hidraw`, `off` |
| `haptics_buffer_ms` | sender | 20 | haptyka HD: bufor jittera w ms (10-200); większy = pewniej przy słabym łączu, większe opóźnienie |
| `speaker_buffer_ms` | sender | 30 | głośnik pada (pad Bluetooth, wymaga libopus na senderze: `apt install libopus0` / `apk add opus`): bufor jittera w ms (20-200); większy = mniej przerw, większe opóźnienie |
| `speaker_volume` | sender | 100 | głośność głośnika pada (0-255) |
| `speaker_opus_bytes` | sender | 80 | bajtów Opus na ramkę 10 ms dla głośnika (30-200; 80 = 64 kbit/s); więcej = lepszy dźwięk, więcej ruchu Bluetooth |
| `speaker_opus_mode` | sender | hybrid | tryb Opus dla głośnika: `hybrid` (czysty dźwięk na padzie) albo `celt` (stary tryb: pad obniża poziom na brzegu każdej ramki, co brzmi robotycznie); hybrid kosztuje ok. 1 ms CPU więcej na ramkę |
| `speaker_opus_complexity` | sender | -1 | wysiłek enkodera Opus, 0-10: mniej = mniej CPU na urządzeniu nadajnika, możliwe że trochę mniej czysty dźwięk; `-1` = automatycznie (1 dla hybrid, 5 dla celt) |
| `haptics_motors` | sender | haptics | gdy gra wibruje, a gra haptyka lub głośnik pada (także sam głośnik): `haptics` (silniki ignorowane, log raz) lub `rumble` (silniki wstrzymują haptykę i głośnik) |
| `key` | oba | "" | wspólny klucz HMAC: podpisane pakiety i ochrona przed replay ([BEZPIECZENSTWO.pl.md](BEZPIECZENSTWO.pl.md)) |
| `pair_file` | oba | `paired.json` | klucz z parowania w oknie (używany tylko, gdy `key` jest puste); "" = bez parowania |
| `update_channel` | oba | stable | przycisk **Aktualizuj**: `stable` = tylko tagi wydań `v*` podpisane kluczem z `common/allowed_signers`; `main` = gałąź main, bez weryfikacji ([BEZPIECZENSTWO.pl.md](BEZPIECZENSTWO.pl.md#aktualizacje)) |
| `stale_s` | receiver | 1.0 | cisza od pada dłuższa niż tyle [s] zeruje jego stan (przyciski, gałki, spusty puszczone); pad zostaje podłączony do `unplug_s`. Nadajnik wysyła heartbeat co 50 ms, więc nawet 1 s to 20 zgubionych pakietów: niższa wartość szybciej puszcza trzymane przyciski po prawdziwym zerwaniu, ale krótka czkawka Wi-Fi puszcza wtedy gaz albo hamulec w trakcie gry |
| `in_bind` | receiver | 0.0.0.0 | adres, na którym słucha gniazdo padów; adres PC w sieci nadajnika = pakiety z innych sieci do niego nie docierają (gdy przy starcie jeszcze go nie ma, receiver na niego czeka) |
| `dsu_bind` | receiver | 127.0.0.1 | adres serwera DSU; `0.0.0.0` = emulator na innym urządzeniu |
| `dsu_allow` | receiver | [] | przy `dsu_bind` otwartym na sieć: tylko te adresy IP klientów (np. `["192.168.1.30"]`; wpis, który nie jest adresem IPv4, jest pomijany, a lista bez żadnego adresu nie wpuszcza nikogo); `[]` = dowolny |
| `mouse_sens`, `scroll_sens` | receiver | 0.5, 0.6 | czułość myszy i przewijania touchpadem |
| `ps_modifier` | receiver | true | PS jako klawisz skrótów (PS idzie do gry po puszczeniu) |
| `ps_hold_action` | receiver | gamebar | długie PS: `gamebar`, `bigpicture`, `none` |
| `game_profiles` | receiver | true | automatyczny profil wg aktywnego okna (okno receivera nad działającą grą zostawia profil gry) |
| `osk_debug` | receiver | false | klawiatura ekranowa: loguje, czy kontrolka z fokusem liczy się jako pole tekstowe (typ, klasa i nazwa; nazwy mogą być tytułami stron), także przy wyłączonym trybie konsoli - do testowania wykrywania |

Profile remapowania zapisują się w `receiver/remap.json`, przypisane do pada (MAC), a nie do slotu. Plik ustawień, którego
nie da się odczytać (np. literówka po ręcznej edycji), zostaje jako `<nazwa>.bad`, zanim program zapisze swoją wersję. Pady, które receiver
już widział (rodzaj, ostatnie połączenie, profil wybrany ręcznie), są w `receiver/pads.json` - dzięki temu profile pada
można edytować, gdy jest wyłączony; plik uzupełnia się sam przy łączeniu padów i nie wymaga ręcznej edycji.

Tryb konsoli ma własny plik `receiver/console.json` (obok skryptu). Brak pliku albo błędna wartość = wartości domyślne
(plik jest tworzony i poprawiany, uszkodzony zostaje jako `console.json.bad`). Najwygodniej edytować w oknie
(Ustawienia), ręcznie też można:

| Klucz | Domyślnie | Co robi |
|---|---|---|
| `toggle_button` | `r2` | przycisk pada: `r2`, `l2`, `ps`, `share`, `options`, `cross`, `circle`, `triangle`, `square`, `l1`, `r1`, `l3`, `r3`, `dpad_*` |
| `double_click_ms` | 400 | maksymalny odstęp między dwoma naciśnięciami (200-2000) |
| `tv_screen` | "" | ekran, na którym grasz (ścieżka urządzenia, wybierany w Ustawieniach; puste = „tylko drugi ekran” Windows) |
| `audio_tv` | "" | wyjście dźwięku tego ekranu; puste = znalezione po nazwie ekranu |
| `on_sound` | `tv` | dźwięk przy włączonym trybie: `tv` (ekran, na którym grasz), `keep` (bez zmian) albo nazwa innego wyjścia |
| `off_picture`, `off_screens` | `prev`, [] | obraz po wyłączeniu trybu: `prev` (układ sprzed trybu) albo `pick` (ekrany z listy `off_screens`, jeden lub więcej) |
| `off_sound` | `prev` | dźwięk po wyłączeniu trybu: `prev` (wyjście sprzed trybu), `tv`, `keep` albo nazwa wyjścia |
| `pad_lost` | `stay` | co się dzieje, gdy pad się rozłączy przy włączonym trybie: `stay` = nic się nie zmienia, `off` = jak przy wyłączeniu trybu, `own` = tryb wyłącza się z trzema kluczami niżej |
| `lost_picture`, `lost_screens`, `lost_sound` | `pick`, [], `prev` | obraz i dźwięk przy `pad_lost` = `own` (wartości jak przy wyłączeniu; pusta lista = wszystkie ekrany) |
| `timeout_s` | 60 | przy `pad_lost` innym niż `stay`: brak pakietów z pada przez tyle sekund = rozłączony (5-3600) |
| `startup_mode`, `startup_screens`, `startup_sound` | `prev`, [], `keep` | obraz i dźwięk przy starcie receivera (`prev` = to, co pokazuje Windows, a gdy tryb był włączony przy ostatnim zamknięciu, układ sprzed niego) |
| `auto_on_master` | true | połączenie pada master włącza tryb konsoli |
| `allowed_apps` | pulpit, Steam, launchery | przełączanie trybu tylko przy tych programach na pierwszym planie; pusta lista = bez blokady |
| `minimize` | true | przy włączonym trybie podwójne kliknięcie touchpada (bez touchpada: Share / View) minimalizuje / przywraca grę |
| `minimize_target` | `receiver` | co zastępuje zminimalizowaną grę: `receiver` (okno), `desktop` (pulpit) lub `steam` (Big Picture) |
| `keyboard` | true | przy włączonym trybie w polach tekstowych pojawia się klawiatura ekranowa sterowana padem ([FUNKCJE.pl.md](FUNKCJE.pl.md)) |
| `tv_width`, `tv_height` | 2560, 1440 | rozdzielczość TV po włączeniu trybu (najwyższe odświeżanie dla niej; 0 = bez zmiany) |
| `tv_scale` | 200 | skalowanie TV w %: 100, 125, 150, 175, 200, 225, 250, 300... (0 = bez zmiany) |

Mysz touchpada, pad master, lightbar, haptyka gry, Wake-on-LAN, ustawienia dziennika i wirtualne pady są w `receiver/settings.json`
(okno → Ustawienia, działa od razu). Wirtualne pady (`vpad`, zawsze HIDMaestro; klucz `backend` ze starszej wersji jest pomijany),
`fixed_slots` = stała kolejność graczy, `slot_mode` = sposób: `placeholder` (domyślnie; pad 2 czeka ~1 s na pad 1, potem neutralny pad zajmuje pusty niższy slot) | `hold` (czeka do 6 s, bez pada zastępczego), `slot_grace_ms` = czekanie przed padem zastępczym w ms (0-5000, domyślnie 1000), `mirror` = wirtualny pad taki jak fizyczny (DualShock 4 → DS4, Xbox / inny → Xbox 360; `false` = zawsze DualSense), `hm_auto` = pobieranie wersji HIDMaestro
przypiętej w `receiver/hm_pin.json` z GitHuba (do `receiver/hidmaestro/vX.Y.Z/`; nowa wersja działa po restarcie, gdy starsza jest
już w użyciu; poprzednia wersja zostaje na dysku, a wersja, która się nie załaduje, trafia do `receiver/hidmaestro/state.json` jako zła - po restarcie ładuje się poprzednia, usuń plik, żeby spróbować jeszcze raz; w Ustawienia → Pady i gracze jest do tego przycisk restartu), `hm_dll` = własna `HIDMaestro.Core.dll` albo jej folder (wtedy bez pobierania; gdy HIDMaestro jest już w użyciu, działa po restarcie). Preferencje okna (`ui`): `lang` = `pl` | `en`, `console_view` = `console` (domyślnie) | `pc` | `keep` (układ okna po włączeniu trybu konsoli; `console` = duży układ sterowany padem, `pc` = układ myszy, `keep` = bez zmiany), `pads_mode` = `dynamic` (pasek padów pokazuje
podłączone pady i, przygaszone, znane, które nie są podłączone) | `fixed`, `pads_count` = ile padów zawsze pokazuje `fixed` (1-8). Liczbę slotów ustawia `slot_count` w `vpad` (1-8, domyślnie 4,
czytane przy starcie); `pads` w `receiver.toml` albo `--pads` mają pierwszeństwo. Nadajnik zapisuje ustawienia Wake-on-LAN z okna w `sender/wol.json`.
Nadajnik zapisuje stały przydział pad → slot w `sender/slots.json` (`slots_file = ""` wyłącza).
Kalibracja żyroskopu z okna (widok Test) jest w `sender/gyro_cal.json` (`gyro_cal_file = ""` - bez zapisu),
korekcja dryfu gałek i tryb dostępności w `receiver/padcal.json`, przechylanie pada jako gałka w `receiver/gyrostick.json`
(oba obok `remap.json`, w kopiach ustawień przy aktualizacji, tak jak `pads.json`).
Raporty self-testu pada (widok Test) trafiają do `receiver/reports/` (obok `settings.json`, nie wchodzą do kopii ustawień; można je kasować).

### Ustawienia nadajnika z okna odbiornika

Ustawienia → Nadajnik zmienia większość kluczy `sender.toml` bez ruszania pliku: odbiornik wysyła podpisany pakiet `cfgset`,
nadajnik sprawdza wartość (typ i zakres, `common/cfgspec.py`), stosuje ją od razu i zapisuje w `remote_cfg_file`
(domyślnie `remote_cfg.json`; `""` wyłącza zmiany z odbiornika). Gdy klucz jest w obu plikach, wygrywa `remote_cfg.json`;
„Z pliku konfiguracji” (albo usunięcie wpisu) przywraca wartość z `sender.toml`. Część wartości jest czytana przy starcie
czegoś: bufory haptyki i głośnika, głośność i Opus - przy następnym strumieniu dźwięku; `grab_*`, `calibrate_s`, `rumble`
i `haptics_motors` - przy następnym połączeniu pada. `rt_priority`, `low_latency` i `cpu_latency_us` wymagają roota na nadajniku.
Nie da się zmienić z okna: `host`, `port`, `key`, ścieżek `*_file`, `bt_adapter`, `stats`. Odbiornik trzyma wybór w
`settings.json` (`sender.values`: tylko to, co różni się od `sender.toml`) i wysyła go ponownie, gdy nadajnik wraca online.
Zmiany wymagają klucza HMAC po obu stronach i protokołu v3; bez nich nadajnik odmawia, a okno podaje powód.

## Zalecana konfiguracja (na co dzień)

Z czym powinien działać PC, na którym grasz codziennie:
- **Sparowany klucz**, `key` puste po obu stronach (Ustawienia → Sieć i bezpieczeństwo → Sparuj). Ręczny klucz
  tylko losowy (`python3 -c "import secrets; print(secrets.token_hex(24))"`); słaby jest zgłaszany przy starcie.
- **`in_bind` = adres PC w sieci nadajnika** (Ustawienia → Sieć i bezpieczeństwo podają go, gdy nadajnik się połączy), a nie
  `0.0.0.0`: pakiety z VPN albo publicznego Wi-Fi nie dotrą do receivera.
- **Reguła zapory Windows dla UDP `in_port` tylko w profilu prywatnym** (i sieć ustawiona jako prywatna), zamiast
  zezwalania programowi wszędzie, gdy Windows zapyta.
- **`update_channel = "stable"`** po obu stronach (odbiornika i nadajnika: Ustawienia → Aktualizacje i kopie), gdy
  repozytorium publikuje podpisane wydania; do tego czasu `main` to
  świadomy wybór ([BEZPIECZENSTWO.pl.md](BEZPIECZENSTWO.pl.md#aktualizacje)).
- `dsu_bind = "127.0.0.1"` (domyślnie), chyba że emulator działa na innym urządzeniu; wtedy `dsu_allow` z jego adresem.
- `stale_s` domyślne 1.0 przy Wi-Fi.

## Aktualizacja

Aktualizacja: przycisk **Aktualizuj** w oknie (albo w menu ikony w zasobniku) aktualizuje **obie strony**:
- receiver: według `update_channel` - `stable` (domyślnie) przechodzi na najnowszy tag wydania `v*` podpisany kluczem z
  `common/allowed_signers` (nic podpisanego = odmowa z powodem), `main` robi `git pull` gałęzi main bez weryfikacji -
  przy zmianie `requirements.txt` także `pip install`;
- nadajnik: dostaje polecenie, robi to samo na nadajniku (według własnego `update_channel`; jako właściciel folderu,
  także z usługi root) i sam uruchamia się od nowa;
- nowy kod, który nie wystartuje w 30 s (albo wcześniej padnie), jest automatycznie cofany do poprzedniej wersji, a okno
  pokazuje „aktualizacja wycofana, powód: …” ([BEZPIECZENSTWO.pl.md](BEZPIECZENSTWO.pl.md#aktualizacje));
- okno czeka na wynik nadajnika (do 20 s, z odliczaniem), pokazuje oba wyniki i restartuje receiver;
  nadajnik, który po tym czasie jeszcze pobiera, nie wstrzymuje restartu - jego wersję widać przy „Nadajnik online”.

W trakcie przycisk pokazuje kręcące się kółko i etapy w procentach (pobieranie, kopia ustawień, biblioteki, nadajnik).

Wersja (commit i data) jest w lewym górnym rogu sceny z padem, obok „Nadajnik online”. Na górze okna pojawia się
pasek z informacją (przycisk **Aktualizuj** jest w pasku ikon), gdy:
- na GitHubie jest nowsza wersja - „Dostępna aktualizacja: 3 zmiany - tytuł najnowszej” (okno sprawdza to w tle
  20 s po starcie i co 30 min, bez pobierania kodu i bez okna logowania; raz też powiadomienie z zasobnika);
- nadajnik ma inną wersję niż receiver - „Nadajnik ma inną wersję (…) niż receiver (…)”. Wymaga klonów git po obu stronach (na nadajniku klon z README w `/opt` i
`install-service.sh` z tego folderu) oraz Git for Windows.
Ustawienia i profile (`console.json`, `settings.json`, `remap.json`, `sender.toml`, `slots.json`) zostają nietknięte,
a po pobraniu nowej wersji receiver i tak robi ich kopię (Ustawienia → Aktualizacje i kopie) - na wypadek, gdyby nowa wersja przy
starcie coś w nich zmieniła.

Klon z adresu https publicznego repozytorium aktualizuje się bez logowania. Klucz jest potrzebny tylko dla prywatnego
forka albo klonu przez SSH: usługa nadajnika działa jako root i nie ma Twojego klucza SSH, więc `git pull` kończy się
`Could not read from remote repository`. Wtedy jednorazowo na nadajniku, jako zwykły użytkownik (bez `sudo` / `doas`):

```
cd controller-udp-bridge/sender
./setup-update-key.sh      # tworzy klucz tylko do odczytu w .git/ i wypisuje, co wkleić na GitHubie
./setup-update-key.sh      # po dodaniu klucza: sprawdza dostęp (wypisuje "OK - the sender can reach ...")
```

Powód nieudanej aktualizacji nadajnika jest widoczny w oknie na PC (np. `Permission denied (publickey)`).
Nadajnik aktualizuje się tylko na gałęzi domyślnej (`main`): na innej gałęzi albo przy odłączonym HEAD okno pokazuje
`on branch feat/x, not main - run: git checkout main` zamiast pobierać.
Bez okna: `update.bat` w głównym folderze (tylko receiver).

# Bezpieczeństwo

[English](SECURITY.md) | **Polski**

Receiver działa na PC **jako administrator**, nadajnik **jako root**, a rozmawiają przez UDP w sieci lokalnej. Bez
klucza każdy w tej sieci może im wysyłać pakiety, dlatego do sparowania (albo wspólnego `key`) obie strony działają
w trybie **fail-closed**. Wyjątkiem jest wejście do gry: bez klucza każdy w sieci może sterować padami w grze, o czym
mówią pasek parowania w oknie i podpowiedź ikony w zasobniku, dopóki nie sparujesz. Z `in_bind = "0.0.0.0"` (domyślnie)
receiver słucha na wszystkich kartach sieciowych, także w VPN i w publicznym Wi-Fi; gdy nadajnik się połączy, Ustawienia
→ Bezpieczeństwo podają adres PC w sieci nadajnika do wpisania w `in_bind`.

## Co działa bez klucza

Gry działają: wejście z padów trafia do wirtualnych padów, razem z PS w grze, efektami spustów i zmianą profilu
mapowania. Wyłączone jest wszystko, co wychodzi poza grę:
- receiver: mysz z touchpada i żyroskopu (także na oknie UAC), skróty PS i akcje pada master (uśpienie, wyłączenie,
  zamknięcie gry, zamiana graczy), przejęcie mastera przez PS + R3, tryb konsoli i minimalizacja gry, dźwięk gry i haptyka HD wysyłane do pada;
- okno receivera w trybie TV: pad steruje tylko paskiem parowania i blokiem parowania w Ustawienia → Sieć i bezpieczeństwo;
- nadajnik: aktualizacja, wyłączanie padów i ustawienia Wake-on-LAN / zdarzeń do dziennika z sieci są odrzucane
  (Wake-on-LAN z pada działa z ostatnio zapisanymi ustawieniami); z operacji Bluetooth działają tylko lista, skan,
  parowanie i łączenie - rozłączanie, usuwanie, zasilanie i wybór kontrolera odpowiadają „wymaga sparowania”.
  Parowanie nowego urządzenia Bluetooth wymaga kogoś przy padach: działa tylko przez 2 minuty po przytrzymaniu
  **Create + Options** na padzie już połączonym z nadajnikiem przy otwartym panelu Bluetooth w oknie (pad mignie na
  niebiesko) albo gdy z nadajnikiem nie jest jeszcze sparowany żaden pad (pierwszy pad nadajnika bez ekranu); w innym
  wypadku okno każe przytrzymać Create + Options. Haptyka HD, dźwięk do głośnika i self-test pada z sieci są odrzucane
  (self-test w oknie prosi o sparowanie); wibracje gry, lightbar, diody gracza i efekty spustów działają;
- receiver trzyma adres nadajnika, dopóki nadajnik działa, i odrzuca każdy pakiet z innego hosta: taki pakiet nie
  przekieruje do siebie wibracji, spustów ani ustawień i nie trafi do padów, dziennika zdarzeń, listy Bluetooth,
  wersji / komunikatów aktualizacji nadajnika, jego ustawień ani self-testu pada (nadajnik po restarcie jest
  przejmowany, gdy stary adres milczy 3 s). `in_bind` (adres
  PC w sieci nadajnika) odcina pakiety z innych sieci.
- sfałszowane pakiety nie wyczerpią pamięci: pakiety dla slotu pada, którego receiver nie ma, są odrzucane przed dalszą
  obsługą, a filtry duplikatów po obu stronach pamiętają ograniczoną liczbę strumieni (najpierw znikają te, które milczą
  od sekundy), niezależnie od tego, ile różnych pakietów przyjdzie.

Z tym samym `key` po obu stronach każdy pakiet jest podpisany (HMAC-SHA256) i wysyłany w **protokole v3**: każdy
pakiet ma też znacznik świeżości, więc nagrany pakiet wysłany ponownie później jest odrzucany (ochrona przed replay). Ping to
jedyny pakiet przyjmowany ze starym znacznikiem (zrestartowana strona uczy się z niego zegara), więc z kluczem ping liczy
się jako nadajnik - jego adres, „online” w oknie - tylko ze świeżym znacznikiem; odtworzony dostaje tylko ponga.

## Parowanie (najprościej)

Zostaw `key` puste po obu stronach i sparuj w oknie: Ustawienia → Sieć i bezpieczeństwo → **Sparuj**. Do tego
czasu pasek na ekranie głównym mówi, że parowanie jest wymagane (albo że klucze się różnią); jego przycisk **Sparuj
teraz** je zaczyna.

1. Na dowolnym padzie przytrzymaj **Create + Options**, aż mrugnie na niebiesko (pad Xbox: View + Menu, Switch Pro:
   Minus + Plus).
2. Okno pokazuje teraz sześć przycisków (krzyżyk, kółko, trójkąt, kwadrat, L1, R1 w jakiejś kolejności), z napisami
   podłączonych padów: na padzie Xbox to A / B / Y / X / LB / RB, na Switch Pro B / A / X / Y / L / R, na nieznanym padzie
   kierunek. Liczy się położenie przycisku, tak jak nadajnik mapuje je w grze. Wciśnij je po kolei na tym samym padzie.
   Po udanym parowaniu pad mrugnie na zielono, po złym przycisku na czerwono (zacznij od nowa).
3. Okno pokazuje teraz jeszcze cztery przyciski: własną sekwencję receivera. Wciśnij je również na padzie. Nadajnik ich
   nie zna (nigdy nie są wysyłane), więc to dowodzi receiverowi, że nadajnik, z którym rozmawia, jest Twój.
4. Obie strony używają teraz tego samego klucza, zapisanego w `paired.json` obok każdego programu (w nadajniku z prawami
   0600, na Windows zaszyfrowany i do odczytu tylko dla administratorów - zob. [Pliki i uprawnienia](#pliki-i-uprawnienia)).
   Receiver zapisuje tam też adres IP nadajnika. Nic nie trzeba uruchamiać ponownie.

W trakcie parowania okno pokazuje adres IP nadajnika; sprawdź, czy to Twój telefon. Jeśli wcześniejsze parowanie
przypięło inny adres, okno o tym mówi - anuluj, chyba że wiesz, dlaczego adres telefonu się zmienił.

Jak to działa: receiver i nadajnik uzgadniają klucz wymianą Diffiego-Hellmana (grupa 2048-bitowa, RFC 3526), której
podsłuch w sieci nie zamieni w klucz. Ktoś, kto odpowie zamiast którejś strony, dostaje inny klucz z każdą z nich, a
wtedy nadajnik oczekuje innej sekwencji niż ta w oknie: pierwsze wciśnięcie się nie zgodzi. Receiver najpierw wysyła
tylko skrót (zobowiązanie) swoich wartości, a ujawnia je dopiero po odpowiedzi nadajnika, więc ktoś pośrodku musi ustalić
swoje wartości, zanim zobaczy nasze, i nie może ich dobrać tak, żeby obie sekwencje wyszły takie same: każda wymiana daje
mu szansę 1 na 46 656. Nadajnik kończy najwyżej 3 wymiany w ciągu 2 minut (potem okno pokazuje „za dużo prób
parowania”), co ogranicza liczbę jego prób przeciw sekwencji na Twoim ekranie. Nadajnik udowadnia, że zapisał klucz
(HMAC tym kluczem), zanim receiver się przełączy. Na czas parowania pady nie sterują grą ani oknem.

Sekwencja nadajnika dowodzi **nadajnikowi**, że użytkownik widzi okno; sama w sobie nic nie dowodzi **receiverowi**.
Przy wyłączonym telefonie host w sieci mógłby przejąć adres milczącego nadajnika, poczekać na **Sparuj teraz** i sam
przeprowadzić całą wymianę - ma klucz, który uzgodnił z receiverem, więc jego potwierdzenie jest poprawne. Do tego służy
własna sekwencja receivera (krok 3): losuje ją receiver, pokazuje tylko w oknie i sprawdza w pakietach stanu pada
podpisanych nowym kluczem, więc wcisnąć ją może tylko posiadacz nowego klucza, który widzi też Twój ekran. Do tego czasu
nowy klucz jest tylko oczekujący: nic nie jest zapisywane, wcześniejszy klucz receivera (jeśli był) zostaje w pliku, a
wszystko poza grą jest wyłączone dokładnie jak bez klucza (mysz, skróty PS, akcje mastera, tryb konsoli, dźwięk na pad).
Pierwszy zły przycisk, anulowanie albo 60 s bez sekwencji odrzucają oczekujący klucz (1 na 1296 przy zgadywaniu na ślepo,
a każda kolejna próba wymaga ponownego kliknięcia **Sparuj teraz**). Receiver nie zaczyna też parowania, gdy adres
nadajnika ma mniej niż 10 s albo żaden pad jeszcze nic przez niego nie wysłał, przyjmuje pakiety parowania tylko z adresu,
z którym parowanie się zaczęło, i przypina adres IP sparowanego nadajnika: zmienia się on tylko po świeżym pakiecie
podpisanym kluczem, nigdy po odtworzonym pingu ani po niepodpisanym pakiecie. Gdy obie strony mają różne klucze (jedną
zainstalowano od nowa albo własną sekwencję receivera wciśnięto źle, gdy nadajnik zapisał już nowy klucz), pakiety
nadajnika są odrzucane i wygląda on na odłączonego: **Sparuj teraz** rozmawia wtedy z adresem, z którego przychodzą, też
dopiero gdy ma 10 s. Pada nie da się w tym stanie sprawdzić; nadal decyduje własna sekwencja receivera.

Nadajnik bierze udział w wymianie dopiero po przytrzymaniu Create + Options na jednym z jego padów: wcześniej żądanie
parowania jest tylko odnotowane. Ten gest sprawia, że nadajnik wysyła do PC losowy bilet i tylko żądanie z tym biletem
zaczyna wymianę. Ktoś w sieci, kto podrabia pakiety z adresu PC, nie widzi biletu, więc nie zacznie własnej wymiany, nie
zużyje 3 prób i nie przerwie Twojej - a przypadkowe żądanie nie zamieni zwykłej gry w zgadywanie. Gdy trwa żądanie z
jednego okna, drugie dostaje „nadajnik paruje się już z innym oknem”. Parowanie może zakłócić już tylko ktoś, kto czyta
ruch PC (pośrodku połączenia) - ale nie sprawi, że się uda.

Klucz ustawiony w `receiver.toml` / `sender.toml` / `--key` / `PADKEY` zawsze wygrywa: parowanie go nie zastępuje (okno
mówi, po której stronie jest). `pair_file = ""` wyłącza parowanie. Sparować można ponownie w każdej chwili, żeby dostać
nowy klucz.

## Ręczne ustawienie klucza

1. Wygeneruj: Ustawienia → Sieć i bezpieczeństwo → Zaawansowane → **Kopiuj nowy klucz** (klucz jest oznaczony tak, żeby historia schowka
   Windows i schowek w chmurze go nie zatrzymały) albo `python -c "import secrets; print(secrets.token_hex(24))"`.
2. Receiver: `key = "..."` w `receiver.toml` (albo zmienna środowiskowa `PADKEY`). W przeciwieństwie do klucza z
   parowania (zaszyfrowanego, czytelnego tylko dla administratorów) klucz wpisany tutaj zostaje jawnym tekstem, który
   mogą odczytać Twoje programy; bezpieczniej jest sparować.
3. Nadajnik: `key = "..."` w `sender.toml` albo `sudo ./install-service.sh <IP PC> --key "..."` - instalator wpisuje
   klucz do `/etc/dualsense-sender.env` (prawa 0600), a nie do polecenia usługi, które każdy użytkownik widzi w `ps`.
4. Uruchom oba ponownie. Inny klucz po obu stronach okno zgłasza w dzienniku zdarzeń.

Klucz wpisany ręcznie musi być losowy i długi: każdy podpisany pakiet to HMAC treści, którą widzi każdy w sieci, więc
jeden podsłuchany pakiet wystarczy, żeby zgadywać offline tak szybko, jak pozwala sprzęt atakującego. Obie strony
szacują przy starcie siłę ręcznego klucza i ostrzegają (log oraz Ustawienia → Sieć i bezpieczeństwo w oknie) poniżej około 128
bitów - 32 cyfr szesnastkowych albo 22 znaków base64 URL-safe - albo przy mniej niż 8 różnych znakach. Klucz nadal
działa; zmień go. Rozciąganie słabego klucza funkcją wyprowadzania klucza by tu nie pomogło (klucz z 4 cyfr to wciąż
10 000 prób), więc rozwiązaniem jest losowy klucz albo parowanie, którego klucz ma 256 losowych bitów.

Obie strony muszą mieć tę samą wersję (aktualizuj je razem przyciskiem Aktualizuj). Plik `auth.json` po starszej
wersji nie jest już używany i można go usunąć.

## Inne ustawienia

| Ustawienie | Gdzie | Domyślnie | Po co |
|---|---|---|---|
| `allow` | receiver | "" | przyjmuj pakiety tylko z tego IP (nadajnika); to filtr, nie ochrona: adres nadawcy UDP łatwo podrobić w sieci lokalnej, uwierzytelnia tylko klucz |
| `dsu_bind` | receiver | `127.0.0.1` | serwer DSU (żyroskop dla emulatorów) tylko dla tego komputera; `0.0.0.0` = emulator na innym urządzeniu, ale wtedy każdy w sieci widzi ruchy i przyciski padów, a zapytanie z podrobionym adresem każe receiverowi wysyłać strumień komuś innemu (najwyżej `dsu_max_clients`) |
| `dsu_max_clients` | receiver | 4 | najwyżej tylu subskrybentów DSU (każdy dostaje strumień do `dsu_hz` pakietów/s) |
| `dsu_allow` | receiver | `[]` | przy `dsu_bind` otwartym na sieć: tylko te adresy IP klientów dostają odpowiedzi i strumień (np. urządzenie z emulatorem); zapytania ze złym CRC32 są zawsze ignorowane |

## Pliki i uprawnienia

- **Klucz z parowania (`paired.json`).** Na Windows receiver zapisuje go z własnymi uprawnieniami, nie folderu: otworzyć
  go mogą tylko SYSTEM i Administratorzy, więc program uruchomiony bez podniesionych uprawnień nie odczyta klucza i nie
  podszyje się pod nadajnik. Klucz w środku jest zaszyfrowany DPAPI dla tego komputera, więc kopia pliku (backup,
  synchronizowany folder) jest bezużyteczna gdzie indziej. Plik zapisany przez starszą wersję albo taki, który stracił te
  uprawnienia (**Zabezpiecz** w oknie je resetuje), receiver przepisuje tak przy starcie jako administrator - bez
  ponownego parowania. Receiver uruchomiony bez uprawnień administratora dalej zapisuje i używa klucza, a Ustawienia →
  Sieć i bezpieczeństwo zgłaszają, że plik jest czytelny. Nie dotyczy to klucza wpisanego ręcznie w `receiver.toml`: ten plik
  ma uprawnienia folderu.
- **Folder receivera.** Receiver (i zadanie autostartu z najwyższymi uprawnieniami) uruchamia kod ze swojego folderu
  jako administrator. Jeśli folder należy do Twojego zwykłego konta, każdy uruchomiony przez Ciebie program może ten kod
  zmienić. Ustawienia → Sieć i bezpieczeństwo → Folder programu → **Zabezpiecz** oddaje folder Administratorom (zwykli użytkownicy
  tylko czytają); receiver dalej zapisuje ustawienia i się aktualizuje. Gdy receiver działa z klona gita, obejmuje to
  całe repozytorium razem z `.git`: aktualizacja uruchamia tam git jako administrator, więc `.git` zapisywalny dla
  Ciebie (hooki, konfiguracja) uruchomiłby kod jako administrator przy następnym sprawdzeniu aktualizacji. Sprawdzany jest
  właściciel **i** uprawnienia: folder utworzony przez administratora w `C:\` należy do Administratorów, ale dziedziczy z
  dysku „Użytkownicy uwierzytelnieni: Modyfikacja”, więc też jest narażony. Dopóki folder jest narażony, receiver w ogóle
  nie uruchamia gita (brak sprawdzania aktualizacji, przycisk Aktualizuj wyjaśnia dlaczego), aż go zabezpieczysz. Nie
  zostawia też żadnego zadania, które uruchamia go jako administrator bez okna UAC: zadanie autostartu wraca do zwykłych
  uprawnień, a zadanie startu na żądanie jest usuwane, więc każdy start pyta przez UAC (zadanie autostartu, którego
  receivera już nie ma, np. po przeniesieniu folderu, zaczyna wskazywać na ten uruchomiony); po **Zabezpiecz**
  zadania odzyskują uprawnienia. Podnoszone jest tylko zadanie, które uruchamia własny skrypt tego receivera, i zawsze z jego
  Pythonem: zadanie bez uprawnień o tej nazwie może zapisać każdy program. Python zainstalowany „tylko dla tego użytkownika” i własny DLL HIDMaestro w folderze, w którym
  możesz pisać, mają ten sam problem (i ten sam skutek) - zainstaluj Pythona dla wszystkich użytkowników.
- **Co działa jako administrator.** Każdy Python uruchamiany przez receiver (restart, podniesienie uprawnień, zadania
  autostartu i DualSenseBridgeAdmin, pip) dostaje `-E -s`: bez zmiennych `PYTHON*` i bez pakietów z Twojego profilu
  (`%APPDATA%\Python`), które może zmienić każdy Twój program. Zadanie utworzone przez starszą wersję dostaje te flagi
  przy następnym starcie jako administrator; receiver uruchomiony ręcznie jako administrator bez nich jest zgłaszany w
  Ustawienia → Sieć i bezpieczeństwo. `update.bat` uruchamia Pythona z tymi samymi flagami, więc uruchomiony jako
  administrator też nie wczytuje modułów z Twojego `PYTHONPATH`, i pełną ścieżką, nigdy `python` z `PATH` ani z
  bieżącego folderu: interpreter zapisany przez receiver przy ostatnim starcie jako administrator
  (`receiver\interpreter.txt`, ten sam, którego używa każdy start z uprawnieniami), a bez niego `py.exe` z folderu
  Windows - przed użyciem `update.bat` uruchom raz receiver jako administrator. Narzędzia systemowe (schtasks, icacls, shutdown, DisplaySwitch) są uruchamiane z System32
  pełną ścieżką, a aktualizacja jako administrator używa tylko Gita zainstalowanego dla wszystkich użytkowników, nigdy
  z `PATH` ani z Twojego profilu: z `C:\Program Files` albo z folderu zapisanego przez Git for Windows w rejestrze (np. na
  innym dysku), jeśli ani on, ani żaden folder nad nim nie może zmienić zwykły użytkownik. Folder na innym dysku często
  dziedziczy z katalogu głównego „Użytkownicy uwierzytelnieni: Modyfikacja”; taka instalacja jest odrzucana i pokazana
  w Ustawienia → Sieć i bezpieczeństwo. Steam Big Picture (długie PS, minimalizacja do Steam) jest otwierany
  przez Eksplorator, więc Steam startuje z Twoimi uprawnieniami, a nie jako administrator: obsługa `steam://` jest
  czytana z części rejestru, do której Twoje programy mogą pisać. .NET 10 nie jest instalowany przez receiver (winget leży w folderze, do
  którego Twoje programy mogą pisać): Ustawienia → Pady i gracze kopiują polecenie instalacji do zwykłego terminala, potem
  **Sprawdź teraz** go wykrywa.
  Proces administratora dziedziczy też Twoje zmienne środowiskowe, które może zmienić każdy Twój program, więc
  receiver przy starcie usuwa te, przez które git, pip, .NET albo OpenSSL wczytałyby lub uruchomiły coś Twojego:
  `GIT_*`, `GCM_*`, `PIP_*`, `DOTNET_*`, `COMPlus_*`, `CORECLR_*`, `PYTHONNET_*`, `OPENSSL_*`, `SSL_CERT_*` i kilka innych
  (w logu ich nazwy, bez wartości). Git jako administrator pomija Twój `%USERPROFILE%\.gitconfig` (hooki, fsmonitor,
  pomocnicy logowania z niego działali jako administrator), a przy zdalnym repozytorium po SSH także `.ssh\config`; pip
  pomija `pip.ini` i `PIP_*`. .NET zainstalowany tylko w Twoim profilu (`DOTNET_ROOT`) nie jest używany - zainstaluj go
  dla wszystkich użytkowników.
  Po SSH nie ufa też `.ssh\known_hosts` z Twojego profilu (Twoje programy mogłyby dopisać tam fałszywy github.com):
  klucze hostów pochodzą tylko z `common/github_known_hosts` (opublikowane klucze GitHuba), więc zdalne repozytorium na
  innym hoście SSH nie przejdzie aktualizacji - użyj tam adresu https. Aktualizacja nadajnika po SSH używa tych samych
  przypiętych kluczy (żaden klucz nie jest akceptowany przy pierwszym połączeniu), a obie strony każą gitowi ufać mimo
  właściciela tylko własnemu repozytorium (nie każdemu).
- **Kopie ustawień.** `remap_file` może wskazywać folder, do którego możesz pisać, a `backups/` leży obok
  `settings.json`. Kopia bierze stamtąd tylko zwykłe pliki: link (symboliczny albo twardy) w miejscu pliku ustawień jest
  pomijany, więc nie każe receiverowi skopiować do kopii pliku, który mogą czytać tylko administratorzy.
- **Pobieranie HIDMaestro.** Oprócz przypiętego SHA-256 każdego pliku receiver sprawdza w katalogu zipa rozmiar każdego
  pliku, zanim cokolwiek pobierze lub zapisze: podmienione wydanie nie zapełni dysku przed sprawdzeniem skrótu.
- **Narzędzia nadajnika.** Nadajnik (root) uruchamia busctl, bluetoothctl, hciconfig i ip pełną ścieżką tylko z
  `/usr/sbin`, `/usr/bin`, `/sbin` i `/bin`, nigdy z `PATH`.
- **Folder nadajnika.** Usługa działa jako root, więc nikt inny nie może móc zmienić jej kodu. README klonuje go jako
  root do `/opt`. Instalator odmawia, gdy repozytorium należy do innego użytkownika albo leży pod folderem, który mogą
  zmienić inni (w `/home/UŻYTKOWNIK` Twój użytkownik mógłby zmienić nazwę repozytorium i podłożyć własne). Istniejący klon
  w katalogu domowym: przenieś go, np. `sudo mv ~/controller-udp-bridge /opt/`, i uruchom `sudo ./install-service.sh
  --own-root ...` z `/opt/controller-udp-bridge/sender` (oddaje repozytorium rootowi; przycisk Aktualizuj dalej działa,
  `setup-update-key.sh` uruchamiaj potem przez `sudo`/`doas`). `--allow-insecure` instaluje mimo to, z ostrzeżeniem. Usługa uruchamia Pythona z `-E -s` (bez zmiennych `PYTHON*` i bez pakietów z
  katalogu domowego roota).
- **systemd.** Awaria usługi uruchamia `dualsense-sender-rollback.service` (zob. [Aktualizacje](#aktualizacje)); działa
  tylko wtedy, gdy aktualizacja jest na okresie próbnym. Usługa działa z `NoNewPrivileges`, systemem plików tylko do odczytu poza repozytorium
  (`ProtectSystem=strict`), `/home` tylko do odczytu, prywatnym `/tmp`, tylko z potrzebnymi uprawnieniami (surowe
  gniazda Bluetooth, szeregowanie czasu rzeczywistego, `mknod`, git jako właściciel repozytorium, zapis w tym folderze),
  tylko z używanymi rodzinami adresów sieci i bez przestrzeni nazw, montowania, modułów jądra i wywołań debugujących
  (resztę pokazuje `systemd-analyze security dualsense-sender`). Coś przestało działać w Twoim systemie?
  `sudo systemctl edit dualsense-sender` i wyzeruj winną opcję.

## Ustawienia nadajnika z okna

Zmiana ustawień nadajnika (Ustawienia → Nadajnik) jest przyjmowana tylko w protokole v3 z poprawnym HMAC: nadajnik bez
klucza albo pakiet w v2 dostaje odmowę i nic się nie zmienia (zob. też „Co działa bez klucza” wyżej). Każdą wartość
nadajnik sprawdza pod kątem zakresu; adresu, portu, klucza i ścieżek plików nie da się tak zmienić. `remote_cfg_file =
""` w `sender.toml` wyłącza tę funkcję.

## Bluetooth z okna

Parowanie z okna działa tylko dla padów do gier; tylko pady dostają flagę „zaufany” (zaufane urządzenie może łączyć
się samo). Po parowaniu adapter przestaje przyjmować parowanie. Urządzenie wciąż może udawać pada - paruj tylko,
patrząc na listę. Bez klucza nadajnik paruje nowe urządzenie tylko zaraz po przytrzymaniu Create + Options na
połączonym padzie albo przed pierwszym padem (zob. „Co działa bez klucza”), więc host w sieci sam nie dołoży
fałszywego pada.

## Tekst z sieci w oknie

Nazwy i komunikaty spoza receivera - nazwy urządzeń i adapterów Bluetooth, błąd aktualizacji nadajnika, opis commita -
okno pokazuje jako zwykły tekst, także w podpowiedziach. HTML w nich widać dosłownie, więc nazwa nie narysuje fałszywych
elementów okna ani nie każe receiverowi otworzyć pliku czy udziału sieciowego (w Windows wysłałoby to skrót Twojego
hasła temu, kto udostępnia ten udział).

Tożsamość pada pochodzi od samego pada (pad USB może podać dowolny numer seryjny). Obie strony przyjmują jako id pada
tylko adres MAC albo krótką ścieżkę urządzenia, a wszystko inne zamieniają na krótki skrót, więc pad nie podszyje się
pod profil gry innego pada. Nazwy i id urządzeń trafiają do logu nadajnika bez znaków sterujących. Nadajnik grupuje
urządzenia pada (pad, czujniki ruchu, touchpad) po urządzeniu HID, do którego należą, więc urządzenie podające MAC
połączonego pada nie podepnie się do niego; gdy dwa urządzenia podają to samo id, zostaje pierwsze, a drugie jest
pomijane z wpisem w logu.

## Aktualizacje

Receiver działa jako administrator, a nadajnik jako root, więc przycisk **Aktualizuj** decyduje, czyj kod dostaje te
uprawnienia.

- **Tylko podpisane wydania (`update_channel = "stable"`, domyślnie).** Aktualizacja przechodzi tylko na najnowszy tag
  wydania `v*` z poprawnym podpisem SSH klucza wymienionego w `common/allowed_signers` (sprawdzane przez
  `git verify-tag`; poprawny podpis innym kluczem nie przechodzi). Plik z kluczami jest czytany z już zainstalowanej
  wersji, nigdy z właśnie pobranej, więc wydanie nie może poręczyć samo za siebie. Tylko przewinięcie do przodu (bez
  cofania wersji, nic nie jest przepisywane), a tag wydania przesunięty na GitHubie jest odrzucany. Przejęte konto GitHub
  albo zły merge na `main` nie trafia więc do nikogo, dopóki ktoś z kluczem podpisującym go nie otaguje.
- **Brak podpisanego wydania** (klucz jest w `common/allowed_signers`, ale żaden tag `v*` nie został opublikowany): kanał stable odmawia aktualizacji, a
  okno to mówi. Ustaw `update_channel = "main"` w `receiver.toml` i w `sender.toml` (albo w Ustawienia → Aktualizacje i kopie dla odbiornika
  i Ustawienia → Nadajnik dla nadajnika), żeby śledzić gałąź main jak dotąd (`git pull --ff-only`, **bez weryfikacji**) -
  świadomy wybór. Kanał nadajnika zmienia się jak jego pozostałe ustawienia (tylko protokół v3 z poprawnym HMAC): wybiera
  regułę aktualizacji, a kod nadal pochodzi z własnego zdalnego repozytorium git nadajnika.
- **Publikacja podpisanego wydania** (opiekun): dodaj swój klucz publiczny do `common/allowed_signers`
  (`ty@example.com namespaces="git" ssh-ed25519 AAAA...`) w commicie, który użytkownicy zainstalują raz ręcznie albo przez
  kanał `main`; potem `git tag -s v1.2.3 -m v1.2.3` z ustawionymi `gpg.format = ssh` i `user.signingkey` i wypchnij tag.
- **Wycofanie.** Przed restartem do nowego kodu aktualizacja zapisuje poprzedni commit w `.git/dualsense-update.json`.
  Nowy kod jest na okresie próbnym: nadajnik musi przez 10 s wykonywać pętlę pingów, receiver mieć wątek sieci i okno, w
  ciągu 30 s. W przeciwnym razie - albo gdy wcześniejszy start nowego kodu padł - repozytorium wraca do poprzedniego
  commita i startuje stara wersja; okno pokazuje „aktualizacja wycofana, powód: …”. Kod receivera, którego nie da się nawet
  zaimportować, jest cofany przy tym samym starcie (`receiver/rx_rescue.py`, tylko biblioteka standardowa); wyjątkiem są sam
  ten plik i `receiver_controller.py`. Na nadajniku jednostka systemd z
  `OnFailure=` (`dualsense-sender-rollback.service`, należąca do roota kopia `sender/service/rollback.py` w
  `/usr/local/lib/dualsense-sender/`, której aktualizacja nie zmieni) cofa też nowy kod, który w ogóle nie startuje, a
  `StartLimitIntervalSec` / `StartLimitBurst` zatrzymują niekończącą się pętlę restartów.

## Model zagrożeń

Przed kim chronią zabezpieczenia opisane wyżej i co każde z nich zatrzymuje. „Atakujący” to host w tej samej sieci (albo w
każdej sieci, którą wpuszcza `in_bind`), który może wysłać dowolny pakiet UDP z dowolnym adresem źródłowym i nagrać to, co
widzi w sieci.

| Zagrożenie | Co je zatrzymuje |
|---|---|
| Podrobione wejście pada / polecenia bez klucza | fail-closed: działa tylko wejście do gry (zob. [Co działa bez klucza](#co-działa-bez-klucza)) |
| Podrobione albo powtórzone pakiety z kluczem | HMAC-SHA256 każdego pakietu, znacznik świeżości protokołu v3, filtr dokładnych powtórzeń |
| Nagrany ping odtworzony, gdy nadajnik zamilkł (żeby przejąć jego adres: poszłyby za nim wibracje, ustawienia i hello parowania) | ping liczy się jako nadajnik (adres, „online”) tylko ze świeżym znacznikiem; nieświeży dostaje tylko ponga na swój adres źródłowy |
| Słaby ręczny klucz odgadnięty offline z jednego podsłuchanego pakietu | sprawdzenie siły przy starcie po obu stronach (~128 bitów), w logu i w Ustawienia → Sieć i bezpieczeństwo; parowanie daje 256 losowych bitów |
| Podsłuch w trakcie parowania | Diffie-Hellman: klucz nigdy nie podróżuje |
| Ktoś pośrodku w trakcie parowania | zobowiązanie + sekwencja przycisków nadajnika (1 na 46 656 na wymianę, 3 wymiany na 2 min) |
| Host podszywający się pod nadajnik w trakcie parowania (telefon wyłączony, jego adres przejęty) | własna sekwencja przycisków receivera: klucz czeka (nic nie zapisane, nic poza grą) aż zostanie wciśnięta w pakietach podpisanych tym kluczem; parowanie odmawiane przez 10 s po zmianie adresu nadajnika i bez żadnego pada; pakiety parowania tylko z adresu sesji; IP nadajnika przypięte i pokazane |
| Przejęte konto GitHub albo zły merge docierający przez **Aktualizuj** do roota / administratora | kanał stable instaluje tylko tagi wydań podpisane kluczem z `common/allowed_signers` (czytanym z zainstalowanej wersji), tylko przewinięcie do przodu, przesunięte tagi odrzucane; `main` to świadomy wybór |
| Aktualizacja, która psuje start (a z nim przycisk Aktualizuj) | okres próbny z automatycznym wycofaniem do poprzedniego commita (strażnik w procesie, sprawdzenie przy następnym starcie, jednostka systemd `OnFailure=` nadajnika spoza repozytorium), limit startów |

Jeszcze nieobjęte: ilość kodu działającego z uprawnieniami (cały receiver jako administrator; nadajnik jako root,
o ile nie zainstalowano go z `--user`) - zob. [UPRAWNIENIA.pl.md](UPRAWNIENIA.pl.md).

## Zgłaszanie problemu

Załóż zgłoszenie (issue) na GitHubie. Coś, co nie powinno być publiczne: prywatne zgłoszenie podatności na GitHubie
(zakładka Security → Report a vulnerability).

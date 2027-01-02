# Funkcje

[English](FEATURES.md) | **Polski**

- **Wirtualne pady przez HIDMaestro** - DualSense, DualShock 4 albo pad Xbox 360, z przyciskami, gałkami, spustami,
  touchpadem, żyroskopem, wibracjami z gry i kolorem lightbara, a do tego wszystko, co dodaje DualSense: efekty spustów
  adaptacyjnych, diody graczy i dioda mute ustawiane przez grę, przycisk mute jako przycisk, haptyka HD z gry i głośnik pada
  (opcjonalnie, pad złożony). HIDMaestro to jedyny backend: wymaga uprawnień administratora i .NET 10 (Ustawienia → Pady i gracze
  kopiują polecenie instalacji). Pobiera się sam z GitHuba - wersja przypięta w `receiver/hm_pin.json` (stały link, sprawdzany
  SHA-256 każdego pliku), więc wydanie, które autor opublikuje później, nie instaluje się samo; przypięcie przesuwa się razem
  z aktualizacją receivera (tylko DLL i jej zależności z zipa wydania, przez HTTP Range), a receiver uruchamia się jako
  administrator (UAC; zadanie autostartu z najwyższymi uprawnieniami). Własna `HIDMaestro.Core.dll` (Ustawienia → Pady i gracze)
  działa od razu, gdy żadna HIDMaestro nie jest jeszcze wczytana, a w przeciwnym razie po restarcie receivera (przycisk jest w zakładce Pady); trzymaj ją w folderze, który mogą zmienić tylko administratorzy (folder
  receivera), inaczej Ustawienia → Sieć i bezpieczeństwo ostrzega: DLL jest wczytywana jako administrator i nie ma przypiętej sumy. Karta pada (ikona touchpada) pokazuje, jakim padem jest slot.

  Gdy HIDMaestro nie może działać (jeszcze się pobiera, brak .NET 10, brak uprawnień administratora, błąd sterownika) albo
  odmawia utworzenia pada, wirtualnego pada nie ma i nie ma zapasu: karta pada pokazuje „Brak wirtualnego pada” z powodem,
  Ustawienia → Pady i gracze go podają, a dziennik dostaje błąd. Pad próbuje ponownie przy następnym połączeniu albo od razu po
  pobraniu HIDMaestro lub instalacji .NET 10. W tym czasie okno ustawień wyszarza to, co wymaga HIDMaestro - haptykę z gry
  i głośnik (przyciski testów dalej działają) oraz touchpad ze sterownika - i mówi dlaczego.
- **DualShock 4, Xbox i inne pady** obok DualSense (nadajnik v18+). Nadajnik rozpoznaje pad po USB id (DualSense, DualShock 4,
  Xbox 360 / One / Series, Switch Pro; nieznany pad, który nazywa się „Xbox”, liczy się jako Xbox) i tłumaczy go na jeden układ, którym
  mówi cały most, więc remapowanie, profile, skróty i okno działają dla każdego pada. Prawa gałka i spusty są wyszukiwane z tego, co
  zgłasza sterownik jądra (xpad, xpadneo, hid-microsoft, hid-sony, hid-playstation i hid-nintendo różnią się tym, gdzie je trzymają);
  przyciski X / Y z Xboxa trafiają na kwadrat / trójkąt wg położenia; krzyżak lub spusty będące przyciskami (Switch Pro) stają się hatem
  i pełnymi spustami. Nadajnik mówi receiverowi, czym jest pad (pakiet `padkind`), a wirtualny pad za nim idzie - **DualSense → DualSense**,
  **DualShock 4 → DS4**, **Xbox / inny → Xbox 360** (wszystkie trzy przez HIDMaestro), więc gra pokazuje właściwe ikony przycisków. Pad
  Xbox 360 trafia do XInput przez towarzyszący sterownik XUSB z HIDMaestro, który oddaje też wibracje z XInput. Ustawienia → Pady i gracze → „Rodzaj
  pada w grze” wyłącza to (zawsze DualSense). Gra, która czyta tylko pady XInput (np. A Way Out), sama nie widzi wirtualnego
  DualSense'a; zakładka **Wibracje** jej profilu gry → „Gra widzi pada jako: Xbox 360” robi z wirtualnego pada pada Xbox 360, kiedy ta
  gra jest na wierzchu (zostaje przy alt-tab, wraca po zamknięciu gry), więc gra czyta pada - z remapem - bez Steam Input. Ta sama opcja może też
  ustawić DualSense'a albo DualShocka 4 niezależnie od trzymanego pada i działa także w profilu pada (wtedy to własny rodzaj pada
  w każdym programie). Jest też **szybkim przełącznikiem** bez grzebania w ustawieniach: przełącznik
  **Jak fizyczny / PS / Xbox** na pasku profilu w oknie, wiersz „Gra widzi pada jako” na stronie pada w układzie Console (R1 na ekranie
  remapu przełącza go po kolei) oraz **PS + D-pad w górę** (Xbox 360) / **w dół** (jak pad) na samym padzie, gdy touchpad nie jest
  myszką (przy włączonej myszce te dwa kierunki zostają czułością myszy). Zmienia używany profil i od razu go zapisuje; master może
  go zarezerwować („Typ wirtualnego pada”). Czego pad nie ma, tego nie ma: pady Xbox i inne nie mają żyroskopu, touchpada, lightbara, spustów adaptacyjnych, haptyki ani
  głośnika; DualShock 4 ma żyroskop, touchpad i wibracje (jego lightbar zostaje w kolorze sterownika: jądro wystawia go jako osobne diody czerwoną / zieloną / niebieską, a nie jako jedną diodę RGB, którą ustawia nadajnik). Wibracje tych padów idą przez sterownik
  jądra (evdev), nigdy przez raport HID DualSense.
- **Serwer DSU (Cemuhook)** z ruchem i dotykiem dla emulatorów (Cemu, Yuzu/Ryujinx, Dolphin) na tym komputerze;
  emulator na innym urządzeniu wymaga `dsu_bind = "0.0.0.0"`.
- **Kto obsługuje touchpad** (Ustawienia → Touchpad i mysz): receiver (domyślnie, opis niżej) albo **sterownik HIDMaestro**,
  który tworzy precyzyjny touchpad Windows - szybkość kursora, stuknięcia, przewijanie i gesty pochodzą wtedy
  z ustawień Windows → Touchpad, a suwaki tej strony nie działają. Gdy touchpada sterownika nie da się
  utworzyć, obsługuje go receiver, a strona mówi dlaczego. O nowszym HIDMaestro na GitHubie informuje pasek pod nagłówkiem;
  instaluje się dopiero, gdy projekt przesunie przypiętą wersję.
- **Touchpad jako mysz:** kursor, tap = lewy przycisk, przewijanie dwoma palcami, tap dwoma palcami = prawy przycisk.
  Przełączanie: PS + klik touchpada. Fizyczny klik nie przesuwa kursora: ruch z ostatnich ~80 ms przed kliknięciem
  jest cofany, przez ~150 ms po wciśnięciu i puszczeniu kursor stoi, a przeciąganie z wciśniętym klikiem zaczyna się
  dopiero po wyraźnym ruchu palca. Czułość i te czasy: Ustawienia → Touchpad i mysz (działa od razu).
  Kursor (touchpad i żyroskop) idzie przez wirtualną mysz HID z HIDMaestro, więc działa też na oknie UAC i w oknach,
  które ignorują symulowane wejście (np. aplikacja EA); dopóki HIDMaestro nie działa, pad nie steruje kursorem.
- **Jedno okno do wszystkiego** (PySide6, ikona w zasobniku):
  - u góry pasek z kafelkiem na każdy pad: jego rysunek, bateria i opóźnienie pad → gra; do czterech padów dostaje pełne
    kafelki, więcej - kompaktowe (a gdy się nie mieszczą, pasek się przewija). Które kafelki widać, ustawiasz w
    Ustawienia → Pady i gracze: **dynamicznie** - podłączone pady i, przygaszone, znane, które nie są podłączone, albo **stała liczba** - zawsze pierwsze N slotów
    (podłączony pad spoza nich też się pojawia). Każdy kafelek ma linię z używanym profilem i sposobem jego wyboru (**auto** = profil
    gry na pierwszym planie, **ręcznie** = wybrany przez Ciebie do zmiany okna) oraz kropkę stanu: zielona = działa na padzie,
    bursztynowa (pulsuje) = nadajnik jeszcze nie odpowiedział, więc remap działa, a efekty spustów i lightbar czekają, szara = pad
    niepodłączony; podpowiedź tłumaczy wybór (okno na wierzchu, reguła, co będzie w innym oknie). Kliknięcie wybiera pad, drugie
    kliknięcie wybranego otwiera jego **szczegóły** w zakładce Diagnostyka (kliknięcie innego kafelka przełącza tam pad, kliknięcie
    pokazanego zamyka ją): kartę pada z **prawdziwym opóźnieniem pad → gra** (średnia, „zwykle ≤” = 95 na 100
    pomiarów i max z 5 s, z paskiem odcinków: Bluetooth / nadajnik / sieć / PC), **przycisk → gra** (to samo tylko dla
    naciśnięć - ostatnie 100, z resetem), aktywnym profilem, testem wibracji, wyłączeniem pada i koroną mastera; ping,
    utrata pakietów i Hz w podpowiedzi;
  - nad dużym padem: linia mówiąca, jaka gra działa i jakiego profilu używa dla niej pad (z przyciskiem tworzącym profil, gdy gra
    go nie ma), a pod nią edytowany profil (i czy teraz obowiązuje), jaki pad widzi gra oraz ikony edycji i nowego profilu gry; pod nim remapy jako kolorowe chipy (każdy w kolorze swojej strzałki) i
    przełącznik Po zmianach / Wejście / Test / Szczegóły (**Szczegóły** = wszystko, co wiadomo o padzie, na jednej stronie: adres, firmware, bateria, wirtualny pad, łącze i opóźnienie). **Edytuj**, kliknięcie części pada (albo chipa) otwiera edytor profilu w panelu po
    prawej (utworzenie profilu gry otwiera go tam od razu); Test też otwiera tam swój panel. Nad oknem pojawia się powiadomienie,
    gdy pad sam przełączy się na profil gry (**Cofnij**: profil tej gry nie włącza się już sam na tym padzie, do restartu
    receivera albo wybrania go w oknie) oraz gdy na wierzch wejdzie gra bez profilu na podłączonym padzie
    (**Utwórz profil** tworzy go i otwiera edytor; raz na grę i uruchomienie; nigdy dla programów Windows i popularnych, np. ShareX, przeglądarek, Office, Discorda - inne dopiszesz w `game_ignore` w `receiver.toml`). Powiadomienia pokazują się po jednym, tylko w
    układzie PC i przy oknie na wierzchu: propozycja profilu na to czeka, a powiadomienie o przełączeniu przepada po 20 s;
  - **dziennik zdarzeń** na dole okna (ikona listy w menu bocznym): połączenia i rozłączenia padów, nadajnik online /
    offline, zmiana mastera, tryb konsoli, błędy, aktualizacje, niska bateria; filtr poziomu (wszystko / ostrzeżenia i
    błędy / tylko błędy), limit linii, kopiowanie, czyszczenie (dwa kliknięcia). Ikona nadajnika włącza **zdarzenia z
    nadajnika** (domyślnie wyłączone): połączenie pada z nadajnikiem, wysłany Wake-on-LAN, utrata kontaktu z receiverem,
    błędy - nadajnik trzyma je, póki receiver nie odpowiada, więc np. Wake-on-LAN pojawia się po starcie komputera
    z prawdziwą godziną. Dziennik jest tylko w pamięci (restart go czyści), wysokość panelu da się przeciągnąć;
  - **pigułka nadajnika** w rogu sceny z padem („● Nadajnik online”): gdy urządzenie z nadajnikiem ma baterię (telefon, laptop),
    pigułka ma symbol baterii wypełniony do poziomu naładowania (zielony, bursztynowy do 30 %, czerwony
    przy niskim) z procentami; podczas ładowania przez symbol przebiega światło. Raspberry Pi i inne urządzenia bez baterii
    nie pokazują procentów;
  - na środku rysunek podłączonego pada na żywo (DualSense, DualShock 4, Xbox albo Switch Pro) ze strzałkami pokazującymi remapy: kliknij przycisk, spust albo gałkę, żeby ją zremapować lub dostroić;
  - po prawej profil (domyślny / per gra), pionowa lista sekcji po lewej (przy każdej liczba zmian w niej; u góry nazwa edytowanego profilu i kiedy jest używany): **Przyciski**, **Wibracje**, **Gyro**, **Dostępność**, **Zmiany** i przycisk **Zapisz** (Ctrl+S);
  - remapowanie przycisków i gałek, celowanie żyroskopem (prawa gałka / mysz); strefy martwe, krzywe i
    anti-deadzone w sekcji „Zaawansowane” (każda sekcja jest domyślnie rozwinięta, panel się przewija, nagłówek ją zwija).
    Gdy sekcja **Celowanie żyroskopem** jest rozwinięta, a gyro włączone, w prawym górnym rogu rysunku pada pojawia się podgląd na żywo (jak przy
    przechyle; gdy otwarte są oba, leżą jeden pod drugim): obrót pada, pierścień anty-strefy martwej i - w trybie
    gałki - prawa gałka, którą dostaje gra, w trybie myszy prędkość kursora;
  - **przechył pada jako gałka** (zakładka **Gyro**: kategorie - podstawowe, zakres i filtr, automatyka, sygnał zwrotny - wszystkie rozwinięte; gdy przechył jest włączony, w prawym górnym rogu rysunku pada pojawia się podgląd na żywo, a gałka na rysunku rusza się razem z przechyłem): przechył pada steruje gałką analogową (albo D-padem), osobno dla każdego pada (zapis po MAC w
    `gyrostick.json` obok `remap.json`, działa od razu - nie jest częścią profilu). Przód w dół = gałka w górę, lewo /
    prawo = gałka w lewo / prawo, pełny zakres 360°. Ustawienia: martwa strefa, maksymalne wychylenie, wygładzanie (EMA),
    stosunek pion / poziom, krzywa odpowiedzi (liniowa / sześcienna / agresywna), odwrócenie pitch / roll, przycisk
    sprzęgła (przechył działa tylko, gdy jest trzymany), uśpienie po bezruchu pada, przycisk wciskany na skraju zakresu
    (np. L3 jako sprint), kalibracja środka i podgląd 2D na żywo z wartościami surowymi i po filtrze. Powrót do martwej
    strefy zeruje gałkę od razu (bez opóźnienia filtra), drobne zmiany nie są wysyłane, a gałka jest zwalniana przy zmianie
    okna na pierwszym planie, utracie pada i wyłączeniu funkcji. Opcjonalnie pad sygnalizuje osiągnięcie pełnego przechyłu (mocne stuknięcie /
    pomarańczowy błysk) i powrót do martwej strefy (lekkie stuknięcie / niebieski błysk) - wibracją, kolorem lightbara albo oboma;
  - **efekty spustów** (adaptive triggers) L2 / R2 w profilu: **opór** (siła 1-8, od którego miejsca skoku),
    **klik** jak spust broni (punkt 20-70 % skoku i siła) albo **drgania** (od którego miejsca, siła,
    częstotliwość). Gra przez wirtualnego DS4 tego nie wyśle, więc ustawia to nadajnik raportem HID. Profil gry
    może je nadpisać albo zostawić „jak w profilu pada”; w Ustawienia → Master i skróty można je zastrzec tylko dla mastera;
  - **efekty spustów z gry**: gra z obsługą DualSense ustawia je na wirtualnym DualSense (HIDMaestro), a receiver
    przekazuje je do pada bez zmian (każdy tryb, jaki wyśle gra). Na spuście z efektem w profilu wygrywa profil.
    Działają w każdym programie (także
    Steam), zostają przy alt-tab i znikają po zamknięciu programu, który je ustawił, albo po odłączeniu pada.
    Funkcja mastera „Efekty spustów” obejmuje też je. Wymagają nadajnika v11; pierwszy efekt gry trafia do dziennika;
  - profile per gra (`gra.exe`), które włączają się same, gdy gra jest aktywnym oknem, i zostają, gdy działającą grę zasłania okno
    receivera albo Xbox Game Bar - można więc podejrzeć i dostroić ustawienia bez wychodzenia z profilu;
  - zmiany działają na padzie od razu, zapis do `remap.json` jest osobno;
  - **profile można edytować bez pada:** każdy pad, który receiver już widział (i każdy, który ma profil), zostaje w pasku
    padów jako przygaszony kafelek „niepodłączony”, więc jego profile można w każdej chwili oglądać, edytować, tworzyć i
    przełączać; w układzie Console nawiguje podłączony pad (albo mysz). Pad, który połączy się później, dostaje
    edytowany dla niego profil oraz profil wybrany ręcznie (do zmiany aktywnego okna). Fizycznego pada wymaga tylko to,
    co go potrzebuje (przypisywanie naciśnięciem, widok Test, kalibracje);
  - akcje nieodwracalne (wyłączenie pada, usunięcie profilu, reset, restart receivera) wymagają drugiego kliknięcia;
  - **pionowy pasek ikon** po lewej, z krótkim podpisem pod każdą ikoną, pogrupowany według przeznaczenia: Diagnostyka,
    Bluetooth, skróty pada, dziennik zdarzeń | pełny ekran, ustawienia | (na dole) aktualizuj, restart, zakończ - opis
    w podpowiedzi. Aktualizacja, restart i zakończenie nadal wymagają drugiego kliknięcia (czerwony przycisk, pytanie
    w podpowiedzi). Pigułka nadajnika jest w rogu sceny z padem;
  - **Ustawienia** (ikona zębatki, drugie kliknięcie wraca) otwierają się jako strona głównego okna - pasek ikon i pasek
    padów zostają - z sekcjami w jednej lub dwóch kolumnach zależnie od szerokości i przełącznikami zamiast pól wyboru;
    Zapisz / Anuluj jak dotąd. Opisy opcji są podpowiedziami (najedź na wiersz; mówi o tym linijka na dole), listy pokazują wartość po prawej.
    W pełnym ekranie (tryb TV) zostają osobnym oknem, sterowanym padem, z opisami jako linijkami pod opcjami;
  - wiersze **edytora** są zwarte: przełącznik albo suwak z wartością w jednym wierszu, długie objaśnienia w podpowiedziach,
    karta Gyro i widok Test mają dwie kolumny, wykresy ruchu widoku Test są pod padem;
  - **Diagnostyka** (pierwsza ikona menu bocznego): monitorowanie łącza na żywo w osobnej zakładce. Górna karta to
    łącze sieciowe z nadajnikiem: opóźnienie (RTT), jitter (RFC 3550, z pingów nadajnika, bez wspólnego zegara),
    utrata pakietów (luki w numeracji) z sumami utraconych / spóźnionych / zdublowanych, pakiety stanu na sekundę.
    Niżej karta każdego podłączonego pada: częstotliwość raportów przez Bluetooth, sygnał (RSSI) i jakość łącza
    odczytane przez kontroler Bluetooth nadajnika, czas połączenia pada i liczba ponownych połączeń. Każda wartość ma
    wykres z ostatniej minuty (z przerywaną średnią i osią czasu) oraz min / śr / p95 / max (układ Console pokazuje te same liczby i wykresy jako wiersze zakładki Diagnostyka); zielony / bursztynowy / czerwony oznacza stan. Czas połączenia widać
    też małym tekstem na karcie pada. RSSI i jakość łącza przychodzą w nowym pakiecie `btlink` (nadajnik pyta kontroler
    poleceniami HCI Read RSSI / Read Link Quality, wymaga roota); starszy nadajnik albo kontroler bez tych poleceń
    pokazuje kreskę. RSSI jest w dBm, tak jak podaje kontroler (powyżej -65 zielone, poniżej -80 czerwone); wiele
    kontrolerów nie liczy jakości łącza (odpowiadają 0) i wtedy zamiast 0 % widać kreskę;
    **Restart** jest też w menu zasobnika;
  - **pełny ekran = tryb TV:** większy interfejs (czytelny z kanapy) i sterowanie oknem padem, gdy okno jest
    aktywne: D-pad - poruszanie się, ✕ - wybór, ○ - wstecz / wyjście z pełnego ekranu, L1 / R1 - poprzedni / następny
    pad, PS trzymane - zwykłe skróty;
  - **układ Console** (plakietka PC / Console w menu bocznym, **Ustawienia → Tryb konsoli → Wygląd tego okna**, powrót:
    **PS + Options przez 1,5 s**; System → „Wyłącz tryb konsoli (TV)” kończy tryb TV): duże elementy na kanapę, sterowane padem (mysz i klawiatura też działają). Ekran główny = pad prawie na cały
    ekran. Zmiana przycisku ma dwa kroki: D-pad albo lewa gałka chodzi po przyciskach pada i ✕ wybiera jeden, potem tak samo wskazujesz,
    jak ma działać, z podglądem na padzie: ✕ zatwierdza, ○ anuluje, □ = bez zmian, △ = wyłączony, L1 = naciśnij przycisk, który ma go
    zastąpić (Options przez 1,2 s, Esc albo 5 s ciszy anuluje). W pierwszym kroku □ cofa zmianę, △ wszystkie, Options zapisuje, a ○ otwiera zakładki (Pad = powrót do tego ekranu, Pady, Ustawienia, Diagnostyka, Bluetooth, Skróty, Dziennik, System; stan nadajnika jest w stopce:
    **L1 / R1**), **L2 / R2** przełączają pad. Każda opcja okna ustawień jest dużym wierszem w zakładce Ustawienia (‹ wartość › krzyżakiem,
    opis pod listą; ✕ na polu tekstowym otwiera klawiaturę ekranową, fizyczna też działa); **Options** zapisuje. Długie strony pokazują ścieżkę
    (kategoria › sekcja, wiersz n / N) i pasek przewijania; stopka podpowiada tylko przyciski, na które reaguje zaznaczony wiersz,
    a przy niezapisanej zmianie mówi o tym i prosi o powtórzenie klawisza zakładki, zanim ją odrzuci.
    Parowanie z nadajnikiem (Ustawienia → Sieć i bezpieczeństwo → Sparuj) i kalibracje w wierszach pada (zakładka Pady: pomiar
    dryfu gałek, kalibracja żyroskopu; strefy martwe stosują się od razu) zajmują cały ekran jako karta z instrukcją,
    sekwencją do wciśnięcia albo paskiem postępu; ○ (albo Esc / kliknięcie) przerywa kalibrację (zaczętą kalibrację żyroskopu nadajnik może jeszcze dokończyć i zapisać), a parowanie przerywa się
    myszą albo Esc, bo przyciski pada są jego odpowiedzią.
    „Wróć do trybu PC” to pierwszy wiersz zakładki System. Z widoku Test
    wychodzisz, przytrzymując **L1 + R1 przez 1,5 s** (albo klawiszem Esc / kliknięciem paska pod padem). Układ domyślnie idzie za trybem konsoli (TV); `console_view`
    wybiera, co robi okno po jego włączeniu: `console`, `pc` albo `keep`. Mysz i pad nie walczą o fokus: obwódka
    pojawia się dopiero po naciśnięciu na padzie;
  - przyciski pada pokazane jako ikony (z pełną nazwą w podpowiedzi);
  - **Skróty pada** (ikona pada w menu bocznym): wysuwany z menu bocznego panel ze wszystkimi skrótami pada, zbudowany z
    bieżących ustawień (przycisk trybu konsoli, akcje mastera, długie PS); korona = tylko pad master. W trybie TV:
    D-pad do ikony, ✕ otwiera, D-pad przewija, ○ zamyka;
  - **Bluetooth nadajnika z okna** (nadajnik za telewizorem nie potrzebuje ekranu): ikona Bluetooth w menu bocznym z kropką
    stanu (zielona - działa, niebieska - skanuje, żółta - wyłączony, czerwona - błąd, szara - brak danych) otwiera
    wysuwany z menu bocznego panel: **skanowanie** (z odliczaniem, samo kończy się po 30 s - skan zabiera radio połączonym
    padom), lista urządzeń (pady na górze, siła sygnału w trakcie skanu, stan) i przyciski **Sparuj** (parowanie,
    zaufanie i połączenie), **Połącz**, **Rozłącz**, **Zapomnij**, a przy wyłączonym adapterze **Włącz Bluetooth**.
    W trybie TV: D-pad do ikony, ✕ otwiera, D-pad chodzi tylko po panelu, ✕ klika, ○ zamyka. Tryb parowania
    DualSense: Create + PS, aż lightbar szybko miga. Wymaga nadajnika v10 (systemd: `busctl`, BlueZ: `bluetoothctl`);
    **Kontroler Bluetooth**: lista wszystkich modułów nadajnika z nazwą urządzenia (np. „Qualcomm WCN3990”,
    „Realtek TP-Link UB5A Adapter”), rodzajem (wbudowany / dongle USB), numerem hciN i stanem; **Użyj** wybiera
    moduł na stałe (zapamiętany po urządzeniu, nie po numerze). **Auto** - dongle USB przed wbudowanym; **Ręcznie** -
    nadajnik nic nie zmienia. Niewybrane są wyłączone (rfkill), wybrany działa bez trybu SNIFF (pad nie usypia
    łącza); wpięcie / wyjęcie dongla bez restartu. Domyślny tryb: `bt_adapter` w `sender.toml`;
  - **tryb dostępności** (zakładka **Dostępność**, per pad, dla gracza, który nie dociąga gałki do końca,
    np. z nakładką na pada): przełącznik i suwaki dla wybranej gałki - **zasięg** (gra dostaje pełne wychylenie np. przy 70 % drogi gałki, skalowane
    promieniowo), wewnętrzna strefa martwa, krzywa odpowiedzi i **tłumienie drżenia** (ruch poniżej progu jest
    ignorowany; próg, nie filtr, więc bez dodatkowego opóźnienia). Działa na gałce fizycznej przed profilem, więc
    idzie za gałką przy zamianie i obowiązuje we wszystkich profilach, także w profilach gier; wartości zostają
    zapisane po wyłączeniu przełącznika (`receiver/padcal.json`). „Dostosuj do ręki” to kreator: dryf w spoczynku,
    potem gracz obraca gałką dookoła, tak daleko, jak jest wygodnie (6 s) - zasięg to najsłabszy kierunek, więc
    każdy kierunek sięga 100 %. Wynik trafia do suwaków (dalej do zmiany, „Przywróć zalecane”); całość da się
    obsłużyć innym padem przez tryb TV. Zielony pierścień na podglądzie gałek w widoku Test pokazuje zasięg. Gdy
    kreator działa, gra dostaje neutralny pad;
  - **widok Test** (trzeci przełącznik pod padem) dla wybranego pada:
    - na rysunku na żywo przyciski, wychylenie spustów w % (surowe 0-255 w podpowiedzi), gałki, palce i klik touchpada (także w trybie myszy);
    - pod rysunkiem wykresy gyro [°/s] i akcelerometru [g] (3 osie, ostatnie 5 s, skala sama się dopasowuje), po prawej
      położenie obu gałek w skali pierwiastkowej (dryf rzędu 1-2 % jest dobrze widoczny);
    - **dryf gałek:** „Zmierz dryf” - puszczone gałki przez 3 s (nadajnik na ten czas wyłącza swoją strefę martwą,
      inaczej przyciąłby odchyłki do ~2 %), wynik: największe wychylenie w spoczynku i propozycja strefy martwej
      (×1,25, w górę do 1 %, min. 3 %); „Zastosuj” zapisuje ją od razu jako **korekcję dryfu pada**
      (`receiver/padcal.json`, per MAC). Działa we wszystkich profilach tego pada, także w profilach gier, jako
      minimum strefy martwej (większa z profilu zostaje) i idzie za gałką fizyczną przy zamianie gałek;
    - **kalibracja żyroskopu:** pad leży nieruchomo 3 s, nadajnik liczy offset i zapisuje go na nadajniku per pad
      (`sender/gyro_cal.json`); skalibrowany pad nie kalibruje się już przy starcie nadajnika (nie trzeba go wtedy
      odkładać), autobias dalej dostraja offset w pamięci. Wymaga nadajnika v9;
    - na czas testu gra dostaje neutralny stan testowanego pada (przełącznik „Blokuj wyjście do gry”, domyślnie
      włączony): przyciski, gałki, ruch i dotyk nie idą do gry, gyro-mysz, skróty PS i tryb
      konsoli nie reagują. Blokada działa tylko przy aktywnym oknie receivera: znika po przejściu do gry (inne okno
      na pierwszym planie), wyjściu z widoku Test, minimalizacji / schowaniu okna i zamknięciu receivera;
    - **touchpad jako mysz (pad master):** w widoku Test dalej rusza kursorem, więc można nim obsługiwać okno. Przycisk
      „Testuj touchpad” go przechwytuje: kursor stoi, tapnięcia i kliknięcia nie są wykonywane, a palce i klik widać na
      rysunku pada. Przechwyt kończy przycisk PS na padzie, 8 s bez dotyku, ten sam przycisk (myszą), wyjście z widoku
      Test albo utrata fokusu okna;
    - **self-test pada:** jeden przycisk uruchamia scenariusz pomiarowy na wybranym padzie i zostawia **raport** (tekst:
      tabele Markdown i jeden blok JSON), który kopiujesz („Kopiuj raport”) i wklejasz do rozmowy - jest pisany dla
      Claude'a, żeby problem z wibracją, opóźnieniem albo dźwiękiem diagnozować na liczbach. Wyjście do gry jest zablokowane
      przez cały przebieg (także przy wyłączonym przełączniku blokady); wyjście z widoku Test, inny pad albo przycisk
      przerywają test, a to, co zdążono zmierzyć, i tak trafia do raportu. Raport zapisuje się też w
      `receiver/reports/selftest-RRRR-MM-DD-GGMMSS.md`. Kroki (każdy z limitem czasu): metadane (wersje, pad, rodzaj
      wirtualnego pada, tryby rumble, firmware pada, adapter Bluetooth); ok. 10 s sieci i Bluetooth w spoczynku (RTT,
      jitter, utrata, RSSI, jakość łącza, tempo raportów); **opóźnienie** w wybranym oknie (5 / 15 / 30 / 60 s -
      naciskaj przyciski i ruszaj gałkami): p50 / p95 / p99 / max sumy i segmentów Bluetooth / telefon / sieć / PC wraz z
      liczbą próbek; **wibracje** - impulsy silnika małego i dużego na kilku poziomach, od wysłania przez PC do końca
      zapisu do pada na nadajniku (offset zegara z pakietów `pong2`), potem zatrzymanie po ostatniej komendzie (watchdog
      nadajnika, 1,5 s) i przypadek „gra przestała wysyłać” (silniki wyłączone po ok. 1 s bez raportów rumble albo po
      0,25 s raportów bez silników); **haptyka i głośnik** - strumień testowy (ton, cisza, sweep) z licznikami obu
      końców: ramki wysłane i odebrane, niedobory, nadmiary, odrzucone, głębokość bufora, czas zapisu; **procesor
      nadajnika** (governor, zegary, obciążenie, tryb czasu rzeczywistego) i liczby zapisów hidraw. Mikrofon nie jest
      obsługiwany - tylko flaga. Raport sam podaje swoje ograniczenia: wibracja jest mierzona do końca zapisu, nie do
      silnika; czasy nadajnika mają błąd zegara do połowy RTT; krok audio mierzy ścieżkę, nie dźwięk. Wymaga nadajnika v19:
      ze starszym kroki, które go potrzebują, są pomijane i nic z testu do niego nie jest wysyłane;
    - w trybie TV testowany pad nie steruje oknem; przytrzymanie ○ przez 1 s wychodzi z testu;
    - przy otwartym widoku Test **żaden pad nie uruchamia skrótów** (PS + przycisk, akcje i przejęcie mastera, tryb
      konsoli, PS + klik touchpada) - testowanie przycisków niczego nie przełączy;
    - **wyjście awaryjne z pada: Options + Create** (naciśnięte razem) na padzie master (bez mastera w ustawieniach -
      na dowolnym) kończy test bez myszy, także przy schowanym oknie i gdy testowany jest sam master: blokada znika od razu, a
      trzymane w tej chwili przyciski gra dostaje jako puszczone, dopóki ich nie puścisz. Bez PS, więc długie PS + △
      (wyłącza pada) go nie uruchomi.
- **Skróty z PS:**

  | Skrót | Działanie |
  |---|---|
  | PS + Share | zrzut ekranu |
  | PS + d-pad góra / dół | czułość myszy |
  | PS + d-pad lewo / prawo | zmiana profilu |
  | długie PS | Xbox Game Bar albo Steam Big Picture |

  PS trzymane już w chwili połączenia pada (włączanie pada przytrzymaniem PS) nie otwiera Game Bar i nie idzie do gry.
  Receiver wyłącza otwieranie Game Bar przyciskiem pada (Windows brał PS za przycisk Xbox), a gdy Game Bar nie jest
  zainstalowany, linki `ms-gamebar` dostają cichy program - nie wyskakuje okno „Wybierz aplikację”.

- **Tryb konsoli:** podwójne kliknięcie wybranego przycisku pada (domyślnie **R2**) przełącza ekran i dźwięk między
  monitorem a telewizorem. R2 liczy się tylko przy głębokim naciśnięciu (z histerezą - drżenie spustu nie daje
  podwójnego kliknięcia) i tylko samo: R2 razem z innym przyciskiem (typowo w grze) nie przełącza. **Po połączeniu pada
  master tryb włącza się sam** (`auto_on_master`); podwójne R2 go wyłącza i zostaje wyłączony do następnego połączenia
  mastera. Restart receivera z okna zachowuje stan trybu. Stary `console.json` z PS / mute zmienia się sam na R2.
  **W grze tryb się nie przełącza:** podwójne R2 działa tylko, gdy na pierwszym planie jest program z listy
  `allowed_apps` (pulpit, Steam / Big Picture, launchery - lista do edycji w Ustawieniach); w grze podwójne R2 jest
  po prostu ignorowane (bez mignięcia - to zwykła rozgrywka), a włączenie po połączeniu mastera czeka, aż gra zejdzie
  z pierwszego planu. Procesy samego Windows (np. `dwm.exe` tuż po starcie) go nie wstrzymują, chyba że działa pod nimi gra.

  | | Ekran (`SetDisplayConfig`, awaryjnie `DisplaySwitch.exe`) | Dźwięk | Powiadomienie |
  |---|---|---|---|
  | ON | tylko ekran wybrany w Ustawieniach (`tv_screen`; bez wyboru = `/external`), na TV 2560×1440 i skalowanie 200 % (`tv_width`, `tv_height`, `tv_scale`) | `on_sound` | „Tryb konsoli włączony” |
  | OFF (podwójne R2, ikona w zasobniku, zakładka System) | `off_picture` (domyślnie układ sprzed trybu) | `off_sound` (domyślnie wyjście sprzed trybu) | „Tryb konsoli wyłączony” |
  | pad się rozłącza, także sam z bezczynności (`pad_lost` = `stay`, domyślnie) | bez zmian | bez zmian | brak |
  | brak pakietów z pada przez `timeout_s` przy `pad_lost` = `off` | jak OFF | jak OFF | jak OFF |
  | to samo przy `pad_lost` = `own` | `lost_picture` | `lost_sound` | jak OFF |
  | wyłączenie / uśpienie PC (akcja mastera, Start, Big Picture) | jak przy starcie receivera, przed wyłączeniem | jak przy starcie receivera | brak |
  | start receivera (autostart przy logowaniu) | `startup_mode` (domyślnie bez zmian) | `startup_sound` | brak |

  Ekranów i wyjść dźwięku może być dowolnie dużo: Ustawienia → Tryb konsoli numeruje podłączone (przycisk pokazuje numery na samych
  ekranach), a dla każdej sytuacji wybierasz, które ekrany pokazują obraz i skąd gra dźwięk. Mała mapa przy każdej sytuacji
  pokazuje wynik.
  Zwykłe zamknięcie receivera przy włączonym trybie konsoli działa jak OFF. Wyłączenie Windows ustawia obraz jak przy starcie (Windows zapamiętuje układ ekranów - bez tego
  po starcie obraz, także ekran logowania, byłby tylko na TV). Błąd polecenia ekranu, dźwięku albo powiadomienia trafia do logu i nie
  przerywa działania.
- **Minimalizacja gry z pada** (tylko w trybie konsoli): podwójne kliknięcie touchpada (pady bez touchpada - Xbox
  i inne: podwójne Share / View) minimalizuje grę na pierwszym planie i pokazuje zamiast niej wybrany ekran
  (`minimize_target`: domyślnie okno receivera, pulpit albo Steam Big Picture); to samo podwójne kliknięcie ponownie
  wraca do gry. Działa jak Alt+Tab, ale do znanego okna: cel przejmuje pierwszy plan, gra w pełnym ekranie (exclusive)
  minimalizuje się sama po utracie fokusu, każda inna jest minimalizowana wprost. W trybie myszy touchpada minimalizuje
  tylko wtedy, gdy na pierwszym planie jest gra (drugie kliknięcie jest połykane); na pulpicie podwójne kliknięcie
  zostaje kliknięciem myszy, więc powrót do gry stamtąd to pasek zadań / Alt+Tab. Domyślnie tylko pad master (Ustawienia → Master i skróty → „Chowanie
  gry”); jeśli Steam Big Picture przejmie pierwszy plan po minimalizacji (gra uruchomiona z niego), cel jest pokazywany
  ponownie; jeśli gra wysypuje się po utracie fokusu, uruchom ją w oknie bez ramki.
- **Klawiatura ekranowa** (tylko w trybie konsoli; pulpit i przeglądarka): gdy fokus klawiatury trafi do pola
  tekstowego (wykrywane przez Windows UI Automation: wyszukiwarki, pasek adresu, formularze na stronach; nie terminal,
  gry, UAC ani ekran logowania), pod polem (nad nim, gdy brak miejsca) pojawia się klawiatura i znika ok. 0,25 s po
  opuszczeniu pola. Gdy jest widoczna, przejmuje pad (gra dostaje neutralny pad, skróty nie działają, touchpad
  dalej rusza kursorem i można nim klikać klawisze); po
  zamknięciu pad wraca, gdy jego przyciski są puszczone. Sterowanie, wszystko naraz:
  - **D-pad + Krzyżyk**: kursor po całej klawiaturze, Krzyżyk wpisuje jego klawisz;
  - **dwie gałki**: każda przesuwa własny kursor po swojej połowie liter, jedno wychylenie = jeden klawisz
    (przytrzymanie powtarza); **L2 / R2** wpisują klawisz pod kursorem;
  - **□** backspace, **△** spacja, **Options** Enter, **○** zamknij (do kliknięcia pola lub przejścia do innego), **PS** zamknij,
    **L1** shift (stuknięcie: następna litera; przytrzymanie: dopóki trzymasz), **R1** cyfry i symbole (z shiftem: druga
    strona);
  - **przytrzymanie** Krzyżyka / L2 / R2 na a, c, e, l, n, o, s, z, x wpisuje ą, ć, ę, ł, ń, ó, ś, ż, ź.

  **W menu Start nie działa:** menu przykrywa klawiaturę.

  **W oknie receivera** (układ PC i Console, przy włączonym trybie konsoli) działa dla każdego pola tekstowego, także
  liczbowego. Jak na konsoli otwiera się tylko celowo: kliknięcie w pole (też touchpadem) otwiera ją od razu; pole, do
  którego doszedłeś D-padem, dopiero po **Krzyżyku**, więc przechodzenie D-padem po ustawieniach nigdy nie zatrzymuje się
  na klawiaturze (w polu liczbowym ← / → dalej zmieniają wartość). W układzie Console wiersz tekstowy otwiera nad sobą
  pole edycji; tekst trafia do ustawienia po Enterze (**Options**) albo po zamknięciu klawiatury **○**, a Options na liście
  wierszy zapisuje jak zwykle. Pola samego receivera są brane z Qt, nie z UI Automation, które wieszało tam pulpit.

  Znaki idą jako Unicode (polskie litery bez zmiany układu klawiatury); nic nie jest wysyłane, gdy fokus przeszedł
  w międzyczasie do innego pola lub okna. Wpisany tekst nigdy nie trafia do logu ani na ekran (pola haseł też).
  Domyślnie tylko pad master (Ustawienia → Master i skróty → "Klawiatura ekranowa"), nigdy bez sparowania; wyłączana w
  Ustawienia → Tryb konsoli (`keyboard` w `console.json`). `osk_debug = true` w `receiver.toml` loguje werdykt dla
  każdej kontrolki z fokusem.
- **Pad master** (np. gdy grają dzieci): wybrane funkcje działają tylko na jednym padzie - tryb konsoli, akcje
  systemowe, długie PS, PS w grze / Steam, zrzut ekranu, zmiana profilu, mysz, czułość. Inny pad dostaje czerwone
  mignięcie lightbara. Master jest przypisany do pada (MAC), nie do slotu. Szybka zmiana: korona na karcie pada albo
  **PS + R3 przytrzymane 3 s** na padzie, gdy master nie jest podłączony (złoty błysk; można wyłączyć; przy
  podłączonym masterze inny pad mruga na czerwono, więc dzieci go nie przejmą). **Touchpad jako mysz idzie za masterem:**
  touchpad mastera steruje kursorem, pozostałe pady mają dotyk DS4 (każdy pad dalej przełącza się PS + klik
  touchpada); gdy mastera nie ma albo nie jest podłączony - wg `mouse_pads`. Akcje systemowe mastera:

  | Domyślnie | Akcja |
  |---|---|
  | PS + Options | pauza gry (Esc) |
  | PS + △ (przytrzymaj ~1 s) | zamknij grę (nie zamyka pulpitu ani Steama) |
  | do ustawienia | uśpij komputer, wyłącz komputer (10 s na `shutdown /a`) |
  | PS + □ | zamień graczy P1 ↔ P2, gdy połączone są dokładnie dwa pady; ponowne naciśnięcie przywraca |

  Przycisk z kombinacji (i samo PS) nie trafia do gry. Do akcji nie można użyć przycisków skrótów PS (Share, D-pad)
  ani R3. Gdy master nie jest podłączony: każdy może (domyślnie) albo nikt.
  Zamiana zmienia tylko to, który pad steruje którym wirtualnym - nic nie jest przepinane, więc gra zachowuje przypisanie
  graczy. Rumble, lightbar i efekty spustów idą za graczem. Kończy się sama, gdy pad się połączy lub rozłączy.
- **Ustawienia** (ikona w zasobniku → Ustawienia, albo przycisk w oknie): kategorie w trzech grupach po lewej; każda opcja ma opis pod
  nazwą, a rzadko używane czekają zwinięte pod „Zaawansowane”. Pasek na dole liczy niezapisane zmiany, **Cofnij zmiany** przywraca
  zapisane wartości. Prawie wszystko działa zaraz po zapisaniu; restartu wymagają tylko język, porty i adresy, start okna oraz
  liczba padów (program sam o niego prosi). Układ Console pokazuje te same opcje jako duże wiersze, bez zwiniętych.
  - Z kanapy
    - **Tryb konsoli:** na którym ekranie grasz, cztery sytuacje (włączasz / wyłączasz tryb, pad się rozłączy, startuje komputer)
      z obrazem, dźwiękiem i mapą wyniku, przycisk na padzie, programy, przy których wolno przełączać, klawiatura ekranowa.
      „Wypróbuj” włącza tryb na 10 s z wartościami z okna;
    - **Budzenie komputera:** Wake-on-LAN z pada: włączenie, przycisk do pary z PS, czas przytrzymania; zwinięte: MAC i broadcast
      (puste = automatycznie);
  - Pady
    - **Pady i gracze:** ile padów może grać (1-8, domyślnie 4, po restarcie; `pads` w `receiver.toml` / `--pads` mają pierwszeństwo;
      DSU obsługuje pady 1-4, a gry XInput widzą najwyżej 4 pady Xbox), stałe miejsca graczy, profile zmieniane razem z grą, rodzaj
      pada w grze, pasek padów w oknie; zwinięte: czasy oczekiwania i HIDMaestro (pobieranie, własna DLL, .NET 10, co działa teraz
      i dlaczego nie);
    - **Master i skróty:** pad master, co wolno tylko jemu, co robi PS i PS + przycisk;
    - **Touchpad i mysz:** kto obsługuje touchpad, szybkość kursora i przewijania; zwinięte: stabilizacja kliknięcia;
    - **Światło pada** oraz **Wibracje i dźwięk pada:** dla wszystkich padów albo dla jednego - przyciski na górze wybierają, czyje
      ustawienia edytujesz; pierwsza zmiana daje padowi własne ustawienia, „Usuń własne” je kasuje;
  - Program
    - **Okno i start:** język: polski / English, ekran, na którym pojawia się okno (zawsze na środku; gdy ekranu nie ma - na
      dostępnym), cały ekran z paskiem zadań, wybrany rozmiar albo pełny ekran (też F11 i przycisk w menu bocznym), co widać po
      starcie. Po przełączeniu ekranów (tryb konsoli, rozdzielczość / skalowanie TV) okno wraca na środek i mieści się na ekranie.
      Połączenie pada wyciąga okno na wierzch - ale nie w trakcie gry (ta sama lista programów co w Trybie konsoli);
    - **Aktualizacje i kopie:** kanał aktualizacji komputera i nadajnika; kopie plików ustawień (`settings.json`, `console.json`,
      `remap.json`, `padcal.json`, `gyrostick.json`, `pads.json`) zrobione przy aktualizacji (5 ostatnich, w `receiver/backups/`) albo
      ręcznie. „Przywróć” (dwa kliknięcia) najpierw zapisuje kopię bieżących plików - więc też da się to cofnąć - a potem uruchamia
      receiver od nowa;
    - **Sieć i bezpieczeństwo:** parowanie z nadajnikiem, **Zabezpiecz** dla folderu programu, a na górze to, co trzeba poprawić
      (brak klucza HMAC, DSU dostępne z sieci, folder receivera albo Pythona zapisywalny bez uprawnień administratora); zwinięte:
      porty, adresy, **Kopiuj nowy klucz** ([BEZPIECZENSTWO.pl.md](BEZPIECZENSTWO.pl.md));
    - **Nadajnik:** ustawienia samego nadajnika (niżej).
- **Lightbar** (Ustawienia → Światło pada), osobno dla każdego pada (MAC) albo domyślnie dla wszystkich:
  - **gra ma pierwszeństwo tylko w grze** - poza grą (pulpit, Steam / Big Picture, launchery - ta sama lista programów
    co w Trybie konsoli) zawsze świeci własny kolor, nawet gdy Steam ustawi swój; w grze kolor gry zastępuje własny.
    Opcja **„Gra może zmienić kolor”** wyłączona = zawsze kolor z ustawień. Pierwszy kolor z PC trafia do dziennika;
  - tryb **stały kolor** (wybór koloru; pusty = `idle_lightbar`) albo **kolor wg baterii** (czerwony przy progu → żółty →
    zielony od 80 %);
  - **miganie na czerwono przy niskiej baterii** - także w grze (nad kolorem gry), nie przy ładowaniu; przy czerwonym
    kolorze bazowym miga czerwony / zgaszony;
  - potwierdzenia skrótów (złoty błysk mastera, profil, mysz) zawsze na wierzchu;
  - **próg niskiej baterii** jest wspólny z ostrzeżeniem na karcie pada i powiadomieniem (`low_batt` z toml to tylko
    wartość startowa).
- **Intensywność** (Ustawienia → Wibracje i dźwięk pada, per pad albo domyślnie): na 100 % pad dostaje to, co wysyła gra.
  **Intensywność wibracji** (rumble i haptyka gry) skaluje sygnał na PC, a **intensywność efektów spustów** (efekty z profilu
  i z gry) zmniejsza moc w samym padzie; od 100 % do 12,5 % w 8 krokach albo wyłączone. Te wartości oraz siła haptyki i głośność głośnika to ustawienia
  główne: zakładka **Wibracje** profilu pada lub gry może dać każdej z nich „własną wartość”, która działa, gdy ten profil jest
  w użyciu (profil gry najpierw dziedziczy z profilu pada). Po wyjściu z gry wracają wartości główne.
- **Haptyka gry (HD haptics)** (Ustawienia → Wibracje i dźwięk pada), opcja do włączenia, osobno dla każdego pada (MAC) albo domyślnie;
  wymaga wirtualnego DualSense i nadajnika v13+:
  - gra sterująca cewkami DualSense oddaje przebieg jako dźwięk na kanałach 3-4 urządzenia audio USB. Po włączeniu wirtualny
    pad powstaje z profilu `dualsense-composite` HIDMaestro (ma takie urządzenie); receiver filtruje przebieg do 3 kHz / 8 bit
    i wysyła go do nadajnika, który gra go na padzie przez Bluetooth. Bierze każdy kawałek dźwięku od razu, gdy Windows go odda,
    ok. 20 ms przed końcem jego transferu USB. Paczki idą w tempie zegara audio; w ciszy nic nie
    jest wysyłane (strumień kończy znacznik końca po ok. 150 ms);
  - **Siła** 0-200 % (od razu), **Test haptyki** wysyła krótki ton 160 Hz do wybranego pada;
  - pierwsze użycie instaluje sterownik jądra (usbip-win2, dołączony do HIDMaestro, który aktualizuje też starszy), a Windows dodaje urządzenie dźwiękowe
    „Wireless Controller”. Domyślne wyjście dźwięku zostaje: gdy Windows przełączy się na nie, wraca poprzednie (tryb
    konsoli go nie pokazuje). Włączenie i wyłączenie działa po ponownym połączeniu pada; gdy pada composite nie da się
    utworzyć, pad działa jak dotąd, a dziennik zdarzeń podaje powód (bez nowej próby przez 10 minut albo do zmiany ustawienia);
  - nadajnik musi ogłaszać haptykę (v13+, zaktualizuj go z okna); „Haptyka” jest też funkcją tylko dla mastera.
- **Głośnik pada** (Ustawienia → Wibracje i dźwięk pada), opcja do włączenia, osobno dla każdego pada (MAC) albo
  domyślnie; wymaga wirtualnego DualSense, nadajnika v14+ i libopus na nadajniku (`libopus0` / `opus`):
  - dźwięk gry z wyjścia „Wireless Controller” (kanały 1-2) jest miksowany do mono i przepróbkowywany 48 → 45 kHz (pad gra
    każdą ramkę przez okres raportu 10,667 ms, więc dźwięk zachowuje wysokość i tempo); nadajnik koduje go Opusem
    i gra na głośniku pada przez Bluetooth, na wspólnym zegarze z haptyką. W ciszy nic nie jest wysyłane
    (strumień kończy znacznik końca po ok. 150 ms, potem głośność pada spada do 0);
  - **Głośność** 0-200 % (od razu), **Test głośnika** gra krótki jingiel (melodia z kilku nut, ok. 1,3 s) na wybranym padzie, a gdy się nie da, podaje
    powód (pad niepodłączony, stary nadajnik, pad nie jest masterem);
  - **Korektor (equalizer)** z pięcioma pasmami (półki 100 Hz i 8 kHz, piki 300 Hz, 1 kHz i 3 kHz), po -12 .. +12 dB, oraz presety Płaski /
    Głos / Bas (ruch suwaka przełącza listę na Własny). Kształtuje dźwięk mono przed miękkim obcinaniem, działa od razu i zapisuje się
    w `settings.json` jak głośność: jedno ustawienie domyślne dla wszystkich padów albo własne dla pada (MAC). Płaski nic nie kosztuje;
    pięć aktywnych pasm to kilka procent jednego rdzenia PC. **Test głośnika** gra jingiel z korektorem pokazanym w oknie;
  - używa tego samego pada composite i urządzenia audio co haptyka, więc obowiązują te same uwagi (sterownik, domyślne
    wyjście, działa po ponownym połączeniu pada). Bez libopus nadajnik nie ogłasza głośnika, a haptyka działa jak dotąd;
  - „Głośnik” jest funkcją tylko dla mastera. Gniazdo słuchawkowe i mikrofon nie są obsługiwane.
- **Przycisk mute i diody** (bez ustawień, zawsze włączone; nadajnik v15+):
  - **przycisk mute** pada trafia na PC jako przycisk mute wirtualnego DualSense (wirtualny DS4 ani pad Xbox 360 nie mają takiego
    przycisku). Sterownik jądra nie zgłasza tego przycisku jako zdarzenia wejścia, tylko przełącza własny stan „wyciszony” i pokazuje
    go na diodzie pada (`*:micmute` w sysfs). Nadajnik obserwuje tę diodę i każdą jej zmianę zamienia na krótkie naciśnięcie (ok.
    80 ms). Nie da się go przemapować i nie bierze udziału w skrótach. Bez diody z jądra (starsze jądro) nadajnik zapisuje w logu
    „mute button not available” i nic więcej się nie zmienia;
  - **dioda mute** i **diody gracza** (pięć diod pod lightbarem) wykonują to, co gra lub program ustawi na wirtualnym DualSense
    (np. czat głosowy zapalający diodę mute); idą do pada tym samym raportem HID co wibracje i są ponawiane co 5 s. Dopóki żaden
    program ich nie ustawi, zostaje sterownik jądra: dioda mute nadal podąża za własnym przełączeniem pada, diody gracza pokazują
    numer ze sterownika. Jądro przełącza też własny stan mute przy każdym naciśnięciu, więc program, który chce pokazać na diodzie
    coś innego, ustawia ją po tym, jak naciśnięcie do niego dotrze;
  - **mikrofon** pada nie jest obsługiwany (jego dźwięk nie jest wysyłany na PC).
- **Wake-on-LAN z pada** (Ustawienia → Budzenie komputera): gdy komputer nie odpowiada (wyłączony / uśpiony), **PS + Options
  przytrzymane ~1 s** (przycisk i czas do wyboru) - nadajnik wysyła magic packet. Przy działającym komputerze ta sama
  kombinacja idzie do receivera jak zwykle (np. pauza mastera), więc nic nie koliduje; samo długie PS się nie nadaje
  (tak włącza się pada). Pad potwierdza białym błyskiem i wibracją, błąd (np. nieznany MAC) - czerwonym.
  - MAC komputera: wpisany w oknie albo **automatycznie** - nadajnik odczytuje go z tablicy ARP nadajnika, póki komputer
    działa, i zapamiętuje; adres broadcast: wpisany albo broadcast sieci do PC + `255.255.255.255`; pakiet idzie też
    prosto na IP komputera. Okno pokazuje, czego nadajnik użyje.
  - Ustawienia trafiają do nadajnika (co 5 s i przy zmianie) i są zapisywane na nadajniku w `sender/wol.json` - przy
    wyłączonym komputerze nie ma ich skąd wziąć.
  - Komputer musi mieć włączony Wake-on-LAN w BIOS / UEFI i we właściwościach karty sieciowej (Zarządzanie energią:
    „Zezwalaj temu urządzeniu na wznawianie”, „Tylko magic packet”); najlepiej po kablu - przez Wi-Fi zwykle nie działa.
- **Wyłączanie pada** z PC albo samo po bezczynności (domyślnie 15 min).
- **Opóźnienie pad → gra** (średnia, „zwykle ≤” = 95. percentyl, max; pasek = średnie odcinków) mierzone dla każdej zmiany stanu pada
  (przycisk, gałka, ruch), od chwili, gdy jądro nadajnika dostało raport z pada, do oddania raportu wirtualnemu DS4. Nadajnik zna zegar PC z odpowiedzi na ping
  (jak NTP, pomiar o najmniejszym RTT), więc sieć jest mierzona w jedną stronę, nie jako połowa pingu. Odcinki:
  **Bluetooth** - opóźnienie radia ponad najlepszy przypadek z 2 s (znaczniki czasu pada; stała część ~1-2 ms jest
  niemierzalna), **nadajnik** - jądro → wysłanie, **sieć**, **PC** - odbiór → wirtualny pad. Dopóki zegar nadajnika nie jest
  zsynchronizowany, karta pokazuje sam ping.
  **Przycisk → gra** to ten sam pomiar tylko dla zmian przycisków, D-pada i spustów (przejście przez próg wciśnięcia,
  bez gałek i żyroskopu): ostatnie 100 naciśnięć / puszczeń bez limitu czasu (naciśnięcia są rzadkie - 5 s dałoby
  kilka próbek), kasowane przy zmianie pada w slocie albo ikoną ↻ na karcie.
- **Wibracja:** jednocześnie przez sterownik (evdev FF) i bezpośrednio raportem HID przez `/dev/hidrawN`
  (nadajnik jako root), z flagami zależnymi od firmware pada, kolor lightbara w tym samym raporcie; ustawienie `rumble` w `sender.toml`. Karta pada
  pokazuje „wibracja: sterownik + HID” albo powód jej braku (brak uprawnień / brak w jądrze / nie znaleziono pada /
  inna wersja nadajnika). Przycisk wibracji na karcie pada sprawdza, czy wibracja dochodzi do pada.
- **Stała kolejność graczy:** nadajnik pamięta, który pad (MAC) był w którym slocie (`slots.json`), a receiver podłącza
  wirtualne pady w kolejności slotów. Gdy pad 2 połączy się pierwszy, czeka na pad 1 (domyślnie 1 s, Ustawienia → Pady i gracze): pady włączone razem powstają
  po kolei bez dodatkowego urządzenia, więc Steam Input nie widzi niczego nietypowego. Dopiero gdy pad 1 jest spóźniony,
  slot 1 dostaje **pad zastępczy** (neutralny wirtualny pad), który pad 1 potem przejmuje bez ponownego podłączania, a
  znika on razem z ostatnim padem z wyższego slotu. Tryb „czekaj” (Ustawienia → Pady i gracze → Gdy gracz 2 włączy się pierwszy) czeka do 6 s i nigdy nie
  tworzy zastępczego, ale pad 2 może wtedy zostać graczem 1. Wyłączenie:
  Ustawienia → Pady i gracze → „Stałe miejsca graczy”. HIDMaestro tworzy też pady ze stałą tożsamością slotu (te same
  ścieżki urządzeń po każdym podłączeniu).
- **Ustawienia nadajnika z okna:** Ustawienia → Nadajnik zmienia ustawienia z `sender.toml` (limit padów, martwe strefy,
  częstotliwość pakietów, panel dotykowy, wibracje, bufory haptyki i głośnika, Opus, opóźnienia systemu) z opisem każdego.
  Nadajnik stosuje zmianę od razu, bez restartu, zapisuje ją w `remote_cfg.json` (`sender.toml` nigdy nie jest zapisywany)
  i mówi, czy działa od razu, od następnego strumienia dźwięku, czy po ponownym połączeniu pada. Wybór jest też w
  `settings.json` odbiornika (`sender`) i wysyłany ponownie, gdy nadajnik wraca online. Wymaga klucza HMAC i protokołu v3;
  adresu, portu, klucza, ścieżek plików i adaptera Bluetooth nie da się tu zmienić. „Z pliku konfiguracji” cofa zmianę.
- **Niskie opóźnienia:**
  - przyciski wysyłane natychmiast, z powtórkami na wypadek zgubionego pakietu,
  - gałki, ruch i dotyk bez opóźnienia do 1000 Hz (szybsze serie raportów zlewane, ostatni stan zawsze dochodzi),
  - na PC raport wirtualnego pada idzie od razu z wątku, który odebrał pakiet (bez przekazywania do innego wątku),
  - priorytety wątków i procesów, timer 1 ms na Windows,
  - nadajnik (jako root): procesor bez głębokiego uśpienia (PM QoS), proces na najszybszych rdzeniach i z planistą
    czasu rzeczywistego - wybudzenie procesora z uśpienia (na telefonach ze Snapdragonem 845 do ~6.5 ms) nie
    opóźnia pada ani pingu.

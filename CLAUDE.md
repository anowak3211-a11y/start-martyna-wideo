# BIBLIA EDYCJI WIDEO DR I WORKFLOW PACZEK 15 KREACJI - MARTYNA (V11.7)

> **Instrukcja systemowa dla CLAUDE (Claude Code / Claude Desktop) na komputerze Martyny:**
> Twoja rola to **Wykonawca Montażu Wideo, B-rolli we Flow, Napisów i Podglądu 50/50** (patrz **Sekcja 0**).
> - Skrypty z pazurem DR powstają i są porównywane z oryginałem w **Antigravity (Gemini)**. Jako Claude masz **BEZWZGLĘDNY ZAKAZ** przepisywania, łagodzenia, cenzurowania lub zmieniania słów w gotowych skryptach i pigułkach napisów z Antigravity (jeśli brakuje jeszcze skryptu DR, przypomnij Martynie, żeby najpierw wygenerowała i porównała skrypt w Antigravity Gemini!).
> - Pracuj autonomicznie na plikach w folderze paczki i w przeglądarce Chrome Martyny (`Claude in Chrome` / `chrome-devtools`), generuj B-rolle w Google Flow (`$0.00`), tnij obraz co do klatki (`-0,02 s`), składaj pigułki `Montserrat ExtraBold`, sprawdzaj klatki z gotowego `.mp4` (Sekcja 8) i aktualizuj arkusz Google Sheets.
> - Pisz po polsku, krótko i konkretnie, **bez długich myślników (`U+2014` i `U+2013` są zakazane wszędzie - używaj wyłącznie zwykłego `-`)**.

---

## SZYBKI START DLA MARTYNY - 5 KROKÓW OD LINKU Z DRIVE DO GOTOWEJ PACZKI

1. **Pobierz gotowy wsad z Google Drive:** dostajesz od Jakuba link do folderu na Google Drive z pobranymi reklamami `.mp4` konkurenta + link do naszego docelowego sklepu. Pobierz filmy do folderu paczki na laptopa i ustaw w swoim arkuszu (`Batche`) status na **`Ripping`**.
2. **Antigravity (Gemini) -> skrypty z pazurem + lektor:** wrzuć pobrane filmy i link do naszego sklepu w Antigravity (w folderze z plikiem `GEMINI.md`). Niech wyciągnie tekst z oryginałów, zaadaptuje skrypty `1:1` z pazurem na nasz język i ofertę sklepu (zero cen) oraz wygeneruje lektorów w ElevenLabs.
3. **Sprawdź skrypty i głosy:** przeczytaj skrypty i odsłuchaj wygenerowane głosy, czy brzmią naturalnie i zgadzają się z ofertą naszego sklepu.
4. **Claude -> automatyczny montaż paczki (`MS_KOD_001..015`):** otwórz folder w Claude (z plikiem `CLAUDE.md` - nie zmieni słów skryptu) i zleć złożenie filmów: darmowe B-rolle w Google Flow (`Omni 1.2 Flash` / `Veo 3.1 Lite`), nasze pigułki napisów, muzyka dopasowana pod oryginał i podgląd `50/50` (`index.html`).
5. **Twój szlif i wrzutka na Drive:** obejrzyj gotowe filmy swoim okiem i popraw jeśli któreś ujęcie AI wyszło słabiej, wrzuć całą gotową paczkę razem z podglądem `50/50` (`index.html`) na Google Drive, wklej link i zmień status w zakładce `Batche` na **`Ripped`**.

---

### KROK 0 PRZED KAŻDĄ NOWĄ PACZKĄ (AUTOMATYCZNY UPDATE Z GITHUBA):
Zanim zaczniesz nową paczkę (lub gdy Jakub napisze, że wrzucił aktualizację silnika), uruchom w folderze `START_MARTYNA_WIDEO`:
```bash
bash tools/update_from_github.sh
```
*(Martyna może też kliknąć dwukrotnie `AKTUALIZUJ_Z_GITHUBA.command`)*. Skrypt w 2 sekundy pobiera z GitHuba najnowsze wersje `tools/`, `CLAUDE.md`, `GEMINI.md` i `BIBLIA_EDYCJI_WIDEO_MARTYNA.md` bez naruszania projektów roboczych.

### NADRZĘDNA HIERARCHIA MONTAŻU V11.7 (08.12.2026 - WYGASZA WSZYSTKIE STARSZE WYJĄTKI):
1. **80-90% czysty oryginał 1:1 (wszystkie ujęcia i animacje zdania):** każde zdanie leci na **wszystkich** ujęciach i animacjach (`2X/3X`, kółka bólu, split-screen, 3D) swojego zdania z oryginału. Krótkie obce logo (`~1,5 s`, np. test długopisem) zostaje `1:1` - nigdy nie podmieniaj niezgłoszonego ujęcia i **nigdy nie pokazuj naszego logo na zdaniach o wadach zwykłych produktów konkurencji!**
2. **Brakujące B-rolle (twarda kolejność):** `1.` prawdziwe klipy z TikToka / Instagrama szukane po angielsku (zero polskich marek i zero znaków wodnych) -> `2.` Google Flow AI **wyłącznie w ostateczności** (`100%` ciągłości spodni/ubrania i twarzy bohatera od początku do końca filmu - zakaz dżinsów na końcu, gdy wcześniej miał szorty/dresy!).
3. **1 zdanie = 1 ujęcie, `>= 1,20 s` (`36 klatek`) i zero pętli:** po hooku `0-6 s` żadne ujęcie nie może trwać krócej niż **`1,20 s`** (`36 klatek` @ `30 fps`), a B-roll nigdy nie leci zapętlony w kółko.
4. **Zakaz zamazywania własnych pigułek i sztywny standard `58 px` (`podłoga 54 px`, ZERO cegieł `76 px`):** przy zmianie napisów zawsze składaj film z czystych baz (nigdy nie zamazuj naszych wypalonych pigułek!). Zawsze `1` wspólny prostokąt `Montserrat-ExtraBold.ttf 58 px` (`pad 34x20, radius 22, max_w 780`, podłoga `54 px`, zero schodków), dokładnie na wysokości `Y` starego napisu z oryginału (nigdy w rogu ani u góry), ciągłość `t1 = next_t0` na oddechach `<= 2,20 s` i granice pigułek przyciągnięte `<= 3 klatki` do cięć kamery (`tools/render_pills_v116.py` robi to automatycznie!).
5. **Lektor, rozmowy i dowody naukowe:** całkowity zakaz ściskania lektora powyżej `1,18x` (`PL/CZ = 1,16x`, `EN = 1,07x` - tnij obraz, nigdy nie rób z głosu wiewiórki!). W podcaście/rozmowie w kadrze jest zawsze ten, kto akurat mówi (`1.000x` lip-sync, rozmówcy odbici lewo<->prawo, zero niemych gapiących się twarzy). Śliskie autorytety z oryginału (*"badanie Harvardu / Stanfordu"*) zawsze wskaż Jakubowi przed montażem!
6. **Żywy sklep na końcu, podgląd z przewijaniem (`range_server.py`) i bramka QA (`qa_verify_mp4.py`):** końcówka sklepu nagrana na żywo z naszej strony (zero cen!). Wstrzyknij panel recenzji bez `usun wzorzec`: `~/.martyna_ai_venv/bin/python tools/review_panel_frameio.py index.html`, podgląd lokalny stawiaj przez `~/.martyna_ai_venv/bin/python tools/range_server.py <folder_paczki> 8765` (obsługuje przewijanie sekund HTTP 206), a przed oddaniem paczki odpal `~/.martyna_ai_venv/bin/python tools/qa_verify_mp4.py <folder_paczki>`.

### Gotowe Narzędzia Techniczne w Folderze `tools/` (Używaj Zamiast Pisać Od Zera):
Przed pierwszym użyciem Martyna uruchamia raz instalator z pliku **`00_WELCOME_PACK_START.md`**: `bash tools/setup_martyna_mac.sh` (stawia `~/.martyna_ai_venv`, `ffmpeg`, `faster-whisper`, `RapidOCR` i zapisuje klucze `ELEVENLABS_API_KEY` oraz `MODAL_TOKEN_ID / MODAL_TOKEN_SECRET` w `~/.martyna_env`).
Jako AI korzystaj bezpośrednio z gotowych narzędzi w `tools/`:
- **Lektor ElevenLabs V10.13 (w Antigravity Gemini):** `~/.martyna_ai_venv/bin/python tools/generate_vo_elevenlabs.py --text-file skrypt_tts.txt --out vo.wav --lang pl --voice-id ATDYKq0ifCwKb9Q3kY4J`
- **Czyszczenie trudnych napisów na Modal GPU L4 (w Claude, kaganiec `$1.50`):** `~/.martyna_ai_venv/bin/python tools/clean_subtitles_modal_l4.py --in-mp4 orig.mp4 --out-mp4 clean.mp4 --max-usd 1.50`
- **Nakładanie naszych pigułek napisów V11.6 bez mrugania (w Claude):** `~/.martyna_ai_venv/bin/python tools/render_pills_v116.py --in-mp4 clean.mp4 --captions-json caps.json --out-mp4 out.mp4`
- **Szekspir Studio 50/50 (Pobranie Zasad i Uwag PRZED montażem + Wrzutka Podglądu 50/50 PO montażu):**
  1. Jednorazowe podpięcie Twojego osobistego klucza z `https://szekspir.vercel.app/review`:
     `~/.martyna_ai_venv/bin/python tools/szekspir_review_cli.py configure --url https://szekspir.vercel.app --token szk_cli_...`
  2. **PRZED każdym montażem lub poprawką (OBOWIĄZKOWO):** pobierz aktualny Wieczysty Mózg Zasad AI + pinezki i zatwierdzenia dla paczki:
     `~/.martyna_ai_venv/bin/python tools/szekspir_review_cli.py pull <folder_paczki>`
  3. **PO przejściu `qa_verify_mp4.py`:** jednym poleceniem wyślij gotową paczkę prosto do Twojego prywatnego widoku `Szekspir Studio 50/50` (widzisz w nim tylko swoje paczki, a Jakub może od razu zostawić pinezki lub zatwierdzić filmy jednym kliknięciem):
     `~/.martyna_ai_venv/bin/python tools/szekspir_review_cli.py push <folder_paczki>`

---

## 0. PODZIAŁ RÓL NA LAPTOPIE MARTYNY: ANTIGRAVITY (GEMINI) vs CLAUDE

Praca nad każdą paczką jest sztywno podzielona między dwa narzędzia, żeby zachować 100% pazura sprzedażowego i idealny montaż:

1. **ETAP A - `Antigravity (Gemini)` = SKRYPTY Z PAZUREM DR, PORÓWNANIE 1:1 I LEKTOR:**
   - W **Antigravity (Gemini)** Martyna wyciąga transkrypcje oryginałów z Ad Library, tworzy skrypty metodą `Token-Only Swap` (Sekcja 3), **porównuje je zdanie po zdaniu z oryginałem** (pilnując, żeby nie wypadł żaden cios emocjonalny, ból, dowód naukowy ani ostrość języka), generuje gotowe nagrania lektora `WAV` w ElevenLabs (Sekcja 4.1) i zapisuje zatwierdzony wsad tekstowo-głosowy w `01_ROBOCZE/`.
   - Po zmontowaniu filmów przez Claude, Gemini w Antigravity może też zrobić kontrolne porównanie gotowej wersji z oryginałem pod kątem pazura i spójności przekazu.

2. **ETAP B - `Claude (Claude Desktop / Claude Code)` = WYŁĄCZNIE MONTAŻ WIDEO, FLOW I NAPISY:**
   - W **Claude** Martyna wykonuje **wyłącznie montaż obrazu i dźwięku** na gotowych skryptach i plikach `WAV` przygotowanych wcześniej w Antigravity: generuje B-rolle w Google Flow (`$0.00`), tnie ujęcia co do klatki na fali głosu (`-0,02 s`), nakłada pigułki napisów `Montserrat ExtraBold`, miksuje muzykę, buduje podgląd `50/50` (`index.html`), sprawdza stykówki klatek i aktualizuje arkusz Google Sheets.
   - **TWARDA BLOKADA DLA CLAUDE:** Claude ma **całkowity zakaz** pisania skryptów od zera, wygładzania, cenzurowania lub zmieniania jakichkolwiek słów w skryptach/pigułkach dostarczonych z Antigravity oraz zakaz ponownego przyspieszania gotowych plików `WAV` lektora!

---

## 1. POŁĄCZENIE Z GOOGLE SHEETS, NAZEWNICTWO `MS_<PRODUKT>_<NR>` I WORKFLOW PACZKI 15 FILMÓW

Każda paczka filmów jest automatycznie raportowana w arkuszu Google Sheets Martyny (AI obsługuje go przez wtyczkę `gsheets` lub otwartą kartę w Chrome Martyny):
- **Arkusz Martyny (`MARTYNA WORK TRACKER`):** `(link do Twojego arkusza WORK TRACKER z zakladka Batche przypiety w zakladkach Chrome)`
  - Zakładka **`Batche`** - rejestr całych paczek kreacji (automatycznie spięty w tle z panelem Jakuba),
  - Zakładka **`JC VIDEO ADS`** - indywidualna ewidencja czasu pracy i linków.

### 1.1. Stały wzór nazewnictwa plików Martyny: `MS_<PRODUKT>_<NUMER>.mp4`
- Każdy film nazywasz z inicjałem **`MS_`**, krótkim kodem produktu/marki i kolejnym 3-cyfrowym numerem (kontynuuj numerację w kolejnych paczkach tego samego produktu, żeby żaden kod nigdy się nie powtórzył!):
  - np. `MS_SM_001.mp4 .. MS_SM_015.mp4` (`Produkt-WK`), `MS_SL_001.mp4` (`Produkt-SL`), `MS_OV_001.mp4` (`Marka-Pakiety`), `MS_FL_001.mp4` (`Produkt-FL`), `MS_BS_001.mp4` (`Marka UK`), a dla nowego produktu krótki 2-4 literowy skrót nazwy marki (kolejna paczka tego samego produktu zaczyna się od `016`, np. `MS_OV_016.mp4 .. MS_OV_030.mp4`).
  - **Zakaz** wpisywania w nazwach plików `.mp4` wrażliwych słów medycznych (`Prostate`, `Bladder`, `Leak`, `DHT`, `GLP-1`, `Ozempic`) - używaj wyłącznie neutralnych skrótów literowych marki!

### 1.2. Zasady pracy z zakładką `Batche` i workflow paczki 15 sztuk:
1. **Sprawdzenie przed startem (`Krok 0`):** zanim ruszysz jakikolwiek folder lub link z Ad Library, sprawdź w zakładce `Batche`, czy ta paczka/źródło nie ma już statusu `Ripping`, `Ripped`, `Launched` albo `Closed` oraz jaki był ostatni użyty numer `MS_<PRODUKT>_<NR>`. Pracujesz wyłącznie na świeżych paczkach ze statusem `To Rip` lub nowo zleconych przez Jakuba.
2. **Rejestracja paczki w zakładce `Batche` (10 kolumn `A-J`):** w momencie rozpoczęcia nowej paczki 15 filmów wpisz wiersz w zakładce `Batche` dokładnie według układu kolumn:
   `Data | Autor | Kraj | Produkt | Źródło ripa | Format | Batch / Kody | Szt. | Status | Link Drive / Komentarz`
   - `Autor`: **`Martyna`**
   - `Format`: **`Wideo`**
   - `Batch / Kody`: np. **`MS_OV_001..MS_OV_015`**
   - `Status`: na starcie **`Ripping`** -> po zmontowaniu, sprawdzeniu i wgraniu całej paczki na Google Drive zmień `Status` na **`Ripped`** i wklej w kolumnie `J` link do gotowego folderu Drive.
   - Równolegle w zakładce **`JC VIDEO ADS`** wpisz czas pracy, link do oryginałów, link do gotowego folderu na Drive oraz dokładnie ten sam zakres kodów `MS_<PRODUKT>_...`.
3. **Selekcja na starcie (`1 paczka = 1 produkt i 1 kąt sprzedażowy`):**
   - Przejrzyj wszystkie 15 filmów przed pracą. Jeżeli któryś dotyczy innego produktu (np. wkładki podwyższające wzrost wrzucone do paczki na ból pięt) albo jest nie do odtworzenia `1:1` (znany celebryta, znany podcast typu Joe Rogan, nagranie ekranu cudzego Zooma z kamerką laptopową), przenieś go do podfolderu `_ODLOZONE` i zgłoś to w 1 zdaniu.
4. **Porządek w folderze paczki (`1 aktualna wersja na kod`):**
   - `00_ORYGINALY/` - surowe filmy z Ad Library (`MS_OV_001_orig.mp4` ... `MS_OV_015_orig.mp4`),
   - `01_ROBOCZE/` - transkrypcje, ujęcia z Google Flow, audio, robocze stykówki i podfolder `_archiwum/` na stare wersje,
   - główny folder paczki - **wyłącznie** finałowe pliki `MS_OV_001.mp4` ... `MS_OV_015.mp4` oraz `index.html`.
   - **Zakaz** trzymania obok siebie `MS_OV_001.mp4`, `MS_OV_001_old.mp4`, `MS_OV_001 (1).mp4`.

---

## 2. DARMOWY STOS GENERACJI ($0.00 NA PLANIE GOOGLE AI ULTRA)

Wszystkie kreacje biurowe, sceny z ludźmi, detale i ujęcia produktu generuj za **0 kredytów** w ramach planu **Google AI Ultra**:

| Zadanie | Narzędzie | Dozwolony model ($0.00 / 0 kredytów) | ZAKAZANE (palą płatną pulę!) |
| :--- | :--- | :--- | :--- |
| **Wideo: biuro, ludzie, emocje, ruch** | Google Flow (`flow.google`) | **`Omni 1.2 Flash`** | `Veo 3.1 Quality`, chmurowy `4K Upscale` |
| **Wideo: detale produktu, anatomia 3D, przejścia** | Google Flow (`flow.google`) | **`Veo 3.1 Lite`** | Płatne generacje poza darmowym trybem Ultra |
| **Obrazy bazowe z naszym produktem** | Gemini / Google Flow | **`Nano Banana Pro`** (pion `9:16` / `3:4`) | Kolaże Przed/Po, sztuczny studyjny `bokeh` |
| **Powiększenie do 1080x1920 i montaż** | Lokalnie na MacBooku | **`FFmpeg`** (`scale=1080:1920:flags=lanczos`) | Płatne upscalery zewnętrzne |

### Twarde zasady generowania ujęć AI:
1. **Produkt `1:1` z żywego sklepu:** pobierz czyste zdjęcie naszego produktu ze sklepu, podepnij jako referencję do **`Nano Banana Pro`**, wygeneruj surowy kadr jak z iPhone'a (`f/8`, naturalne oświetlenie, ostre ściany bez szyldów `NFZ / Poradnia`), powiększ etykietę do **`300%`** i sprawdź czy napisy na opakowaniu są w 100% czytelne, a potem wpraw kadr w ruch w Google Flow (**`Omni 1.2 Flash`** lub **`Veo 3.1 Lite`**).
2. **Zakaz nieruchomych zdjęć z zoomem (`Ken Burns / zoompan`):** każde ujęcie w filmie musi być prawdziwym ruchomym wideo sprawdzonym na 3 klatkach (`Start / Środek / Koniec`). Wstawianie statycznych obrazków JPG z powolnym najazdem kamery jako B-roll jest bezwzględnie zakazane.
3. **Gadające głowy / AI UGC / Podcast (`Lip-Sync 1.000x`):**
   - **Zakaz** kładzenia lektora na niesynchronizowane usta z obcego filmu i zakaz puszczania niemego wideo z Flow jako gadającej głowy.
   - Jeśli oryginał to gadająca głowa / podcast (`>= 35%` filmu to mówiąca twarz), musisz zachować ten format `1:1` (zakaz wycinania twarzy i sklejania samych przebitek).
   - Modele na **Higgsfield**: używaj samodzielnie tylko modeli ze statusem **`Unlimited / 0 credits`**. Jeśli film wymaga płatnego lip-syncu (`Kling Avatars 2.0 Pro 1080p` dla portretu lub `Google Flow + Infinite Talk` dla postaci z gestykulacją; model `Intone` jest zakazany, bo przekręca nazwy marek), policz łączny czas kwestii w sekundach, napisz koszt i poczekaj na krótkie *"OK"* od Jakuba.
   - **Zakaz "efektu Cenzopapy" (`> 7,5 s` bez cięcia):** nigdy nie puszczaj 1 statycznego portretu gadającego ciągiem przez 20-40 sekund. Montuj go dynamicznie: wejścia mówiącego po `1,6-3,5 s`, przy 2 kwestiach pod rząd twarde wcięcie zbliżenia (`1.17x <-> 1.00x`), a na słowach o składnikach, śnie i produkcie - ruchome przebitki B-roll `1080p`.

---

## 3. BIBLIA SKRYPTU I COPYWRITINGU (`TOKEN-ONLY SWAP` + HIGIENA MAREK)

### 3.1. Zasada `Token-Only Swap` (Zero wygładzania pazura Direct Response)
1. **Pełna transkrypcja zdanie po zdaniu:** wyciągnij pełny tekst oryginału (`Whisper`). Jeżeli oryginał ma `14` zdań, nasz skrypt też ma `14` zdań w tej samej kolejności (niczego nie skracaj bez polecenia).
2. **Zakaz przepisywania własnymi gładkimi słowami:** gdy przepisujesz tekst od zera, AI automatycznie łagodzi emocje i robi nudną ulotkę apteczną. Pracuj na surowym oryginale i podmieniaj **wyłącznie** markę, składnik, realia kraju i ofertę:
   - *Źle:* zamiana ostrych, ludzkich zwrotów (`"pissing like a racehorse"`, `"making love like never before"`, `"crushes those nerves"`, `"straight for the jugular"`, `"retrograde ejaculation"`, `"no better than placebo"`) na grzeczną broszurę (`"strong stream"`, `"supports natural drive"`, `"crowds"`) albo szkolny angielski bez skrótów (`you are / do not`).
   - *Dobrze:* zostaje `100%` emocji, bólu i mówionych skrótów (`you're / don't / doesn't / it's`), a jedyne wykluczone słowa na koncie reklamowym to twarde wulgaryzmy (`dick, cock, boner, shit, fuck, asshole, bullshit`).
3. **Obowiązkowa podmiana dowodu naukowego `1:1`:**
   - *Źle:* wycięcie gumką zdania *"In a clinical study at Brigham Young University..."*, bo zmieniliśmy składnik.
   - *Dobrze:* podmień cudze badanie `1:1` na prawdziwe opublikowane badanie naszego składnika (np. dla oleju z pestek dyni styryjskiej w `Marka Suplementowa UK`: badania **`University of Graz` w Austrii** nad *Cucurbita pepo var. styriaca* oraz europejskie badanie kliniczne na **`2 245` mężczyznach z BPH** - spadek objawów o `ponad 41%`, `ponad 96%` bez skutków ubocznych).

### 3.2. Bezwzględny Zakaz Cen i Reguły Marek (`PL / UK / CZ`)
- **CAŁKOWITY ZAKAZ CEN W WIDEO:** nigdy nie podawaj żadnych cen, kwot słownie ani procentów rabatu (`-22%`, `73% off`) w lektorze, pigułkach, na scrollu sklepu ani na planszy końcowej!
- **Gęstość oferty i marki:** hasło oferty pada maksymalnie **`1 raz`** na cały film (wyłącznie w końcowym CTA). Nazwa marki pada nie częściej niż w oryginale `+1`. Gwarancja testu z oryginału (`30 dni testu` / `90-day money-back guarantee`) zostaje zgodnie z naszym sklepem.

### Profil Nowego Produktu (Martyna prowadzi nowe produkty i projekty z TrendTracka):
Dostajesz od Jakuba **nowe produkty / nowe projekty** wybrane na TrendTracku i w Ad Library (nie dublujesz starych paczek Jakuba, tylko przejmujesz i rozwijasz nowe linie produktowe). Przy starcie każdego nowego produktu zrób obowiązkowy **Krok Startowy Sklepu**:
1. Otwórz w przeglądarce żywą kartę produktu naszego nowego sklepu i sprawdź:
   - dokładną nazwę marki i produktu oraz czyste zdjęcia opakowania/produktu (do referencji w `Nano Banana Pro`),
   - żywą strukturę oferty na stronie (czy sklep ma `1+1 gratis`, `Buy 2 Get 1 FREE`, czy zwykłe progi ilościowe bez `1+1` -> wtedy w CTA mówisz wyłącznie *"Kup teraz w promocji na <domena>"* bez wymyślania `1+1 gratis`!),
   - dokładną liczbę dni gwarancji zwrotu na sklepie (np. `30 dni` / `60 dni` / `90-day guarantee`),
   - ustal 2-3 literowy skrót nowego produktu do nazw plików **`MS_<SKRÓT>_001.mp4 .. MS_<SKRÓT>_015.mp4`** (kolejne paczki tego samego projektu kontynuujesz od `016`, `031` itd.).

*(Poniżej ściąga jak robimy to na naszych dotychczasowych wzorcach z folderu `wzory_przed_i_po/`):*

| Wzorzec / Typ sklepu | Jak budujemy poprawne CTA | Twarde zakazy |
| :--- | :--- | :--- |
| **Nowy projekt z ofertą BOGO (`1+1`)** (jak wzór `SL-01` Marka-BOGO) | **`"Kup teraz, promocja 1+1 gratis na <domena>"`** (na słowach `1+1 gratis` pokaż 2 sztuki naszego produktu). | Zakaz jakichkolwiek kwot (`zł / £ / €`), zakaz mieszania `Pan/Pani` z `Ty`. |
| **Nowy projekt BEZ `1+1` (pakiety ilościowe)** (jak wzór `FL-01` Marka-Pakiety) | **`"Kup teraz w promocji na <domena>"`** (poprzedzone gwarancją testu z oryginału zgodną z naszym sklepem). | **ZAKAZ mówienia `1+1 gratis`**, zakaz podawania progów `%` i obcych walut/banknotów (`CHF`, `$`, `€`). |
| **Nowy projekt UK (`55+` / suplementy)** (jak wzór `VID-00226` Projekt UK) | Oferta `1:1` ze sklepu (np. `Buy 2, Get 1 FREE` + `tracked UK delivery` + gwarancja ze sklepu). Wyłącznie prawdziwe opakowanie ze sklepu. | Zakaz amerykanizmów (`FDA / CVS / Walgreens`), `Royal Mail`, zmyślonych etykiet i `"See your GP first"`. |

- **Czysta polszczyzna i realia PL:** kolejka na `NFZ`, `Allegro`, `InPost`, `BLIK`, polskie banknoty `PLN`. Po czasowniku *być* zawsze narzędnik (**`"byłem tym niższym"`**, nigdy *"byłem ten niższy"*), pisz **`"Zaufało nam 100 000+ osób"`**, **`"5, 7 dni"`**, zero policyjnych godzin AI typu *"o 3:10 w nocy"* (pisz naturalnie: *"w środku nocy"*, *"nad ranem"*).

---

## 4. BIBLIA LEKTORA (ELEVENLABS V10.13) I MUZYKI DOPASOWANEJ DO ORYGINAŁU

### 4.1. Złoty Standard Głosu w ElevenLabs (konto firmowe Martyny)
1. **Przygotowanie tekstu pod TTS:** rozpisz liczby, godziny i domeny słownie pod generator głosu (`twojamarka.pl` -> `twoja marka kropka pe el`, `2:00 AM` -> `two A M`), bez wielokropków i myślników. Na ekranie w napisach wyświetlaj **zawsze cyfry** (`64 lata`, `2:00 AM`, `twojamarka.pl`). Zdanie hooka w EN kończ kropką `.` dla pełnej intonacji.
2. **Parametry ElevenLabs (`eleven_v4` na koncie ElevenLabs):**
   - Model: **`eleven_v4`** (`Multilingual v2 / v4`), `stability = 0.55`, `similarity_boost = 0.75`, suwak `speed` wewnątrz ElevenLabs zawsze **`1.0`** (zakaz dotykania suwaka `speed` w panelu/API i zakaz wstrzykiwania tagów `[rushed]` lub `[fast]`).
   - Wycinaj w `FFmpeg` **wyłącznie środek głębokiej ciszy `-60 dB >= 0,70 s`**, zostawiając min. `400 ms` (`0,40 s`) naturalnego oddechu między zdaniami (zakaz agresywnej bramki `-40 dB` sklejającej wyrazy).
3. **Twarde okna tempa mowy (`WPM`) i tylko `1x` przyspieszenie `atempo`:**
   - Przyspieszenie w `FFmpeg` nakładasz **maksymalnie 1 raz** (zakaz nakładania drugiego `atempo` na przyspieszony już plik WAV i zakaz ściskania głosu pod długość wideo - zawsze docinasz wideo pod naturalny głos!).
   - **PL / CZ:** domyślnie **`atempo = 1.16`**, cel **`148 - 162 WPM`** (dozwolone okno średnie `130 - 180 WPM`, lokalne okno 8-sekundowe `115 - 200 WPM`).
   - **UK / EN:** domyślnie **`atempo = 1.07`** (lub `1.06 - 1.12` zależnie od bazowego głosu), cel **`175 - 188 WPM`** (dozwolone okno średnie `165 - 200 WPM`, lokalne okno 8-sekundowe `142 - 230 WPM`).
4. **Długie skrypty (`> 180 słów` / powyżej 60 s):** nie wrzucaj 400 słów w jednym kawałku do `eleven_v4` (model zaczyna wtedy wolno i pędzi na końcu). Dziel tekst na akapity po **`90 - 130 słów`**, generuj z kontekstem sąsiednich zdań (`previous_text / next_text`), wyrównaj głośność każdego bloku (`loudnorm`) i połącz ze spójnym oddechem **`0,40 s`**.
5. **Zatwierdzone głosy i ich dokładne `voice_id` na koncie ElevenLabs (*My Voices*):**
   - **PL:** `PL Male DR` (`ATDYKq0ifCwKb9Q3kY4J`). Twardy zakaz głosu `Tomasz` (`0el4HQ5fH8KITMM7DKzD`).
   - **UK (pula 5 sprawdzonych głosów):**
     * `Gavin 52 - UK Male DR` (`jyUxKkj90Xqm4tLWM4Hr`),
     * `Liam Dale - British Male 60s` (`w2ZdKT3ghAOcMRbpjC3u`),
     * `Michael - Expressive UK` (`QngvLQR8bsLR5bzoa6Vv`),
     * `George` (`JBFqnCBsd6RMkjVDRZzb`),
     * `Daniel` (`onwK4e9ZLuTAKqWW03F9`).
     Twardy zakaz głosów `Charles` (`zNsotODqUhvbJ5wMG7Ei`) i `Jodi` (`FF59babHL8N8gfTgtBMT`).

### 4.2. Dobór Muzyki Jak Najbliżej Oryginału (`assets/bgm/`)
1. **Najpierw przesłuchaj i zmierz muzykę oryginału z Ad Library:** sprawdź tempo (`BPM`), energię i nastrój podkładu w oryginalnej reklamie (spokojne pianino, ciepły rytm `96-108 BPM`, dynamiczny puls `118-123 BPM`).
2. **Dobierz czysty studyjny instrumental maksymalnie zbliżony klimatem i tempem (`BPM ±6`) do oryginału:**
   - W folderze `assets/bgm/` masz **9 czystych podkładów studyjnych** gotowych do użycia:
     `01_spokojne_pianino_story.mp3`, `02_studio_96bpm_cieply_puls.mp3`, `03_studio_99bpm_spokojny_rytm.mp3`, `04_studio_108bpm_jasny_sredni.mp3`, `05_studio_108bpm_neutralny_dr.mp3`, `06_studio_118bpm_zwy_cieply.mp3`, `07_studio_118bpm_dynamiczny_A.mp3`, `08_studio_118bpm_dynamiczny_B.mp3`, `09_studio_123bpm_szybki_energiczny.mp3`.
   - Gdy oryginał ma inny, bardzo charakterystyczny klimat lub wykorzystałaś już pasujące podkłady z paczki (maks. **`2` filmy na ten sam plik muzyczny**; jeśli brakuje podkładu o tym samym BPM, sięgnij po czysty studyjny utwór z darmowej biblioteki muzyki bez praw autorskich dopasowany do BPM oryginału).
   - **Całkowity zakaz** wycinania stłumionej muzyki bezpośrednio z pliku MP4 konkurenta (daje metaliczny szum w tle!).
3. Znormalizuj podkład po RMS do **`-26.5 dBFS`** pod lektorem (musi być wyraźnie słyszalny na laptopie w krótkich pauzach mowy, w oknie `-34.5 .. -17.5 dBFS`). Cały miks wyrównaj 2-przebiegowym `loudnorm` do ok. **`-15 LUFS`** (`TP <= -1.0 dBTP`).
4. **Zero martwego ogona:** utnij wideo ostro po ostatnim słowie lektora (`<= 1,25 s` bez planszy końcowej lub `<= 3,20 s` z czystą planszą końcową).

---

## 5. BIBLIA MONTAŻU OBRAZU, CIĘĆ CO DO KLATKI I B-ROLLI (STANDARD V11.6)

### 5.1. Rip z Ad Library i Czyste Przykrywanie Starych Napisów
1. **W ripie z Ad Library (`>= 78-85%` oryginału):**
   - Bierz `1:1` taśmę oryginału cięcie po cięciu. Wszystkie oryginalne strzałki, czerwone ramki i pulsujące kółka bólu zostają nietknięte. Nie "ulepszaj" dobrych ujęć oryginału własnymi B-rollami i nie dorabiaj czarnych plansz rozdziałów, jeśli nie było ich w oryginale.
   - Podmień **wyłącznie** ujęcia, na których widać obce opakowanie/logo konkurenta oraz końcowy sklep (pokaż scroll naszego żywego sklepu z prawdziwymi opiniami, bez widocznych cen).
   - **Zakaz zamazywania logo na trzymanym opakowaniu konkurenta:** rozmywanie pudełka zostawia brudną plamę. Wygeneruj czysty kadr z naszym produktem w `Nano Banana Pro` i ożyw go w Google Flow (`$0.00`).
2. **Jak radzić sobie ze starymi napisami oryginału (ZERO rozmytych plam `TELEA` i zero stronek z watermarkiem):**
   - **Napis przy dolnej/bocznej krawędzi:** wykadruj ostro oryginał (`crop 9:16` w `FFmpeg` + skalowanie `lanczos` do `1080x1920`).
   - **Napis w stałym pasie dolnym/środkowym:** nasza nieprzezroczysta pigułka napisów z zapasem szerokości/wysokości `+28 px` i ciągłością `t1 = next_t0` (zero znikania na oddechach!) przykrywa go w `100%` czysto bez rozmazywania obrazu.
   - **Resztka obcego hasła w górnym rogu:** przykryj estetyczną naklejką/odznaką w języku rynku.
   - **Duży obcy napis wchodzący centralnie na ruchomą twarz poza pigułką:** podmień ten odcinek pasującym ujęciem z Google Flow (`$0.00`) albo podeślij te 2-3 trudne klipy Jakubowi do przepuszczenia przez chmurowe czyszczenie AI.

### 5.2. Cięcia Co Do Klatki Na Pierwszy Dźwięk Słowa (`-0,02 s`)
1. **Nie tnij na surowych znacznikach słów z Whispera!** Whisper często stawia początek słowa w ciszy `0,2 - 0,8 s` przed faktycznym dźwiękiem głosu, przez co obraz zmienia się za wcześnie lub za późno.
2. Zmierz realny moment pojawienia się głosu na obwiedni głośności pliku WAV i postaw cięcie dokładnie **`0,02 s` przed pierwszym dźwiękiem nowego zdania** (tolerancja maks. `0,10 s`).
3. **Domknięta akcja i zakaz sztucznego slow-mo (`>= 0,75x` prędkości):**
   - Ujęcie z akcją (np. ścieranie cyfry `8` i pisanie `3`, nalewanie oleju, ściskanie wkładki) nie może urwać się w połowie ruchu - przytnij początek klipu od środka tak, by finał akcji wybrzmiał przed cięciem.
   - Za krótki klip możesz zwolnić maksymalnie do **`0,75x` prędkości** (czyli wydłużyć maks. do `1,33x` jego naturalnego czasu, okno dozwolonego tempa ujęcia `0,75x .. 1,28x` - poniżej `0,75x` robi się klatkujące slow-mo!). Zawsze gdy `potrzebny_czas_sceny > 1,33 x długość_klipu`, dołóż drugie pasujące ujęcie z Google Flow. Gadająca głowa zawsze kończy swoją kwestię przed cięciem.
4. **Rytm cięć i zakaz migawek:**
   - **Hook `0 - 6 s`:** szybkie, dynamiczne cięcia co **`1,0 - 1,8 s`** (szybkie cięcia są dozwolone wyłącznie w pierwszych `6 s`; całkowity zakaz przyspieszonych `5-10x` przebitek w środku filmu i w CTA!).
   - **Po `6. sekundzie`:** spokojny montaż `1 zdanie = 1 scena`, zero mikro-mignięć krótszych niż **`1,20 s` (`36 klatek` @ `30 fps`)** i zero zapętlonych B-rolli lecących w kółko i zero zamrożonych stopklatek.

### 5.3. Kongruencja Słowo = Obraz (`1 Fraza = 1 Pasujący B-Roll`)
Obraz w każdej sekundzie musi pokazywać **dosłownie to, o czym w tej chwili mówi lektor**:
- *Źle:* wyciskarka do pestek wchodzi już na zdaniu *"And both of them come from one place"* (zamiast zostać na ujęciu kliniki i wejść dopiero na słowach *"cold-pressed Styrian pumpkin seed oil"*).
- *Źle:* lektor mówi *"raw Styrian oil pressed"*, a na ekranie mężczyzna wkłada kapsułkę do ust; lektor mówi *"stomach acid destroys"*, a stoi szklana zlewka na stole.
- *Dobrze:* mówisz o oleju/składniku/żołądku -> w ciągu `<= 0,25 s` widać lejący się gęsty olej / Saw Palmetto / przekrój żołądka z kwasem. Ujęcie brania kapsułki do ust dawaj **wyłącznie** na słowach o przyjmowaniu (`take 2 / every morning / bierzesz`).
- **Zmiana myśli / 2. składnik / wyliczanka = nowy B-roll:** na słowach *"and Saw Palmetto"* albo przy wyliczance nocnych pobudek (*"2:00 AM, then 4:00 AM, then 6:00 AM"* / *"wchodzisz po schodach, kucasz, siadasz"*) każdy element dostaje osobny, pasujący B-roll.
- **Dosłowny ból i ulga (w kreacjach od zera):** *"ból pięty"* = czerwona pulsująca pięta; *"zapadnięty łuk"* = bosa stopa z zapadniętym łukiem; *"ulga / full nights"* = wypoczęty, energiczny człowiek tej samej płci i wieku co narrator budzący się w słońcu lub idący pewnym krokiem.

### 5.4. Spójność Twarzy, Demografii i Rekwizytów
1. **`1` nazwana postać == `1` ta sama twarz w całym filmie:** bohater historii oraz jego żona (`~55-58 lat`) muszą mieć identyczną twarz, wiek, włosy i ubranie we wszystkich scenach filmu (także u lekarza i przy budziku o `3:00`). Zakaz mieszania losowych aktorów i 90-letnich babć jako rodzeństwa 60-latka.
2. **Demografia rynku:** na Polskę i Czechy zawsze `100%` europejskich aktorów i lokalnego otoczenia (zakaz amerykańskich ulic, radiowozów i amerykańskich streamerów).
3. **`1` format wizualny od początku do końca:** jeśli film startuje jako `claymation`, animacja 3D lub biurowe UGC, trzymaj ten sam styl aż do ostatniej sekundy.
4. **Cyfry na fizycznych rekwizytach nietknięte:** jeśli na zegarku jest `14,000` kroków albo na budziku `3:00 AM` zgodnie ze słowami lektora, cyfry na przedmiocie muszą zostać w `100%` ostre.
5. **Różnorodność w paczce 15 filmów:** zero identycznych hooków `0-2 s` między dwoma filmami w paczce i maksymalnie `2-3` powtórzenia tego samego wygenerowanego B-rolla w całej paczce.

---

## 6. BIBLIA NAPISÓW, KART ROZDZIAŁÓW I LICZNIKÓW (KANON V11.6)

1. **Jedna wspólna pigułka na kartę (zero schodków per linia i zero białych cegieł):**
   - Czcionka **`Montserrat ExtraBold 58 px`** (plik `assets/fonts/Montserrat-ExtraBold.ttf`), wewnętrzny margines `pad 34x20`, odstęp linii `round(58 * 1.24)`, zaokrąglenie `radius 22`, maks. szerokość tekstu `780 px`, render w `2x` rozdzielczości ze skalowaniem `Lanczos` (idealnie gładkie krawędzie), na bardzo jasnym tle lekkie przyciemnienie pod pigułką dla czytelności. *(Zakaz starych wielkich cegieł `76 px`! Na wyczyszczonym kadrze `min_w = 0`, a gdy celowo nie czyścisz delikatnego ujęcia z produktem, poszerz symetrycznie `min_w` pigułki o `+44 px` wokół starego napisu przy czcionce `58 px`, podłoga `54 px`, granice przyciągnięte `<= 3 klatki` do cięć kamery).*
2. **ZERO mrugania na końcach zdań (`t1 = next_t0`):**
   - **Całkowity zakaz** wyłączania pigułki na `+0,25 s` lub `+0,38 s` po ostatnim słowie zdania (robi to nieprzyjemne mrugnięcie na oddechu i odsłania stary napis!).
   - Każda pigułka trwa płynnie aż do dokładnej klatki startu następnej pigułki (`koniec = start kolejnej`, `0,00 s` przerwy dla wszystkich oddechów do `2,20 s`).
3. **Rozbijanie zmian myśli i wyliczanek:**
   - *Źle:* `"pumpkin seed oil and Saw Palmetto"` w jednej długiej pigułce. *Dobrze:* od słów `"and Saw Palmetto"` otwiera się nowa pigułka i nowy B-roll.
   - *Źle:* `"2:00 AM, then 4:00 AM, then 6:00 AM"` zbite razem. *Dobrze:* `3` osobne pigułki wchodzące równo z głosem.
4. **Stała wysokość `Y`, pozycja Hooka i ochrona produktu:**
   - Trzymaj jedną stałą wysokość osi `Y` napisów przez cały film (np. `y = 1128`). **Jedyny wyjątek:** gdy na karcie produktu / zbliżeniu kapsułki pigułka zasłaniałaby nazwę marki lub kluczowy obiekt, przesuń ją niżej (np. `y = 1640`).
   - **Zero napisu lektora pod dużym tytułem hooka** w pierwszych `0-3 / 0-4 s` filmu.
   - **Tytuł hooka na gadającej głowie** umieszczaj na wysokości **klatki piersiowej prezentera (środek ok. `y = 995` z `1920`)**, nigdy na czole ani na twarzy!
5. **Karty rozdziałów i liczniki (`DAY 1 / WEEK 1 / MONTH 1`, `SIGN #1`, `STEP 1`):**
   - Na karcie rozdziału zostaje **wyłącznie sam tytuł i złota kreska** (całkowity zakaz dopisywania pod spodem złotych podpisów/podtytułów).
   - Kafelek licznika w rogu (`biała ramka 16 px, radius 16, padding 22x14`) wyświetlaj **tylko na pierwszym B-rollu po karcie rozdziału i jednym kolejnym**, potem go wyłącz.

---

## 7. WYMAGANIA PODGLĄDU `50/50` (`index.html`) I WZORY PRZED/PO

Każda oddawana paczka filmów musi zawierać plik `index.html` w głównym katalogu paczki:
1. Układ obok siebie: **`50% LEWO: Oryginał z Ad Library`** (domyślnie wyciszony `.muted = true`) | **`50% PRAWO: Nasza Kreacja`** (z dźwiękiem).
2. Przy każdej parze obowiązkowe elementy sterowania:
   - przyciski **`Play / Sync 50/50`** oraz **`Stop`** odtwarzające oba wideo synchronicznie (z mapowaniem po tablicy kotwic `knots` lub proporcjonalnie po czasie, korektą rozjazdu w `timeupdate` oraz bezpętlową dwustronną synchronizacją na zdarzeniu `seeked`!),
   - wspólny suwak czasu `<input type="range">`, pole sekundy z przyciskiem **`Skocz`** + licznik sekundnika na żywo (`0:12.4 / 0:28.0`),
   - przyciski precyzyjnego kroku (`-2 s`, `-0,2 s`, `+0,2 s`, `+2 s`) i natywne `controls` na każdym tagu `<video>`,
   - zielona etykieta z aktualną datą `ŚWIEŻA WERSJA: DD.MM HH:MM` oraz **dynamicznie generowany przy każdym renderze parametr `?v=<mtime_pliku>`** przy każdej ścieżce `.mp4` (zakaz wpisywania stałego `?v=1`, żeby przeglądarka nigdy nie trzymała starego filmu w cache!).

### 7.1. Gotowe Wzory Przed i Po w Paczce (`assets/wzory_przed_i_po/`)
W folderze `assets/wzory_przed_i_po/` masz 3 w 100% zatwierdzone pary referencyjne (`PRZED` z Ad Library -> `PO` gotowa kreacja) oraz kompletny wzorcowy plik `index.html`:
- **`VID-00226`** (`Marka Suplementowa UK`) - wzór pigułek `Montserrat ExtraBold 58 px`, kart rozdziałów `DAY/WEEK/MONTH` i cięć na obwiedni głosu,
- **`FL-01`** (`Projekt PL Pakiety`) - wzór polskiego ripa zdanie do zdania (`1080x1920`, zero mrugania pigułek, słyszalny BGM),
- **`SL-01`** (`Projekt PL BOGO 1+1`) - wzór dynamicznego polskiego ripa wkładkowego z ofertą `1+1 gratis`.
Przed startem pierwszej paczki otwórz `assets/wzory_przed_i_po/index.html`, a jako AI użyj kodu z tego pliku `index.html` jako bezpośredniego szablonu podglądu `50/50` dla każdej nowej paczki (podstawiając kody `MS_<PRODUKT>_<NR>`, bieżącą datę i czas modyfikacji każdego pliku w `?v=`).

---

## 8. OBOWIĄZKOWA KONTROLA PRZED ODDANIEM (NA GOTOWYM PLIKU `.mp4`)

Zanim napiszesz *"gotowe"*, wytnij przez `FFmpeg` arkusz klatek co `1 s` oraz klatki na granicach cięć **bezpośrednio z gotowego pliku `.mp4`** (nigdy z roboczego planu!) i zweryfikuj wszystkie punkty:

- [ ] **Format i nazwa:** natywne **`1080x1920` (`30 fps`)**, brak czarnych pasów, nazwa pliku wg wzoru **`MS_<PRODUKT>_<NUMER>.mp4`** (bez wrażliwych słów medycznych).
- [ ] **Zero cen:** ani jednej ceny cyframi, słownie, przekreślonej kwoty ani `% off` w całym filmie i na scrollu sklepu.
- [ ] **Zero obcych śladów:** brak niewymazanych angielskich/obcych napisów konkurenta i rozmazanych plam na opakowaniach.
- [ ] **Napisy V11.6:** jedna wspólna pigułka `Montserrat ExtraBold`, stała wysokość `Y`, zero mrugania na oddechach (`t1 = next_t0`), hook na klatce piersiowej (`y ~ 995`), zero napisu pod hookiem, zero długich myślników (`U+2014` / `U+2013`).
- [ ] **Synchronizacja i ruch:** cięcia B-rolli trafiają w pierwszy dźwięk zdania (`-0,02 s`), żaden B-roll nie jest nieruchomym zdjęciem z zoomem, brak slow-mo `< 0,75x`, nie urywa się w połowie akcji i po `6. sekundzie` nie ma ujęć krótszych niż `1,20 s` ani zapętlonych B-rolli.
- [ ] **Audio:** tempo w dozwolonym oknie (`165-200 WPM` EN, cel `175-188`; `130-180 WPM` PL/CZ, cel `148-162`), brak podwójnego przyspieszenia, muzyka studyjna dopasowana klimatem i BPM jak najbliżej oryginału (`-26.5 dBFS`, maks. `2` filmy na plik), brak uciętego ostatniego słowa i brak pustej ciszy na końcu.
- [ ] **Podgląd `index.html` i Google Sheet:** działa `Play / Sync 50/50`, przycisk `Skocz`, suwak, podbite `?v=<mtime>`, a wiersz paczki `MS_<PRODUKT>_...` jest zaktualizowany w `MARTYNA WORK TRACKER -> Batche`.

---

## 9. ZŁOTA ZASADA POPRAWEK (`"NIE MÓWIĘ == JEST DOBRZE"`)

Gdy Jakub po obejrzeniu podglądu zgłosi poprawkę (np. *"W MS_OV_002 zmień B-roll w 0:11-0:14"*):
1. **Chirurgiczna podmiana:** zmieniasz **wyłącznie sekundy `0:11-0:14` w `MS_OV_002.mp4`**. Cała reszta tego filmu (pozostałe ujęcia, zatwierdzony głos lektora, zatwierdzona muzyka) oraz pozostałe zatwierdzone filmy w paczce są **w 100% nietykalne**.
2. **Sprawdź tę samą klasę błędu bez psucia dobrych scen:** zanim oddasz poprawkę, rzuć okiem czy ten sam oczywisty błąd (np. pigułka zasłaniająca słoik) nie występuje w sąsiednim zgłoszonym miejscu, ale nigdy nie podmieniaj niezgłoszonych dobrych ujęć na nowe.
3. Podbij `?v=<nowy_timestamp>` i godzinę w `index.html`, sprawdź klatki wycięte z nowego `.mp4` w miejscu cięcia i napisz 1 krótkie zdanie co zostało zmienione.

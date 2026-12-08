# WELCOME PACK DLA MARTYNY - KONFIGURACJA PRZED PIERWSZYM ODPALENIEM (10 MINUT)

Zrób te **5 prostych kroków** tylko raz przed rozpoczęciem pierwszego projektu. Żaden z nich **nie wymaga hasła Administratora MacBooka**.

---

## KROK 1: Instalacja programów bez hasła Admina (Claude + Antigravity)
1. Pobierz instalatory `.dmg` aplikacji **Claude** oraz **Antigravity** (i Google Chrome, jeśli jeszcze go nie masz).
2. **WAŻNE (żeby Mac nie wołał o hasło Admina):** gdy otworzysz plik `.dmg`, **NIE przeciągaj** ikony na niebieski skrót `Applications` wewnątrz instalatora!
3. Zamiast tego otwórz nowe okno Findera, wciśnij skrót **`Cmd + Shift + H`** (Twój własny folder domowy), utwórz tam folder **`Applications`** (lub przeciągnij prosto na swój **Pulpit**), upuść tam ikony **Claude** i **Antigravity**, kliknij prawym -> *Otwórz* i przypnij je sobie na dolny pasek (Dock).
4. Zaloguj się w **Claude** i w **Antigravity** na swoje konta robocze i otwórz w nich swój folder roboczy (zezwalaj na komendy wewnątrz folderu projektu).

---

## KROK 2: Logowania i wtyczki w przeglądarce Google Chrome
Otwórz swój profil w Google Chrome i zaloguj się na te 4 strony (zaznacz *"Zapamiętaj mnie"*):
1. **Google Flow (`https://labs.google/fx/tools/flow` / `flow.google`) + Gemini (`https://gemini.google.com`)** - na koncie z aktywnym planem **Google AI Ultra** (darmowe B-rolle `Omni 1.2 Flash` i `Veo 3.1 Lite` oraz obrazy `Nano Banana Pro` za `0` kredytów).
2. **ElevenLabs (`https://elevenlabs.io`)** - na firmowe passy ElevenLabs (generowanie głosu lektora).
3. **Twój Arkusz Google Sheets (`MARTYNA WORK TRACKER`):**
   `(link do Twojego arkusza WORK TRACKER z zakladka Batche przypiety w zakladkach Chrome)` (sprawdź czy widzisz na dole zakładkę **`Batche`**).
4. **Podpięcie Chrome'a pod AI (żeby Claude i Antigravity mogły pomagać w przeglądarce):**
   - W Chrome Web Store zainstaluj oficjalną wtyczkę **`Claude in Chrome`**.
   - W pasku adresu Chrome wpisz **`chrome://inspect/#remote-debugging`** i zaznacz pole wyboru debugowania (pod wtyczkę `chrome-devtools` w Antigravity).
   - Przy pierwszym pytaniu macOS *"Pozwól aplikacji na dostęp do folderu Pulpit / Pobrane"* kliknij **Pozwól**.

---

## KROK 3: Pobranie kluczy API (ElevenLabs + Modal L4 do czyszczenia napisów)

Przygotuj sobie dwa klucze, o które za chwilę zapyta nasz instalator (podczas wklejania znaki będą ukryte na ekranie dla bezpieczeństwa):

1. **Klucz API ElevenLabs (`ELEVENLABS_API_KEY`):**
   - Wejdź na zalogowanym `https://elevenlabs.io` -> kliknij swój profil w lewym dolnym rogu -> **Developers** -> zakładka **API Keys** -> kliknij **Create API Key** -> skopiuj wygenerowany klucz (zaczyna się od `sk_...`).
2. **Token chmury Modal (`GPU L4` do czystego wymazywania starych napisów z wideo):**
   - Wejdź na podłączone konto **`https://modal.com/settings`** -> zakładka **API Tokens** -> **New Token** (skopiuj `Token ID` zaczynający się od `ak-...` oraz `Token Secret` zaczynający się od `as-...`).
   - *Zabezpieczenie kosztów:* w panelu Modal (*Settings -> Billing / Workspace Spend Limit*) trzymaj ustawiony miesięczny limit równy darmowej puli `$30`, a nasz skrypt `tools/clean_subtitles_modal_l4.py` dodatkowo blokuje użycie kart innych niż tania karta `L4` oraz pilnuje limitu `$1.50` na pojedynczy film (zwykle wychodzi ok. `$0.03-$0.06` za film).

---

3. **Klucz auto-aktualizacji z GitHuba (`GITHUB_UPDATE_TOKEN` - opcjonalny przy prywatnym repo):**
   - Otrzymasz go od Jakuba (służy wyłącznie do pobierania najnowszych wersji narzędzi `tools/` i Biblii jednym kliknięciem w `AKTUALIZUJ_Z_GITHUBA.command`).

---

## KROK 4: Jedna komenda instalacyjna w Terminalu (automatyczny setup bez hasła Admina)

1. Upewnij się, że rozpakowany folder **`START_MARTYNA_WIDEO`** leży na Twoim **Pulpicie** (`Desktop`).
2. Otwórz na Macu aplikację **Terminal** (`Cmd + Spacja` -> wpisz `Terminal` -> `Enter`).
3. Skopiuj, wklej tę jedną linijkę i naciśnij `Enter`:

```bash
bash ~/Desktop/START_MARTYNA_WIDEO/tools/setup_martyna_mac.sh
```

**Co zrobi ten skrypt automatycznie (w 2-3 minuty, w 100% bez pytania o hasło Maca):**
- pobierze własnego, niezależnego Pythona 3.11 pod procesory Apple M1-M4 przez `uv` (nie otwiera systemowych okienek Apple z kłódką Admina!),
- pobierze natywny `ffmpeg` i `ffprobe` pod procesor Twojego MacBooka i sprawdzi jego działanie,
- zainstaluje lokalny `Claude Code` oraz prywatne środowisko `~/.martyna_ai_venv` (`faster-whisper`, `RapidOCR`, `Pillow`, `OpenCV`, `Modal`),
- poprosi Cię o wklejenie klucza **`ELEVENLABS_API_KEY`** oraz tokenów **`MODAL_TOKEN_ID` / `MODAL_TOKEN_SECRET`** (w trybie ukrytym) i zapisze je w chronionym pliku `~/.martyna_env`, z którego bezpośrednio korzystają nasze narzędzia w `tools/`.

---

## KROK 5: Jak odpalać codzienną pracę po konfiguracji

1. Otwórz folder **`~/Desktop/START_MARTYNA_WIDEO`** w **Antigravity (Gemini)**:
   - aplikacja sama wczyta plik `GEMINI.md` -> wrzucasz pobrane z Google Drive filmy konkurenta + link do naszego nowego sklepu -> Gemini wyciąga transkrypcje, pisze skrypty `1:1` z pazurem DR i odpala `tools/generate_vo_elevenlabs.py`, generując gotowe głosy lektora.
2. Otwórz ten sam folder **`~/Desktop/START_MARTYNA_WIDEO`** w **Claude**:
   - aplikacja sama wczyta plik `CLAUDE.md` -> Claude czyści trudne napisy na karcie `L4` przez `tools/clean_subtitles_modal_l4.py`, pomaga wygenerować darmowe B-rolle w Google Flow, nakłada nasze pigułki napisów przez `tools/render_pills_v116.py`, miksuje muzykę z `assets/bgm/` i buduje podgląd `50/50` (`index.html`).
3. Przed pierwszym projektem kliknij dwa razy plik **`assets/wzory_przed_i_po/index.html`** - zobaczysz na żywo 3 zatwierdzone przykłady Przed i Po.

---

## KROK 6: Jak jednym kliknięciem pobierać najnowsze aktualizacje z GitHuba Jakuba

Nie musisz już za każdym razem pobierać nowej paczki `.zip` z Dysku!
- **Kliknięciem w Finderze:** kliknij dwa razy plik **`AKTUALIZUJ_Z_GITHUBA.command`** w folderze `START_MARTYNA_WIDEO`.
- **Albo w Terminalu / przez Claude:** uruchom `bash tools/update_from_github.sh` (Claude i Antigravity robią to też automatycznie przed startem każdej nowej paczki).
- Skrypt działa w `< 2 sekundy` bez hasła Admina i bez Xcode, pobiera najnowsze zasady (`CLAUDE.md`, `GEMINI.md`, `BIBLIA_EDYCJI_WIDEO_MARTYNA.md`) oraz poprawione skrypty `tools/`, **nie dotykając** Twoich folderów roboczych ani zapisanych kluczy `~/.martyna_env`.

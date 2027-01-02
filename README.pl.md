<p align="center">
  <img src="docs/images/icon.png" alt="Ikona OctoductAI: czarna ośmiornica z rurami zamiast ramion, z których jedna świeci, na koralowym tle" width="128">
</p>

<h1 align="center">OctoductAI</h1>

<p align="center">
  <b>Jedno polecenie do każdej usługi AI, której używasz.</b><br>
  Uruchamia wybrany przez Ciebie model AI, na Twoim komputerze lub w chmurze: do tekstu, obrazów, dźwięku, filmów i nie tylko.
</p>

<p align="center">
  <a href="https://github.com/Infinitinker/OctoductAI/actions/workflows/checks.yml"><img src="https://img.shields.io/github/actions/workflow/status/Infinitinker/OctoductAI/checks.yml?branch=main&label=checks" alt="Testy gałęzi main"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue" alt="Licencja: GPL-3.0-or-later"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-555" alt="Platforma: Windows i Linux">
</p>

[English](README.md) · Polski

Możesz mieć modele w Ollamie i w Unsloth Desktop, obrazy w ComfyUI i konto w OpenRouter. OctoductAI to jeden wiersz poleceń do nich wszystkich.

To dopiero początek: następny w planach jest dostęp dla agentów AI.

## Co robi

- **Pokazuje wszystkie silniki naraz.** `status` mówi, które silniki odpowiadają, w jakiej są wersji i co każdy ma wczytane lub w kolejce.
- **Wymienia modele, które można uruchomić od razu.** `models` podaje nazwę każdego i to, co potrafi: pisać tekst, czytać obrazy, dźwięki, filmy lub pliki PDF, podejmować decyzje, tworzyć obrazy, dźwięki, filmy lub obiekty 3D, czytać tekst na głos, spisywać, co ktoś mówi, tworzyć embeddingi albo układać teksty w ranking. Modelu, który trzeba by najpierw pobrać, nie ma na liście.
- **Pisze tekst.** `text` daje modelowi tekstowemu Twój prompt, czyli to, o co go prosisz, razem z obrazem, nagraniem, filmem lub plikiem PDF, jeśli model czyta takie pliki, i pokazuje odpowiedź na bieżąco.
- **Podejmuje decyzje.** `decision` daje modelowi decyzyjnemu pytanie o tekst: tak lub nie, jedna z Twoich opcji albo ocena, każda ze swoim prawdopodobieństwem.
- **Tworzy obrazy.** `image` zleca ComfyUI lub OpenRouter obraz według Twojego opisu albo zmianę obrazu, który podasz. Nowy model obrazów w każdym z nich działa tu od razu.
- **Tworzy muzykę i dźwięki.** `audio` zleca ComfyUI lub OpenRouter piosenkę, utwór lub dźwięk według Twojego opisu.
- **Czyta na głos.** `speech` zleca Unsloth Desktop, Ollamie, llama.cpp lub OpenRouter przeczytanie tekstu jednym z głosów, które model sam ma.
- **Tworzy filmy.** `video` zleca ComfyUI lub OpenRouter film według Twojego opisu lub na podstawie obrazu albo zmianę filmu: edycję, powiększenie lub wygładzenie ruchu.
- **Tworzy obiekty 3D.** `3d` zleca ComfyUI lub OpenRouter obiekt 3D na podstawie obrazu lub Twojego opisu, w pliku, który otworzy Blender i inne programy 3D.
- **Uruchamia jedno ciężkie zadanie naraz.** Zadanie czeka, aż skończy się poprzednie, a potem zwalnia pamięć kart graficznych z modeli, które trzymają w niej inne silniki. Silnika, który pracuje, nie rusza.
- **Spisuje, co ktoś mówi.** `transcript` zamienia nagranie w tekst, modelem z Unsloth Desktop, Ollamy, llama.cpp lub OpenRouter.
- **Porównuje znaczenia.** `embedding` zleca modelowi zamianę tekstów na liczby, które są sobie bliskie, gdy teksty znaczą coś podobnego: to podstawa wyszukiwania według znaczenia.
- **Układa ranking tekstów.** `ranking` ustawia teksty w kolejności od najlepiej pasującego do pytania, każdy z oceną, modelem z Twojego dysku lub z OpenRouter.
- **Najpierw podaje cenę.** Przy płatnym modelu mówi, ile zadanie może najwyżej kosztować, a takiego, które przekracza Twój limit, nie uruchamia. Limit to 0,10 dolara, jeśli nie podasz innego.
- **Zostaje na Twoim komputerze.** Usługi, która jest gdzie indziej, albo modelu, który tam działa, używa tylko wtedy, gdy podasz nazwę, i mówi wtedy, że pytanie lub praca opuszcza Twój komputer.
- **Nie zdradza Twoich kluczy.** Są w jednym pliku na Twoim dysku, trafiają tylko pod adres, do którego je podasz, i nigdy nie pojawiają się w wyniku ani w błędzie.
- **Nie pobiera modeli.** `status` i `models` tylko czytają, a zadanie działa tylko na modelu, który już masz. Jeden program pomocniczy, do modeli ComfyUI, pobiera `setup`, jeśli się zgodzisz.

| Usługa | Nazwa w poleceniach | Co tu robi, oprócz `status` i `models` |
|---|---|---|
| [Ollama](https://ollama.com), na Twoim komputerze i w swojej chmurze | `ollama` | `text`, `decision`, `speech`, `transcript`, `embedding` |
| [Unsloth Desktop](https://unsloth.ai), na Twoim komputerze | `unsloth` | `text`, `decision`, `speech`, `transcript`, `embedding` |
| [llama.cpp](https://github.com/ggml-org/llama.cpp), na Twoim komputerze | `llamacpp` | `text`, `decision`, `speech`, `transcript`, `embedding`, `ranking` |
| [ComfyUI](https://www.comfy.org), na Twoim komputerze | `comfyui` | `image`, `audio`, `video`, `3d` |
| [OpenRouter](https://openrouter.ai), w chmurze | `openrouter` | `text`, `decision`, `image`, `audio`, `speech`, `video`, `3d`, `transcript`, `embedding`, `ranking` |

## Pierwsze kroki

Potrzebujesz programu git i 64-bitowego systemu Windows (x64) lub Linux (x86_64).

1. Zainstaluj [uv](https://docs.astral.sh/uv/getting-started/installation/) (po angielsku), czyli narzędzie, które instaluje programy napisane w Pythonie, a w razie potrzeby także samego Pythona:
   - Windows: `winget install --id=astral-sh.uv -e`
   - Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. W nowym terminalu zainstaluj OctoductAI:
   ```text
   uv tool install git+https://github.com/Infinitinker/OctoductAI
   ```
   Jeśli terminal nie znajduje potem polecenia `octoductai`, uruchom `uv tool update-shell` i otwórz nowy terminal.
3. Uruchom `octoductai setup`. Polecenie utworzy Twój plik ustawień, `.env`, i powie, gdzie on jest. Potem zapyta, czy zainstalować comfy-cli, darmowy program potrzebny do modeli ComfyUI: to około 80 MB pobierania i około 260 MB na dysku. Jeśli nie używasz ComfyUI, odmów; `setup` możesz uruchomić ponownie w każdej chwili.
4. Otwórz ten plik i dopisz klucze do usług, które ich wymagają; plik mówi, skąd wziąć każdy z nich. Typowe adresy już w nim są:
   - Windows, w programie PowerShell: `notepad "$env:LOCALAPPDATA\OctoductAI\.env"`
   - Linux: `nano ~/.config/OctoductAI/.env`
5. Sprawdź, czy działa: `octoductai status` pokazuje, które silniki odpowiadają, a `octoductai models`, jakie modele możesz uruchomić.
6. Zapytaj o coś jeden z nich, podając jego nazwę z tej listy:
   ```text
   octoductai text "Dlaczego niebo jest niebieskie?" --model ollama:gemma4:e4b
   ```
   Żeby nie podawać `--model` za każdym razem, wpisz tę nazwę w pliku ustawień jako `DEFAULT_TEXT_MODEL`.

## Polecenia

| Polecenie | Co robi |
|---|---|
| `octoductai setup` | Tworzy plik ustawień i nigdy nie zmienia tego, który już jest. Proponuje instalację comfy-cli, którego potrzebują modele ComfyUI, i naprawia je, gdy czegoś w nim brakuje. `--install comfy-cli` instaluje je bez pytania, na potrzeby skryptów. |
| `octoductai status` | Pokazuje, które silniki odpowiadają i co każdy ma wczytane lub w kolejce. |
| `octoductai models` | Wymienia modele, które można uruchomić od razu, jako `<dostawca>:<model>`, i to, co każdy potrafi. Z nazwą modelu wymienia to, co można w nim [ustawić](#ustawienia-modelu). |
| `octoductai text PROMPT` | Daje prompt modelowi tekstowemu i pokazuje jego odpowiedź. |
| `octoductai decision TEKST` | Daje modelowi decyzyjnemu pytania o ten tekst. |
| `octoductai image PROMPT` | Tworzy obraz według promptu albo zmienia podany. |
| `octoductai audio PROMPT` | Tworzy muzykę lub inny dźwięk według promptu. |
| `octoductai speech TEKST` | Czyta tekst na głos. |
| `octoductai video PROMPT` | Tworzy film według promptu lub na podstawie obrazu albo zmienia podany. |
| `octoductai 3d --input PLIK` | Tworzy obiekt 3D na podstawie obrazu albo według promptu, jeśli model go przyjmuje. |
| `octoductai transcript PLIK` | Spisuje, co ktoś mówi w nagraniu. |
| `octoductai embedding TEKST` | Zamienia tekst, lub każdy z kilku, na liczby, które oddają jego znaczenie. |
| `octoductai ranking PYTANIE TEKST` | Ustawia teksty w kolejności od najlepiej pasującego do pytania. |

`status` i `models` przyjmują te opcje:

| Opcja | Co robi |
|---|---|
| `--provider NAZWA` | Pyta tylko tego dostawcę, także wtedy, gdy nie jest na Twoim komputerze. |
| `--endpoint N` | Razem z `--provider`: pyta tylko jego adres numer N. |
| `--json` | Podaje wynik jako JSON, dla programów. |

Polecenia, które uruchamiają model, przyjmują te:

| Opcja | Co robi |
|---|---|
| `--model DOSTAWCA:MODEL` | Wybiera model, zapisany tak, jak podaje go `models` lub `status`. Bez tej opcji używany jest domyślny z ustawień, który ma w nazwie nazwę polecenia: `DEFAULT_TEXT_MODEL` dla `text`, `DEFAULT_VIDEO_MODEL` dla `video`. |
| `--endpoint N` | Wybiera adres dostawcy numer N; bez tej opcji używany jest pierwszy. |
| `--no-cap` | Uruchamia zadanie także wtedy, gdy jego kosztu nie da się poznać z góry lub gdy przekracza limit. |
| `--json` | Podaje wynik jako JSON, dla programów. |

Jeśli zamiast tekstu podasz `-`, polecenie odczyta go ze standardowego wejścia.

### Tekst

```text
octoductai text "Podaj trzy imiona dla kota" --system "Odpowiedz w jednym wierszu."
octoductai text "Co jest na tym obrazie?" --input zdjecie.jpg
octoductai text "O co prosi osoba, która dzwoni?" --input rozmowa.wav
octoductai text - --max-tokens 500 < list.txt
octoductai text "Cześć" --model openrouter:<model> --max-cost 0.02
```

Czwarty przykład czyta prompt z pliku. PowerShell nie zna znaku `<`; napisz w nim `cmd /c "octoductai text - < list.txt"`.

| Opcja | Co robi |
|---|---|
| `--system TEKST` | Daje modelowi wskazówki, które czyta przed promptem. |
| `--input PLIK` | Dodaje plik, który model ma przeczytać: obraz, dźwięk, film lub PDF. Przy kilku plikach powtórz tę opcję. |
| `--max-tokens N` | Ogranicza długość odpowiedzi w tokenach (kawałkach słów), razem z „myśleniem” modelu. Płatna odpowiedź ma limit 4096, jeśli nie podasz innego. |
| `--max-cost DOLARY` | Ogranicza koszt zadania: do 0,10 dolara, jeśli nie podasz innej kwoty. |

Przy każdym modelu `models` mówi, jakie pliki on czyta: `reads-pictures` (obrazy PNG, JPEG lub WebP), `reads-sounds` (dźwięki FLAC, WAV, MP3, M4A lub Ogg), `reads-videos` (filmy MP4, MOV, MKV lub WebM) i `reads-pdfs` (pliki PDF). Zadanie z innym plikiem nawet się nie zacznie. Wysyłany jest zawsze cały plik, nigdy jego adres. Co warto wiedzieć o poszczególnych usługach:

- Ollama przyjmuje dźwięk tylko jako WAV.
- llama.cpp przyjmuje obrazy PNG i JPEG oraz dźwięki WAV, MP3 i FLAC. Do filmów i obrazów WebP potrzebuje programu [FFmpeg](https://ffmpeg.org) na Twoim komputerze. Plików PDF nie przyjmuje.
- Unsloth Desktop mówi, że model czyta dźwięki lub filmy, tylko wtedy, gdy ten model jest wczytany.
- W OpenRouter plik PDF przyjmuje każdy model tekstowy: jeśli sam go nie czyta, OpenRouter najpierw zamienia plik na tekst, bez opłaty. Gdy dodasz plik, kosztu płatnego modelu nie da się poznać z góry, więc zadanie wymaga `--no-cap`.

### Decyzja

```text
octoductai decision "Paczka przyszła uszkodzona." --yes-no "Czy to reklamacja?"
octoductai decision "Paczka przyszła uszkodzona." --choice "Kto ma odpowiedzieć?" --option sprzedaż --option "pomoc=towar uszkodzony lub brakujący"
octoductai decision "Paczka przyszła uszkodzona." --score "Jak pilna jest sprawa?" --level "może czekać" --level "w tym tygodniu" --level "dziś"
```

Odpowiedź podaje prawdopodobieństwo każdej opcji:

```text
pomoc (sprzedaż: 4.0%, pomoc: 96.0%)
```

Ocena to miejsce na skali Twoich poziomów, których może być od 2 do 10; pierwszy to 0. Kilka pytań naraz zapisz w pliku JSON i wskaż go opcją `--questions PLIK`. Pytanie z `options` to wybór, z `levels` ocena, a każde inne to tak lub nie:

```json
{
  "reklamacja": {"question": "Czy to reklamacja?"},
  "zespół": {"question": "Kto ma odpowiedzieć?", "options": {"sprzedaż": null, "pomoc": "towar uszkodzony lub brakujący"}},
  "pilność": {"question": "Jak pilna jest sprawa?", "levels": ["może czekać", "w tym tygodniu", "dziś"]}
}
```

Decyzja przyjmuje `--max-cost`, tak jak `text`.

### Obraz

```text
octoductai image "mała łódka origami złożona z papieru" --model comfyui:image_z_image_turbo
octoductai image "mała łódka origami złożona z papieru" --size 1280x720 --seed 7 --output lodka.png
octoductai image "zmień kolor łódki na czerwony" --model comfyui:image_qwen_image_edit_2511 --input lodka.png
```

Przy każdym modelu `models` mówi, z czego on korzysta, tutaj i w innych poleceniach, które przyjmują `--input`:

- `from-a-picture` (z obrazu), `from-a-video` (z filmu) lub `from-a-sound` (z dźwięku): taki plik jest potrzebny.
- `also-from-a-picture` (także z obrazu), i tak samo z filmem lub dźwiękiem: plik można dodać do promptu, ale bez niego model też działa.
- `or-from-a-picture` (albo z obrazu): obraz podaje się zamiast promptu.
- `without-a-prompt` (bez promptu): model nie przyjmuje słów, bo na przykład tylko powiększa obraz.

**W ComfyUI** modele to szablony z jego własnej galerii, które tworzą obraz i których pliki masz już na dysku. Żeby dodać kolejny, otwórz jego szablon w ComfyUI i pozwól ComfyUI pobrać to, czego brakuje. Model bez promptu uruchamia się tak:

```text
octoductai image --model comfyui:utility_seedvr2_3b_int8_upscale_image --input lodka.png
```

Modelami są też schematy (workflows), które zapiszesz w ComfyUI, na przykład `"comfyui:workflows/moja łódka"`. Taki schemat działa tak, jak został zapisany, z własnym promptem i obrazami, chyba że podasz inne. Uruchamia się tylko to, z czego powstaje obraz. Gdy model w schemacie także opisuje obraz, ten tekst pojawia się po ścieżce pliku.

**W OpenRouter** większość modeli przyjmuje obraz do zmiany razem z promptem: zobacz [Modele w OpenRouter](#modele-w-openrouter).

Polecenie podaje ścieżkę nowego pliku PNG. Pliku, który już istnieje, nigdy nie nadpisuje. Jeśli model daje plik w innej postaci, nazwa dostaje jej końcówkę, na przykład `.jpg`, i polecenie o tym mówi; dotyczy to każdego polecenia, które tworzy pliki. Zanim zacznie, sprawdza, czy w folderze da się zapisać obraz.

| Opcja | Co robi |
|---|---|
| `--input PLIK` | Wskazuje obraz do zmiany: PNG, JPEG lub WebP. Gdy model korzysta z kilku obrazów, powtórz tę opcję. |
| `--size SZEROKOŚĆxWYSOKOŚĆ` | Ustala rozmiar w pikselach; bez tej opcji jest taki, jaki ma model. Model, który zmienia obraz, zachowuje jego rozmiar i nie przyjmuje innego. |
| `--seed N` | Ustala liczbę, od której zaczyna się losowanie: ta sama liczba przy tym samym prompcie i rozmiarze daje ten sam obraz. Bez tej opcji każdy obraz jest inny, a program podaje, jaką liczbę wylosował. Model, w którym nic nie jest losowe, jej nie przyjmuje. |
| `--output PLIK` | Wskazuje plik PNG do zapisania. Bez tej opcji powstaje nowy w bieżącym folderze, nazwany według daty i godziny. |
| `--set NAZWA=WARTOŚĆ` | Zmienia na to zadanie coś innego w modelu. Zobacz [Ustawienia modelu](#ustawienia-modelu). |
| `--max-cost DOLARY` | Tak jak przy tekście; to, co tworzy ComfyUI, nic nie kosztuje. |

### Dźwięk

```text
octoductai audio "łagodny deszcz na blaszanym dachu" --model comfyui:audio_stable_audio_3_medium --set duration=12
octoductai audio "spokojny folk, ciepły kobiecy głos, gitara" --model comfyui:audio_yue2_text2music --set lyrics=- < piosenka.txt
```

W ComfyUI modele wybiera się tak jak przy [obrazie](#obraz), a te z OpenRouter tworzą piosenki lub dźwięki: zobacz [Modele w OpenRouter](#modele-w-openrouter). Prompt mówi, jak to ma brzmieć. Słowa piosenki są ustawieniem jej modelu, tutaj czytanym z pliku; bez nich dostaniesz słowa z przykładu w szablonie. Ustawieniem jest też długość. Każdy model nazywa je po swojemu, a wymienia je `models`: zobacz [Ustawienia modelu](#ustawienia-modelu).

Polecenie podaje ścieżkę nowego pliku FLAC. Przyjmuje `--input`, `--seed`, `--output`, `--set` i `--max-cost`, tak jak `image`. Piosenka z OpenRouter to plik MP3, a jej słowa pojawiają się po ścieżce pliku.

### Mowa

```text
octoductai speech "The boat sails home." --model unsloth:audio-cpp/audio.cpp-gguf/Kokoro-82M-GGUF --set voice=bf_emma
octoductai speech - --output opowiadanie.wav < opowiadanie.txt
```

Głos jest ustawieniem modelu, a bez niego dostaniesz zwykły głos tego modelu. Głosy pokazuje `models` z nazwą modelu: zobacz [Ustawienia modelu](#ustawienia-modelu).

Polecenie podaje ścieżkę nowego pliku WAV. Przyjmuje `--output`, `--set` i `--max-cost`, tak jak `image`, a także `--seed`, jeśli model je ma.

**W Unsloth Desktop** modele to te modele mowy, które tam pobierzesz. Model pobrany tylko w części też jest na liście, ale program odmówi, zanim cokolwiek się wczyta lub pobierze. Aplikacja podaje głosy modelu tylko wtedy, gdy jest on wczytany, więc najpierw uruchom z nim zadanie, a potem `models` z jego nazwą. Kokoro nazywa głos według języka i płci: `af` to głos amerykański żeński, a `bm` brytyjski męski. Polskiego głosu nie ma. Model, który umie mówić głosem według opisu, ma ustawienie `instructions`, na przykład `--set "instructions=an old man with a deep, slow voice"`. W historii aplikacji nic z tego nie zostaje.

**W Ollamie** modele to te, przy których podaje ona `speech`, co robi od wersji 0.40.9. Przyjmuje naraz do 4096 znaków.

**W llama.cpp** modele to te modele mowy, których oba pliki są na dysku, na przykład [Kokoro](https://huggingface.co/ggml-org/Kokoro-82M-GGUF) lub [Reverb TTS](https://huggingface.co/ggml-org/Reverb-TTS-GGUF), który ma też polski głos: zobacz [Modele w llama.cpp](#modele-w-llamacpp). `voice` podaje głosy, które model ma. Jeśli jest `lang`, podaj w nim język tekstu. `seed` pozwala powtórzyć tę samą mowę, a program podaje go po każdym zadaniu.

**W OpenRouter** głosy są podane przy każdym modelu, a niektóre przyjmują też `instructions`: zobacz [Modele w OpenRouter](#modele-w-openrouter).

Głosu zrobionego z czyjegoś nagrania program nie oferuje, a modelu, który działa tylko w ten sposób, nie ma na liście.

### Film

```text
octoductai video "mała łódka origami złożona z papieru na spokojnym jeziorze" --model comfyui:video_wan2_2_14B_t2v --size 832x480 --set enable_turbo_mode=true
octoductai video "łódka płynie w lewo" --model comfyui:video_wan2_2_14B_i2v --input lodka.png --size 832x480
octoductai video "pomaluj łódkę na czerwono" --model comfyui:video_bernini_r_video_editing --input lodka.mp4 --size 832x480
octoductai video --model comfyui:utility_relayvsr_video_x2_upscale --input lodka.mp4
```

Modele wybiera się tak jak przy [obrazie](#obraz), a `models` mówi tymi samymi słowami, z czego każdy korzysta. Każdy plik podaj w `--input`, w dowolnej kolejności; z dwóch obrazów film zaczyna się od pierwszego. Te z OpenRouter opisuje część [Modele w OpenRouter](#modele-w-openrouter). Pisz wprost, co ma być widać: modele biorą słowa dosłownie.

Film powstaje kilka minut, a długi lub duży znacznie dłużej. W tym czasie polecenie co dwie minuty mówi, że zadanie nadal trwa. W ComfyUI Ctrl+C przerywa je, gdy skończy się krok, który trwa: to może zająć minutę. OpenRouter nie umie przerwać filmu, który zaczął. Długość jest ustawieniem modelu, podobnie jak szybszy tryb, który mają niektóre modele, tutaj `enable_turbo_mode`: zobacz [Ustawienia modelu](#ustawienia-modelu). Model, który zmienia film, ma własny rozmiar, więc podaj mu rozmiar swojego filmu.

Polecenie podaje ścieżkę nowego pliku MP4. Przyjmuje `--input`, `--size`, `--seed`, `--output`, `--set` i `--max-cost`, tak jak `image`. Plikiem wejściowym może być obraz PNG, JPEG lub WebP, film MP4, MOV, MKV lub WebM albo dźwięk FLAC, WAV, MP3, M4A lub Ogg. ComfyUI nie przyjmuje plików większych niż 100 MB, chyba że uruchomisz je z większym `--max-upload-size`.

### Obiekt 3D

```text
octoductai 3d --model comfyui:3d_pixal3d_trellis2_image_to_model --input czajnik.png --output czajnik.glb
```

Modele wybiera się tak jak przy [obrazie](#obraz). Większość korzysta z jednego obrazu, na którym najlepiej widać cały obiekt na jednolitym tle, i nie przyjmuje promptu; jeśli model przyjmuje słowa, wpisz prompt przed opcjami.

Polecenie podaje ścieżkę nowego pliku GLB, który otworzą Blender i silniki gier. Przyjmuje `--input`, `--seed`, `--output`, `--set` i `--max-cost`, tak jak `image`. Jedno zadanie tworzy jeden obiekt, także wtedy, gdy ustawienie modelu mówi o kilku. Twój własny schemat też musi dawać plik GLB: inny rodzaj pliku 3D jest odrzucany, gdy już powstanie.

### Transkrypcja

```text
octoductai transcript rozmowa.m4a --model unsloth:audio-cpp/audio.cpp-gguf/Cohere-Transcribe-GGUF --set language=pl
octoductai transcript rozmowa.m4a > rozmowa.txt
```

Polecenie wypisuje tekst. Przyjmuje `--set` i `--max-cost`, tak jak `image`. Model najlepiej słyszy słowa, gdy ktoś mówi: w piosence może zgubić wiele z nich, a w ciszy usłyszeć takie, których nikt nie powiedział.

**W Unsloth Desktop** modele to te modele transkrypcji, które tam pobierzesz. Nagranie to plik FLAC, WAV, MP3, M4A lub Ogg, najwyżej 25 MB: długi WAV zapisz jako MP3. Ustawienie `language` ma ten model, który sam nie rozpoznaje języka, a `models` z jego nazwą pokazuje języki, które zna. Można je pominąć, ale z nim błędów jest mniej.

**W Ollamie** transkrypcję robi też każdy model tekstowy, który czyta dźwięki, na przykład Gemma 4. Nagranie to plik WAV, najwyżej 512 MB i dwie godziny. `language` przyjmuje angielską nazwę lub kod dowolnego języka, a `prompt` słowa, które model ma znać, na przykład nazwiska.

**W llama.cpp** też robi to każdy model tekstowy, który czyta dźwięki: zobacz [Modele w llama.cpp](#modele-w-llamacpp). Nagranie to plik WAV, MP3 lub FLAC. `language` przyjmuje angielską nazwę lub kod języka. `prompt` mówi modelowi, co ma zrobić z nagraniem, w miejsce zwykłego „Transcribe audio to text”.

**W OpenRouter** nagranie to plik FLAC, WAV, MP3, M4A lub Ogg, a `language` to kod języka, na przykład `pl`. Niektóre modele zapisują też, kto mówi. Tylko FLAC i WAV mówią, jak długo trwają, a więc ile zadanie może kosztować: zobacz [Modele w OpenRouter](#modele-w-openrouter).

### Embedding

```text
octoductai embedding "Kot śpi." "Kociak drzemie." "Stopy wzrosły." --model ollama:embeddinggemma-2:740m-q8_0
octoductai embedding - --model ollama:embeddinggemma-2:740m-q8_0 --json < notatka.txt
```

Model zamienia każdy tekst na listę liczb (embedding), zawsze tej samej długości. Im bliżej siebie są dwie listy, tym bliższe są znaczenia: tak program znajduje notatki według tego, o czym są. Porównuj tylko embeddingi z tego samego modelu.

Polecenie wypisuje wiersz na każdy tekst, w podanej kolejności, z liczbami oddzielonymi spacjami. Z `--json` są one w `embeddings`, po liście na każdy tekst. Przyjmuje `--max-cost`, tak jak `text`.

Ollama i llama.cpp odrzucają tekst zbyt długi dla modelu. Unsloth Desktop, który ma do tego jeden model, pomija koniec długiego tekstu i nie mówi o tym: w polskim to, co jest dalej niż mniej więcej pierwsze 150 słów, a w angielskim 450.

### Ranking

```text
octoductai ranking "Jak odkamienić czajnik?" "Czajniki bywają czerwone." "Zagotuj w nim wodę z octem." --model llamacpp:Qwen3-Reranker-4B.Q8_0
```

Model czyta pytanie razem z każdym tekstem i daje tekstowi ocenę. Inaczej niż embedding waży jedno i drugie naraz, więc odróżnia tekst, który odpowiada na pytanie, od takiego, który tylko ma te same słowa.

Polecenie wypisuje wiersz na każdy tekst, od najlepszego: jego ocenę, jego miejsce wśród podanych i początek. Z `--json` są tam też całe teksty, w `ranking`, a oceny nie są zaokrąglone. Co znaczy ocena, zależy od modelu: w Qwen3-Reranker jest od 0 do 1. Porównuj tylko oceny z tego samego modelu i dla tego samego pytania. `-` w miejscu pytania lub tekstu czyta je ze standardowego wejścia.

W OpenRouter też są modele do tego: zobacz [Modele w OpenRouter](#modele-w-openrouter). W llama.cpp model to plik GGUF do rankingu, na przykład [Qwen3-Reranker 4B](https://huggingface.co/Voodisss/Qwen3-Reranker-4B-GGUF-llama_cpp): zobacz [Modele w llama.cpp](#modele-w-llamacpp). Niektórym przeróbkom brakuje części, która daje ocenę, i tych nie ma na liście.

Pytanie i jeden tekst mogą tam mieć razem około 8000 tokenów, czyli jakieś 5000 słów angielskich lub 2500 polskich, albo mniej, gdy model czyta mniej. Dłuższy tekst jest odrzucany, nigdy ucinany.

### Modele w llama.cpp

llama.cpp uruchamia modele z plików GGUF na Twoim dysku, bez aplikacji, która musi być otwarta. Jak to przygotować:

1. Zainstaluj [llama.cpp](https://github.com/ggml-org/llama.cpp), a potem otwórz nowy terminal:
   - Windows: `winget install ggml.llamacpp`
   - Linux: `pixi global install llama.cpp`, przez [pixi](https://pixi.sh). Program pochodzi z conda-forge, gdzie jest budowany dla kart graficznych, z CUDA i z Vulkanem. Dokumentacja llama.cpp podaje [inne sposoby](https://github.com/ggml-org/llama.cpp/blob/master/docs/install.md).
2. Pobierz model w pliku GGUF. Program znajdzie go w zwykłym folderze Hugging Face albo w tym, który podasz w `LLAMACPP_MODELS`. Nazywa się tu tak jak jego plik.

`models` podaje przy każdym, co on robi, a wie to z jego pliku. Są dwa powody, dla których modelu albo części tego, co umie, nie ma na liście:

- **Brakuje drugiego pliku.** Model, który czyta obrazy lub dźwięki albo czyta na głos, ma do tego plik obok siebie, najczęściej z `mmproj` w nazwie. Trzymaj oba w jednym folderze i nie dokładaj tam innego modelu: wtedy wiadomo, czyj to plik.
- **Plik nie mówi, do czego jest model.** OctoductAI nie zgaduje.

OctoductAI znajduje `llama-server`, program z llama.cpp, po nazwie. Uruchamia go na czas zadania, tylko dla tego komputera, a potem kończy, więc nic nie zostaje w pamięci, a każde zadanie wczytuje model od nowa: duży przez jakąś minutę. Pierwsze zadanie trwa jakieś 15 sekund dłużej, bo przygotowuje się sterownik kart graficznych. Model tekstowy, który nie mieści się na kartach, działa częściowo na procesorze, a wtedy wolno.

Jeśli OctoductAI mówi, że `llama-server` nie znajduje karty graficznej, Twój llama.cpp jest zbudowany tylko dla procesora: zainstaluj taki, który jest zbudowany dla kart. Jeśli mówi, że `llama-server` jest za stary, zaktualizuj go: decyzja wymaga wydania b11253 lub nowszego, mowa b12238, a transkrypcja b8784.

### Modele w OpenRouter

OpenRouter ma w chmurze modele wielu firm, do każdego z tutejszych poleceń. Potrzebujesz konta i klucza, a większość modeli jest płatna. Zobacz, co tam jest, a potem wypróbuj któryś:

```text
octoductai models --provider openrouter
octoductai image "zmień kolor czajnika na niebieski" --input czajnik.png --model openrouter:black-forest-labs/flux-3-image-klein --set resolution=768
octoductai speech "Łódka wraca do domu." --model openrouter:heygen/heygen-voice-1-turbo:free
octoductai video "z czajnika unosi się para" --input czajnik.png --model openrouter:tbc/mischief-1
```

Model, którego nazwa kończy się na `:free`, nic nie kosztuje. Przed każdym innym zadaniem OctoductAI mówi, ile może ono najwyżej kosztować. Powyżej 0,10 dolara wymaga wyższego `--max-cost`, a gdy najwyższego kosztu nie da się poznać, `--no-cap`. Koszt jest liczony raczej za wysoko niż za nisko:

| Polecenie | Jak liczony jest koszt | Kiedy działa tylko z `--no-cap` |
|---|---|---|
| `decision` | Według długości tekstu i pytań. | |
| `ranking` | Według długości tekstów, każdego razem z pytaniem. | Gdy model jest płatny od wyszukiwania, tak jak modele Amazona i część modeli Cohere. |
| `speech` | Według długości tekstu. W modelach Google płaci się też za długość mowy, więc liczona jest najdłuższa: do około 0,33 dolara. | Gdy nikt nie podaje, jak długa może być mowa. |
| `audio` | Piosenka ma jedną cenę. Dźwięk jest płatny od sekundy i liczony jest najdłuższy: 0,30 lub 0,90 dolara. | |
| `image` | Od obrazu, często też według rozmiaru i jakości: mniejsze `resolution` obniża koszt, a bez niego liczy się najdroższe. | Gdy płaci się za to, co model pisze, lub za liczbę pikseli, tak jak w Google, OpenAI i Microsofcie. |
| `video` | Od sekundy, a krótszy film jak 5 sekund, bo niektóre firmy liczą co najmniej tyle. | Gdy film powstaje z innego filmu oraz w modelach Seedance. |
| `3d` | Jedna cena: 1,40 dolara według opisu, 1,30 na podstawie obrazu. | Z `face_count` lub `enable_pbr`, które kosztują więcej. |
| `transcript` | Od minuty, także tej zaczętej. | Gdy nagranie nie jest plikiem WAV ani FLAC albo gdy w modelu płaci się za to, co pisze. |

- **Filmu i obiektu 3D nie da się przerwać.** OpenRouter kończy to, co zaczął, i kosztuje to tyle samo, gdy nikt na to nie czeka. Ctrl+C kończy tylko czekanie. OctoductAI podaje wtedy adres, pod którym będzie wynik i który otwiera Twój klucz.
- **Po zadaniu** OctoductAI mówi, ile ono kosztowało. Przy mowie OpenRouter nie podaje tego na czas; pokazuje to [Twoje konto](https://openrouter.ai/activity).
- **Na liście nie ma** modeli, które przyjmują film lub dźwięk tylko jako publiczny adres, ani tych, które rysują tylko liniami, w plikach SVG.

### Ustawienia modelu

W modelu można na jedno zadanie zmienić więcej, na przykład liczbę kroków, w których powstaje obraz. `models` z nazwą modelu pokazuje, co da się ustawić, jakie wartości są przyjmowane i jaka jest teraz:

```text
octoductai models comfyui:image_z_image_turbo
octoductai image "łódka z papieru" --model comfyui:image_z_image_turbo --set steps=12
```

Żeby zmienić kilka rzeczy, powtórz `--set`. `NAZWA=-` czyta wartość ze standardowego wejścia, co przydaje się przy długim tekście. Nazwa lub wartość, której model nie przyjmuje, jest odrzucana i nic się nie uruchamia. W ComfyUI są to ustawienia widoczne na stronie szablonu, pod tymi samymi nazwami; pliki, z których składa się model, do nich nie należą. `text` też przyjmuje `--set`, na przykład `temperature=0.2`.

`--env PLIK` przed poleceniem wskazuje inny plik ustawień. `octoductai --help` wymienia polecenia, `octoductai text --help` opcje jednego z nich, a `octoductai --version` podaje wersję programu.

Wyniki idą na standardowe wyjście, a komunikaty na standardowe wyjście błędów. Kod wyjścia to 0, gdy polecenie zrobiło swoje, 1, gdy zadanie nie zostało wykonane, jego odpowiedź została ucięta, wyniku nie udało się zapisać na wyjście albo `models` nie dostało odpowiedzi od żadnego silnika, 2, gdy polecenie lub ustawienie jest błędne, i 130 po Ctrl+C. Gdy program, który czyta odpowiedź z `text`, zamknie ją wcześniej, jak robi to `head`, zadanie kończy się w tym miejscu, z kodem 0. Na Linuksie program zamknięty sygnałem, na przykład razem z terminalem, najpierw przerywa swoje zadanie i kończy się kodem 128 plus numer sygnału.

Komunikaty programu są po angielsku.

## Pytania

**Gdzie są moje ustawienia i klucze?**
Tylko na Twoim komputerze, w jednym pliku `.env`. Klucze są w nim zapisane zwykłym tekstem, więc traktuj ten plik jak hasło.
- Windows: `%LOCALAPPDATA%\OctoductAI`
- Linux: `~/.config/OctoductAI`, w pliku, który tylko Ty możesz czytać

**Jak podać kilka adresów jednej usługi?**
Rozdziel je średnikiem. Klucz należy do adresu na tym samym miejscu, więc tutaj pierwszy adres nie ma klucza:
```text
OLLAMA_BASE_URLS=http://127.0.0.1:11434;https://ollama.com
OLLAMA_API_KEYS=;twój klucz
```
Jeśli nie używasz jakiejś usługi, zostaw jej adresy puste, a dla llama.cpp `LLAMACPP_PROGRAM`.

**Jak używać modeli z chmury Ollamy?**
Są dwa sposoby i oba wymagają konta na ollama.com:
- Przez aplikację Ollama na Twoim komputerze, bez klucza. Zaloguj się w aplikacji albo poleceniem `ollama signin`, a potem dodaj model poleceniem `ollama pull` z jego nazwą. Pobiera się tylko jego opis. `models` pokazuje go wtedy jako „in the cloud, at ollama.com” (w chmurze).
- Bez aplikacji, z kluczem: adres `https://ollama.com` w ustawieniach, tak jak wyżej.

W obu przypadkach praca opuszcza Twój komputer i OctoductAI o tym mówi. Zadanie działa tylko wtedy, gdy podasz nazwę modelu w poleceniu, i tylko z `--no-cap`, bo Ollama nie podaje ceny z góry:

```text
octoductai text "Opisz port o świcie." --model ollama:gpt-oss:120b-cloud --no-cap
```

**Silnik „does not answer” (nie odpowiada).**
Nie jest uruchomiony albo jego adres w ustawieniach jest niewłaściwy. O llama.cpp program mówi „not found” (nie znaleziono), dopóki nie ma `llama-server`. To nie błąd: pozostałe silniki i tak są pokazane.

**Na liście brakuje modelu, który mam.**
Na liście są tylko modele, dla których jest tu polecenie, więc nie ma na przykład takich, które tylko rozdzielają dźwięk na części. Lista pomija modele, które są na dysku tylko w części. W Unsloth Desktop model decyzyjny jest na liście tylko wtedy, gdy jest wczytany, bo aplikacja nie mówi, które z pozostałych są na dysku. `decision` i tak uruchomi taki, który jest na dysku w całości, jeśli podasz jego nazwę.

**Model z listy się nie wczytuje.**
Lista opiera się na tym, co silnik mówi, że ma. Czy umie go uruchomić, okazuje się dopiero przy wczytywaniu.

**Zadanie mówi, że silnik „is at work on something else” (pracuje nad czymś innym).**
Tego silnika używa inny program, na przykład do obrazu w ComfyUI lub rozmowy w Unsloth Desktop. OctoductAI nigdy tego nie przerywa: spróbuj ponownie, gdy tamta praca się skończy.

**Zadanie usunęło z pamięci model, którego używam.**
Na kartach graficznych jest miejsce na jedno ciężkie zadanie, więc model, który czeka bezczynnie w innym silniku, ustępuje mu miejsca. Następne pytanie do tamtego silnika wczyta go ponownie.

**Pierwsza odpowiedź trwa kilka minut.**
Model się wczytuje. Po zadaniu zostaje w pamięci, więc następne zaczyna się szybciej; Ollama zwalnia go po 5 minutach, chyba że ustawisz w niej inaczej.

**ComfyUI „needs comfy-cli” (potrzebuje comfy-cli).**
Uruchom `octoductai setup` i się zgódź. To samo pomaga po aktualizacji OctoductAI, która przynosi nowsze comfy-cli, i wtedy, gdy comfy-cli przestaje się uruchamiać.

**Na liście brakuje modelu, który mam w ComfyUI.**
Lista zawiera szablony z galerii ComfyUI i Twoje własne schematy, które tworzą obraz, dźwięk, film lub obiekt 3D. Nie ma na niej tych, którym brakuje pliku, które wymagają węzła, którego nie masz, albo mają gdziekolwiek płatny węzeł. Schemat pojawia się na liście, gdy zapiszesz go w ComfyUI. Jeśli na liście nie ma żadnego filmu ani obiektu 3D, zaktualizuj ComfyUI: stare nie ma węzłów, które je pokazują.

**Co zostaje w ComfyUI po zadaniu?**
Nic w jego folderach wejściowym i wyjściowym. Pliki podane w `--input` i gotowy plik leżą w folderze tymczasowym ComfyUI, dopóki ComfyUI się nie zamknie lub nie uruchomi ponownie. Treść promptu znika z listy dawnych zadań ComfyUI i z obu kopii pliku, w którym ComfyUI ją zapisuje. Jeśli przerwiesz zadanie, gdy ComfyUI wczytuje duży model, albo naciśniesz Ctrl+C dwa razy, zadanie może się skończyć za późno na to czyszczenie, a wtedy prompt zostaje na liście, dopóki ComfyUI się nie zamknie.

**Ile kosztuje płatne zadanie?**
Program pokazuje najwyższy koszt przed zadaniem, a prawdziwy po nim: jak liczy go w OpenRouter, jest w części [Modele w OpenRouter](#modele-w-openrouter). To, co tworzy ComfyUI, nic nie kosztuje: powstaje na Twoim komputerze, a płatnych węzłów ComfyUI program nigdy nie uruchamia. Limit nie obejmuje wyszukiwania w sieci, które model robi sam: taki model pobiera opłatę za każde wyszukiwanie.

**Pierwsze `models` trwa długo.**
Unsloth Desktop przegląda dysk, żeby zrobić pierwszą listę, co może trwać 10 sekund lub dłużej. Po 30 sekundach `models` pokazuje to, co ma od pozostałych; spróbuj ponownie nieco później.

**Czy `status` sprawdza mój klucz?**
W Unsloth Desktop i OpenRouter tak. Chmura Ollamy odpowiada na `status` i `models` bez klucza, więc błędny się tam nie ujawni.

**Czy program wysyła coś o mnie?**
Nie. OctoductAI łączy się tylko z adresami z Twoich ustawień, z pypi.org wtedy, gdy pozwolisz `setup` zainstalować comfy-cli, a przy obiekcie 3D z OpenRouter także z magazynem plików w Google, który OpenRouter wskaże i który nie dostaje Twojego klucza. Raporty o użyciu, które wysyła comfy-cli, są wyłączone. Dostawca, który jest gdzie indziej, nie dostaje niczego, dopóki nie podasz jego nazwy w `--provider` lub `--model`, a chmura Ollamy, dopóki nie podasz nazwy jednego z jej modeli. Wtedy dostaje pytanie lub zadanie, z Twoim promptem i plikami, i klucz, który masz dla tego adresu.

**Jak zaktualizować lub usunąć program?**
`uv tool upgrade octoductai` instaluje najnowszą wersję, a `uv tool uninstall octoductai` usuwa program. W obu przypadkach ustawienia i comfy-cli zostają. Żeby usunąć także je, skasuj te foldery:
- Windows: `%LOCALAPPDATA%\OctoductAI`, w którym jest jedno i drugie
- Linux: `~/.config/OctoductAI` z ustawieniami i kluczami oraz `~/.local/share/OctoductAI` z comfy-cli

## Współtworzenie

Obsługa kolejnych usług AI, poprawki i pomysły są mile widziane: zobacz [CONTRIBUTING.md](CONTRIBUTING.md) (po angielsku).

<!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->

Problem z bezpieczeństwem? Zgłoś go prywatnie, jak opisuje [SECURITY.md](SECURITY.md) (po angielsku).

Pozostała dokumentacja (po angielsku):

<!-- shared-end -->

- [docs/architecture.md](docs/architecture.md): jak zbudowany jest OctoductAI
- [docs/development.md](docs/development.md): przygotowanie do pracy z kodem źródłowym, uruchamianie, sprawdzanie i testy

## Wsparcie

OctoductAI jest za darmo, bez reklam i bez śledzenia. Jeśli Ci pomaga, możesz postawić mi kawę:

<!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->

<p>
  <a href="https://ko-fi.com/infinitinker"><img src="https://img.shields.io/badge/Ko--fi-support-FF5E5B?logo=kofi&logoColor=white" alt="Wsparcie na Ko-fi"></a>
  <a href="https://buycoffee.to/infinitinker"><img src="https://img.shields.io/badge/buycoffee.to-support-FFB400" alt="Wsparcie na buycoffee.to"></a>
</p>

Ko-fi przyjmuje karty i PayPal, a buycoffee.to BLIK i polskie przelewy.

<!-- shared-end -->

## Licencja

Copyright (c) 2026 Infinitinker. OctoductAI to wolne oprogramowanie na licencji GNU General Public License w wersji 3 lub nowszej: zobacz [LICENSE](LICENSE).

OctoductAI nie jest powiązany z twórcami silników, usług i programów, z którymi współpracuje, ani przez nich wspierany. Nie ma też związku z innymi produktami i firmami o nazwie Octoduct. Wszystkie nazwy i znaki towarowe należą do ich właścicieli.

# SwitcherooAI

**Jedno polecenie do każdej usługi AI, której używasz: na tym komputerze i w chmurze.**

[English](README.md) · Polski

Możesz mieć modele w Ollamie i w Unsloth Desktop, obrazy w ComfyUI i konto w OpenRouter. SwitcherooAI to jeden wiersz poleceń do nich wszystkich, dla Ciebie i dla agentów AI, które dla Ciebie pracują.

To dopiero początek. Dziś program pokazuje, co działa i jakich modeli możesz użyć. Uruchamianie na nich zadań, takich jak rozmowa, decyzja czy obraz, będzie następne.

## Co robi

- **Pokazuje wszystkie silniki naraz.** `status` mówi, które silniki odpowiadają, w jakiej są wersji i co każdy ma wczytane lub w kolejce.
- **Wymienia modele, które można uruchomić od razu.** `models` podaje nazwę każdego i to, co potrafi: pisać tekst, czytać obrazy, podejmować decyzje. Modelu, który trzeba by najpierw pobrać, nie ma na liście.
- **Zostaje na Twoim komputerze.** Usługę, która jest gdzie indziej, pyta tylko wtedy, gdy podasz jej nazwę, i mówi wtedy, że pytanie opuszcza komputer.
- **Nie zdradza Twoich kluczy.** Są w jednym pliku na Twoim dysku, trafiają tylko pod adres, do którego je podasz, i nigdy nie pojawiają się w wyniku ani w błędzie.
- **Niczego nie zmienia.** `status` i `models` tylko czytają: nie wczytują, nie usuwają z pamięci i nie pobierają żadnego modelu.

| Usługa | Nazwa w poleceniach | `status` | `models` |
|---|---|---|---|
| [Ollama](https://ollama.com), na tym komputerze i w swojej chmurze | `ollama` | tak | tak |
| [Unsloth Desktop](https://unsloth.ai) | `unsloth` | tak | tak |
| [ComfyUI](https://www.comfy.org) | `comfyui` | tak | jeszcze nie |
| [OpenRouter](https://openrouter.ai), w chmurze | `openrouter` | tak | tak |

## Instalacja

Działa w systemach Windows (x64) i Linux (x86_64). Potrzebujesz programu [uv](https://docs.astral.sh/uv/getting-started/installation/), który dostarcza też właściwego Pythona:

```text
uv tool install git+https://github.com/Infinitinker/SwitcherooAI
```

`uv tool upgrade switcherooai` instaluje nowszą wersję, a `uv tool uninstall switcherooai` usuwa program; Twoje ustawienia zostają.

## Konfiguracja

```text
switcherooai setup
```

To polecenie tworzy plik ustawień i mówi, gdzie on jest:

- Windows: `%LOCALAPPDATA%\SwitcherooAI\.env`
- Linux: `~/.config/SwitcherooAI/.env`, który tylko Ty możesz czytać

Otwórz go w edytorze tekstu. Typowe adresy już w nim są, więc dopisujesz tylko klucze do usług, które ich wymagają; plik mówi, skąd wziąć każdy z nich. Dostawca może mieć kilka adresów, a więc i kilka kluczy:

```text
OLLAMA_BASE_URLS=http://127.0.0.1:11434;https://ollama.com
OLLAMA_API_KEYS=;twój klucz
```

Każdy klucz należy do adresu na tym samym miejscu: tutaj pierwszy adres nie ma klucza. Jeśli nie używasz jakiejś usługi, zostaw jej adresy puste.

## Polecenia

| Polecenie | Co robi |
|---|---|
| `switcherooai setup` | Tworzy plik ustawień. Nigdy nie zmienia tego, który już jest. |
| `switcherooai status` | Pokazuje, które silniki odpowiadają i co każdy ma wczytane lub w kolejce. |
| `switcherooai models` | Wymienia modele, które można uruchomić od razu, jako `<dostawca>:<model>`, i to, co każdy potrafi. |

`status` i `models` przyjmują te opcje:

| Opcja | Co robi |
|---|---|
| `--provider NAZWA` | Pyta tylko tego dostawcę, także wtedy, gdy nie jest na tym komputerze. |
| `--endpoint N` | Razem z `--provider`: pyta tylko jego adres numer N. |
| `--json` | Podaje wynik jako JSON, dla programów. |

`--env PLIK` przed poleceniem wskazuje inny plik ustawień. `switcherooai --help` i `switcherooai status --help` pokazują wszystko.

Wyniki idą na standardowe wyjście, a komunikaty na standardowe wyjście błędów. Kod wyjścia to 0, gdy polecenie zrobiło swoje, 1, gdy `models` nie dostało odpowiedzi od żadnego silnika, 2, gdy polecenie lub ustawienie jest błędne, i 130 po Ctrl+C.

Komunikaty programu są po angielsku.

## Pytania

**Silnik „does not answer” (nie odpowiada).** Nie jest uruchomiony albo jego adres w ustawieniach jest niewłaściwy. To nie błąd: pozostałe silniki i tak są pokazane.

**Na liście brakuje modelu, który mam.** Lista pomija modele, które tworzą tylko wektory (embeddings) lub dźwięk, modele, które są na dysku tylko w części, i modele, które Ollama przekazałaby do swojej chmury. W Unsloth Desktop model decyzyjny jest na liście tylko wtedy, gdy jest wczytany, bo aplikacja nie mówi, które z pozostałych są na dysku.

**Model z listy się nie wczytuje.** Lista opiera się na tym, co silnik mówi, że ma. Czy umie go uruchomić, okazuje się dopiero przy wczytywaniu.

**Pierwsze `models` trwa długo.** Unsloth Desktop przegląda dysk, żeby zrobić pierwszą listę, co może trwać 10 sekund lub dłużej. Po 30 sekundach `models` pokazuje to, co ma od pozostałych; spróbuj ponownie, a lista będzie gotowa.

**Czy `status` sprawdza mój klucz?** W Unsloth Desktop i OpenRouter tak. Chmura Ollamy odpowiada na `status` i `models` bez klucza, więc błędny się tam nie ujawni.

**Czy program wysyła coś o mnie?** Nie. SwitcherooAI łączy się tylko z adresami z Twoich ustawień.

## Współpraca

[docs/development.md](docs/development.md) mówi, jak przygotować kod i uruchomić sprawdzenia, a [docs/architecture.md](docs/architecture.md), jak jest zorganizowany. Pull requesty kieruj do gałęzi `dev`.

## Licencja

[GPL-3.0-or-later](LICENSE)

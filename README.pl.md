<p align="center">
  <img src="docs/images/icon.png" alt="Ikona SwitcherooAI: linia, która rozchodzi się na trzy, z jedną drogą wybraną na pomarańczowo" width="96">
</p>

<h1 align="center">SwitcherooAI</h1>

<p align="center">
  <b>Jedno polecenie do każdej usługi AI, której używasz.</b><br>
  Pokazuje, które silniki odpowiadają, na tym komputerze i w chmurze, i jakie modele możesz teraz uruchomić.
</p>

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

## Pierwsze kroki

Potrzebujesz programu git i 64-bitowego systemu Windows (x64) lub Linux (x86_64).

1. Zainstaluj [uv](https://docs.astral.sh/uv/getting-started/installation/) (po angielsku), czyli narzędzie, które instaluje programy napisane w Pythonie, a w razie potrzeby także samego Pythona:
   - Windows: `winget install --id=astral-sh.uv -e`
   - Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. W nowym terminalu zainstaluj SwitcherooAI. Jego repozytorium jest prywatne, więc git musi być zalogowany na konto GitHub, które ma do niego dostęp. Wystarczy zrobić to raz, poleceniem `gh auth login` z [GitHub CLI](https://cli.github.com/) (po angielsku).
   ```text
   uv tool install git+https://github.com/Infinitinker/SwitcherooAI
   ```
   Jeśli terminal nie znajduje potem polecenia `switcherooai`, uruchom `uv tool update-shell` i otwórz nowy terminal.
3. Uruchom `switcherooai setup`. Polecenie utworzy Twój plik ustawień, `.env`, i powie, gdzie on jest.
4. Otwórz ten plik i dopisz klucze do usług, które ich wymagają; plik mówi, skąd wziąć każdy z nich. Typowe adresy już w nim są:
   - Windows, w programie PowerShell: `notepad "$env:LOCALAPPDATA\SwitcherooAI\.env"`
   - Linux: `nano ~/.config/SwitcherooAI/.env`
5. Sprawdź, czy działa: `switcherooai status` pokazuje, które silniki odpowiadają.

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

**Gdzie są moje ustawienia i klucze?**
Tylko na Twoim komputerze, w jednym pliku `.env`. Klucze są w nim zapisane zwykłym tekstem, więc traktuj ten plik jak hasło.
- Windows: `%LOCALAPPDATA%\SwitcherooAI`
- Linux: `~/.config/SwitcherooAI`, w pliku, który tylko Ty możesz czytać

**Jak podać kilka adresów jednej usługi?**
Rozdziel je średnikiem. Klucz należy do adresu na tym samym miejscu, więc tutaj pierwszy adres nie ma klucza:
```text
OLLAMA_BASE_URLS=http://127.0.0.1:11434;https://ollama.com
OLLAMA_API_KEYS=;twój klucz
```
Jeśli nie używasz jakiejś usługi, zostaw jej adresy puste.

**Silnik „does not answer” (nie odpowiada).**
Nie jest uruchomiony albo jego adres w ustawieniach jest niewłaściwy. To nie błąd: pozostałe silniki i tak są pokazane.

**Na liście brakuje modelu, który mam.**
Lista pomija modele, które tworzą tylko wektory (embeddings) lub dźwięk, modele, które są na dysku tylko w części, i modele, które Ollama przekazałaby do swojej chmury. W Unsloth Desktop model decyzyjny jest na liście tylko wtedy, gdy jest wczytany, bo aplikacja nie mówi, które z pozostałych są na dysku.

**Model z listy się nie wczytuje.**
Lista opiera się na tym, co silnik mówi, że ma. Czy umie go uruchomić, okazuje się dopiero przy wczytywaniu.

**Pierwsze `models` trwa długo.**
Unsloth Desktop przegląda dysk, żeby zrobić pierwszą listę, co może trwać 10 sekund lub dłużej. Po 30 sekundach `models` pokazuje to, co ma od pozostałych; spróbuj ponownie nieco później.

**Czy `status` sprawdza mój klucz?**
W Unsloth Desktop i OpenRouter tak. Chmura Ollamy odpowiada na `status` i `models` bez klucza, więc błędny się tam nie ujawni.

**Czy program wysyła coś o mnie?**
Nie. SwitcherooAI łączy się tylko z adresami z Twoich ustawień. Dostawca, który jest gdzie indziej, nie dostaje niczego, dopóki nie podasz jego nazwy w `--provider`. Wtedy dostaje pytanie i klucz, który masz dla tego adresu.

**Jak zaktualizować lub usunąć program?**
`uv tool upgrade switcherooai` instaluje najnowszą wersję, a `uv tool uninstall switcherooai` usuwa program. W obu przypadkach ustawienia zostają; żeby usunąć także klucze, skasuj folder podany w odpowiedzi na pytanie „Gdzie są moje ustawienia i klucze?”.

## Licencja

Copyright (c) 2026 Infinitinker. SwitcherooAI to wolne oprogramowanie na licencji GNU General Public License w wersji 3 lub nowszej: zobacz [LICENSE](LICENSE).

Jak program jest zbudowany, opisuje [docs/architecture.md](docs/architecture.md), a jak nad nim pracować, [docs/development.md](docs/development.md) (oba po angielsku). Pull requesty kieruj do gałęzi `dev`.

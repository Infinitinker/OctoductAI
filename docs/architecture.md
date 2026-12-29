# Architecture

SwitcherooAI is one small package, `switcherooai`, in `src/switcherooai/`. It asks the engines the user has over HTTP and shows what they answer; it has no service and no database of its own, and keeps nothing but the settings file. The words used here are in [terms.md](terms.md).

## Modules

Each module has one job, and imports run only down this list (the import-linter contracts in `pyproject.toml`):

| Module | Job |
|---|---|
| `__main__`, `cli` | The command line: `setup`, `status` and `models`. It chooses the endpoints, asks them and prints the result. |
| `reports` | What `status` and `models` print, as lines or as JSON. |
| `providers` | Which provider answers which question, and one question to many endpoints at once. |
| `providers.ollama`, `providers.unsloth`, `providers.comfyui`, `providers.openrouter` | One provider each: the only place that knows its routes and the form of its answers. None imports another. |
| `providers.engine` | What the providers share: the request itself, its errors, and what the answers are made into. |
| `settings`, `logs` | The `.env` file and the endpoints in it. The lines on standard error. |
| `folders`, `texts` | Where the settings file is, by system and by instance, and whether others can read it: all that differs by system. The texts of the interface, from the catalog of one language. |

Later, a layer for jobs comes between the ways in, which are then the command line, an MCP server and a local server, and the providers.

`tests/` holds one file for each module, with the end-to-end tests in `tests/e2e/`, and `tools/` the license check, the drawing of the icon and the pins.

## The command line

- Without arguments the app shows its help on standard error and ends with 2, since nobody asked for the help and nothing was done. `--help` and `--version` are results: standard output and 0.
- A wrong or incomplete command says what is wrong and which `--help` explains it, the program’s or the command’s own, and ends with 2. So does a setting that cannot be used.
- Standard output holds only the result. Everything else goes to standard error. A reader that closes the output early, such as `head`, is no error.
- An engine that does not answer is a line in the result of `status`, which ends with 0. `models` says it on standard error, and ends with 1 only when no engine answered.
- The app starts no other program, so no window opens by itself.

## Folders

| Instance | Windows, below `%LOCALAPPDATA%` | Linux |
|---|---|---|
| installed | `SwitcherooAI` | `~/.config/SwitcherooAI` |
| from source | `SwitcherooAI Dev` | `~/.config/SwitcherooAI Dev` |
| end-to-end tests | `SwitcherooAI E2E`, in the folder that `SWITCHEROOAI_E2E` names | the same |

The folder holds `.env`. On Linux it lies where `XDG_CONFIG_HOME` points, if that is set. `--env` replaces the settings file and nothing else. The app runs from source when its module lies in `src/switcherooai` below the `pyproject.toml` of SwitcherooAI; an installed package never does, and it ignores `SWITCHEROOAI_E2E`.

## Settings

Each provider has `<PROVIDER>_BASE_URLS` and `<PROVIDER>_API_KEYS`, lists separated by `;` with a key at the place of its address. `src/switcherooai/.env.example` ships in the package and has two jobs: `setup` copies it, and it gives the value of a setting that the user’s file does not name, so the usual addresses are written down once.

A value that cannot be used gives an error that names the setting, never the value. A key is held to printable ASCII without spaces, since a request could not carry another and its error would quote it. On Linux a settings file that others can read or change is refused, and a new one is open to its owner alone from the moment it exists.

## Asking an engine

Every question is a GET that changes nothing: neither `status` nor `models` loads, unloads or downloads a model.

- **Where:** an endpoint on this computer is one at a loopback address or `localhost`; a name such as `engine.localhost` may lead elsewhere, so it does not count. Any other is asked only when `--provider` names its provider, and the app then says that the question leaves the computer.
- **At the same time:** all endpoints are asked at once, each in a thread of its own, so an engine that does not run costs the others nothing. One limit holds for all of them, 10 s for `status` and 30 s for `models`: what has not answered in full by then is said to be late, and the others are shown. Ctrl+C ends the wait at once.
- **With the standard library:** `urllib` is enough for a read, and the `openai` package takes 1.7 s to import, longer than the answers. That package comes with the first job that needs it.
- **Without detours:** a request to this computer never goes through the system’s proxy, and no redirect is followed, since either would take the key to another address.
- **Errors:** a message says what the app saw and which setting to look at. What the engine said is left out, since it can quote the key. An answer in a form the provider’s module does not know counts as no answer, never as a wrong one. So does one that repeats the key, or whose version or name of a model is not text for one line, since those are shown.

## What each engine tells

| Provider | `status` | `models` |
|---|---|---|
| `ollama` | `/api/version`, `/api/ps` | `/api/tags`: the models with the capability `completion` (text) or `decision`, and `vision` as images read. One with `remote_model` or `remote_host` runs in Ollama’s cloud and is left out. |
| `ollama`, at ollama.com | `/api/version` alone, whose number, 0.0.0, is not shown | the same |
| `unsloth` | `/api/health`, `/api/inference/loaded-models`, `/api/settings/systemone`, and `/api/inference/images/status` and `video/status` | `/v1/models` for text, less those that `/api/models/local` calls partial, whose load would download the rest. The loaded decision model. |
| `comfyui` | `/system_stats`, `/queue` | none yet |
| `openrouter` | `/v1/key`, which also shows that the key is good | `/v1/models`: those that answer with text |

What is known of these answers and not in the engines’ documentation:

- Ollama gives `capabilities` in `/api/tags`, though its documentation names it only for `/api/show`.
- Unsloth Desktop looks through the disk for its first `/v1/models`, which took from 4 to more than 10 s, so `models` waits longer than `status`.
- Unsloth Desktop answers a chat request that names a model it does not have with the model that is loaded. A job must therefore check that its model is the loaded one.
- Unsloth Desktop’s list of decision models holds all that it could download, without saying which are on the disk.

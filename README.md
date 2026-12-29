# SwitcherooAI

**One command for every AI service you use, on this computer and in the cloud.**

English · [Polski](README.pl.md)

You may have models in Ollama and in Unsloth Desktop, pictures in ComfyUI and an account at OpenRouter. SwitcherooAI is one command line in front of them all, for you and for the AI agents that work for you.

It is at its beginning. Today it tells you what runs and which models you can use. Running jobs on them, such as a chat, a decision or an image, comes next.

## What it does

- **Shows every engine at once.** `status` tells which engines answer, their versions, and what each has loaded or in its queue.
- **Lists the models that can run now.** `models` names each one and what it can do: write text, read images, make decisions. A model that would have to be downloaded first is not listed.
- **Stays on your computer.** A service somewhere else is asked only when you name it, and SwitcherooAI then says that the question leaves the computer.
- **Keeps your keys to itself.** They are in one file on your disk, go only to the address you gave them for, and never appear in a result or an error.
- **Changes nothing.** `status` and `models` only read: they load, unload and download no model.

| Service | Its name in the commands | `status` | `models` |
|---|---|---|---|
| [Ollama](https://ollama.com), on this computer and in its cloud | `ollama` | yes | yes |
| [Unsloth Desktop](https://unsloth.ai) | `unsloth` | yes | yes |
| [ComfyUI](https://www.comfy.org) | `comfyui` | yes | not yet |
| [OpenRouter](https://openrouter.ai), in the cloud | `openrouter` | yes | yes |

## Installing

It works on Windows (x64) and Linux (x86_64). You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which also brings the right Python:

```text
uv tool install git+https://github.com/Infinitinker/SwitcherooAI
```

`uv tool upgrade switcherooai` brings a newer version, and `uv tool uninstall switcherooai` removes it; your settings stay.

## Setup

```text
switcherooai setup
```

This makes the settings file and says where it is:

- Windows: `%LOCALAPPDATA%\SwitcherooAI\.env`
- Linux: `~/.config/SwitcherooAI/.env`, which only you can read

Open it in a text editor. The usual addresses are already there, so you only add the keys of the services that need one; the file says where to get each. A provider can have several addresses, and so several keys:

```text
OLLAMA_BASE_URLS=http://127.0.0.1:11434;https://ollama.com
OLLAMA_API_KEYS=;your key
```

Each key belongs to the address at the same place: here the first address has none. Leave the addresses of a service empty if you do not use it.

## Commands

| Command | What it does |
|---|---|
| `switcherooai setup` | Makes the settings file. It never changes one that is there. |
| `switcherooai status` | Shows which engines answer, and what each has loaded or in its queue. |
| `switcherooai models` | Lists the models that can run now, as `<provider>:<model>`, and what each can do. |

`status` and `models` take these options:

| Option | What it does |
|---|---|
| `--provider NAME` | Asks this provider alone, also when it is not on this computer. |
| `--endpoint N` | With `--provider`: asks only its address number N. |
| `--json` | Prints the result as JSON, for programs. |

`--env FILE`, before the command, uses another settings file. `switcherooai --help` and `switcherooai status --help` list everything.

Results go to standard output and messages to standard error. The exit code is 0 when the command did its work, 1 when `models` got an answer from no engine, 2 when the command or a setting is wrong, and 130 after Ctrl+C.

## Questions

**An engine “does not answer”.** It is not running, or its address in the settings is not the right one. That is not an error: the other engines are shown all the same.

**A model I have is not on the list.** The list leaves out models that only make embeddings or sound, models that are on the disk only in part, and models that Ollama would pass on to its cloud. In Unsloth Desktop a decision model is listed only while it is loaded, since the app does not say which of the others are on the disk.

**A model on the list does not load.** The list goes by what the engine says it has. Whether the engine knows how to run it shows only when it loads.

**The first `models` takes long.** Unsloth Desktop looks through the disk for its first list, which can take 10 seconds or more. After 30 seconds `models` shows what it has from the others; try again, and the list is ready.

**Does `status` check my key?** For Unsloth Desktop and OpenRouter, yes. The cloud of Ollama answers `status` and `models` without a key, so a wrong one does not show there.

**Is anything sent about me?** No. SwitcherooAI talks only to the addresses in your settings.

## Contributing

[docs/development.md](docs/development.md) tells how to set up the code and run the checks, and [docs/architecture.md](docs/architecture.md) how it is organized. Pull requests go to the `dev` branch.

## License

[GPL-3.0-or-later](LICENSE)

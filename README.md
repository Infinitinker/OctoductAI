<p align="center">
  <img src="docs/images/icon.png" alt="The SwitcherooAI icon: a line that splits into three, with the one way taken in orange" width="96">
</p>

<h1 align="center">SwitcherooAI</h1>

<p align="center">
  <b>One command for every AI service you use.</b><br>
  Shows which engines answer, on this computer and in the cloud, and which models you can run now.
</p>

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

## Getting started

You need git, and Windows (x64) or Linux (x86_64).

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs programs written in Python and brings Python itself where it is missing:
   - Windows: `winget install --id=astral-sh.uv -e`
   - Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. Install SwitcherooAI, in a new terminal. Its repository is private, so git must be signed in to a GitHub account that may open it: `gh auth login`, from the [GitHub CLI](https://cli.github.com/), does that once.
   ```text
   uv tool install git+https://github.com/Infinitinker/SwitcherooAI
   ```
   If the terminal does not find `switcherooai` afterwards, run `uv tool update-shell` and open a new one.
3. Run `switcherooai setup`. It makes your settings file, `.env`, and says where it is.
4. Open that file and add the keys of the services that need one; the file says where to get each. The usual addresses are already there:
   - Windows, in PowerShell: `notepad "$env:LOCALAPPDATA\SwitcherooAI\.env"`
   - Linux: `nano ~/.config/SwitcherooAI/.env`
5. Try it: `switcherooai status` shows which engines answer.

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

**Where are my settings and keys?**
On your computer only, in one file, `.env`. The keys are plain text in it, so treat that file as a password.
- Windows: `%LOCALAPPDATA%\SwitcherooAI`
- Linux: `~/.config/SwitcherooAI`, in a file that only you can read

**How do I give one service several addresses?**
Separate them with a semicolon. A key belongs to the address at the same place, so here the first address has none:
```text
OLLAMA_BASE_URLS=http://127.0.0.1:11434;https://ollama.com
OLLAMA_API_KEYS=;your key
```
Leave the addresses of a service empty if you do not use it.

**An engine “does not answer”.**
It is not running, or its address in the settings is not the right one. That is not an error: the other engines are shown all the same.

**A model I have is not on the list.**
The list leaves out models that only make embeddings or sound, models that are on the disk only in part, and models that Ollama would pass on to its cloud. In Unsloth Desktop a decision model is listed only while it is loaded, since the app does not say which of the others are on the disk.

**A model on the list does not load.**
The list goes by what the engine says it has. Whether the engine knows how to run it shows only when it loads.

**The first `models` takes long.**
Unsloth Desktop looks through the disk for its first list, which can take 10 seconds or more. After 30 seconds `models` shows what it has from the others; try again a little later.

**Does `status` check my key?**
For Unsloth Desktop and OpenRouter, yes. The cloud of Ollama answers `status` and `models` without a key, so a wrong one does not show there.

**Is anything sent about me?**
No. SwitcherooAI talks only to the addresses in your settings. A provider elsewhere gets nothing until you name it with `--provider`. Then it gets the question, and the key you have for that address.

**How do I update or remove it?**
`uv tool upgrade switcherooai` installs the newest version, and `uv tool uninstall switcherooai` removes the app. Your settings stay both times; to remove the keys too, delete the folder named under “Where are my settings and keys?”.

## License

Copyright (c) 2026 Infinitinker. SwitcherooAI is free software under the GNU General Public License, version 3 or later: see [LICENSE](LICENSE).

How it is built is in [docs/architecture.md](docs/architecture.md), and how to work on it in [docs/development.md](docs/development.md). Pull requests go to the `dev` branch.

<p align="center">
  <img src="docs/images/icon.png" alt="The OctoductAI icon: a black octopus whose arms are pipes, one of them glowing, on a coral badge" width="128">
</p>

<h1 align="center">OctoductAI</h1>

<p align="center">
  <b>One command for every AI service you use.</b><br>
  Runs a chat or a decision on the model you choose, on this computer or in the cloud, makes images in ComfyUI, and shows which engines answer and which models you can run now.
</p>

<p align="center">
  <a href="https://github.com/Infinitinker/OctoductAI/actions/workflows/checks.yml"><img src="https://img.shields.io/github/actions/workflow/status/Infinitinker/OctoductAI/checks.yml?branch=main&label=checks" alt="Checks on main"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue" alt="License: GPL-3.0-or-later"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-555" alt="Platform: Windows and Linux">
</p>

English · [Polski](README.pl.md)

You may have models in Ollama and in Unsloth Desktop, pictures in ComfyUI and an account at OpenRouter. OctoductAI is one command line in front of them all, for you and for the AI agents that work for you.

It is at its beginning. Today it shows what runs, runs a chat or a decision on the model you choose, and makes images. A way in for AI agents comes next.

## What it does

- **Shows every engine at once.** `status` tells which engines answer, their versions, and what each has loaded or in its queue.
- **Lists the models that can run now.** `models` names each one and what it can do: write text, read images, make decisions, make images. A model that would have to be downloaded first is not listed.
- **Runs a chat.** `chat` has a text model answer your prompt, with pictures if the model reads them, and shows the answer as it arrives.
- **Runs a decision.** `decide` has a decision model answer a question about a text: yes or no, one of your options, or a score, each with its probability.
- **Makes images.** `image` has ComfyUI make a picture from your words, or change one you give it. A new image model in ComfyUI works here at once.
- **Runs one heavy job at a time.** A job waits until the one before it ends, then unloads the models that other engines keep on the graphics cards. An engine that is at work is left alone.
- **Tells the price first.** A paid model says what the job can cost at most, and one over your limit does not run. The limit is $0.10 unless you give another.
- **Stays on your computer.** A service somewhere else is asked only when you name it, and OctoductAI then says that the question or the work leaves the computer.
- **Keeps your keys to itself.** They are in one file on your disk, go only to the address you gave them for, and never appear in a result or an error.
- **Downloads no model.** `status` and `models` only read, and a job runs only on a model that is there. One helper program, for images, is downloaded by `setup` if you agree.

| Service | Its name in the commands | `status` | `models` | `chat` | `decide` | `image` |
|---|---|---|---|---|---|---|
| [Ollama](https://ollama.com), on this computer and in its cloud | `ollama` | yes | yes | yes | yes | no |
| [Unsloth Desktop](https://unsloth.ai) | `unsloth` | yes | yes | yes | yes | no |
| [ComfyUI](https://www.comfy.org), on this computer | `comfyui` | yes | yes | no | no | yes |
| [OpenRouter](https://openrouter.ai), in the cloud | `openrouter` | yes | yes | yes | no | no |

## Getting started

You need git, and Windows (x64) or Linux (x86_64).

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs programs written in Python and brings Python itself where it is missing:
   - Windows: `winget install --id=astral-sh.uv -e`
   - Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. Install OctoductAI, in a new terminal:
   ```text
   uv tool install git+https://github.com/Infinitinker/OctoductAI
   ```
   If the terminal does not find `octoductai` afterwards, run `uv tool update-shell` and open a new one.
3. Run `octoductai setup`. It makes your settings file, `.env`, and says where it is. Then it asks whether to install comfy-cli, a free program that images need: a download of about 80 MB, which takes about 260 MB on the disk. If you want no images, answer no; you can run `setup` again at any time.
4. Open that file and add the keys of the services that need one; the file says where to get each. The usual addresses are already there:
   - Windows, in PowerShell: `notepad "$env:LOCALAPPDATA\OctoductAI\.env"`
   - Linux: `nano ~/.config/OctoductAI/.env`
5. Try it: `octoductai status` shows which engines answer, and `octoductai models` which models you can run.
6. Ask one of them something, with its name from that list:
   ```text
   octoductai chat "Why is the sky blue?" --model ollama:gemma4:e4b
   ```
   To leave `--model` out, write the name into the settings file, as `DEFAULT_TEXT_MODEL`.

## Commands

| Command | What it does |
|---|---|
| `octoductai setup` | Makes the settings file, and never changes one that is there. Offers to install comfy-cli, which `image` needs, and repairs it when something of it is missing. `--install comfy-cli` installs it without a question, for a script. |
| `octoductai status` | Shows which engines answer, and what each has loaded or in its queue. |
| `octoductai models` | Lists the models that can run now, as `<provider>:<model>`, and what each can do. |
| `octoductai chat PROMPT` | Has a text model answer the prompt. |
| `octoductai decide TEXT` | Has a decision model answer questions about the text. |
| `octoductai image PROMPT` | Makes a picture from the prompt, or changes one. |

`status` and `models` take these options:

| Option | What it does |
|---|---|
| `--provider NAME` | Asks this provider alone, also when it is not on this computer. |
| `--endpoint N` | With `--provider`: asks only its address number N. |
| `--json` | Prints the result as JSON, for programs. |

`chat` and `decide` take these:

| Option | What it does |
|---|---|
| `--model PROVIDER:MODEL` | Runs on this model, as `models` or `status` names it. Without it, on the default one of the settings: `DEFAULT_TEXT_MODEL` or `DEFAULT_DECISION_MODEL`. |
| `--endpoint N` | Runs on the provider’s address number N; without it, on the first. |
| `--no-cap` | Runs the job even when its cost cannot be known beforehand or is over the limit. |
| `--json` | Prints the result as JSON, for programs. |

With `-` in place of the text, `chat`, `decide` and `image` read it from standard input.

### Chat

```text
octoductai chat "Give me three names for a cat" --system "Answer in one line."
octoductai chat "What is in this picture?" --image photo.jpg
octoductai chat - --max-tokens 500 < letter.txt
octoductai chat "Hello" --model openrouter:<model> --max-cost 0.02
```

The third example reads the prompt from a file. PowerShell has no `<`; there, write `cmd /c "octoductai chat - < letter.txt"`.

| Option | What it does |
|---|---|
| `--system TEXT` | Gives the model instructions before the prompt. |
| `--image FILE` | Adds a picture, for a model that reads images: PNG, JPEG or WebP. Repeat it for more. |
| `--max-tokens N` | Sets the longest answer, with the model’s thinking. A paid answer has 4096 unless you say otherwise. |
| `--max-cost DOLLARS` | Sets the most that the job may cost: $0.10 unless you say otherwise. |

### Decide

```text
octoductai decide "The parcel came broken." --yes-no "Is this a complaint?"
octoductai decide "The parcel came broken." --choice "Who should answer?" --option sales --option "support=broken or missing goods"
octoductai decide "The parcel came broken." --score "How urgent is it?" --level "can wait" --level "this week" --level "today"
```

The answer comes with the probability of each option:

```text
support (sales: 4.0%, support: 96.0%)
```

A score is a place on the scale of your levels, of which there can be 2 to 10; the first is 0. For several questions at once, put them into a JSON file and name it with `--questions FILE`. One with `options` is a choice, one with `levels` a score, and any other a yes or no:

```json
{
  "complaint": {"question": "Is this a complaint?"},
  "team": {"question": "Who should answer?", "options": {"sales": null, "support": "broken or missing goods"}},
  "urgency": {"question": "How urgent is it?", "levels": ["can wait", "this week", "today"]}
}
```

### Image

```text
octoductai image "a tiny folded origami paper boat" --model comfyui:image_z_image_turbo
octoductai image "a tiny folded origami paper boat" --size 1280x720 --seed 7 --output boat.png
octoductai image "make the boat red" --model comfyui:image_qwen_image_edit_2511 --input boat.png
```

The models are the templates of ComfyUI’s own gallery that make an image from a prompt, once their model files are on your disk. To get another one, open its template in ComfyUI and let ComfyUI download what it lacks. `models` shows `from-a-picture` beside those that need `--input`.

The command prints the path of the new PNG file. A file that is there is never written over. Before it begins, it checks that an image can be written to the folder.

| Option | What it does |
|---|---|
| `--model comfyui:MODEL` | Runs on this model, as `models` names it. Without it, on `DEFAULT_IMAGE_MODEL` of the settings. |
| `--input FILE` | The picture to change: PNG, JPEG or WebP. |
| `--size WIDTHxHEIGHT` | The size in pixels; without it, the model’s own. A model that changes a picture keeps that one’s size and takes none. |
| `--seed N` | The number that the chance begins from: the same one, with the same prompt and size, gives the same picture. Without it each picture is new, and the command says which seed it had. |
| `--output FILE` | The PNG file to write. Without it, a new one in the current folder, named after the date and time. |
| `--json` | Prints the result as JSON, for programs. |

`--env FILE`, before the command, uses another settings file. `octoductai --help` lists the commands, `octoductai chat --help` the options of one, and `octoductai --version` tells which version you have.

Results go to standard output and messages to standard error. The exit code is 0 when the command did its work, 1 when a job was not done, its answer was cut off, or `models` got an answer from no engine, 2 when the command or a setting is wrong, and 130 after Ctrl+C. When the program that reads a chat’s answer closes it early, as `head` does, the job ends there, with 0. On Linux, a command that a signal ends, as when its terminal closes, stops its job first and ends with 128 and the number of the signal.

## Questions

**Where are my settings and keys?**
On your computer only, in one file, `.env`. The keys are plain text in it, so treat that file as a password.
- Windows: `%LOCALAPPDATA%\OctoductAI`
- Linux: `~/.config/OctoductAI`, in a file that only you can read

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
The list leaves out models that only make embeddings or sound, models that are on the disk only in part, and models that Ollama would pass on to its cloud. In Unsloth Desktop a decision model is listed only while it is loaded, since the app does not say which of the others are on the disk. `decide` runs one that is whole on the disk all the same, if you name it.

**A model on the list does not load.**
The list goes by what the engine says it has. Whether the engine knows how to run it shows only when it loads.

**A job says that an engine “is at work on something else”.**
Another program is using that engine, such as a picture in ComfyUI or a chat in Unsloth Desktop. OctoductAI never stops it: try again when it is done.

**A job unloaded a model I was using.**
The graphics cards have room for one heavy job, so a model that waits idle in another engine makes way for it. The next request to that engine loads it again.

**The first answer takes minutes.**
The model is loading. It stays loaded after the job, so the next one starts sooner; Ollama frees it after 5 minutes unless you set it otherwise there.

**ComfyUI “needs comfy-cli for images”.**
Run `octoductai setup` and answer yes. The same helps after an update of OctoductAI that brings a newer comfy-cli, and when comfy-cli no longer starts.

**An image model I have in ComfyUI is not on the list.**
The list holds the templates of ComfyUI’s gallery that make an image from a prompt. A workflow of your own is not among them, and neither is a template that lacks a file, needs a node you do not have, uses a paid service, or takes no prompt, such as one that only enlarges a picture.

**What stays in ComfyUI after an image?**
Nothing in its input and output folders. The picture you gave with `--input` and the finished one stay in ComfyUI’s temporary folder until ComfyUI ends or starts again. The prompt is taken out of ComfyUI’s list of past jobs and out of the picture, where ComfyUI would write it.

**What does a paid job cost?**
The app shows the highest cost before the job and the real one after it. Images cost nothing: they are made on this computer, and ComfyUI’s paid nodes are never run. The limit does not count web searches that a model does by itself: such a model takes a price for each.

**The first `models` takes long.**
Unsloth Desktop looks through the disk for its first list, which can take 10 seconds or more. After 30 seconds `models` shows what it has from the others; try again a little later.

**Does `status` check my key?**
For Unsloth Desktop and OpenRouter, yes. The cloud of Ollama answers `status` and `models` without a key, so a wrong one does not show there.

**Is anything sent about me?**
No. OctoductAI talks only to the addresses in your settings, and to pypi.org when you let `setup` install comfy-cli, whose own reports on its use are off. A provider elsewhere gets nothing until you name it with `--provider` or `--model`. Then it gets the question or the job, with your prompt and pictures, and the key you have for that address.

**How do I update or remove it?**
`uv tool upgrade octoductai` installs the newest version, and `uv tool uninstall octoductai` removes the app. Your settings and comfy-cli stay both times. To remove them too, delete these folders:
- Windows: `%LOCALAPPDATA%\OctoductAI`, which holds both
- Linux: `~/.config/OctoductAI` with the settings and keys, and `~/.local/share/OctoductAI` with comfy-cli

## Contributing

Support for more AI services, fixes and ideas are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

<!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->

Found a security problem? Please report it privately, as [SECURITY.md](SECURITY.md) describes.

Further documentation:

<!-- shared-end -->

- [docs/architecture.md](docs/architecture.md): how OctoductAI is built
- [docs/development.md](docs/development.md): setting up from source, running it, and the checks and tests

## Support

OctoductAI is free, with no ads and no tracking. If it helps you, you can buy me a coffee:

<!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->

<p>
  <a href="https://ko-fi.com/infinitinker"><img src="https://img.shields.io/badge/Ko--fi-support-FF5E5B?logo=kofi&logoColor=white" alt="Support on Ko-fi"></a>
  <a href="https://buycoffee.to/infinitinker"><img src="https://img.shields.io/badge/buycoffee.to-support-FFB400" alt="Support on buycoffee.to"></a>
</p>

Ko-fi takes cards and PayPal; buycoffee.to suits supporters in Poland, with BLIK and Polish bank transfers.

<!-- shared-end -->

## License

Copyright (c) 2026 Infinitinker. OctoductAI is free software under the GNU General Public License, version 3 or later: see [LICENSE](LICENSE).

OctoductAI is not affiliated with or endorsed by the makers of the engines, services and programs it works with, nor connected with other products and companies named Octoduct. All names and trademarks belong to their owners.

# Architecture

OctoductAI is one small package, `octoductai`, in `src/octoductai/`. It asks the engines the user has over HTTP, has them do a job, and shows what they answer; it has no service and no database of its own, and keeps nothing but the settings file, the lock of the graphics cards and, if the user agreed to it, comfy-cli. The words used here are in [terms.md](terms.md).

## Modules

`src/octoductai/`, from the top down:

| Module | Job |
|---|---|
| `__main__` | The entry: runs the command that was typed, says what went wrong and gives the exit code. |
| `cli/` | The command line. `commands` is what each command does, `arguments` what each takes, `inputs` the texts, files and questions it names, read in, `files` where what a job made is written, `reports` what is printed, as lines or as JSON, `printing` how a result is written, and `signals` how a signal ends the app. |
| `jobs` | The jobs, the same for every way in: find the model, see to the cost and the cards, and run it. |
| `engines` | Which engines there are to ask, what each is doing and which models it can run, with the rule of when one elsewhere is asked: what `status` and `models` show. |
| `gpu` | The lock of the graphics cards and the room on them: the only module that takes the lock, and that orders a model to be loaded or unloaded. |
| `costs` | What a paid job may cost, and did cost. |
| `settings` | The `.env` file and the endpoints in it. |
| `providers/` | The providers, one module or one folder each: the only place that knows its routes and the form of its answers. The folder’s own module is the list of them. |
| `asking/` | How an engine is asked, the same for every provider: `http` for a question or an order, `client` for a text, and for a job that is one request, through the `openai` package, `embeddings`, `ranking` and `sound` for what the engines do alike with those, and `waiting` for many endpoints at once, one, or an answer as it arrives. |
| `environments` | The helpers: each installed in a Python environment of its own. |
| `programs` | A separate program, run with none of the user’s keys and in an empty folder, and ended with the app. That folder is its home as well, but for `llama-server`, which has the user’s home and a key made for the job ([below](#a-ranking-in-llamacpp)). |
| `contract/` | What the core and the providers know of each other: `provider` is what a provider declares about itself, `endpoint` where it answers, `prompts` what a model is asked for, `model_settings` what a model lets the user set, `answers` and `decisions` what its answers are made into, `caller` who has a job done, and `errors` what can go wrong. |
| `logs`, `folders`, `texts/` | The lines on standard error. Where the settings file, the helpers and the lock are, by system and by instance, and whether others can read the settings: what differs by system, with the start of a program and the Python of an environment in `programs`, the signals in `cli/signals` and a closed output in `cli/printing`. The texts of the interface, from the catalog of one language. |

The command line is the only way in today. An MCP server and the local API come beside it, over the same `jobs`.

How the folders are organized:

- **A folder answers one question,** such as which providers there are. What is a single small module has no folder.
- **A provider is a single module** while it is small, and becomes a folder of the same name when it needs several files, as `comfyui`, `unsloth` and `openrouter` did.
- **A module’s name does not repeat its folder’s.** What belongs to the folder as a whole is in its `__init__.py`.
- **`tests/` mirrors the folders:** `tests/providers/test_ollama.py` tests `providers/ollama.py`, and `tests/tools/` the scripts of `tools/`. `test_jobs.py` tests `asking/client.py` too, through the commands, and `cli/test_image.py` most of `filling.py` and `running.py` in `providers/comfyui/`. The end-to-end tests are in `tests/e2e/`.
- **`tools/`** holds the license check, the drawing of the icon and the pins.

### Import directions

`lint-imports` holds them, each as a contract in `pyproject.toml`:

1. **Imports run only down the layers:** `cli`, then `jobs` and `logs`, `engines`, then `gpu`, `costs` and `settings`, then `providers`, then `asking` and `environments`, `programs`, `contract`, and at the bottom `folders` and `texts`. Those on one level do not import each other.
2. **The core knows no provider:** only the list in `providers/__init__.py` imports them.
3. **A provider never imports another.**
4. **The parts of `cli/` do not import each other:** only `commands` puts them together.
5. **Only `asking/client` imports `openai`,** which takes over a second to load.
6. **Nothing imports `mcp` yet,** which takes two seconds to load, so no command waits for it. It is there for the MCP server.
7. **Only the command line imports `argparse`.**

### A new provider

Its module in `providers/` ends with one `Provider`, which names it and says what it can do and how: its status and its models, the functions that do its jobs, how it holds the graphics cards, how it tells the model that it holds, and the helper it needs. What it leaves out, it does not have. Beside the module it needs:

- its place in the list in `providers/__init__.py`, which is also the order in which it is shown;
- its two settings in `.env.example`, which are others for an engine that the app starts itself (`started`);
- a line in the tables below and in [terms.md](terms.md), and in both READMEs.

Three functions do the jobs of every kind: `answer` writes a text, `decide` makes decisions, and `make` makes a result of any other kind: files, a transcript, embeddings or a ranking. `make` gets a `WorkPrompt`, with the kind, the texts, the files to work from and the settings, and gives a `Work`: how the job is ordered, looked at and stopped, which is an error when the job may go on. `most` is the highest cost of a job that the price of its model alone does not tell, and `left` what the user has to know of a job that nothing can stop. What it made is a `Made`, which has room for files, for texts and for numbers. A provider that learns another kind lists it in what its models `can` do, and its `make` sees the kind. 

A new kind itself is:

- a line in `contract/provider.py`, in `FILES` with the form of its files if it makes any;
- a default model in `.env.example`;
- a command: what it takes in `cli/arguments.py`, and what it does in `cli/commands.py`, where a kind in `FILES` is there already. What it prints is in `cli/reports.py`, for people and as JSON;
- its texts in `texts/en.json`, for the command and for what it takes;
- its word in [terms.md](terms.md), and its place in both READMEs.

Nothing else changes: the core asks the contract, and never compares the name of a provider. `tests/providers/test_a_new_provider.py` shows it with one that is made up, and that makes a kind of its own.

## The command line

- Without arguments the app shows its help on standard error and ends with 2, since nobody asked for the help and nothing was done. `--help` and `--version` are results: standard output and 0.
- A wrong or incomplete command says what is wrong and which `--help` explains it, the program’s or the command’s own, and ends with 2. So does a setting that cannot be used.
- Standard output holds only the result. Everything else goes to standard error. A reader that closes the output early, such as `head`, is no error, and the exit code stays the command’s own; any other failed write, such as to a full disk, is an error with a message, and ends with 1. A text whose reader leaves ends at the next piece, with 0: the rest would only hold the graphics cards or cost money. Its job is stopped as by any caller, so the engine is done with it before the cards are free, and its cost is told.
- An engine that does not answer is a line in the result of `status`, which ends with 0. `models` says it on standard error, and ends with 1 only when no engine answered.
- A job that was not done ends with 1, and so does a text whose answer its limit of tokens cut off: the part that came is printed.
- On Linux, SIGTERM and SIGHUP are made an exit, so the app stops its job in the engine and cleans up as after Ctrl+C, then ends with 128 and the number of the signal. One that it was started to ignore stays ignored, and so does a second one, as from a terminal that closes, which would break the cleaning up off.
- The app starts no other program but the helpers and `llama-server`, and those without a window. `setup` installs a helper only after a yes in the terminal or with `--install <name>`. Without a terminal it never waits for an answer: it says what was left out.
- A command that makes files prints the path of each on a line of its own, and then the text that came beside them, if the model gives any. It never writes over a file: one that is there before the job is an error, and when one comes meanwhile, the new one takes the next free name. Before the job, a trial file in the folder shows that there is room for it. One that could not be written whole is taken away, and the seed is told all the same, so that it can be made again.

## Folders

| Instance | Windows, below `%LOCALAPPDATA%` | Linux |
|---|---|---|
| installed | `OctoductAI` | `~/.config/OctoductAI` |
| from source | `OctoductAI Dev` | `~/.config/OctoductAI Dev` |
| end-to-end tests | `OctoductAI E2E`, in the folder that `OCTODUCTAI_E2E` names | the same |

The lock of the graphics cards is `octoductai.lock` in the system’s temporary folder, one for all instances, since they share the cards; on Linux, where users share that folder, the user’s number is in its name. The end-to-end tests have one of their own, in their folder.

The folder of the instance holds `.env`, and on Windows the helpers, each in a folder of its name. On Linux the helpers are in `~/.local/share/<instance>`. The two folders lie where `XDG_CONFIG_HOME` and `XDG_DATA_HOME` point, if those are set. `--env` replaces the settings file and nothing else. The app runs from source when its module lies in `src/octoductai` below the `pyproject.toml` of OctoductAI; an installed package never does, and it ignores `OCTODUCTAI_E2E`.

## Settings

Each provider has `<PROVIDER>_BASE_URLS` and `<PROVIDER>_API_KEYS`, lists separated by `;` with a key at the place of its address. An engine that the app starts itself has `<PROVIDER>_PROGRAM` and `<PROVIDER>_MODELS` instead: the program, and the folder of its models. Its `Endpoint` holds them as a `Program`, and gets its address and a key only for the job. `src/octoductai/.env.example` ships in the package and has two jobs: `setup` copies it, and it gives the value of a setting that the user’s file does not name, so the usual addresses are written down once.

`DEFAULT_<KIND>_MODEL`, such as `DEFAULT_TEXT_MODEL`, names the model of a command that names none. Each kind has one, by the lists in `contract/provider.py`. Without it the job is refused, never given a model that the user did not choose. A default that is elsewhere is refused too, at an address elsewhere or passed on by an engine here: only the command itself sends work out of the computer.

A value that cannot be used gives an error that names the setting, never the value. A key is held to printable ASCII without spaces, since a request could not carry another and its error would quote it. On Linux a settings file that others can read or change is refused, and a new one is open to its owner alone from the moment it exists.

## Asking an engine

A question changes nothing: neither `status` nor `models` loads, unloads or downloads a model.

- **Where:** an endpoint on this computer is one at a loopback address or `localhost`; a name such as `engine.localhost` may lead elsewhere, so it does not count. Any other is asked only when `--provider` names its provider, and the app then says that the question leaves the computer.
- **Passed on:** an engine at a local address may send the work of some of its models to a service elsewhere, as Ollama does with those of its cloud. The provider says so of the model, with the host (`Model.elsewhere`), and a job on it is then one elsewhere: it says that the work leaves, runs only when the command names the model, and takes no lock and no graphics card. In the job its `Endpoint` carries that host, and `Endpoint.here` tells whether the work stays. `local` is about the address alone, such as for the proxy.
- **At the same time:** all endpoints are asked at once, each in a thread of its own, so an engine that does not run costs the others nothing. One limit holds for all of them, 10 s for `status` and 30 s for `models`: what has not answered in full by then is said to be late, and the others are shown. Ctrl+C ends the wait at once.
- **With the standard library:** `urllib` is enough for a read, and the `openai` package takes 1.7 s to import, longer than the answers. Only `asking/client.py` imports it, when a job begins.
- **Without detours:** a request to this computer never goes through the system’s proxy, and no redirect is followed, since either would take the key to another address.
- **Errors:** a message says what the app saw and which setting to look at. What the engine said is left out, since it can quote the key. An answer in a form the provider’s module does not know counts as no answer, never as a wrong one. So does one that repeats the key, or whose version or name of a model is not text for one line, since those are shown.

## Running a job

1. **The model** comes from the command or the settings, and must be on the engine’s list of what can run now. One that is not is never asked for, since the request itself could download it. A text model of Unsloth Desktop may be named with its quantization, as `status` shows it, when that is the one on the list.
2. **The cost** of a paid job is told, or the job refused ([below](#prices)).
3. **The graphics cards** are made ready, for work that stays on this computer ([below](#the-graphics-cards)).
4. **The request** for a text or a decision goes out once, through the `openai` package for text and decisions alike. So does one for speech, a transcript, embeddings or a ranking. The package is held to the settings: no redirect, no second try, no proxy for this computer, and of its headers only those that a request needs, since it would read others, and keys, from `OPENAI_*` variables.
5. **The answer** is shown as it arrives. For work on this computer its first piece must come from the model that was asked for. One that does not end as finished, or at its limit of tokens, has been cut off, which is an error, and so is one without any text. What a model writes cannot steer the terminal: control characters are left out there, though not in a pipe or a file.

A request for work on this computer has no limit of time, since the model may still load; one for work elsewhere ends after 5 minutes of silence. Each wait is in a thread of its own, so Ctrl+C ends it at once, also on Windows. An error there that is no engine’s is a fault of the app, and comes out as what it is.

### The caller

A job knows no terminal: whoever has it done gives it a `Caller`, one for each job, so that a program can have several at once.

- **What is given:** a prompt, a question and a limit are checked as they are made, so none that is empty or of another form reaches an engine, whichever way it comes in. Reading files and standard input, and writing a picture, is the command line’s own.
- **Files to read:** `READS` in `contract/provider.py` has a word for each kind of file that a text model may read, and a model’s `can` has the words of those it does. A provider that takes only some forms of a kind says so in its `forms`. Both are looked at before the job. `Prompt.messages` puts each file whole into the message, in the form that all the engines share, so a provider only says what its models take.
- **Notices:** `tell` takes each line that is not the result, such as what the job may cost, what it waits for, unloads and loads, that it still runs after two minutes and after each two more, and that it leaves the computer. The command line puts them on standard error.
- **Stopping:** once `stop` is set, from any thread, the job ends with `StoppedError`. Everything a job waits for looks at it: the lock of the cards, a load, a helper, an image in the queue, an answer. The work in the engine stops as it does after Ctrl+C: a load and an image are canceled by their numbers, and for a text or a decision the connection is closed, which an engine takes as the end of the job. One that does not confirm the stop may go on with the job, and the caller is told so. The lock of the cards is freed once the engine is no longer at work, or the next job in line would be refused. An unloading that has begun is waited for, since it would go on without the lock. Closing the connection takes a thread of its own, since the one that reads the answer hears of nothing else meanwhile.
- **Errors:** a message of the core says what is wrong and what to do in words that hold for every way in, and carries the parts of the job that its advice is about (`Part`). The command line adds its own names for them: “Correct the size (`--size`)”. So a text below `cli/` never names an option.
- **Settings of a model:** a provider lists what a model takes, such as a size or a seed, each with its form and its limits (`Setting`). The function is the provider’s `settings`, and `models MODEL` shows the list. `taken` reads what the caller gave by it, so a name or a value that is not on it is refused, with what the list has.
- **Cost:** the result of every job has the cost that the service told, None when it told none.

Ctrl+C and the signals need no sign: they raise an error in the main thread, which ends the wait there, and what cleans up is the same. An answer in pieces is closed then and there, also between two pieces: Python may keep a thread that was just being started until its very end, and what that thread holds would be closed without its modules.

### A job in ComfyUI

A model of ComfyUI is a template of its gallery, or a workflow that the user saved in it (`workflows/<name>`), so a new one needs no change here. The provider’s folder takes it from the template to the file:

1. **`gallery`** decides what is a model: one that makes a file of a kind with a command, whose nodes ComfyUI knows, with none of them paid anywhere in it, and with every model file of what would run on the disk. `page` lays the template open for that, with its groups and its switches, since asking comfy-cli takes seconds for each. One that `page` cannot read is left out. A template without a node that reads a text, such as an upscaler, takes no prompt. A workflow of the user’s has a prompt and files of its own, so both may be left out.
2. **`comfy_cli`** has [comfy-cli](https://github.com/Comfy-Org/comfy-cli) turn the template, which is made for ComfyUI’s page, into the graph that ComfyUI runs (`run --print-prompt`), and say whether it has paid nodes (`workflow validate`). Each call says `--where local`. Nothing else is asked of it, and it never sees the prompt of a job; a workflow of the user’s has the one it was saved with.
3. **`graph`** passes over the switches that are set and keeps only what the files of the kind come from, and the text that a model writes beside them. So a node that saves something else, such as a model or a training set, never runs. A template with one in the middle, which hands on what it saved, is no model. Such a node is known by its `filename_prefix`, which all of ComfyUI’s own have; one that somebody else wrote may save under another name. `results` names the nodes that give each kind; those that would save a file are replaced by ones that show it. ComfyUI has none that only shows a video, so the one that cuts a video stands in, with nothing to cut: it encodes the video as `SaveVideo` does, only with a quicker preset, which makes the file larger, and it writes no job into it. A 3D shape that is no file yet goes through the node that makes one of it. Where something is saved, what is only shown is no result.
4. **`fields`** finds the prompt, the size, the seeds and the files to work from by what the nodes do. The prompt is the text on the `positive` side of the sampler. For a song it is the style, and its words are a setting. One that is not certain is never guessed: the job is refused, or `prompts.json` names the field. That table holds only the templates where the rule is no help.
5. **`values`** lists what can be set: what the page shows of the groups and of the nodes outside them, with the limits of every node that gets the value. One whose limits ComfyUI does not tell is left out, and so is the name of a file: those lists hold the files of the user.
6. **`filling`** fills the graph in, each value where it stands, so that every node that gets it from there has the same. A switch that is set changes what runs, so everything is looked up again after that. At the end it looks once more that no node is paid and no file is missing. A file to work from that is over ComfyUI’s own limit is refused here, before the cards are made ready.
7. **`running`** orders the job itself, under a number that the app chose, looks at the queue until it is over, and fetches the files.

Ctrl+C, and any error, stops this job alone: one that waits is taken out of the queue by its number, and one that runs is stopped with `/interrupt`, which names the number too. ComfyUI stops between two steps, and one of a video can take a minute, so the app says that it is stopping the job and waits until the queue no longer has it, for up to two minutes. A second Ctrl+C ends that wait. When the two minutes are over, or that second Ctrl+C comes, the app says that ComfyUI may still be at work on the job. A ComfyUI that says nothing for two minutes ends the job too, and may still finish it by itself.

What is left behind: nothing in ComfyUI’s input and output folders. A file to work from goes there as a form that `httpx2` writes: no name in it can break the form. It lies in a folder with the name of the running instance. That folder and the finished file are in ComfyUI’s temporary folder, which ComfyUI clears when it starts and when it ends. The prompt, which ComfyUI writes into every PNG and FLAC, is taken out of both copies by `clean`, which refuses a file of a form that it does not know. A video and a 3D object come without it, so only the user’s copy is cleaned, to be sure. The job itself is taken out of ComfyUI’s list of past ones. A job that fails or is stopped is cleaned in the same way, unless ComfyUI takes longer than two minutes to stop it, as it can while it loads a large model. ComfyUI itself may keep the last job in its memory.

### Speech and transcripts in Unsloth Desktop

- **The model** is loaded by the path of its file, like one for text. Before that the app is asked what a download of the model would fetch: anything but nothing, and the job is refused.
- **Its voices** and what else can be set are told only while the model is loaded. So they are checked once it is, before the text goes out: the app would leave a voice that it does not know aside and take another.
- **No copied voice:** what the app offers for copying a voice from a recording is left out of the settings, by what its description speaks of, and a model that can do nothing else is not listed.
- **Nothing is kept:** the route is the one that the app’s own “read aloud” takes, which leaves nothing in its history. It gives a WAV without a word in it.
- **The name:** of a loaded model for speech the app tells only the first part, which many share. The whole name is the one whose file it calls resident.
- **A transcript:** the request loads the model it names by itself, and would fetch one that is missing. So a model for that is listed, and found for a job, only when the app says that it is on the disk. The app does not say that it writes one: it lets it end before it unloads the model.
- **The language** of a recording is a setting where the app tells no `auto` among the languages of the model. One that the model does not know the app would pass over, so it is refused here.

### Speech and transcripts elsewhere

`asking/sound` has the two routes that the other engines share, `/v1/audio/speech` and `/v1/audio/transcriptions`; the second is Unsloth Desktop’s too. A provider says which models and settings there are.

- **A speech** comes while it is made, so its WAV says at its beginning that it has no end. The real length is put there before the file is kept. One that breaks off is no result.
- **A transcript** is made from one sound and no prompt with every model, which the kind itself says (`MADE_FROM`), so no model has to.
- **Ollama** tells the voices of a model in `/api/show`, also while it is not loaded. It writes a transcript with any model that answers with text and reads sounds.

### Jobs at OpenRouter

`providers/openrouter` has the routes of each kind: `listed` reads what the lists say of a model, `prices` what it takes, `sound`, `images`, `videos` and `shapes` order the jobs, and `background` waits for those that OpenRouter does without a connection. What a model takes and lets the user set comes from its entry in the list. What no list tells is data, in `models.json`: the longest sound that a model makes, and which models take a video or a sound that is sent, where the others want a public address.

- **A video and a 3D object** are ordered, and then asked about every 5 seconds. No route stops or lists them. So whatever ends the wait, `left` tells the address of the result, or, when the order had no answer, that the job may go on. A question without an answer does not end the wait, since the job is paid: only two minutes of them do.
- **A 3D object** comes as a redirect. It is followed only to `storage.googleapis.com`, in a folder whose name begins with `openrouter-generated-media-`, or to the address of the service itself, and without the key. The routes are an alpha: when their list is not there, the other kinds still are.
- **A song** comes from a chat, in pieces that are each encoded by themselves. A model for songs is one with a price for the request alone, since one that is paid by the token speaks and makes no songs.
- **Speech** comes as bare samples from a model that gives no WAV, and is made into one by what the answer says of its rate.
- **A decision** that the model declines costs money too, which is told.

### Embeddings

- **One request** holds all the texts of a job. The result has one list of numbers for each, all of the same length, or it is no answer.
- **Ollama** is asked by its own route, `/api/embed`, with `truncate` off: it refuses a text that is too long, where the common route cuts it.
- **Unsloth Desktop** has one model for this in its settings, which the request loads, or fetches when it is missing. So it is listed, and found for a job, only when the app says that it is on the disk. It cuts a long text and does not tell. A loaded GGUF model for embeddings would answer in its place, so the name in the answer is compared.
- **OpenRouter** has these models in a list of their own. A job is held to the price of that list, as one for a text is.

### llama.cpp

`providers/llamacpp` starts `llama-server` for a job and ends it after it. `gguf` reads what a file says of itself, `files` finds the models and tells what each can do, `speech` holds what is known of each kind of speech model, and `serving` runs the program. The requests are those of the other engines, in `asking`.

**What a model can do** its file says. A file of which that cannot be told is left out of the list. One that ends before its last tensor begins is not whole, and a model in several files needs all of them. Files are found by their names’ end in the folder and all below it, and nothing is asked of a network.

| Kind | What the file has |
|---|---|
| ranking | the tensor `cls.output.weight`, and `pooling_type` 4, or nothing of that and one class. A conversion without the tensor scores everything near zero. |
| embedding | `pooling_type` 1, 2 or 3 |
| decision | a `decision.type` that `llama-server` knows |
| text | a chat template, its words and its first layer, and nothing of the above. A helper that only guesses the next words of another model has no words of its own. |
| transcript | as for text, with a projector that hears |
| speech | a projector of a kind in `speech`, with a voice where the kind needs one. Kinds that make songs, or that only answer in a live connection, are not there. |

- **A projector** is a file beside the model, with which it reads pictures and sounds or makes speech. Nothing in it names its model. So it is taken for the model’s only where all models beside it are the same one, in whatever quantization: in one version of a repository of Hugging Face, or in one folder. Of several it is the nearest to the model, then the largest.
- **Videos,** and pictures in WebP, `llama-server` reads with `ffmpeg` and `ffprobe`, so a model is listed with them only when both are found.
- **Before the program starts** the app asks it which cards it finds (`--list-devices`). One that finds none would run on the processor and not say so, so the job is refused. What of the model does not fit on the cards has to fit in the memory of the computer, with 4 GB to spare.
- **The program** listens on 127.0.0.1, on a port that was free a moment before, and takes only a request with the key that the job made for it. It gets the key in its surroundings, where other users cannot read it, and the prompt in the request. It is given the paths of the files and `--offline`, so it can fetch nothing.
- **Its home** is the user’s, unlike that of a helper. The driver of the cards keeps there what it has compiled for them, and with an empty home it compiled that for each job anew: on two RTX 3060 with Vulkan a short ranking then took 29 s in place of 14. Of the variables the program still gets only those it needs.
- **The length:** for a ranking, an embedding and a decision the model reads all in one go, so it is the longest text in bytes, with room for what the model puts around it, up to 8,192 tokens, and all of the model has to fit on the cards. With Qwen3-Reranker 4B the full length takes twice the memory of a short one. For the other kinds the program finds by itself the length for which there is room, and how much of the model goes on the cards.
- **A speech** is cut by the program without a word after some 40 seconds, unless the request names how long it may get. So it always does, by the length of the text.
- **Its end:** the program ends with the job, whatever ended that: an error, Ctrl+C, or a reader who takes no more of an answer. It is ended itself and not only its connection, since one that is hard at work does not notice that. The lock is given back when it has ended. An app that is killed, or whose terminal closes, takes it along on Windows, where both are in one job object; on Linux a terminal that closes sends a signal, and only `kill -9` leaves it behind.
- **Nothing is held between two jobs,** so `gpu` has nothing to unload here. Other engines may run a `llama-server` of their own, which this one never touches.
- **Its age:** `llama-server` has a transcript since build b8784, a decision since b11253 and speech since b12238. An older one does not know the address, and the app says which build is needed.

### Helpers

A helper is a separate program that a provider needs, today only comfy-cli. It is no dependency of the package: its own packages would hold those of the app to their versions, and its license is GPL-3.0 alone. `environments` puts it into a Python environment of its own, from a list that ships in the package (`providers/comfyui/comfy-cli.txt`), with the version and the checksum of everything, and only from built packages, so that no code of theirs runs during the install.

- **Whole or not there:** the last file written names the list and the Python it was made with. Without it, or with another list, as after an update of the app, the helper counts as missing. An install that breaks off is removed. `setup` also looks whether every file is there and the program starts, and installs a broken one anew. A job takes the same look only when comfy-cli gives no graph: it tells a comfy-cli that does not start, as after the Python it was made with is removed, from a template that it cannot convert.
- **Nothing of the user’s:** it gets none of the app’s keys and no variable it does not need. Its home is an empty folder, removed after each call, so it is never signed in, changes no settings of a comfy-cli that the user has, and leaves nothing behind.
- **Ends with the app:** a call that still runs when the app ends, with Ctrl+C too, is ended.
- **Ends in time:** a conversion has 2 minutes, a start one, and each of the two steps of an install 30. `setup` offers to repair a helper that hangs.
- **One at a time:** an install and a use hold a lock, a file beside the folder, so neither takes the folder from under the other. Two installs at once come to one: the second finds the helper whole.

### The graphics cards

One heavy job at a time runs on this computer. A job takes the lock, or says that it waits and tries again until the lock is free. The system frees it when the program that holds it ends, however it ends. Under the lock:

1. Every engine on this computer tells what it does. When one is at work, the job is refused and the work left alone. One whose address takes no connection is not there. One that runs and does not tell, as when it refuses the key or breaks off, may be using the cards, so the job is refused as well.
2. The other engines unload what they hold, and the app looks until nothing is held. ComfyUI, which does not tell all that it holds, is asked to free the cards whenever a model has to be loaded elsewhere. Unsloth Desktop, which loads one model for text or speech at a time, unloads its own other models too, and another quantization of the same model counts as another model. Ollama swaps its models by itself.
3. For a model for text or speech of Unsloth Desktop the app checks that the computer has the memory for the load and 4 GB to spare, loads the model, and checks the list of loaded models right before the request. Its other models load with the request itself.

The model stays loaded when the job ends, so the next job on it starts at once. Whatever ends the wait for a load, Ctrl+C too, cancels that load alone, by the number the app gave it. An engine that does not confirm this within 10 seconds may go on loading, and the user is told so. Two addresses with the same port on this computer are one engine.

| Engine | At work | Holds the cards | Unloading |
|---|---|---|---|
| Ollama | does not tell; it lets a model finish before it unloads it | `/api/ps` | `/api/generate` with `keep_alive` 0 |
| Unsloth Desktop | an answer, a text read aloud, a picture, a video, a training or a load that goes on | every loaded model, of any kind | `/v1/unload`, and a route for each other kind; never by force |
| ComfyUI | a job in its queue | more than 512 MB reserved by PyTorch on a card; it loads most models in another way, which it does not tell | `/free`, after one more look at the queue; the answer comes before the memory is free, so the app waits until no more comes free for a second |

**A load never downloads.** Unsloth Desktop is given the path of the model’s GGUF file, which it only opens; given a name, it may fetch what is missing. A model in no single GGUF file is refused, and runs only when the user has loaded it in the app. A decision model of Unsloth Desktop runs when the app says that all of it is on the disk.

### Prices

OpenRouter lists what its models cost, and the app takes the highest price of each kind under any condition the list names. The highest cost of a job counts one token for each byte of the messages as they are sent, more than any prompt has in practice, the whole limit of the answer, which holds the model’s thinking too, and the price of a request. `--max-tokens` sets that limit; without it a paid answer has 4,096 tokens.

- A job that could cost more than `--max-cost`, $0.10 unless given, is refused.
- The request tells OpenRouter the highest prices, so a dearer host is never used, and a free model never runs on one that takes money.
- The routes for images, videos, speech and transcripts take no highest price. There the request names the hosts that it may go to, which are those whose prices were read, and the bound is that of the dearest of them.
- A price nobody knows beforehand runs only with `--no-cap`: that of a router, of a model in Ollama’s cloud by either way, of a file that a paid model reads, and one of a kind the app does not know, such as for pictures that a model makes.
- The cost told after the job is the one in the answer. An answer that broke off may have cost something too, and the app says so.

How each kind is counted at OpenRouter:

| Kind | The bound | Not known |
|---|---|---|
| decision | the bytes of the text and the questions | |
| ranking | the bytes of the question with each text, and 200 tokens around each pair | by the search, which each host may count in its own way |
| embedding | the bytes of the texts | |
| speech | the bytes of the text and the instructions, and the most tokens that the host writes | a price for what is made, with no longest one told |
| audio | the price of a song, or the longest sound that the model makes | |
| image | the dearest price that what was chosen leaves open, and each picture given | by the token or the megapixel |
| video | the dearest price by the second that what was chosen leaves open, for 5 seconds at least, and each picture given; for one that speaks a recording, as long as that | by the token, and from a video |
| 3d | the price of a request, with or without a picture | with a setting, each of which costs more |
| transcript | whole minutes, each begun one in full | by what is written, and a recording in a form whose beginning does not tell its length |

The 5 seconds of a video are there because OpenRouter’s documentation warns that a host may bill a short one as longer, and no list says which. A host that lists its price by the hour instead of the second, as Azure does for transcripts, gets a bound that is far too high, never one too low.

What the bound does not hold: a model that searches the web by itself takes a price for each search.

## What each engine tells

| Provider | `status` | `models` |
|---|---|---|
| `ollama` | `/api/version`, `/api/ps` | `/api/tags`: the models with the capability `completion` (text), `decision`, `embedding` or `speech`, with `vision` as pictures read and `audio` as sounds. A text model that reads sounds writes transcripts too. One with the tag `cloud`, or a tag that ends in `-cloud`, runs in Ollama’s cloud, since the app goes by the name, and so does one with `remote_host` or `remote_model`. |
| `ollama`, at ollama.com | `/api/version` alone, whose number, 0.0.0, is not shown | the same |
| `unsloth` | `/api/health`, `/api/inference/loaded-models`, `/api/settings/systemone`, `/api/settings/embedding-model`, and `/api/inference/images/status`, `video/status` and `audio/stt/status`, all at once | `/v1/models` for text, less those that `/api/models/local` calls partial, whose load would download the rest; what else the loaded one reads is in `/api/inference/status`. Of the same list those for sound that `speak`, or `transcribe` and are on the disk by `audio/stt/status`. The loaded decision model, and the one for embeddings if it is on the disk. |
| `llamacpp` | `llama-server --version` | The GGUF files in the folder of the settings, or in the one of Hugging Face: `HF_HUB_CACHE`, `hub` in `HF_HOME`, or `~/.cache/huggingface/hub`. See [llama.cpp](#llamacpp) for what each can do. |
| `comfyui` | `/system_stats`, `/queue` | `/templates/index.json` and each template of a kind that has a command, `/userdata` for the workflows that the user saved, `/object_info` for the nodes, `/models` and its folders for the files. Needs comfy-cli, without which none of them could run. |
| `openrouter` | `/v1/key`, which also shows that the key is good | `/v1/models`: those that answer with text, and in `input_modalities` what each reads; the same with `output_modalities` for decisions, audio, speech and transcripts. `/v1/embeddings/models`, `/v1/rerank/models`, `/v1/images/models`, `/v1/videos/models` and `/alpha/3d/models`. Those that end in `:batch`, and those that draw only SVG, are left out. |

What is known of these answers and not in the engines’ documentation:

- Ollama gives `capabilities` in `/api/tags`, though its documentation names it only for `/api/show`.
- Ollama’s documentation names WAV alone for a sound, and no video or PDF. It has the capability `speech` since version 0.40.9, so an older one lists no such model.
- OpenRouter gives a PDF to a model that does not read one as a text, by a reader that costs money unless the request names the free one. So the request always names who reads it.
- OpenRouter tells what a speech did cost only at `/v1/generation`, some 15 seconds after it, so the app does not wait for that.
- OpenRouter refuses a job whose highest cost is more than what is left on the account, with 402.
- Unsloth Desktop leaves a PDF out of the message to a model here without a word, so none is sent.
- Unsloth Desktop looks through the disk for its first `/v1/models`, which took from 4 to more than 10 s, so `models` waits longer than `status`.
- Unsloth Desktop answers a request for a text that names a model it does not have with the model that is loaded. A job therefore checks that its model is the loaded one.
- Unsloth Desktop’s list of decision models holds all that it could download, without saying which are on the disk; `/api/settings/systemone/resolve` says it for one.
- Unsloth Desktop answers a load that takes longer than 15 s with 200 before it is done, so an error may come inside that answer. The list of loaded models says how the load ended.
- ComfyUI takes the number of a job from the one who orders it, as `prompt_id` beside the graph. It has to be a UUID.
- ComfyUI answers `/userdata` with an error while the user has saved no workflow.
- comfy-cli’s `workflow validate` says that a template is wrong when a file is missing behind a switch that is off. It still tells whether there are paid nodes, which is all that is read.
- ComfyUI loads a picture, a video or a sound from its temporary folder when the name ends with ` [temp]`. `/upload/image` puts any of them there with `type=temp`.
- ComfyUI marks a paid node with `api_node` in `/object_info`, and files it under `partner`.
- `/object_info` names the files of ComfyUI’s input folder, so it is never shown or kept.

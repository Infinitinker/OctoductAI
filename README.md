<p align="center">
  <img src="docs/images/icon.png" alt="The OctoductAI icon: a black octopus whose arms are pipes, one of them glowing, on a coral badge" width="128">
</p>

<h1 align="center">OctoductAI</h1>

<p align="center">
  <b>One command for every AI service you use.</b><br>
  Runs the AI model you choose, on your own computer or in the cloud, for text, images, sound, video and more.
</p>

<p align="center">
  <a href="https://github.com/Infinitinker/OctoductAI/actions/workflows/checks.yml"><img src="https://img.shields.io/github/actions/workflow/status/Infinitinker/OctoductAI/checks.yml?branch=main&label=checks" alt="Checks on main"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue" alt="License: GPL-3.0-or-later"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-555" alt="Platform: Windows and Linux">
</p>

English · [Polski](README.pl.md)

You may have models in Ollama and in Unsloth Desktop, pictures in ComfyUI and an account at OpenRouter. OctoductAI is one command line in front of them all.

It is at its beginning: a way in for AI agents comes next.

## What it does

- **Shows every engine at once.** `status` tells which engines answer, their versions, and what each has loaded or in its queue.
- **Lists the models that can run now.** `models` names each one and what it can do: write text, read pictures, sounds, videos or PDFs, make decisions, make images, sounds, videos or 3D objects, read a text aloud, write down what is said, make embeddings, or rank texts. A model that would have to be downloaded first is not listed.
- **Writes text.** `text` has a text model answer your prompt, with a picture, a recording, a video or a PDF if the model reads such files, and shows the answer as it arrives.
- **Makes decisions.** `decision` has a decision model answer a question about a text: yes or no, one of your options, or a score, each with its probability.
- **Makes images.** `image` has ComfyUI or OpenRouter make a picture from your words, or change one you give it. A new image model of either works here at once.
- **Makes music and sounds.** `audio` has ComfyUI or OpenRouter make a song, a piece of music or a sound from your words.
- **Reads aloud.** `speech` has Unsloth Desktop, Ollama, llama.cpp or OpenRouter read a text in one of the voices that the model has of its own.
- **Makes videos.** `video` has ComfyUI or OpenRouter make a video from your words or from a picture, or change one: edit it, enlarge it or make it smoother.
- **Makes 3D objects.** `3d` has ComfyUI or OpenRouter make a 3D object from a picture or your words, as a file that Blender and other 3D programs open.
- **Runs one heavy job at a time.** A job waits until the one before it ends, then unloads the models that other engines keep on the graphics cards. An engine that is at work is left alone.
- **Writes down what is said.** `transcript` turns a recording into text, with a model of Unsloth Desktop, Ollama, llama.cpp or OpenRouter.
- **Compares meanings.** `embedding` has an embedding model turn texts into numbers that are near each other when the texts mean something alike: the groundwork for a search by meaning.
- **Ranks texts.** `ranking` puts texts in the order of how well they fit a question, each with a score, with a model on your disk or at OpenRouter.
- **Tells the price first.** A paid model says what the job can cost at most, and one over your limit does not run. The limit is $0.10 unless you give another.
- **Stays on your computer.** A service somewhere else, or a model that runs there, is used only when you name it, and OctoductAI then says that the question or the work leaves your computer.
- **Keeps your keys to itself.** They are in one file on your disk, go only to the address you gave them for, and never appear in a result or an error.
- **Downloads no model.** `status` and `models` only read, and a job runs only on a model that is there. One helper program, for the models of ComfyUI, is downloaded by `setup` if you agree.

| Service | Its name in the commands | What it does here, beside `status` and `models` |
|---|---|---|
| [Ollama](https://ollama.com), on your computer and in its cloud | `ollama` | `text`, `decision`, `speech`, `transcript`, `embedding` |
| [Unsloth Desktop](https://unsloth.ai), on your computer | `unsloth` | `text`, `decision`, `speech`, `transcript`, `embedding` |
| [llama.cpp](https://github.com/ggml-org/llama.cpp), on your computer | `llamacpp` | `text`, `decision`, `speech`, `transcript`, `embedding`, `ranking` |
| [ComfyUI](https://www.comfy.org), on your computer | `comfyui` | `image`, `audio`, `video`, `3d` |
| [OpenRouter](https://openrouter.ai), in the cloud | `openrouter` | `text`, `decision`, `image`, `audio`, `speech`, `video`, `3d`, `transcript`, `embedding`, `ranking` |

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
3. Run `octoductai setup`. It makes your settings file, `.env`, and says where it is. Then it asks whether to install comfy-cli, a free program that the models of ComfyUI need: a download of about 80 MB, which takes about 260 MB on the disk. If you do not use ComfyUI, answer no; you can run `setup` again at any time.
4. Open that file and add the keys of the services that need one; the file says where to get each. The usual addresses are already there:
   - Windows, in PowerShell: `notepad "$env:LOCALAPPDATA\OctoductAI\.env"`
   - Linux: `nano ~/.config/OctoductAI/.env`
5. Try it: `octoductai status` shows which engines answer, and `octoductai models` which models you can run.
6. Ask one of them something, with its name from that list:
   ```text
   octoductai text "Why is the sky blue?" --model ollama:gemma4:e4b
   ```
   To leave `--model` out, write the name into the settings file, as `DEFAULT_TEXT_MODEL`.

## Commands

| Command | What it does |
|---|---|
| `octoductai setup` | Makes the settings file, and never changes one that is there. Offers to install comfy-cli, which the models of ComfyUI need, and repairs it when something of it is missing. `--install comfy-cli` installs it without a question, for a script. |
| `octoductai status` | Shows which engines answer, and what each has loaded or in its queue. |
| `octoductai models` | Lists the models that can run now, as `<provider>:<model>`, and what each can do. With the name of a model, lists what can be [set](#settings-of-a-model) for it. |
| `octoductai text PROMPT` | Has a text model answer the prompt. |
| `octoductai decision TEXT` | Has a decision model answer questions about the text. |
| `octoductai image PROMPT` | Makes a picture from the prompt, or changes one. |
| `octoductai audio PROMPT` | Makes music or another sound from the prompt. |
| `octoductai speech TEXT` | Reads the text aloud. |
| `octoductai video PROMPT` | Makes a video from the prompt or a picture, or changes one. |
| `octoductai 3d --input FILE` | Makes a 3D object from the picture, or from a prompt with a model that takes one. |
| `octoductai transcript FILE` | Writes down what is said in a recording. |
| `octoductai embedding TEXT` | Turns the text, or each of several, into the numbers that stand for its meaning. |
| `octoductai ranking QUESTION TEXT` | Puts the texts in the order of how well they fit the question. |

`status` and `models` take these options:

| Option | What it does |
|---|---|
| `--provider NAME` | Asks this provider alone, also when it is not on your computer. |
| `--endpoint N` | With `--provider`: asks only its address number N. |
| `--json` | Prints the result as JSON, for programs. |

The commands that run a model take these:

| Option | What it does |
|---|---|
| `--model PROVIDER:MODEL` | Runs on this model, as `models` or `status` names it. Without it, on the default one of the settings, which has the command’s name in it: `DEFAULT_TEXT_MODEL` for `text`, `DEFAULT_VIDEO_MODEL` for `video`. |
| `--endpoint N` | Runs on the provider’s address number N; without it, on the first. |
| `--no-cap` | Runs the job even when its cost cannot be known beforehand or is over the limit. |
| `--json` | Prints the result as JSON, for programs. |

With `-` in place of the text, they read it from standard input.

### Text

```text
octoductai text "Give me three names for a cat" --system "Answer in one line."
octoductai text "What is in this picture?" --input photo.jpg
octoductai text "What does the caller ask for?" --input call.wav
octoductai text - --max-tokens 500 < letter.txt
octoductai text "Hello" --model openrouter:<model> --max-cost 0.02
```

The fourth example reads the prompt from a file. PowerShell has no `<`; there, write `cmd /c "octoductai text - < letter.txt"`.

| Option | What it does |
|---|---|
| `--system TEXT` | Gives the model instructions before the prompt. |
| `--input FILE` | Adds a file for the model to read: a picture, a sound, a video or a PDF. Repeat it for more. |
| `--max-tokens N` | Sets the longest answer, with the model’s thinking. A paid answer has 4096 unless you say otherwise. |
| `--max-cost DOLLARS` | Sets the most that the job may cost: $0.10 unless you say otherwise. |

`models` says beside each model which files it reads: `reads-pictures` (PNG, JPEG or WebP), `reads-sounds` (FLAC, WAV, MP3, M4A or Ogg), `reads-videos` (MP4, MOV, MKV or WebM) and `reads-pdfs`. A job with any other file is refused before it begins. The file is sent whole, never as an address. What to know of each service:

- Ollama takes a sound only as WAV.
- llama.cpp takes pictures as PNG or JPEG and sounds as WAV, MP3 or FLAC. For videos and WebP it needs [FFmpeg](https://ffmpeg.org) on your computer. It takes no PDF.
- Unsloth Desktop tells that a model reads sounds or videos only while that model is loaded.
- At OpenRouter every text model takes a PDF: for one that reads none, OpenRouter makes a text of it first, at no price. With a file, what a paid model will cost cannot be known beforehand, so the job needs `--no-cap`.

### Decision

```text
octoductai decision "The parcel came broken." --yes-no "Is this a complaint?"
octoductai decision "The parcel came broken." --choice "Who should answer?" --option sales --option "support=broken or missing goods"
octoductai decision "The parcel came broken." --score "How urgent is it?" --level "can wait" --level "this week" --level "today"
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

A decision takes `--max-cost`, as `text` does.

### Image

```text
octoductai image "a tiny folded origami paper boat" --model comfyui:image_z_image_turbo
octoductai image "a tiny folded origami paper boat" --size 1280x720 --seed 7 --output boat.png
octoductai image "make the boat red" --model comfyui:image_qwen_image_edit_2511 --input boat.png
```

`models` says beside each model what it works from, here and for the other commands that take `--input`:

- `from-a-picture`, `from-a-video` or `from-a-sound`: it needs such a file.
- `also-from-a-picture`, and the same for a video or a sound: it takes one beside the prompt, and works without it too.
- `or-from-a-picture`: it takes a picture in place of the prompt.
- `without-a-prompt`: it takes no words, such as one that only enlarges a picture.

**In ComfyUI** the models are the templates of its own gallery that make an image, once their model files are on your disk. To get another one, open its template in ComfyUI and let ComfyUI download what it lacks. One without a prompt runs like this:

```text
octoductai image --model comfyui:utility_seedvr2_3b_int8_upscale_image --input boat.png
```

The workflows that you saved in ComfyUI are models too, such as `"comfyui:workflows/my boat"`. One runs as you saved it, with its own prompt and pictures, unless you give others. Only what its image comes from runs. When it also has a model describe the image, that text is printed after the path.

**At OpenRouter** most models take a picture to change beside the prompt: see [Models at OpenRouter](#models-at-openrouter).

The command prints the path of the new PNG file. A file that is there is never written over. A model that gives another form gets the ending of that form, such as `.jpg`, and the command says so; this holds for every command that makes files. Before it begins, it checks that an image can be written to the folder.

| Option | What it does |
|---|---|
| `--input FILE` | The picture to change: PNG, JPEG or WebP. Repeat it for a model that works from more than one. |
| `--size WIDTHxHEIGHT` | The size in pixels; without it, the model’s own. A model that changes a picture keeps that one’s size and takes none. |
| `--seed N` | The number that the chance begins from: the same one, with the same prompt and size, gives the same picture. Without it each picture is new, and the command says which seed it had. A model without chance in it takes none. |
| `--output FILE` | The PNG file to write. Without it, a new one in the current folder, named after the date and time. |
| `--set NAME=VALUE` | Sets something else of the model for this job. See [Settings of a model](#settings-of-a-model). |
| `--max-cost DOLLARS` | As for a text; what ComfyUI makes costs nothing. |

### Audio

```text
octoductai audio "gentle rain on a tin roof" --model comfyui:audio_stable_audio_3_medium --set duration=12
octoductai audio "slow folk, warm female vocal, acoustic guitar" --model comfyui:audio_yue2_text2music --set lyrics=- < song.txt
```

In ComfyUI the models are found as for an [image](#image), and those at OpenRouter make songs or sounds: see [Models at OpenRouter](#models-at-openrouter). The prompt says how it should sound. The words of a song are a setting of its model, here read from a file; without them you get those of the template’s example. So is the length. Each model has its own names for these, and `models` lists them: see [Settings of a model](#settings-of-a-model).

The command prints the path of the new FLAC file. It takes `--input`, `--seed`, `--output`, `--set` and `--max-cost`, as `image` does. A song at OpenRouter comes as MP3, with its words printed after the path.

### Speech

```text
octoductai speech "The boat sails home." --model unsloth:audio-cpp/audio.cpp-gguf/Kokoro-82M-GGUF --set voice=bf_emma
octoductai speech - --output story.wav < story.txt
```

The voice is a setting of the model, and without it you get the model’s usual one. `models` with the name of the model lists its voices: see [Settings of a model](#settings-of-a-model).

The command prints the path of the new WAV file. It takes `--output`, `--set` and `--max-cost`, as `image` does, and `--seed` where the model has that.

**In Unsloth Desktop** the models are those for speech that you have downloaded there. One that is there only in part is listed too, but it is refused before anything is loaded or downloaded. The app tells the voices of a model only while it is loaded, so first run a job with it, and then `models` with its name. Kokoro names a voice by its language and its sex: `af` is American and female, `bm` British and male. None of its voices is Polish. A model that can follow a description of a voice has the setting `instructions`, such as `--set "instructions=an old man with a deep, slow voice"`. Nothing of it stays in the app’s history.

**In Ollama** the models are those that it lists with `speech`, which it has since version 0.40.9. It takes up to 4,096 characters at once.

**In llama.cpp** the models are those for speech of which both files are on the disk, such as [Kokoro](https://huggingface.co/ggml-org/Kokoro-82M-GGUF), or [Reverb TTS](https://huggingface.co/ggml-org/Reverb-TTS-GGUF), which has a Polish voice too: see [Models in llama.cpp](#models-in-llamacpp). `voice` lists the voices that the model has. Where there is `lang`, give it the language of the text. `seed` makes the same speech again, and is told after each.

**At OpenRouter** the voices are listed for each model, and some follow `instructions` too: see [Models at OpenRouter](#models-at-openrouter).

A voice made from someone’s recording is not offered, and a model that only works that way is not listed.

### Video

```text
octoductai video "a tiny folded origami paper boat on a calm lake" --model comfyui:video_wan2_2_14B_t2v --size 832x480 --set enable_turbo_mode=true
octoductai video "the boat sails to the left" --model comfyui:video_wan2_2_14B_i2v --input boat.png --size 832x480
octoductai video "paint the boat red" --model comfyui:video_bernini_r_video_editing --input boat.mp4 --size 832x480
octoductai video --model comfyui:utility_relayvsr_video_x2_upscale --input boat.mp4
```

The models are found as for an [image](#image), and `models` says in the same words what each works from. Give each file with `--input`, in any order; of two pictures, the video begins with the first one. Those at OpenRouter are in [Models at OpenRouter](#models-at-openrouter). Say plainly what is to be seen: the models take words literally.

A video takes minutes, and a long or a large one many. While it is made, the command says every two minutes that the job still runs. In ComfyUI Ctrl+C stops it, once the step that it is at is done: that can take a minute. OpenRouter cannot stop a video that it has begun. The length is a setting of the model, and so is the quicker way that some models have, here `enable_turbo_mode`: see [Settings of a model](#settings-of-a-model). A model that edits a video has a size of its own, so give it the one of your video.

The command prints the path of the new MP4 file. It takes `--input`, `--size`, `--seed`, `--output`, `--set` and `--max-cost`, as `image` does. A file to work from may be a PNG, JPEG or WebP picture, an MP4, MOV, MKV or WebM video, or a FLAC, WAV, MP3, M4A or Ogg sound. ComfyUI takes none over 100 MB unless it is started with a higher `--max-upload-size`.

### 3D object

```text
octoductai 3d --model comfyui:3d_pixal3d_trellis2_image_to_model --input teapot.png --output teapot.glb
```

The models are found as for an [image](#image). Most work from one picture of the object, best a whole one on a plain background, and take no prompt; for one that takes words, write the prompt before the options.

The command prints the path of the new GLB file, a form that Blender and game engines open. It takes `--input`, `--seed`, `--output`, `--set` and `--max-cost`, as `image` does. One job makes one object, also when a setting of the model asks for several. A workflow of yours has to give a GLB too: another form of 3D file is refused once it is made.

### Transcript

```text
octoductai transcript talk.m4a --model unsloth:audio-cpp/audio.cpp-gguf/Cohere-Transcribe-GGUF --set language=en
octoductai transcript talk.m4a > talk.txt
```

The command prints the text. It takes `--set` and `--max-cost`, as `image` does. A model hears words best when someone speaks: of a song it may miss many, and in silence it may hear words that nobody said.

**In Unsloth Desktop** the models are those for transcripts that you have downloaded there. The recording is a FLAC, WAV, MP3, M4A or Ogg file of up to 25 MB: save a long WAV as MP3. `language` is there for a model that does not find the language out by itself, and `models` with its name lists those that it knows. It can be left out, but naming it makes mistakes rarer.

**In Ollama** every text model that reads sounds writes a transcript too, such as Gemma 4. The recording is a WAV of up to 512 MB and two hours. `language` takes the name or the code of any language, and `prompt` words to know, such as names.

**In llama.cpp** every text model that reads sounds does it too: see [Models in llama.cpp](#models-in-llamacpp). The recording is a WAV, MP3 or FLAC. `language` takes the name or the code of a language. `prompt` is what the model is told to do with the recording, in place of “Transcribe audio to text”.

**At OpenRouter** the recording is a FLAC, WAV, MP3, M4A or Ogg file, and `language` its code, such as `pl`. Some models write down who speaks too. Only a FLAC or a WAV tells how long it is, and so what the job can cost: see [Models at OpenRouter](#models-at-openrouter).

### Embedding

```text
octoductai embedding "The cat sleeps." "A kitten naps." "Rates went up." --model ollama:embeddinggemma-2:740m-q8_0
octoductai embedding - --model ollama:embeddinggemma-2:740m-q8_0 --json < note.txt
```

The model turns each text into a list of numbers, always of the same length. The nearer two lists are, the closer the meanings: that is how a program finds notes by what they say. Compare only embeddings of the same model.

The command prints a line for each text, in the order you gave them, with its numbers between spaces. With `--json` they are in `embeddings`, a list for each text. It takes `--max-cost`, as `text` does.

Ollama and llama.cpp refuse a text that is too long for the model. Unsloth Desktop, which has one model for this, leaves out the end of a long text and does not say so: of an English one what comes after about 450 words, and of a Polish one after about 150.

### Ranking

```text
octoductai ranking "How do I descale a kettle?" "Kettles come in red." "Boil it with vinegar." --model llamacpp:Qwen3-Reranker-4B.Q8_0
```

The model reads the question with each text and gives the text a score. Unlike an embedding it weighs the two together, so it tells a text that answers the question from one that only has the same words.

The command prints a line for each text, the best first: its score, its place in what you gave, and how it begins. With `--json` the whole texts are there too, in `ranking`, and the scores are not rounded. What a score means depends on the model: with Qwen3-Reranker it goes from 0 to 1. Compare only scores of the same model and the same question. `-` in place of the question or of a text reads it from standard input.

At OpenRouter too there are models for this: see [Models at OpenRouter](#models-at-openrouter). In llama.cpp the model is a GGUF file for ranking, such as [Qwen3-Reranker 4B](https://huggingface.co/Voodisss/Qwen3-Reranker-4B-GGUF-llama_cpp): see [Models in llama.cpp](#models-in-llamacpp). Some conversions lack the part that gives the score, and those are not listed.

There the question and one text can have about 8,000 tokens together, which is some 5,000 English words or 2,500 Polish ones, or fewer with a model that reads less. A longer text is refused, never cut.

### Models in llama.cpp

llama.cpp runs models from GGUF files on your disk, without an app that has to be open. To set it up:

1. Install [llama.cpp](https://github.com/ggml-org/llama.cpp), then open a new terminal:
   - Windows: `winget install ggml.llamacpp`
   - Linux: `pixi global install llama.cpp`, with [pixi](https://pixi.sh). It comes from conda-forge, which builds it for graphics cards, with CUDA and with Vulkan. The docs of llama.cpp list [other ways](https://github.com/ggml-org/llama.cpp/blob/master/docs/install.md).
2. Get a model as a GGUF file. It is found in the usual folder of Hugging Face, or in the one that you name in `LLAMACPP_MODELS`. Its name here is that of its file.

`models` lists each with what it does, which its file says. Two things keep a model, or a part of what it does, out of the list:

- **Its second file is missing.** A model that reads pictures or sounds, or that reads aloud, has a file for that beside it, most often with `mmproj` in its name. Keep both in one folder, and no other model there: then it is clear whose file it is.
- **The file does not say what the model is for.** OctoductAI does not guess.

OctoductAI finds `llama-server`, the program of llama.cpp, by its name. It starts it for the job, for this computer alone, and ends it afterwards, so nothing stays in memory and each job loads the model anew: a large one takes a minute. The very first job takes some 15 seconds longer, while the driver of the graphics cards prepares itself. A text model that is too large for the cards runs in part on the processor, and then slowly.

If OctoductAI says that `llama-server` finds no graphics card, your llama.cpp is built for the processor alone: install one that is built for the cards. If it says that `llama-server` is too old, update it: a decision needs build b11253 or later, speech b12238, and a transcript b8784.

### Models at OpenRouter

OpenRouter has models of many companies, for every command here, in the cloud. You need an account and a key, and most models cost money. See what there is, and then try one:

```text
octoductai models --provider openrouter
octoductai image "make the kettle blue" --input kettle.png --model openrouter:black-forest-labs/flux-3-image-klein --set resolution=768
octoductai speech "The boat sails home." --model openrouter:heygen/heygen-voice-1-turbo:free
octoductai video "steam rises from the kettle" --input kettle.png --model openrouter:tbc/mischief-1
```

A name that ends in `:free` costs nothing. Before any other job OctoductAI says what it can cost at most. Over $0.10 it needs a higher `--max-cost`, and where the most cannot be known, `--no-cap`. It is counted rather too high than too low:

| Command | How the cost is counted | When only `--no-cap` runs it |
|---|---|---|
| `decision` | By the length of the text and the questions. | |
| `ranking` | By the length of the texts, each with the question. | When the model is paid by the search, such as those of Amazon and some of Cohere. |
| `speech` | By the length of the text. Models of Google are also paid by the length of the speech, so the longest one counts, up to some $0.33. | When nobody tells how long the speech may get. |
| `audio` | A song has one price. A sound is paid by the second, and the longest one counts: $0.30 or $0.90. | |
| `image` | By the image, often by its size and quality too: a smaller `resolution` makes it cheaper, and without one the dearest counts. | When what the model writes or the number of pixels is paid, as at Google, OpenAI and Microsoft. |
| `video` | By the second, and a shorter one as 5 seconds, since some companies take at least that. | When it works from a video, and for the models of Seedance. |
| `3d` | One price: $1.40 from words, $1.30 from a picture. | With `face_count` or `enable_pbr`, which cost more. |
| `transcript` | By the minute, also one that has only begun. | When the recording is no WAV or FLAC, or the model is paid by what it writes. |

- **A video and a 3D object cannot be stopped.** OpenRouter goes on with one that it has begun, and it costs the same when nobody waits for it. Ctrl+C ends only the waiting. OctoductAI then tells you the address at which the result will be, which your key opens.
- **After the job** OctoductAI says what it did cost. OpenRouter does not tell that of a speech in time; [your account](https://openrouter.ai/activity) shows it.
- **Not listed** are models that take a video or a sound only by a public address, and those that draw only in lines, as SVG.

### Settings of a model

A model has more that can be set for a job, such as how many steps an image takes. `models` with the name of a model lists it, with what each takes and what it is now:

```text
octoductai models comfyui:image_z_image_turbo
octoductai image "a paper boat" --model comfyui:image_z_image_turbo --set steps=12
```

Repeat `--set` for more than one. `NAME=-` reads the value from standard input, for a long text. A name or a value that the model does not take is refused, and nothing runs. In ComfyUI these are the settings that the page of the template shows, by their names there; the files a model is made of are not among them. `text` takes `--set` too, such as `temperature=0.2`.

`--env FILE`, before the command, uses another settings file. `octoductai --help` lists the commands, `octoductai text --help` the options of one, and `octoductai --version` tells which version you have.

Results go to standard output and messages to standard error. The exit code is 0 when the command did its work, 1 when a job was not done, its answer was cut off, the result could not be written out, or `models` got an answer from no engine, 2 when the command or a setting is wrong, and 130 after Ctrl+C. When the program that reads the answer of `text` closes it early, as `head` does, the job ends there, with 0. On Linux, a command that a signal ends, as when its terminal closes, stops its job first and ends with 128 and the number of the signal.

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
Leave the addresses of a service empty if you do not use it, and for llama.cpp `LLAMACPP_PROGRAM`.

**How do I use the models of Ollama’s cloud?**
There are two ways, and both need an account at ollama.com:
- Through the Ollama app on your computer, without a key. Sign in in the app or with `ollama signin`, then get the model with `ollama pull` and its name there. Only its description is fetched. `models` then lists it as “in the cloud, at ollama.com”.
- Without the app, with a key: the address `https://ollama.com` in the settings, as shown above.

Either way the work leaves your computer, and OctoductAI says so. It runs only when you name the model in the command, and only with `--no-cap`, since Ollama tells no price beforehand:

```text
octoductai text "Describe a harbor at dawn." --model ollama:gpt-oss:120b-cloud --no-cap
```

**An engine “does not answer”.**
It is not running, or its address in the settings is not the right one. llama.cpp is “not found” instead while there is no `llama-server`. That is not an error: the other engines are shown all the same.

**A model I have is not on the list.**
The list has only models for which there is a command here, so none that only takes a sound apart, for example. It leaves out models that are on the disk only in part. In Unsloth Desktop a decision model is listed only while it is loaded, since the app does not say which of the others are on the disk. `decision` runs one that is whole on the disk all the same, if you name it.

**A model on the list does not load.**
The list goes by what the engine says it has. Whether the engine knows how to run it shows only when it loads.

**A job says that an engine “is at work on something else”.**
Another program is using that engine, such as a picture in ComfyUI or a chat in Unsloth Desktop. OctoductAI never stops it: try again when it is done.

**A job unloaded a model I was using.**
The graphics cards have room for one heavy job, so a model that waits idle in another engine makes way for it. The next request to that engine loads it again.

**The first answer takes minutes.**
The model is loading. It stays loaded after the job, so the next one starts sooner; Ollama frees it after 5 minutes unless you set it otherwise there.

**ComfyUI “needs comfy-cli”.**
Run `octoductai setup` and answer yes. The same helps after an update of OctoductAI that brings a newer comfy-cli, and when comfy-cli no longer starts.

**A model I have in ComfyUI is not on the list.**
The list holds the templates of ComfyUI’s gallery and your own workflows that make an image, a sound, a video or a 3D object. One is left out when it lacks a file, needs a node you do not have, or has a paid node anywhere in it. A workflow is listed once you save it in ComfyUI. If no video or 3D object is on the list, update ComfyUI: an old one lacks the nodes that show them.

**What stays in ComfyUI after a job?**
Nothing in its input and output folders. The files you gave with `--input` and the finished one stay in ComfyUI’s temporary folder until ComfyUI ends or starts again. The prompt is taken out of ComfyUI’s list of past jobs and out of both copies of the file, where ComfyUI writes it. If you stop a job while ComfyUI loads a large model, or press Ctrl+C twice, the job may end too late for that, and its prompt then stays in the list until ComfyUI ends.

**What does a paid job cost?**
The app shows the highest cost before the job and the real one after it: how it is counted at OpenRouter is in [Models at OpenRouter](#models-at-openrouter). What ComfyUI makes costs nothing: it is made on your computer, and ComfyUI’s paid nodes are never run. The limit does not count web searches that a model does by itself: such a model takes a price for each.

**The first `models` takes long.**
Unsloth Desktop looks through the disk for its first list, which can take 10 seconds or more. After 30 seconds `models` shows what it has from the others; try again a little later.

**Does `status` check my key?**
For Unsloth Desktop and OpenRouter, yes. The cloud of Ollama answers `status` and `models` without a key, so a wrong one does not show there.

**Is anything sent about me?**
No. OctoductAI talks only to the addresses in your settings, to pypi.org when you let `setup` install comfy-cli, whose own reports on its use are off, and, for a 3D object of OpenRouter, to the storage at Google that OpenRouter names, which does not get your key. A provider elsewhere gets nothing until you name it with `--provider` or `--model`, and the cloud of Ollama nothing until you name one of its models. Then it gets the question or the job, with your prompt and files, and the key you have for that address.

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

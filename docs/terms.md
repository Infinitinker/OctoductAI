<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->

# Terms

Each concept has one name, used in the interface, the code, file names, storage keys, the docs and commit messages, and never the words in its `Not` column, though one of them may still be the name of another concept.

## Shared terms

| Term | Meaning | Not |
|---|---|---|
| user | The human who uses the app. The interface may address the user as “you”. | person, customer |
| app | The program itself. “Apps” still means programs in general where the system’s own words say so, as in Smart App Control. A project’s own table may give the word a meaning of its own. | |
| instance | One of the app’s three forms, each with its own name and folders: the installed app; OctoductAI Dev, run from source; and OctoductAI E2E, which the end-to-end tests run. | copy, mode, variant |
| the system | What the app runs on: Windows, macOS or Linux. “Platform” is only for the target of a release and for the code that differs by system: the platform module and the README’s platform badge. | OS, operating system |
| quit | Ending the app: **Quit** in the interface. “Close” is for a window. | exit |
| interface | The visible part of the app. In the code, `ui` may still name it. | UI, GUI |
| folder | A folder on the disk. “Directory” only where an API or a tool names it so. | directory |
| data folder | The folder where the app keeps the user’s settings and data, one name even where the system splits it into several folders. | app data, profile folder, config folder, per-user folders |
| settings | What the user chooses, and the Settings window or tab where they choose it. `config` may name a tool’s files, and `options` the command line’s. | preferences, options, configuration |
| cache | Files the app can fetch or make again: clearing it loses nothing. | |
| log, logs folder | The log is what the app writes down as it runs, for the user to read; the logs folder holds its files. | |
| enable, disable | Making a feature, a plugin or a part of the app work, or stopping it: **Enable** and **Disable** in the interface, “enabled” and “disabled” in the docs and the code. | turn on, turn off, activate, switch on |
| command | Something the user or an agent runs, the same way from a menu, a shortcut or the local API. | action, operation |
| shortcut | The keys that run a command. | hotkey, accelerator |
| render | Working out the result’s pixels or sound from the project: on screen while the user works, or into a media file, such as a video, an image or a sound, that the user keeps. | export (for a media file) |
| export, save, import | Export writes the project’s own data in another program’s format, such as OpenTimelineIO or OBJ; save keeps the user’s work in the app’s own file; import brings a file in. | render (for another program’s format) |
| plugin | A part found through a manifest or an entry point, so adding one changes neither the core nor the interface. | extension, add-on |
| built-in plugin | A plugin that ships with the app. | bundled plugin, core plugin |
| third-party plugin | A plugin that does not ship with the app, such as one the user writes or adds. | own plugin, user plugin, external plugin |
| module | A part of the code: a package, or a folder with its build target. Never a plugin. | |
| source, stage, sink | The nodes of a pipeline: a source makes data, a stage changes it on the way, a sink takes the result. | producer, filter, output |
| local API | The app’s versioned HTTP API on 127.0.0.1, with its stream of events. “API server” is only the part that serves it. | server, remote control |
| agent | An AI program that drives the app through its local API. | bot, assistant |
| end-to-end tests | Tests that drive the built app as the user does: `e2e` in identifiers, `E2E` in names. | |
| release, release file, Windows zip | The published version, each file of it, and the zip of the Windows release. | portable |
| checksum | The SHA-256 the user checks a downloaded release file with. | hash |

## This project’s terms

The concepts of this project alone. A shared term means something else here only where this table says so.

<!-- shared-end -->

| Term | Meaning | Not |
|---|---|---|
| provider | A service that OctoductAI can ask, by the name the commands take: `ollama`, `unsloth`, `llamacpp`, `comfyui`, `openrouter`. | backend, vendor |
| endpoint | One address of a provider, with its key, or the program of an engine that the app starts itself. Its number is its place in the settings, from 1. | server, host, instance |
| host | At OpenRouter, one of the companies that run the same model, each at a price of its own. | provider (as OpenRouter calls it) |
| engine | The program that answers at an endpoint and runs the models, such as Ollama or ComfyUI. | backend, server |
| kind | What a job gives: a text, a decision, an image, audio, speech, a video, a 3D object, a transcript, an embedding or a ranking. Each has a command of its name: `text`, `decision`, `image`, `audio`, `speech`, `video`, `3d`, `transcript`, `embedding`, `ranking`. | service, task, capability |
| service | What a company or an app offers as a whole, as in “AI service”. Only in the texts for users; otherwise it is a provider. | |
| job | One piece of work that a model does, which gives a result of one kind. | task, request, run |
| caller | Who has a job done: a person at the command line or a program. In the code, `Caller` holds where its notices go and its sign to stop. | client, user (for a program) |
| notice | A line that a job tells while it runs and that is not its result, such as what it waits for. | event, message, log line |
| model | What an engine runs, written `<provider>:<model>`, such as `ollama:gemma4:e4b`. In ComfyUI, a template or a workflow. | checkpoint, network |
| projector | In llama.cpp, a file beside a model, with which it reads pictures and sounds or makes speech. In the texts for users, its second file. | adapter, encoder |
| template | A ready workflow of ComfyUI’s gallery, which names its model files. Where the code says “template”, a workflow is meant too. | preset |
| workflow | A template that the user saved in ComfyUI. | schema, project |
| graph | A template in the form that ComfyUI runs: its nodes, each with its inputs. | API format, prompt (as ComfyUI calls it) |
| node | One step of a graph. | |
| helper | A separate program that a provider needs and `setup` installs, such as comfy-cli. | plugin, dependency, tool |
| prompt | What the user asks a model for, in words. In a ranking it is the question. In Polish “prompt” too, since “polecenie” is a command. | query, instruction |
| picture, image | An image is what a model makes; a picture is what it is given. In running text, “picture” may stand for either. | photo, graphic |
| audio, sound | Audio is the kind: music, a song or any other sound, in one file. In running text it is “a sound”. | track, clip |
| recording | A sound in which someone speaks: what a transcript is made from. | |
| speech | A text read aloud, in one file. | voice, narration, TTS |
| voice | How a model for speech sounds, one of those that it has of its own or one by a description. Never one copied from a recording. | speaker |
| video | Moving pictures, with or without sound, in one file: what a model makes, and what one may be given. | film, clip, movie |
| 3D object | A shape with its textures, in one file, a GLB. In the code `SHAPE`, since no name there begins with a number. | 3D model (a model is what makes it), mesh, asset |
| transcript | What is said in a recording, as text. | transcription, subtitles, captions |
| embedding | The numbers that stand for the meaning of a text. | vector, representation |
| ranking | Texts in the order of how well they fit a question, each with its score. | reranking, search, sorting |
| score | In a ranking, the number that says how well a text fits the question; what it means depends on the model. In a decision, one of the kinds of question. | relevance, similarity |
| file to work from | A picture, a video or a sound that a model is given beside the prompt or in its place. | input, source, reference |
| file to read | A picture, a sound, a video or a PDF that a text model is given beside the prompt. | attachment, upload |
| form | How a file is written, such as PNG or WAV, known by how it begins and never by its name. | format, type, extension |
| lyrics | The words of a song: a setting of its model, apart from the prompt, which is the style. | text |
| setting of a model | What a model lets the user set for one job, such as `size` or `seed`, listed by its provider. “Settings” alone are the app’s own, in `.env`. | parameter, option (which is the command line’s) |
| seed | The number that the chance in a job begins from: the same one gives the same result. | noise |
| decision | What a decision model gives for one question: a choice, a yes or no, or a score, each with probabilities. | classification, verdict (except in the code, for one answer) |
| lock | What keeps heavy jobs on this computer apart: the file that one job at a time holds. | mutex, semaphore |
| load, unload | Bringing a model into the memory of an engine, and freeing that memory. | start, stop, eject |
| cost, price | A price is what a provider takes for a token or a request; a cost is what one job comes to. | fee |
| elsewhere | Not on this computer: any address but the loopback’s, even one in the same room, and a model whose work its engine passes on to such a one. | remote, external, cloud (which is only for services on the internet) |

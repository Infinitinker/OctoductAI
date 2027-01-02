# OctoductAI

A Python command-line tool that runs a job on any AI service the user has. A command names what the user gets: `text`, `decision`, `image`, `audio`, `speech`, `video`, `3d`, `transcript`, `embedding`, `ranking`. AI agents reach the same jobs through `mcp`, and other programs through the local API of `api`.

The developer docs are `docs/architecture.md` (modules, folders, providers), `docs/development.md` (setup, checks, pins), `docs/terms.md` and `docs/interface-texts.md`. Keep them current when the code changes.

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- This file changes only with the owner’s approval. The owner gives it in this session, or in the session that coordinates the projects, which agrees each change with the owner: a brief from that session that quotes the owner’s words approving a change to this file is the owner’s approval. Apply such a change at once, even while the owner is away, and commit it with the brief’s other changes.
<!-- shared-end -->

## Language and naming

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- Code, comments, developer docs, commit messages and CI are in English. Other languages appear only as data the product handles, in the README’s other languages, and in interface texts, kept apart from the code in one catalog per language.
- `README.md` is in English and `README.pl.md` in Polish, with the same sections, each linking to the other. A change to one changes the other in the same commit.
- American spelling: color, center, gray, canceled, behavior, initialize, license (the noun too), millimeter. “Dialogue” stays for spoken lines; “dialog” is a window.
- The interface’s texts follow the rules in `docs/interface-texts.md`.
- Each concept has one name, used in the interface, the code, file names, storage keys, the docs and commit messages: the terms in `docs/terms.md`.
<!-- shared-end -->

- In prose and the interface: OctoductAI. Command, package and import package: `octoductai`.
- Instances and their folders: OctoductAI (installed), OctoductAI Dev (from source), OctoductAI E2E (end-to-end tests). Python files and modules are in snake_case.

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- Files and folders are named in words joined by hyphens, never underscores: lowercase (`interface-texts.md`), and uppercase for the documents at the root (`THIRD-PARTY-NOTICES.md`). Names that a language, a tool or the forge fixes keep their form, such as GitHub’s `.github/ISSUE_TEMPLATE` and its forms.
<!-- shared-end -->

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- Commits follow Conventional Commits 1.0.0, with a subject of at most 72 characters. `feat`, `fix`, `perf` and `refactor` name the part they change, from the list below, and the other types may. A change that spans several parts names the main one.
- Every commit has a body. It opens with a sentence on what changed and why; when the change has several parts, they follow as bullets. Unrelated changes are separate commits. A breaking change has `!` in its subject and a `BREAKING-CHANGE: <what users must do>` footer.
- Before a commit, read `git status --short` in full and add only the files you changed, by name. Leave a change someone else made alone, and tell them.
- Any branch beside `main` and `dev` is a short-lived `<scope>-<topic>`, deleted once merged.
<!-- shared-end -->

Commit scopes: `cli`, `mcp`, `api`, `jobs`, `gpu`, `costs`, `providers`, `settings`

## Rules of a job

- A command names the kind of result, as a noun, and never a provider or what only one provider has. A new provider of a known kind changes no command.
- A job runs on this computer unless the command names a provider, an endpoint or a model elsewhere; the tool then says that the work leaves the computer.
- The tool never downloads a model, and never starts a load that would.
- One heavy job at a time on this computer: only `gpu` takes the lock and unloads models. An engine that runs someone else's work is left alone.
- It stops only its own job. ComfyUI's `/interrupt` always carries the `prompt_id`, and `/free` is sent only under the lock, with ComfyUI's queue empty.
- ComfyUI's paid nodes are always refused. comfy-cli is a separate program, never imported: every call has tracking off and names `--where local`, but for the `--version` that checks whether it starts, and `comfy generate` is never used. It only converts a template or a workflow and looks for paid nodes, and never gets a prompt.
- A paid job shows its price first. One whose price can't be read runs only with `--no-cap`.
- Never print, log or commit a key, a prompt or an answer, except the answer the command gives. Never open a real `.env`.
- Tests use stand-in servers. A live job, a paid job and a download each need the owner's word, given in the session or quoted in a brief.
- What users have keeps working: the commands and options, the keys in `.env`, the folders, the MCP tools and the local API's routes.

## Open source

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- Write code, docs and commit history as if strangers will read them: no real names, personal paths, secrets or machine-specific settings anywhere in the repository or its history.
- A secret that reaches a commit, even one not pushed, is replaced at once: cleaning the history alone is never enough.
<!-- shared-end -->

- The license is GPL-3.0-or-later. A dependency needs a license on the allow list in `tools/licenses.py`, which the `Licenses` check reads.

## Principles

### Clean code

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- Small modules with one job each. Every module opens with a doc comment saying what that job is. If a file needs a section comment to separate unrelated parts, split it.
- No dead code, commented-out code or speculative abstractions. Shared code is built from the cases that exist, never for imagined ones.
- A package replaces hand-written code it already does well, and nothing is added for what the language, the framework or a present dependency gives. A package is used as its documentation shows. The owner approves each new dependency, proposed with what it saves.
<!-- shared-end -->

### Modularity

- Imports run only down the layers in `pyproject.toml`. Every way in, `cli`, `mcp` and `api`, runs its jobs through `jobs` and asks about engines and models through `engines`, and a provider never imports another. The core asks a provider through `contract/provider.py` and never compares its name; only the list in `providers` imports one.
- What a new model needs is data, never code: the engines are asked for their models, and a ComfyUI template that needs help gets a line in `providers/comfyui/prompts.json`.

### Portability

- Windows x64 and Linux x86_64; macOS is not a target. What differs by system stays in `folders`, `programs`, `cli/signals` and `cli/printing`.

## Tooling

- Python 3.13 in a plain `.venv` with pip; `tools/constraints.txt` pins every package. It reaches users as a Python package, with no installer.
- Ruff with every rule and mypy strict. A rule that is off has its reason beside it.

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- OctoductAI’s own code builds with free compilers and tools, never MSVC or Visual Studio: build files, CI and docs offer no MSVC route, not even as an alternative. Prebuilt dependencies and tools, such as Inno Setup, may be built with any compiler, with the runtime they need. Where a free tool does the job, the docs suggest it rather than a proprietary one.
<!-- shared-end -->

- Before committing: `ruff check`, `ruff format --check`, `mypy`, `lint-imports` and `pytest`. Of the tests, run only those of what the change touches: CI runs the full set for every push. When some fail, fix them all first, then repeat only those.

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- Branches: `main` is stable, work happens on `dev`, changes reach `main` through pull requests.
<!-- shared-end -->

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->

# Development

How to set up OctoductAI from source, run it, and run the checks and tests that every pull request must pass. [architecture.md](architecture.md) explains how the code is organized.

<!-- shared-end -->

## Setup

You need Python 3.13 and git. Work starts from the branch `dev`:

```text
git clone --branch dev https://github.com/Infinitinker/OctoductAI
cd OctoductAI
```

Windows:

```text
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install pip==26.3.1
.venv\Scripts\python -m pip install -e .[dev] -c tools/constraints.txt --build-constraint tools/constraints.txt
```

Linux:

```text
python3.13 -m venv .venv
.venv/bin/python -m pip install pip==26.3.1
.venv/bin/python -m pip install -e .[dev] -c tools/constraints.txt --build-constraint tools/constraints.txt
```

To check a computer against the pins, run the last command again with `--dry-run`: what it would install, apart from OctoductAI itself, differs from the pins or is missing.

The commands below need the environment: activate it with `.venv\Scripts\activate`, or `. .venv/bin/activate` on Linux.

## Running from source

`start.bat`, or `./start.sh` on Linux, runs the app from the checkout with the arguments you give it. It is then OctoductAI Dev, with folders of its own ([architecture.md](architecture.md#folders)), so it never touches the settings of the installed app. `start.bat setup` makes its settings file and offers to install comfy-cli for it.

## Checks

| Command | What it checks |
|---|---|
| `ruff check` | Every rule of Ruff; `pyproject.toml` gives the reason for each one it leaves out. |
| `ruff format --check` | The formatting. |
| `mypy` | The types in `src`, `tests` and `tools`, strictly. `mypy --platform linux` reads the code for Linux on Windows, and the other way round. |
| `lint-imports` | The directions of the imports ([architecture.md](architecture.md#import-directions)). |
| `pytest` | The unit tests: no real engine, no key and no network beyond this computer. |
| `pytest -m e2e` | The end-to-end tests, below. |
| `python tools/licenses.py` | That every package of the environment has a license on the list in that file. |

The jobs of `Checks` run them all but the end-to-end tests, which have a workflow of their own.

Of the tests, run only those of what your change touches, since CI runs the full set, on Windows and Linux, for every push; when some fail, fix them all first, then repeat only those. For one file of unit tests and one of end-to-end tests, which need `-m e2e`:

```text
pytest tests/test_settings.py
pytest -m e2e tests/e2e/test_package.py
```

After a change to the icon’s drawing in `tools/draw_icon.py`, run `python tools/draw_icon.py`, which writes `docs/images/icon.png`, and look at the picture 128 pixels wide, as the READMEs show it, on a light and on a dark background.

## Texts

The texts of the interface are in `src/octoductai/texts/en.json`, in one group for each command or module, and follow [interface-texts.md](interface-texts.md). To change one, edit it there. To add one, write it into its group and ask for it in the code by its key, with a value for each placeholder:

```text
"timed_out": "did not answer within {seconds} s"        in the group "engine"
text("engine.timed_out", seconds=seconds)
```

A placeholder is a name, never a position, since another language may need another order. Write the key out in the code, never put together from parts: `pytest tests/test_texts.py` then finds a text that is missing, one that nothing uses, a placeholder without a value, and a text of two or more words left in the code.

## Tests

No test asks a real engine or starts one. `tests/stand_in_engine.py` is a small HTTP server on this computer that answers as each engine does, says what it was asked and sent, streams a text, loads and unloads, and can also break in the ways an engine can. For an address elsewhere it plays the system’s proxy, so the request for `cloud.example` comes to it too. `tests/stand_in_comfyui.py` adds the gallery and the queue of ComfyUI, and a stand-in for comfy-cli, which is never downloaded for a test.

`tests/stand_in_llama.py` is a program in place of `llama-server`, and writes the file of a model for it.

`tests/conftest.py` gives each test a settings file of its own, which names no address until the test sets one. The app is then OctoductAI E2E, whose folder is a temporary one, with a lock of its own, so tests can run at the same time and never wait for a real job. `tests/guard/` lets a test, and the programs that it starts, ask only the ports of its stand-ins: any other address fails the test. It also gives them a memory with room for every job, so a large model that runs beside them changes nothing.

The end-to-end tests, in `tests/e2e/`, run the whole command in a process of its own. `test_package.py` builds the wheel and installs it as a user gets it, with its dependencies into a new environment, then runs its command there. It is the only test that uses the network, to fetch those packages from pypi.org.

What only a real engine can show is not tested: whether its answers still have the form that the stand-in gives them. After an engine’s update, look at `status` and `models` once with the engine running, which only read, then try one short job of each kind on a model that is there.

## Pinned versions

- **Python packages:** `pyproject.toml` names what the project needs, `tools/constraints.txt` pins every package with everything it depends on, for both systems, and pip-audit too. To refresh them: install into a new environment without `-c`, on Windows and on Linux, write the versions down, install again with the file, then run the checks, and commit it all as one `build:` commit. They have no schedule: refresh them when `Advisories` asks for it, as below. The versions of `hatchling` and `editables` in `pyproject.toml` move with the file.
- **comfy-cli:** `src/octoductai/providers/comfyui/comfy-cli.txt` pins it with everything it brings, for both systems, with checksums. To take another version, have uv write the list anew, keep the comment at its top, and try `setup` and an `image`:
  ```text
  echo comfy-cli==1.33.0 > comfy-cli.in
  uv pip compile comfy-cli.in --universal --python-version 3.13 --generate-hashes --only-binary :all: --no-annotate --no-header -o comfy-cli.txt
  ```
- **Python itself:** 3.13.16, set in `.github/actions/python/action.yml`.
- **Actions:** Dependabot raises them once a month in a pull request to `dev`.

The pins hold for development and CI. `uv tool install` takes the newest versions that `pyproject.toml` allows.

A new package needs a license that `tools/licenses.py` allows, and a reason that the standard library does not cover. The ones that are there:

- `openai` carries the jobs for all services but ComfyUI, and reads a text as it arrives.
- `httpx2` writes the form that gives ComfyUI a file, and its errors tell why `openai` got no connection. `openai` brings it anyway.
- `filelock` holds the lock of the graphics cards and those of the helpers, on both systems.
- `psutil` tells how much memory is free, and ends the programs that a helper started.
- `platformdirs` names the app’s folders, and `python-dotenv` reads the settings file.
- `mcp` is for the MCP server that the app will have. Nothing imports it yet. On Windows it brings `pywin32`.
- `pillow` draws the icon. It is only in the `dev` extra, and nothing in `src` imports it.

The license check reads only what a package says of itself. `pywin32` names the license of Python, but holds parts under others: `adodbapi` under the LGPL, version 2.1 or later, and the rest under the license of Python or permissive ones, such as BSD and MIT. All of them fit the GPL.

`Advisories` looks for published security advisories every Monday, and when the pins or `pyproject.toml` change:

- **What ships**, the dependencies of the package with their own, without the `dev` extra: any advisory fails the run. It runs on Windows and on Linux, since some packages are asked for on one of them only, such as `pywin32`. The other checks read lists that name the packages of both systems, so they run on Linux alone.
- **What builds the package**, `hatchling` and `editables` in `[build-system]` of `pyproject.toml`: any advisory fails the run. `uv tool install` builds the package on the user’s computer with just these versions, so a flaw in one stays with every install until its pin moves.
- **The pins of comfy-cli**, which `setup` installs on the users’ computers: any advisory fails the run.
- **Every pin in `tools/constraints.txt`:** the advisories are only listed, in the last step. The packages that the checks above leave out serve the work on the code, or are needed by `hatchling` itself, and of those uv takes the newest version for a user.

What to do about an advisory:

- **Of a package that ships, builds the package or belongs to comfy-cli:** take a version with the fix. While there is none, an advisory that does no harm here is let through in `advisories.yml` with `--ignore-vuln <ID>`, under a comment that says why and when to look again.
- **Of any other package:** it fails nothing. Update the package once a version with the fix works here.
- **Of a package that turns out to be malicious:** remove it at once, whatever it is for.

## Linux checks on Windows (WSL)

For a change that touches Linux: the folders, the settings file’s rights, the lock, the package. In a clone inside WSL, never on `/mnt`, which is slow, on the Ubuntu release the workflows use. Python 3.13 comes from the deadsnakes PPA:

```text
sudo add-apt-repository ppa:deadsnakes/ppa
sudo apt-get install python3.13-venv
git clone --branch dev <the checkout on Windows, below /mnt> ~/OctoductAI
```

Nothing is committed in the clone: make changes in the checkout on Windows, commit them there, and bring them over with `git pull --ff-only`, which needs no push. Set it up as above, then run what the jobs run:

- **Lint:** `ruff check`, `ruff format --check` and `lint-imports`
- **Linux Python checks:** `mypy` and `pytest`
- **Linux E2E tests:** `pytest -m e2e`

## Publishing a version

There are no release files: `uv tool install` and `uv tool upgrade` build the package from the newest commit of `main`, so what is merged there is published. To publish:

1. Raise `version` in `pyproject.toml` on `dev`, in the last commit before the pull request. A breaking change raises the first number, or the second one while the first is 0; a new feature raises the second, and anything else the third.
2. Open the pull request from `dev` to `main`. Merge it when the Checks and the E2E tests have passed: among them is the test that installs the package with its dependencies, as a user does.
3. Run `uv tool upgrade octoductai`, then `octoductai --version`, which tells the new number.

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->

## Branches

`main` is the stable version and the default branch; day-to-day work happens on `dev`. Work on a branch from `dev` and open the pull request to `dev`; changes reach `main` only through a pull request from `dev`, merged with a merge commit, so `main` keeps the history of `dev`.

The Checks and the E2E tests run for every push to `main` and `dev`, merging a pull request too, and for every pull request; the release builds run for every pull request, for each release and on request.

<!-- shared-end -->

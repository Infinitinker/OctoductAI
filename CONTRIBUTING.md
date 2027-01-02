# Contributing to OctoductAI

Thank you for helping! Support for more AI services is the most welcome contribution. Fixes, ideas and bug reports are welcome too.

- **Found a bug?** Open an issue with the bug report form, with the command and what it printed. Take out your keys and prompts first.
- **Want another service supported?** Open an issue with the provider request form, or add it yourself (below).
  <!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->
- **Found a security problem?** Report it privately, as [SECURITY.md](SECURITY.md) describes, not in an issue.
  <!-- shared-end -->

Everything in the project but `README.pl.md` is written in English, with American spelling (color, canceled, license). Contributions are accepted under the project’s license, GPL-3.0-or-later.

## Contributing a provider

A provider is a service that OctoductAI can ask, such as Ollama or OpenRouter. Each is one module or one folder in `src/octoductai/providers/`, the only place that knows the service’s routes and the form of its answers.

1. Write it and add what goes with it, as [A new provider](docs/architecture.md#a-new-provider) says. The rest of the app needs no change.
2. Give the tests a stand-in of the service in `tests/stand_in_engine.py`, with answers taken from its documentation or from a real run, and test the module against it.
3. Say in the pull request which version of the service you tried it with, and what you ran.

A provider never downloads a model, and never stops work that OctoductAI did not start.

## Code

[docs/development.md](docs/development.md) has the setup, how to run OctoductAI from source and every check with its command; [docs/architecture.md](docs/architecture.md) explains how the code is organized.

<!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->
1. Work on a branch from `dev`, and open the pull request to `dev`. `main` gets the changes from `dev` through a pull request.
   <!-- shared-end -->
2. Run the checks before you push: `ruff check`, `ruff format --check`, `mypy`, `lint-imports` and the tests of what you changed. The `Checks` and `E2E tests` workflows run everything for every pull request, with all tests on Windows and Linux.
3. Propose a new dependency before you add it, with what it saves. Its license must be on the list in `tools/licenses.py`, and `tools/constraints.txt` pins it with everything it needs.
4. Tests live in `tests/`, laid out like `src/octoductai/`, with the end-to-end tests in `tests/e2e/`. They need no engine and no key: small servers on your computer stand in for the services, and a test that asks any other address fails. Only the test of the installed package uses the network, to fetch packages from pypi.org.

<!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->

Update the docs in the same pull request as the code they describe. Commits follow [Conventional Commits](https://www.conventionalcommits.org/), with a scope from CLAUDE.md.

<!-- shared-end -->

For example: `fix(providers): accept a model’s name with its quantization`.

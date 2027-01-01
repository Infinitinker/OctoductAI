<!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->
# Security
<!-- shared-end -->

OctoductAI holds the keys of your AI services, sends your prompts and pictures to the services you name, installs a helper program if you agree, and can start jobs that cost money, so security problems in it matter. Thank you for reporting them. Never put a real key into a report.

<!-- shared-start [github, public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->
## Reporting a vulnerability

Please do not open a public issue. Report it privately through GitHub instead: open the repository’s **Security** tab and choose **Report a vulnerability**. Describe what is affected, how to reproduce it, and what an attacker could do with it.
<!-- shared-end -->

## What is in scope

- Keys: anything that prints one, writes it anywhere but the settings file, sends it to another address than its own, or lets other users of the computer read that file on Linux.
- Work that leaves the computer without the user naming a service elsewhere.
- The limit on costs: a paid job that runs over it without `--no-cap`, or without its price being told, and a paid node of ComfyUI that runs at all.
- What an engine or a model answers: anything it can make OctoductAI or the terminal do.
- Jobs of other programs: anything that makes OctoductAI stop work it did not start.
- Downloads: a model that a job makes an engine fetch, or a package that `setup` installs for comfy-cli and that is not on the list in `src/octoductai/providers/comfyui/comfy-cli.txt`, with its checksum.
- comfy-cli, the program that turns a template of ComfyUI into the form that ComfyUI runs: anything that gives it a key, a prompt, a picture or the user’s own files, or has it run a job.
- Pictures and prompts in ComfyUI: a picture that stays anywhere but in its temporary folder, and a prompt that stays in a picture or in the list of past jobs.

Problems in the engines, the services and comfy-cli themselves belong to their makers.

<!-- shared-start [public]: the text up to shared-end is the same in every project; change it only where all projects change together. -->
## Supported versions

Only the latest release is supported: fixes go into the `main` branch and the next release. Before the first release, fixes go into `main`.
<!-- shared-end -->

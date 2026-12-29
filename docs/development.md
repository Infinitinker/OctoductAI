<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->

# Development

How to set up SwitcherooAI from source, run it, and run the checks and tests that every pull request must pass. [architecture.md](architecture.md) explains how the code is organized.

<!-- shared-end -->

<!-- shared-start: the text up to shared-end is the same in every project; change it only where all projects change together. -->

## Branches

`main` is the stable version and the default branch; day-to-day work happens on `dev`. Work on a branch from `dev` and open the pull request to `dev`; changes reach `main` only through a pull request from `dev`, merged with a merge commit, so `main` keeps the history of `dev`.

The Checks and the E2E tests run for every push to `main` and `dev`, merging a pull request too, and for every pull request; the release builds run for every pull request, for each release and on request.

<!-- shared-end -->

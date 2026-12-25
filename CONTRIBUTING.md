# Contributing to OpenIP UART

Use one focused change per pull request. Identify the affected profiles, include a reproducing test and report the commands and tools you used. Use English Conventional Commits. Submit contributions under Apache-2.0 and identify any external material and its license. Keep technology bindings outside the portable RTL.

- Run `make engines`, `make check` and `make example` for the affected functionality. Use `make smoke` for the three representative profiles.
- Update the register schema, both language sources and driver tests when an interface changes. Run `make site` and inspect the generated PDF, Markdown and HTML. Only the catalog and reference manuals in `docs/` are served by Pages.
- Use `make verify` for a release. The behavioral hashes in [reference.json](verification/reference.json) freeze the expected observations. Investigate differences with the pin-level logs under `build/verification/`. Describe intentional behavior changes and independent evidence before revising expectations.
- Keep tool locations in environment variables and build outputs in ignored directories. Exclude private paths, implementation reports and technology files from patches.
- To preview the site, run `python3 -m http.server 8000 --bind 127.0.0.1 --directory docs`. The static publishing source is `main` and `/docs`. The workflow performs checks and saves candidate archives. It has read-only repository permissions.

Review [NOTICE](NOTICE) and [LICENSE](LICENSE) before submitting work.

# Changelog

## Unreleased

- Added one-command workspace setup and foreground startup with private Node / npm, locked Harness installation, automatic Web profile and plugin registration.
- Added read-only environment diagnostics, interpreter/model registration, configuration preservation and local backups; existing manual scripts remain available.
- Setup does not install the training stack, download models or start training.

## 0.9.0-rc.1 — 2026-12-14

First public release candidate of the existing AI4AI workspace.

- Conversational training tools, live workbench and per-session run history.
- SFT, single-device GRPO / OPD, linear / SLERP fusion and bounded weight edits.
- Bounded multi-round arithmetic improvement with development, guard and sealed-test gates.
- Paper-reading skill and read-range-verified literature decisions.
- Isolated flow experience: GSM8K scenario, one student through SFT → GRPO → OPD, editable prefilled command, default 2× playback and text-before-curve sequencing.
- Apache-2.0 project license, third-party notices, clean source packaging and SHA-256 manifest.
- Reproducible npm dependency graph, build instructions, contribution guide, security reporting and GitHub CI.
- Replaced the release's legacy adapted SFT shell body with an owned environment-to-CLI launcher; no new NPU training claim.
- Replaced an external product photograph with an original SVG server illustration.

This RC does not add production GSM8K import, unlimited RSI, universal model support,
or guaranteed capability improvement. Live deployment configuration, secrets,
historical sessions, logs and model weights are intentionally absent.

# Adobe CEP Turbo Bridge & Pre-Compute CLI (`adobe-cep-turbo`)

[![CI](https://github.com/tarikra1/adobe-cep-turbo/actions/workflows/ci.yml/badge.svg)](https://github.com/tarikra1/adobe-cep-turbo/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/tarikra1/adobe-cep-turbo?include_prereleases)](https://github.com/tarikra1/adobe-cep-turbo/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)

> Sub-200ms atomic CEP ExtendScript dispatcher, Dynamic-Link headless crash guard, non-blocking FFmpeg UI-event detector, and batch media pre-compute CLI for After Effects & Premiere Pro.

---

## Why `adobe-cep-turbo` Exists

Driving Adobe After Effects and Premiere Pro from automation agents is notoriously slow and fragile: spawning separate headless `AfterFX.exe` instances desynchronizes open projects, calling `comp.openInViewer()` when After Effects runs headless under Premiere Dynamic Link freezes the host process, and frame-by-frame Python OpenCV loops deadlock stdout pipes on long screen recordings. `adobe-cep-turbo` provides an atomic `<200ms` file-queue CEP dispatcher with heartbeat verification, Dynamic-Link viewer guards, batch `ffprobe`/silence pre-computation, and `<4s` non-blocking UI-event extraction.

---

## Architecture

```mermaid
flowchart TD
    A["CLI / AI Agent Request"] --> B{"Operation Type"}
    B -->|ExtendScript .jsx| C["Heartbeat & Headless Dynamic-Link Guard"]
    C --> D["Atomic Temp-Write -> os.replace IPC (<200ms)"]
    B -->|Media Batch| E["Parallel ffprobe / EBU R128 / Silence Grid"]
    B -->|Screen Recording| F["Non-Blocking FFmpeg Scene & UI-Event Scanner"]
    D --> G["Structured JSON Response"]
    E --> G
    F --> G
```

---

## Installation

```bash
# Core lightweight CLI & library
pip install git+https://github.com/tarikra1/adobe-cep-turbo.git

# Local editable development setup with test suite
git clone https://github.com/tarikra1/adobe-cep-turbo.git
cd adobe-cep-turbo
pip install -e ".[dev]"
```

Optional runtime extras (when applicable):

```bash
pip install "adobe-cep-turbo[gpu]"
```

---

## Quick Start

### Command-Line Interface (`adobe-turbo`)

```bash
# Inspect version and structured package diagnostics
adobe-turbo --version
adobe-turbo --info-json

# Dispatch an ExtendScript file live into an open After Effects session (<200ms)
adobe-turbo ae-jsx --file ./build_comp.jsx

# Batch-probe a media folder in parallel (codec, fps, resolution, audio streams)
adobe-turbo probe-batch ./footage --json

# Extract frame-accurate UI click/transition events + contact sheet from a screen recording
adobe-turbo ui-events ./app_capture.mp4 --contact-sheet ./qa_sheet.jpg
```

### Python API

```python
import adobe_cep_turbo

print(adobe_cep_turbo.__version__)
```

---

## Maintainer Workflow & OpenAI Codex Automation

This repository includes an explicit [`AGENTS.md`](AGENTS.md) operational contract designed for **OpenAI Codex** and automated maintainer workflows:

- **Automated Pull Request Verification:** Multi-version Python matrix (`3.10`, `3.11`, `3.12`) executes `pytest` on every push and pull request via [`.github/workflows/ci.yml`](.github/workflows/ci.yml).
- **Zero-Touch Tag & Release Publishing:** Merging a version bump into `main` triggers [`.github/workflows/release.yml`](.github/workflows/release.yml) to verify tests, create an annotated Git tag, and publish official GitHub Release notes.
- **Triage & Security Guardrails:** Contributors and Codex agents follow strict zero-PII, cross-platform path portability, and deterministic unit-test coverage rules documented in [`AGENTS.md`](AGENTS.md) and [`CONTRIBUTING.md`](CONTRIBUTING.md).

---

## Running Tests

```bash
pytest
```

## License

Released under the [MIT License](LICENSE). Maintained by [@tarikra1](https://github.com/tarikra1).

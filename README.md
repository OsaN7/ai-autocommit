# ai-autocommit

A Python tool that scans your local Git repositories, writes a
commit message for each changed file using Claude, commits each file
separately, and pushes to GitHub.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY="your-key"
```

## Usage

```bash
python autocommit.py --root ~/Projects --dry-run   # preview
python autocommit.py --root ~/Projects             # commit + push
python autocommit.py --root ~/Projects --no-push   # commit only
```

## Features

- One commit per changed file
- AI-written conventional commit messages
- Skips secrets and binary files (.env, .pem, images, etc.)
- Dry-run mode
- Works on macOS and Linux

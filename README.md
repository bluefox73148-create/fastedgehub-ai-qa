# FastEdgeHub AI QA

AI-assisted translation QA system for localization workflows.

## Features

- TSV file upload
- terminology validation
- required term checks
- variable consistency checks
- UI length detection
- MT trace detection
- configurable QA rules

## Tech Stack

- FastAPI
- React + Vite
- Python
- GitHub + Codex workflow

## Current QA Capabilities

### Terminology
- protected terms
- forbidden terms
- required target terms

### Variables
- placeholder consistency
- variable count mismatch

### UI Checks
- translation length ratio
- suspicious MT traces
- punctuation anomalies

## Local Development

### Backend

```bash
cd ~/Documents/fastedgehub-ai-qa
source backend/venv/bin/activate
python3 -m backend.app.main

# CMS Data Automation Pipeline

GitHub-ready repository for the CMS physician fee schedule automation project.

## Project Layout

The application source code lives in `pprrvu_automation/`.

- `pprrvu_automation/main.py` - CLI entry point
- `pprrvu_automation/web/app.py` - Flask dashboard
- `pprrvu_automation/requirements.txt` - Python dependencies
- `pprrvu_automation/README.md` - Detailed project documentation

## What Is Ignored

This repository is configured to keep local/generated files out of Git, including:

- downloaded CMS ZIP / Excel / PDF files
- SQLite databases
- logs and debug output
- Python cache files
- local virtual environments

## Quick Start

```bash
cd pprrvu_automation
pip install -r requirements.txt
python web/app.py
```

Then open `http://localhost:5000`.

## Upload To GitHub

```bash
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin <your-github-repo-url>
git push -u origin main
```

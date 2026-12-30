# Windows and Linux support

This assignment runs on **Windows** and **Linux** (and macOS) with the same Python code.

## Shared requirements

- Python 3.10+
- `pip install -r requirements.txt`
- Optional: [Ollama](https://ollama.com) for LLM comment synthesis
- Optional for GitHub PR URL mode: [GitHub CLI](https://cli.github.com/) (`gh`) authenticated

## Setup

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

If GitHub PR mode fails with “file not found” for `gh`:

```powershell
$env:GH_EXE = (Get-Command gh).Source
streamlit run app.py
```

### Linux / macOS (bash/zsh)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

If `gh` is installed but Streamlit cannot see it:

```bash
export GH_EXE="$(command -v gh)"
streamlit run app.py
```

## Fixture mode (no `gh` needed)

Sidebar → **Fixture PR-42** works fully offline on both OSes for the Moodle scorecard.

## Path notes

- All project paths use `pathlib.Path` (OS-safe).
- GitHub CLI resolution checks PATH plus common Windows and Linux install locations.
- Override with env var `GH_EXE` / `GITHUB_CLI` when needed.

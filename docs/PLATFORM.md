# Windows, Ubuntu/Linux, and macOS support

Same Python codebase on all platforms. Prefer **Fixture PR-42** for Moodle scoring (fully offline). Live GitHub PR URLs use the REST API (`api.github.com`) — **no `gh` required** for public PRs.

## Shared requirements

- Python 3.10+
- `pip install -r requirements.txt`
- Optional: Ollama for LLM comment synthesis
- Optional: `GITHUB_TOKEN` (rate limits / private repos / posting comments)
- Optional: GitHub CLI (`gh`) as fallback if API load fails

## Ubuntu (detailed)

See **[`UBUNTU.md`](UBUNTU.md)** for `apt` packages, `gh`, Ollama, and Prayogshala-style steps.

```bash
bash scripts/check_env.sh
bash scripts/run_demo.sh
```

## Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\scripts\run_demo.ps1
```

If GitHub PR mode cannot find `gh`:

```powershell
$env:GH_EXE = (Get-Command gh).Source
streamlit run app.py
```

## Linux / macOS (bash/zsh)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash scripts/run_demo.sh
```

If `gh` is installed but Streamlit cannot see it:

```bash
export GH_EXE="$(command -v gh)"   # or /snap/bin/gh on Ubuntu snap installs
streamlit run app.py
```

## Fixture mode

Sidebar → **Fixture PR-42** works offline on Windows and Ubuntu for the planted-defect scorecard.

## Path / CLI notes

- Project I/O uses `pathlib.Path` (OS-safe).
- `resolve_gh_executable()` checks PATH plus common Windows, Ubuntu (`/usr/bin/gh`, `/snap/bin/gh`), and macOS locations.
- Override with `GH_EXE` or `GITHUB_CLI` when the IDE terminal has a different PATH.

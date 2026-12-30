# Ubuntu setup (Prayogshala / local)

Validated target: **Ubuntu 22.04+** (also works on 24.04).

## 1. System packages

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git curl
```

### Optional: GitHub CLI (fallback only — live PRs use REST API by default)

```bash
# Official GitHub CLI apt repo (recommended)
type -p curl >/dev/null || sudo apt install curl -y
curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
  | sudo dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg
sudo chmod go+r /usr/share/keyrings/githubcli-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
  | sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null
sudo apt update
sudo apt install -y gh
gh auth login
```

Or if `gh` is already on PATH (apt/snap):

```bash
export GH_EXE="$(command -v gh)"
```

### Optional: Ollama (LLM comment synthesis)

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama serve
ollama pull qwen3:1.7b
export OLLAMA_HOST=http://127.0.0.1:11434
export OLLAMA_MODEL=qwen3:1.7b
```

## 2. Clone and run

```bash
git clone https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review.git
cd pcam-zg519-a2-pr-review
bash scripts/check_env.sh
bash scripts/run_demo.sh
```

Open the printed local URL (usually `http://127.0.0.1:8501`).

## 3. Verify without UI

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
python scripts/generate_evidence.py
```

Fixture mode (**PR-42**) needs no `gh` and no Ollama.

## Common Ubuntu issues

| Symptom | Fix |
|---------|-----|
| `python3-venv` missing | `sudo apt install -y python3-venv` |
| Streamlit can’t find `gh` | `export GH_EXE="$(command -v gh)"` then restart Streamlit |
| Port 8501 busy | `streamlit run app.py --server.port 8502` |
| Snap `gh` not visible in IDE terminal | use full path `/snap/bin/gh` as `GH_EXE` |

# Moodle submission checklist

Due: Sunday, 3 January 2027, 11:59 PM  
Individual submission (Set-2 cohort).

## Upload / point Moodle to

1. GitHub repo: https://github.com/bits-pgaiml-aai/pcam-zg519-a2-pr-review
2. Optional zip of this repo (exclude `.venv/`) if Moodle requires a file upload
3. Evidence folder: `evidence/` (generated)

## Before submit

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pytest -q
python scripts/generate_evidence.py
streamlit run app.py
```

Platform notes: [`PLATFORM.md`](PLATFORM.md).

In the UI: keep **Human approval step** on, run once, capture screenshots of scorecard + findings + audit log.

## Viva talking points

1. Workflow path and why approve/merge are impossible  
2. RAG source choice + unknown answer path  
3. MCP read vs write split across two servers  
4. A2A Agent Card and task call to the security agent  
5. Jailbreak comment reported, not obeyed  

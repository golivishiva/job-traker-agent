# AI Job Application Tracker & Outreach Agent

Paste a job post or recruiter e-mail → the agent extracts **company, role, deadline, skills**,
checks you have not **already applied**, saves it to **SQLite**, and drafts a **tailored
e-mail** using your resume facts. Later it drafts **follow-ups** and exports a **CSV** for Google Sheets.

Works fully **offline with no API key**. Add a key (Claude / Gemini / OpenAI-compatible) for smarter
extraction and writing. If the AI fails, it automatically falls back to the offline mode.

## Run it (5 minutes)

Install **Python 3.10+** (tick "Add to PATH" on Windows), unzip, then:

| System | Command |
|---|---|
| Windows | double-click `run_app.bat` (or run it in Command Prompt) |
| Mac / Linux | `./run_app.sh` |

The browser opens at http://localhost:8501.
Manual way: `python -m venv .venv` → activate → `pip install -r requirements.txt` → `streamlit run streamlit_app.py`

## First-time checklist
1. Open **My resume** page → replace the template text with your real details → set `"is_template": false` → Save.
2. Open **Add job** → paste `samples/job1_linkedin.txt` → Analyze → Save & draft e-mail.
3. Paste `samples/job3_duplicate_of_job1.txt` → the duplicate warning appears.
4. (Optional) AI mode: copy `.env.example` to `.env`, set `LLM_PROVIDER` and `LLM_API_KEY`, restart, use **Settings → Test AI connection**.

## Command line
```
python -m app.cli add samples/job1_linkedin.txt
python -m app.cli list
python -m app.cli status 1 Applied
python -m app.cli followup 1
python -m app.cli export --out tracker.csv
```

## Tests
`pip install -r requirements-dev.txt` then `python -m pytest -q` (19 tests, no internet needed).

## Folder map
```
streamlit_app.py     web UI (what the user sees)
app/config.py        settings from .env
app/models.py        Pydantic schema JobDetails
app/dates.py         date parsing
app/skills_vocab.py  skill names + aliases
app/extractor.py     TOOL 1  extract_job_details (rules + optional AI)
app/tools.py         TOOL 2  check_duplicate_application, TOOL 3 save_and_draft_email
app/agent.py         agent: decides order of tools
app/drafting.py      e-mail / follow-up writer (AI or template)
app/llm.py           one function to call any AI provider
app/db.py            SQLite storage + CSV export
app/resume.py        resume facts + match score
app/cli.py           command line
tests/               automated tests
data/resume.json     YOUR facts (edit me)   data/tracker.db is created automatically
```

## Troubleshooting
- `streamlit` not found → run through `run_app.bat/.sh`, or activate `.venv` first.
- Port busy → `streamlit run streamlit_app.py --server.port 8502`
- AI errors → Settings page shows the exact message (wrong key / model name). The app keeps working offline.
- Reset all data → close the app and delete `data/tracker.db`.

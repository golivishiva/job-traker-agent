import json
from pathlib import Path

import pytest

from app import extractor, llm
from app.agent import DuplicateApplication, JobAgent
from app.config import Settings
from app.dates import parse_date
from app.models import JobDetails

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def read(name):
    return (SAMPLES / name).read_text(encoding="utf-8")


def make_settings(tmp_path, provider="none", key=""):
    return Settings(provider=provider, api_key=key, model="m", openai_base_url="http://x",
                    db_path=tmp_path / "t.db", resume_path=tmp_path / "resume.json")


# ---- dates -----------------------------------------------------------------
@pytest.mark.parametrize("text,iso", [
    ("20 December 2026", "2026-12-20"), ("Dec 20, 2026", "2026-12-20"),
    ("20/12/2026", "2026-12-20"), ("2026-12-20", "2026-12-20"),
    ("20th Dec, 2026", "2026-12-20"), ("December 1st 2027", "2027-12-01"),
])
def test_parse_date(text, iso):
    assert parse_date(text).isoformat() == iso


def test_parse_date_invalid():
    assert parse_date("31/02/2026") is None
    assert parse_date("no date here") is None


# ---- extraction ------------------------------------------------------------
def test_linkedin_post():
    j = extractor.extract_job_details(read("job1_linkedin.txt"))
    assert (j.company, j.role) == ("ABC Technologies", "AI Engineer Intern")
    assert j.location == "Hyderabad" and j.job_type == "Internship"
    assert j.deadline == "2026-12-20" and "25,000" in j.stipend
    assert j.skills == ["Python", "Machine Learning", "LangChain", "SQL", "Communication"]


def test_recruiter_email():
    j = extractor.extract_job_details(read("job2_recruiter_email.txt"))
    assert j.company == "Zenith Software" and j.role == "Data Science Internship"
    assert j.deadline == "2026-12-28" and j.recruiter_email == "priya.sharma@zenithsoft.in"
    assert {"Pandas", "SQL", "Power BI"} <= set(j.skills)


def test_empty_text_rejected():
    with pytest.raises(ValueError):
        extractor.extract_job_details("   ")


def test_garbage_text_does_not_crash():
    j = extractor.extract_job_details("hello world")
    assert j.company == "Unknown Company" and j.skills == []


def test_pydantic_cleaning():
    j = JobDetails(company="  X  ", role=None, skills="Python, python, SQL", deadline="bad")
    assert j.role == "Unknown Role" and j.skills == ["Python", "SQL"] and j.deadline is None


# ---- agent / db / duplicates ----------------------------------------------
def test_full_flow_and_duplicate(tmp_path):
    agent = JobAgent(make_settings(tmp_path))
    r = agent.run(read("job1_linkedin.txt"))
    assert r["id"] == 1 and r["subject"] and "ABC Technologies" in r["body"]
    assert 0 <= r["match_score"] <= 100
    with pytest.raises(DuplicateApplication):
        agent.run(read("job3_duplicate_of_job1.txt"))
    assert len(agent.db.all()) == 1
    agent.run(read("job3_duplicate_of_job1.txt"), allow_duplicate=True)
    assert len(agent.db.all()) == 2


def test_different_role_same_company_is_not_duplicate(tmp_path):
    agent = JobAgent(make_settings(tmp_path))
    agent.run(read("job1_linkedin.txt"))
    assert agent.tools.check_duplicate_application("ABC Technologies", "Marketing Manager") == []


def test_status_notes_export_delete(tmp_path):
    agent = JobAgent(make_settings(tmp_path))
    i = agent.run(read("job2_recruiter_email.txt"))["id"]
    agent.db.update_status(i, "Applied")
    agent.db.update_notes(i, "sent on mail")
    with pytest.raises(ValueError):
        agent.db.update_status(i, "Bogus")
    assert agent.db.stats()["Applied"] == 1
    csv_text = agent.db.export_csv()
    assert "Zenith Software" in csv_text and "Applied" in csv_text
    fu = agent.tools.draft_followup(i)
    assert "Zenith Software" in fu["body"]
    assert agent.tools.draft_followup(999) is None
    agent.db.delete(i)
    assert agent.db.all() == []


def test_data_persists_between_runs(tmp_path):
    s = make_settings(tmp_path)
    JobAgent(s).run(read("job1_linkedin.txt"))
    assert len(JobAgent(s).db.all()) == 1


# ---- LLM path (mocked, no network) -----------------------------------------
def test_llm_success_and_fallback(tmp_path, monkeypatch):
    s = make_settings(tmp_path, "anthropic", "k")

    def fake(settings, system, user, max_tokens=1200):
        if "Extract these fields" in user:
            return '```json\n{"company":"LLM Co","role":"ML Intern","deadline":"2026-12-30"}\n```'
        return json.dumps({"subject": "Hello", "body": "Body text"})
    monkeypatch.setattr(llm, "complete", fake)
    agent = JobAgent(s)
    r = agent.run(read("job1_linkedin.txt"))
    assert r["job"].company == "LLM Co" and r["job"].location == "Hyderabad"
    assert r["engine"] == "ai" and r["subject"] == "Hello"

    def broken(*a, **k):
        raise llm.LLMError("down")
    monkeypatch.setattr(llm, "complete", broken)
    agent2 = JobAgent(make_settings(tmp_path / "b", "anthropic", "k"))
    r2 = agent2.run(read("job1_linkedin.txt"))
    assert r2["job"].company == "ABC Technologies" and r2["engine"] == "template"


def test_extract_json_helper():
    assert llm.extract_json('x ```json {"a": 1} ``` y') == {"a": 1}
    with pytest.raises(llm.LLMError):
        llm.extract_json("no json")


# ---- Web UI smoke test -----------------------------------------------------
def test_streamlit_ui(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "ui.db"))
    monkeypatch.setenv("RESUME_PATH", str(tmp_path / "ui_resume.json"))
    monkeypatch.setenv("LLM_PROVIDER", "none")
    root = Path(__file__).resolve().parent.parent
    at = AppTest.from_file(str(root / "streamlit_app.py"), default_timeout=30).run()
    assert not at.exception
    at.text_area(key="posting_text").set_value(read("job1_linkedin.txt")).run()
    at.button[0].click().run()
    assert not at.exception
    save = [b for b in at.button if "Save & draft" in b.label][0]
    save.click().run()
    assert not at.exception, at.exception
    assert any("Saved as application #1" in s.value for s in at.success)
    for pg in ["📋 Tracker", "✉️ Follow-up", "📄 My resume", "⚙️ Settings"]:
        at.sidebar.radio[0].set_value(pg).run()
        assert not at.exception, (pg, at.exception)

"""The agent's three tools (+ follow-up). Each tool = one small, testable function."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Dict, List, Optional

from . import drafting, extractor
from .config import Settings
from .db import Database
from .models import JobDetails
from .resume import match_score

_COMPANY_NOISE = re.compile(
    r"\b(pvt|private|ltd|limited|inc|llp|llc|corp|corporation|co|technologies|technology|"
    r"solutions|software|systems|india|services)\b")

SIMILARITY_THRESHOLD = 0.85


def _norm_company(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    s = _COMPANY_NOISE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_role(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


class Toolbox:
    def __init__(self, db: Database, settings: Settings, resume: Dict):
        self.db, self.settings, self.resume = db, settings, resume

    # Tool 1 ------------------------------------------------------------
    def extract_job_details(self, text: str) -> JobDetails:
        return extractor.extract_job_details(text, self.settings)

    # Tool 2 ------------------------------------------------------------
    def check_duplicate_application(self, company: str, role: str) -> List[Dict]:
        """Return existing applications for the same company with a very similar role."""
        nc, nr = _norm_company(company), _norm_role(role)
        hits = []
        for row in self.db.all():
            same_company = _norm_company(row["company"]) == nc and nc != ""
            if not same_company:
                continue
            ratio = SequenceMatcher(None, nr, _norm_role(row["role"])).ratio()
            if ratio >= SIMILARITY_THRESHOLD:
                hits.append({**row, "similarity": round(ratio, 2)})
        return hits

    # Tool 3 ------------------------------------------------------------
    def save_and_draft_email(self, job: JobDetails, source_text: str = "") -> Dict:
        score, matched, missing = match_score(job.skills, self.resume)
        subject, body, engine = drafting.draft_email(self.settings, job, self.resume)
        app_id = self.db.add_application(job, source_text, score, subject, body)
        return {"id": app_id, "subject": subject, "body": body, "engine": engine,
                "match_score": score, "matched_skills": matched, "missing_skills": missing}

    # Extra tool --------------------------------------------------------
    def draft_followup(self, app_id: int) -> Optional[Dict]:
        app = self.db.get(app_id)
        if not app:
            return None
        subject, body, engine = drafting.draft_followup(self.settings, app, self.resume)
        return {"subject": subject, "body": body, "engine": engine}


TOOL_DESCRIPTIONS = {
    "extract_job_details(text)": "Raw posting text -> validated JobDetails (Pydantic).",
    "check_duplicate_application(company, role)": "Looks in SQLite for a similar application.",
    "save_and_draft_email(job_data)": "Scores match, drafts e-mail, saves row to SQLite.",
    "draft_followup(app_id)": "Writes a polite status-check e-mail for a saved application.",
}

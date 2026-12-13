"""The agent: decides the ORDER in which tools are used.

analyze() : extract -> check duplicates          (nothing is saved yet)
save()    : refuse duplicates unless allowed -> save + draft
run()     : analyze + save in one go (used by the command line)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .config import Settings, load_settings
from .db import Database
from .models import JobDetails
from .resume import load_resume
from .tools import Toolbox


@dataclass
class Analysis:
    job: JobDetails
    duplicates: List[Dict] = field(default_factory=list)


class DuplicateApplication(Exception):
    def __init__(self, duplicates: List[Dict]):
        super().__init__("A similar application already exists.")
        self.duplicates = duplicates


class JobAgent:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or load_settings()
        self.db = Database(self.settings.db_path)
        self.resume = load_resume(self.settings.resume_path)
        self.tools = Toolbox(self.db, self.settings, self.resume)

    def analyze(self, text: str) -> Analysis:
        job = self.tools.extract_job_details(text)
        dups = self.tools.check_duplicate_application(job.company, job.role)
        return Analysis(job=job, duplicates=dups)

    def save(self, job: JobDetails, source_text: str = "", allow_duplicate: bool = False) -> Dict:
        dups = self.tools.check_duplicate_application(job.company, job.role)
        if dups and not allow_duplicate:
            raise DuplicateApplication(dups)
        return self.tools.save_and_draft_email(job, source_text)

    def run(self, text: str, allow_duplicate: bool = False) -> Dict:
        a = self.analyze(text)
        result = self.save(a.job, text, allow_duplicate)
        result["job"] = a.job
        return result

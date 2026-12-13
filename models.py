"""Data shapes (schemas). Pydantic checks that data has the right type/format."""
from __future__ import annotations

import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from .dates import parse_date

STATUSES = ["Saved", "Applied", "Interview", "Offer", "Rejected", "Withdrawn"]
JOB_TYPES = ["Internship", "Full-time", "Part-time", "Contract", "Unknown"]


class JobDetails(BaseModel):
    company: str = Field(default="Unknown Company")
    role: str = Field(default="Unknown Role")
    location: Optional[str] = None
    job_type: str = "Unknown"
    stipend: Optional[str] = None
    deadline: Optional[str] = None          # always ISO format: YYYY-MM-DD
    skills: List[str] = Field(default_factory=list)
    recruiter_email: Optional[str] = None

    @field_validator("company", "role", mode="before")
    @classmethod
    def _clean_required(cls, v, info):
        default = "Unknown Company" if info.field_name == "company" else "Unknown Role"
        if v is None:
            return default
        v = re.sub(r"\s+", " ", str(v)).strip(" \t-–:|,.")
        return v or default

    @field_validator("location", "stipend", "recruiter_email", mode="before")
    @classmethod
    def _clean_optional(cls, v):
        if v is None:
            return None
        v = re.sub(r"\s+", " ", str(v)).strip()
        return v or None

    @field_validator("job_type", mode="before")
    @classmethod
    def _clean_type(cls, v):
        if not v:
            return "Unknown"
        for t in JOB_TYPES:
            if str(v).strip().lower() == t.lower():
                return t
        return "Unknown"

    @field_validator("deadline", mode="before")
    @classmethod
    def _clean_deadline(cls, v):
        if not v:
            return None
        d = parse_date(str(v))
        return d.isoformat() if d else None

    @field_validator("skills", mode="before")
    @classmethod
    def _clean_skills(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            v = v.split(",")
        seen, out = set(), []
        for s in v:
            s = str(s).strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
        return out

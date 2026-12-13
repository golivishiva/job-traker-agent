"""extract_job_details: turn messy text into a validated JobDetails object.

Two engines:
 1. Rule-based (regex + vocabulary): free, instant, works offline. ALWAYS runs.
 2. LLM (optional): smarter on unusual formats. Its answer is validated by
    Pydantic; if anything is wrong we silently fall back to the rule result.
"""
from __future__ import annotations

import re
from typing import Dict, Optional

from pydantic import ValidationError

from . import llm
from .config import Settings
from .dates import parse_date
from .models import JobDetails
from .skills_vocab import SKILLS

ROLE_WORDS = (
    "intern", "internship", "engineer", "developer", "analyst", "scientist", "trainee",
    "associate", "consultant", "designer", "architect", "executive", "specialist",
    "researcher", "programmer", "administrator", "manager",
)
NOISE_LINES = {"new job", "new", "easy apply", "promoted", "actively hiring", "apply", "save",
               "job description", "about the job", "responsibilities", "requirements"}
CITIES = ["Hyderabad", "Bengaluru", "Bangalore", "Chennai", "Pune", "Mumbai", "Delhi", "New Delhi",
          "Noida", "Gurgaon", "Gurugram", "Kolkata", "Ahmedabad", "Kochi", "Coimbatore",
          "Visakhapatnam", "Vijayawada", "Tirupati", "Remote", "Work from home", "Hybrid"]
DEADLINE_KEYS = ("deadline", "apply by", "last date", "closing date", "apply before",
                 "closes on", "close on", "registration closes", "applications close",
                 "apply on or before", "last day")
SUFFIX_NOISE = re.compile(r"\s*(?:\(|\||\bin\b|\bfor\b|\bis\b|\bwith\b)\s.*$", re.I)


def _lines(text: str):
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def _label(text: str, names) -> Optional[str]:
    rx = re.compile(r"^\s*(?:%s)\s*[:\-–]\s*(.+?)\s*$" % "|".join(names), re.I | re.M)
    m = rx.search(text)
    return m.group(1).strip() if m else None


def _clean_company(s: str) -> str:
    s = re.split(r"\s+[|•·]\s+|\s+-\s+|\s+–\s+", s)[0]
    s = SUFFIX_NOISE.sub("", s)
    return s.strip(" .,:;")


def _find_company(text: str) -> Optional[str]:
    c = _label(text, ["company(?: name)?", "organi[sz]ation", "employer", "firm", "hiring company"])
    if c:
        return _clean_company(c)
    m = re.search(r"^\s*([A-Z][\w&.\- ]{1,50}?)\s+is\s+(?:hiring|looking|seeking|recruiting)",
                  text, re.M)
    if m:
        return m.group(1).strip()
    m = re.search(r"(?:^|\n)\s*(?:subject:.*?)?\b(?:internship|intern|role|position|opening|job)?"
                  r".{0,60}?\bat\s+([A-Z][\w&.\-]*(?:\s+[A-Z&][\w&.\-]*){0,4})", text)
    if m:
        return _clean_company(m.group(1))
    first = _lines(text)[0] if _lines(text) else ""
    parts = [x.strip() for x in re.split(r"\s+[|\-–]\s+", first) if x.strip()]
    if len(parts) >= 2 and not any(re.search(r"\b%s\b" % w, parts[0].lower()) for w in ROLE_WORDS) \
            and any(re.search(r"\b%s\b" % w, parts[1].lower()) for w in ROLE_WORDS) \
            and not re.match(r"(subject|from|to)\s*:", first, re.I):
        return _clean_company(parts[0])
    m = re.search(r"\bjoin\s+([A-Z][\w&.\-]*(?:\s+[A-Z&][\w&.\-]*){0,3})", text)
    if m:
        return _clean_company(m.group(1))
    # fall back to recruiter e-mail domain
    em = _find_email(text)
    if em:
        domain = em.split("@", 1)[1].split(".")[0]
        if domain.lower() not in {"gmail", "yahoo", "outlook", "hotmail", "rediffmail", "icloud"}:
            return domain.capitalize()
    return None


def _find_role(text: str) -> Optional[str]:
    r = _label(text, ["role", "position", "job title", "title", "designation", "opening",
                      "post"])
    if r:
        return re.sub(r"\s+at\s+.*$", "", r, flags=re.I).strip()
    m = re.search(r"\b(?:hiring|looking)\s+for\s+(?:an?\s+)?([A-Za-z][\w&/+.\- ]{3,60}?)"
                  r"(?=\s+(?:at|in|to|who|with|for)\b|[.,\n(]|$)", text, re.I)
    if m and any(w in m.group(1).lower() for w in ROLE_WORDS):
        return m.group(1).strip()
    m = re.search(r"^\s*subject\s*:\s*(.+)$", text, re.I | re.M)
    candidates = [m.group(1)] if m else []
    candidates += _lines(text)[:8]
    for line in candidates:
        low = line.lower().strip()
        if low in NOISE_LINES or len(line) > 90:
            continue
        if any(re.search(r"\b%s\b" % w, low) for w in ROLE_WORDS):
            line = re.sub(r"^(?:re|fwd?)\s*:\s*", "", line, flags=re.I)
            line = re.sub(r"^(?:job|internship)\s+(?:opportunity|opening|alert)\s*[:\-–]\s*", "",
                          line, flags=re.I)
            line = re.sub(r"\s+(?:at|@)\s+.*$", "", line, flags=re.I)
            parts = [x.strip() for x in re.split(r"\s+[|\-–]\s+", line) if x.strip()]
            for part in parts:
                if any(re.search(r"\b%s\b" % w, part.lower()) for w in ROLE_WORDS):
                    line = part
                    break
            line = re.sub(r"\s*\([^)]*\)\s*", " ", line)
            return line.strip()
    return None


def _find_location(text: str) -> Optional[str]:
    loc = _label(text, ["location", "job location", "work location", "place"])
    if loc:
        return loc
    for city in CITIES:
        if re.search(r"\b%s\b" % re.escape(city), text, re.I):
            return city
    return None


def _find_stipend(text: str) -> Optional[str]:
    s = _label(text, ["stipend", "salary", "ctc", "compensation", "package", "pay"])
    if s:
        return s
    m = re.search(r"(?:₹|INR|Rs\.?)\s?[\d,]+(?:\.\d+)?(?:\s?[-–to]+\s?(?:₹|INR|Rs\.?)?\s?[\d,]+)?"
                  r"(?:\s?(?:/|per)\s?(?:month|year|annum|mo))?(?:\s?(?:LPA|lpa|k|K))?", text)
    return m.group(0).strip() if m else None


def _find_deadline(text: str) -> Optional[str]:
    for line in text.splitlines():
        low = line.lower()
        if any(k in low for k in DEADLINE_KEYS):
            d = parse_date(line)
            if d:
                return d.isoformat()
    return None


def _find_type(text: str) -> str:
    low = text.lower()
    if re.search(r"\bintern(ship)?\b", low):
        return "Internship"
    if re.search(r"part[- ]time", low):
        return "Part-time"
    if re.search(r"\bcontract\b", low):
        return "Contract"
    if re.search(r"full[- ]time|fresher|graduate engineer trainee|\bget\b|\btrainee\b", low):
        return "Full-time"
    return "Unknown"


def _find_email(text: str) -> Optional[str]:
    for m in re.finditer(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text):
        e = m.group(0).rstrip(".")
        if not re.match(r"(no[-_]?reply|donotreply)", e, re.I):
            return e
    return None


def _find_skills(text: str):
    found = []
    for canon, aliases in SKILLS.items():
        best = None
        for a in aliases:
            rx = re.compile(r"(?<![A-Za-z0-9+#])%s(?![A-Za-z0-9+#])" % re.escape(a), re.I)
            m = rx.search(text)
            if m and (best is None or m.start() < best):
                best = m.start()
        if best is not None:
            found.append((best, canon))
    found.sort()
    return [c for _, c in found]


def rule_extract(text: str) -> Dict:
    return {
        "company": _find_company(text),
        "role": _find_role(text),
        "location": _find_location(text),
        "job_type": _find_type(text),
        "stipend": _find_stipend(text),
        "deadline": _find_deadline(text),
        "skills": _find_skills(text),
        "recruiter_email": _find_email(text),
    }


LLM_SYSTEM = (
    "You extract structured data from job postings and recruiter emails. "
    "Reply with ONE JSON object only, no markdown, no explanation."
)
LLM_PROMPT = """Extract these fields from the text below.
Return JSON with exactly these keys:
company (string), role (string), location (string or null),
job_type (one of: Internship, Full-time, Part-time, Contract, Unknown),
stipend (string or null), deadline (YYYY-MM-DD or null),
skills (list of short skill names), recruiter_email (string or null).
Use null when the text does not say. Never invent information.

TEXT:
\"\"\"
{text}
\"\"\"
"""


def llm_extract(settings: Settings, text: str) -> Optional[Dict]:
    try:
        raw = llm.complete(settings, LLM_SYSTEM, LLM_PROMPT.format(text=text[:8000]))
        return llm.extract_json(raw)
    except Exception:
        return None


def extract_job_details(text: str, settings: Optional[Settings] = None) -> JobDetails:
    if not text or not text.strip():
        raise ValueError("Please provide some job posting text.")
    rules = rule_extract(text)
    merged = dict(rules)
    if settings is not None and settings.llm_enabled:
        ai = llm_extract(settings, text)
        if ai:
            for key, val in ai.items():
                if key in merged and val not in (None, "", [], "Unknown"):
                    merged[key] = val
    try:
        return JobDetails(**merged)
    except ValidationError:
        return JobDetails(**rules)

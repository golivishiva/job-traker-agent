"""Your resume facts (data/resume.json) and job-to-resume matching."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

DEFAULT_RESUME = {
    "is_template": True,
    "name": "G Shivaji",
    "email": "your.email@example.com",
    "phone": "+91-XXXXXXXXXX",
    "education": "B.Tech in Artificial Intelligence & Machine Learning, Your College Name",
    "links": {"GitHub": "https://github.com/your-username",
              "LinkedIn": "https://linkedin.com/in/your-username"},
    "skills": ["Python", "SQL", "Machine Learning", "Pandas", "NumPy", "Scikit-learn",
               "Streamlit", "Git", "Communication"],
    "bullets": [
        {"text": "Built a machine learning model in Python (Scikit-learn, Pandas) that predicts "
                 "<what> with <X>% accuracy.",
         "skills": ["Python", "Machine Learning", "Scikit-learn", "Pandas"]},
        {"text": "Developed a <project name> web app with Streamlit and SQL to <what it does>.",
         "skills": ["Streamlit", "SQL", "Python"]},
        {"text": "Completed an internship project using <tech> to <result>.",
         "skills": ["Git", "Python"]},
    ],
}


def load_resume(path: Path) -> Dict:
    path = Path(path)
    if not path.exists():
        save_resume(path, DEFAULT_RESUME)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        data = dict(DEFAULT_RESUME)
    for k, v in DEFAULT_RESUME.items():
        data.setdefault(k, v)
    return data


def save_resume(path: Path, data: Dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def validate_resume(data: Dict) -> None:
    if not isinstance(data, dict):
        raise ValueError("Resume must be a JSON object.")
    if not str(data.get("name", "")).strip():
        raise ValueError('Resume needs a non-empty "name".')
    if not isinstance(data.get("skills", []), list):
        raise ValueError('"skills" must be a list.')
    for b in data.get("bullets", []):
        if not isinstance(b, dict) or "text" not in b:
            raise ValueError('Each item in "bullets" needs a "text" field.')


def _norm(s: str) -> str:
    return s.strip().lower()


def match_score(job_skills: List[str], resume: Dict) -> Tuple[int, List[str], List[str]]:
    """Return (percent, matched_skills, missing_skills) comparing job vs resume skills."""
    technical = [s for s in job_skills if s.lower() not in {"communication", "teamwork",
                                                             "problem solving"}] or job_skills
    mine = {_norm(s) for s in resume.get("skills", [])}
    matched = [s for s in technical if _norm(s) in mine]
    missing = [s for s in technical if _norm(s) not in mine]
    pct = round(100 * len(matched) / len(technical)) if technical else 0
    return pct, matched, missing


def pick_bullets(job_skills: List[str], resume: Dict, limit: int = 3) -> List[str]:
    wanted = {_norm(s) for s in job_skills}
    scored = []
    for i, b in enumerate(resume.get("bullets", [])):
        overlap = len(wanted & {_norm(s) for s in b.get("skills", [])})
        scored.append((overlap, -i, b["text"]))
    scored.sort(reverse=True)
    chosen = [t for o, _, t in scored if o > 0][:limit]
    if not chosen:
        chosen = [t for _, _, t in scored][:2]
    return chosen

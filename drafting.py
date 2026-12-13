"""Write outreach e-mails and follow-ups. LLM if configured, template otherwise."""
from __future__ import annotations

from datetime import date
from typing import Dict, Tuple

from . import llm
from .config import Settings
from .models import JobDetails
from .resume import match_score, pick_bullets

DRAFT_SYSTEM = (
    "You write short, polite, professional job-application e-mails for an Indian fresher/"
    "student. Use ONLY the facts provided. Never invent projects, skills, numbers or "
    "experience. Under 170 words. Reply with ONE JSON object: {\"subject\": str, \"body\": str}."
)


def _signature(resume: Dict) -> str:
    lines = [resume.get("name", ""), resume.get("phone", ""), resume.get("email", "")]
    for label, url in (resume.get("links") or {}).items():
        lines.append(f"{label}: {url}")
    return "\n".join(l for l in lines if l)


def _greeting(job: JobDetails) -> str:
    return f"Dear Hiring Team at {job.company},"


def template_email(job: JobDetails, resume: Dict) -> Tuple[str, str]:
    _, matched, _ = match_score(job.skills, resume)
    bullets = pick_bullets(job.skills, resume)
    subject = f"Application for {job.role} – {resume.get('name', '')}".strip(" –")
    skill_line = (f"My skills in {', '.join(matched[:5])} align well with what you are looking for."
                  if matched else "I am eager to learn and contribute from day one.")
    bullet_text = "\n".join(f"- {b}" for b in bullets)
    body = (
        f"{_greeting(job)}\n\n"
        f"I am {resume.get('name', '')}, a final-year student ({resume.get('education', '')}). "
        f"I am writing to apply for the {job.role} position"
        f"{' (' + job.location + ')' if job.location else ''}. {skill_line}\n\n"
        f"A few highlights from my work:\n{bullet_text}\n\n"
        "I have attached my resume for your review. I would be glad to discuss how I can "
        "contribute to your team and would appreciate the opportunity to interview.\n\n"
        "Thank you for your time and consideration.\n\n"
        f"Best regards,\n{_signature(resume)}"
    )
    return subject, body


def template_followup(app: Dict, resume: Dict) -> Tuple[str, str]:
    subject = f"Following up: {app['role']} application – {resume.get('name', '')}".strip(" –")
    when = (app.get("created_at") or "")[:10]
    body = (
        f"Dear Hiring Team at {app['company']},\n\n"
        f"I hope you are doing well. I am writing to follow up on my application for the "
        f"{app['role']} position{' submitted on ' + when if when else ''}. "
        "I remain very interested in the opportunity and would be happy to share any additional "
        "information you may need.\n\n"
        "Could you please let me know the current status of my application?\n\n"
        f"Thank you for your time.\n\nBest regards,\n{_signature(resume)}"
    )
    return subject, body


def _llm_draft(settings: Settings, prompt: str) -> Tuple[str, str]:
    raw = llm.complete(settings, DRAFT_SYSTEM, prompt, max_tokens=900)
    data = llm.extract_json(raw)
    subject, body = str(data["subject"]).strip(), str(data["body"]).strip()
    if not subject or not body:
        raise llm.LLMError("Empty draft")
    return subject, body


def draft_email(settings: Settings, job: JobDetails, resume: Dict) -> Tuple[str, str, str]:
    """Returns (subject, body, engine) where engine is 'ai' or 'template'."""
    if settings.llm_enabled:
        _, matched, _ = match_score(job.skills, resume)
        prompt = (
            f"Write a cold application e-mail.\nJob: {job.role} at {job.company}"
            f" ({job.location or 'location n/a'}).\nJob needs: {', '.join(job.skills) or 'n/a'}.\n"
            f"Candidate name: {resume.get('name')}\nEducation: {resume.get('education')}\n"
            f"Matching skills: {', '.join(matched) or 'n/a'}\n"
            "Resume bullets you may use (verbatim facts only):\n- "
            + "\n- ".join(pick_bullets(job.skills, resume)) +
            f"\nSign off with:\n{_signature(resume)}\nAddress it to the Hiring Team at {job.company}."
        )
        try:
            s, b = _llm_draft(settings, prompt)
            return s, b, "ai"
        except Exception:
            pass
    s, b = template_email(job, resume)
    return s, b, "template"


def draft_followup(settings: Settings, app: Dict, resume: Dict) -> Tuple[str, str, str]:
    if settings.llm_enabled:
        prompt = (
            f"Write a polite follow-up e-mail asking for an application status update.\n"
            f"Role: {app['role']} at {app['company']}. Applied/saved on: "
            f"{(app.get('created_at') or '')[:10]}. Today: {date.today().isoformat()}.\n"
            f"Candidate: {resume.get('name')}.\nSign off with:\n{_signature(resume)}"
        )
        try:
            s, b = _llm_draft(settings, prompt)
            return s, b, "ai"
        except Exception:
            pass
    s, b = template_followup(app, resume)
    return s, b, "template"

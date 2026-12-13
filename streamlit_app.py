"""Web UI.  Run with:  streamlit run streamlit_app.py"""
from __future__ import annotations

import json
from datetime import date

import streamlit as st

from app import llm
from app.agent import JobAgent
from app.models import JOB_TYPES, STATUSES, JobDetails
from app.resume import save_resume, validate_resume

st.set_page_config(page_title="AI Job Application Tracker", page_icon="💼", layout="wide")

agent = JobAgent()
st.session_state.setdefault("n", 0)

st.sidebar.title("💼 Job Tracker Agent")
page = st.sidebar.radio("Go to", ["➕ Add job", "📋 Tracker", "✉️ Follow-up", "📄 My resume",
                                  "⚙️ Settings"])
st.sidebar.caption("AI engine: " + (f"{agent.settings.provider} ({agent.settings.model})"
                                    if agent.settings.llm_enabled else "offline rules + templates"))
if agent.resume.get("is_template"):
    st.sidebar.warning("Resume is still the template. Edit it on the 'My resume' page.")


def days_left(iso):
    try:
        return (date.fromisoformat(iso) - date.today()).days
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------- Add job
if page == "➕ Add job":
    st.title("Add a job")
    st.write("Paste a job posting or recruiter e-mail. The agent extracts the details, "
             "checks for duplicates, saves it, and drafts your e-mail.")
    text = st.text_area("Job posting / recruiter e-mail", height=260, key="posting_text")
    if st.button("🔍 Analyze", type="primary"):
        if not text.strip():
            st.warning("Please paste some text first.")
        else:
            st.session_state["n"] += 1
            st.session_state["analysis"] = agent.analyze(text)
            st.session_state["analysis_text"] = text
            st.session_state.pop("saved", None)

    analysis = st.session_state.get("analysis")
    if analysis:
        n = st.session_state["n"]
        job = analysis.job
        st.subheader("Extracted details (edit if anything is wrong)")
        c1, c2 = st.columns(2)
        company = c1.text_input("Company", job.company, key=f"company_{n}")
        role = c2.text_input("Role", job.role, key=f"role_{n}")
        location = c1.text_input("Location", job.location or "", key=f"loc_{n}")
        jt_index = JOB_TYPES.index(job.job_type) if job.job_type in JOB_TYPES else 0
        job_type = c2.selectbox("Type", JOB_TYPES, index=jt_index, key=f"type_{n}")
        stipend = c1.text_input("Stipend / salary", job.stipend or "", key=f"stip_{n}")
        deadline = c2.text_input("Deadline (YYYY-MM-DD)", job.deadline or "", key=f"dl_{n}")
        email = c1.text_input("Recruiter e-mail", job.recruiter_email or "", key=f"em_{n}")
        skills = c2.text_input("Skills (comma separated)", ", ".join(job.skills), key=f"sk_{n}")

        allow = False
        if analysis.duplicates:
            d = analysis.duplicates[0]
            st.error(f"⚠️ Possible duplicate: already tracked as #{d['id']} — {d['company']} / "
                     f"{d['role']} (status: {d['status']}).")
            allow = st.checkbox("Save anyway", key=f"allow_{n}")

        if st.button("💾 Save & draft e-mail", type="primary"):
            try:
                edited = JobDetails(company=company, role=role, location=location,
                                    job_type=job_type, stipend=stipend, deadline=deadline,
                                    skills=skills, recruiter_email=email)
            except Exception as exc:
                st.error(f"Invalid input: {exc}")
            else:
                dups = agent.tools.check_duplicate_application(edited.company, edited.role)
                if dups and not allow:
                    st.error("Duplicate found (#%d). %s" % (dups[0]["id"], "Tick 'Save anyway' to continue."
                             if analysis.duplicates else "Change the company/role, or click Analyze again."))
                    st.stop()
                st.session_state["saved"] = agent.save(
                    edited, st.session_state.get("analysis_text", ""), allow_duplicate=True)
                st.session_state.pop("analysis", None)
                st.rerun()

    saved = st.session_state.get("saved")
    if saved:
        st.success(f"Saved as application #{saved['id']} • match score {saved['match_score']}% "
                   f"• draft by {'AI' if saved['engine'] == 'ai' else 'template'}")
        if saved["missing_skills"]:
            st.info("Skills to learn/highlight: " + ", ".join(saved["missing_skills"]))
        st.text_input("Subject", saved["subject"], key="saved_subject")
        st.text_area("Email body", saved["body"], height=320, key="saved_body")
        st.caption("Copy it into Gmail. You can edit the stored draft later in the Tracker.")

# --------------------------------------------------------------------- Tracker
elif page == "📋 Tracker":
    st.title("Application tracker")
    s = agent.db.stats()
    cols = st.columns(len(STATUSES) + 1)
    cols[0].metric("Total", s["Total"])
    for col, name in zip(cols[1:], STATUSES):
        col.metric(name, s[name])
    flt = st.selectbox("Filter by status", ["All"] + STATUSES)
    rows = agent.db.all(flt)
    if not rows:
        st.info("Nothing here yet. Add a job first.")
    else:
        table = [{"ID": r["id"], "Company": r["company"], "Role": r["role"],
                  "Status": r["status"], "Deadline": r["deadline"] or "",
                  "Days left": days_left(r["deadline"]), "Match %": r["match_score"],
                  "Location": r["location"] or "", "Skills": ", ".join(r["skills"])}
                 for r in rows]
        st.dataframe(table, use_container_width=True, hide_index=True)
        st.download_button("⬇️ Download CSV (open in Excel / Google Sheets)",
                           agent.db.export_csv(), "job_tracker.csv", "text/csv")
        st.divider()
        labels = {r["id"]: f"#{r['id']} — {r['company']} — {r['role']}" for r in rows}
        sel = st.selectbox("Open application", list(labels), format_func=labels.get)
        row = agent.db.get(sel)
        if row:
            c1, c2 = st.columns(2)
            new_status = c1.selectbox("Status", STATUSES, index=STATUSES.index(row["status"]),
                                      key=f"st_{sel}")
            if c1.button("Update status"):
                agent.db.update_status(sel, new_status)
                st.rerun()
            notes = c2.text_area("Notes", row["notes"], key=f"notes_{sel}")
            if c2.button("Save notes"):
                agent.db.update_notes(sel, notes)
                st.success("Notes saved.")
            subj = st.text_input("Draft subject", row["email_subject"] or "", key=f"sub_{sel}")
            body = st.text_area("Draft body", row["email_body"] or "", height=260,
                                key=f"body_{sel}")
            if st.button("Save edited draft"):
                agent.db.update_email(sel, subj, body)
                st.success("Draft saved.")
            if row["recruiter_email"]:
                st.caption(f"Recruiter: {row['recruiter_email']}")
            confirm = st.checkbox("I want to delete this application", key=f"del_{sel}")
            if st.button("🗑️ Delete", disabled=not confirm):
                agent.db.delete(sel)
                st.rerun()

# ------------------------------------------------------------------- Follow-up
elif page == "✉️ Follow-up":
    st.title("Follow-up e-mail")
    rows = agent.db.all()
    if not rows:
        st.info("No applications yet.")
    else:
        labels = {r["id"]: f"#{r['id']} — {r['company']} — {r['role']} ({r['status']})"
                  for r in rows}
        sel = st.selectbox("Application", list(labels), format_func=labels.get)
        if st.button("Draft follow-up", type="primary"):
            st.session_state["followup"] = agent.tools.draft_followup(sel)
        fu = st.session_state.get("followup")
        if fu:
            st.text_input("Subject", fu["subject"], key="fu_subject")
            st.text_area("Body", fu["body"], height=280, key="fu_body")

# ---------------------------------------------------------------------- Resume
elif page == "📄 My resume":
    st.title("My resume facts")
    st.write("The agent writes e-mails using ONLY these facts. Replace the template text with "
             "your real details, set `\"is_template\": false`, then save.")
    raw = st.text_area("resume.json", json.dumps(agent.resume, indent=2, ensure_ascii=False),
                       height=480, key="resume_json")
    if st.button("💾 Save resume", type="primary"):
        try:
            data = json.loads(raw)
            validate_resume(data)
        except (json.JSONDecodeError, ValueError) as exc:
            st.error(f"Not saved: {exc}")
        else:
            save_resume(agent.settings.resume_path, data)
            st.success("Saved.")
            st.rerun()

# -------------------------------------------------------------------- Settings
else:
    st.title("Settings")
    st.write(f"**Database file:** `{agent.settings.db_path}`")
    st.write(f"**Resume file:** `{agent.settings.resume_path}`")
    st.write(f"**AI provider:** `{agent.settings.provider}`  •  **Model:** "
             f"`{agent.settings.model or '-'}`")
    st.caption("Change these in the `.env` file, then restart the app.")
    if st.button("Test AI connection"):
        if not agent.settings.llm_enabled:
            st.info("No AI configured. The app works fine in offline mode.")
        else:
            try:
                st.success("Reply: " + llm.complete(agent.settings, "Be brief.",
                                                    "Reply with the single word OK.", 20))
            except Exception as exc:
                st.error(f"Connection failed: {exc}")

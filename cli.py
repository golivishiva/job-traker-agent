"""Command-line interface:  python -m app.cli --help"""
from __future__ import annotations

import argparse
import sys

from .agent import DuplicateApplication, JobAgent
from .models import STATUSES


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="job-agent", description="AI Job Application Tracker")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="analyze a posting file (or - for stdin) and save it")
    a.add_argument("file")
    a.add_argument("--force", action="store_true", help="save even if duplicate")
    sub.add_parser("list", help="show tracker")
    s = sub.add_parser("status", help="change status")
    s.add_argument("id", type=int)
    s.add_argument("status", choices=STATUSES)
    f = sub.add_parser("followup", help="draft follow-up for an application id")
    f.add_argument("id", type=int)
    e = sub.add_parser("export", help="write tracker to CSV")
    e.add_argument("--out", default="tracker_export.csv")
    args = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):      # Windows consoles: avoid UnicodeEncodeError
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    agent = JobAgent()
    if args.cmd == "add":
        text = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()
        if agent.resume.get("is_template"):
            print("! Warning: data/resume.json is still the template. Edit it first.\n")
        try:
            r = agent.run(text, allow_duplicate=args.force)
        except DuplicateApplication as exc:
            d = exc.duplicates[0]
            print(f"DUPLICATE: already tracked as #{d['id']} ({d['company']} - {d['role']}). "
                  "Use --force to save anyway.")
            return 2
        j = r["job"]
        print(f"Saved #{r['id']}: {j.role} @ {j.company} | deadline {j.deadline} | "
              f"skills: {', '.join(j.skills)} | match {r['match_score']}%")
        print(f"\nSubject: {r['subject']}\n\n{r['body']}")
    elif args.cmd == "list":
        for r in agent.db.all():
            print(f"#{r['id']:<3} {r['status']:<9} {r['company'][:24]:<24} {r['role'][:32]:<32} "
                  f"{r['deadline'] or '-':<10} {r['match_score']}%")
    elif args.cmd == "status":
        agent.db.update_status(args.id, args.status)
        print("Updated.")
    elif args.cmd == "followup":
        r = agent.tools.draft_followup(args.id)
        if not r:
            print("No such application id.")
            return 1
        print(f"Subject: {r['subject']}\n\n{r['body']}")
    elif args.cmd == "export":
        with open(args.out, "w", encoding="utf-8", newline="") as fh:
            fh.write(agent.db.export_csv())
        print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

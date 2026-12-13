#!/usr/bin/env bash
# Mac / Linux: first run creates the virtual environment and installs packages.
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
streamlit run streamlit_app.py

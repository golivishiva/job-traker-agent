@echo off
REM Windows: first run creates the virtual environment and installs packages.
cd /d "%~dp0"
if not exist .venv ( python -m venv .venv )
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
if not exist .env ( copy .env.example .env >nul )
streamlit run streamlit_app.py
pause

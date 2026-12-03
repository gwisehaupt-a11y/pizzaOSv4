@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  echo Python launcher not found. Install Python for Windows first.
  goto done
)
py -m pip install -r requirements.txt
if errorlevel 1 goto done
py -m streamlit run web_app.py
:done
pause

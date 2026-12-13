@echo off
python -m pip install -r requirements.txt
if not exist .env copy .env.example .env
echo.
echo Done. Open .env, paste your Groq key, then double-click start.bat
pause

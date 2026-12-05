@echo off
REM One-command execution for Windows users
REM Usage: run.bat
echo ============================================================
echo Building Docker image (first run takes 3-5 minutes)...
echo ============================================================
docker build -t yubi-voice-audit:latest .
if errorlevel 1 (
    echo BUILD FAILED
    exit /b 1
)
echo ============================================================
echo Running end-to-end demo...
echo ============================================================
docker run --rm yubi-voice-audit:latest
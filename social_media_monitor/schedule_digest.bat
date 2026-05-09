@echo off
REM Windows batch file to send sentiment digest
REM Schedule this with Task Scheduler for automated sends

cd /d "C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor"

echo ========================================
echo Sentiment Digest Sender
echo Started at: %date% %time%
echo ========================================

REM Activate virtual environment if exists
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate
)

REM Send daily digest (change to --period weekly for weekly digest)
python send_digest.py --period daily

if %errorlevel% equ 0 (
    echo.
    echo SUCCESS: Digest sent successfully
) else (
    echo.
    echo ERROR: Failed to send digest. Check logs for details.
)

echo.
echo Completed at: %date% %time%
echo ========================================

REM Keep window open for 5 seconds to see results
timeout /t 5 /nobreak > nul
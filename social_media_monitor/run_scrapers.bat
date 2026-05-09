@echo off
REM Batch file to run all scrapers
REM This can be scheduled with Windows Task Scheduler

cd /d "C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor"
echo Starting scraper run at %date% %time%
echo ========================================

python run_all_scrapers.py

if %ERRORLEVEL% EQU 0 (
    echo Scrapers completed successfully
) else (
    echo Some scrapers failed. Check scraper_runs.log for details
)

echo ========================================
echo Completed at %date% %time%
pause
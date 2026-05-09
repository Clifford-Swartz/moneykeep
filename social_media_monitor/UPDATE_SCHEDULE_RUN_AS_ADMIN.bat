@echo off
:: This batch file updates the scraper schedule to run every 3 days
:: It will prompt for Administrator privileges

echo ========================================
echo  Social Media Scraper Schedule Updater
echo ========================================
echo.
echo This will update the scrapers to run every 3 days
echo instead of twice daily.
echo.
echo Press any key to continue (Admin privileges required)...
pause >nul

:: Check for admin rights
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo Requesting Administrator privileges...
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit
)

:: Run the PowerShell script with admin rights
cd /d "C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor"
powershell -ExecutionPolicy Bypass -File "update_scraper_schedule.ps1"

echo.
echo ========================================
echo  Update Complete!
echo ========================================
echo.
echo The scraper will now run every 3 days at 10:00 AM
echo.
echo Press any key to exit...
pause >nul
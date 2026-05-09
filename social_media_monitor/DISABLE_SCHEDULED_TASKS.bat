@echo off
echo ============================================
echo Disabling Social Media Monitor Scheduled Tasks
echo ============================================
echo.
echo This script will disable the scheduled scraping tasks.
echo Please run this as Administrator.
echo.
pause

echo.
echo Disabling morning task...
schtasks /Change /TN "SocialMediaMonitor_Morning" /DISABLE
if %ERRORLEVEL% == 0 (
    echo [SUCCESS] Morning task disabled
) else (
    echo [ERROR] Failed to disable morning task - make sure you're running as Administrator
)

echo.
echo Disabling evening task...
schtasks /Change /TN "SocialMediaMonitor_Evening" /DISABLE
if %ERRORLEVEL% == 0 (
    echo [SUCCESS] Evening task disabled
) else (
    echo [ERROR] Failed to disable evening task - make sure you're running as Administrator
)

echo.
echo ============================================
echo Task Status:
echo ============================================
schtasks /Query /TN "SocialMediaMonitor_Morning" /FO LIST | findstr "Status:"
schtasks /Query /TN "SocialMediaMonitor_Evening" /FO LIST | findstr "Status:"

echo.
echo ============================================
echo Scheduled tasks have been disabled.
echo To re-enable them later, run UPDATE_SCHEDULE_RUN_AS_ADMIN.bat
echo ============================================
echo.
pause
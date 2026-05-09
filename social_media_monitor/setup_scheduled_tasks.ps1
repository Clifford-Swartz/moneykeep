# PowerShell script to create Windows Task Scheduler tasks for running scrapers twice daily
# Run this script as Administrator

$taskPath = "C:\Users\cliff\Desktop\MoneyKeep\social_media_monitor"
$pythonPath = (Get-Command python).Source

Write-Host "Setting up scheduled tasks for Social Media Monitor scrapers..." -ForegroundColor Green

# Morning task (8:00 AM)
$taskName1 = "SocialMediaMonitor_Morning"
$trigger1 = New-ScheduledTaskTrigger -Daily -At "8:00AM"

# Evening task (8:00 PM)
$taskName2 = "SocialMediaMonitor_Evening"
$trigger2 = New-ScheduledTaskTrigger -Daily -At "8:00PM"

# Action to run the Python script
$action = New-ScheduledTaskAction -Execute $pythonPath -Argument "$taskPath\run_all_scrapers.py" -WorkingDirectory $taskPath

# Settings for the task
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew

# Principal (run with highest privileges)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest

# Create morning task
try {
    # Remove existing task if it exists
    Unregister-ScheduledTask -TaskName $taskName1 -Confirm:$false -ErrorAction SilentlyContinue
    
    # Register new task
    Register-ScheduledTask -TaskName $taskName1 -Trigger $trigger1 -Action $action -Settings $settings -Principal $principal -Description "Run social media scrapers at 8:00 AM daily"
    Write-Host "✓ Morning task created successfully (8:00 AM)" -ForegroundColor Green
} catch {
    Write-Host "✗ Failed to create morning task: $_" -ForegroundColor Red
}

# Create evening task
try {
    # Remove existing task if it exists
    Unregister-ScheduledTask -TaskName $taskName2 -Confirm:$false -ErrorAction SilentlyContinue
    
    # Register new task
    Register-ScheduledTask -TaskName $taskName2 -Trigger $trigger2 -Action $action -Settings $settings -Principal $principal -Description "Run social media scrapers at 8:00 PM daily"
    Write-Host "✓ Evening task created successfully (8:00 PM)" -ForegroundColor Green
} catch {
    Write-Host "✗ Failed to create evening task: $_" -ForegroundColor Red
}

Write-Host "`nScheduled tasks have been created!" -ForegroundColor Cyan
Write-Host "The scrapers will run automatically at 8:00 AM and 8:00 PM daily." -ForegroundColor Yellow
Write-Host "`nTo view or modify the tasks:" -ForegroundColor White
Write-Host "1. Open Task Scheduler (taskschd.msc)"
Write-Host "2. Look for 'SocialMediaMonitor_Morning' and 'SocialMediaMonitor_Evening'"
Write-Host "`nTo run the tasks manually:"
Write-Host "Get-ScheduledTask -TaskName 'SocialMediaMonitor_*' | Start-ScheduledTask"